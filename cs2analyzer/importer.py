"""Background import of new demos: parses in worker processes, stores results in the history DB."""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from . import history
from .library import list_demos, load_cached


def _parse_worker(path: str) -> str:
    """Runs in a separate process: parse + write the cache files. Returns the path."""
    from .loader import load_demo
    try:
        load_cached(path, load_demo)
    except BaseException as e:      # parser errors (Rust panics) can't be sent back to the main process as they are
        raise RuntimeError(f"{type(e).__name__}: {e}") from None
    return path


def _analyze_worker(path: str) -> dict:
    """Runs in a separate process: parse (or read the parse cache) and analyze the whole match.
    Only the database write is left to the main process, so an app update re-analyzes demos in parallel."""
    from .analysis import prepare
    from .loader import load_demo
    try:
        data = load_cached(path, load_demo)
    except BaseException as e:      # parser errors (Rust panics) can't be sent back to the main process as they are
        raise RuntimeError(f"{type(e).__name__}: {e}") from None
    p = prepare(data)
    if len(p.rounds) < MIN_ROUNDS:
        raise NoRounds(f"{os.path.basename(path)} has no complete rounds (warmup only or cut off too early)")
    return history.analyze_match(path, data, prepared=p)


class NoRounds(ValueError):
    """The demo parsed but has no played round (warmup only, or cut off in the first round)."""


MIN_ROUNDS = 3         # fewer played rounds than this is not a match worth keeping


SETTLE_S = 90          # a file changed this recently may still be downloading: wait, then retry
RETRY_S = 60


def friendly_error(e: Exception) -> str:
    """Short reason shown in the app (translated in the UI)."""
    msg = str(e)
    if isinstance(e, NoRounds) or "no complete rounds" in msg:
        return f"norounds: {msg}"
    if any(k in msg for k in ("does not contain a .dem", "PanicException", "DemoParser", "UnknownDemoCmd", "DemoHeader")):
        return f"notdemo: {msg}"
    if "incomplete" in msg or "not a zip" in msg.lower():
        return f"incomplete: {msg}"
    if isinstance(e, PermissionError) or "being used by another process" in msg:
        return f"locked: {msg}"
    return msg


class Importer:
    def __init__(self, db: history.DB):
        self.db = db
        self.state = {"running": False, "total": 0, "done": 0, "failed": [], "waiting": [], "current": None,
                      "started": None, "finished": None}
        self._timer = None
        self._lock = threading.Lock()
        self.on_finish = []     # callbacks run after each import pass (new matches may be in the history)

    def status(self) -> dict:
        return dict(self.state)

    def start(self, folder: str, workers: int | None = None):
        with self._lock:
            if self.state["running"]:
                return False
            known = history.known_match_ids(self.db)
            sizes = history.known_match_sizes(self.db) if self.db is not None else {}
            # matches analyzed by an older app version: still shown while they are updated
            old_ids = (set(self.db.q("SELECT match_id FROM matches")["match_id"]) - known) if self.db is not None else set()
            new = []
            demos = list_demos(folder)
            self.state["in_folder"] = len(demos)
            for d in demos:
                p = d["path"]
                mid = history.match_id_for(p)
                if mid not in known or (mid in sizes and os.path.getsize(p) != sizes[mid]):
                    new.append(p)
            now = time.time()
            # files Perfect World is still downloading: leave them for a later scan
            waiting = [p for p in new if now - os.path.getmtime(p) < SETTLE_S]
            todo = [p for p in new if p not in waiting]
            todo.sort(key=os.path.getmtime, reverse=True)       # newest matches first
            upgrade = bool(todo) and all(history.match_id_for(p) in old_ids for p in todo)
            self.state.update(running=bool(todo), total=len(todo), done=0, failed=[], current=None, upgrade=upgrade,
                              waiting=[os.path.basename(p) for p in waiting],
                              started=now, finished=None if todo else now)
            if waiting:
                self._retry_later(folder)
            if not todo:
                return False
        threading.Thread(target=self._run, args=(todo, workers), daemon=True).start()
        return True

    def _retry_later(self, folder):
        # a retry that finds files still downloading runs inside the old timer thread, which is still "alive":
        # it must schedule the next retry itself, or those files wait forever
        if self._timer and self._timer.is_alive() and self._timer is not threading.current_thread():
            return
        def again():
            # wait while an import is running, then scan again
            while self.state["running"]:
                time.sleep(5)
            self.start(folder)
        self._timer = threading.Timer(RETRY_S, again)
        self._timer.daemon = True
        self._timer.start()

    def _store(self, path):
        from .loader import load_demo
        try:
            data = load_cached(path, load_demo)
        except BaseException as e:
            raise RuntimeError(f"{type(e).__name__}: {e}") from None
        from .analysis import prepare
        p = prepare(data)
        if len(p.rounds) < MIN_ROUNDS:
            raise NoRounds(f"{os.path.basename(path)} has no complete rounds (warmup only or cut off too early)")
        history.save_match(self.db, path, data, prepared=p)

    def _run(self, todo, workers):
        n = workers or max(1, min(3, (os.cpu_count() or 2) - 1))
        try:
            if n == 1 or len(todo) == 1:
                for p in todo:
                    self.state["current"] = os.path.basename(p)
                    try:
                        self._store(p)
                    except Exception as e:
                        self.state["failed"].append({"file": os.path.basename(p), "error": friendly_error(e)})
                    self.state["done"] += 1
            else:
                with ProcessPoolExecutor(max_workers=n) as ex:
                    futs = {ex.submit(_analyze_worker, p): p for p in todo}
                    for f in as_completed(futs):
                        p = futs[f]
                        self.state["current"] = os.path.basename(p)
                        try:
                            history.store_match(self.db, f.result())
                        except Exception as e:
                            self.state["failed"].append({"file": os.path.basename(p), "error": friendly_error(e)})
                        self.state["done"] += 1
        finally:
            self.state.update(running=False, current=None, finished=time.time())
            for cb in self.on_finish:
                try:
                    cb()
                except Exception:
                    pass

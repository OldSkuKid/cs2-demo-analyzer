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
    load_cached(path, load_demo)
    return path


class Importer:
    def __init__(self, db: history.DB):
        self.db = db
        self.state = {"running": False, "total": 0, "done": 0, "failed": [], "current": None, "started": None, "finished": None}
        self._lock = threading.Lock()

    def status(self) -> dict:
        return dict(self.state)

    def start(self, folder: str, workers: int | None = None):
        with self._lock:
            if self.state["running"]:
                return False
            known = history.known_match_ids(self.db)
            todo = [d["path"] for d in list_demos(folder) if history.match_id_for(d["path"]) not in known]
            self.state.update(running=bool(todo), total=len(todo), done=0, failed=[], current=None,
                              started=time.time(), finished=None if todo else time.time())
            if not todo:
                return False
        threading.Thread(target=self._run, args=(todo, workers), daemon=True).start()
        return True

    def _store(self, path):
        from .loader import load_demo
        data = load_cached(path, load_demo)
        history.save_match(self.db, path, data)

    def _run(self, todo, workers):
        n = workers or max(1, min(3, (os.cpu_count() or 2) - 1))
        try:
            if n == 1 or len(todo) == 1:
                for p in todo:
                    self.state["current"] = os.path.basename(p)
                    try:
                        self._store(p)
                    except Exception as e:
                        self.state["failed"].append({"file": os.path.basename(p), "error": str(e)})
                    self.state["done"] += 1
            else:
                with ProcessPoolExecutor(max_workers=n) as ex:
                    futs = {ex.submit(_parse_worker, p): p for p in todo}
                    for f in as_completed(futs):
                        p = futs[f]
                        self.state["current"] = os.path.basename(p)
                        try:
                            f.result()
                            self._store(p)       # cache hit now: fast
                        except Exception as e:
                            self.state["failed"].append({"file": os.path.basename(p), "error": str(e)})
                        self.state["done"] += 1
        finally:
            self.state.update(running=False, current=None, finished=time.time())

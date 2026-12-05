"""Demo folder discovery + on-disk cache of parsed demos (so re-opening is instant)."""
from __future__ import annotations

import gzip
import json
import os
import pickle
import re
from datetime import datetime
from pathlib import Path

from . import ANALYSIS_VERSION

APP_DIR = Path(os.environ.get("CS2A_HOME", Path.home() / ".cs2analyzer"))
CACHE_DIR = APP_DIR / "cache"
SETTINGS_FILE = APP_DIR / "settings.json"
_DEFAULT_CACHE_DIR = CACHE_DIR
_DEFAULT_SETTINGS_FILE = SETTINGS_FILE
# Parsed demos are cached per PARSE FORMAT, not per app version: an app update that only changes the analysis
# reuses every parsed demo (re-parsing is by far the slowest part of an import). Bump PARSE_FORMAT only when
# what loader.load_demo() stores changes (loader.py, context.py, normalize.py, model.py, aim.aim_tables,
# rounds.build_rounds / infer_round_teams); then every demo is parsed again once.
PARSE_FORMAT = 1
# app versions whose parse cache files (named _v<version>) hold exactly PARSE_FORMAT 1: adopted, not re-parsed
_LEGACY_SAME_FORMAT = ("1.8.0", "1.8.1", "1.8.2")
_VER_FILE_RE = re.compile(r"_v(\d+\.\d+\.\d+)(?:_frames)?\.(?:pkl|json|parquet)$")
_FMT_FILE_RE = re.compile(r"_p(\d+)(?:_frames)?\.(?:pkl|json|parquet)$")
_REP_FILE_RE = re.compile(r"^rep_.+_v(\d+\.\d+\.\d+)\.json\.gz$")


def _cache_dir() -> Path:
    if CACHE_DIR != _DEFAULT_CACHE_DIR:
        return CACHE_DIR
    home = os.environ.get("CS2A_HOME")
    return (Path(home) / "cache") if home else CACHE_DIR


def _settings_file() -> Path:
    if SETTINGS_FILE != _DEFAULT_SETTINGS_FILE:
        return SETTINGS_FILE
    home = os.environ.get("CS2A_HOME")
    return (Path(home) / "settings.json") if home else SETTINGS_FILE


def default_demo_dir() -> str:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return str(Path(appdata) / "Wmpvp" / "demo")   # Perfect World client
    return str(Path.home())


def load_settings() -> dict:
    try:
        return json.loads(_settings_file().read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(**kw) -> None:
    s = load_settings()
    s.update(kw)
    try:
        sf = _settings_file()
        sf.parent.mkdir(parents=True, exist_ok=True)
        sf.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def list_demos(folder: str) -> list[dict]:
    p = Path(folder).expanduser()
    if not p.is_dir():
        return []
    out = []
    for f in p.rglob("*"):
        if f.is_file() and f.suffix.lower() in (".dem", ".zip"):
            st = f.stat()
            meta = cached_meta(f)
            out.append({"path": str(f), "name": f.name, "size_mb": round(st.st_size / 1e6, 1),
                        "modified": datetime.fromtimestamp(st.st_mtime), "map": meta.get("map") if meta else None,
                        "cached": meta is not None})
    return sorted(out, key=lambda d: d["modified"], reverse=True)


def _base(path: Path) -> str:
    st = path.stat()
    return f"{path.stem}_{int(st.st_mtime)}_{st.st_size}"


def _key(path: Path) -> str:
    return f"{_base(path)}_p{PARSE_FORMAT}"


def _adopt_legacy(path: Path) -> None:
    """Rename a parse cache written by an older app version with the same parse format to the new name,
    so upgrading from those versions doesn't parse every demo again."""
    cdir, base, new = _cache_dir(), _base(path), _key(path)
    if (cdir / (new + ".pkl")).exists():
        return
    for v in reversed(_LEGACY_SAME_FORMAT):
        old = f"{base}_v{v}"
        pk = cdir / (old + ".pkl")
        if not pk.exists():
            continue
        try:
            with open(pk, "rb") as fh:
                data = pickle.load(fh)
            fr_old = cdir / (old + "_frames.parquet")
            if fr_old.exists():
                fr_new = cdir / (new + "_frames.parquet")
                os.replace(fr_old, fr_new)
                data.frames_path = str(fr_new)
            tmp = cdir / (new + ".pkl.tmp")
            with open(tmp, "wb") as fh:
                pickle.dump(data, fh)
            os.replace(tmp, cdir / (new + ".pkl"))
            js = cdir / (old + ".json")
            if js.exists():
                os.replace(js, cdir / (new + ".json"))
            pk.unlink(missing_ok=True)
        except Exception:
            pass
        return


def cached_meta(path: Path):
    m = _cache_dir() / (_key(Path(path)) + ".json")
    if not m.exists():
        legacy = [_cache_dir() / f"{_base(Path(path))}_v{v}.json" for v in _LEGACY_SAME_FORMAT]
        m = next((x for x in legacy if x.exists()), m)
    try:
        return json.loads(m.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_cached(path, loader):
    """Return DemoData for path, parsing with `loader` only if not cached yet."""
    path = Path(path)
    cdir = _cache_dir()
    pk = cdir / (_key(path) + ".pkl")
    if not pk.exists():
        _adopt_legacy(path)
    if pk.exists():
        try:
            with open(pk, "rb") as fh:
                return pickle.load(fh)
        except Exception:
            pass
    data = loader(str(path))
    try:
        cdir.mkdir(parents=True, exist_ok=True)
        if getattr(data, "frames", None) is not None:
            fp = cdir / (_key(path) + "_frames.parquet")
            data.frames.to_parquet(fp, index=False, compression="zstd")
            data.frames_path = str(fp)
            frames, data.frames = data.frames, None   # keep the pickle small; reloaded lazily
        else:
            frames = None
        with open(pk, "wb") as fh:
            pickle.dump(data, fh)
        (cdir / (_key(path) + ".json")).write_text(
            json.dumps({"map": data.map_name, "source": data.source}, ensure_ascii=False), encoding="utf-8")
        if frames is not None:
            data.frames = frames
    except Exception:
        pass
    return data


def save_report_cache(match_id: str, report: dict) -> None:
    """Save pre-computed base match report as gzipped JSON for instant first open."""
    try:
        cdir = _cache_dir()
        cdir.mkdir(parents=True, exist_ok=True)
        p = cdir / f"rep_{match_id}_v{ANALYSIS_VERSION}.json.gz"
        with gzip.open(p, "wt", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False)
    except Exception:
        pass


def load_report_cache(match_id: str) -> dict | None:
    p = _cache_dir() / f"rep_{match_id}_v{ANALYSIS_VERSION}.json.gz"
    if not p.exists():
        return None
    try:
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def prune_old_cache() -> int:
    """Delete cache files nothing will read again: reports of other app versions, parsed demos of another
    parse format (old _v<version> parse files are kept while they can still be adopted)."""
    cdir = _cache_dir()
    if not cdir.is_dir():
        return 0
    removed = 0
    for f in cdir.iterdir():
        if not f.is_file():
            continue
        stale = False
        m = _REP_FILE_RE.match(f.name)
        if m:
            stale = m.group(1) != ANALYSIS_VERSION
        elif (m := _FMT_FILE_RE.search(f.name)):
            stale = int(m.group(1)) != PARSE_FORMAT
        elif (m := _VER_FILE_RE.search(f.name)):
            stale = m.group(1) not in _LEGACY_SAME_FORMAT
        if stale:
            try:
                f.unlink(missing_ok=True)
                removed += 1
            except OSError:
                pass
    return removed

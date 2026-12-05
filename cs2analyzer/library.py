"""Demo folder discovery + on-disk cache of parsed demos (so re-opening is instant)."""
from __future__ import annotations

import gzip
import json
import os
import pickle
import re
from datetime import datetime
from pathlib import Path

from . import __version__

APP_DIR = Path(os.environ.get("CS2A_HOME", Path.home() / ".cs2analyzer"))
CACHE_DIR = APP_DIR / "cache"
SETTINGS_FILE = APP_DIR / "settings.json"
_DEFAULT_CACHE_DIR = CACHE_DIR
_DEFAULT_SETTINGS_FILE = SETTINGS_FILE
_VER_FILE_RE = re.compile(r"_v(\d+\.\d+\.\d+)(?:_frames)?\.(?:pkl|json|parquet)$")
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


def _key(path: Path) -> str:
    st = path.stat()
    return f"{path.stem}_{int(st.st_mtime)}_{st.st_size}_v{__version__}"


def cached_meta(path: Path):
    m = _cache_dir() / (_key(Path(path)) + ".json")
    try:
        return json.loads(m.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_cached(path, loader):
    """Return DemoData for path, parsing with `loader` only if not cached yet."""
    path = Path(path)
    cdir = _cache_dir()
    pk = cdir / (_key(path) + ".pkl")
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
        p = cdir / f"rep_{match_id}_v{__version__}.json.gz"
        with gzip.open(p, "wt", encoding="utf-8") as fh:
            json.dump(report, fh, ensure_ascii=False)
    except Exception:
        pass


def load_report_cache(match_id: str) -> dict | None:
    p = _cache_dir() / f"rep_{match_id}_v{__version__}.json.gz"
    if not p.exists():
        return None
    try:
        with gzip.open(p, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None


def prune_old_cache() -> int:
    """Delete parse/report cache files left behind by older analyzer versions."""
    cdir = _cache_dir()
    if not cdir.is_dir():
        return 0
    removed = 0
    for f in cdir.iterdir():
        if not f.is_file():
            continue
        m = _REP_FILE_RE.match(f.name) or _VER_FILE_RE.search(f.name)
        if m and m.group(1) != __version__:
            try:
                f.unlink(missing_ok=True)
                removed += 1
            except OSError:
                pass
    return removed

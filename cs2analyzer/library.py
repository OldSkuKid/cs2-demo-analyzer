"""Demo folder discovery + on-disk cache of parsed demos (so re-opening is instant)."""
from __future__ import annotations

import json
import os
import pickle
from datetime import datetime
from pathlib import Path

from . import __version__

APP_DIR = Path(os.environ.get("CS2A_HOME", Path.home() / ".cs2analyzer"))
CACHE_DIR = APP_DIR / "cache"
SETTINGS_FILE = APP_DIR / "settings.json"


def default_demo_dir() -> str:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return str(Path(appdata) / "Wmpvp" / "demo")   # Perfect World client
    return str(Path.home())


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_settings(**kw) -> None:
    s = load_settings()
    s.update(kw)
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")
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
    m = CACHE_DIR / (_key(Path(path)) + ".json")
    try:
        return json.loads(m.read_text(encoding="utf-8"))
    except Exception:
        return None


def load_cached(path, loader):
    """Return DemoData for path, parsing with `loader` only if not cached yet."""
    path = Path(path)
    pk = CACHE_DIR / (_key(path) + ".pkl")
    if pk.exists():
        try:
            with open(pk, "rb") as fh:
                return pickle.load(fh)
        except Exception:
            pass
    data = loader(str(path))
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        if getattr(data, "frames", None) is not None:
            fp = CACHE_DIR / (_key(path) + "_frames.parquet")
            data.frames.to_parquet(fp, index=False, compression="zstd")
            data.frames_path = str(fp)
            frames, data.frames = data.frames, None   # keep the pickle small; reloaded lazily
        else:
            frames = None
        with open(pk, "wb") as fh:
            pickle.dump(data, fh)
        (CACHE_DIR / (_key(path) + ".json")).write_text(
            json.dumps({"map": data.map_name, "source": data.source}, ensure_ascii=False), encoding="utf-8")
        if frames is not None:
            data.frames = frames
    except Exception:
        pass
    return data

"""Map radar images + world->radar transforms.

Radar images come from awpy-data (downloaded once to ~/.awpy on first use; needs internet that one time).
If they are unavailable the UI draws a map silhouette from where players walked (footprint)."""
from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

# CS2 overview values (pos_x, pos_y, scale, lower-level z split) used when awpy-data is not available
BUILTIN = {
    "de_mirage": (-3230, 1713, 5.0, None), "de_dust2": (-2476, 3239, 4.4, None), "de_inferno": (-2087, 3870, 4.9, None),
    "de_nuke": (-3453, 2887, 7.0, -495), "de_ancient": (-2953, 2164, 5.0, None), "de_anubis": (-2796, 3328, 5.22, None),
    "de_overpass": (-4831, 1781, 5.2, None), "de_vertigo": (-3168, 1762, 4.0, 11700), "de_train": (-2308, 2078, 4.082077, -50),
    "cs_office": (-1838, 1858, 4.1, None), "cs_italy": (-2647, 2592, 4.6, None),
}
_dl_lock = threading.Lock()
_dl_state = {"status": "idle", "error": None}


def _awpy_local():
    """awpy-data cached locally? (never triggers a download)"""
    try:
        import awpy.data as ad
        if not ad.AWPY_DATA_DIR.exists() or not any(ad.AWPY_DATA_DIR.iterdir()):
            return None
        return ad
    except Exception:
        return None


def ensure_assets_async():
    """Download awpy-data radars in the background once (no-op if cached or already running)."""
    if _awpy_local() is not None or _dl_state["status"] in ("running", "failed"):
        return

    def run():
        with _dl_lock:
            _dl_state["status"] = "running"
            try:
                import awpy.data as ad
                ad.update()
                _dl_state["status"] = "done"
            except Exception as e:  # offline, GitHub blocked, ...
                _dl_state.update(status="failed", error=str(e))
    threading.Thread(target=run, daemon=True).start()


def asset_status() -> dict:
    return {"radars": _awpy_local() is not None, **_dl_state}


def _lower_z(md: dict, map_name: str):
    """Extract upper/lower radar altitude split from awpy metadata or builtin table."""
    vs = md.get("verticalsections") or {}
    low = vs.get("lower") if isinstance(vs, dict) else None
    raw = (low.get("AltitudeMax") if isinstance(low, dict) else None)
    if raw is None:
        raw = md.get("lower_level_max_units")
    if raw is not None:
        try:
            v = float(raw)
            return int(v) if v.is_integer() else v
        except (TypeError, ValueError):
            pass
    b = BUILTIN.get(map_name)
    return b[3] if b else None


def meta(map_name: str) -> dict:
    ad = _awpy_local()
    if ad is not None:
        try:
            md = ad.map_data().get(map_name)
            if md:
                rp = ad.radar_path(map_name)
                return {"map": map_name, "pos_x": md["pos_x"], "pos_y": md["pos_y"], "scale": md["scale"],
                        "lower_z": _lower_z(md, map_name), "radar": Path(rp).exists(), "size": 1024}
        except Exception:
            pass
    b = BUILTIN.get(map_name)
    if b:
        return {"map": map_name, "pos_x": b[0], "pos_y": b[1], "scale": b[2], "lower_z": b[3], "radar": False, "size": 1024}
    return {"map": map_name, "pos_x": None, "pos_y": None, "scale": None, "radar": False, "size": 1024}


def radar_file(map_name: str, lower: bool = False):
    ad = _awpy_local()
    if ad is None:
        return None
    try:
        p = Path(ad.radar_path(map_name, lower=lower))
        return p if p.exists() else None
    except Exception:
        return None


def footprint(frames, m: dict, size: int = 256) -> dict:
    """Occupancy grid of everywhere players stood (for maps without a radar image)."""
    x, y = frames["X"].to_numpy(), frames["Y"].to_numpy()
    if m.get("scale"):
        px = (x - m["pos_x"]) / m["scale"]
        py = (m["pos_y"] - y) / m["scale"]
        lo_x, hi_x, lo_y, hi_y = 0, m["size"], 0, m["size"]
    else:
        px, py = x, -y
        lo_x, hi_x, lo_y, hi_y = np.nanmin(px), np.nanmax(px), np.nanmin(py), np.nanmax(py)
    h, _, _ = np.histogram2d(py, px, bins=size, range=[[lo_y, hi_y], [lo_x, hi_x]])
    h = (h > 0).astype(np.uint8)
    return {"size": size, "grid": "".join(map(str, h.flatten().tolist())), "extent": [float(lo_x), float(hi_x), float(lo_y), float(hi_y)]}

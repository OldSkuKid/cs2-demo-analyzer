"""Tick-based context: player state at every death and every shot, plus downsampled replay frames.

demoparser2 cannot give key presses in these demos, so "wrong key" style mistakes are inferred from state:
moving while firing (no counter-strafe), firing in the air, dying with knife/grenade/C4 in hand, dying while
reloading or flashed, being caught facing away from the killer, etc.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .normalize import clean_name, map_unique, norm_steamid, norm_weapon

CONTEXT_PROPS = ["X", "Y", "Z", "yaw", "health", "is_alive", "team_num", "active_weapon_name", "is_scoped",
                 "is_airborne", "ducking", "is_walking", "shots_fired", "current_equip_value", "flash_duration", "last_place_name"]
FRAME_EVERY = 8          # 64 tick -> 8 frames per second for the 2D replay
NOISY_SPEED = 150        # running footsteps are audible above roughly this speed
SPEED_WINDOW = 4         # ticks used to estimate speed

# max running speed (units/s) per weapon; accurate below ~34% of it
WEAPON_MAX_SPEED = {
    "ak47": 215, "m4a1": 225, "m4a1_silencer": 225, "galilar": 215, "famas": 220, "aug": 220, "sg556": 210,
    "awp": 200, "ssg08": 230, "g3sg1": 215, "scar20": 215, "deagle": 230, "revolver": 220, "glock": 240,
    "hkp2000": 240, "usp_silencer": 240, "p250": 240, "tec9": 240, "fiveseven": 240, "cz75a": 240, "elite": 240,
    "mac10": 240, "mp9": 240, "mp7": 220, "mp5sd": 235, "ump45": 230, "p90": 230, "bizon": 240,
    "nova": 220, "xm1014": 215, "mag7": 225, "sawedoff": 210, "negev": 150, "m249": 195,
}
SCOPED_MAX_SPEED = {"awp": 100, "ssg08": 230, "g3sg1": 120, "scar20": 120, "aug": 150, "sg556": 150}
GUNS = set(WEAPON_MAX_SPEED)
GRENADE_WEAPONS = {"flashbang", "smokegrenade", "hegrenade", "molotov", "incgrenade", "decoy"}

# active_weapon_name is the display name ("AK-47"); map the common ones to internal names
DISPLAY_TO_INTERNAL = {
    "ak-47": "ak47", "m4a4": "m4a1", "m4a1-s": "m4a1_silencer", "galil ar": "galilar", "famas": "famas", "aug": "aug",
    "sg 553": "sg556", "awp": "awp", "ssg 08": "ssg08", "g3sg1": "g3sg1", "scar-20": "scar20", "desert eagle": "deagle",
    "r8 revolver": "revolver", "glock-18": "glock", "p2000": "hkp2000", "usp-s": "usp_silencer", "p250": "p250",
    "tec-9": "tec9", "five-seven": "fiveseven", "cz75-auto": "cz75a", "dual berettas": "elite", "mac-10": "mac10",
    "mp9": "mp9", "mp7": "mp7", "mp5-sd": "mp5sd", "ump-45": "ump45", "p90": "p90", "pp-bizon": "bizon",
    "nova": "nova", "xm1014": "xm1014", "mag-7": "mag7", "sawed-off": "sawedoff", "negev": "negev", "m249": "m249",
    "flashbang": "flashbang", "smoke grenade": "smokegrenade", "high explosive grenade": "hegrenade",
    "molotov": "molotov", "incendiary grenade": "incgrenade", "decoy grenade": "decoy", "c4 explosive": "c4",
    "zeus x27": "taser",
}


def weapon_internal(name) -> str:
    if name is None or (isinstance(name, float) and np.isnan(name)):
        return ""
    s = str(name).strip().lower()
    if s in DISPLAY_TO_INTERNAL:
        return DISPLAY_TO_INTERNAL[s]
    if "knife" in s or "bayonet" in s or "karambit" in s or "dagger" in s:
        return "knife"
    return norm_weapon(s)


def weapon_class(w: str) -> str:
    if w == "knife" or w.startswith("knife"):
        return "knife"
    if w in GRENADE_WEAPONS:
        return "grenade"
    if w == "c4":
        return "c4"
    if w in ("awp", "ssg08", "g3sg1", "scar20"):
        return "sniper"
    if w in ("glock", "hkp2000", "usp_silencer", "p250", "tec9", "fiveseven", "cz75a", "elite", "deagle", "revolver"):
        return "pistol"
    if w in ("mac10", "mp9", "mp7", "mp5sd", "ump45", "p90", "bizon"):
        return "smg"
    if w in ("nova", "xm1014", "mag7", "sawedoff"):
        return "shotgun"
    if w in GUNS:
        return "rifle"
    return "other"


def parse_ticks(parser, tickrate: float) -> pd.DataFrame:
    df = parser.parse_ticks(CONTEXT_PROPS)
    df["steamid"] = map_unique(df["steamid"], norm_steamid)
    df = df.dropna(subset=["steamid"]).sort_values(["steamid", "tick"]).reset_index(drop=True)
    g = df.groupby("steamid", sort=False)
    dx = df["X"] - g["X"].shift(SPEED_WINDOW)
    dy = df["Y"] - g["Y"].shift(SPEED_WINDOW)
    dt = (df["tick"] - g["tick"].shift(SPEED_WINDOW)) / tickrate
    df["speed"] = (np.hypot(dx, dy) / dt).where(dt > 0).astype("float32")
    df.loc[df["speed"] > 400, "speed"] = np.nan          # teleports / respawns
    df["weapon"] = map_unique(df["active_weapon_name"], weapon_internal)
    return df


def _asof(left: pd.DataFrame, ticks: pd.DataFrame, left_sid: str, cols: list[str], offset: int = 0) -> pd.DataFrame:
    """Attach the most recent tick row (at or before tick - offset) of player left_sid to each left row."""
    if left.empty:
        return left.assign(**{c: pd.Series(dtype="float64") for c in cols})
    l = left.copy()
    l["_k"] = (l["tick"] - offset).astype("int64")
    l["_sid"] = l[left_sid].astype(object)
    l = l.sort_values("_k")
    r = ticks[["tick", "steamid"] + cols].rename(columns={"tick": "_k", "steamid": "_sid"})
    r["_k"] = r["_k"].astype("int64")
    r = r.sort_values("_k")
    r["_sid"] = r["_sid"].astype(object)
    out = pd.merge_asof(l, r, on="_k", by="_sid", direction="backward", tolerance=16)
    return out.drop(columns=["_k", "_sid"]).sort_index()


def death_states(deaths: pd.DataFrame, ticks: pd.DataFrame) -> pd.DataFrame:
    """Victim state one tick before death (+ killer yaw for 'facing' checks)."""
    cols = ["speed", "yaw", "weapon", "is_scoped", "is_airborne", "ducking", "is_walking", "health", "flash_duration"]
    d = deaths[["tick", "user_steamid", "attacker_steamid"]].copy()
    d = _asof(d, ticks, "user_steamid", cols, offset=1)
    d = d.rename(columns={c: f"v_{c}" for c in cols})
    # seconds spent running audibly (> 150 u/s, not walking or crouching) in the 3 s before death
    tr = float(np.median(np.diff(np.unique(ticks["tick"].to_numpy()[:2000])))) or 1.0
    loud = (ticks["speed"] > NOISY_SPEED) & ~ticks["is_walking"].astype("boolean").fillna(False).astype(bool) \
        & ~ticks["ducking"].astype("boolean").fillna(False).astype(bool)
    per = {sid: (g["tick"].to_numpy(), loud.loc[g.index].to_numpy()) for sid, g in ticks[["steamid", "tick"]].groupby("steamid")}
    run_s = []
    for sid, tk in zip(d["user_steamid"], d["tick"]):
        if sid not in per:
            run_s.append(None)
            continue
        tt, ll = per[sid]
        i0, i1 = np.searchsorted(tt, tk - 3 * 64), np.searchsorted(tt, tk)
        run_s.append(round(float(ll[i0:i1].sum()) * tr / 64.0, 2))
    d["v_run_s"] = run_s
    return d


def shot_states(fires: pd.DataFrame, ticks: pd.DataFrame) -> pd.DataFrame:
    """State at each gun shot: speed, airborne, scoped, shots_fired (bullet index in the spray)."""
    f = fires[fires["weapon"].isin(GUNS)][["tick", "user_steamid", "user_name", "weapon"]].copy()
    f = _asof(f, ticks, "user_steamid", ["speed", "is_airborne", "is_scoped", "ducking", "shots_fired"])
    return f


PLACE_CELL = 64


def place_grid(ticks: pd.DataFrame) -> dict:
    """(x//64, y//64) -> most common callout name, so any map coordinate (e.g. where a smoke landed) gets a place."""
    if "last_place_name" not in ticks:
        return {}
    t = ticks[ticks["is_alive"].astype(bool) & ticks["last_place_name"].notna() & (ticks["last_place_name"] != "")]
    if t.empty:
        return {}
    t = t.iloc[::4]
    g = pd.DataFrame({
        "cx": (t["X"] // PLACE_CELL).astype("int64"),
        "cy": (t["Y"] // PLACE_CELL).astype("int64"),
        "p": t["last_place_name"].astype(str),
    })
    counts = g.groupby(["cx", "cy", "p"], sort=False).size().reset_index(name="n")
    top = counts.sort_values(["n", "p"], ascending=[False, True]).drop_duplicates(["cx", "cy"])
    return {(int(cx), int(cy)): p for cx, cy, p in zip(top["cx"], top["cy"], top["p"])}


def place_at(grid: dict, x, y, ring: int = 3):
    if not grid or x is None or y is None or pd.isna(x) or pd.isna(y):
        return None
    cx, cy = int(x // PLACE_CELL), int(y // PLACE_CELL)
    for r in range(ring + 1):
        best = None
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if max(abs(dx), abs(dy)) != r:
                    continue
                v = grid.get((cx + dx, cy + dy))
                if v:
                    best = v
                    break
            if best:
                break
        if best:
            return best
    return None


def compact_inventory(inv) -> str:
    """Encode a player's grenade/C4 inventory list into a compact string like 'SF2HC'."""
    if inv is None or (isinstance(inv, float) and np.isnan(inv)):
        return ""
    if isinstance(inv, np.ndarray):
        inv = inv.tolist()
    if not isinstance(inv, (list, tuple)):
        return ""
    s = f = h = m = d = c = 0
    for item in inv:
        it = str(item).strip().lower()
        if "smoke" in it:
            s += 1
        elif "flash" in it:
            f += 1
        elif "high explosive" in it or it == "hegrenade":
            h += 1
        elif "molotov" in it or "incendiary" in it:
            m += 1
        elif "decoy" in it:
            d += 1
        elif "c4" in it:
            c += 1
    out = []
    for ch, cnt in (("S", s), ("F", f), ("H", h), ("M", m), ("D", d), ("C", c)):
        if cnt == 1:
            out.append(ch)
        elif cnt > 1:
            out.append(f"{ch}{cnt}")
    return "".join(out)


def replay_frames(ticks: pd.DataFrame, hud_df: pd.DataFrame | None = None) -> pd.DataFrame:
    fr = ticks[ticks["tick"] % FRAME_EVERY == 0][
        ["tick", "steamid", "name", "X", "Y", "Z", "yaw", "health", "is_alive", "team_num", "weapon",
         "current_equip_value", "flash_duration"]].copy()
    fr["name"] = map_unique(fr["name"], clean_name)
    if hud_df is not None and not hud_df.empty:
        h = hud_df.copy()
        if "steamid" not in h.columns and "user_steamid" in h.columns:
            h = h.rename(columns={"user_steamid": "steamid"})
        keep = [c for c in ("tick", "steamid", "armor_value", "has_helmet", "has_defuser", "balance", "inventory") if c in h.columns]
        if {"tick", "steamid"} <= set(keep):
            h = h[keep].drop_duplicates(["tick", "steamid"])
            fr = fr.merge(h, on=["tick", "steamid"], how="left")
    armor_col = fr["armor_value"] if "armor_value" in fr.columns else pd.Series(0, index=fr.index)
    helmet_col = fr["has_helmet"] if "has_helmet" in fr.columns else pd.Series(False, index=fr.index)
    defuser_col = fr["has_defuser"] if "has_defuser" in fr.columns else pd.Series(False, index=fr.index)
    bal_col = fr["balance"] if "balance" in fr.columns else pd.Series(0, index=fr.index)
    fr["armor"] = pd.to_numeric(armor_col, errors="coerce").fillna(0).astype("int16")
    fr["helmet"] = helmet_col.fillna(False).astype(bool)
    fr["defuser"] = defuser_col.fillna(False).astype(bool)
    fr["balance"] = pd.to_numeric(bal_col, errors="coerce").fillna(0).astype("int32")
    if "inventory" in fr.columns:
        fr["util"] = [compact_inventory(v) for v in fr["inventory"]]
        fr = fr.drop(columns=["inventory"])
    else:
        fr["util"] = ""
    for drop_c in ("armor_value", "has_helmet", "has_defuser"):
        if drop_c in fr.columns:
            fr = fr.drop(columns=[drop_c])
    for c, t in (("X", "float32"), ("Y", "float32"), ("Z", "float32"), ("yaw", "float32"), ("flash_duration", "float32"),
                 ("health", "int16"), ("team_num", "int8"), ("current_equip_value", "int32")):
        fr[c] = pd.to_numeric(fr[c], errors="coerce").fillna(0).astype(t)
    fr["weapon"] = fr["weapon"].astype("category")
    return fr.reset_index(drop=True)

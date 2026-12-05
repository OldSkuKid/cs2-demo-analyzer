"""Aim and movement from fire_bullets + per-tick positions.

bullets  one row per gun bullet that was aimed at an enemy: where the crosshair was relative to that enemy's body
         (horizontal offset and height in game units, on the plane through the target), hit / hitgroup, and the
         shooter's movement state at that bullet.
bursts   one row per engagement (a spray / tap sequence aimed at an enemy): shots until the first hit, shots until
         the kill, counter-strafe stop time before the first bullet, peek type (wide swing / jiggle / counter-strafe /
         holding / moving), crouching or strafing during the spray.

CS2 demos have no key presses, so movement keys are inferred from position, velocity and view direction.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .context import GUNS, SCOPED_MAX_SPEED, WEAPON_MAX_SPEED, weapon_class
from .normalize import map_unique, norm_steamid

EYE_STAND, EYE_DUCK = 64.0, 46.0
MAX_AIM_ERR = 12.0        # degrees: bullets further than this from every enemy are not "aimed at" anyone
BURST_GAP_S = 0.5
PRE_WINDOW_S = 1.0
ACCURATE = 0.34           # share of max speed below which the first bullet is accurate (rifles, pistols, scoped snipers)
# SMGs and shotguns are built for moving shots: only flag clearly running shots
MOVING_RATIO = {"smg": 0.55, "shotgun": 0.6}
MAIN_CLASSES = ["rifle", "sniper", "pistol", "smg", "shotgun"]


def moving_ratio(wclass: str) -> float:
    return MOVING_RATIO.get(wclass, ACCURATE)

BULLET_COLS = ["tick", "steamid", "weapon", "wclass", "burst", "idx", "target", "dist", "h_off", "v_off", "err",
               "hit", "hitgroup", "speed_ratio", "moving", "airborne", "ducking"]
BURST_COLS = ["tick", "steamid", "weapon", "wclass", "burst", "target", "dist", "shots", "hits", "first_hit_n", "killed",
              "shots_to_kill", "hs_kill", "died", "first_speed_ratio", "first_moving", "first_airborne", "spray_moving",
              "crouch_spray", "stop_ms", "peek", "reversals", "pre_max_ratio", "pre_path",
              "ttd_ms", "pre_aim_deg", "first_err_deg"]


def _maxspeed(w, scoped):
    return (SCOPED_MAX_SPEED.get(w, WEAPON_MAX_SPEED.get(w, 230)) if scoped else WEAPON_MAX_SPEED.get(w, 230))


def aim_tables(fire_bullets: pd.DataFrame, ticks: pd.DataFrame, hurts: pd.DataFrame | None,
               deaths: pd.DataFrame | None, tickrate: float, spotted: pd.DataFrame | None = None):
    empty = pd.DataFrame(columns=BULLET_COLS), pd.DataFrame(columns=BURST_COLS)
    if fire_bullets is None or fire_bullets.empty or ticks is None or ticks.empty:
        return empty
    fb = fire_bullets
    b = pd.DataFrame({
        "tick": pd.to_numeric(fb["tick"]).astype("int64"),
        "steamid": map_unique(fb["user_steamid"], norm_steamid),
        "ox": fb["origin_x"].astype(float), "oy": fb["origin_y"].astype(float), "oz": fb["origin_z"].astype(float),
        "pitch": fb["angles_x"].astype(float), "yaw": fb["angles_y"].astype(float),
    }).dropna(subset=["steamid"])
    # shooter state at the bullet tick
    st = ticks[["tick", "steamid", "weapon", "speed", "is_scoped", "is_airborne", "ducking", "team_num"]]
    b = b.merge(st, on=["tick", "steamid"], how="left")
    b = b[b["weapon"].isin(GUNS)].sort_values(["steamid", "tick"]).reset_index(drop=True)
    if b.empty:
        return empty
    b["bid"] = np.arange(len(b))

    # hits: player_hurt by the shooter at the bullet tick (or one tick later)
    b["hit"], b["hitgroup"], b["victim"] = False, None, None
    if hurts is not None and len(hurts) and "hitgroup" in hurts:
        h = hurts[hurts["attacker_steamid"].notna() & (hurts["attacker_steamid"] != hurts["user_steamid"])]
        h = h[h["weapon"].isin(GUNS)][["tick", "attacker_steamid", "user_steamid", "hitgroup"]]
        h = h.rename(columns={"attacker_steamid": "steamid", "user_steamid": "victim_h", "tick": "htick"})
        h["htick"] = h["htick"].astype("int64")
        h["steamid"] = h["steamid"].astype(object)
        l = b[["bid", "tick", "steamid"]].sort_values("tick")
        l["steamid"] = l["steamid"].astype(object)
        r = h.sort_values("htick")
        m = pd.merge_asof(l, r, left_on="tick", right_on="htick", by="steamid", direction="forward", tolerance=1)
        m = m.dropna(subset=["htick"]).drop_duplicates(["steamid", "htick", "victim_h"])   # one hurt -> one bullet
        idx = m["bid"].to_numpy()
        b.loc[idx, "hit"] = True
        b.loc[idx, "hitgroup"] = m["hitgroup"].to_numpy()
        b.loc[idx, "victim"] = m["victim_h"].to_numpy()

    # candidate targets: alive enemies at the same tick
    pos = ticks[ticks["tick"].isin(set(b["tick"]))][["tick", "steamid", "X", "Y", "Z", "team_num", "is_alive", "ducking"]]
    pos = pos[pos["is_alive"].astype(bool)].rename(columns={"steamid": "target", "team_num": "tteam", "ducking": "tduck"})
    c = b[["bid", "tick", "steamid", "team_num", "ox", "oy", "oz", "pitch", "yaw", "victim"]].merge(pos, on="tick")
    c = c[(c["target"] != c["steamid"]) & (c["tteam"] != c["team_num"])]
    if c.empty:
        return empty
    eye = np.where(c["tduck"].astype(bool), EYE_DUCK, EYE_STAND)
    dx, dy = c["X"].to_numpy() - c["ox"].to_numpy(), c["Y"].to_numpy() - c["oy"].to_numpy()
    dxy = np.hypot(dx, dy)
    chest = c["Z"].to_numpy() + 0.72 * eye
    p_r, y_r = np.radians(c["pitch"].to_numpy()), np.radians(c["yaw"].to_numpy())
    v = np.stack([np.cos(p_r) * np.cos(y_r), np.cos(p_r) * np.sin(y_r), -np.sin(p_r)], 1)
    w = np.stack([dx, dy, chest - c["oz"].to_numpy()], 1)
    wn = w / np.maximum(np.linalg.norm(w, axis=1, keepdims=True), 1e-6)
    c["err"] = np.degrees(np.arccos(np.clip((v * wn).sum(1), -1, 1)))
    c["dist"] = dxy
    bear = np.degrees(np.arctan2(dy, dx))
    dyaw = (c["yaw"].to_numpy() - bear + 180) % 360 - 180
    c["h_off"] = dxy * np.tan(np.radians(np.clip(dyaw, -80, 80)))
    height = c["oz"].to_numpy() - dxy * np.tan(p_r) - c["Z"].to_numpy()
    c["v_off"] = np.where(c["tduck"].astype(bool), height * EYE_STAND / EYE_DUCK, height)   # crouch -> standing scale
    c["prio"] = np.where(c["target"] == c["victim"], -1.0, c["err"])
    c = c.sort_values("prio").drop_duplicates("bid")
    c = c[(c["prio"] < 0) | (c["err"] <= MAX_AIM_ERR)]
    b = b.merge(c[["bid", "target", "dist", "h_off", "v_off", "err"]], on="bid", how="left")

    # movement state at each bullet
    mx = np.array([_maxspeed(wp, bool(s) if pd.notna(s) else False) for wp, s in zip(b["weapon"], b["is_scoped"])])
    b["speed_ratio"] = (b["speed"] / mx).astype(float)
    b["airborne"] = b["is_airborne"].fillna(False).astype(bool)
    b["ducking"] = b["ducking"].fillna(False).astype(bool)
    b["wclass"] = b["weapon"].map(weapon_class)
    b["moving"] = b["speed_ratio"] > b["wclass"].map(moving_ratio)

    # bursts
    gap = BURST_GAP_S * tickrate
    new = (b["steamid"] != b["steamid"].shift()) | (b["tick"] - b["tick"].shift() > gap) | (b["weapon"] != b["weapon"].shift())
    b["burst"] = new.cumsum().astype(int)
    b["idx"] = b.groupby("burst").cumcount() + 1
    engaged = b["target"].notna().groupby(b["burst"]).transform("any")
    b = b[engaged].reset_index(drop=True)
    if b.empty:
        return empty

    kills = pd.DataFrame(columns=["tick", "attacker_steamid", "headshot"])
    if deaths is not None and len(deaths):
        kills = deaths[deaths["attacker_steamid"].notna() & (deaths["attacker_steamid"] != deaths["user_steamid"])]
    own_deaths = {}
    if deaths is not None and len(deaths):
        for s_, g_ in deaths.groupby("user_steamid"):
            own_deaths[s_] = g_["tick"].to_numpy()
    # plain arrays per player: slicing numpy inside the burst loop is far cheaper than slicing frames
    has_yaw = "yaw" in ticks.columns
    tick_cols = ["steamid", "tick", "X", "Y", "speed"] + (["yaw"] if has_yaw else [])
    per_player = {}
    for sid, g in ticks[tick_cols].groupby("steamid", sort=False):
        g = g.sort_values("tick")
        per_player[sid] = (
            g["tick"].to_numpy(dtype="int64"),
            g["speed"].to_numpy(dtype=float),
            g["X"].to_numpy(dtype=float),
            g["Y"].to_numpy(dtype=float),
            g["yaw"].to_numpy(dtype=float) if has_yaw else None,
        )
    spotted_trans = {}
    if spotted is not None and not spotted.empty and "spotted" in spotted.columns:
        sp_df = spotted[["tick", "steamid", "spotted"]].copy()
        sp_df["steamid"] = map_unique(sp_df["steamid"], norm_steamid)
        sp_df = sp_df.dropna(subset=["steamid"]).sort_values(["steamid", "tick"])
        for s_, g_ in sp_df.groupby("steamid", sort=False):
            arr_s = g_["spotted"].fillna(False).astype(bool).to_numpy()
            arr_t = g_["tick"].to_numpy(dtype="int64")
            if len(arr_t) > 1:
                idx_tr = np.flatnonzero(arr_s[1:] & ~arr_s[:-1]) + 1
                if len(idx_tr):
                    spotted_trans[s_] = arr_t[idx_tr]

    kills_by = {}
    if len(kills):
        hs = kills["headshot"] if "headshot" in kills else pd.Series(np.nan, index=kills.index)
        for s_, g_ in pd.DataFrame({"a": kills["attacker_steamid"], "t": kills["tick"], "h": hs}).groupby("a", sort=False):
            kills_by[s_] = (g_["t"].to_numpy(), g_["h"].to_numpy(dtype=object))

    b_tick = b["tick"].to_numpy(dtype="int64")
    b_sid = b["steamid"].to_numpy()
    b_weapon = b["weapon"].to_numpy()
    b_wclass = b["wclass"].to_numpy()
    b_burst = b["burst"].to_numpy(dtype="int64")
    b_target = b["target"].to_numpy()
    b_dist = b["dist"].to_numpy(dtype=float)
    b_hit = b["hit"].to_numpy(dtype=bool)
    b_idx = b["idx"].to_numpy(dtype="int64")
    b_sr = b["speed_ratio"].to_numpy(dtype=float)
    b_mov = b["moving"].to_numpy(dtype=bool)
    b_air = b["airborne"].to_numpy(dtype=bool)
    b_duck = b["ducking"].to_numpy(dtype=bool)
    b_scoped = b["is_scoped"].to_numpy()
    b_yaw = b["yaw"].to_numpy(dtype=float)
    b_err = b["err"].to_numpy(dtype=float)

    splits = np.flatnonzero(b_burst[1:] != b_burst[:-1]) + 1
    starts = np.r_[0, splits]
    ends = np.r_[splits, len(b)]

    ttd_lo_ticks = int(1.5 * tickrate)
    pre_lo_ticks = int(1.0 * tickrate)
    pre_hi_ticks = max(1, int(0.08 * tickrate))
    pre_fallback_ticks = int(0.25 * tickrate)
    pre_win_ticks = PRE_WINDOW_S * tickrate

    rows = []
    for s_i, e_i in zip(starts, ends):
        sid = b_sid[s_i]
        w = b_weapon[s_i]
        wc = b_wclass[s_i]
        bid = int(b_burst[s_i])
        t0 = int(b_tick[s_i])
        t1 = int(b_tick[e_i - 1])

        # modal non-null target
        tgts = b_target[s_i:e_i]
        target = None
        if e_i - s_i == 1:
            t_v = tgts[0]
            target = None if pd.isna(t_v) else t_v
        else:
            counts = {}
            for tv in tgts:
                if tv is not None and not (isinstance(tv, float) and np.isnan(tv)):
                    counts[tv] = counts.get(tv, 0) + 1
            if counts:
                target = max(counts, key=counts.get)

        hit_slice = b_hit[s_i:e_i]
        hit_pos = np.flatnonzero(hit_slice)
        first_hit_n = int(b_idx[s_i + hit_pos[0]]) if len(hit_pos) else None
        first_hit_tick = int(b_tick[s_i + hit_pos[0]]) if len(hit_pos) else None

        kt, kh = kills_by.get(sid, (None, None))
        sel = np.flatnonzero((kt >= t0) & (kt <= t1 + 2)) if kt is not None else ()
        killed = len(sel) > 0
        if killed:
            kill_tick = int(kt[sel[0]])
            shots_to_kill = int((b_tick[s_i:e_i] <= kill_tick).sum())
            hs_val = kh[sel[0]]
            hs_kill = bool(hs_val) if pd.notna(hs_val) else False
        else:
            shots_to_kill = None
            hs_kill = False

        dd = own_deaths.get(sid)
        died = bool(dd is not None and ((dd >= t0) & (dd <= t1 + tickrate)).any())

        scoped_val = b_scoped[s_i]
        mxs = _maxspeed(w, bool(scoped_val) if pd.notna(scoped_val) else False)
        acc = moving_ratio(wc)

        # pre-shot movement (1 s before the first bullet)
        stop_ms = reversals = pre_max = pre_path = None
        pp = per_player.get(sid)
        if pp is not None:
            ticks_arr, spd_all, x_all, y_all, _ = pp
            i1 = int(np.searchsorted(ticks_arr, t0, side="right"))
            i0 = int(np.searchsorted(ticks_arr, t0 - pre_win_ticks, side="left"))
            if i1 - i0 > 4:
                spd = spd_all[i0:i1]
                pre_max = float(np.nanmax(spd) / mxs) if np.isfinite(spd).any() else None
                x, y = x_all[i0:i1], y_all[i0:i1]
                stepd = np.hypot(np.diff(x), np.diff(y))
                stepd = stepd[stepd < 40]
                pre_path = float(stepd.sum())
                yr = np.radians(b_yaw[s_i])
                lat = (-np.sin(yr) * np.diff(x) + np.cos(yr) * np.diff(y)) * tickrate
                sgn = np.sign(np.where(np.abs(lat) > 80, lat, 0))
                sgn = sgn[sgn != 0]
                reversals = int((np.diff(sgn) != 0).sum()) if len(sgn) > 1 else 0
                fast = np.where(spd > acc * mxs)[0]
                if not (b_sr[s_i] > acc) and len(fast):
                    stop_ms = round(1000 * (t0 - int(ticks_arr[i0 + fast[-1]])) / tickrate)

        # Time-to-Damage (TTD) & Pre-aim error
        ttd_ms = pre_aim_deg = None
        first_err_deg = round(float(b_err[s_i]), 2) if np.isfinite(b_err[s_i]) else None
        st_arr = spotted_trans.get(target) if target is not None else None
        if st_arr is not None and first_hit_tick is not None:
            p_ttd = int(np.searchsorted(st_arr, first_hit_tick, side="right")) - 1
            if p_ttd >= 0 and st_arr[p_ttd] >= t0 - ttd_lo_ticks:
                dt_ms = 1000.0 * (first_hit_tick - int(st_arr[p_ttd])) / tickrate
                if 50.0 <= dt_ms <= 1500.0:
                    ttd_ms = round(dt_ms)
        if target is not None and pp is not None and pp[4] is not None:
            tp = per_player.get(target)
            if tp is not None:
                t_ref = t0 - pre_fallback_ticks
                if st_arr is not None:
                    p_pre = int(np.searchsorted(st_arr, t0 - pre_hi_ticks, side="right")) - 1
                    if p_pre >= 0 and st_arr[p_pre] >= t0 - pre_lo_ticks:
                        t_ref = int(st_arr[p_pre])
                si = int(np.searchsorted(pp[0], t_ref, side="right")) - 1
                ti = int(np.searchsorted(tp[0], t_ref, side="right")) - 1
                if si >= 0 and ti >= 0 and abs(int(pp[0][si]) - t_ref) <= 8 and abs(int(tp[0][ti]) - t_ref) <= 8:
                    dx_p = tp[2][ti] - pp[2][si]
                    dy_p = tp[3][ti] - pp[3][si]
                    syaw_v = pp[4][si]
                    if abs(dx_p) + abs(dy_p) > 1e-3 and np.isfinite(syaw_v):
                        bear_p = np.degrees(np.arctan2(dy_p, dx_p))
                        ang = abs((syaw_v - bear_p + 180.0) % 360.0 - 180.0)
                        if ang <= 90.0:
                            pre_aim_deg = round(float(ang), 1)

        sr_0 = b_sr[s_i]
        if sr_0 > acc:
            peek = "moving"
        elif reversals is not None and reversals >= 2:
            peek = "jiggle"
        elif pre_max is not None and pre_max >= 0.8 and (pre_path or 0) > 90:
            peek = "wide"
        elif stop_ms is not None and stop_ms <= 300:
            peek = "counter"
        else:
            peek = "holding"

        d_slice = b_dist[s_i:e_i]
        d_fin = d_slice[np.isfinite(d_slice)]
        dist_med = float(np.median(d_fin)) if len(d_fin) else None
        spray_slice = b_mov[s_i + 2:e_i] if (e_i - s_i) >= 3 else ()

        rows.append({
            "tick": t0, "steamid": sid, "weapon": w, "wclass": wc, "burst": bid, "target": target,
            "dist": dist_med,
            "shots": int(e_i - s_i), "hits": int(len(hit_pos)), "first_hit_n": first_hit_n, "killed": killed,
            "shots_to_kill": shots_to_kill, "hs_kill": hs_kill, "died": died,
            "first_speed_ratio": None if np.isnan(sr_0) else round(float(sr_0), 3),
            "first_moving": bool(b_mov[s_i]), "first_airborne": bool(b_air[s_i]),
            "spray_moving": round(float(np.mean(spray_slice)), 3) if len(spray_slice) else None,
            "crouch_spray": bool((not b_duck[s_i]) and (e_i - s_i > 1) and bool(b_duck[s_i + 1:e_i].any())),
            "stop_ms": stop_ms, "peek": peek, "reversals": reversals,
            "pre_max_ratio": None if pre_max is None else round(pre_max, 3),
            "pre_path": None if pre_path is None else round(pre_path, 1),
            "ttd_ms": ttd_ms, "pre_aim_deg": pre_aim_deg, "first_err_deg": first_err_deg,
        })
    bursts = pd.DataFrame(rows, columns=BURST_COLS)
    b["dist"] = b["dist"].astype(float).round(0)
    b["h_off"] = b["h_off"].astype(float).round(1)
    b["v_off"] = b["v_off"].astype(float).round(1)
    b["err"] = b["err"].astype(float).round(2)
    b["speed_ratio"] = b["speed_ratio"].round(3)
    return b[BULLET_COLS].reset_index(drop=True), bursts


SPRAY_BUCKETS = [(1, 1, "1"), (2, 3, "2-3"), (4, 6, "4-6"), (7, 10, "7-10"), (11, 999, "11+")]
HITGROUPS = ["head", "neck", "chest", "stomach", "left_arm", "right_arm", "left_leg", "right_leg", "generic"]
PEEKS = {
    "counter": ("Short peek, stopped and shot within 0.3s", "小幅拉出、停下 0.3 秒內開槍"),
    "holding": ("Holding an angle (already still)", "架點（原本就靜止）"),
    "wide": ("Wide swing, then stopped", "大拉後停下開槍"),
    "jiggle": ("Jiggle / shoulder peek", "左右晃身（jiggle）"),
    "moving": ("Shot while still moving", "移動中開槍"),
}


HEADLINE = ["accuracy", "hs_hit_share", "first_bullet_height", "head_level_pct", "first_moving_pct", "spray_moving_pct",
            "crouch_spray_pct", "stop_ms_median", "jumps_per_round", "first_bullet_hit_pct", "first_airborne_pct",
            "ttd_ms_median", "pre_aim_deg_median"]


def summarize(bullets: pd.DataFrame, bursts: pd.DataFrame, footsteps: int = 0, jumps: int = 0, rounds: int = 0,
              lobby: dict | None = None, light: bool = False) -> dict:
    """Aim + movement summary for one player, overall and split by weapon class (rifle / sniper / pistol / smg).

    light=True computes only the HEADLINE numbers (for lobby averages)."""
    out = _summary(bullets, bursts, footsteps, jumps, rounds, lobby, light)
    classes = {}
    if len(bursts) and "wclass" in bursts:
        for wc in MAIN_CLASSES:
            ub = bursts[bursts["wclass"] == wc]
            if len(ub) >= 3:
                classes[wc] = _summary(bullets[bullets["wclass"] == wc], ub, footsteps, jumps, rounds, light=light)
        n = len(bursts)
        out["weapon_mix"] = [{"wclass": wc, "fights": int((bursts["wclass"] == wc).sum()),
                              "share": round(float((bursts["wclass"] == wc).mean()), 3)} for wc in MAIN_CLASSES if (bursts["wclass"] == wc).any()]
        # role from primary-weapon fights only: every AWPer also fights with pistols on ecos and when the AWP is empty
        prim = bursts[bursts["wclass"].isin(["rifle", "sniper", "smg", "shotgun"])]
        sn = float((prim["wclass"] == "sniper").mean()) if len(prim) else 0
        out["sniper_share"] = round(sn, 3)
        out["weapon_role"] = "awper" if sn >= 0.4 else "hybrid" if sn >= 0.15 else "rifler"
    out["classes"] = classes
    return out


_NUMS_BULLETS = ["idx", "dist", "h_off", "v_off", "speed_ratio"]
_BOOLS_BULLETS = ["hit", "moving", "airborne", "ducking"]
_NUMS_BURSTS = ["shots", "hits", "first_hit_n", "shots_to_kill", "stop_ms", "spray_moving", "dist",
                "ttd_ms", "pre_aim_deg", "first_err_deg"]
_BOOLS_BURSTS = ["killed", "hs_kill", "first_moving", "first_airborne", "crouch_spray"]


def _typed(bullets: pd.DataFrame, bursts: pd.DataFrame):
    """Copies with numeric / boolean columns converted once (frames already converted are returned as they are)."""
    out = []
    for df, nums, bools in ((bullets, _NUMS_BULLETS, _BOOLS_BULLETS), (bursts, _NUMS_BURSTS, _BOOLS_BURSTS)):
        if df.attrs.get("typed"):
            out.append(df)
            continue
        df = df.copy()
        for c in nums:
            if c in df:
                df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
        for c in bools:
            if c in df:
                df[c] = df[c].astype("boolean").fillna(False).astype(bool)
        df.attrs["typed"] = True
        out.append(df)
    return out[0], out[1]


def _headline(out: dict, bullets: pd.DataFrame, bursts: pd.DataFrame, jumps: int, rounds: int) -> dict:
    """Only the HEADLINE numbers (same definitions as _summary); used for lobby averages."""
    tb = bullets[bullets["dist"].notna()]
    hits = bullets[bullets["hit"]]
    head = int((hits["hitgroup"] == "head").sum()) if len(hits) else 0
    out["accuracy"] = round(100 * float(tb["hit"].mean()), 1) if len(tb) else None
    out["hs_hit_share"] = round(100 * float(head / max(len(hits), 1)), 1)
    pl = tb[tb["dist"].between(150, 3500)]
    first = pl[pl["idx"] == 1]
    if len(first):
        out["first_bullet_height"] = round(float(first["v_off"].median()), 1)
        out["head_level_pct"] = round(100 * float(first["v_off"].between(55, 75).mean()), 1)
    stops = bursts["stop_ms"].dropna()
    out["stop_ms_median"] = round(float(stops.median())) if len(stops) else None
    out["first_moving_pct"] = round(100 * float(bursts["first_moving"].mean()), 1)
    out["first_bullet_hit_pct"] = round(100 * float((bursts["first_hit_n"] == 1).mean()), 1)
    out["first_airborne_pct"] = round(100 * float(bursts["first_airborne"].mean()), 1)
    sm = bursts["spray_moving"].dropna()
    out["spray_moving_pct"] = round(100 * float(sm.mean()), 1) if len(sm) else None
    long = bursts[bursts["shots"] >= 3]
    out["crouch_spray_pct"] = round(100 * float(long["crouch_spray"].mean()), 1) if len(long) else None
    out["jumps_per_round"] = round(jumps / rounds, 2) if rounds else None
    ttds = bursts["ttd_ms"].dropna() if "ttd_ms" in bursts else pd.Series(dtype=float)
    out["ttd_ms_median"] = round(float(ttds.median())) if len(ttds) else None
    pas = bursts["pre_aim_deg"].dropna() if "pre_aim_deg" in bursts else pd.Series(dtype=float)
    out["pre_aim_deg_median"] = round(float(pas.median()), 1) if len(pas) else None
    return out


def _summary(bullets: pd.DataFrame, bursts: pd.DataFrame, footsteps: int = 0, jumps: int = 0, rounds: int = 0,
             lobby: dict | None = None, light: bool = False) -> dict:
    out = {"bullets": int(len(bullets)), "engagements": int(len(bursts))}
    if bullets.empty or bursts.empty:
        return out
    bullets, bursts = _typed(bullets, bursts)
    if light:
        return _headline(out, bullets, bursts, jumps, rounds)
    tb = bullets[bullets["dist"].notna()]          # aimed at an enemy
    hit = tb["hit"].astype(bool)
    # hitgroups
    hg = bullets[bullets["hit"].astype(bool)]["hitgroup"].fillna("generic").value_counts()
    out["hitgroups"] = [{"group": g, "hits": int(hg.get(g, 0)), "share": round(float(hg.get(g, 0) / max(hg.sum(), 1)), 3)}
                        for g in HITGROUPS if hg.get(g, 0)]
    # accuracy by bullet index in the spray
    acc = []
    for lo, hi, lab in SPRAY_BUCKETS:
        m = tb[(tb["idx"] >= lo) & (tb["idx"] <= hi)]
        if len(m):
            acc.append({"bucket": lab, "bullets": int(len(m)), "hit_pct": round(100 * float(m["hit"].astype(bool).mean()), 1),
                        "moving_pct": round(100 * float(m["moving"].astype(bool).mean()), 1)})
    out["accuracy_by_bullet"] = acc
    out["accuracy"] = round(100 * float(hit.mean()), 1) if len(tb) else None
    out["hs_hit_share"] = round(100 * float(hg.get("head", 0) / max(hg.sum(), 1)), 1)
    # placement: first bullet (and all bullets, sampled) offsets
    pl = tb[tb["dist"].between(150, 3500)]
    first = pl[pl["idx"] == 1]
    out["placement_first"] = first[["h_off", "v_off", "hit", "hitgroup", "wclass"]].tail(400).to_dict("records")
    out["placement_spray"] = pl[pl["idx"] > 1][["h_off", "v_off", "hit", "idx", "wclass"]].tail(600).to_dict("records")
    if len(first):
        out["first_bullet_height"] = round(float(first["v_off"].median()), 1)        # 64 = eye/head level
        out["first_bullet_h_err"] = round(float(first["h_off"].abs().median()), 1)
        out["head_level_pct"] = round(100 * float(first["v_off"].between(55, 75).mean()), 1)
        out["too_low_pct"] = round(100 * float((first["v_off"] < 45).mean()), 1)
    # shots to hit / kill per weapon class
    sw = []
    for wc, g in bursts.groupby("wclass"):
        fh = g["first_hit_n"].dropna()
        sk = g["shots_to_kill"].dropna()
        sw.append({"wclass": wc, "engagements": int(len(g)), "hit_any_pct": round(100 * float(g["first_hit_n"].notna().mean()), 1),
                   "shots_to_first_hit": round(float(fh.mean()), 2) if len(fh) else None,
                   "first_bullet_hit_pct": round(100 * float((g["first_hit_n"] == 1).mean()), 1),
                   "kills": int(g["killed"].sum()), "shots_to_kill": round(float(sk.mean()), 2) if len(sk) else None,
                   "hs_kill_pct": round(100 * float(g[g["killed"]]["hs_kill"].mean()), 1) if g["killed"].any() else None})
    sw.sort(key=lambda r: -r["engagements"])
    out["by_weapon"] = sw
    dist_fh = bursts["first_hit_n"].dropna().clip(upper=10).astype(int).value_counts().sort_index()
    out["first_hit_hist"] = [{"n": ("10+" if int(k) == 10 else str(int(k))), "count": int(v)} for k, v in dist_fh.items()]
    no_hit = int(bursts["first_hit_n"].isna().sum())
    out["no_hit_engagements"] = no_hit
    # movement
    pk = bursts["peek"].value_counts()
    out["peeks"] = [{"key": k, "label": PEEKS[k][0], "label_zh": PEEKS[k][1], "count": int(pk.get(k, 0)),
                     "share": round(float(pk.get(k, 0) / len(bursts)), 3),
                     "first_hit_pct": round(100 * float((bursts[bursts["peek"] == k]["first_hit_n"] == 1).mean()), 1) if pk.get(k, 0) else None,
                     "kill_pct": round(100 * float(bursts[bursts["peek"] == k]["killed"].mean()), 1) if pk.get(k, 0) else None}
                    for k in PEEKS]
    stops = bursts["stop_ms"].dropna()
    out["stop_ms_median"] = round(float(stops.median())) if len(stops) else None
    out["stop_ms_hist"] = [{"bucket": lab, "count": int(((stops >= lo) & (stops < hi)).sum())}
                           for lo, hi, lab in ((0, 100, "<100ms"), (100, 200, "100-200"), (200, 300, "200-300"),
                                               (300, 600, "300-600"), (600, 99999, "600+"))] if len(stops) else []
    out["first_moving_pct"] = round(100 * float(bursts["first_moving"].mean()), 1)
    out["first_bullet_hit_pct"] = round(100 * float((bursts["first_hit_n"] == 1).mean()), 1)
    out["first_airborne_pct"] = round(100 * float(bursts["first_airborne"].mean()), 1)
    sm = bursts["spray_moving"].dropna()
    out["spray_moving_pct"] = round(100 * float(sm.mean()), 1) if len(sm) else None
    long = bursts[bursts["shots"] >= 3]
    out["crouch_spray_pct"] = round(100 * float(long["crouch_spray"].mean()), 1) if len(long) else None
    out["jumps_per_round"] = round(jumps / rounds, 2) if rounds else None
    ttds = bursts["ttd_ms"].dropna() if "ttd_ms" in bursts else pd.Series(dtype=float)
    out["ttd_ms_median"] = round(float(ttds.median())) if len(ttds) else None
    out["ttd_hist"] = [{"bucket": lab, "count": int(((ttds >= lo) & (ttds < hi)).sum())}
                       for lo, hi, lab in ((0, 300, "<300ms"), (300, 450, "300-450"), (450, 600, "450-600"),
                                           (600, 800, "600-800"), (800, 99999, "800+"))] if len(ttds) else []
    pas = bursts["pre_aim_deg"].dropna() if "pre_aim_deg" in bursts else pd.Series(dtype=float)
    out["pre_aim_deg_median"] = round(float(pas.median()), 1) if len(pas) else None
    out["pre_aim_hist"] = [{"bucket": lab, "count": int(((pas >= lo) & (pas < hi)).sum())}
                           for lo, hi, lab in ((0, 5, "<5°"), (5, 10, "5-10°"), (10, 15, "10-15°"),
                                               (15, 25, "15-25°"), (25, 360, "25°+"))] if len(pas) else []
    if "first_err_deg" in bursts:
        fe = bursts["first_err_deg"].dropna()
        out["first_err_deg_median"] = round(float(fe.median()), 1) if len(fe) else None
    # per-weapon spray recoil drift (bullets 1..10)
    recoil_weapons = ("ak47", "m4a1", "m4a1_silencer", "galilar", "famas", "aug", "sg556", "mp9", "mac10", "mp7")
    drift_list = []
    for wp in recoil_weapons:
        wg = pl[pl["weapon"] == wp] if "weapon" in pl.columns else pl.iloc[0:0]
        if len(wg) < 15 or int((wg["idx"] >= 3).sum()) < 5:
            continue
        pts = []
        for idx_n in range(1, 11):
            sub_b = wg[wg["idx"] == idx_n]
            if len(sub_b) < 2:
                continue
            pts.append({
                "idx": idx_n,
                "h_off": round(float(sub_b["h_off"].median()), 1),
                "v_off": round(float(sub_b["v_off"].median()), 1),
                "hit_pct": round(100.0 * float(sub_b["hit"].astype(bool).mean()), 1),
                "count": int(len(sub_b)),
            })
        mid_b = wg[wg["idx"].between(4, 8)]
        msg_en = msg_zh = None
        if len(mid_b) >= 4:
            vh = float(mid_b["v_off"].median())
            hh = float(mid_b["h_off"].median())
            if vh < 44:
                msg_en = f"Bullets 4–8 pull down a bit too low (median height {vh:.0f} vs 52–60 upper chest/head)."
                msg_zh = f"第 4–8 發壓槍稍微偏低（中位數高度 {vh:.0f}，理想胸口以上約 52–60）。"
            elif vh > 67:
                msg_en = f"Bullets 4–8 climb slightly over the head ({vh:.0f}); pull down slightly more mid-spray."
                msg_zh = f"第 4–8 發控槍稍高過頭線（高度 {vh:.0f}），掃射中段需要多往下壓。"
            elif abs(hh) >= 7:
                dir_en = "right" if hh > 0 else "left"
                dir_zh = "右" if hh > 0 else "左"
                msg_en = f"Good vertical height; bullets 4–8 drift {abs(hh):.1f}u {dir_en}."
                msg_zh = f"垂直壓槍穩，但第 4–8 發橫向偏{dir_zh}約 {abs(hh):.1f} 單位。"
            else:
                msg_en = f"Clean spray control on bullets 4–8 (height {vh:.0f}, drift {hh:+.1f}u)."
                msg_zh = f"第 4–8 發控槍相當集中（高度 {vh:.0f}、橫移 {hh:+.1f}）。"
        drift_list.append({
            "weapon": wp, "bullets": int(len(wg)), "points": pts,
            "summary_en": msg_en, "summary_zh": msg_zh,
        })
    out["recoil_drift"] = drift_list[:4]
    if lobby:
        out["lobby"] = lobby
    return out


def match_aim(p):
    """Bullets / bursts of live rounds only (no warmup, no shots after the round was decided) + movement counts."""
    from .rounds import assign_rounds
    tr = p.data.tickrate
    b, u = getattr(p.data, "bullets", None), getattr(p.data, "bursts", None)
    if b is None or u is None or b.empty or u.empty:
        b, u = pd.DataFrame(columns=BULLET_COLS + ["round"]), pd.DataFrame(columns=BURST_COLS + ["round", "t"])
    else:
        u = assign_rounds(u, p.rounds, tr)
        u = u[~u["after_end"]].drop(columns=["_fe", "_end", "after_end"])
        u["t"] = u["t"].round(2)
        b = b[b["burst"].isin(set(u["burst"]))].merge(u[["burst", "round"]], on="burst")
    mv = []
    for ev, col in (("player_jump", "jumps"),):
        e = assign_rounds(p.data.event(ev), p.rounds, tr)
        if len(e) and "user_steamid" in e:
            e = e[~e["after_end"] & (e["t"] >= 0)]
            mv.append(e.groupby("user_steamid").size().rename(col))
    movement = pd.concat(mv, axis=1).fillna(0).astype(int) if mv else pd.DataFrame(columns=["jumps"])
    movement["footsteps"] = 0        # PW demos log footsteps on jump ticks only, so they are not used
    movement.index.name = "steamid"
    return b, u, movement.reset_index()


def player_summary(p, steamid: str, cache=None) -> dict:
    b, u, mv = cache or match_aim(p)
    if len(b) and len(u):
        b, u = _typed(b, u)            # convert once, not once per player
    rounds = int(len(p.rounds))
    def one(sid, light=False):
        m = mv[mv["steamid"] == sid]
        bs, us = b[b["steamid"] == sid], u[u["steamid"] == sid]
        bs.attrs, us.attrs = dict(b.attrs), dict(u.attrs)
        return summarize(bs, us, int(m["footsteps"].sum()) if len(m) else 0, int(m["jumps"].sum()) if len(m) else 0,
                         rounds, light=light)
    out = one(steamid)
    # lobby averages of the headline numbers (all players in this match), overall and per weapon class
    lob = {"all": {k: [] for k in HEADLINE}}
    for sid in sorted(set(u["steamid"])):
        s = one(sid, light=True)
        for scope, src in [("all", s)] + list(s.get("classes", {}).items()):
            d = lob.setdefault(scope, {k: [] for k in HEADLINE})
            for k in HEADLINE:
                if src.get(k) is not None:
                    d[k].append(src[k])
    avg = lambda d: {k: round(float(np.mean(v)), 1) for k, v in d.items() if v}
    out["lobby"] = avg(lob["all"])
    for wc, c in out.get("classes", {}).items():
        if wc in lob:
            c["lobby"] = avg(lob[wc])
    return out


def all_players_summary(p, cache=None) -> dict[str, dict]:
    """Compute aim + lobby summaries for every player in the match in one pass."""
    b, u, mv = cache or match_aim(p)
    if len(b) and len(u):
        b, u = _typed(b, u)
    rounds = int(len(p.rounds))
    sids = sorted(set(p.teams["steamid"]) | set(u["steamid"])) if len(p.teams) else sorted(set(u["steamid"]))
    b_by = {s: g for s, g in b.groupby("steamid", sort=False)} if len(b) else {}
    u_by = {s: g for s, g in u.groupby("steamid", sort=False)} if len(u) else {}
    mv_by = {s: g for s, g in mv.groupby("steamid", sort=False)} if len(mv) else {}
    empty_b, empty_u = b.iloc[0:0], u.iloc[0:0]
    raw = {}
    lob = {"all": {k: [] for k in HEADLINE}}
    for sid in sids:
        m = mv_by.get(sid)
        bs = b_by.get(sid, empty_b)
        us = u_by.get(sid, empty_u)
        bs.attrs, us.attrs = dict(b.attrs), dict(u.attrs)
        s = summarize(bs, us, int(m["footsteps"].sum()) if m is not None and len(m) else 0,
                      int(m["jumps"].sum()) if m is not None and len(m) else 0, rounds, light=False)
        raw[sid] = s
        if len(us):
            for scope, src in [("all", s)] + list(s.get("classes", {}).items()):
                d = lob.setdefault(scope, {k: [] for k in HEADLINE})
                for k in HEADLINE:
                    if src.get(k) is not None:
                        d[k].append(src[k])
    avg = lambda d: {k: round(float(np.mean(v)), 1) for k, v in d.items() if v}
    lob_all = avg(lob["all"])
    for sid, s in raw.items():
        s["lobby"] = lob_all
        for wc, c in s.get("classes", {}).items():
            if wc in lob:
                c["lobby"] = avg(lob[wc])
    return raw

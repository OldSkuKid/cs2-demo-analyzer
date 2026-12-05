"""Per-round habits: where every player is over time, what role they played, what utility they threw where.

positions      one row per player per second of each live round (alive only): t, x, y, place
player_rounds  one row per player per round: side, won, kills, died, opening, role, buy, post-plant spot, rotation
utility        one row per grenade: throw time, throw place, landing x/y and landing place

Roles are inferred from movement, because demos have no calls:
  T   entry   took the round's first duel (opening kill/death or first contact)
      lurk    alone: far from every teammate for most of 10-45 s
      support everything else (follows the pack, trades, flashes)
  CT  aggressive  took the first contact of the round / opening duel
      rotate      settled on a spot, then left it (> 1200 units) before the bomb was planted
      retake      the same, but he left after the plant
      anchor      stayed in his area
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .context import place_at

POS_STEP_S = 1.0
TYPES = {"smokegrenade_detonate": "smoke", "flashbang_detonate": "flash", "hegrenade_detonate": "he", "inferno_startburn": "molotov"}


def _round_frames(p):
    from .rounds import assign_rounds
    fr = p.data.get_frames() if hasattr(p.data, "get_frames") else None
    if fr is None or fr.empty:
        return pd.DataFrame(columns=["round", "t", "steamid", "X", "Y", "is_alive"])
    tr = p.data.tickrate
    step = int(round(POS_STEP_S * tr))
    f = fr[fr["tick"] % step == 0][["tick", "steamid", "X", "Y", "is_alive"]]
    f = assign_rounds(f, p.rounds, tr)
    f = f[(f["t"] >= 0) & ~f["after_end"]]
    return f


def positions(p) -> pd.DataFrame:
    f = _round_frames(p)
    if f.empty:
        return pd.DataFrame(columns=["round", "t", "steamid", "side", "x", "y", "place"])
    f = f[f["is_alive"].astype(bool)]
    side = {(int(r), s): sd for r, s, sd in zip(p.teams["round"], p.teams["steamid"], p.teams["side"])}
    grid = getattr(p.data, "place_grid", None) or {}
    out = pd.DataFrame({
        "round": f["round"].astype(int), "t": f["t"].round(0).astype(int), "steamid": f["steamid"].astype(object),
        "x": f["X"].astype(float).round(0), "y": f["Y"].astype(float).round(0)})
    out["side"] = [side.get((r, s)) for r, s in zip(out["round"], out["steamid"])]
    cache = {}
    pl = []
    for x, y in zip(out["x"], out["y"]):
        k = (int(x // 64), int(y // 64))
        if k not in cache:
            cache[k] = place_at(grid, x, y)
        pl.append(cache[k])
    out["place"] = pl
    return out.dropna(subset=["side"]).drop_duplicates(["round", "t", "steamid"]).reset_index(drop=True)


def utility_throws(p) -> pd.DataFrame:
    """Each grenade: who, when thrown, from where, where it landed (plus internal tick/entityid for enrichment)."""
    from .rounds import assign_rounds
    tr = p.data.tickrate
    grid = getattr(p.data, "place_grid", None) or {}
    fr = p.data.get_frames() if hasattr(p.data, "get_frames") else None
    fr_by = {}
    if fr is not None and not fr.empty:
        f_live = fr[fr["is_alive"].astype(bool)][["tick", "steamid", "X", "Y"]].sort_values("tick")
        for s_, g_ in f_live.groupby("steamid", sort=False):
            fr_by[s_] = (g_["tick"].to_numpy(dtype="int64"), g_["X"].to_numpy(dtype=float), g_["Y"].to_numpy(dtype=float))
    rows = []
    thr = p.utility[~p.utility["after_end"]] if len(p.utility) else p.utility
    fires = assign_rounds(p.data.event("weapon_fire"), p.rounds, tr)
    for ev, typ in TYPES.items():
        e = p.data.event(ev)
        if e is None or e.empty or "x" not in e.columns:
            continue
        e = assign_rounds(e, p.rounds, tr)
        e = e[~e["after_end"]]
        for _, g in e.iterrows():
            sid = g.get("user_steamid")
            if sid is None or pd.isna(sid):
                continue
            # matching throw: last throw of that type by that player before landing (within 15 s)
            cand = thr[(thr["steamid"] == sid) & (thr["type"] == typ) & (thr["tick"] <= g["tick"]) & (thr["tick"] >= g["tick"] - 15 * tr)] if len(thr) else thr
            throw_t = float(cand["t"].iloc[-1]) if len(cand) else float(g["t"])
            throw_tick = int(cand["tick"].iloc[-1]) if len(cand) else int(g["tick"])
            tp = None
            if len(fires) and "user_last_place_name" in fires:
                fm = fires[(fires["user_steamid"] == sid) & (fires["tick"] == throw_tick)]
                if len(fm):
                    tp = fm["user_last_place_name"].iloc[0]
            tx = ty = None
            pf = fr_by.get(sid)
            if pf is not None and len(pf[0]):
                i = int(np.searchsorted(pf[0], throw_tick))
                cands = [j for j in (i - 1, i) if 0 <= j < len(pf[0]) and abs(int(pf[0][j]) - throw_tick) <= 64]
                if cands:
                    best_j = min(cands, key=lambda j: abs(int(pf[0][j]) - throw_tick))
                    tx = round(float(pf[1][best_j]), 0)
                    ty = round(float(pf[2][best_j]), 0)
            ent = g.get("entityid")
            rows.append({"round": int(g["round"]), "steamid": sid, "type": typ, "t": round(throw_t, 1),
                         "land_t": round(float(g["t"]), 1), "throw_place": tp, "throw_x": tx, "throw_y": ty,
                         "x": round(float(g["x"]), 0), "y": round(float(g["y"]), 0), "place": place_at(grid, g["x"], g["y"]),
                         "tick": int(g["tick"]), "throw_tick": throw_tick,
                         "entityid": None if ent is None or pd.isna(ent) else int(ent)})
    u = pd.DataFrame(rows, columns=["round", "steamid", "type", "t", "land_t", "throw_place", "throw_x", "throw_y",
                                    "x", "y", "place", "tick", "throw_tick", "entityid"])
    side = {(int(r), s): sd for r, s, sd in zip(p.teams["round"], p.teams["steamid"], p.teams["side"])}
    u["side"] = [side.get((r, s)) for r, s in zip(u["round"], u["steamid"])]
    return u


def _dist(a, b):
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


SETTLE_RANGE = (8, 35)    # s after freeze end in which a CT reaches his spot
SETTLE_SPAN = 5           # s he must stay within SETTLE_RADIUS to count as settled
SETTLE_RADIUS = 200
ROTATE_DIST = 1200
LEAVE_DIST = 250
MAX_ROTATE_S = 20         # slower drifts are repositioning, not a rotation


def _ct_movement(me: pd.DataFrame, plant_t):
    """CT anchor / rotate / retake from where he settled, not from where he was at a fixed second.

    Returns (role, rot_t, rot_dur). rot_t is when he left his spot, rot_dur how long until he was ROTATE_DIST away.
    Leaving after the bomb was planted is a retake, before it a rotation."""
    t = me["t"].to_numpy(float)
    xy = me[["x", "y"]].to_numpy(float)
    if not len(t):
        return "anchor", None, None
    settle = None
    for i in range(len(t)):
        if t[i] < SETTLE_RANGE[0]:
            continue
        if t[i] > SETTLE_RANGE[1]:
            break
        win = (t >= t[i]) & (t <= t[i] + SETTLE_SPAN)
        if win.sum() >= SETTLE_SPAN and np.hypot(*(xy[win] - xy[i]).T).max() <= SETTLE_RADIUS:
            settle = i
            break
    if settle is None:
        later = np.nonzero(t >= 20)[0]
        if not len(later):
            return "anchor", None, None
        settle = later[0]
    d = np.hypot(*(xy - xy[settle]).T)
    after = np.arange(len(t)) > settle
    far = np.nonzero(after & (d > ROTATE_DIST))[0]
    if not len(far):
        return "anchor", None, None
    arrive = far[0]
    near = np.nonzero((np.arange(len(t)) < arrive) & (np.arange(len(t)) >= settle) & (d <= LEAVE_DIST))[0]
    left = near[-1] if len(near) else settle
    rot_t = float(t[left])
    if t[arrive] - rot_t > MAX_ROTATE_S:
        return "anchor", None, None
    role = "retake" if plant_t is not None and rot_t >= plant_t else "rotate"
    return role, rot_t, float(t[arrive] - rot_t)


def player_rounds(p, pos: pd.DataFrame | None = None) -> pd.DataFrame:
    from .analysis import buy_types
    pos = positions(p) if pos is None else pos
    buys = buy_types(p)
    d = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]]
    opening = d.sort_values("tick").drop_duplicates("round")
    op = {int(r.round): (r.attacker_steamid, r.user_steamid) for r in opening.itertuples()}
    op_t = {int(r.round): float(r.t) for r in opening.itertuples()}
    fc = {int(r.round): (r.attacker_steamid, r.user_steamid) for r in p.contacts.itertuples()} if len(p.contacts) else {}
    fc_t = {int(r.round): float(r.t) for r in p.contacts.itertuples()} if len(p.contacts) else {}
    plants = {int(r): t for r, t in zip(p.plants["round"], p.plants["t"])} if len(p.plants) else {}
    bomb_xy = {}
    if len(p.plants) and "user_X" in p.plants:
        bomb_xy = {int(r): (x, y) for r, x, y in zip(p.plants["round"], p.plants["user_X"], p.plants["user_Y"])}
    winner = dict(zip(p.rounds["round"].astype(int), p.rounds["winner"]))
    rows = []
    by_round = {r: g for r, g in pos.groupby("round")}
    kills_n = d.groupby(["round", "attacker_steamid"]).size().to_dict()
    first_death = d.sort_values("tick").drop_duplicates(["round", "user_steamid"])
    death_t = {(int(r), u): float(t) for r, u, t in zip(first_death["round"], first_death["user_steamid"], first_death["t"])}
    empty = pos.iloc[0:0]
    for rnd, team in p.teams.groupby("round"):
        rnd = int(rnd)
        g = by_round.get(rnd)
        by_sid = {s: x.sort_values("t") for s, x in g.groupby("steamid")} if g is not None else {}
        for sid, side in zip(team["steamid"], team["side"]):
            me = by_sid.get(sid, empty)
            k_n = int(kills_n.get((rnd, sid), 0))
            d_t = death_t.get((rnd, sid))
            o = op.get(rnd)
            opening_res = "k" if o and o[0] == sid else "d" if o and o[1] == sid else None
            f = fc.get(rnd)
            first_contact = bool(f and sid in f)
            # role
            role = None
            rot_t = rot_dur = None
            if len(me):
                if side == "T":
                    if opening_res or first_contact:
                        role = "entry"
                    else:
                        mates = g[(g["side"] == side) & (g["steamid"] != sid) & g["t"].between(10, 45)]
                        mxy = {t: (m["x"].to_numpy(), m["y"].to_numpy()) for t, m in mates.groupby("t")}
                        far = []
                        for t, x, y in zip(me["t"], me["x"], me["y"]):
                            if 10 <= t <= 45 and t in mxy:
                                mx, my = mxy[t]
                                far.append(np.min(np.hypot(mx - x, my - y)) > 900)
                        role = "lurk" if len(far) >= 8 and np.mean(far) >= 0.7 else "support"
                else:
                    ev_t = op_t.get(rnd) if opening_res else fc_t.get(rnd) if first_contact else None
                    if ev_t is not None and ev_t <= 30:
                        role = "aggressive"
                    else:
                        role, rot_t, rot_dur = _ct_movement(me, plants.get(rnd))
            if role not in ("rotate", "retake"):
                rot_t = rot_dur = None
            # post plant (T): where he stands 5 s after the plant
            pp_place = pp_dist = None
            pt = plants.get(rnd)
            if pt is not None and side == "T" and len(me):
                s = me[me["t"] >= pt + 5].head(1)
                if len(s):
                    pp_place = s["place"].iloc[0]
                    if rnd in bomb_xy and pd.notna(bomb_xy[rnd][0]):
                        pp_dist = round(_dist((s["x"].iloc[0], s["y"].iloc[0]), bomb_xy[rnd]), 0)
            place_at = dict(zip(me["t"][::-1], me["place"][::-1])) if len(me) else {}   # first row wins for a repeated t
            at = place_at.get
            rows.append({
                "round": rnd, "steamid": sid, "side": side, "won": winner.get(rnd) == side, "kills": k_n,
                "died": d_t is not None, "death_t": round(d_t, 1) if d_t is not None else None,
                "opening": opening_res, "first_contact": first_contact, "role": role, "buy": buys.get((rnd, side)),
                "planted": pt is not None, "pp_place": pp_place, "pp_dist": pp_dist, "rot_t": rot_t, "rot_dur": rot_dur,
                "place_10": at(10), "place_20": at(20), "place_30": at(30),
            })
    return pd.DataFrame(rows)

"""Per-round habits: where every player is over time, what role they played, what utility they threw where.

positions      one row per player per second of each live round (alive only): t, x, y, place
player_rounds  one row per player per round: side, won, kills, died, opening, role, buy, post-plant spot, rotation
utility        one row per grenade: throw time, throw place, landing x/y and landing place

Roles are inferred from movement, because demos have no calls:
  T   entry   took the round's first duel (opening kill/death or first contact)
      lurk    alone: far from every teammate for most of 10-45 s
      support everything else (follows the pack, trades, flashes)
  CT  aggressive  took the first contact of the round / opening duel
      rotate      left the area he held at 15 s and moved > 1200 units away before dying / round end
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
    """Each grenade: who, when thrown, from where, where it landed."""
    from .rounds import assign_rounds
    tr = p.data.tickrate
    grid = getattr(p.data, "place_grid", None) or {}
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
            rows.append({"round": int(g["round"]), "steamid": sid, "type": typ, "t": round(throw_t, 1),
                         "land_t": round(float(g["t"]), 1), "throw_place": tp,
                         "x": round(float(g["x"]), 0), "y": round(float(g["y"]), 0), "place": place_at(grid, g["x"], g["y"])})
    u = pd.DataFrame(rows, columns=["round", "steamid", "type", "t", "land_t", "throw_place", "x", "y", "place"])
    side = {(int(r), s): sd for r, s, sd in zip(p.teams["round"], p.teams["steamid"], p.teams["side"])}
    u["side"] = [side.get((r, s)) for r, s in zip(u["round"], u["steamid"])]
    return u


def _dist(a, b):
    return float(np.hypot(a[0] - b[0], a[1] - b[1]))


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
    for rnd, team in p.teams.groupby("round"):
        rnd = int(rnd)
        g = by_round.get(rnd)
        for sid, side in zip(team["steamid"], team["side"]):
            me = g[g["steamid"] == sid].sort_values("t") if g is not None else pd.DataFrame()
            mates = g[(g["side"] == side) & (g["steamid"] != sid)] if g is not None else pd.DataFrame()
            k = d[(d["round"] == rnd) & (d["attacker_steamid"] == sid)]
            dd = d[(d["round"] == rnd) & (d["user_steamid"] == sid)]
            o = op.get(rnd)
            opening_res = "k" if o and o[0] == sid else "d" if o and o[1] == sid else None
            f = fc.get(rnd)
            first_contact = bool(f and sid in f)
            # role
            role = None
            if len(me):
                if side == "T":
                    if opening_res or first_contact:
                        role = "entry"
                    else:
                        far = []
                        for t, x, y in zip(me["t"], me["x"], me["y"]):
                            if 10 <= t <= 45:
                                m = mates[mates["t"] == t]
                                if len(m):
                                    far.append(np.min(np.hypot(m["x"] - x, m["y"] - y)) > 900)
                        role = "lurk" if len(far) >= 8 and np.mean(far) >= 0.7 else "support"
                else:
                    ev_t = op_t.get(rnd) if opening_res else fc_t.get(rnd) if first_contact else None
                    if ev_t is not None and ev_t <= 30:
                        role = "aggressive"
                    else:
                        start = me[me["t"].between(13, 17)]
                        if len(start):
                            s0 = (float(start["x"].iloc[0]), float(start["y"].iloc[0]))
                            later = me[me["t"] > 17]
                            far = later[np.hypot(later["x"] - s0[0], later["y"] - s0[1]) > 1200]
                            role = "rotate" if len(far) else "anchor"
                        else:
                            role = "anchor"
            rot_t = None
            if role == "rotate":
                start = me[me["t"].between(13, 17)]
                s0 = (float(start["x"].iloc[0]), float(start["y"].iloc[0]))
                moved = me[(me["t"] > 15) & (np.hypot(me["x"] - s0[0], me["y"] - s0[1]) > 250)]
                arrive = me[(me["t"] > 15) & (np.hypot(me["x"] - s0[0], me["y"] - s0[1]) > 1200)]
                rot_t = float(moved["t"].iloc[0]) if len(moved) else None
                rot_dur = float(arrive["t"].iloc[0]) - rot_t if len(arrive) and rot_t is not None else None
            else:
                rot_dur = None
            # post plant (T): where he stands 5 s after the plant
            pp_place = pp_dist = None
            pt = plants.get(rnd)
            if pt is not None and side == "T" and len(me):
                s = me[me["t"] >= pt + 5].head(1)
                if len(s):
                    pp_place = s["place"].iloc[0]
                    if rnd in bomb_xy and pd.notna(bomb_xy[rnd][0]):
                        pp_dist = round(_dist((s["x"].iloc[0], s["y"].iloc[0]), bomb_xy[rnd]), 0)
            at = lambda T: (me[me["t"] == T]["place"].iloc[0] if len(me[me["t"] == T]) else None)
            rows.append({
                "round": rnd, "steamid": sid, "side": side, "won": winner.get(rnd) == side, "kills": int(len(k)),
                "died": bool(len(dd)), "death_t": round(float(dd["t"].iloc[0]), 1) if len(dd) else None,
                "opening": opening_res, "first_contact": first_contact, "role": role, "buy": buys.get((rnd, side)),
                "planted": pt is not None, "pp_place": pp_place, "pp_dist": pp_dist, "rot_t": rot_t, "rot_dur": rot_dur,
                "place_10": at(10), "place_20": at(20), "place_30": at(30),
            })
    return pd.DataFrame(rows)

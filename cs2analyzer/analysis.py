"""Phase 2 core: per-round timelines and per-player stats from DemoData."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .constants import GRENADES, DETONATE_EVENTS, INSIGHT_CONFIG
from .rounds import assign_rounds, build_rounds, finalize_rounds, infer_round_teams

OTHER = {"T": "CT", "CT": "T"}
UTILITY_DAMAGE = {"hegrenade", "inferno", "molotov", "incgrenade", "flashbang", "smokegrenade", "decoy"}


@dataclass
class Prepared:
    data: object
    rounds: pd.DataFrame
    teams: pd.DataFrame        # round, steamid, name, side
    deaths: pd.DataFrame
    hurts: pd.DataFrame
    utility: pd.DataFrame      # round, t, tick, steamid, name, side, type, basis
    blinds: pd.DataFrame
    plants: pd.DataFrame
    defuses: pd.DataFrame
    explosions: pd.DataFrame
    contacts: pd.DataFrame     # one row per round: first enemy-vs-enemy damage/kill
    cfg: dict


def _side_lookup(teams: pd.DataFrame) -> dict:
    return {(int(r), s): side for r, s, side in zip(teams["round"], teams["steamid"], teams["side"])}


def _attach_sides(df, sides, roles):
    for role in roles:
        col = f"{role}_steamid"
        if col not in df.columns:
            df[col] = None
            df[f"{role}_side"] = None
            continue
        looked = [sides.get((int(r), s)) for r, s in zip(df["round"], df[col])]
        fallback = df[f"{role}_side"] if f"{role}_side" in df.columns else pd.Series([None] * len(df), index=df.index)
        df[f"{role}_side"] = [a if a is not None else b for a, b in zip(looked, fallback)]
    return df


def _ensure(df, cols):
    for c in cols:
        if c not in df.columns:
            df[c] = None
    return df


def prepare(data, cfg: dict | None = None) -> Prepared:
    cfg = {**INSIGHT_CONFIG, **(cfg or {})}
    tr = data.tickrate
    if not hasattr(data, "notes"):
        data.notes = []
    rounds = build_rounds(data)
    teams = data.round_teams
    if teams is None or teams.empty:
        teams = infer_round_teams(data, rounds)
    teams = teams[teams["round"].isin(rounds["round"])].copy() if not rounds.empty else teams
    rounds = finalize_rounds(data, rounds, teams)
    sides = _side_lookup(teams)

    def get(name, roles=("user", "attacker")):
        df = assign_rounds(data.event(name), rounds, tr)
        df = _ensure(df, [f"{r}_{c}" for r in roles for c in ("steamid", "name", "last_place_name")])
        return _attach_sides(df, sides, roles) if len(df) else df.assign(**{f"{r}_side": None for r in roles})

    deaths = get("player_death", ("user", "attacker", "assister"))
    deaths = _ensure(deaths, ["weapon", "headshot", "assistedflash"])
    deaths["suicide"] = deaths["attacker_steamid"].isna() | (deaths["attacker_steamid"] == deaths["user_steamid"])
    deaths["teamkill"] = (~deaths["suicide"]) & (deaths["attacker_side"] == deaths["user_side"])
    deaths["enemy_kill"] = (~deaths["suicide"]) & (~deaths["teamkill"])

    hurts = get("player_hurt")
    hurts = _ensure(hurts, ["dmg_health", "weapon"])
    hurts["dmg_health"] = pd.to_numeric(hurts["dmg_health"], errors="coerce").fillna(0)
    # cap damage at the victim's remaining HP (some demos report overkill damage)
    eff = []
    remaining = {}
    for r, v, d in zip(hurts["round"], hurts["user_steamid"], hurts["dmg_health"]):
        key = (r, v)
        left = remaining.get(key, 100)
        e = min(d, left)
        remaining[key] = left - e
        eff.append(e)
    hurts["eff_dmg"] = eff
    hurts["enemy_dmg"] = (hurts["attacker_steamid"].notna() & (hurts["attacker_steamid"] != hurts["user_steamid"])
                          & (hurts["attacker_side"] != hurts["user_side"]))

    # utility: throw time from weapon_fire (preferred), else detonation time
    fires = get("weapon_fire", ("user",))
    fires = _ensure(fires, ["weapon"])
    util = fires[fires["weapon"].isin(GRENADES)].copy()
    util["type"] = util["weapon"].map(GRENADES)
    util["basis"] = "throw"
    if util.empty:
        frames = []
        for ev, typ in DETONATE_EVENTS.items():
            d = get(ev, ("user",))
            if len(d):
                frames.append(d.assign(type=typ, basis="detonate"))
        if frames:
            util = pd.concat(frames, ignore_index=True)
            data.warnings.append("no grenade weapon_fire events; utility timings use detonation time")
    util = _ensure(util, ["user_steamid", "user_name", "user_side", "type", "basis"])
    util = util.rename(columns={"user_steamid": "steamid", "user_name": "name", "user_side": "side"})
    util = util[["round", "t", "tick", "steamid", "name", "side", "type", "basis", "after_end"]].sort_values("tick")

    blinds = get("player_blind")
    blinds = _ensure(blinds, ["blind_duration"])
    blinds["blind_duration"] = pd.to_numeric(blinds["blind_duration"], errors="coerce").fillna(0)

    plants = get("bomb_planted", ("user",))
    defuses = get("bomb_defused", ("user",))
    explosions = get("bomb_exploded", ("user",))
    defuses["inferred"] = False
    explosions["inferred"] = False
    winner = dict(zip(rounds["round"], rounds["winner"]))
    end_tick = dict(zip(rounds["round"], rounds["end_tick"]))
    fe_tick = dict(zip(rounds["round"], rounds["freeze_end_tick"]))
    begins = get("bomb_begindefuse", ("user",)) if len(plants) else pd.DataFrame()
    inf_d, inf_e = [], []
    for rn, pl in (plants.groupby("round") if len(plants) else []):
        plant_tick = int(pl["tick"].iloc[0])
        if winner.get(rn) == "CT" and not (defuses["round"] == rn).any():
            # a planted bomb can only be lost by CT defusing: last defuse attempt + kit/no-kit time
            b = begins[(begins["round"] == rn) & (begins["tick"] >= plant_tick)] if len(begins) else begins
            if len(b):
                last = b.iloc[-1]
                kit = bool(last.get("haskit")) if pd.notna(last.get("haskit")) else False
                tick = int(last["tick"] + (5 if kit else 10) * tr)
                who, sid = last.get("user_name"), last.get("user_steamid")
            else:
                tick, who, sid = int(end_tick[rn]), None, None
            inf_d.append({"tick": tick, "round": rn, "user_name": who, "user_steamid": sid, "user_side": "CT", "inferred": True})
        elif winner.get(rn) == "T" and not (explosions["round"] == rn).any():
            inf_e.append({"tick": plant_tick + int(40 * tr), "round": rn, "inferred": True})
    if inf_d:
        defuses = pd.concat([defuses, pd.DataFrame(inf_d)], ignore_index=True)
        data.notes.append(f"{len(inf_d)} defuse(s) recovered from defuse attempts and round outcome "
                          "(the demo does not log bomb_defused).")
    if inf_e:
        explosions = pd.concat([explosions, pd.DataFrame(inf_e)], ignore_index=True)
        data.notes.append(f"{len(inf_e)} bomb explosion(s) recovered from plant time + 40s and round outcome "
                          "(the demo does not log bomb_exploded).")
    for df in (defuses, explosions):
        if len(df):
            df["t"] = [(tk - fe_tick[r]) / tr for tk, r in zip(df["tick"], df["round"])]

    # first contact = first damage or kill between enemies
    # (grenade/fire damage is not "contact": nobody is actually fighting yet)
    a = hurts[hurts["enemy_dmg"] & ~hurts["after_end"] & ~hurts["weapon"].isin(UTILITY_DAMAGE)][["round", "t", "tick", "attacker_name", "user_name", "attacker_steamid", "user_steamid"]]
    b = deaths[deaths["enemy_kill"] & ~deaths["after_end"]][["round", "t", "tick", "attacker_name", "user_name", "attacker_steamid", "user_steamid"]]
    contacts = (pd.concat([a, b], ignore_index=True).sort_values("tick").drop_duplicates("round")
                if len(a) + len(b) else pd.DataFrame(columns=["round", "t", "tick", "attacker_name", "user_name", "attacker_steamid", "user_steamid"]))

    # trades
    deaths = deaths.sort_values("tick").reset_index(drop=True)
    win = int(cfg["trade_window_s"] * tr)
    traded = []
    for _, d in deaths.iterrows():
        if not d["enemy_kill"]:
            traded.append(False)
            continue
        later = deaths[(deaths["round"] == d["round"]) & (deaths["tick"] > d["tick"]) & (deaths["tick"] <= d["tick"] + win)
                       & (deaths["user_steamid"] == d["attacker_steamid"]) & (deaths["attacker_side"] == d["user_side"])]
        traded.append(len(later) > 0)
    deaths["traded"] = traded
    return Prepared(data, rounds, teams, deaths, hurts, util, blinds, plants, defuses, explosions, contacts, cfg)


def _site(row) -> str:
    place = str(row.get("user_last_place_name") or "")
    for s in ("A", "B"):
        if place.lower().endswith("site" + s.lower()) or place.lower() == f"bombsite{s.lower()}":
            return s
    return place or str(row.get("site", "?"))


def _r(x, n=1):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def build_timelines(p: Prepared, focus: str | None = None) -> list[dict]:
    tr = p.data.tickrate
    out = []
    for _, r in p.rounds.iterrows():
        rn = int(r["round"])
        side = None
        if focus:
            s = p.teams[(p.teams["round"] == rn) & (p.teams["steamid"] == focus)]["side"]
            side = s.iloc[0] if len(s) else None
        c = p.contacts[p.contacts["round"] == rn]
        dr = p.deaths[p.deaths["round"] == rn]
        ok = dr[dr["enemy_kill"] & ~dr["after_end"]]
        pl = p.plants[p.plants["round"] == rn]
        de = p.defuses[p.defuses["round"] == rn]
        ex = p.explosions[p.explosions["round"] == rn] if len(p.explosions) else p.explosions
        ut = p.utility[p.utility["round"] == rn]
        tl = {
            "round": rn,
            "winner": r["winner"],
            "reason": r["reason"],
            "focus_side": side,
            "focus_won": (side == r["winner"]) if side and r["winner"] else None,
            "duration_s": _r((r["end_tick"] - r["freeze_end_tick"]) / tr),
            "first_contact": None if c.empty else {
                "t": _r(c.iloc[0]["t"]), "attacker": c.iloc[0]["attacker_name"], "victim": c.iloc[0]["user_name"]},
            "opening_kill": None if ok.empty else {
                "t": _r(ok.iloc[0]["t"]), "killer": ok.iloc[0]["attacker_name"], "victim": ok.iloc[0]["user_name"],
                "killer_side": ok.iloc[0]["attacker_side"], "weapon": ok.iloc[0]["weapon"]},
            "bomb_plant": None if pl.empty else {
                "t": _r(pl.iloc[0]["t"]), "site": _site(pl.iloc[0]), "player": pl.iloc[0]["user_name"]},
            "bomb_defuse": None if de.empty else {"t": _r(de.iloc[0]["t"]), "player": de.iloc[0].get("user_name"),
                                                  "inferred": bool(de.iloc[0].get("inferred", False))},
            "bomb_exploded": None if ex.empty else {"t": _r(ex.iloc[0]["t"]), "inferred": bool(ex.iloc[0].get("inferred", False))},
            "deaths": [{
                "t": _r(d["t"]), "victim": d["user_name"], "victim_side": d["user_side"], "killer": d["attacker_name"],
                "weapon": d["weapon"], "headshot": bool(d["headshot"]) if pd.notna(d["headshot"]) else False,
                "place": d["user_last_place_name"], "traded": bool(d["traded"]), "after_round_end": bool(d["after_end"]),
                "is_focus": focus is not None and d["user_steamid"] == focus,
                "x": _r(d.get("user_X")), "y": _r(d.get("user_Y")), "kx": _r(d.get("attacker_X")), "ky": _r(d.get("attacker_Y")),
            } for _, d in dr.iterrows()],
            "utility": [{"t": _r(u["t"]), "player": u["name"], "side": u["side"], "type": u["type"],
                         "is_focus": focus is not None and u["steamid"] == focus}
                        for _, u in ut.iterrows()],
        }
        out.append(tl)
    return out


def utility_on_time(p: Prepared) -> pd.DataFrame:
    """Flag each grenade as on time / late (heuristic, see README)."""
    cfg = p.cfg
    u = p.utility[(p.utility["type"] != "decoy") & ~p.utility["after_end"]].copy()
    fc = dict(zip(p.contacts["round"], p.contacts["t"]))
    plant = dict(zip(p.plants["round"], p.plants["t"])) if len(p.plants) else {}
    flags = []
    for _, g in u.iterrows():
        rn, t, side = g["round"], g["t"], g["side"]
        c = fc.get(rn)
        pt = plant.get(rn)
        grace = cfg["utility_contact_grace_s"] if side == "T" else cfg["utility_contact_grace_s"] + 7
        on = c is None or t <= c + grace
        if pt is not None:
            if side == "T" and pt - cfg["utility_preplant_window_s"] <= t <= pt + 5:
                on = True
            if side == "CT" and pt <= t <= pt + 30:
                on = True
        flags.append(on)
    u["on_time"] = flags
    return u


def hltv_rating(kills, deaths, assists, kast_pct, adr, rounds):
    """Community approximation of HLTV Rating 2.0."""
    if not rounds:
        return None
    kpr, dpr, apr = kills / rounds, deaths / rounds, assists / rounds
    impact = 2.13 * kpr + 0.42 * apr - 0.41
    return round(0.0073 * kast_pct + 0.3591 * kpr - 0.5329 * dpr + 0.2372 * impact + 0.0032 * adr + 0.1587, 2)


def clutches(p: Prepared) -> pd.DataFrame:
    """One row per clutch: the last player alive on a team, vs N enemies alive at that moment."""
    rows = []
    for _, r in p.rounds.iterrows():
        rn = r["round"]
        team = p.teams[p.teams["round"] == rn]
        alive = {sd: set(team[team["side"] == sd]["steamid"]) for sd in ("T", "CT")}
        if not alive["T"] or not alive["CT"]:
            continue
        done = set()
        for _, d in p.deaths[(p.deaths["round"] == rn) & ~p.deaths["after_end"]].sort_values("tick").iterrows():
            side = d["user_side"]
            if side not in alive or d["user_steamid"] not in alive[side]:
                continue
            alive[side].discard(d["user_steamid"])
            for sd in ("T", "CT"):
                if sd not in done and len(alive[sd]) == 1 and alive[OTHER[sd]]:
                    done.add(sd)
                    rows.append({"round": rn, "steamid": next(iter(alive[sd])), "side": sd, "vs": len(alive[OTHER[sd]]),
                                 "t": d["t"], "won": r["winner"] == sd})
    return pd.DataFrame(rows, columns=["round", "steamid", "side", "vs", "t", "won"])


def player_stats(p: Prepared) -> pd.DataFrame:
    tr = p.data.tickrate
    rows = []
    util = utility_on_time(p)
    cl = clutches(p)
    players = p.teams.groupby("steamid")["name"].last()
    rounds_winner = dict(zip(p.rounds["round"], p.rounds["winner"]))
    for sid, name in players.items():
        played = sorted(p.teams[p.teams["steamid"] == sid]["round"].unique())
        n = len(played)
        if n == 0:
            continue
        kills = p.deaths[(p.deaths["attacker_steamid"] == sid) & p.deaths["enemy_kill"]]
        deaths = p.deaths[p.deaths["user_steamid"] == sid]
        assists = p.deaths[(p.deaths["assister_steamid"] == sid) & p.deaths["enemy_kill"]]
        dmg = p.hurts[(p.hurts["attacker_steamid"] == sid) & p.hurts["enemy_dmg"]]["eff_dmg"].sum()
        kast = 0
        for rn in played:
            k = (kills["round"] == rn).any()
            a = (assists["round"] == rn).any()
            dr = deaths[deaths["round"] == rn]
            s = dr.empty
            t = (not dr.empty) and bool(dr.iloc[0]["traded"])
            kast += int(k or a or s or t)
        ok = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]].drop_duplicates("round")
        op_w = int((ok["attacker_steamid"] == sid).sum())
        op_l = int((ok["user_steamid"] == sid).sum())
        my_util = util[util["steamid"] == sid]
        flashes = p.utility[(p.utility["steamid"] == sid) & (p.utility["type"] == "flash")]
        bl = p.blinds[p.blinds["attacker_steamid"] == sid]
        enemy_blind = bl[bl["user_side"] != bl["attacker_side"]]["blind_duration"].sum()
        team_blind = bl[(bl["user_side"] == bl["attacker_side"]) & (bl["user_steamid"] != sid)]["blind_duration"].sum()
        first_eng = p.hurts[((p.hurts["attacker_steamid"] == sid) | (p.hurts["user_steamid"] == sid)) & p.hurts["enemy_dmg"]
                            & ~p.hurts["after_end"]].drop_duplicates("round")["t"]
        real_deaths = deaths[~deaths["after_end"]]
        my_sides = p.teams[p.teams["steamid"] == sid].set_index("round")["side"]
        early = real_deaths[real_deaths["t"] <= p.cfg["early_death_s"]]
        early_side = early["round"].map(my_sides)
        firsts = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]].sort_values("tick").drop_duplicates(["round", "user_side"])
        enemy_deaths = deaths[deaths["enemy_kill"] & ~deaths["after_end"]]
        won_rounds = sum(1 for rn in played if rounds_winner.get(rn) == my_sides.get(rn))
        hs = kills["headshot"].fillna(False).astype(bool).sum() if len(kills) else 0
        rows.append({
            "steamid": sid, "name": name, "rounds": n,
            "kills": len(kills), "deaths": len(deaths), "assists": len(assists),
            "kd": round(len(kills) / max(len(deaths), 1), 2),
            "adr": round(dmg / n, 1),
            "kast": round(100 * kast / n, 1),
            "hs_pct": round(100 * hs / len(kills), 1) if len(kills) else 0.0,
            "opening_kills": op_w, "opening_deaths": op_l,
            "traded_deaths": int(deaths["traded"].sum()),
            "avg_death_time": _r(real_deaths["t"].mean()),
            "first_engagement_avg_time": _r(first_eng.mean()),
            "utility_thrown": len(my_util),
            "utility_timing_score": int(round(100 * my_util["on_time"].mean())) if len(my_util) else None,
            "flashes_thrown": len(flashes),
            "enemy_blind_s_per_flash": round(enemy_blind / len(flashes), 2) if len(flashes) else None,
            "team_blind_s": round(team_blind, 1),
            "rounds_t": int((my_sides == "T").sum()), "rounds_ct": int((my_sides == "CT").sum()),
            "early_deaths_t": int((early_side == "T").sum()), "early_deaths_ct": int((early_side == "CT").sum()),
            "first_deaths": int((firsts["user_steamid"] == sid).sum()),
            "untraded_rate": round(1 - enemy_deaths["traded"].mean(), 3) if len(enemy_deaths) else None,
            "rounds_won": won_rounds,
            "rating": hltv_rating(len(kills), len(deaths), len(assists), 100 * kast / n, dmg / n, n),
            "kpr": round(len(kills) / n, 2),
            "multi_kills_3plus": int((kills.groupby("round").size() >= 3).sum()) if len(kills) else 0,
            "aces": int((kills.groupby("round").size() >= 5).sum()) if len(kills) else 0,
            "clutches_attempted": int((cl["steamid"] == sid).sum()),
            "clutches_won": int(((cl["steamid"] == sid) & cl["won"]).sum()),
            "match_result": "win" if won_rounds * 2 > n else "loss" if won_rounds * 2 < n else "draw",
        })
    return pd.DataFrame(rows).sort_values(["rating", "adr"], ascending=False).reset_index(drop=True) if rows else pd.DataFrame()


# ---------------------------------------------------------------------------- situation / mistake context
PHASES = [(0, 15, "0-15s"), (15, 30, "15-30s"), (30, 45, "30-45s"), (45, 60, "45-60s"), (60, 90, "60-90s"), (90, 1e9, "90s+")]


def phase_of(t) -> str:
    if t is None or pd.isna(t) or t < 0:
        return "freeze"
    for lo, hi, name in PHASES:
        if lo <= t < hi:
            return name
    return "90s+"


def buy_types(p: Prepared) -> dict:
    """(round, side) -> pistol / eco / force / full, from team equipment value shortly after freeze end."""
    out = {}
    fr = p.data.get_frames() if hasattr(p.data, "get_frames") else None
    if fr is None or fr.empty or p.rounds.empty:
        return out
    tr = p.data.tickrate
    pistol_rounds = {1}
    if len(p.rounds) > 12:
        pistol_rounds.add(13)
    sides = _side_lookup(p.teams)
    for _, r in p.rounds.iterrows():
        target = r["freeze_end_tick"] + int(3 * tr)
        sub = fr[(fr["tick"] >= target) & (fr["tick"] < target + 64)]
        if sub.empty:
            continue
        sub = sub.drop_duplicates("steamid")
        sub = sub.assign(side=[sides.get((int(r["round"]), s)) for s in sub["steamid"]])
        for side, g in sub.groupby("side"):
            avg = g["current_equip_value"].mean()
            if r["round"] in pistol_rounds:
                kind = "pistol"
            elif avg < 1500:
                kind = "eco"
            elif avg < 3800:
                kind = "force"
            else:
                kind = "full"
            out[(int(r["round"]), side)] = kind
    return out


def _alive_before(p: Prepared) -> dict:
    """death row index -> (team_alive, enemy_alive) just before that death."""
    res = {}
    for rn, g in p.deaths.sort_values("tick").groupby("round"):
        team = p.teams[p.teams["round"] == rn]
        alive = {sd: set(team[team["side"] == sd]["steamid"]) for sd in ("T", "CT")}
        for idx, d in g.iterrows():
            side = d["user_side"]
            if side in alive:
                res[idx] = (len(alive[side]), len(alive[OTHER[side]]))
                alive[side].discard(d["user_steamid"])
    return res


def death_context(p: Prepared) -> pd.DataFrame:
    tr = p.data.tickrate
    alive = _alive_before(p)
    d = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]].copy()
    if d.empty:
        return pd.DataFrame()
    d["team_alive"] = [alive.get(i, (None, None))[0] for i in d.index]
    d["enemy_alive"] = [alive.get(i, (None, None))[1] for i in d.index]
    st = getattr(p.data, "death_state", None)
    if st is not None and len(st):
        st = st.drop_duplicates(["tick", "user_steamid"])
        d = d.merge(st.drop(columns=["attacker_steamid"]), on=["tick", "user_steamid"], how="left")
    for c in ["v_speed", "v_yaw", "v_weapon", "v_is_airborne", "v_ducking", "v_is_scoped", "user_X", "user_Y", "attacker_X",
              "attacker_Y", "distance"]:
        if c not in d.columns:
            d[c] = None
    plant_tick = dict(zip(p.plants["round"], p.plants["tick"])) if len(p.plants) else {}
    buys = buy_types(p)
    reloads = assign_rounds(p.data.event("weapon_reload"), p.rounds, tr)
    fires = assign_rounds(p.data.event("weapon_fire"), p.rounds, tr)
    blinds = p.blinds

    rows = []
    for _, x in d.iterrows():
        from .context import SCOPED_MAX_SPEED, WEAPON_MAX_SPEED, weapon_class  # local to avoid import cycle
        tags = []
        w = x["v_weapon"] if isinstance(x["v_weapon"], str) else ""
        wc = weapon_class(w) if w else "other"
        if wc == "knife":
            tags.append("knife_out")
        elif wc == "grenade":
            tags.append("nade_out")
        elif wc == "c4":
            tags.append("bomb_out")
        sid, tk = x["user_steamid"], x["tick"]
        if len(reloads) and "user_steamid" in reloads:
            rl = reloads[(reloads["user_steamid"] == sid) & (reloads["tick"] <= tk) & (reloads["tick"] >= tk - 3 * tr)]
            if len(rl):
                last_rl = rl["tick"].max()
                shot_after = fires[(fires["user_steamid"] == sid) & (fires["tick"] > last_rl) & (fires["tick"] <= tk)] if len(fires) else []
                if len(shot_after) == 0:
                    tags.append("reloading")
        if len(blinds):
            bl = blinds[(blinds["user_steamid"] == sid) & (blinds["tick"] <= tk)
                        & (blinds["tick"] + blinds["blind_duration"] * tr >= tk) & (blinds["blind_duration"] > 0.7)]
            if len(bl):
                tags.append("flashed" if (bl["attacker_side"] != bl["user_side"]).any() else "teamflashed")
        if x["v_is_airborne"] is True or x["v_is_airborne"] == 1:
            tags.append("airborne")
        sp = x["v_speed"]
        if sp is not None and pd.notna(sp) and w in WEAPON_MAX_SPEED:
            mx = SCOPED_MAX_SPEED.get(w, WEAPON_MAX_SPEED[w]) if x["v_is_scoped"] else WEAPON_MAX_SPEED[w]
            if sp > 0.75 * mx:
                tags.append("running")
        if x["v_ducking"] is True:
            tags.append("crouching")
        if all(pd.notna(x[c]) for c in ("user_X", "user_Y", "attacker_X", "attacker_Y", "v_yaw")):
            bearing = np.degrees(np.arctan2(x["attacker_Y"] - x["user_Y"], x["attacker_X"] - x["user_X"]))
            diff = abs((bearing - x["v_yaw"] + 180) % 360 - 180)
            if diff > 90:
                tags.append("caught_facing_away")
        adv = None if x["team_alive"] is None else x["team_alive"] - x["enemy_alive"]
        if adv is not None and adv >= 1:
            tags.append("died_with_advantage")
        if not x["traded"]:
            tags.append("untraded")
        if x["t"] <= p.cfg["early_death_s"]:
            tags.append("early")
        rs = x.get("v_run_s")
        if rs is not None and pd.notna(rs) and rs >= 1.5 and x["t"] > 10:
            tags.append("noisy")
        pt = plant_tick.get(x["round"])
        rows.append({
            "round": int(x["round"]), "tick": int(tk), "t": round(float(x["t"]), 2), "phase": phase_of(x["t"]),
            "post_plant": bool(pt is not None and pt < tk),
            "steamid": sid, "name": x["user_name"], "side": x["user_side"], "place": x.get("user_last_place_name"),
            "x": x["user_X"], "y": x["user_Y"], "killer": x["attacker_name"], "killer_steamid": x["attacker_steamid"],
            "killer_x": x["attacker_X"], "killer_y": x["attacker_Y"], "killer_place": x.get("attacker_last_place_name"),
            "killer_weapon": x["weapon"], "weapon": w, "headshot": bool(x["headshot"]) if pd.notna(x["headshot"]) else False,
            "distance": x["distance"], "team_alive": x["team_alive"], "enemy_alive": x["enemy_alive"], "adv": adv,
            "buy": buys.get((int(x["round"]), x["user_side"])), "traded": bool(x["traded"]), "tags": tags,
        })
    return pd.DataFrame(rows)


def shooting_summary(p: Prepared) -> pd.DataFrame:
    """Per player and weapon class: first-bullet counter-strafe accuracy, jump shots, first-bullet hit rate."""
    from .context import SCOPED_MAX_SPEED, WEAPON_MAX_SPEED, weapon_class
    sh = getattr(p.data, "shots", None)
    cols = ["steamid", "wclass", "shots", "first_shots", "first_moving", "first_airborne", "first_hits"]
    if sh is None or sh.empty:
        return pd.DataFrame(columns=cols)
    sh = sh.copy()
    sh["wclass"] = sh["weapon"].map(weapon_class)
    mx = [SCOPED_MAX_SPEED.get(w, WEAPON_MAX_SPEED.get(w, 230)) if sc else WEAPON_MAX_SPEED.get(w, 230)
          for w, sc in zip(sh["weapon"], sh["is_scoped"].fillna(False))]
    from .aim import moving_ratio
    sh["moving"] = sh["speed"] > sh["wclass"].map(moving_ratio).to_numpy() * np.array(mx)
    sh["first"] = pd.to_numeric(sh["shots_fired"], errors="coerce").fillna(1) <= 1
    hurts = p.hurts[p.hurts["enemy_dmg"]][["tick", "attacker_steamid"]]
    hit_keys = set()
    for a, t in zip(hurts["attacker_steamid"], hurts["tick"]):
        for k in range(0, 4):
            hit_keys.add((a, t - k))
    sh["hit"] = [(s, t) in hit_keys for s, t in zip(sh["user_steamid"], sh["tick"])]
    f = sh[sh["first"]]
    g = sh.groupby(["user_steamid", "wclass"]).size().rename("shots")
    gf = f.groupby(["user_steamid", "wclass"]).agg(first_shots=("tick", "size"), first_moving=("moving", "sum"),
                                                    first_airborne=("is_airborne", lambda s: int(s.fillna(False).astype(bool).sum())),
                                                    first_hits=("hit", "sum"))
    out = pd.concat([g, gf], axis=1).fillna(0).reset_index().rename(columns={"user_steamid": "steamid"})
    for c in cols[2:]:
        out[c] = out[c].astype(int)
    return out[cols]


def kill_context(p: Prepared) -> pd.DataFrame:
    k = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]]
    if k.empty:
        return pd.DataFrame()
    return pd.DataFrame({
        "round": k["round"].astype(int), "t": k["t"].round(2), "phase": k["t"].map(phase_of),
        "steamid": k["attacker_steamid"], "side": k["attacker_side"], "place": k.get("attacker_last_place_name"),
        "x": k.get("attacker_X"), "y": k.get("attacker_Y"), "weapon": k["weapon"],
        "headshot": k["headshot"].fillna(False).astype(bool), "victim_steamid": k["user_steamid"],
    })

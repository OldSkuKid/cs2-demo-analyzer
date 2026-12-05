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
    traded = [False] * len(deaths)
    if len(deaths):
        d_rnd = deaths["round"].to_numpy()
        d_tick = deaths["tick"].to_numpy()
        d_ek = deaths["enemy_kill"].to_numpy()
        d_vic = deaths["user_steamid"].to_numpy()
        d_att = deaths["attacker_steamid"].to_numpy()
        d_uside = deaths["user_side"].to_numpy()
        d_aside = deaths["attacker_side"].to_numpy()
        n_d = len(deaths)
        for i in range(n_d):
            if not d_ek[i]:
                continue
            tk_lim = d_tick[i] + win
            rnd_i = d_rnd[i]
            att_i = d_att[i]
            us_i = d_uside[i]
            for j in range(i + 1, n_d):
                if d_tick[j] > tk_lim:
                    break
                if d_rnd[j] == rnd_i and d_vic[j] == att_i and d_aside[j] == us_i:
                    traded[i] = True
                    break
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


def _by_round(df: pd.DataFrame) -> dict[int, pd.DataFrame]:
    if df is None or df.empty or "round" not in df.columns:
        return {}
    return {int(rn): g for rn, g in df.groupby("round", sort=False)}


def build_timelines(p: Prepared, focus: str | None = None) -> list[dict]:
    tr = p.data.tickrate
    empty_df = pd.DataFrame()
    sides = _side_lookup(p.teams)
    c_by = _by_round(p.contacts)
    d_by = _by_round(p.deaths)
    pl_by = _by_round(p.plants)
    de_by = _by_round(p.defuses)
    ex_by = _by_round(p.explosions)
    u_by = _by_round(p.utility)
    out = []
    for _, r in p.rounds.iterrows():
        rn = int(r["round"])
        side = sides.get((rn, focus)) if focus else None
        c = c_by.get(rn, empty_df)
        dr = d_by.get(rn, empty_df)
        ok = dr[dr["enemy_kill"] & ~dr["after_end"]] if len(dr) else empty_df
        pl = pl_by.get(rn, empty_df)
        de = de_by.get(rn, empty_df)
        ex = ex_by.get(rn, empty_df)
        ut = u_by.get(rn, empty_df)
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
                "t": _r(d["t"]), "victim": d["user_name"], "victim_steamid": d["user_steamid"],
                "victim_side": d["user_side"], "killer": d["attacker_name"],
                "weapon": d["weapon"], "headshot": bool(d["headshot"]) if pd.notna(d["headshot"]) else False,
                "place": d["user_last_place_name"], "traded": bool(d["traded"]), "after_round_end": bool(d["after_end"]),
                "is_focus": focus is not None and d["user_steamid"] == focus,
                "x": _r(d.get("user_X")), "y": _r(d.get("user_Y")), "kx": _r(d.get("attacker_X")), "ky": _r(d.get("attacker_Y")),
            } for _, d in dr.iterrows()],
            "utility": [{"t": _r(u["t"]), "player": u["name"], "steamid": u["steamid"], "side": u["side"], "type": u["type"],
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


def team_scores(p: Prepared) -> dict:
    """Score by team, not by side: teams swap sides at halftime, so summing T vs CT round wins is wrong.

    Team "A" is the team that started on T. Returns {"A": wins, "B": wins, "team_of": {steamid: "A"|"B"},
    "half_after": last round before the first side swap (None if no swap), "side_of_A": {round: side}}.
    """
    out = {"A": 0, "B": 0, "team_of": {}, "half_after": None, "side_of_A": {}}
    if p.teams is None or p.teams.empty or p.rounds.empty:
        return out
    first = p.teams[p.teams["round"] == p.teams["round"].min()]
    team_a = set(first.loc[first["side"] == "T", "steamid"])
    side_a = {}
    for rn, g in p.teams.groupby("round"):
        s = g.loc[g["steamid"].isin(team_a), "side"]
        if len(s):
            side_a[int(rn)] = s.mode().iloc[0]
        else:       # nobody of the starting T team is left: infer from the other team
            s = g.loc[~g["steamid"].isin(team_a), "side"]
            if len(s):
                side_a[int(rn)] = {"T": "CT", "CT": "T"}.get(s.mode().iloc[0])
    for rn, w in zip(p.rounds["round"], p.rounds["winner"]):
        sa = side_a.get(int(rn))
        if sa is None or w not in ("T", "CT"):
            continue
        out["A" if w == sa else "B"] += 1
    prev = None
    for rn in sorted(side_a):
        if prev is not None and side_a[rn] != side_a[prev]:
            out["half_after"] = prev
            break
        prev = rn
    # a player belongs to the team they were on most often (A when on side_of_A that round)
    tm = p.teams.copy()
    tm["is_a"] = [side_a.get(int(r)) == s for r, s in zip(tm["round"], tm["side"])]
    out["team_of"] = {sid: ("A" if g.mean() >= 0.5 else "B") for sid, g in tm.groupby("steamid")["is_a"]}
    out["side_of_A"] = side_a
    return out


def player_stats(p: Prepared) -> pd.DataFrame:
    if p.teams is None or p.teams.empty:
        return pd.DataFrame()
    rows = []
    util = utility_on_time(p)
    cl = clutches(p)
    players = p.teams.groupby("steamid", sort=False)["name"].last()
    rounds_winner = dict(zip(p.rounds["round"], p.rounds["winner"]))
    ts = team_scores(p)

    teams_by = {sid: g for sid, g in p.teams.groupby("steamid", sort=False)}
    ek_deaths = p.deaths[p.deaths["enemy_kill"]] if len(p.deaths) else p.deaths
    kills_by = {sid: g for sid, g in ek_deaths.groupby("attacker_steamid", sort=False)} if len(ek_deaths) else {}
    assists_by = {sid: g for sid, g in ek_deaths[ek_deaths["assister_steamid"].notna()].groupby("assister_steamid", sort=False)} if len(ek_deaths) else {}
    deaths_by = {sid: g for sid, g in p.deaths.groupby("user_steamid", sort=False)} if len(p.deaths) else {}
    eh_all = p.hurts[p.hurts["enemy_dmg"]] if len(p.hurts) else p.hurts
    dmg_by = eh_all.groupby("attacker_steamid")["eff_dmg"].sum().to_dict() if len(eh_all) else {}

    first_eng_map = {}
    eh_live = eh_all[~eh_all["after_end"]] if len(eh_all) else eh_all
    if len(eh_live):
        for rn, att, vic, t_val in zip(eh_live["round"], eh_live["attacker_steamid"], eh_live["user_steamid"], eh_live["t"]):
            r_i = int(rn)
            if pd.notna(att):
                first_eng_map.setdefault((att, r_i), t_val)
            if pd.notna(vic):
                first_eng_map.setdefault((vic, r_i), t_val)

    live_ek = ek_deaths[~ek_deaths["after_end"]] if len(ek_deaths) else ek_deaths
    ok = live_ek.drop_duplicates("round") if len(live_ek) else live_ek
    ok_att = ok["attacker_steamid"].value_counts().to_dict() if len(ok) else {}
    ok_vic = ok["user_steamid"].value_counts().to_dict() if len(ok) else {}
    firsts = live_ek.sort_values("tick").drop_duplicates(["round", "user_side"]) if len(live_ek) else live_ek
    firsts_cnt = firsts["user_steamid"].value_counts().to_dict() if len(firsts) else {}

    util_by = {sid: g for sid, g in util.groupby("steamid", sort=False)} if len(util) else {}
    flashes_df = p.utility[p.utility["type"] == "flash"] if len(p.utility) else p.utility
    flashes_cnt = flashes_df["steamid"].value_counts().to_dict() if len(flashes_df) else {}
    blinds_by = {sid: g for sid, g in p.blinds.groupby("attacker_steamid", sort=False)} if len(p.blinds) else {}
    cl_by = {sid: g for sid, g in cl.groupby("steamid", sort=False)} if len(cl) else {}
    empty_df = pd.DataFrame()

    for sid, name in players.items():
        my_team = teams_by.get(sid)
        if my_team is None or my_team.empty:
            continue
        my_sides = my_team.drop_duplicates("round", keep="last").set_index("round")["side"]
        played = sorted(my_sides.index.unique())
        n = len(played)
        if n == 0:
            continue
        kills = kills_by.get(sid, empty_df)
        deaths = deaths_by.get(sid, empty_df)
        assists = assists_by.get(sid, empty_df)
        dmg = float(dmg_by.get(sid, 0.0))

        k_rnds = set(kills["round"].tolist()) if len(kills) else set()
        a_rnds = set(assists["round"].tolist()) if len(assists) else set()
        d_traded = {}
        if len(deaths):
            for rn_d, tr_d in zip(deaths["round"], deaths["traded"]):
                d_traded.setdefault(rn_d, bool(tr_d))
        kast = sum(1 for rn in played if (rn in k_rnds) or (rn in a_rnds) or (rn not in d_traded) or d_traded[rn])

        op_w = int(ok_att.get(sid, 0))
        op_l = int(ok_vic.get(sid, 0))
        my_util = util_by.get(sid, empty_df)
        n_flashes = int(flashes_cnt.get(sid, 0))
        bl = blinds_by.get(sid, empty_df)
        enemy_blind = float(bl[bl["user_side"] != bl["attacker_side"]]["blind_duration"].sum()) if len(bl) else 0.0
        team_blind = float(bl[(bl["user_side"] == bl["attacker_side"]) & (bl["user_steamid"] != sid)]["blind_duration"].sum()) if len(bl) else 0.0

        fe_vals = [first_eng_map[(sid, int(rn))] for rn in played if (sid, int(rn)) in first_eng_map]
        first_eng_mean = float(np.mean(fe_vals)) if fe_vals else None

        real_deaths = deaths[~deaths["after_end"]] if len(deaths) else empty_df
        early = real_deaths[real_deaths["t"] <= p.cfg["early_death_s"]] if len(real_deaths) else empty_df
        early_side = early["round"].map(my_sides) if len(early) else pd.Series(dtype=object)
        enemy_deaths = deaths[deaths["enemy_kill"] & ~deaths["after_end"]] if len(deaths) else empty_df
        won_rounds = sum(1 for rn in played if rounds_winner.get(rn) == my_sides.get(rn))
        my_tm = ts["team_of"].get(sid)
        team_score = ts.get(my_tm) if my_tm else won_rounds
        opp_score = ts.get("B" if my_tm == "A" else "A") if my_tm else sum(
            1 for rn in played if rounds_winner.get(rn) in ("T", "CT") and rounds_winner.get(rn) != my_sides.get(rn))
        hs = int(kills["headshot"].fillna(False).astype(bool).sum()) if len(kills) else 0
        k_per_rnd = kills.groupby("round").size() if len(kills) else pd.Series(dtype=int)
        my_cl = cl_by.get(sid, empty_df)
        rows.append({
            "steamid": sid, "name": name, "rounds": n,
            "kills": len(kills), "deaths": len(deaths), "assists": len(assists),
            "kd": round(len(kills) / max(len(deaths), 1), 2),
            "adr": round(dmg / n, 1),
            "kast": round(100 * kast / n, 1),
            "hs_pct": round(100 * hs / len(kills), 1) if len(kills) else 0.0,
            "opening_kills": op_w, "opening_deaths": op_l,
            "traded_deaths": int(deaths["traded"].sum()) if len(deaths) else 0,
            "avg_death_time": _r(real_deaths["t"].mean()) if len(real_deaths) else None,
            "first_engagement_avg_time": _r(first_eng_mean),
            "utility_thrown": len(my_util),
            "utility_timing_score": int(round(100 * my_util["on_time"].mean())) if len(my_util) else None,
            "flashes_thrown": n_flashes,
            "enemy_blind_s_per_flash": round(enemy_blind / n_flashes, 2) if n_flashes else None,
            "team_blind_s": round(team_blind, 1),
            "rounds_t": int((my_sides == "T").sum()), "rounds_ct": int((my_sides == "CT").sum()),
            "early_deaths_t": int((early_side == "T").sum()) if len(early_side) else 0,
            "early_deaths_ct": int((early_side == "CT").sum()) if len(early_side) else 0,
            "first_deaths": int(firsts_cnt.get(sid, 0)),
            "untraded_rate": round(1 - float(enemy_deaths["traded"].mean()), 3) if len(enemy_deaths) else None,
            "rounds_won": won_rounds,
            "rating": hltv_rating(len(kills), len(deaths), len(assists), 100 * kast / n, dmg / n, n),
            "kpr": round(len(kills) / n, 2),
            "multi_kills_3plus": int((k_per_rnd >= 3).sum()) if len(k_per_rnd) else 0,
            "aces": int((k_per_rnd >= 5).sum()) if len(k_per_rnd) else 0,
            "clutches_attempted": len(my_cl),
            "clutches_won": int(my_cl["won"].sum()) if len(my_cl) else 0,
            "team_score": int(team_score), "opp_score": int(opp_score),
            "match_result": "win" if team_score > opp_score else "loss" if team_score < opp_score else "draw",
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


def _nearest_mate_dist(p: Prepared, d: pd.DataFrame) -> dict:
    """For each death (index of d): distance in game units to the closest living teammate at that moment
    (replay frames, ~8 per second). None when the frames are missing or nobody on the team is alive."""
    fr = p.data.get_frames() if hasattr(p.data, "get_frames") else None
    if fr is None or fr.empty or d.empty:
        return {}
    fr = fr[fr["is_alive"].fillna(False).astype(bool)][["tick", "steamid", "X", "Y"]].dropna()
    if fr.empty:
        return {}
    ticks = np.sort(fr["tick"].unique())
    by_tick = {t: g for t, g in fr.groupby("tick", sort=False)}
    team = p.teams.set_index(["round", "steamid"])["side"].to_dict() if len(p.teams) else {}
    out = {}
    for i, x in d.iterrows():
        k = np.searchsorted(ticks, int(x["tick"]), side="right") - 1
        if k < 0:
            continue
        g = by_tick.get(ticks[k])
        if g is None or pd.isna(x.get("user_X")) or pd.isna(x.get("user_Y")):
            continue
        rn, me, side = int(x["round"]), x["user_steamid"], x["user_side"]
        mates = g[(g["steamid"] != me) & (g["steamid"].map(lambda s_: team.get((rn, s_))) == side)]
        if mates.empty:
            continue
        out[i] = float(np.hypot(mates["X"] - float(x["user_X"]), mates["Y"] - float(x["user_Y"])).min())
    return out


AFTER_KILL_WINDOW_S = 5.5     # a death this soon after your own kill is looked at as a possible re-peek
_AK_LOOK_S = 0.5              # speeds are measured over the half second before the fight started
_AK_PEEK_SPEED = 100.0        # units/s: moving (a peek or swing); walking is ~130, running ~220-250
_AK_HOLD_SPEED = 60.0         # units/s: holding still (or a tiny adjustment)
_AK_SAME_FIGHT_S = 1.0        # the fight started less than this after your kill: same fight, the enemy traded you back
_UTIL_KILL = {"hegrenade", "inferno", "molotov", "incgrenade", "flashbang", "smokegrenade", "decoy"}


def _after_kill_kind(p: Prepared, d: pd.DataFrame, team_alive: dict) -> dict:
    """For deaths (index of d) that came within AFTER_KILL_WINDOW_S of the victim's own kill in that round,
    say what actually happened. The fight starts at the first damage between the two players (else the death).
    Who peeked is read from the replay frames (~8 per second): the peeker is the one moving in the half second
    before the fight, the holder is the one standing still. A peek is usually a sideways step out of cover,
    so speed is used, not the direction.
      repeek   - you moved into the fight while your killer was holding still: a real re-peek after your kill
      swung    - you were holding still and the enemy swung on you / pushed your spot
      both     - you both moved into the fight at the same time
      duel     - you both stood still: an angle you were both holding (often long range)
      tradeback- the fight started within 1 s of your kill: same fight, the enemy simply traded you back
      forced   - you were the last one alive, or a CT retake after the plant: you had to take the fight
      utility  - killed by a grenade or fire
    Deaths with no own kill shortly before are not in the result."""
    if d.empty:
        return {}
    tr = float(p.data.tickrate or 64)
    k = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]][["round", "tick", "attacker_steamid"]]
    kills_by = {key: np.sort(g["tick"].to_numpy()) for key, g in k.groupby(["round", "attacker_steamid"], sort=False)}
    h = p.hurts[p.hurts["enemy_dmg"]][["tick", "attacker_steamid", "user_steamid"]] if len(p.hurts) else None
    hurt_by = {}
    if h is not None and len(h):
        for (a_, u_), g in h.groupby(["attacker_steamid", "user_steamid"], sort=False):
            pair = tuple(sorted((str(a_), str(u_))))
            hurt_by.setdefault(pair, []).extend(g["tick"].tolist())
        hurt_by = {k_: np.sort(np.array(v_)) for k_, v_ in hurt_by.items()}
    fr = p.data.get_frames() if hasattr(p.data, "get_frames") else None
    pos = {}
    if fr is not None and not fr.empty:
        f = fr[["tick", "steamid", "X", "Y"]].dropna()
        pos = {s_: (g["tick"].to_numpy(), g["X"].to_numpy(), g["Y"].to_numpy()) for s_, g in f.groupby("steamid", sort=False)}
    plant_tick = dict(zip(p.plants["round"], p.plants["tick"])) if len(p.plants) else {}

    def at(sid, tick):
        tv = pos.get(sid)
        if tv is None:
            return None
        i = np.searchsorted(tv[0], tick, side="right") - 1
        if i < 0 or tick - tv[0][i] > tr / 2:
            return None
        return float(tv[1][i]), float(tv[2][i])

    def speed(sid, t1):
        t0 = t1 - int(_AK_LOOK_S * tr)
        a_, b_ = at(sid, t0), at(sid, t1)
        if a_ is None or b_ is None:
            return None
        return float(np.hypot(b_[0] - a_[0], b_[1] - a_[1])) / _AK_LOOK_S

    out = {}
    for i, x in d.iterrows():
        rn, me, tk = int(x["round"]), x["user_steamid"], int(x["tick"])
        kt = kills_by.get((rn, me))
        if kt is None:
            continue
        prev = kt[(kt < tk) & (kt >= tk - AFTER_KILL_WINDOW_S * tr)]
        if not len(prev):
            continue
        if str(x.get("weapon") or "") in _UTIL_KILL:
            out[i] = "utility"
            continue
        pt = plant_tick.get(rn)
        if team_alive.get(i) == 1 or (x.get("user_side") == "CT" and pt is not None and pt < tk):
            out[i] = "forced"
            continue
        enemy = x.get("attacker_steamid")
        start = tk
        hb = hurt_by.get(tuple(sorted((str(me), str(enemy)))))
        if hb is not None:
            hs = hb[(hb > prev.max()) & (hb <= tk)]
            if len(hs):
                start = int(hs.min())
        if start - int(prev.max()) < _AK_SAME_FIGHT_S * tr:
            out[i] = "tradeback"
            continue
        vs, es = speed(me, start), speed(enemy, start)
        if vs is None or es is None:
            continue
        if vs >= _AK_PEEK_SPEED and es < _AK_HOLD_SPEED:
            out[i] = "repeek"
        elif es >= _AK_PEEK_SPEED and vs < _AK_HOLD_SPEED:
            out[i] = "swung"
        elif vs >= _AK_PEEK_SPEED and es >= _AK_PEEK_SPEED:
            out[i] = "both"
        elif vs < _AK_HOLD_SPEED and es < _AK_HOLD_SPEED:
            out[i] = "duel"
        else:
            out[i] = "repeek" if vs >= es + 40 else "swung" if es >= vs + 40 else "duel"
    return out


def death_context(p: Prepared) -> pd.DataFrame:
    cached = getattr(p, "_death_context", None)
    if cached is not None:
        return cached
    out = _death_context(p)
    try:
        p._death_context = out
    except Exception:
        pass
    return out


def _death_context(p: Prepared) -> pd.DataFrame:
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
    reloads_by = {s: g["tick"].to_numpy() for s, g in reloads.groupby("user_steamid", sort=False)} if len(reloads) and "user_steamid" in reloads else {}
    fires_by = {s: g["tick"].to_numpy() for s, g in fires.groupby("user_steamid", sort=False)} if len(fires) and "user_steamid" in fires else {}
    blinds_by = {s: g for s, g in blinds.groupby("user_steamid", sort=False)} if len(blinds) else {}

    mate_dist = _nearest_mate_dist(p, d)
    after_kill = _after_kill_kind(p, d, dict(zip(d.index, d["team_alive"])))
    trade_range = p.cfg.get("trade_range_units", 1000.0)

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
        rl_t = reloads_by.get(sid)
        if rl_t is not None:
            cand = rl_t[(rl_t <= tk) & (rl_t >= tk - 3 * tr)]
            if len(cand):
                last_rl = int(cand.max())
                fr_t = fires_by.get(sid)
                if fr_t is None or not ((fr_t > last_rl) & (fr_t <= tk)).any():
                    tags.append("reloading")
        bl_s = blinds_by.get(sid)
        if bl_s is not None and len(bl_s):
            bl = bl_s[(bl_s["tick"] <= tk) & (bl_s["tick"] + bl_s["blind_duration"] * tr >= tk) & (bl_s["blind_duration"] > 0.7)]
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
        # "nobody traded you" is only a mistake when someone could have: a living teammate close enough to
        # swing on your killer. Dying alone far from the team is a positioning matter, not a missing trade.
        md = mate_dist.get(x.name)
        if not x["traded"] and md is not None and md <= trade_range:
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
            "mate_dist": None if md is None else round(float(md)),
            "after_kill": after_kill.get(x.name),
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

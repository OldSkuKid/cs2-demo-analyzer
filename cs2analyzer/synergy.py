"""Teammate synergy, trade pairs, duo CT site holds, and opponent head-to-head matchups."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .callouts import name as callout
from .history import DB, player_history


def _ids(mids) -> str:
    return ",".join("'" + str(m).replace("'", "") + "'" for m in mids) or "''"


def _trade_pairs(deaths: pd.DataFrame, sid: str, trade_ticks: int = 320):
    """Count (traded_for_them[mate], traded_by_them[mate], my_deaths_with, mate_deaths_with) from match deaths."""
    traded_for, traded_by = {}, {}
    if deaths.empty:
        return traded_for, traded_by
    deaths = deaths.sort_values(["match_id", "round", "tick"]).reset_index(drop=True)
    for (mid, rnd), g in deaths.groupby(["match_id", "round"], sort=False):
        tks = g["tick"].to_numpy(dtype="int64")
        vics = g["steamid"].to_numpy()
        kils = g["killer_steamid"].to_numpy()
        vsides = g["side"].to_numpy()
        n = len(g)
        for i in range(n):
            v_i, k_i, s_i, t_i = vics[i], kils[i], vsides[i], tks[i]
            if not k_i or v_i == k_i:
                continue
            for j in range(i + 1, n):
                if tks[j] - t_i > trade_ticks:
                    break
                if vics[j] == k_i and kils[j] and kils[j] != vics[j] and vsides[j] != s_i:
                    trader = kils[j]
                    if trader == sid and v_i != sid:
                        traded_for[v_i] = traded_for.get(v_i, 0) + 1
                    elif v_i == sid and trader != sid:
                        traded_by[trader] = traded_by.get(trader, 0) + 1
                    break
    return traded_for, traded_by


def _duo_ct_holds(pos: pd.DataFrame, pr: pd.DataFrame, sid: str, min_rounds: int = 4) -> list[dict]:
    """Identify CT site-hold partners by proximity during 12-28 s."""
    if pos.empty or pr.empty:
        return []
    mid_pos = pos[(pos["side"] == "CT") & (pos["t"] >= 12) & (pos["t"] <= 28)]
    if mid_pos.empty:
        return []
    agg = mid_pos.groupby(["match_id", "map", "round", "steamid"], sort=False).agg(
        x=("x", "median"),
        y=("y", "median"),
        place=("place", lambda s: s.mode().iloc[0] if s.notna().any() else None),
    ).reset_index()
    me_ct = agg[agg["steamid"] == sid]
    if me_ct.empty:
        return []
    pr_idx = pr.set_index(["match_id", "round", "steamid"])[["won", "kills", "died"]]
    by_mr = {k: g for k, g in agg.groupby(["match_id", "round"], sort=False)}
    rows = []
    for r in me_ct.itertuples(index=False):
        g = by_mr.get((r.match_id, int(r.round)))
        if g is None or len(g) < 2 or not r.place:
            continue
        mates = g[g["steamid"] != sid]
        if mates.empty:
            continue
        dists = np.hypot(mates["x"].to_numpy(float) - float(r.x), mates["y"].to_numpy(float) - float(r.y))
        best_i = int(np.argmin(dists))
        if dists[best_i] > 900:
            continue
        mate = mates.iloc[best_i]
        msid = mate["steamid"]
        if mate["place"] and mate["place"] != r.place and dists[best_i] > 650:
            continue
        me_st = pr_idx.loc[(r.match_id, int(r.round), sid)] if (r.match_id, int(r.round), sid) in pr_idx.index else None
        mt_st = pr_idx.loc[(r.match_id, int(r.round), msid)] if (r.match_id, int(r.round), msid) in pr_idx.index else None
        if me_st is None or mt_st is None:
            continue
        rows.append({
            "mate": msid, "map": r.map, "place": r.place,
            "won": bool(me_st["won"]),
            "survived": not bool(me_st["died"]),
            "kills": int(me_st["kills"]) + int(mt_st["kills"]),
            "deaths": int(me_st["died"]) + int(mt_st["died"]),
        })
    if not rows:
        return []
    df = pd.DataFrame(rows)
    out = []
    for (mate_sid, mp, pl), g in df.groupby(["mate", "map", "place"]):
        if len(g) < min_rounds:
            continue
        out.append({
            "steamid": mate_sid, "map": mp, "place": pl, "rounds": len(g),
            "win_pct": round(100 * float(g["won"].mean()), 1),
            "my_survival_pct": round(100 * float(g["survived"].mean()), 1),
            "duo_kd": round(float(g["kills"].sum()) / max(1, int(g["deaths"].sum())), 2),
        })
    out.sort(key=lambda x: (-x["rounds"], -x["win_pct"]))
    return out[:12]


def synergy_report(db: DB, steamid: str, maps: list[str] | None = None, last_n: int | None = None) -> dict:
    """Premade teammate synergy, duo CT holds, and head-to-head opponent matchups."""
    h = player_history(db, steamid)
    if h.empty:
        return {"matches": 0}
    if maps:
        h = h[h["map"].isin(maps)]
    if last_n:
        h = h.tail(int(last_n))
    mids = list(h["match_id"])
    if not mids:
        return {"matches": 0}
    ids = _ids(mids)
    pr = db.q(f'SELECT match_id, map, "round", steamid, side, won, kills, died FROM player_rounds WHERE match_id IN ({ids})')
    pm = db.q(f"SELECT match_id, steamid, name, rating FROM player_matches WHERE match_id IN ({ids})")
    deaths = db.q(f"""SELECT match_id, "round", tick, steamid, side, killer_steamid, headshot
                      FROM deaths WHERE match_id IN ({ids}) AND killer_steamid IS NOT NULL AND killer_steamid <> steamid""")
    pos = db.q(f"""SELECT match_id, map, "round", t, steamid, side, x, y, place
                   FROM positions WHERE match_id IN ({ids}) AND side = 'CT' AND t BETWEEN 12 AND 28""")

    names = pm.groupby("steamid")["name"].last().to_dict() if len(pm) else {}
    my_rating_overall = round(float(h["rating"].mean()), 2) if h["rating"].notna().any() else None
    my_res_by_match = dict(zip(h["match_id"], h["match_result"]))
    my_rat_by_match = dict(zip(h["match_id"], h["rating"]))

    teammates_out = []
    duo_holds = []
    if len(pr):
        me_pr = pr[pr["steamid"] == steamid][["match_id", "round", "side", "won", "died"]].rename(
            columns={"side": "my_side", "won": "my_won", "died": "my_died"})
        co = pr.merge(me_pr, on=["match_id", "round"])
        mates_co = co[(co["side"] == co["my_side"]) & (co["steamid"] != steamid)]
        traded_for, traded_by = _trade_pairs(deaths, steamid)

        # Deaths per match_id, round for me and mates
        d_rnd_keys = {(r.match_id, int(r.round), r.steamid) for r in deaths.itertuples(index=False)} if len(deaths) else set()
        rows = []
        for msid, g in mates_co.groupby("steamid"):
            m_set = set(g["match_id"].tolist())
            nm = len(m_set)
            wins = sum(1 for m in m_set if my_res_by_match.get(m) == "win")
            rats = [float(my_rat_by_match[m]) for m in m_set if pd.notna(my_rat_by_match.get(m))]
            my_d = sum(1 for r_ in g.itertuples(index=False) if (r_.match_id, int(r_.round), steamid) in d_rnd_keys)
            mt_d = sum(1 for r_ in g.itertuples(index=False) if (r_.match_id, int(r_.round), msid) in d_rnd_keys)
            tb = traded_by.get(msid, 0)
            tf = traded_for.get(msid, 0)
            rows.append({
                "steamid": msid, "name": names.get(msid, msid),
                "matches": nm, "wins": wins, "match_win_pct": round(100 * wins / nm, 1),
                "rounds": len(g), "round_win_pct": round(100 * float(g["my_won"].fillna(False).astype(bool).mean()), 1),
                "my_rating_with": round(float(np.mean(rats)), 2) if rats else None,
                "my_rating_overall": my_rating_overall,
                "traded_by_them": tb, "traded_for_them": tf,
                "my_deaths_together": my_d, "them_deaths_together": mt_d,
                "trade_rate_received_pct": round(100 * tb / my_d, 1) if my_d else None,
                "trade_rate_given_pct": round(100 * tf / mt_d, 1) if mt_d else None,
            })
        rows.sort(key=lambda x: (-x["matches"], -x["rounds"], -x["round_win_pct"]))
        multi = [r for r in rows if r["matches"] >= 2]
        teammates_out = multi if multi else rows[:5]

        min_r = 4 if len(mids) >= 3 else 2
        duo_holds = _duo_ct_holds(pos, pr, steamid, min_rounds=min_r)
        for dh in duo_holds:
            dh["name"] = names.get(dh["steamid"], dh["steamid"])

    # Opponent matchups
    nemesis, best_matchups = [], []
    if len(deaths):
        me_killed = deaths[deaths["killer_steamid"] == steamid]
        me_died = deaths[deaths["steamid"] == steamid]
        opps = set(me_killed["steamid"].tolist()) | set(me_died["killer_steamid"].tolist())
        opp_rows = []
        for osid in opps:
            if not osid or osid == steamid:
                continue
            mk = me_killed[me_killed["steamid"] == osid]
            md = me_died[me_died["killer_steamid"] == osid]
            k, d = len(mk), len(md)
            if k + d < (3 if len(mids) >= 3 else 2):
                continue
            opp_rows.append({
                "steamid": osid, "name": names.get(osid, osid),
                "kills": k, "deaths": d, "net": k - d,
                "kd": round(k / max(1, d), 2),
                "matches": len(set(mk["match_id"].tolist()) | set(md["match_id"].tolist())),
                "hs_against_pct": round(100 * float(md["headshot"].fillna(False).astype(bool).mean()), 1) if d else None,
            })
        nemesis = sorted([r for r in opp_rows if r["net"] < 0], key=lambda x: (x["net"], -x["deaths"]))[:6]
        best_matchups = sorted([r for r in opp_rows if r["net"] > 0], key=lambda x: (-x["net"], -x["kills"]))[:6]

    # Takeaways
    takeaways = []
    if teammates_out:
        best_duo = max(teammates_out, key=lambda x: (x["round_win_pct"], x["rounds"]))
        if best_duo["rounds"] >= 15:
            takeaways.append({
                "good": best_duo["round_win_pct"] >= 52,
                "en": f"Best duo synergy with {best_duo['name']}: {best_duo['round_win_pct']:.0f}% round win rate across {best_duo['rounds']} rounds ({best_duo['matches']} matches).",
                "zh": f"和 {best_duo['name']} 同隊配合最佳：{best_duo['matches']} 場 {best_duo['rounds']} 回合勝率達 {best_duo['round_win_pct']:.0f}%。",
            })
        tr_cands = [r for r in teammates_out if (r["my_deaths_together"] or 0) >= 8 and r["trade_rate_received_pct"] is not None]
        if tr_cands:
            top_tr = max(tr_cands, key=lambda x: x["trade_rate_received_pct"])
            takeaways.append({
                "good": top_tr["trade_rate_received_pct"] >= 20,
                "en": f"{top_tr['name']} trades {top_tr['trade_rate_received_pct']:.0f}% of your deaths ({top_tr['traded_by_them']}/{top_tr['my_deaths_together']}), and you trade {top_tr['traded_for_them']} of theirs.",
                "zh": f"{top_tr['name']} 幫你補槍的比例最高：{top_tr['trade_rate_received_pct']:.0f}%（{top_tr['traded_by_them']}/{top_tr['my_deaths_together']} 次），你幫他補了 {top_tr['traded_for_them']} 次。",
            })
    if duo_holds:
        dh = duo_holds[0]
        takeaways.append({
            "good": dh["win_pct"] >= 55,
            "en": f"Top CT site hold: {dh['map'].replace('de_', '')} {callout(dh['map'], dh['place'], 'en')} with {dh['name']} — {dh['win_pct']:.0f}% round win ({dh['rounds']} rounds, duo K/D {dh['duo_kd']}).",
            "zh": f"最常雙排守點：{dh['map'].replace('de_', '')} {callout(dh['map'], dh['place'], 'zh')} 搭 {dh['name']}，{dh['rounds']} 回合勝率 {dh['win_pct']:.0f}%（雙人 K/D {dh['duo_kd']}）。",
        })
    if nemesis:
        nem = nemesis[0]
        takeaways.append({
            "good": False,
            "en": f"Toughest opponent: {nem['name']} ({nem['kills']}-{nem['deaths']}, {nem['matches']} matches).",
            "zh": f"最難打的對手：{nem['name']}，交手戰績 {nem['kills']}-{nem['deaths']}（{nem['matches']} 場）。",
        })

    return {
        "matches": len(mids),
        "my_rating_overall": my_rating_overall,
        "teammates": teammates_out,
        "duo_holds": duo_holds,
        "nemesis": nemesis,
        "best_matchups": best_matchups,
        "takeaways": takeaways,
    }

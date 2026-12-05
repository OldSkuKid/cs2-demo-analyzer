"""Economy matchup analysis and Win Probability Added (WPA) round-impact model."""
from __future__ import annotations

import re

import pandas as pd

from .analysis import OTHER, Prepared, buy_types
from .history import DB, player_history

UTIL_COST = {"S": 300, "F": 200, "H": 300, "M": 500, "D": 50}
_UTIL_RE = re.compile(r"([SFHMD])(\d*)")


def _util_val(code) -> int:
    if not code:
        return 0
    return sum(UTIL_COST.get(m.group(1), 0) * (int(m.group(2)) if m.group(2) else 1)
               for m in _UTIL_RE.finditer(str(code)))

# P(T wins round) indexed by (t_alive, ct_alive, planted)
_PRE = {
    (5, 5): 0.49, (5, 4): 0.66, (5, 3): 0.81, (5, 2): 0.92, (5, 1): 0.98,
    (4, 5): 0.31, (4, 4): 0.49, (4, 3): 0.68, (4, 2): 0.84, (4, 1): 0.96,
    (3, 5): 0.17, (3, 4): 0.30, (3, 3): 0.49, (3, 2): 0.70, (3, 1): 0.90,
    (2, 5): 0.07, (2, 4): 0.15, (2, 3): 0.29, (2, 2): 0.49, (2, 1): 0.76,
    (1, 5): 0.02, (1, 4): 0.05, (1, 3): 0.11, (1, 2): 0.26, (1, 1): 0.50,
}
_POST = {
    (5, 5): 0.71, (5, 4): 0.83, (5, 3): 0.92, (5, 2): 0.97, (5, 1): 0.99,
    (4, 5): 0.55, (4, 4): 0.71, (4, 3): 0.84, (4, 2): 0.94, (4, 1): 0.99,
    (3, 5): 0.36, (3, 4): 0.52, (3, 3): 0.70, (3, 2): 0.86, (3, 1): 0.96,
    (2, 5): 0.18, (2, 4): 0.32, (2, 3): 0.50, (2, 2): 0.69, (2, 1): 0.88,
    (1, 5): 0.05, (1, 4): 0.12, (1, 3): 0.24, (1, 2): 0.45, (1, 1): 0.70,
}

BUY_PAIR_LABELS = {
    "pistol_vs_pistol": ("Pistol round", "手槍局"),
    "full_vs_full": ("Full buy vs Full buy", "長槍對長槍"),
    "full_vs_eco": ("Full buy vs Eco (anti-eco)", "打 Eco（優勢局）"),
    "full_vs_force": ("Full buy vs Force", "長槍打強起"),
    "force_vs_full": ("Force vs Full buy", "強起打長槍"),
    "force_vs_force": ("Force vs Force", "強起對強起"),
    "force_vs_eco": ("Force vs Eco", "強起打 Eco"),
    "eco_vs_full": ("Eco vs Full buy", "Eco 打長槍"),
    "eco_vs_force": ("Eco vs Force", "Eco 打強起"),
    "eco_vs_eco": ("Eco vs Eco", "Eco 對 Eco"),
}

IMPACT_COLS = [
    "round", "t", "killer_steamid", "killer_side", "victim_steamid", "victim_side",
    "t_alive_before", "ct_alive_before", "planted", "p_before", "p_after", "delta_pct",
    "buy_killer", "buy_victim",
]


def _ids(mids) -> str:
    return ",".join("'" + str(m).replace("'", "") + "'" for m in mids) or "''"


ROUND_TIME_S = 115.0      # mp_roundtime_defuse 1:55
BOMB_TIME_S = 40.0
DEFUSE_S = 7.5           # between kit (5 s) and no kit (10 s)


def win_prob(t_alive: int, ct_alive: int, planted: bool = False, time_left: float | None = None,
             bomb_left: float | None = None) -> float:
    """Return P(T wins the round) given live player counts, bomb plant status and the clock.

    The clock matters: late in a round T must still plant, and late after a plant CT may no longer
    have time to defuse. Without it every 1v1 is exactly 50% and every post-plant 1v1 70%."""
    t_c = max(0, min(5, int(t_alive)))
    ct_c = max(0, min(5, int(ct_alive)))
    if planted:
        # CT can only win by defusing: chance they still have the time for it
        can_defuse = 1.0 if bomb_left is None else min(1.0, max(0.0, (bomb_left - DEFUSE_S + 2.0) / 6.0))
        if t_c == 0:
            return 1.0 - 0.97 * can_defuse if ct_c else 1.0
        if ct_c == 0:
            return 1.0
        p = _POST[(t_c, ct_c)]
        return 1.0 - (1.0 - p) * can_defuse
    if t_c == 0:
        return 0.0
    if ct_c == 0:
        return 1.0
    p = _PRE[(t_c, ct_c)]
    if time_left is not None and time_left < 30:
        p *= max(0.03, time_left / 30.0)      # T still has to reach a site and plant
    return p


def round_impacts(p: Prepared) -> pd.DataFrame:
    """Compute Win Probability Added (WPA) for every live enemy kill in the match."""
    if p.deaths is None or p.deaths.empty or p.teams is None or p.teams.empty:
        return pd.DataFrame(columns=IMPACT_COLS)
    buys = buy_types(p)
    tr = float(p.data.tickrate)
    plant_tick = dict(zip(p.plants["round"].astype(int), p.plants["tick"].astype(int))) if len(p.plants) else {}
    teams_by_rnd = {int(rn): g for rn, g in p.teams.groupby("round", sort=False)}
    live_d = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]].sort_values("tick")
    deaths_by_rnd = {int(rn): g for rn, g in live_d.groupby("round", sort=False)} if len(live_d) else {}

    rows = []
    for rn, team in teams_by_rnd.items():
        alive = {sd: set(team[team["side"] == sd]["steamid"]) for sd in ("T", "CT")}
        dr = deaths_by_rnd.get(rn)
        if dr is None or dr.empty:
            continue
        pt = plant_tick.get(rn)
        for d in dr.itertuples(index=False):
            ks, vs = d.attacker_side, d.user_side
            if ks not in ("T", "CT") or vs not in ("T", "CT") or ks == vs:
                continue
            t_b, ct_b = len(alive["T"]), len(alive["CT"])
            planted = bool(pt is not None and int(d.tick) >= pt)
            clock = dict(time_left=ROUND_TIME_S - float(d.t),
                         bomb_left=(BOMB_TIME_S - (int(d.tick) - pt) / tr) if planted else None)
            pt_before = win_prob(t_b, ct_b, planted, **clock)
            alive[vs].discard(d.user_steamid)
            t_a, ct_a = len(alive["T"]), len(alive["CT"])
            pt_after = win_prob(t_a, ct_a, planted, **clock)
            if ks == "T":
                p_b, p_a = pt_before, pt_after
            else:
                p_b, p_a = 1.0 - pt_before, 1.0 - pt_after
            rows.append({
                "round": rn,
                "t": round(float(d.t), 1),
                "killer_steamid": d.attacker_steamid,
                "killer_side": ks,
                "victim_steamid": d.user_steamid,
                "victim_side": vs,
                "t_alive_before": t_b,
                "ct_alive_before": ct_b,
                "planted": planted,
                "p_before": round(p_b, 3),
                "p_after": round(p_a, 3),
                "delta_pct": round(100.0 * (p_a - p_b), 1),
                "buy_killer": buys.get((rn, ks)),
                "buy_victim": buys.get((rn, vs)),
            })
    return pd.DataFrame(rows, columns=IMPACT_COLS)


def player_match_wpa(impacts_df: pd.DataFrame, teams_df: pd.DataFrame) -> dict[str, float]:
    """Return net WPA per round (%) for every player in the match."""
    if teams_df is None or teams_df.empty:
        return {}
    rnds = teams_df.groupby("steamid")["round"].nunique().to_dict()
    if impacts_df is None or impacts_df.empty:
        return {sid: 0.0 for sid in rnds}
    pos = impacts_df.groupby("killer_steamid")["delta_pct"].sum().to_dict()
    neg = impacts_df.groupby("victim_steamid")["delta_pct"].sum().to_dict()
    return {sid: round((float(pos.get(sid, 0.0)) - float(neg.get(sid, 0.0))) / max(1, int(n)), 1)
            for sid, n in rnds.items()}


def match_economy_timeline(p: Prepared) -> dict:
    """Per-round T/CT equipment value & cash curve plus unused utility left unthrown on death."""
    fr = p.data.get_frames() if hasattr(p.data, "get_frames") else None
    buys = buy_types(p)
    sides = {(int(r), s): sd for r, s, sd in zip(p.teams["round"], p.teams["steamid"], p.teams["side"])} if len(p.teams) else {}
    tr = p.data.tickrate

    rounds_out = []
    if fr is not None and not fr.empty and not p.rounds.empty and "current_equip_value" in fr.columns:
        has_bal = "balance" in fr.columns
        for _, r in p.rounds.iterrows():
            rn = int(r["round"])
            target = int(r["freeze_end_tick"] + 2.5 * tr)
            sub = fr[(fr["tick"] >= target - 16) & (fr["tick"] <= target + 48)].drop_duplicates("steamid")
            eq_t = eq_ct = bal_t = bal_ct = 0
            for fr_row in sub.itertuples(index=False):
                sd = sides.get((rn, fr_row.steamid))
                ev = int(getattr(fr_row, "current_equip_value", 0) or 0)
                bv = int(getattr(fr_row, "balance", 0) or 0) if has_bal else 0
                if sd == "T":
                    eq_t += ev; bal_t += bv
                elif sd == "CT":
                    eq_ct += ev; bal_ct += bv
            tb = buys.get((rn, "T"))
            cb = buys.get((rn, "CT"))
            w = r["winner"]
            rounds_out.append({
                "round": rn,
                "t_equip": eq_t, "ct_equip": eq_ct,
                "t_cash": bal_t, "ct_cash": bal_ct,
                "t_buy": tb, "ct_buy": cb,
                "winner": w,
                "bad_force_t": bool(tb == "force" and cb == "full" and w != "T"),
                "bad_force_ct": bool(cb == "force" and tb == "full" and w != "CT"),
            })

    # Unused utility remaining at death
    unused_by_sid: dict[str, dict] = {}
    if fr is not None and not fr.empty and "util" in fr.columns and len(p.deaths):
        f_util = fr[fr["is_alive"].astype(bool)][["tick", "steamid", "util"]].sort_values("tick")
        by_sid = {s_: (g_["tick"].to_numpy(dtype="int64"), g_["util"].to_numpy())
                  for s_, g_ in f_util.groupby("steamid", sort=False)}
        d_ek = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]]
        acc: dict[str, list[int]] = {}
        for d in d_ek.itertuples(index=False):
            sid = d.user_steamid
            pf = by_sid.get(sid)
            if pf is None or not len(pf[0]):
                continue
            i = int(pf[0].searchsorted(int(d.tick), side="right")) - 1
            if i >= 0 and int(d.tick) - int(pf[0][i]) <= 64:
                val = _util_val(pf[1][i])
                acc.setdefault(sid, []).append(val)
        for sid, vals in acc.items():
            dw = sum(1 for v in vals if v > 0)
            unused_by_sid[sid] = {
                "total_val": int(sum(vals)),
                "avg_on_death": round(sum(vals) / len(vals)),
                "deaths_with_util": dw,
                "deaths": len(vals),
            }
    return {"rounds": rounds_out, "unused_util_by_sid": unused_by_sid}


def economy_report(db: DB, steamid: str, maps: list[str] | None = None, last_n: int | None = None) -> dict:
    """Win-probability swing (WPA), buy matchup matrix, and high/low-impact plays across matches."""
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
    imp = db.q(f"SELECT * FROM round_impacts WHERE match_id IN ({ids})")
    pr = db.q(f'SELECT match_id, "round", steamid, side, won, kills, died, buy FROM player_rounds WHERE match_id IN ({ids})')
    names = db.q(f"SELECT steamid, arg_max(name, match_id) name FROM player_matches WHERE match_id IN ({ids}) GROUP BY steamid")
    name_map = dict(zip(names["steamid"], names["name"])) if len(names) else {}

    rounds_me = int(h["rounds"].sum())
    lob_rounds = int(db.q(f"SELECT COALESCE(SUM(rounds), 0) r FROM player_matches WHERE match_id IN ({ids}) AND steamid <> ?", [steamid])["r"][0])

    def _wpa_stats(imp_df: pd.DataFrame, sid: str | None, is_lob: bool, rnds: int) -> dict:
        if imp_df.empty or not rnds:
            return {"net_wpa": 0.0, "pos_wpa": 0.0, "neg_wpa": 0.0, "high_impact_kill_pct": None, "exit_frag_pct": None}
        if is_lob:
            k_df = imp_df[imp_df["killer_steamid"] != sid]
            d_df = imp_df[imp_df["victim_steamid"] != sid]
        else:
            k_df = imp_df[imp_df["killer_steamid"] == sid]
            d_df = imp_df[imp_df["victim_steamid"] == sid]
        pos = float(k_df["delta_pct"].sum())
        neg = float(d_df["delta_pct"].sum())
        nk = len(k_df)
        return {
            "net_wpa": round((pos - neg) / rnds, 1),
            "pos_wpa": round(pos / rnds, 1),
            "neg_wpa": round(neg / rnds, 1),
            "kills": nk,
            "deaths": len(d_df),
            "high_impact_kill_pct": round(100 * float((k_df["delta_pct"] >= 15).mean()), 1) if nk else None,
            "exit_frag_pct": round(100 * float((k_df["delta_pct"] <= 5).mean()), 1) if nk else None,
        }

    me_wpa = _wpa_stats(imp, steamid, False, rounds_me)
    lob_wpa = _wpa_stats(imp, steamid, True, lob_rounds)

    # Buy matchup matrix
    matchups = []
    if len(pr) and pr["buy"].notna().any():
        # every round counts: a round whose buy is unknown goes into an "unknown" row instead of vanishing
        # (otherwise the table's K and D no longer add up to your totals)
        pr = pr.copy()
        pr["buy"] = pr["buy"].fillna("unknown")
        sb = pr[["match_id", "round", "side", "buy"]].drop_duplicates(["match_id", "round", "side"])
        sb_opp = sb.rename(columns={"side": "opp_side", "buy": "enemy_buy"})
        pr_m = pr.copy()
        pr_m["opp_side"] = pr_m["side"].map(OTHER)
        pr_m = pr_m.merge(sb_opp, on=["match_id", "round", "opp_side"], how="left")
        pr_m["enemy_buy"] = pr_m["enemy_buy"].fillna("unknown")
        pr_m["pair"] = pr_m["buy"] + "_vs_" + pr_m["enemy_buy"]
        pr_m.loc[pr_m["pair"].str.contains("unknown"), "pair"] = "unknown"

        # Per (match_id, round, steamid) net WPA
        if len(imp):
            kp = imp.groupby(["match_id", "round", "killer_steamid"])["delta_pct"].sum().rename("kp")
            dp = imp.groupby(["match_id", "round", "victim_steamid"])["delta_pct"].sum().rename("dp")
            pr_m = pr_m.merge(kp, left_on=["match_id", "round", "steamid"], right_index=True, how="left")
            pr_m = pr_m.merge(dp, left_on=["match_id", "round", "steamid"], right_index=True, how="left")
            pr_m["wpa"] = pr_m["kp"].fillna(0.0) - pr_m["dp"].fillna(0.0)
        else:
            pr_m["wpa"] = 0.0

        me_pr = pr_m[pr_m["steamid"] == steamid]
        lob_pr = pr_m[pr_m["steamid"] != steamid]
        for pair, g in me_pr.groupby("pair"):
            lg = lob_pr[lob_pr["pair"] == pair]
            en_l, zh_l = BUY_PAIR_LABELS.get(pair, ("Other / unknown buy", "其他 / 經濟不明") if pair == "unknown"
                                             else (pair.replace("_", " "), pair.replace("_", " ")))
            k_sum = int(g["kills"].sum())
            d_sum = int(g["died"].fillna(False).astype(bool).sum())
            matchups.append({
                "key": pair, "label": en_l, "label_zh": zh_l, "rounds": len(g),
                "win_pct": round(100 * float(g["won"].fillna(False).astype(bool).mean()), 1),
                "lobby_win_pct": round(100 * float(lg["won"].fillna(False).astype(bool).mean()), 1) if len(lg) else None,
                "kills": k_sum, "deaths": d_sum,
                "kd": round(k_sum / max(1, d_sum), 2),
                "avg_wpa": round(float(g["wpa"].mean()), 1),
            })
        matchups.sort(key=lambda x: -x["rounds"])

    # Biggest plays & costliest deaths
    def _fmt_play(r, role):
        t_a, c_a = int(r.t_alive_before), int(r.ct_alive_before)
        if role == "kill":
            mine, opp = (t_a, c_a) if r.killer_side == "T" else (c_a, t_a)
            other_sid = r.victim_steamid
        else:
            mine, opp = (t_a, c_a) if r.victim_side == "T" else (c_a, t_a)
            other_sid = r.killer_steamid
        state = f"{mine}v{opp}"
        return {
            "match_id": r.match_id, "map": r.map, "round": int(r.round), "t": float(r.t),
            "state": state, "post_plant": bool(r.planted), "delta_pct": float(r.delta_pct),
            "other_name": name_map.get(other_sid, other_sid),
            "buy_killer": r.buy_killer, "buy_victim": r.buy_victim,
        }

    me_k = imp[imp["killer_steamid"] == steamid].sort_values("delta_pct", ascending=False).head(5) if len(imp) else imp
    me_d = imp[imp["victim_steamid"] == steamid].sort_values("delta_pct", ascending=False).head(5) if len(imp) else imp
    top_plays = [_fmt_play(r, "kill") for r in me_k.itertuples(index=False)] if len(me_k) else []
    worst_deaths = [_fmt_play(r, "death") for r in me_d.itertuples(index=False)] if len(me_d) else []

    # Takeaways
    takeaways = []
    if rounds_me >= 10:
        if me_wpa["net_wpa"] >= 1.5:
            takeaways.append({"good": True,
                              "en": f"High round-impact player: +{me_wpa['net_wpa']:.1f}% net win-probability swing per round (lobby {lob_wpa['net_wpa']:+.1f}%).",
                              "zh": f"高影響力擊殺：每回合平均幫隊伍多贏 {me_wpa['net_wpa']:+.1f}% 勝率（全場平均 {lob_wpa['net_wpa']:+.1f}%）。"})
        elif me_wpa["net_wpa"] <= -1.5:
            takeaways.append({"good": False,
                              "en": f"Negative round swing ({me_wpa['net_wpa']:+.1f}% per round): deaths are costing {me_wpa['neg_wpa']:.1f}%/round vs {me_wpa['pos_wpa']:.1f}%/round from kills.",
                              "zh": f"回合影響力偏低（每回合 {me_wpa['net_wpa']:+.1f}%）：陣亡平均掉 {me_wpa['neg_wpa']:.1f}% 勝率，高於擊殺賺回的 {me_wpa['pos_wpa']:.1f}%。"})
        if me_wpa["exit_frag_pct"] is not None and lob_wpa["exit_frag_pct"] is not None:
            if me_wpa["exit_frag_pct"] >= max(30.0, lob_wpa["exit_frag_pct"] + 8.0) and me_wpa.get("kills", 0) >= 15:
                takeaways.append({"good": False,
                                  "en": f"{me_wpa['exit_frag_pct']:.0f}% of your kills moved win probability by ≤5% (lobby {lob_wpa['exit_frag_pct']:.0f}%) — many were low-leverage or exit frags.",
                                  "zh": f"你的擊殺中有 {me_wpa['exit_frag_pct']:.0f}% 對回合勝率改變 ≤5%（全場 {lob_wpa['exit_frag_pct']:.0f}%）——偏多低影響力或殘局尾刀。"})
    anti = next((m for m in matchups if m["key"] == "full_vs_eco"), None)
    if anti and anti["rounds"] >= 8 and anti["lobby_win_pct"] is not None:
        if anti["win_pct"] + 8 <= anti["lobby_win_pct"]:
            takeaways.append({"good": False,
                              "en": f"Anti-eco slip-ups: {anti['win_pct']:.0f}% win rate in full vs eco rounds (lobby {anti['lobby_win_pct']:.0f}%).",
                              "zh": f"打 Eco 局翻車偏多：長槍打 Eco 只贏 {anti['win_pct']:.0f}%（全場 {anti['lobby_win_pct']:.0f}%），注意清近點和抱團補槍。"})
    frc = next((m for m in matchups if m["key"] == "force_vs_full"), None)
    if frc and frc["rounds"] >= 8 and frc["lobby_win_pct"] is not None and frc["win_pct"] >= frc["lobby_win_pct"] + 10:
        takeaways.append({"good": True,
                          "en": f"Strong force-buy threat: {frc['win_pct']:.0f}% round wins vs full-bought enemies (lobby {frc['lobby_win_pct']:.0f}%).",
                          "zh": f"強起局表現出色：強起打長槍勝率 {frc['win_pct']:.0f}%（全場 {frc['lobby_win_pct']:.0f}%）。"})

    # Clutch anatomy (1v1 / 1v2 / 1v3+ & post-plant vs retake)
    cl_df = db.q(f'SELECT match_id, map, "round", steamid, side, vs, t, won, post_plant FROM clutches WHERE match_id IN ({ids})')
    clutch_anatomy = {"attempts": 0, "won": 0, "by_vs": [], "by_context": [], "clips": []}
    if len(cl_df):
        me_cl = cl_df[cl_df["steamid"] == steamid].copy()
        lob_cl = cl_df[cl_df["steamid"] != steamid].copy()
        if len(me_cl):
            me_cl["won_b"] = me_cl["won"].fillna(False).astype(bool)
            me_cl["pp_b"] = me_cl["post_plant"].fillna(False).astype(bool)
            if len(lob_cl):
                lob_cl["won_b"] = lob_cl["won"].fillna(False).astype(bool)
            by_vs = []
            for label, pred in (("1v1", lambda s: s == 1), ("1v2", lambda s: s == 2), ("1v3+", lambda s: s >= 3)):
                sub = me_cl[pred(me_cl["vs"])]
                lsub = lob_cl[pred(lob_cl["vs"])] if len(lob_cl) else lob_cl
                if len(sub):
                    by_vs.append({
                        "key": label, "attempts": int(len(sub)), "won": int(sub["won_b"].sum()),
                        "win_pct": round(100.0 * float(sub["won_b"].mean()), 1),
                        "lobby_win_pct": round(100.0 * float(lsub["won_b"].mean()), 1) if len(lsub) else None,
                    })
            by_ctx = []
            for key, en, zh, msk in (
                ("t_pp", "T post-plant", "T 方下包後守包", (me_cl["side"] == "T") & me_cl["pp_b"]),
                ("ct_retake", "CT retake", "CT 殘局回防", (me_cl["side"] == "CT") & me_cl["pp_b"]),
                ("pre_plant", "Pre-plant / neutral", "下包前殘局", ~me_cl["pp_b"]),
            ):
                sub = me_cl[msk]
                if len(sub):
                    by_ctx.append({
                        "key": key, "label": en, "label_zh": zh, "attempts": int(len(sub)),
                        "won": int(sub["won_b"].sum()), "win_pct": round(100.0 * float(sub["won_b"].mean()), 1),
                    })
            clips_df = me_cl.sort_values(["won_b", "vs"], ascending=[False, False]).head(6)
            clips = [{
                "match_id": r.match_id, "map": r.map, "round": int(r.round), "t": round(float(r.t), 1),
                "side": r.side, "vs": int(r.vs), "won": bool(r.won_b), "post_plant": bool(r.pp_b),
            } for r in clips_df.itertuples(index=False)]
            clutch_anatomy = {
                "attempts": int(len(me_cl)), "won": int(me_cl["won_b"].sum()),
                "win_pct": round(100.0 * float(me_cl["won_b"].mean()), 1),
                "by_vs": by_vs, "by_context": by_ctx, "clips": clips,
            }

    return {
        "matches": len(mids),
        "rounds": rounds_me,
        "summary": me_wpa,
        "lobby": lob_wpa,
        "matchups": matchups,
        "top_plays": top_plays,
        "worst_deaths": worst_deaths,
        "clutch_anatomy": clutch_anatomy,
        "takeaways": takeaways,
    }

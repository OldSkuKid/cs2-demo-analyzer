"""Economy matchup analysis and Win Probability Added (WPA) round-impact model."""
from __future__ import annotations

import pandas as pd

from .analysis import OTHER, Prepared, buy_types
from .history import DB, player_history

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


def win_prob(t_alive: int, ct_alive: int, planted: bool = False) -> float:
    """Return P(T wins the round) given live player counts and bomb plant status."""
    t_c = max(0, min(5, int(t_alive)))
    ct_c = max(0, min(5, int(ct_alive)))
    if t_c == 0 and ct_c == 0:
        return 1.0 if planted else 0.0
    if t_c == 0:
        return 0.0
    if ct_c == 0:
        return 1.0
    table = _POST if planted else _PRE
    return table[(t_c, ct_c)]


def round_impacts(p: Prepared) -> pd.DataFrame:
    """Compute Win Probability Added (WPA) for every live enemy kill in the match."""
    if p.deaths is None or p.deaths.empty or p.teams is None or p.teams.empty:
        return pd.DataFrame(columns=IMPACT_COLS)
    buys = buy_types(p)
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
            pt_before = win_prob(t_b, ct_b, planted)
            alive[vs].discard(d.user_steamid)
            t_a, ct_a = len(alive["T"]), len(alive["CT"])
            pt_after = win_prob(t_a, ct_a, planted)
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
        sb = pr[["match_id", "round", "side", "buy"]].dropna(subset=["buy"]).drop_duplicates(["match_id", "round", "side"])
        sb_opp = sb.rename(columns={"side": "opp_side", "buy": "enemy_buy"})
        pr_m = pr[pr["buy"].notna()].copy()
        pr_m["opp_side"] = pr_m["side"].map(OTHER)
        pr_m = pr_m.merge(sb_opp, on=["match_id", "round", "opp_side"], how="inner")
        pr_m["pair"] = pr_m["buy"] + "_vs_" + pr_m["enemy_buy"]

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
            en_l, zh_l = BUY_PAIR_LABELS.get(pair, (pair.replace("_", " "), pair.replace("_", " ")))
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
        state = f"{mine}v{opp}" + (" post-plant" if r.planted else "")
        return {
            "match_id": r.match_id, "map": r.map, "round": int(r.round), "t": float(r.t),
            "state": state, "delta_pct": float(r.delta_pct),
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

    return {
        "matches": len(mids),
        "rounds": rounds_me,
        "summary": me_wpa,
        "lobby": lob_wpa,
        "matchups": matchups,
        "top_plays": top_plays,
        "worst_deaths": worst_deaths,
        "takeaways": takeaways,
    }

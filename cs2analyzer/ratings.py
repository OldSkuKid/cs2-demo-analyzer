"""Multi-system CS2 ratings & 5-pillar skill profile (HLTV 3.0, Leetify, RWS, Scope/Refrag style)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .economy import round_impacts
from .history import DB, player_history
from .utility import match_utility_summary, utility_summary

_ECO_WEIGHT = {
    ("full", "eco"): 0.45,
    ("full", "force"): 0.75,
    ("force", "eco"): 0.75,
    ("full", "full"): 1.00,
    ("force", "force"): 1.00,
    ("eco", "eco"): 1.00,
    ("pistol", "pistol"): 1.00,
    ("force", "full"): 1.35,
    ("eco", "force"): 1.35,
    ("pistol", "full"): 1.35,
    ("eco", "full"): 1.65,
}

ARCHETYPES = {
    "awp_turret": (
        "AWP Specialist", "狙擊核心",
        "Holds high-value angles with low pre-aim deviation; impact centers on opening picks and survival.",
        "預瞄極穩、以大狙開局拿首殺與高存活率為核心打法，是隊伍的火力支點。",
    ),
    "explosive_entry": (
        "Explosive Entry", "破點突破手",
        "Constantly initiates early duels and gains opening round swing for the team.",
        "高頻參與首殺對槍並替隊伍打開進攻空間，打法偏主動具侵略性。",
    ),
    "clutch_closer": (
        "Clutch Closer", "殘局收割者",
        "Thrives in late-round pressure situations with strong win-probability swing when rounds narrow.",
        "在殘局與人數劣勢下冷靜穩定，關鍵回合勝率貢獻高。",
    ),
    "tactical_support": (
        "Tactical Support", "戰術道具輔助",
        "Creates space via flashes, grenade damage, and timely teammate trades.",
        "擅長用道具、補槍與站位協助隊友贏得對槍，是穩定的團隊潤滑劑。",
    ),
    "site_anchor": (
        "Disciplined Anchor", "穩健防線核心",
        "High survival rate and clean positioning; rarely dies out of position or untraded.",
        "站位紀律性高、極少無謂陣亡或孤立失位，是隊伍最穩的防線。",
    ),
    "balanced_playmaker": (
        "All-Round Playmaker", "全能主攻手",
        "Balanced rifle mechanics, steady utility timing, and consistent multi-round impact.",
        "步槍對槍、道具與殘局均衡發展，能配合戰術切換突破或補防角色。",
    ),
}


def _ids(mids) -> str:
    return ",".join("'" + str(m).replace("'", "") + "'" for m in mids) or "''"


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(v)))


def _lin(v: float | None, bad: float, good: float) -> float:
    """Map metric `v` linearly to 0..100 where `bad` -> 20 and `good` -> 90."""
    if v is None or pd.isna(v):
        return 50.0
    if abs(good - bad) < 1e-9:
        return 50.0
    score = 20.0 + 70.0 * (float(v) - bad) / (good - bad)
    return _clamp(score, 5.0, 99.0)


def _eco_weight(bk, bv) -> float:
    if not bk or not bv:
        return 1.0
    return _ECO_WEIGHT.get((str(bk), str(bv)), 1.0)


def _trade_denials(df: pd.DataFrame, col_sid: str = "killer_steamid") -> dict[str, int]:
    """Count rapid <=5s multi-kills (2+ kills in 5s = denying enemy trades)."""
    if df is None or df.empty:
        return {}
    s = df.sort_values(["round", "t"] if "match_id" not in df.columns else ["match_id", "round", "t"])
    out: dict[str, int] = {}
    grp_cols = ["match_id", "round", col_sid] if "match_id" in s.columns else ["round", col_sid]
    for keys, g in s.groupby(grp_cols, sort=False):
        if len(g) < 2:
            continue
        ts = g["t"].to_numpy(dtype=float)
        cnt = int((np.diff(ts) <= 5.0).sum())
        if cnt:
            sid = keys[-1]
            out[sid] = out.get(sid, 0) + cnt
    return out


def _hltv3(rounds: int, kills: int, eco_adj_kills: float, deaths: int, adr: float, kast: float,
           mk_rows: pd.DataFrame, net_wpa: float) -> tuple[float | None, dict]:
    if not rounds:
        return None, {}
    eco_kpr = eco_adj_kills / rounds
    dpr = deaths / rounds
    eco_sub = _clamp(eco_kpr / 0.68, 0.2, 2.2)
    dmg_sub = _clamp(adr / 74.0, 0.2, 2.2)
    surv_sub = _clamp((1.0 - dpr) / 0.34, 0.2, 2.0)
    kast_sub = _clamp(kast / 71.0, 0.2, 1.6)
    swing_sub = _clamp(1.0 + net_wpa / 8.0, 0.25, 2.2)

    if mk_rows is not None and len(mk_rows):
        ks = pd.to_numeric(mk_rows["kills"], errors="coerce").fillna(0)
        k2 = int((ks == 2).sum())
        k3 = int((ks == 3).sum())
        k4 = int((ks == 4).sum())
        k5 = int((ks >= 5).sum())
        mk_idx = (1.4 * k2 + 2.8 * k3 + 4.5 * k4 + 7.0 * k5) / rounds
        mk_sub = _clamp(0.58 + mk_idx / 0.62, 0.45, 2.2)
    else:
        mk_sub = 1.0

    r3 = 0.24 * eco_sub + 0.16 * dmg_sub + 0.15 * surv_sub + 0.16 * kast_sub + 0.13 * mk_sub + 0.16 * swing_sub
    return round(r3, 2), {
        "eco_kills": round(eco_sub, 2),
        "damage": round(dmg_sub, 2),
        "survival": round(surv_sub, 2),
        "kast": round(kast_sub, 2),
        "multi_kill": round(mk_sub, 2),
        "round_swing": round(swing_sub, 2),
    }


def _rws_for_player(pr: pd.DataFrame, sid: str) -> float | None:
    """Won-round share of team impact points (kills + bomb plants) scaled 0..100 across played rounds."""
    if pr is None or pr.empty:
        return None
    me = pr[pr["steamid"] == sid]
    if me.empty:
        return None
    n_rounds = len(me)
    won = pr[pr["won"].fillna(False).astype(bool)].copy()
    if won.empty:
        return 0.0
    mcol = ["match_id", "round", "side"] if "match_id" in pr.columns else ["round", "side"]
    won["_pts"] = pd.to_numeric(won["kills"], errors="coerce").fillna(0) + 0.35 * won["planted"].fillna(False).astype(int)
    team_pts = won.groupby(mcol)["_pts"].sum().rename("_tpts")
    me_won = won[won["steamid"] == sid].merge(team_pts, on=mcol, how="left")
    if me_won.empty:
        return 0.0
    shares = np.where(me_won["_tpts"] > 0, me_won["_pts"] / me_won["_tpts"] * 100.0, 20.0)
    return round(float(shares.sum()) / max(1, n_rounds), 1)


def _leetify(net_wpa: float, lob_wpa: float, op_win: float | None, lob_op_win: float | None,
             clutch_pct: float | None, util_score: float | None, lob_util: float | None,
             untraded_pct: float | None, lob_untraded: float | None) -> float:
    swing_diff = (net_wpa - lob_wpa) * 0.30
    op_diff = ((op_win or 50.0) - (lob_op_win or 50.0)) * 0.018 if op_win is not None else 0.0
    cl_diff = ((clutch_pct or 22.0) - 22.0) * 0.012 if clutch_pct is not None else 0.0
    ut_diff = ((util_score or 50.0) - (lob_util or 50.0)) * 0.030 if util_score is not None and lob_util is not None else 0.0
    tr_diff = ((lob_untraded or 65.0) - (untraded_pct or 65.0)) * 0.020 if untraded_pct is not None and lob_untraded is not None else 0.0
    return round(swing_diff + op_diff + cl_diff + ut_diff + tr_diff, 2)


def _classify_archetype(weapon_role: str, pr_me: pd.DataFrame, pillars: dict) -> dict:
    key = "balanced_playmaker"
    tags = []
    if weapon_role == "awper":
        key = "awp_turret"
        tags = ["AWP", "Angle Hold"]
    else:
        entry_share = float((pr_me["role"] == "entry").mean()) if len(pr_me) and "role" in pr_me else 0.0
        anchor_share = float((pr_me["role"] == "anchor").mean()) if len(pr_me) and "role" in pr_me else 0.0
        if pillars["opening"] >= 62 and entry_share >= 0.24:
            key = "explosive_entry"
            tags = ["Entry", "Space Maker"]
        elif pillars["clutch"] >= 64 and pillars["clutch"] >= pillars["opening"] + 6:
            key = "clutch_closer"
            tags = ["Clutch", "Late Round"]
        elif pillars["utility"] >= 62 and pillars["positioning"] >= 58:
            key = "tactical_support"
            tags = ["Utility", "Trade Support"]
        elif anchor_share >= 0.50 and pillars["positioning"] >= 60:
            key = "site_anchor"
            tags = ["Anchor", "High Survival"]
        else:
            key = "balanced_playmaker"
            tags = ["Rifler", "Versatile"]
    en_t, zh_t, en_d, zh_d = ARCHETYPES[key]
    return {"key": key, "title": en_t, "title_zh": zh_t, "desc": en_d, "desc_zh": zh_d, "tags": tags}


def _aim_pillar(aim_d: dict, hs_pct: float, awp: bool) -> float:
    mv = aim_d.get("first_moving_pct")
    cs = None if mv is None else 100.0 - float(mv)
    pre = aim_d.get("pre_aim_deg_median")
    hl = aim_d.get("head_level_pct")
    ttd = aim_d.get("ttd_ms_median")
    fb = aim_d.get("first_bullet_hit_pct")
    acc = aim_d.get("accuracy")
    parts = [
        (_lin(cs, 45.0, 82.0), 0.24),
        (_lin(pre, 6.0, 1.5), 0.22),
        (_lin(ttd, 460.0, 230.0), 0.20),
        (_lin(fb, 12.0, 32.0), 0.16),
    ]
    if awp:
        parts.append((_lin(acc, 20.0, 50.0), 0.18))
    else:
        parts.append((_lin(hl, 20.0, 58.0), 0.10))
        parts.append((_lin(hs_pct, 25.0, 58.0), 0.08))
    return round(sum(s * w for s, w in parts) / sum(w for _, w in parts), 1)


def player_ratings(db: DB, steamid: str, maps: list[str] | None = None, last_n: int | None = None) -> dict:
    """Comprehensive HLTV 2.0/3.0, Leetify, RWS, 5-pillar profile, and archetype DNA for one player."""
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
    n_matches = len(h)
    rounds = int(h["rounds"].sum())
    kills = int(h["kills"].sum())
    deaths = int(h["deaths"].sum())
    adr = float(h["adr"].mean()) if len(h) else 0.0
    kast = float(h["kast"].mean()) if len(h) else 0.0
    hs_pct = float(h["hs_pct"].mean()) if len(h) else 0.0
    r2 = round(float(h["rating"].mean()), 2) if h["rating"].notna().any() else None

    pm_lob = db.q(f"SELECT * FROM player_matches WHERE match_id IN ({ids}) AND steamid <> ?", [steamid])
    lob_rounds = int(pm_lob["rounds"].sum()) if len(pm_lob) else 0
    lob_kills = int(pm_lob["kills"].sum()) if len(pm_lob) else 0
    lob_deaths = int(pm_lob["deaths"].sum()) if len(pm_lob) else 0
    lob_adr = float(pm_lob["adr"].mean()) if len(pm_lob) else 72.0
    lob_kast = float(pm_lob["kast"].mean()) if len(pm_lob) else 70.0
    lob_hs = float(pm_lob["hs_pct"].mean()) if len(pm_lob) else 38.0
    lob_r2 = round(float(pm_lob["rating"].mean()), 2) if len(pm_lob) and pm_lob["rating"].notna().any() else 1.0

    pr = db.q(f'SELECT match_id, "round", steamid, side, won, kills, died, role, planted FROM player_rounds WHERE match_id IN ({ids})')
    pr_me = pr[pr["steamid"] == steamid] if len(pr) else pr
    pr_lob = pr[pr["steamid"] != steamid] if len(pr) else pr

    imp = db.q(f"SELECT * FROM round_impacts WHERE match_id IN ({ids})")
    deaths_df = db.q(f"SELECT match_id, steamid, killer_steamid, adv, traded, tags FROM deaths WHERE match_id IN ({ids}) AND killer_steamid IS NOT NULL")

    # Eco-adjusted kills & WPA
    if len(imp):
        me_k = imp[imp["killer_steamid"] == steamid]
        me_d = imp[imp["victim_steamid"] == steamid]
        eco_kills_me = float(sum(_eco_weight(bk, bv) for bk, bv in zip(me_k["buy_killer"], me_k["buy_victim"])))
        pos_me = float(me_k["delta_pct"].sum())
        neg_me = float(me_d["delta_pct"].sum())
        net_wpa = (pos_me - neg_me) / max(1, rounds)
        high_imp_pct = round(100 * float((me_k["delta_pct"] >= 15).mean()), 1) if len(me_k) else None
        exit_frag_pct = round(100 * float((me_k["delta_pct"] <= 5).mean()), 1) if len(me_k) else None

        lob_k = imp[imp["killer_steamid"] != steamid]
        lob_d = imp[imp["victim_steamid"] != steamid]
        eco_kills_lob = float(sum(_eco_weight(bk, bv) for bk, bv in zip(lob_k["buy_killer"], lob_k["buy_victim"])))
        lob_wpa = (float(lob_k["delta_pct"].sum()) - float(lob_d["delta_pct"].sum())) / max(1, lob_rounds)
        lob_hi_pct = round(100 * float((lob_k["delta_pct"] >= 15).mean()), 1) if len(lob_k) else None
        lob_exit_pct = round(100 * float((lob_k["delta_pct"] <= 5).mean()), 1) if len(lob_k) else None
        trade_denials = _trade_denials(me_k, "killer_steamid").get(steamid, 0)
    else:
        eco_kills_me, eco_kills_lob = float(kills), float(lob_kills)
        net_wpa, lob_wpa = 0.0, 0.0
        high_imp_pct = exit_frag_pct = lob_hi_pct = lob_exit_pct = None
        trade_denials = 0

    eco_kd = round(eco_kills_me / max(1, deaths), 2)
    lob_eco_kd = round(eco_kills_lob / max(1, lob_deaths), 2) if lob_rounds else 1.0

    r3, sub3 = _hltv3(rounds, kills, eco_kills_me, deaths, adr, kast, pr_me, net_wpa)
    lob_r3, _ = _hltv3(lob_rounds, lob_kills, eco_kills_lob, lob_deaths, lob_adr, lob_kast, pr_lob, lob_wpa)
    rws = _rws_for_player(pr, steamid)

    # Opening & clutches
    op_k = int(h["opening_kills"].sum())
    op_d = int(h["opening_deaths"].sum())
    op_win = round(100 * op_k / (op_k + op_d), 1) if (op_k + op_d) else None
    op_att_rate = round(100 * (op_k + op_d) / max(1, rounds), 1)
    lob_op_k = int(pm_lob["opening_kills"].sum()) if len(pm_lob) else 0
    lob_op_d = int(pm_lob["opening_deaths"].sum()) if len(pm_lob) else 0
    lob_op_win = round(100 * lob_op_k / (lob_op_k + lob_op_d), 1) if (lob_op_k + lob_op_d) else 50.0

    cl_w = int(h["clutches_won"].sum())
    cl_a = int(h["clutches_attempted"].sum())
    cl_pct = round(100 * cl_w / cl_a, 1) if cl_a else None

    # Utility & aim summaries (reusing existing modules)
    ut = utility_summary(db, steamid, maps=maps, last_n=last_n)
    util_score = ut.get("score")
    lob_util = (ut.get("lobby") or {}).get("score")

    from .overview import aim_overview
    aim_w = f"steamid = '{steamid}' AND match_id IN ({ids})"
    aim_d = aim_overview(db, steamid, mids, aim_w, rounds)
    lob_aim = aim_d.get("lobby") or {}
    awp = aim_d.get("weapon_role") == "awper"

    # Positioning metrics from deaths
    me_untraded = float(h["untraded_rate"].mean()) if h["untraded_rate"].notna().any() else None
    lob_untraded = float(pm_lob["untraded_rate"].mean()) if len(pm_lob) and pm_lob["untraded_rate"].notna().any() else None

    def _death_rates(sub_d: pd.DataFrame, rnds: int) -> tuple[float, float, float]:
        if sub_d.empty or not rnds:
            return 0.0, 0.0, 0.0
        tags = sub_d["tags"].fillna("")
        back_pct = 100 * float(tags.str.contains("caught_facing_away", regex=False).sum()) / len(sub_d)
        off_pct = 100 * float(tags.str.contains("knife_out|nade_out|reloading", regex=True).sum()) / len(sub_d)
        adv_pct = 100 * float((pd.to_numeric(sub_d["adv"], errors="coerce").fillna(0) >= 1).sum()) / len(sub_d)
        return back_pct, off_pct, adv_pct

    me_dead = deaths_df[deaths_df["steamid"] == steamid]
    lob_dead = deaths_df[deaths_df["steamid"] != steamid]
    me_back, me_off, me_adv = _death_rates(me_dead, rounds)
    lob_back, lob_off, lob_adv = _death_rates(lob_dead, lob_rounds)
    surv_pct = round(100 * (1.0 - deaths / max(1, rounds)), 1)
    lob_surv = round(100 * (1.0 - lob_deaths / max(1, lob_rounds)), 1) if lob_rounds else 34.0

    # 5 Pillars (0..100)
    pillars_me = {
        "aim": _aim_pillar(aim_d, hs_pct, awp),
        "positioning": round(0.32 * _lin(100 - (me_untraded or 60), 20, 60) + 0.24 * _lin(me_back, 42, 12)
                             + 0.22 * _lin(me_off, 18, 2) + 0.22 * _lin(surv_pct, 22, 48), 1),
        "utility": float(util_score) if util_score is not None else 50.0,
        "opening": round(0.60 * _lin(op_win, 34, 64) + 0.20 * _lin(op_att_rate, 10, 28)
                         + 0.20 * _lin(100 * int(h["early_deaths_ct"].sum()) / max(1, int(h["rounds_ct"].sum())), 32, 8), 1),
        "clutch": round(0.38 * _lin(cl_pct, 8, 42) + 0.34 * _lin(net_wpa, -4.5, 4.5)
                        + 0.28 * _lin(high_imp_pct, 15, 48), 1),
    }
    pillars_lob = {
        "aim": _aim_pillar(lob_aim, lob_hs, False),
        "positioning": round(0.32 * _lin(100 - (lob_untraded or 60), 20, 60) + 0.24 * _lin(lob_back, 42, 12)
                             + 0.22 * _lin(lob_off, 18, 2) + 0.22 * _lin(lob_surv, 22, 48), 1),
        "utility": float(lob_util) if lob_util is not None else 50.0,
        "opening": round(0.60 * _lin(lob_op_win, 34, 64) + 0.40 * 50.0, 1),
        "clutch": round(0.38 * 50.0 + 0.34 * _lin(lob_wpa, -4.5, 4.5) + 0.28 * _lin(lob_hi_pct, 15, 48), 1),
    }

    leet = _leetify(net_wpa, lob_wpa, op_win, lob_op_win, cl_pct, util_score, lob_util, me_untraded, lob_untraded)
    archetype = _classify_archetype(aim_d.get("weapon_role", "rifler"), pr_me, pillars_me)

    return {
        "matches": n_matches,
        "rounds": rounds,
        "rating_2": r2,
        "lobby_rating_2": lob_r2,
        "rating_3": r3,
        "lobby_rating_3": lob_r3,
        "subratings_3": sub3,
        "leetify": leet,
        "rws": rws,
        "eco_adj_kd": eco_kd,
        "lobby_eco_kd": lob_eco_kd,
        "net_wpa": round(net_wpa, 1),
        "lobby_net_wpa": round(lob_wpa, 1),
        "high_impact_kill_pct": high_imp_pct,
        "exit_frag_pct": exit_frag_pct,
        "lobby_exit_frag_pct": lob_exit_pct,
        "trade_denials": trade_denials,
        "utility_grade": ut.get("grade"),
        "utility_score": util_score,
        "weapon_role": aim_d.get("weapon_role", "rifler"),
        "archetype": archetype,
        "pillars": [
            {"key": "aim", "label": "Aim", "label_zh": "槍法", "you": pillars_me["aim"], "lobby": pillars_lob["aim"]},
            {"key": "positioning", "label": "Positioning", "label_zh": "站位", "you": pillars_me["positioning"], "lobby": pillars_lob["positioning"]},
            {"key": "utility", "label": "Utility", "label_zh": "道具", "you": pillars_me["utility"], "lobby": pillars_lob["utility"]},
            {"key": "opening", "label": "Opening", "label_zh": "首殺", "you": pillars_me["opening"], "lobby": pillars_lob["opening"]},
            {"key": "clutch", "label": "Clutch & Impact", "label_zh": "殘局與影響力", "you": pillars_me["clutch"], "lobby": pillars_lob["clutch"]},
        ],
        "benchmarks": {
            "pw_b": {"label": "Premier 10K / PW B+", "label_zh": "10K 分／完美 B+",
                     "scores": {"aim": 56.0, "positioning": 58.0, "utility": 52.0, "opening": 54.0, "clutch": 54.0}},
            "pw_a": {"label": "Premier 15K / PW A", "label_zh": "15K 分／完美 A",
                     "scores": {"aim": 68.0, "positioning": 68.0, "utility": 64.0, "opening": 62.0, "clutch": 62.0}},
            "pw_s": {"label": "FACEIT Lv10 / PW S", "label_zh": "FACEIT Lv10／完美 S",
                     "scores": {"aim": 80.0, "positioning": 78.0, "utility": 76.0, "opening": 72.0, "clutch": 72.0}},
        },
    }


def match_ratings(p, stats_df: pd.DataFrame, impacts_df: pd.DataFrame | None = None,
                  ut_df: pd.DataFrame | None = None) -> dict[str, dict]:
    """Fast per-player Rating 3.0 / Leetify / RWS summary attached to cached match scoreboard rows."""
    if stats_df is None or stats_df.empty:
        return {}
    imp = round_impacts(p) if impacts_df is None else impacts_df
    n_rnds = int(len(p.rounds))
    pr_rows = pd.DataFrame(columns=["round", "steamid", "side", "won", "kills", "planted"])
    if p.teams is not None and not p.teams.empty:
        win_map = dict(zip(p.rounds["round"].astype(int), p.rounds["winner"]))
        ek = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]] if len(p.deaths) else p.deaths
        k_cnt = ek.groupby(["round", "attacker_steamid"]).size().to_dict() if len(ek) else {}
        pl_set = {(int(r.round), r.user_steamid) for r in p.plants.itertuples(index=False)} if len(p.plants) else set()
        recs = []
        for t in p.teams.itertuples(index=False):
            rn = int(t.round)
            recs.append({
                "round": rn, "steamid": t.steamid, "side": t.side,
                "won": win_map.get(rn) == t.side,
                "kills": int(k_cnt.get((rn, t.steamid), 0)),
                "planted": (rn, t.steamid) in pl_set,
            })
        pr_rows = pd.DataFrame(recs)

    lob_wpa = 0.0
    lob_op_win = 50.0
    if stats_df["opening_kills"].sum() + stats_df["opening_deaths"].sum() > 0:
        lob_op_win = 100.0 * float(stats_df["opening_kills"].sum()) / float(stats_df["opening_kills"].sum() + stats_df["opening_deaths"].sum())
    lob_untraded = float(stats_df["untraded_rate"].mean()) if stats_df["untraded_rate"].notna().any() else 60.0

    ut_scores = {}
    if ut_df is not None and not ut_df.empty:
        for sid in stats_df["steamid"]:
            ms = match_utility_summary(ut_df, sid, n_rnds)
            if ms.get("score") is not None:
                ut_scores[sid] = float(ms["score"])
    lob_ut = float(np.mean(list(ut_scores.values()))) if ut_scores else None

    out = {}
    for st in stats_df.itertuples(index=False):
        sid = st.steamid
        rnds = int(st.rounds or n_rnds or 1)
        if imp is not None and len(imp):
            mk = imp[imp["killer_steamid"] == sid]
            md = imp[imp["victim_steamid"] == sid]
            eco_k = float(sum(_eco_weight(bk, bv) for bk, bv in zip(mk["buy_killer"], mk["buy_victim"])))
            net_wpa = (float(mk["delta_pct"].sum()) - float(md["delta_pct"].sum())) / rnds
        else:
            eco_k = float(st.kills or 0)
            net_wpa = 0.0
        pr_me = pr_rows[pr_rows["steamid"] == sid] if len(pr_rows) else pr_rows
        r3, _ = _hltv3(rnds, int(st.kills or 0), eco_k, int(st.deaths or 0), float(st.adr or 0), float(st.kast or 0), pr_me, net_wpa)
        rws = _rws_for_player(pr_rows, sid)
        op_t = int((st.opening_kills or 0) + (st.opening_deaths or 0))
        op_w = 100.0 * int(st.opening_kills or 0) / op_t if op_t else None
        cl_w = 100.0 * int(st.clutches_won or 0) / int(st.clutches_attempted) if st.clutches_attempted else None
        leet = _leetify(net_wpa, lob_wpa, op_w, lob_op_win, cl_w, ut_scores.get(sid), lob_ut,
                        float(st.untraded_rate) if pd.notna(st.untraded_rate) else None, lob_untraded)
        out[sid] = {
            "rating_3": r3,
            "leetify": leet,
            "rws": rws,
            "eco_adj_kd": round(eco_k / max(1, int(st.deaths or 0)), 2),
        }
    return out

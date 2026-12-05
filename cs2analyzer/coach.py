"""Deeply personalized CS2 coaching engine: win-vs-loss fingerprint, multi-variable root-cause mining,
mental/fatigue/tilt detection, WPA ROI prioritizer with own-match Film Room contrast clips,
adaptive 10-min warmup, closed-loop Mission Tracker, Pre-Queue Map Cheat Sheet, and AI Coach Dossier.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime

import numpy as np
import pandas as pd

from .callouts import map_label, name as callout, weapon_label
from .constants import INSIGHT_CONFIG
from .history import DB, player_history
from .ratings import player_ratings


def _ids(mids) -> str:
    return ",".join("'" + str(m).replace("'", "") + "'" for m in mids) or "''"


def _clean_num(v, digits=1):
    if v is None or pd.isna(v):
        return None
    return round(float(v), digits)


def _match_list(db: DB, sid: str, maps=None, last_n=None):
    h = player_history(db, sid)
    if h.empty:
        return h, []
    if maps:
        h = h[h["map"].isin(maps)]
    if last_n:
        h = h.tail(int(last_n))
    return h, list(h["match_id"])


# ------------------------------------------------------------------ 1. Win-Condition Fingerprint
def _win_vs_loss(db: DB, sid: str, mids: list[str], h: pd.DataFrame) -> dict:
    w_mids = set(h[h["match_result"] == "win"]["match_id"])
    l_mids = set(h[h["match_result"] == "loss"]["match_id"])
    if not w_mids or not l_mids:
        return {"available": False, "wins": len(w_mids), "losses": len(l_mids), "factors": []}

    ids = _ids(mids)
    pr = db.q(f'SELECT match_id, "round", side, died, death_t, opening FROM player_rounds WHERE steamid = ? AND match_id IN ({ids})', [sid])
    bu = db.q(f"SELECT match_id, wclass, first_moving, ttd_ms, pre_aim_deg FROM bursts WHERE steamid = ? AND match_id IN ({ids})", [sid])
    ut = db.q(f'SELECT match_id, wasted FROM utility WHERE steamid = ? AND match_id IN ({ids})', [sid])
    imp = db.q(f"SELECT match_id, killer_steamid, victim_steamid, delta_pct FROM round_impacts WHERE match_id IN ({ids})")

    def _agg_slice(sub_mids: set[str]) -> dict:
        sh = h[h["match_id"].isin(sub_mids)]
        rnds = max(1, int(sh["rounds"].sum()))
        spr = pr[pr["match_id"].isin(sub_mids)] if len(pr) else pr
        sbu = bu[bu["match_id"].isin(sub_mids)] if len(bu) else bu
        sut = ut[ut["match_id"].isin(sub_mids)] if len(ut) else ut
        simp = imp[imp["match_id"].isin(sub_mids)] if len(imp) else imp

        surv35 = None
        if len(spr):
            al = (~spr["died"].fillna(False).astype(bool)) | (pd.to_numeric(spr["death_t"], errors="coerce").fillna(999) > 35)
            surv35 = round(100.0 * float(al.mean()), 1)

        edt = 100.0 * float(sh["early_deaths_t"].sum()) / max(1, int(sh["rounds_t"].sum()))
        edct = 100.0 * float(sh["early_deaths_ct"].sum()) / max(1, int(sh["rounds_ct"].sum()))
        op_k, op_d = int(sh["opening_kills"].sum()), int(sh["opening_deaths"].sum())
        op_win = round(100.0 * op_k / (op_k + op_d), 1) if (op_k + op_d) else None
        untr = float(sh["untraded_rate"].mean()) if sh["untraded_rate"].notna().any() else None

        non_smg = sbu[~sbu["wclass"].isin(["smg", "shotgun"])] if len(sbu) else sbu
        mv = round(100.0 * float(non_smg["first_moving"].fillna(False).astype(bool).mean()), 1) if len(non_smg) >= 5 else None
        ttd = _clean_num(sbu["ttd_ms"].dropna().median(), 0) if len(sbu) and sbu["ttd_ms"].notna().any() else None
        ut_wasted = round(100.0 * float(sut["wasted"].fillna(False).astype(bool).mean()), 1) if len(sut) >= 5 else None

        wpa = None
        if len(simp):
            pos = float(simp[simp["killer_steamid"] == sid]["delta_pct"].sum())
            neg = float(simp[simp["victim_steamid"] == sid]["delta_pct"].sum())
            wpa = round((pos - neg) / rnds, 1)

        return {
            "surv35": surv35, "early_t": round(edt, 1), "early_ct": round(edct, 1),
            "op_win": op_win, "untraded": _clean_num(untr, 1), "moving": mv,
            "ttd": ttd, "util_waste": ut_wasted, "net_wpa": wpa,
        }

    w_agg, l_agg = _agg_slice(w_mids), _agg_slice(l_mids)
    specs = [
        ("net_wpa", "Round impact (WPA / rnd)", "每回合勝率貢獻（WPA）", "%", 1.0, True),
        ("surv35", "Alive past 35s", "開局 35 秒仍存活比例", "%", 6.0, True),
        ("op_win", "Opening duel win %", "首殺對槍勝率", "%", 8.0, True),
        ("early_t", "Early deaths on T (≤20s)", "T 方前 20 秒陣亡率", "%", 5.0, False),
        ("early_ct", "Early deaths on CT (≤20s)", "CT 方前 20 秒陣亡率", "%", 5.0, False),
        ("moving", "Shots fired while moving", "未急停移動開槍率", "%", 5.0, False),
        ("ttd", "Reaction TTD", "反應開槍時間（TTD）", "ms", 30.0, False),
        ("util_waste", "Wasted utility", "道具浪費比例", "%", 7.0, False),
    ]
    factors = []
    for k, en, zh, unit, scale, higher in specs:
        wv, lv = w_agg.get(k), l_agg.get(k)
        if wv is None or lv is None:
            continue
        diff = wv - lv
        strength = (diff if higher else -diff) / scale
        factors.append({
            "key": k, "label": en, "label_zh": zh, "unit": unit,
            "win_val": wv, "loss_val": lv, "diff": round(diff, 1),
            "higher_is_better": higher, "impact_score": round(strength, 2),
        })
    factors.sort(key=lambda x: -abs(x["impact_score"]))
    return {"available": True, "wins": len(w_mids), "losses": len(l_mids), "factors": factors[:6]}


# ------------------------------------------------------------------ 2. Mental, Fatigue & Tilt
def _mental_profile(db: DB, sid: str, mids: list[str], h: pd.DataFrame) -> dict:
    ids = _ids(mids)
    # Session fatigue: Game 1, 2, 3, 4+ on same calendar day
    mh = h.copy()
    mh["day"] = mh["played_at"].astype(str).str.slice(0, 10)
    mh = mh.sort_values("played_at").reset_index(drop=True)
    mh["gnum"] = mh.groupby("day").cumcount() + 1
    mh["bucket"] = np.where(mh["gnum"] >= 4, "4+", mh["gnum"].astype(str))

    bu = db.q(f"SELECT match_id, wclass, first_moving, ttd_ms FROM bursts WHERE steamid = ? AND match_id IN ({ids})", [sid])
    bu_m = pd.DataFrame(columns=["match_id", "mv", "ttd"])
    if len(bu):
        bu_m = bu.groupby("match_id").agg(
            mv=("first_moving", lambda s: 100.0 * float(s.fillna(False).astype(bool).mean())),
            ttd=("ttd_ms", "median"),
        ).reset_index()
    mh = mh.merge(bu_m, on="match_id", how="left")

    fatigue = []
    for bk in ("1", "2", "3", "4+"):
        sub = mh[mh["bucket"] == bk]
        if sub.empty:
            continue
        fatigue.append({
            "bucket": bk,
            "label": f"Game {bk}" if bk != "4+" else "Game 4+",
            "label_zh": f"當日第 {bk} 場" if bk != "4+" else "當日第 4 場+",
            "matches": int(len(sub)),
            "win_pct": round(100.0 * float((sub["match_result"] == "win").mean()), 1),
            "rating": _clean_num(sub["rating"].mean(), 2),
            "adr": _clean_num(sub["adr"].mean(), 1),
            "ttd_ms": _clean_num(sub["ttd"].median(), 0) if sub["ttd"].notna().any() else None,
            "moving_pct": _clean_num(sub["mv"].mean(), 1) if sub["mv"].notna().any() else None,
        })

    fatigue_note = None
    early_games = mh[mh["gnum"] <= 2]
    late_games = mh[mh["gnum"] >= 3]
    if len(early_games) >= 2 and len(late_games) >= 2 and early_games["rating"].notna().any() and late_games["rating"].notna().any():
        r_e = float(early_games["rating"].mean())
        r_l = float(late_games["rating"].mean())
        t_e = float(early_games["ttd"].median()) if early_games["ttd"].notna().any() else None
        t_l = float(late_games["ttd"].median()) if late_games["ttd"].notna().any() else None
        mv_e = float(early_games["mv"].mean()) if early_games["mv"].notna().any() else None
        mv_l = float(late_games["mv"].mean()) if late_games["mv"].notna().any() else None
        if r_e - r_l >= 0.08 or (t_e and t_l and t_l - t_e >= 35):
            ttd_txt = f", reaction TTD slows +{t_l - t_e:.0f}ms" if (t_e and t_l and t_l - t_e >= 15) else ""
            ttd_zh = f"、反應變慢 +{t_l - t_e:.0f}ms" if (t_e and t_l and t_l - t_e >= 15) else ""
            mv_zh = f"、移動開槍上升 {mv_l - mv_e:+.0f}%" if (mv_e and mv_l and mv_l - mv_e >= 3) else ""
            fatigue_note = {
                "flagged": True,
                "en": f"Fatigue drop from Game 3+: rating dips from {r_e:.2f} (Games 1–2) to {r_l:.2f}{ttd_txt}. Stopping or taking a 20-min break after 2–3 maps protects your elo.",
                "zh": f"連打疲勞警訊：當日第 1–2 場 Rating {r_e:.2f}，第 3 場起降至 {r_l:.2f}{ttd_zh}{mv_zh}。建議連續打 2–3 場後強制休息或改練死鬥。",
            }

    # Tilt detector: round behavior after (A) 2-round loss streak, (B) early death <=20s last round
    pr = db.q(f'SELECT match_id, "round", side, won, died, death_t FROM player_rounds WHERE steamid = ? AND match_id IN ({ids})', [sid])
    ut = db.q(f'SELECT DISTINCT match_id, "round" FROM utility WHERE steamid = ? AND match_id IN ({ids})', [sid])
    tilt = {"available": False}
    if len(pr) >= 12:
        pr = pr.sort_values(["match_id", "round"]).reset_index(drop=True)
        ut_keys = {(r.match_id, int(r.round)) for r in ut.itertuples(index=False)} if len(ut) else set()
        pr["threw_util"] = [(r.match_id, int(r.round)) in ut_keys for r in pr.itertuples(index=False)]
        pr["won_b"] = pr["won"].fillna(False).astype(bool)
        pr["died_b"] = pr["died"].fillna(False).astype(bool)
        pr["dt"] = pd.to_numeric(pr["death_t"], errors="coerce")
        pr["early20"] = pr["died_b"] & (pr["dt"] <= 20)
        pr["p1_won"] = pr.groupby("match_id")["won_b"].shift(1)
        pr["p2_won"] = pr.groupby("match_id")["won_b"].shift(2)
        pr["p1_early"] = pr.groupby("match_id")["early20"].shift(1)

        norm = pr[pr["p1_won"].notna()]
        after_streak = pr[(pr["p1_won"] == False) & (pr["p2_won"] == False)]
        after_early = pr[pr["p1_early"] == True]

        def _rstat(df_s: pd.DataFrame) -> dict | None:
            if len(df_s) < 6:
                return None
            return {
                "rounds": int(len(df_s)),
                "win_pct": round(100.0 * float(df_s["won_b"].mean()), 1),
                "early_die_pct": round(100.0 * float(df_s["early20"].mean()), 1),
                "util_pct": round(100.0 * float(df_s["threw_util"].mean()), 1),
            }

        base_s = _rstat(norm)
        streak_s = _rstat(after_streak)
        early_s = _rstat(after_early)
        note = None
        if base_s and streak_s and streak_s["early_die_pct"] >= base_s["early_die_pct"] + 7.0:
            note = {
                "flagged": True,
                "en": f"Loss-streak tilt: after losing 2 rounds in a row, your ≤20s early-death rate jumps from {base_s['early_die_pct']:.0f}% to {streak_s['early_die_pct']:.0f}% (utility use {streak_s['util_pct']:.0f}% vs {base_s['util_pct']:.0f}%).",
                "zh": f"連敗上頭偵測：連輸 2 回合後，你下一局開局 20 秒內陣亡率從 {base_s['early_die_pct']:.0f}% 暴升到 {streak_s['early_die_pct']:.0f}%（道具使用 {streak_s['util_pct']:.0f}% vs 平時 {base_s['util_pct']:.0f}%），容易急於討回節奏。",
            }
        elif base_s and early_s and early_s["early_die_pct"] >= base_s["early_die_pct"] + 7.0:
            note = {
                "flagged": True,
                "en": f"Revenge-peek habit: immediately after dying early, you die ≤20s again in {early_s['early_die_pct']:.0f}% of rounds (normal {base_s['early_die_pct']:.0f}%).",
                "zh": f"上頭復仇拉槍：上一局開局暴斃後，下一局再度前 20 秒陣亡的機率升到 {early_s['early_die_pct']:.0f}%（平時 {base_s['early_die_pct']:.0f}%）。",
            }
        tilt = {"available": True, "baseline": base_s, "after_loss_streak": streak_s, "after_early_death": early_s, "note": note}

    return {"fatigue": fatigue, "fatigue_note": fatigue_note, "tilt": tilt}


# ------------------------------------------------------------------ 3. Multi-Variable Root-Cause Mining & Film Room
def _fmt_clip(r, caption_en: str, caption_zh: str, wpa_delta: float | None = None) -> dict:
    return {
        "match_id": r["match_id"], "map": r["map"], "round": int(r["round"]),
        "t": round(float(r["t"]), 1) if r.get("t") is not None and pd.notna(r["t"]) else None,
        "place": r.get("place"),
        "wpa_delta": round(float(wpa_delta), 1) if wpa_delta is not None else None,
        "caption": caption_en, "caption_zh": caption_zh,
    }


MIN_ROUNDS_LOST = 0.1     # a coach card must cost at least this many rounds per match
GREED_MIN_EVENTS = 4      # at least this many real re-peeks (and >= a third of the matches)
GREED_MIN_KILLS = 30      # enough kills for a rate per kill to mean something
GREED_LOBBY_RATIO = 1.25  # and more often per kill than the other players in the same matches


def _is_greed(df: pd.DataFrame) -> pd.Series:
    """Deaths that were a real re-peek after your own kill (see analysis._after_kill_kind), not traded."""
    if df is None or not len(df) or "after_kill" not in df.columns:
        return pd.Series(False, index=getattr(df, "index", None))
    return (df["after_kill"] == "repeek") & ~df["traded"].fillna(True).astype(bool)


def _root_causes(db: DB, sid: str, mids: list[str], h: pd.DataFrame, ratings: dict) -> tuple[list[dict], list[dict]]:
    ids = _ids(mids)
    n_matches = max(1, len(mids))
    rounds = max(1, int(h["rounds"].sum()))

    deaths = db.q(f"""SELECT d.*, m.played_at FROM deaths d JOIN matches m USING (match_id)
                      WHERE d.match_id IN ({ids}) AND d.killer_steamid IS NOT NULL ORDER BY m.played_at DESC""")
    imp = db.q(f"SELECT * FROM round_impacts WHERE match_id IN ({ids})")
    bu = db.q(f"""SELECT b.*, m.played_at FROM bursts b JOIN matches m USING (match_id)
                  WHERE b.steamid = ? AND b.match_id IN ({ids})""", [sid])
    pr = db.q(f'SELECT * FROM player_rounds WHERE steamid = ? AND match_id IN ({ids})', [sid])
    ut = db.q(f'SELECT * FROM utility WHERE steamid = ? AND match_id IN ({ids})', [sid])
    pos = db.q(f'SELECT match_id, "round", t, place FROM positions WHERE steamid = ? AND match_id IN ({ids})', [sid])

    # Lookup WPA delta per death (match_id, round, victim_steamid)
    imp_map = {}
    if len(imp):
        for r in imp.itertuples(index=False):
            imp_map[(r.match_id, int(r.round), r.victim_steamid)] = float(r.delta_pct)

    fixes = []
    strengths = []

    def died_cost(df) -> tuple[float, float]:
        """Real cost of the deaths in df (rows with match_id/round, died=True): (summed win-chance %, rounds per match)."""
        if df is None or not len(df):
            return 0.0, 0.0
        tot = sum(abs(imp_map.get((r.match_id, int(r.round), sid), 14.0)) for r in df.drop_duplicates(["match_id", "round"]).itertuples(index=False))
        return tot, round(tot / 100.0 / n_matches, 2)

    pr_win_set = {(r.match_id, int(r.round)) for r in pr[pr["won"].fillna(False).astype(bool)].itertuples(index=False)} if len(pr) else set()
    me_deaths = deaths[deaths["steamid"] == sid].copy() if len(deaths) else pd.DataFrame()
    me_kills = deaths[deaths["killer_steamid"] == sid].copy() if len(deaths) else pd.DataFrame()

    # A. Greed Re-Peek. Each death soon after your own kill was classified from the replay positions when the
    # demo was analyzed (who moved into the fight). Only real re-peeks count: you stepped out again while the
    # enemy was holding still. Being swung on, mutual holds, the enemy trading you back in the same fight,
    # last-alive / retake fights and grenade deaths are not greed.
    if len(me_deaths) and "after_kill" in me_deaths.columns:
        ak = me_deaths[me_deaths["after_kill"].notna()]
        g_mask = _is_greed(me_deaths)
        mine = me_deaths[g_mask]
        kills_by = deaths.groupby("killer_steamid").size() if len(deaths) else pd.Series(dtype=float)
        my_kills = int(kills_by.get(sid, 0))
        my_rate = 100.0 * len(mine) / max(1, my_kills)
        others = deaths[(deaths["steamid"] != sid) & _is_greed(deaths)]
        lobby_rate = 100.0 * len(others) / max(1, int(kills_by.drop(sid, errors="ignore").sum()))
        k_by_round = {}
        for r in me_kills.itertuples(index=False):
            k_by_round.setdefault((r.match_id, int(r.round)), []).append(float(r.t))
        greeds = []
        for dr in mine.itertuples(index=False):
            kt = [t for t in k_by_round.get((dr.match_id, int(dr.round)), []) if t < float(dr.t)]
            greeds.append((max(kt) if kt else None, dr, abs(imp_map.get((dr.match_id, int(dr.round), sid), 14.0))))
        disciplined = []
        for r in me_kills.itertuples(index=False):
            d_r = me_deaths[(me_deaths["match_id"] == r.match_id) & (me_deaths["round"] == r.round)]
            if (r.match_id, int(r.round)) in pr_win_set and (d_r.empty or float(d_r["t"].iloc[0]) - float(r.t) > 12.0):
                disciplined.append(r)
        kinds = ak["after_kill"].value_counts()
        k_n = lambda key: int(kinds.get(key, 0))
        flagged = (len(greeds) >= max(GREED_MIN_EVENTS, n_matches // 3) and my_kills >= GREED_MIN_KILLS
                   and my_rate >= lobby_rate * GREED_LOBBY_RATIO)
        if flagged:
            total_wpa_cost = sum(x[2] for x in greeds)
            avg_cost = total_wpa_cost / len(greeds)
            # only the part above the lobby's rate is a leak of yours
            excess = max(0.0, (my_rate - lobby_rate) / my_rate) if my_rate else 0.0
            rnds_lost = round((total_wpa_cost * excess / 100.0) / n_matches, 2)
            rate_val = round(len(greeds) / n_matches, 2)
            bad_clips = [_fmt_clip({"match_id": dr.match_id, "map": dr.map, "round": dr.round, "t": dr.t, "place": dr.place},
                                   (f"Kill at {kt:.0f}s, then stepped out again and died at {dr.t:.0f}s" if kt is not None
                                    else f"Stepped out again after a kill and died at {dr.t:.0f}s"),
                                   (f"{kt:.0f}s 拿殺後又主動拉出，{dr.t:.0f}s 陣亡" if kt is not None
                                    else f"拿殺後又主動拉出，{dr.t:.0f}s 陣亡"), -w)
                         for kt, dr, w in greeds[:2]]
            good_clips = ([_fmt_clip({"match_id": g.match_id, "map": g.map, "round": g.round, "t": g.t, "place": g.place},
                                     f"Got pick at {g.t:.0f}s, held discipline & won round",
                                     f"{g.t:.0f}s 拿殺後成功收住不貪槍，最終贏下這局") for g in disciplined[:1]])
            fixes.append({
                "key": "greed_repeek", "metric_key": "greed_repeek", "unit": "/場",
                "current_val": rate_val, "target_val": round(max(0.2, rate_val * 0.4), 1), "direction": "lower",
                "wpa_cost": round(total_wpa_cost / rounds, 2), "rounds_lost_per_match": rnds_lost,
                "title": f"Re-peeking after a kill ({len(greeds)} times in {n_matches} matches)",
                "title_zh": f"拿殺後「貪第二槍」（{n_matches} 場 {len(greeds)} 次）",
                "why": (f"{len(ak)} times you died within 5.5 s of your own kill. The replay shows you stepped out again "
                        f"into an enemy who was holding still {len(greeds)} times (nobody traded you). The rest were not "
                        f"greed: swung on {k_n('swung')}, both peeking {k_n('both')}, mutual hold {k_n('duel')}, traded back "
                        f"in the same fight {k_n('tradeback')}, last alive / retake {k_n('forced')}. "
                        f"That is {my_rate:.1f} per 100 kills (others in your matches: {lobby_rate:.1f}). "
                        f"Each one cost the round about {avg_cost:.0f}% win chance."),
                "why_zh": (f"你拿殺後 5.5 秒內陣亡 {len(ak)} 次。看回放位置，其中 {len(greeds)} 次是你自己又移動拉出去、"
                           f"對手原地架著把你打死（而且沒人幫你換回），這才算貪槍。其他不算：對手拉你 {k_n('swung')} 次、"
                           f"雙方同時拉 {k_n('both')} 次、互架 {k_n('duel')} 次、同一波被對手補回 {k_n('tradeback')} 次、"
                           f"殘局或回防不得不打 {k_n('forced')} 次。"
                           f"等於每 100 個擊殺貪槍 {my_rate:.1f} 次（同場其他人 {lobby_rate:.1f} 次）。"
                           f"每次平均讓這回合勝率掉約 {avg_cost:.0f}%。"),
                "action": "After a kill, re-peek only with a flash, a teammate, or a new angle. Otherwise hold or fall back and call it.",
                "action_zh": "拿殺後要再拉，先等閃光、隊友一起，或換一個角度；不然就原地架住或退回掩體報點。",
                "film_room": {"mistakes": bad_clips, "good_contrast": good_clips},
            })

    # B. Man-Advantage Throws (died with adv >= 1 & untraded)
    if len(me_deaths):
        adv_d = me_deaths[(pd.to_numeric(me_deaths["adv"], errors="coerce").fillna(0) >= 1) & (~me_deaths["traded"].fillna(True).astype(bool))]
        adv_pct = round(100.0 * len(adv_d) / rounds, 1)
        lob_d = deaths[(deaths["steamid"] != sid) & (pd.to_numeric(deaths["adv"], errors="coerce").fillna(0) >= 1) & (~deaths["traded"].fillna(True).astype(bool))]
        lob_rnds = max(1, int(db.q(f"SELECT COALESCE(SUM(rounds),0) r FROM player_matches WHERE match_id IN ({ids}) AND steamid <> ?", [sid])["r"][0]))
        lob_adv_pct = round(100.0 * len(lob_d) / lob_rnds, 1)
        if len(adv_d) >= max(4, n_matches) and adv_pct >= max(8.0, lob_adv_pct + 2.0):
            cost = sum(abs(imp_map.get((r.match_id, int(r.round), sid), 14.0)) for r in adv_d.itertuples(index=False))
            excess = max(0.0, (adv_pct - lob_adv_pct) / adv_pct) if adv_pct else 0.0
            rnds_lost = round((cost * excess / 100.0) / n_matches, 2)
            bad_clips = [_fmt_clip(r, f"{int(r['team_alive'])}v{int(r['enemy_alive'])} death, not traded ({callout(r['map'], r['place'], 'en') or '?'})",
                                   f"{int(r['team_alive'])}打{int(r['enemy_alive'])} 人數佔優時陣亡，沒人換回（{callout(r['map'], r['place'], 'zh') or '?'}）",
                                   -imp_map.get((r["match_id"], int(r["round"]), sid), 14.0)) for _, r in adv_d.head(2).iterrows()]
            good_clips = []
            if len(me_kills):
                # a kill YOU made while your team was already ahead (from your victim's side: enemy_alive = your team)
                ahead = (pd.to_numeric(me_kills["enemy_alive"], errors="coerce") > pd.to_numeric(me_kills["team_alive"], errors="coerce"))
                win_k = [r for r in me_kills[ahead].itertuples(index=False) if (r.match_id, int(r.round)) in pr_win_set]
                if win_k:
                    g0 = win_k[0]
                    good_clips.append(_fmt_clip({"match_id": g0.match_id, "map": g0.map, "round": g0.round, "t": g0.t, "place": g0.place},
                                                f"Got a kill while ahead and won the round ({callout(g0.map, g0.place, 'en') or '?'})",
                                                f"人數佔優時拿下擊殺，最後贏下這局（{callout(g0.map, g0.place, 'zh') or '?'}）"))
            fixes.append({
                "key": "advantage_throw", "metric_key": "advantage_throw", "unit": "%",
                "current_val": adv_pct, "target_val": round(max(4.0, lob_adv_pct), 1), "direction": "lower",
                "wpa_cost": round(cost / rounds, 2), "rounds_lost_per_match": rnds_lost,
                "title": f"Man-advantage solo deaths ({adv_pct:.1f}% of rounds vs {lob_adv_pct:.1f}% lobby)",
                "title_zh": f"人數佔優時陣亡又沒人換回（你 {adv_pct:.1f}% 回合，同場其他人 {lob_adv_pct:.1f}%）",
                "why": (f"In {len(adv_d)} of your {rounds} rounds you died while your team had more players alive and nobody traded "
                        f"your killer ({adv_pct:.1f}%; others in your matches: {lob_adv_pct:.1f}%)."),
                "why_zh": (f"你 {rounds} 個回合裡有 {len(adv_d)} 次是在隊伍人數佔優（例如 5 打 4、4 打 3）時陣亡，而且對手沒被換掉"
                           f"（{adv_pct:.1f}%，同場其他人 {lob_adv_pct:.1f}%），等於把多打少送回均勢。"),
                "action": "Whenever HUD shows +1 player alive, play crossfire with a teammate — never hunt solo past choke points.",
                "action_zh": "只要隊伍領先 1 人以上，就跟隊友架交叉火力，不要一個人跨出安全區找人。",
                "film_room": {"mistakes": bad_clips, "good_contrast": good_clips},
            })

    # C. Map × Side × Place Early Death without Utility
    if len(me_deaths):
        early_d = me_deaths[me_deaths["t"] <= 20.0]
        # the same rate for everybody else in your matches, so the number has something to be compared with
        lob_early = deaths[(deaths["steamid"] != sid) & (deaths["t"] <= 20.0)] if len(deaths) else deaths
        lob_rnds = max(1, int(db.q(f"SELECT COALESCE(SUM(rounds),0) r FROM player_matches WHERE match_id IN ({ids}) AND steamid <> ?", [sid])["r"][0]))
        lob_pct = round(100.0 * len(lob_early) / lob_rnds, 1)
        pct_early = round(100.0 * len(early_d) / rounds, 1)
        if len(early_d) >= max(5, n_matches) and pct_early >= lob_pct * 1.15:
            # "dry" = you had not thrown any utility yet in that round when you died
            first_ut = (ut.groupby(["match_id", "round"])["t"].min().to_dict() if len(ut) and "t" in ut.columns else {})
            def _dry(r):
                ft = first_ut.get((r.match_id, int(r.round)))
                return ft is None or float(ft) > float(r.t)
            dry_early = early_d[[_dry(r) for r in early_d.itertuples(index=False)]]
            worst = early_d.groupby(["map", "side", "place"], dropna=False).size().sort_values(ascending=False)
            top_k = worst.index[0]
            mp_w, sd_w, pl_w = top_k
            cnt_w = int(worst.iloc[0])
            cost = sum(abs(imp_map.get((r.match_id, int(r.round), sid), 16.0)) for r in early_d.itertuples(index=False))
            excess = max(0.0, (pct_early - lob_pct) / pct_early) if pct_early else 0.0
            rnds_lost = round((cost * excess / 100.0) / n_matches, 2)
            # example clips come from the spot the card names (same map, side and place), never from elsewhere
            bad_sub = early_d[(early_d["map"] == mp_w) & (early_d["side"] == sd_w)
                              & ((early_d["place"] == pl_w) if pd.notna(pl_w) else early_d["place"].isna())]
            bad_sub = bad_sub.assign(_dry=[_dry(r) for r in bad_sub.itertuples(index=False)]).sort_values("_dry", ascending=False)
            bad_clips = [_fmt_clip(r, (f"{r['side']} died at {r['t']:.0f}s at {callout(r['map'], r['place'], 'en') or '?'}"
                                       + (", no utility thrown yet" if r["_dry"] else "")),
                                   (f"{r['side']} 方第 {r['t']:.0f} 秒在 {callout(r['map'], r['place'], 'zh') or '?'} 陣亡"
                                    + ("，還沒丟任何道具" if r["_dry"] else "")),
                                   -imp_map.get((r["match_id"], int(r["round"]), sid), 16.0)) for _, r in bad_sub.head(2).iterrows()]
            good_pr = pr[(pr["map"] == mp_w) & (pr["side"] == sd_w) & (pr["won"].fillna(False).astype(bool))
                         & ((~pr["died"].fillna(False).astype(bool)) | (pd.to_numeric(pr["death_t"], errors="coerce").fillna(999) > 35))
                         & (pr["kills"] >= 1)]
            good_clips = []
            if len(good_pr):
                gr = good_pr.iloc[0]
                gt = float(ut[(ut["match_id"] == gr["match_id"]) & (ut["round"] == gr["round"])]["t"].min()) if len(ut[(ut["match_id"] == gr["match_id"]) & (ut["round"] == gr["round"])]) else 18.0
                good_clips.append(_fmt_clip({"match_id": gr["match_id"], "map": mp_w, "round": int(gr["round"]), "t": gt, "place": None},
                                            f"Stayed disciplined past 35s on {map_label(mp_w, 'en')} {sd_w} and won",
                                            f"同一張圖穩住過前 35 秒再打（{int(gr['kills'])} 殺贏下這局）"))
            m_key = "early_t" if sd_w == "T" else "early_ct"
            pl_zh = callout(mp_w, pl_w, "zh") or "?"
            pl_en = callout(mp_w, pl_w, "en") or "?"
            dry_note_zh = f"，其中 {len(dry_early)} 次死前還沒丟任何道具" if len(dry_early) >= 3 else ""
            dry_note_en = f", {len(dry_early)} of them before throwing any utility" if len(dry_early) >= 3 else ""
            fixes.append({
                "key": "early_dry_peek", "metric_key": m_key, "unit": "%",
                "current_val": pct_early, "target_val": round(max(6.0, pct_early * 0.6), 1), "direction": "lower",
                "wpa_cost": round(cost / rounds, 2), "rounds_lost_per_match": rnds_lost,
                "title": f"Early dry deaths centered on {map_label(mp_w, 'en')} {sd_w} {pl_en}",
                "title_zh": f"開局 20 秒內暴斃集中在 {map_label(mp_w, 'zh')} {sd_w} {pl_zh}（{cnt_w} 次）",
                "why": (f"In your {n_matches} matches you died in the first 20 s of {len(early_d)} rounds ({pct_early:.1f}% of your rounds{dry_note_en}); "
                        f"the other players in those matches: {lob_pct:.1f}%. The most common spot: {map_label(mp_w, 'en')} {sd_w} {pl_en} ({cnt_w} times)."),
                "why_zh": (f"你這 {n_matches} 場裡，開局 20 秒內陣亡 {len(early_d)} 次（佔你回合的 {pct_early:.1f}%{dry_note_zh}）；"
                           f"同場其他玩家是 {lob_pct:.1f}%。最常出事的位置是 {map_label(mp_w, 'zh')} {sd_w} {pl_zh}（{cnt_w} 次）。"),
                "action": f"On {map_label(mp_w, 'en')} {sd_w}, use a flash/smoke before fighting {pl_en} or shift timing back past 25s.",
                "action_zh": f"打 {map_label(mp_w, 'zh')} {sd_w} 時，進 {pl_zh} 前必須先配閃／煙，或故意慢 10 秒等敵方道具與重心過後再接槍。",
                "film_room": {"mistakes": bad_clips, "good_contrast": good_clips},
            })

    # D. Cross-variable Crouch-Spray Split (Close <13m vs Long >=22m)
    if len(bu):
        rf = bu[bu["wclass"].isin(["rifle", "pistol"]) & (bu["shots"] >= 2) & bu["dist"].notna()].copy()
        rf["close"] = rf["dist"] < 512.0
        rf["long"] = rf["dist"] >= 866.0
        cr_close = rf[rf["close"] & rf["crouch_spray"].fillna(False).astype(bool)]
        cr_long = rf[rf["long"] & rf["crouch_spray"].fillna(False).astype(bool)]
        no_long = rf[rf["long"] & (~rf["crouch_spray"].fillna(False).astype(bool))]
        if len(cr_close) >= 5 and len(cr_long) >= 5:
            win_c = 100.0 * float(cr_close["killed"].fillna(False).astype(bool).mean())
            win_l = 100.0 * float(cr_long["killed"].fillna(False).astype(bool).mean())
            win_nl = 100.0 * float(no_long["killed"].fillna(False).astype(bool).mean()) if len(no_long) >= 10 else None
            crouch_long_pct = round(100.0 * float(rf[rf["long"]]["crouch_spray"].fillna(False).astype(bool).mean()), 1)
            if win_c >= 48.0 and win_l + 10.0 <= win_c:
                strengths.append({
                    "en": f"Close-range crouch sprays (<13m) win {win_c:.0f}% of fights — keep that instinct close up!",
                    "zh": f"近距離（<13m）蹲掃對槍勝率高達 {win_c:.0f}%，這是你的近戰強項，不用改掉。",
                })
            if crouch_long_pct >= 28.0 and win_nl is not None and win_l <= win_nl - 5.0:
                # fights that standing would have won on top: (standing win% - crouch win%) of your crouch fights,
                # each costing what your crouch-spray deaths cost on average
                died_c = cr_long[cr_long["died"].fillna(False).astype(bool)]
                cost_all, _ = died_cost(died_c)
                cost_tot = cost_all / max(1, len(died_c)) * len(cr_long) * (win_nl - win_l) / 100.0
                loss_est = round(cost_tot / 100.0 / n_matches, 2)
                bad_c = cr_long[cr_long["died"].fillna(False).astype(bool)].head(2)
                good_c = no_long[no_long["killed"].fillna(False).astype(bool) & ~no_long["first_moving"].fillna(False).astype(bool)].head(1)
                bad_clips = [_fmt_clip({"match_id": r.match_id, "map": r.map, "round": int(r.round), "t": r.t, "place": None},
                                       f"Long-range ({r.dist*0.0254:.0f}m) crouch spray lost at {r.t:.0f}s",
                                       f"遠距離（{r.dist*0.0254:.0f}m）蹲著掃射，這次對槍陣亡（{r.t:.0f}s）")
                             for r in bad_c.itertuples(index=False)]
                good_clips = [_fmt_clip({"match_id": r.match_id, "map": r.map, "round": int(r.round), "t": r.t, "place": None},
                                        f"Long-range ({r.dist*0.0254:.0f}m) standing burst won cleanly",
                                        f"遠距離（{r.dist*0.0254:.0f}m）站著、停穩再開槍，拿下擊殺")
                              for r in good_c.itertuples(index=False)]
                fixes.append({
                    "key": "crouch_long", "metric_key": "crouch_long", "unit": "%",
                    "current_val": crouch_long_pct, "target_val": round(max(12.0, crouch_long_pct * 0.5), 1), "direction": "lower",
                    "wpa_cost": round(cost_tot / rounds, 2), "rounds_lost_per_match": loss_est,
                    "title": f"Long-range crouch-spraying ({win_l:.0f}% win vs {win_nl:.0f}% standing, while close crouch wins {win_c:.0f}%)",
                    "title_zh": f"遠距離（≥22m）蹲掃只拿下 {win_l:.0f}% 的對槍（站著打 {win_nl:.0f}%，近距離蹲掃 {win_c:.0f}%）",
                    "why": (f"Your fights where you got the kill: long-range crouch spray {win_l:.0f}% ({len(cr_long)} fights), long-range standing "
                            f"{win_nl:.0f}% ({len(no_long)} fights), close-range crouch spray {win_c:.0f}% ({len(cr_close)} fights). "
                            f"You crouch in {crouch_long_pct:.0f}% of your long-range sprays."),
                    "why_zh": (f"你自己的對槍擊殺率：遠距離蹲掃 {win_l:.0f}%（{len(cr_long)} 次）、遠距離站著打 {win_nl:.0f}%（{len(no_long)} 次）、"
                               f"近距離蹲掃 {win_c:.0f}%（{len(cr_close)} 次）。你遠距離掃射時有 {crouch_long_pct:.0f}% 會蹲下。"
                               f"近距離蹲掃對你有用，遠距離蹲下反而讓你變成定點靶。"),
                    "action": "Break long-range duels into 2–3 bullet AD strafe-bursts; only commit Ctrl inside 13m.",
                    "action_zh": "對 22m 外長距離只打 2–3 發急停短點＋橫移，把蹲掃留給 13m 內近距離拚搶。",
                    "film_room": {"mistakes": bad_clips, "good_contrast": good_clips},
                })

    # E. Pre-Aim Spot Blindspot (Burst joined with Positions)
    if len(bu) and len(pos) and bu["pre_aim_deg"].notna().any():
        b_pa = bu[bu["pre_aim_deg"].notna()].copy()
        b_pa["ts"] = np.round(pd.to_numeric(b_pa["t"], errors="coerce")).astype("Int64")
        pos_u = pos.drop_duplicates(["match_id", "round", "t"]).rename(columns={"t": "ts"})
        jp = b_pa.merge(pos_u, on=["match_id", "round", "ts"], how="inner")
        jp = jp[jp["place"].notna()]
        overall_pa = float(b_pa["pre_aim_deg"].median())
        if len(jp) >= 20:
            spots = jp.groupby(["map", "place"]).agg(n=("pre_aim_deg", "size"), pa=("pre_aim_deg", "median"),
                                                     loss=("died", "mean")).reset_index()
            spots = spots[(spots["n"] >= 6) & (spots["pa"] >= max(overall_pa + 1.4, 4.0))].sort_values(["pa", "n"], ascending=[False, False])
            if len(spots):
                sp = spots.iloc[0]
                sub_b = jp[(jp["map"] == sp["map"]) & (jp["place"] == sp["place"])].sort_values("pre_aim_deg", ascending=False)
                cost_tot, loss_est = died_cost(sub_b[sub_b["died"].fillna(False).astype(bool)])
                # examples: fights at this spot where your crosshair was at least as far off as the typical value the
                # card quotes; ones you died in first
                off = sub_b[sub_b["pre_aim_deg"] >= float(sp["pa"])].copy()
                off["died_b"] = off["died"].fillna(False).astype(bool)
                off = off.sort_values(["died_b", "pre_aim_deg"], ascending=[False, False])
                bad_clips = [_fmt_clip({"match_id": r.match_id, "map": r.map, "round": int(r.round), "t": r.t, "place": r.place},
                                       f"Pre-aim off by {r.pre_aim_deg:.1f}° at {callout(r.map, r.place, 'en')}" + (", died" if r.died_b else ""),
                                       f"在 {callout(r.map, r.place, 'zh')} 開槍前準星偏 {r.pre_aim_deg:.1f}°" + ("，這次對槍陣亡" if r.died_b else ""))
                             for r in off.head(2).itertuples(index=False)]
                good_b = b_pa[(b_pa["map"] == sp["map"]) & (b_pa["killed"].fillna(False).astype(bool)) & (b_pa["pre_aim_deg"] <= 2.5)]
                good_clips = [_fmt_clip({"match_id": r.match_id, "map": r.map, "round": int(r.round), "t": r.t, "place": None},
                                        f"Clean {r.pre_aim_deg:.1f}° pre-aim entry kill",
                                        f"預瞄誤差只有 {r.pre_aim_deg:.1f}°，拿下擊殺")
                              for r in good_b.head(1).itertuples(index=False)]
                fixes.append({
                    "key": "preaim_blindspot", "metric_key": "pre_aim", "unit": "°",
                    "current_val": round(overall_pa, 1), "target_val": round(max(1.8, overall_pa - 0.6), 1), "direction": "lower",
                    "wpa_cost": round(cost_tot / rounds, 2), "rounds_lost_per_match": loss_est,
                    "title": f"Pre-aim blindspot at {map_label(sp['map'], 'en')} {callout(sp['map'], sp['place'], 'en')} ({sp['pa']:.1f}° vs {overall_pa:.1f}° avg)",
                    "title_zh": f"特定點位預瞄偏差大：{map_label(sp['map'], 'zh')} {callout(sp['map'], sp['place'], 'zh')} 開槍前準星通常偏 {sp['pa']:.1f}°（你整體 {overall_pa:.1f}°）",
                    "why": f"Your overall pre-aim is {overall_pa:.1f}°, but at {map_label(sp['map'], 'en')} {callout(sp['map'], sp['place'], 'en')} ({int(sp['n'])} fights) your crosshair starts {sp['pa']:.1f}° off target.",
                    "why_zh": f"你整體預瞄只有 {overall_pa:.1f}° 很穩定，但在 {map_label(sp['map'], 'zh')} {callout(sp['map'], sp['place'], 'zh')}（{int(sp['n'])} 次交戰）拉出來前準星偏離常規頭線 {sp['pa']:.1f}°。",
                    "action": f"Practice prefire angles specifically around {callout(sp['map'], sp['place'], 'en')} so your crosshair meets the corner before peeking.",
                    "action_zh": f"針對 {map_label(sp['map'], 'zh')} {callout(sp['map'], sp['place'], 'zh')} 練 5 分鐘 Prefire，拉出身位前先把準星貼好該角頭線。",
                    "film_room": {"mistakes": bad_clips, "good_contrast": good_clips},
                })

    # F. First-shot while moving leak (rifles/pistols)
    if len(bu):
        acc_b = bu[~bu["wclass"].isin(["smg", "shotgun"])]
        if len(acc_b) >= 20:
            mv_pct = round(100.0 * float(acc_b["first_moving"].fillna(False).astype(bool).mean()), 1)
            lob_mv = db.q(f"SELECT AVG(first_moving::INT)*100 v FROM bursts WHERE match_id IN ({ids}) AND steamid <> ? AND wclass NOT IN ('smg','shotgun')", [sid])["v"][0]
            lob_mv = float(lob_mv) if pd.notna(lob_mv) else 35.0
            if mv_pct >= max(36.0, lob_mv + 4.0):
                mv_fights = acc_b[acc_b["first_moving"].fillna(False).astype(bool)]
                st_fights = acc_b[~acc_b["first_moving"].fillna(False).astype(bool)]
                mv_w = 100.0 * float(mv_fights["killed"].fillna(False).astype(bool).mean()) if len(mv_fights) else 0.0
                st_w = 100.0 * float(st_fights["killed"].fillna(False).astype(bool).mean()) if len(st_fights) else 0.0
                died_m = mv_fights[mv_fights["died"].fillna(False).astype(bool)]
                cost_all, _ = died_cost(died_m)
                cost_tot = cost_all / max(1, len(died_m)) * len(mv_fights) * max(0.0, st_w - mv_w) / 100.0
                loss_est = round(cost_tot / 100.0 / n_matches, 2)
                # only a leak when the numbers show it: enough fights both ways, and moving clearly wins fewer
                if len(mv_fights) < 10 or len(st_fights) < 10 or st_w - mv_w < 5.0:
                    mv_fights = None
            if mv_pct >= max(36.0, lob_mv + 4.0) and mv_fights is not None:
                fixes.append({
                    "key": "first_moving", "metric_key": "first_moving", "unit": "%",
                    "current_val": mv_pct, "target_val": round(max(24.0, lob_mv - 2.0), 1), "direction": "lower",
                    "wpa_cost": round(cost_tot / rounds, 2), "rounds_lost_per_match": loss_est,
                    "title": f"Opening shots fired while moving ({mv_pct:.0f}% vs {lob_mv:.0f}% lobby)",
                    "title_zh": f"沒停穩就開第一槍偏多（你 {mv_pct:.0f}%，同場其他人 {lob_mv:.0f}%）",
                    "why": (f"When you stopped before the first shot you got the kill in {st_w:.0f}% of fights ({len(st_fights)}); "
                            f"when you fired while moving, {mv_w:.0f}% ({len(mv_fights)})."),
                    "why_zh": f"第一槍前有停穩：對槍擊殺率 {st_w:.0f}%（{len(st_fights)} 次）；移動中就開槍：只有 {mv_w:.0f}%（{len(mv_fights)} 次）。",
                    "action": "Tap the opposite strafe key cleanly before clicking mouse 1; shoot slightly later with 100% accuracy.",
                    "action_zh": "寧願晚開 60 毫秒，也要確保鬆開或反按方向鍵停穩再點第一發。",
                    "film_room": {"mistakes": [_fmt_clip({"match_id": r.match_id, "map": r.map, "round": int(r.round), "t": r.t, "place": None},
                                                         f"Shot moving with {weapon_label(r.weapon)} and died", f"{weapon_label(r.weapon)} 沒停穩就開槍，這次對槍陣亡")
                                              for r in mv_fights[mv_fights["died"].fillna(False).astype(bool)].head(2).itertuples(index=False)],
                                  "good_contrast": [_fmt_clip({"match_id": r.match_id, "map": r.map, "round": int(r.round), "t": r.t, "place": None},
                                                              f"Stopped cleanly -> {weapon_label(r.weapon)} kill", f"{weapon_label(r.weapon)} 停穩後開槍，拿下擊殺")
                                                    for r in st_fights[st_fights["killed"].fillna(False).astype(bool)].head(1).itertuples(index=False)]},
                })

    # a card is only a "root cause" when it really costs rounds: under 0.1 round per match it is noise
    fixes = [f for f in fixes if (f.get("rounds_lost_per_match") or 0) >= MIN_ROUNDS_LOST]
    fixes.sort(key=lambda x: -x["rounds_lost_per_match"])
    return fixes[:5], strengths


# ------------------------------------------------------------------ 4. Adaptive 10-Min Warmup Plan
def _warmup_plan(ratings: dict, fixes: list[dict], top_map: str | None) -> list[dict]:
    plan = []
    fix_keys = {f["key"] for f in fixes}
    mp_name = (top_map or "mirage").replace("de_", "").title()
    pil = {p["key"]: p["you"] for p in ratings.get("pillars", [])}

    if "preaim_blindspot" in fix_keys or (pil.get("aim", 60) < 60):
        plan.append({"mins": 4, "title": f"{mp_name} Prefire & Head-Height Angles",
                     "title_zh": f"{mp_name} 預瞄點與常規頭線 Prefire（4 分鐘）",
                     "detail": "Walk angles keeping crosshair glued to corner head height; micro-adjust only after clear sightline.",
                     "detail_zh": "進練習房跑常走路線，拉出掩體前先鎖定頭線再橫移，重點修正特定點位的預瞄偏差。"})
    else:
        plan.append({"mins": 4, "title": "100-Bot Precision Flick + Tracking",
                     "title_zh": "精準爆頭追蹤練習（4 分鐘）",
                     "detail": "Focus on zero overshooting and clean 1-taps to maintain sharp pre-aim.",
                     "detail_zh": "專注不拉過頭與一發精準點頭，保持低誤差預瞄手感。"})

    if "first_moving" in fix_keys or "crouch_long" in fix_keys:
        plan.append({"mins": 4, "title": "Counter-Strafe Stop-Shot & Standing Burst DM",
                     "title_zh": "死鬥禁蹲＋AD 急停短點（4 分鐘）",
                     "detail": "Unbind crouch for 4 minutes in DM; only fire 2-round bursts immediately after counter-strafing.",
                     "detail_zh": "死鬥直接先暫時無視 Ctrl 鍵 4 分鐘！強制練習 AD 急停停穩後打 2–3 發短點，改掉遠距秒蹲。"})
    else:
        plan.append({"mins": 4, "title": "Multi-Angle Spray Transfer DM",
                     "title_zh": "高強度死鬥換靶壓槍（4 分鐘）",
                     "detail": "High-tempo rifle DM switching between burst and controlled 6-round sprays.",
                     "detail_zh": "練習中遠距點射與 6 發控槍壓掃的快速切換。"})

    if "greed_repeek" in fix_keys or "advantage_throw" in fix_keys or pil.get("utility", 60) < 55:
        plan.append({"mins": 2, "title": f"{mp_name} Safe Flash + Disengage Habit",
                     "title_zh": f"{mp_name} 2 顆反清閃＋拿殺後即退模擬（2 分鐘）",
                     "detail": "Throw 2 pop-flashes you actually need on your main map and rehearse tucking right after kill #1.",
                     "detail_zh": "複習你最常打地圖的 2 顆常用順爆閃，並在腦中設定「打掉第一個就縮回」的節奏觸發器。"})
    else:
        plan.append({"mins": 2, "title": "Pistol & Reaction Snap",
                     "title_zh": "手槍急停微調收尾（2 分鐘）",
                     "detail": "50 USP/Glock headshots moving cleanly between shots for pistol round wins.",
                     "detail_zh": "打 50 個 USP／Glock 移動急停爆頭，拉高開局手槍局手感。"})
    return plan


# ------------------------------------------------------------------ 5. Closed-Loop Mission Tracker
def _eval_match_metric(metric_key: str, mid: str, m_pm: pd.DataFrame, m_deaths: pd.DataFrame,
                       m_kills: pd.DataFrame, m_bu: pd.DataFrame, m_ut: pd.DataFrame) -> float | None:
    if metric_key == "greed_repeek":
        return float(_is_greed(m_deaths).sum()) if len(m_deaths) else 0.0
    if metric_key == "advantage_throw":
        rnds = max(1, int(m_pm["rounds"].iloc[0])) if len(m_pm) else 1
        adv = m_deaths[(pd.to_numeric(m_deaths["adv"], errors="coerce").fillna(0) >= 1) & (~m_deaths["traded"].fillna(True).astype(bool))] if len(m_deaths) else m_deaths
        return round(100.0 * len(adv) / rnds, 1)
    if metric_key == "early_t":
        if m_pm.empty or not int(m_pm["rounds_t"].iloc[0] or 0):
            return None
        return round(100.0 * int(m_pm["early_deaths_t"].iloc[0] or 0) / int(m_pm["rounds_t"].iloc[0]), 1)
    if metric_key == "early_ct":
        if m_pm.empty or not int(m_pm["rounds_ct"].iloc[0] or 0):
            return None
        return round(100.0 * int(m_pm["early_deaths_ct"].iloc[0] or 0) / int(m_pm["rounds_ct"].iloc[0]), 1)
    if metric_key == "first_moving":
        sub = m_bu[~m_bu["wclass"].isin(["smg", "shotgun"])] if len(m_bu) else m_bu
        return round(100.0 * float(sub["first_moving"].fillna(False).astype(bool).mean()), 1) if len(sub) else None
    if metric_key == "crouch_long":
        sub = m_bu[m_bu["wclass"].isin(["rifle", "pistol"]) & (pd.to_numeric(m_bu["dist"], errors="coerce") >= 866.0)] if len(m_bu) else m_bu
        return round(100.0 * float(sub["crouch_spray"].fillna(False).astype(bool).mean()), 1) if len(sub) else None
    if metric_key == "wasted_util":
        return round(100.0 * float(m_ut["wasted"].fillna(False).astype(bool).mean()), 1) if len(m_ut) else None
    if metric_key == "untraded":
        return float(m_pm["untraded_rate"].iloc[0]) if len(m_pm) and pd.notna(m_pm["untraded_rate"].iloc[0]) else None
    if metric_key == "pre_aim":
        return _clean_num(m_bu["pre_aim_deg"].dropna().median(), 1) if len(m_bu) and m_bu["pre_aim_deg"].notna().any() else None
    if metric_key == "ttd_ms":
        return _clean_num(m_bu["ttd_ms"].dropna().median(), 0) if len(m_bu) and m_bu["ttd_ms"].notna().any() else None
    return None


def evaluate_missions(db: DB, sid: str) -> list[dict]:
    from .history import list_missions
    ms = list_missions(db, sid)
    if not ms:
        return []
    h = player_history(db, sid).sort_values("played_at")
    if h.empty:
        return [{**m, "checks": [], "passed_count": 0, "ready_to_graduate": False} for m in ms]

    recent = h.tail(5)
    mids = list(recent["match_id"])
    ids = _ids(mids)
    deaths = db.q(f'SELECT match_id, "round", t, traded, adv, after_kill FROM deaths WHERE steamid = ? AND match_id IN ({ids}) AND killer_steamid IS NOT NULL', [sid])
    kills = db.q(f'SELECT match_id, "round", t FROM deaths WHERE killer_steamid = ? AND match_id IN ({ids})', [sid])
    bu = db.q(f"SELECT match_id, wclass, dist, first_moving, crouch_spray, pre_aim_deg, ttd_ms FROM bursts WHERE steamid = ? AND match_id IN ({ids})", [sid])
    ut = db.q(f"SELECT match_id, wasted FROM utility WHERE steamid = ? AND match_id IN ({ids})", [sid])

    out = []
    for m in ms:
        n_tgt = int(m.get("target_matches") or 5)
        sub_h = h.tail(n_tgt)
        checks = []
        for mr in sub_h.itertuples(index=False):
            mid = mr.match_id
            m_pm = recent[recent["match_id"] == mid]
            m_d = deaths[deaths["match_id"] == mid] if len(deaths) else deaths
            m_k = kills[kills["match_id"] == mid] if len(kills) else kills
            m_b = bu[bu["match_id"] == mid] if len(bu) else bu
            m_u = ut[ut["match_id"] == mid] if len(ut) else ut
            val = _eval_match_metric(m["metric_key"], mid, m_pm, m_d, m_k, m_b, m_u)
            if val is None:
                continue
            passed = (val <= float(m["target_val"])) if m["direction"] == "lower" else (val >= float(m["target_val"]))
            checks.append({"match_id": mid, "map": mr.map, "played_at": str(mr.played_at)[:16], "val": val, "passed": bool(passed)})
        passed_n = sum(1 for c in checks if c["passed"])
        cur_avg = round(float(np.mean([c["val"] for c in checks])), 1) if checks else None
        out.append({
            **m,
            "checks": checks,
            "current_val": cur_avg,
            "passed_count": passed_n,
            "checked_count": len(checks),
            "ready_to_graduate": len(checks) >= 3 and passed_n >= 3,
        })
    return out


# ------------------------------------------------------------------ 6. Pre-Queue Map Cheat Sheet
CHEAT_MIN_ROUNDS = 15     # a role / duo hold needs this many rounds before it is advice
CHEAT_MIN_FIGHTS = 12     # a spot needs this many kills + deaths before it is called strong or weak

def _cheat_clips(df: pd.DataFrame, map_name: str, n: int = 3) -> list[dict]:
    """Replay links for a cheat-sheet line: a few of the rounds behind it."""
    if df is None or not len(df):
        return []
    rows = df.tail(n)
    return [{"match_id": r.match_id, "map": map_name, "round": int(r.round), "t": round(float(r.t), 1)} for r in rows.itertuples(index=False)]


def map_cheat_sheet(db: DB, sid: str, map_name: str, last_n: int | None = None) -> dict:
    from .habits import ROLE_LABELS, map_report
    from .synergy import synergy_report

    mr = map_report(db, sid, maps=[map_name], last_n=last_n)
    maps_list = mr.get("maps") or []
    if not maps_list:
        return {"map": map_name, "matches": 0}
    mdata = maps_list[0]

    h, mids = _match_list(db, sid, maps=[map_name], last_n=last_n)
    ids = _ids(mids)
    deaths = db.q(f"""SELECT match_id, "round", t, side, place, traded, adv, mate_dist FROM deaths
                      WHERE steamid = ? AND match_id IN ({ids}) AND killer_steamid IS NOT NULL""", [sid])
    # where YOU stood when you got the kill (the kills table), the same source as the map report's strong spots.
    # (deaths.place of your victims is where THEY stood, which made one place look both strong and losing.)
    kills = db.q(f"""SELECT match_id, "round", t, side, place FROM kills
                     WHERE steamid = ? AND match_id IN ({ids})""", [sid])
    ut = db.q(f"SELECT side, type, place, wasted, enemies_blinded, enemy_dmg FROM utility WHERE steamid = ? AND match_id IN ({ids})", [sid])

    keep_doing, stop_doing, utility_duo = [], [], []
    # Winning roles & strong spots
    best_roles = []
    for sd_row in mdata.get("sides", []):
        sd = sd_row["side"]
        for r in sd_row.get("roles", []):
            # "rotate" / "retake" are decisions made mid-round, not a plan you can pick before the round
            if r["rounds"] >= CHEAT_MIN_ROUNDS and (r["win_pct"] or 0) >= 55 and r["role"] not in ("rotate", "retake"):
                best_roles.append((sd, r))
    best_roles.sort(key=lambda x: (-(x[1]["win_pct"] or 0), -x[1]["rounds"]))
    for sd, r in best_roles[:2]:
        rl_en = ROLE_LABELS.get(r["role"], (r["role"], r["role"]))
        keep_doing.append({
            "en": f"{sd} {rl_en[0].split('(')[0].strip()}: {r['win_pct']:.0f}% round win across {r['rounds']} rounds ({r['kpr']:.2f} kills per round).",
            "zh": f"{sd} 打「{rl_en[1].split('（')[0]}」：共 {r['rounds']} 回合勝率 {r['win_pct']:.0f}%（每回合 {r['kpr']:.2f} 殺）。",
        })
    for sd_row in mdata.get("sides", []):
        sd = sd_row["side"]
        for sp in [x for x in sd_row.get("strong_places", []) if int(x["k"]) + int(x["d"]) >= CHEAT_MIN_FIGHTS][:1]:
            kd_txt = f"{sp['kd']:.2f}" if pd.notna(sp["kd"]) else "∞"
            kc = kills[(kills["side"] == sd) & (kills["place"] == sp["place"])].sort_values(["match_id", "round"]) if len(kills) else kills
            keep_doing.append({
                "en": f"{sd} {callout(map_name, sp['place'], 'en')}: you win your fights here, {int(sp['k'])} kills and {int(sp['d'])} deaths (K/D {kd_txt}). Keep playing this spot.",
                "zh": f"{sd} {callout(map_name, sp['place'], 'zh')}：你在這裡打得好，{int(sp['k'])} 殺 {int(sp['d'])} 死（K/D {kd_txt}）。這個位置可以繼續打。",
                "clips": _cheat_clips(kc, map_name),
            })

    # Worst death spots & danger timing window
    worst_stop_zh = None
    if len(deaths):
        sp_d = deaths[deaths["place"].notna()].groupby(["side", "place"]).agg(
            d=("t", "size"), avg_t=("t", "median")).reset_index()
        sp_k = kills[kills["place"].notna()].groupby(["side", "place"]).size().rename("k").reset_index() if len(kills) else pd.DataFrame(columns=["side", "place", "k"])
        sp_m = sp_d.merge(sp_k, on=["side", "place"], how="left").fillna({"k": 0})
        sp_m["kd"] = sp_m["k"] / sp_m["d"].clip(lower=1)
        # losing = clearly more deaths than kills there (the mirror of the map report's strong spots, so a place
        # can never be listed as both)
        bad = sp_m[(sp_m["d"] + sp_m["k"] >= CHEAT_MIN_FIGHTS) & (sp_m["d"] >= max(5, len(mids)))
                   & (sp_m["d"] >= 1.5 * sp_m["k"])].sort_values(["kd", "d"], ascending=[True, False])
        trade_r = float(INSIGHT_CONFIG.get("trade_range_units", 500.0))
        for row in bad.head(2).itertuples(index=False):
            dd = deaths[(deaths["side"] == row.side) & (deaths["place"] == row.place)]
            md = pd.to_numeric(dd["mate_dist"], errors="coerce")
            alone = int((md.isna() | (md > trade_r)).sum())
            untraded = int((~dd["traded"].fillna(True).astype(bool)).sum())
            q1, q3 = float(dd["t"].quantile(0.25)), float(dd["t"].quantile(0.75))
            n = int(row.d)
            mostly_alone = alone * 2 >= n
            if worst_stop_zh is None:
                worst_stop_zh = f"{row.side} {callout(map_name, row.place, 'zh')} " + ("別一個人去" if mostly_alone else "先丟道具再打")
            tip_zh = "大多是一個人，下次帶隊友一起或先丟道具。" if mostly_alone else "多數時候隊友在附近，問題比較像是架槍角度或時機，先丟道具再打。"
            tip_en = ("Mostly alone: next time go with a teammate or use utility first." if mostly_alone
                      else "Usually a teammate was close, so it is more the angle or timing: use utility before taking the fight.")
            stop_doing.append({
                "en": (f"{row.side} {callout(map_name, row.place, 'en')}: you lose your fights here, {int(row.k)} kills for {n} deaths. "
                       f"Of those {n} deaths: {alone} with no teammate within ~{trade_r * 0.0254:.0f} m, {untraded} not traded; "
                       f"half of them between {q1:.0f}s and {q3:.0f}s into the round (median {row.avg_t:.0f}s). {tip_en}"),
                "zh": (f"{row.side} {callout(map_name, row.place, 'zh')}：你在這裡吃虧，{int(row.k)} 殺 {n} 死。"
                       f"這 {n} 次死亡：{alone} 次身邊約 {trade_r * 0.0254:.0f} 公尺內沒有隊友，{untraded} 次沒人換回；"
                       f"一半發生在開局後第 {q1:.0f}–{q3:.0f} 秒（中位數 {row.avg_t:.0f} 秒）。{tip_zh}"),
                "clips": _cheat_clips(dd.sort_values(["match_id", "round"]), map_name),
            })

    # Best utility + Duo hold
    if len(ut):
        good_ut = ut[(~ut["wasted"].fillna(False).astype(bool)) & ut["place"].notna()]
        if len(good_ut):
            top_ut = good_ut.groupby(["side", "type", "place"]).size().sort_values(ascending=False).head(1)
            sd_u, tp_u, pl_u = top_ut.index[0]
            utility_duo.append({
                "en": f"Reliable {sd_u} { {'he': 'HE'}.get(tp_u, tp_u)} onto {callout(map_name, pl_u, 'en')} ({int(top_ut.iloc[0])} effective throws).",
                "zh": f"常用有效 {sd_u} 道具：往 {callout(map_name, pl_u, 'zh')} 的{ {'smoke': '煙霧彈', 'flash': '閃光彈', 'molotov': '燃燒彈', 'he': '高爆手雷'}.get(tp_u, tp_u)}（有效 {int(top_ut.iloc[0])} 次）。",
            })
    syn = synergy_report(db, sid, maps=[map_name], last_n=last_n)
    holds = [h_ for h_ in (syn.get("duo_holds") or []) if h_.get("rounds", 0) >= CHEAT_MIN_ROUNDS]
    if holds:
        dh = holds[0]
        utility_duo.append({
            "en": f"CT duo hold with {dh['name']} at {callout(map_name, dh['place'], 'en')}: {dh['win_pct']:.0f}% round win ({dh['rounds']} rounds).",
            "zh": f"CT 跟 {dh['name']} 雙排守 {callout(map_name, dh['place'], 'zh')}：勝率 {dh['win_pct']:.0f}%（{dh['rounds']} 回合）。",
        })
    else:
        # a teammate only goes here when you actually win more rounds with them than you usually do on this map
        sides = mdata.get("sides", [])
        my_rounds = sum(int(x.get("rounds") or 0) for x in sides)
        my_win = (sum((x.get("win_pct") or 0) * int(x.get("rounds") or 0) for x in sides) / my_rounds) if my_rounds else None
        good = [x for x in (syn.get("teammates") or []) if x.get("matches", 0) >= 3 and my_win is not None
                and (x.get("round_win_pct") or 0) >= my_win + 3]
        if good:
            tm = good[0]
            utility_duo.append({
                "en": f"With {tm['name']} ({tm['matches']} matches) you win {tm['round_win_pct']:.0f}% of rounds here, vs {my_win:.0f}% overall on this map.",
                "zh": f"跟 {tm['name']} 同隊（{tm['matches']} 場）這張圖回合勝率 {tm['round_win_pct']:.0f}%，你這張圖平均 {my_win:.0f}%。",
            })

    mantra_en = keep_doing[0]["en"] if keep_doing else f"Play disciplined spacing on {map_label(map_name, 'en')}."
    if stop_doing:
        mantra_en = f"{mantra_en.split('(')[0].strip()}. {stop_doing[0]['en'].split('(')[0].strip()}."
    mantra_zh = (f"本圖口訣：{keep_doing[0]['zh'].split('：')[0]}為主軸" if keep_doing else f"{map_label(map_name, 'zh')} 以穩住節奏為主")
    if worst_stop_zh:
        mantra_zh += f"；{worst_stop_zh}。"
    else:
        mantra_zh += "。"

    return {
        "map": map_name,
        "matches": mdata["matches"],
        "wins": mdata["wins"],
        "rating": mdata["rating"],
        "keep_doing": keep_doing,
        "stop_doing": stop_doing,
        "utility_duo": utility_duo,
        "mantra_en": mantra_en,
        "mantra_zh": mantra_zh,
    }


# ------------------------------------------------------------------ 7. Unified Coach Hub + Dossier + AI Chat
def coach_hub(db: DB, sid: str, maps: list[str] | None = None, last_n: int | None = None,
              precomputed_ratings: dict | None = None) -> dict:
    h, mids = _match_list(db, sid, maps, last_n)
    if not mids:
        return {"matches": 0}
    rat = precomputed_ratings if precomputed_ratings is not None else player_ratings(db, sid, maps=maps, last_n=last_n)
    wvl = _win_vs_loss(db, sid, mids, h)
    fixes, root_strengths = _root_causes(db, sid, mids, h, rat)
    mental = _mental_profile(db, sid, mids, h)
    top_map = str(h["map"].value_counts().index[0]) if len(h) else None
    warmup = _warmup_plan(rat, fixes, top_map)
    missions = evaluate_missions(db, sid)

    return {
        "matches": len(mids),
        "player_name": str(h["name"].iloc[-1]),
        "top_map": top_map,
        "ratings": rat,
        "win_vs_loss": wvl,
        "roi_fixes": fixes,
        "strengths": root_strengths,
        "mental": mental,
        "warmup_plan": warmup,
        "missions": missions,
    }


def build_dossier_markdown(db: DB, sid: str, maps: list[str] | None = None, last_n: int | None = None,
                           lang: str = "zh", hub: dict | None = None) -> str:
    """Compact structured player profile + evidence timestamps ready to paste into any LLM coach."""
    hub = hub if hub is not None else coach_hub(db, sid, maps=maps, last_n=last_n)
    if not hub.get("matches"):
        return "No matches analyzed yet."
    r = hub["ratings"]
    arch = r.get("archetype") or {}
    lines = [
        f"# CS2 Personal Coaching Dossier — {hub['player_name']} ({hub['matches']} matches, {r['rounds']} rounds)",
        f"- **Archetype**: {arch.get('title_zh' if lang == 'zh' else 'title')} ({r.get('weapon_role')})",
        f"- **Ratings**: HLTV 3.0 `{r.get('rating_3')}` (lobby `{r.get('lobby_rating_3')}`) | HLTV 2.0 `{r.get('rating_2')}` | Leetify `{r.get('leetify'):+.2f}` | RWS `{r.get('rws')}` | Net WPA/rnd `{r.get('net_wpa'):+.1f}%`",
        f"- **5 Pillars (0-100)**: " + ", ".join(f"{p['label_zh' if lang == 'zh' else 'label']} {p['you']:.0f} (lobby {p['lobby']:.0f})" for p in r.get("pillars", [])),
        "",
        "## Win vs Loss Fingerprint",
    ]
    wvl = hub.get("win_vs_loss") or {}
    if wvl.get("available"):
        for f in wvl["factors"][:5]:
            lines.append(f"- {f['label_zh' if lang == 'zh' else 'label']}: Wins `{f['win_val']}{f['unit']}` vs Losses `{f['loss_val']}{f['unit']}`")
    else:
        lines.append("- Need both won and lost matches for intra-player comparison.")

    lines += ["", "## Top ROI Leaks (Highest Rounds Cost)"]
    for idx, fx in enumerate(hub.get("roi_fixes") or [], 1):
        lines.append(f"{idx}. **{fx['title_zh' if lang == 'zh' else 'title']}** (~`{fx['rounds_lost_per_match']}` rnds/match lost)")
        lines.append(f"   - Fix: {fx['action_zh' if lang == 'zh' else 'action']}")
        clips = [f"{map_label(c['map'], 'en')} R{c['round']} {c['t']}s" for c in (fx.get("film_room", {}).get("mistakes") or [])]
        if clips:
            lines.append(f"   - Evidence clips: {', '.join(clips)}")

    mt = hub.get("mental") or {}
    if mt.get("fatigue_note") or (mt.get("tilt") or {}).get("note"):
        lines += ["", "## Mental & Fatigue"]
        if mt.get("fatigue_note"):
            lines.append(f"- {mt['fatigue_note']['zh' if lang == 'zh' else 'en']}")
        if (mt.get("tilt") or {}).get("note"):
            lines.append(f"- {mt['tilt']['note']['zh' if lang == 'zh' else 'en']}")

    if hub.get("top_map"):
        cs = map_cheat_sheet(db, sid, hub["top_map"], last_n=last_n)
        if cs.get("matches"):
            lines += ["", f"## Most Played Map ({hub['top_map']})"]
            for it in (cs.get("keep_doing") or [])[:2]:
                lines.append(f"- Keep: {it['zh' if lang == 'zh' else 'en']}")
            for it in (cs.get("stop_doing") or [])[:2]:
                lines.append(f"- Stop: {it['zh' if lang == 'zh' else 'en']}")

    return "\n".join(lines)


def ask_ai_coach(dossier_md: str, question: str, settings: dict, lang: str = "zh") -> str:
    """Optional AI Coach chat backed by local Ollama or OpenAI-compatible HTTP endpoint."""
    prov = (settings.get("ai_provider") or "off").strip().lower()
    if prov not in ("ollama", "openai_compat"):
        raise ValueError("AI Coach provider is turned off. Configure Ollama or an API endpoint in Settings.")
    base_url = (settings.get("ai_base_url") or "http://127.0.0.1:11434").rstrip("/")
    model = (settings.get("ai_model") or "qwen2.5:7b").strip()
    api_key = (settings.get("ai_api_key") or "").strip()

    sys_prompt = (
        "You are an elite CS2 tactical & mechanics coach. Base EVERY answer strictly on the player's dossier below. "
        "Cite exact numbers, maps, and round/timestamp clips (e.g. mirage R6 14s). Give concrete, non-generic adjustments. "
        + ("Respond in Traditional Chinese (HK/TW CS2 terms)." if lang == "zh" else "Respond concisely in English.")
    )
    user_msg = f"PLAYER DOSSIER:\n{dossier_md}\n\nPLAYER QUESTION:\n{question.strip()}"

    if prov == "ollama":
        url = f"{base_url}/api/chat"
        payload = {"model": model, "stream": False, "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_msg}]}
        headers = {"Content-Type": "application/json"}
    else:
        url = f"{base_url}/v1/chat/completions" if not base_url.endswith("/v1") else f"{base_url}/chat/completions"
        payload = {"model": model, "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_msg}], "temperature": 0.4}
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        # a local 7B model on a CPU can take a minute or two to answer a long dossier
        with urllib.request.urlopen(req, timeout=180) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        hint = " (check the API key)" if e.code in (401, 403) else " (check the model name)" if e.code == 404 else ""
        raise RuntimeError(f"AI coach request failed: HTTP {e.code}{hint}") from e
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise RuntimeError(f"AI coach request failed: {e}") from e

    if prov == "ollama":
        return ((body.get("message") or {}).get("content") or "").strip()
    choices = body.get("choices") or []
    return (((choices[0].get("message") or {}).get("content") or "").strip()) if choices else ""

"""Utility impact analysis and grading: flash effectiveness, HE/molotov damage, smoke uptime, and wasted nades."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .analysis import Prepared, utility_on_time
from .history import DB, player_history

MIN_BLIND_S = 0.7
MOLLY_RADIUS = 420.0

TYPE_LABELS = {
    "flash": ("Flashbangs", "閃光彈"),
    "smoke": ("Smokes", "煙霧彈"),
    "molotov": ("Molotovs", "燃燒彈"),
    "he": ("HE Grenades", "手雷"),
}


def _ids(mids) -> str:
    return ",".join("'" + str(m).replace("'", "") + "'" for m in mids) or "''"


def _grade(score: float | None) -> str | None:
    if score is None:
        return None
    if score >= 82:
        return "S"
    if score >= 68:
        return "A"
    if score >= 52:
        return "B"
    if score >= 38:
        return "C"
    return "D"


def enrich_utility_throws(p: Prepared, ut_df: pd.DataFrame) -> pd.DataFrame:
    """Attach effectiveness and waste metrics to every grenade row from `playbook.utility_throws`."""
    extra_cols = [
        "on_time", "enemies_blinded", "enemy_blind_s", "teammates_blinded", "team_blind_s",
        "flash_assists", "enemy_dmg", "team_dmg", "kills", "duration_s", "wasted",
    ]
    if ut_df is None or ut_df.empty:
        out = ut_df.copy() if ut_df is not None else pd.DataFrame()
        for c in extra_cols:
            out[c] = pd.Series(dtype="object")
        return out

    from .rounds import assign_rounds
    tr = p.data.tickrate
    df = ut_df.copy()

    # On-time map from analysis.utility_on_time
    u_ot = utility_on_time(p)
    ot_exact = {(int(r), s, tp, int(tk)): bool(v)
                for r, s, tp, tk, v in zip(u_ot["round"], u_ot["steamid"], u_ot["type"], u_ot["tick"], u_ot["on_time"])}
    ot_loose = {}
    for r, s, tp, v in zip(u_ot["round"], u_ot["steamid"], u_ot["type"], u_ot["on_time"]):
        ot_loose.setdefault((int(r), s, tp), []).append(bool(v))

    # Expiry events for smokes and infernos
    round_end_tick = dict(zip(p.rounds["round"].astype(int), p.rounds["end_tick"].astype(int)))
    smoke_exp = assign_rounds(p.data.event("smokegrenade_expired"), p.rounds, tr)
    inferno_exp = assign_rounds(p.data.event("inferno_expire"), p.rounds, tr)

    def _exp_lookup(exp_df):
        by_ent, by_rnd = {}, {}
        if exp_df is not None and len(exp_df):
            has_ent = "entityid" in exp_df.columns
            for _, r in exp_df.iterrows():
                rn = int(r["round"])
                tk = int(r["tick"])
                ent = r.get("entityid") if has_ent else None
                if ent is not None and pd.notna(ent):
                    by_ent[(rn, int(ent))] = tk
                by_rnd.setdefault(rn, []).append(tk)
        return by_ent, by_rnd

    smk_ent, smk_rnd = _exp_lookup(smoke_exp)
    inf_ent, inf_rnd = _exp_lookup(inferno_exp)

    blinds_by_rnd = {int(rn): g for rn, g in p.blinds.groupby("round", sort=False)} if len(p.blinds) else {}
    hurts_by_rnd = {int(rn): g for rn, g in p.hurts.groupby("round", sort=False)} if len(p.hurts) else {}
    deaths_ek = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]] if len(p.deaths) else p.deaths
    deaths_by_rnd = {int(rn): g for rn, g in deaths_ek.groupby("round", sort=False)} if len(deaths_ek) else {}

    # Live frames per round for molotov zone presence fallback
    frames_by_rnd = {}
    fr = p.data.get_frames() if hasattr(p.data, "get_frames") else None
    if fr is not None and not fr.empty:
        f_live = assign_rounds(fr[fr["is_alive"].astype(bool)][["tick", "steamid", "X", "Y", "team_num"]], p.rounds, tr)
        if len(f_live):
            sides_map = {(int(r), s): sd for r, s, sd in zip(p.teams["round"], p.teams["steamid"], p.teams["side"])}
            f_live["side"] = [sides_map.get((int(rn), s)) for rn, s in zip(f_live["round"], f_live["steamid"])]
            frames_by_rnd = {int(rn): g for rn, g in f_live.groupby("round", sort=False)}

    has_assistedflash = "assistedflash" in deaths_ek.columns if len(deaths_ek) else False
    has_blind_ent = "entityid" in p.blinds.columns if len(p.blinds) else False

    rows_extra = []
    for row in df.itertuples(index=False):
        rn = int(row.round)
        sid = row.steamid
        side = row.side
        typ = row.type
        det_tick = int(getattr(row, "tick", 0) or 0)
        throw_tick = int(getattr(row, "throw_tick", det_tick) or det_tick)
        ent_id = getattr(row, "entityid", None)
        ent_int = int(ent_id) if ent_id is not None and pd.notna(ent_id) else None

        on_t = ot_exact.get((rn, sid, typ, throw_tick))
        if on_t is None and (rn, sid, typ) in ot_loose:
            on_t = ot_loose[(rn, sid, typ)][0]
        if on_t is None:
            on_t = True

        en_bl = tm_bl = fl_ast = en_dmg = tm_dmg = kills = 0
        en_bl_s = tm_bl_s = 0.0
        dur_s = None
        wasted = False
        rend = round_end_tick.get(rn, det_tick + int(30 * tr))

        if typ == "flash":
            bl = blinds_by_rnd.get(rn)
            if bl is not None and len(bl):
                sub = bl[bl["attacker_steamid"] == sid]
                if ent_int is not None and has_blind_ent and (sub["entityid"] == ent_int).any():
                    sub = sub[sub["entityid"] == ent_int]
                else:
                    sub = sub[(sub["tick"] >= det_tick - 4) & (sub["tick"] <= det_tick + 8)]
                sub = sub[sub["user_steamid"] != sid]
                if len(sub):
                    en = sub[sub["user_side"] != side]
                    tm = sub[sub["user_side"] == side]
                    en_good = en[en["blind_duration"] >= MIN_BLIND_S]
                    tm_good = tm[tm["blind_duration"] >= MIN_BLIND_S]
                    en_bl = int(en_good["user_steamid"].nunique())
                    tm_bl = int(tm_good["user_steamid"].nunique())
                    en_bl_s = round(float(en["blind_duration"].sum()), 2)
                    tm_bl_s = round(float(tm["blind_duration"].sum()), 2)
                    dr = deaths_by_rnd.get(rn)
                    if dr is not None and len(dr) and len(en_good):
                        blind_win = {
                            vs: (int(tk), int(tk + dur * tr))
                            for vs, tk, dur in zip(en_good["user_steamid"], en_good["tick"], en_good["blind_duration"])
                        }
                        assisted = set()
                        for _, drow in dr.iterrows():
                            vic = drow["user_steamid"]
                            if vic not in blind_win:
                                continue
                            b0, b1 = blind_win[vic]
                            if drow["tick"] >= b0 and drow["tick"] <= b1:
                                if (has_assistedflash and bool(drow.get("assistedflash")) and drow.get("assister_steamid") == sid) or drow["tick"] <= b1:
                                    assisted.add(vic)
                        fl_ast = len(assisted)
            wasted = en_bl == 0

        elif typ == "he":
            hr = hurts_by_rnd.get(rn)
            if hr is not None and len(hr):
                sub = hr[(hr["attacker_steamid"] == sid) & (hr["weapon"] == "hegrenade")
                         & (hr["tick"] >= det_tick - 2) & (hr["tick"] <= det_tick + 12)]
                if len(sub):
                    en_dmg = int(round(float(sub[sub["user_side"] != side]["eff_dmg"].sum())))
                    tm_dmg = int(round(float(sub[(sub["user_side"] == side) & (sub["user_steamid"] != sid)]["dmg_health"].sum())))
            dr = deaths_by_rnd.get(rn)
            if dr is not None and len(dr):
                dk = dr[(dr["attacker_steamid"] == sid) & (dr["weapon"] == "hegrenade")
                        & (dr["tick"] >= det_tick - 2) & (dr["tick"] <= det_tick + 12)]
                kills = int(len(dk))
            wasted = en_dmg == 0

        elif typ == "molotov":
            exp_tk = None
            if ent_int is not None and (rn, ent_int) in inf_ent:
                exp_tk = inf_ent[(rn, ent_int)]
            elif rn in inf_rnd:
                cands = [t_e for t_e in inf_rnd[rn] if t_e >= det_tick and t_e <= det_tick + int(9 * tr)]
                if cands:
                    exp_tk = min(cands)
            if exp_tk is None:
                exp_tk = min(rend, det_tick + int(7 * tr))
            dur_s = round(max(0.0, (exp_tk - det_tick) / tr), 1)
            hr = hurts_by_rnd.get(rn)
            if hr is not None and len(hr):
                sub = hr[(hr["attacker_steamid"] == sid) & hr["weapon"].isin(("inferno", "molotov", "incgrenade"))
                         & (hr["tick"] >= det_tick - 2) & (hr["tick"] <= exp_tk + 12)]
                if len(sub):
                    en_dmg = int(round(float(sub[sub["user_side"] != side]["eff_dmg"].sum())))
                    tm_dmg = int(round(float(sub[(sub["user_side"] == side) & (sub["user_steamid"] != sid)]["dmg_health"].sum())))
            dr = deaths_by_rnd.get(rn)
            if dr is not None and len(dr):
                dk = dr[(dr["attacker_steamid"] == sid) & dr["weapon"].isin(("inferno", "molotov", "incgrenade"))
                        & (dr["tick"] >= det_tick - 2) & (dr["tick"] <= exp_tk + 12)]
                kills = int(len(dk))
            if en_dmg == 0:
                fr_r = frames_by_rnd.get(rn)
                if fr_r is not None and len(fr_r) and pd.notna(row.x) and pd.notna(row.y):
                    en_fr = fr_r[(fr_r["side"] != side) & (fr_r["tick"] >= det_tick) & (fr_r["tick"] <= exp_tk)]
                    if len(en_fr):
                        d_min = float(np.hypot(en_fr["X"].to_numpy() - float(row.x), en_fr["Y"].to_numpy() - float(row.y)).min())
                        wasted = d_min > MOLLY_RADIUS
                    else:
                        wasted = True
                else:
                    wasted = True

        elif typ == "smoke":
            exp_tk = None
            if ent_int is not None and (rn, ent_int) in smk_ent:
                exp_tk = smk_ent[(rn, ent_int)]
            elif rn in smk_rnd:
                cands = [t_e for t_e in smk_rnd[rn] if t_e >= det_tick and t_e <= det_tick + int(22 * tr)]
                if cands:
                    exp_tk = min(cands)
            if exp_tk is None:
                exp_tk = min(rend, det_tick + int(18 * tr))
            dur_s = round(max(0.0, min(exp_tk, rend + int(2 * tr)) - det_tick) / tr, 1)
            wasted = det_tick >= rend or dur_s < 4.0

        rows_extra.append({
            "on_time": bool(on_t), "enemies_blinded": en_bl, "enemy_blind_s": en_bl_s,
            "teammates_blinded": tm_bl, "team_blind_s": tm_bl_s, "flash_assists": fl_ast,
            "enemy_dmg": en_dmg, "team_dmg": tm_dmg, "kills": kills, "duration_s": dur_s, "wasted": bool(wasted),
        })

    ex_df = pd.DataFrame(rows_extra, columns=extra_cols)
    for c in extra_cols:
        df[c] = ex_df[c].values
    return df


def _summarize_df(ut: pd.DataFrame, rounds: int = 0) -> dict:
    """Aggregate utility impact metrics for a single player or lobby slice."""
    if ut.empty:
        return {"total": 0, "score": None, "grade": None, "by_type": {}}
    n = len(ut)
    on_time = round(100 * float(ut["on_time"].fillna(True).astype(bool).mean()), 1)
    wasted_pct = round(100 * float(ut["wasted"].fillna(False).astype(bool).mean()), 1)
    total_dmg = int(ut["enemy_dmg"].fillna(0).sum())

    fl = ut[ut["type"] == "flash"]
    he = ut[ut["type"] == "he"]
    mo = ut[ut["type"] == "molotov"]
    sm = ut[ut["type"] == "smoke"]

    by_type = {}
    if len(fl):
        nf = len(fl)
        en_s = float(fl["enemy_blind_s"].fillna(0).sum())
        tm_s = float(fl["team_blind_s"].fillna(0).sum())
        by_type["flash"] = {
            "count": nf,
            "enemies_blinded": int(fl["enemies_blinded"].fillna(0).sum()),
            "enemies_per_flash": round(float(fl["enemies_blinded"].fillna(0).mean()), 2),
            "enemy_blind_s_per_flash": round(en_s / nf, 2),
            "teammates_blinded": int(fl["teammates_blinded"].fillna(0).sum()),
            "team_blind_s": round(tm_s, 1),
            "team_blind_s_per_flash": round(tm_s / nf, 2),
            "flash_assists": int(fl["flash_assists"].fillna(0).sum()),
            "effective_pct": round(100 * float((fl["enemies_blinded"].fillna(0) > 0).mean()), 1),
            "wasted_pct": round(100 * float(fl["wasted"].fillna(False).astype(bool).mean()), 1),
        }
    if len(he):
        by_type["he"] = {
            "count": len(he),
            "enemy_dmg": int(he["enemy_dmg"].fillna(0).sum()),
            "dmg_per_nade": round(float(he["enemy_dmg"].fillna(0).mean()), 1),
            "team_dmg": int(he["team_dmg"].fillna(0).sum()),
            "kills": int(he["kills"].fillna(0).sum()),
            "effective_pct": round(100 * float((he["enemy_dmg"].fillna(0) > 0).mean()), 1),
            "wasted_pct": round(100 * float(he["wasted"].fillna(False).astype(bool).mean()), 1),
        }
    if len(mo):
        by_type["molotov"] = {
            "count": len(mo),
            "enemy_dmg": int(mo["enemy_dmg"].fillna(0).sum()),
            "dmg_per_nade": round(float(mo["enemy_dmg"].fillna(0).mean()), 1),
            "team_dmg": int(mo["team_dmg"].fillna(0).sum()),
            "kills": int(mo["kills"].fillna(0).sum()),
            "avg_duration_s": round(float(mo["duration_s"].dropna().mean()), 1) if mo["duration_s"].notna().any() else None,
            "effective_pct": round(100 * float((mo["enemy_dmg"].fillna(0) > 0).mean()), 1),
            "wasted_pct": round(100 * float(mo["wasted"].fillna(False).astype(bool).mean()), 1),
        }
    if len(sm):
        by_type["smoke"] = {
            "count": len(sm),
            "avg_duration_s": round(float(sm["duration_s"].dropna().mean()), 1) if sm["duration_s"].notna().any() else None,
            "on_time_pct": round(100 * float(sm["on_time"].fillna(True).astype(bool).mean()), 1),
            "wasted_pct": round(100 * float(sm["wasted"].fillna(False).astype(bool).mean()), 1),
        }

    # Composite 0..100 score from available components
    parts, weights = [], []
    if "flash" in by_type:
        f = by_type["flash"]
        f_score = min(100.0, f["enemy_blind_s_per_flash"] * 34.0 + f["flash_assists"] * (40.0 / max(f["count"], 1)))
        f_score = max(0.0, f_score - f["team_blind_s_per_flash"] * 18.0)
        parts.append(f_score); weights.append(0.32)
    if "he" in by_type:
        h_score = min(100.0, by_type["he"]["dmg_per_nade"] * 5.0)
        parts.append(h_score); weights.append(0.20)
    if "molotov" in by_type:
        m_score = min(100.0, by_type["molotov"]["dmg_per_nade"] * 4.5 + (100.0 - by_type["molotov"]["wasted_pct"]) * 0.25)
        parts.append(m_score); weights.append(0.22)
    parts.append(on_time); weights.append(0.14)
    parts.append(max(0.0, 100.0 - wasted_pct)); weights.append(0.12)
    score = round(sum(p * w for p, w in zip(parts, weights)) / max(sum(weights), 1e-6))

    return {
        "total": n,
        "per_round": round(n / rounds, 2) if rounds else None,
        "score": int(score),
        "grade": _grade(score),
        "on_time_pct": on_time,
        "wasted_pct": wasted_pct,
        "total_enemy_dmg": total_dmg,
        "dmg_per_round": round(total_dmg / rounds, 1) if rounds else None,
        "by_type": by_type,
    }


def match_utility_summary(ut_df: pd.DataFrame, steamid: str, rounds: int = 0) -> dict:
    """Compact utility card for one match (player vs match lobby)."""
    if ut_df is None or ut_df.empty:
        return {"total": 0}
    me = ut_df[ut_df["steamid"] == steamid]
    lob = ut_df[ut_df["steamid"] != steamid]
    out = _summarize_df(me, rounds)
    if len(lob):
        lob_s = _summarize_df(lob, rounds * max(1, lob["steamid"].nunique()))
        out["lobby"] = {
            "score": lob_s.get("score"),
            "grade": lob_s.get("grade"),
            "on_time_pct": lob_s.get("on_time_pct"),
            "wasted_pct": lob_s.get("wasted_pct"),
            "by_type": lob_s.get("by_type", {}),
        }
    return out


def _throw_impact_score(r) -> float:
    return (float(r.flash_assists or 0) * 60.0 + float(r.enemy_blind_s or 0) * 8.0
            + float(r.enemy_dmg or 0) * 1.2 + float(r.kills or 0) * 45.0
            - float(r.team_blind_s or 0) * 10.0 - float(r.team_dmg or 0) * 1.5)


def _utility_takeaways(me: dict, lob: dict) -> list[dict]:
    out = []
    if not me.get("total"):
        return out
    bt, lbt = me.get("by_type", {}), lob.get("by_type", {})
    fl, lfl = bt.get("flash"), lbt.get("flash")
    if fl and fl["count"] >= 5:
        if lfl and fl["enemy_blind_s_per_flash"] >= lfl["enemy_blind_s_per_flash"] + 0.35:
            out.append({"good": True, "type": "flash",
                        "en": f"High-impact flashes: {fl['enemy_blind_s_per_flash']:.2f}s enemy blind per flash (lobby {lfl['enemy_blind_s_per_flash']:.2f}s) with {fl['flash_assists']} flash assists.",
                        "zh": f"閃光效率高：平均每顆閃致盲敵人 {fl['enemy_blind_s_per_flash']:.2f} 秒（全場 {lfl['enemy_blind_s_per_flash']:.2f} 秒），共 {fl['flash_assists']} 次閃光助攻。"})
        elif lfl and fl["enemy_blind_s_per_flash"] + 0.35 <= lfl["enemy_blind_s_per_flash"]:
            out.append({"good": False, "type": "flash",
                        "en": f"Flashes average only {fl['enemy_blind_s_per_flash']:.2f}s enemy blind (lobby {lfl['enemy_blind_s_per_flash']:.2f}s); {fl['wasted_pct']:.0f}% flashed zero enemies.",
                        "zh": f"閃光平均每顆只閃到敵人 {fl['enemy_blind_s_per_flash']:.2f} 秒（全場 {lfl['enemy_blind_s_per_flash']:.2f} 秒），{fl['wasted_pct']:.0f}% 完全沒閃到敵人。"})
        if fl["team_blind_s_per_flash"] >= 0.45:
            out.append({"good": False, "type": "teamflash",
                        "en": f"Frequent team-flashes: {fl['team_blind_s']:.1f}s total teammate blindness ({fl['teammates_blinded']} teammates blinded).",
                        "zh": f"常閃到隊友：累積致盲隊友 {fl['team_blind_s']:.1f} 秒（{fl['teammates_blinded']} 人次）。丟之前先報閃或看雷達。"})
    he, lhe = bt.get("he"), lbt.get("he")
    if he and he["count"] >= 4 and lhe:
        if he["dmg_per_nade"] >= lhe["dmg_per_nade"] + 3:
            out.append({"good": True, "type": "he",
                        "en": f"Strong HE damage: {he['dmg_per_nade']:.1f} damage per HE (lobby {lhe['dmg_per_nade']:.1f}).",
                        "zh": f"手雷傷害出色：每顆平均 {he['dmg_per_nade']:.1f} 傷害（全場 {lhe['dmg_per_nade']:.1f}）。"})
        elif he["dmg_per_nade"] + 3 <= lhe["dmg_per_nade"]:
            out.append({"good": False, "type": "he",
                        "en": f"Low HE value: {he['dmg_per_nade']:.1f} damage per HE (lobby {lhe['dmg_per_nade']:.1f}), {he['wasted_pct']:.0f}% dealt zero damage.",
                        "zh": f"手雷傷害偏低：每顆平均 {he['dmg_per_nade']:.1f} 傷害（全場 {lhe['dmg_per_nade']:.1f}），{he['wasted_pct']:.0f}% 沒炸到人。"})
    mo, lmo = bt.get("molotov"), lbt.get("molotov")
    if mo and mo["count"] >= 4 and mo["wasted_pct"] >= 60:
        out.append({"good": False, "type": "molotov",
                    "en": f"{mo['wasted_pct']:.0f}% of your molotovs had no enemy damage or nearby enemy (lobby {lmo['wasted_pct']:.0f}%)." if lmo else f"{mo['wasted_pct']:.0f}% of your molotovs were thrown without forcing an enemy.",
                    "zh": f"你的燃燒彈有 {mo['wasted_pct']:.0f}% 既沒燒到人、附近也沒敵人" + (f"（全場 {lmo['wasted_pct']:.0f}%）。" if lmo else "。")})
    if lob.get("on_time_pct") is not None and me["on_time_pct"] + 10 <= lob["on_time_pct"]:
        out.append({"good": False, "type": "timing",
                    "en": f"Utility timing {me['on_time_pct']:.0f}% on-time vs {lob['on_time_pct']:.0f}% lobby — use grenades before contact starts.",
                    "zh": f"道具時機只有 {me['on_time_pct']:.0f}% 準時（全場 {lob['on_time_pct']:.0f}%）——在交火發生前先丟道具。"})
    return out


def utility_summary(db: DB, steamid: str, maps: list[str] | None = None, last_n: int | None = None) -> dict:
    """Full utility impact & grading across stored matches."""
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
    ut = db.q(f"SELECT * FROM utility WHERE match_id IN ({ids})")
    if ut.empty:
        return {"matches": len(mids), "total": 0}
    me_df = ut[ut["steamid"] == steamid].copy()
    lob_df = ut[ut["steamid"] != steamid].copy()
    rounds = int(h["rounds"].sum())
    lob_rounds = int(db.q(f"SELECT COALESCE(SUM(rounds), 0) r FROM player_matches WHERE match_id IN ({ids}) AND steamid <> ?", [steamid])["r"][0])

    me = _summarize_df(me_df, rounds)
    lob = _summarize_df(lob_df, lob_rounds)
    me["matches"] = len(mids)
    me["rounds"] = rounds
    me["lobby"] = lob
    me["takeaways"] = _utility_takeaways(me, lob)

    # Top impactful throws and worst wasted/teamflash throws
    if len(me_df):
        me_df["_impact"] = [_throw_impact_score(r) for r in me_df.itertuples(index=False)]
        top_df = me_df[me_df["_impact"] >= 18].sort_values("_impact", ascending=False).head(6)
        bad_df = me_df[(me_df["team_blind_s"].fillna(0) >= 1.5) | (me_df["team_dmg"].fillna(0) >= 15)
                       | me_df["wasted"].fillna(False).astype(bool)].sort_values("_impact", ascending=True).head(6)
        def _fmt_throw(r):
            return {
                "match_id": r.match_id, "map": r.map, "round": int(r.round),
                "t": round(float(r.t), 1), "side": r.side, "type": r.type,
                "place": r.place, "throw_place": r.throw_place,
                "enemies_blinded": int(r.enemies_blinded or 0),
                "enemy_blind_s": round(float(r.enemy_blind_s or 0), 1),
                "teammates_blinded": int(r.teammates_blinded or 0),
                "team_blind_s": round(float(r.team_blind_s or 0), 1),
                "flash_assists": int(r.flash_assists or 0),
                "enemy_dmg": int(r.enemy_dmg or 0),
                "team_dmg": int(r.team_dmg or 0),
                "kills": int(r.kills or 0),
                "wasted": bool(r.wasted),
            }
        me["top_throws"] = [_fmt_throw(r) for r in top_df.itertuples(index=False)]
        me["worst_throws"] = [_fmt_throw(r) for r in bad_df.itertuples(index=False)]
        if "throw_x" in me_df.columns:
            tr_df = me_df[me_df["throw_x"].notna() & me_df["throw_y"].notna() & me_df["x"].notna() & me_df["y"].notna()]
            trajs = []
            for r in tr_df.tail(140).itertuples(index=False):
                eff = bool((r.enemies_blinded or 0) > 0 or (r.enemy_dmg or 0) > 0 or (r.type == "smoke" and not bool(r.wasted)))
                trajs.append({
                    "match_id": r.match_id, "map": r.map, "round": int(r.round), "t": round(float(r.t), 1),
                    "side": r.side, "type": r.type,
                    "throw_x": float(r.throw_x), "throw_y": float(r.throw_y), "x": float(r.x), "y": float(r.y),
                    "place": r.place, "effective": eff, "wasted": bool(r.wasted),
                    "enemy_dmg": int(r.enemy_dmg or 0), "enemy_blind_s": round(float(r.enemy_blind_s or 0), 1),
                    "team_blind_s": round(float(r.team_blind_s or 0), 1),
                })
            me["trajectories"] = trajs
        else:
            me["trajectories"] = []
    else:
        me["top_throws"] = []
        me["worst_throws"] = []
        me["trajectories"] = []
    return me

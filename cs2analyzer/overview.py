"""Personal overview across all stored matches: when, where and in what situation a player dies,
mistake patterns, shooting discipline, and auto-generated takeaways (en + zh)."""
from __future__ import annotations

import threading
from collections import OrderedDict

import pandas as pd

from .callouts import name as callout
from .history import DB, player_history
from .recurring import recurring_problems

PHASE_ORDER = ["0-15s", "15-30s", "30-45s", "45-60s", "60-90s", "90s+"]
TAGS = {
    "early": ("Died in the first 20s", "開局 20 秒內陣亡"),
    "untraded": ("Teammate nearby but no trade", "隊友在旁卻沒補到"),
    "died_with_advantage": ("Died while your team had more players", "人數優勢時陣亡"),
    "caught_facing_away": ("Killed while facing away from the killer", "被側面/背後擊殺"),
    "running": ("Killed while running (no counter-strafe)", "跑動中被擊殺（沒急停）"),
    "airborne": ("Killed while in the air (jump peek)", "跳躍中被擊殺"),
    "crouching": ("Killed while crouching", "蹲下時被擊殺"),
    "reloading": ("Killed while reloading", "換彈時被擊殺"),
    "knife_out": ("Killed with knife out", "拿刀時被擊殺"),
    "nade_out": ("Killed holding a grenade", "拿著道具時被擊殺"),
    "bomb_out": ("Killed holding C4", "拿著 C4 時被擊殺"),
    "flashed": ("Killed while flashed by enemy", "被敵方閃到時被擊殺"),
    "noisy": ("Ran loudly into the fight (1.5s+ of running in the last 3s)", "陣亡前 3 秒內跑步出聲 1.5 秒以上"),
    "teamflashed": ("Killed while flashed by a teammate", "被隊友閃到時被擊殺"),
}
SITUATIONS = {"adv": ("Man advantage", "人數優勢"), "even": ("Even", "人數相同"), "dis": ("Man disadvantage", "人數劣勢")}
BUYS = {"pistol": ("Pistol round", "手槍局"), "eco": ("Eco", "經濟局"), "force": ("Force buy", "強起"), "full": ("Full buy", "長槍局")}


def _where(steamid, match_ids):
    ids = ",".join("'" + m.replace("'", "") + "'" for m in match_ids) or "''"
    return f"steamid = '{steamid}' AND match_id IN ({ids})"


def player_overview(db: DB, steamid: str, maps: list[str] | None = None, last_n: int | None = None) -> dict:
    hist = player_history(db, steamid)
    if hist.empty:
        return {"steamid": steamid, "matches": 0}
    if maps:
        hist = hist[hist["map"].isin(maps)]
    if last_n:
        hist = hist.tail(int(last_n))
    if hist.empty:      # a map filter with no matches for this player
        return {"steamid": steamid, "matches": 0, "maps": sorted(player_history(db, steamid)["map"].unique())}
    mids = list(hist["match_id"])
    w = _where(steamid, mids)
    deaths = db.q(f"SELECT * FROM deaths WHERE {w}")
    kills = db.q(f"SELECT * FROM kills WHERE {w}")
    shots = db.q(f"SELECT wclass, SUM(shots) shots, SUM(first_shots) first_shots, SUM(first_moving) first_moving, "
                 f"SUM(first_airborne) first_airborne, SUM(first_hits) first_hits FROM shots WHERE {w} GROUP BY wclass")
    rounds_side = {"T": int(hist["rounds_t"].sum()), "CT": int(hist["rounds_ct"].sum())}
    n_deaths = len(deaths)

    # --- when: deaths by side x phase (rate per 100 rounds of that side)
    timing = []
    for side in ("T", "CT"):
        for ph in PHASE_ORDER:
            n = int(((deaths["side"] == side) & (deaths["phase"] == ph)).sum()) if n_deaths else 0
            timing.append({"side": side, "phase": ph, "deaths": n,
                           "per100": round(100 * n / rounds_side[side], 1) if rounds_side[side] else 0})
    k_timing = []
    for side in ("T", "CT"):
        for ph in PHASE_ORDER:
            k_timing.append({"side": side, "phase": ph,
                             "kills": int(((kills["side"] == side) & (kills["phase"] == ph)).sum()) if len(kills) else 0})

    # --- where: per map + place, deaths vs kills
    places = []
    if n_deaths:
        dg = deaths.groupby(["map", "side", "place"]).agg(deaths=("t", "size"), avg_t=("t", "mean"),
                                                           untraded=("tags", lambda s: int(s.fillna("").str.split(",").apply(lambda xs: "untraded" in xs).sum()))).reset_index()
        kg = (kills.groupby(["map", "side", "place"]).size().rename("kills").reset_index() if len(kills)
              else pd.DataFrame(columns=["map", "side", "place", "kills"]))
        pg = dg.merge(kg, on=["map", "side", "place"], how="left").fillna({"kills": 0})
        pg["kd"] = (pg["kills"] / pg["deaths"]).round(2)
        top_phase = deaths.groupby(["map", "side", "place"])["phase"].agg(lambda s: s.mode().iloc[0]).rename("top_phase")
        pg = pg.merge(top_phase.reset_index(), on=["map", "side", "place"], how="left")
        pg["avg_t"] = pg["avg_t"].round(1)
        places = pg.sort_values(["deaths", "kd"], ascending=[False, True]).head(40).to_dict("records")
        # exact spots (yours and the killer's) for the mini-map when hovering a place
        spots = {}
        for key, g in deaths.dropna(subset=["x", "y"]).groupby(["map", "side", "place"]):
            g = g.tail(30)
            spots[key] = [[round(float(a)), round(float(b)), None if pd.isna(c) else round(float(c)), None if pd.isna(d) else round(float(d))]
                          for a, b, c, d in zip(g["x"], g["y"], g.get("killer_x", g["x"] * float("nan")), g.get("killer_y", g["y"] * float("nan")))]
        for r in places:
            r["spots"] = spots.get((r["map"], r["side"], r["place"]), [])

    # --- situation: man advantage / economy / post-plant
    sit = []
    if n_deaths:
        adv = deaths["adv"].fillna(0)
        for key, mask in (("adv", adv > 0), ("even", adv == 0), ("dis", adv < 0)):
            sit.append({"key": key, "deaths": int(mask.sum()), "share": round(float(mask.mean()), 3)})
    buys = []
    if n_deaths:
        for b in ("pistol", "eco", "force", "full"):
            m = deaths["buy"] == b
            buys.append({"key": b, "deaths": int(m.sum()), "share": round(float(m.mean()), 3)})
    post_plant = int(deaths["post_plant"].sum()) if n_deaths else 0

    # --- mistakes (tags)
    tag_rows = []
    if n_deaths:
        exploded = deaths.assign(tag=deaths["tags"].fillna("").str.split(",")).explode("tag")
        exploded = exploded[exploded["tag"].isin(TAGS)]
        for tag, g in exploded.groupby("tag"):
            ex = g.sort_values("match_id").tail(3)[["match_id", "map", "round", "t", "place"]].to_dict("records")
            tag_rows.append({"tag": tag, "count": len(g), "share": round(len(g) / n_deaths, 3),
                             "label": TAGS[tag][0], "label_zh": TAGS[tag][1], "examples": ex})
        tag_rows.sort(key=lambda r: -r["count"])

    # --- shooting
    shooting = []
    for _, r in shots.iterrows():
        fs = r["first_shots"] or 0
        shooting.append({"wclass": r["wclass"], "shots": int(r["shots"]), "first_shots": int(fs),
                         "moving_pct": round(100 * r["first_moving"] / fs, 1) if fs else None,
                         "airborne_pct": round(100 * r["first_airborne"] / fs, 1) if fs else None,
                         "first_hit_pct": round(100 * r["first_hits"] / fs, 1) if fs else None})
    shooting.sort(key=lambda r: -r["first_shots"])

    # --- by map
    bymap = (hist.groupby("map").agg(matches=("match_id", "count"), wins=("match_result", lambda s: int((s == "win").sum())),
                                     rating=("rating", "mean"), adr=("adr", "mean"), kast=("kast", "mean"))
             .round(2).reset_index().to_dict("records"))

    totals = {
        "matches": len(hist), "wins": int((hist["match_result"] == "win").sum()),
        "losses": int((hist["match_result"] == "loss").sum()), "rounds": int(hist["rounds"].sum()),
        "kills": int(hist["kills"].sum()), "deaths": int(hist["deaths"].sum()),
        "rating": round(float(hist["rating"].mean()), 2) if hist["rating"].notna().any() else None,
        "adr": round(float(hist["adr"].mean()), 1), "kast": round(float(hist["kast"].mean()), 1),
        "hs_pct": round(float(hist["hs_pct"].mean()), 1),
        "clutches_won": int(hist["clutches_won"].sum()), "clutches_attempted": int(hist["clutches_attempted"].sum()),
        "opening_kills": int(hist["opening_kills"].sum()), "opening_deaths": int(hist["opening_deaths"].sum()),
    }
    trend = hist[["played_at", "map", "match_id", "rating", "adr", "kast", "match_result", "kills", "deaths"]].copy()
    trend["played_at"] = trend["played_at"].astype(str)
    death_points = []
    if n_deaths:
        dp_df = deaths.dropna(subset=["x", "y"]).groupby("map", sort=False).tail(250)
        for r_dp in dp_df.itertuples(index=False):
            death_points.append({
                "map": r_dp.map,
                "side": r_dp.side,
                "x": round(float(r_dp.x)),
                "y": round(float(r_dp.y)),
                "killer_x": None if pd.isna(r_dp.killer_x) else round(float(r_dp.killer_x)),
                "killer_y": None if pd.isna(r_dp.killer_y) else round(float(r_dp.killer_y)),
            })
    rec = recurring_problems(db, steamid, mids)
    ov = {
        "steamid": steamid, "name": hist["name"].iloc[-1], "totals": totals, "timing": timing, "kill_timing": k_timing,
        "places": places, "situations": sit, "buys": buys, "post_plant_deaths": post_plant, "mistakes": tag_rows,
        "shooting": shooting, "by_map": bymap, "trend": trend.to_dict("records"), "death_points": death_points,
        "recurring": rec, "maps": sorted(player_history(db, steamid)["map"].unique()),
    }
    ov["aim"] = aim_overview(db, steamid, mids, w, int(hist["rounds"].sum()))
    ov["takeaways"] = takeaways(ov, rounds_side, n_deaths)
    return ov


_aim_cache: OrderedDict = OrderedDict()
_aim_lock = threading.Lock()


def aim_overview(db: DB, steamid: str, mids: list, w: str, rounds: int) -> dict:
    """Shared by the overview and the ratings, which ask for the same numbers at the same time on page load."""
    key = (id(db), getattr(db, "version", 0), steamid, tuple(mids), w, rounds)
    with _aim_lock:         # one at a time: the second caller then gets the first one's result
        if key not in _aim_cache:
            _aim_cache[key] = _aim_overview(db, steamid, mids, w, rounds)
            while len(_aim_cache) > 32:
                _aim_cache.popitem(last=False)
        _aim_cache.move_to_end(key)
        return _aim_cache[key]


def _aim_overview(db: DB, steamid: str, mids: list, w: str, rounds: int) -> dict:
    from .aim import summarize
    bl = db.q(f"SELECT * FROM bullets WHERE {w}")
    bu = db.q(f"SELECT * FROM bursts WHERE {w}")
    mv = db.q(f"SELECT COALESCE(SUM(footsteps),0) f, COALESCE(SUM(jumps),0) j FROM movement WHERE {w}")
    out = summarize(bl, bu, int(mv["f"][0]), int(mv["j"][0]), rounds)
    # same numbers for everyone else in these matches, as a reference
    ids = ",".join("'" + m.replace("'", "") + "'" for m in mids) or "''"
    lob = db.q(f"""SELECT AVG(hit::INT)*100 acc FROM bullets WHERE match_id IN ({ids}) AND steamid <> '{steamid}'""")
    lb = db.q(f"""SELECT AVG(first_moving::INT)*100 mv, AVG(CASE WHEN shots>=3 THEN crouch_spray::INT END)*100 cr,
                         MEDIAN(stop_ms) st, AVG(CASE WHEN first_hit_n=1 THEN 1 ELSE 0 END)*100 fb,
                         MEDIAN(ttd_ms) ttd, MEDIAN(pre_aim_deg) pa
                  FROM bursts WHERE match_id IN ({ids}) AND steamid <> '{steamid}'""")
    first = db.q(f"""SELECT MEDIAN(v_off) h, AVG(CASE WHEN v_off BETWEEN 55 AND 75 THEN 1 ELSE 0 END)*100 hl
                     FROM bullets WHERE match_id IN ({ids}) AND steamid <> '{steamid}' AND idx=1 AND dist BETWEEN 150 AND 3500""")
    g = lambda df, c: None if df.empty or pd.isna(df[c][0]) else round(float(df[c][0]), 1)
    # recent form: same numbers over the latest 10 of these matches
    rec = mids[-10:]
    if len(mids) > 10:
        rw = f"steamid = '{steamid}' AND match_id IN ({','.join(chr(39) + m.replace(chr(39), '') + chr(39) for m in rec)})"
        r = summarize(db.q(f"SELECT * FROM bullets WHERE {rw}"), db.q(f"SELECT * FROM bursts WHERE {rw}"))
        from .aim import HEADLINE
        out["recent"] = {k: r.get(k) for k in HEADLINE}
        for wc, c in out.get("classes", {}).items():
            rc = r.get("classes", {}).get(wc)
            if rc:
                c["recent"] = {k: rc.get(k) for k in HEADLINE}
        out["recent_n"] = len(rec)
    out["lobby"] = {"accuracy": g(lob, "acc"), "first_moving_pct": g(lb, "mv"), "crouch_spray_pct": g(lb, "cr"),
                    "stop_ms_median": g(lb, "st"), "first_bullet_hit_pct": g(lb, "fb"),
                    "ttd_ms_median": g(lb, "ttd"), "pre_aim_deg_median": g(lb, "pa"),
                    "first_bullet_height": g(first, "h"), "head_level_pct": g(first, "hl")}
    if len(bu):
        bu = bu.assign(first_hit_n=pd.to_numeric(bu["first_hit_n"], errors="coerce").fillna(0),
                       first_moving=bu["first_moving"].astype("boolean").fillna(False).astype(float))
        out["first_bullet_hit_pct"] = round(100 * float((bu["first_hit_n"] == 1).mean()), 1)
        # per match trend of aim numbers
        t = bu.groupby("match_id").agg(first_moving=("first_moving", "mean"),
                                        first_hit=("first_hit_n", lambda s: (s == 1).mean())).reset_index()
        out["trend"] = [{"match_id": r.match_id, "first_moving_pct": round(100 * r.first_moving, 1),
                         "first_bullet_hit_pct": round(100 * r.first_hit, 1)} for r in t.itertuples()]
    return out


def takeaways(ov: dict, rounds_side: dict, n_deaths: int) -> list[dict]:
    """The few things that matter most, in plain words (en + zh)."""
    out = []
    if n_deaths < 5:
        return out
    # worst timing window
    tm = pd.DataFrame(ov["timing"])
    if not tm.empty:
        worst = tm.sort_values("per100", ascending=False).iloc[0]
        if worst["deaths"] >= 3:
            out.append({"severity": "high" if worst["per100"] >= 25 else "medium", "type": "timing",
                        "message": f"Your most dangerous window is {worst['phase']} on {worst['side']} side: "
                                   f"{worst['deaths']} deaths ({worst['per100']:.0f} per 100 {worst['side']} rounds).",
                        "message_zh": f"你最危險的時段是 {worst['side']} 方的 {worst['phase']}：陣亡 {worst['deaths']} 次"
                                      f"（每 100 個 {worst['side']} 回合 {worst['per100']:.0f} 次）。"})
    # worst place
    bad = [p for p in ov["places"] if p["deaths"] >= 3 and p["kd"] < 1]
    if bad:
        p = bad[0]
        out.append({"severity": "high" if p["kd"] < 0.5 else "medium", "type": "position",
                    "message": f"{p['map']} {p['side']} side, {callout(p['map'], p['place'], 'en')}: you died there {p['deaths']} times and got "
                               f"{int(p['kills'])} kills (K/D {p['kd']}), usually around {p['top_phase']}. Change how you play that spot.",
                    "message_zh": f"{p['map']} {p['side']} 方 {callout(p['map'], p['place'], 'zh')}：在這裡陣亡 {p['deaths']} 次、擊殺 {int(p['kills'])} 次"
                                  f"（K/D {p['kd']}），多在 {p['top_phase']}。這個位置要換打法。"})
    # mistakes
    for m in ov["mistakes"]:
        if m["tag"] in ("untraded", "early"):
            continue
        thr = {"died_with_advantage": 0.25, "caught_facing_away": 0.12, "running": 0.12, "airborne": 0.05,
               "reloading": 0.05, "knife_out": 0.04, "nade_out": 0.05, "flashed": 0.08, "teamflashed": 0.04,
               "crouching": 0.25, "bomb_out": 0.03, "noisy": 0.3}.get(m["tag"], 0.2)
        if m["share"] >= thr and m["count"] >= 2:
            out.append({"severity": "medium", "type": "mistake",
                        "message": f"{m['label']}: {m['count']} deaths ({m['share']:.0%} of all your deaths).",
                        "message_zh": f"{m['label_zh']}：{m['count']} 次（佔所有陣亡 {m['share']:.0%}）。"})
    # shooting
    for s in ov["shooting"]:
        if s["wclass"] in ("rifle", "pistol") and s["first_shots"] >= 30 and s["moving_pct"] and s["moving_pct"] >= 25:
            out.append({"severity": "high" if s["moving_pct"] >= 40 else "medium", "type": "aim",
                        "message": f"{s['moving_pct']:.0f}% of your first {s['wclass']} bullets were fired while still moving "
                                   f"(first-bullet hit rate {s['first_hit_pct']:.0f}%). Counter-strafe before you click.",
                        "message_zh": f"你的{ {'rifle': '步槍', 'pistol': '手槍', 'smg': '衝鋒槍'}[s['wclass']] }第一發子彈有 {s['moving_pct']:.0f}% "
                                      f"是在移動中開的（第一發命中率 {s['first_hit_pct']:.0f}%）。開槍前先急停。"})
        if s["first_shots"] >= 30 and s["airborne_pct"] and s["airborne_pct"] >= 4:
            out.append({"severity": "medium", "type": "aim",
                        "message": f"{s['airborne_pct']:.0f}% of your first {s['wclass']} bullets were jump shots.",
                        "message_zh": f"{ {'rifle': '步槍', 'pistol': '手槍', 'smg': '衝鋒槍', 'sniper': '狙擊槍', 'shotgun': '霰彈槍'}.get(s['wclass'], s['wclass']) }第一發有 {s['airborne_pct']:.0f}% 是跳槍。"})
    a_all = ov.get("aim") or {}
    # judge aim/movement on rifles (or SMGs/pistols for players who rarely rifle), never mixing in AWP shots
    cls = a_all.get("classes", {})
    a = next((cls[c] for c in ("rifle", "smg", "pistol") if cls.get(c, {}).get("engagements", 0) >= 30), {})
    if a_all.get("weapon_role") == "awper" and cls.get("sniper", {}).get("engagements", 0) >= 15:
        sn = cls["sniper"]
        if sn.get("first_moving_pct") is not None and sn["first_moving_pct"] >= 20:
            out.append({"severity": "medium", "type": "aim",
                        "message": f"AWP: {sn['first_moving_pct']:.0f}% of your first shots were fired while still moving (scoped).",
                        "message_zh": f"狙擊：{sn['first_moving_pct']:.0f}% 的第一槍是開鏡後還在移動時開的。"})
    if a.get("engagements", 0) >= 30:
        if a.get("first_bullet_height") is not None and a["first_bullet_height"] < 50:
            out.append({"severity": "high" if a["first_bullet_height"] < 42 else "medium", "type": "aim",
                        "message": f"Crosshair placement is low: your first bullet is usually at {a['first_bullet_height']:.0f} units "
                                   f"(head is about 64). Only {a.get('head_level_pct', 0):.0f}% of first bullets were at head height.",
                        "message_zh": f"準心太低：你的第一發通常在 {a['first_bullet_height']:.0f} 單位高度（頭約在 64）。"
                                      f"只有 {a.get('head_level_pct', 0):.0f}% 的第一發在頭的高度。"})
        if a.get("crouch_spray_pct") is not None and a["crouch_spray_pct"] >= 30:
            out.append({"severity": "medium", "type": "movement",
                        "message": f"You crouch during {a['crouch_spray_pct']:.0f}% of your sprays. Crouch-spraying makes you a still, "
                                   f"easy head target; strafe-stop instead or crouch only for long sprays.",
                        "message_zh": f"你有 {a['crouch_spray_pct']:.0f}% 的掃射會中途蹲下。蹲著掃變成定點靶；改用急停或只在長掃時蹲。"})
        if a.get("stop_ms_median") is not None and a["stop_ms_median"] > 300:
            out.append({"severity": "medium", "type": "movement",
                        "message": f"After stopping you wait {a['stop_ms_median']:.0f} ms (median) before the first shot. "
                                   f"Good counter-strafes shoot within 100-200 ms.",
                        "message_zh": f"停下後你平均要等 {a['stop_ms_median']:.0f} 毫秒才開第一槍；好的急停是 100-200 毫秒內開槍。"})
        bw = {r["wclass"]: r for r in a.get("by_weapon", [])}
        rf = bw.get("rifle")
        if rf and rf["engagements"] >= 20 and rf.get("shots_to_first_hit") and rf["shots_to_first_hit"] >= 2.5:
            out.append({"severity": "medium", "type": "aim",
                        "message": f"With rifles you need {rf['shots_to_first_hit']:.1f} bullets on average to land the first hit, "
                                   f"and {rf['shots_to_kill'] or 0:.1f} to kill.",
                        "message_zh": f"步槍平均要 {rf['shots_to_first_hit']:.1f} 發才打中第一槍，{rf['shots_to_kill'] or 0:.1f} 發才擊殺。"})
    sit = {s["key"]: s for s in ov["situations"]}
    if sit.get("adv") and sit["adv"]["share"] >= 0.3:
        out.append({"severity": "medium", "type": "decision",
                    "message": f"{sit['adv']['share']:.0%} of your deaths happened while your team had more players alive. "
                               f"Play for the advantage: hold, trade and use utility instead of taking extra duels.",
                    "message_zh": f"你有 {sit['adv']['share']:.0%} 的陣亡發生在我方人數佔優時。有優勢時要穩：架槍、補槍、用道具，"
                                  f"不要多拉一槍。"})
    return out

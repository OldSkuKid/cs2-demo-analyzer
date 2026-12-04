"""Habit profile of any player across stored matches: map strengths/weaknesses, engagement habits, playbook
(where they are at each moment of the round, which utility they throw where and when, what role they play),
how predictable they are, progress over time, and a per-match coaching card.

Everything works for any steamid, so it doubles as an anti-strat / scouting report on opponents.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .callouts import name as callout
from .history import DB, player_history

ROLE_LABELS = {
    "entry": ("Entry (takes the first duel)", "突破手（打第一槍）"), "lurk": ("Lurk (alone, away from the team)", "自由人 / 繞後（獨自行動）"),
    "support": ("Support (follows, trades, utility)", "輔助（跟隊、補槍、道具）"),
    "aggressive": ("Aggressive (takes early fights on CT)", "前壓（CT 主動找早期對槍）"),
    "anchor": ("Anchor (holds the same area)", "守點（固定守一區）"), "rotate": ("Rotator (leaves the area before the plant)", "轉點（下包前離開去支援）"),
    "retake": ("Retaker (moves in after the plant)", "回防（下包後回來拆包）"),
}
BUY_LABELS = {"pistol": ("Pistol", "手槍局"), "eco": ("Eco", "經濟局"), "force": ("Force", "強起"), "full": ("Full buy", "長槍局")}
SLICES = [(0, 10, "0-10s"), (10, 20, "10-20s"), (20, 30, "20-30s"), (30, 45, "30-45s"), (45, 60, "45-60s"), (60, 200, "60s+")]
TYPICAL_T = [5, 10, 15, 20, 25, 30, 40, 50, 60, 75]
UT_ZH = {"smoke": "煙", "flash": "閃", "he": "手雷", "molotov": "火"}


def _ids(mids):
    return ",".join("'" + str(m).replace("'", "") + "'" for m in mids) or "''"


def _matches(db: DB, sid: str, maps=None, last_n=None):
    h = player_history(db, sid)
    if h.empty:
        return h, []
    if maps:
        h = h[h["map"].isin(maps)]
    if last_n:
        h = h.tail(int(last_n))
    return h, list(h["match_id"])


def _pct(a, b):
    return round(100 * a / b, 1) if b else None


def _with_weapon(db, sid, ids, pr):
    """Attach the weapon class used most in that round's fights (rifle / sniper / pistol / smg)."""
    w = db.q(f"""SELECT match_id, "round", mode(wclass) AS wclass FROM bursts WHERE steamid = ? AND match_id IN ({ids})
                 GROUP BY ALL""", [sid])
    return pr.merge(w, on=["match_id", "round"], how="left")


# ------------------------------------------------------------------ map strengths & weaknesses
def map_report(db: DB, sid: str, maps=None, last_n=None) -> dict:
    h, mids = _matches(db, sid, maps, last_n)
    if not mids:
        return {"maps": []}
    ids = _ids(mids)
    pr = _with_weapon(db, sid, ids, db.q(f"SELECT * FROM player_rounds WHERE steamid = ? AND match_id IN ({ids})", [sid]))
    kills = db.q(f"SELECT map, side, place, COUNT(*) k FROM kills WHERE steamid = ? AND match_id IN ({ids}) GROUP BY ALL", [sid])
    deaths = db.q(f"SELECT map, side, place, COUNT(*) d FROM deaths WHERE steamid = ? AND match_id IN ({ids}) GROUP BY ALL", [sid])
    places = kills.merge(deaths, on=["map", "side", "place"], how="outer").fillna({"k": 0, "d": 0})
    places = places[places["place"].notna()]
    out = []
    for m, g in pr.groupby("map"):
        mh = h[h["map"] == m]
        entry = {"map": m, "matches": int(len(mh)), "wins": int((mh["match_result"] == "win").sum()),
                 "rating": round(float(mh["rating"].mean()), 2) if mh["rating"].notna().any() else None, "sides": []}
        for side, s in g.groupby("side"):
            n = len(s)
            op = s["opening"].value_counts()
            roles = s["role"].value_counts()
            row = {
                "side": side, "rounds": n, "win_pct": _pct(int(s["won"].sum()), n), "kills": int(s["kills"].sum()),
                "deaths": int(s["died"].sum()), "kd": round(s["kills"].sum() / max(1, s["died"].sum()), 2),
                "kpr": round(s["kills"].sum() / n, 2), "survival_pct": _pct(int((~s["died"].astype(bool)).sum()), n),
                "opening_k": int(op.get("k", 0)), "opening_d": int(op.get("d", 0)),
                "opening_rate": _pct(int(op.get("k", 0) + op.get("d", 0)), n),
                "awp_round_pct": _pct(int((s["wclass"] == "sniper").sum()), int(s["wclass"].notna().sum())),
                "weapons": [{"wclass": wc, "rounds": int(len(x)), "win_pct": _pct(int(x["won"].sum()), len(x)),
                             "kpr": round(x["kills"].sum() / len(x), 2)} for wc, x in s.groupby("wclass")],
                "roles": [{"role": r, "label": ROLE_LABELS[r][0], "label_zh": ROLE_LABELS[r][1], "rounds": int(c),
                           "share": round(c / n, 3), "win_pct": _pct(int(s[s["role"] == r]["won"].sum()), int(c)),
                           "kpr": round(s[s["role"] == r]["kills"].sum() / c, 2)} for r, c in roles.items() if r in ROLE_LABELS],
                "buys": [{"buy": b, "label": BUY_LABELS[b][0], "label_zh": BUY_LABELS[b][1], "rounds": int(len(x)),
                          "win_pct": _pct(int(x["won"].sum()), len(x)), "kpr": round(x["kills"].sum() / len(x), 2),
                          "survival_pct": _pct(int((~x["died"].astype(bool)).sum()), len(x))}
                         for b, x in s.groupby("buy") if b in BUY_LABELS],
            }
            sp = places[(places["map"] == m) & (places["side"] == side)].copy()
            if len(sp):
                sp["fights"] = sp["k"] + sp["d"]
                sp["kd"] = (sp["k"] / sp["d"].replace(0, np.nan)).round(2)
                sp = sp[sp["fights"] >= 3]
                strong = sp[(sp["k"] >= 2) & (sp["k"] >= 1.5 * sp["d"])].sort_values("k", ascending=False).head(4)
                weak = sp[(sp["d"] >= 2) & (sp["d"] >= 1.5 * sp["k"])].sort_values("d", ascending=False).head(4)
                row["strong_places"] = strong[["place", "k", "d", "kd"]].to_dict("records")
                row["weak_places"] = weak[["place", "k", "d", "kd"]].to_dict("records")
            if side == "T":
                pp = s[s["planted"].astype(bool) & s["pp_place"].notna()]
                row["post_plant"] = [{"place": pl, "rounds": int(len(x)), "win_pct": _pct(int(x["won"].sum()), len(x)),
                                      "avg_dist": round(float(x["pp_dist"].mean()), 0) if x["pp_dist"].notna().any() else None}
                                     for pl, x in pp.groupby("pp_place")]
                row["post_plant"].sort(key=lambda r: -r["rounds"])
            else:
                for key, role in (("rotation", "rotate"), ("retake", "retake")):
                    rot = s[s["role"] == role]
                    row[key] = {"rounds": int(len(rot)), "share": round(len(rot) / n, 3),
                                "start_t": round(float(rot["rot_t"].median()), 1) if rot["rot_t"].notna().any() else None,
                                "duration": round(float(rot["rot_dur"].median()), 1) if rot["rot_dur"].notna().any() else None,
                                "win_pct": _pct(int(rot["won"].sum()), len(rot))}
            entry["sides"].append(row)
        entry["verdict"] = _map_verdict(entry)
        out.append(entry)
    out.sort(key=lambda e: -e["matches"])
    return {"maps": out}


def _map_verdict(e) -> list[dict]:
    """Short strengths / weaknesses bullets for one map."""
    v = []
    C = lambda pl, lang: callout(e["map"], pl, lang)  # noqa: E731
    for s in e["sides"]:
        sd = s["side"]
        if s["rounds"] < 8:
            continue
        if s["kd"] >= 1.2:
            v.append({"good": True, "en": f"{sd} side K/D {s['kd']}", "zh": f"{sd} 方 K/D {s['kd']}"})
        elif s["kd"] <= 0.8:
            v.append({"good": False, "en": f"{sd} side K/D only {s['kd']}", "zh": f"{sd} 方 K/D 只有 {s['kd']}"})
        ok, od = s["opening_k"], s["opening_d"]
        if ok + od >= 4:
            if ok >= 1.5 * max(od, 1):
                v.append({"good": True, "en": f"wins {sd} opening duels ({ok}-{od})", "zh": f"{sd} 方首殺對決佔優（{ok}-{od}）"})
            elif od >= 1.5 * max(ok, 1):
                v.append({"good": False, "en": f"loses {sd} opening duels ({ok}-{od})", "zh": f"{sd} 方首殺對決常輸（{ok}-{od}）"})
        for r in s["roles"]:
            if r["rounds"] >= 4 and r["win_pct"] is not None:
                if r["win_pct"] >= 65:
                    v.append({"good": True, "en": f"{sd} as {r['role']}: {r['win_pct']:.0f}% rounds won", "zh": f"{sd} 方當{r['label_zh'].split('（')[0]}：回合勝率 {r['win_pct']:.0f}%"})
                elif r["win_pct"] <= 30:
                    v.append({"good": False, "en": f"{sd} as {r['role']}: only {r['win_pct']:.0f}% rounds won", "zh": f"{sd} 方當{r['label_zh'].split('（')[0]}：回合勝率只有 {r['win_pct']:.0f}%"})
        for p in s.get("strong_places", [])[:2]:
            v.append({"good": True, "en": f"strong at {C(p['place'], 'en')} ({sd}, {int(p['k'])}-{int(p['d'])})", "zh": f"{C(p['place'], 'zh')} 很強（{sd}，{int(p['k'])}-{int(p['d'])}）"})
        for p in s.get("weak_places", [])[:2]:
            v.append({"good": False, "en": f"weak at {C(p['place'], 'en')} ({sd}, {int(p['k'])}-{int(p['d'])})", "zh": f"{C(p['place'], 'zh')} 很弱（{sd}，{int(p['k'])}-{int(p['d'])}）"})
    return v


# ------------------------------------------------------------------ engagement habits
DIST_BANDS = [(0, 500, "close"), (500, 1200, "mid"), (1200, 99999, "long")]
DIST_ZH = {"close": "近距離 (<500)", "mid": "中距離 (500-1200)", "long": "遠距離 (>1200)"}


def engagements(db: DB, sid: str, maps=None, last_n=None) -> dict:
    h, mids = _matches(db, sid, maps, last_n)
    if not mids:
        return {}
    ids = _ids(mids)
    bu = db.q(f"SELECT * FROM bursts WHERE steamid = ? AND match_id IN ({ids})", [sid])
    de = db.q(f"SELECT * FROM deaths WHERE steamid = ? AND match_id IN ({ids})", [sid])
    ki = db.q(f"SELECT * FROM kills WHERE steamid = ? AND match_id IN ({ids})", [sid])
    pr = db.q(f"SELECT * FROM player_rounds WHERE steamid = ? AND match_id IN ({ids})", [sid])
    out = {}
    if len(bu):
        bu["killed"] = bu["killed"].astype("boolean").fillna(False).astype(bool)
        bu["died"] = bu["died"].astype("boolean").fillna(False).astype(bool)
        bands = []
        for lo, hi, lab in DIST_BANDS:
            b = bu[(bu["dist"] >= lo) & (bu["dist"] < hi)]
            dec = int(b["killed"].sum() + b["died"].sum())
            bands.append({"band": lab, "label_zh": DIST_ZH[lab], "fights": int(len(b)), "share": round(len(b) / len(bu), 3),
                          "won": int(b["killed"].sum()), "lost": int(b["died"].sum()), "win_pct": _pct(int(b["killed"].sum()), dec),
                          "first_hit_pct": _pct(int((pd.to_numeric(b["first_hit_n"], errors="coerce") == 1).sum()), len(b))})
        out["distance"] = bands
        w = []
        for wc, b in bu.groupby("wclass"):
            dec = int(b["killed"].sum() + b["died"].sum())
            w.append({"wclass": wc, "fights": int(len(b)), "win_pct": _pct(int(b["killed"].sum()), dec),
                      "avg_dist": round(float(b["dist"].median()), 0) if b["dist"].notna().any() else None})
        out["by_weapon"] = sorted(w, key=lambda r: -r["fights"])
        dec = int(bu["killed"].sum() + bu["died"].sum())
        out["fight_win_pct"] = _pct(int(bu["killed"].sum()), dec)
        out["avg_fight_dist"] = round(float(bu["dist"].median()), 0) if bu["dist"].notna().any() else None
        # when in the round fights happen
        bu["phase"] = pd.cut(bu["t"], [-1, 15, 30, 45, 60, 90, 999], labels=["0-15s", "15-30s", "30-45s", "45-60s", "60-90s", "90s+"])
        out["fight_timing"] = [{"phase": str(ph), "fights": int(len(b)), "win_pct": _pct(int(b["killed"].sum()), int(b["killed"].sum() + b["died"].sum()))}
                               for ph, b in bu.groupby("phase", observed=False)]
    if len(de):
        kw = de["killer_weapon"].fillna("?").value_counts()
        out["killed_by"] = [{"weapon": w, "deaths": int(c), "share": round(c / len(de), 3)} for w, c in kw.head(6).items()]
        out["awp_death_pct"] = _pct(int((de["killer_weapon"] == "awp").sum()), len(de))
        out["avg_death_dist"] = round(float(de["distance"].median()), 0) if de["distance"].notna().any() else None
    if len(pr):
        n = len(pr)
        op = pr["opening"].value_counts()
        out["opening"] = {"rounds": n, "involved_pct": _pct(int(op.sum()), n), "won": int(op.get("k", 0)), "lost": int(op.get("d", 0)),
                          "win_pct": _pct(int(op.get("k", 0)), int(op.sum())),
                          "round_win_after_k": _pct(int(pr[pr["opening"] == "k"]["won"].sum()), int(op.get("k", 0))),
                          "round_win_after_d": _pct(int(pr[pr["opening"] == "d"]["won"].sum()), int(op.get("d", 0)))}
        out["first_contact_pct"] = _pct(int(pr["first_contact"].astype(bool).sum()), n)
    if len(ki):
        out["hs_kill_pct"] = _pct(int(ki["headshot"].astype(bool).sum()), len(ki))
    return out


# ------------------------------------------------------------------ playbook
def _clusters(pts: pd.DataFrame, radius=220.0):
    """Greedy clustering of landing spots (no scipy needed)."""
    left = pts.reset_index(drop=True)
    out = []
    used = np.zeros(len(left), bool)
    xy = left[["x", "y"]].to_numpy(dtype=float)
    order = np.argsort(-np.array([((np.hypot(*(xy - xy[i]).T)) < radius).sum() for i in range(len(xy))])) if len(xy) else []
    for i in order:
        if used[i]:
            continue
        d = np.hypot(*(xy - xy[i]).T)
        m = (d < radius) & ~used
        used |= m
        out.append(left[m])
    return out


def playbook(db: DB, sid: str, map_name: str, side: str, last_n=None) -> dict:
    h, mids = _matches(db, sid, [map_name], last_n)
    if not mids:
        return {"rounds": 0}
    ids = _ids(mids)
    pos = db.q(f"SELECT * FROM positions WHERE steamid = ? AND side = ? AND match_id IN ({ids})", [sid, side])
    pr = _with_weapon(db, sid, ids, db.q(f"SELECT * FROM player_rounds WHERE steamid = ? AND side = ? AND match_id IN ({ids})", [sid, side]))
    ut = db.q(f"SELECT * FROM utility WHERE steamid = ? AND side = ? AND match_id IN ({ids})", [sid, side])
    de = db.q(f"SELECT x, y, t, place FROM deaths WHERE steamid = ? AND side = ? AND match_id IN ({ids})", [sid, side])
    ki = db.q(f"SELECT x, y, t, place FROM kills WHERE steamid = ? AND side = ? AND match_id IN ({ids})", [sid, side])
    n_rounds = len(pr)
    out = {"map": map_name, "side": side, "rounds": n_rounds, "matches": len(mids)}
    if not n_rounds:
        return out
    pos["rk"] = pos["match_id"] + ":" + pos["round"].astype(str)
    # time slices: where the player is (one vote per round: the place they spend most of that slice in)
    slices = []
    for lo, hi, lab in SLICES:
        s = pos[(pos["t"] >= lo) & (pos["t"] < hi)]
        if s.empty:
            slices.append({"slice": lab, "rounds": 0, "places": [], "points": []})
            continue
        per_round = s.groupby("rk")["place"].agg(lambda x: x.mode().iloc[0] if x.notna().any() else None).dropna()
        vc = per_round.value_counts()
        tot = int(len(per_round))
        pts = s.iloc[:: max(1, len(s) // 700)][["x", "y"]].to_dict("records")
        slices.append({"slice": lab, "rounds": tot, "places": [{"place": p, "rounds": int(c), "share": round(c / tot, 3)} for p, c in vc.head(5).items()],
                       "points": pts})
    out["slices"] = slices
    # typical round: most common place at each moment
    typ = []
    for T in TYPICAL_T:
        s = pos[pos["t"] == T]
        alive = int(s["rk"].nunique())
        if alive < 2:
            continue
        vc = s["place"].value_counts()
        if vc.empty:
            continue
        typ.append({"t": T, "place": vc.index[0], "share": round(vc.iloc[0] / alive, 3), "alive_pct": round(alive / n_rounds, 3),
                    "second": vc.index[1] if len(vc) > 1 else None})
    out["typical"] = typ
    # predictability: how often they are in their most common spot, 5-30 s (100 = always the same)
    early = [x["share"] for x in typ if 5 <= x["t"] <= 30]
    out["predictability"] = round(100 * float(np.mean(early)), 0) if early else None
    # roles
    rc = pr["role"].value_counts()
    out["roles"] = [{"role": r, "label": ROLE_LABELS[r][0], "label_zh": ROLE_LABELS[r][1], "rounds": int(c), "share": round(c / n_rounds, 3),
                     "win_pct": _pct(int(pr[pr["role"] == r]["won"].sum()), int(c))} for r, c in rc.items() if r in ROLE_LABELS]
    # utility habits
    util = []
    for typ_, g in ut.groupby("type"):
        for c in _clusters(g):
            if len(c) < 1:
                continue
            cx, cy = float(c["x"].mean()), float(c["y"].mean())
            spread = float(np.hypot(c["x"] - cx, c["y"] - cy).mean())
            util.append({"type": typ_, "count": int(len(c)), "per_round": round(len(c) / n_rounds, 3),
                         "place": c["place"].mode().iloc[0] if c["place"].notna().any() else None,
                         "throw_place": c["throw_place"].mode().iloc[0] if c["throw_place"].notna().any() else None,
                         "avg_t": round(float(c["t"].mean()), 1), "min_t": round(float(c["t"].min()), 1), "max_t": round(float(c["t"].max()), 1),
                         "x": round(cx), "y": round(cy), "spread": round(spread), "consistent": bool(len(c) >= 2 and spread < 80),
                         "points": c[["x", "y"]].to_dict("records")})
    util.sort(key=lambda r: -r["count"])
    out["utility"] = util
    out["utility_per_round"] = round(len(ut) / n_rounds, 2)
    out["first_util_t"] = round(float(ut.groupby(ut["match_id"] + ":" + ut["round"].astype(str))["t"].min().median()), 1) if len(ut) else None
    out["deaths"] = de.dropna(subset=["x", "y"]).to_dict("records")
    out["kills"] = ki.dropna(subset=["x", "y"]).to_dict("records")
    out["avg_death_t"] = round(float(de["t"].mean()), 1) if len(de) else None
    fought = pr["wclass"].notna()
    out["awp_round_pct"] = _pct(int((pr["wclass"] == "sniper").sum()), int(fought.sum()))
    out["tells"] = _tells(out)
    return out


def _tells(pb: dict) -> list[dict]:
    """Readable scouting notes ("anti-strat") from a playbook."""
    t = []
    C = lambda pl, lang: callout(pb.get("map"), pl, lang) or "?"  # noqa: E731
    for s in pb["slices"]:
        if s["rounds"] >= 4 and s["places"] and s["places"][0]["share"] >= 0.4:
            p = s["places"][0]
            t.append({"en": f"At {s['slice']} they are at {C(p['place'], 'en')} in {p['share']:.0%} of rounds.",
                      "zh": f"{s['slice']} 有 {p['share']:.0%} 的回合在 {C(p['place'], 'zh')}。"})
    for u in pb["utility"][:4]:
        if u["count"] >= 2:
            t.append({"en": f"{u['type'].capitalize()} to {C(u['place'], 'en')} (from {C(u['throw_place'], 'en')}) at about {u['avg_t']:.0f}s, "
                            f"{u['count']} times" + (" with the same lineup" if u["consistent"] else ""),
                      "zh": f"約 {u['avg_t']:.0f} 秒從 {C(u['throw_place'], 'zh')} 丟{UT_ZH.get(u['type'], u['type'])}到 {C(u['place'], 'zh')}，共 {u['count']} 次"
                            + ("（固定道具點）" if u["consistent"] else "")})
    if pb.get("awp_round_pct") and pb["awp_round_pct"] >= 35:
        t.append({"en": f"AWPs in {pb['awp_round_pct']:.0f}% of rounds.", "zh": f"{pb['awp_round_pct']:.0f}% 的回合拿狙。"})
    if pb["roles"]:
        r = pb["roles"][0]
        if r["share"] >= 0.45:
            t.append({"en": f"Usually plays {r['label'].split(' (')[0].lower()} ({r['share']:.0%} of rounds).",
                      "zh": f"通常打{r['label_zh'].split('（')[0]}（{r['share']:.0%} 回合）。"})
    if pb.get("predictability") is not None:
        p = pb["predictability"]
        t.append({"en": f"Predictability {p:.0f}/100 in the first 30 s" + (" — easy to read." if p >= 55 else "."),
                  "zh": f"前 30 秒可預測度 {p:.0f}/100" + ("，很好預判。" if p >= 55 else "。")})
    return t


# ------------------------------------------------------------------ progress
PROGRESS_METRICS = [("rating", "Rating", "Rating", True), ("adr", "ADR", "ADR", True), ("kast", "KAST", "KAST", True),
                    ("hs_pct", "HS %", "爆頭 %", True), ("first_death_pct", "Team's first death %", "全隊第一個死 %", False),
                    ("untraded_rate", "Untraded deaths", "沒被補槍比例", False), ("opening_win_pct", "Opening duel win %", "首殺對決勝率", True),
                    ("utility_timing_score", "Utility timing", "道具時機", True)]


def progress(db: DB, sid: str, maps=None) -> dict:
    h, mids = _matches(db, sid, maps)
    if len(h) < 2:
        return {"matches": len(h)}
    half = len(h) // 2
    old, new = h.iloc[:half], h.iloc[half:]
    rows = []
    for k, en, zh, higher in PROGRESS_METRICS:
        if k not in h or not h[k].notna().any():
            continue
        a, b = old[k].mean(), new[k].mean()
        if pd.isna(a) or pd.isna(b):
            continue
        rows.append({"key": k, "label": en, "label_zh": zh, "before": round(float(a), 2), "now": round(float(b), 2),
                     "better": bool((b >= a) if higher else (b <= a)), "higher_is_better": higher})
    ids = _ids(mids)
    am = db.q(f"""SELECT b.match_id, AVG(b.first_moving::INT)*100 moving, AVG(CASE WHEN b.first_hit_n=1 THEN 1 ELSE 0 END)*100 fb,
                         AVG(CASE WHEN b.shots>=3 THEN b.crouch_spray::INT END)*100 crouch
                  FROM bursts b WHERE b.steamid = ? AND b.match_id IN ({ids}) GROUP BY b.match_id""", [sid])
    hl = db.q(f"""SELECT match_id, MEDIAN(v_off) height FROM bullets WHERE steamid = ? AND idx = 1 AND dist BETWEEN 150 AND 3500
                  AND match_id IN ({ids}) GROUP BY match_id""", [sid])
    am = h[["match_id", "played_at"]].merge(am, on="match_id", how="left").merge(hl, on="match_id", how="left")
    for k, en, zh, higher in (("height", "First bullet height", "第一發高度", True), ("moving", "First shot while moving %", "第一發移動中 %", False),
                              ("fb", "First-bullet hit %", "第一發命中率", True), ("crouch", "Crouch during spray %", "掃射中蹲下 %", False)):
        a, b = am[k].iloc[:half].mean(), am[k].iloc[half:].mean()
        if pd.notna(a) and pd.notna(b):
            rows.append({"key": k, "label": en, "label_zh": zh, "before": round(float(a), 1), "now": round(float(b), 1),
                         "better": bool((b >= a) if higher else (b <= a)), "higher_is_better": higher})
    series = am.assign(played_at=am["played_at"].astype(str)).merge(h[["match_id", "rating", "adr"]], on="match_id")
    return {"matches": len(h), "split": half, "metrics": rows,
            "series": series.round(2).replace({np.nan: None}).to_dict("records")}


# ------------------------------------------------------------------ coaching card
def coach(rep: dict) -> list[dict]:
    """Up to 3 things to work on + 1 thing that went well, for one match."""
    items = []
    sev_w = {"high": 3, "medium": 2, "low": 1}
    for i in rep.get("insights", []):
        if i.get("severity") in sev_w:
            items.append((sev_w[i["severity"]] + 0.1, {"type": i["type"], "en": i["message"], "zh": i.get("message_zh") or i["message"]}))
    a_all = rep.get("aim") or {}
    cls = a_all.get("classes", {})
    a = next((cls[c] for c in ("rifle", "smg", "pistol") if cls.get(c, {}).get("engagements", 0) >= 10), {})
    L = a.get("lobby") or {}
    if a.get("engagements", 0) >= 10:
        h = a.get("first_bullet_height")
        if h is not None and h < 52:
            items.append((2.6, {"type": "aim", "en": f"Raise your crosshair: first bullets averaged height {h:.0f} (head ≈ 64).",
                                "zh": f"準心抬高：第一發平均高度 {h:.0f}（頭約 64）。"}))
        mv = a.get("first_moving_pct")
        if mv is not None and mv >= 35 and (L.get("first_moving_pct") is None or mv > L["first_moving_pct"] - 2):
            items.append((2.4, {"type": "movement", "en": f"{mv:.0f}% of your first shots were fired while moving. Stop before you shoot.",
                                "zh": f"{mv:.0f}% 的第一發是移動中開的，先急停再開槍。"}))
        cr = a.get("crouch_spray_pct")
        if cr is not None and cr >= 35:
            items.append((2.0, {"type": "movement", "en": f"You crouched in {cr:.0f}% of sprays.", "zh": f"{cr:.0f}% 的掃射中途蹲下。"}))
    items.sort(key=lambda x: -x[0])
    seen, picked = set(), []
    for _, it in items:
        if it["type"] in seen and len(items) > 3:
            continue
        seen.add(it["type"])
        picked.append(it)
        if len(picked) == 3:
            break
    good = [i for i in rep.get("insights", []) if i.get("severity") == "positive"]
    s = rep.get("summary") or {}
    if good:
        well = {"en": good[0]["message"], "zh": good[0].get("message_zh") or good[0]["message"]}
    elif s.get("rating") and s.get("lobby_avg", {}).get("rating") and s["rating"] >= s["lobby_avg"]["rating"]:
        well = {"en": f"Rating {s['rating']} — above the lobby average.", "zh": f"Rating {s['rating']}，高於全場平均。"}
    else:
        best = max(((k, s.get(k), (s.get("lobby_avg") or {}).get(k)) for k in ("adr", "kast", "hs_pct", "utility_timing_score")),
                   key=lambda x: (x[1] or 0) - (x[2] or 0) if x[2] else -999)
        well = {"en": f"Best area: {best[0].upper()} {best[1]} (lobby {best[2]}).", "zh": f"最好的一項：{best[0].upper()} {best[1]}（全場 {best[2]}）。"}
    return {"work_on": picked, "went_well": well}

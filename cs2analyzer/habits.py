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
# A "fight" is one burst of shots at an enemy. It is won when you kill, lost when you die, otherwise undecided.
# Everything is compared with the other players in the same matches ("lobby"), so the numbers mean something.
UNIT_M = 0.0254                       # 1 game unit = 1 inch
DIST_BANDS = [(0, 500, "close"), (500, 1200, "mid"), (1200, 99999, "long")]
DIST_LABELS = {"close": ("Close range (under 13 m)", "近距離（13 公尺內）"),
               "mid": ("Mid range (13-30 m)", "中距離（13–30 公尺）"),
               "long": ("Long range (over 30 m)", "遠距離（30 公尺以上）")}
PHASES = [(-1, 20, "early"), (20, 45, "mid"), (45, 75, "late"), (75, 999, "end")]
PHASE_LABELS = {"early": ("0-20 s", "開局 20 秒內"), "mid": ("20-45 s", "20–45 秒"),
                "late": ("45-75 s", "45–75 秒"), "end": ("75 s+", "75 秒後（回合後段）")}
WCLASS_LABELS = {"rifle": ("Rifles", "步槍"), "pistol": ("Pistols", "手槍"), "smg": ("SMGs", "衝鋒槍"),
                 "sniper": ("Snipers", "狙擊槍"), "shotgun": ("Shotguns", "霰彈槍"), "heavy": ("Machine guns", "機槍")}
MIN_DECIDED = 15                      # fights with a result before a group is compared
MIN_DELTA = 8                         # percentage points from the lobby before it is called out


def _fight_cols(bu: pd.DataFrame) -> pd.DataFrame:
    bu = bu.copy()
    bu["killed"] = bu["killed"].astype("boolean").fillna(False).astype(bool)
    bu["died"] = bu["died"].astype("boolean").fillna(False).astype(bool)
    bu["dist"] = pd.to_numeric(bu["dist"], errors="coerce")
    bu["t"] = pd.to_numeric(bu["t"], errors="coerce")
    bu["band"] = pd.cut(bu["dist"], [lo for lo, _, _ in DIST_BANDS] + [DIST_BANDS[-1][1]], right=False,
                        labels=[b for _, _, b in DIST_BANDS])
    bu["phase"] = pd.cut(bu["t"], [lo for lo, _, _ in PHASES] + [PHASES[-1][1]], labels=[p for _, _, p in PHASES])
    bu["first_hit"] = pd.to_numeric(bu["first_hit_n"], errors="coerce") == 1
    return bu


def _rate(b: pd.DataFrame) -> tuple[int, int, float | None]:
    won, lost = int(b["killed"].sum()), int(b["died"].sum())
    return won, lost, _pct(won, won + lost)


def _group(me: pd.DataFrame, lob: pd.DataFrame, col: str, keys, labels) -> list[dict]:
    rows = []
    for k in keys:
        m, l = me[me[col] == k], lob[lob[col] == k]
        if not len(m):
            continue
        won, lost, wp = _rate(m)
        lw, ll, lwp = _rate(l)
        rows.append({"key": k, "label": labels[k][0], "label_zh": labels[k][1], "fights": int(len(m)),
                     "share": round(len(m) / len(me), 3), "lobby_share": round(len(l) / len(lob), 3) if len(lob) else None,
                     "won": won, "lost": lost, "win_pct": wp, "lobby_win_pct": lwp,
                     "first_hit_pct": _pct(int(m["first_hit"].sum()), len(m)),
                     "lobby_first_hit_pct": _pct(int(l["first_hit"].sum()), len(l)),
                     "avg_dist_m": round(float(m["dist"].median()) * UNIT_M) if m["dist"].notna().any() else None})
    return rows


def _examples(lost: pd.DataFrame, n=4) -> list[dict]:
    """Lost fights to watch again: one per match first, newest rounds first."""
    ex = lost.sort_values(["match_id", "round"])
    ex = pd.concat([ex.drop_duplicates("match_id", keep="last"), ex]).drop_duplicates(["match_id", "round"]).head(n)
    return [{"match_id": r.match_id, "map": r.map, "round": int(r.round), "t": None if pd.isna(r.t) else round(float(r.t), 1)}
            for r in ex.itertuples()]


def _lower_label(kind: str, r: dict) -> str:
    """Group label for use inside an English sentence."""
    if kind == "timing" or r["key"] == "smg":
        return r["label"]
    return r["label"].split(" (")[0].lower()


def _fight_takeaways(me: pd.DataFrame, groups: dict) -> list[dict]:
    """Plain-language findings: the groups of fights that differ most from the lobby."""
    found = []
    kinds = {"distance": ("band", "{l} fights", "{l}對槍"), "weapon": ("wclass", "Fights with {l}", "用{l}對槍"),
             "timing": ("phase", "Fights at {l}", "{l}的對槍")}
    for kind, rows in groups.items():
        col, en_t, zh_t = kinds[kind]
        for r in rows:
            if r["win_pct"] is None or r["lobby_win_pct"] is None or r["won"] + r["lost"] < MIN_DECIDED:
                continue
            d = r["win_pct"] - r["lobby_win_pct"]
            if abs(d) < MIN_DELTA:
                continue
            good = d > 0
            label_en = _lower_label(kind, r)
            label_zh = r["label_zh"] if kind != "distance" else r["label_zh"].split("（")[0]
            subj_en, subj_zh = en_t.format(l=label_en), zh_t.format(l=label_zh)
            subj_en = subj_en[0].upper() + subj_en[1:]
            item = {"kind": kind, "key": r["key"], "good": good, "delta": round(d, 1), "fights": r["won"] + r["lost"],
                    "en": f"{subj_en}: you win {r['win_pct']:.0f}%, the lobby {r['lobby_win_pct']:.0f}% "
                          f"({r['won']} won, {r['lost']} lost). " + ("A strength." if good else "Worth working on."),
                    "zh": f"{subj_zh}：你贏 {r['win_pct']:.0f}%，全場平均 {r['lobby_win_pct']:.0f}%"
                          f"（贏 {r['won']}、輸 {r['lost']}）。" + ("這是你的強項。" if good else "這是要加強的地方。")}
            if not good:
                item["examples"] = _examples(me[(me[col] == r["key"]) & me["died"] & ~me["killed"]])
            found.append(item)
    found.sort(key=lambda x: -abs(x["delta"]) * math.sqrt(x["fights"]))
    bad = [f for f in found if not f["good"]][:3]
    good = [f for f in found if f["good"]][:2]
    if not bad:
        # nothing below the lobby: still point at the weakest area, so there is something to practise
        cand = [(r["win_pct"] - r["lobby_win_pct"], kind, r) for kind, rows in groups.items() for r in rows
                if r["win_pct"] is not None and r["lobby_win_pct"] is not None and r["won"] + r["lost"] >= MIN_DECIDED
                and not any(f["kind"] == kind and f["key"] == r["key"] for f in good)]
        if cand:
            d, kind, r = min(cand, key=lambda c: c[0])
            col, en_t, zh_t = kinds[kind]
            lab_en = _lower_label(kind, r)
            lab_zh = r["label_zh"] if kind != "distance" else r["label_zh"].split("（")[0]
            subj_en = en_t.format(l=lab_en)
            bad = [{"kind": kind, "key": r["key"], "good": False, "relative": True, "delta": round(d, 1),
                    "fights": r["won"] + r["lost"],
                    "en": f"{subj_en[0].upper() + subj_en[1:]}: you win {r['win_pct']:.0f}%, the lobby {r['lobby_win_pct']:.0f}% "
                          f"({r['won']} won, {r['lost']} lost). Not below the lobby, but your weakest kind of fight.",
                    "zh": f"{zh_t.format(l=lab_zh)}：你贏 {r['win_pct']:.0f}%，全場平均 {r['lobby_win_pct']:.0f}%"
                          f"（贏 {r['won']}、輸 {r['lost']}）。沒有低於全場，但這是你相對最弱的對槍。",
                    "examples": _examples(me[(me[col] == r["key"]) & me["died"] & ~me["killed"]])}]
    return bad + good


DEATH_KINDS = {
    "duel_miss": ("Lost a duel without a hit: you shot at your killer but missed every bullet",
                  "對槍全部沒打中：你對殺你的人開槍，一發都沒中"),
    "duel_hit": ("Lost a duel you had hit: you hit your killer but couldn't finish them",
                 "打中了但打不死：你有打中殺你的人，但沒把他打死"),
    "other": ("Killed by a second enemy while you were shooting at someone else",
              "打別人時被另一個人打死：你在對別的敵人開槍"),
    "no_shot": ("Died without firing: the killer was in front of you",
                "沒開槍就被打死：對方在你前方，你還沒開槍"),
    "blind_side": ("Died without firing, shot from the side or behind",
                   "沒開槍就被打死：從側面或背後被打"),
}


def _death_kinds(db: DB, sid: str, ids: str) -> list[dict]:
    """How each death happened: a duel you lost, killed while fighting someone else, or no shot fired (front / side or back).

    Uses your bursts of fire in the 4 s before the death and the facing_away tag from the death context."""
    d = db.q(f"""
        WITH d AS (SELECT match_id, map, "round", t, steamid, killer_steamid, coalesce(tags, '') AS tags FROM deaths
                   WHERE match_id IN ({ids}) AND killer_steamid IS NOT NULL AND killer_steamid <> steamid),
             b AS (SELECT match_id, "round", t, steamid, target, hits, shots FROM bursts WHERE match_id IN ({ids}))
        SELECT d.*,
               count(b.t) FILTER (WHERE b.target = d.killer_steamid) AS at_killer,
               coalesce(sum(b.hits) FILTER (WHERE b.target = d.killer_steamid), 0) AS hits_killer,
               coalesce(sum(b.shots) FILTER (WHERE b.target = d.killer_steamid), 0) AS shots_killer,
               count(b.t) AS any_shot
        FROM d LEFT JOIN b ON b.match_id = d.match_id AND b."round" = d."round" AND b.steamid = d.steamid
                          AND b.t BETWEEN d.t - 4 AND d.t + 0.5
        GROUP BY ALL""")
    if d.empty:
        return []
    away = d["tags"].str.split(",").apply(lambda xs: "caught_facing_away" in xs)
    d["kind"] = "no_shot"
    d.loc[(d["any_shot"] == 0) & away, "kind"] = "blind_side"
    d.loc[d["any_shot"] > 0, "kind"] = "other"
    d.loc[(d["at_killer"] > 0) & (d["hits_killer"] == 0), "kind"] = "duel_miss"
    d.loc[(d["at_killer"] > 0) & (d["hits_killer"] > 0), "kind"] = "duel_hit"
    me, lob = d[d["steamid"] == sid], d[d["steamid"] != sid]
    if me.empty:
        return []
    out = []
    for k, (en, zh) in DEATH_KINDS.items():
        g = me[me["kind"] == k]
        lg = lob[lob["kind"] == k]
        row = {"key": k, "label": en, "label_zh": zh, "deaths": int(len(g)), "share": round(len(g) / len(me), 3),
               "lobby_share": round(float((lob["kind"] == k).mean()), 3) if len(lob) else None,
               "examples": _examples(g) if len(g) else []}
        if k.startswith("duel") and len(g):
            row["shots"] = round(float(g["shots_killer"].mean()), 1)
            row["lobby_shots"] = round(float(lg["shots_killer"].mean()), 1) if len(lg) else None
            row["hits"] = round(float(g["hits_killer"].mean()), 1)
            row["lobby_hits"] = round(float(lg["hits_killer"].mean()), 1) if len(lg) else None
        out.append(row)
    return out


def engagements(db: DB, sid: str, maps=None, last_n=None) -> dict:
    h, mids = _matches(db, sid, maps, last_n)
    if not mids:
        return {}
    ids = _ids(mids)
    bu = db.q(f"""SELECT match_id, map, "round", t, steamid, wclass, dist, killed, died, first_hit_n FROM bursts
                  WHERE match_id IN ({ids})""")
    de = db.q(f"SELECT killer_weapon FROM deaths WHERE steamid = ? AND match_id IN ({ids})", [sid])
    pr = db.q(f"""SELECT steamid, won, opening FROM player_rounds WHERE match_id IN ({ids})""")
    out = {"matches": len(mids)}
    if len(bu):
        bu = _fight_cols(bu)
        me, lob = bu[bu["steamid"] == sid], bu[bu["steamid"] != sid]
        if len(me):
            won, lost, wp = _rate(me)
            out.update(fights=int(len(me)), won=won, lost=lost, undecided=int(len(me) - (me["killed"] | me["died"]).sum()),
                       win_pct=wp, lobby_win_pct=_rate(lob)[2] if len(lob) else None,
                       dist_m=round(float(me["dist"].median()) * UNIT_M) if me["dist"].notna().any() else None,
                       lobby_dist_m=round(float(lob["dist"].median()) * UNIT_M) if len(lob) and lob["dist"].notna().any() else None,
                       fights_per_match=round(len(me) / len(mids), 1))
            groups = {
                "distance": _group(me, lob, "band", [b for _, _, b in DIST_BANDS], DIST_LABELS),
                "weapon": sorted(_group(me, lob, "wclass", [w for w in WCLASS_LABELS], WCLASS_LABELS), key=lambda r: -r["fights"]),
                "timing": _group(me, lob, "phase", [p for _, _, p in PHASES], PHASE_LABELS),
            }
            out.update(groups)
            out["takeaways"] = _fight_takeaways(me, groups)
    out["death_kinds"] = _death_kinds(db, sid, ids)
    if len(de):
        kw = de["killer_weapon"].fillna("?").value_counts()
        out["killed_by"] = [{"weapon": w, "deaths": int(c), "share": round(c / len(de), 3)} for w, c in kw.head(6).items()]
        out["awp_death_pct"] = _pct(int((de["killer_weapon"] == "awp").sum()), len(de))
    if len(pr):
        mine, others = pr[pr["steamid"] == sid], pr[pr["steamid"] != sid]
        def opening(x):
            op = x["opening"].value_counts()
            k, d = int(op.get("k", 0)), int(op.get("d", 0))
            won = x["won"].astype("boolean").fillna(False).astype(bool)
            return {"rounds": int(len(x)), "involved_pct": _pct(k + d, len(x)), "won": k, "lost": d, "win_pct": _pct(k, k + d),
                    "round_win_after_k": _pct(int(won[x["opening"] == "k"].sum()), k),
                    "round_win_after_d": _pct(int(won[x["opening"] == "d"].sum()), d)}
        if len(mine):
            out["opening"] = opening(mine)
            if len(others):
                lo = opening(others)
                out["opening"]["lobby_involved_pct"] = lo["involved_pct"]
                out["opening"]["lobby_win_pct"] = lo["win_pct"]
    out["headline"] = _fight_headline(out)
    return out


def _fight_headline(e: dict) -> dict | None:
    """One sentence that sums up the fights."""
    if e.get("win_pct") is None or e.get("lobby_win_pct") is None:
        return None
    d = e["win_pct"] - e["lobby_win_pct"]
    if d >= 5:
        en, zh = "You win more of your fights than the lobby", "你的對槍比全場平均強"
    elif d <= -5:
        en, zh = "You lose more of your fights than the lobby", "你的對槍比全場平均弱"
    else:
        en, zh = "You win about as many fights as the lobby", "你的對槍勝率和全場平均差不多"
    en += f" ({e['win_pct']:.0f}% vs {e['lobby_win_pct']:.0f}%)."
    zh += f"（{e['win_pct']:.0f}% 對 {e['lobby_win_pct']:.0f}%）。"
    weak = next((t for t in e.get("takeaways", []) if not t["good"]), None)
    strong = next((t for t in e.get("takeaways", []) if t["good"]), None)
    if weak:
        subj_en, subj_zh = weak["en"].split(":")[0], weak["zh"].split("：")[0]
        subj_en = subj_en[0].lower() + subj_en[1:]
        if weak.get("relative"):
            en += f" Weakest: {subj_en}."
            zh += f"相對最弱：{subj_zh}。"
        else:
            en += f" Biggest gap: {subj_en}."
            zh += f"最需要加強：{subj_zh}。"
    elif strong:
        en += f" Best: {strong['en'].split(':')[0]}."
        zh += f"最強：{strong['zh'].split('：')[0]}。"
    return {"en": en, "zh": zh, "good": d >= 0}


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
        # still in their own spawn (the first seconds after freeze time): says nothing and would inflate predictability
        if vc.index[0] == ("TSpawn" if side == "T" else "CTSpawn"):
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

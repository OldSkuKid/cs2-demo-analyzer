"""Recurring problems, counted per round and compared with the lobby.

A problem is a thing that happened to the player in a round (died in the first 20 s on T, lost the opening duel,
died untraded, threw no utility on T, ...). For each one we count the rounds it happened in, out of the rounds where
it could happen, and compare that rate with every other player in the same matches.

A problem is only listed when it is a habit, not a one-off:
  - enough sample:   at least MIN_ROUNDS rounds where it could happen, and at least MIN_HITS rounds where it did
  - clearly high:    rate >= lobby rate x MIN_RATIO and at least MIN_GAP percentage points above it
  - spread out:      it happened in at least half of the matches (with 2+ matches)
Problems that are above the lobby but miss the ratio/gap test are returned separately as "watch" (max 3).
Problems are ranked by excess rounds (rounds above what the lobby rate predicts) x the share of those rounds lost.
"""
from __future__ import annotations

import math

import pandas as pd

from .history import DB

MIN_ROUNDS = 20
MIN_HITS = 5
MIN_RATIO = 1.3
MIN_GAP = 0.03
MIN_MATCH_SHARE = 0.5
EARLY_S = 20
MAX_ITEMS = 8
WATCH_RATIO = 1.1         # "keep an eye on": a little above the lobby
WATCH_GAP = 0.015

DEATH_TAGS = {
    "running": ("Killed while running (no counter-strafe)", "跑動中被擊殺（沒急停）"),
    "noisy": ("Ran loudly into the fight before dying", "陣亡前跑步出聲"),
    "caught_facing_away": ("Killed from the side or behind", "被側面/背後擊殺"),
    "airborne": ("Killed in the air (jump peek)", "跳躍中被擊殺"),
    "reloading": ("Killed while reloading", "換彈時被擊殺"),
    "nade_out": ("Killed holding a grenade", "拿著道具時被擊殺"),
    "knife_out": ("Killed with the knife out", "拿刀時被擊殺"),
    "flashed": ("Killed while flashed by an enemy", "被敵方閃到時被擊殺"),
    "teamflashed": ("Killed while flashed by a teammate", "被隊友閃到時被擊殺"),
    "crouching": ("Killed while crouching", "蹲下時被擊殺"),
}


def _ids(mids):
    return ",".join("'" + str(m).replace("'", "") + "'" for m in mids) or "''"


def _round_events(db: DB, mids) -> tuple[pd.DataFrame, dict]:
    """One row per player-round in the given matches, with a boolean column per problem.

    Returns (frame, problems) where problems maps column -> (label, label_zh, side or None)."""
    ids = _ids(mids)
    pr = db.q(f"""SELECT match_id, map, "round", steamid, side, won, died, death_t, opening
                  FROM player_rounds WHERE match_id IN ({ids})""")
    if pr.empty:
        return pr, {}
    d = db.q(f"""SELECT match_id, "round", steamid, side, t, tick, traded, adv, tags FROM deaths
                 WHERE match_id IN ({ids}) AND killer_steamid IS NOT NULL AND killer_steamid <> steamid""")
    ut = db.q(f"""SELECT DISTINCT match_id, "round", steamid FROM utility WHERE match_id IN ({ids})""")
    key = ["match_id", "round", "steamid"]
    pr["won"] = pr["won"].fillna(False).astype(bool)
    pr["died"] = pr["died"].fillna(False).astype(bool)
    dt = pd.to_numeric(pr["death_t"], errors="coerce")
    problems = {}

    pr["early_T"] = (pr["side"] == "T") & pr["died"] & (dt <= EARLY_S)
    pr["early_CT"] = (pr["side"] == "CT") & pr["died"] & (dt <= EARLY_S)
    problems["early_T"] = (f"Died in the first {EARLY_S}s on T", f"T 方開局 {EARLY_S} 秒內陣亡", "T")
    problems["early_CT"] = (f"Died in the first {EARLY_S}s on CT", f"CT 方開局 {EARLY_S} 秒內陣亡", "CT")
    pr["opening_lost"] = pr["opening"] == "d"
    problems["opening_lost"] = ("Lost the round's opening duel", "輸掉回合第一個對槍（首死）", None)

    if len(d):
        d = d.sort_values("tick")
        first = d.drop_duplicates(["match_id", "round", "side"])[key].assign(first_death=True)
        pr = pr.merge(first, on=key, how="left")
        tags = d["tags"].fillna("")
        per = d[key].copy()
        # a missed trade only when a teammate was close enough (tag set at import), not every untraded death
        per["untraded"] = tags.str.split(",").apply(lambda xs: "untraded" in xs)
        per["died_adv"] = pd.to_numeric(d["adv"], errors="coerce").fillna(0) > 0
        for tag in DEATH_TAGS:
            per["tag_" + tag] = tags.str.split(",").apply(lambda xs, tag=tag: tag in xs)
        per = per.groupby(key).any().reset_index()
        pr = pr.merge(per, on=key, how="left")
    else:
        pr["first_death"] = False
    for c in [c for c in pr.columns if c in ("first_death", "untraded", "died_adv") or c.startswith("tag_")]:
        pr[c] = pr[c].fillna(False).astype(bool)
    pr["first_death_T"] = pr["first_death"] & (pr["side"] == "T")
    pr["first_death_CT"] = pr["first_death"] & (pr["side"] == "CT")
    problems["first_death_T"] = ("First of your team to die (T)", "T 方隊上第一個陣亡", "T")
    problems["first_death_CT"] = ("First of your team to die (CT)", "CT 方隊上第一個陣亡", "CT")
    problems["untraded"] = ("Died next to a teammate who didn't trade", "隊友就在旁邊卻沒換掉對手", None)
    problems["died_adv"] = ("Died while your team had more players", "人數優勢時陣亡", None)
    for tag, (en, zh) in DEATH_TAGS.items():
        if "tag_" + tag in pr:
            problems["tag_" + tag] = (en, zh, None)

    pr = pr.merge(ut.assign(threw=True), on=key, how="left")
    pr["no_util_T"] = (pr["side"] == "T") & ~pr["threw"].fillna(False).astype(bool)
    problems["no_util_T"] = ("Threw no utility in a T round", "T 方整回合沒丟任何道具", "T")
    return pr, problems


def recurring_problems(db: DB, steamid: str, match_ids) -> dict:
    mids = list(match_ids)
    pr, problems = _round_events(db, mids)
    criteria = {"min_rounds": MIN_ROUNDS, "min_hits": MIN_HITS, "min_ratio": MIN_RATIO, "min_gap_pct": round(100 * MIN_GAP),
                "min_match_share": MIN_MATCH_SHARE}
    if pr.empty:
        return {"items": [], "criteria": criteria}
    me = pr[pr["steamid"] == steamid]
    lobby = pr[pr["steamid"] != steamid]
    n_matches = int(me["match_id"].nunique())
    need_matches = max(2, math.ceil(MIN_MATCH_SHARE * n_matches)) if n_matches >= 2 else 1
    items = []
    for col, (en, zh, side) in problems.items():
        mine = me if side is None else me[me["side"] == side]
        lob = lobby if side is None else lobby[lobby["side"] == side]
        n = len(mine)
        if n < MIN_ROUNDS or not len(lob):
            continue
        hit = mine[mine[col]]
        k = len(hit)
        rate = k / n
        lrate = float(lob[col].mean())
        matches_with = int(hit["match_id"].nunique())
        if k < MIN_HITS or matches_with < need_matches or rate < lrate * WATCH_RATIO or rate - lrate < WATCH_GAP:
            continue
        flagged = rate >= lrate * MIN_RATIO and rate - lrate >= MIN_GAP
        loss = 1 - float(hit["won"].mean())
        excess = k - lrate * n
        # examples from different matches first, most recent rounds
        ex = hit.sort_values(["match_id", "round"])
        ex = pd.concat([ex.drop_duplicates("match_id", keep="last"), ex]).drop_duplicates(["match_id", "round"]).head(4)
        items.append({
            "key": col, "label": en, "label_zh": zh, "side": side, "rounds": k, "rounds_total": n,
            "rate": round(rate, 3), "lobby_rate": round(lrate, 3), "matches_with": matches_with, "matches_total": n_matches,
            "loss_pct": round(100 * loss), "excess_rounds": round(excess, 1), "score": round(excess * loss, 2),
            "severity": ("high" if rate >= 2 * lrate and loss >= 0.6 else "medium") if flagged else "watch",
            "examples": [{"match_id": r.match_id, "map": r.map, "round": int(r.round),
                          "t": None if pd.isna(r.death_t) else round(float(r.death_t), 1)} for r in ex.itertuples()],
        })
    items.sort(key=lambda r: -r["score"])
    flagged = [r for r in items if r["severity"] != "watch"][:MAX_ITEMS]
    # slightly above the lobby but not clearly: shown separately as "keep an eye on"
    watch = sorted([r for r in items if r["severity"] == "watch"], key=lambda r: -(r["rate"] - r["lobby_rate"]))[:3]
    return {"items": flagged, "watch": watch, "criteria": criteria}

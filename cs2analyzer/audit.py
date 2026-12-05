"""Consistency checks for coach cards and the map cheat sheet: every number, example clip and wording must match
the data it claims. Used by the tests and runnable on a real history:

    python -m cs2analyzer.audit            (uses CS2A_HOME / ~/.cs2analyzer)
"""
from __future__ import annotations

import re

import pandas as pd

from .callouts import name as callout
from .history import DB

_PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")


def _texts(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from _texts(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _texts(v)
    elif isinstance(obj, str):
        yield obj


def _death_at(deaths: pd.DataFrame, clip: dict, tol: float = 1.0) -> pd.Series | None:
    d = deaths[(deaths["match_id"] == clip["match_id"]) & (deaths["round"] == clip["round"])]
    if clip.get("t") is not None and len(d):
        d = d[(d["t"] - float(clip["t"])).abs() <= tol]
    return d.iloc[0] if len(d) else None


def check_hub(db: DB, sid: str, hub: dict) -> list[str]:
    """Problems found in coach_hub(db, sid) output; empty list = consistent."""
    problems = []
    deaths = db.q('SELECT * FROM deaths WHERE steamid = ?', [sid])
    for txt in _texts(hub.get("roi_fixes", [])):
        for m in _PCT.findall(txt):
            if float(m) > 100:
                problems.append(f"impossible percentage {m}% in: {txt[:80]}")
    for fx in hub.get("roi_fixes", []):
        key = fx["key"]
        if fx.get("rounds_lost_per_match") is not None and fx["rounds_lost_per_match"] < 0:
            problems.append(f"{key}: negative rounds lost")
        if not (fx.get("film_room") or {}).get("mistakes"):
            problems.append(f"{key}: no example clips (反面教材) on the card")
        for cl in (fx.get("film_room") or {}).get("mistakes", []):
            if key == "preaim_blindspot":
                m_card = re.search(r"通常偏 (\d+(?:\.\d+)?)°", fx["title_zh"])
                m_clip = re.search(r"偏 (\d+(?:\.\d+)?)°", cl.get("caption_zh") or "")
                if m_card and m_clip and float(m_clip.group(1)) + 0.05 < float(m_card.group(1)):
                    problems.append(f"{key}: example R{cl['round']} is off {m_clip.group(1)}°, less than the {m_card.group(1)}° the card complains about")
            if key in ("greed_repeek", "advantage_throw", "early_dry_peek"):
                d = _death_at(deaths, cl)
                if d is None:
                    problems.append(f"{key}: clip {cl['match_id']} R{cl['round']} {cl.get('t')}s is not one of your deaths")
                    continue
                if key == "greed_repeek" and (d.get("after_kill") != "repeek" or bool(d["traded"])):
                    problems.append(f"{key}: clip R{cl['round']} was not an untraded re-peek ({d.get('after_kill')})")
                if key == "advantage_throw" and (not (pd.notna(d["adv"]) and d["adv"] >= 1) or bool(d["traded"])):
                    problems.append(f"{key}: clip R{cl['round']} was not an untraded death with the man advantage")
                if key == "early_dry_peek":
                    if float(d["t"]) > 20.0:
                        problems.append(f"{key}: clip R{cl['round']} died at {d['t']:.0f}s, not in the first 20 s")
                    pl = callout(d["map"], d["place"], "zh") or "?"
                    if pl not in fx["title_zh"] or str(d["side"]) not in fx["title_zh"]:
                        problems.append(f"{key}: clip R{cl['round']} at {d['side']} {pl} but the card is about: {fx['title_zh']}")
    return problems


def check_cheat_sheet(db: DB, sid: str, cs: dict) -> list[str]:
    problems = []
    keep_places = set()
    for x in cs.get("keep_doing", []):
        if "：你在這裡打得好" in x["zh"]:
            keep_places.add(x["zh"].split("：")[0])
    for x in cs.get("stop_doing", []):
        head = x["zh"].split("：")[0]
        if head in keep_places:
            problems.append(f"cheat sheet: {head} is listed as both a strong and a losing spot")
        for cl in x.get("clips", []):
            d = db.q('SELECT side, place, map FROM deaths WHERE steamid = ? AND match_id = ? AND "round" = ?',
                     [sid, cl["match_id"], cl["round"]])
            if not len(d) or f"{d['side'][0]} {callout(d['map'][0], d['place'][0], 'zh')}" != head:
                problems.append(f"cheat sheet: clip R{cl['round']} is not a death at {head}")
    for txt in _texts(cs):
        for m in _PCT.findall(txt):
            if float(m) > 100:
                problems.append(f"cheat sheet: impossible percentage {m}%")
    return problems


def audit(db: DB, min_matches: int = 3) -> dict[str, list[str]]:
    from .coach import coach_hub, map_cheat_sheet
    out = {}
    pl = db.q("SELECT steamid, any_value(name) AS name, COUNT(*) n FROM player_matches GROUP BY 1 HAVING COUNT(*) >= ?", [min_matches])
    for r in pl.itertuples(index=False):
        probs = check_hub(db, r.steamid, coach_hub(db, r.steamid))
        for m in db.q("SELECT DISTINCT m.map FROM matches m JOIN player_matches p USING (match_id) WHERE p.steamid = ?", [r.steamid])["map"]:
            probs += check_cheat_sheet(db, r.steamid, map_cheat_sheet(db, r.steamid, m))
        out[r.steamid] = probs
    return out


if __name__ == "__main__":
    res = audit(DB())
    bad = {k: v for k, v in res.items() if v}
    print(f"{len(res)} players checked, {len(bad)} with problems")
    for k, v in bad.items():
        for p in v:
            print(k, p)

"""Assemble the final JSON report."""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from . import ANALYSIS_VERSION
from .analysis import build_timelines, player_stats, prepare, team_scores
from .insights import generate_insights


def find_player(players: pd.DataFrame, query: str | None):
    """Match by steamid, exact name (case-insensitive) or unique substring."""
    if not query or players is None or players.empty:
        return None
    q = str(query).strip()
    hit = players[players["steamid"] == q]
    if len(hit):
        return hit.iloc[0]["steamid"]
    names = players["name"].astype(str)
    hit = players[names.str.lower() == q.lower()]
    if len(hit):
        return hit.iloc[0]["steamid"]
    hit = players[names.str.lower().str.contains(q.lower(), regex=False)]
    if len(hit) == 1:
        return hit.iloc[0]["steamid"]
    if len(hit) > 1:
        raise ValueError(f"'{query}' matches several players: {', '.join(hit['name'].fillna('?').astype(str))}")
    return None


def _clean(o):
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        return None if math.isnan(o) else float(o)
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if o is pd.NA or o is pd.NaT:
        return None
    return o


def analyze(data, player: str | None = None, cfg: dict | None = None, prepared=None) -> dict:
    p = prepared or prepare(data, cfg)
    stats = player_stats(p)
    roster = p.teams.drop_duplicates("steamid")[["steamid", "name"]]
    sid = find_player(roster, player) if player else None
    if player and sid is None:
        raise ValueError(f"player '{player}' not found. Players: {', '.join(roster['name'].fillna('?').astype(str))}")
    summary, insights = None, []
    timelines = build_timelines(p, sid)
    if sid is not None:
        row = stats[stats["steamid"] == sid].iloc[0].to_dict()
        fc = [tl["first_contact"]["t"] for tl in timelines if tl["first_contact"]]
        summary = {**row, "first_contact_avg_time": round(float(np.mean(fc)), 1) if fc else None}
        num = stats.select_dtypes("number")
        summary["lobby_avg"] = {k: (round(float(v), 2) if pd.notna(v) else None) for k, v in num.mean().items()}
        summary["lobby_rank"] = {k: int((num[k] > row[k]).sum() + 1) for k in ("rating", "adr", "kast", "kills")
                                 if k in num and row.get(k) is not None}
        insights = generate_insights(p, sid)
    t_wins = int((p.rounds["winner"] == "T").sum())
    report = {
        "analyzer_version": ANALYSIS_VERSION,
        "map": data.map_name,
        "source": data.source,
        "server": data.header.get("server_name"),
        "tickrate": data.tickrate,
        "rounds_played": int(len(p.rounds)),
        "round_wins": {"T": t_wins, "CT": int((p.rounds["winner"] == "CT").sum())},
        "player_focus": None if sid is None else roster[roster["steamid"] == sid].iloc[0]["name"],
        "player_focus_steamid": sid,
        "summary": summary,
        "insights": insights,
        "scoreboard": stats.to_dict("records") if not stats.empty else [],
        "timelines": timelines,
        "warnings": list(dict.fromkeys(data.warnings)),
        "data_notes": list(dict.fromkeys(getattr(data, "notes", []))),
    }
    return _clean(report)


def build_base_report(p, stats: pd.DataFrame | None = None, aim_cache=None, ut_df: pd.DataFrame | None = None,
                      impacts_df: pd.DataFrame | None = None, insights_by_sid: dict | None = None) -> dict:
    """Build a player-agnostic cached report for instant first open of any match."""
    from .aim import all_players_summary
    from .economy import match_economy_timeline, player_match_wpa, round_impacts
    from .ratings import match_ratings
    from .utility import match_utility_summary

    stats = player_stats(p) if stats is None else stats
    impacts_df = round_impacts(p) if impacts_df is None else impacts_df
    wpa = player_match_wpa(impacts_df, p.teams)
    try:
        m_rat = match_ratings(p, stats, impacts_df=impacts_df, ut_df=ut_df)
    except Exception:
        m_rat = {}
    try:
        econ = match_economy_timeline(p)
    except Exception:
        econ = {"rounds": [], "unused_util_by_sid": {}}
    timelines = build_timelines(p, focus=None)
    fc = [tl["first_contact"]["t"] for tl in timelines if tl["first_contact"]]
    fc_avg = round(float(np.mean(fc)), 1) if fc else None

    u_map = econ.get("unused_util_by_sid") or {}
    scoreboard = stats.to_dict("records") if not stats.empty else []
    for row in scoreboard:
        sid = row["steamid"]
        row["wpa"] = wpa.get(sid, 0.0)
        if sid in m_rat:
            row.update(m_rat[sid])
        if sid in u_map:
            row["unused_util_avg"] = u_map[sid]["avg_on_death"]

    if insights_by_sid is None:
        insights_by_sid = {}
        if not stats.empty:
            for sid in stats["steamid"]:
                insights_by_sid[sid] = generate_insights(p, sid, raw_places=True)

    try:
        aim_by_sid = all_players_summary(p, cache=aim_cache)
    except Exception:
        aim_by_sid = {}

    utility_by_sid = {}
    if ut_df is not None and not stats.empty:
        rnds = int(len(p.rounds))
        for sid in stats["steamid"]:
            utility_by_sid[sid] = match_utility_summary(ut_df, sid, rnds)

    first = p.teams[p.teams["round"] == p.teams["round"].min()] if len(p.teams) else p.teams
    start_side = dict(zip(first["steamid"], first["side"])) if len(first) else {}
    team_sides = {f"{int(r)}:{s}": sd for r, s, sd in zip(p.teams["round"], p.teams["steamid"], p.teams["side"])} if len(p.teams) else {}
    t_wins = int((p.rounds["winner"] == "T").sum())
    ts = team_scores(p)
    return _clean({
        "analyzer_version": ANALYSIS_VERSION,
        "map": p.data.map_name,
        "source": p.data.source,
        "server": p.data.header.get("server_name"),
        "tickrate": p.data.tickrate,
        "rounds_played": int(len(p.rounds)),
        "round_wins": {"T": t_wins, "CT": int((p.rounds["winner"] == "CT").sum())},
        "team_scores": {"A": ts["A"], "B": ts["B"]},
        "team_of": ts["team_of"],
        "half_after": ts["half_after"],
        "first_contact_avg_time": fc_avg,
        "scoreboard": scoreboard,
        "timelines": timelines,
        "start_side": start_side,
        "team_sides": team_sides,
        "insights_by_sid": insights_by_sid,
        "aim_by_sid": aim_by_sid,
        "utility_by_sid": utility_by_sid,
        "economy_timeline": econ.get("rounds", []),
        "warnings": list(dict.fromkeys(p.data.warnings)),
        "data_notes": list(dict.fromkeys(getattr(p.data, "notes", []))),
    })


def materialize_report(base: dict, player: str | None = None) -> dict:
    """Turn a cached base report into the response for a specific player (resolving live callouts)."""
    from .callouts import render_text

    sb = base.get("scoreboard") or []
    roster = pd.DataFrame([{"steamid": r["steamid"], "name": r["name"]} for r in sb]) if sb else pd.DataFrame(columns=["steamid", "name"])
    sid = find_player(roster, player) if player else None
    if player and sid is None:
        raise ValueError(f"player '{player}' not found. Players: {', '.join(roster['name'].fillna('?').astype(str))}")

    map_name = base.get("map")
    summary = None
    insights = []
    if sid is not None:
        row = next(r for r in sb if r["steamid"] == sid)
        summary = {**row, "first_contact_avg_time": base.get("first_contact_avg_time")}
        df_sb = pd.DataFrame(sb)
        num = df_sb.select_dtypes("number")
        summary["lobby_avg"] = {k: (round(float(v), 2) if pd.notna(v) else None) for k, v in num.mean().items()}
        summary["lobby_rank"] = {k: int((num[k] > row[k]).sum() + 1) for k in ("rating", "adr", "kast", "kills")
                                 if k in num and row.get(k) is not None}
        raw_ins = (base.get("insights_by_sid") or {}).get(sid, [])
        insights = [{
            **ins,
            "message": render_text(map_name, ins.get("message"), "en"),
            "message_zh": render_text(map_name, ins.get("message_zh") or ins.get("message"), "zh"),
        } for ins in raw_ins]

    team_sides = base.get("team_sides") or {}
    timelines = []
    for tl in base.get("timelines") or []:
        rn = tl["round"]
        side = team_sides.get(f"{rn}:{sid}") if sid else None
        winner = tl.get("winner")
        deaths = [{**d, "is_focus": bool(sid and d.get("victim_steamid") == sid)} for d in tl.get("deaths") or []]
        utils = [{**u, "is_focus": bool(sid and u.get("steamid") == sid)} for u in tl.get("utility") or []]
        timelines.append({
            **tl,
            "focus_side": side,
            "focus_won": (side == winner) if side and winner else None,
            "deaths": deaths,
            "utility": utils,
        })

    focus_name = None if sid is None else next((r["name"] for r in sb if r["steamid"] == sid), None)
    return {
        "analyzer_version": base.get("analyzer_version", ANALYSIS_VERSION),
        "map": map_name,
        "source": base.get("source"),
        "server": base.get("server"),
        "tickrate": base.get("tickrate"),
        "rounds_played": base.get("rounds_played", 0),
        "round_wins": base.get("round_wins"),
        "team_scores": base.get("team_scores"),
        "team_of": base.get("team_of") or {},
        "half_after": base.get("half_after"),
        "player_focus": focus_name,
        "player_focus_steamid": sid,
        "summary": summary,
        "insights": insights,
        "scoreboard": sb,
        "timelines": timelines,
        "start_side": base.get("start_side") or {},
        "aim": (base.get("aim_by_sid") or {}).get(sid) if sid else None,
        "utility": (base.get("utility_by_sid") or {}).get(sid) if sid else None,
        "economy_timeline": base.get("economy_timeline") or [],
        "warnings": base.get("warnings") or [],
        "data_notes": base.get("data_notes") or [],
    }


def to_json(report: dict, indent=2) -> str:
    return json.dumps(report, ensure_ascii=False, indent=indent)


def format_text(report: dict) -> str:
    L = [f"Map {report['map']}  |  source {report['source']}  |  {report['rounds_played']} rounds"]
    s = report.get("summary")
    if s:
        L.append(f"\nPlayer: {report['player_focus']}")
        L.append(f"  K/D/A {s['kills']}/{s['deaths']}/{s['assists']}   ADR {s['adr']}   KAST {s['kast']}%   HS {s['hs_pct']}%")
        L.append(f"  Opening duels {s['opening_kills']}W/{s['opening_deaths']}L   avg death time {s['avg_death_time']}s"
                 f"   first contact avg {s['first_contact_avg_time']}s   utility timing {s['utility_timing_score']}")
        L.append("\nInsights:")
        if not report["insights"]:
            L.append("  (nothing flagged)")
        for i in report["insights"]:
            rounds = f"  [rounds {', '.join(map(str, i['rounds']))}]" if i["rounds"] else ""
            L.append(f"  [{i['severity'].upper():8}] ({i['type']}) {i['message']}{rounds}")
    else:
        L.append("\nScoreboard (use --player NAME for insights):")
        for r in report["scoreboard"]:
            L.append(f"  {r['name'][:22]:22} K {r['kills']:>2} D {r['deaths']:>2} ADR {r['adr']:>5} KAST {r['kast']:>5}%")
    if report.get("data_notes"):
        L.append("\nData: " + " ".join(report["data_notes"]))
    if report["warnings"]:
        L.append("\nNotes: " + "; ".join(report["warnings"]))
    return "\n".join(L)

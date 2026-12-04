"""Assemble the final JSON report."""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from . import __version__
from .analysis import build_timelines, player_stats, prepare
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
        raise ValueError(f"'{query}' matches several players: {', '.join(hit['name'])}")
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
        raise ValueError(f"player '{player}' not found. Players: {', '.join(roster['name'])}")
    summary, insights = None, []
    if sid is not None:
        row = stats[stats["steamid"] == sid].iloc[0].to_dict()
        fc = [tl["first_contact"]["t"] for tl in build_timelines(p) if tl["first_contact"]]
        summary = {**row, "first_contact_avg_time": round(float(np.mean(fc)), 1) if fc else None}
        num = stats.select_dtypes("number")
        summary["lobby_avg"] = {k: (round(float(v), 2) if pd.notna(v) else None) for k, v in num.mean().items()}
        summary["lobby_rank"] = {k: int((num[k] > row[k]).sum() + 1) for k in ("rating", "adr", "kast", "kills")
                                 if k in num and row.get(k) is not None}
        insights = generate_insights(p, sid)
    t_wins = int((p.rounds["winner"] == "T").sum())
    report = {
        "analyzer_version": __version__,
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
        "timelines": build_timelines(p, sid),
        "warnings": list(dict.fromkeys(data.warnings)),
        "data_notes": list(dict.fromkeys(getattr(data, "notes", []))),
    }
    return _clean(report)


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

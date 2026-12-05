"""Rebuild the round structure robustly.

Valve/FACEIT demos usually contain round_start/round_end. Perfect World demos we have seen
do NOT (only round_freeze_end / round_officially_ended), so we anchor rounds on freeze end
("the moment players can move"), and infer winners from team score changes when needed.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _ticks(df: pd.DataFrame) -> np.ndarray:
    if df is None or df.empty or "tick" not in df.columns:
        return np.array([], dtype="int64")
    return np.sort(df["tick"].astype("int64").unique())


def _match_start_tick(data) -> int:
    ms = data.event("round_announce_match_start")
    if ms is not None and not ms.empty:
        return int(ms["tick"].max())
    return -1


def _freeze_end_ticks(data, match_start: int, tickrate: float) -> tuple[np.ndarray, str]:
    fe = data.event("round_freeze_end")
    if fe is not None and not fe.empty:
        fe = fe[fe["tick"] >= match_start]
        if "total_rounds_played" in fe.columns and fe["total_rounds_played"].notna().all():
            # a restored/restarted round fires freeze_end again with the same round counter:
            # keep the last attempt only.
            fe = fe.sort_values("tick").drop_duplicates("total_rounds_played", keep="last")
        t = _ticks(fe)
        if len(t):
            return t, "round_freeze_end"
    rs = data.event("round_start")
    t = _ticks(rs[rs["tick"] >= match_start]) if rs is not None and not rs.empty else np.array([], dtype="int64")
    if len(t):
        # no freeze end info: assume the default 15 s freeze time (flagged in warnings)
        data.warnings.append("round_freeze_end missing; assuming 15s freeze time after round_start")
        return t + int(15 * tickrate), "round_start+15s"
    return np.array([], dtype="int64"), "none"


def _first_in(ticks: np.ndarray, lo: int, hi: int):
    sel = ticks[(ticks > lo) & (ticks <= hi)]
    return int(sel[0]) if len(sel) else None


def build_rounds(data) -> pd.DataFrame:
    tr = data.tickrate
    match_start = _match_start_tick(data)
    fe, fe_source = _freeze_end_ticks(data, match_start, tr)
    cols = ["round", "start_tick", "freeze_end_tick", "end_tick", "window_end_tick",
            "winner", "reason", "end_source"]
    if len(fe) == 0:
        data.warnings.append("could not find any round boundaries")
        return pd.DataFrame(columns=cols)

    round_end = data.event("round_end")
    re_ticks = _ticks(round_end)
    oe_ticks = _ticks(data.event("round_officially_ended"))
    pre_ticks = np.union1d(_ticks(data.event("round_prestart")), _ticks(data.event("round_start")))
    final_ticks = _ticks(data.event("cs_win_panel_match"))
    last_tick = max([int(df["tick"].max()) for df in data.events.values()
                     if df is not None and not df.empty and "tick" in df.columns] or [int(fe[-1])])

    rows = []
    window_start = match_start if match_start >= 0 else int(fe[0]) - int(20 * tr)
    for i, f in enumerate(fe):
        nxt = int(fe[i + 1]) if i + 1 < len(fe) else last_tick + 1
        end_tick, end_source = None, None
        t = _first_in(re_ticks, f, nxt)
        if t is not None:
            end_tick, end_source = t, "round_end"
        else:
            t = _first_in(oe_ticks, f, nxt)
            if t is not None:
                end_tick, end_source = t, "round_officially_ended"
            else:
                t = _first_in(final_ticks, f, nxt)
                end_tick, end_source = (t, "cs_win_panel_match") if t is not None else (last_tick, "demo_end")
        # The window that "belongs" to this round: until the next round's prestart/start, else
        # next freeze end. Post-round exit frags therefore stay with the round they happened in.
        w_end = _first_in(pre_ticks, end_tick - 1, nxt)
        if w_end is None:
            w_end = _first_in(oe_ticks, end_tick - 1, nxt) if end_source == "round_end" else None
        if w_end is None or w_end <= end_tick:
            w_end = nxt
        winner, reason = None, None
        if end_source == "round_end":
            r = round_end[round_end["tick"] == end_tick].iloc[0]
            winner = r.get("winner")
            reason = r.get("reason")
        rows.append({
            "round": i + 1, "start_tick": int(window_start), "freeze_end_tick": int(f),
            "end_tick": int(end_tick), "window_end_tick": int(w_end),
            "winner": winner, "reason": None if reason is None else str(reason),
            "end_source": end_source,
        })
        window_start = w_end
    rounds = pd.DataFrame(rows, columns=cols)
    rounds.attrs["freeze_end_source"] = fe_source
    notes = getattr(data, "notes", None)
    if notes is not None and (rounds["end_source"] != "round_end").all():
        notes.append("Rounds rebuilt from freeze-time end and official round-end events, and winners from the team "
                     "scores (this platform does not record round_start/round_end).")
    return rounds


def assign_rounds(df: pd.DataFrame, rounds: pd.DataFrame, tickrate: float = 64.0) -> pd.DataFrame:
    """Add a `round` column (NaN -> dropped) and `t` = seconds since that round's freeze end."""
    if df is None or df.empty or rounds.empty:
        out = (df if df is not None else pd.DataFrame(columns=["tick"])).copy()
        out = out.iloc[0:0].copy()
        for c, dt in (("round", "int64"), ("t", "float64"), ("_fe", "int64"), ("_end", "int64"), ("after_end", "bool")):
            out[c] = pd.Series(dtype=dt)
        return out
    starts = rounds["start_tick"].to_numpy()
    ends = rounds["window_end_tick"].to_numpy()
    idx = np.searchsorted(starts, df["tick"].to_numpy(), side="right") - 1
    valid = (idx >= 0) & (df["tick"].to_numpy() < ends[np.clip(idx, 0, None)])
    out = df[valid].copy()
    idx = idx[valid]
    out["round"] = rounds["round"].to_numpy()[idx]
    out["_fe"] = rounds["freeze_end_tick"].to_numpy()[idx]
    out["_end"] = rounds["end_tick"].to_numpy()[idx]
    out["t"] = (out["tick"] - out["_fe"]) / float(tickrate)
    out["after_end"] = out["tick"] > out["_end"]
    return out


def infer_round_teams(data, rounds: pd.DataFrame) -> pd.DataFrame:
    """Fallback side detection from *_team_num columns in events when tick data is missing."""
    frames = []
    for name, df in data.events.items():
        if df is None or df.empty:
            continue
        for role in ("user", "attacker"):
            if f"{role}_steamid" in df.columns and f"{role}_side" in df.columns:
                sub = df[["tick", f"{role}_steamid", f"{role}_name" if f"{role}_name" in df.columns else f"{role}_steamid", f"{role}_side"]].copy()
                sub.columns = ["tick", "steamid", "name", "side"]
                frames.append(sub)
    if not frames:
        return pd.DataFrame(columns=["round", "steamid", "name", "side"])
    allp = pd.concat(frames, ignore_index=True).dropna(subset=["steamid", "side"])
    allp = assign_rounds(allp, rounds)
    if allp.empty:
        return pd.DataFrame(columns=["round", "steamid", "name", "side"])
    g = (allp.groupby(["round", "steamid"])
         .agg(name=("name", "last"), side=("side", lambda s: s.mode().iloc[0]))
         .reset_index())
    return g[["round", "steamid", "name", "side"]]


def finalize_rounds(data, rounds: pd.DataFrame, round_teams: pd.DataFrame) -> pd.DataFrame:
    """Fill missing winners (score deltas) and reasons (from bomb events / deaths)."""
    if rounds.empty:
        return rounds
    rounds = rounds.copy()
    scores = data.round_scores
    if scores is not None and not scores.empty and rounds["winner"].isna().any():
        scores = scores.dropna(subset=["steamid"])
        piv = scores.pivot_table(index="tick", columns="steamid", values="team_rounds_total", aggfunc="last")
        prev = None
        for i, r in rounds.iterrows():
            if r["end_tick"] not in piv.index:
                prev = None
                continue
            cur = piv.loc[r["end_tick"]]
            if pd.isna(r["winner"]):
                base = prev if prev is not None else pd.Series(0, index=cur.index)
                delta = (cur - base.reindex(cur.index)).dropna()
                winners = delta[delta > 0].index
                sides = round_teams[(round_teams["round"] == r["round"]) & (round_teams["steamid"].isin(winners))]["side"]
                if len(winners) and not sides.empty:
                    rounds.at[i, "winner"] = sides.mode().iloc[0]
            prev = cur
    # a demo that stops mid-round (abandoned match, recording cut) leaves a last round nobody won:
    # it is not a played round, so it must not count in the score, KAST, ADR or the round list
    while len(rounds) and rounds.iloc[-1]["end_source"] == "demo_end" and pd.isna(rounds.iloc[-1]["winner"]):
        rounds = rounds.iloc[:-1]
        notes = getattr(data, "notes", None)
        if notes is not None:
            notes.append("The demo stops in the middle of the last round; that round is left out.")
    # reasons
    plants = assign_rounds(data.event("bomb_planted"), rounds)
    defuses = assign_rounds(data.event("bomb_defused"), rounds)
    explodes = assign_rounds(data.event("bomb_exploded"), rounds)
    deaths = assign_rounds(data.event("player_death"), rounds)
    for i, r in rounds.iterrows():
        if r["reason"] not in (None, "None", "nan") and not pd.isna(r["reason"]):
            continue
        rn = r["round"]
        planted = (plants["round"] == rn).any()
        if (defuses["round"] == rn).any() or (planted and r["winner"] == "CT"):
            reason = "bomb_defused"   # after a plant CTs can only win by defusing
        elif (explodes["round"] == rn).any() or (planted and r["winner"] == "T"):
            reason = "bomb_exploded"
        else:
            reason = "unknown"
            loser = {"T": "CT", "CT": "T"}.get(r["winner"])
            if loser:
                team = round_teams[(round_teams["round"] == rn) & (round_teams["side"] == loser)]["steamid"]
                dead = deaths[(deaths["round"] == rn) & (deaths["tick"] <= r["end_tick"])]["user_steamid"] if "user_steamid" in deaths.columns else []
                if len(team) and set(team) <= set(dead):
                    reason = "elimination"
                elif r["winner"] == "CT":
                    reason = "time_ran_out"
        rounds.at[i, "reason"] = reason
    return _true_round_ends(data, rounds, deaths, defuses, round_teams)


ROUND_RESTART_DELAY_S = 7.0     # mp_round_restart_delay: the gap between a round's result and the next round's respawn


def _true_round_ends(data, rounds, deaths, defuses, round_teams) -> pd.DataFrame:
    """round_officially_ended fires when the next round respawns everyone, ~7 s after the round was decided.
    Move end_tick back to the moment the round was decided, so the replay, after-round frags and round
    durations don't run into the next round's freeze time (window_end_tick keeps the old boundary)."""
    tr = data.tickrate
    delay = int(ROUND_RESTART_DELAY_S * tr)
    for i, r in rounds.iterrows():
        if r["end_source"] != "round_officially_ended":
            continue
        off = int(r["end_tick"])
        lo = int(r["freeze_end_tick"])
        guess = max(lo, off - delay)
        real = None
        rn = r["round"]
        if r["reason"] == "bomb_defused" and len(defuses):
            d = defuses[(defuses["round"] == rn) & (defuses["tick"] <= off)]
            if len(d):
                real = int(d["tick"].max())
        elif r["reason"] == "elimination" and len(deaths) and "user_steamid" in deaths.columns:
            loser = {"T": "CT", "CT": "T"}.get(r["winner"])
            team = round_teams[(round_teams["round"] == rn) & (round_teams["side"] == loser)]["steamid"]
            d = deaths[(deaths["round"] == rn) & (deaths["tick"] <= off) & deaths["user_steamid"].isin(set(team))]
            if len(d):
                real = int(d["tick"].max())
        if real is None or real < off - delay - int(3 * tr):
            real = guess        # explosion / time out: the result is announced a fixed delay before respawn
        rounds.at[i, "end_tick"] = max(lo, min(real, off))
    return rounds

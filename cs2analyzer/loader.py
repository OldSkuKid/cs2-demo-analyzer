"""Phase 1: turn a .dem (or a zipped .dem, as Perfect World stores them) into DemoData."""
from __future__ import annotations

import os
import shutil
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

from .constants import DEFAULT_TICKRATE, EVENT_OTHER_PROPS, EVENT_PLAYER_PROPS, EVENTS, TICK_PROPS
from .model import DemoData
from .normalize import clean_name, detect_source, map_unique, norm_steamid, norm_team, normalize_event_df
from .rounds import build_rounds, infer_round_teams


INCOMPLETE_NOTE = "Demo file was incomplete (the download was cut off); only the part that downloaded was analysed."


class IncompleteDemo(ValueError):
    """The zip is cut off and too little of the demo could be recovered."""


def _salvage_zip(path: Path, target_dir: str) -> Path:
    """Recover the .dem from a zip whose download was cut off (no central directory at the end).

    Perfect World sometimes leaves such files behind. The first local file entry is decompressed as far as the data
    goes; demoparser2 can read a demo that simply stops early."""
    import struct
    import zlib
    with open(path, "rb") as fh:
        head = fh.read(30)
        if len(head) < 30 or head[:4] != b"PK\x03\x04":
            raise IncompleteDemo(f"{path.name} is not a zip file or demo")
        _, _, flag, method, _, _, _, _, _, nlen, elen = struct.unpack("<IHHHHHIIIHH", head)
        name = fh.read(nlen).decode("utf-8", "replace")
        fh.read(elen)
        if not name.lower().endswith(".dem") or method not in (0, 8):
            raise IncompleteDemo(f"{path.name} is incomplete and can't be recovered")
        target = Path(target_dir) / Path(name).name
        dz = zlib.decompressobj(-15) if method == 8 else None
        with open(target, "wb") as out:
            while chunk := fh.read(1 << 20):
                try:
                    out.write(dz.decompress(chunk) if dz else chunk)
                except zlib.error:
                    break
    if target.stat().st_size < 1 << 20:
        raise IncompleteDemo(f"{path.name} is incomplete (download cut off too early)")
    return target


@contextmanager
def demo_file(path: str | os.PathLike, info: dict | None = None):
    """Yield a path to a real .dem file. Extracts .zip archives to a temp dir.

    A zip whose download was cut off is recovered as far as possible; info["incomplete"] is then set."""
    path = Path(path)
    if path.suffix.lower() != ".zip":
        yield path
        return
    tmp = tempfile.mkdtemp(prefix="cs2a_")
    try:
        try:
            with zipfile.ZipFile(path) as zf:
                dems = [n for n in zf.namelist() if n.lower().endswith(".dem")]
                if not dems:
                    raise ValueError(f"{path.name} does not contain a .dem file")
                name = max(dems, key=lambda n: zf.getinfo(n).file_size)
                target = Path(tmp) / Path(name).name
                with zf.open(name) as src, open(target, "wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
        except zipfile.BadZipFile:
            target = _salvage_zip(path, tmp)
            if info is not None:
                info["incomplete"] = True
        yield target
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _parse_events(parser, wanted, warnings):
    try:
        available = set(parser.list_game_events())
    except Exception:  # pragma: no cover - parser specific
        available = set()
    # Events that never fired are simply absent (e.g. no defuse happened). Missing round events
    # are reconstructed in rounds.py and reported as notes there.
    names = [e for e in wanted if not available or e in available]
    out = {}
    try:
        for name, df in parser.parse_events(names, player=EVENT_PLAYER_PROPS, other=EVENT_OTHER_PROPS):
            out[name] = df
    except Exception as e:  # fall back to one-by-one so one bad event does not kill everything
        warnings.append(f"bulk event parse failed ({e}); parsing individually")
        for name in names:
            for kwargs in ({"player": EVENT_PLAYER_PROPS, "other": EVENT_OTHER_PROPS}, {}):
                try:
                    out[name] = parser.parse_event(name, **kwargs)
                    break
                except Exception:
                    continue
    return {k: normalize_event_df(v) for k, v in out.items()}


def _ticks_at(parser, props, ticks):
    if not len(ticks):
        return pd.DataFrame()
    df = parser.parse_ticks(props, ticks=[int(t) for t in ticks])
    if "steamid" in df.columns:
        df["steamid"] = map_unique(df["steamid"], norm_steamid)
    if "name" in df.columns:
        df["name"] = map_unique(df["name"], clean_name)
    return df


def load_demo(path, source: str | None = None, tickrate: float | None = None) -> DemoData:
    from demoparser2 import DemoParser  # imported lazily so tests run without it

    info: dict = {}
    with demo_file(path, info) as dem:
        parser = DemoParser(str(dem))
        header = dict(parser.parse_header())
        data = DemoData(header=header, tickrate=float(tickrate or DEFAULT_TICKRATE), demo_path=str(path))
        if info.get("incomplete"):
            data.notes.append(INCOMPLETE_NOTE)
        data.source = source or detect_source(header, str(path))
        data.events = _parse_events(parser, EVENTS, data.warnings)
        try:
            pl = parser.parse_player_info()
            pl["steamid"] = map_unique(pl["steamid"], norm_steamid)
            pl["name"] = map_unique(pl["name"], clean_name)
            data.players = pl[["steamid", "name"]].dropna().drop_duplicates("steamid").reset_index(drop=True)
        except Exception as e:
            data.warnings.append(f"player info unavailable: {e}")

        try:
            from .context import FRAME_EVERY, death_states, parse_ticks, place_grid, replay_frames, shot_states
            ticks = parse_ticks(parser, data.tickrate)
            if "player_death" in data.events:
                data.death_state = death_states(data.events["player_death"], ticks)
            if "weapon_fire" in data.events:
                data.shots = shot_states(data.events["weapon_fire"], ticks)
            frame_ticks = [int(t) for t in np.unique(ticks["tick"].to_numpy()) if t % FRAME_EVERY == 0]
            hud_df = None
            try:
                hud_df = _ticks_at(parser, ["armor_value", "has_helmet", "has_defuser", "balance", "inventory"], frame_ticks)
            except Exception:
                hud_df = None
            data.frames = replay_frames(ticks, hud_df=hud_df)
            data.place_grid = place_grid(ticks)
            try:
                from .aim import aim_tables
                fb = parser.parse_event("fire_bullets")
                spot_df = None
                try:
                    if fb is not None and len(fb):
                        bt = pd.to_numeric(fb["tick"], errors="coerce").dropna().to_numpy(dtype="int64")
                        if len(bt):
                            lo, hi = max(0, int(bt.min()) - 96), int(bt.max()) + 2
                            spot_ticks = np.arange(lo - (lo % 2), hi + 1, 2, dtype="int64").tolist()
                            spot_df = _ticks_at(parser, ["spotted"], spot_ticks)
                except Exception:
                    spot_df = None
                data.bullets, data.bursts = aim_tables(
                    fb, ticks, data.events.get("player_hurt"), data.events.get("player_death"),
                    data.tickrate, spotted=spot_df,
                )
            except Exception as e:
                data.warnings.append(f"aim analysis unavailable ({e})")
            del ticks
        except Exception as e:
            data.warnings.append(f"tick context unavailable ({e}); mistake detection and replay disabled")

        rounds = build_rounds(data)
        # sides at each freeze end, and team scores at each round end (for winner inference)
        try:
            t = _ticks_at(parser, ["team_num"], rounds["freeze_end_tick"].tolist())
            if not t.empty:
                tick_to_round = dict(zip(rounds["freeze_end_tick"], rounds["round"]))
                t["round"] = t["tick"].map(tick_to_round)
                t["side"] = t["team_num"].map(norm_team)
                data.round_teams = t.dropna(subset=["side", "steamid"])[["round", "steamid", "name", "side"]].reset_index(drop=True)
        except Exception as e:
            data.warnings.append(f"side detection from ticks failed ({e}); using event data")
        if data.round_teams is None or data.round_teams.empty:
            data.round_teams = infer_round_teams(data, rounds)
        if rounds["winner"].isna().any():
            try:
                s = _ticks_at(parser, ["team_rounds_total"], rounds["end_tick"].tolist())
                if not s.empty:
                    data.round_scores = s[["tick", "steamid", "team_rounds_total"]]
            except Exception as e:
                data.warnings.append(f"score lookup failed ({e}); round winners may be unknown")
        if data.players.empty and data.round_teams is not None:
            data.players = data.round_teams[["steamid", "name"]].drop_duplicates("steamid")
    return data


def extract_ticks(path, props=None, ticks=None, players=None) -> pd.DataFrame:
    """Raw tick-level data (Phase 1). Large: ~64 rows/s/player for a full demo."""
    from demoparser2 import DemoParser

    with demo_file(path) as dem:
        parser = DemoParser(str(dem))
        kwargs = {}
        if ticks is not None:
            kwargs["ticks"] = [int(t) for t in ticks]
        if players is not None:
            kwargs["players"] = [int(p) for p in players]
        df = parser.parse_ticks(props or TICK_PROPS, **kwargs)
    if "steamid" in df.columns:
        df["steamid"] = map_unique(df["steamid"], norm_steamid)
    return df

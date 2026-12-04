from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import pandas as pd

from .constants import DEFAULT_TICKRATE


@dataclass
class DemoData:
    """Everything the analysis layer needs, independent of the parser.

    events:      event name -> DataFrame (normalized columns, see normalize.py)
    players:     DataFrame[steamid, name]
    round_teams: DataFrame[round, steamid, name, side] ("T"/"CT"); optional, inferred if missing
    round_scores:DataFrame[tick, steamid, team_rounds_total] sampled at round ends; optional,
                 used to infer winners when round_end events are missing (Perfect World).
    """

    header: dict = field(default_factory=dict)
    events: dict = field(default_factory=dict)
    players: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["steamid", "name"]))
    tickrate: float = DEFAULT_TICKRATE
    source: str = "unknown"
    round_teams: Optional[pd.DataFrame] = None
    round_scores: Optional[pd.DataFrame] = None
    demo_path: Optional[str] = None
    warnings: list = field(default_factory=list)   # real problems
    notes: list = field(default_factory=list)      # how missing data was recovered (informational)
    death_state: Optional[pd.DataFrame] = None     # victim state one tick before each death (context.py)
    shots: Optional[pd.DataFrame] = None           # state at each gun shot
    frames: Optional[pd.DataFrame] = None          # 8 fps positions for the 2D replay (stored as parquet in cache)
    frames_path: Optional[str] = None
    bullets: Optional[pd.DataFrame] = None         # aimed gun bullets (aim.py)
    place_grid: Optional[dict] = None              # (x//64, y//64) -> callout name
    bursts: Optional[pd.DataFrame] = None          # engagements: sprays / taps at an enemy (aim.py)

    def event(self, name: str) -> pd.DataFrame:
        df = self.events.get(name)
        if df is None:
            return pd.DataFrame(columns=["tick"])
        return df

    def get_frames(self) -> Optional[pd.DataFrame]:
        if self.frames is None and self.frames_path:
            try:
                self.frames = pd.read_parquet(self.frames_path)
            except Exception:
                return None
        return self.frames

    @property
    def map_name(self) -> str:
        return self.header.get("map_name", "unknown")

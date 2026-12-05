"""Column / value normalization so different platforms' demos look the same."""
from __future__ import annotations

import math
import re
import unicodedata

import pandas as pd

# alternative column spellings seen across parser versions / platforms
COLUMN_ALIASES = {
    "userid_name": "user_name",
    "userid_steamid": "user_steamid",
    "victim_name": "user_name",
    "victim_steamid": "user_steamid",
    "player_name": "user_name",
    "player_steamid": "user_steamid",
    "user_last_place": "user_last_place_name",
    "attacker_last_place": "attacker_last_place_name",
}

SOURCE_PATTERNS = [
    ("perfectworld", ["完美", "perfect world", "perfectworld", "pwesports", "wmpvp"]),
    ("5e", ["5eplay", "5ewin", "5e对战", "5e平台"]),
    ("faceit", ["faceit"]),
    ("esea", ["esea"]),
    ("valve", ["valve", "official"]),
]


def map_unique(series, fn):
    """series.map(fn), calling fn once per distinct value (tick tables repeat the same few values millions of times)."""
    import numpy as np
    import pandas as pd
    codes, uniques = pd.factorize(series, use_na_sentinel=True)
    vals = np.empty(len(uniques) + 1, dtype=object)
    vals[:-1] = [fn(u) for u in uniques]
    vals[-1] = fn(None)
    return pd.Series(vals[codes], index=series.index, dtype=object)


def norm_steamid(v):
    if v is None:
        return None
    if isinstance(v, float):
        if math.isnan(v):
            return None
        v = int(v)
    s = str(v).strip()
    if s in ("", "0", "nan", "None", "<NA>"):
        return None
    if s.endswith(".0"):
        s = s[:-2]
    return s


def clean_name(v):
    """Strip invisible formatting characters (e.g. U+200E marks in names) and whitespace."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    s = "".join(ch for ch in str(v) if unicodedata.category(ch) != "Cf").strip()
    return s or None


def norm_team(v):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    s = str(v).strip().upper()
    if s.endswith(".0"):
        s = s[:-2]
    if s in ("2", "T", "TERRORIST", "TERRORISTS"):
        return "T"
    if s in ("3", "CT", "COUNTER-TERRORIST", "COUNTERTERRORIST", "CTS"):
        return "CT"
    return None


def norm_weapon(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    s = str(v).strip().lower()
    if s.startswith("weapon_"):
        s = s[len("weapon_"):]
    # Perfect World appends a skin/variant tag, e.g. "ak47_txz19" -> "ak47"
    return _SKIN_SUFFIX.sub("", s)


_SKIN_SUFFIX = re.compile(r"_[a-z]+\d+$")


def normalize_event_df(df: pd.DataFrame) -> pd.DataFrame:
    if df is None:
        return pd.DataFrame(columns=["tick"])
    df = df.copy()
    df = df.rename(columns={k: v for k, v in COLUMN_ALIASES.items() if k in df.columns and v not in df.columns})
    if "tick" not in df.columns:
        df["tick"] = pd.Series(dtype="int64")
    df = df[pd.to_numeric(df["tick"], errors="coerce").notna()]
    df["tick"] = pd.to_numeric(df["tick"]).astype("int64")
    for col in [c for c in df.columns if c.endswith("_steamid")]:
        df[col] = map_unique(df[col], norm_steamid)
    for col in [c for c in df.columns if c.endswith("_team_num")]:
        df[col.replace("_team_num", "_side")] = df[col].map(norm_team)
    for col in [c for c in df.columns if c.endswith("_name") and not c.endswith("place_name")]:
        df[col] = map_unique(df[col], clean_name)
    if "weapon" in df.columns:
        df["weapon_raw"] = df["weapon"]
        df["weapon"] = df["weapon"].map(norm_weapon)
    if "winner" in df.columns:
        df["winner"] = df["winner"].map(norm_team)
    if "is_warmup_period" in df.columns:
        warm = df["is_warmup_period"].astype("boolean").fillna(False).astype(bool)
        df = df[~warm]
    return df.sort_values("tick", kind="stable").reset_index(drop=True)


def detect_source(header: dict, demo_path: str | None = None) -> str:
    hay = " ".join(str(header.get(k, "")) for k in ("server_name", "client_name", "game_directory")).lower()
    if demo_path:
        hay += " " + str(demo_path).lower()
    for name, pats in SOURCE_PATTERNS:
        if any(p in hay for p in pats):
            return name
    return "unknown"

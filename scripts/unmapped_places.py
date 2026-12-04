"""List place names in your history that have no readable callout yet, per map, most visited first.

    python scripts/unmapped_places.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cs2analyzer import callouts, history  # noqa: E402


def main():
    db = history.DB()
    pl = db.q("SELECT map, place, COUNT(*) n FROM positions WHERE place IS NOT NULL GROUP BY 1, 2 ORDER BY 1, 3 DESC")
    for m, g in pl.groupby("map"):
        missing = [f"{p} ({n})" for p, n in zip(g["place"], g["n"]) if callouts.name(m, p) == p]
        print(f"{m}: {', '.join(missing) if missing else 'all mapped'}")


if __name__ == "__main__":
    main()

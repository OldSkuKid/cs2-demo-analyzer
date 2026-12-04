"""Print the release notes for a version from CHANGELOG.md (used by the release workflow).

    python scripts/release_notes.py v1.3.0

Fails if the tag does not match the app version, so a release can't ship the wrong code.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def app_version() -> str:
    return re.search(r'__version__ = "([^"]+)"', (ROOT / "cs2analyzer" / "__init__.py").read_text(encoding="utf-8"))[1]


def main(tag: str):
    v = app_version()
    if tag and tag.lstrip("v") != v:
        sys.exit(f"tag {tag} does not match the app version {v}")
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"^## \[{re.escape(v)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.S | re.M)
    if not m:
        sys.exit(f"CHANGELOG.md has no section for {v}")
    print(f"**Download:** `cs2-demo-analyzer-v{v}.zip` below. Unzip it and double-click `start.bat` (needs Python 3.11+). "
          "Your history and settings in `%USERPROFILE%\\.cs2analyzer` carry over from earlier versions; "
          "demos are re-parsed once in the background.\n")
    print(m.group(1).strip())
    print(f"\nFull changelog: [CHANGELOG.md](https://github.com/OldSkuKid/cs2-demo-analyzer/blob/v{v}/CHANGELOG.md)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")

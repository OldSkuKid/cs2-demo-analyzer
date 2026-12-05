"""Set the app version everywhere it appears.

    python scripts/bump_version.py 1.4.0

The version lives in cs2analyzer/__init__.py (pyproject.toml reads it from there). This script also updates
frontend/package.json and adds an empty section for the new version at the top of CHANGELOG.md.
Versions follow semantic versioning: MAJOR.MINOR.PATCH
  PATCH  bug fixes only
  MINOR  new features or changed analysis. Also bump ANALYSIS_VERSION in cs2analyzer/__init__.py when stored analysis output changes (that re-analyzes every match once; parsed demos are reused).
  MAJOR  breaking changes (for example a history DB that can't be migrated)
"""
from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(v: str):
    if not re.fullmatch(r"\d+\.\d+\.\d+", v):
        sys.exit("version must look like 1.4.0")
    init = ROOT / "cs2analyzer" / "__init__.py"
    init.write_text(re.sub(r'__version__ = "[^"]+"', f'__version__ = "{v}"', init.read_text(encoding="utf-8")), encoding="utf-8")
    pkg = ROOT / "frontend" / "package.json"
    data = json.loads(pkg.read_text(encoding="utf-8"))
    data["version"] = v
    pkg.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    cl = ROOT / "CHANGELOG.md"
    text = cl.read_text(encoding="utf-8")
    if f"## [{v}]" not in text:
        head = f"## [{v}] - {datetime.date.today().isoformat()}\n\n- \n\n"
        i = text.index("## [")
        cl.write_text(text[:i] + head + text[i:], encoding="utf-8")
    print(f"version set to {v}; fill in CHANGELOG.md, rebuild the frontend, commit and merge to main; the Release workflow publishes v{v}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")

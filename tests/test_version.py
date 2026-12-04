import json
import re
from pathlib import Path

from cs2analyzer import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_semver_and_in_sync():
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)
    assert json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))["version"] == __version__
    assert f"## [{__version__}]" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert 'dynamic = ["version"]' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")

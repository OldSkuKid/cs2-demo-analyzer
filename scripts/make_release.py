"""Build the release zip for the current version from the committed tree.

    python scripts/make_release.py          -> dist/cs2-demo-analyzer-v1.3.0.zip

The zip holds exactly what is committed (git archive), inside a folder named cs2-demo-analyzer-v1.3.0, so users can
keep several versions side by side. Commit everything (including the built frontend in cs2analyzer/web) first.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_notes import app_version  # noqa: E402  (no app dependencies needed)


def main():
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    if dirty:
        sys.exit("commit your changes first:\n" + dirty)
    name = f"cs2-demo-analyzer-v{app_version()}"
    out = ROOT / "dist" / f"{name}.zip"
    out.parent.mkdir(exist_ok=True)
    subprocess.run(["git", "archive", "--format=zip", f"--prefix={name}/", "-o", str(out), "HEAD"], cwd=ROOT, check=True)
    print(out)


if __name__ == "__main__":
    main()

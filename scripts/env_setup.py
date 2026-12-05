"""Environment helper used by start.bat (stdlib + pip only, runs inside the app's Python environment).

  python scripts/env_setup.py check   -> prints the requirements that are missing or too old, one per line
                                         (exit 0 = everything installed, 1 = something to install, 2 = Python too old)
  python scripts/env_setup.py adopt   -> copies installed packages from an older version's .venv (this folder or a
                                         sibling folder) into this environment, so an upgrade needs no download

Requirements are read from pyproject.toml, so start.bat only installs what is actually missing or outdated.
"""
from __future__ import annotations

import re
import shutil
import sys
from importlib import metadata
from pathlib import Path

APP = Path(__file__).resolve().parent.parent

try:  # pip ships packaging; good enough for ">=x.y" style specifiers
    from pip._vendor.packaging.requirements import Requirement
    from pip._vendor.packaging.version import Version
except Exception:  # pragma: no cover - pip always present in a venv
    Requirement = Version = None


def requirements() -> list[str]:
    text = (APP / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r"^dependencies\s*=\s*\[(.*?)\]", text, re.S | re.M)
    return re.findall(r'"([^"]+)"', m.group(1)) if m else []


def python_ok() -> bool:
    text = (APP / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'requires-python\s*=\s*">=\s*(\d+)\.(\d+)"', text)
    return not m or sys.version_info[:2] >= (int(m.group(1)), int(m.group(2)))


def missing(reqs: list[str] | None = None) -> list[str]:
    out = []
    for spec in reqs if reqs is not None else requirements():
        name = re.split(r"[<>=!~\[; ]", spec, maxsplit=1)[0]
        try:
            have = metadata.version(name)
        except metadata.PackageNotFoundError:
            out.append(spec)
            continue
        if Requirement is not None:
            try:
                if not Requirement(spec).specifier.contains(Version(have), prereleases=True):
                    out.append(spec)
            except Exception:
                pass
    return out


def _venv_version(venv: Path) -> str | None:
    cfg = venv / "pyvenv.cfg"
    if not cfg.exists():
        return None
    m = re.search(r"^version(?:_info)?\s*=\s*(\d+\.\d+)", cfg.read_text(encoding="utf-8", errors="ignore"), re.M)
    return m.group(1) if m else None


def _site_packages(venv: Path) -> Path | None:
    for p in (venv / "Lib" / "site-packages", *sorted((venv / "lib").glob("python*/site-packages"))):
        if p.is_dir():
            return p
    return None


SKIP = re.compile(r"^(pip|setuptools|wheel|_distutils_hack|distutils-precedence\.pth|__editable__.*|cs2[_-]demo[_-]analyzer.*|cs2analyzer.*|__pycache__)", re.I)


def candidates() -> list[Path]:
    found = [APP / ".venv"]
    try:
        found += sorted(d / ".venv" for d in APP.parent.iterdir() if d.is_dir() and d != APP)
    except OSError:
        pass
    me = Path(sys.prefix).resolve()
    return [v for v in found if v.is_dir() and v.resolve() != me]


def adopt() -> int:
    want = f"{sys.version_info[0]}.{sys.version_info[1]}"
    target = _site_packages(Path(sys.prefix))
    if target is None:
        return 1
    best = None
    for venv in candidates():
        sp = _site_packages(venv)
        if sp is None or _venv_version(venv) != want:
            continue
        n = sum(1 for spec in requirements()
                if any(sp.glob(re.split(r"[<>=!~\[; ]", spec, maxsplit=1)[0].replace("-", "_") + "-*.dist-info")))
        if n and (best is None or n > best[0]):
            best = (n, venv, sp)
    if best is None:
        print("No older installation with the same Python version found.")
        return 1
    _, venv, sp = best
    print(f"Reusing packages from the older installation in {venv} ...")
    copied = 0
    for item in sp.iterdir():
        if SKIP.match(item.name) or (target / item.name).exists():
            continue
        try:
            (shutil.copytree if item.is_dir() else shutil.copy2)(item, target / item.name)
            copied += 1
        except OSError as e:
            print(f"  skipped {item.name}: {e}")
    print(f"  copied {copied} items")
    return 0


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "check"
    if cmd == "check":
        if not python_ok():
            print("PYTHON_TOO_OLD")
            return 2
        todo = missing()
        for spec in todo:
            print(spec)
        return 1 if todo else 0
    if cmd == "adopt":
        return adopt()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))

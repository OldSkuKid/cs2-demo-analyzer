import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("env_setup", Path(__file__).resolve().parent.parent / "scripts" / "env_setup.py")
env_setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(env_setup)


def test_requirements_parsed_from_pyproject():
    reqs = env_setup.requirements()
    assert any(r.startswith("demoparser2") for r in reqs)
    assert any(r.startswith("duckdb") for r in reqs)


def test_missing_reports_only_absent_or_outdated():
    assert env_setup.missing(["pytest>=1"]) == []
    assert env_setup.missing(["pytest>=999"]) == ["pytest>=999"]
    assert env_setup.missing(["surely-not-installed-pkg>=1"]) == ["surely-not-installed-pkg>=1"]

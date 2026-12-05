import json
import tempfile
from collections import OrderedDict
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from cs2analyzer import history

_BOOT_DIR = tempfile.TemporaryDirectory(prefix="cs2a_api17_boot_")
with patch.object(history, "DB_PATH", history.Path(_BOOT_DIR.name) / "boot.duckdb"):
    from cs2analyzer import server

from synthetic import Builder  # noqa: E402


@pytest.fixture()
def api17_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CS2A_HOME", str(tmp_path))
    test_db = history.connect(tmp_path / "history.duckdb")
    monkeypatch.setattr(server.history, "DB_PATH", tmp_path / "history.duckdb")
    monkeypatch.setattr(server, "db", test_db)
    monkeypatch.setattr(server, "importer", server.Importer(test_db))
    monkeypatch.setattr(server, "_reports", OrderedDict())
    monkeypatch.setattr(server, "_cache", OrderedDict())

    for fname, won in [("a1_0.zip", True), ("a2_0.zip", False)]:
        b = Builder(n_rounds=4)
        for r in range(1, 5):
            if won:
                b.kill(r, 20.0, "1", "6", place="House")
                b.win(r, "T")
            else:
                b.kill(r, 12.0, "6", "1", place="House")
                b.win(r, "CT")
        data = b.build()
        data.header["map_name"] = "de_ancient"
        fr = []
        for r in range(1, 5):
            tk = ((b.tick(r, 3) + 63) // 64) * 64
            for sid in ("1", "2", "6", "7"):
                fr.append({"tick": tk, "steamid": sid, "X": 100.0, "Y": 100.0, "Z": 0.0, "yaw": 0.0,
                           "health": 100, "is_alive": True, "weapon": "ak47", "team_num": 2 if sid in ("1", "2") else 3,
                           "current_equip_value": 4500})
        data.frames = pd.DataFrame(fr)
        dp = tmp_path / fname
        dp.write_bytes(b"x")
        history.save_match(test_db, str(dp), data)

    yield TestClient(server.app), test_db


def test_v17_ratings_coach_missions_and_masked_ai_key(api17_env):
    c, _ = api17_env

    # Save API key via /api/settings -> /api/state must mask key and report ai_has_key=True
    r_set = c.post("/api/settings", json={"my_steamid": "1", "ai_provider": "openai_compat", "ai_api_key": "sk-secret-123"})
    assert r_set.status_code == 200
    st = r_set.json()
    assert "ai_api_key" not in st["settings"]
    assert st["settings"]["ai_has_key"] is True

    # Ratings & Coach endpoints
    rat = c.get("/api/ratings/1")
    assert rat.status_code == 200
    assert rat.json()["rating_3"] is not None and len(rat.json()["pillars"]) == 5

    ch = c.get("/api/coach/1")
    assert ch.status_code == 200 and ch.json()["matches"] == 2

    cs = c.get("/api/coach/1/map/de_ancient")
    assert cs.status_code == 200 and cs.json()["matches"] == 2

    dos = c.get("/api/coach/1/dossier?lang=en")
    assert dos.status_code == 200 and "Archetype" in dos.json()["markdown"]

    # Missions POST & PATCH
    m_post = c.post("/api/missions/1", json={
        "metric_key": "early_t", "title": "Reduce T early deaths", "title_zh": "降低 T 開局早死",
        "baseline_val": 40.0, "target_val": 20.0, "direction": "lower", "unit": "%", "target_matches": 5,
    })
    assert m_post.status_code == 200
    mid = m_post.json()["missions"][0]["id"]
    assert len(m_post.json()["missions"][0]["checks"]) == 2

    m_patch = c.patch(f"/api/missions/{mid}", json={"status": "graduated"})
    assert m_patch.status_code == 200

    # AI Coach ask: mocked response when configured, 400 when off
    class _FakeResp:
        def read(self):
            return json.dumps({"choices": [{"message": {"content": "Check House timings."}}]}).encode("utf-8")
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    with patch("urllib.request.urlopen", return_value=_FakeResp()):
        ask_ok = c.post("/api/coach/1/ask", json={"question": "Any tip?"})
        assert ask_ok.status_code == 200 and "House" in ask_ok.json()["answer"]

    c.post("/api/settings", json={"ai_provider": "off", "clear_ai_key": True})
    assert c.get("/api/state").json()["settings"]["ai_has_key"] is False
    ask_off = c.post("/api/coach/1/ask", json={"question": "Any tip?"})
    assert ask_off.status_code == 400

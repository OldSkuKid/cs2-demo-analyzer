import tempfile
from collections import OrderedDict
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from cs2analyzer import callouts, history, library

# Prevent module-level import of cs2analyzer.server from touching Billy's real ~/.cs2analyzer DB
_BOOT_DIR = tempfile.TemporaryDirectory(prefix="cs2a_api_boot_")
with patch.object(history, "DB_PATH", history.Path(_BOOT_DIR.name) / "boot.duckdb"):
    from cs2analyzer import server

from synthetic import Builder  # noqa: E402


@pytest.fixture()
def api_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CS2A_HOME", str(tmp_path))
    monkeypatch.setattr(callouts, "_overrides", None)
    test_db = history.connect(tmp_path / "history.duckdb")
    monkeypatch.setattr(server.history, "DB_PATH", tmp_path / "history.duckdb")
    monkeypatch.setattr(server, "db", test_db)
    monkeypatch.setattr(server, "importer", server.Importer(test_db))
    monkeypatch.setattr(server, "_reports", OrderedDict())
    monkeypatch.setattr(server, "_cache", OrderedDict())

    # Build a synthetic demo with HUD replay frames & smoke expiry for replay/utility tests
    b = Builder(n_rounds=3)
    b.kill(1, 12.0, "1", "6", place="House")
    b.kill(1, 20.0, "7", "1", place="Middle")
    b.nade(1, 6.0, "1", "smokegrenade")
    b.plant(1, 30.0, "2")
    b.win(1, "T")
    b.win(2, "T")
    b.win(3, "CT")
    data = b.build()
    data.header["map_name"] = "de_ancient"
    data.events["smokegrenade_detonate"] = pd.DataFrame([
        {"tick": b.tick(1, 7.0), "user_steamid": "1", "user_name": "alice", "x": 100.0, "y": 150.0, "entityid": 55, "is_warmup_period": False},
    ])
    data.events["smokegrenade_expired"] = pd.DataFrame([
        {"tick": b.tick(1, 25.0), "entityid": 55, "is_warmup_period": False},
    ])
    frames = []
    for s in (0.0, 5.0, 12.0, 18.0):
        t = ((b.tick(1, s) + 63) // 64) * 64
        for sid in ("1", "2", "6", "7"):
            tm = 2 if sid in ("1", "2") else 3
            frames.append({
                "tick": t, "steamid": sid, "X": 100.0, "Y": 150.0, "Z": 0.0, "yaw": 90.0,
                "health": 85 if t >= b.tick(1, 12.0) and sid == "1" else 100,
                "is_alive": not (t >= b.tick(1, 12.0) and sid == "6"),
                "weapon": "ak47", "team_num": tm, "speed": 0.0, "ducking": False, "is_scoped": False,
                "is_airborne": False, "armor": 100, "helmet": True, "defuser": sid == "6",
                "balance": 3400, "flash_duration": 1.2 if sid == "6" else 0.0,
                "util": "SFH" + ("C" if sid == "2" else ""),
            })
    data.frames = pd.DataFrame(frames)

    demo_path = tmp_path / "9001001_0.zip"
    demo_path.write_bytes(b"placeholder")
    mid = history.save_match(test_db, str(demo_path), data)

    # Seed _prepared LRU cache so replay() reads synthetic frames instead of unzipping placeholder bytes
    from cs2analyzer.analysis import prepare
    server._cache[str(demo_path)] = (data, prepare(data))

    yield TestClient(server.app), mid, test_db
    monkeypatch.setattr(callouts, "_overrides", None)


def test_v16_endpoints_and_replay_hud(api_env):
    c, mid, _ = api_env

    # Settings & SteamID picker state
    r = c.post("/api/settings", json={"my_steamid": "1", "lang": "zh"})
    assert r.status_code == 200
    st = r.json()
    assert st["me"] == "1" and st["me_name"] == "alice"

    # Analytics endpoints
    for ep in (f"/api/utility/1", f"/api/synergy/1", f"/api/economy/1"):
        resp = c.get(ep)
        assert resp.status_code == 200, ep
        assert resp.json()["matches"] == 1

    # Match report: cached, includes wpa + utility, and missing player falls back gracefully
    rm = c.get(f"/api/match/{mid}?player=1")
    assert rm.status_code == 200
    body = rm.json()
    assert "wpa" in body["scoreboard"][0]
    assert body["utility"]["total"] == 1

    rm_missing = c.get(f"/api/match/{mid}?player=unknown_player_xyz")
    assert rm_missing.status_code == 200
    assert rm_missing.json()["player_focus"] is None

    # Live callout rename invalidates match cache
    rn = c.post("/api/maps/de_ancient/places/House", json={"zh": "測試小屋"})
    assert rn.status_code == 200
    assert rn.json()["callouts"]["House"]["zh"] == "測試小屋"
    assert len(server._reports) == 0

    # 14-field Replay tracks (including z + speed) + exact smoke expiry + killfeed places
    rr = c.get(f"/api/match/{mid}/replay/1")
    assert rr.status_code == 200
    rbody = rr.json()
    sample = next(f for f in rbody["tracks"]["1"] if f is not None)
    assert len(sample) == 14
    assert sample[6] == 100 and sample[7] is True and sample[8] is False and sample[9] == 3400 and "S" in sample[11]
    assert isinstance(sample[12], (int, float)) and isinstance(sample[13], (int, float))
    assert "has_lower" in rbody["meta"]
    assert rbody["nades"] and abs(rbody["nades"][0]["until"] - 25.0) < 0.05
    assert rbody["kills"][0]["victim_place"] == "House"

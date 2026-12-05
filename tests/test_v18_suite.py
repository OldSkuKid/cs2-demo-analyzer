import tempfile
from collections import OrderedDict
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from cs2analyzer import aim, callouts, economy, history, ratings

# Guard module-level cs2analyzer.server import from touching real ~/.cs2analyzer DB
_BOOT_DIR = tempfile.TemporaryDirectory(prefix="cs2a_v18_boot_")
with patch.object(history, "DB_PATH", history.Path(_BOOT_DIR.name) / "boot.duckdb"):
    from cs2analyzer import server

from synthetic import Builder  # noqa: E402


@pytest.fixture()
def v18_env(tmp_path, monkeypatch):
    monkeypatch.setenv("CS2A_HOME", str(tmp_path))
    monkeypatch.setattr(callouts, "_overrides", None)
    test_db = history.connect(tmp_path / "history.duckdb")
    monkeypatch.setattr(server.history, "DB_PATH", tmp_path / "history.duckdb")
    monkeypatch.setattr(server, "db", test_db)
    monkeypatch.setattr(server, "importer", server.Importer(test_db))
    server._reports = OrderedDict()
    server._cache = OrderedDict()
    server._api_cache = OrderedDict()

    b = Builder(n_rounds=3)
    # Round 1: pistol + smoke throw with coordinates + unused utility on death for alice ("1")
    b.nade(1, 5.0, "1", "smokegrenade")
    b.kill(1, 14.0, "6", "1", place="Outside")
    b.win(1, "CT")

    # Round 2: T force (bad_force_t) vs CT full + plant + CT 1v2 retake clutch won by "6"
    b.kill(2, 9.0, "10", "3")
    b.kill(2, 10.0, "10", "4")
    b.kill(2, 11.0, "10", "5")
    b.plant(2, 20.0, "1", place="BombsiteA")
    # Kill 4 CTs so "6" is 1v2 post-plant after teammate "10" dies at 22s, and "6" wins!
    b.kill(2, 12.0, "1", "7")
    b.kill(2, 13.0, "1", "8")
    b.kill(2, 14.0, "1", "9")
    b.kill(2, 22.0, "2", "10")
    b.kill(2, 28.0, "6", "1")
    b.kill(2, 32.0, "6", "2")
    b.win(2, "CT")

    # Round 3: full vs full, T win
    b.kill(3, 18.0, "1", "6")
    b.win(3, "T")

    data = b.build()
    data.header["map_name"] = "de_nuke"
    data.events["smokegrenade_detonate"] = pd.DataFrame([
        {"tick": b.tick(1, 7.0), "user_steamid": "1", "user_name": "alice", "x": 620.0, "y": -410.0, "entityid": 99, "is_warmup_period": False},
    ])
    data.events["smokegrenade_expired"] = pd.DataFrame([
        {"tick": b.tick(1, 25.0), "entityid": 99, "is_warmup_period": False},
    ])

    frames = []
    # Movement + equipment frames for rounds 1..3 (4.75s -> 5.0s gives dt_s=0.25s, dxy=60, spd=240 >= 150)
    for rn, t_eq, ct_eq in ((1, 800, 800), (2, 2400, 4800), (3, 4700, 4900)):
        for sec, dx in ((3.0, 0.0), (4.75, 160.0), (5.0, 220.0)):
            tk = b.tick(rn, sec)
            for sid in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10"):
                is_t = sid in {"1", "2", "3", "4", "5"}
                frames.append({
                    "tick": tk,
                    "steamid": sid,
                    "X": (300.0 + dx) if sid == "1" else 500.0,
                    "Y": 150.0,
                    "Z": -550.0 if sid == "6" else 10.0,
                    "yaw": 90.0,
                    "health": 100,
                    "is_alive": True,
                    "weapon": "ak47" if is_t else "m4a1_silencer",
                    "team_num": 2 if is_t else 3,
                    "speed": 220.0 if (sec == 5.0 and sid == "1") else 0.0,
                    "ducking": False,
                    "is_scoped": False,
                    "is_airborne": False,
                    "armor": 100,
                    "helmet": True,
                    "defuser": not is_t,
                    "balance": 1200,
                    "flash_duration": 0.0,
                    "util": "SM" if (rn == 1 and sid == "1") else "",
                    "current_equip_value": t_eq if is_t else ct_eq,
                })
    # Keep "1" alive with SM right before her round 1 death at 14.0s
    frames.append({
        "tick": b.tick(1, 13.5), "steamid": "1", "X": 420.0, "Y": 150.0, "Z": 10.0, "yaw": 90.0,
        "health": 100, "is_alive": True, "weapon": "glock", "team_num": 2, "speed": 0.0,
        "ducking": False, "is_scoped": False, "is_airborne": False, "armor": 100, "helmet": True,
        "defuser": False, "balance": 200, "flash_duration": 0.0, "util": "SM", "current_equip_value": 800,
    })
    data.frames = pd.DataFrame(frames)

    demo_path = tmp_path / "9001800_0.zip"
    demo_path.write_bytes(b"placeholder")
    mid = history.save_match(test_db, str(demo_path), data)

    from cs2analyzer.analysis import prepare
    server._cache[str(demo_path)] = (data, prepare(data))

    yield TestClient(server.app), mid, test_db
    monkeypatch.setattr(callouts, "_overrides", None)


def test_v18_schema_economy_clutches_trajectories_digest(v18_env):
    c, mid, test_db = v18_env

    # Schema version must be 5
    ver = test_db.q("SELECT v FROM meta WHERE k = 'schema'")["v"][0]
    assert ver == history.SCHEMA_VERSION

    # Match report: economy_timeline & bad_force_t & unused_util_avg
    rm = c.get(f"/api/match/{mid}?player=1")
    assert rm.status_code == 200
    body = rm.json()
    tl = body["economy_timeline"]
    assert len(tl) == 3
    r2 = next(x for x in tl if x["round"] == 2)
    assert r2["t_buy"] == "force" and r2["ct_buy"] == "full" and r2["bad_force_t"] is True
    alice_row = next(r for r in body["scoreboard"] if r["steamid"] == "1")
    assert alice_row["unused_util_avg"] == 800  # S (300) + M (500) left unthrown on death

    # Utility trajectories include throw_x / throw_y from alice's live frame near t=5.0
    ut = c.get("/api/utility/1")
    assert ut.status_code == 200
    trajs = ut.json()["trajectories"]
    assert len(trajs) == 1
    assert trajs[0]["throw_x"] == 520.0 and trajs[0]["throw_y"] == 150.0
    assert trajs[0]["x"] == 620.0 and trajs[0]["y"] == -410.0

    # Clutch anatomy for "6" (1v2 CT post-plant retake in Round 2)
    ec = c.get("/api/economy/6")
    assert ec.status_code == 200
    ca = ec.json()["clutch_anatomy"]
    assert ca["attempts"] >= 1 and ca["won"] >= 1
    assert any(x["key"] == "1v2" for x in ca["by_vs"])
    assert any(x["key"] == "ct_retake" for x in ca["by_context"])

    # Ratings benchmarks for Target Rank PK
    rt = c.get("/api/ratings/1")
    assert rt.status_code == 200
    bm = rt.json()["benchmarks"]
    assert set(bm) >= {"pw_b", "pw_a", "pw_s"}

    # Digest endpoint MUST NOT be swallowed by SPA catch-all and returns JSON digest
    dg = c.get("/api/digest/1")
    assert dg.status_code == 200
    assert dg.headers["content-type"].startswith("application/json")
    djb = dg.json()
    assert djb["match"]["match_id"] == mid and djb["match"]["map"] == "de_nuke"

    # Replay 14-field tracks include z (-550 for player "6") & speed (~220 for player "1"), plus de_nuke lower_z
    rp = c.get(f"/api/match/{mid}/replay/1")
    assert rp.status_code == 200
    rpd = rp.json()
    assert rpd["meta"]["lower_z"] == -495
    f1 = [f for f in rpd["tracks"]["1"] if f is not None]
    f6 = [f for f in rpd["tracks"]["6"] if f is not None]
    assert len(f1[0]) == 14
    assert any(f[13] >= 150 for f in f1)
    assert any(f[12] <= -495 for f in f6)


def test_v18_gzip_cache_singleflight_and_slim_death_points(v18_env, monkeypatch):
    c, mid, test_db = v18_env

    # 1. GZipMiddleware compresses responses >= 1 KB when requested
    ov_gz = c.get("/api/overview/1", headers={"Accept-Encoding": "gzip"})
    assert ov_gz.status_code == 200
    assert ov_gz.headers.get("content-encoding") == "gzip"
    ov = ov_gz.json()
    if ov["death_points"]:
        assert set(ov["death_points"][0]) == {"map", "side", "x", "y", "killer_x", "killer_y"}

    # 2. Backend _api_cache shares player_ratings between /api/ratings and /api/coach
    calls = 0
    orig_pr = ratings.player_ratings

    def counted_pr(*a, **kw):
        nonlocal calls
        calls += 1
        return orig_pr(*a, **kw)

    monkeypatch.setattr(ratings, "player_ratings", counted_pr)
    with server._api_cache_lock:
        server._api_cache.clear()

    r1 = c.get("/api/ratings/1")
    assert r1.status_code == 200
    c1 = c.get("/api/coach/1")
    assert c1.status_code == 200
    assert calls == 1  # /api/coach reused cached ratings without calling player_ratings again

    # Repeat call hits cache directly
    c2 = c.get("/api/coach/1")
    assert c2.status_code == 200
    assert calls == 1

    # Mutation (POST /api/missions) increments db.version -> invalidates /api/coach cache
    v_before = test_db.version
    mp = c.post("/api/missions/1", json={
        "metric_key": "early_t", "title": "Fix early deaths", "title_zh": "修正早死",
        "baseline_val": 40.0, "target_val": 20.0, "direction": "lower", "unit": "%",
    })
    assert mp.status_code == 200
    assert test_db.version > v_before
    c3 = c.get("/api/coach/1")
    assert c3.status_code == 200
    assert len(c3.json()["missions"]) == 1

    # Callout rename explicitly clears _api_cache
    rn = c.post("/api/maps/de_nuke/places/Outside", json={"zh": "外場測試"})
    assert rn.status_code == 200
    assert len(server._api_cache) == 0


def test_v18_recoil_drift_summary():
    # Build >= 15 bullets across idx 1..10 on ak47 to verify median h_off / v_off drift curve + bilingual msg
    bullets = []
    for burst_id in range(1, 5):
        for idx_n in range(1, 11):
            # Simulate bullets 4..8 pulling down too low (v_off = 38)
            v = 60.0 if idx_n <= 3 else (38.0 if idx_n <= 8 else 52.0)
            bullets.append({
                "round": 1, "steamid": "1", "weapon": "ak47", "wclass": "rifle",
                "burst": burst_id, "idx": idx_n, "dist": 600.0,
                "h_off": float(idx_n - 1), "v_off": v,
                "hit": idx_n <= 4, "hitgroup": "head" if idx_n == 1 else "chest",
                "speed_ratio": 0.1, "moving": False, "airborne": False, "ducking": False,
            })
    bursts = [{
        "round": 1, "t": 15.0, "steamid": "1", "weapon": "ak47", "wclass": "rifle",
        "burst": b_id, "target": "6", "dist": 600.0, "shots": 10, "hits": 4,
        "first_hit_n": 1, "killed": True, "shots_to_kill": 4, "hs_kill": False, "died": False,
        "first_speed_ratio": 0.1, "first_moving": False, "first_airborne": False,
        "spray_moving": 0.0, "crouch_spray": False, "stop_ms": 140.0, "peek": "counter",
        "reversals": 0, "pre_max_ratio": 0.5, "pre_path": 20.0,
        "ttd_ms": 310.0, "pre_aim_deg": 4.2, "first_err_deg": 1.1,
    } for b_id in range(1, 5)]

    s = aim._summary(pd.DataFrame(bullets), pd.DataFrame(bursts), rounds=1)
    rd = s["recoil_drift"]
    assert len(rd) == 1
    assert rd[0]["weapon"] == "ak47"
    assert len(rd[0]["points"]) == 10
    assert rd[0]["summary_en"] and rd[0]["summary_zh"]

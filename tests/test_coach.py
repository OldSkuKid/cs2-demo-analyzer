import json
from unittest.mock import patch

import pandas as pd

from cs2analyzer import audit, coach, history
from cs2analyzer.context import PLACE_CELL
from synthetic import Builder


def _seed_coach_history(db, tmp_path):
    # 2 wins (disciplined, stopped shots) + 2 losses (greed re-peeks, long crouch-sprays, loss-streak tilt)
    for idx, (fname, res_win, same_day) in enumerate([
        ("w1_0.zip", True, True),
        ("w2_0.zip", True, True),
        ("l1_0.zip", False, True),
        ("l2_0.zip", False, False),
    ]):
        b = Builder(n_rounds=6, swap_at=3)
        for r in range(1, 7):
            if res_win:
                b.kill(r, 25.0, "1", "6", place="Middle")
                b.nade(r, 12.0, "1", "flashbang")
                b.win(r, b.side_of(r, "1"))
            else:
                if r <= 3:
                    # Greed re-peek: kill at 14s, then die untraded <=5s at 17s
                    b.kill(r, 14.0, "1", "6", place="House")
                    b.kill(r, 17.5, "7", "1", place="House")
                else:
                    # Loss-streak early deaths at <=15s
                    b.kill(r, 12.0, "7", "1", place="House")
                b.win(r, "CT" if b.side_of(r, "1") == "T" else "T")
        data = b.build()
        data.header["map_name"] = "de_ancient"

        # Frames aligned to 64 ticks + place_grid
        fr = []
        for r in range(1, 7):
            for t_s in (3, 14, 18, 22):
                tk = ((b.tick(r, t_s) + 63) // 64) * 64
                for sid in ("1", "2", "6", "7"):
                    tm = 2 if b.side_of(r, sid) == "T" else 3
                    fr.append({
                        "tick": tk, "steamid": sid, "X": 200.0, "Y": 300.0, "Z": 0.0, "yaw": 0.0,
                        "health": 100, "is_alive": True, "weapon": "ak47", "team_num": tm,
                        "current_equip_value": 4400,
                    })
        data.frames = pd.DataFrame(fr)
        data.place_grid = {(int(200 // PLACE_CELL), int(300 // PLACE_CELL)): "House"}

        p = tmp_path / fname
        p.write_bytes(b"x")
        mid = history.save_match(db, str(p), data)

        # Insert realistic bursts covering close vs long crouch-sprays & TTD
        burst_rows = []
        for k in range(8):
            # Close range (<512u) crouch sprays WIN in wins
            burst_rows.append({
                "match_id": mid, "map": "de_ancient", "round": (k % 6) + 1, "t": 20.0 + k,
                "steamid": "1", "weapon": "ak47", "wclass": "rifle", "burst": k + 1, "target": "6",
                "dist": 350.0, "shots": 4, "hits": 3, "first_hit_n": 1, "killed": True, "shots_to_kill": 3,
                "hs_kill": True, "died": False, "first_speed_ratio": 0.1, "first_moving": False,
                "first_airborne": False, "spray_moving": 0.0, "crouch_spray": True, "stop_ms": 120.0,
                "peek": "counter", "reversals": 0, "pre_max_ratio": 0.9, "pre_path": 40.0,
                "ttd_ms": 260.0 if res_win else 390.0, "pre_aim_deg": 2.2, "first_err_deg": 1.5,
            })
            # Long range (>=866u) crouch sprays LOSE heavily when not winning
            burst_rows.append({
                "match_id": mid, "map": "de_ancient", "round": (k % 6) + 1, "t": 30.0 + k,
                "steamid": "1", "weapon": "ak47", "wclass": "rifle", "burst": 20 + k, "target": "7",
                "dist": 1200.0, "shots": 4, "hits": 1, "first_hit_n": 2,
                "killed": res_win and (k % 2 == 0), "shots_to_kill": 4 if res_win else None,
                "hs_kill": False, "died": not res_win, "first_speed_ratio": 0.55 if not res_win else 0.1,
                "first_moving": not res_win, "first_airborne": False, "spray_moving": 0.1,
                "crouch_spray": not res_win, "stop_ms": 150.0, "peek": "holding", "reversals": 0,
                "pre_max_ratio": 0.4, "pre_path": 10.0,
                "ttd_ms": 280.0 if res_win else 420.0, "pre_aim_deg": 5.2 if not res_win else 2.0, "first_err_deg": 2.1,
            })
        db.insert_df("bursts", pd.DataFrame(burst_rows), [
            "match_id", "map", "round", "t", "steamid", "weapon", "wclass", "burst", "target", "dist",
            "shots", "hits", "first_hit_n", "killed", "shots_to_kill", "hs_kill", "died",
            "first_speed_ratio", "first_moving", "first_airborne", "spray_moving", "crouch_spray",
            "stop_ms", "peek", "reversals", "pre_max_ratio", "pre_path", "ttd_ms", "pre_aim_deg", "first_err_deg",
        ])

        # Space match timestamps so 3 games sit on same day (Game 1/2/3 fatigue)
        day_str = "2026-12-01" if same_day else "2026-12-02"
        hr_str = f"{18 + idx:02d}:00:00"
        db.x("UPDATE matches SET played_at = ? WHERE match_id = ?", [f"{day_str}T{hr_str}", mid])


def test_coach_hub_root_causes_film_room_missions_cheatsheet_and_ai(tmp_path):
    db = history.connect(tmp_path / "coach.duckdb")
    _seed_coach_history(db, tmp_path)

    hub = coach.coach_hub(db, "1")
    assert hub["matches"] == 4
    assert hub["win_vs_loss"]["available"] is True and hub["win_vs_loss"]["wins"] == 2
    keys = {f["key"] for f in hub["roi_fixes"]}
    # every card's numbers, example clips and wording match the data behind it
    assert audit.check_hub(db, "1", hub) == []
    assert "greed_repeek" in keys or "early_dry_peek" in keys
    assert any(f["key"] == "crouch_long" for f in hub["roi_fixes"])
    assert sum(w["mins"] for w in hub["warmup_plan"]) == 10
    assert len(hub["mental"]["fatigue"]) >= 2

    # Film room has mistake clips AND player's own gold-standard contrast clip
    top_fx = hub["roi_fixes"][0]
    assert top_fx["film_room"]["mistakes"]
    assert top_fx["film_room"]["good_contrast"]

    # Lock Mission & evaluate per-match checks + graduation status update
    mid = history.create_mission(
        db, "1", top_fx["metric_key"], top_fx["title"], top_fx["title_zh"],
        top_fx["current_val"], top_fx["target_val"], top_fx["direction"], top_fx["unit"], 5,
    )
    ev = coach.evaluate_missions(db, "1")
    assert len(ev) == 1 and ev[0]["id"] == mid and len(ev[0]["checks"]) >= 3
    history.update_mission_status(db, mid, "graduated")
    assert coach.evaluate_missions(db, "1")[0]["status"] == "graduated"

    # Pre-queue map cheat sheet
    with patch.object(coach, "CHEAT_MIN_FIGHTS", 6):    # the synthetic history is small
        cs = coach.map_cheat_sheet(db, "1", "de_ancient")
    assert cs["matches"] == 4 and cs["mantra_zh"]
    assert cs["keep_doing"] or cs["stop_doing"]
    assert audit.check_cheat_sheet(db, "1", cs) == []

    # AI Dossier + Mocked Ollama call
    dos = coach.build_dossier_markdown(db, "1", lang="zh")
    assert "Win vs Loss" in dos and "Top ROI Leaks" in dos

    class _FakeResp:
        def read(self):
            return json.dumps({"message": {"content": "Focus on greed re-peeks."}}).encode("utf-8")
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    with patch("urllib.request.urlopen", return_value=_FakeResp()):
        ans = coach.ask_ai_coach(dos, "What first?", {"ai_provider": "ollama", "ai_base_url": "http://127.0.0.1:11434", "ai_model": "qwen2.5:7b"})
        assert "greed re-peeks" in ans

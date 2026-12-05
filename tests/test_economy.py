import pandas as pd

from cs2analyzer import economy, history
from cs2analyzer.analysis import prepare
from synthetic import Builder


def test_win_prob_monotonic_and_post_plant():
    assert economy.win_prob(5, 5, False) < economy.win_prob(5, 4, False)
    assert economy.win_prob(3, 5, False) < economy.win_prob(5, 3, False)
    assert economy.win_prob(3, 3, True) > economy.win_prob(3, 3, False)
    assert economy.win_prob(0, 2, False) == 0.0
    assert economy.win_prob(2, 0, False) == 1.0


def test_round_impacts_and_economy_report(tmp_path):
    b = Builder(n_rounds=4)
    # R1 (T): alice gets huge opening + post-plant kills while fending off CTs
    b.plant(1, 25.0, "1")
    b.kill(1, 15.0, "1", "6")   # 5v5 -> 5v4 pre-plant (+17%)
    b.kill(1, 28.0, "1", "7")   # 5v4 -> 5v3 post-plant
    b.kill(1, 35.0, "2", "8")   # 5v3 -> 5v2
    b.kill(1, 40.0, "2", "9")   # 5v2 -> 5v1
    b.kill(1, 45.0, "1", "10")  # 5v1 -> 5v0 (low-leverage <= 5%)
    b.win(1, "T")

    # R2: enemy kills alice early
    b.kill(2, 12.0, "6", "1")
    b.win(2, "CT")

    b.win(3, "T")
    b.win(4, "CT")

    data = b.build()
    # Add frames with current_equip_value at ~3s so buy_types classifies buys (full vs eco/pistol/full)
    fr_rows = []
    for r in (1, 2, 3, 4):
        tk = b.fe(r) + 3 * 64 + 8
        for sid in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10"):
            tm = 2 if int(sid) <= 5 else 3
            eq = 4500 if (r > 1 or int(sid) <= 5) else 400
            fr_rows.append({"tick": tk, "steamid": sid, "X": 0.0, "Y": 0.0, "Z": 0.0, "yaw": 0.0,
                            "health": 100, "is_alive": True, "weapon": "ak47", "team_num": tm,
                            "current_equip_value": eq})
    data.frames = pd.DataFrame(fr_rows)

    p = prepare(data)
    imp = economy.round_impacts(p)
    assert len(imp) == 6

    alice_kills = imp[imp["killer_steamid"] == "1"].sort_values("t")
    # First kill 5v5 -> 5v4 is +17.0% (>= 15%); last kill 5v1 -> 5v0 is +1.0% (<= 5%)
    assert alice_kills.iloc[0]["delta_pct"] >= 15.0
    assert alice_kills.iloc[-1]["delta_pct"] <= 5.0

    wpa = economy.player_match_wpa(imp, p.teams)
    assert wpa["1"] > 0

    db = history.connect(tmp_path / "eco.duckdb")
    demo_p = tmp_path / "m_eco_0.zip"
    demo_p.write_bytes(b"x")
    history.save_match(db, str(demo_p), data)
    rep = economy.economy_report(db, "1")
    assert rep["matches"] == 1 and rep["rounds"] == 4
    assert rep["summary"]["high_impact_kill_pct"] > 0
    assert rep["summary"]["exit_frag_pct"] > 0
    assert rep["matchups"] and len(rep["top_plays"]) >= 1 and len(rep["worst_deaths"]) == 1

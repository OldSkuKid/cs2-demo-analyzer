import pandas as pd

from cs2analyzer import history, synergy
from synthetic import Builder


def _add_match(db, tmp_path, name, frames_builder=None):
    b = Builder(n_rounds=4, swap_at=2)
    # R1 (T): alice dies to fay (6), bob (2) trades fay 2s later
    b.kill(1, 20.0, "6", "1")
    b.kill(1, 22.0, "2", "6")
    # Also bob dies to gus (7), alice kills fay earlier or trades? Let alice trade gus in R2!
    b.win(1, "T")

    # R2 (T): gus (7) kills bob, alice trades gus within 2s; alice kills fay (6) too
    b.kill(2, 18.0, "7", "2")
    b.kill(2, 20.0, "1", "7")
    b.kill(2, 25.0, "1", "6")
    b.win(2, "T")

    # R3-R4 (CT): alice dies to gus (7); bob trades gus in R3; alice kills fay (6)
    b.kill(3, 18.0, "7", "1")
    b.kill(3, 20.5, "2", "7")
    b.kill(3, 24.0, "1", "6")
    b.win(3, "CT")

    b.kill(4, 22.0, "7", "1")
    b.kill(4, 24.0, "1", "6")
    b.win(4, "CT")

    data = b.build()
    # Add CT positions around 15s (aligned to multiples of 64 ticks) so _duo_ct_holds detects alice+bob at BombsiteB
    from cs2analyzer.context import PLACE_CELL
    pos_rows = []
    for r in (3, 4):
        for t in (14, 18, 22):
            tk = ((b.tick(r, t) + 63) // 64) * 64
            pos_rows.append({"tick": tk, "steamid": "1", "X": 200.0, "Y": 300.0, "Z": 0.0,
                             "yaw": 0.0, "team_num": 3, "is_alive": True, "weapon": "m4a1", "health": 100,
                             "place": "BombsiteB"})
            pos_rows.append({"tick": tk, "steamid": "2", "X": 250.0, "Y": 320.0, "Z": 0.0,
                             "yaw": 0.0, "team_num": 3, "is_alive": True, "weapon": "m4a1", "health": 100,
                             "place": "BombsiteB"})
    if pos_rows:
        data.frames = pd.DataFrame(pos_rows)
        data.place_grid = {(int(200 // PLACE_CELL), int(300 // PLACE_CELL)): "BombsiteB",
                           (int(250 // PLACE_CELL), int(320 // PLACE_CELL)): "BombsiteB"}
    p = tmp_path / name
    p.write_bytes(b"x")
    return history.save_match(db, str(p), data)


def test_synergy_trades_duo_holds_and_matchups(tmp_path):
    db = history.connect(tmp_path / "syn.duckdb")
    _add_match(db, tmp_path, "m1_0.zip")
    _add_match(db, tmp_path, "m2_0.zip")

    rep = synergy.synergy_report(db, "1")
    assert rep["matches"] == 2

    mates = {r["steamid"]: r for r in rep["teammates"]}
    assert "2" in mates
    bob = mates["2"]
    assert bob["matches"] == 2
    assert bob["match_win_pct"] == 100.0
    # alice died in R1 & R3 and bob traded both times per match = 4 trades across 2 matches
    assert bob["traded_by_them"] == 4
    # alice traded bob's death in R2 across both matches = 2 trades
    assert bob["traded_for_them"] == 2
    assert bob["trade_rate_received_pct"] > 0 and bob["trade_rate_given_pct"] > 0

    # Duo CT site holds across 2 matches * 2 CT rounds = 4 rounds at BombsiteB
    holds = rep["duo_holds"]
    assert holds and holds[0]["steamid"] == "2" and holds[0]["place"] == "BombsiteB" and holds[0]["rounds"] == 4

    # Head-to-head matchups: alice killed fay (6) 6 times & died once -> best_matchups; gus (7) killed alice 4 times & died 2 -> nemesis
    best_ids = {r["steamid"] for r in rep["best_matchups"]}
    nem_ids = {r["steamid"] for r in rep["nemesis"]}
    assert "6" in best_ids
    assert "7" in nem_ids

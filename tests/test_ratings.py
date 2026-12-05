import pandas as pd

from cs2analyzer import history, ratings
from cs2analyzer.analysis import prepare
from synthetic import Builder


def _seed_rating_match(db, tmp_path, name: str, buy_me: int, buy_opp: int, won_rounds=(1, 2, 3), rapid_2k: bool = False):
    b = Builder(n_rounds=4)
    for r in range(1, 5):
        if r == 1 and rapid_2k:
            b.kill(r, 15.0, "1", "6")
            b.kill(r, 17.0, "1", "7")  # <= 5s multi-kill -> trade denial
            b.kill(r, 19.0, "1", "8")
        else:
            b.kill(r, 20.0, "1", "6")
        if r not in won_rounds:
            b.kill(r, 30.0, "6", "1")
        b.win(r, "T" if r in won_rounds else "CT")
    b.plant(1, 25.0, "1")
    data = b.build()
    fr = []
    for r in range(1, 5):
        tk = b.fe(r) + 3 * 64 + 8
        for sid in ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10"):
            tm = 2 if int(sid) <= 5 else 3
            fr.append({
                "tick": tk, "steamid": sid, "X": 0.0, "Y": 0.0, "Z": 0.0, "yaw": 0.0,
                "health": 100, "is_alive": True, "weapon": "ak47", "team_num": tm,
                "current_equip_value": buy_me if tm == 2 else buy_opp,
            })
    data.frames = pd.DataFrame(fr)
    p = tmp_path / name
    p.write_bytes(b"x")
    history.save_match(db, str(p), data)


def test_eco_adjusted_kills_hltv3_rws_leetify_and_pillars(tmp_path):
    # Match A: Alice full buys against Eco opponents (anti-eco -> weighted 0.45x)
    db_a = history.connect(tmp_path / "a.duckdb")
    _seed_rating_match(db_a, tmp_path, "anti_eco_0.zip", buy_me=4500, buy_opp=400, won_rounds=(1, 2, 3, 4), rapid_2k=True)
    ra = ratings.player_ratings(db_a, "1")

    # Match B: Alice on Eco against Full buy opponents (hard duels -> weighted 1.65x)
    db_b = history.connect(tmp_path / "b.duckdb")
    _seed_rating_match(db_b, tmp_path, "eco_hero_0.zip", buy_me=400, buy_opp=4500, won_rounds=(1, 2, 3, 4), rapid_2k=True)
    rb = ratings.player_ratings(db_b, "1")

    assert rb["eco_adj_kd"] > ra["eco_adj_kd"]
    assert rb["rating_3"] > ra["rating_3"]
    assert set(ra["subratings_3"].keys()) == {"eco_kills", "damage", "survival", "kast", "multi_kill", "round_swing"}
    assert ra["trade_denials"] == 2  # 15->17s and 17->19s
    assert ra["rws"] > 0
    assert isinstance(ra["leetify"], float)
    assert len(ra["pillars"]) == 5
    for pil in ra["pillars"]:
        assert 0.0 <= pil["you"] <= 100.0 and 0.0 <= pil["lobby"] <= 100.0
    assert ra["archetype"]["key"] in ratings.ARCHETYPES


def test_rws_is_zero_when_zero_won_rounds(tmp_path):
    db = history.connect(tmp_path / "lose.duckdb")
    _seed_rating_match(db, tmp_path, "lose_0.zip", buy_me=4500, buy_opp=4500, won_rounds=())
    res = ratings.player_ratings(db, "1")
    assert res["rws"] == 0.0


def test_match_ratings_attached_in_report(tmp_path, monkeypatch):
    from cs2analyzer import report
    monkeypatch.setenv("CS2A_HOME", str(tmp_path))
    db = history.connect(tmp_path / "mr.duckdb")
    _seed_rating_match(db, tmp_path, "mr_0.zip", buy_me=4500, buy_opp=4500)
    from cs2analyzer.library import load_report_cache
    rep = load_report_cache("mr_0")
    assert rep is not None
    sb_row = rep["scoreboard"][0]
    for k in ("rating_3", "leetify", "rws", "eco_adj_kd"):
        assert k in sb_row and sb_row[k] is not None

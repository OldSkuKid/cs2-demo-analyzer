import pandas as pd

from cs2analyzer import audit, history


def _db(tmp_path):
    db = history.DB(tmp_path / "h.duckdb")
    rows = pd.DataFrame([
        {"match_id": "m1", "map": "de_nuke", "round": 9, "t": 14.0, "steamid": "1", "side": "CT", "place": "Outside",
         "traded": False, "adv": 0, "after_kill": None},
        {"match_id": "m1", "map": "de_nuke", "round": 10, "t": 12.0, "steamid": "1", "side": "CT", "place": "BombsiteA",
         "traded": False, "adv": 0, "after_kill": None},
    ])
    db.insert_df("deaths", rows, list(rows.columns))
    return db


def _card(clip_round, t):
    return {"roi_fixes": [{"key": "early_dry_peek", "rounds_lost_per_match": 0.4,
                           "title_zh": "開局 20 秒內暴斃集中在 核子危機 CT 外場（11 次）",
                           "film_room": {"mistakes": [{"match_id": "m1", "map": "de_nuke", "round": clip_round, "t": t}]}}]}


def test_example_clip_must_be_at_the_place_the_card_names(tmp_path):
    db = _db(tmp_path)
    assert audit.check_hub(db, "1", _card(9, 14.0)) == []
    probs = audit.check_hub(db, "1", _card(10, 12.0))     # A site death shown on an "outside" card
    assert len(probs) == 1 and "but the card is about" in probs[0]


def test_impossible_percentage_and_missing_clips_are_flagged(tmp_path):
    db = _db(tmp_path)
    hub = {"roi_fixes": [{"key": "greed_repeek", "rounds_lost_per_match": 1.0, "why_zh": "吐回去 1598% 回合勝率",
                          "film_room": {"mistakes": []}}]}
    probs = audit.check_hub(db, "1", hub)
    assert any("1598" in p for p in probs) and any("no example clips" in p for p in probs)

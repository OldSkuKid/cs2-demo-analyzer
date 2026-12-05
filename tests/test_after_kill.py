import pandas as pd

from cs2analyzer import coach, history


def test_is_greed_only_counts_untraded_repeeks():
    df = pd.DataFrame({"after_kill": ["repeek", "repeek", "swung", "tradeback", None],
                       "traded": [False, True, False, False, False]})
    assert coach._is_greed(df).tolist() == [True, False, False, False, False]


def test_added_column_migrates_without_dropping_history(tmp_path):
    db = history.DB(tmp_path / "h.duckdb")
    db.x("INSERT INTO matches (match_id, analyzer_version) VALUES ('m1', '1.9.0')")
    db.x("ALTER TABLE deaths DROP COLUMN after_kill")
    db.con.close()
    db = history.DB(tmp_path / "h.duckdb")
    cols = set(db.q("DESCRIBE deaths")["column_name"])
    assert "after_kill" in cols
    v = db.q("SELECT analyzer_version FROM matches")["analyzer_version"].tolist()
    assert v == ["needs-update"]      # kept, but re-analyzed on next start

"""Optional smoke test against a real demo: set CS2A_TEST_DEMO=path\\to\\demo.zip"""
import os

import pytest

DEMO = os.environ.get("CS2A_TEST_DEMO")


@pytest.mark.skipif(not DEMO, reason="set CS2A_TEST_DEMO to run")
def test_real_demo_end_to_end():
    from cs2analyzer.loader import load_demo
    from cs2analyzer.report import analyze

    data = load_demo(DEMO)
    r = analyze(data)
    assert r["rounds_played"] >= 13
    assert all(t["winner"] in ("T", "CT") for t in r["timelines"])
    assert sum(r["round_wins"].values()) == r["rounds_played"]
    name = r["scoreboard"][0]["name"]
    rp = analyze(data, player=name)
    assert rp["summary"]["adr"] > 0


@pytest.mark.skipif(not DEMO, reason="set CS2A_TEST_DEMO to run")
def test_real_demo_aim():
    from cs2analyzer.aim import match_aim, player_summary
    from cs2analyzer.analysis import prepare
    from cs2analyzer.loader import load_demo

    data = load_demo(DEMO)
    p = prepare(data)
    b, u, mv = match_aim(p)
    assert len(u) > 100 and b["hit"].any()
    sid = u["steamid"].value_counts().index[0]
    s = player_summary(p, sid)
    assert 0 < s["accuracy"] < 100 and s["by_weapon"] and s["peeks"]


@pytest.mark.skipif(not DEMO, reason="set CS2A_TEST_DEMO to run")
def test_real_demo_playbook(tmp_path):
    from cs2analyzer import habits, history
    from cs2analyzer.loader import load_demo

    db = history.connect(tmp_path / "h.duckdb")
    data = load_demo(DEMO)
    history.save_match(db, DEMO, data)
    sid = db.q("SELECT steamid FROM player_rounds GROUP BY steamid ORDER BY COUNT(*) DESC LIMIT 1")["steamid"][0]
    mr = habits.map_report(db, sid)["maps"]
    assert mr and mr[0]["sides"] and all(s["roles"] for s in mr[0]["sides"])
    side = mr[0]["sides"][0]["side"]
    pb = habits.playbook(db, sid, data.map_name, side)
    assert pb["rounds"] >= 10 and pb["typical"] and pb["slices"] and pb["utility"]
    assert 0 <= pb["predictability"] <= 100
    e = habits.engagements(db, sid)
    n_rounds = int(db.q("SELECT COUNT(DISTINCT round) AS n FROM player_rounds")["n"][0])
    # every round has an opening kill, so this follows the match length (short or cut-off matches included)
    assert e["distance"] and 0.8 * n_rounds <= e["opening"]["rounds"] <= n_rounds
    from cs2analyzer.recurring import MIN_HITS, recurring_problems
    mids = list(db.q("SELECT match_id FROM matches")["match_id"])
    for s in db.q("SELECT DISTINCT steamid FROM player_rounds")["steamid"]:
        rec = recurring_problems(db, s, mids)
        for r in rec["items"]:
            assert r["rounds"] >= MIN_HITS and r["rate"] > r["lobby_rate"] and r["examples"]
            assert r["matches_with"] <= r["matches_total"] and r["rounds"] <= r["rounds_total"]

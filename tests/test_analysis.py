import json

import pytest

from cs2analyzer.analysis import prepare
from cs2analyzer.report import analyze, find_player, format_text, to_json
from cs2analyzer.rounds import build_rounds
from synthetic import Builder


def scenario(with_round_end=True):
    b = Builder(n_rounds=6, with_round_end=with_round_end, swap_at=3)
    # alice (T in rounds 1-3) dies early at mid in 3 rounds, never traded
    for r in (1, 2, 3):
        b.kill(r, 8 + r, "6", "1", place="Middle")
        b.kill(r, 40, "2", "6")            # 30s later: not a trade
        b.plant(r, 80, "3")
        b.win(r, "T")
        b.nade(r, 60, "1", "flashbang")    # (dead already, but tests timing only)
    # round 4-6 alice is CT; she gets an opening kill + a traded death
    for r in (4, 5, 6):
        b.kill(r, 20, "1", "6")            # alice opens (fay is T now)
        b.kill(r, 30, "7", "1")            # gus (T) kills alice
        b.kill(r, 32, "2", "7")            # bob (CT) trades within 2s
        b.nade(r, 10, "1", "smokegrenade") # before contact -> on time
        b.win(r, "CT")
    b.blind(1, 5, "1", "2", 3.0)           # team flash
    b.blind(1, 5, "1", "6", 0.5)
    return b.build()


def test_rounds_from_freeze_end_and_winners_without_round_end():
    data = scenario(with_round_end=False)
    rounds = build_rounds(data)
    assert len(rounds) == 6
    p = prepare(data)
    assert list(p.rounds["winner"]) == ["T", "T", "T", "CT", "CT", "CT"]
    assert set(p.rounds.loc[:2, "reason"]) == {"bomb_exploded"}


def test_round_end_present_is_used():
    p = prepare(scenario(with_round_end=True))
    assert list(p.rounds["end_source"].unique()) == ["round_end"]
    assert list(p.rounds["winner"]) == ["T", "T", "T", "CT", "CT", "CT"]


def test_times_relative_to_freeze_end_and_trades():
    p = prepare(scenario())
    d = p.deaths
    alice = d[d["user_steamid"] == "1"].sort_values("round")
    assert alice.iloc[0]["t"] == pytest.approx(9.0, abs=0.02)
    assert list(alice["traded"]) == [False, False, False, True, True, True]


def test_report_shape_and_insights():
    r = analyze(scenario(), player="ali")
    assert r["player_focus"] == "alice" and r["source"] == "perfectworld"
    s = r["summary"]
    for k in ("adr", "kast", "first_contact_avg_time", "utility_timing_score"):
        assert k in s
    assert s["kills"] == 3 and s["deaths"] == 6
    assert s["opening_kills"] == 3 and s["opening_deaths"] == 3
    types = {(i["type"], i["severity"]) for i in r["insights"]}
    early = [i for i in r["insights"] if "first 20s on T side" in i["message"]]
    assert early and early[0]["rounds"] == [1, 2, 3] and "Middle" in early[0]["message"]
    assert any("blinded teammates" in i["message"] for i in r["insights"]) is False  # 3s < 5s minimum
    assert len(r["timelines"]) == 6
    tl = r["timelines"][0]
    assert tl["focus_side"] == "T" and tl["first_contact"]["t"] == pytest.approx(9.0, abs=0.05)
    assert tl["bomb_plant"]["site"] == "A"
    json.loads(to_json(r))  # serializable
    assert "alice" in format_text(r)
    assert types


def test_find_player():
    import pandas as pd
    roster = pd.DataFrame({"steamid": ["1", "2"], "name": ["Alice", "Alina"]})
    assert find_player(roster, "1") == "1"
    assert find_player(roster, "alice") == "1"
    with pytest.raises(ValueError):
        find_player(roster, "Ali")
    assert find_player(roster, "zzz") is None


def test_unknown_player_raises():
    with pytest.raises(ValueError):
        analyze(scenario(), player="nobody")


def test_empty_demo_does_not_crash():
    from cs2analyzer.model import DemoData
    r = analyze(DemoData(header={"map_name": "de_x"}))
    assert r["rounds_played"] == 0 and r["scoreboard"] == []


def test_history_roundtrip(tmp_path):
    from cs2analyzer import history
    con = history.connect(tmp_path / "h.db")
    for i in range(3):
        demo = tmp_path / f"m{i}.dem"
        demo.write_bytes(b"x" * (10 + i))
        history.save_match(con, demo, scenario())
    pl = history.players(con)
    assert len(pl) == 10 and pl["matches"].max() == 3
    h = history.player_history(con, "1")
    assert len(h) == 3 and h["early_deaths_t"].iloc[0] == 3 and h["match_result"].iloc[0] == "win"
    rec = history.recurring_insights(con, "1")
    row = rec[rec["key"] == "early_deaths_T"].iloc[0]
    assert row["matches"] == 3 and row["share"] == 1.0
    history.set_tracked(con, "1", True, note="me")
    assert bool(history.players(con).iloc[0]["tracked"])
    b = history.baseline(con, "1")
    assert b["matches"] == 3 and b["adr"] is not None
    # re-saving the same match replaces, not duplicates
    history.save_match(con, tmp_path / "m0.dem", scenario())
    assert len(history.player_history(con, "1")) == 3


def test_defuse_and_explosion_recovered_when_not_logged():
    b = Builder(n_rounds=2, with_round_end=False)
    b.plant(1, 50, "1")
    b.win(1, "CT")
    b.ev.setdefault("bomb_begindefuse", []).append({"tick": b.tick(1, 70), "user_steamid": "6", "user_name": "fay", "haskit": True})
    b.plant(2, 50, "1", place="BombsiteB")
    b.win(2, "T")
    data = b.build()
    import pandas as pd
    from cs2analyzer.normalize import normalize_event_df
    data.events["bomb_begindefuse"] = normalize_event_df(pd.DataFrame(b.ev["bomb_begindefuse"]))
    r = analyze(data, player="alice")
    t1, t2 = r["timelines"]
    assert t1["reason"] == "bomb_defused" and t1["bomb_defuse"]["inferred"] and t1["bomb_defuse"]["t"] == pytest.approx(75, abs=0.1)
    assert t1["bomb_defuse"]["player"] == "fay"
    assert t2["reason"] == "bomb_exploded" and t2["bomb_exploded"]["t"] == pytest.approx(90, abs=0.1)
    assert any("defuse" in n for n in r["data_notes"])
    assert not any("not present" in w for w in r["warnings"])


def test_rating_clutch_and_lobby():
    from cs2analyzer.analysis import clutches, hltv_rating
    assert hltv_rating(20, 15, 5, 75, 85, 24) == pytest.approx(1.29, abs=0.01)
    b = Builder(n_rounds=1)
    for i, v in enumerate(["2", "3", "4", "5"]):        # T team dies one by one, alice left 1v5
        b.kill(1, 10 + i, "6", v)
    b.win(1, "CT")
    p = prepare(b.build())
    cl = clutches(p)
    t = cl[cl["side"] == "T"].iloc[0]
    assert t["steamid"] == "1" and t["vs"] == 5 and not t["won"]
    r = analyze(b.build(), player="fay")
    assert r["summary"]["multi_kills_3plus"] == 1 and "lobby_avg" in r["summary"] and r["summary"]["rating"] is not None

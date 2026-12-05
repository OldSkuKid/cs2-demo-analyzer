import json

import pandas as pd

from cs2analyzer import callouts, habits
from cs2analyzer.normalize import clean_name, map_unique, norm_steamid


def _fights(sid, n, won, lost, wclass="rifle", dist=800, t=30, match="m1"):
    rows = []
    for i in range(n):
        rows.append({"match_id": match, "map": "de_mirage", "round": i + 1, "t": t, "steamid": sid, "wclass": wclass,
                     "dist": dist, "killed": i < won, "died": won <= i < won + lost, "first_hit_n": 1 if i % 2 else None})
    return rows


def test_weak_group_is_called_out_with_examples():
    # me: pistols much worse than the lobby, rifles about the same
    bu = pd.DataFrame(_fights("me", 40, 10, 25, "pistol") + _fights("me", 40, 20, 18) +
                      _fights("x", 80, 40, 40, "pistol") + _fights("x", 80, 40, 38))
    bu = habits._fight_cols(bu)
    me, lob = bu[bu["steamid"] == "me"], bu[bu["steamid"] != "me"]
    groups = {"distance": habits._group(me, lob, "band", ["close", "mid", "long"], habits.DIST_LABELS),
              "weapon": habits._group(me, lob, "wclass", list(habits.WCLASS_LABELS), habits.WCLASS_LABELS),
              "timing": habits._group(me, lob, "phase", ["early", "mid", "late", "end"], habits.PHASE_LABELS)}
    tk = habits._fight_takeaways(me, groups)
    pistol = next(t for t in tk if t["key"] == "pistol")
    assert not pistol["good"] and "手槍" in pistol["zh"] and pistol["examples"]
    assert all(e["match_id"] == "m1" for e in pistol["examples"])
    head = habits._fight_headline({"win_pct": 41.0, "lobby_win_pct": 50.5, "takeaways": tk})
    assert "比全場平均弱" in head["zh"] and "手槍" in head["zh"]


def test_map_unique_matches_map():
    s = pd.Series(["7656119800000000", 7656119800000000.0, None, float("nan"), "0", " 76561198 "] * 3)
    assert list(map_unique(s, norm_steamid)) == [norm_steamid(v) for v in s]
    n = pd.Series(["a‎b", None, "  c  "])
    assert list(map_unique(n, clean_name)) == ["ab", None, "c"]


def test_rename_place(tmp_path, monkeypatch):
    monkeypatch.setenv("CS2A_HOME", str(tmp_path))
    monkeypatch.setattr(callouts, "_overrides", None)
    callouts.set_name("de_anubis", "Canal", "運河")
    assert callouts.name("de_anubis", "Canal") == "運河"
    assert callouts.name("de_anubis", "Canal", "en") == "Canal"
    assert json.loads((tmp_path / "callouts.json").read_text(encoding="utf-8")) == {"de_anubis": {"Canal": "運河"}}
    callouts.set_name("de_anubis", "Canal", "")
    assert callouts.name("de_anubis", "Canal") == "水下"
    monkeypatch.setattr(callouts, "_overrides", None)

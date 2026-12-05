import json

from cs2analyzer import callouts


def test_known_unknown_and_override(tmp_path, monkeypatch):
    assert callouts.name("de_ancient", "House") == "遺跡"          # the small house by A site, not the map's "Ruins"
    assert callouts.name("de_ancient", "Ruins") == "B 外"
    assert callouts.name("de_mirage", "PalaceInterior") == "A 二樓"
    assert callouts.name("de_mirage", "PalaceInterior", "en") == "Palace"
    assert callouts.name("de_whatever", "SomePlace") == "SomePlace"
    assert callouts.name("de_dust2", "TSpawn") == "匪家"
    (tmp_path / "callouts.json").write_text(json.dumps({"de_ancient": {"House": "房", "Nope": {"zh": "新", "en": "New"}}}), encoding="utf-8")
    monkeypatch.setenv("CS2A_HOME", str(tmp_path))
    monkeypatch.setattr(callouts, "_overrides", None)
    assert callouts.name("de_ancient", "House") == "房"
    assert callouts.name("de_ancient", "Nope", "en") == "New"
    assert callouts.table("de_ancient")["Nope"]["zh"] == "新"
    monkeypatch.setattr(callouts, "_overrides", None)


def test_render_text_and_live_callout_rename(tmp_path, monkeypatch):
    from cs2analyzer import history, report
    from cs2analyzer.insights import generate_insights
    from synthetic import Builder

    monkeypatch.setenv("CS2A_HOME", str(tmp_path))
    monkeypatch.setattr(callouts, "_overrides", None)

    assert callouts.render_text("de_ancient", "Died at [[place:House]]", "zh") == "Died at 遺跡"
    assert callouts.render_text("de_ancient", "Died at [[place:House]]", "en") == "Died at House"

    # Simulate saved match with raw_places=True insights
    b = Builder(n_rounds=4)
    for r in (1, 2, 3):
        b.kill(r, 8 + r, "6", "1", place="House")
        b.win(r, "CT")
    b.win(4, "CT")
    data = b.build()
    data.header["map_name"] = "de_ancient"

    db = history.connect(tmp_path / "h.duckdb")
    demo_p = tmp_path / "m_ancient_0.zip"
    demo_p.write_bytes(b"x")
    mid = history.save_match(db, str(demo_p), data)

    # Initial recurring_insights renders default Chinese callout
    rec1 = history.recurring_insights(db, "1")
    early1 = rec1[rec1["key"] == "early_deaths_T"].iloc[0]
    assert "遺跡" in early1["latest_message_zh"]

    # Rename via set_name -> updates live without re-importing
    callouts.set_name("de_ancient", "House", "A 小黑屋")
    rec2 = history.recurring_insights(db, "1")
    early2 = rec2[rec2["key"] == "early_deaths_T"].iloc[0]
    assert "A 小黑屋" in early2["latest_message_zh"]

    # Check report.materialize_report renders live callout tokens
    from cs2analyzer.analysis import prepare
    p = prepare(data)
    base = report.build_base_report(p)
    mat = report.materialize_report(base, player="1")
    early_m = [i for i in mat["insights"] if i["key"] == "early_deaths_T"][0]
    assert "A 小黑屋" in early_m["message_zh"]
    assert "[[place:" not in early_m["message_zh"]

    # Raw insights with raw_places=True preserve token
    raw_ins = generate_insights(p, "1", raw_places=True)
    assert any("[[place:House]]" in i["message"] for i in raw_ins)
    monkeypatch.setattr(callouts, "_overrides", None)

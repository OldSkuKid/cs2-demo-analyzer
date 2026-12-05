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

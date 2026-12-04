import pandas as pd

from cs2analyzer.normalize import clean_name, detect_source, norm_steamid, norm_team, norm_weapon, normalize_event_df


def test_weapon_names():
    assert norm_weapon("weapon_ak47") == "ak47"
    assert norm_weapon("ak47_txz19") == "ak47"            # Perfect World skin tag
    assert norm_weapon("m4a1_silencer_txz05") == "m4a1_silencer"
    assert norm_weapon("usp_silencer") == "usp_silencer"
    assert norm_weapon("knife_t") == "knife_t"
    assert norm_weapon(None) == ""


def test_team_and_ids():
    assert norm_team(2) == "T" and norm_team("CT") == "CT" and norm_team("TERRORIST") == "T"
    assert norm_team(3.0) == "CT" and norm_team(0) is None
    assert norm_steamid(7.6561198e16) is not None
    assert norm_steamid("0") is None and norm_steamid(float("nan")) is None


def test_clean_name_strips_invisible_marks():
    assert clean_name("\u200em0NESY\u200e\u200e") == "m0NESY"


def test_detect_source():
    assert detect_source({"server_name": "完美世界竞技平台天梯服务器"}) == "perfectworld"
    assert detect_source({"server_name": "FACEIT.com server"}) == "faceit"
    assert detect_source({"server_name": "Valve CS2 Server"}) == "valve"
    assert detect_source({"server_name": "my server"}) == "unknown"
    assert detect_source({}, r"C:\Users\x\AppData\Roaming\Wmpvp\demo\1.zip") == "perfectworld"


def test_normalize_event_df_drops_warmup_and_aliases():
    df = pd.DataFrame({"tick": [5, 1, 3], "userid_name": ["a", "b", "c"], "is_warmup_period": [False, True, False],
                       "winner": [2, 3, "CT"]})
    out = normalize_event_df(df)
    assert list(out["tick"]) == [3, 5]
    assert "user_name" in out.columns
    assert list(out["winner"]) == ["CT", "T"]

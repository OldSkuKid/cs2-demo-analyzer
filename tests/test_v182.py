from cs2analyzer.callouts import map_label, weapon_label
from cs2analyzer.economy import win_prob


def test_win_prob_uses_the_clock():
    # a 1v1 is not always 50%: late in the round T still has to plant
    assert win_prob(1, 1, False, time_left=80) == 0.5
    assert win_prob(1, 1, False, time_left=10) < 0.5
    # after a plant CT needs time to defuse
    assert win_prob(1, 1, True, bomb_left=30) < win_prob(1, 1, True, bomb_left=6)
    assert win_prob(0, 1, True, bomb_left=30) < 0.1
    assert win_prob(0, 1, True, bomb_left=2) == 1.0


def test_display_names_never_raw_ids():
    assert map_label("de_mirage", "zh") == "荒漠迷城"
    assert map_label("de_dust2", "en") == "Dust II"
    assert weapon_label("m4a1_silencer") == "M4A1-S"
    assert weapon_label("weapon_ak47") == "AK-47"

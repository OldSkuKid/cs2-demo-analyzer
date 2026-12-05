import numpy as np
import pandas as pd

from cs2analyzer.aim import aim_tables, summarize


def _ticks(n=200):
    rows = []
    for t in range(n):
        # shooter strafes right until tick 100, then stands still; target stands 1000 units ahead (+x)
        x = 0.0 if t >= 100 else -(100 - t) * 3.5
        rows.append(dict(tick=t, steamid="A", X=0.0, Y=x, Z=0.0, team_num=2, is_alive=True, ducking=False, is_scoped=False,
                         is_airborne=False, weapon="ak47", speed=0.0 if t >= 100 else 224.0))
        rows.append(dict(tick=t, steamid="B", X=1000.0, Y=0.0, Z=0.0, team_num=3, is_alive=True, ducking=False, is_scoped=False,
                         is_airborne=False, weapon="ak47", speed=0.0))
    return pd.DataFrame(rows)


def _fire(ticks, pitch):
    return pd.DataFrame({"tick": ticks, "user_steamid": ["A"] * len(ticks), "origin_x": 0.0, "origin_y": 0.0, "origin_z": 64.0,
                         "angles_x": pitch, "angles_y": 0.0})


def test_placement_height_and_shots_to_hit():
    ticks = _ticks()
    # three bullets: first aimed at the stomach (pitch down), then head level; hit on bullet 2
    fb = _fire([110, 116, 122], [np.degrees(np.arctan(30 / 1000)), 0.0, 0.0])
    hurts = pd.DataFrame({"tick": [116], "attacker_steamid": ["A"], "user_steamid": ["B"], "hitgroup": ["head"], "weapon": ["ak47"]})
    deaths = pd.DataFrame({"tick": [116], "attacker_steamid": ["A"], "user_steamid": ["B"], "headshot": [True]})
    b, u = aim_tables(fb, ticks, hurts, deaths, 64.0)
    assert len(b) == 3 and len(u) == 1
    assert abs(b["v_off"].iloc[0] - 34) < 1 and abs(b["v_off"].iloc[1] - 64) < 1
    r = u.iloc[0]
    assert r["first_hit_n"] == 2 and r["killed"] and r["shots_to_kill"] == 2 and r["hs_kill"]
    assert r["peek"] == "wide" and 100 <= r["stop_ms"] <= 200        # ran 350u, stopped at tick 100, shot at 110
    s = summarize(b, u)
    assert s["hitgroups"][0]["group"] == "head" and s["by_weapon"][0]["shots_to_first_hit"] == 2


def test_ttd_and_pre_aim_with_spotted():
    ticks = _ticks(200)
    # Add yaw: 15 deg off bearing (0 deg to B at +X) through tick 100, then centered on target at tick >= 105
    ticks["yaw"] = np.where((ticks["steamid"] == "A") & (ticks["tick"] <= 100), 15.0, 0.0)
    # B becomes spotted to someone starting at tick 92 (24 ticks = 375 ms before hit at tick 116)
    spotted_rows = [{"tick": t, "steamid": "B", "spotted": t >= 92} for t in range(80, 130, 2)]
    spotted_df = pd.DataFrame(spotted_rows)

    fb = _fire([110, 116], [0.0, 0.0])
    hurts = pd.DataFrame({"tick": [116], "attacker_steamid": ["A"], "user_steamid": ["B"], "hitgroup": ["head"], "weapon": ["ak47"]})
    deaths = pd.DataFrame({"tick": [116], "attacker_steamid": ["A"], "user_steamid": ["B"], "headshot": [True]})

    b, u = aim_tables(fb, ticks, hurts, deaths, 64.0, spotted=spotted_df)
    assert len(u) == 1
    r = u.iloc[0]
    assert r["ttd_ms"] == 375
    # Shooter A is moving sideways at tick 92 (Y = -28), so true bearing to (1000, 0) is +1.6 deg -> 13.4 deg error
    assert abs(r["pre_aim_deg"] - 13.4) < 0.2
    assert r["first_err_deg"] is not None

    s = summarize(b, u)
    assert s["ttd_ms_median"] == 375.0
    assert abs(s["pre_aim_deg_median"] - r["pre_aim_deg"]) < 0.1
    assert sum(h["count"] for h in s["ttd_hist"]) == 1
    assert sum(h["count"] for h in s["pre_aim_hist"]) == 1

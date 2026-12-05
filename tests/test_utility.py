import pandas as pd

from cs2analyzer import history, utility
from cs2analyzer.analysis import prepare
from cs2analyzer.playbook import utility_throws
from synthetic import Builder


def _utility_demo():
    b = Builder(n_rounds=3)
    # R1: alice throws an effective flash (blinds enemy 6 for 1.8s -> killed at 10.5s, plus blinds mate 2 for 0.9s),
    # an HE dealing 45 dmg, a molotov (entityid 101) burning 6.5s and dealing 30 dmg, and a smoke (entityid 102) lasting 18s.
    b.nade(1, 9.0, "1", "flashbang")
    b.blind(1, 10.0, "1", "6", 1.8)
    b.blind(1, 10.0, "1", "2", 0.9)
    b.kill(1, 10.5, "2", "6")

    b.nade(1, 14.0, "1", "hegrenade")
    b.hurt(1, 15.0, "1", "8", 45, weapon="hegrenade")

    b.nade(1, 20.0, "1", "molotov")
    b.hurt(1, 22.0, "1", "7", 30, weapon="inferno")

    b.nade(1, 7.0, "1", "smokegrenade")

    # R2: alice throws a wasted flash (blinds nobody) and enemy 6 throws an HE
    b.nade(2, 12.0, "1", "flashbang")
    b.nade(2, 15.0, "6", "hegrenade")
    b.hurt(2, 16.0, "6", "1", 25, weapon="hegrenade")

    for r in (1, 2, 3):
        b.win(r, "T")

    data = b.build()
    # Add grenade detonation and expiry events for utility_throws + enrich_utility_throws
    fl_det = pd.DataFrame([
        {"tick": b.tick(1, 10.0), "user_steamid": "1", "user_name": "alice", "x": 100.0, "y": 200.0, "entityid": 11, "is_warmup_period": False},
        {"tick": b.tick(2, 13.0), "user_steamid": "1", "user_name": "alice", "x": 300.0, "y": 400.0, "entityid": 21, "is_warmup_period": False},
    ])
    he_det = pd.DataFrame([
        {"tick": b.tick(1, 15.0), "user_steamid": "1", "user_name": "alice", "x": 150.0, "y": 250.0, "entityid": 12, "is_warmup_period": False},
        {"tick": b.tick(2, 16.0), "user_steamid": "6", "user_name": "fay", "x": 50.0, "y": 60.0, "entityid": 22, "is_warmup_period": False},
    ])
    mol_start = pd.DataFrame([
        {"tick": b.tick(1, 21.0), "user_steamid": "1", "user_name": "alice", "x": 180.0, "y": 260.0, "entityid": 101, "is_warmup_period": False},
    ])
    mol_exp = pd.DataFrame([
        {"tick": b.tick(1, 27.5), "entityid": 101, "is_warmup_period": False},
    ])
    smk_det = pd.DataFrame([
        {"tick": b.tick(1, 8.0), "user_steamid": "1", "user_name": "alice", "x": 200.0, "y": 300.0, "entityid": 102, "is_warmup_period": False},
    ])
    smk_exp = pd.DataFrame([
        {"tick": b.tick(1, 26.0), "entityid": 102, "is_warmup_period": False},
    ])
    data.events["flashbang_detonate"] = fl_det
    data.events["hegrenade_detonate"] = he_det
    data.events["inferno_startburn"] = mol_start
    data.events["inferno_expire"] = mol_exp
    data.events["smokegrenade_detonate"] = smk_det
    data.events["smokegrenade_expired"] = smk_exp
    data.events["player_blind"]["entityid"] = [11, 11]
    return data


def test_enrich_utility_and_match_summary(tmp_path):
    data = _utility_demo()
    p = prepare(data)
    ut = utility_throws(p)
    enr = utility.enrich_utility_throws(p, ut)

    me = enr[enr["steamid"] == "1"].sort_values(["round", "type"]).reset_index(drop=True)
    fl1 = me[(me["round"] == 1) & (me["type"] == "flash")].iloc[0]
    assert fl1["enemies_blinded"] == 1 and fl1["teammates_blinded"] == 1
    assert fl1["flash_assists"] == 1 and not bool(fl1["wasted"])

    fl2 = me[(me["round"] == 2) & (me["type"] == "flash")].iloc[0]
    assert fl2["enemies_blinded"] == 0 and bool(fl2["wasted"])

    he1 = me[(me["round"] == 1) & (me["type"] == "he")].iloc[0]
    assert he1["enemy_dmg"] == 45 and not bool(he1["wasted"])

    mol1 = me[(me["round"] == 1) & (me["type"] == "molotov")].iloc[0]
    assert mol1["enemy_dmg"] == 30 and abs(mol1["duration_s"] - 6.5) < 0.2 and not bool(mol1["wasted"])

    smk1 = me[(me["round"] == 1) & (me["type"] == "smoke")].iloc[0]
    assert abs(smk1["duration_s"] - 18.0) < 0.2 and not bool(smk1["wasted"])

    ms = utility.match_utility_summary(enr, "1", rounds=3)
    assert ms["total"] == 5 and ms["grade"] in {"S", "A", "B", "C", "D"}
    assert ms["by_type"]["flash"]["flash_assists"] == 1
    assert ms["lobby"]["grade"] in {"S", "A", "B", "C", "D"}

    db = history.connect(tmp_path / "u.duckdb")
    demo_p = tmp_path / "m_ut_0.zip"
    demo_p.write_bytes(b"x")
    history.save_match(db, str(demo_p), data)
    full = utility.utility_summary(db, "1")
    assert full["matches"] == 1 and full["total"] == 5
    assert len(full["top_throws"]) >= 1 and len(full["worst_throws"]) >= 1

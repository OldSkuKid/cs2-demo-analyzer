"""Rule-based insight engine. Each rule returns zero or more insight dicts:
{type, severity (high|medium|low|positive), message, rounds, evidence}
"""
from __future__ import annotations

import pandas as pd

from .analysis import OTHER, Prepared, utility_on_time
from .callouts import name as callout


def _ins(type_, severity, message, rounds=None, zh=None, **evidence):
    return {"type": type_, "severity": severity, "message": message, "message_zh": zh or message,
            "rounds": sorted({int(r) for r in (list(rounds) if rounds is not None else [])}), "evidence": evidence}


def _top_place(series: pd.Series, min_share=0.5):
    s = series.dropna()
    s = s[s.astype(str) != ""]
    if s.empty:
        return None
    vc = s.value_counts()
    return vc.index[0] if vc.iloc[0] / len(s) >= min_share and vc.iloc[0] >= 2 else None


def _side_rounds(p: Prepared, sid: str, side: str):
    return set(p.teams[(p.teams["steamid"] == sid) & (p.teams["side"] == side)]["round"])


def _place_label(map_name: str | None, place: str | None, lang: str, raw_places: bool) -> str:
    if not place:
        return ""
    return f"[[place:{place}]]" if raw_places else (callout(map_name, place, lang) or place)


def rule_early_deaths(p: Prepared, sid: str, raw_places: bool = False):
    cfg, out = p.cfg, []
    d = p.deaths[(p.deaths["user_steamid"] == sid) & ~p.deaths["after_end"]]
    for side in ("T", "CT"):
        rounds = _side_rounds(p, sid, side)
        if not rounds:
            continue
        early = d[d["round"].isin(rounds) & (d["t"] <= cfg["early_death_s"])]
        rate = len(early) / len(rounds)
        if len(early) >= cfg["early_death_min_count"] and rate >= cfg["early_death_rate_medium"]:
            place = _top_place(early["user_last_place_name"])
            where = f" around {_place_label(p.data.map_name, place, 'en', raw_places)}" if place else ""
            where_zh = f"，多半在 {_place_label(p.data.map_name, place, 'zh', raw_places)}" if place else ""
            sev = "high" if rate >= cfg["early_death_rate_high"] else "medium"
            out.append(_ins("timing", sev,
                f"You died within the first {int(cfg['early_death_s'])}s on {side} side in {len(early)} of {len(rounds)} rounds"
                f" ({rate:.0%}){where}, average {early['t'].mean():.1f}s. Early deaths leave your team playing 4v5 before "
                f"they've used any utility — wait for a flash or a teammate before taking that fight.",
                early["round"], zh=(
                    f"{'T 方' if side == 'T' else 'CT 方'}有 {len(early)}/{len(rounds)} 回合（{rate:.0%}）你在開局 {int(cfg['early_death_s'])} 秒內陣亡"
                    f"{where_zh}，平均 {early['t'].mean():.1f} 秒。過早陣亡讓隊伍在還沒用道具前就 4 打 5——"
                    f"先等閃光或隊友再接這場對槍。"), side=side, avg_time=round(early["t"].mean(), 1), place=place, rate=round(rate, 2)))
    return out


def rule_first_death(p: Prepared, sid: str):
    cfg = p.cfg
    d = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]]
    firsts = d.sort_values("tick").drop_duplicates(["round", "user_side"])
    mine = firsts[firsts["user_steamid"] == sid]
    n = len(set(p.teams[p.teams["steamid"] == sid]["round"]))
    if n == 0 or len(mine) < 3:
        return []
    rate = len(mine) / n
    if rate < cfg["first_death_rate_medium"]:
        return []
    traded = mine["traded"].mean()
    msg = (f"You were your team's first death in {len(mine)} of {n} rounds ({rate:.0%}), on average {mine['t'].mean():.1f}s "
           f"into the round; only {traded:.0%} of those were traded.")
    msg += " If you're the entry, make sure someone is close enough to trade." if traded < 0.5 else " At least your team is trading you."
    zh = (f"你在 {len(mine)}/{n} 回合（{rate:.0%}）是隊上第一個陣亡的，平均在 {mine['t'].mean():.1f} 秒；其中只有 {traded:.0%} 被補槍。"
          + ("如果你是突破手，確保有隊友夠近能補槍。" if traded < 0.5 else "至少隊友有幫你補槍。"))
    return [_ins("timing", "high" if rate >= 0.4 and traded < 0.5 else "medium", msg, mine["round"], zh=zh,
                 rate=round(rate, 2), traded_rate=round(traded, 2), avg_time=round(mine["t"].mean(), 1))]


def rule_opening_duels(p: Prepared, sid: str, raw_places: bool = False):
    cfg = p.cfg
    ok = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]].sort_values("tick").drop_duplicates("round")
    won = ok[ok["attacker_steamid"] == sid]
    lost = ok[ok["user_steamid"] == sid]
    att = len(won) + len(lost)
    if att < cfg["opening_min_attempts"]:
        return []
    wr = len(won) / att
    rounds = list(won["round"]) + list(lost["round"])
    avg_t = pd.concat([won["t"], lost["t"]]).mean()
    if wr <= cfg["opening_winrate_medium"]:
        sev = "high" if wr <= cfg["opening_winrate_high"] else "medium"
        place = _top_place(lost["user_last_place_name"])
        where = f" Most lost duels were around {_place_label(p.data.map_name, place, 'en', raw_places)}." if place else ""
        where_zh = f"大多輸在 {_place_label(p.data.map_name, place, 'zh', raw_places)}。" if place else ""
        return [_ins("timing", sev,
            f"You lost {len(lost)} of {att} opening duels ({wr:.0%} won), average {avg_t:.1f}s into the round.{where} "
            f"Consider letting a teammate take first contact or using utility to isolate the duel.",
            lost["round"], zh=(f"首殺對決輸了 {len(lost)}/{att} 次（勝率 {wr:.0%}），平均在回合 {avg_t:.1f} 秒。"
                               f"{where_zh}可以讓隊友先接觸，或用道具把對槍拆成一對一。"),
            won=len(won), lost=len(lost), avg_time=round(avg_t, 1), place=place)]
    if wr >= 0.6:
        return [_ins("combat", "positive",
            f"Strong opening duels: won {len(won)} of {att} ({wr:.0%}), average {avg_t:.1f}s into the round.",
            rounds, zh=f"首殺對決很強：{att} 次贏 {len(won)} 次（{wr:.0%}），平均在回合 {avg_t:.1f} 秒。", won=len(won), lost=len(lost))]
    return []


def rule_untraded(p: Prepared, sid: str):
    cfg = p.cfg
    d = p.deaths[(p.deaths["user_steamid"] == sid) & p.deaths["enemy_kill"] & ~p.deaths["after_end"]]
    if len(d) < cfg["untraded_min_deaths"]:
        return []
    un = d[~d["traded"]]
    rate = len(un) / len(d)
    # compare with everyone in the match: low trade rates are normal in pugs
    allk = p.deaths[p.deaths["enemy_kill"] & ~p.deaths["after_end"]]
    match_rate = 1 - allk["traded"].mean() if len(allk) else rate
    if rate < max(cfg["untraded_rate_medium"], match_rate + cfg["untraded_vs_match_margin"]):
        return []
    sev = "high" if rate >= max(cfg["untraded_rate_high"], match_rate + 2 * cfg["untraded_vs_match_margin"]) else "medium"
    return [_ins("teamplay", sev,
        f"{len(un)} of your {len(d)} deaths ({rate:.0%}) were not traded within {int(cfg['trade_window_s'])}s, "
        f"vs {match_rate:.0%} for the lobby overall. You're often fighting too far from teammates — "
        f"play closer or wait for support before peeking.",
        un["round"], zh=(f"你的 {len(d)} 次陣亡中有 {len(un)} 次（{rate:.0%}）沒有在 {int(cfg['trade_window_s'])} 秒內被補槍，"
                         f"全場平均是 {match_rate:.0%}。你常離隊友太遠——靠近一點或等支援再拉。"),
        rate=round(rate, 2), match_rate=round(match_rate, 2))]


def rule_utility_timing(p: Prepared, sid: str):
    cfg = p.cfg
    u = utility_on_time(p)
    u = u[u["steamid"] == sid]
    if len(u) < cfg["utility_min_throws"]:
        return []
    score = int(round(100 * u["on_time"].mean()))
    late = u[~u["on_time"]]
    out = []
    if score <= cfg["utility_score_medium"]:
        by_type = late["type"].value_counts().to_dict()
        sev = "high" if score <= cfg["utility_score_high"] else "medium"
        out.append(_ins("utility", sev,
            f"Utility timing score {score}/100: {len(late)} of {len(u)} grenades were thrown after the round's first fight "
            f"had already started (and not as part of an execute or retake). Throw it to set up the fight, not in reaction to it.",
            late["round"], zh=(f"道具時機分數 {score}/100：{len(u)} 顆道具中有 {len(late)} 顆是在回合第一波交火開始後才丟"
                               f"（且不是配合進點或回防）。道具要用來創造對槍，而不是對槍後才補。"), score=score, late_by_type=by_type))
    # T rounds without any utility from the player
    t_rounds = _side_rounds(p, sid, "T")
    no_util = sorted(r for r in t_rounds if not (u["round"] == r).any())
    if t_rounds and len(no_util) >= max(3, len(t_rounds) * 0.4):
        out.append(_ins("utility", "medium",
            f"You threw no utility in {len(no_util)} of {len(t_rounds)} T rounds.", no_util,
            zh=f"T 方 {len(t_rounds)} 回合中有 {len(no_util)} 回合你完全沒丟道具。"))
    return out


def rule_flashes(p: Prepared, sid: str):
    cfg = p.cfg
    flashes = p.utility[(p.utility["steamid"] == sid) & (p.utility["type"] == "flash")]
    if len(flashes) < cfg["flash_min_thrown"] or p.blinds.empty:
        return []
    bl = p.blinds[(p.blinds["attacker_steamid"] == sid) & (p.blinds["user_steamid"] != sid)]
    enemy = bl[bl["user_side"] != bl["attacker_side"]]["blind_duration"].sum()
    team = bl[bl["user_side"] == bl["attacker_side"]]
    per = enemy / len(flashes)
    out = []
    if team["blind_duration"].sum() > max(enemy * cfg["teamflash_ratio_high"], 5):
        out.append(_ins("utility", "high",
            f"Your flashes blinded teammates for {team['blind_duration'].sum():.1f}s in total vs {enemy:.1f}s on enemies. "
            f"Check teammates' positions or call your flashes.", team["round"].unique(),
            zh=f"你的閃光共閃到隊友 {team['blind_duration'].sum():.1f} 秒，閃到敵人只有 {enemy:.1f} 秒。丟之前看隊友位置或先報閃。",
            team_blind_s=round(team['blind_duration'].sum(), 1), enemy_blind_s=round(enemy, 1)))
    if per < cfg["flash_low_enemy_blind_s"]:
        out.append(_ins("utility", "medium",
            f"Your {len(flashes)} flashes averaged only {per:.2f}s of enemy blindness each. Learn pop-flash lineups for the "
            f"positions you take.", flashes["round"].unique(), per_flash=round(per, 2),
            zh=f"你的 {len(flashes)} 顆閃光平均每顆只讓敵人致盲 {per:.2f} 秒。為常站的位置練幾個瞬爆閃。"))
    elif per >= 2.5:
        out.append(_ins("utility", "positive", f"Effective flashes: {per:.2f}s of enemy blindness per flash.",
                        zh=f"閃光很有效：每顆平均致盲敵人 {per:.2f} 秒。"))
    return out


def rule_team_pace(p: Prepared, sid: str):
    """Team-level T-side timing: late plants and slow first contact in lost rounds."""
    cfg, out = p.cfg, []
    t_rounds = _side_rounds(p, sid, "T")
    if not t_rounds:
        return out
    pl = p.plants[p.plants["round"].isin(t_rounds)]
    if len(pl) >= cfg["late_plant_min_plants"] and pl["t"].mean() >= cfg["late_plant_s"]:
        out.append(_ins("timing", "medium",
            f"On T side your team planted on average {pl['t'].mean():.0f}s into the round. Late executes give CTs time to "
            f"rotate and leave little time to recover if the first hit fails.", pl["round"],
            avg_plant_time=round(pl["t"].mean(), 1),
            zh=f"T 方你們平均在回合 {pl['t'].mean():.0f} 秒才下包。太晚進點讓 CT 有時間回防，第一波失敗也沒時間補救。"))
    rr = p.rounds.set_index("round")
    fc = p.contacts.set_index("round")["t"]
    won = [r for r in t_rounds if rr.loc[r, "winner"] == "T" and r in fc.index]
    lost = [r for r in t_rounds if rr.loc[r, "winner"] == "CT" and r in fc.index]
    if len(won) >= 3 and len(lost) >= 3:
        w, l = fc.loc[won].mean(), fc.loc[lost].mean()
        if abs(w - l) >= 8:
            faster = "earlier" if l < w else "later"
            out.append(_ins("timing", "medium",
                f"On T side, first contact came {abs(w-l):.0f}s {faster} in lost rounds ({l:.0f}s) than in won rounds ({w:.0f}s)."
                + (" Your team tends to lose rounds where it takes contact early without utility." if l < w else
                   " Slow, passive T rounds are costing you — commit to a plan earlier."),
                lost, won_avg=round(w, 1), lost_avg=round(l, 1),
                zh=(f"T 方輸的回合第一次接觸平均在 {l:.0f} 秒，贏的回合在 {w:.0f} 秒，相差 {abs(w-l):.0f} 秒。"
                    + ("你們常在沒用道具前就太早接觸而輸掉回合。" if l < w else "太慢、太被動的 T 回合讓你們輸——早點決定戰術。"))))
    return out


RULES = [rule_early_deaths, rule_first_death, rule_opening_duels, rule_untraded,
         rule_utility_timing, rule_flashes, rule_team_pace]
SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "positive": 3}


def generate_insights(p: Prepared, steamid: str, raw_places: bool = False) -> list[dict]:
    out = []
    for rule in RULES:
        try:
            kwargs = {"raw_places": raw_places} if raw_places and "raw_places" in rule.__code__.co_varnames else {}
            for ins in rule(p, steamid, **kwargs):
                key = rule.__name__.replace("rule_", "")
                side = ins["evidence"].get("side")
                if ins["severity"] == "positive":
                    key += "_good"
                elif "blinded teammates" in ins["message"]:
                    key = "team_flashes"
                elif "no utility" in ins["message"]:
                    key = "no_utility_t"
                elif "planted on average" in ins["message"]:
                    key = "late_plant"
                elif "first contact came" in ins["message"]:
                    key = "contact_timing_t"
                ins["key"] = f"{key}_{side}" if side else key
                out.append(ins)
        except Exception as e:  # never let one rule break the report
            p.data.warnings.append(f"insight rule {rule.__name__} failed: {e}")
    return sorted(out, key=lambda i: SEVERITY_ORDER.get(i["severity"], 9))

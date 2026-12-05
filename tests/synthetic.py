"""Build small fake DemoData objects so the analysis can be tested without a .dem file."""
import pandas as pd

from cs2analyzer.model import DemoData
from cs2analyzer.normalize import normalize_event_df

TR = 64
T_TEAM = [("1", "alice"), ("2", "bob"), ("3", "carl"), ("4", "dave"), ("5", "eve")]
CT_TEAM = [("6", "fay"), ("7", "gus"), ("8", "hal"), ("9", "ivy"), ("10", "jon")]


class Builder:
    """Rounds are 120 s windows; freeze end at window start + 15 s."""

    def __init__(self, n_rounds=6, with_round_end=True, swap_at=None):
        self.n = n_rounds
        self.with_round_end = with_round_end
        self.swap_at = swap_at
        self.ev = {k: [] for k in ["player_death", "player_hurt", "weapon_fire", "player_blind",
                                   "bomb_planted", "bomb_defused", "round_freeze_end", "round_end",
                                   "round_officially_ended", "round_announce_match_start"]}
        self.winners = {}
        self.ev["round_announce_match_start"].append({"tick": 100})

    def fe(self, r):
        return 1000 + (r - 1) * 140 * TR

    def tick(self, r, t):
        return int(self.fe(r) + t * TR)

    def side_of(self, r, sid):
        t_side = {s for s, _ in T_TEAM}
        swapped = self.swap_at is not None and r > self.swap_at
        is_t = (sid in t_side) != swapped
        return "T" if is_t else "CT"

    def name(self, sid):
        return dict(T_TEAM + CT_TEAM)[sid]

    def kill(self, r, t, killer, victim, weapon="ak47", hs=False, place="Mid"):
        self.ev["player_death"].append({
            "tick": self.tick(r, t), "attacker_steamid": killer, "attacker_name": self.name(killer) if killer else None,
            "user_steamid": victim, "user_name": self.name(victim), "weapon": f"weapon_{weapon}", "headshot": hs,
            "user_last_place_name": place, "attacker_last_place_name": place, "assister_steamid": None, "assister_name": None,
            "total_rounds_played": r - 1, "is_warmup_period": False})
        self.hurt(r, t - 0.01, killer, victim, 100, weapon)

    def hurt(self, r, t, attacker, victim, dmg, weapon="ak47"):
        self.ev["player_hurt"].append({
            "tick": self.tick(r, t), "attacker_steamid": attacker, "attacker_name": self.name(attacker) if attacker else None,
            "user_steamid": victim, "user_name": self.name(victim), "dmg_health": dmg, "weapon": weapon,
            "health": 0, "total_rounds_played": r - 1, "is_warmup_period": False})

    def nade(self, r, t, sid, kind="flashbang"):
        self.ev["weapon_fire"].append({"tick": self.tick(r, t), "user_steamid": sid, "user_name": self.name(sid),
                                       "weapon": f"weapon_{kind}", "is_warmup_period": False})

    def blind(self, r, t, attacker, victim, dur):
        self.ev["player_blind"].append({"tick": self.tick(r, t), "attacker_steamid": attacker, "attacker_name": self.name(attacker),
                                        "user_steamid": victim, "user_name": self.name(victim), "blind_duration": dur})

    def plant(self, r, t, sid, place="BombsiteA"):
        self.ev["bomb_planted"].append({"tick": self.tick(r, t), "user_steamid": sid, "user_name": self.name(sid),
                                        "user_last_place_name": place, "site": 951})

    def win(self, r, side):
        self.winners[r] = side

    def build(self, source="perfectworld"):
        rows_teams = []
        scores = []
        score = {"A": 0, "B": 0}
        for r in range(1, self.n + 1):
            self.ev["round_freeze_end"].append({"tick": self.fe(r), "total_rounds_played": r - 1, "is_warmup_period": False})
            end = self.tick(r, 110)
            w = self.winners.get(r, "CT")
            if self.with_round_end:
                self.ev["round_end"].append({"tick": end, "winner": 2 if w == "T" else 3, "reason": "t_killed"})
            self.ev["round_officially_ended"].append({"tick": end + 7 * TR})
            for sid, nm in T_TEAM + CT_TEAM:
                rows_teams.append({"round": r, "steamid": sid, "name": nm, "side": self.side_of(r, sid)})
            # team A = original T team
            winner_team = "A" if (self.side_of(r, "1") == w) else "B"
            score[winner_team] += 1
            oe = end if self.with_round_end else end + 7 * TR
            for sid, _ in T_TEAM + CT_TEAM:
                team = "A" if sid in {s for s, _ in T_TEAM} else "B"
                scores.append({"tick": oe, "steamid": sid, "team_rounds_total": score[team]})
        events = {k: normalize_event_df(pd.DataFrame(v)) if v else pd.DataFrame(columns=["tick"]) for k, v in self.ev.items()}
        if not self.with_round_end:
            events.pop("round_end")
        players = pd.DataFrame([{"steamid": s, "name": n} for s, n in T_TEAM + CT_TEAM])
        return DemoData(header={"map_name": "de_test", "server_name": "完美世界竞技平台"}, events=events, players=players,
                        tickrate=TR, source=source, round_teams=pd.DataFrame(rows_teams),
                        round_scores=pd.DataFrame(scores))

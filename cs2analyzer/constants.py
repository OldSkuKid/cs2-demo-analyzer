DEFAULT_TICKRATE = 64.0

# weapon name (without "weapon_" prefix) -> utility type
GRENADES = {
    "flashbang": "flash",
    "smokegrenade": "smoke",
    "hegrenade": "he",
    "molotov": "molotov",
    "incgrenade": "molotov",
    "decoy": "decoy",
}

DETONATE_EVENTS = {
    "flashbang_detonate": "flash",
    "smokegrenade_detonate": "smoke",
    "hegrenade_detonate": "he",
    "molotov_detonate": "molotov",
    "inferno_startburn": "molotov",
    "decoy_started": "decoy",
}

EVENTS = [
    "player_death", "player_hurt", "weapon_fire", "weapon_reload", "player_blind", "player_spawn",
    "flashbang_detonate", "hegrenade_detonate", "smokegrenade_detonate", "smokegrenade_expired",
    "inferno_startburn", "inferno_expire",
    "bomb_planted", "bomb_begindefuse", "bomb_defused", "bomb_exploded",
    "round_start", "round_end", "round_freeze_end", "round_officially_ended",
    "round_prestart", "round_announce_match_start", "cs_win_panel_match",
    "player_jump",
]

EVENT_PLAYER_PROPS = ["X", "Y", "Z", "team_num", "last_place_name"]
EVENT_OTHER_PROPS = ["total_rounds_played", "is_warmup_period"]

TICK_PROPS = [
    "X", "Y", "Z", "pitch", "yaw",
    "velocity_X", "velocity_Y", "velocity_Z",
    "health", "armor_value", "active_weapon_name",
    "is_scoped", "flash_duration", "team_num",
]

# Tunable thresholds for the insight engine.
INSIGHT_CONFIG = {
    "early_death_s": 20.0,        # death within N seconds of freeze end counts as "early"
    "early_death_min_count": 3,
    "early_death_rate_medium": 0.25,
    "early_death_rate_high": 0.40,
    "trade_window_s": 5.0,
    "trade_range_units": 1000.0,  # a teammate within ~19 m when you die could have traded you
    "untraded_min_deaths": 5,
    "untraded_rate_medium": 0.70,
    "untraded_rate_high": 0.85,
    "untraded_vs_match_margin": 0.10,
    "opening_min_attempts": 4,
    "opening_winrate_medium": 0.40,
    "opening_winrate_high": 0.25,
    "first_death_rate_medium": 0.25,
    "utility_contact_grace_s": 3.0,   # utility up to N s after first contact still counts as on time
    "utility_preplant_window_s": 25.0,
    "utility_score_medium": 50,
    "utility_score_high": 30,
    "utility_min_throws": 5,
    "late_plant_s": 70.0,
    "late_plant_min_plants": 3,
    "flash_min_thrown": 4,
    "flash_low_enemy_blind_s": 1.0,
    "teamflash_ratio_high": 0.5,
    "slow_contact_s": 45.0,
}

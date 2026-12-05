# CS2 Demo Analyzer

A local, fully offline CS2 demo analyzer that tells you **when, where and why you die, how you aim and how you move**, instead of making you watch the replay.
It works with Perfect World (完美世界) demos out of the box, including the zipped files the PW client saves, and also handles Valve, FACEIT and 5E demos.
The interface is in Chinese by default, and you can switch it to English at the bottom of the sidebar.

## Quick start (Windows)

1. Install Python 3.11 or newer from <https://www.python.org/downloads/>, and tick "Add python.exe to PATH" during setup.
2. Download the latest `cs2-demo-analyzer-vX.Y.Z.zip` from [Releases](https://github.com/OldSkuKid/cs2-demo-analyzer/releases) and unzip it anywhere, for example `C:\Users\<you>\cs2-demo-analyzer-v1.3.0`.
3. Double-click **`start.bat`**. The first run sets up a private Python environment, which takes a few minutes and needs internet once. After that, the app opens in your browser at <http://127.0.0.1:8765>.

The app reads `%APPDATA%\Wmpvp\demo` by default, which is where the Perfect World client stores demos. You can change the folder and your in-game name (or SteamID64) under **Settings**. Set the name once on first launch.

Every new demo in the folder is **imported automatically in the background**, using several CPU cores, and a progress bar appears in the sidebar. A demo takes 5 to 10 seconds. After that, everything is read from a local DuckDB database (`%USERPROFILE%\.cs2analyzer\history.duckdb`), so pages stay fast with hundreds or thousands of demos. Click **Import new demos** after a play session, or just restart the app.

Everything runs on your PC, and nothing is uploaded. Close the black console window to quit. On first start the app tries to download the official map radar images once, through awpy. If that fails, it draws the map outline from where players walked instead.

## What you get

### 我的總覽 / My overview (5-pillar coaching workspace, Feature Guide & `Ctrl+K`)
Filter by map and by your last 10, 20 or 50 matches, press **`Ctrl+K`** to jump straight to any metric/player/match, or click **`?`** in the sidebar for the goal-oriented **Feature Guide**:

- **個人教練 / Personal Coach Hub:**
  - **5-Pillar Clickable Profile:** Aim, Positioning, Utility, Opening, and Clutch & Impact scores (`0–100`).
  - **Active Mission Tracker & Adaptive 10-Min Warmup:** Lock one high-ROI habit to track match-by-match (`✓`/`✗`) alongside a dynamically tailored warmup routine, plus an auto-appearing **Post-Match Digest** toast whenever a new demo finishes importing.
  - **Root-Cause Leaks & Smart Film Room (with Inline 8s Loop Preview):** Ranked by rounds lost per match (`greed_repeek`, man-advantage throws, close-vs-long crouch split, spot pre-aim blindspots) with inline **8s looping mini-replay** modals contrasting your mistakes against your own winning rounds.
  - **Win vs. Loss Fingerprint & Mental Monitor:** Compares *your* wins vs *your* losses, session fatigue (`Game 1`–`Game 4+`), and post-loss tilt, plus 1-click **AI Coach Dossier Copy**, **Shareable Player Card PNG Export** (`1200×630`), and optional local Ollama / API chat.
- **評分與經濟 / Ratings & Economy:** **HLTV 3.0** (eco-adjusted 6 sub-ratings + Trade Denials), **HLTV 2.0**, **Leetify `+/-`**, **RWS**, **Playstyle DNA**, a 5-axis Skill Radar Chart with **Rank Target Benchmarks (`PW B+ / A / S`) & Friend PK** overlay, **WPA Buy-vs-Buy Economy Matrix**, **1vX Clutch & Retake Anatomy** (`1v1/1v2/1v3+`, post-plant vs CT retake), and Progress trends.
- **槍法與對槍 / Mechanics:**
  - **Time-to-damage & pre-aim error:** reaction ms from enemy visibility (`spotted`) to first hit, crosshair angular error before shooting (`pre_aim_deg`), and distribution histograms.
  - **Per-Weapon Spray Recoil Drift:** median `h_off`/`v_off` trajectory and hit % for bullets `1–10` across AK-47, M4, SMGs, and rifles plotted on the target silhouette.
  - **Bullet placement:** where your crosshair was on the enemy's body for your first bullet and during sprays. Green is a hit, red is a miss. The first bullet has no recoil, so this is your crosshair placement. It includes the median first-bullet height (the head is at about 64).
  - **Where your hits land:** head, chest, stomach, arms and legs.
  - **How many shots until you hit:** per weapon class, the first-bullet hit rate, which bullet landed first, how many bullets the kill took, headshot kills, and accuracy by bullet number in the spray.
  - **Movement:** first shot fired while moving (no counter-strafe), strafing during the spray, crouching during the spray, jump shots, jumps per round, and the time from stopping to the first shot (a good counter-strafe is 100-200 ms).
  - **How you peek:** short peek, holding an angle, wide swing, jiggle, or still moving. For each one you see how often you landed the first bullet and how often you won the fight.
- **Mistakes ("wrong keys"):** died with the knife, a grenade or C4 out, while reloading, flashed or team-flashed, airborne, running, crouching, facing away, with a man advantage, untraded, early, or after running loudly into the fight. Each one links to example rounds.
- **Recurring problems** across matches, a **rating trend** (HLTV 2.0 style), and a **per-map** table.
- **地圖優缺點 / Maps**
  - For each map and side: round win %, K/D, KPR, survival, and opening duels.
  - Roles played (entry, support or lurk on T; anchor, rotate or aggressive on CT), with the win rate for each role.
  - Economy rounds, post-plant spots (with distance to the bomb), and CT rotation timing.
  - Strongest and weakest areas, plus automatic ＋/－ strength and weakness tags.
- **對槍習慣 / Fights**, every number next to the lobby's (the other players in the same matches):
  - One headline sentence: do you win more or fewer fights than the lobby, and which kind of fight is your weakest.
  - "What stands out": the kinds of fights where you are clearly better or worse than the lobby, with lost fights to rewatch (each opens the round's replay).
  - Fights by distance (in metres), by weapon and by round time: your win rate against the lobby's, and the first-bullet hit rate.
  - The first kill of the round: how often your team wins after you get it, and after you die first.
  - What kills you, including the AWP share.
- **戰術習慣 / Playbook** (anti-strat and scouting, for any player, per map and side):
  - Where they are in each time slice of the round, as a heatmap with the top places.
  - A "typical round" timeline showing the most common spot at 5, 10, 15 … 75 s.
  - A **predictability** score.
  - Utility habits: what they throw, from where, to where, at what time, how often, and whether it lands on the same spot every time. Hover a landing place to see every grenade's exact landing spot.
  - Kill and death spots, roles, and plain-language scouting notes.
- **進步追蹤 / Progress:** your earlier matches against your latest, for rating, ADR, KAST, HS%, first deaths, trades, openings, utility timing, crosshair height, moving shots, first-bullet hits and crouch-spraying.
- **道具成效 / Utility:** composite `S`–`D` utility grade and breakdown across flashes (enemies vs teammates blinded, flash assists), HE & molotovs (damage, burn duration, wasted throws), smokes, clickable replay links to best/worst throws, and a collapsible **Interactive Lineup Trajectory Atlas** plotting throw-to-landing vectors on the map radar.
- **隊友配合與對手 / Synergy:** premade teammate win %, mutual 5s trades, duo CT site holds (12–28s proximity), toughest opponents (nemesis), and best head-to-head matchups.
- **經濟與關鍵擊殺 / Economy & impact:** Win Probability Added (`Swing`) per kill and death, buy-vs-enemy-buy matchup matrix, high-impact vs low-leverage kills, biggest round-winning plays, and costliest deaths.

Every table can be sorted by clicking a column header (▲▼). Labels with a dotted underline explain themselves when you hover them. The match list has map, result and date filters, and can show as a table or as cards. The death map stays empty until you pick a map.

### 比賽 / Match
- A hero header with score and result, your rating, your rank in the lobby, and stat cards with ▲▼ against your usual.
- **3 things to work on** and **1 thing that went well**, picked from this match.
- **Round strip:** click any round to open its replay.
- **Insights** next to a **you vs lobby** table, plus a collapsible **Team Economy Curve, Bad Forces & Unused Utility on Death** panel.
- **Aim & movement** for this match only.
- **Timeline:** every round on one axis, with your kills, deaths, teammate and enemy deaths, your grenades, and the plant, defuse or explosion.
- **2D replay:** players moving on the radar with FOV cones, HP bars, flashblind halos, C4 carrier marker, **audible footstep radius rings**, automatic/manual **Upper/Lower floor toggle** (for multi-level maps like `de_nuke`), live armor/helmet/kit/cash/utility HUD cards, smokes, molotovs (exact expiry), clickable killfeed links, `Jump to my death` / `Jump to plant` buttons, keyboard shortcuts (`Space` / `←` / `→`), and `?round=R&t=T` deep linking.
- **Round by round** table and a **scoreboard** for all 10 players with per-round WPA **Swing**. Click any player to open their own overview.

### 玩家 / Players
Every player you've played with or against. Track the ones you care about and add notes. Click a player to open their full profile: the same overview, aim, maps, habits and playbook pages as your own. Use it to scout opponents or study teammates.

## Command line

```bash
pip install -e .
cs2a serve                                      # same app as start.bat (--port, --no-browser)
cs2a list                                       # demos in the PW folder, newest first
cs2a analyze path\to\demo.zip -p "YourName"         # text summary + insights
cs2a analyze demo.dem -p 7656119... -o report.json --json
cs2a parse demo.zip -o out_dir [--ticks] [--format parquet]   # Phase 1 raw tables
```

## How timing is measured

All times are **seconds after freeze-time ends**, which is when players can start moving. The tick rate is 64.

| Insight | Rule (thresholds in `cs2analyzer/constants.py`) |
|---|---|
| Early deaths | You died within 20s on a side in at least 25% of those rounds (at least 3 deaths). Severity is high at 40%. The most common death location is named. |
| First death of the team | You were your team's first death in at least 25% of rounds. The insight also reports how often those deaths were traded. |
| Opening duels | You were involved in at least 4 opening duels. A win rate of 40% or less is flagged, and a win rate of 60% or more is called out as a strength. |
| Untraded deaths | At least 70% of your deaths were not traded within 5s, **and** your rate is at least 10 points worse than the lobby's (low trade rates are normal in pugs). |
| Utility timing score | The share of your grenades that were thrown on time. On time means before the round's first gunfight (with a 3s grace period for T and 10s for CT), or within 25s before your team's plant (T), or within 30s after the plant (CT retake). The score is flagged at 50 or below. |
| No utility on T | You threw no grenades in at least 40% of your T rounds. |
| Flashes | Teammate blind time exceeds 50% of enemy blind time (minimum 5s), or your flashes averaged less than 1s of enemy blindness per flash. |
| Team pace (T) | Your team's average plant time is 70s or later, or first contact differs by at least 8s between won and lost T rounds. |

"First contact" means the first bullet damage or kill between enemies. Grenade and fire damage does not count, because nobody is actually fighting yet.

Utility timings come from the moment of the throw (`weapon_fire` for a grenade), not the moment of detonation.

## Perfect World quirks handled

- Defuses and bomb explosions are often not logged. After a plant, CT can only win by defusing, so defuses are recovered from the last `bomb_begindefuse` (+5s with kit, +10s without) and explosions from plant time + 40s. They are marked "estimated".
- `molotov_detonate` does not exist in CS2; molotov and incendiary timings come from the throw (`weapon_fire`).
- Demos are stored as `<matchid>_0.zip`. They are extracted to a temp folder automatically and deleted after parsing.
- The demos have **no `round_start` or `round_end` events**. Rounds are anchored on `round_freeze_end` and closed by `round_officially_ended` (or `cs_win_panel_match` for the last round). Winners are inferred from changes in each team's score, and the end reason (bomb exploded, defused, elimination, time) from bomb events and deaths.
- Weapon names carry skin tags such as `ak47_txz19`, which are normalized to `ak47`.
- Player names can contain invisible Unicode marks (for example `\u200e`). These are stripped so that name search works.
- Warmup is dropped with `is_warmup_period` and `round_announce_match_start`. Restored or restarted rounds keep only the last attempt.
- If tick data is unavailable, sides are inferred from event team numbers. If `weapon_fire` has no grenades, detonation events are used instead.

## How aim and movement are measured

CS2 demos record no key presses, so these numbers are reconstructed from the data:

- **Bullet placement** comes from the `fire_bullets` event, which gives the exact view angles of every bullet. For each bullet, the enemy closest to the line of fire (within 12°) is taken as the target, and the crosshair point is projected onto a plane through that enemy, in game units. Crouching targets are rescaled to standing height. If a bullet hit someone, that player is the target. Walls are not modelled, so a few shots at enemies behind cover are included.
- **Hits and hitgroups** come from `player_hurt` on the bullet's tick.
- **A fight** is a sequence of bullets with gaps under 0.5 s, aimed at an enemy, with the same weapon.
- **Movement** uses the player's horizontal speed from tick positions. A shot counts as moving above 34% of the weapon's max speed, which is the accurate threshold. Stop → shot is the time between last being above that speed and the first bullet. A **jiggle** is two or more left/right direction changes in the second before the shot. A **wide swing** is at least 80% of max speed and more than 90 units of travel in that second.
- **Running loudly** means 1.5 s or more above 150 u/s, not walking or crouching, in the 3 s before you died. Perfect World demos log footstep events only on jumps, so speed is used instead.

## How roles and the playbook are worked out

- **Positions:** every player's position each second of each live round, with the callout name for that spot. The callout comes from the demo, and every map coordinate is assigned one.
- **Roles:**
  - On T: **entry** if they took the opening duel or the first contact; **lurk** if, for most of 10-45 s, they were more than 900 units from every teammate; otherwise **support**.
  - On CT: **aggressive** if they took the first fight within 30 s; **rotate** if, after settling on a spot (staying within 200 units for 5 s between 8 and 35 s), they left it and got more than 1200 units away within 20 s before the bomb was planted; **retake** if they did that after the plant; otherwise **anchor**.
- **Utility:** each grenade's landing spot comes from its detonation event. It is matched to the throw for the time and the throw position. Landing spots closer than 220 units are grouped together. A group counts as the **same lineup** when the average spread is under 80 units.
- **Predictability:** how often the player is in their single most common spot at 5, 10, 15, 20, 25 and 30 s into the round, averaged and shown out of 100.

## Architecture

```
cs2analyzer/
  loader.py     demoparser2 -> DemoData (events, players, sides per round, scores, tick context, aim). zip support
  context.py    per-tick state at deaths and shots, speed, replay frames
  aim.py        bullet placement, hitgroups, TTD, pre-aim error, fights (shots to hit / kill), counter-strafe, peek type
  normalize.py  column aliases, team/weapon/name/steamid normalization, platform detection
  rounds.py     robust round reconstruction, assign events to rounds, winner/reason inference
  analysis.py   trades, first contact, utility timing, rating, clutches, death context + mistake tags
  utility.py    utility effectiveness, blinds, HE/molotov dmg, smoke/molotov expiry, waste & S-D grading
  synergy.py    teammate win rate, mutual trades, duo CT site holds, nemesis & best opponent matchups
  economy.py    Win Probability Added (WPA) per kill/death, buy-vs-buy matchup matrix, high-impact plays
  ratings.py    HLTV 3.0 (eco-adjusted + Round Swing), Leetify +/-, RWS, 5-pillar radar & archetype DNA
  coach.py      win-vs-loss fingerprint, root-cause mining, fatigue/tilt, Film Room, missions, map cheat sheet, AI dossier
  insights.py   rule-based per-match insights (en + zh, [[place:...]] live tokens)
  overview.py   your all-matches overview + takeaways
  playbook.py   per-round positions, roles, utility throws, post-plant spots, rotations
  habits.py     map strengths/weaknesses, engagement habits, playbook + predictability, progress, coaching card
  report.py     match analysis & precomputed gzipped base report builder/materializer
  history.py    DuckDB history (schema v4): matches, stats, insights, deaths, kills, shots, bullets, bursts, utility, round_impacts, missions
  importer.py   background multi-process import + partial demo replacement tracking
  maps.py       radar transforms, awpy radar download, movement-footprint fallback
  server.py     FastAPI JSON API + serves the web UI
  web/          built React app (source in frontend/, `npm run build`)
  cli.py        `cs2a` command
tests/          synthetic-data tests (no .dem needed) + optional real-demo smoke tests
```

## Callouts

Demos only contain the map's built-in place names (like `House` or `PalaceInterior`). The Chinese view shows the callouts Perfect World players use instead (遺跡, A 二樓), with the original name in small text, and a mini-map when you hover a place. The English view shows English names. Hovering a death place or a grenade landing spot also marks the exact spots on the mini-map.

Perfect World does not publish official callouts, so the defaults are the names most Perfect World players use (from the Perfect World CS site's map guides, 17173, cs2ai.cn and 急速電競's Anubis guide), matched to the map's place names by where players stand in real demos. Covered: Ancient, Anubis, Dust II, Inferno, Mirage and Nuke. Cache needs one imported demo first.

**To rename a place**, open Settings → 報點名稱, pick the map and type the name you use (clear the box to go back to the default). The names are saved in `%USERPROFILE%\.cs2analyzer\callouts.json`, which you can also edit by hand:

```json
{"de_ancient": {"Ruins": "B 外圍"}, "de_mirage": {"Stairs": {"zh": "跳台", "en": "Stairs"}}}
```

`python scripts/unmapped_places.py` lists the place names in your history that have no callout yet.

## Versions and releases

The app version is shown at the bottom of the sidebar and in **Settings**. Versions follow semantic versioning (MAJOR.MINOR.PATCH), and every change is listed in [CHANGELOG.md](CHANGELOG.md).

To update, download the new zip from [Releases](https://github.com/OldSkuKid/cs2-demo-analyzer/releases), unzip it anywhere (next to the old one is fine) and run its `start.bat`. It reuses the Python environment in `%LOCALAPPDATA%\cs2-demo-analyzer\env` (shared by all versions) and only installs packages that are missing or outdated, and your history, settings and parsed demos in `%USERPROFILE%\.cs2analyzer`. Demos are not parsed again: a new version only re-analyzes your matches in the background, and they stay usable meanwhile. You can delete the old version's folder.

Making a release:

```bash
python scripts/bump_version.py 1.4.0        # updates cs2analyzer/__init__.py, frontend/package.json, CHANGELOG.md
# fill in CHANGELOG.md, then rebuild the UI:
cd frontend && npx vite build && cd ..
# commit, open a PR and merge it to main: the Release workflow tags v1.4.0 and publishes
# cs2-demo-analyzer-v1.4.0.zip with the notes from CHANGELOG.md
```

## Tests

```bash
pip install -e ".[dev]"
pytest
set CS2A_TEST_DEMO=%APPDATA%\Wmpvp\demo\<id>_0.zip && pytest tests/test_real_demo.py
```

## Roadmap

The backlog lives in [GitHub Issues](https://github.com/OldSkuKid/cs2-demo-analyzer/issues), labelled by type (`bug`, `feature`, `ux`, `perf`, `callouts`, `tech-debt`) and priority (`P1` do next, `P2` soon, `P3` later). Ideas for later: a per-round economy timeline chart, grenade lineup map overlays, and wallbang / smoke-kill filtering using map geometry.

## Credits

Event icons from [game-icons.net](https://game-icons.net) by Lorc, Delapouite and contributors, licensed under [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) (recolored). Map data and radar images via [awpy](https://github.com/pnxenopoulos/awpy). Built with demoparser2, DuckDB, FastAPI, React and Recharts.

## License

GPL-3.0. See [LICENSE](LICENSE).

No demos, parsed data or match history are stored in this repository. Your history lives in `~/.cs2analyzer` on your own PC.

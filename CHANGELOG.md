# Changelog

All notable changes, newest first. Versions follow [semantic versioning](https://semver.org): MAJOR.MINOR.PATCH.
Download a version from the [Releases](https://github.com/OldSkuKid/cs2-demo-analyzer/releases) page.
A new version only re-analyzes your matches (from the saved parse, never re-parsing demos) when it changes the analysis; otherwise it starts with nothing to redo. Your tracked players are always kept.

## [1.9.1] - 2026-12-05

Coach card audit: every number, example clip and sentence now matches the data behind it.

### Fixed
- "開局 20 秒內暴斃": the example clips came from any early death on that map and side (e.g. Nuke 正門 / A 包點 on a card about 外場). They now come only from the spot the card names. "乾拉" is no longer claimed: a clip says "還沒丟任何道具" only when you really had not thrown any utility yet that round (before it counted utility thrown any time in the round). The text says these are your own numbers and compares them with the other players in your matches; the card only appears when your rate is above theirs.
- Pre-aim card: example clips could show 1–3° on a card complaining about 7°. Examples now are fights at that spot where your crosshair was at least as far off as the card says, deaths first.
- Man-advantage card: the "good example" was any kill in a won round; it is now a kill you made while your team was ahead. "孤立" (isolated) is no longer claimed: it says untraded, which is what is measured.
- Crouch-spray and first-shot cards: "被秒", "一發收下" and "錯失第一發" were not measured; the wording now says what is (died in that fight / got the kill after stopping). Sample sizes are shown for every percentage.
- The red chip "-0.46 回合/場" now reads "你每場約少贏 0.46 回合", with a tip saying it is your own estimate. For the crouch-spray, pre-aim and first-shot cards it was a fixed guess per fight; it is now the real win-chance cost of the deaths behind the card. Cards that cost less than 0.1 round per match are not shown. Minimum values that were added to every card's cost were removed.
- The rounds-lost number counts only what is above the other players in your matches (early deaths, man-advantage deaths, re-peeks), or the extra fights you would have won (crouch spray vs standing, moving vs stopped first shot). The crouch-spray and first-shot cards need a gap of at least 5 points, and the crouch-spray card no longer uses an assumed 45% when there were too few standing fights.
- Cheat sheet: a teammate is only listed when you win more rounds with them on that map than your own average there, and the line shows both numbers.
- Match insights no longer claim "before using any utility" for early deaths and early contact, which was not checked.

### Changed
- A new app version only re-analyzes matches when the analysis itself changed (`ANALYSIS_VERSION`). This version changes it once (match insight wording), using your saved parse: no demo is parsed again.
- New `cs2analyzer.audit` (`python -m cs2analyzer.audit`) checks every coach card and cheat sheet for impossible percentages, missing or wrong example clips, and spots listed as both strong and losing. The tests run it too.

## [1.9.0] - 2026-12-05

### Changed
- Updating no longer re-parses your demos. Parsed demos are cached by parse format instead of by app version, so a new version reuses them (and adopts the cache of 1.8.0–1.8.2). It only re-analyzes your matches from that cache: a few seconds per match, several at once, newest first.
- While that runs, all your matches stay visible and usable. The sidebar says "Updating analysis" instead of "Importing demos".
- `start.bat` reuses an existing installation. The Python environment now lives in `%LOCALAPPDATA%\cs2-demo-analyzer\env` and is shared by every version. Every start checks each required package against what is installed (`scripts/env_setup.py`) and installs only what is missing or outdated, so nothing is reinstalled when nothing changed. On the first start after an older version, the packages of that version's `.venv` (in the same folder or a folder next to it) are copied into the shared environment instead of downloaded again.
- Your data stays in `%USERPROFILE%\.cs2analyzer` (settings, history, parse cache), outside the app folder, as before.

### Fixed
- The coach's "re-peeking after a kill" (貪第二槍) advice showed for nearly every player, with an impossible number (e.g. "1598% win probability"). Every death within 5.5 s of your own kill is now classified from the replay positions: who moved into the fight in the half second before it started. Only a real re-peek counts (you moved out while your killer held still, and nobody traded you). Being swung on, both peeking, mutual holds, being traded back in the same fight (within 1 s of your kill), last-alive or retake fights and grenade deaths are no longer called greed. The advice shows the breakdown, a rate per 100 kills next to the other players in your matches, and the average win-chance cost per time instead of a sum. It only appears when you do it at least 4 times and more often than the lobby.
- Map cheat sheet: a place could be listed as both a strong spot and a losing spot (e.g. CT 中路 16-7 and 8-7), because the losing list counted kills by where your victim stood. Both now count kills by where you stood, a losing spot needs clearly more deaths than kills, and the two lines are worded differently ("你在這裡打得好" vs "你在這裡吃虧"). A losing spot now shows the data behind it: how many of those deaths had no teammate within ~13 m, how many were not traded, and the time range of half of them. "Go with a teammate" is only said when most of those deaths really were alone. Every line has replay links to the rounds behind it.
- New column `deaths.after_kill` is added in place: no history rebuild. Existing matches are re-analyzed once from the parse cache.

## [1.8.2] - 2026-12-05

Fixes from the v1.8.1 audit.

### Fixed
- Match scores are counted per team, not T wins vs CT wins: teams swap sides at halftime, so scores like 11 : 7 or 17 : 7 in MR12 were wrong. The match list shows your team first (green win / red loss), the match page shows "our team : opponents" and a halftime divider between the halves.
- A demo that stops in the middle of a round no longer counts that unfinished round (score 5 : 6 with 12 rounds).
- Perfect World demos: a round now ends when it is decided (last kill, defuse, explosion), not ~7 s later when everyone respawns. The 2D replay no longer runs into the next round's freeze time with everybody alive and next round's money and guns.
- Match page: when you are not in the match (or your name isn't set) it says so and lets you pick a player, instead of a table full of "–" and "no obvious problems".
- Coach: the "shooting while moving" leak is only shown when stopping actually wins you more fights (it could say 24% → "drops to" 25%); skill deltas use the rounded numbers shown (47 vs 58 is −11).
- W/L header counts draws; the economy matchup table keeps rounds with an unknown buy, so its K and D add up to your totals.
- Win-probability swing takes the clock into account (time left to plant, time left to defuse), so 1v1s are no longer always ±50% and post-plant 1v1s ±70%.
- Cheat sheet: "per round" instead of "per match" for kills per round.
- Demos that were still downloading when the app scanned the folder could stay "waiting" forever; they are now picked up on the next retry.
- The sidebar explains when the history has more matches than the folder has demos (Perfect World deletes old demos; their analysis is kept).

### UI
- Chinese UI shows Chinese map names (荒漠迷城, 炙熱沙城 II, ...), weapon names, platform (完美世界) and callouts without the raw nav-mesh id; "1v1 post-plant", "off-frame", "head", "Rifler", "Versatile" and similar are translated.
- 2D replay: time / round length next to the scrubber, name tags no longer pile on top of each other in spawn, kill feed no longer clipped.
- Skill radar: the top label no longer collides with the 100 tick; HLTV 3.0 uses the same big number as the cards next to it.
- Aim tab: the 7 cards fit one row (or 4 + 3); one colour per hit area in both the scatter plot and the "where your hits land" bars (head blue, body green, limbs light green, miss red). The scatter is titled "crosshair at the shot" and explains why some dots sit outside / on the body.
- Match page: column header for your own stats. Match list: green/red/yellow score pills and date presets with YYYY-MM-DD typing. K / D no longer wraps. Percentages are whole numbers everywhere.

### Changed
- "Not traded" is no longer listed as the cause of almost every death. A missed trade now means a living teammate was within ~10 m and your killer survived, and it is no longer a row in the mistakes list, the death-spot table or recurring problems.
- Trade stats live in one place (Team & opponents → teammates table). They were repeated in highlights, coach advice, first-death insights and the trend list.
- Small samples are no longer advice: cheat-sheet roles and duo holds need 15+ rounds, strong/weak spots 12+ fights; "rotator" / "retaker" are not suggested as a pre-round plan; best teammate needs 3+ matches together; rivals must be met in 2+ matches; CT duo holds need 10+ rounds.
- Cheat-sheet spot advice says what it measures ("deaths usually 50 s after the round starts") instead of "about 50 s cautious solo".

## [1.8.1] - 2026-12-05

### Changed
- Your overview, ratings and coach page are worked out in the background when the app starts and after each import, so the first page opens at once (was about 3 s).
- The overview and ratings share the aim numbers instead of computing them twice.
- AI coach chat: waits up to 3 minutes for a local model (was 30 s, too short for a 7B model on a CPU), and says plainly when the API key or model name is wrong instead of failing silently.
- Import is about 20% faster (19 demos: 201 s → 157 s): per-round roles and positions are computed per player instead of by scanning the whole round each time. Output is identical.

## [1.8.0] - 2026-12-05

### Added
- **Interactive Goal-Oriented Feature Guide (`FeatureGuide.jsx` + `?` button / `Ctrl+K`):** Slide-over goal-based navigation guide linking directly (with auto-expanding `?open=` sections) to every deep analytics tool while keeping default views calm and uncluttered.
- **Lineup Trajectory Atlas (`playbook.py` `throw_x`/`throw_y` + `LineupAtlas.jsx`):** Reconstructs origin-to-landing throw vectors across grenades (`smoke`/`flash`/`molotov`/`he`), filterable by map/side/type/effective, with interactive radar inspection and 1-click replay jumps.
- **Per-Weapon Spray Recoil Drift (`aim.py` `recoil_drift` + `AimPanel.jsx`):** Charts median `h_off`/`v_off` bullet placement and hit rate for bullets `1..10` across your top automatic weapons against the standing target silhouette, with bilingual mid-spray diagnostics (`bullets 4..8`).
- **1vX Clutch & Retake Anatomy (`history.py` schema v5 `clutches` table + `economy.py` `clutch_anatomy` + `EconomyPanel.jsx`):** Breaks down clutch conversion rates by opponents remaining (`1v1`, `1v2`, `1v3+`) vs lobby, by bomb context (`T post-plant`, `CT retake`, `Pre-plant`), and lists replay links to clutch rounds.
- **Match Team Economy Timeline & Unused Utility on Death (`economy.py` `match_economy_timeline` + `report.py` + `MatchEconomyChart.jsx`):** Plots per-round T vs CT equipment curves, flags risky force buys against full-bought opponents (`bad_force_t`/`bad_force_ct`), and shows average unthrown utility `$` remaining on death per player.
- **Rank Target Benchmarks & Friend Radar PK (`ratings.py` + `RatingsPanel.jsx`):** Compare your 5-Pillar Radar against Premier 10K / PW B+, Premier 15K / PW A, FACEIT Lv10 / PW S benchmarks, or any tracked/played player in your database.
- **Film Room 8s Loop Mini-Replay (`MiniReplayModal.jsx` + `CoachHub.jsx`):** Preview 8-second looping mistake clips vs your own Gold-Standard rounds inline inside the Personal Coach Hub without leaving the page.
- **2D Replay Footstep Audio Rings & Multi-Level Radar (`server.py` 14-field tracks + `Replay.jsx` + `MapCanvas.jsx`):** Renders ~1050 u audible footstep rings when `speed >= 150 u/s` and adds automatic/manual Upper/Lower radar floor switching (`de_nuke` `lower_z`) with vertical opacity/arrow indicators.
- **Post-Match Companion Digest & Shareable Player Card PNG (`GET /api/digest/{steamid}`, `App.jsx`, `PlayerCardExport.js`):** Auto-shows a bottom-right digest toast when a new demo finishes importing (with match result, HLTV 3.0, and active mission pass/fail), plus 1-click `1200x630` PNG Player Card export in Coach Hub and Ratings.

### Changed
- **FastAPI `lifespan` & Schema v5:** Migrated `@app.on_event("startup")` to FastAPI `@asynccontextmanager lifespan`, and bumped DuckDB `SCHEMA_VERSION` to `"5"` (`throw_x`/`throw_y` columns on `utility` + `clutches` table).
- **UI Loading & Response Speed (`server.py`, `history.py`, `coach.py`, `overview.py`, `api.js`, `App.jsx`):** Added HTTP `GZipMiddleware`, DB-version-keyed single-flight backend response cache (sharing `ratings` across `/api/ratings` and `/api/coach`), slimmed `death_points`, frontend LRU + in-flight GET cache with `.peek()` zero-flash switching, `<LazyDetails>` deferred panel rendering, and lazy route/modal code splitting (`Matches`, `Match`, `Players`, `Settings`, `CommandPalette`, `FeatureGuide`, `MiniReplayModal`, `LineupAtlas`, `PlayerCardExport`).

### Fixed
- Match page no longer errors when you weren't in that match and another player has a blank name.
- Overview no longer errors when filtering by a map you haven't played.
- Broken files get a clear reason in the import list ("not a readable CS2 demo", "fewer than 3 rounds"), demos with under 3 played rounds are skipped, and a parser crash on one file no longer stops the rest of the import.
- Esc closes the feature guide, AI coach drawer and mini replay. Grenades show Chinese names in the replay HUD; the cheat-sheet tab is translated.

### Tests
- CI runs the tests and the frontend build on every pull request.
- The real-demo test follows the match length instead of assuming 20+ rounds.

## [1.7.0] - 2026-12-05

### Added
- **Multi-System CS2 Ratings Engine (`ratings.py` + `評分與經濟` → `多維評分雷達`):**
  - **HLTV 3.0-style Rating & 6 Sub-Ratings:** Eco-adjusted kill weighting (punishing anti-eco kills, rewarding hard rifle/force/eco kills), ADR damage, survival, KAST, multi-kill burst index, and Round Swing (`WPA`), alongside **Trade Denials** (`2K+` within 5 s) and per-match HLTV 3.0 / Leetify / RWS hero chips.
  - **Leetify-style `+/-` Rating & 5-Pillar Radar Chart:** Compares `You` vs `Lobby` across Aim (with weapon-role-aware AWPer weighting), Positioning, Utility, Opening, and Clutch & Impact.
  - **RWS (Win-Round Impact):** Credits kills and bomb plants strictly inside rounds your team won.
  - **Auto Playstyle DNA:** Classifies your playstyle (`AWP Specialist`, `Explosive Entry`, `Clutch Closer`, `Tactical Support`, `Disciplined Anchor`, or `All-Round Playmaker`).
- **Personalized Non-Formulaic Coach (`coach.py` + `個人教練` Hub):**
  - **Win vs. Loss Fingerprint:** Intra-player comparison separating what makes *your* winning games succeed from what makes *your* losing games collapse.
  - **Multi-Variable Root-Cause Mining:** Detects over-peeking after a kill (`greed_repeek`), man-advantage throws, early dry deaths by `map × side × place`, close-vs-long crouch-spray split (preserving close-range strengths), spot-specific pre-aim blindspots, and moving-shot leaks — ranked by estimated **rounds lost per match**.
  - **Smart Film Room:** Side-by-side 2D Replay links pairing mistake clips with your own winning "Gold Standard" contrast clips.
  - **Mental, Fatigue & Tilt Monitor:** Session game-order fatigue curve (`Game 1`–`Game 4+` tracking Rating, TTD, and moving shots) plus post-loss-streak / post-early-death tilt detection.
  - **Closed-Loop Active Mission Tracker + Adaptive 10-Min Warmup:** Lock any leak to track pass/fail dots across upcoming matches until ready to graduate, paired with a dynamic 10-minute warmup routine and persistent DuckDB `missions` storage.
  - **Pre-Queue Map Cheat Sheet:** 10-second per-map action card (`Keep Doing`, `Stop Doing`, `Utility & Duo Partner`, and 1-sentence mantra).
  - **AI Coach Dossier & Optional Chat Drawer:** 1-click Copy Coach Dossier Prompt with exact round/timestamp evidence for external AI, plus optional local Ollama (`100%` offline) or OpenAI-compatible chat integration in Settings.

### Changed
- **Calm Progressive-Disclosure UX & Global `Ctrl+K` Quick Finder (`CommandPalette`):** Reorganized the crowded 11-tab overview into 5 focused primary pillars (`Coach`, `Ratings & Economy`, `Mechanics`, `Maps & Tactics`, `Team & Matchups`) with contextual sub-pills, accordion disclosures, and an instant bilingual `Ctrl+K` search palette jumping to any metric, map cheat sheet, player, or match.

## [1.6.0] - 2026-12-05

### Added
- **Utility Impact & Grading (`道具成效`):** New overview tab and match insight card grading utility from `S` to `D` (0–100) with lobby comparisons across flashes (enemies vs teammates blinded, blind duration, flash assists, effective % and team-flashes), HE grenades & molotovs (enemy/team damage, kills, burn duration, wasted throws with no nearby/damaged enemy), smokes (on-time % and duration from expiry events), plus clickable `?round=R&t=T` replay links for best and worst throws.
- **2D Replay Upgrades:** Per-player HUD cards with live HP, armor/helmet (`K`/`KH`), defuse kit (`✂`), cash (`$`), and held utility badges (`S/F/H/M/D/C`); radar canvas HP bars, FOV vision cones, flashblind halos, and C4 carrier indicator; exact smoke/molotov expiry via `smokegrenade_expired` / `inferno_expire` entity IDs; clickable all-kills feed, `Jump to my death` / `Jump to plant` buttons, `Space` / `←` / `→` shortcuts, and `?round=R&t=T` deep linking from Mistakes, Utility, and Economy views.
- **Time-to-Damage (TTD) & Pre-Aim Error:** Added 32 Hz `spotted` enemy visibility tracking to compute reaction Time-to-Damage (`ttd_ms`), pre-aim angular error (`pre_aim_deg`), and first-bullet angular error (`first_err_deg`), with Recharts histograms in the Aim panel.
- **Teammate Synergy & Matchups (`隊友配合與對手`):** Premade teammate win %, rating alongside each teammate, mutual 5 s trade counts/rates, CT duo site holds (12–28 s proximity), toughest opponents (`nemesis`), and best head-to-head matchups.
- **Economy & Round-Impact / WPA (`經濟與關鍵擊殺`):** Win Probability Added (`Swing`) per kill and death based on `(T alive, CT alive, post-plant)` state, added `Swing` column to match scoreboards, buy-vs-enemy-buy matchup matrix, high-impact (≥15%) vs low-leverage (≤5%) kill shares, top round-winning plays, and costliest deaths.
- **Steam Account Picker (#17):** Settings dropdown populated from imported players (`my_steamid`), removing ambiguity between identical or changing display names.

### Changed
- **Live Callout Renaming (#12):** Match and recurring insight text now stores `[[place:RAW]]` tokens rendered dynamically against `callouts.json` overrides.
- **Callout Coverage (#8, #9, #10):** Refined `de_mirage` (`Jungle` → `Jungle（長槍位）`) and `de_nuke` (`Mini` → `正門`); `scripts/unmapped_places.py` reports all played places mapped across `de_ancient`, `de_anubis`, `de_dust2`, `de_mirage`, and `de_nuke`.
- **Database Schema v4:** Added `file_size` on `matches`, `ttd_ms`/`pre_aim_deg`/`first_err_deg` on `bursts`, impact/waste columns on `utility`, and the `round_impacts` table; old cache artifacts from prior versions are pruned automatically on startup.

### Performance
- **Instant First Match Open (#14):** Match import now builds and gzips a player-agnostic base report cache (`build_base_report` + `materialize_report`), making first match open sub-second without re-parsing the demo.
- **Faster Parsing & Aim Pipeline (#13):** Vectorized `place_grid` coordinate lookup, numpy-sliced burst loop in `aim.py`, O(N) sorted trade scan and pre-indexed grouping in `analysis.py`, plus @8fps HUD prop sampling instead of full-tick scalar overhead.
- **Frontend Code Splitting (#15):** Lazy-loaded overview/match panels with React `Suspense` and Vite `manualChunks` (`vendor-react`, `vendor-charts`), keeping every JS chunk below 500 KB.

### Fixed
- **Partial Demo Replacement (#11):** Finished downloads replace earlier truncated imports cleanly (`match_id` by file stem + `file_size` change detection) instead of skipping or duplicating matches, and match API caching tracks `MAX(added_at)`.
- Opening a match where the default player did not play renders cleanly without focus instead of failing lookup.
- Fixed Replay HUD frame lookup at round end and `?t=` deep-link jump state when switching rounds.
- Removed unused root screenshot PNGs (`maps-callouts.png`, `place-hover.png`) from the repository and release archive.

## [1.5.0] - 2026-12-05

### Changed
- 對槍習慣 (was 交戰習慣) is rebuilt to be readable on its own: one headline sentence, "what stands out" with lost
  fights to rewatch (each opens the round's replay), and every number next to the lobby's. Distances are in metres,
  round times in plain words, weapon names readable (M4A1-S, not m4a1_silencer), and every card says how to read it.
- Ancient: 遺跡 is now the small house beside A site (checked against real positions). The map's own "Ruins", on the
  T side towards B, is now B 外.
- Utility habits: "±104" is replaced by 固定 / 大致固定 ±3m / 分散 ±6m with an explanation.
- Inferno names follow the Perfect World site's Inferno guide (圖書館, A 陽台, 遺跡, 水井, 廚房).

### Added
- 對槍習慣 → 你是怎麼死的: each death sorted into a duel where you missed every bullet, a duel where you hit but
  couldn't finish the enemy (馬槍, with bullets fired and hits), killed by a second enemy while shooting someone else,
  died without firing (enemy in front), or shot from the side or behind. Each is next to the lobby, with rounds to rewatch.
- Chinese callouts for Anubis.
- Settings → 報點名稱: rename any place to the callout you use; the whole app uses it.
- Hovering a death place or a grenade landing spot marks the exact spots on the mini-map (where you died and where
  the killer stood; where each grenade landed).
- Hover any number's label or a column header (dotted underline) for a plain explanation of what it means.
- Backlog in GitHub Issues, with type and priority labels.

### Performance
- Demo import is about 30% faster per demo.
- Opening a match is about twice as fast, and opening it again is instant (cached until new demos are imported).

### Fixed
- Playbook "typical round" no longer shows the first seconds when everyone is still in spawn (for example Mirage
  5 s = 警家), and those seconds no longer inflate the predictability score.
- No more React Router warnings in the browser console.

## [1.4.2] - 2026-12-04

### Fixed
- A demo whose Perfect World download was cut off ("File is not a zip file") is no longer skipped: the part that
  downloaded is recovered and analysed, and the match page says the demo was incomplete.
- Demos that are still downloading are left alone and imported automatically a minute later, instead of failing.
- The import box no longer says "all demos imported" when some failed. It now shows each failed file with the
  reason, files still downloading, and a retry button.

## [1.4.1] - 2026-12-04

### Changed
- Chinese callouts now follow what Perfect World players use (from the Perfect World CS site's map guides,
  17173 and cs2ai.cn), e.g. 匪家 / 警家, Mirage A1 / A 二樓 / VIP / 拱門 / 跳台 / 白車 / 超市,
  Nuke 匪廳 / 鐵門 / 黃房 / 橫樑, Ancient 遺跡 / B 長 / B 斜 / 黑屋 / 甜甜圈 / A 廳.
- Inferno place names added.

### Added
- Rename any place yourself in `%USERPROFILE%\.cs2analyzer\callouts.json`.
- `scripts/unmapped_places.py` lists place names in your history that have no callout yet.

## [1.4.0] - 2026-12-04

### Added
- Readable callouts: the map's built-in place names (for example `Ruins`, `LongA`, `PalaceInterior`) are shown as
  common callouts in Chinese or English (T 方廢墟, A 大, 宮殿) for Dust2, Mirage, Nuke and Ancient, with the original
  name in small text. Unknown places keep their original name.
- Hover or tap a place name to see where it is on a mini-map, with a one-line description.
- Insights, map verdicts, takeaways and playbook notes use the callouts too.

## [1.3.0] - 2026-12-04

### Changed
- 反覆出現的問題 (recurring problems) are counted per round and compared with the other players in the same matches.
  A problem is listed only with 20+ relevant rounds, 5+ rounds where it happened, a rate 3+ points and 30% above
  the lobby, and in at least half of the matches. Items slightly above the lobby show separately as 「留意」.
- CT rotation is measured from the spot the player actually settled on, not the 15 s position.
- AWPer detection uses primary-weapon fights only, so eco pistol fights no longer hide an AWPer.
- First launch asks for your in-game name or SteamID64 in Settings instead of using a built-in default.

### Added
- CT "retake" role (回防): left the held spot after the bomb was planted.
- Version shown in Settings with a link to this changelog; release zips are named by version.

## [1.2.0] - 2026-12-04

### Added
- Per-map strengths and weaknesses, engagement habits, and a playbook for any player:
  where they are at each moment, which utility they throw where, roles, and predictable habits.
- Weapon-aware aim and movement: separate stats for rifles, SMGs, pistols and snipers, AWPer detection.
- Sortable tables; the death map shows after picking a map.
- Progress view: first half vs second half of your matches.

## [1.1.0] - 2026-12-04

### Added
- New app: FastAPI backend and React UI (Chinese / English), DuckDB match history, background auto-import.
- Aim: bullet placement, shots until the first hit, counter-strafe timing, peek types, crouch spray.
- Death context: when, where and in which situation you die, with mistake tags.

### Removed
- The Streamlit UI.

## [1.0.0]

### Added
- First version: demo parser for Perfect World, 5E, Valve and FACEIT demos, round timelines, insights,
  match history with recurring problems, dark esports UI.

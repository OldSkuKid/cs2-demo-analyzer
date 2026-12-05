# Changelog

All notable changes, newest first. Versions follow [semantic versioning](https://semver.org): MAJOR.MINOR.PATCH.
Download a version from the [Releases](https://github.com/OldSkuKid/cs2-demo-analyzer/releases) page.
Any version change re-parses demos and re-imports the history automatically on first launch (your tracked players are kept).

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

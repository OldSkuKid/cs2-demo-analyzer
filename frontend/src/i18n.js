import { createContext, useContext } from 'react'
import { TIPS } from './tips'

const ZH = {
  'My overview': '我的總覽', Matches: '比賽', Players: '玩家', Settings: '設定',
  'Importing demos': '匯入 demo 中', 'All demos imported': '所有 demo 已匯入', 'Import new demos': '匯入新 demo',
  import_done_failed: '匯入完成，{n} 個失敗', duel_miss_line: '平均對他開了 {s} 槍（全場 {ls}）。', duel_hit_line: '死前平均開 {s} 槍、打中 {h} 發（全場開 {ls} 槍、中 {lh} 發）。', 'How you die': '你是怎麼死的', 'Rounds to rewatch': '看回放', n_deaths: '{n} 次',
  death_kinds_note: '依你陣亡前 4 秒有沒有開槍、對誰開槍來分。全場 = 同場其他玩家的比例。', role_tip: '依你用主武器的對槍判斷：{p}% 是用狙擊槍（40% 以上 = 狙擊手，15% 以上 = 步槍兼狙）。', You: '你',
  Callouts: '報點名稱', callout_editor_note: '輸入你平常怎麼叫這個位置，整個 app 的中文介面都會用這個名字。滑鼠移到位置上可以看它在地圖哪裡。清空就恢復預設。', 'not seen in your demos': '你的 demo 裡還沒出現過',
  death_marks_legend: '紅點：你陣亡的位置 · 藍點：擊殺你的人站的位置', util_marks_legend: '點：這組道具每一顆的落點',
  fights_n: '{n} 次對槍 · 贏 {w} 輸 {l}', first_bullet_line: '第一發就打中：你 {a}%，全場 {b}%',
  fight_def: '「對槍」= 你對一個敵人開的一串槍。你殺了對方算贏，被對方殺了算輸，其餘沒分勝負。所有數字都和同場其他玩家（全場）比較。',
  lobby_x: '全場 {x}', won_lost: '贏 {w} 輸 {l}', m: '公尺', 'Fights you win': '對槍勝率', 'Typical fight distance': '常見對槍距離',
  opening_line: '你參與 {p} 回合的首殺（全場 {l}）', 'Fights per match': '每場對槍次數', undecided_line: '{n} 次沒分勝負',
  'What stands out': '重點', 'Lost fights to rewatch': '輸掉的對槍，點進去看回放',
  'By distance': '看距離', 'By weapon': '看武器', 'By round time': '看回合時間',
  dist_note: '距離換算成公尺（約略）。遠距離最吃第一發的準度和 AWP。', few_fights: '分出勝負的次數太少，僅供參考。',
  weapon_note: '你開槍用的槍。手槍對所有人都比較難贏，所以要和全場比，不要和自己的步槍比。',
  timing_note: '回合開始（凍結時間結束）後幾秒。',
  'The first kill of the round': '回合第一殺', opening_note: '回合第一個人倒下之後，你們隊伍贏下這回合的比例。',
  'You get the first kill': '你拿到第一殺', 'You die first': '你第一個倒下', 'rounds won': '共 {n} 回合',
  opening_win_line: '你打的首殺對決贏 {a}（全場 {b}）。',
  'What kills you': '你被什麼槍打死', killed_by_note: '最常殺死你的槍。被 AWP 打死佔 {a}。', 'Waiting for downloads': '等待下載完成',
  waiting_retry: '{n} 個檔案下載中，稍後自動重試', Retry: '重試',
  fail_incomplete: '檔案不完整（下載中斷），讀不到內容。請在完美平台重新下載。', fail_locked: '檔案被其他程式佔用，稍後再試。',
  Rating: 'Rating', 'W-L': '勝-負', Rounds: '回合', Kills: '擊殺', Deaths: '死亡', Clutches: '殘局', 'Opening duels': '首殺對決',
  'Key takeaways': '最重要的改進點', 'When you die': '你什麼時候死', 'Where you die': '你在哪裡死',
  'In what situation': '在什麼情況下死', Mistakes: '失誤類型', Shooting: '開槍習慣', Trend: '趨勢',
  'Recurring problems': '反覆出現的問題', 'By map': '各地圖', 'Death map': '陣亡地圖',
  'deaths per 100 rounds': '每 100 回合陣亡次數', 'T side': 'T 方', 'CT side': 'CT 方', Side: '陣營', Both: '全部',
  Place: '位置', Map: '地圖', 'K/D': 'K/D', 'Usually at': '常見時段', 'Avg time': '平均時間', Untraded: '沒被補槍',
  'Man advantage': '人數優勢', Even: '人數相同', 'Man disadvantage': '人數劣勢', 'Pistol round': '手槍局', Eco: '經濟局',
  'Force buy': '強起', 'Full buy': '長槍局', 'After plant': '下包後', 'of deaths': '的陣亡',
  'First bullet while moving': '第一發移動中開槍', 'Jump shots': '跳槍', 'First-bullet hit rate': '第一發命中率',
  rifle: '步槍', pistol: '手槍', smg: '衝鋒槍', sniper: '狙擊槍', shotgun: '霰彈槍', other: '其他',
  'Lower is better': '越低越好', 'Higher is better': '越高越好',
  'Matches shown': '顯示場數', All: '全部', 'Last 10': '最近 10 場', 'Last 20': '最近 20 場', 'Last 50': '最近 50 場',
  'No matches yet': '還沒有比賽資料', 'Waiting for the first demos to import…': '等待第一批 demo 匯入…',
  Insights: '重點建議', Timeline: '時間軸', Replay: '2D 回放', 'Round by round': '逐回合', Scoreboard: '記分板',
  'You vs lobby': '你 vs 全場平均', 'vs usual': '對比平常', 'Lobby rank': '全場排名', Win: '勝', Loss: '負', Draw: '平',
  'Your kill': '你的擊殺', 'You died': '你陣亡', 'Teammate died': '隊友陣亡', 'Enemy died': '敵人陣亡',
  'Your flash': '你的閃光', 'Your smoke': '你的煙霧', 'Your molotov': '你的燃燒彈', 'Your HE': '你的手雷',
  'Bomb plant': '下包', Defuse: '拆包', 'Bomb exploded': 'C4 爆炸', 'First contact': '首次接觸',
  'Seconds after freeze time': '凍結時間結束後秒數', Round: '回合', Result: '結果', End: '結束方式',
  'Opening kill': '首殺', Plant: '下包', 'You died (s)': '你陣亡（秒）', Where: '位置', Traded: '被補槍', 'Your utility': '你的道具',
  bomb_exploded: 'C4 爆炸', bomb_defused: '拆包', elimination: '全滅', time_ran_out: '時間到', unknown: '未知',
  Play: '播放', Pause: '暫停', Speed: '速度', 'Kill feed': '擊殺紀錄', Player: '玩家', Track: '追蹤', Tracked: '已追蹤',
  Note: '備註', 'Last seen': '最近出現', 'Open overview': '開啟總覽', 'Demo folder': 'Demo 資料夾', 'Your in-game name': '你的遊戲名稱', 'Set your in-game name': '請先設定你的遊戲名稱', 'Open Settings and enter your in-game name or SteamID64 to see your overview.': '到「設定」輸入你的遊戲名稱或 SteamID64，就能看到你的個人總覽。',
  Language: '語言', Save: '儲存', Saved: '已儲存', 'Radar images': '地圖雷達圖',
  'Downloaded': '已下載', 'Not available (map outline is drawn from player movement instead)': '無法取得（改用玩家走位繪製地圖輪廓）',
  High: '高', Medium: '中', Low: '低', Strength: '優點', timing: '時機', combat: '對槍', teamplay: '團隊配合', utility: '道具',
  aim: '瞄準', position: '站位', mistake: '失誤', decision: '決策', 'Nothing flagged': '沒有發現明顯問題',
  'Data notes': '資料說明', 'Search players': '搜尋玩家', matches: '場', 'Match': '比賽', Date: '日期', Score: '比分',
  'Estimated': '推算', 'flagged in {k} of {n} matches': '{n} 場中出現 {k} 場', 'Watch': '留意', Version: '版本', 'All versions and downloads': '所有版本與下載', 'What changed (changelog)': '更新內容（Changelog）', 'No recurring problem clearly above the lobby.': '沒有明顯高於同場玩家的反覆問題。',
  recurring_rule: '按回合計算，並和同場其他玩家比較。只列出：至少 {r} 個相關回合、發生 {k} 回合以上、比同場高 {g} 個百分點以上且高 30%、並在一半以上的場次出現。「留意」是略高於同場但還不明顯的項目。',
  recurring_line: '{n} 回合中有 {k} 回合（{p}%），同場玩家 {l}%；這些回合輸了 {w}%；{mt} 場中出現 {m} 場', Latest: '最近一次', 'Back': '返回',
  'Deaths by round time': '依回合時間的陣亡分布', 'Your kills': '你的擊殺', 'Your deaths': '你的陣亡',
  'Where do you die on': '你在這張地圖哪裡死', 'Killer position': '擊殺者位置', 'Show killers': '顯示擊殺者',
  'Mistake examples': '失誤範例', 'Last {n} matches': '最近 {n} 場', 'K / D / A': 'K / D / A', 'HS %': '爆頭 %',
  'Avg death time': '平均陣亡時間', 'First fight': '首次對槍', 'Utility timing': '道具時機', 'ADR': 'ADR', 'KAST': 'KAST',
  'Opening K': '首殺', 'Opening D': '首死', '3K+': '3殺+', 'Clutch W': '殘局勝',
}

const EN = {
  duel_miss_line: 'You fired {s} bullets at them on average (lobby {ls}).', duel_hit_line: 'On average {h} hits from {s} bullets before you died (lobby {lh} from {ls}).',
  death_kinds_note: 'How each death happened, from your shots in the 4 s before it. Lobby = how the other players in the same matches die.', n_deaths: '{n} deaths',
  role_tip: 'Worked out from your primary-weapon fights: {p}% were with a sniper rifle (40%+ = AWPer, 15%+ = rifle with some AWP).',
  Lineup: 'Same landing spot?', 'Roughly the same': 'Roughly (within {m} m)', Scattered: 'Scattered (±{m} m)', 'Once only': 'Thrown once',
  lineup_note: 'How far each grenade in this group landed from their average landing spot. "Same spot every time" means a practised lineup; "Scattered" means it lands somewhere different each time.',
  callout_editor_note: 'Type the name you call each place; it is used everywhere in the app (Chinese view). Hover a place to see where it is. Clear the box to go back to the default.',
  death_marks_legend: 'Red: where you died · blue: where the killer stood', util_marks_legend: 'Dots: where each of these grenades landed',
  fights_n: '{n} fights · {w} won, {l} lost', first_bullet_line: 'First bullet hits: you {a}%, lobby {b}%',
  fight_def: 'A fight is one burst of shots at an enemy. You win it if you kill them, lose it if they kill you; the rest had no result. Everything is compared with the other players in the same matches (the lobby).',
  lobby_x: 'lobby {x}', won_lost: '{w} won, {l} lost', m: 'm',
  opening_line: 'in {p} of your rounds (lobby {l})', undecided_line: '{n} fights had no result',
  dist_note: 'Distance in metres (approximate). Long range is where the AWP and first-bullet accuracy matter most.', few_fights: 'Few fights with a result: only a rough guide.',
  weapon_note: 'The gun you fired with. Pistols win fewer fights for everyone, so compare with the lobby, not with your rifles.',
  timing_note: 'Seconds since the round started (after freeze time).',
  opening_note: 'How often your team wins the round after the first kill of the round.',
  opening_win_line: 'You win {a} of the opening duels you take (lobby {b}).',
  killed_by_note: 'Guns that killed you most. AWP: {a} of your deaths.', 'rounds won': 'from {n} rounds',
  import_done_failed: 'Import finished, {n} failed', waiting_retry: '{n} file(s) still downloading, will retry automatically',
  fail_incomplete: 'File is incomplete (download was cut off) and has nothing readable. Download it again in Perfect World.',
  fail_locked: 'File is in use by another program, try again later.',
  recurring_rule: 'Counted per round and compared with the other players in the same matches. Listed only with at least {r} relevant rounds, {k}+ rounds where it happened, a rate {g}+ points and 30% above the lobby, and in at least half of the matches. "Watch" items are slightly above the lobby but not clearly.',
  recurring_line: '{k} of {n} rounds ({p}%), lobby {l}%; {w}% of those rounds lost; in {m} of {mt} matches',
  placement_note: 'Each dot is where your crosshair was relative to the enemy body when you fired (game units; crouching enemies are scaled to standing). The first bullet has no recoil, so it shows your crosshair placement.',
  fights_note: 'A fight is a string of shots at the same enemy (gaps under 0.5s). In {n} fights you did not land a single hit.',
}

export const LangCtx = createContext('zh')
export function useT() {
  const lang = useContext(LangCtx)
  return (s, vars) => {
    let out = lang === 'zh' ? (ZH[s] ?? EN[s] ?? s) : (EN[s] ?? s)
    if (vars) for (const [k, v] of Object.entries(vars)) out = out.replaceAll(`{${k}}`, v)
    return out
  }
}
export function useLang() { return useContext(LangCtx) }
export const pick = (lang, obj, en = 'message', zh = 'message_zh') => (lang === 'zh' ? obj[zh] || obj[en] : obj[en])

const NOTE_ZH = [
  [/^Demo file was incomplete.*/, () => 'demo 檔案不完整（下載中斷），只分析了已下載的部分。'],
  [/^Rounds rebuilt from .*/, () => '回合是用凍結時間結束與官方回合結束事件重建的，勝方由比分推算（此平台不記錄 round_start/round_end）。'],
  [/^(\d+) defuse\(s\) recovered.*/, (m) => `${m[1]} 次拆包是用拆包動作與回合結果推算的。`],
  [/^(\d+) bomb explosion\(s\) recovered.*/, (m) => `${m[1]} 次 C4 爆炸是用下包時間 + 40 秒推算的。`],
]
export const noteT = (lang, n) => {
  if (lang !== 'zh') return n
  for (const [re, fn] of NOTE_ZH) { const m = n.match(re); if (m) return fn(m) }
  return n
}

Object.assign(ZH, {
  Lobby: '全場', 'Not enough shooting data yet': '開槍資料還不夠', 'First bullet height': '第一發高度',
  'Head ≈ 64, chest ≈ 46': '頭約 64，胸約 46', 'First bullets at head height': '第一發在頭部高度', 'Accuracy (aimed bullets)': '命中率（瞄準敵人的子彈）',
  'Head share of hits': '命中中爆頭比例', 'Bullet placement': '子彈落點', 'First bullet': '第一發', Spray: '掃射',
  'Head hit': '打中頭', 'Body hit': '打中身體', Miss: '沒中',
  placement_note: '每個點是你開槍時準心相對於敵人身體的位置（以遊戲單位計，蹲下的敵人已換算成站姿）。第一發沒有後座力，等於你的準心擺放。',
  'Where your hits land': '你打中哪裡', 'Accuracy by bullet number': '第幾發子彈的命中率', 'Hit %': '命中率',
  'How many shots until you hit': '開幾槍才打中', Weapon: '武器', Fights: '對槍次數', 'Landed a hit': '有打中',
  '1st bullet hit': '第一發命中', 'Shots to 1st hit': '第幾發才中', 'Shots to kill': '擊殺用了幾發', 'HS kills': '爆頭擊殺',
  fights_note: '一次對槍 = 對同一個敵人的一串開槍（間隔 < 0.5 秒）。有 {n} 次對槍完全沒打中。',
  'Bullet that landed first': '第一個命中的是第幾發', Movement: '身法', 'First shot while moving': '第一發在移動中',
  'Strafing during spray': '掃射時在移動', 'Crouch during spray': '掃射中蹲下', 'Stop → shot (median)': '停下到開槍（中位數）',
  'Good counter-strafe: 100-200 ms': '好的急停：100-200 毫秒', 'Jump shots': '跳槍', 'Jumps per round': '每回合跳躍次數',
  'How you peek': '你怎麼拉槍', 'per fight': '每次對槍', Peek: '拉法', Share: '比例', 'Won the fight': '贏下對槍',
  'Time from stop to first shot': '停下到第一發的時間', 'Aim & movement': '槍法與身法',
})
Object.assign(ZH, { 'When & where you die': '何時何地陣亡', 'Mistakes': '失誤', 'Trend & maps': '趨勢與地圖', Economy: '經濟', movement: '身法' })
Object.assign(ZH, { 'Starting side': '開局陣營', 'Freeze time': '凍結時間', 'When & where you die': '何時何地陣亡' })
Object.assign(ZH, { 'Downloading…': '下載中…' })
Object.assign(ZH, {
  'Map & side overview': '各地圖與陣營', 'Round win %': '回合勝率', 'Survival %': '存活率', 'Takes opening %': '參與首殺比例',
  Role: '角色', 'Post-plant spot': '下包後站位', 'Distance to bomb': '離包距離', 'Fights won': '對槍勝率', 'Typical fight distance': '常見對槍距離',
  'game units': '遊戲單位', 'Takes the opening duel': '參與首殺對決', 'Round win after opening kill': '拿到首殺後回合勝率', 'after opening death': '首死後',
  'First contact of the round': '本回合第一個接觸敵人', 'of rounds': '的回合', 'Killed by AWP': '被 AWP 擊殺', 'Fights by distance': '各距離交火',
  Distance: '距離', Won: '贏', Lost: '輸', 'Win %': '勝率', 'Fights by weapon': '各武器交火', 'Typical distance': '常見距離',
  'When fights happen': '什麼時間交火', 'Round time': '回合時間', 'What kills them': '被什麼槍打死', 'Need at least 2 matches': '至少需要 2 場比賽',
  'Are you improving?': '有沒有進步？', Metric: '指標', Before: '之前', Now: '現在', Change: '變化', 'Per match': '每場',
  'Rounds analysed': '分析回合數', Predictability: '可預測度', 'Utility per round': '每回合道具', 'First utility at': '第一顆道具',
  'Scouting notes': '情報 / 習慣摘要', 'Typical round': '典型回合', 'most common place at each moment': '每個時間點最常出現的位置', or: '或',
  alive: '存活', 'Where at what time': '什麼時間在哪裡', Positions: '站位', Utility: '道具', 'Kills & deaths': '擊殺與陣亡',
  'where they are': '在哪裡', 'Utility habits': '道具習慣', Type: '類型', 'Lands at': '落點', 'Thrown from': '丟出位置', Time: '時間',
  Times: '次數', Lineup: '落點穩不穩', 'Same spot every time': '固定', 'Roughly the same': '大致固定 ±{m}m', Scattered: '分散 ±{m}m', 'Once only': '只丟過一次',
  lineup_note: '落點穩不穩：同一組道具每一顆，離它們平均落點有多遠。「固定」= 每次都丟在同一點，像背好的定點道具；「±3m」= 平均差 3 公尺；「分散」= 每次落點都不一樣，可能沒有固定丟法。',
  Smoke: '煙霧', Flash: '閃光', HE: '手雷', Molotov: '燃燒彈', 'No rounds on this side yet': '這個陣營還沒有回合資料',
  Maps: '地圖優缺點', Habits: '對槍習慣', Playbook: '戰術習慣', Progress: '進步追蹤', 'Things to work on': '要改進的 3 件事', 'Went well': '做得好',
  rotation_line: '下包前轉點 {n} 回合（{p}%），通常 {s} 秒離開原位，{d} 秒到位，回合勝率 {w}%',
  retake_line: '下包後回防 {n} 回合（{p}%），通常 {s} 秒開始回，{d} 秒到位，回合勝率 {w}%',
  progress_hint: '前 {a} 場 vs 最近 {b} 場', predict_hint: '前 30 秒在同一位置的機率，越高越容易被預判',
  'Date': '日期', Result: '結果', 'All maps': '全部地圖', 'All results': '全部結果', 'Cards': '卡片', 'Table': '表格',
})
Object.assign(EN, {
  rotation_line: 'Rotated before the plant in {n} rounds ({p}%), usually leaving at {s}s and arriving after {d}s; {w}% of those rounds won',
  retake_line: 'Retook after the plant in {n} rounds ({p}%), usually leaving at {s}s and arriving after {d}s; {w}% of those rounds won',
  progress_hint: 'first {a} vs latest {b} matches', predict_hint: 'how often they are in the same spot in the first 30 s; higher = easier to read',
})
Object.assign(ZH, { Source: '平台', Score: '比分' })
Object.assign(ZH, { 'Choose a map': '選擇地圖', 'Pick a map to show where you die': '選一張地圖來顯示陣亡位置' })
Object.assign(ZH, { 'Lobby average': '全場平均', lobby_tip: '全場平均 = 同場其他玩家的平均',
  aim_legend: '「全場平均」是同一批比賽裡其他玩家的平均。綠色＝比平均好，紅色＝比平均差；標題旁的 ↑ 代表越高越好，↓ 代表越低越好。' })
Object.assign(EN, { lobby_tip: 'Lobby average = the other players in the same matches',
  aim_legend: '"Lobby average" is the average of the other players in the same matches. Green = better than average, red = worse; ↑ next to a title means higher is better, ↓ lower is better.' })
Object.assign(ZH, { Target: '目標值', ref_tip: '目標值 = 穩定好玩家的大約水準（參考用）',
  aim_legend_overall: '這頁是你所有比賽加總，所以跟「目標值」（穩定好玩家的大約水準）比，不跟全場比。綠色＝已達標，紅色＝還沒達到；↑ 越高越好，↓ 越低越好。「最近 10 場」看你最近的狀態。單場比賽頁才跟同場其他玩家比。' })
Object.assign(EN, { ref_tip: 'Target = rough level of a solid player (for reference)',
  aim_legend_overall: 'This page adds up all your matches, so it compares you with a target (the rough level of a solid player), not the lobby. Green = target reached, red = not yet; ↑ higher is better, ↓ lower is better. "Last 10" shows recent form. The single-match page compares you with the other players in that match.' })
Object.assign(ZH, { 'All weapons': '全部武器', AWPer: '主狙', 'Rifle + some AWP': '步槍為主、偶爾拿狙', Rifler: '步槍手',
  'AWP rounds': '拿狙回合', 'Main weapon': '主要武器',
  note_sniper: '狙擊：目標是一槍打身體，所以第一發高度目標是胸口（約 50）。開鏡後的移動門檻用開鏡速度計算；甩狙、盲狙不算失誤。',
  note_smg: '衝鋒槍/霰彈槍本來就可以邊跑邊打，所以只有速度超過最高速 55% 才算「移動中開槍」，也不會當成失誤。',
  note_pistol: '手槍：急停後第一發很準，移動中開槍的懲罰比步槍更大（沙鷹尤其明顯）。' })
Object.assign(EN, {
  note_sniper: 'Sniper: the aim is a one-shot body hit, so the first-bullet height target is chest level (about 50). Movement is judged against scoped speed; quick-scopes and no-scopes are not counted as mistakes.',
  note_smg: 'SMGs and shotguns are made for moving shots, so only shots above 55% of max speed count as "moving", and they are not flagged as mistakes.',
  note_pistol: 'Pistols: the first bullet after stopping is accurate; moving shots are punished even more than with rifles (especially the Deagle).' })

Object.assign(ZH, {
  'Pick your account': '選擇你的帳號',
  'Choose from imported players': '從已匯入的玩家中選擇',
  'Or enter in-game name / SteamID64': '或手動輸入遊戲名稱 / SteamID64',
  Me: '我',
  'Jump to my death': '跳到我陣亡',
  'Jump to plant': '跳到下包',
  replay_keys: '空白鍵：播放/暫停 · ←/→：快退/快進 2 秒',
  'Click to jump': '點擊跳轉時間',
  'Time to damage (median)': '反應開槍時間（中位數）',
  'Pre-aim error (median)': '預瞄誤差（中位數）',
  'Time to damage distribution': '反應開槍時間分布',
  'Pre-aim error distribution': '預瞄誤差分布',
  Utility: '道具成效',
  Synergy: '隊友配合與對手',
  'Economy & impact': '經濟與關鍵擊殺',
  Swing: '勝率貢獻',
  'Utility grade': '道具評級',
  'Nade dmg': '手榴彈／火傷',
  Impact: '成效',
  enemies: '名敵人',
  assists: '次閃光助攻',
  Teamflash: '閃到隊友',
  'Team dmg': '隊友傷害',
  'No enemy impact': '未命中敵人',
  'Not enough utility data yet': '尚無足夠的道具資料（需匯入新場次或重新匯入）',
  grenades: '顆道具',
  'On-time %': '有效時機比例',
  'Wasted %': '浪費比例',
  'Nade dmg / round': '每回合手榴彈／火傷',
  Flashbangs: '閃光彈',
  thrown: '顆已投擲',
  'Enemy blind / flash': '每顆致盲敵人時間',
  'Enemies blinded / flash': '每顆閃到敵人數',
  'Flash assists': '閃光助攻',
  'Team blind / flash': '每顆閃到隊友時間',
  'Effective %': '有效命中率',
  'HE Grenades': '高爆手榴彈',
  'Damage / HE': '每顆造成傷害',
  'Total enemy dmg': '總敵方傷害',
  Molotovs: '燃燒彈',
  'Damage / molotov': '每顆造成傷害',
  'Avg burn duration': '平均燃燒秒數',
  Smokes: '煙霧彈',
  'Avg duration': '平均持續秒數',
  'Top impactful grenades': '最關鍵道具投擲',
  'Wasted or team-flash throws': '浪費或閃到隊友的道具',
  'Teammates & trade synergy': '常駐隊友與補槍默契',
  'Click row to view player': '點擊列可查看該玩家',
  'Play 2+ matches with teammates to see duo stats': '與同一隊友打滿 2 場以上即可查看雙排配合數據',
  'My rating with': '我與他同隊 Rating',
  'Traded you': '幫你補槍',
  'You traded': '你幫他補槍',
  'Duo CT site holds': 'CT 雙人守點統計',
  Partner: '搭檔',
  'Duo K/D': '雙人守點 K/D',
  'Toughest opponents': '最棘手對手（被壓制）',
  Net: '淨勝負',
  'Best matchups': '最佳對位（你壓制誰）',
  'Net round swing': '場均勝率淨貢獻',
  'Kill impact / round': '每回合擊殺增幅',
  'Death cost / round': '每回合陣亡扣損',
  'High-impact kills': '高影響關鍵擊殺',
  'Low-leverage kills': '低影響（垃圾時間）擊殺',
  'Buy matchup matrix': '經濟對位勝率表',
  'Your buy vs enemy buy': '我方起槍 vs 敵方起槍',
  Matchup: '對位組合',
  'Avg swing': '平均勝率變化',
  'Biggest round-winning plays': '最關鍵逆轉／鎖勝擊殺',
  Situation: '當時人數局勢',
  Victim: '被擊殺目標',
  'Costliest deaths': '最傷局勢的陣亡',
  Killer: '擊殺者',
})

Object.assign(EN, {
  replay_keys: 'Space: Play/Pause · ←/→: ±2s',
})

// hover explanations: find the English label behind the text on screen
let REV = null
export const tipFor = (lang, text) => {
  if (!text) return null
  const k = text.replace(/[⇅▲▼↑↓]/g, '').trim()
  if (!REV) { REV = {}; for (const [en, zh] of Object.entries(ZH)) if (typeof zh === 'string') REV[zh] = REV[zh] || en }
  const en = TIPS[k] ? k : REV[k]
  const tip = en && TIPS[en]
  return tip ? (lang === 'zh' ? tip[1] : tip[0]) : null
}

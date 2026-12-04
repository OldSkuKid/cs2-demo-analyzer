import { createContext, useContext } from 'react'

const ZH = {
  'My overview': '我的總覽', Matches: '比賽', Players: '玩家', Settings: '設定',
  'Importing demos': '匯入 demo 中', 'All demos imported': '所有 demo 已匯入', 'Import new demos': '匯入新 demo',
  import_done_failed: '匯入完成，{n} 個失敗', 'Waiting for downloads': '等待下載完成',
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
  'Avg death time': '平均陣亡時間', 'First fight': '首次交火', 'Utility timing': '道具時機', 'ADR': 'ADR', 'KAST': 'KAST',
  'Opening K': '首殺', 'Opening D': '首死', '3K+': '3殺+', 'Clutch W': '殘局勝',
}

const EN = {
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
  'How many shots until you hit': '開幾槍才打中', Weapon: '武器', Fights: '交火次數', 'Landed a hit': '有打中',
  '1st bullet hit': '第一發命中', 'Shots to 1st hit': '第幾發才中', 'Shots to kill': '擊殺用了幾發', 'HS kills': '爆頭擊殺',
  fights_note: '一次交火 = 對同一個敵人的一串開槍（間隔 < 0.5 秒）。有 {n} 次交火完全沒打中。',
  'Bullet that landed first': '第一個命中的是第幾發', Movement: '身法', 'First shot while moving': '第一發在移動中',
  'Strafing during spray': '掃射時在移動', 'Crouch during spray': '掃射中蹲下', 'Stop → shot (median)': '停下到開槍（中位數）',
  'Good counter-strafe: 100-200 ms': '好的急停：100-200 毫秒', 'Jump shots': '跳槍', 'Jumps per round': '每回合跳躍次數',
  'How you peek': '你怎麼拉槍', 'per fight': '每次交火', Peek: '拉法', Share: '比例', 'Won the fight': '贏下交火',
  'Time from stop to first shot': '停下到第一發的時間', 'Aim & movement': '槍法與身法',
})
Object.assign(ZH, { 'When & where you die': '何時何地陣亡', 'Mistakes': '失誤', 'Trend & maps': '趨勢與地圖', Economy: '經濟', movement: '身法' })
Object.assign(ZH, { 'Starting side': '開局陣營', 'Freeze time': '凍結時間', 'When & where you die': '何時何地陣亡' })
Object.assign(ZH, { 'Downloading…': '下載中…' })
Object.assign(ZH, {
  'Map & side overview': '各地圖與陣營', 'Round win %': '回合勝率', 'Survival %': '存活率', 'Takes opening %': '參與首殺比例',
  Role: '角色', 'Post-plant spot': '下包後站位', 'Distance to bomb': '離包距離', 'Fights won': '交火勝率', 'Typical fight distance': '常見交火距離',
  'game units': '遊戲單位', 'Takes the opening duel': '參與首殺對決', 'Round win after opening kill': '拿到首殺後回合勝率', 'after opening death': '首死後',
  'First contact of the round': '本回合第一個接觸敵人', 'of rounds': '的回合', 'Killed by AWP': '被 AWP 擊殺', 'Fights by distance': '各距離交火',
  Distance: '距離', Won: '贏', Lost: '輸', 'Win %': '勝率', 'Fights by weapon': '各武器交火', 'Typical distance': '常見距離',
  'When fights happen': '什麼時間交火', 'Round time': '回合時間', 'What kills them': '被什麼槍打死', 'Need at least 2 matches': '至少需要 2 場比賽',
  'Are you improving?': '有沒有進步？', Metric: '指標', Before: '之前', Now: '現在', Change: '變化', 'Per match': '每場',
  'Rounds analysed': '分析回合數', Predictability: '可預測度', 'Utility per round': '每回合道具', 'First utility at': '第一顆道具',
  'Scouting notes': '情報 / 習慣摘要', 'Typical round': '典型回合', 'most common place at each moment': '每個時間點最常出現的位置', or: '或',
  alive: '存活', 'Where at what time': '什麼時間在哪裡', Positions: '站位', Utility: '道具', 'Kills & deaths': '擊殺與陣亡',
  'where they are': '在哪裡', 'Utility habits': '道具習慣', Type: '類型', 'Lands at': '落點', 'Thrown from': '丟出位置', Time: '時間',
  Times: '次數', Lineup: '道具點', 'Same spot': '固定點', 'Average distance from the usual landing spot': '與平常落點的平均距離',
  Smoke: '煙霧', Flash: '閃光', HE: '手雷', Molotov: '燃燒彈', 'No rounds on this side yet': '這個陣營還沒有回合資料',
  Maps: '地圖優缺點', Habits: '交戰習慣', Playbook: '戰術習慣', Progress: '進步追蹤', 'Things to work on': '要改進的 3 件事', 'Went well': '做得好',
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

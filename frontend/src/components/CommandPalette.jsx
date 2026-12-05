import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import { mapName } from './ui'

const QUICK_ROUTES = [
  { id: 'guide', en: 'Feature Guide · Find Any Tool by Goal', zh: '功能導覽與使用指南 · 依目標一鍵找功能', kw: 'guide help where find how feature navigation', action: 'guide' },
  { id: 'coach', en: 'Personal Coach Hub · Missions & ROI Fixes', zh: '個人教練首頁 · 任務追蹤 / 掉分根因 / 熱身', kw: 'coach mission warmup fatigue tilt film root', path: '?view=coach' },
  { id: 'rat', en: 'Ratings & Radar · HLTV 3.0 / Leetify / RWS', zh: '多維評分雷達 · HLTV 3.0 / Leetify / RWS / PK', kw: 'rating hltv 3.0 leetify rws radar archetype eco kd trade denial benchmark friend card png', path: '?view=rating&sub=ratings' },
  { id: 'eco', en: 'Economy & Round Impact (WPA Swing)', zh: '經濟對位與關鍵勝率貢獻 (WPA Swing)', kw: 'economy wpa swing buy eco force exit frag', path: '?view=rating&sub=eco' },
  { id: 'clutch', en: '1vX Clutch & Retake Anatomy', zh: '1vX 殘局與回防轉換率拆解', kw: 'clutch 1v1 1v2 1v3 retake post-plant conversion', path: '?view=rating&sub=eco&open=clutch' },
  { id: 'prog', en: 'Progress & Rating Trend', zh: '近期進步對比與 Rating 走勢', kw: 'progress trend history before now chart', path: '?view=rating&sub=prog' },
  { id: 'aim', en: 'Aim & Movement · TTD / Pre-Aim / Counter-Strafe', zh: '準星與急停 · 反應TTD / 預瞄誤差 / 蹲掃', kw: 'aim ttd reaction pre-aim preaim crosshair height counter strafe spray peek crouch', path: '?view=mech&sub=aim' },
  { id: 'recoil', en: 'Per-Weapon Spray Recoil Drift (Bullets 1–10)', zh: '分武器壓槍彈道曲線（AK / M4 前 10 發）', kw: 'recoil spray drift ak47 m4 bullets curve', path: '?view=mech&sub=aim&open=recoil' },
  { id: 'fights', en: 'Fights & Death Kinds', zh: '對槍距離武器勝率與陣亡類型', kw: 'fights distance weapon engagements opening duels', path: '?view=mech&sub=fights' },
  { id: 'die', en: 'Death Map, Spots & Recurring Mistakes', zh: '陣亡點位熱圖、時刻與重複問題', kw: 'death map heat places mistakes recurring untraded early', path: '?view=mech&sub=die' },
  { id: 'cheat', en: 'Pre-Queue Map Cheat Sheet', zh: '選圖開排前 10 秒作戰小抄', kw: 'cheat sheet map mantra pre-queue keep stop', path: '?view=tactics&sub=cheat' },
  { id: 'util', en: 'Utility Impact & S–D Grading', zh: '道具成效評級 (S-D) 與閃光/雷/火浪費', kw: 'utility flash smoke molotov he grade teamflash wasted', path: '?view=tactics&sub=util' },
  { id: 'atlas', en: 'Interactive Grenade Lineup Atlas (Throw → Land)', zh: '互動道具拋物線圖譜（投擲點 → 落點箭頭）', kw: 'lineup atlas grenade arrow throw trajectory smoke flash', path: '?view=tactics&sub=util&open=atlas' },
  { id: 'maps', en: 'Maps, Roles & Post-Plant', zh: '地圖勝率、定位分工與下包後站位', kw: 'maps roles entry lurk anchor rotate retake post-plant', path: '?view=tactics&sub=maps' },
  { id: 'play', en: 'Tactical Playbook & Lineups', zh: '戰術站位時序表與道具落點聚類', kw: 'playbook lineup typical round predictability', path: '?view=tactics&sub=play' },
  { id: 'syn', en: 'Teammate Synergy & Matchups', zh: '隊友配合補槍、雙人守點與剋星', kw: 'synergy teammate trade duo hold nemesis matchup', path: '?view=team' },
  { id: 'matches', en: 'All Matches List', zh: '所有比賽列表', kw: 'matches list replay scoreboard', direct: '/matches' },
  { id: 'players', en: 'Players & Scouting', zh: '玩家名單與追蹤／情蒐', kw: 'players scout tracked leaderboard', direct: '/players' },
  { id: 'settings', en: 'Settings · Demo Folder, Account, Callouts & AI', zh: '設定 · Demo 資料夾 / 帳號 / 報點 / AI 教練', kw: 'settings account steamid callouts ai ollama key', direct: '/settings' },
]

export default function CommandPalette({ open, setOpen, state, onOpenGuide }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh', nav = useNavigate(), loc = useLocation()
  const [q, setQ] = useState('')
  const [sel, setSel] = useState(0)
  const [extra, setExtra] = useState({ players: [], matches: [] })
  const inpRef = useRef()

  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setOpen((v) => !v)
      } else if (e.key === 'Escape' && open) {
        setOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  useEffect(() => {
    if (!open) { setQ(''); setSel(0); return }
    setTimeout(() => inpRef.current?.focus(), 20)
    Promise.all([
      api.players().catch(() => []),
      api.matches(state?.me).catch(() => []),
    ]).then(([players, matches]) => setExtra({ players: players.slice(0, 40), matches: matches.slice(0, 20) }))
  }, [open, state?.me])

  const basePath = loc.pathname.startsWith('/player/') ? loc.pathname : '/'

  const items = useMemo(() => {
    const needle = q.trim().toLowerCase()
    const out = []
    for (const r of QUICK_ROUTES) {
      out.push({
        id: r.id,
        kind: t('Quick jump'),
        title: zh ? r.zh : r.en,
        search: `${r.en} ${r.zh} ${r.kw}`.toLowerCase(),
        go: () => (r.action === 'guide' ? onOpenGuide?.() : nav(r.direct || `${basePath}${r.path}`)),
      })
    }
    for (const m of extra.matches) {
      out.push({
        id: `m-${m.match_id}`,
        kind: t('Match'),
        title: `${mapName(m.map)} · ${m.wins_t}:${m.wins_ct} · ${String(m.played_at || '').slice(0, 16)}`,
        search: `${m.map} ${mapName(m.map)} ${m.match_result || ''} ${m.played_at}`.toLowerCase(),
        go: () => nav(`/match/${m.match_id}`),
      })
    }
    for (const p of extra.players) {
      out.push({
        id: `p-${p.steamid}`,
        kind: t('Player'),
        title: `${p.name} (${p.matches} ${t('matches')})`,
        search: `${p.name} ${p.steamid}`.toLowerCase(),
        go: () => nav(`/player/${p.steamid}`),
      })
    }
    const filtered = needle ? out.filter((x) => x.search.includes(needle)) : out.slice(0, 15)
    return filtered.slice(0, 14)
  }, [q, zh, extra, basePath])

  useEffect(() => { setSel(0) }, [q])

  if (!open) return null
  const onKeyDown = (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); setSel((i) => Math.min(items.length - 1, i + 1)) }
    else if (e.key === 'ArrowUp') { e.preventDefault(); setSel((i) => Math.max(0, i - 1)) }
    else if (e.key === 'Enter' && items[sel]) { e.preventDefault(); items[sel].go(); setOpen(false) }
  }

  return (
    <div className="cmdk-backdrop" onClick={() => setOpen(false)}>
      <div className="cmdk" onClick={(e) => e.stopPropagation()}>
        <input ref={inpRef} value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={onKeyDown}
          placeholder={t('cmdk_placeholder')} />
        <div className="cmdk-list">
          {!items.length && <div className="muted" style={{ padding: 16, textAlign: 'center' }}>{t('Nothing found')}</div>}
          {items.map((it, idx) => (
            <button key={it.id} className={`cmdk-item${idx === sel ? ' on' : ''}`}
              onClick={() => { it.go(); setOpen(false) }}>
              <span className="chip">{it.kind}</span>
              <span style={{ flex: 1, textAlign: 'left' }}>{it.title}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}

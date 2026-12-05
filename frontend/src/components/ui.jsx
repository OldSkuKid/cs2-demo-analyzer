import { useEffect, useState } from 'react'
import Icon from './Icon'

export const ratingColor = (r) => r == null ? '#5b6577' : r >= 1.3 ? '#51cf66' : r >= 1.1 ? '#94d82d' : r >= 0.95 ? '#ffd43b' : r >= 0.8 ? '#ff922b' : '#ff6b6b'
export const sevColor = { high: '#ff6b6b', medium: '#ffd43b', low: '#74c0fc', info: '#51cf66', positive: '#51cf66' }
export const fmt = (v, d = 1) => v == null || Number.isNaN(v) ? '–' : typeof v === 'number' ? (Number.isInteger(v) && d !== 2 ? v : v.toFixed(d)) : v
// percentages are shown as whole numbers everywhere, so highlights and tables agree (74%, not 74% here and 74.3% there)
export const fmt0 = (v) => v == null || Number.isNaN(v) ? '–' : Math.round(v)
export const pct = (v) => v == null ? '–' : `${Math.round(v * 100)}%`
const WEAPONS = {
  ak47: 'AK-47', m4a1_silencer: 'M4A1-S', m4a1: 'M4A4', awp: 'AWP', ssg08: 'SSG 08 (鳥狙)', galilar: 'Galil AR', famas: 'FAMAS',
  aug: 'AUG', sg556: 'SG 553', scar20: 'SCAR-20', g3sg1: 'G3SG1', glock: 'Glock-18', usp_silencer: 'USP-S', hkp2000: 'P2000',
  deagle: 'Desert Eagle (沙鷹)', revolver: 'R8', tec9: 'Tec-9', fiveseven: 'Five-SeveN', p250: 'P250', cz75a: 'CZ75', elite: 'Dual Berettas',
  mp9: 'MP9', mac10: 'MAC-10', mp7: 'MP7', mp5sd: 'MP5-SD', ump45: 'UMP-45', p90: 'P90', bizon: 'PP-Bizon', nova: 'Nova',
  xm1014: 'XM1014', mag7: 'MAG-7', sawedoff: 'Sawed-Off', negev: 'Negev', m249: 'M249', hegrenade: 'HE', inferno: '燃燒彈',
  molotov: '燃燒彈', incgrenade: '燃燒彈', smokegrenade: '煙霧彈', flashbang: '閃光彈', decoy: '誘餌彈', c4: 'C4',
  knife: '刀', knife_t: '刀', taser: 'Zeus', world: '摔死 / 其他',
}
export const weaponName = (w) => WEAPONS[w] || w || '?'
// close a drawer or modal with the Escape key
export function useEscape(onClose, active = true) {
  useEffect(() => {
    if (!active || !onClose) return
    const h = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [onClose, active])
}
// the language picked in the app, for helpers that render names outside a component (set by App on every render)
let UI_LANG = 'zh'
export const setUiLang = (l) => { UI_LANG = l || 'zh' }
const MAPS = {
  mirage: ['Mirage', '荒漠迷城'], dust2: ['Dust II', '炙熱沙城 II'], inferno: ['Inferno', '煉獄小鎮'], nuke: ['Nuke', '核子危機'],
  ancient: ['Ancient', '遠古遺跡'], anubis: ['Anubis', '阿努比斯'], overpass: ['Overpass', '死亡遊樂園'], vertigo: ['Vertigo', '殞命大廈'],
  train: ['Train', '列車停放站'], cache: ['Cache', '死城之謎'], italy: ['Italy', '義大利小鎮'], office: ['Office', '辦公室'],
}
export const mapName = (m) => {
  const k = (m || '').replace(/^de_|^cs_/, '')
  const n = MAPS[k]
  return n ? n[UI_LANG === 'zh' ? 1 : 0] : k
}
const SOURCES = { perfectworld: ['Perfect World', '完美世界'], '5e': ['5E', '5E'], faceit: ['FACEIT', 'FACEIT'], valve: ['Valve MM', '官方匹配'], esea: ['ESEA', 'ESEA'] }
export const sourceName = (s) => (SOURCES[s] ? SOURCES[s][UI_LANG === 'zh' ? 1 : 0] : s || '')

export function Badge({ r, sm }) {
  return <span className={`badge${sm ? ' sm' : ''}`} style={{ background: ratingColor(r) }}>{r == null ? '–' : r.toFixed(2)}</span>
}
export function Stat({ label, value, delta, better = 'higher', icon, color, digits = 1, suffix = '' }) {
  let d = null
  if (delta != null && typeof value === 'number') {
    const diff = value - delta
    const good = better === 'higher' ? diff >= 0 : diff <= 0
    d = <div className={`d ${good ? 'good' : 'bad'}`}>{diff >= 0 ? '▲' : '▼'} {Math.abs(diff).toFixed(digits)}{suffix}</div>
  }
  return (
    <div className="stat">
      <div className="l row" style={{ gap: 6 }}>{icon && <Icon name={icon} size={14} color={color || '#8b95a8'} />}{label}</div>
      <div className="v" style={{ color }}>{typeof value === 'number' ? fmt(value, digits) : value}{typeof value === 'number' ? suffix : ''}</div>
      {d}
    </div>
  )
}
export function Bar({ value, max = 1, color = 'var(--accent)' }) {
  return <div className="bar"><div style={{ width: `${Math.max(0, Math.min(100, (100 * value) / (max || 1)))}%`, background: color }} /></div>
}
export function Spinner() { return <div className="spin" /> }
export function Empty({ children }) { return <div className="empty">{children}</div> }
export const sideChip = (s) => <span className={`chip ${s === 'T' ? 't' : 'ct'}`}>{s}</span>

export function LazyDetails({ open: initOpen = false, summary, className = 'card', style, children }) {
  const [open, setOpen] = useState(Boolean(initOpen))
  const [mounted, setMounted] = useState(Boolean(initOpen))
  useEffect(() => {
    if (initOpen) { setOpen(true); setMounted(true) }
  }, [initOpen])
  return (
    <details className={className} style={style} open={open}
      onToggle={(e) => {
        const isOpen = e.currentTarget.open
        setOpen(isOpen)
        if (isOpen) setMounted(true)
      }}>
      <summary style={{ cursor: 'pointer', fontWeight: 750 }}>{summary}</summary>
      {mounted && children}
    </details>
  )
}

import Icon from './Icon'

export const ratingColor = (r) => r == null ? '#5b6577' : r >= 1.3 ? '#51cf66' : r >= 1.1 ? '#94d82d' : r >= 0.95 ? '#ffd43b' : r >= 0.8 ? '#ff922b' : '#ff6b6b'
export const sevColor = { high: '#ff6b6b', medium: '#ffd43b', low: '#74c0fc', info: '#51cf66', positive: '#51cf66' }
export const fmt = (v, d = 1) => v == null || Number.isNaN(v) ? '–' : typeof v === 'number' ? (Number.isInteger(v) && d !== 2 ? v : v.toFixed(d)) : v
export const pct = (v) => v == null ? '–' : `${Math.round(v * 100)}%`
export const mapName = (m) => (m || '').replace(/^de_|^cs_/, '')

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

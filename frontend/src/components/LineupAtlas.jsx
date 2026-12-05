import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useLang, useT } from '../i18n'
import { drawBackground, toPx, useMapBackground } from './MapCanvas'
import { fmt, mapName, sideChip } from './ui'

const UT_COLOR = {
  smoke: '#ced4da',
  flash: '#ffd43b',
  molotov: '#ff922b',
  he: '#94d82d',
}

export default function LineupAtlas({ trajectories = [] }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh', nav = useNavigate()
  const maps = useMemo(() => [...new Set(trajectories.map((x) => x.map).filter(Boolean))], [trajectories])
  const [curMap, setCurMap] = useState('')
  const [side, setSide] = useState('All')
  const [typ, setTyp] = useState('All')
  const [effOnly, setEffOnly] = useState(false)
  const [hover, setHover] = useState(null)
  const ref = useRef(null)
  const S = 520

  const activeMap = maps.includes(curMap) ? curMap : (maps[0] || '')
  useEffect(() => {
    if (maps.length && !maps.includes(curMap)) setCurMap(maps[0])
  }, [maps.join(',')])

  const shown = useMemo(() => trajectories.filter((tr) => (
    tr.map === activeMap
    && (side === 'All' || tr.side === side)
    && (typ === 'All' || tr.type === typ)
    && (!effOnly || tr.effective)
  )), [trajectories, activeMap, side, typ, effOnly])

  const matchHint = shown[0]?.match_id || trajectories.find((x) => x.map === activeMap)?.match_id || null
  const bg = useMapBackground(activeMap, matchHint, false)

  useEffect(() => {
    const cv = ref.current
    if (!cv || !bg.ready) return
    const dpr = window.devicePixelRatio || 1
    if (cv.width !== S * dpr) { cv.width = S * dpr; cv.height = S * dpr }
    const ctx = cv.getContext('2d')
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    drawBackground(ctx, bg, S)
    const meta = bg.meta
    const k = S / 1024
    const P = (x, y) => { const q = toPx(meta, x, y); return q ? [q[0] * k, q[1] * k] : null }

    for (const tr of shown) {
      const p0 = P(tr.throw_x, tr.throw_y)
      const p1 = P(tr.x, tr.y)
      if (!p0 || !p1) continue
      const isHov = hover === tr
      const col = UT_COLOR[tr.type] || '#adb5bd'
      ctx.save()
      ctx.globalAlpha = isHov ? 1 : tr.wasted ? 0.34 : 0.85
      ctx.strokeStyle = isHov ? '#fff' : col
      ctx.fillStyle = isHov ? '#fff' : col
      ctx.lineWidth = isHov ? 2.4 : 1.5
      if (tr.wasted) ctx.setLineDash([4, 3])
      ctx.beginPath()
      ctx.moveTo(p0[0], p0[1])
      ctx.lineTo(p1[0], p1[1])
      ctx.stroke()
      ctx.setLineDash([])

      // Throw origin dot
      ctx.beginPath()
      ctx.arc(p0[0], p0[1], isHov ? 3.5 : 2.3, 0, Math.PI * 2)
      ctx.fill()

      // Arrowhead at landing
      const ang = Math.atan2(p1[1] - p0[1], p1[0] - p0[0])
      const hl = isHov ? 8 : 6
      ctx.beginPath()
      ctx.moveTo(p1[0], p1[1])
      ctx.lineTo(p1[0] - hl * Math.cos(ang - 0.45), p1[1] - hl * Math.sin(ang - 0.45))
      ctx.lineTo(p1[0] - hl * Math.cos(ang + 0.45), p1[1] - hl * Math.sin(ang + 0.45))
      ctx.closePath()
      ctx.fill()
      ctx.restore()
    }
  }, [bg, shown, hover])

  const onMove = (e) => {
    const cv = ref.current
    if (!cv || !bg.meta) return
    const rect = cv.getBoundingClientRect()
    const mx = ((e.clientX - rect.left) / rect.width) * S
    const my = ((e.clientY - rect.top) / rect.height) * S
    const k = S / 1024
    let best = null, bestD = 16
    for (const tr of shown) {
      const q1 = toPx(bg.meta, tr.x, tr.y)
      const q0 = toPx(bg.meta, tr.throw_x, tr.throw_y)
      const d1 = q1 ? Math.hypot(q1[0] * k - mx, q1[1] * k - my) : 999
      const d0 = q0 ? Math.hypot(q0[0] * k - mx, q0[1] * k - my) : 999
      const d = Math.min(d1, d0)
      if (d < bestD) { bestD = d; best = tr }
    }
    setHover(best)
  }

  if (!trajectories.length) return <div className="muted" style={{ fontSize: '.84rem', marginTop: 10 }}>{t('Re-import demos cleanly or throw grenades to unlock lineup trajectories.')}</div>

  const effCount = shown.filter((x) => x.effective).length
  const wastedCount = shown.filter((x) => x.wasted).length

  return (
    <div style={{ marginTop: 12 }}>
      <div className="row wrap between" style={{ gap: 10, marginBottom: 12 }}>
        <div className="row wrap" style={{ gap: 8 }}>
          <select value={activeMap} onChange={(e) => setCurMap(e.target.value)}>
            {maps.map((m) => <option key={m} value={m}>{mapName(m)}</option>)}
          </select>
          <span className="seg">
            {['All', 'T', 'CT'].map((s) => (
              <button key={s} className={side === s ? 'on' : ''} onClick={() => setSide(s)}>{s === 'All' ? t('Both') : s}</button>
            ))}
          </span>
          <span className="seg">
            {[['All', 'All'], ['smoke', 'Smoke'], ['flash', 'Flash'], ['molotov', 'Molotov'], ['he', 'HE']].map(([k, lbl]) => (
              <button key={k} className={typ === k ? 'on' : ''} onClick={() => setTyp(k)}>{t(lbl)}</button>
            ))}
          </span>
          <button className={`pill ${effOnly ? 'on' : ''}`} onClick={() => setEffOnly((v) => !v)}>
            {t('Effective only')}
          </button>
        </div>
        <div className="row" style={{ gap: 10, fontSize: '.82rem' }}>
          <span className="chip">{shown.length} {t('throws')}</span>
          <span className="chip good">{effCount} {t('effective')}</span>
          <span className="chip bad">{wastedCount} {t('wasted')}</span>
        </div>
      </div>

      <div className="grid g2" style={{ alignItems: 'start' }}>
        <div>
          <canvas ref={ref} width={S} height={S} onMouseMove={onMove} onMouseLeave={() => setHover(null)}
            onClick={() => hover && nav(`/match/${hover.match_id}?round=${hover.round}&t=${hover.t}`)}
            style={{ width: '100%', maxWidth: S, borderRadius: 14, border: '1px solid var(--line)', cursor: hover ? 'pointer' : 'default' }} />
          <div className="legend" style={{ marginTop: 8 }}>
            <span><i style={{ width: 9, height: 9, borderRadius: 9, background: '#ced4da' }} />Smoke</span>
            <span><i style={{ width: 9, height: 9, borderRadius: 9, background: '#ffd43b' }} />Flash</span>
            <span><i style={{ width: 9, height: 9, borderRadius: 9, background: '#ff922b' }} />Molotov</span>
            <span><i style={{ width: 9, height: 9, borderRadius: 9, background: '#94d82d' }} />HE</span>
            <span className="muted">({zh ? '虛線＝無效/浪費' : 'dashed = wasted'})</span>
          </div>
        </div>

        <div className="card" style={{ background: '#0e1522' }}>
          <div className="muted" style={{ fontSize: '.76rem', fontWeight: 700, marginBottom: 8 }}>{t('Lineup inspector')}</div>
          {hover ? (
            <div style={{ display: 'grid', gap: 8, fontSize: '.86rem' }}>
              <div className="row wrap" style={{ gap: 8 }}>
                {sideChip(hover.side)}
                <b>{hover.type.toUpperCase()}</b>
                <span>→ <b>{hover.place || '?'}</b></span>
              </div>
              <div className="muted">{mapName(hover.map)} · R{hover.round} · {fmt(hover.t, 1)}s</div>
              <div className="row wrap" style={{ gap: 10 }}>
                {hover.enemy_dmg > 0 && <span className="chip good">{hover.enemy_dmg} DMG</span>}
                {hover.enemy_blind_s > 0 && <span className="chip good">{fmt(hover.enemy_blind_s, 1)}s {t('enemy blind')}</span>}
                {hover.team_blind_s >= 1.5 && <span className="chip bad">{fmt(hover.team_blind_s, 1)}s {t('Teamflash')}</span>}
                {hover.wasted && <span className="chip bad">{t('No enemy impact')}</span>}
              </div>
              <div className="muted" style={{ fontSize: '.78rem' }}>{t('Click map arrow to jump straight into this round replay.')}</div>
            </div>
          ) : (
            <div className="muted" style={{ fontSize: '.84rem', lineHeight: 1.6 }}>
              {t('atlas_hover_hint')}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

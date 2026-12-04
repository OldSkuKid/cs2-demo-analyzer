import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import Icon from './Icon'
import { drawBackground, toPx, useMapBackground } from './MapCanvas'
import { Spinner } from './ui'

const SIDE = { T: '#e8b04b', CT: '#5c9ded' }
const NADE = { smoke: 'rgba(206,212,218,.55)', molotov: 'rgba(232,89,12,.55)', flash: 'rgba(255,255,255,.9)', he: 'rgba(148,216,45,.8)' }

export default function Replay({ matchId, map, round, focus, rounds, setRound }) {
  const t = useT()
  const ref = useRef()
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [pos, setPos] = useState(0)          // seconds (relative to freeze end)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(2)
  const bg = useMapBackground(map, matchId)
  const S = 720

  useEffect(() => {
    setData(null); setErr(null); setPlaying(false)
    api.replay(matchId, round).then((d) => { setData(d); setPos(d.t[0]); setPlaying(true) }).catch((e) => setErr(String(e)))
  }, [matchId, round])

  useEffect(() => {
    if (!playing || !data) return
    let raf, prev = performance.now()
    const step = (now) => {
      const dt = (now - prev) / 1000; prev = now
      setPos((p) => {
        const n = p + dt * speed
        if (n >= data.t[data.t.length - 1]) { setPlaying(false); return data.t[data.t.length - 1] }
        return n
      })
      raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [playing, speed, data])

  useEffect(() => {
    const cv = ref.current
    if (!cv || !data || !bg.ready) return
    const dpr = window.devicePixelRatio || 1
    if (cv.width !== S * dpr) { cv.width = S * dpr; cv.height = S * dpr }
    const ctx = cv.getContext('2d'); ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    drawBackground(ctx, bg, S)
    const meta = data.meta, k = S / 1024
    const P = (x, y) => { const q = toPx(meta, x, y); return q ? [q[0] * k, q[1] * k] : null }
    // nades
    for (const n of data.nades) {
      if (pos < n.t || pos > n.until) continue
      const q = P(n.x, n.y); if (!q) continue
      const R = n.type === 'smoke' ? 144 : n.type === 'molotov' ? 120 : null
      const r = R ? (R / meta.scale) * k : 5 + 16 * ((pos - n.t) / (n.until - n.t || 1))
      ctx.fillStyle = NADE[n.type]; ctx.beginPath(); ctx.arc(q[0], q[1], r, 0, 7); ctx.fill()
    }
    // bomb
    if (data.bomb && pos >= data.bomb.t && data.bomb.x != null) {
      const q = P(data.bomb.x, data.bomb.y)
      if (q) { ctx.fillStyle = '#f06595'; ctx.fillRect(q[0] - 6, q[1] - 6, 12, 12); ctx.strokeStyle = '#fff'; ctx.strokeRect(q[0] - 6, q[1] - 6, 12, 12) }
    }
    // frame index (interpolate)
    const ts = data.t
    let i = ts.findIndex((x) => x > pos) - 1
    if (i < 0) i = pos <= ts[0] ? 0 : ts.length - 2
    const a = Math.max(0, Math.min(1, (pos - ts[i]) / ((ts[i + 1] ?? ts[i]) - ts[i] || 1)))
    // death markers so far
    for (const kf of data.kills) {
      if (kf.t > pos || kf.x == null) continue
      const q = P(kf.x, kf.y); if (!q) continue
      ctx.strokeStyle = SIDE[kf.victim_side] || '#aaa'; ctx.lineWidth = 2.5
      ctx.beginPath(); ctx.moveTo(q[0] - 5, q[1] - 5); ctx.lineTo(q[0] + 5, q[1] + 5); ctx.moveTo(q[0] + 5, q[1] - 5); ctx.lineTo(q[0] - 5, q[1] + 5); ctx.stroke()
    }
    // kill flashes (shot lines) for 1s
    for (const kf of data.kills) {
      if (pos < kf.t || pos > kf.t + 1 || kf.kx == null) continue
      const q1 = P(kf.kx, kf.ky), q2 = P(kf.x, kf.y)
      if (q1 && q2) { ctx.strokeStyle = 'rgba(255,255,255,.7)'; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(...q1); ctx.lineTo(...q2); ctx.stroke() }
    }
    for (const p of data.players) {
      const tr = data.tracks[p.steamid]; if (!tr) continue
      const f0 = tr[i], f1 = tr[i + 1] || f0
      if (!f0 || !f0[4]) continue
      const x = f0[0] + ((f1?.[0] ?? f0[0]) - f0[0]) * a, y = f0[1] + ((f1?.[1] ?? f0[1]) - f0[1]) * a
      const q = P(x, y); if (!q) continue
      const yaw = (f0[2] * Math.PI) / 180
      ctx.strokeStyle = 'rgba(255,255,255,.6)'; ctx.lineWidth = 1.5
      ctx.beginPath(); ctx.moveTo(q[0], q[1]); ctx.lineTo(q[0] + Math.cos(yaw) * 16, q[1] - Math.sin(yaw) * 16); ctx.stroke()
      const isMe = p.steamid === focus
      ctx.fillStyle = SIDE[p.side] || '#aaa'; ctx.beginPath(); ctx.arc(q[0], q[1], isMe ? 8 : 6.5, 0, 7); ctx.fill()
      ctx.lineWidth = isMe ? 3 : 1.2; ctx.strokeStyle = isMe ? '#fff' : 'rgba(0,0,0,.8)'; ctx.stroke()
      ctx.font = `${isMe ? 700 : 500} 11px Inter, sans-serif`; ctx.fillStyle = isMe ? '#fff' : 'rgba(232,235,242,.85)'
      ctx.fillText((p.name || '').slice(0, 12), q[0] + 10, q[1] - 8)
    }
    ctx.font = '700 15px Inter, sans-serif'; ctx.fillStyle = '#fff'
    ctx.fillText(`${t('Round')} ${data.round} · ${pos < 0 ? t('Freeze time') : `${pos.toFixed(1)}s`}`, 14, 24)
  }, [data, bg, pos])

  if (err) return <div className="empty">{err}</div>
  if (!data || !bg.ready) return <Spinner />
  const tmin = data.t[0], tmax = data.t[data.t.length - 1]
  const ts = data.t
  let fi = ts.findIndex((x) => x > pos) - 1; if (fi < 0) fi = 0
  return (
    <div className="rp">
      <div>
        <canvas ref={ref} style={{ width: '100%', maxWidth: S, aspectRatio: '1', borderRadius: 16, border: '1px solid var(--line)', display: 'block' }} />
        <div className="row" style={{ marginTop: 10 }}>
          <button className="btn primary" onClick={() => { if (pos >= tmax) setPos(tmin); setPlaying(!playing) }}>{t(playing ? 'Pause' : 'Play')}</button>
          <input type="range" min={tmin} max={tmax} step="0.05" value={pos} onChange={(e) => { setPos(+e.target.value); setPlaying(false) }} />
          <select value={speed} onChange={(e) => setSpeed(+e.target.value)}>{[0.5, 1, 2, 4, 8].map((s) => <option key={s} value={s}>{s}×</option>)}</select>
        </div>
        <div className="rstrip" style={{ marginTop: 10 }}>
          {rounds.map((r) => (
            <div key={r.round} className="rbox" onClick={() => setRound(r.round)}
              style={{ borderColor: r.round === round ? '#fff' : r.focus_won === false ? 'rgba(255,107,107,.5)' : r.focus_won ? 'rgba(81,207,102,.5)' : '#2a3550', background: r.round === round ? 'rgba(255,138,61,.25)' : 'transparent', width: 30, height: 30 }}>{r.round}</div>))}
        </div>
      </div>
      <div className="side">
        {['T', 'CT'].map((s) => (
          <div key={s} className="card" style={{ padding: 12 }}>
            <div style={{ fontWeight: 800, color: SIDE[s], marginBottom: 6 }}>{s}</div>
            {data.players.filter((p) => p.side === s).map((p) => {
              const f = data.tracks[p.steamid]?.[fi]
              const hp = f ? (f[4] ? f[3] : 0) : 0
              return (
                <div key={p.steamid} className={`pl ${hp ? '' : 'dead'}`} style={{ marginBottom: 4, outline: p.steamid === focus ? '1px solid var(--accent)' : 'none' }}>
                  <span style={{ width: 92, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.name}</span>
                  <div className="hpbar"><div style={{ width: `${hp}%`, background: hp > 50 ? '#51cf66' : hp > 20 ? '#ffd43b' : '#ff6b6b' }} /></div>
                  <span className="muted" style={{ width: 70, fontSize: '.7rem', textAlign: 'right', overflow: 'hidden' }}>{f?.[5]?.replace('weapon_', '') || ''}</span>
                </div>)
            })}
          </div>))}
        <div className="card" style={{ padding: 12 }}>
          <div style={{ fontWeight: 800, marginBottom: 6 }}>{t('Kill feed')}</div>
          {data.kills.filter((k) => k.t <= pos).map((k, i) => (
            <div key={i} className="kf" style={{ outline: k.killer_steamid === focus || k.victim_steamid === focus ? '1px solid rgba(255,138,61,.6)' : 'none' }}>
              <span className="muted" style={{ width: 34 }}>{k.t.toFixed(0)}s</span>
              <span style={{ color: SIDE[k.killer_side] }}>{k.killer}</span>
              <span className="muted">{k.weapon}{k.headshot ? <Icon name="headshot" size={12} color="#ffd43b" style={{ marginLeft: 3 }} /> : ''}</span>
              <span style={{ color: SIDE[k.victim_side] }}>{k.victim}</span>
            </div>))}
        </div>
      </div>
    </div>
  )
}

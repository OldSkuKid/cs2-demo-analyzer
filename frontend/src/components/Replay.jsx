import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import Icon from './Icon'
import { drawBackground, toPx, useMapBackground } from './MapCanvas'
import { Spinner, weaponName } from './ui'

const SIDE = { T: '#e8b04b', CT: '#5c9ded' }
const NADE = { smoke: 'rgba(206,212,218,.55)', molotov: 'rgba(232,89,12,.55)', flash: 'rgba(255,255,255,.9)', he: 'rgba(148,216,45,.8)' }
const UTIL_BADGE = { S: ['#ced4da', 'Smoke'], F: ['#ffd43b', 'Flash'], H: ['#94d82d', 'HE'], M: ['#ff922b', 'Molotov'], D: ['#8b95a8', 'Decoy'], C: ['#f06595', 'C4'] }

// seconds since freeze time ended, as m:ss (negative = still in freeze time)
const clock = (s) => { const a = Math.abs(s), m = Math.floor(a / 60), r = Math.floor(a % 60); return `${s < 0 ? '-' : ''}${m}:${String(r).padStart(2, '0')}` }

function parseUtil(str) {
  if (!str) return []
  const out = []
  for (const m of String(str).matchAll(/([SFHMDC])(\d*)/g)) {
    out.push({ code: m[1], count: m[2] ? +m[2] : 1 })
  }
  return out
}

export default function Replay({ matchId, map, round, focus, rounds = [], setRound, initialTime = null, compact = false, loopStart = null, loopEnd = null }) {
  const t = useT()
  const ref = useRef()
  const initAppliedRef = useRef(null)
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  const [pos, setPos] = useState(0)          // seconds (relative to freeze end)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(compact ? 1 : 2)
  const [showAudio, setShowAudio] = useState(true)
  const [floor, setFloor] = useState('upper')
  const bg = useMapBackground(map, matchId, floor === 'lower')
  const S = compact ? 540 : 720

  useEffect(() => {
    setData(null); setErr(null); setPlaying(false)
    api.replay(matchId, round).then((d) => {
      setData(d)
      const tmin = d.t[0] ?? 0, tmax = d.t[d.t.length - 1] ?? 0
      const lo = loopStart != null ? Math.max(tmin, loopStart) : tmin
      const applyInit = loopStart == null && initialTime != null && !Number.isNaN(initialTime) && initAppliedRef.current !== initialTime
      if (applyInit) initAppliedRef.current = initialTime
      const start = loopStart != null ? lo : applyInit ? Math.max(tmin, Math.min(tmax, initialTime - 2.5)) : tmin
      if (d.meta?.lower_z != null && focus && d.tracks?.[focus]) {
        const sf = d.tracks[focus].find((f) => f && f[4])
        if (sf && sf[12] != null && sf[12] <= d.meta.lower_z) setFloor('lower')
        else setFloor('upper')
      } else {
        setFloor('upper')
      }
      setPos(start)
      setPlaying(true)
    }).catch((e) => setErr(String(e)))
  }, [matchId, round, loopStart, loopEnd])

  useEffect(() => {
    if (!data || initialTime == null || Number.isNaN(initialTime) || initAppliedRef.current === initialTime) return
    initAppliedRef.current = initialTime
    const tmin = data.t[0] ?? 0, tmax = data.t[data.t.length - 1] ?? 0
    setPos(Math.max(tmin, Math.min(tmax, initialTime - 2.5)))
  }, [initialTime])

  useEffect(() => {
    if (!data) return
    const tmin = data.t[0] ?? 0, tmax = data.t[data.t.length - 1] ?? 0
    const onKey = (e) => {
      if (e.target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return
      if (e.code === 'Space') {
        e.preventDefault()
        setPlaying((p) => {
          if (!p && pos >= tmax) setPos(tmin)
          return !p
        })
      } else if (e.code === 'ArrowLeft') {
        e.preventDefault(); setPlaying(false); setPos((p) => Math.max(tmin, p - 2))
      } else if (e.code === 'ArrowRight') {
        e.preventDefault(); setPlaying(false); setPos((p) => Math.min(tmax, p + 2))
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [data, pos])

  useEffect(() => {
    if (!playing || !data) return
    let raf, prev = performance.now()
    const tmin = data.t[0] ?? 0, tmax = data.t[data.t.length - 1] ?? 0
    const lo = loopStart != null ? Math.max(tmin, loopStart) : tmin
    const hi = loopEnd != null ? Math.min(tmax, loopEnd) : tmax
    const step = (now) => {
      const dt = (now - prev) / 1000; prev = now
      setPos((p) => {
        const n = p + dt * speed
        if (n >= hi) {
          if (loopStart != null && loopEnd != null) return lo
          setPlaying(false)
          return hi
        }
        return n
      })
      raf = requestAnimationFrame(step)
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [playing, speed, data, loopStart, loopEnd])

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
    const labels = []      // name tags already drawn: move or drop a tag that would overlap one
    const drawOrder = [...data.players].sort((a, b) => (a.steamid === focus ? -1 : b.steamid === focus ? 1 : 0))
    for (const p of drawOrder) {
      const tr = data.tracks[p.steamid]; if (!tr) continue
      const f0 = tr[i], f1 = tr[i + 1] || f0
      if (!f0 || !f0[4]) continue
      const x = f0[0] + ((f1?.[0] ?? f0[0]) - f0[0]) * a, y = f0[1] + ((f1?.[1] ?? f0[1]) - f0[1]) * a
      const q = P(x, y); if (!q) continue
      const yaw = (f0[2] * Math.PI) / 180
      const hasLz = meta?.lower_z != null && f0[12] != null
      const onLower = hasLz ? f0[12] <= meta.lower_z : false
      const diffFloor = hasLz && ((floor === 'lower') !== onLower)
      ctx.save()
      if (diffFloor) ctx.globalAlpha = 0.32
      // footstep audio radius ring (audible ~1050u when moving fast)
      if (showAudio && (f0[13] || 0) >= 150) {
        const ar = (1050 / meta.scale) * k
        ctx.save()
        ctx.setLineDash([4, 4])
        ctx.strokeStyle = p.side === 'T' ? 'rgba(232,176,75,.38)' : 'rgba(92,157,237,.38)'
        ctx.lineWidth = 1.1
        ctx.beginPath(); ctx.arc(q[0], q[1], ar, 0, 7); ctx.stroke()
        ctx.restore()
      }
      // subtle FOV vision cone
      ctx.fillStyle = p.side === 'T' ? 'rgba(232,176,75,.11)' : 'rgba(92,157,237,.11)'
      ctx.beginPath(); ctx.moveTo(q[0], q[1]); ctx.arc(q[0], q[1], 78, -yaw - 0.45, -yaw + 0.45); ctx.closePath(); ctx.fill()
      // direction line
      ctx.strokeStyle = 'rgba(255,255,255,.6)'; ctx.lineWidth = 1.5
      ctx.beginPath(); ctx.moveTo(q[0], q[1]); ctx.lineTo(q[0] + Math.cos(yaw) * 16, q[1] - Math.sin(yaw) * 16); ctx.stroke()
      const isMe = p.steamid === focus
      const rDot = isMe ? 8 : 6.5
      // flashblind halo
      const flashS = f0[10] || 0
      if (flashS > 0.2) {
        ctx.strokeStyle = `rgba(255,255,255,${Math.min(0.95, 0.45 + flashS / 4)})`; ctx.lineWidth = 2.5
        ctx.beginPath(); ctx.arc(q[0], q[1], rDot + 4, 0, 7); ctx.stroke()
      }
      ctx.fillStyle = SIDE[p.side] || '#aaa'; ctx.beginPath(); ctx.arc(q[0], q[1], rDot, 0, 7); ctx.fill()
      ctx.lineWidth = isMe ? 3 : 1.2; ctx.strokeStyle = isMe ? '#fff' : 'rgba(0,0,0,.8)'; ctx.stroke()
      // C4 carrier dot
      if ((f0[11] || '').includes('C')) {
        ctx.fillStyle = '#f06595'; ctx.fillRect(q[0] - rDot - 4, q[1] - 4, 6, 6)
      }
      // compact HP bar under dot
      const hp = Math.max(0, Math.min(100, f0[3] || 0))
      ctx.fillStyle = 'rgba(0,0,0,.65)'; ctx.fillRect(q[0] - 11, q[1] + rDot + 3, 22, 3)
      ctx.fillStyle = hp > 50 ? '#51cf66' : hp > 20 ? '#ffd43b' : '#ff6b6b'
      ctx.fillRect(q[0] - 11, q[1] + rDot + 3, 22 * (hp / 100), 3)
      ctx.font = `${isMe ? 700 : 500} 11px Inter, sans-serif`; ctx.fillStyle = isMe ? '#fff' : 'rgba(232,235,242,.85)'
      const label = `${diffFloor ? (onLower ? '▼' : '▲') : ''}${(p.name || '').slice(0, 12)}`
      const lw = ctx.measureText(label).width, lh = 12
      const hits = (lx, ly) => labels.some((b) => lx < b[0] + b[2] && lx + lw > b[0] && ly - lh < b[1] && ly > b[1] - b[3])
      let placed = null
      for (const [dx, dy] of [[10, -8], [10, 18], [-10 - lw, -8], [-10 - lw, 18], [10, -20], [-10 - lw, -20]]) {
        if (!hits(q[0] + dx, q[1] + dy)) { placed = [q[0] + dx, q[1] + dy]; break }
      }
      if (placed) { ctx.fillText(label, placed[0], placed[1]); labels.push([placed[0], placed[1], lw, lh]) }
      ctx.restore()
    }
    ctx.font = '700 15px Inter, sans-serif'; ctx.fillStyle = '#fff'
    ctx.fillText(`${t('Round')} ${data.round} · ${pos < 0 ? t('Freeze time') : `${pos.toFixed(1)}s`}`, 14, 24)
  }, [data, bg, pos, showAudio, floor])

  if (err) return <div className="empty">{err}</div>
  if (!data || !bg.ready) return <Spinner />
  const tmin = data.t[0], tmax = data.t[data.t.length - 1]
  const ts = data.t
  let fi = ts.findIndex((x) => x > pos) - 1
  if (fi < 0) fi = pos <= ts[0] ? 0 : ts.length - 1
  const myDeath = data.kills.find((k) => k.victim_steamid === focus)
  const jumpTo = (sec) => { setPlaying(false); setPos(Math.max(tmin, Math.min(tmax, sec))) }
  return (
    <div className="rp">
      <div>
        <canvas ref={ref} style={{ width: '100%', maxWidth: S, aspectRatio: '1', borderRadius: 16, border: '1px solid var(--line)', display: 'block' }} />
        <div className="row" style={{ marginTop: 10 }}>
          <button className="btn primary" onClick={() => { if (pos >= tmax) setPos(tmin); setPlaying(!playing) }}>{t(playing ? 'Pause' : 'Play')}</button>
          <input type="range" min={tmin} max={tmax} step="0.05" value={pos} onChange={(e) => { setPos(+e.target.value); setPlaying(false) }} />
          <span className="clock" title={t('replay_clock_tip')}>{clock(pos)} / {clock(tmax)}</span>
          <select value={speed} onChange={(e) => setSpeed(+e.target.value)}>{[0.5, 1, 2, 4, 8].map((s) => <option key={s} value={s}>{s}×</option>)}</select>
        </div>
        <div className="row wrap" style={{ marginTop: 8, gap: 8 }}>
          {myDeath && <button className="btn small" onClick={() => jumpTo(myDeath.t - 2.5)}>{t('Jump to my death')} ({myDeath.t.toFixed(0)}s)</button>}
          {data.bomb && <button className="btn small" onClick={() => jumpTo(data.bomb.t - 2)}>{t('Jump to plant')} ({data.bomb.t.toFixed(0)}s)</button>}
          <button className={`pill ${showAudio ? 'on' : ''}`} onClick={() => setShowAudio((v) => !v)}>{t('Audio rings')}</button>
          {data.meta?.lower_z != null && (
            <span className="seg">
              <button className={floor === 'upper' ? 'on' : ''} onClick={() => setFloor('upper')}>{t('Upper')}</button>
              <button className={floor === 'lower' ? 'on' : ''} onClick={() => setFloor('lower')}>{t('Lower')}</button>
            </span>
          )}
          <span className="muted" style={{ fontSize: '.74rem', marginLeft: 'auto' }}>{t('replay_keys')}</span>
        </div>
        {!compact && (
          <div className="rstrip" style={{ marginTop: 10 }}>
            {rounds.map((r) => (
              <div key={r.round} className="rbox" onClick={() => setRound(r.round)}
                style={{ borderColor: r.round === round ? '#fff' : r.focus_won === false ? 'rgba(255,107,107,.5)' : r.focus_won ? 'rgba(81,207,102,.5)' : '#2a3550', background: r.round === round ? 'rgba(255,138,61,.25)' : 'transparent', width: 30, height: 30 }}>{r.round}</div>))}
          </div>
        )}
      </div>
      <div className="side">
        {['T', 'CT'].map((s) => (
          <div key={s} className="card" style={{ padding: 12 }}>
            <div style={{ fontWeight: 800, color: SIDE[s], marginBottom: 6 }}>{s}</div>
            {data.players.filter((p) => p.side === s).map((p) => {
              const f = data.tracks[p.steamid]?.[fi]
              const alive = f ? f[4] : false
              const hp = f && alive ? f[3] : 0
              const armor = f ? (f[6] || 0) : 0
              const helmet = f ? Boolean(f[7]) : false
              const defuser = f ? Boolean(f[8]) : false
              const bal = f ? (f[9] || 0) : 0
              const flashS = f ? (f[10] || 0) : 0
              const utils = parseUtil(f?.[11])
              const weap = weaponName(f?.[5]?.replace('weapon_', ''))
              return (
                <div key={p.steamid} className={`pl-hud ${alive ? '' : 'dead'}`} style={{ outline: p.steamid === focus ? '1px solid var(--accent)' : 'none' }}>
                  <div className="row between" style={{ gap: 6 }}>
                    <span style={{ fontWeight: p.steamid === focus ? 700 : 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', flex: 1 }}>
                      {p.name}{flashS > 0.2 ? ' ☀' : ''}
                    </span>
                    <span className="muted" style={{ fontSize: '.7rem' }}>${bal}</span>
                    <span style={{ width: 26, textAlign: 'right', fontWeight: 700, fontSize: '.74rem', color: hp > 50 ? '#51cf66' : hp > 20 ? '#ffd43b' : '#ff6b6b' }}>{hp}</span>
                  </div>
                  <div className="hpbar" style={{ margin: '3px 0' }}><div style={{ width: `${hp}%`, background: hp > 50 ? '#51cf66' : hp > 20 ? '#ffd43b' : '#ff6b6b' }} /></div>
                  <div className="row between" style={{ gap: 4, fontSize: '.68rem' }}>
                    <span className="muted" style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {armor > 0 ? (helmet ? 'KH ' : 'K ') : ''}{defuser ? '✂ ' : ''}{weap}
                    </span>
                    <span className="row" style={{ gap: 3 }}>
                      {utils.map((u, idx) => (
                        <span key={idx} title={UTIL_BADGE[u.code]?.[1]} style={{ padding: '0 4px', borderRadius: 4, background: 'rgba(255,255,255,.08)', color: UTIL_BADGE[u.code]?.[0], fontWeight: 700 }}>
                          {u.code}{u.count > 1 ? u.count : ''}
                        </span>
                      ))}
                    </span>
                  </div>
                </div>)
            })}
          </div>))}
        <div className="card" style={{ padding: 12 }}>
          <div className="row between" style={{ marginBottom: 6 }}>
            <span style={{ fontWeight: 800 }}>{t('Kill feed')}</span>
            <span className="muted" style={{ fontSize: '.7rem' }}>{t('Click to jump')}</span>
          </div>
          {data.kills.map((k, i) => (
            <div key={i} className="kf" onClick={() => jumpTo(k.t - 2.5)}
              style={{
                cursor: 'pointer',
                opacity: k.t <= pos ? 1 : 0.45,
                outline: k.killer_steamid === focus || k.victim_steamid === focus ? '1px solid rgba(255,138,61,.6)' : 'none',
              }}>
              <span className="muted" style={{ width: 32 }}>{k.t.toFixed(0)}s</span>
              <span style={{ color: SIDE[k.killer_side], overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{k.killer}</span>
              <span className="muted" style={{ fontSize: '.72rem', whiteSpace: 'nowrap' }}>{weaponName(k.weapon)}{k.headshot ? <Icon name="headshot" size={11} color="#ffd43b" style={{ marginLeft: 2 }} /> : ''}</span>
              <span style={{ color: SIDE[k.victim_side], overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{k.victim}</span>
            </div>))}
        </div>
      </div>
    </div>
  )
}

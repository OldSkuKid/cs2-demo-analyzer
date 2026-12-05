import { useEffect, useRef, useState } from 'react'
import { api } from '../api'

const imgCache = {}
const fpCache = {}
export function toPx(meta, x, y) {
  if (!meta || !meta.scale) return null
  return [(x - meta.pos_x) / meta.scale, (meta.pos_y - y) / meta.scale]
}

// Loads radar image (if downloaded) or a movement footprint silhouette; returns a drawBackground(ctx, size) fn.
export function useMapBackground(map, matchId, lower = false) {
  const [bg, setBg] = useState({ meta: null, img: null, fp: null, ready: false })
  useEffect(() => {
    if (!map) return
    let live = true
    api.mapMeta(map).then(async (meta) => {
      let img = null, fp = null
      if (meta.radar) {
        const key = lower ? `${map}:lower` : map
        const load = (u) => new Promise((res) => { const i = new Image(); i.onload = () => res(i); i.onerror = () => res(null); i.src = u })
        img = imgCache[key] || await load(`/api/maps/${map}/radar.png${lower ? '?lower=true' : ''}`)
        if (!img && lower) img = imgCache[map] || await load(`/api/maps/${map}/radar.png`)
        if (img) imgCache[key] = img
      }
      if (!img) {
        const key = matchId || map
        try { fp = fpCache[key] || await (matchId ? api.footprint(matchId) : api.mapFootprint(map)) } catch { fp = null }
        if (fp) { fpCache[key] = fp; fp.canvas = fp.canvas || fpCanvas(fp) }
      }
      if (live) setBg({ meta, img, fp, ready: true })
    }).catch(() => live && setBg({ meta: null, img: null, fp: null, ready: true }))
    return () => { live = false }
  }, [map, matchId, lower])
  return bg
}
function fpCanvas(fp) {
  const n = fp.size, c = document.createElement('canvas'); c.width = n; c.height = n
  const g = c.getContext('2d'), im = g.createImageData(n, n)
  for (let i = 0; i < n * n; i++) {
    if (fp.grid[i] === '1') { im.data[i * 4] = 52; im.data[i * 4 + 1] = 66; im.data[i * 4 + 2] = 94; im.data[i * 4 + 3] = 255 }
  }
  g.putImageData(im, 0, 0)
  // soften: draw blurred copy
  const c2 = document.createElement('canvas'); c2.width = n; c2.height = n
  const g2 = c2.getContext('2d'); g2.filter = 'blur(1.2px)'; g2.drawImage(c, 0, 0); g2.filter = 'none'; g2.drawImage(c, 0, 0)
  return c2
}
export function drawBackground(ctx, bg, S) {
  ctx.fillStyle = '#0b1019'; ctx.fillRect(0, 0, S, S)
  if (bg.img) { ctx.globalAlpha = 0.9; ctx.drawImage(bg.img, 0, 0, S, S); ctx.globalAlpha = 1; return }
  if (bg.fp && bg.fp.canvas) {
    const [x0, x1, y0, y1] = bg.fp.extent
    const k = S / 1024
    ctx.imageSmoothingEnabled = true
    ctx.drawImage(bg.fp.canvas, x0 * k, y0 * k, (x1 - x0) * k, (y1 - y0) * k)
  }
}

// Static map with points: [{x,y,color,r,kx,ky,line}]
export default function MapCanvas({ map, matchId, points = [], size = 560, heat = false }) {
  const ref = useRef()
  const bg = useMapBackground(map, matchId)
  useEffect(() => {
    const cv = ref.current; if (!cv || !bg.ready) return
    const dpr = window.devicePixelRatio || 1
    cv.width = size * dpr; cv.height = size * dpr
    const ctx = cv.getContext('2d'); ctx.scale(dpr, dpr)
    drawBackground(ctx, bg, size)
    const k = size / 1024
    if (heat) {
      ctx.globalCompositeOperation = 'lighter'
      for (const p of points) {
        const q = toPx(bg.meta, p.x, p.y); if (!q) continue
        const g = ctx.createRadialGradient(q[0] * k, q[1] * k, 0, q[0] * k, q[1] * k, 22)
        g.addColorStop(0, 'rgba(255,90,60,.35)'); g.addColorStop(1, 'rgba(255,90,60,0)')
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(q[0] * k, q[1] * k, 22, 0, 7); ctx.fill()
      }
      ctx.globalCompositeOperation = 'source-over'
    }
    for (const p of points) {
      const q = toPx(bg.meta, p.x, p.y); if (!q) continue
      if (p.kx != null && p.line) {
        const kq = toPx(bg.meta, p.kx, p.ky)
        if (kq) {
          ctx.strokeStyle = 'rgba(255,255,255,.22)'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(q[0] * k, q[1] * k); ctx.lineTo(kq[0] * k, kq[1] * k); ctx.stroke()
          ctx.fillStyle = '#748ffc'; ctx.beginPath(); ctx.arc(kq[0] * k, kq[1] * k, 3, 0, 7); ctx.fill()
        }
      }
      ctx.fillStyle = p.color || '#ff6b6b'; ctx.strokeStyle = 'rgba(0,0,0,.7)'; ctx.lineWidth = 1.2
      ctx.beginPath(); ctx.arc(q[0] * k, q[1] * k, p.r || 4, 0, 7); ctx.fill(); ctx.stroke()
    }
  }, [bg, points, size, heat])
  if (!bg.ready) return <div style={{ width: size, height: size }} className="spin" />
  if (!bg.meta?.scale) return <div className="empty" style={{ width: size }}>No map transform for {map}</div>
  return <canvas ref={ref} style={{ width: '100%', maxWidth: size, aspectRatio: '1', borderRadius: 14, border: '1px solid var(--line)' }} />
}

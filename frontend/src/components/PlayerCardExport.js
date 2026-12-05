import { mapName } from './ui'

export function downloadPlayerCard(ov, rat, lang = 'zh') {
  if (!ov || !rat) return
  const zh = lang === 'zh'
  const W = 1200, H = 630
  const cv = document.createElement('canvas')
  cv.width = W; cv.height = H
  const ctx = cv.getContext('2d')

  // Background gradient
  const g = ctx.createLinearGradient(0, 0, W, H)
  g.addColorStop(0, '#141d31'); g.addColorStop(0.55, '#0b1019'); g.addColorStop(1, '#10192b')
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H)
  // Glows
  const r1 = ctx.createRadialGradient(140, 80, 10, 140, 80, 420)
  r1.addColorStop(0, 'rgba(255,138,61,.26)'); r1.addColorStop(1, 'transparent')
  ctx.fillStyle = r1; ctx.fillRect(0, 0, W, H)
  const r2 = ctx.createRadialGradient(1060, 560, 10, 1060, 560, 420)
  r2.addColorStop(0, 'rgba(92,157,237,.22)'); r2.addColorStop(1, 'transparent')
  ctx.fillStyle = r2; ctx.fillRect(0, 0, W, H)

  // Border
  ctx.strokeStyle = '#263149'; ctx.lineWidth = 2; ctx.strokeRect(18, 18, W - 36, H - 36)

  // Header
  ctx.fillStyle = '#8b95a8'; ctx.font = '700 18px Inter, "Microsoft JhengHei", sans-serif'
  ctx.fillText(`CS2 DEMO ANALYZER · ${rat.matches} ${zh ? '場比賽' : 'MATCHES'}`, 52, 64)
  ctx.fillStyle = '#e8ebf2'; ctx.font = '800 54px Inter, "Microsoft JhengHei", sans-serif'
  ctx.fillText(String(ov.name || 'Player').slice(0, 18), 52, 124)

  const arch = rat.archetype || {}
  ctx.fillStyle = '#ff8a3d'; ctx.font = '700 22px Inter, "Microsoft JhengHei", sans-serif'
  ctx.fillText(zh ? (arch.title_zh || '') : (arch.title || ''), 52, 162)

  // 4 Hero Metrics boxes
  const T = ov.totals || {}
  const cards = [
    ['HLTV 3.0', rat.rating_3 != null ? rat.rating_3.toFixed(2) : '–', '#ff8a3d'],
    ['Leetify', rat.leetify != null ? `${rat.leetify >= 0 ? '+' : ''}${rat.leetify.toFixed(2)}` : '–', (rat.leetify ?? 0) >= 0 ? '#51cf66' : '#ff6b6b'],
    ['RWS', rat.rws != null ? rat.rws.toFixed(1) : '–', '#5c9ded'],
    [zh ? '勝率' : 'WIN %', T.matches ? `${Math.round((100 * T.wins) / T.matches)}%` : '–', '#ffd43b'],
  ]
  cards.forEach(([lbl, val, col], idx) => {
    const x = 52 + idx * 172, y = 200
    ctx.fillStyle = '#121925'; ctx.fillRect(x, y, 156, 108)
    ctx.strokeStyle = '#263149'; ctx.lineWidth = 1.5; ctx.strokeRect(x, y, 156, 108)
    ctx.fillStyle = '#8b95a8'; ctx.font = '700 15px Inter, sans-serif'; ctx.fillText(lbl, x + 16, y + 32)
    ctx.fillStyle = col; ctx.font = '800 38px Inter, sans-serif'; ctx.fillText(val, x + 16, y + 84)
  })

  // Core Mechanics row
  const aim = ov.aim || {}
  const stats = [
    ['ADR', T.adr != null ? T.adr.toFixed(1) : '–'],
    ['KAST', T.kast != null ? `${T.kast.toFixed(0)}%` : '–'],
    ['HS%', T.hs_pct != null ? `${T.hs_pct.toFixed(0)}%` : '–'],
    ['TTD', aim.ttd_ms_median != null ? `${aim.ttd_ms_median}ms` : '–'],
    [zh ? '預瞄誤差' : 'PRE-AIM', aim.pre_aim_deg_median != null ? `${aim.pre_aim_deg_median}°` : '–'],
  ]
  stats.forEach(([lbl, val], idx) => {
    const x = 52 + idx * 138, y = 336
    ctx.fillStyle = '#172031'; ctx.fillRect(x, y, 126, 84)
    ctx.strokeStyle = '#222c3f'; ctx.strokeRect(x, y, 126, 84)
    ctx.fillStyle = '#8b95a8'; ctx.font = '700 14px Inter, sans-serif'; ctx.fillText(lbl, x + 14, y + 28)
    ctx.fillStyle = '#e8ebf2'; ctx.font = '800 26px Inter, sans-serif'; ctx.fillText(val, x + 14, y + 66)
  })

  // Top 3 maps
  ctx.fillStyle = '#8b95a8'; ctx.font = '700 16px Inter, "Microsoft JhengHei", sans-serif'
  ctx.fillText(zh ? '主要地圖表現' : 'TOP MAPS', 52, 468)
  ;(ov.by_map || []).slice().sort((a, b) => b.matches - a.matches).slice(0, 3).forEach((m, idx) => {
    const x = 52 + idx * 230, y = 486
    ctx.fillStyle = '#121925'; ctx.fillRect(x, y, 214, 78)
    ctx.strokeStyle = '#222c3f'; ctx.strokeRect(x, y, 214, 78)
    ctx.fillStyle = '#e8ebf2'; ctx.font = '700 20px Inter, sans-serif'; ctx.fillText(mapName(m.map), x + 14, y + 32)
    ctx.fillStyle = '#8b95a8'; ctx.font = '600 15px Inter, sans-serif'
    ctx.fillText(`${m.matches} ${zh ? '場' : 'M'} · ${m.wins}W · ${m.adr?.toFixed(0)} ADR`, x + 14, y + 60)
  })

  // 5-pillar Pentagon Radar on right side
  const pillars = rat.pillars || []
  const cx = 965, cy = 320, R = 165
  ctx.strokeStyle = '#263149'; ctx.lineWidth = 1
  for (const frac of [0.25, 0.5, 0.75, 1]) {
    ctx.beginPath()
    pillars.forEach((_, i) => {
      const ang = -Math.PI / 2 + (i * 2 * Math.PI) / 5
      const px = cx + Math.cos(ang) * R * frac, py = cy + Math.sin(ang) * R * frac
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py)
    })
    ctx.closePath(); ctx.stroke()
  }
  const drawPoly = (key, stroke, fill) => {
    ctx.beginPath()
    pillars.forEach((p, i) => {
      const ang = -Math.PI / 2 + (i * 2 * Math.PI) / 5
      const v = Math.max(0, Math.min(100, p[key] || 0)) / 100
      const px = cx + Math.cos(ang) * R * v, py = cy + Math.sin(ang) * R * v
      if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py)
    })
    ctx.closePath(); ctx.fillStyle = fill; ctx.fill(); ctx.strokeStyle = stroke; ctx.lineWidth = 2.5; ctx.stroke()
  }
  drawPoly('lobby', '#5c9ded', 'rgba(92,157,237,.16)')
  drawPoly('you', '#ff8a3d', 'rgba(255,138,61,.34)')
  pillars.forEach((p, i) => {
    const ang = -Math.PI / 2 + (i * 2 * Math.PI) / 5
    const lx = cx + Math.cos(ang) * (R + 28), ly = cy + Math.sin(ang) * (R + 24)
    ctx.fillStyle = '#cfd5e1'; ctx.font = '700 15px Inter, "Microsoft JhengHei", sans-serif'
    ctx.textAlign = 'center'; ctx.fillText(`${zh ? p.label_zh : p.label} (${Math.round(p.you)})`, lx, ly)
  })
  ctx.textAlign = 'left'

  const a = document.createElement('a')
  a.download = `cs2-card-${String(ov.name || 'player').replace(/[^a-zA-Z0-9_-]/g, '')}.png`
  a.href = cv.toDataURL('image/png')
  a.click()
}

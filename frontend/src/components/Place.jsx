import { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api'
import { useLang } from '../i18n'
import MapCanvas from './MapCanvas'

const cache = {}
const pending = {}
export function setPlaces(map, r) { cache[map] = r; pending[map] = Promise.resolve(r) }

export function usePlaces(map) {
  const [d, setD] = useState(cache[map] || null)
  useEffect(() => {
    if (!map || cache[map]) { setD(cache[map] || null); return }
    pending[map] = pending[map] || api.places(map).then((r) => (cache[map] = r)).catch(() => (cache[map] = { callouts: {}, points: {} }))
    let live = true
    pending[map].then((r) => live && setD(r))
    return () => { live = false }
  }, [map])
  return d
}

// Readable callout for a map place name. Hover shows where it is on a mini-map.
// marks: exact spots [{x, y, color, r}] drawn on top (where a grenade landed, where you died, ...)
export default function Place({ map, place, raw = true, marks, legend }) {
  const lang = useLang()
  const d = usePlaces(place ? map : null)
  const [open, setOpen] = useState(null)
  // fixed position so the popup is never clipped by scrolling tables
  const show = (e) => {
    const r = e.currentTarget.getBoundingClientRect()
    const W = 252, H = 300
    const left = Math.max(8, Math.min(r.left, window.innerWidth - W - 8))
    const top = r.bottom + H + 8 > window.innerHeight ? Math.max(8, r.top - H - 6) : r.bottom + 6
    setOpen({ left, top })
  }
  const c = d?.callouts?.[place]
  // never show the raw nav-mesh id (BombsiteA, SideEntrance, ...) as the name in the Chinese UI
  const label = c ? (lang === 'zh' ? c.zh || c.en : c.en) : place
  const pts = useMemo(() => {
    if (!open || !d) return []
    const other = Object.entries(d.points).filter(([k]) => k !== place).flatMap(([, v]) => v.map(([x, y]) => ({ x, y, color: 'rgba(140,155,190,.35)', r: 1.4 })))
    const mine = (d.points[place] || []).map(([x, y]) => ({ x, y, color: marks?.length ? 'rgba(255,138,61,.35)' : '#ff8a3d', r: marks?.length ? 2 : 3 }))
    return [...other, ...mine, ...(marks || [])]
  }, [open, d, place, marks])
  if (!place) return <span className="muted">?</span>
  return (
    <span className="place" onMouseEnter={show} onMouseLeave={() => setOpen(null)} onClick={(e) => (open ? setOpen(null) : show(e))}>
      <span className="place-name">{label}</span>
      {raw && lang !== 'zh' && c && label !== place && <span className="place-raw">{place}</span>}
      {open && map && createPortal(
        <span className="place-pop" style={{ left: open.left, top: open.top }}>
          <MapCanvas map={map} points={pts} size={220} />
          <span className="place-hint"><b>{label}</b>{c?.hint ? ` · ${c.hint}` : ''}{lang !== 'zh' && <><br /><span className="muted">{place}</span></>}{legend && <><br />{legend}</>}</span>
        </span>, document.body)}
    </span>
  )
}

import { useEffect, useState } from 'react'
import { api } from '../api'
import { useT } from '../i18n'
import Icon from './Icon'
import Place, { setPlaces } from './Place'
import { mapName, Spinner } from './ui'

// Rename the map's places to the callouts you use. Saved to callouts.json in the app folder.
export default function CalloutEditor() {
  const t = useT()
  const [maps, setMaps] = useState(null)
  const [map, setMap] = useState(null)
  const [d, setD] = useState(null)
  const [edit, setEdit] = useState({})
  const [saved, setSaved] = useState(null)
  useEffect(() => { api.calloutMaps().then((r) => { setMaps(r); setMap(r.played[0] || r.maps[0]) }) }, [])
  useEffect(() => { if (map) { setD(null); setEdit({}); api.places(map).then(setD) } }, [map])
  if (!maps) return <Spinner />
  const places = d ? [...new Set([...Object.keys(d.points || {}), ...Object.keys(d.callouts || {})])]
    .sort((a, b) => (d.points?.[b]?.length || 0) - (d.points?.[a]?.length || 0)) : []
  const save = (place) => {
    const zh = edit[place]
    if (zh == null || zh === (d.callouts?.[place]?.zh ?? '')) return
    api.renamePlace(map, place, zh).then((r) => { setD(r); setPlaces(map, r); setSaved(place); setTimeout(() => setSaved(null), 1500) })
  }
  return (
    <div className="card" style={{ marginTop: 14 }}>
      <h3><Icon name="treasure-map" color="var(--accent)" />{t('Callouts')}</h3>
      <div className="muted cardnote">{t('callout_editor_note')}</div>
      <div className="filters" style={{ marginBottom: 10 }}>
        {maps.maps.map((m) => <button key={m} className={`pill ${m === map ? 'on' : ''}`} onClick={() => setMap(m)}>{mapName(m)}</button>)}
      </div>
      {!d ? <Spinner /> : (
        <div className="callouts">
          {places.map((pl) => {
            const c = d.callouts?.[pl]
            const val = edit[pl] ?? c?.zh ?? ''
            return (
              <div key={pl} className="crow">
                <div><Place map={map} place={pl} raw={false} /><div className="muted" style={{ fontSize: '.72rem' }}>{pl}{d.points?.[pl] ? '' : ` · ${t('not seen in your demos')}`}</div></div>
                <input value={val} placeholder={pl} onChange={(e) => setEdit({ ...edit, [pl]: e.target.value })}
                  onBlur={() => save(pl)} onKeyDown={(e) => e.key === 'Enter' && e.currentTarget.blur()} />
                <div className="muted" style={{ fontSize: '.75rem' }}>{saved === pl ? <span className="good">{t('Saved')}</span> : c?.hint || ''}</div>
              </div>)
          })}
        </div>)}
    </div>
  )
}

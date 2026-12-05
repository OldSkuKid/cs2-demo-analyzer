import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import Icon from '../components/Icon'
import SortTable from '../components/SortTable'
import { Badge, Empty, fmt, mapName, Spinner } from '../components/ui'
import { useT } from '../i18n'

export default function Matches({ state, tick }) {
  const t = useT(), nav = useNavigate()
  const me = state?.me
  const [rows, setRows] = useState(() => api.matches.peek(me || null))
  const [mine, setMine] = useState(true)
  const [map, setMap] = useState('')
  const [res, setRes] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [view, setView] = useState('table')
  useEffect(() => {
    const arg = mine && me ? me : null
    const cached = api.matches.peek(arg)
    if (cached) setRows(cached)
    api.matches(arg).then(setRows).catch(() => setRows([]))
  }, [mine, me, tick])
  const maps = useMemo(() => [...new Set((rows || []).map((r) => r.map))].sort(), [rows])
  const f = useMemo(() => (rows || []).filter((m) => (!map || m.map === map) && (!res || m.match_result === res)
    && (!from || m.played_at.slice(0, 10) >= from) && (!to || m.played_at.slice(0, 10) <= to))
    .map((m) => ({ ...m, kd: m.deaths ? m.kills / m.deaths : null })), [rows, map, res, from, to])
  if (!rows) return <Spinner />
  const resCol = (r) => (r === 'win' ? 'var(--good)' : r === 'loss' ? 'var(--bad)' : 'var(--mid)')
  const showMine = mine && me
  return (
    <div>
      <div className="row between wrap" style={{ marginBottom: 12 }}>
        <h2 style={{ margin: 0 }}>{t('Matches')} <span className="muted" style={{ fontSize: '.9rem' }}>{f.length}</span></h2>
        <div className="row">
          {me && <div className="seg"><button className={mine ? 'on' : ''} onClick={() => setMine(true)}>{state.me_name || state.settings.my_name || t('Me')}</button><button className={!mine ? 'on' : ''} onClick={() => setMine(false)}>{t('All')}</button></div>}
          <div className="seg"><button className={view === 'table' ? 'on' : ''} onClick={() => setView('table')}>{t('Table')}</button><button className={view === 'cards' ? 'on' : ''} onClick={() => setView('cards')}>{t('Cards')}</button></div>
        </div>
      </div>
      <div className="filters">
        <select value={map} onChange={(e) => setMap(e.target.value)}><option value="">{t('All maps')}</option>{maps.map((m) => <option key={m} value={m}>{mapName(m)}</option>)}</select>
        {showMine && <select value={res} onChange={(e) => setRes(e.target.value)}><option value="">{t('All results')}</option><option value="win">{t('Win')}</option><option value="loss">{t('Loss')}</option><option value="draw">{t('Draw')}</option></select>}
        <span className="muted" style={{ fontSize: '.82rem' }}>{t('Date')}</span>
        <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /> – <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
      </div>
      {!f.length && <Empty><Icon name="treasure-map" size={48} color="#3a4867" /><div>{t('No matches yet')}</div></Empty>}
      {view === 'table' && f.length > 0 && <div className="card">
        <SortTable rows={f} rowKey={(m) => m.match_id} defaultSort="played_at" onRowClick={(m) => nav(`/match/${m.match_id}`)}
          columns={[
            { key: 'played_at', label: t('Date'), num: false, render: (m) => m.played_at.slice(0, 16) },
            { key: 'map', label: t('Map'), num: false, render: (m) => <b>{mapName(m.map)}</b> },
            { key: 'score', label: t('Score'), value: (m) => m.wins_t - m.wins_ct, render: (m) => `${m.wins_t} : ${m.wins_ct}` },
            ...(showMine ? [
              { key: 'match_result', label: t('Result'), num: false, render: (m) => <span style={{ color: resCol(m.match_result), fontWeight: 700 }}>{t(m.match_result === 'win' ? 'Win' : m.match_result === 'loss' ? 'Loss' : 'Draw')}</span> },
              { key: 'rating', label: 'Rating', render: (m) => <Badge sm r={m.rating} /> },
              { key: 'kills', label: 'K' }, { key: 'deaths', label: 'D' }, { key: 'assists', label: 'A' },
              { key: 'kd', label: 'K/D', render: (m) => fmt(m.kd, 2), cls: (m) => (m.kd >= 1 ? 'good' : 'bad') },
              { key: 'adr', label: 'ADR', render: (m) => fmt(m.adr) }] : []),
            { key: 'rounds', label: t('Rounds') }, { key: 'source', label: t('Source'), num: false },
          ]} />
      </div>}
      {view === 'cards' && f.map((m) => {
        const r = m.match_result, col = resCol(r)
        return (
          <div key={m.match_id} className="mcard" onClick={() => nav(`/match/${m.match_id}`)} style={{ borderLeft: r ? `3px solid ${col}` : undefined }}>
            <div className="mapthumb">{mapName(m.map)}</div>
            <div>
              <div style={{ fontWeight: 800, fontSize: '1.05rem' }}>{m.wins_t} : {m.wins_ct} {r && <span style={{ color: col, marginLeft: 8, fontSize: '.85rem' }}>{t(r === 'win' ? 'Win' : r === 'loss' ? 'Loss' : 'Draw')}</span>}</div>
              <div className="muted" style={{ fontSize: '.82rem', marginTop: 3 }}>{m.played_at.slice(0, 16)} · {m.rounds} {t('Rounds')} · {m.source}</div>
            </div>
            <div className="muted" style={{ fontSize: '.9rem', textAlign: 'right' }}>{m.kills != null && <>{m.kills}/{m.deaths}/{m.assists}<br />ADR {m.adr?.toFixed(0)}</>}</div>
            <div>{m.rating != null && <Badge r={m.rating} />}</div>
          </div>)
      })}
    </div>
  )
}

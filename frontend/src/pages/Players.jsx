import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import Icon from '../components/Icon'
import SortTable from '../components/SortTable'
import { Spinner } from '../components/ui'
import { useT } from '../i18n'

export default function Players({ tick }) {
  const t = useT(), nav = useNavigate()
  const [rows, setRows] = useState(() => api.players.peek())
  const [q, setQ] = useState('')
  const load = () => api.players().then(setRows)
  useEffect(() => {
    const cached = api.players.peek()
    if (cached) setRows(cached)
    load()
  }, [tick])
  if (!rows) return <Spinner />
  const f = rows.filter((r) => !q || (r.name || '').toLowerCase().includes(q.toLowerCase()) || r.steamid.includes(q))
  const toggle = (r, e) => { e.stopPropagation(); api.track(r.steamid, !r.tracked, r.note).then(load) }
  const note = (r, e) => { e.stopPropagation(); const n = window.prompt(t('Note'), r.note || ''); if (n !== null) api.track(r.steamid, true, n).then(load) }
  return (
    <div>
      <div className="row between" style={{ marginBottom: 16 }}>
        <h2 style={{ margin: 0 }}>{t('Players')}</h2>
        <input placeholder={t('Search players')} value={q} onChange={(e) => setQ(e.target.value)} style={{ width: 260 }} />
      </div>
      <div className="card">
        <SortTable rows={f} rowKey={(r) => r.steamid} onRowClick={(r) => nav(`/player/${r.steamid}`)}
          columns={[
            { key: 'name', label: t('Player'), num: false, render: (r) => <>{r.tracked && <Icon name="trophy-cup" size={14} color="#ffd43b" style={{ marginRight: 6 }} />}{r.name}<div className="muted" style={{ fontSize: '.72rem', fontWeight: 500 }}>{r.steamid}</div></> },
            { key: 'matches', label: t('matches') },
            { key: 'last_seen', label: t('Last seen'), num: false, render: (r) => String(r.last_seen).slice(0, 10) },
            { key: 'note', label: t('Note'), num: false, render: (r) => <span className="muted" onClick={(e) => note(r, e)} style={{ cursor: 'text' }}>{r.note || '＋'}</span> },
            { key: 'tracked', label: t('Track'), value: (r) => (r.tracked ? 1 : 0), render: (r) => <button className={`btn ${r.tracked ? 'primary' : ''}`} onClick={(e) => toggle(r, e)}>{t(r.tracked ? 'Tracked' : 'Track')}</button> },
          ]} />
      </div>
    </div>
  )
}

import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useT } from '../i18n'
import Icon from './Icon'
import SortTable from './SortTable'
import { Badge, fmt, mapName } from './ui'

const tip = { contentStyle: { background: '#121925', border: '1px solid #222c3f', borderRadius: 10 } }

export default function TrendPanel({ ov }) {
  const t = useT()
  return (
    <>
      <div className="card">
        <h3><Icon name="sands-of-time" color="var(--accent)" />{t('Trend')}</h3>
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={ov.trend.map((r, i) => ({ ...r, i: i + 1 }))}>
            <CartesianGrid stroke="#1d2534" />
            <XAxis dataKey="i" stroke="#8b95a8" fontSize={12} />
            <YAxis yAxisId="r" stroke="#8b95a8" fontSize={12} domain={[0, 'auto']} />
            <YAxis yAxisId="a" orientation="right" stroke="#8b95a8" fontSize={12} />
            <Tooltip {...tip} labelFormatter={(i) => { const r = ov.trend[i - 1]; return r ? `${mapName(r.map)} · ${r.played_at.slice(0, 16)}` : '' }} />
            <ReferenceLine yAxisId="r" y={1} stroke="#3a4867" strokeDasharray="4 4" />
            <Line yAxisId="r" dataKey="rating" name="Rating" stroke="#ff8a3d" strokeWidth={2.5} dot={{ r: 3 }} />
            <Line yAxisId="a" dataKey="adr" name="ADR" stroke="#5c9ded" strokeWidth={1.5} dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <div className="card" style={{ marginTop: 14 }}>
        <h3><Icon name="treasure-map" color="var(--blue)" />{t('By map')}</h3>
        <SortTable rows={ov.by_map} rowKey={(m) => m.map} defaultSort="matches"
          columns={[{ key: 'map', label: t('Map'), num: false, render: (m) => mapName(m.map) }, { key: 'matches', label: t('matches') },
            { key: 'wins', label: t('W-L'), render: (m) => `${m.wins}-${m.matches - m.wins}` }, { key: 'rating', label: 'Rating', render: (m) => <Badge sm r={m.rating} /> },
            { key: 'adr', label: 'ADR', render: (m) => fmt(m.adr) }, { key: 'kast', label: 'KAST', render: (m) => `${fmt(m.kast)}%` }]} />
      </div>
    </>
  )
}

import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import { fmt } from './ui'

const BUY_ZH = { full: '長槍局', force: '強起局', eco: '經濟局', pistol: '手槍局' }

export default function MatchEconomyChart({ rounds = [], scoreboard = [], focus }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const badForces = rounds.filter((r) => r.bad_force_t || r.bad_force_ct)
  const sortedUtil = [...scoreboard]
    .filter((p) => p.unused_util_avg != null)
    .sort((a, b) => (b.unused_util_avg || 0) - (a.unused_util_avg || 0))

  return (
    <div style={{ display: 'grid', gap: 14, marginTop: 12 }}>
      {rounds.length > 0 && (
        <div>
          <div className="row between wrap" style={{ marginBottom: 8, gap: 8 }}>
            <div className="row wrap" style={{ gap: 8 }}>
              <span className="chip" style={{ borderColor: '#e8b04b', color: '#e8b04b' }}>T Equip ($)</span>
              <span className="chip" style={{ borderColor: '#5c9ded', color: '#5c9ded' }}>CT Equip ($)</span>
              {badForces.length > 0 && (
                <span className="chip bad">
                  {t('Risky Force Buys')}: R{badForces.map((r) => r.round).join(', R')}
                </span>
              )}
            </div>
          </div>

          <ResponsiveContainer width="100%" height={230}>
            <LineChart data={rounds}>
              <CartesianGrid stroke="#1d2534" />
              <XAxis dataKey="round" stroke="#8b95a8" fontSize={12} tickFormatter={(v) => `R${v}`} />
              <YAxis stroke="#8b95a8" fontSize={11} tickFormatter={(v) => `$${Math.round(v / 1000)}k`} width={48} />
              <Tooltip
                contentStyle={{ background: '#121925', border: '1px solid #222c3f', borderRadius: 10 }}
                content={({ active, payload }) => {
                  if (!active || !payload?.length) return null
                  const r = payload[0].payload
                  const buyStr = (b) => (zh ? BUY_ZH[b] || b : b) || '–'
                  return (
                    <div style={{ background: '#121925', border: '1px solid #222c3f', borderRadius: 10, padding: '8px 11px', fontSize: '.8rem' }}>
                      <div style={{ fontWeight: 700, marginBottom: 4 }}>
                        R{r.round} · {t('Winner')}: <span style={{ color: r.winner === 'T' ? '#e8b04b' : '#5c9ded' }}>{r.winner}</span>
                      </div>
                      <div style={{ color: '#e8b04b' }}>T: ${r.t_equip?.toLocaleString()} ({buyStr(r.t_buy)}) {r.bad_force_t ? '⚠' : ''}</div>
                      <div style={{ color: '#5c9ded' }}>CT: ${r.ct_equip?.toLocaleString()} ({buyStr(r.ct_buy)}) {r.bad_force_ct ? '⚠' : ''}</div>
                    </div>
                  )
                }}
              />
              <Line type="monotone" dataKey="t_equip" name="T" stroke="#e8b04b" strokeWidth={2}
                dot={(props) => {
                  const { cx, cy, payload } = props
                  if (cx == null || cy == null) return null
                  if (payload?.bad_force_t) return <circle key={`t-${payload.round}`} cx={cx} cy={cy} r={5} fill="#ff6b6b" stroke="#fff" strokeWidth={1.2} />
                  return <circle key={`t-${payload.round}`} cx={cx} cy={cy} r={2} fill="#e8b04b" />
                }} />
              <Line type="monotone" dataKey="ct_equip" name="CT" stroke="#5c9ded" strokeWidth={2}
                dot={(props) => {
                  const { cx, cy, payload } = props
                  if (cx == null || cy == null) return null
                  if (payload?.bad_force_ct) return <circle key={`ct-${payload.round}`} cx={cx} cy={cy} r={5} fill="#ff6b6b" stroke="#fff" strokeWidth={1.2} />
                  return <circle key={`ct-${payload.round}`} cx={cx} cy={cy} r={2} fill="#5c9ded" />
                }} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {sortedUtil.length > 0 && (
        <div>
          <div className="muted" style={{ fontSize: '.78rem', fontWeight: 700, marginBottom: 6 }}>
            <Icon name="grenade" size={14} color="#ffd43b" style={{ marginRight: 6 }} />
            {t('Avg Unused Utility Left on Death')}
          </div>
          <div className="row wrap" style={{ gap: 8 }}>
            {sortedUtil.map((p) => (
              <div key={p.steamid} className="chip"
                style={{ borderColor: p.steamid === focus ? 'var(--accent)' : undefined, color: (p.unused_util_avg || 0) >= 350 ? 'var(--bad)' : undefined }}>
                {p.name}: <b>${fmt(p.unused_util_avg, 0)}</b>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

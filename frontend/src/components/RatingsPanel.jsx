import { useEffect, useState } from 'react'
import { Legend, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from 'recharts'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import { Bar, fmt, ratingColor, Spinner } from './ui'

const SUB_LABELS = [
  ['eco_kills', 'Eco-adj Kills', '經濟加權擊殺'],
  ['damage', 'Damage (ADR)', '場均傷害'],
  ['survival', 'Survival', '存活率'],
  ['kast', 'KAST', '回合參與率'],
  ['multi_kill', 'Multi-kills', '多殺爆發'],
  ['round_swing', 'Round Swing', '回合勝率貢獻'],
]

export default function RatingsPanel({ sid, maps, last, tick, prefetched, ov }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const [r, setR] = useState(() => prefetched || (sid ? api.ratings.peek(sid, maps, last) : null))
  const [cmp, setCmp] = useState('lobby')
  const [players, setPlayers] = useState(() => api.players.peek()?.filter((p) => p.steamid !== sid).slice(0, 20) || [])
  const [friendRat, setFriendRat] = useState(null)

  const loadPlayers = () => {
    if (players.length) return
    api.players().then((ps) => setPlayers((ps || []).filter((p) => p.steamid !== sid).slice(0, 20))).catch(() => {})
  }

  useEffect(() => {
    setPlayers(api.players.peek()?.filter((p) => p.steamid !== sid).slice(0, 20) || [])
  }, [sid])

  useEffect(() => {
    if (prefetched) { setR(prefetched); return }
    if (!sid) return
    const cached = api.ratings.peek(sid, maps, last)
    if (cached) setR(cached)
    else setR(null)
    api.ratings(sid, maps, last).then(setR).catch(() => setR({ matches: 0 }))
  }, [sid, maps, last, tick, prefetched])

  useEffect(() => {
    if (!cmp.startsWith('player:')) { setFriendRat(null); return }
    const fsid = cmp.slice(7)
    const cached = api.ratings.peek(fsid, maps, last)
    if (cached) setFriendRat(cached)
    api.ratings(fsid, maps, last).then(setFriendRat).catch(() => setFriendRat(null))
  }, [cmp, maps, last, tick])

  if (!r) return <Spinner />
  if (!r.matches) return <div className="card muted">{t('No matches yet')}</div>

  const bm = r.benchmarks || {}
  const fMap = Object.fromEntries((friendRat?.pillars || []).map((p) => [p.key, p.you]))
  let cmpLabel = t('Lobby')
  if (bm[cmp]) cmpLabel = zh ? bm[cmp].label_zh : bm[cmp].label
  else if (cmp.startsWith('player:')) {
    const fObj = players.find((p) => `player:${p.steamid}` === cmp)
    cmpLabel = fObj ? fObj.name : t('Friend')
  }

  const radarData = (r.pillars || []).map((p) => {
    let targetVal = p.lobby
    if (bm[cmp]?.scores?.[p.key] != null) targetVal = bm[cmp].scores[p.key]
    else if (cmp.startsWith('player:') && fMap[p.key] != null) targetVal = fMap[p.key]
    return {
      subject: zh ? p.label_zh : p.label,
      you: p.you,
      lobby: targetVal,
    }
  })
  const sub = r.subratings_3 || {}
  const arch = r.archetype || {}
  const lcol = (r.leetify ?? 0) >= 0 ? 'var(--good)' : 'var(--bad)'

  return (
    <div>
      <div className="stats">
        <div className="stat">
          <div className="l tipme">HLTV 3.0</div>
          <div className="v" style={{ color: ratingColor(r.rating_3) }}>{fmt(r.rating_3, 2)}</div>
          {r.lobby_rating_3 != null && <div className="d muted">{t('Lobby')}: {fmt(r.lobby_rating_3, 2)}</div>}
        </div>
        <div className="stat">
          <div className="l tipme">HLTV 2.0</div>
          <div className="v">{fmt(r.rating_2, 2)}</div>
          {r.lobby_rating_2 != null && <div className="d muted">{t('Lobby')}: {fmt(r.lobby_rating_2, 2)}</div>}
        </div>
        <div className="stat">
          <div className="l tipme">Leetify Rating</div>
          <div className="v" style={{ color: lcol }}>{r.leetify >= 0 ? '+' : ''}{fmt(r.leetify, 2)}</div>
          <div className="d muted">{t('vs lobby')} 0.00</div>
        </div>
        <div className="stat">
          <div className="l tipme">RWS</div>
          <div className="v">{fmt(r.rws, 1)}</div>
          <div className="d muted">{t('Win-round impact')}</div>
        </div>
        <div className="stat">
          <div className="l tipme">{t('Eco-adj K/D')}</div>
          <div className="v" style={{ color: (r.eco_adj_kd ?? 0) >= (r.lobby_eco_kd ?? 1) ? 'var(--good)' : 'var(--bad)' }}>{fmt(r.eco_adj_kd, 2)}</div>
          <div className="d muted">{t('Lobby')}: {fmt(r.lobby_eco_kd, 2)}</div>
        </div>
        <div className="stat">
          <div className="l tipme">{t('Trade denials')}</div>
          <div className="v">{r.trade_denials ?? 0}</div>
          <div className="d muted">{t('2K+ ≤5s')}</div>
        </div>
      </div>

      {arch.title && (
        <div className="card" style={{ marginBottom: 14 }}>
          <div className="row between wrap" style={{ gap: 10 }}>
            <div>
              <div className="muted" style={{ fontSize: '.74rem', fontWeight: 700 }}>{t('Playstyle DNA')}</div>
              <div style={{ fontSize: '1.15rem', fontWeight: 800, marginTop: 2 }}>{zh ? arch.title_zh : arch.title}</div>
              <div className="muted" style={{ fontSize: '.86rem', marginTop: 4 }}>{zh ? arch.desc_zh : arch.desc}</div>
            </div>
            <div className="row wrap" style={{ gap: 6 }}>
              {(arch.tags || []).map((tg) => <span key={tg} className="chip">{t(tg)}</span>)}
              {ov && (
                <button className="btn small" onClick={() => import('./PlayerCardExport').then((m) => m.downloadPlayerCard(ov, r, lang))}>
                  <Icon name="trophy-cup" size={14} color="var(--accent)" />{t('Save Card PNG')}
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      <div className="grid g2">
        <div className="card">
          <h3><Icon name="radar-sweep" color="var(--accent)" />{t('5-Pillar Skill Radar')}
            <span className="hint">
              <select value={cmp} onFocus={loadPlayers} onMouseEnter={loadPlayers} onChange={(e) => setCmp(e.target.value)} style={{ fontSize: '.78rem', padding: '3px 8px' }}>
                <option value="lobby">{t('vs Lobby average')}</option>
                {Object.entries(bm).map(([k, v]) => (
                  <option key={k} value={k}>vs {zh ? v.label_zh : v.label}</option>
                ))}
                {players.map((p) => (
                  <option key={p.steamid} value={`player:${p.steamid}`}>vs {p.name} ({t('in_n_demos', { n: p.matches })})</option>
                ))}
              </select>
            </span>
          </h3>
          <div style={{ width: '100%', height: 290 }}>
            <ResponsiveContainer>
              <RadarChart data={radarData} outerRadius="72%" margin={{ top: 16, right: 24, bottom: 8, left: 24 }}>
                <PolarGrid stroke="#263043" />
                <PolarAngleAxis dataKey="subject" tick={{ fill: '#cfd5e1', fontSize: 12 }} />
                <PolarRadiusAxis angle={54} domain={[0, 100]} tickCount={5} tick={{ fill: '#6c7a96', fontSize: 10 }} />
                <Radar name={t('You')} dataKey="you" stroke="#ff8a3d" fill="#ff8a3d" fillOpacity={0.32} />
                <Radar name={cmpLabel} dataKey="lobby" stroke="#5c9ded" fill="#5c9ded" fillOpacity={0.14} />
                <Tooltip contentStyle={{ background: '#0d1320', border: '1px solid #33405a', borderRadius: 10 }} />
                <Legend />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <h3><Icon name="trophy-cup" color="#ffd43b" />{t('HLTV 3.0 Breakdown')}<span className="hint">{t('1.00 = average')}</span></h3>
          {SUB_LABELS.map(([k, en, zhl]) => {
            const val = sub[k]
            return (
              <div key={k} style={{ marginBottom: 11 }}>
                <div className="row between" style={{ fontSize: '.85rem', marginBottom: 4 }}>
                  <span className="tipme">{zh ? zhl : en}</span>
                  <b style={{ color: val >= 1.05 ? 'var(--good)' : val < 0.9 ? 'var(--bad)' : undefined }}>{fmt(val, 2)}</b>
                </div>
                <Bar value={val || 0} max={1.6} color={val >= 1.05 ? '#51cf66' : val < 0.9 ? '#ff6b6b' : '#5c9ded'} />
              </div>
            )
          })}
        </div>
      </div>

      <details className="card" style={{ marginTop: 14 }}>
        <summary style={{ cursor: 'pointer', fontWeight: 700, fontSize: '.9rem' }}>{t('How these ratings are calculated')}</summary>
        <div className="muted" style={{ fontSize: '.83rem', lineHeight: 1.6, marginTop: 10 }}>
          {t('ratings_formula_note')}
        </div>
      </details>
    </div>
  )
}

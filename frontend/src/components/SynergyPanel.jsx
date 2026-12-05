import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import Place from './Place'
import SortTable from './SortTable'
import { fmt, mapName, Spinner, fmt0 } from './ui'

export default function SynergyPanel({ sid, maps, last, tick }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh', nav = useNavigate()
  const [s, setS] = useState(() => (sid ? api.synergy.peek(sid, maps, last) : null))
  useEffect(() => {
    if (!sid) return
    const cached = api.synergy.peek(sid, maps, last)
    if (cached) setS(cached)
    else setS(null)
    api.synergy(sid, maps, last).then(setS).catch(() => setS({ matches: 0 }))
  }, [sid, maps, last, tick])
  if (!s) return <Spinner />
  if (!s.matches) return <div className="card muted">{t('No matches yet')}</div>

  return (
    <div>
      {s.takeaways?.length > 0 && (
        <div className="card" style={{ marginBottom: 14 }}>
          <h3><Icon name="target-arrows" color="var(--accent)" />{t('What stands out')}</h3>
          {s.takeaways.map((k, i) => (
            <div key={i} className="ins" style={{ borderLeft: `3px solid ${k.good ? 'var(--good)' : 'var(--bad)'}` }}>
              <div>{zh ? k.zh : k.en}</div>
            </div>
          ))}
        </div>
      )}

      <div className="card" style={{ marginBottom: 14 }}>
        <h3><Icon name="backup" color="var(--blue)" />{t('Teammates & trade synergy')}<span className="hint">{t('Click row to view player')}</span></h3>
        <SortTable rows={s.teammates || []} rowKey={(r) => r.steamid} defaultSort="rounds" onRowClick={(r) => nav(`/player/${r.steamid}`)}
          empty={t('Play 2+ matches with teammates to see duo stats')}
          columns={[
            { key: 'name', label: t('Player'), num: false },
            { key: 'matches', label: t('matches') },
            { key: 'match_win_pct', label: t('Win %'), render: (r) => `${fmt0(r.match_win_pct)}%`, cls: (r) => (r.match_win_pct >= 52 ? 'good' : r.match_win_pct <= 45 ? 'bad' : '') },
            { key: 'rounds', label: t('Rounds') },
            { key: 'round_win_pct', label: t('Round win %'), render: (r) => `${fmt0(r.round_win_pct)}%` },
            { key: 'my_rating_with', label: t('My rating with'), render: (r) => fmt(r.my_rating_with, 2) },
            { key: 'trade_rate_received_pct', label: t('Traded you'), render: (r) => r.trade_rate_received_pct == null ? '–' : `${r.traded_by_them} (${fmt0(r.trade_rate_received_pct)}%)` },
            { key: 'trade_rate_given_pct', label: t('You traded'), render: (r) => r.trade_rate_given_pct == null ? '–' : `${r.traded_for_them} (${fmt0(r.trade_rate_given_pct)}%)` },
          ]} />
      </div>

      {s.duo_holds?.length > 0 && (
        <div className="card" style={{ marginBottom: 14 }}>
          <h3><Icon name="treasure-map" color="var(--accent)" />{t('Duo CT site holds')}</h3>
          <SortTable rows={s.duo_holds} rowKey={(r) => `${r.steamid}-${r.map}-${r.place}`} defaultSort="rounds"
            columns={[
              { key: 'name', label: t('Partner'), num: false },
              { key: 'map', label: t('Map'), num: false, render: (r) => mapName(r.map) },
              { key: 'place', label: t('Place'), num: false, render: (r) => <Place map={r.map} place={r.place} /> },
              { key: 'rounds', label: t('Rounds') },
              { key: 'win_pct', label: t('Round win %'), render: (r) => `${fmt0(r.win_pct)}%`, cls: (r) => (r.win_pct >= 55 ? 'good' : r.win_pct <= 42 ? 'bad' : '') },
              { key: 'my_survival_pct', label: t('Survival %'), render: (r) => `${fmt0(r.my_survival_pct)}%` },
              { key: 'duo_kd', label: t('Duo K/D'), render: (r) => fmt(r.duo_kd, 2) },
            ]} />
        </div>
      )}

      <div className="grid g2">
        <div className="card">
          <h3><Icon name="skull-crossed-bones" color="var(--bad)" />{t('Toughest opponents')}<span className="hint">{t('rivals_note')}</span></h3>
          <SortTable rows={s.nemesis || []} rowKey={(r) => r.steamid} defaultSort="net" defaultDir="asc" onRowClick={(r) => nav(`/player/${r.steamid}`)}
            columns={[
              { key: 'name', label: t('Player'), num: false },
              { key: 'kills', label: 'K' },
              { key: 'deaths', label: 'D' },
              { key: 'net', label: t('Net'), cls: () => 'bad' },
              { key: 'kd', label: 'K/D', render: (r) => fmt(r.kd, 2) },
              { key: 'matches', label: t('matches') },
            ]} />
        </div>
        <div className="card">
          <h3><Icon name="trophy-cup" color="var(--good)" />{t('Best matchups')}<span className="hint">{t('rivals_note')}</span></h3>
          <SortTable rows={s.best_matchups || []} rowKey={(r) => r.steamid} defaultSort="net" onRowClick={(r) => nav(`/player/${r.steamid}`)}
            columns={[
              { key: 'name', label: t('Player'), num: false },
              { key: 'kills', label: 'K' },
              { key: 'deaths', label: 'D' },
              { key: 'net', label: t('Net'), render: (r) => `+${r.net}`, cls: () => 'good' },
              { key: 'kd', label: 'K/D', render: (r) => fmt(r.kd, 2) },
              { key: 'matches', label: t('matches') },
            ]} />
        </div>
      </div>
    </div>
  )
}

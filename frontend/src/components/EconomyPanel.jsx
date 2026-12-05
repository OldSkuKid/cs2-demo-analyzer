import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import SortTable from './SortTable'
import { fmt, LazyDetails, mapName, Spinner, fmt0 } from './ui'

export default function EconomyPanel({ sid, maps, last, tick, openSection }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const [e, setE] = useState(() => (sid ? api.economy.peek(sid, maps, last) : null))
  useEffect(() => {
    if (!sid) return
    const cached = api.economy.peek(sid, maps, last)
    if (cached) setE(cached)
    else setE(null)
    api.economy(sid, maps, last).then(setE).catch(() => setE({ matches: 0 }))
  }, [sid, maps, last, tick])
  if (!e) return <Spinner />
  if (!e.matches || !e.rounds) return <div className="card muted">{t('No matches yet')}</div>

  const S = e.summary || {}, L = e.lobby || {}
  const signed = (v) => (v == null ? '–' : `${v >= 0 ? '+' : ''}${fmt(v)}%`)
  return (
    <div>
      {e.takeaways?.length > 0 && (
        <div className="card" style={{ marginBottom: 14 }}>
          <h3><Icon name="target-arrows" color="var(--accent)" />{t('What stands out')}</h3>
          {e.takeaways.map((k, i) => (
            <div key={i} className="ins" style={{ borderLeft: `3px solid ${k.good ? 'var(--good)' : 'var(--bad)'}` }}>
              <div>{zh ? k.zh : k.en}</div>
            </div>
          ))}
        </div>
      )}

      <div className="stats">
        <div className="stat">
          <div className="l">{t('Net round swing')}</div>
          <div className="v" style={{ color: S.net_wpa >= (L.net_wpa ?? 0) ? 'var(--good)' : 'var(--bad)' }}>{signed(S.net_wpa)}</div>
          <div className="d muted">{t('Lobby')}: {signed(L.net_wpa)} / {t('Round')}</div>
        </div>
        <div className="stat">
          <div className="l">{t('Kill impact / round')}</div>
          <div className="v good">+{fmt(S.pos_wpa)}%</div>
          {L.pos_wpa != null && <div className="d muted">{t('Lobby')}: +{fmt(L.pos_wpa)}%</div>}
        </div>
        <div className="stat">
          <div className="l">{t('Death cost / round')}</div>
          <div className="v bad">-{fmt(S.neg_wpa)}%</div>
          {L.neg_wpa != null && <div className="d muted">{t('Lobby')}: -{fmt(L.neg_wpa)}%</div>}
        </div>
        <div className="stat">
          <div className="l">{t('High-impact kills')}</div>
          <div className="v">{fmt(S.high_impact_kill_pct)}%</div>
          {L.high_impact_kill_pct != null && <div className="d muted">{t('Lobby')}: {fmt(L.high_impact_kill_pct)}% (≥15%)</div>}
        </div>
        <div className="stat">
          <div className="l">{t('Low-leverage kills')}</div>
          <div className="v" style={{ color: S.exit_frag_pct != null && L.exit_frag_pct != null && S.exit_frag_pct > L.exit_frag_pct + 5 ? 'var(--bad)' : undefined }}>{fmt(S.exit_frag_pct)}%</div>
          {L.exit_frag_pct != null && <div className="d muted">{t('Lobby')}: {fmt(L.exit_frag_pct)}% (≤5%)</div>}
        </div>
      </div>

      <div className="card" style={{ marginBottom: 14 }}>
        <h3><Icon name="two-coins" color="#ffd43b" />{t('Buy matchup matrix')}<span className="hint">{t('Your buy vs enemy buy')}</span></h3>
        <SortTable rows={e.matchups || []} rowKey={(r) => r.key} defaultSort="rounds"
          columns={[
            { key: 'label', label: t('Matchup'), num: false, render: (r) => (zh ? r.label_zh : r.label) },
            { key: 'rounds', label: t('Rounds') },
            { key: 'win_pct', label: t('Round win %'), render: (r) => `${fmt0(r.win_pct)}%`, cls: (r) => (r.lobby_win_pct == null ? '' : r.win_pct >= r.lobby_win_pct ? 'good' : 'bad') },
            { key: 'lobby_win_pct', label: t('Lobby'), render: (r) => (r.lobby_win_pct == null ? '–' : `${fmt0(r.lobby_win_pct)}%`) },
            { key: 'kills', label: 'K' },
            { key: 'deaths', label: 'D' },
            { key: 'kd', label: 'K/D', render: (r) => fmt(r.kd, 2) },
            { key: 'avg_wpa', label: t('Avg swing'), render: (r) => signed(r.avg_wpa), cls: (r) => (r.avg_wpa >= 0 ? 'good' : 'bad') },
          ]} />
      </div>

      <div className="grid g2">
        <div className="card">
          <h3><Icon name="trophy-cup" color="var(--good)" />{t('Biggest round-winning plays')}</h3>
          <SortTable rows={e.top_plays || []} rowKey={(r, i) => `${r.match_id}-${r.round}-${r.t}-${i}`}
            columns={[
              { key: 'state', label: t('Situation'), num: false, render: (r) => `${r.state}${r.post_plant ? ' ' + t('post-plant') : ''}` },
              { key: 'other_name', label: t('Victim'), num: false },
              { key: 'delta_pct', label: t('Swing'), render: (r) => `+${fmt0(r.delta_pct)}%`, cls: () => 'good' },
              { key: 'round', label: t('Replay'), num: false, sortable: false, render: (r) => (
                <Link to={`/match/${r.match_id}?round=${r.round}&t=${r.t}`} style={{ color: 'var(--accent2)' }}>
                  {mapName(r.map)} R{r.round} {fmt(r.t, 0)}s
                </Link>
              ) },
            ]} />
        </div>
        <div className="card">
          <h3><Icon name="dead-head" color="var(--bad)" />{t('Costliest deaths')}</h3>
          <SortTable rows={e.worst_deaths || []} rowKey={(r, i) => `${r.match_id}-${r.round}-${r.t}-${i}`}
            columns={[
              { key: 'state', label: t('Situation'), num: false, render: (r) => `${r.state}${r.post_plant ? ' ' + t('post-plant') : ''}` },
              { key: 'other_name', label: t('Killer'), num: false },
              { key: 'delta_pct', label: t('Swing'), render: (r) => `-${fmt0(r.delta_pct)}%`, cls: () => 'bad' },
              { key: 'round', label: t('Replay'), num: false, sortable: false, render: (r) => (
                <Link to={`/match/${r.match_id}?round=${r.round}&t=${r.t}`} style={{ color: 'var(--accent2)' }}>
                  {mapName(r.map)} R{r.round} {fmt(r.t, 0)}s
                </Link>
              ) },
            ]} />
        </div>
      </div>

      <LazyDetails open={openSection === 'clutch'} style={{ marginTop: 14 }}
        summary={<><Icon name="trophy-cup" color="#ffd43b" style={{ marginRight: 8 }} />{t('1vX Clutch & Retake Anatomy')}{e.clutch_anatomy?.attempts > 0 && <span className="muted" style={{ fontSize: '.78rem', marginLeft: 8 }}>{e.clutch_anatomy.won}/{e.clutch_anatomy.attempts} ({fmt(e.clutch_anatomy.win_pct)}%)</span>}</>}>
        {!(e.clutch_anatomy?.attempts) ? (
          <div className="muted" style={{ marginTop: 10, fontSize: '.84rem' }}>{t('No 1vX clutch attempts in these matches yet.')}</div>
        ) : (
          <div style={{ marginTop: 12, display: 'grid', gap: 14 }}>
            <div className="grid g2">
              <div>
                <div className="muted" style={{ fontSize: '.76rem', fontWeight: 700, marginBottom: 6 }}>{t('By Opponents Remaining')}</div>
                <table className="tb">
                  <thead><tr><th>{t('Situation')}</th><th>W / Att</th><th>{t('Win %')}</th><th>{t('Lobby')}</th></tr></thead>
                  <tbody>
                    {(e.clutch_anatomy.by_vs || []).map((r) => (
                      <tr key={r.key}>
                        <td><b>{r.key}</b></td>
                        <td>{r.won} / {r.attempts}</td>
                        <td className={r.lobby_win_pct == null ? '' : r.win_pct >= r.lobby_win_pct ? 'good' : 'bad'}>{fmt(r.win_pct)}%</td>
                        <td className="muted">{r.lobby_win_pct == null ? '–' : `${fmt0(r.lobby_win_pct)}%`}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div>
                <div className="muted" style={{ fontSize: '.76rem', fontWeight: 700, marginBottom: 6 }}>{t('By Bomb Context (T Post-Plant vs CT Retake)')}</div>
                <table className="tb">
                  <thead><tr><th>{t('Context')}</th><th>W / Att</th><th>{t('Win %')}</th></tr></thead>
                  <tbody>
                    {(e.clutch_anatomy.by_context || []).map((r) => (
                      <tr key={r.key}>
                        <td>{zh ? r.label_zh : r.label}</td>
                        <td>{r.won} / {r.attempts}</td>
                        <td className={r.win_pct >= 25 ? 'good' : ''}>{fmt(r.win_pct)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            {(e.clutch_anatomy.clips || []).length > 0 && (
              <div>
                <div className="muted" style={{ fontSize: '.76rem', fontWeight: 700, marginBottom: 6 }}>{t('Clutch Replay Clips')}</div>
                <div className="row wrap" style={{ gap: 8 }}>
                  {e.clutch_anatomy.clips.map((c, i) => (
                    <Link key={i} to={`/match/${c.match_id}?round=${c.round}&t=${c.t}`} className="chip"
                      style={{ borderColor: c.won ? 'var(--good)' : 'var(--bad)', color: c.won ? 'var(--good)' : 'var(--bad)' }}>
                      {c.won ? '✓' : '✗'} 1v{c.vs} ({c.side}{c.post_plant ? ' PP' : ''}) · {mapName(c.map)} R{c.round}
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </LazyDetails>
    </div>
  )
}

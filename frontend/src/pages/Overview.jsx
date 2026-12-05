import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api'
import AimPanel from '../components/AimPanel'
import Place from '../components/Place'
import Icon from '../components/Icon'
import MapCanvas from '../components/MapCanvas'
import SortTable from '../components/SortTable'
import { EngagePanel, MapsPanel, PlaybookPanel, ProgressPanel, useHabits } from '../components/Habits'
import { Badge, Bar, Empty, fmt, mapName, sevColor, sideChip, Spinner, Stat } from '../components/ui'
import { pick, useLang, useT } from '../i18n'

const PHASES = ['0-15s', '15-30s', '30-45s', '45-60s', '60-90s', '90s+']
const typeIcon = { timing: 'stopwatch', position: 'treasure-map', mistake: 'dead-head', aim: 'crosshair', decision: 'sword-clash', movement: 'person', utility: 'flash-grenade' }
const tip = { contentStyle: { background: '#121925', border: '1px solid #222c3f', borderRadius: 10 } }

export function Insight({ ins, lang }) {
  const t = useT()
  const sev = ins.severity
  return (
    <div className="ins" style={{ borderLeft: `3px solid ${sevColor[sev] || '#5c9ded'}` }}>
      <Icon name={typeIcon[ins.type] || 'target-arrows'} size={26} color={sevColor[sev] || '#5c9ded'} />
      <div style={{ flex: 1 }}>
        <div className="t"><span className="sev" style={{ background: sevColor[sev] || '#5c9ded' }}>{t(sev === 'high' ? 'High' : sev === 'medium' ? 'Medium' : sev === 'positive' ? 'Strength' : 'Low')}</span>
          <span className="muted" style={{ fontSize: '.78rem', fontWeight: 600 }}>{t(ins.type)}</span></div>
        <div>{pick(lang, ins)}</div>
        {ins.rounds?.length > 0 && <div className="x">{t('Round')}: {ins.rounds.join(', ')}</div>}
      </div>
    </div>
  )
}

function Heat({ timing, rounds }) {
  const t = useT()
  const max = Math.max(1, ...timing.map((c) => c.per100))
  const col = (v) => `rgba(255,${Math.round(150 - 110 * (v / max))},${Math.round(80 - 50 * (v / max))},${0.12 + 0.75 * (v / max)})`
  return (
    <div className="heat">
      <div />{PHASES.map((p) => <div className="hdr" key={p}>{p}</div>)}
      {['T', 'CT'].map((s) => [
        <div key={s}>{sideChip(s)}</div>,
        ...PHASES.map((p) => {
          const c = timing.find((x) => x.side === s && x.phase === p) || { deaths: 0, per100: 0 }
          return <div key={s + p} className="cell" style={{ background: col(c.per100) }} title={`${c.deaths} ${t('Deaths')}`}>{c.per100}<small>{c.deaths} {t('Deaths')}</small></div>
        }),
      ])}
    </div>
  )
}

export default function Overview({ state, tick }) {
  const t = useT(), lang = useLang()
  const { sid: sidParam } = useParams()
  const sid = sidParam || state?.me
  const [maps, setMaps] = useState([])
  const [last, setLast] = useState(0)
  const [ov, setOv] = useState(null)
  const [tab, setTab] = useState('die')
  const [deathMap, setDeathMap] = useState(null)
  const [side, setSide] = useState('Both')
  const [err, setErr] = useState(null)
  useEffect(() => {
    if (!sid) return
    setErr(null)
    api.overview(sid, maps.join(','), last || null).then((o) => { setOv(o); if (deathMap && !o.maps?.includes(deathMap)) setDeathMap(null) }).catch((e) => setErr(String(e)))
  }, [sid, maps.join(','), last, tick])
  const habits = useHabits(['maps', 'habits', 'progress'].includes(tab) ? sid : null, maps.join(','), last || null, tick)
  const pts = useMemo(() => (ov?.death_points || []).filter((d) => d.map === deathMap && (side === 'Both' || d.side === side))
    .map((d) => ({ x: d.x, y: d.y, kx: d.killer_x, ky: d.killer_y, line: true, color: d.side === 'T' ? '#e8b04b' : '#5c9ded' })), [ov, deathMap, side])

  if (!state) return <Spinner />
  if (!sid && !state.settings.my_name) return <Empty><Icon name="radar-sweep" size={48} color="#3a4867" /><h2>{t('Set your in-game name')}</h2>{t('Open Settings and enter your in-game name or SteamID64 to see your overview.')}<br /><Link to="/settings">{t('Settings')}</Link></Empty>
  if (!sid) return <Empty><Icon name="radar-sweep" size={48} color="#3a4867" /><h2>{t('No matches yet')}</h2>{t('Waiting for the first demos to import…')}<br /><span className="muted">{t('Your in-game name')}: {state.settings.my_name}</span></Empty>
  if (err) return <Empty>{err}</Empty>
  if (!ov) return <Spinner />
  if (!ov.matches && !ov.totals) return <Empty>{t('No matches yet')}</Empty>
  const T = ov.totals
  const toggleMap = (m) => setMaps((x) => (x.includes(m) ? x.filter((y) => y !== m) : [...x, m]))
  return (
    <div>
      <div className="hero">
        <div className="muted" style={{ fontWeight: 700, letterSpacing: '.08em', fontSize: '.78rem' }}>{t(sidParam ? 'Player' : 'My overview').toUpperCase()}</div>
        <h1>{ov.name}</h1>
        <div className="sub">
          <span className="chip">{T.matches} {t('matches')}</span>
          <span className="chip"><span className="good">{T.wins}W</span> / <span className="bad">{T.losses}L</span></span>
          <span className="chip">{T.rounds} {t('Rounds')}</span>
          {ov.maps.map((m) => <span key={m} className="chip">{mapName(m)}</span>)}
          {ov.aim?.weapon_role && <span className="chip" data-tip={t('role_tip', { p: Math.round((ov.aim.sniper_share || 0) * 100) })} style={{ color: 'var(--accent2)' }}>{t({ awper: 'AWPer', hybrid: 'Rifle + some AWP', rifler: 'Rifler' }[ov.aim.weapon_role])}</span>}
        </div>
        <div className="right"><div className="muted tipme" style={{ fontSize: '.78rem', fontWeight: 700 }}>Rating</div><Badge r={T.rating} /></div>
      </div>

      <div className="filters">
        <span className="muted" style={{ fontSize: '.82rem', fontWeight: 700 }}>{t('Map')}</span>
        {ov.maps.map((m) => <button key={m} className={`pill ${maps.includes(m) ? 'on' : ''}`} onClick={() => toggleMap(m)}>{mapName(m)}</button>)}
        <span className="muted" style={{ fontSize: '.82rem', fontWeight: 700, marginLeft: 12 }}>{t('Matches shown')}</span>
        {[[0, 'All'], [10, 'Last 10'], [20, 'Last 20'], [50, 'Last 50']].map(([n, l]) => <button key={n} className={`pill ${last === n ? 'on' : ''}`} onClick={() => setLast(n)}>{t(l)}</button>)}
      </div>

      <div className="stats">
        <Stat label="K / D" value={`${T.kills} / ${T.deaths}`} icon="skull-crossed-bones" />
        <Stat label="ADR" value={T.adr} icon="health-normal" />
        <Stat label="KAST" value={T.kast} suffix="%" icon="backup" />
        <Stat label={t('HS %')} value={T.hs_pct} suffix="%" icon="headshot" />
        <Stat label={t('Opening duels')} value={`${T.opening_kills}-${T.opening_deaths}`} icon="sword-clash" />
        <Stat label={t('Clutches')} value={`${T.clutches_won}/${T.clutches_attempted}`} icon="trophy-cup" />
      </div>

      <div className="section"><Icon name="target-arrows" color="var(--accent)" />{t('Key takeaways')}</div>
      {ov.takeaways?.length ? ov.takeaways.map((k, i) => <Insight key={i} ins={k} lang={lang} />) : <div className="card muted">{t('Nothing flagged')}</div>}

      <div className="tabs" style={{ marginTop: 24 }}>
        {[['die', 'death-skull', 'When & where you die'], ['aim', 'crosshair', 'Aim & movement'], ['mist', 'dead-head', 'Mistakes'],
          ['maps', 'treasure-map', 'Maps'], ['habits', 'sword-clash', 'Habits'], ['playbook', 'radar-sweep', 'Playbook'], ['progress', 'sands-of-time', 'Progress'], ['trend', 'trophy-cup', 'Trend & maps']].map(([k, ic, l]) => (
          <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}><Icon name={ic} size={16} />{t(l)}</button>))}
      </div>

      {tab === 'die' && <>
        <div className="card">
          <h3><Icon name="stopwatch" color="var(--accent)" />{t('When you die')}<span className="hint">{t('deaths per 100 rounds')} · {t('Seconds after freeze time')}</span></h3>
          <Heat timing={ov.timing} />
        </div>
        <div className="grid g2" style={{ marginTop: 14 }}>
          <div className="card">
            <h3><Icon name="treasure-map" color="var(--accent)" />{t('Death map')}
              <span className="hint row" style={{ gap: 6 }}>
                <select value={deathMap || ''} onChange={(e) => setDeathMap(e.target.value || null)}><option value="">{t('Choose a map')}</option>{ov.maps.map((m) => <option key={m} value={m}>{mapName(m)}</option>)}</select>
                <span className="seg">{['Both', 'T', 'CT'].map((s) => <button key={s} className={side === s ? 'on' : ''} onClick={() => setSide(s)}>{s === 'Both' ? t('Both') : s}</button>)}</span>
              </span></h3>
            {deathMap ? <MapCanvas map={deathMap} points={pts} heat size={620} />
              : <div className="empty" style={{ border: '1px dashed var(--line)', borderRadius: 14, padding: 40 }}>
                  <Icon name="treasure-map" size={40} color="#3a4867" /><div style={{ margin: '10px 0' }}>{t('Pick a map to show where you die')}</div>
                  <div className="row" style={{ justifyContent: 'center', flexWrap: 'wrap', gap: 6 }}>{ov.maps.map((m) => <button key={m} className="pill" onClick={() => setDeathMap(m)}>{mapName(m)}</button>)}</div>
                </div>}
            <div className="legend" style={{ marginTop: 8 }}><span><i style={{ width: 9, height: 9, borderRadius: 9, background: '#e8b04b' }} />{t('T side')}</span><span><i style={{ width: 9, height: 9, borderRadius: 9, background: '#5c9ded' }} />{t('CT side')}</span><span><i style={{ width: 9, height: 9, borderRadius: 9, background: '#748ffc' }} />{t('Killer position')}</span></div>
          </div>
          <div className="card">
            <h3><Icon name="dead-head" color="var(--bad)" />{t('Where you die')}</h3>
            <SortTable rows={ov.places} rowKey={(p) => p.map + p.side + p.place} defaultSort="deaths" maxHeight={640}
              columns={[
                { key: 'place', label: t('Place'), num: false, render: (p) => <><Place map={p.map} place={p.place} legend={t('death_marks_legend')} marks={(p.spots || []).flatMap(([x, y, kx, ky]) => [...(kx != null ? [{ x: kx, y: ky, color: '#748ffc', r: 2.6 }] : []), { x, y, color: '#ff6b6b', r: 3.2 }])} /> <span className="muted" style={{ fontSize: '.75rem' }}>{mapName(p.map)}</span></> },
                { key: 'side', label: t('Side'), num: false, render: (p) => sideChip(p.side) },
                { key: 'deaths', label: t('Deaths') }, { key: 'kills', label: t('Kills') },
                { key: 'kd', label: 'K/D', cls: (p) => (p.kd < 1 ? 'bad' : 'good'), render: (p) => fmt(p.kd, 2) },
                { key: 'top_phase', label: t('Usually at'), num: false }, { key: 'avg_t', label: t('Avg time'), render: (p) => `${fmt(p.avg_t)}s` },
                { key: 'untraded', label: t('Untraded') }]} />
          </div>
        </div>
        <div className="grid g3" style={{ marginTop: 14 }}>
          <div className="card"><h3><Icon name="backup" color="var(--blue)" />{t('In what situation')}</h3>
            {ov.situations.map((s) => <div key={s.key} style={{ marginBottom: 10 }}><div className="row between" style={{ fontSize: '.86rem', marginBottom: 4 }}><span>{t({ adv: 'Man advantage', even: 'Even', dis: 'Man disadvantage' }[s.key])}</span><span className="muted">{s.deaths} · {Math.round(s.share * 100)}%</span></div><Bar value={s.share} color={s.key === 'adv' ? '#ff6b6b' : '#5c9ded'} /></div>)}
            <div className="muted" style={{ fontSize: '.82rem', marginTop: 8 }}>{t('After plant')}: {ov.post_plant_deaths} {t('Deaths')}</div>
          </div>
          <div className="card"><h3><Icon name="two-coins" color="#ffd43b" />{t('Economy')}</h3>
            {ov.buys.map((s) => <div key={s.key} style={{ marginBottom: 10 }}><div className="row between" style={{ fontSize: '.86rem', marginBottom: 4 }}><span>{t({ pistol: 'Pistol round', eco: 'Eco', force: 'Force buy', full: 'Full buy' }[s.key])}</span><span className="muted">{s.deaths} · {Math.round(s.share * 100)}%</span></div><Bar value={s.share} color="#ffd43b" /></div>)}
          </div>
          <div className="card"><h3><Icon name="gunshot" color="var(--accent)" />{t('Shooting')}</h3>
            <SortTable rows={ov.shooting.filter((x) => x.first_shots >= 5)} rowKey={(x) => x.wclass} defaultSort="first_shots"
              columns={[{ key: 'wclass', label: t('Weapon'), num: false, render: (x) => t(x.wclass) }, { key: 'first_shots', label: t('Fights') },
                { key: 'moving_pct', label: t('First bullet while moving'), cls: (x) => (x.moving_pct > 30 ? 'bad' : ''), render: (x) => `${fmt(x.moving_pct)}%` },
                { key: 'first_hit_pct', label: t('First-bullet hit rate'), render: (x) => `${fmt(x.first_hit_pct)}%` }]} />
          </div>
        </div>
      </>}

      {tab === 'aim' && <AimPanel aim={ov.aim} overall />}
      {tab === 'maps' && <MapsPanel h={habits} />}
      {tab === 'habits' && <EngagePanel h={habits} />}
      {tab === 'progress' && <ProgressPanel h={habits} />}
      {tab === 'playbook' && <PlaybookPanel sid={sid} maps={maps.length ? maps : ov.maps} last={last || null} tick={tick} />}

      {tab === 'mist' && <div className="grid g2">
        <div className="card">
          <h3><Icon name="dead-head" color="var(--bad)" />{t('Mistakes')}<span className="hint">{t('of deaths')}</span></h3>
          {ov.mistakes.map((m) => (
            <div key={m.tag} style={{ marginBottom: 12 }}>
              <div className="row between" style={{ fontSize: '.88rem', marginBottom: 4 }}><span>{lang === 'zh' ? m.label_zh : m.label}</span><span className="muted">{m.count} · {Math.round(m.share * 100)}%</span></div>
              <Bar value={m.share} max={Math.max(...ov.mistakes.map((x) => x.share))} color="#ff6b6b" />
              <div className="ex" style={{ marginTop: 3 }}>{t('Mistake examples')}: {m.examples.map((e, i) => <span key={i}>{i ? ', ' : ''}<Link to={`/match/${e.match_id}?round=${e.round}`}>{mapName(e.map)} R{e.round} {fmt(e.t)}s</Link></span>)}</div>
            </div>))}
        </div>
        <div className="card">
          <h3><Icon name="sands-of-time" color="var(--accent)" />{t('Recurring problems')}</h3>
          <div className="muted" style={{ fontSize: '.8rem', marginBottom: 8 }}>{t('recurring_rule', { r: ov.recurring.criteria.min_rounds, k: ov.recurring.criteria.min_hits, g: ov.recurring.criteria.min_gap_pct })}</div>
          {!ov.recurring.items.length && <div className="muted" style={{ padding: '8px 0' }}>{t('No recurring problem clearly above the lobby.')}</div>}
          {[...ov.recurring.items, ...(ov.recurring.watch || [])].map((r) => {
            const col = r.severity === 'high' ? '#ff6b6b' : r.severity === 'medium' ? '#ffd43b' : '#6c7a96'
            return (
              <div key={r.key} className="ins" style={{ borderLeft: `3px solid ${col}` }}>
                <div style={{ flex: 1 }}>
                  <div className="t">
                    <span className="sev" style={{ background: col }}>{t(r.severity === 'high' ? 'High' : r.severity === 'medium' ? 'Medium' : 'Watch')}</span>
                    <b style={{ marginLeft: 6 }}>{lang === 'zh' ? r.label_zh : r.label}</b>
                  </div>
                  <div style={{ fontSize: '.9rem' }}>{t('recurring_line', { k: r.rounds, n: r.rounds_total, p: Math.round(r.rate * 100), l: Math.round(r.lobby_rate * 100), w: fmt(r.loss_pct), m: r.matches_with, mt: r.matches_total })}</div>
                  <div className="ex" style={{ marginTop: 3 }}>{t('Mistake examples')}: {r.examples.map((e, i) => <span key={i}>{i ? ', ' : ''}<Link to={`/match/${e.match_id}?round=${e.round}`}>{mapName(e.map)} R{e.round}{e.t != null ? ` ${fmt(e.t)}s` : ''}</Link></span>)}</div>
                </div>
              </div>)
          })}
        </div>
      </div>}

      {tab === 'trend' && <>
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
      </>}
    </div>
  )
}

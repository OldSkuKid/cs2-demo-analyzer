import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import Icon from '../components/Icon'
import MapCanvas from '../components/MapCanvas'
import Place from '../components/Place'
import SortTable from '../components/SortTable'
import { Badge, Bar, Empty, fmt, mapName, sideChip, Spinner, Stat, fmt0 } from '../components/ui'
import { pick, useLang, useT } from '../i18n'

const AICoachDrawer = lazy(() => import('../components/AICoachDrawer'))
const AimPanel = lazy(() => import('../components/AimPanel'))
const CheatSheetPanel = lazy(() => import('../components/CheatSheetPanel'))
const CoachHub = lazy(() => import('../components/CoachHub'))
const EconomyPanel = lazy(() => import('../components/EconomyPanel'))
const RatingsPanel = lazy(() => import('../components/RatingsPanel'))
const SynergyPanel = lazy(() => import('../components/SynergyPanel'))
const TrendPanel = lazy(() => import('../components/TrendPanel'))
const UtilityPanel = lazy(() => import('../components/UtilityPanel'))
const MapsPanel = lazy(() => import('../components/Habits').then((m) => ({ default: m.MapsPanel })))
const EngagePanel = lazy(() => import('../components/Habits').then((m) => ({ default: m.EngagePanel })))
const PlaybookPanel = lazy(() => import('../components/Habits').then((m) => ({ default: m.PlaybookPanel })))
const ProgressPanel = lazy(() => import('../components/Habits').then((m) => ({ default: m.ProgressPanel })))

const PHASES = ['0-15s', '15-30s', '30-45s', '45-60s', '60-90s', '90s+']
const typeIcon = { timing: 'stopwatch', position: 'treasure-map', mistake: 'dead-head', aim: 'crosshair', decision: 'sword-clash', movement: 'person', utility: 'flash-grenade' }

const PILLARS = [
  ['coach', 'target-arrows', 'Coach'],
  ['rating', 'trophy-cup', 'Ratings & Economy'],
  ['mech', 'crosshair', 'Mechanics'],
  ['tactics', 'treasure-map', 'Maps & Tactics'],
  ['team', 'backup', 'Team & Matchups'],
]

const SUBS = {
  rating: [['ratings', 'Ratings & Radar'], ['eco', 'Economy & impact'], ['prog', 'Progress']],
  mech: [['aim', 'Aim & movement'], ['fights', 'Habits'], ['die', 'Deaths & Mistakes']],
  tactics: [['cheat', 'Pre-Queue Cheat Sheet'], ['util', 'Utility'], ['maps', 'Maps'], ['play', 'Playbook']],
}

export function Insight({ ins, lang }) {
  const t = useT()
  const sev = ins.severity
  return (
    <div className="ins" style={{ borderLeft: `3px solid ${sev === 'high' ? '#ff6b6b' : sev === 'medium' ? '#ffd43b' : sev === 'positive' ? '#51cf66' : '#5c9ded'}` }}>
      <Icon name={typeIcon[ins.type] || 'target-arrows'} size={26} color={sev === 'high' ? '#ff6b6b' : sev === 'medium' ? '#ffd43b' : sev === 'positive' ? '#51cf66' : '#5c9ded'} />
      <div style={{ flex: 1 }}>
        <div className="t"><span className="sev" style={{ background: sev === 'high' ? '#ff6b6b' : sev === 'medium' ? '#ffd43b' : sev === 'positive' ? '#51cf66' : '#5c9ded' }}>{t(sev === 'high' ? 'High' : sev === 'medium' ? 'Medium' : sev === 'positive' ? 'Strength' : 'Low')}</span>
          <span className="muted" style={{ fontSize: '.78rem', fontWeight: 600 }}>{t(ins.type)}</span></div>
        <div>{pick(lang, ins)}</div>
        {ins.rounds?.length > 0 && <div className="x">{t('Round')}: {ins.rounds.join(', ')}</div>}
      </div>
    </div>
  )
}

function Heat({ timing }) {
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
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const { sid: sidParam } = useParams()
  const [sp, setSp] = useSearchParams()
  const sid = sidParam || state?.me
  const [maps, setMaps] = useState([])
  const [last, setLast] = useState(0)
  const [ov, setOv] = useState(() => (sid ? api.overview.peek(sid, '', null) : null))
  const [rat, setRat] = useState(() => (sid ? api.ratings.peek(sid, '', null) : null))
  const [deathMap, setDeathMap] = useState(null)
  const [side, setSide] = useState('Both')
  const [err, setErr] = useState(null)
  const [aiOpen, setAiOpen] = useState(false)

  const view = PILLARS.some(([k]) => k === sp.get('view')) ? sp.get('view') : 'coach'
  const subList = SUBS[view] || []
  const sub = subList.some(([k]) => k === sp.get('sub')) ? sp.get('sub') : (subList[0]?.[0] || '')
  const mapParam = sp.get('map') || null
  const openSection = sp.get('open') || null

  const setView = (v, s, o) => {
    const next = { view: v }
    const defSub = s || SUBS[v]?.[0]?.[0]
    if (defSub) next.sub = defSub
    if (o) next.open = o
    setSp(next, { replace: true })
  }

  useEffect(() => {
    if (!sid) return
    setErr(null)
    const mStr = maps.join(',')
    const lVal = last || null
    const cachedOv = api.overview.peek(sid, mStr, lVal)
    const cachedRat = api.ratings.peek(sid, mStr, lVal)
    if (cachedOv) setOv(cachedOv)
    else setOv(null)
    if (cachedRat) setRat(cachedRat)
    api.overview(sid, mStr, lVal).then((o) => {
      setOv(o)
      if (deathMap && !o.maps?.includes(deathMap)) setDeathMap(null)
    }).catch((e) => setErr(String(e)))
    api.ratings(sid, mStr, lVal).then(setRat).catch(() => setRat(null))
  }, [sid, maps.join(','), last, tick])

  const needHabits = (view === 'rating' && sub === 'prog') || (view === 'mech' && sub === 'fights') || (view === 'tactics' && sub === 'maps')
  const [habits, setHabits] = useState(() => (sid && needHabits ? api.habits.peek(sid, maps.join(','), last || null) : null))
  useEffect(() => {
    if (!sid || !needHabits) return
    const mStr = maps.join(',')
    const lVal = last || null
    const cached = api.habits.peek(sid, mStr, lVal)
    if (cached) setHabits(cached)
    else setHabits(null)
    api.habits(sid, mStr, lVal).then(setHabits).catch(() => setHabits({ maps: [] }))
  }, [sid, maps.join(','), last, tick, needHabits])

  const pts = useMemo(() => (ov?.death_points || []).filter((d) => d.map === deathMap && (side === 'Both' || d.side === side))
    .map((d) => ({ x: d.x, y: d.y, kx: d.killer_x, ky: d.killer_y, line: true, color: d.side === 'T' ? '#e8b04b' : '#5c9ded' })), [ov, deathMap, side])

  if (!state) return <Spinner />
  if (!sid && !state.settings.my_name && !state.settings.my_steamid) return <Empty><Icon name="radar-sweep" size={48} color="#3a4867" /><h2>{t('Set your in-game name')}</h2>{t('Open Settings and enter your in-game name or SteamID64 to see your overview.')}<br /><Link to="/settings">{t('Settings')}</Link></Empty>
  if (!sid) return <Empty><Icon name="radar-sweep" size={48} color="#3a4867" /><h2>{t('No matches yet')}</h2>{t('Waiting for the first demos to import…')}<br /><span className="muted">{t('Your in-game name')}: {state.settings.my_name}</span></Empty>
  if (err) return <Empty>{err}</Empty>
  if (!ov) return <Spinner />
  if (!ov.matches && !ov.totals) return <Empty>{t('No matches yet')}</Empty>

  const T = ov.totals
  const arch = rat?.archetype
  const toggleMap = (m) => setMaps((x) => (x.includes(m) ? x.filter((y) => y !== m) : [...x, m]))

  return (
    <div>
      <div className="hero">
        <div className="muted" style={{ fontWeight: 700, letterSpacing: '.08em', fontSize: '.78rem' }}>{t(sidParam ? 'Player' : 'My overview').toUpperCase()}</div>
        <h1>{ov.name}</h1>
        <div className="sub">
          {arch?.title && <span className="chip" style={{ borderColor: 'var(--accent)', color: 'var(--accent2)' }}>{zh ? arch.title_zh : arch.title}</span>}
          <span className="chip">{T.matches} {t('matches')} · <span className="good">{T.wins}W</span> / <span className="bad">{T.losses}L</span>{T.matches - T.wins - T.losses > 0 && <> / <span className="muted" title={t('draw_tip')}>{T.matches - T.wins - T.losses}{t('D_short')}</span></>}</span>
          {rat?.rating_3 != null && (
            <button className="chip clickchip" onClick={() => setView('rating', 'ratings')}>HLTV 3.0: <b>{fmt(rat.rating_3, 2)}</b></button>
          )}
          {rat?.leetify != null && (
            <button className="chip clickchip" onClick={() => setView('rating', 'ratings')}>
              Leetify: <b style={{ color: rat.leetify >= 0 ? 'var(--good)' : 'var(--bad)' }}>{rat.leetify >= 0 ? '+' : ''}{fmt(rat.leetify, 2)}</b>
            </button>
          )}
          {rat?.rws != null && (
            <button className="chip clickchip" onClick={() => setView('rating', 'ratings')}>RWS: <b>{fmt(rat.rws, 1)}</b></button>
          )}
        </div>
        <div className="right"><div className="muted tipme" style={{ fontSize: '.78rem', fontWeight: 700 }}>Rating</div><Badge r={rat?.rating_3 ?? T.rating} /></div>
      </div>

      <div className="filters">
        <span className="muted" style={{ fontSize: '.82rem', fontWeight: 700 }}>{t('Map')}</span>
        {ov.maps.map((m) => <button key={m} className={`pill ${maps.includes(m) ? 'on' : ''}`} onClick={() => toggleMap(m)}>{mapName(m)}</button>)}
        <span className="muted" style={{ fontSize: '.82rem', fontWeight: 700, marginLeft: 12 }}>{t('Matches shown')}</span>
        {[[0, 'All'], [10, 'Last 10'], [20, 'Last 20'], [50, 'Last 50']].map(([n, l]) => <button key={n} className={`pill ${last === n ? 'on' : ''}`} onClick={() => setLast(n)}>{t(l)}</button>)}
      </div>

      <div className="stats">
        <Stat label="K / D" value={<span className="kd-v">{T.kills}<span className="muted">/</span>{T.deaths}<small>{fmt(T.kills / Math.max(1, T.deaths), 2)}</small></span>} icon="skull-crossed-bones" />
        <Stat label="ADR" value={T.adr} icon="health-normal" />
        <Stat label="KAST" value={T.kast} suffix="%" icon="backup" />
        <Stat label={t('HS %')} value={T.hs_pct} suffix="%" icon="headshot" />
        <Stat label={t('Opening duels')} value={`${T.opening_kills}-${T.opening_deaths}`} icon="sword-clash" />
        <Stat label={t('Clutches')} value={`${T.clutches_won}/${T.clutches_attempted}`} icon="trophy-cup" />
      </div>

      {/* 5 Calm Primary Pillars */}
      <div className="tabs" style={{ marginTop: 18 }}>
        {PILLARS.map(([k, ic, l]) => (
          <button key={k} className={view === k ? 'on' : ''} onClick={() => setView(k)}><Icon name={ic} size={16} />{t(l)}</button>
        ))}
      </div>

      {/* Contextual Sub-pills (only when a pillar has multiple sub-views) */}
      {subList.length > 0 && (
        <div className="subpills">
          {subList.map(([k, l]) => (
            <button key={k} className={`pill ${sub === k ? 'on' : ''}`} onClick={() => setView(view, k)}>{t(l)}</button>
          ))}
        </div>
      )}

      <Suspense fallback={<Spinner />}>
        {view === 'coach' && (
          <CoachHub sid={sid} maps={maps.join(',')} last={last || null} tick={tick}
            onNavigate={(v, s) => setView(v, s)} onOpenAI={() => setAiOpen(true)} ov={ov} rat={rat} />
        )}

        {view === 'rating' && sub === 'ratings' && <RatingsPanel sid={sid} maps={maps.join(',')} last={last || null} tick={tick} prefetched={rat} ov={ov} />}
        {view === 'rating' && sub === 'eco' && <EconomyPanel sid={sid} maps={maps.join(',')} last={last || null} tick={tick} openSection={openSection} />}
        {view === 'rating' && sub === 'prog' && (
          <div style={{ display: 'grid', gap: 18 }}>
            <ProgressPanel h={habits} />
            <TrendPanel ov={ov} />
          </div>
        )}

        {view === 'mech' && sub === 'aim' && <AimPanel aim={ov.aim} overall openSection={openSection} />}
        {view === 'mech' && sub === 'fights' && <EngagePanel h={habits} />}
        {view === 'mech' && sub === 'die' && <>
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
                  { key: 'moving_pct', label: t('First bullet while moving'), cls: (x) => (x.moving_pct > 30 ? 'bad' : ''), render: (x) => `${fmt0(x.moving_pct)}%` },
                  { key: 'first_hit_pct', label: t('First-bullet hit rate'), render: (x) => `${fmt0(x.first_hit_pct)}%` }]} />
            </div>
          </div>
          <div className="grid g2" style={{ marginTop: 14 }}>
            <div className="card">
              <h3><Icon name="dead-head" color="var(--bad)" />{t('Mistakes')}<span className="hint">{t('of deaths')}</span></h3>
              {ov.mistakes.map((m) => (
                <div key={m.tag} style={{ marginBottom: 12 }}>
                  <div className="row between" style={{ fontSize: '.88rem', marginBottom: 4 }}><span>{lang === 'zh' ? m.label_zh : m.label}</span><span className="muted">{m.count} · {Math.round(m.share * 100)}%</span></div>
                  <Bar value={m.share} max={Math.max(...ov.mistakes.map((x) => x.share))} color="#ff6b6b" />
                  <div className="ex" style={{ marginTop: 3 }}>{t('Mistake examples')}: {m.examples.map((e, i) => <span key={i}>{i ? ', ' : ''}<Link to={`/match/${e.match_id}?round=${e.round}${e.t != null ? `&t=${e.t}` : ''}`}>{mapName(e.map)} R{e.round} {fmt(e.t)}s</Link></span>)}</div>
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
                      <div className="ex" style={{ marginTop: 3 }}>{t('Mistake examples')}: {r.examples.map((e, i) => <span key={i}>{i ? ', ' : ''}<Link to={`/match/${e.match_id}?round=${e.round}${e.t != null ? `&t=${e.t}` : ''}`}>{mapName(e.map)} R{e.round}{e.t != null ? ` ${fmt(e.t)}s` : ''}</Link></span>)}</div>
                    </div>
                  </div>)
              })}
            </div>
          </div>
        </>}

        {view === 'tactics' && sub === 'cheat' && <CheatSheetPanel sid={sid} maps={ov.maps} initialMap={mapParam} last={last || null} tick={tick} />}
        {view === 'tactics' && sub === 'util' && <UtilityPanel sid={sid} maps={maps.join(',')} last={last || null} tick={tick} openSection={openSection} />}
        {view === 'tactics' && sub === 'maps' && <MapsPanel h={habits} />}
        {view === 'tactics' && sub === 'play' && <PlaybookPanel sid={sid} maps={maps.length ? maps : ov.maps} last={last || null} tick={tick} />}

        {view === 'team' && <SynergyPanel sid={sid} maps={maps.join(',')} last={last || null} tick={tick} />}

        <AICoachDrawer open={aiOpen} onClose={() => setAiOpen(false)} sid={sid} maps={maps.join(',')} last={last || null} state={state} />
      </Suspense>
    </div>
  )
}

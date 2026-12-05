import { lazy, Suspense, useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import Icon from '../components/Icon'
import Place from '../components/Place'
import SortTable from '../components/SortTable'
import { Badge, Empty, fmt, LazyDetails, mapName, sideChip, sourceName, Spinner, Stat, weaponName, fmt0 } from '../components/ui'
import { noteT, pick, useLang, useT } from '../i18n'
import { Insight } from './Overview'

const AimPanel = lazy(() => import('../components/AimPanel'))
const MatchEconomyChart = lazy(() => import('../components/MatchEconomyChart'))
const Replay = lazy(() => import('../components/Replay'))

const EV = {
  kill: ['crosshair', '#51cf66', 'Your kill'], death: ['death-skull', '#ff6b6b', 'You died'], mate: ['skull-crossed-bones', '#adb5bd', 'Teammate died'],
  enemy: ['skull-crossed-bones', '#748ffc', 'Enemy died'], flash: ['flash-grenade', '#f2b705', 'Your flash'], smoke: ['smoke-bomb', '#ced4da', 'Your smoke'],
  molotov: ['molotov', '#e8590c', 'Your molotov'], he: ['grenade', '#94d82d', 'Your HE'], plant: ['unlit-bomb', '#f06595', 'Bomb plant'],
  defuse: ['bolt-cutter', '#4dabf7', 'Defuse'], explode: ['bright-explosion', '#d9480f', 'Bomb exploded'],
}

function Timeline({ rounds, focusName, onRound }) {
  const t = useT()
  const max = Math.max(60, ...rounds.map((r) => r.duration_s || 0)) + 2
  const x = (s) => `${Math.max(0, Math.min(100, (100 * s) / max))}%`
  return (
    <div className="card">
      <div className="legend">{Object.entries(EV).map(([k, [ic, c, l]]) => <span key={k}><Icon name={ic} size={14} color={c} />{t(l)}</span>)}</div>
      {rounds.map((r) => {
        const evs = []
        for (const d of r.deaths || []) {
          if (d.after_round_end) continue
          const k = d.is_focus ? 'death' : d.killer === focusName ? 'kill' : d.victim_side === r.focus_side ? 'mate' : 'enemy'
          evs.push({ t: d.t, k, title: `${d.t}s ${d.killer} → ${d.victim} (${weaponName(d.weapon)})${d.place ? ' @ ' + d.place : ''}` })
        }
        for (const u of r.utility || []) if (u.is_focus && EV[u.type]) evs.push({ t: u.t, k: u.type, title: `${u.t}s ${u.type}`, small: true })
        if (r.bomb_plant) evs.push({ t: r.bomb_plant.t, k: 'plant', title: `${r.bomb_plant.t}s plant ${r.bomb_plant.site || ''}` })
        if (r.bomb_defuse) evs.push({ t: r.bomb_defuse.t, k: 'defuse', title: `${r.bomb_defuse.t}s defuse` })
        if (r.bomb_exploded) evs.push({ t: r.bomb_exploded.t, k: 'explode', title: `${r.bomb_exploded.t}s` })
        return (
          <div key={r.round} className="row" style={{ marginBottom: 5, cursor: 'pointer' }} onClick={() => onRound(r.round)}>
            <div style={{ width: 70, fontSize: '.8rem', fontWeight: 700 }}>R{r.round} {r.focus_side && sideChip(r.focus_side)}</div>
            <div style={{ width: 8, height: 30, borderRadius: 4, background: r.focus_won == null ? '#3a4867' : r.focus_won ? 'var(--good)' : 'var(--bad)' }} />
            <div className="tl" style={{ flex: 1 }}>
              {r.bomb_plant && <div className="plant" style={{ left: x(r.bomb_plant.t), right: 0 }} />}
              {evs.map((e, i) => { const [ic, c] = EV[e.k]; return <span key={i} className="ev" style={{ left: x(e.t) }} title={e.title}><Icon name={ic} size={e.small ? 14 : 19} color={c} /></span> })}
            </div>
          </div>)
      })}
      <div className="row muted" style={{ fontSize: '.72rem', marginLeft: 90 }}>{[0, 15, 30, 45, 60, 90].filter((s) => s < max).map((s) => <span key={s} style={{ position: 'relative', left: `${(100 * s) / max}%`, marginRight: -20 }}>{s}s</span>)}</div>
    </div>
  )
}

function Scoreboard({ rep, nav }) {
  const t = useT()
  const sides = rep.start_side || {}
  const teams = { T: [], CT: [] }
  for (const p of rep.scoreboard) (teams[sides[p.steamid]] || teams.T).push(p)
  return ['T', 'CT'].map((s) => (
    <div key={s} className="card" style={{ marginBottom: 14 }}>
      <h3>{sideChip(s)} <span className="muted" style={{ fontSize: '.8rem' }}>{t('Starting side')}</span></h3>
      <SortTable rows={teams[s]} rowKey={(p) => p.steamid} defaultSort="rating" onRowClick={(p) => nav(`/player/${p.steamid}`)} rowClass={(p) => (p.steamid === rep.player_focus_steamid ? 'me' : '')}
        columns={[{ key: 'name', label: t('Player'), num: false }, { key: 'rating', label: 'Rating', render: (p) => <Badge sm r={p.rating} /> },
          { key: 'kills', label: 'K' }, { key: 'deaths', label: 'D' }, { key: 'assists', label: 'A' }, { key: 'adr', label: 'ADR', render: (p) => fmt(p.adr) },
          { key: 'kast', label: 'KAST', render: (p) => `${fmt(p.kast)}%` }, { key: 'hs_pct', label: t('HS %'), render: (p) => `${fmt0(p.hs_pct)}%` },
          { key: 'opening_kills', label: t('Opening K') }, { key: 'opening_deaths', label: t('Opening D') }, { key: 'multi_kills_3plus', label: t('3K+') },
          { key: 'clutches_won', label: t('Clutch W'), render: (p) => `${p.clutches_won}/${p.clutches_attempted}` },
          { key: 'wpa', label: t('Swing'), render: (p) => (p.wpa == null ? '–' : `${p.wpa >= 0 ? '+' : ''}${fmt(p.wpa)}%`), cls: (p) => (p.wpa == null ? '' : p.wpa >= 0 ? 'good' : 'bad') },
          { key: 'utility_thrown', label: t('Your utility') }, { key: 'avg_death_time', label: t('Avg death time'), render: (p) => fmt(p.avg_death_time) }]} />
    </div>))
}

export default function Match({ state }) {
  const t = useT(), lang = useLang(), nav = useNavigate()
  const { id } = useParams()
  const [sp] = useSearchParams()
  const [rep, setRep] = useState(() => (state ? api.match.peek(id, state?.me || state?.settings?.my_name) : null))
  const [err, setErr] = useState(null)
  const [tab, setTab] = useState(sp.get('round') ? 'replay' : 'ins')
  const [round, setRound] = useState(+(sp.get('round') || 1))
  const initT = sp.get('t') != null ? +sp.get('t') : null
  const player = sp.get('player') || state?.me || state?.settings?.my_name
  useEffect(() => {
    if (!state) return
    setErr(null)
    const cached = api.match.peek(id, player)
    if (cached) setRep(cached)
    else setRep(null)
    api.match(id, player).then(setRep).catch((e) => setErr(String(e)))
  }, [id, player, !!state])
  if (err) return <Empty>{err}</Empty>
  if (!rep) return <Spinner />
  const S = rep.summary || {}, B = rep.baseline || {}, L = S.lobby_avg || {}, R = S.lobby_rank || {}
  const focus = rep.player_focus_steamid
  const res = S.match_result
  // score by team (teams swap sides at halftime): yours first when you played, else the team that started T first
  const TS = rep.team_scores || {}
  const myTeam = focus ? rep.team_of?.[focus] : null
  const scoreL = myTeam ? TS[myTeam] : TS.A, scoreR = myTeam ? TS[myTeam === 'A' ? 'B' : 'A'] : TS.B
  const openRound = (r) => { setRound(r); setTab('replay') }
  const cmp = [['Rating', 'rating', 2, 'higher'], ['ADR', 'adr', 1, 'higher'], ['KAST', 'kast', 1, 'higher'], ['HS %', 'hs_pct', 1, 'higher'], ['K/D', 'kd', 2, 'higher'],
    ['Avg death time', 'avg_death_time', 1, 'higher'], ['First fight', 'first_engagement_avg_time', 1, 'higher'], ['Utility timing', 'utility_timing_score', 0, 'higher'], ['Opening K', 'opening_kills', 1, 'higher'], ['Opening D', 'opening_deaths', 1, 'lower']]
  return (
    <div>
      <button className="btn" onClick={() => nav(-1)} style={{ marginBottom: 12 }}>← {t('Back')}</button>
      <div className="hero">
        <div className="muted" style={{ fontWeight: 700, letterSpacing: '.08em', fontSize: '.78rem' }}>{rep.played_at?.slice(0, 16)} · {sourceName(rep.source)}</div>
        <h1>{mapName(rep.map).toUpperCase()}</h1>
        <div className="sub">
          {scoreL != null && <span className="chip score" title={t('score_by_team_tip')}>
            <span className="muted">{t(myTeam ? 'Your team' : 'Started T')}</span>
            <b style={{ color: res === 'win' ? 'var(--good)' : res === 'loss' ? 'var(--bad)' : undefined }}>{scoreL} : {scoreR}</b>
            <span className="muted">{t(myTeam ? 'Opponents' : 'Started CT')}</span></span>}
          {res && <span className="chip" style={{ color: res === 'win' ? 'var(--good)' : res === 'loss' ? 'var(--bad)' : 'var(--mid)' }}>{t(res === 'win' ? 'Win' : res === 'loss' ? 'Loss' : 'Draw')}</span>}
          {S.name && <span className="chip">{S.name} · {S.kills}/{S.deaths}/{S.assists}</span>}
          {S.rating_3 != null && <span className="chip">HLTV 3.0: {fmt(S.rating_3, 2)}</span>}
          {S.leetify != null && <span className="chip">Leetify: <span className={S.leetify >= 0 ? 'good' : 'bad'}>{S.leetify >= 0 ? '+' : ''}{fmt(S.leetify, 2)}</span></span>}
          {S.rws != null && <span className="chip">RWS: {fmt(S.rws, 1)}</span>}
          {R.rating && <span className="chip">{t('Lobby rank')} #{R.rating}/10</span>}
        </div>
        {S.rating != null && <div className="right"><div className="muted" style={{ fontSize: '.78rem', fontWeight: 700 }}>RATING</div><Badge r={S.rating} /></div>}
      </div>

      {S.name && <div className="stats">{cmp.slice(0, 7).map(([l, k, d, b]) => <Stat key={k} label={t(l)} value={S[k]} digits={d} delta={B[k]} better={b} suffix={k === 'kast' || k === 'hs_pct' ? '%' : k.includes('time') ? 's' : ''} />)}</div>}
      {B.matches > 0 && <div className="muted" style={{ fontSize: '.78rem', margin: '-10px 0 16px' }}>▲▼ {t('vs usual')} ({t('Last {n} matches', { n: B.matches })})</div>}

      {!S.name && <div className="card notice" style={{ marginBottom: 14 }}>
        <b>{t('not_in_match')}</b>
        <div className="muted" style={{ fontSize: '.82rem', margin: '4px 0 8px' }}>{t('pick_player_hint')}</div>
        <div className="row wrap" style={{ gap: 6 }}>{(rep.scoreboard || []).map((p) => (
          <button key={p.steamid} className="btn small" onClick={() => nav(`/match/${id}?player=${p.steamid}`, { replace: true })}>{p.name}</button>))}</div>
      </div>}

      {rep.coach && rep.coach.work_on?.length > 0 && <div className="coach">
        {rep.coach.work_on.map((c, i) => <div key={i} className="c"><div className="row"><span className="n">{i + 1}</span><span className="muted" style={{ fontSize: '.75rem', fontWeight: 700 }}>{t('Things to work on')}</span></div><div style={{ marginTop: 4 }}>{lang === 'zh' ? c.zh : c.en}</div></div>)}
        <div className="c" style={{ borderColor: 'rgba(81,207,102,.4)' }}><div className="row"><span className="n" style={{ color: 'var(--good)' }}>✓</span><span className="muted" style={{ fontSize: '.75rem', fontWeight: 700 }}>{t('Went well')}</span></div><div style={{ marginTop: 4 }}>{lang === 'zh' ? rep.coach.went_well.zh : rep.coach.went_well.en}</div></div>
      </div>}

      <div className="rstrip">
        {(rep.timelines || []).map((r) => [
          <div key={r.round} className="rbox" onClick={() => openRound(r.round)} title={`${r.winner} · ${t(r.reason)}`}
            style={{ borderColor: r.winner === 'T' ? 'rgba(232,176,75,.55)' : 'rgba(92,157,237,.55)', background: r.focus_won ? 'rgba(81,207,102,.14)' : r.focus_won === false ? 'rgba(255,107,107,.1)' : 'transparent' }}>
            <span>{r.round}</span><Icon name={r.reason === 'bomb_exploded' ? 'bright-explosion' : r.reason === 'bomb_defused' ? 'bolt-cutter' : r.reason === 'time_ran_out' ? 'stopwatch' : 'skull-crossed-bones'} size={13} color={r.winner === 'T' ? '#e8b04b' : '#5c9ded'} />
          </div>,
          r.round === rep.half_after ? <div key={`h${r.round}`} className="rhalf" title={t('Halftime: sides swap')}><span>{t('Half')}</span></div> : null])}
      </div>

      <div className="tabs">
        {[['ins', 'target-arrows', 'Insights'], ['aim', 'crosshair', 'Aim & movement'], ['tl', 'sands-of-time', 'Timeline'], ['replay', 'radar-sweep', 'Replay'], ['rounds', 'stopwatch', 'Round by round'], ['sb', 'trophy-cup', 'Scoreboard']].map(([k, ic, l]) => (
          <button key={k} className={tab === k ? 'on' : ''} onClick={() => setTab(k)}><Icon name={ic} size={16} />{t(l)}</button>))}
      </div>

      {tab === 'ins' && <>
        {S.name && <div className="grid g32">
          <div>
            {(rep.insights || []).length ? rep.insights.map((i, k) => <Insight key={k} ins={i} lang={lang} />) : <div className="card muted">{t('Nothing flagged')}</div>}
            {rep.data_notes?.length > 0 && <div className="card" style={{ marginTop: 10 }}><h3>{t('Data notes')}</h3>{rep.data_notes.map((n, i) => <div key={i} className="muted" style={{ fontSize: '.82rem', marginBottom: 4 }}>• {noteT(lang, n)}</div>)}</div>}
          </div>
          <div className="card">
            <h3><Icon name="backup" color="var(--blue)" />{t('You vs lobby')}</h3>
            <table className="tb"><thead><tr><th>{t('Metric')}</th><th>{S.name || t('You')}</th><th>{t('Lobby')}</th><th>{t('vs usual')}</th></tr></thead>
              <tbody>{cmp.map(([l, k, d, b]) => {
                const v = S[k], lv = L[k]
                const good = v == null || lv == null ? null : b === 'higher' ? v >= lv : v <= lv
                return <tr key={k}><td>{t(l)}</td><td className={good == null ? '' : good ? 'good' : 'bad'}>{fmt(v, d)}</td><td>{fmt(lv, d)}</td><td className="muted">{fmt(B[k], d)}</td></tr>
              })}</tbody></table>
            {rep.utility?.total > 0 && (
              <div style={{ marginTop: 14, paddingTop: 12, borderTop: '1px solid var(--line)' }}>
                <div className="row between" style={{ marginBottom: 6 }}>
                  <b><Icon name="flash-grenade" size={14} color="#f2b705" style={{ marginRight: 6 }} />{t('Utility grade')}</b>
                  <span><b>{rep.utility.grade}</b> ({rep.utility.score}/100){rep.utility.lobby?.score != null ? <span className="muted" style={{ fontSize: '.78rem', marginLeft: 6 }}>{t('Lobby')} {rep.utility.lobby.score}</span> : ''}</span>
                </div>
                <div className="row between muted" style={{ fontSize: '.82rem' }}>
                  <span>{t('On-time %')}: {fmt(rep.utility.on_time_pct)}%</span>
                  <span>{t('Wasted %')}: {fmt(rep.utility.wasted_pct)}%</span>
                  <span>{t('Nade dmg')}: {rep.utility.total_enemy_dmg}</span>
                </div>
              </div>
            )}
          </div>
        </div>}
        {(rep.economy_timeline?.length > 0 || rep.scoreboard?.some((p) => p.unused_util_avg != null)) && (
          <LazyDetails open={sp.get('open') === 'economy'} style={{ marginTop: 14 }}
            summary={<><Icon name="two-coins" color="#ffd43b" style={{ marginRight: 8 }} />{t('Team Economy Curve, Bad Forces & Unused Utility on Death')}</>}>
            <Suspense fallback={<Spinner />}>
              <MatchEconomyChart rounds={rep.economy_timeline || []} scoreboard={rep.scoreboard || []} focus={focus} />
            </Suspense>
          </LazyDetails>
        )}
      </>}
      <Suspense fallback={<Spinner />}>
        {tab === 'aim' && <AimPanel aim={rep.aim} />}
        {tab === 'replay' && <Replay matchId={id} map={rep.map} round={round} focus={focus} rounds={rep.timelines || []} setRound={setRound} initialTime={initT} />}
      </Suspense>
      {tab === 'tl' && <Timeline rounds={rep.timelines || []} focusName={S.name} onRound={openRound} />}
      {tab === 'rounds' && <div className="card"><SortTable rows={(rep.timelines || []).map((r) => ({ ...r, my: (r.deaths || []).find((d) => d.is_focus) }))} rowKey={(r) => r.round} onRowClick={(r) => openRound(r.round)}
        columns={[{ key: 'round', label: t('Round') }, { key: 'focus_side', label: t('Side'), num: false, render: (r) => r.focus_side && sideChip(r.focus_side) },
          { key: 'winner', label: t('Result'), num: false, cls: (r) => (r.focus_won ? 'good' : r.focus_won === false ? 'bad' : '') },
          { key: 'reason', label: t('End'), num: false, render: (r) => t(r.reason) },
          { key: 'fc', label: t('First contact'), value: (r) => r.first_contact?.t, render: (r) => (r.first_contact ? `${r.first_contact.t}s` : '–') },
          { key: 'ok', label: t('Opening kill'), num: false, value: (r) => r.opening_kill?.killer, render: (r) => (r.opening_kill ? `${r.opening_kill.killer} → ${r.opening_kill.victim}` : '–') },
          { key: 'plant', label: t('Plant'), value: (r) => r.bomb_plant?.t, render: (r) => (r.bomb_plant ? `${r.bomb_plant.t}s ${r.bomb_plant.site || ''}` : '–') },
          { key: 'died', label: t('You died (s)'), value: (r) => r.my?.t, render: (r) => (r.my ? r.my.t : '–'), cls: (r) => (r.my && r.my.t < 20 ? 'bad' : '') },
          { key: 'where', label: t('Where'), num: false, value: (r) => r.my?.place, render: (r) => (r.my?.place ? <Place map={rep.map} place={r.my.place} raw={false} legend={t('death_marks_legend')} marks={r.my.x != null ? [...(r.my.kx != null ? [{ x: r.my.kx, y: r.my.ky, color: '#748ffc', r: 4 }] : []), { x: r.my.x, y: r.my.y, color: '#ff6b6b', r: 4.5 }] : undefined} /> : '–') },
          { key: 'traded', label: t('Traded'), value: (r) => (r.my ? (r.my.traded ? 1 : 0) : null), render: (r) => (r.my ? (r.my.traded ? '✓' : '✗') : '–') },
          { key: 'util', label: t('Your utility'), num: false, sortable: false, render: (r) => (r.utility || []).filter((u) => u.is_focus).map((u) => u.type[0].toUpperCase()).join(' ') || '–' }]} /></div>}
      {tab === 'sb' && <Scoreboard rep={rep} nav={nav} />}
    </div>
  )
}

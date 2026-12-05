import { useEffect, useMemo, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import Place from './Place'
import MapCanvas from './MapCanvas'
import SortTable from './SortTable'
import { Badge, Bar, fmt, mapName, sideChip, Spinner, weaponName } from './ui'

const pctf = (v) => (v == null ? '–' : `${fmt(v)}%`)
const UT = { smoke: ['smoke-bomb', '#ced4da'], flash: ['flash-grenade', '#f2b705'], he: ['grenade', '#94d82d'], molotov: ['molotov', '#e8590c'] }
const tip = { contentStyle: { background: '#121925', border: '1px solid #222c3f', borderRadius: 10 } }

export function useHabits(sid, maps, last, tick) {
  const [h, setH] = useState(() => (sid ? api.habits.peek(sid, maps, last) : null))
  useEffect(() => {
    if (!sid) return
    const cached = api.habits.peek(sid, maps, last)
    if (cached) setH(cached)
    else setH(null)
    api.habits(sid, maps, last).then(setH).catch(() => setH({ maps: [] }))
  }, [sid, maps, last, tick])
  return h
}

// ------------------------------------------------------------------ maps
export function MapsPanel({ h }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  if (!h) return <Spinner />
  const rows = h.maps.flatMap((m) => m.sides.map((s) => ({ ...s, map: m.map, rating: m.rating, matches: m.matches, wins: m.wins })))
  return (
    <div>
      <div className="card">
        <h3><Icon name="treasure-map" color="var(--accent)" />{t('Map & side overview')}</h3>
        <SortTable rows={rows} rowKey={(r) => r.map + r.side} defaultSort="rounds"
          columns={[
            { key: 'map', label: t('Map'), num: false, render: (r) => <b>{mapName(r.map)}</b> },
            { key: 'side', label: t('Side'), num: false, render: (r) => sideChip(r.side) },
            { key: 'rounds', label: t('Rounds') },
            { key: 'win_pct', label: t('Round win %'), render: (r) => pctf(r.win_pct), cls: (r) => (r.win_pct >= 55 ? 'good' : r.win_pct <= 45 ? 'bad' : '') },
            { key: 'kd', label: 'K/D', cls: (r) => (r.kd >= 1.1 ? 'good' : r.kd < 0.9 ? 'bad' : '') },
            { key: 'kpr', label: 'KPR' },
            { key: 'survival_pct', label: t('Survival %'), render: (r) => pctf(r.survival_pct) },
            { key: 'opening', label: t('Opening duels'), value: (r) => r.opening_k - r.opening_d, render: (r) => `${r.opening_k}-${r.opening_d}` },
            { key: 'opening_rate', label: t('Takes opening %'), render: (r) => pctf(r.opening_rate) },
            { key: 'awp_round_pct', label: t('AWP rounds'), render: (r) => pctf(r.awp_round_pct) },
          ]} />
      </div>
      {h.maps.map((m) => (
        <div key={m.map} className="card" style={{ marginTop: 14 }}>
          <h3><span className="mapthumb" style={{ height: 34, padding: '0 14px', fontSize: '.8rem' }}>{mapName(m.map)}</span>
            {m.matches} {t('matches')} · {m.wins}W<span className="hint"><Badge sm r={m.rating} /></span></h3>
          <div className="verdict">{m.verdict.map((v, i) => <span key={i} className={v.good ? 'g' : 'b'}>{v.good ? '＋' : '－'} {zh ? v.zh : v.en}</span>)}</div>
          <div className="grid g2" style={{ marginTop: 14 }}>
            {m.sides.map((s) => (
              <div key={s.side}>
                <div className="row" style={{ marginBottom: 8 }}>{sideChip(s.side)}<span className="muted" style={{ fontSize: '.82rem' }}>{s.rounds} {t('Rounds')} · {t('Round win %')} {pctf(s.win_pct)}</span></div>
                <SortTable rows={s.roles} rowKey={(r) => r.role} defaultSort="rounds"
                  columns={[{ key: 'role', label: t('Role'), num: false, render: (r) => (zh ? r.label_zh : r.label) },
                    { key: 'rounds', label: t('Rounds'), render: (r) => `${r.rounds} (${Math.round(r.share * 100)}%)` },
                    { key: 'win_pct', label: t('Round win %'), render: (r) => pctf(r.win_pct) }, { key: 'kpr', label: 'KPR' }]} />
                <SortTable rows={s.weapons || []} rowKey={(r) => r.wclass} defaultSort="rounds"
                  columns={[{ key: 'wclass', label: t('Main weapon'), num: false, render: (r) => t(r.wclass) }, { key: 'rounds', label: t('Rounds') },
                    { key: 'win_pct', label: t('Round win %'), render: (r) => pctf(r.win_pct) }, { key: 'kpr', label: 'KPR' }]} />
                <SortTable rows={s.buys} rowKey={(r) => r.buy}
                  columns={[{ key: 'buy', label: t('Economy'), num: false, render: (r) => (zh ? r.label_zh : r.label) }, { key: 'rounds', label: t('Rounds') },
                    { key: 'win_pct', label: t('Round win %'), render: (r) => pctf(r.win_pct) }, { key: 'kpr', label: 'KPR' },
                    { key: 'survival_pct', label: t('Survival %'), render: (r) => pctf(r.survival_pct) }]} />
                {s.post_plant?.length > 0 && <SortTable rows={s.post_plant} rowKey={(r) => r.place} defaultSort="rounds"
                  columns={[{ key: 'place', label: t('Post-plant spot'), num: false, render: (r) => <Place map={m.map} place={r.place} /> }, { key: 'rounds', label: t('Rounds') },
                    { key: 'win_pct', label: t('Round win %'), render: (r) => pctf(r.win_pct) }, { key: 'avg_dist', label: t('Distance to bomb') }]} />}
                {['rotation', 'retake'].filter((k) => s[k]?.rounds).map((k) => <div key={k} className="muted" style={{ fontSize: '.82rem', marginTop: 6 }}>
                  {t(k + '_line', { n: s[k].rounds, p: Math.round(s[k].share * 100), s: fmt(s[k].start_t), d: fmt(s[k].duration), w: fmt(s[k].win_pct) })}</div>)}
              </div>))}
          </div>
        </div>))}
    </div>
  )
}

// ------------------------------------------------------------------ engagement habits
function Versus({ me, lobby, n, neutral }) {
  const t = useT()
  // your rate next to the lobby's, on the same scale
  const d = me != null && lobby != null ? me - lobby : null
  const col = neutral ? 'var(--accent)' : d == null ? 'var(--muted)' : d >= 5 ? 'var(--good)' : d <= -5 ? 'var(--bad)' : 'var(--mid)'
  return (
    <div className="vs">
      <div className="vsrow"><span className="vsl">{t('You')}</span><div className="bar"><div style={{ width: `${me || 0}%`, background: col }} /></div><b style={{ color: col }}>{pctf(me)}</b></div>
      <div className="vsrow muted"><span className="vsl">{t('Lobby')}</span><div className="bar"><div style={{ width: `${lobby || 0}%`, background: '#5b6577' }} /></div><span>{pctf(lobby)}</span></div>
      {n != null && <div className="vsn muted">{n}</div>}
    </div>
  )
}

function FightGroup({ title, icon, note, rows }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  if (!rows?.length) return null
  return (
    <div className="card">
      <h3><Icon name={icon} color="var(--accent)" />{title}</h3>
      <div className="muted cardnote">{note}</div>
      {rows.map((r) => (
        <div key={r.key} className="fg">
          <div className="fgh"><b>{zh ? r.label_zh : r.label}</b>
            <span className="muted">{t('fights_n', { n: r.fights, w: r.won, l: r.lost })}</span></div>
          <Versus me={r.win_pct} lobby={r.lobby_win_pct} />
          {r.won + r.lost < 10 && <div className="muted fgx">{t('few_fights')}</div>}
          {r.first_hit_pct != null && <div className="muted fgx">{t('first_bullet_line', { a: fmt(r.first_hit_pct, 0), b: fmt(r.lobby_first_hit_pct, 0) })}</div>}
        </div>))}
    </div>
  )
}

export function EngagePanel({ h }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  if (!h) return <Spinner />
  const e = h.engagements || {}
  const o = e.opening || {}
  if (!e.fights) return <div className="card muted">{t('Not enough shooting data yet')}</div>
  return (
    <div>
      {e.headline && <div className={`card headline ${e.headline.good ? 'g' : 'b'}`}>
        <div className="hl">{zh ? e.headline.zh : e.headline.en}</div>
        <div className="muted cardnote" style={{ marginTop: 8 }}>{t('fight_def')}</div>
      </div>}

      <div className="stats" style={{ marginTop: 14 }}>
        <div className="stat"><div className="l">{t('Fights you win')}</div><div className="v">{pctf(e.win_pct)}</div>
          <div className="d muted">{t('lobby_x', { x: pctf(e.lobby_win_pct) })} · {t('won_lost', { w: e.won, l: e.lost })}</div></div>
        <div className="stat"><div className="l">{t('Typical fight distance')}</div><div className="v">{fmt(e.dist_m, 0)} {t('m')}</div>
          <div className="d muted">{t('lobby_x', { x: `${fmt(e.lobby_dist_m, 0)} ${t('m')}` })}</div></div>
        <div className="stat"><div className="l">{t('Opening duels')}</div><div className="v">{o.won ?? 0}-{o.lost ?? 0}</div>
          <div className="d muted">{t('opening_line', { p: pctf(o.involved_pct), l: pctf(o.lobby_involved_pct) })}</div></div>
        <div className="stat"><div className="l">{t('Fights per match')}</div><div className="v">{fmt(e.fights_per_match, 0)}</div>
          <div className="d muted">{t('undecided_line', { n: e.undecided })}</div></div>
      </div>

      {e.takeaways?.length > 0 && <div className="card" style={{ marginBottom: 14 }}>
        <h3><Icon name="target-arrows" color="var(--accent)" />{t('What stands out')}</h3>
        {e.takeaways.map((k, i) => (
          <div key={i} className="ins" style={{ borderLeft: `3px solid ${k.good ? 'var(--good)' : k.relative ? 'var(--mid)' : 'var(--bad)'}` }}>
            <div style={{ flex: 1 }}>
              <div>{zh ? k.zh : k.en}</div>
              {k.examples?.length > 0 && <div className="ex" style={{ marginTop: 6 }}>{t('Lost fights to rewatch')}: {k.examples.map((x, j) => <span key={j}>{j ? ', ' : ''}<Link to={`/match/${x.match_id}?round=${x.round}${x.t != null ? `&t=${x.t}` : ''}`}>{mapName(x.map)} R{x.round}{x.t != null ? ` ${fmt(x.t, 0)}s` : ''}</Link></span>)}</div>}
            </div>
          </div>))}
      </div>}

      <div className="grid g3">
        <FightGroup title={t('By distance')} icon="target-arrows" note={t('dist_note')} rows={e.distance} />
        <FightGroup title={t('By weapon')} icon="rifle" note={t('weapon_note')} rows={e.weapon} />
        <FightGroup title={t('By round time')} icon="stopwatch" note={t('timing_note')} rows={e.timing} />
      </div>

      <div className="grid g3" style={{ marginTop: 14 }}>
        <div className="card"><h3><Icon name="sword-clash" color="var(--accent)" />{t('The first kill of the round')}</h3>
          <div className="muted cardnote">{t('opening_note')}</div>
          <div className="row" style={{ gap: 24, marginTop: 10, flexWrap: 'wrap' }}>
            <div><div className="muted" style={{ fontSize: '.8rem' }}>{t('You get the first kill')}</div><div className="big good">{pctf(o.round_win_after_k)}</div><div className="muted" style={{ fontSize: '.78rem' }}>{t('rounds won', { n: o.won ?? 0 })}</div></div>
            <div><div className="muted" style={{ fontSize: '.8rem' }}>{t('You die first')}</div><div className="big bad">{pctf(o.round_win_after_d)}</div><div className="muted" style={{ fontSize: '.78rem' }}>{t('rounds won', { n: o.lost ?? 0 })}</div></div>
          </div>
          <div className="muted fgx" style={{ marginTop: 10 }}>{t('opening_win_line', { a: pctf(o.win_pct), b: pctf(o.lobby_win_pct) })}</div>
        </div>
        <div className="card"><h3><Icon name="dead-head" color="var(--bad)" />{t('How you die')}</h3>
          <div className="muted cardnote">{t('death_kinds_note')}</div>
          {(e.death_kinds || []).map((k) => (
            <div key={k.key} className="fg">
              <div className="fgh"><b>{zh ? k.label_zh : k.label}</b><span className="muted">{t('n_deaths', { n: k.deaths })}</span></div>
              <Versus me={k.share * 100} lobby={k.lobby_share == null ? null : k.lobby_share * 100} neutral />
              {k.shots != null && <div className="muted fgx">{t(k.key === 'duel_hit' ? 'duel_hit_line' : 'duel_miss_line', { s: fmt(k.shots), ls: fmt(k.lobby_shots), h: fmt(k.hits), lh: fmt(k.lobby_hits) })}</div>}
              {k.examples?.length > 0 && <div className="ex" style={{ marginTop: 4 }}>{t('Rounds to rewatch')}: {k.examples.map((x, j) => <span key={j}>{j ? ', ' : ''}<Link to={`/match/${x.match_id}?round=${x.round}${x.t != null ? `&t=${x.t}` : ''}`}>{mapName(x.map)} R{x.round}{x.t != null ? ` ${fmt(x.t, 0)}s` : ''}</Link></span>)}</div>}
            </div>))}
        </div>
        <div className="card"><h3><Icon name="death-skull" color="var(--bad)" />{t('What kills you')}</h3>
          <div className="muted cardnote">{t('killed_by_note', { a: pctf(e.awp_death_pct) })}</div>
          {(e.killed_by || []).map((k) => <div key={k.weapon} style={{ marginBottom: 8 }}><div className="row between" style={{ fontSize: '.85rem', marginBottom: 3 }}><span>{weaponName(k.weapon)}</span><span className="muted">{k.deaths} · {Math.round(k.share * 100)}%</span></div><Bar value={k.share} color="#ff6b6b" /></div>)}
        </div>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ progress
export function ProgressPanel({ h }) {
  const t = useT(), lang = useLang()
  if (!h) return <Spinner />
  const p = h.progress || {}
  if (!p.metrics) return <div className="card muted">{t('Need at least 2 matches')}</div>
  return (
    <div>
      <div className="card">
        <h3><Icon name="sands-of-time" color="var(--accent)" />{t('Are you improving?')}<span className="hint">{t('progress_hint', { a: p.split, b: p.matches - p.split })}</span></h3>
        <SortTable rows={p.metrics} rowKey={(r) => r.key}
          columns={[{ key: 'label', label: t('Metric'), num: false, render: (r) => (lang === 'zh' ? r.label_zh : r.label) },
            { key: 'before', label: t('Before') }, { key: 'now', label: t('Now') },
            { key: 'chg', label: t('Change'), value: (r) => (r.now - r.before) * (r.higher_is_better ? 1 : -1),
              render: (r) => <span className={r.better ? 'good' : 'bad'}>{r.better ? '▲' : '▼'} {fmt(Math.abs(r.now - r.before), 2)}</span> }]} />
      </div>
      <div className="card" style={{ marginTop: 14 }}>
        <h3>{t('Per match')}</h3>
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={(p.series || []).map((r, i) => ({ ...r, i: i + 1 }))}>
            <CartesianGrid stroke="#1d2534" /><XAxis dataKey="i" stroke="#8b95a8" fontSize={12} />
            <YAxis stroke="#8b95a8" fontSize={12} /><Tooltip {...tip} />
            <Line dataKey="height" name={t('First bullet height')} stroke="#ffd43b" strokeWidth={2} />
            <Line dataKey="moving" name={t('First shot while moving')} stroke="#ff6b6b" strokeWidth={2} />
            <Line dataKey="fb" name={t('1st bullet hit')} stroke="#51cf66" strokeWidth={2} />
            <Line dataKey="crouch" name={t('Crouch during spray')} stroke="#5c9ded" strokeWidth={2} />
          </LineChart>
        </ResponsiveContainer>
      </div>
    </div>
  )
}

// ------------------------------------------------------------------ playbook
export function PlaybookPanel({ sid, maps, last, tick }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const [map, setMap] = useState(maps[0])
  const [side, setSide] = useState('T')
  const [pb, setPb] = useState(() => (sid && maps[0] ? api.playbook.peek(sid, maps[0], 'T', last) : null))
  const [slice, setSlice] = useState(1)
  const [layer, setLayer] = useState('pos')
  useEffect(() => { if (!maps.includes(map)) setMap(maps[0]) }, [maps.join()])
  useEffect(() => {
    if (!sid || !map) return
    const cached = api.playbook.peek(sid, map, side, last)
    if (cached) setPb(cached)
    else setPb(null)
    api.playbook(sid, map, side, last).then(setPb)
  }, [sid, map, side, last, tick])
  const pts = useMemo(() => {
    if (!pb || !pb.slices) return []
    if (layer === 'pos') return (pb.slices[slice]?.points || []).map((p) => ({ ...p, color: side === 'T' ? '#e8b04b' : '#5c9ded', r: 2.2 }))
    if (layer === 'util') return pb.utility.flatMap((u) => u.points.map((p) => ({ ...p, color: UT[u.type]?.[1] || '#fff', r: 4 })))
    return [...pb.kills.map((k) => ({ ...k, color: '#51cf66', r: 4 })), ...pb.deaths.map((d) => ({ ...d, color: '#ff6b6b', r: 4 }))]
  }, [pb, slice, layer])
  return (
    <div>
      <div className="filters">
        <span className="muted" style={{ fontSize: '.82rem', fontWeight: 700 }}>{t('Map')}</span>
        {maps.map((m) => <button key={m} className={`pill ${m === map ? 'on' : ''}`} onClick={() => setMap(m)}>{mapName(m)}</button>)}
        <span className="seg" style={{ marginLeft: 10 }}>{['T', 'CT'].map((s) => <button key={s} className={side === s ? 'on' : ''} onClick={() => setSide(s)}>{s}</button>)}</span>
      </div>
      {!pb ? <Spinner /> : !pb.rounds ? <div className="card muted">{t('No rounds on this side yet')}</div> : <>
        <div className="stats">
          <div className="stat"><div className="l">{t('Rounds analysed')}</div><div className="v">{pb.rounds}</div><div className="d muted">{pb.matches} {t('matches')}</div></div>
          <div className="stat"><div className="l">{t('Predictability')}</div><div className="v" style={{ color: pb.predictability >= 55 ? 'var(--bad)' : pb.predictability >= 35 ? 'var(--mid)' : 'var(--good)' }}>{fmt(pb.predictability, 0)}<span style={{ fontSize: '1rem' }}>/100</span></div><div className="d muted">{t('predict_hint')}</div></div>
          <div className="stat"><div className="l">{t('Utility per round')}</div><div className="v">{fmt(pb.utility_per_round, 2)}</div><div className="d muted">{t('First utility at')} {fmt(pb.first_util_t)}s</div></div>
          <div className="stat"><div className="l">{t('Avg death time')}</div><div className="v">{fmt(pb.avg_death_t)}s</div></div>
          <div className="stat"><div className="l">{t('AWP rounds')}</div><div className="v">{pctf(pb.awp_round_pct)}</div></div>
        </div>
        <div className="card" style={{ marginBottom: 14 }}>
          <h3><Icon name="radar-sweep" color="var(--accent)" />{t('Scouting notes')}</h3>
          {pb.tells.map((x, i) => <div key={i} style={{ marginBottom: 6 }}>• {zh ? x.zh : x.en}</div>)}
        </div>
        <div className="card" style={{ marginBottom: 14 }}>
          <h3><Icon name="sands-of-time" color="var(--accent)" />{t('Typical round')}<span className="hint">{t('most common place at each moment')}</span></h3>
          <div className="typ">{pb.typical.map((x) => (
            <div key={x.t} className="st"><div style={{ fontWeight: 850 }}>{x.t}s</div><div style={{ fontWeight: 700, marginTop: 4 }}><Place map={map} place={x.place} raw={false} /></div>
              <div className="muted" style={{ fontSize: '.75rem' }}>{Math.round(x.share * 100)}%{x.second ? ` · ${t('or')} ${x.second}` : ''}</div>
              <div className="muted" style={{ fontSize: '.7rem' }}>{t('alive')} {Math.round(x.alive_pct * 100)}%</div></div>))}</div>
        </div>
        <div className="grid g2">
          <div className="card">
            <h3><Icon name="treasure-map" color="var(--accent)" />{t('Where at what time')}
              <span className="hint"><span className="seg">
                {[['pos', 'Positions'], ['util', 'Utility'], ['kd', 'Kills & deaths']].map(([k, l]) => <button key={k} className={layer === k ? 'on' : ''} onClick={() => setLayer(k)}>{t(l)}</button>)}
              </span></span></h3>
            {layer === 'pos' && <div className="slices" style={{ marginBottom: 10 }}>
              {pb.slices.map((s, i) => <button key={s.slice} className={slice === i ? 'on' : ''} onClick={() => setSlice(i)}>
                <div style={{ fontWeight: 800, fontSize: '.85rem' }}>{s.slice}</div>
                <div className="muted" style={{ fontSize: '.72rem' }}>{s.places[0] ? <><Place map={map} place={s.places[0].place} raw={false} /> {Math.round(s.places[0].share * 100)}%</> : '–'}</div></button>)}
            </div>}
            <MapCanvas map={map} points={pts} heat={layer === 'pos'} size={620} />
            {layer === 'util' && <div className="legend" style={{ marginTop: 8 }}>{Object.entries(UT).map(([k, [ic, c]]) => <span key={k}><Icon name={ic} size={14} color={c} />{t(k === 'he' ? 'HE' : k[0].toUpperCase() + k.slice(1))}</span>)}</div>}
            {layer === 'kd' && <div className="legend" style={{ marginTop: 8 }}><span style={{ color: '#51cf66' }}>● {t('Kills')}</span><span style={{ color: '#ff6b6b' }}>● {t('Deaths')}</span></div>}
          </div>
          <div>
            {layer === 'pos' && <div className="card" style={{ marginBottom: 14 }}>
              <h3>{pb.slices[slice]?.slice} · {t('where they are')}</h3>
              {(pb.slices[slice]?.places || []).map((p) => <div key={p.place} style={{ marginBottom: 8 }}><div className="row between" style={{ fontSize: '.86rem', marginBottom: 3 }}><span><Place map={map} place={p.place} /></span><span className="muted">{p.rounds} · {Math.round(p.share * 100)}%</span></div><Bar value={p.share} /></div>)}
            </div>}
            <div className="card" style={{ marginBottom: 14 }}>
              <h3><Icon name="backup" color="var(--blue)" />{t('Role')}</h3>
              <SortTable rows={pb.roles} rowKey={(r) => r.role} defaultSort="rounds"
                columns={[{ key: 'role', label: t('Role'), num: false, render: (r) => (zh ? r.label_zh : r.label) },
                  { key: 'rounds', label: t('Rounds'), render: (r) => `${r.rounds} (${Math.round(r.share * 100)}%)` },
                  { key: 'win_pct', label: t('Round win %'), render: (r) => pctf(r.win_pct) }]} />
            </div>
            <div className="card">
              <h3><Icon name="smoke-bomb" color="#ced4da" />{t('Utility habits')}</h3>
              <SortTable rows={pb.utility} rowKey={(r) => `${r.type}${r.x}${r.y}`} defaultSort="count" maxHeight={420}
                columns={[{ key: 'type', label: t('Type'), num: false, render: (r) => <Icon name={UT[r.type]?.[0]} size={18} color={UT[r.type]?.[1]} title={r.type} /> },
                  { key: 'place', label: t('Lands at'), num: false, render: (u) => <Place map={map} place={u.place} legend={t('util_marks_legend')} marks={(u.points || []).map((q) => ({ x: q.x, y: q.y, color: UT[u.type]?.[1] || '#fff', r: 3.4 }))} /> }, { key: 'throw_place', label: t('Thrown from'), num: false, render: (u) => <Place map={map} place={u.throw_place} /> },
                  { key: 'avg_t', label: t('Time'), render: (r) => `${fmt(r.avg_t)}s` }, { key: 'count', label: t('Times') },
                  { key: 'spread', label: t('Lineup'), title: t('lineup_note'), render: (r) => {
                    if (r.count < 2) return <span className="muted">{t('Once only')}</span>
                    const m = Math.round(r.spread * 0.0254)
                    return r.consistent ? <span className="good" data-tip={t('lineup_note')}>{t('Same spot every time')}</span> : r.spread < 200 ? <span data-tip={t('lineup_note')}>{t('Roughly the same', { m })}</span> : <span className="bad" data-tip={t('lineup_note')}>{t('Scattered', { m })}</span>
                  } }]} />
              <div className="muted cardnote" style={{ marginTop: 8 }}>{t('lineup_note')}</div>
            </div>
          </div>
        </div>
      </>}
    </div>
  )
}

import { lazy, Suspense, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import Place from './Place'
import SortTable from './SortTable'
import { fmt, LazyDetails, mapName, sideChip, Spinner } from './ui'

const LineupAtlas = lazy(() => import('./LineupAtlas'))

const GRADE_COLOR = { S: '#51cf66', A: '#94d82d', B: '#ffd43b', C: '#ff922b', D: '#ff6b6b' }
const UT_META = {
  flash: ['flash-grenade', '#f2b705', 'Flashbangs'],
  he: ['grenade', '#94d82d', 'HE Grenades'],
  molotov: ['molotov', '#e8590c', 'Molotovs'],
  smoke: ['smoke-bomb', '#ced4da', 'Smokes'],
}

function CmpRow({ label, me, lob, suffix = '', digits = 1, better = 'higher' }) {
  const t = useT()
  const good = me == null || lob == null || !better ? null : better === 'higher' ? me >= lob : me <= lob
  return (
    <div className="row between" style={{ padding: '5px 0', borderTop: '1px solid var(--line)', fontSize: '.86rem' }}>
      <span className="muted tipme">{label}</span>
      <span>
        <b style={{ color: good == null ? undefined : good ? 'var(--good)' : 'var(--bad)' }}>{fmt(me, digits)}{me == null ? '' : suffix}</b>
        {lob != null && <span className="muted" style={{ fontSize: '.78rem', marginLeft: 8 }}>{t('Lobby')} {fmt(lob, digits)}{suffix}</span>}
      </span>
    </div>
  )
}

function ThrowList({ title, icon, color, rows, empty }) {
  const t = useT()
  return (
    <div className="card">
      <h3><Icon name={icon} color={color} />{title}</h3>
      {!rows?.length ? <div className="muted">{empty}</div> : (
        <SortTable rows={rows} rowKey={(r, i) => `${r.match_id}-${r.round}-${r.t}-${i}`} maxHeight={340}
          columns={[
            { key: 'type', label: t('Type'), num: false, render: (r) => <Icon name={UT_META[r.type]?.[0] || 'smoke-bomb'} size={16} color={UT_META[r.type]?.[1]} /> },
            { key: 'place', label: t('Lands at'), num: false, render: (r) => <Place map={r.map} place={r.place} raw={false} /> },
            { key: 'side', label: t('Side'), num: false, render: (r) => sideChip(r.side) },
            { key: 'effect', label: t('Impact'), num: false, sortable: false, render: (r) => {
              const parts = []
              if (r.enemies_blinded > 0) parts.push(`${r.enemies_blinded} ${t('enemies')} (${fmt(r.enemy_blind_s, 1)}s)`)
              if (r.flash_assists > 0) parts.push(`${r.flash_assists} ${t('assists')}`)
              if (r.enemy_dmg > 0) parts.push(`${r.enemy_dmg} dmg`)
              if (r.kills > 0) parts.push(`${r.kills}K`)
              if (r.team_blind_s >= 1.5) parts.push(<span key="tb" className="bad">{t('Teamflash')} {fmt(r.team_blind_s, 1)}s</span>)
              if (r.team_dmg >= 15) parts.push(<span key="td" className="bad">{t('Team dmg')} {r.team_dmg}</span>)
              if (!parts.length && r.wasted) parts.push(<span key="w" className="muted">{t('No enemy impact')}</span>)
              return <span style={{ fontSize: '.8rem' }}>{parts.reduce((acc, x, idx) => idx ? [...acc, ' · ', x] : [x], [])}</span>
            } },
            { key: 'round', label: t('Replay'), num: false, sortable: false, render: (r) => (
              <Link to={`/match/${r.match_id}?round=${r.round}&t=${r.t}`} style={{ color: 'var(--accent2)' }}>
                {mapName(r.map)} R{r.round} {fmt(r.t, 0)}s
              </Link>
            ) },
          ]} />
      )}
    </div>
  )
}

export default function UtilityPanel({ sid, maps, last, tick, openSection }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const [u, setU] = useState(() => (sid ? api.utility.peek(sid, maps, last) : null))
  useEffect(() => {
    if (!sid) return
    const cached = api.utility.peek(sid, maps, last)
    if (cached) setU(cached)
    else setU(null)
    api.utility(sid, maps, last).then(setU).catch(() => setU({ total: 0 }))
  }, [sid, maps, last, tick])
  if (!u) return <Spinner />
  if (!u.total) return <div className="card muted">{t('Not enough utility data yet')}</div>

  const L = u.lobby || {}, bt = u.by_type || {}, lbt = L.by_type || {}
  return (
    <div>
      <div className="card" style={{ marginBottom: 14 }}>
        <div className="row wrap between" style={{ gap: 16 }}>
          <div className="row" style={{ gap: 16 }}>
            <div className="badge" style={{ background: GRADE_COLOR[u.grade] || '#5c9ded', fontSize: '2rem', minWidth: 64, height: 64 }}>
              {u.grade || '–'}
            </div>
            <div>
              <div className="muted" style={{ fontSize: '.78rem', fontWeight: 700 }}>{t('Utility grade')}</div>
              <div style={{ fontSize: '1.5rem', fontWeight: 800 }}>
                {u.score}/100
                {L.score != null && <span className="muted" style={{ fontSize: '.9rem', fontWeight: 600, marginLeft: 10 }}>{t('Lobby average')}: {L.score}/100 ({L.grade})</span>}
              </div>
              <div className="muted" style={{ fontSize: '.82rem' }}>{u.total} {t('grenades')} · {u.matches} {t('matches')}</div>
            </div>
          </div>
          <div className="stats" style={{ margin: 0, flex: 1, minWidth: 320 }}>
            <div className="stat"><div className="l">{t('On-time %')}</div><div className="v">{fmt(u.on_time_pct)}%</div>{L.on_time_pct != null && <div className="d muted">{t('Lobby')} {fmt(L.on_time_pct)}%</div>}</div>
            <div className="stat"><div className="l">{t('Wasted %')}</div><div className="v" style={{ color: u.wasted_pct <= (L.wasted_pct ?? 999) ? 'var(--good)' : 'var(--bad)' }}>{fmt(u.wasted_pct)}%</div>{L.wasted_pct != null && <div className="d muted">{t('Lobby')} {fmt(L.wasted_pct)}%</div>}</div>
            <div className="stat"><div className="l">{t('Nade dmg / round')}</div><div className="v">{fmt(u.dmg_per_round)}</div>{L.dmg_per_round != null && <div className="d muted">{t('Lobby')} {fmt(L.dmg_per_round)}</div>}</div>
            <div className="stat"><div className="l">{t('Utility per round')}</div><div className="v">{fmt(u.per_round, 2)}</div>{L.per_round != null && <div className="d muted">{t('Lobby')} {fmt(L.per_round, 2)}</div>}</div>
          </div>
        </div>
      </div>

      {u.takeaways?.length > 0 && (
        <div className="card" style={{ marginBottom: 14 }}>
          <h3><Icon name="target-arrows" color="var(--accent)" />{t('What stands out')}</h3>
          {u.takeaways.map((k, i) => (
            <div key={i} className="ins" style={{ borderLeft: `3px solid ${k.good ? 'var(--good)' : 'var(--bad)'}` }}>
              <div>{zh ? k.zh : k.en}</div>
            </div>
          ))}
        </div>
      )}

      <div className="grid g2" style={{ marginBottom: 14 }}>
        {bt.flash && (
          <div className="card">
            <h3><Icon name={UT_META.flash[0]} color={UT_META.flash[1]} />{t('Flashbangs')}<span className="hint">{bt.flash.count} {t('thrown')}</span></h3>
            <CmpRow label={t('Enemy blind / flash')} me={bt.flash.enemy_blind_s_per_flash} lob={lbt.flash?.enemy_blind_s_per_flash} suffix="s" digits={2} />
            <CmpRow label={t('Enemies blinded / flash')} me={bt.flash.enemies_per_flash} lob={lbt.flash?.enemies_per_flash} digits={2} />
            <CmpRow label={t('Flash assists')} me={bt.flash.flash_assists} lob={null} digits={0} />
            <CmpRow label={t('Team blind / flash')} me={bt.flash.team_blind_s_per_flash} lob={lbt.flash?.team_blind_s_per_flash} suffix="s" digits={2} better="lower" />
            <CmpRow label={t('Effective %')} me={bt.flash.effective_pct} lob={lbt.flash?.effective_pct} suffix="%" />
          </div>
        )}
        {bt.he && (
          <div className="card">
            <h3><Icon name={UT_META.he[0]} color={UT_META.he[1]} />{t('HE Grenades')}<span className="hint">{bt.he.count} {t('thrown')}</span></h3>
            <CmpRow label={t('Damage / HE')} me={bt.he.dmg_per_nade} lob={lbt.he?.dmg_per_nade} />
            <CmpRow label={t('Total enemy dmg')} me={bt.he.enemy_dmg} lob={null} digits={0} />
            <CmpRow label={t('Kills')} me={bt.he.kills} lob={null} digits={0} />
            <CmpRow label={t('Effective %')} me={bt.he.effective_pct} lob={lbt.he?.effective_pct} suffix="%" />
            <CmpRow label={t('Wasted %')} me={bt.he.wasted_pct} lob={lbt.he?.wasted_pct} suffix="%" better="lower" />
          </div>
        )}
        {bt.molotov && (
          <div className="card">
            <h3><Icon name={UT_META.molotov[0]} color={UT_META.molotov[1]} />{t('Molotovs')}<span className="hint">{bt.molotov.count} {t('thrown')}</span></h3>
            <CmpRow label={t('Damage / molotov')} me={bt.molotov.dmg_per_nade} lob={lbt.molotov?.dmg_per_nade} />
            <CmpRow label={t('Total enemy dmg')} me={bt.molotov.enemy_dmg} lob={null} digits={0} />
            <CmpRow label={t('Avg burn duration')} me={bt.molotov.avg_duration_s} lob={lbt.molotov?.avg_duration_s} suffix="s" />
            <CmpRow label={t('Effective %')} me={bt.molotov.effective_pct} lob={lbt.molotov?.effective_pct} suffix="%" />
            <CmpRow label={t('Wasted %')} me={bt.molotov.wasted_pct} lob={lbt.molotov?.wasted_pct} suffix="%" better="lower" />
          </div>
        )}
        {bt.smoke && (
          <div className="card">
            <h3><Icon name={UT_META.smoke[0]} color={UT_META.smoke[1]} />{t('Smokes')}<span className="hint">{bt.smoke.count} {t('thrown')}</span></h3>
            <CmpRow label={t('On-time %')} me={bt.smoke.on_time_pct} lob={lbt.smoke?.on_time_pct} suffix="%" />
            <CmpRow label={t('Avg duration')} me={bt.smoke.avg_duration_s} lob={lbt.smoke?.avg_duration_s} suffix="s" />
            <CmpRow label={t('Wasted %')} me={bt.smoke.wasted_pct} lob={lbt.smoke?.wasted_pct} suffix="%" better="lower" />
          </div>
        )}
      </div>

      <div className="grid g2">
        <ThrowList title={t('Top impactful grenades')} icon="trophy-cup" color="var(--good)" rows={u.top_throws} empty={t('Nothing flagged')} />
        <ThrowList title={t('Wasted or team-flash throws')} icon="dead-head" color="var(--bad)" rows={u.worst_throws} empty={t('Nothing flagged')} />
      </div>

      <LazyDetails open={openSection === 'atlas'} style={{ marginTop: 14 }}
        summary={<><Icon name="treasure-map" color="var(--accent)" style={{ marginRight: 8 }} />{t('Interactive Grenade Lineup Atlas')}{(u.trajectories || []).length > 0 && <span className="muted" style={{ fontSize: '.78rem', marginLeft: 8 }}>({u.trajectories.length})</span>}</>}>
        <Suspense fallback={<Spinner />}>
          <LineupAtlas trajectories={u.trajectories || []} />
        </Suspense>
      </LazyDetails>
    </div>
  )
}

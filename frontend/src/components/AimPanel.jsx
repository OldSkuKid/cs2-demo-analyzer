import { useState } from 'react'
import { Bar as RBar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import SortTable from './SortTable'
import { Bar, fmt, LazyDetails, weaponName, fmt0 } from './ui'

const W = 70, H = 84   // game units shown around the target (x: -70..70, y: 0..84)
const tip = { contentStyle: { background: '#121925', border: '1px solid #222c3f', borderRadius: 10 }, labelStyle: { color: '#e8ebf2' } }

// Body silhouette in game units (standing player, feet at 0, eyes at 64)
function Body() {
  const k = 3
  return (
    <g fill="rgba(140,160,200,.16)" stroke="rgba(160,180,220,.45)" strokeWidth="0.5">
      <circle cx="0" cy={-64} r="5.2" />
      <rect x="-3" y={-59} width="6" height="4" />
      <path d={`M-9,-55 L9,-55 L10,-34 L7,-30 L-7,-30 L-10,-34 Z`} />
      <path d="M-9,-55 L-14,-36 L-12,-34 L-8,-48 Z M9,-55 L14,-36 L12,-34 L8,-48 Z" />
      <path d="M-7,-30 L-1,-30 L-2,0 L-7,0 Z M1,-30 L7,-30 L7,0 L2,0 Z" />
      <line x1={-W} x2={W} y1={-64} y2={-64} stroke="rgba(255,212,59,.35)" strokeDasharray="2 2" strokeWidth={0.4 * k / 3} />
    </g>
  )
}
// one colour per hit area, shared by the scatter plot and the "where your hits land" bars
export const HG_COLOR = { head: '#4dabf7', neck: '#51cf66', chest: '#51cf66', stomach: '#51cf66', miss: '#ff6b6b', limb: '#8ce99a' }
const hgColor = (g) => HG_COLOR[g] || HG_COLOR.limb
function Placement({ pts, spray }) {
  const t = useT()
  const inside = (p) => Math.abs(p.h_off) < W && p.v_off > 0 && p.v_off < H
  const shown = pts.filter(inside)
  // misses first, then body hits, head hits last so they stay visible on top
  const rank = (p) => (!p.hit ? 0 : p.hitgroup === 'head' ? 2 : 1)
  const sorted = [...shown].sort((a, b) => rank(a) - rank(b))
  return (
    <svg viewBox={`${-W} ${-H} ${2 * W} ${H + 4}`} style={{ width: '100%', maxWidth: 420, background: '#0b1019', borderRadius: 14, border: '1px solid var(--line)' }}>
      <Body />
      {sorted.map((p, i) => {
        const c = p.hit ? hgColor(p.hitgroup) : HG_COLOR.miss
        const head = p.hit && p.hitgroup === 'head'
        return <circle key={i} cx={p.h_off} cy={-p.v_off} r={(spray ? 0.9 : 1.3) * (head ? 1.4 : 1)} fill={c} fillOpacity={head ? 0.95 : spray ? 0.5 : 0.75} />
      })}
      <text x={W - 2} y={-64 - 1.5} fontSize="3.4" fill="#ffd43b" textAnchor="end">{t('Head height')}</text>
      {pts.length > shown.length && <text x={-W + 2} y={-H + 5} fontSize="3.4" fill="#8b95a8">{t('off_frame', { n: pts.length - shown.length })}</text>}
    </svg>
  )
}

// Reference levels of a solid player, used on the all-matches page (approximate, from our own lobby data + common coaching targets)
const REF_ALL = { first_bullet_height: 60, head_level_pct: 45, first_bullet_hit_pct: 30, accuracy: 25, hs_hit_share: 20,
  first_moving_pct: 20, spray_moving_pct: 15, crouch_spray_pct: 20, first_airborne_pct: 1, ttd_ms_median: 450, pre_aim_deg_median: 8 }
// targets differ per weapon: AWP aims at the chest (one shot), SMGs are fine to shoot while moving
export const REF = {
  all: REF_ALL, rifle: REF_ALL,
  sniper: { first_bullet_height: 50, first_bullet_hit_pct: 45, accuracy: 40, first_moving_pct: 10, first_airborne_pct: 0.5, ttd_ms_median: 380, pre_aim_deg_median: 6 },
  pistol: { first_bullet_height: 60, head_level_pct: 40, first_bullet_hit_pct: 25, accuracy: 22, hs_hit_share: 25, first_moving_pct: 25, first_airborne_pct: 2, ttd_ms_median: 480, pre_aim_deg_median: 10 },
  smg: { first_bullet_height: 55, head_level_pct: 30, first_bullet_hit_pct: 30, accuracy: 28, first_moving_pct: 45, spray_moving_pct: 40, first_airborne_pct: 2, ttd_ms_median: 480, pre_aim_deg_median: 10 },
  shotgun: { first_moving_pct: 50 },
}
const CLASS_NOTE = { sniper: 'note_sniper', smg: 'note_smg', pistol: 'note_pistol', shotgun: 'note_smg' }

const HG_ZH = { head: '頭', neck: '脖子', chest: '胸', stomach: '腹', left_arm: '左手', right_arm: '右手', left_leg: '左腳', right_leg: '右腳', generic: '其他' }
const WC_ZH = { rifle: '步槍', pistol: '手槍', smg: '衝鋒槍', sniper: '狙擊槍', shotgun: '霰彈槍', other: '其他' }

function Cmp({ label, me, lobby, recent, better = 'lower', suffix = '%', hint, refMode }) {
  const t = useT()
  const good = me == null || lobby == null || !better ? null : better === 'lower' ? me <= lobby : me >= lobby
  const diff = me != null && lobby != null ? me - lobby : null
  const tipText = [lobby != null ? t(refMode ? 'ref_tip' : 'lobby_tip') : '', better ? t(better === 'lower' ? 'Lower is better' : 'Higher is better') : ''].filter(Boolean).join(' · ')
  return (
    <div className="stat" title={tipText}>
      <div className="l">{label}{better && <span style={{ marginLeft: 6, opacity: .6 }}>{better === 'lower' ? '↓' : '↑'}</span>}</div>
      <div className="v" style={{ color: good == null ? undefined : good ? 'var(--good)' : 'var(--bad)' }}>{fmt(me)}{me == null ? '' : suffix}</div>
      {lobby != null && <div className="d"><span className="muted">{t(refMode ? 'Target' : 'Lobby average')} {fmt(lobby)}{suffix}</span>
        {diff != null && Math.abs(diff) >= 0.05 && <span style={{ marginLeft: 6, color: good == null ? 'var(--muted)' : good ? 'var(--good)' : 'var(--bad)' }}>{diff > 0 ? '▲' : '▼'}{fmt(Math.abs(diff))}</span>}</div>}
      {recent != null && <div className="d muted">{t('Last 10')}: {fmt(recent)}{suffix}</div>}
      {hint && <div className="d muted" style={{ fontWeight: 500 }}>{hint}</div>}
    </div>
  )
}

export default function AimPanel({ aim: full, overall, openSection }) {
  const t = useT(), lang = useLang()
  const [mode, setMode] = useState('first')
  const [wc, setWc] = useState(null)
  const [driftIdx, setDriftIdx] = useState(0)
  if (!full || !full.engagements) return <div className="empty">{t('Not enough shooting data yet')}</div>
  const classes = full.classes || {}
  const main = (full.weapon_mix || []).filter((w) => classes[w.wclass]).sort((a, b) => b.fights - a.fights)
  const sel = wc && classes[wc] ? wc : wc === 'all' ? 'all' : (main.find((w) => w.wclass !== 'sniper' || full.weapon_role === 'awper')?.wclass || 'all')
  const zh = lang === 'zh'
  const aim = sel === 'all' ? full : { ...classes[sel], jumps_per_round: full.jumps_per_round }
  const L = overall ? REF[sel] || {} : aim.lobby || {}
  const R = overall ? aim.recent || {} : {}
  const roleLbl = { awper: 'AWPer', hybrid: 'Rifle + some AWP', rifler: 'Rifler' }[full.weapon_role]
  const hg = aim.hitgroups || []
  return (
    <div>
      <div className="filters">
        <span className="muted" style={{ fontSize: '.82rem', fontWeight: 700 }}>{t('Weapon')}</span>
        {main.map((w) => <button key={w.wclass} className={`pill ${sel === w.wclass ? 'on' : ''}`} onClick={() => setWc(w.wclass)}>{zh ? WC_ZH[w.wclass] || w.wclass : w.wclass} <span className="muted">{Math.round(w.share * 100)}%</span></button>)}
        <button className={`pill ${sel === 'all' ? 'on' : ''}`} onClick={() => setWc('all')}>{t('All weapons')}</button>
        {roleLbl && <span className="chip" style={{ marginLeft: 'auto' }}>{t(roleLbl)}</span>}
      </div>
      {CLASS_NOTE[sel] && <div className="muted" style={{ fontSize: '.8rem', marginBottom: 6 }}>{t(CLASS_NOTE[sel])}</div>}
      <div className="muted" style={{ fontSize: '.8rem', marginBottom: 10 }}>{t(overall ? 'aim_legend_overall' : 'aim_legend')}</div>
      <div className="stats aim7">
        <Cmp refMode={overall} recent={R.first_bullet_height} label={t('First bullet height')} me={aim.first_bullet_height} lobby={L.first_bullet_height} better="higher" suffix=""
          hint={t('Head ≈ 64, chest ≈ 46')} />
        <Cmp refMode={overall} recent={R.head_level_pct} label={t('First bullets at head height')} me={aim.head_level_pct} lobby={L.head_level_pct} better="higher" />
        <Cmp refMode={overall} recent={R.first_bullet_hit_pct} label={t('First-bullet hit rate')} me={aim.first_bullet_hit_pct ?? null} lobby={L.first_bullet_hit_pct} better="higher" />
        <Cmp refMode={overall} recent={R.accuracy} label={t('Accuracy (aimed bullets)')} me={aim.accuracy} lobby={L.accuracy} better="higher" />
        <Cmp refMode={overall} recent={R.hs_hit_share} label={t('Head share of hits')} me={aim.hs_hit_share} lobby={L.hs_hit_share} better="higher" />
        <Cmp refMode={overall} recent={R.ttd_ms_median} label={t('Time to damage (median)')} me={aim.ttd_ms_median} lobby={L.ttd_ms_median} better="lower" suffix=" ms" />
        <Cmp refMode={overall} recent={R.pre_aim_deg_median} label={t('Pre-aim error (median)')} me={aim.pre_aim_deg_median} lobby={L.pre_aim_deg_median} better="lower" suffix="°" />
      </div>

      <div className="grid g2">
        <div className="card">
          <h3><Icon name="crosshair" color="var(--accent)" />{t('Crosshair at the shot')}
            <span className="hint">
              <span className="seg">
                <button className={mode === 'first' ? 'on' : ''} onClick={() => setMode('first')}>{t('First bullet')}</button>
                <button className={mode === 'spray' ? 'on' : ''} onClick={() => setMode('spray')}>{t('Spray')}</button>
              </span>
            </span>
          </h3>
          <div className="row" style={{ alignItems: 'flex-start', gap: 18 }}>
            <Placement pts={mode === 'first' ? aim.placement_first || [] : aim.placement_spray || []} spray={mode === 'spray'} />
          </div>
          <div className="legend" style={{ marginTop: 10 }}>
            <span><i style={{ width: 9, height: 9, borderRadius: 9, background: HG_COLOR.head }} />{t('Head hit')}</span>
            <span><i style={{ width: 9, height: 9, borderRadius: 9, background: HG_COLOR.chest }} />{t('Body hit')}</span>
            <span><i style={{ width: 9, height: 9, borderRadius: 9, background: HG_COLOR.limb }} />{t('Arm / leg hit')}</span>
            <span><i style={{ width: 9, height: 9, borderRadius: 9, background: '#ff6b6b' }} />{t('Miss')}</span>
          </div>
          <div className="muted" style={{ fontSize: '.8rem' }}>{t('placement_note')}</div>
        </div>
        <div className="card">
          <h3><Icon name="headshot" color="#ffd43b" />{t('Where your hits land')}</h3>
          {hg.map((g) => (
            <div key={g.group} style={{ marginBottom: 9 }}>
              <div className="row between" style={{ fontSize: '.85rem', marginBottom: 4 }}>
                <span>{zh ? HG_ZH[g.group] || t('Other') : g.group.replace('_', ' ')}</span>
                <span className="muted">{g.hits} · {Math.round(g.share * 100)}%</span>
              </div>
              <Bar value={g.share} color={hgColor(g.group)} />
            </div>
          ))}
          <h3 style={{ marginTop: 18 }}><Icon name="bullets" color="#adb5bd" />{t('Accuracy by bullet number')}</h3>
          <ResponsiveContainer width="100%" height={150}>
            <BarChart data={aim.accuracy_by_bullet || []}>
              <XAxis dataKey="bucket" stroke="#8b95a8" fontSize={12} />
              <YAxis stroke="#8b95a8" fontSize={12} unit="%" width={40} />
              <Tooltip {...tip} formatter={(v) => `${v}%`} />
              <RBar dataKey="hit_pct" name={t('Hit %')} radius={[6, 6, 0, 0]}>
                {(aim.accuracy_by_bullet || []).map((d, i) => <Cell key={i} fill={i === 0 ? '#ff8a3d' : '#5c9ded'} />)}
              </RBar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="section"><Icon name="target-arrows" color="var(--accent)" />{t('How many shots until you hit')}</div>
      <div className="grid g32">
        <div className="card">
          <SortTable rows={aim.by_weapon || []} rowKey={(w) => w.wclass} defaultSort="engagements"
            columns={[{ key: 'wclass', label: t('Weapon'), num: false, render: (w) => (zh ? WC_ZH[w.wclass] || w.wclass : w.wclass) },
              { key: 'engagements', label: t('Fights') }, { key: 'hit_any_pct', label: t('Landed a hit'), render: (w) => `${fmt0(w.hit_any_pct)}%` },
              { key: 'first_bullet_hit_pct', label: t('1st bullet hit'), render: (w) => `${fmt0(w.first_bullet_hit_pct)}%` },
              { key: 'shots_to_first_hit', label: t('Shots to 1st hit'), render: (w) => fmt(w.shots_to_first_hit, 2) },
              { key: 'shots_to_kill', label: t('Shots to kill'), render: (w) => fmt(w.shots_to_kill, 2) },
              { key: 'hs_kill_pct', label: t('HS kills'), render: (w) => (w.hs_kill_pct == null ? '–' : `${fmt0(w.hs_kill_pct)}%`) }]} />
          <div className="muted" style={{ fontSize: '.8rem', marginTop: 8 }}>{t('fights_note', { n: aim.no_hit_engagements })}</div>
        </div>
        <div className="card">
          <h3>{t('Bullet that landed first')}</h3>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={aim.first_hit_hist || []}>
              <XAxis dataKey="n" stroke="#8b95a8" fontSize={12} />
              <YAxis stroke="#8b95a8" fontSize={12} width={30} allowDecimals={false} />
              <Tooltip {...tip} />
              <RBar dataKey="count" name={t('Fights')} fill="#ff8a3d" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {((aim.ttd_hist?.length > 0) || (aim.pre_aim_hist?.length > 0)) && (
        <div className="grid g2" style={{ marginTop: 14 }}>
          {aim.ttd_hist?.length > 0 && (
            <div className="card">
              <h3><Icon name="stopwatch" color="var(--accent)" />{t('Time to damage distribution')}</h3>
              <ResponsiveContainer width="100%" height={190}>
                <BarChart data={aim.ttd_hist}>
                  <XAxis dataKey="bucket" stroke="#8b95a8" fontSize={11} />
                  <YAxis stroke="#8b95a8" fontSize={12} width={30} allowDecimals={false} />
                  <Tooltip {...tip} />
                  <RBar dataKey="count" name={t('Fights')} radius={[6, 6, 0, 0]}>
                    {aim.ttd_hist.map((d, i) => <Cell key={i} fill={i <= 1 ? '#51cf66' : i === 2 ? '#ffd43b' : '#ff6b6b'} />)}
                  </RBar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          {aim.pre_aim_hist?.length > 0 && (
            <div className="card">
              <h3><Icon name="target-arrows" color="var(--blue)" />{t('Pre-aim error distribution')}</h3>
              <ResponsiveContainer width="100%" height={190}>
                <BarChart data={aim.pre_aim_hist}>
                  <XAxis dataKey="bucket" stroke="#8b95a8" fontSize={11} />
                  <YAxis stroke="#8b95a8" fontSize={12} width={30} allowDecimals={false} />
                  <Tooltip {...tip} />
                  <RBar dataKey="count" name={t('Fights')} radius={[6, 6, 0, 0]}>
                    {aim.pre_aim_hist.map((d, i) => <Cell key={i} fill={i <= 1 ? '#51cf66' : i === 2 ? '#ffd43b' : '#ff6b6b'} />)}
                  </RBar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      )}

      <div className="section"><Icon name="person" color="var(--blue)" />{t('Movement')}</div>
      <div className="stats">
        <Cmp refMode={overall} recent={R.first_moving_pct} label={t('First shot while moving')} me={aim.first_moving_pct} lobby={L.first_moving_pct} />
        <Cmp refMode={overall} recent={R.spray_moving_pct} label={t('Strafing during spray')} me={aim.spray_moving_pct} lobby={L.spray_moving_pct} />
        <Cmp refMode={overall} recent={R.crouch_spray_pct} label={t('Crouch during spray')} me={aim.crouch_spray_pct} lobby={L.crouch_spray_pct} />
        <Cmp refMode={overall} recent={R.stop_ms_median} label={t('Stop → shot (median)')} me={aim.stop_ms_median} lobby={L.stop_ms_median} better={null} suffix=" ms" hint={t('Good counter-strafe: 100-200 ms')} />
        <Cmp refMode={overall} recent={R.first_airborne_pct} label={t('Jump shots')} me={aim.first_airborne_pct} lobby={L.first_airborne_pct} />
        <Cmp refMode={overall} recent={R.jumps_per_round} label={t('Jumps per round')} me={aim.jumps_per_round} lobby={L.jumps_per_round} suffix="" />
      </div>
      <div className="grid g32">
        <div className="card">
          <h3>{t('How you peek')}<span className="hint">{t('per fight')}</span></h3>
          <SortTable rows={(aim.peeks || []).filter((p) => p.count)} rowKey={(p) => p.key} defaultSort="share"
            columns={[{ key: 'label', label: t('Peek'), num: false, render: (p) => (zh ? p.label_zh : p.label) },
              { key: 'share', label: t('Share'), render: (p) => <div className="row" style={{ justifyContent: 'flex-end' }}><div style={{ width: 70 }}><Bar value={p.share} color={p.key === 'moving' ? '#ff6b6b' : '#5c9ded'} /></div>{Math.round(p.share * 100)}%</div> },
              { key: 'first_hit_pct', label: t('1st bullet hit'), render: (p) => `${fmt0(p.first_hit_pct)}%` },
              { key: 'kill_pct', label: t('Won the fight'), render: (p) => `${fmt0(p.kill_pct)}%` }]} />
        </div>
        <div className="card">
          <h3>{t('Time from stop to first shot')}</h3>
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={aim.stop_ms_hist || []}>
              <XAxis dataKey="bucket" stroke="#8b95a8" fontSize={11} />
              <YAxis stroke="#8b95a8" fontSize={12} width={30} allowDecimals={false} />
              <Tooltip {...tip} />
              <RBar dataKey="count" name={t('Fights')} radius={[6, 6, 0, 0]}>
                {(aim.stop_ms_hist || []).map((d, i) => <Cell key={i} fill={i === 1 || i === 2 ? '#51cf66' : i === 0 ? '#ffd43b' : '#ff922b'} />)}
              </RBar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      <LazyDetails open={openSection === 'recoil'} style={{ marginTop: 14 }}
        summary={<><Icon name="bullets" color="var(--accent)" style={{ marginRight: 8 }} />{t('Per-Weapon Spray Recoil Drift (Bullets 1–10)')}{(full.recoil_drift || []).length > 0 && <span className="muted" style={{ fontSize: '.78rem', marginLeft: 8 }}>({full.recoil_drift.length} {t('weapons')})</span>}</>}>
        {!(full.recoil_drift || []).length ? (
          <div className="muted" style={{ marginTop: 10, fontSize: '.84rem' }}>{t('Spray at least 15 bullets on an automatic weapon to chart your median recoil path.')}</div>
        ) : (() => {
          const drifts = full.recoil_drift
          const d = drifts[Math.min(driftIdx, drifts.length - 1)]
          const pts = d.points || []
          const poly = pts.map((p) => `${p.h_off},${-p.v_off}`).join(' ')
          const msg = zh ? d.summary_zh : d.summary_en
          return (
            <div style={{ marginTop: 12 }}>
              <div className="filters" style={{ marginBottom: 10 }}>
                {drifts.map((x, i) => (
                  <button key={x.weapon} className={`pill ${i === Math.min(driftIdx, drifts.length - 1) ? 'on' : ''}`} onClick={() => setDriftIdx(i)}>
                    {weaponName(x.weapon)} <span className="muted">({x.bullets})</span>
                  </button>
                ))}
              </div>
              {msg && <div className="ins" style={{ borderLeft: '3px solid var(--accent)', marginBottom: 12 }}>{msg}</div>}
              <div className="grid g2" style={{ alignItems: 'start' }}>
                <div style={{ textAlign: 'center' }}>
                  <svg viewBox="-42 -82 84 86" style={{ width: '100%', maxWidth: 340, background: '#0b1019', borderRadius: 14, border: '1px solid var(--line)' }}>
                    <Body />
                    <line x1="0" y1="-80" x2="0" y2="2" stroke="rgba(139,149,168,.2)" strokeDasharray="2 2" strokeWidth="0.4" />
                    {pts.length > 1 && <polyline fill="none" stroke="rgba(255,138,61,.7)" strokeWidth="0.9" points={poly} />}
                    {pts.map((p) => {
                      const col = p.hit_pct >= 30 ? '#51cf66' : p.hit_pct >= 15 ? '#ffd43b' : '#ff6b6b'
                      return (
                        <g key={p.idx}>
                          <circle cx={p.h_off} cy={-p.v_off} r="2.2" fill={col} stroke="#0b1019" strokeWidth="0.45" />
                          <text x={p.h_off} y={-p.v_off + 0.9} fontSize="2.3" fontWeight="700" fill="#0b1019" textAnchor="middle">{p.idx}</text>
                        </g>
                      )
                    })}
                  </svg>
                  <div className="legend" style={{ marginTop: 6, justifyContent: 'center' }}>
                    <span><i style={{ width: 8, height: 8, borderRadius: 8, background: '#51cf66' }} />≥30% hit</span>
                    <span><i style={{ width: 8, height: 8, borderRadius: 8, background: '#ffd43b' }} />15–29%</span>
                    <span><i style={{ width: 8, height: 8, borderRadius: 8, background: '#ff6b6b' }} />&lt;15%</span>
                  </div>
                </div>
                <table className="tb">
                  <thead><tr><th>#</th><th>{t('Height')}</th><th>{t('Horiz')}</th><th>{t('Hit %')}</th><th>n</th></tr></thead>
                  <tbody>
                    {pts.map((p) => (
                      <tr key={p.idx}>
                        <td><b>{p.idx}</b></td>
                        <td>{fmt(p.v_off)}</td>
                        <td>{p.h_off >= 0 ? `+${fmt(p.h_off)}` : fmt(p.h_off)}</td>
                        <td className={p.hit_pct >= 28 ? 'good' : p.hit_pct < 15 ? 'bad' : ''}>{fmt(p.hit_pct)}%</td>
                        <td className="muted">{p.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )
        })()}
      </LazyDetails>
    </div>
  )
}

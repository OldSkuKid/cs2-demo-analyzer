import { lazy, Suspense, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import { fmt, mapName, Spinner } from './ui'

const MiniReplayModal = lazy(() => import('./MiniReplayModal'))

const PILLAR_ROUTE = {
  aim: ['mech', 'aim'],
  positioning: ['mech', 'die'],
  utility: ['tactics', 'util'],
  opening: ['mech', 'fights'],
  clutch: ['rating', 'eco'],
}

export default function CoachHub({ sid, maps, last, tick, onNavigate, onOpenAI, ov, rat: ratProp }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const [c, setC] = useState(() => (sid ? api.coach.peek(sid, maps, last) : null))
  const [openFix, setOpenFix] = useState(0)
  const [copied, setCopied] = useState(false)
  const [clipModal, setClipModal] = useState(null)

  const load = () => {
    if (!sid) return
    api.coach(sid, maps, last).then(setC).catch(() => setC({ matches: 0 }))
  }
  useEffect(() => {
    if (!sid) return
    const cached = api.coach.peek(sid, maps, last)
    if (cached) setC(cached)
    else setC(null)
    load()
  }, [sid, maps, last, tick])

  if (!c) return <Spinner />
  if (!c.matches) return <div className="card muted">{t('No matches yet')}</div>

  const rat = c.ratings || {}
  const activeM = (c.missions || []).find((m) => m.status === 'active')
  const fixes = c.roi_fixes || []
  const wvl = c.win_vs_loss || {}
  const mt = c.mental || {}

  const lockMission = (fx) => {
    api.createMission(sid, {
      metric_key: fx.metric_key,
      title: fx.title,
      title_zh: fx.title_zh,
      baseline_val: fx.current_val,
      target_val: fx.target_val,
      direction: fx.direction || 'lower',
      unit: fx.unit || '%',
      target_matches: 5,
    }).then(() => load())
  }

  const updateMission = (id, status) => {
    api.updateMission(id, status).then(() => load())
  }

  const quickCopyDossier = () => {
    api.dossier(sid, maps, last, lang).then((d) => {
      navigator.clipboard?.writeText(d.markdown || '')
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    })
  }

  return (
    <div style={{ display: 'grid', gap: 16 }}>
      {/* 1. 5-Pillar clickable profile strip */}
      <div className="pillars">
        {(rat.pillars || []).map((p) => {
          // compare the rounded numbers shown on screen, so 47 vs 58 reads -11, not -10
          const d = Math.round(p.you) - Math.round(p.lobby)
          const [v, sub] = PILLAR_ROUTE[p.key] || ['coach', '']
          return (
            <button key={p.key} className="pillar" onClick={() => onNavigate(v, sub)} title={t('Click to inspect details')}>
              <div className="row between" style={{ marginBottom: 6 }}>
                <span className="muted" style={{ fontSize: '.76rem', fontWeight: 700 }}>{zh ? p.label_zh : p.label}</span>
                <b style={{ fontSize: '1.15rem', color: d >= 3 ? 'var(--good)' : d <= -4 ? 'var(--bad)' : 'var(--text)' }}>{Math.round(p.you)}</b>
              </div>
              <div className="bar"><div style={{ width: `${p.you}%`, background: d >= 3 ? '#51cf66' : d <= -4 ? '#ff6b6b' : '#5c9ded' }} /></div>
              <div className="muted" style={{ fontSize: '.7rem', marginTop: 5 }}>
                {t('Lobby')} {Math.round(p.lobby)} ({d >= 0 ? '+' : ''}{d})
              </div>
            </button>
          )
        })}
      </div>

      {/* 2. Active Mission Bar + Collapsible 10-Min Warmup */}
      <div className="card" style={{ borderLeft: '3px solid var(--accent)' }}>
        <div className="row between wrap" style={{ gap: 10 }}>
          <div>
            <div className="muted" style={{ fontSize: '.74rem', fontWeight: 700 }}>{t('ACTIVE TRAINING MISSION')}</div>
            {activeM ? (
              <div style={{ fontSize: '1.02rem', fontWeight: 750, marginTop: 2 }}>{zh ? activeM.title_zh : activeM.title}</div>
            ) : (
              <div className="muted" style={{ fontSize: '.9rem', marginTop: 2 }}>{t('mission_empty_hint')}</div>
            )}
          </div>
          {activeM && (
            <div className="row wrap" style={{ gap: 8 }}>
              <div className="mdots">
                {(activeM.checks || []).map((ck, i) => (
                  <span key={i} className={`mdot ${ck.passed ? 'ok' : 'no'}`} title={`${mapName(ck.map)}: ${ck.val}${activeM.unit}`}>
                    {ck.passed ? '✓' : '✗'}
                  </span>
                ))}
              </div>
              <span className="chip">{t('Target')}: {activeM.direction === 'lower' ? '≤' : '≥'} {activeM.target_val}{activeM.unit}</span>
              {activeM.ready_to_graduate && (
                <button className="btn primary small" onClick={() => updateMission(activeM.id, 'graduated')}>{t('Graduate Mission')}</button>
              )}
              <button className="btn small" onClick={() => updateMission(activeM.id, 'dismissed')}>{t('Clear')}</button>
            </div>
          )}
        </div>

        {(c.warmup_plan || []).length > 0 && (
          <details style={{ marginTop: 12, paddingTop: 10, borderTop: '1px solid var(--line)' }}>
            <summary style={{ cursor: 'pointer', fontSize: '.84rem', fontWeight: 700, color: 'var(--accent2)' }}>
              {t('Adaptive 10-Min Warmup Routine')}
            </summary>
            <div className="grid g3" style={{ marginTop: 10 }}>
              {c.warmup_plan.map((w, i) => (
                <div key={i} className="ins" style={{ marginBottom: 0, display: 'block' }}>
                  <div style={{ fontWeight: 750, fontSize: '.86rem' }}>{zh ? w.title_zh : w.title}</div>
                  <div className="muted" style={{ fontSize: '.8rem', marginTop: 4, lineHeight: 1.45 }}>{zh ? w.detail_zh : w.detail}</div>
                </div>
              ))}
            </div>
          </details>
        )}
      </div>

      {/* 3. High-ROI Fixes (Accordion Cards with Smart Film Room) */}
      <div>
        <div className="row between" style={{ marginBottom: 8 }}>
          <h3 style={{ margin: 0, display: 'flex', alignItems: 'center', gap: 8 }}>
            <Icon name="target-arrows" color="var(--accent)" />{t('Top Personal Leaks (Ranked by Rounds Lost)')}
          </h3>
          <span className="muted" style={{ fontSize: '.78rem' }}>{t('Click any item to view Film Room & lock mission')}</span>
        </div>

        {!fixes.length ? (
          <div className="card muted">{t('No major personal leaks detected in current matches.')}</div>
        ) : (
          <div style={{ display: 'grid', gap: 10 }}>
            {fixes.map((fx, i) => {
              const isOpen = openFix === i
              const fr = fx.film_room || {}
              return (
                <div key={fx.key} className={`acc${isOpen ? ' open' : ''}`}>
                  <button className="acc-head" onClick={() => setOpenFix(isOpen ? -1 : i)}>
                    <span className="chip bad" title={t('est_rounds_lost_tip')}>{t('est_rounds_lost', { n: fmt(fx.rounds_lost_per_match, 2) })}</span>
                    <span style={{ flex: 1, fontWeight: 750, textAlign: 'left' }}>{zh ? fx.title_zh : fx.title}</span>
                    <span className="muted" style={{ fontSize: '.82rem' }}>{isOpen ? '▲' : '▼'}</span>
                  </button>
                  {isOpen && (
                    <div className="acc-body">
                      <div style={{ fontSize: '.88rem', lineHeight: 1.55 }}>{zh ? fx.why_zh : fx.why}</div>
                      <div className="ins" style={{ marginTop: 10, borderLeft: '3px solid var(--good)' }}>
                        <div style={{ fontSize: '.88rem' }}><b>{t('In-Game Rule')}:</b> {zh ? fx.action_zh : fx.action}</div>
                      </div>

                      {((fr.mistakes || []).length > 0 || (fr.good_contrast || []).length > 0) && (() => {
                        const allClips = [
                          ...(fr.mistakes || []).map((cl) => ({ ...cl, kind: 'leak' })),
                          ...(fr.good_contrast || []).map((cl) => ({ ...cl, kind: 'good' })),
                        ]
                        const mLen = (fr.mistakes || []).length
                        return (
                          <div className="grid g2" style={{ marginTop: 10 }}>
                            <div className="card" style={{ padding: 12 }}>
                              <div className="bad" style={{ fontSize: '.76rem', fontWeight: 700, marginBottom: 6 }}>{t('Film Room: Leak Clips')}</div>
                              {(fr.mistakes || []).map((cl, idx) => (
                                <div key={idx} className="row between" style={{ fontSize: '.8rem', padding: '4px 0', borderTop: idx ? '1px solid var(--line)' : 'none', gap: 6 }}>
                                  <span style={{ flex: 1 }}>{zh ? cl.caption_zh : cl.caption}</span>
                                  <button className="btn small" style={{ padding: '2px 7px', fontSize: '.73rem' }}
                                    onClick={() => setClipModal({ clips: allClips, idx })}>
                                    8s ▶
                                  </button>
                                  <Link to={`/match/${cl.match_id}?round=${cl.round}${cl.t != null ? `&t=${cl.t}` : ''}`} style={{ color: 'var(--accent2)', fontWeight: 700, whiteSpace: 'nowrap' }}>
                                    {mapName(cl.map)} R{cl.round} {cl.t != null ? `${fmt(cl.t, 0)}s` : ''} →
                                  </Link>
                                </div>
                              ))}
                            </div>
                            <div className="card" style={{ padding: 12 }}>
                              <div className="good" style={{ fontSize: '.76rem', fontWeight: 700, marginBottom: 6 }}>{t('Your Own Gold-Standard Clip')}</div>
                              {!(fr.good_contrast || []).length ? (
                                <div className="muted" style={{ fontSize: '.78rem' }}>{t('Keep building winning rounds for contrast clips')}</div>
                              ) : fr.good_contrast.map((cl, idx) => (
                                <div key={idx} className="row between" style={{ fontSize: '.8rem', padding: '4px 0', gap: 6 }}>
                                  <span style={{ flex: 1 }}>{zh ? cl.caption_zh : cl.caption}</span>
                                  <button className="btn small" style={{ padding: '2px 7px', fontSize: '.73rem' }}
                                    onClick={() => setClipModal({ clips: allClips, idx: mLen + idx })}>
                                    8s ▶
                                  </button>
                                  <Link to={`/match/${cl.match_id}?round=${cl.round}${cl.t != null ? `&t=${cl.t}` : ''}`} style={{ color: 'var(--good)', fontWeight: 700, whiteSpace: 'nowrap' }}>
                                    {mapName(cl.map)} R{cl.round} {cl.t != null ? `${fmt(cl.t, 0)}s` : ''} →
                                  </Link>
                                </div>
                              ))}
                            </div>
                          </div>
                        )
                      })()}

                      <div className="row between wrap" style={{ marginTop: 10 }}>
                        <span className="muted" style={{ fontSize: '.78rem' }}>{t('Current')}: {fx.current_val}{fx.unit} → {t('Target')}: {fx.target_val}{fx.unit}</span>
                        <button className="btn primary small" onClick={() => lockMission(fx)}>{t('Lock as Active Mission')}</button>
                      </div>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* 4. Progressive Disclosure Drawers: Win vs Loss & Mental/Fatigue + Strength note */}
      <div className="grid g2">
        <details className="card" open={wvl.available && (wvl.factors || []).length > 0}>
          <summary style={{ cursor: 'pointer', fontWeight: 750 }}>
            <Icon name="sword-clash" color="var(--blue)" style={{ marginRight: 8 }} />
            {t('Win vs. Loss Fingerprint')}
            {wvl.available && <span className="muted" style={{ fontSize: '.78rem', marginLeft: 8 }}>({wvl.wins}W vs {wvl.losses}L)</span>}
          </summary>
          {!wvl.available ? (
            <div className="muted" style={{ marginTop: 10, fontSize: '.84rem' }}>{t('Play both winning and losing matches to unlock personal comparison')}</div>
          ) : (
            <table className="tb" style={{ marginTop: 10 }}>
              <thead><tr><th>{t('Factor')}</th><th>{t('Your Wins')}</th><th>{t('Your Losses')}</th></tr></thead>
              <tbody>
                {(wvl.factors || []).map((f) => (
                  <tr key={f.key}>
                    <td>{zh ? f.label_zh : f.label}</td>
                    <td className="good">{f.win_val}{f.unit}</td>
                    <td className="bad">{f.loss_val}{f.unit}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </details>

        <details className="card" open={Boolean(mt.fatigue_note || mt.tilt?.note)}>
          <summary style={{ cursor: 'pointer', fontWeight: 750 }}>
            <Icon name="sands-of-time" color="#ffd43b" style={{ marginRight: 8 }} />
            {t('Mental, Fatigue & Tilt Monitor')}
            {(mt.fatigue_note || mt.tilt?.note) && <span className="chip" style={{ marginLeft: 8, color: 'var(--bad)' }}>!</span>}
          </summary>
          <div style={{ marginTop: 10, display: 'grid', gap: 10 }}>
            {mt.fatigue_note && <div className="ins" style={{ borderLeft: '3px solid var(--bad)', marginBottom: 0 }}>{zh ? mt.fatigue_note.zh : mt.fatigue_note.en}</div>}
            {mt.tilt?.note && <div className="ins" style={{ borderLeft: '3px solid #ffd43b', marginBottom: 0 }}>{zh ? mt.tilt.note.zh : mt.tilt.note.en}</div>}
            {(mt.fatigue || []).length > 0 && (
              <table className="tb">
                <thead><tr><th>{t('Session Game')}</th><th>{t('matches')}</th><th>{t('Win %')}</th><th>Rating</th><th>TTD</th></tr></thead>
                <tbody>
                  {mt.fatigue.map((g) => (
                    <tr key={g.bucket}>
                      <td>{zh ? g.label_zh : g.label}</td>
                      <td>{g.matches}</td>
                      <td>{fmt(g.win_pct)}%</td>
                      <td>{fmt(g.rating, 2)}</td>
                      <td>{g.ttd_ms != null ? `${fmt(g.ttd_ms, 0)}ms` : '–'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {(c.strengths || []).map((st, idx) => (
              <div key={idx} className="ins" style={{ borderLeft: '3px solid var(--good)', marginBottom: 0 }}>{zh ? st.zh : st.en}</div>
            ))}
          </div>
        </details>
      </div>

      {/* 5. Calm Action Strip */}
      <div className="card row between wrap" style={{ gap: 10 }}>
        <div className="muted" style={{ fontSize: '.84rem' }}>{t('coach_tools_hint')}</div>
        <div className="row wrap" style={{ gap: 8 }}>
          <button className="btn" onClick={() => onNavigate('tactics', 'cheat')}>{t('Pre-Queue Map Cheat Sheet')}</button>
          <button className="btn" onClick={() => import('./PlayerCardExport').then((m) => m.downloadPlayerCard(ov, ratProp || rat, lang))} disabled={!ov || !(ratProp || rat?.pillars)}>{t('Save Card PNG')}</button>
          <button className="btn" onClick={quickCopyDossier}>{t(copied ? 'Copied!' : 'Copy AI Coach Dossier')}</button>
          <button className="btn primary" onClick={onOpenAI}>{t('Open AI Coach')}</button>
        </div>
      </div>
      {clipModal && (
        <Suspense fallback={null}>
          <MiniReplayModal clips={clipModal.clips} initialIdx={clipModal.idx} focus={sid} onClose={() => setClipModal(null)} />
        </Suspense>
      )}
    </div>
  )
}

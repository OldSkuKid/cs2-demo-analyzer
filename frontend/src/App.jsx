import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
import HoverTips from './components/HoverTips'
import Icon, { IconCtx, useIconSet } from './components/Icon'
import { fmt, mapName, setUiLang, Spinner } from './components/ui'
import { LangCtx, useT } from './i18n'
import Overview from './pages/Overview'

const CommandPalette = lazy(() => import('./components/CommandPalette'))
const FeatureGuide = lazy(() => import('./components/FeatureGuide'))
const Match = lazy(() => import('./pages/Match'))
const Matches = lazy(() => import('./pages/Matches'))
const Players = lazy(() => import('./pages/Players'))
const Settings = lazy(() => import('./pages/Settings'))

export const StateCtx = { current: null }

function failReason(t, err) {
  if (err.startsWith('incomplete:')) return t('fail_incomplete')
  if (err.startsWith('locked:')) return t('fail_locked')
  if (err.startsWith('norounds:')) return t('fail_norounds')
  if (err.startsWith('notdemo:')) return t('fail_notdemo')
  return err
}

function ImportBar({ imp, onRetry }) {
  const t = useT()
  const failed = imp?.failed || []
  const waiting = imp?.waiting || []
  if (!imp || (!imp.total && !waiting.length && !failed.length)) return null
  const pctv = imp.total ? Math.round((100 * imp.done) / imp.total) : 0
  const ok = imp.done - failed.length
  const head = imp.running ? t(imp.upgrade ? 'Updating analysis' : 'Importing demos')
    : failed.length ? t('import_done_failed', { n: failed.length })
    : imp.total ? t('All demos imported') : t('Waiting for downloads')
  return (
    <div className="importbar">
      <div className="row between"><span>{head}</span>{imp.total > 0 && <span>{imp.running ? imp.done : ok}/{imp.total}</span>}{!imp.running && !imp.total && imp.in_folder > 0 && <span>{t('demos_in_folder', { n: imp.in_folder })}</span>}</div>
      {imp.running && <div className="progress"><div style={{ width: `${pctv}%` }} /></div>}
      {imp.running && imp.upgrade && <div className="impnote">{t('upgrade_note')}</div>}
      {waiting.length > 0 && (
        <div className="impnote">
          <div>{t('waiting_retry', { n: waiting.length })}</div>
          {waiting.map((f) => <div key={f} className="impfile">{f}</div>)}
        </div>
      )}
      {failed.length > 0 && (
        <div className="impnote bad">
          {failed.map((f) => (
            <div key={f.file} title={f.error}><div className="impfile">{f.file}</div><div>{failReason(t, f.error)}</div></div>
          ))}
          {!imp.running && <button className="btn small" onClick={onRetry}>{t('Retry')}</button>}
        </div>
      )}
    </div>
  )
}

function Nav({ state, lang, setLang, onImport, onSearch, onGuide }) {
  const t = useT()
  const links = [['/', 'radar-sweep', 'My overview'], ['/matches', 'treasure-map', 'Matches'], ['/players', 'backup', 'Players'], ['/settings', 'stopwatch', 'Settings']]
  return (
    <nav className="nav">
      <div className="logo"><span className="dot"><Icon name="crosshair" size={18} color="#111" /></span>CS2 Analyzer</div>
      <div className="row" style={{ gap: 6, marginBottom: 12 }}>
        <button className="search-btn" style={{ margin: 0, flex: 1 }} onClick={onSearch}>
          <span>🔍 {t('Quick jump…')}</span>
          <span className="kbd">Ctrl+K</span>
        </button>
        <button className="guide-btn" onClick={onGuide} title={t('Feature Guide')}>?</button>
      </div>
      {links.map(([to, ic, label]) => (
        <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `navlink${isActive ? ' active' : ''}`}>
          <Icon name={ic} size={18} />{t(label)}
        </NavLink>
      ))}
      <div className="navfoot">
        <ImportBar imp={state?.import} onRetry={onImport} />
        <button className="btn" onClick={onImport}><Icon name="bolt-cutter" size={16} />{t('Import new demos')}</button>
        <div className="seg">
          <button className={lang === 'zh' ? 'on' : ''} onClick={() => setLang('zh')}>中文</button>
          <button className={lang === 'en' ? 'on' : ''} onClick={() => setLang('en')}>EN</button>
        </div>
        <div className="ver" title={state?.matches_without_file ? t('history_kept_tip', { n: state.matches_without_file }) : undefined}>v{state?.version} · {state?.matches ?? 0} {t('matches')}{state?.matches_without_file > 0 && <span className="muted"> · {t('history_kept', { n: state.matches_without_file })}</span>}</div>
      </div>
    </nav>
  )
}

function DigestToast({ digest, lang, onClose }) {
  const t = useT()
  if (!digest?.match) return null
  return (
    <div className="digest-toast">
      <div className="row between" style={{ marginBottom: 4 }}>
        <span className="chip" style={{ color: 'var(--accent2)', borderColor: 'var(--accent)' }}>{t('New Match Imported')}</span>
        <button className="btn small" style={{ padding: '1px 7px' }} onClick={onClose}>✕</button>
      </div>
      <div style={{ fontWeight: 750, fontSize: '.92rem' }}>
        {mapName(digest.match.map)} · {digest.match.team_score}:{digest.match.opp_score} ({t(digest.match.match_result === 'win' ? 'Win' : digest.match.match_result === 'loss' ? 'Loss' : 'Draw')})
      </div>
      <div className="muted" style={{ fontSize: '.8rem', marginTop: 2 }}>
        {digest.match.kills}/{digest.match.deaths} · ADR {fmt(digest.match.adr)}
        {digest.match.rating_3 != null ? ` · HLTV 3.0 ${fmt(digest.match.rating_3, 2)}` : ''}
      </div>
      {digest.mission && (
        <div style={{ fontSize: '.78rem', marginTop: 6, color: digest.mission.passed_latest === true ? 'var(--good)' : digest.mission.passed_latest === false ? 'var(--bad)' : 'var(--muted)' }}>
          {digest.mission.passed_latest === true ? '✓ ' : digest.mission.passed_latest === false ? '✗ ' : ''}
          {lang === 'zh' ? digest.mission.title_zh : digest.mission.title}
        </div>
      )}
      <div style={{ marginTop: 8 }}>
        <Link to={`/match/${digest.match.match_id}`} className="btn small primary" onClick={onClose}>
          {t('Open match report')} →
        </Link>
      </div>
    </div>
  )
}

export default function App() {
  const icons = useIconSet()
  const [state, setState] = useState(null)
  const [lang, setLangState] = useState('zh')
  const [tick, setTick] = useState(0)   // bumps when new matches arrive so pages refetch
  const [cmdOpen, setCmdOpen] = useState(false)
  const [guideOpen, setGuideOpen] = useState(false)
  const [digest, setDigest] = useState(null)
  const lastCount = useRef(null)
  const load = () => api.state().then((s) => {
    setState(s)
    if (lastCount.current !== null && s.matches !== lastCount.current) {
      api.clearCache()
      setTick((x) => x + 1)
      if (s.matches > lastCount.current && s.me) {
        api.digest(s.me).then((d) => { if (d?.match) setDigest(d) }).catch(() => {})
      }
    }
    lastCount.current = s.matches
    return s
  }).catch(() => {})
  useEffect(() => { load().then((s) => s && setLangState(s.settings.lang || 'zh')) }, [])
  useEffect(() => {
    const id = setInterval(load, state?.import?.running ? 2500 : 15000)
    return () => clearInterval(id)
  }, [state?.import?.running])
  useEffect(() => {
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setCmdOpen((v) => !v)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])
  const setLang = (l) => { setLangState(l); api.settings({ lang: l }) }
  setUiLang(lang)
  const onImport = () => api.startImport().then(load)
  return (
    <IconCtx.Provider value={icons}>
      <LangCtx.Provider value={lang}>
        <div className="app">
          <Nav state={state} lang={lang} setLang={setLang} onImport={onImport} onSearch={() => setCmdOpen(true)} onGuide={() => setGuideOpen(true)} />
          <HoverTips />
          {cmdOpen && (
            <Suspense fallback={null}>
              <CommandPalette open={cmdOpen} setOpen={setCmdOpen} state={state} onOpenGuide={() => setGuideOpen(true)} />
            </Suspense>
          )}
          {guideOpen && (
            <Suspense fallback={null}>
              <FeatureGuide open={guideOpen} onClose={() => setGuideOpen(false)} />
            </Suspense>
          )}
          <DigestToast digest={digest} lang={lang} onClose={() => setDigest(null)} />
          <main className="main">
            <Suspense fallback={<Spinner />}>
              <Routes>
                <Route path="/" element={<Overview state={state} tick={tick} />} />
                <Route path="/player/:sid" element={<Overview state={state} tick={tick} />} />
                <Route path="/matches" element={<Matches state={state} tick={tick} />} />
                <Route path="/match/:id" element={<Match state={state} />} />
                <Route path="/players" element={<Players tick={tick} />} />
                <Route path="/settings" element={<Settings state={state} reload={load} />} />
              </Routes>
            </Suspense>
          </main>
        </div>
      </LangCtx.Provider>
    </IconCtx.Provider>
  )
}

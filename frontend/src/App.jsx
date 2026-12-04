import { useEffect, useRef, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import { api } from './api'
import Icon, { IconCtx, useIconSet } from './components/Icon'
import { LangCtx, useT } from './i18n'
import Match from './pages/Match'
import Matches from './pages/Matches'
import Overview from './pages/Overview'
import Players from './pages/Players'
import Settings from './pages/Settings'

export const StateCtx = { current: null }

function ImportBar({ imp }) {
  const t = useT()
  if (!imp || !imp.total) return null
  const pctv = Math.round((100 * (imp.done + (imp.failed?.length || 0))) / imp.total)
  return (
    <div className="importbar">
      <div className="row between"><span>{imp.running ? t('Importing demos') : t('All demos imported')}</span><span>{imp.done}/{imp.total}</span></div>
      {imp.running && <div className="progress"><div style={{ width: `${pctv}%` }} /></div>}
      {imp.failed?.length > 0 && <div className="bad" style={{ marginTop: 6 }}>{imp.failed.length} failed</div>}
    </div>
  )
}

function Nav({ state, lang, setLang, onImport }) {
  const t = useT()
  const links = [['/', 'radar-sweep', 'My overview'], ['/matches', 'treasure-map', 'Matches'], ['/players', 'backup', 'Players'], ['/settings', 'stopwatch', 'Settings']]
  return (
    <nav className="nav">
      <div className="logo"><span className="dot"><Icon name="crosshair" size={18} color="#111" /></span>CS2 Analyzer</div>
      {links.map(([to, ic, label]) => (
        <NavLink key={to} to={to} end={to === '/'} className={({ isActive }) => `navlink${isActive ? ' active' : ''}`}>
          <Icon name={ic} size={18} />{t(label)}
        </NavLink>
      ))}
      <div className="navfoot">
        <ImportBar imp={state?.import} />
        <button className="btn" onClick={onImport}><Icon name="bolt-cutter" size={16} />{t('Import new demos')}</button>
        <div className="seg">
          <button className={lang === 'zh' ? 'on' : ''} onClick={() => setLang('zh')}>中文</button>
          <button className={lang === 'en' ? 'on' : ''} onClick={() => setLang('en')}>EN</button>
        </div>
        <div className="ver">v{state?.version} · {state?.matches ?? 0} {t('matches')}</div>
      </div>
    </nav>
  )
}

export default function App() {
  const icons = useIconSet()
  const [state, setState] = useState(null)
  const [lang, setLangState] = useState('zh')
  const [tick, setTick] = useState(0)   // bumps when new matches arrive so pages refetch
  const lastCount = useRef(null)
  const load = () => api.state().then((s) => {
    setState(s)
    if (lastCount.current !== null && s.matches !== lastCount.current) setTick((x) => x + 1)
    lastCount.current = s.matches
    return s
  }).catch(() => {})
  useEffect(() => { load().then((s) => s && setLangState(s.settings.lang || 'zh')) }, [])
  useEffect(() => {
    const id = setInterval(load, state?.import?.running ? 2500 : 15000)
    return () => clearInterval(id)
  }, [state?.import?.running])
  const setLang = (l) => { setLangState(l); api.settings({ lang: l }) }
  const onImport = () => api.startImport().then(load)
  return (
    <IconCtx.Provider value={icons}>
      <LangCtx.Provider value={lang}>
        <div className="app">
          <Nav state={state} lang={lang} setLang={setLang} onImport={onImport} />
          <main className="main">
            <Routes>
              <Route path="/" element={<Overview state={state} tick={tick} />} />
              <Route path="/player/:sid" element={<Overview state={state} tick={tick} />} />
              <Route path="/matches" element={<Matches state={state} tick={tick} />} />
              <Route path="/match/:id" element={<Match state={state} />} />
              <Route path="/players" element={<Players tick={tick} />} />
              <Route path="/settings" element={<Settings state={state} reload={load} />} />
            </Routes>
          </main>
        </div>
      </LangCtx.Provider>
    </IconCtx.Provider>
  )
}

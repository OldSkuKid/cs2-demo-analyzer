import { useEffect, useState } from 'react'
import { api } from '../api'
import CalloutEditor from '../components/CalloutEditor'
import Icon from '../components/Icon'
import { Spinner } from '../components/ui'
import { useT } from '../i18n'

export default function Settings({ state, reload }) {
  const t = useT()
  const [f, setF] = useState(null)
  const [saved, setSaved] = useState(false)
  useEffect(() => { if (state && !f) setF({ demo_dir: state.settings.demo_dir, my_name: state.settings.my_name }) }, [state])
  if (!f) return <Spinner />
  const save = () => api.settings(f).then(() => { setSaved(true); reload(); setTimeout(() => setSaved(false), 2000) })
  const a = state.assets || {}
  return (
    <div style={{ maxWidth: 860 }}>
      <h2>{t('Settings')}</h2>
      <div className="card">
        <label className="muted" style={{ fontSize: '.8rem', fontWeight: 700 }}>{t('Demo folder')}</label>
        <input style={{ width: '100%', margin: '6px 0 16px' }} value={f.demo_dir} onChange={(e) => setF({ ...f, demo_dir: e.target.value })} />
        <label className="muted" style={{ fontSize: '.8rem', fontWeight: 700 }}>{t('Your in-game name')}</label>
        <input style={{ width: '100%', margin: '6px 0 16px' }} value={f.my_name} onChange={(e) => setF({ ...f, my_name: e.target.value })} />
        <button className="btn primary" onClick={save}>{t(saved ? 'Saved' : 'Save')}</button>
      </div>
      <CalloutEditor />
      <div className="card" style={{ marginTop: 14 }}>
        <h3><Icon name="trophy-cup" color="var(--accent)" />{t('Version')}</h3>
        <div style={{ fontSize: '1.4rem', fontWeight: 800 }}>v{state.version}</div>
        <div className="muted" style={{ fontSize: '.85rem', marginTop: 6 }}>
          <a href="https://github.com/OldSkuKid/cs2-demo-analyzer/releases" target="_blank" rel="noreferrer">{t('All versions and downloads')}</a>
          {' · '}
          <a href="https://github.com/OldSkuKid/cs2-demo-analyzer/blob/main/CHANGELOG.md" target="_blank" rel="noreferrer">{t('What changed (changelog)')}</a>
        </div>
      </div>
      <div className="card" style={{ marginTop: 14 }}>
        <h3><Icon name="radar-sweep" color="var(--blue)" />{t('Radar images')}</h3>
        <div>{a.radars ? <span className="good">{t('Downloaded')}</span> : a.status === 'running' ? t('Downloading…') : t('Not available (map outline is drawn from player movement instead)')}</div>
        <div className="muted" style={{ fontSize: '.8rem', marginTop: 6 }}>v{state.version} · {state.matches} {t('matches')}</div>
      </div>
    </div>
  )
}

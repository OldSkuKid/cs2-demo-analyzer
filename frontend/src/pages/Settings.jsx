import { useEffect, useState } from 'react'
import { api } from '../api'
import CalloutEditor from '../components/CalloutEditor'
import Icon from '../components/Icon'
import { Spinner } from '../components/ui'
import { useT } from '../i18n'

export default function Settings({ state, reload }) {
  const t = useT()
  const [f, setF] = useState(null)
  const [players, setPlayers] = useState([])
  const [saved, setSaved] = useState(false)
  useEffect(() => {
    if (state && !f) {
      setF({
        demo_dir: state.settings.demo_dir,
        my_name: state.settings.my_name || '',
        my_steamid: state.settings.my_steamid || state.me || '',
      })
    }
  }, [state])
  useEffect(() => {
    api.players().then(setPlayers).catch(() => setPlayers([]))
  }, [state?.matches])
  if (!f) return <Spinner />

  const pickAccount = (sid) => {
    const p = players.find((x) => x.steamid === sid)
    if (p) setF({ ...f, my_steamid: p.steamid, my_name: p.name })
    else setF({ ...f, my_steamid: '' })
  }
  const onNameChange = (val) => {
    const isSid = /^\d{17}$/.test(val.trim())
    const matched = players.find((x) => x.steamid === f.my_steamid)
    setF({
      ...f,
      my_name: val,
      my_steamid: isSid ? val.trim() : (matched && matched.name === val ? matched.steamid : ''),
    })
  }
  const save = () => api.settings(f).then(() => { setSaved(true); reload(); setTimeout(() => setSaved(false), 2000) })
  const a = state.assets || {}
  return (
    <div style={{ maxWidth: 860 }}>
      <h2>{t('Settings')}</h2>
      <div className="card">
        <label className="muted" style={{ fontSize: '.8rem', fontWeight: 700 }}>{t('Demo folder')}</label>
        <input style={{ width: '100%', margin: '6px 0 16px' }} value={f.demo_dir} onChange={(e) => setF({ ...f, demo_dir: e.target.value })} />

        {players.length > 0 && <>
          <label className="muted" style={{ fontSize: '.8rem', fontWeight: 700 }}>{t('Pick your account')}</label>
          <select style={{ width: '100%', margin: '6px 0 12px' }} value={f.my_steamid || ''} onChange={(e) => pickAccount(e.target.value)}>
            <option value="">{t('Choose from imported players')}</option>
            {players.map((p) => (
              <option key={p.steamid} value={p.steamid}>
                {p.name} ({p.matches} {t('matches')}) · {p.steamid}
              </option>
            ))}
          </select>
        </>}

        <label className="muted" style={{ fontSize: '.8rem', fontWeight: 700 }}>{t('Your in-game name')}</label>
        <input style={{ width: '100%', margin: '6px 0 6px' }} value={f.my_name} onChange={(e) => onNameChange(e.target.value)} placeholder={t('Or enter in-game name / SteamID64')} />
        {f.my_steamid && <div className="muted" style={{ fontSize: '.76rem', marginBottom: 14 }}>SteamID64: <code>{f.my_steamid}</code></div>}
        {!f.my_steamid && <div style={{ height: 10 }} />}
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

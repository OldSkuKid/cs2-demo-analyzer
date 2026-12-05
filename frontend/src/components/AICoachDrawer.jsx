import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import { Spinner, useEscape } from './ui'

export default function AICoachDrawer({ open, onClose, sid, maps, last, state }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const [dossier, setDossier] = useState('')
  const [copied, setCopied] = useState(false)
  const [q, setQ] = useState('')
  useEscape(onClose, open)
  const [msgs, setMsgs] = useState([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  const prov = state?.settings?.ai_provider || 'off'
  useEffect(() => {
    if (!open || !sid) return
    api.dossier(sid, maps, last, lang).then((d) => setDossier(d.markdown || '')).catch(() => {})
  }, [open, sid, maps, last, lang])

  if (!open) return null

  const copyDossier = () => {
    const prompt = (zh
      ? '請以頂級 CS2 戰術與個人教練身分，嚴格根據以下我的真實比賽數據與回合片段，給我具體、非空泛的改進優先順序與下場比賽執行方案：\n\n'
      : 'Act as my CS2 coach. Based strictly on my real match dossier below, give concrete, non-generic priorities and exact in-game rules for my next match:\n\n') + dossier
    navigator.clipboard?.writeText(prompt).then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000) })
  }

  const send = async (text) => {
    const question = (text ?? q).trim()
    if (!question || busy) return
    setErr(null)
    setMsgs((m) => [...m, { role: 'user', text: question }])
    if (!text) setQ('')
    setBusy(true)
    try {
      const res = await api.askCoach(sid, { question, maps, last, lang })
      setMsgs((m) => [...m, { role: 'assistant', text: res.answer }])
    } catch (e) {
      setErr(String(e))
    } finally {
      setBusy(false)
    }
  }

  const quickQs = zh
    ? ['我接下來 3 場最該改哪 1 個壞習慣？', '分析我贏的場與輸的場到底差在哪', '針對我最常打的地圖給我一套熱身跟打法建議']
    : ['What is the #1 leak I should fix in my next 3 games?', 'Compare my wins vs losses — what changes?', 'Give me a focused pre-game plan for my top map']

  return (
    <div className="drawer-back" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="row between" style={{ marginBottom: 12 }}>
          <h3 style={{ margin: 0 }}><Icon name="target-arrows" color="var(--accent)" />{t('AI Coach Dossier')}</h3>
          <button className="btn small" onClick={onClose}>✕</button>
        </div>

        <div className="card" style={{ padding: 12, marginBottom: 12 }}>
          <div className="row between wrap" style={{ gap: 8 }}>
            <span className="muted" style={{ fontSize: '.8rem' }}>{t('dossier_hint')}</span>
            <button className="btn primary small" onClick={copyDossier} disabled={!dossier}>
              {t(copied ? 'Copied!' : 'Copy Coach Dossier Prompt')}
            </button>
          </div>
          {dossier && (
            <details style={{ marginTop: 8 }}>
              <summary className="muted" style={{ fontSize: '.76rem', cursor: 'pointer' }}>{t('Preview data dossier')}</summary>
              <pre className="dossier-pre">{dossier}</pre>
            </details>
          )}
        </div>

        {prov === 'off' ? (
          <div className="card" style={{ padding: 14 }}>
            <div className="muted" style={{ fontSize: '.85rem', lineHeight: 1.5 }}>
              {t('ai_off_note')} <Link to="/settings" onClick={onClose} style={{ color: 'var(--accent2)', fontWeight: 700 }}>{t('Settings')}</Link>
            </div>
          </div>
        ) : (
          <div className="card" style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 10, padding: 12, minHeight: 280 }}>
            <div className="row wrap" style={{ gap: 6 }}>
              {quickQs.map((qq, i) => (
                <button key={i} className="pill" onClick={() => send(qq)}>{qq}</button>
              ))}
            </div>
            <div style={{ flex: 1, overflow: 'auto', display: 'grid', gap: 8, alignContent: 'start' }}>
              {msgs.map((m, i) => (
                <div key={i} style={{ padding: '8px 11px', borderRadius: 10, fontSize: '.85rem', whiteSpace: 'pre-wrap', lineHeight: 1.5,
                  background: m.role === 'user' ? 'rgba(255,138,61,.14)' : 'var(--panel2)', border: '1px solid var(--line)' }}>
                  <div className="muted" style={{ fontSize: '.7rem', fontWeight: 700, marginBottom: 2 }}>{m.role === 'user' ? t('You') : t('Coach')}</div>
                  {m.text}
                </div>
              ))}
              {busy && <Spinner />}
              {err && <div className="bad" style={{ fontSize: '.8rem' }}>{err}</div>}
            </div>
            <div className="row" style={{ gap: 6 }}>
              <input style={{ flex: 1 }} value={q} onChange={(e) => setQ(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && send()} placeholder={t('Ask your coach anything…')} />
              <button className="btn primary" onClick={() => send()} disabled={busy || !q.trim()}>{t('Send')}</button>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

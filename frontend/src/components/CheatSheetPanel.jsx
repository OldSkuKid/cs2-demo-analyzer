import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import { Badge, fmt, mapName, Spinner } from './ui'

export default function CheatSheetPanel({ sid, maps, initialMap, last, tick }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const [map, setMap] = useState(initialMap || maps?.[0] || '')
  const [cs, setCs] = useState(() => (sid && (initialMap || maps?.[0]) ? api.cheatSheet.peek(sid, initialMap || maps[0], last) : null))
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (initialMap && maps?.includes(initialMap)) setMap(initialMap)
    else if ((!map || !maps?.includes(map)) && maps?.length) setMap(maps[0])
  }, [initialMap, maps])

  useEffect(() => {
    if (!sid || !map) return
    const cached = api.cheatSheet.peek(sid, map, last)
    if (cached) setCs(cached)
    else setCs(null)
    api.cheatSheet(sid, map, last).then(setCs).catch(() => setCs({ matches: 0 }))
  }, [sid, map, last, tick])

  if (!maps?.length) return <div className="card muted">{t('No matches yet')}</div>

  const copyCard = () => {
    if (!cs) return
    const txt = [
      `[${mapName(map)} Pre-Queue Cheat Sheet]`,
      zh ? cs.mantra_zh : cs.mantra_en,
      '',
      'KEEP DOING:',
      ...(cs.keep_doing || []).map((x) => `- ${zh ? x.zh : x.en}`),
      'STOP DOING:',
      ...(cs.stop_doing || []).map((x) => `- ${zh ? x.zh : x.en}`),
      'UTILITY & DUO:',
      ...(cs.utility_duo || []).map((x) => `- ${zh ? x.zh : x.en}`),
    ].join('\n')
    navigator.clipboard?.writeText(txt).then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000) })
  }

  return (
    <div>
      <div className="row between wrap" style={{ marginBottom: 14, gap: 10 }}>
        <div className="row wrap" style={{ gap: 6 }}>
          {maps.map((m) => (
            <button key={m} className={`pill ${m === map ? 'on' : ''}`} onClick={() => setMap(m)}>{mapName(m)}</button>
          ))}
        </div>
        {cs?.matches > 0 && (
          <button className="btn small" onClick={copyCard}>{t(copied ? 'Copied!' : 'Copy Cheat Sheet')}</button>
        )}
      </div>

      {!cs ? <Spinner /> : !cs.matches ? <div className="card muted">{t('No matches yet')}</div> : (
        <>
          <div className="card headline g" style={{ marginBottom: 14 }}>
            <div className="row between wrap" style={{ gap: 12 }}>
              <div>
                <div className="muted" style={{ fontSize: '.74rem', fontWeight: 700 }}>{mapName(cs.map).toUpperCase()} · {cs.matches} {t('matches')} ({cs.wins}W)</div>
                <div className="hl" style={{ marginTop: 4 }}>{zh ? cs.mantra_zh : cs.mantra_en}</div>
              </div>
              {cs.rating != null && <Badge sm r={cs.rating} />}
            </div>
          </div>

          <div className="grid g3">
            <div className="card" style={{ borderTop: '3px solid var(--good)' }}>
              <h3><Icon name="trophy-cup" color="var(--good)" />{t('Keep Doing')}</h3>
              {!(cs.keep_doing || []).length ? <div className="muted">{t('Nothing flagged')}</div> : cs.keep_doing.map((x, i) => (
                <div key={i} className="ins" style={{ marginBottom: 8, display: 'block' }}><div>{zh ? x.zh : x.en}</div><Clips clips={x.clips} /></div>
              ))}
            </div>
            <div className="card" style={{ borderTop: '3px solid var(--bad)' }}>
              <h3><Icon name="dead-head" color="var(--bad)" />{t('Stop Doing')}</h3>
              {!(cs.stop_doing || []).length ? <div className="muted">{t('Nothing flagged')}</div> : cs.stop_doing.map((x, i) => (
                <div key={i} className="ins" style={{ marginBottom: 8, display: 'block' }}><div>{zh ? x.zh : x.en}</div><Clips clips={x.clips} /></div>
              ))}
            </div>
            <div className="card" style={{ borderTop: '3px solid var(--blue)' }}>
              <h3><Icon name="flash-grenade" color="var(--blue)" />{t('Utility & Duo')}</h3>
              {!(cs.utility_duo || []).length ? <div className="muted">{t('Nothing flagged')}</div> : cs.utility_duo.map((x, i) => (
                <div key={i} className="ins" style={{ marginBottom: 8 }}>{zh ? x.zh : x.en}</div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  )
}

// replay links for the rounds behind a line, so every number can be checked
function Clips({ clips }) {
  const t = useT()
  if (!clips?.length) return null
  return (
    <div className="row wrap" style={{ gap: 8, marginTop: 6, fontSize: '.76rem' }}>
      <span className="muted">{t('See rounds')}:</span>
      {clips.map((cl, i) => (
        <Link key={i} to={`/match/${cl.match_id}?round=${cl.round}${cl.t != null ? `&t=${cl.t}` : ''}`}
          style={{ color: 'var(--accent2)', fontWeight: 700, whiteSpace: 'nowrap' }}>
          R{cl.round} {cl.t != null ? `${fmt(cl.t, 0)}s` : ''} →
        </Link>
      ))}
    </div>
  )
}

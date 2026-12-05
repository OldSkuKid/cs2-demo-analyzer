import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useLang, useT } from '../i18n'
import Replay from './Replay'
import { fmt, mapName, useEscape } from './ui'

export default function MiniReplayModal({ clips = [], initialIdx = 0, focus, onClose }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh'
  const [idx, setIdx] = useState(initialIdx)
  useEscape(onClose)
  if (!clips.length) return null
  const cl = clips[Math.max(0, Math.min(clips.length - 1, idx))]
  const lo = cl.t != null ? Math.max(-2, cl.t - 3.5) : 0
  const hi = cl.t != null ? cl.t + 3.5 : 15

  return (
    <div className="cmdk-backdrop" style={{ paddingTop: '4vh' }} onClick={onClose}>
      <div className="card" style={{ width: 'min(920px, 95vw)', maxHeight: '92vh', overflow: 'auto', padding: 16 }} onClick={(e) => e.stopPropagation()}>
        <div className="row between wrap" style={{ marginBottom: 10, gap: 8 }}>
          <div className="row wrap" style={{ gap: 6 }}>
            {clips.map((c, i) => (
              <button key={i} className={`pill ${i === idx ? 'on' : ''}`}
                style={{ borderColor: c.kind === 'good' ? 'rgba(81,207,102,.5)' : 'rgba(255,107,107,.45)' }}
                onClick={() => setIdx(i)}>
                {c.kind === 'good' ? '✓ ' : '✗ '}{mapName(c.map)} R{c.round} {c.t != null ? `${fmt(c.t, 0)}s` : ''}
              </button>
            ))}
          </div>
          <div className="row" style={{ gap: 8 }}>
            <Link to={`/match/${cl.match_id}?round=${cl.round}${cl.t != null ? `&t=${cl.t}` : ''}`} className="btn small" onClick={onClose}>
              {t('Open full match')} →
            </Link>
            <button className="btn small" onClick={onClose}>✕</button>
          </div>
        </div>
        <div className="ins" style={{ borderLeft: `3px solid ${cl.kind === 'good' ? 'var(--good)' : 'var(--bad)'}`, marginBottom: 12 }}>
          <b style={{ marginRight: 8 }}>{cl.kind === 'good' ? t('Gold Standard') : t('Leak Clip')}:</b>
          {zh ? cl.caption_zh : cl.caption}
        </div>
        <Replay key={`${cl.match_id}-${cl.round}-${idx}`} matchId={cl.match_id} map={cl.map} round={cl.round}
          focus={focus} compact loopStart={lo} loopEnd={hi} />
      </div>
    </div>
  )
}

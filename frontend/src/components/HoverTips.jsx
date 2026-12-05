import { useEffect, useState } from 'react'
import { tipFor, useLang } from '../i18n'

// One tooltip for the whole app: hovering a number's label, a column header or anything with data-tip
// shows a plain explanation of what it means.
const TARGET = '[data-tip], th, .stat .l, .vsl, .tipme'

export default function HoverTips() {
  const lang = useLang()
  const [tip, setTip] = useState(null)
  useEffect(() => {
    const over = (e) => {
      const el = e.target.closest?.(TARGET)
      if (!el) return
      const text = el.dataset.tip || tipFor(lang, el.textContent)
      if (!text) return
      const r = el.getBoundingClientRect()
      const W = 280
      const left = Math.max(8, Math.min(r.left, window.innerWidth - W - 8))
      const below = r.bottom + 90 < window.innerHeight
      setTip({ text, left, top: below ? r.bottom + 6 : undefined, bottom: below ? undefined : window.innerHeight - r.top + 6, el })
    }
    const out = (e) => {
      const el = e.target.closest?.(TARGET)
      if (el && !el.contains(e.relatedTarget)) setTip(null)
    }
    const hide = () => setTip(null)
    // underline the labels that have an explanation, so people know they can hover them.
    // Cheap: the observer only flags that the page changed; new elements are checked once, at most once a second.
    const seen = new WeakSet()
    let dirty = true
    const mark = () => {
      if (!dirty) return
      dirty = false
      for (const el of document.querySelectorAll(TARGET)) {
        if (seen.has(el)) continue
        seen.add(el)
        if (el.dataset.tip || tipFor(lang, el.textContent)) el.classList.add('has-tip')
      }
    }
    const mo = new MutationObserver(() => { dirty = true })
    mo.observe(document.body, { childList: true, subtree: true })
    const timer = setInterval(mark, 1000)
    mark()
    document.addEventListener('mouseover', over)
    document.addEventListener('mouseout', out)
    window.addEventListener('scroll', hide, true)
    return () => {
      mo.disconnect(); clearInterval(timer)
      document.removeEventListener('mouseover', over); document.removeEventListener('mouseout', out)
      window.removeEventListener('scroll', hide, true)
    }
  }, [lang])
  if (!tip) return null
  return <div className="hovertip" style={{ left: tip.left, top: tip.top, bottom: tip.bottom }}>{tip.text}</div>
}

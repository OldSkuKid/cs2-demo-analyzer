import { createContext, useContext, useEffect, useState } from 'react'
import { api } from '../api'

export const IconCtx = createContext({})
export function useIconSet() {
  const [icons, setIcons] = useState({})
  useEffect(() => { api.icons().then(setIcons).catch(() => {}) }, [])
  return icons
}
export default function Icon({ name, size = 18, color, style, title }) {
  const icons = useContext(IconCtx)
  const d = icons[name]
  return (
    <svg viewBox="0 0 512 512" width={size} height={size} style={{ color, flex: 'none', verticalAlign: 'middle', ...style }}
      dangerouslySetInnerHTML={{ __html: (title ? `<title>${title}</title>` : '') + (d || '') }} />
  )
}

import { useMemo, useState } from 'react'

// columns: [{ key, label, render?(row), value?(row) (sort value), num? (default true unless first col), title? }]
export default function SortTable({ columns, rows, rowKey, onRowClick, rowClass, defaultSort, defaultDir = 'desc', maxHeight, empty }) {
  const [sort, setSort] = useState(defaultSort || null)
  const [dir, setDir] = useState(defaultDir)
  const col = columns.find((c) => c.key === sort)
  const sorted = useMemo(() => {
    if (!col) return rows
    const val = col.value || ((r) => r[col.key])
    return [...rows].sort((a, b) => {
      const x = val(a), y = val(b)
      if (x == null && y == null) return 0
      if (x == null) return 1
      if (y == null) return -1
      const c = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })
      return dir === 'desc' ? -c : c
    })
  }, [rows, sort, dir])
  const click = (c) => {
    if (c.sortable === false) return
    if (sort === c.key) setDir(dir === 'desc' ? 'asc' : 'desc')
    else { setSort(c.key); setDir(c.num === false || c === columns[0] ? 'asc' : 'desc') }
  }
  return (
    <div style={maxHeight ? { maxHeight, overflow: 'auto' } : undefined}>
      <table className="tb sortable">
        <thead><tr>{columns.map((c) => (
          <th key={c.key} onClick={() => click(c)} title={c.title} className={sort === c.key ? 'sorted' : ''}>
            {c.label}<span className="arrow">{sort === c.key ? (dir === 'desc' ? ' ▼' : ' ▲') : c.sortable === false ? '' : ' ⇅'}</span>
          </th>))}</tr></thead>
        <tbody>
          {sorted.map((r, i) => (
            <tr key={rowKey ? rowKey(r) : i} className={`${onRowClick ? 'click' : ''} ${rowClass ? rowClass(r) : ''}`} onClick={onRowClick ? () => onRowClick(r) : undefined}>
              {columns.map((c) => <td key={c.key} className={c.cls ? c.cls(r) : ''}>{c.render ? c.render(r) : r[c.key] ?? '–'}</td>)}
            </tr>))}
          {!sorted.length && <tr><td colSpan={columns.length} className="muted" style={{ textAlign: 'center' }}>{empty || '–'}</td></tr>}
        </tbody>
      </table>
    </div>
  )
}

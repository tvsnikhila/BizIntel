import { ChevronLeft, ChevronRight } from 'lucide-react'

// columns: [{key, label, render?, align?}]
export default function DataTable({ columns, rows, onRowClick, rowKey = (r, i) => i, page, onPage, dense = false, maxHeight }) {
  return (
    <div>
      <div className="overflow-auto" style={{ maxHeight }}>
        <table className="min-w-full divide-y divide-slate-200">
          <thead className="bg-slate-50 sticky top-0">
            <tr>{columns.map((c) => <th key={c.key} className={`th ${c.align === 'right' ? 'text-right' : ''}`}>{c.label}</th>)}</tr>
          </thead>
          <tbody className="divide-y divide-slate-100 bg-white">
            {rows.map((r, i) => (
              <tr key={rowKey(r, i)} onClick={onRowClick ? () => onRowClick(r) : undefined}
                className={onRowClick ? 'cursor-pointer hover:bg-brand-50' : 'hover:bg-slate-50'}>
                {columns.map((c) => (
                  <td key={c.key} className={`td ${dense ? 'py-1.5' : ''} ${c.align === 'right' ? 'text-right tabular-nums' : ''} ${c.wrap ? 'whitespace-normal' : ''}`}>
                    {c.render ? c.render(r[c.key], r) : (r[c.key] ?? '—')}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {page && page.pages > 1 && (
        <div className="flex items-center justify-between px-3 py-2 text-xs text-ink-muted border-t border-slate-100">
          <span>{page.total.toLocaleString('en-IN')} rows · page {page.page} of {page.pages}</span>
          <div className="flex gap-1">
            <button className="btn-secondary px-2 py-1" disabled={page.page <= 1} onClick={() => onPage(page.page - 1)} aria-label="Previous page"><ChevronLeft className="h-4 w-4" /></button>
            <button className="btn-secondary px-2 py-1" disabled={page.page >= page.pages} onClick={() => onPage(page.page + 1)} aria-label="Next page"><ChevronRight className="h-4 w-4" /></button>
          </div>
        </div>
      )}
    </div>
  )
}

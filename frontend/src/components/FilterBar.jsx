import { RotateCcw, X } from 'lucide-react'
import { useFilters } from '../context/FilterContext'
import MultiSelect from './MultiSelect'

const PRESETS = [
  { label: 'Last 3M', months: 3 }, { label: 'Last 6M', months: 6 }, { label: 'Last 12M', months: 12 }, { label: 'All', months: null },
]

export default function FilterBar({ show = ['date', 'region', 'business_unit', 'category', 'channel'] }) {
  const { options, filters, setFilter, reset, activeCount } = useFilters()
  if (!options) return null
  const applyPreset = (months) => {
    if (!months) { setFilter('start_date', options.min_date); setFilter('end_date', options.max_date); return }
    const end = new Date(options.max_date)
    const start = new Date(Date.UTC(end.getUTCFullYear(), end.getUTCMonth() - months + 1, 1))
    setFilter('start_date', start.toISOString().slice(0, 10)); setFilter('end_date', options.max_date)
  }
  const chips = [
    ['region', options.regions.map((r) => ({ value: r.code, label: r.name }))],
    ['business_unit', options.business_units.map((b) => ({ value: b.code, label: b.name }))],
    ['category', options.categories.map((c) => ({ value: c, label: c }))],
    ['channel', options.channels.map((c) => ({ value: c.code, label: c.name }))],
  ]
  const labels = { region: 'Region', business_unit: 'Business unit', category: 'Category', channel: 'Channel' }
  return (
    <div className="flex flex-wrap items-center gap-2 bg-white border-b border-slate-200 px-6 py-2.5">
      {show.includes('date') && (
        <div className="flex items-center gap-1.5 text-xs">
          <input type="date" className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs" aria-label="Start date"
            min={options.min_date} max={filters.end_date || options.max_date} value={filters.start_date || ''}
            onChange={(e) => setFilter('start_date', e.target.value)} />
          <span className="text-ink-muted">to</span>
          <input type="date" className="rounded-lg border border-slate-300 px-2 py-1.5 text-xs" aria-label="End date"
            min={filters.start_date || options.min_date} max={options.max_date} value={filters.end_date || ''}
            onChange={(e) => setFilter('end_date', e.target.value)} />
          <div className="hidden xl:flex gap-1 ml-1">
            {PRESETS.map((p) => <button key={p.label} type="button" onClick={() => applyPreset(p.months)} className="rounded-md px-2 py-1 text-ink-muted hover:bg-slate-100">{p.label}</button>)}
          </div>
        </div>
      )}
      <div className="h-5 w-px bg-slate-200 mx-1" />
      {chips.filter(([k]) => show.includes(k)).map(([key, opts]) => (
        <MultiSelect key={key} label={labels[key]} options={opts} value={filters[key]} onChange={(v) => setFilter(key, v)} />
      ))}
      {activeCount > 0 && (
        <span className="inline-flex items-center gap-1 text-xs text-brand-700 bg-brand-50 rounded-full px-2 py-1">
          {activeCount} filter{activeCount > 1 ? 's' : ''} active
          <button type="button" onClick={reset} aria-label="Clear filters"><X className="h-3 w-3" /></button>
        </span>
      )}
      <button type="button" onClick={reset} className="ml-auto inline-flex items-center gap-1 text-xs text-ink-muted hover:text-ink">
        <RotateCcw className="h-3.5 w-3.5" /> Reset
      </button>
    </div>
  )
}

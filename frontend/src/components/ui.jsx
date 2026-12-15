import { AlertTriangle, ArrowDownRight, ArrowUpRight, Inbox, Loader2 } from 'lucide-react'
import { formatSignedPct, isNum } from '../utils/format'

export function PageHeader({ title, subtitle, actions }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
      <div>
        <h1 className="text-xl font-semibold text-ink">{title}</h1>
        {subtitle && <p className="text-sm text-ink-muted mt-0.5">{subtitle}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  )
}

export function Card({ title, subtitle, actions, children, className = '', bodyClass = 'p-4' }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="flex items-start justify-between gap-3 px-4 pt-4">
          <div>
            {title && <h2 className="text-sm font-semibold text-ink">{title}</h2>}
            {subtitle && <p className="text-xs text-ink-muted mt-0.5">{subtitle}</p>}
          </div>
          {actions}
        </header>
      )}
      <div className={bodyClass}>{children}</div>
    </section>
  )
}

export function KpiCard({ label, value, change, changeLabel, hint, icon: Icon, invertChange = false }) {
  const good = isNum(change) ? (invertChange ? change < 0 : change >= 0) : null
  return (
    <div className="card p-4">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-ink-muted uppercase tracking-wide">{label}</span>
        {Icon && <Icon className="h-4 w-4 text-slate-400" aria-hidden />}
      </div>
      <div className="mt-2 text-2xl font-semibold text-ink tabular-nums">{value}</div>
      <div className="mt-1 h-5 text-xs flex items-center gap-1">
        {isNum(change) ? (
          <span className={`inline-flex items-center gap-0.5 font-medium ${good ? 'text-emerald-700' : 'text-red-700'}`}>
            {change >= 0 ? <ArrowUpRight className="h-3.5 w-3.5" /> : <ArrowDownRight className="h-3.5 w-3.5" />}
            {formatSignedPct(change)}
          </span>
        ) : null}
        <span className="text-ink-muted">{isNum(change) ? changeLabel : hint}</span>
      </div>
    </div>
  )
}

export function Loading({ height = 240 }) {
  return (
    <div className="flex items-center justify-center text-slate-400" style={{ height }}>
      <Loader2 className="h-5 w-5 animate-spin" aria-label="Loading" />
    </div>
  )
}

export function ErrorBox({ error, height }) {
  return (
    <div className="flex items-center gap-2 rounded-lg bg-red-50 text-red-800 text-sm p-3" style={{ minHeight: height }}>
      <AlertTriangle className="h-4 w-4 shrink-0" /> {error?.message || 'Something went wrong'}
    </div>
  )
}

export function Empty({ message = 'No data for the selected filters', height = 200 }) {
  return (
    <div className="flex flex-col items-center justify-center text-slate-400 text-sm gap-2" style={{ height }}>
      <Inbox className="h-6 w-6" /> {message}
    </div>
  )
}

// Wraps a query result: shows loading / error / empty states consistently
export function Async({ q, height = 260, empty, children }) {
  if (q.loading && !q.data) return <Loading height={height} />
  if (q.error) return <ErrorBox error={q.error} />
  const d = q.data
  if (!d || (Array.isArray(d) && d.length === 0) || (d.items && d.items.length === 0)) return <Empty message={empty} height={height} />
  return children(d)
}

const BADGE = {
  High: 'bg-red-50 text-red-800 ring-red-200',
  Medium: 'bg-amber-50 text-amber-800 ring-amber-200',
  Low: 'bg-slate-100 text-slate-700 ring-slate-200',
  SUCCESS: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  PROCESSED: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  Healthy: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  Good: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  PARTIAL: 'bg-amber-50 text-amber-800 ring-amber-200',
  Watch: 'bg-amber-50 text-amber-800 ring-amber-200',
  'Low stock': 'bg-amber-50 text-amber-800 ring-amber-200',
  Overstock: 'bg-violet-50 text-violet-800 ring-violet-200',
  FAILED: 'bg-red-50 text-red-800 ring-red-200',
  Poor: 'bg-red-50 text-red-800 ring-red-200',
  'Out of stock': 'bg-red-50 text-red-800 ring-red-200',
  RUNNING: 'bg-blue-50 text-blue-800 ring-blue-200',
  PENDING: 'bg-blue-50 text-blue-800 ring-blue-200',
}
export function Badge({ children, tone }) {
  const cls = BADGE[tone || children] || 'bg-slate-100 text-slate-700 ring-slate-200'
  return <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${cls}`}>{children}</span>
}

export function Segmented({ value, onChange, options }) {
  return (
    <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-xs">
      {options.map((o) => (
        <button key={o.value} type="button" onClick={() => onChange(o.value)}
          className={`px-2.5 py-1 rounded-md font-medium ${value === o.value ? 'bg-white shadow-sm text-ink' : 'text-ink-muted hover:text-ink'}`}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Legend({ items }) {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-muted mb-2">
      {items.map((i) => (
        <span key={i.label} className="inline-flex items-center gap-1.5">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: i.color, opacity: i.dashed ? 0.7 : 1, border: i.dashed ? `1px dashed ${i.color}` : 'none' }} />
          {i.label}
        </span>
      ))}
    </div>
  )
}

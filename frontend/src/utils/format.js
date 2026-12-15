// Number formatting helpers using the Indian numbering system (lakh / crore).
const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })
const num = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 })
const dec = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 })

export const isNum = (v) => v !== null && v !== undefined && !Number.isNaN(Number(v))

export function formatINR(v) {
  return isNum(v) ? inr.format(Number(v)) : '—'
}

// ₹2.90 Cr, ₹45.2 L, ₹12.5 K
export function formatINRCompact(v) {
  if (!isNum(v)) return '—'
  const n = Number(v)
  const abs = Math.abs(n)
  if (abs >= 1e7) return `₹${(n / 1e7).toFixed(2)} Cr`
  if (abs >= 1e5) return `₹${(n / 1e5).toFixed(1)} L`
  if (abs >= 1e3) return `₹${(n / 1e3).toFixed(1)} K`
  return `₹${n.toFixed(0)}`
}

export const formatNumber = (v) => (isNum(v) ? num.format(Number(v)) : '—')
export const formatDecimal = (v) => (isNum(v) ? dec.format(Number(v)) : '—')
export const formatPct = (v, digits = 1) => (isNum(v) ? `${Number(v).toFixed(digits)}%` : '—')
export const formatSignedPct = (v, digits = 1) =>
  isNum(v) ? `${Number(v) > 0 ? '+' : ''}${Number(v).toFixed(digits)}%` : '—'

export function formatMonth(d) {
  if (!d) return ''
  const dt = new Date(d)
  return dt.toLocaleDateString('en-IN', { month: 'short', year: '2-digit', timeZone: 'UTC' })
}
export function formatDate(d) {
  if (!d) return '—'
  return new Date(d).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric', timeZone: 'UTC' })
}
export function formatDateTime(d) {
  if (!d) return '—'
  return new Date(d).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}

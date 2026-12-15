// Shared hover tooltip for Recharts: values in text colour, a swatch carries identity.
export default function ChartTooltip({ active, payload, label, formatter = (v) => v, labelFormatter = (l) => l }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-md text-xs">
      <div className="font-semibold text-ink mb-1">{labelFormatter(label)}</div>
      {payload.filter((p) => p.value !== null && p.value !== undefined).map((p) => (
        <div key={p.dataKey + p.name} className="flex items-center gap-2 text-ink">
          <span className="h-2 w-2 rounded-sm" style={{ background: p.color || p.fill || p.stroke }} />
          <span className="text-ink-muted">{p.name}</span>
          <span className="ml-auto font-medium tabular-nums">{formatter(p.value, p.name, p)}</span>
        </div>
      ))}
    </div>
  )
}

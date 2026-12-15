import { AlertTriangle, Banknote, Percent, Receipt, ShoppingCart, TrendingUp, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import ChartTooltip from '../components/ChartTooltip'
import { Async, Badge, Card, KpiCard, Legend, PageHeader } from '../components/ui'
import { useFilters } from '../context/FilterContext'
import { useApi } from '../hooks/useApi'
import { AXIS, entityColor, GRID, SERIES } from '../utils/colors'
import { formatDate, formatINR, formatINRCompact, formatMonth, formatNumber, formatPct } from '../utils/format'

export default function Executive() {
  const { params, drill } = useFilters()
  const kpis = useApi('/executive/kpis', params)
  const trend = useApi('/executive/trend', { ...params, granularity: 'month' })
  const bus = useApi('/executive/business-units', params)
  const regions = useApi('/executive/regions', params)
  const alerts = useApi('/executive/alerts', params)
  const k = kpis.data
  const cmp = 'vs previous period'

  return (
    <div>
      <PageHeader title="Executive Overview"
        subtitle={k ? `${formatDate(k.period_start)} – ${formatDate(k.period_end)}${k.comparison_start ? ` (compared with ${formatDate(k.comparison_start)} – ${formatDate(k.comparison_end)})` : ''} · click a bar to drill down` : 'Company performance at a glance'} />
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4 mb-5">
        <KpiCard label="Total revenue" icon={Banknote} value={formatINRCompact(k?.total_revenue)} change={k?.sales_growth_pct} changeLabel={cmp} hint="net of discounts" />
        <KpiCard label="Total profit" icon={TrendingUp} value={formatINRCompact(k?.total_profit)} change={k?.profit_growth_pct} changeLabel="vs previous period" hint="gross profit" />
        <KpiCard label="Profit margin" icon={Percent} value={formatPct(k?.profit_margin_pct)} hint="profit / revenue" />
        <KpiCard label="Sales growth" icon={TrendingUp} value={k?.sales_growth_pct == null ? '—' : `${k.sales_growth_pct > 0 ? '+' : ''}${k.sales_growth_pct}%`} hint={k?.comparison_start ? 'vs previous period' : 'no earlier data to compare'} />
        <KpiCard label="Customers" icon={Users} value={formatNumber(k?.total_customers)} hint="purchased in period" />
        <KpiCard label="Transactions" icon={ShoppingCart} value={formatNumber(k?.total_transactions)} hint={`AOV ${formatINR(k?.avg_order_value)}`} />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4 mb-4">
        <Card className="xl:col-span-2" title="Monthly revenue and profit" subtitle="Net revenue after discounts">
          <Legend items={[{ label: 'Revenue', color: SERIES[0] }, { label: 'Profit', color: SERIES[1] }]} />
          <Async q={trend} height={280}>{(d) => (
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={d} margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="period" tickFormatter={formatMonth} stroke={AXIS} tickLine={false} />
                <YAxis tickFormatter={formatINRCompact} stroke={AXIS} tickLine={false} axisLine={false} width={72} />
                <Tooltip content={<ChartTooltip formatter={formatINR} labelFormatter={formatMonth} />} />
                <Line type="monotone" dataKey="revenue" name="Revenue" stroke={SERIES[0]} strokeWidth={2} dot={false} activeDot={{ r: 5 }} />
                <Line type="monotone" dataKey="profit" name="Profit" stroke={SERIES[1]} strokeWidth={2} dot={false} activeDot={{ r: 5 }} />
              </LineChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
        <Card title="Key business alerts" subtitle="Generated from live KPIs, models and rules" bodyClass="p-2">
          <Async q={alerts} height={280} empty="No alerts – all clear">{(d) => (
            <ul className="divide-y divide-slate-100 max-h-[300px] overflow-auto">
              {d.map((a, i) => (
                <li key={i} className="p-2">
                  <Link to={a.link || '/'} className="flex gap-2 group">
                    <AlertTriangle className={`h-4 w-4 mt-0.5 shrink-0 ${a.severity === 'High' ? 'text-red-600' : 'text-amber-600'}`} aria-hidden />
                    <div className="min-w-0">
                      <div className="flex items-center gap-2"><Badge>{a.severity}</Badge><span className="text-xs text-ink-muted">{a.category}</span></div>
                      <div className="text-sm font-medium text-ink group-hover:text-brand-600 mt-0.5">{a.title}</div>
                      <div className="text-xs text-ink-muted line-clamp-2">{a.detail}</div>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}</Async>
        </Card>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card title="Business unit performance" subtitle="Revenue · click a bar to filter the dashboard">
          <Async q={bus}>{(d) => <BreakdownBars data={d} kind="business_unit" onSelect={(r) => drill('business_unit', r.code)} />}</Async>
        </Card>
        <Card title="Regional performance" subtitle="Revenue and margin by region · click to drill down">
          <Async q={regions}>{(d) => <BreakdownBars data={d} kind="region" onSelect={(r) => drill('region', r.code)} />}</Async>
        </Card>
      </div>
    </div>
  )
}

export function BreakdownBars({ data, kind, onSelect, height = 260 }) {
  return (
    <div>
      <ResponsiveContainer width="100%" height={height}>
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 24, left: 8, bottom: 0 }} barCategoryGap={6}>
          <CartesianGrid stroke={GRID} horizontal={false} />
          <XAxis type="number" tickFormatter={formatINRCompact} stroke={AXIS} tickLine={false} axisLine={false} />
          <YAxis type="category" dataKey="name" width={150} stroke={AXIS} tickLine={false} />
          <Tooltip cursor={{ fill: '#f1f5f9' }} content={<ChartTooltip formatter={(v, n, p) => `${formatINR(v)} · margin ${formatPct(p.payload.margin_pct)} · ${formatPct(p.payload.share_pct)} share`} />} />
          <Bar dataKey="revenue" name="Revenue" radius={[0, 4, 4, 0]} onClick={(d) => onSelect?.(d)} style={{ cursor: onSelect ? 'pointer' : 'default' }}>
            {data.map((row, i) => <Cell key={row.name} fill={entityColor(kind, row.name, i)} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      <div className="grid grid-cols-3 gap-2 text-xs text-ink-muted mt-2">
        {data.slice(0, 6).map((r) => (
          <div key={r.name} className="flex items-center gap-1.5 truncate">
            <span className="h-2 w-2 rounded-sm shrink-0" style={{ background: entityColor(kind, r.name) }} />
            <span className="truncate">{r.name}</span><span className="ml-auto text-ink tabular-nums">{formatPct(r.margin_pct)}</span>
          </div>
        ))}
      </div>
      <p className="text-[11px] text-ink-muted mt-1">Percentages show profit margin.</p>
    </div>
  )
}

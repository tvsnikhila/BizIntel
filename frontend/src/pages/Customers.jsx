import { HeartHandshake, Repeat, UserPlus, Users } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import ChartTooltip from '../components/ChartTooltip'
import DataTable from '../components/DataTable'
import { Async, Badge, Card, KpiCard, PageHeader } from '../components/ui'
import { useFilters } from '../context/FilterContext'
import { useApi } from '../hooks/useApi'
import { AXIS, GRID, SERIES, sequential } from '../utils/colors'
import { formatDate, formatINR, formatINRCompact, formatMonth, formatNumber, formatPct } from '../utils/format'

export default function Customers() {
  const { params } = useFilters()
  const [segment, setSegment] = useState('')
  const [page, setPage] = useState(1)
  const summary = useApi('/customers/summary', params)
  const segments = useApi('/customers/segments', params)
  const clusters = useApi('/customers/clusters')
  const grid = useApi('/customers/rfm-grid')
  const retention = useApi('/customers/retention', params)
  const cohorts = useApi('/customers/cohorts', params)
  const behavior = useApi('/customers/behavior', params)
  const top = useApi('/customers/top', { ...params, segment: segment || undefined, page, page_size: 10 })
  const s = summary.data

  return (
    <div className="space-y-4">
      <PageHeader title="Customer Analytics" subtitle="Segmentation (RFM + K-Means), lifetime value, retention and purchasing behaviour" />
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
        <KpiCard label="Active customers" icon={Users} value={formatNumber(s?.active_customers)} hint={`${formatNumber(s?.new_customers)} new in period`} />
        <KpiCard label="Repeat purchase rate" icon={Repeat} value={formatPct(s?.repeat_purchase_rate_pct)} hint="customers with 2+ orders" />
        <KpiCard label="Avg revenue / customer" icon={UserPlus} value={formatINRCompact(s?.avg_revenue_per_customer)} hint={`${s?.avg_orders_per_customer ?? '—'} orders on average`} />
        <KpiCard label="Avg estimated CLV" icon={HeartHandshake} value={formatINRCompact(s?.avg_estimated_clv)} hint="historical formula (see docs)" />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="RFM segments" subtitle="Revenue in the selected period by segment · click to list its customers">
          <Async q={segments}>{(d) => (
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={d} layout="vertical" margin={{ left: 8, right: 24 }}>
                <CartesianGrid stroke={GRID} horizontal={false} />
                <XAxis type="number" tickFormatter={formatINRCompact} stroke={AXIS} tickLine={false} axisLine={false} />
                <YAxis type="category" dataKey="segment" width={140} stroke={AXIS} tickLine={false} />
                <Tooltip cursor={{ fill: '#f1f5f9' }} content={<ChartTooltip formatter={(v, n, p) => `${formatINR(v)} · ${formatNumber(p.payload.customers)} customers · avg CLV ${formatINRCompact(p.payload.avg_clv)}`} />} />
                <Bar dataKey="revenue" name="Revenue" radius={[0, 4, 4, 0]} onClick={(r) => { setSegment(r.segment); setPage(1) }} style={{ cursor: 'pointer' }}>
                  {d.map((r) => <Cell key={r.segment} fill={r.segment === segment ? SERIES[1] : SERIES[0]} />)}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
        <Card title="RFM grid" subtitle="Customers by recency score (rows, 5 = most recent) and frequency score (columns)">
          <Async q={grid}>{(d) => <RfmHeatmap cells={d} />}</Async>
        </Card>
      </div>

      <Card title="K-Means customer clusters" subtitle="Clusters on log-scaled recency, frequency and monetary value; k chosen by silhouette score" bodyClass="p-0 pt-2">
        <Async q={clusters} height={120}>{(d) => <DataTable rows={d} columns={[
          { key: 'cluster_label', label: 'Cluster' },
          { key: 'customers', label: 'Customers', align: 'right', render: formatNumber },
          { key: 'avg_recency_days', label: 'Avg recency (days)', align: 'right' },
          { key: 'avg_frequency', label: 'Avg orders', align: 'right' },
          { key: 'avg_monetary', label: 'Avg spend', align: 'right', render: formatINR },
          { key: 'avg_clv', label: 'Avg CLV', align: 'right', render: formatINR },
        ]} />}</Async>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="Monthly customer retention" subtitle="% of last month's buyers who bought again this month">
          <Async q={retention}>{(d) => (
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={d.filter((r) => r.retention_rate_pct !== null)} margin={{ right: 16 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="month" tickFormatter={formatMonth} stroke={AXIS} tickLine={false} />
                <YAxis tickFormatter={(v) => `${v}%`} stroke={AXIS} tickLine={false} axisLine={false} domain={[0, 'auto']} />
                <Tooltip content={<ChartTooltip formatter={(v) => formatPct(v)} labelFormatter={formatMonth} />} />
                <Line dataKey="retention_rate_pct" name="Retention" stroke={SERIES[0]} strokeWidth={2} dot={false} activeDot={{ r: 5 }} />
              </LineChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
        <Card title="Cohort retention" subtitle="Share of each first-purchase cohort active N months later">
          <Async q={cohorts}>{(d) => <CohortTable rows={d} />}</Async>
        </Card>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card title="Orders by weekday">
          <Async q={behavior}>{(d) => (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={d.by_weekday}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="day_name" tickFormatter={(v) => v.slice(0, 3)} stroke={AXIS} tickLine={false} />
                <YAxis stroke={AXIS} tickLine={false} axisLine={false} tickFormatter={formatNumber} />
                <Tooltip cursor={{ fill: '#f1f5f9' }} content={<ChartTooltip formatter={formatNumber} />} />
                <Bar dataKey="transactions" name="Transactions" fill={SERIES[0]} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
        <Card title="Basket size" subtitle="Units per transaction">
          <Async q={behavior}>{(d) => (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={d.basket_sizes}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="basket_size" stroke={AXIS} tickLine={false} />
                <YAxis stroke={AXIS} tickLine={false} axisLine={false} tickFormatter={formatNumber} />
                <Tooltip cursor={{ fill: '#f1f5f9' }} content={<ChartTooltip formatter={formatNumber} labelFormatter={(l) => `${l} units`} />} />
                <Bar dataKey="transactions" name="Transactions" fill={SERIES[0]} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
        <Card title="Purchase rhythm">
          <Async q={behavior}>{(d) => (
            <div className="space-y-4 py-2">
              <Stat label="Average days between purchases" value={d.purchase_gaps?.avg_days_between_purchases} />
              <Stat label="Median days between purchases" value={d.purchase_gaps?.median_days_between_purchases} />
              <div className="text-xs text-ink-muted">Channel mix by customer type</div>
              <ul className="text-xs space-y-1 max-h-28 overflow-auto">
                {d.by_type_channel.map((r) => (
                  <li key={r.customer_type + r.channel_name} className="flex justify-between"><span>{r.customer_type} · {r.channel_name}</span><span className="tabular-nums">{formatINRCompact(r.revenue)}</span></li>
                ))}
              </ul>
            </div>
          )}</Async>
        </Card>
      </div>

      <Card title="High-value customers" subtitle={segment ? `Segment: ${segment}` : 'Ranked by revenue in the selected period'} bodyClass="p-0 pt-2"
        actions={segment && <button className="btn-secondary text-xs py-1" onClick={() => setSegment('')}>Clear segment</button>}>
        <Async q={top}>{(d) => <DataTable rows={d.items} page={d} onPage={setPage} rowKey={(r) => r.customer_code} columns={[
          { key: 'customer_name', label: 'Customer' },
          { key: 'customer_type', label: 'Type' },
          { key: 'region_name', label: 'Region' },
          { key: 'revenue', label: 'Revenue', align: 'right', render: formatINR },
          { key: 'orders', label: 'Orders', align: 'right' },
          { key: 'avg_order_value', label: 'AOV', align: 'right', render: formatINR },
          { key: 'last_purchase', label: 'Last purchase', render: formatDate },
          { key: 'rfm_segment', label: 'Segment', render: (v) => <Badge tone="Low">{v}</Badge> },
          { key: 'estimated_clv', label: 'Est. CLV', align: 'right', render: formatINR },
        ]} />}</Async>
      </Card>
    </div>
  )
}

function Stat({ label, value }) {
  return <div><div className="text-xs text-ink-muted">{label}</div><div className="text-2xl font-semibold tabular-nums">{value ?? '—'} <span className="text-sm font-normal text-ink-muted">days</span></div></div>
}

function RfmHeatmap({ cells }) {
  const max = Math.max(...cells.map((c) => c.customers))
  const get = (r, f) => cells.find((c) => c.r_score === r && c.f_score === f)
  return (
    <div>
      <div className="grid grid-cols-[auto_repeat(5,1fr)] gap-0.5 text-xs">
        <div />
        {[1, 2, 3, 4, 5].map((f) => <div key={f} className="text-center text-ink-muted pb-1">F{f}</div>)}
        {[5, 4, 3, 2, 1].map((r) => [
          <div key={`r${r}`} className="pr-2 text-ink-muted flex items-center">R{r}</div>,
          ...[1, 2, 3, 4, 5].map((f) => {
            const c = get(r, f)
            const t = c ? c.customers / max : 0
            return (
              <div key={`${r}${f}`} title={c ? `R${r} F${f}: ${c.customers} customers, avg spend ${formatINR(c.avg_monetary)}` : 'none'}
                className="h-12 rounded flex items-center justify-center font-medium tabular-nums" style={{ background: sequential(t), color: t > 0.5 ? '#fff' : '#191919' }}>
                {c?.customers ?? 0}
              </div>
            )
          }),
        ])}
      </div>
      <p className="text-xs text-ink-muted mt-2">Darker = more customers. Top-right = Champions; bottom-right = high-frequency customers who stopped buying (at risk).</p>
    </div>
  )
}

function CohortTable({ rows }) {
  const cohorts = [...new Set(rows.map((r) => r.cohort))]
  const months = Math.max(...rows.map((r) => r.month_index))
  const get = (c, m) => rows.find((r) => r.cohort === c && r.month_index === m)
  return (
    <div className="overflow-auto">
      <table className="text-xs w-full">
        <thead><tr><th className="th">Cohort</th><th className="th text-right">Size</th>{Array.from({ length: months + 1 }, (_, m) => <th key={m} className="th text-center">M{m}</th>)}</tr></thead>
        <tbody>
          {cohorts.map((c) => (
            <tr key={c}>
              <td className="px-2 py-1 whitespace-nowrap">{formatMonth(c)}</td>
              <td className="px-2 py-1 text-right tabular-nums">{get(c, 0)?.cohort_size}</td>
              {Array.from({ length: months + 1 }, (_, m) => {
                const cell = get(c, m)
                const v = cell?.retention_pct
                return <td key={m} className="p-0.5"><div className="rounded text-center py-1 tabular-nums" title={cell ? `${cell.customers} customers` : ''}
                  style={{ background: v == null ? 'transparent' : sequential(m === 0 ? 1 : v / 60), color: v != null && (m === 0 || v > 30) ? '#fff' : '#191919' }}>{v == null ? '' : `${Math.round(v)}%`}</div></td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

import { AlertOctagon, Archive, PackageX, RefreshCw, Wallet, Warehouse } from 'lucide-react'
import { useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import ChartTooltip from '../components/ChartTooltip'
import DataTable from '../components/DataTable'
import { Async, Badge, Card, KpiCard, Legend, PageHeader, Segmented } from '../components/ui'
import { useFilters } from '../context/FilterContext'
import { useApi } from '../hooks/useApi'
import { AXIS, entityColor, GRID, SERIES } from '../utils/colors'
import { formatDecimal, formatINR, formatINRCompact, formatMonth, formatNumber, formatPct } from '../utils/format'

const EXPENSE_CATS = ['Salaries', 'Rent', 'Marketing', 'Logistics', 'Utilities', 'IT & Software']

export default function Inventory() {
  const { params } = useFilters()
  const [status, setStatus] = useState('')
  const [search, setSearch] = useState('')
  const [page, setPage] = useState(1)
  const summary = useApi('/inventory/summary', params)
  const stock = useApi('/inventory/stock', { ...params, status: status || undefined, search: search || undefined, page, page_size: 12, sort: status === 'Overstock' ? 'stock_value' : 'days_of_cover', order: status === 'Overstock' ? 'desc' : 'asc' })
  const turnover = useApi('/inventory/turnover', params)
  const movements = useApi('/inventory/movements', params)
  const suppliers = useApi('/inventory/suppliers')
  const expenses = useApi('/inventory/expenses/monthly', params)
  const byRegion = useApi('/inventory/expenses/by-region', params)
  const s = summary.data

  // pivot monthly expenses (month x category) for a stacked area chart
  const expensePivot = expenses.data ? Object.values(expenses.data.reduce((acc, r) => {
    acc[r.month] = acc[r.month] || { month: r.month }
    acc[r.month][r.category] = r.amount
    return acc
  }, {})) : null

  return (
    <div className="space-y-4">
      <PageHeader title="Inventory & Operations" subtitle="Stock position at the latest data date, turnover, supplier reliability and operating costs" />
      <div className="grid grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        <KpiCard label="Stock value" icon={Warehouse} value={formatINRCompact(s?.stock_value)} hint={`${formatNumber(s?.units_on_hand)} units · ${s?.skus ?? '—'} SKUs`} />
        <KpiCard label="Inventory turnover" icon={RefreshCw} value={s?.annual_inventory_turnover ? `${s.annual_inventory_turnover}×` : '—'} hint="annualised COGS / avg inventory" />
        <KpiCard label="Low stock" icon={AlertOctagon} value={formatNumber(s?.low_stock)} hint="below safety stock" />
        <KpiCard label="Out of stock" icon={PackageX} value={formatNumber(s?.out_of_stock)} hint={`${s?.high_stockout_risk ?? '—'} at high stock-out risk`} />
        <KpiCard label="Overstock" icon={Archive} value={formatNumber(s?.overstock)} hint={`${formatINRCompact(s?.overstock_value)} tied up`} />
        <KpiCard label="Operating expenses" icon={Wallet} value={formatINRCompact(s?.operating_expenses)} hint="selected period" />
      </div>

      <Card title="Current stock levels" subtitle="Days of cover = units on hand ÷ average daily demand (last 90 days). Stock-out risk compares cover with supplier lead time." bodyClass="p-0 pt-2"
        actions={<div className="flex gap-2 items-center">
          <input className="input py-1 text-xs w-44" placeholder="Search product…" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1) }} aria-label="Search product" />
          <Segmented value={status} onChange={(v) => { setStatus(v); setPage(1) }} options={[{ value: '', label: 'All' }, { value: 'Low stock', label: 'Low' }, { value: 'Out of stock', label: 'Out' }, { value: 'Overstock', label: 'Overstock' }, { value: 'Healthy', label: 'Healthy' }]} />
        </div>}>
        <Async q={stock}>{(d) => <DataTable rows={d.items} page={d} onPage={setPage} rowKey={(r) => r.product_code} columns={[
          { key: 'product_name', label: 'Product' },
          { key: 'category', label: 'Category' },
          { key: 'on_hand', label: 'On hand', align: 'right', render: formatNumber },
          { key: 'avg_daily_demand', label: 'Daily demand', align: 'right', render: formatDecimal },
          { key: 'days_of_cover', label: 'Days of cover', align: 'right', render: (v) => (v == null ? '—' : formatDecimal(v)) },
          { key: 'lead_time_days', label: 'Lead time', align: 'right', render: (v) => `${v} d` },
          { key: 'stock_value', label: 'Stock value', align: 'right', render: formatINR },
          { key: 'stock_status', label: 'Status', render: (v) => <Badge>{v}</Badge> },
          { key: 'stockout_risk', label: 'Stock-out risk', render: (v) => <Badge tone={v}>{v}</Badge> },
          { key: 'suggested_order_qty', label: 'Suggested order', align: 'right', render: (v) => (v ? formatNumber(v) : '—') },
        ]} />}</Async>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="Inventory turnover by category" subtitle="Higher = stock converts to sales faster">
          <Async q={turnover}>{(d) => (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={d} layout="vertical" margin={{ left: 8, right: 24 }}>
                <CartesianGrid stroke={GRID} horizontal={false} />
                <XAxis type="number" stroke={AXIS} tickLine={false} axisLine={false} tickFormatter={(v) => `${v}×`} />
                <YAxis type="category" dataKey="category" width={120} stroke={AXIS} tickLine={false} />
                <Tooltip cursor={{ fill: '#f1f5f9' }} content={<ChartTooltip formatter={(v, n, p) => `${v}× · ${p.payload.days_inventory_outstanding} days of inventory`} />} />
                <Bar dataKey="annual_turnover" name="Turnover" fill={SERIES[0]} radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
        <Card title="Inventory movement analysis" subtitle="Units received vs shipped per month">
          <Legend items={[{ label: 'Received', color: SERIES[0] }, { label: 'Shipped', color: SERIES[1] }, { label: 'Written off', color: SERIES[7] }]} />
          <Async q={movements}>{(d) => (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={d} barGap={2}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="month" tickFormatter={formatMonth} stroke={AXIS} tickLine={false} />
                <YAxis stroke={AXIS} tickLine={false} axisLine={false} tickFormatter={formatNumber} />
                <Tooltip cursor={{ fill: '#f1f5f9' }} content={<ChartTooltip formatter={formatNumber} labelFormatter={formatMonth} />} />
                <Bar dataKey="received" name="Received" fill={SERIES[0]} radius={[4, 4, 0, 0]} />
                <Bar dataKey="shipped" name="Shipped" fill={SERIES[1]} radius={[4, 4, 0, 0]} />
                <Bar dataKey="written_off" name="Written off" fill={SERIES[7]} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
      </div>

      <Card title="Supplier performance" subtitle="On-time = delivered on or before the expected date" bodyClass="p-0 pt-2">
        <Async q={suppliers}>{(d) => <DataTable rows={d} rowKey={(r) => r.supplier_code} columns={[
          { key: 'supplier_name', label: 'Supplier' },
          { key: 'country', label: 'Country' },
          { key: 'contracted_lead_time_days', label: 'Contract lead time', align: 'right', render: (v) => `${v} d` },
          { key: 'deliveries', label: 'Deliveries', align: 'right' },
          { key: 'on_time_rate_pct', label: 'On-time rate', align: 'right', render: (v) => formatPct(v) },
          { key: 'avg_delay_days', label: 'Avg delay', align: 'right', render: (v) => `${formatDecimal(v)} d` },
          { key: 'worst_delay_days', label: 'Worst delay', align: 'right', render: (v) => `${v} d` },
          { key: 'rating', label: 'Rating', render: (v) => <Badge>{v}</Badge> },
        ]} maxHeight={360} />}</Async>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="xl:col-span-2" title="Operational expenses by month" subtitle="Stacked by expense category">
          <Legend items={EXPENSE_CATS.map((c) => ({ label: c, color: entityColor('expense', c) }))} />
          <Async q={expenses}>{() => (
            <ResponsiveContainer width="100%" height={260}>
              <AreaChart data={expensePivot}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="month" tickFormatter={formatMonth} stroke={AXIS} tickLine={false} />
                <YAxis tickFormatter={formatINRCompact} stroke={AXIS} tickLine={false} axisLine={false} width={72} />
                <Tooltip content={<ChartTooltip formatter={formatINR} labelFormatter={formatMonth} />} />
                {EXPENSE_CATS.map((c) => <Area key={c} dataKey={c} name={c} stackId="1" stroke="#fff" strokeWidth={1} fill={entityColor('expense', c)} fillOpacity={0.9} />)}
              </AreaChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
        <Card title="Expense-to-revenue by region" subtitle="Operating expenses ÷ net revenue" bodyClass="p-0 pt-2">
          <Async q={byRegion}>{(d) => <DataTable rows={d} rowKey={(r) => r.region_name} columns={[
            { key: 'region_name', label: 'Region' },
            { key: 'expenses', label: 'Expenses', align: 'right', render: formatINRCompact },
            { key: 'expense_to_revenue_pct', label: 'Ratio', align: 'right', render: (v) => formatPct(v) },
            { key: 'operating_profit', label: 'Op. profit', align: 'right', render: formatINRCompact },
          ]} />}</Async>
        </Card>
      </div>
    </div>
  )
}

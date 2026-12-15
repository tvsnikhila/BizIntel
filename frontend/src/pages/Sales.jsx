import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import ChartTooltip from '../components/ChartTooltip'
import DataTable from '../components/DataTable'
import { Async, Badge, Card, Legend, PageHeader, Segmented } from '../components/ui'
import { useFilters } from '../context/FilterContext'
import { useApi } from '../hooks/useApi'
import { AXIS, GRID, SERIES } from '../utils/colors'
import { formatINR, formatINRCompact, formatMonth, formatNumber, formatPct, formatSignedPct } from '../utils/format'
import { BreakdownBars } from './Executive'

const productColumns = [
  { key: 'revenue_rank', label: '#', align: 'right' },
  { key: 'product_name', label: 'Product' },
  { key: 'category', label: 'Category' },
  { key: 'revenue', label: 'Revenue', align: 'right', render: formatINR },
  { key: 'profit', label: 'Profit', align: 'right', render: formatINR },
  { key: 'margin_pct', label: 'Margin', align: 'right', render: (v) => formatPct(v) },
  { key: 'units', label: 'Units', align: 'right', render: formatNumber },
  { key: 'revenue_change_pct', label: '90d trend', align: 'right', render: (v) => <span className={v < 0 ? 'text-red-700' : 'text-emerald-700'}>{formatSignedPct(v)}</span> },
]

export default function Sales() {
  const { params, drill, filters } = useFilters()
  const [granularity, setGranularity] = useState('month')
  const [productSort, setProductSort] = useState('revenue')
  const [page, setPage] = useState(1)
  const trend = useApi('/sales/trend', { ...params, granularity })
  const regions = useApi('/sales/breakdown', { ...params, dimension: 'region' })
  const bus = useApi('/sales/breakdown', { ...params, dimension: 'business_unit' })
  const channels = useApi('/sales/breakdown', { ...params, dimension: 'channel' })
  // drill-down: category -> subcategory once a single category is selected
  const catDim = filters.category.length === 1 ? 'subcategory' : 'category'
  const cats = useApi('/sales/breakdown', { ...params, dimension: catDim })
  const growth = useApi('/sales/growth/monthly', params)
  const yearly = useApi('/sales/growth/yearly', params)
  const best = useApi('/sales/products', { ...params, sort: productSort, order: 'desc', page, page_size: 10 })
  const worst = useApi('/sales/products/underperforming', { ...params, page_size: 8 })

  return (
    <div className="space-y-4">
      <PageHeader title="Sales Analytics" subtitle="Click any region, business unit, channel or category bar to drill down; filters update every chart." />
      <Card title="Sales trend" subtitle="Net revenue and profit"
        actions={<Segmented value={granularity} onChange={setGranularity} options={[{ value: 'week', label: 'Weekly' }, { value: 'month', label: 'Monthly' }, { value: 'quarter', label: 'Quarterly' }, { value: 'year', label: 'Yearly' }]} />}>
        <Legend items={[{ label: 'Revenue', color: SERIES[0] }, { label: 'Profit', color: SERIES[1] }]} />
        <Async q={trend} height={280}>{(d) => (
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={d} margin={{ top: 8, right: 16, left: 8 }}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="period" tickFormatter={(v) => (granularity === 'year' ? String(v).slice(0, 4) : formatMonth(v))} stroke={AXIS} tickLine={false} minTickGap={24} />
              <YAxis tickFormatter={formatINRCompact} stroke={AXIS} tickLine={false} axisLine={false} width={72} />
              <Tooltip content={<ChartTooltip formatter={formatINR} labelFormatter={(l) => (granularity === 'week' ? `Week of ${l}` : formatMonth(l))} />} />
              <Line dataKey="revenue" name="Revenue" stroke={SERIES[0]} strokeWidth={2} dot={false} activeDot={{ r: 5 }} />
              <Line dataKey="profit" name="Profit" stroke={SERIES[1]} strokeWidth={2} dot={false} activeDot={{ r: 5 }} />
            </LineChart>
          </ResponsiveContainer>
        )}</Async>
      </Card>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <Card title="Revenue by region"><Async q={regions}>{(d) => <BreakdownBars data={d} kind="region" onSelect={(r) => drill('region', r.code)} />}</Async></Card>
        <Card title="Revenue by business unit"><Async q={bus}>{(d) => <BreakdownBars data={d} kind="business_unit" onSelect={(r) => drill('business_unit', r.code)} />}</Async></Card>
        <Card title="Sales channel performance"><Async q={channels}>{(d) => <BreakdownBars data={d} kind="channel" height={200} onSelect={(r) => drill('channel', r.code)} />}</Async></Card>
        <Card title={catDim === 'category' ? 'Revenue by product category' : `Subcategories of ${filters.category[0]}`}
          subtitle={catDim === 'category' ? 'Click a category to see its subcategories' : 'Clear the category filter to go back up'}>
          <Async q={cats}>{(d) => <BreakdownBars data={d} kind="category" height={260} onSelect={catDim === 'category' ? (r) => drill('category', r.code) : undefined} />}</Async>
        </Card>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card className="xl:col-span-2" title="Month-over-month and year-over-year growth" subtitle="Growth of net revenue (%), computed with SQL window functions">
          <Legend items={[{ label: 'MoM growth', color: SERIES[0] }, { label: 'YoY growth', color: SERIES[1] }]} />
          <Async q={growth} height={260}>{(d) => (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={d} margin={{ top: 8, right: 16, left: 0 }} barGap={2}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="month" tickFormatter={formatMonth} stroke={AXIS} tickLine={false} />
                <YAxis tickFormatter={(v) => `${v}%`} stroke={AXIS} tickLine={false} axisLine={false} />
                <ReferenceLine y={0} stroke="#9ca3af" />
                <Tooltip cursor={{ fill: '#f1f5f9' }} content={<ChartTooltip formatter={(v) => formatSignedPct(v)} labelFormatter={formatMonth} />} />
                <Bar dataKey="mom_growth_pct" name="MoM growth" fill={SERIES[0]} radius={[4, 4, 0, 0]} />
                <Bar dataKey="yoy_growth_pct" name="YoY growth" fill={SERIES[1]} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}</Async>
        </Card>
        <Card title="Yearly sales" subtitle="Within the selected date range">
          <Async q={yearly}>{(d) => (
            <DataTable rows={d} columns={[
              { key: 'year', label: 'Year' },
              { key: 'revenue', label: 'Revenue', align: 'right', render: formatINRCompact },
              { key: 'profit', label: 'Profit', align: 'right', render: formatINRCompact },
              { key: 'yoy_growth_pct', label: 'YoY', align: 'right', render: (v) => formatSignedPct(v) },
            ]} />
          )}</Async>
        </Card>
      </div>

      <Card title="Best-performing products" bodyClass="p-0 pt-2"
        actions={<Segmented value={productSort} onChange={(v) => { setProductSort(v); setPage(1) }} options={[{ value: 'revenue', label: 'Revenue' }, { value: 'profit', label: 'Profit' }, { value: 'units', label: 'Units' }, { value: 'margin', label: 'Margin' }]} />}>
        <Async q={best}>{(d) => <DataTable rows={d.items} columns={productColumns} page={d} onPage={setPage} rowKey={(r) => r.product_code} />}</Async>
      </Card>
      <Card title="Underperforming products" subtitle="Steepest revenue decline: last 90 days vs the previous 90 days (products with ≥ ₹50K prior revenue)" bodyClass="p-0 pt-2">
        <Async q={worst}>{(d) => <DataTable rows={d.items} rowKey={(r) => r.product_code} columns={[
          ...productColumns.slice(1, 3),
          { key: 'revenue_prev_90d', label: 'Prior 90d', align: 'right', render: formatINR },
          { key: 'revenue_last_90d', label: 'Last 90d', align: 'right', render: formatINR },
          { key: 'revenue_change_pct', label: 'Change', align: 'right', render: (v) => <Badge tone={v < -40 ? 'High' : 'Medium'}>{formatSignedPct(v)}</Badge> },
          { key: 'margin_pct', label: 'Margin', align: 'right', render: (v) => formatPct(v) },
        ]} />}</Async>
      </Card>
    </div>
  )
}


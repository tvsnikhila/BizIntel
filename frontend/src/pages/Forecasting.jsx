import { useEffect, useState } from 'react'
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import ChartTooltip from '../components/ChartTooltip'
import DataTable from '../components/DataTable'
import { Async, Badge, Card, Legend, PageHeader, Segmented } from '../components/ui'
import { useApi } from '../hooks/useApi'
import { AXIS, GRID, SERIES } from '../utils/colors'
import { formatDate, formatDecimal, formatINR, formatINRCompact, formatMonth, formatNumber, formatPct, formatSignedPct } from '../utils/format'

const MODEL_LABEL = { seasonal_naive: 'Seasonal naive (baseline)', seasonal_naive_growth: 'Seasonal naive + growth', ridge_fourier: 'Ridge regression (trend + seasonality)' }

export default function Forecasting() {
  const scopes = useApi('/forecast/scopes')
  const [scope, setScope] = useState({ forecast_type: 'revenue', scope_type: 'total', scope_value: 'All' })
  const forecast = useApi('/forecast', scope)
  const accuracy = useApi('/forecast/accuracy')
  const [domain, setDomain] = useState('')
  const [page, setPage] = useState(1)
  const anomalies = useApi('/anomalies', { domain: domain || undefined, page, page_size: 8 })
  useEffect(() => setPage(1), [domain])

  const options = scopes.data || []
  const typesFor = (t) => [...new Set(options.filter((o) => o.forecast_type === t).map((o) => o.scope_type))]
  const valuesFor = (t, st) => options.filter((o) => o.forecast_type === t && o.scope_type === st).map((o) => o.scope_value)
  const fmt = scope.forecast_type === 'revenue' ? formatINR : (v) => `${formatNumber(v)} units`
  const fmtAxis = scope.forecast_type === 'revenue' ? formatINRCompact : formatNumber
  const f = forecast.data
  const testStart = f?.points.find((p) => p.segment === 'test')?.period_start
  const futureStart = f?.points.find((p) => p.segment === 'future')?.period_start
  const chartData = f?.points.map((p) => ({ ...p, band: p.lower_bound != null ? [p.lower_bound, p.upper_bound] : null }))
  const selectedEval = f?.evaluations.find((e) => e.is_selected)

  return (
    <div className="space-y-4">
      <PageHeader title="Forecasting & Predictive Analytics" subtitle="Weekly forecasts evaluated on a chronological hold-out (last 16 weeks), plus anomaly detection" />
      <Card title="Forecast" subtitle={f ? `Selected model: ${MODEL_LABEL[f.selected_model] || f.selected_model} · lowest MAE on the hold-out weeks` : ''}
        actions={<div className="flex flex-wrap gap-2">
          <Segmented value={scope.forecast_type} onChange={(t) => setScope({ forecast_type: t, scope_type: t === 'revenue' ? 'total' : 'category', scope_value: valuesFor(t, t === 'revenue' ? 'total' : 'category')[0] || 'All' })}
            options={[{ value: 'revenue', label: 'Sales (₹)' }, { value: 'demand', label: 'Demand (units)' }]} />
          <select className="input py-1 text-xs w-auto" value={scope.scope_type} aria-label="Scope type"
            onChange={(e) => setScope({ ...scope, scope_type: e.target.value, scope_value: valuesFor(scope.forecast_type, e.target.value)[0] })}>
            {typesFor(scope.forecast_type).map((t) => <option key={t} value={t}>{t.replace('_', ' ')}</option>)}
          </select>
          <select className="input py-1 text-xs w-auto" value={scope.scope_value} aria-label="Scope value" onChange={(e) => setScope({ ...scope, scope_value: e.target.value })}>
            {valuesFor(scope.forecast_type, scope.scope_type).map((v) => <option key={v}>{v}</option>)}
          </select>
        </div>}>
        <Legend items={[{ label: 'Actual', color: '#191919' }, { label: 'Selected model', color: SERIES[0] }, { label: 'Seasonal-naive baseline', color: SERIES[1] }, { label: '95% interval (from test RMSE)', color: '#bfdbfe' }]} />
        <Async q={forecast} height={340}>{() => (
          <ResponsiveContainer width="100%" height={340}>
            <ComposedChart data={chartData} margin={{ top: 8, right: 16, left: 8 }}>
              <CartesianGrid stroke={GRID} vertical={false} />
              <XAxis dataKey="period_start" tickFormatter={formatMonth} stroke={AXIS} tickLine={false} minTickGap={28} />
              <YAxis tickFormatter={fmtAxis} stroke={AXIS} tickLine={false} axisLine={false} width={72} />
              <Tooltip content={<ChartTooltip formatter={(v) => (Array.isArray(v) ? `${fmt(v[0])} – ${fmt(v[1])}` : fmt(v))} labelFormatter={(l) => `Week of ${formatDate(l)}`} />} />
              <Area dataKey="band" name="95% interval" stroke="none" fill="#bfdbfe" fillOpacity={0.7} isAnimationActive={false} />
              <Line dataKey="actual" name="Actual" stroke="#191919" strokeWidth={1.5} dot={false} isAnimationActive={false} />
              <Line dataKey="baseline_predicted" name="Seasonal naive" stroke={SERIES[1]} strokeWidth={2} strokeDasharray="4 3" dot={false} isAnimationActive={false} />
              <Line dataKey="predicted" name="Forecast" stroke={SERIES[0]} strokeWidth={2} dot={false} isAnimationActive={false} />
              {testStart && <ReferenceLine x={testStart} stroke="#9ca3af" strokeDasharray="3 3" label={{ value: 'test →', position: 'insideTopLeft', fontSize: 11, fill: '#666' }} />}
              {futureStart && <ReferenceLine x={futureStart} stroke="#9ca3af" strokeDasharray="3 3" label={{ value: 'forecast →', position: 'insideTopLeft', fontSize: 11, fill: '#666' }} />}
            </ComposedChart>
          </ResponsiveContainer>
        )}</Async>
        {f && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mt-3 text-sm">
            <Metric label="Next 13 weeks (forecast)" value={fmt(f.next_period_total)} />
            <Metric label="Hold-out MAE (per week)" value={fmt(selectedEval?.mae)} />
            <Metric label="Hold-out RMSE" value={fmt(selectedEval?.rmse)} />
            <Metric label="Hold-out MAPE" value={selectedEval?.mape == null ? 'n/a' : formatPct(selectedEval.mape)} />
          </div>
        )}
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="Model comparison for this series" subtitle={selectedEval ? `Train ${formatDate(selectedEval.train_start)} – ${formatDate(selectedEval.train_end)} · Test ${formatDate(selectedEval.test_start)} – ${formatDate(selectedEval.test_end)}` : ''} bodyClass="p-0 pt-2">
          <Async q={forecast} height={150}>{(d) => <DataTable rows={d.evaluations} rowKey={(r) => r.model_name} columns={[
            { key: 'model_name', label: 'Model', render: (v, r) => <div><span>{MODEL_LABEL[v] || v} {r.is_selected ? <Badge tone="SUCCESS">selected</Badge> : null}</span>{r.notes && <div className="text-[11px] text-ink-muted">{r.notes}</div>}</div> },
            { key: 'mae', label: 'MAE', align: 'right', render: (v) => fmt(v) },
            { key: 'rmse', label: 'RMSE', align: 'right', render: (v) => fmt(v) },
            { key: 'mape', label: 'MAPE', align: 'right', render: (v) => (v == null ? 'n/a' : formatPct(v)) },
          ]} />}</Async>
        </Card>
        <Card title="Forecast accuracy across all series" subtitle="Selected model vs the seasonal-naive baseline (MAE)" bodyClass="p-0 pt-2">
          <Async q={accuracy}>{(d) => <DataTable dense maxHeight={300} rows={d} rowKey={(r) => r.forecast_type + r.scope_type + r.scope_value} onRowClick={(r) => setScope({ forecast_type: r.forecast_type, scope_type: r.scope_type, scope_value: r.scope_value })} columns={[
            { key: 'scope_value', label: 'Series', render: (v, r) => `${r.forecast_type === 'revenue' ? 'Sales' : 'Demand'} · ${v}` },
            { key: 'selected_model', label: 'Model', render: (v) => (MODEL_LABEL[v] || v).split(' (')[0] },
            { key: 'mape', label: 'MAPE', align: 'right', render: (v) => (v == null ? 'n/a' : formatPct(v)) },
            { key: 'mae_improvement_pct', label: 'vs baseline', align: 'right', render: (v) => <span className={v > 0 ? 'text-emerald-700' : 'text-ink-muted'}>{v > 0 ? `${formatSignedPct(v)} better` : 'baseline'}</span> },
          ]} />}</Async>
        </Card>
      </div>

      <Card title="Business performance anomalies" subtitle="Robust z-scores for time series and Isolation Forest for transactions / stock write-offs" bodyClass="p-0 pt-2"
        actions={<Segmented value={domain} onChange={setDomain} options={[{ value: '', label: 'All' }, { value: 'sales', label: 'Sales' }, { value: 'expenses', label: 'Expenses' }, { value: 'inventory', label: 'Inventory' }]} />}>
        <Async q={anomalies}>{(d) => <DataTable rows={d.items} page={d} onPage={setPage} rowKey={(r) => r.id} columns={[
          { key: 'severity', label: 'Severity', render: (v) => <Badge>{v}</Badge> },
          { key: 'anomaly_date', label: 'Date', render: formatDate },
          { key: 'domain', label: 'Area', render: (v) => <span className="capitalize">{v}</span> },
          { key: 'entity', label: 'Entity' },
          { key: 'direction', label: 'Type', render: (v) => <span className="capitalize">{v}</span> },
          { key: 'score', label: 'Score', align: 'right', render: formatDecimal },
          { key: 'business_impact', label: 'Business impact', wrap: true, render: (v, r) => <div className="max-w-xl text-xs"><div>{v}</div><div className="text-ink-muted mt-0.5">Method: {r.method}</div></div> },
        ]} />}</Async>
      </Card>
    </div>
  )
}

function Metric({ label, value }) {
  return <div className="rounded-lg bg-slate-50 px-3 py-2"><div className="text-xs text-ink-muted">{label}</div><div className="font-semibold tabular-nums">{value}</div></div>
}

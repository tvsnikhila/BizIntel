import { Download, FileSpreadsheet, Loader2, Play } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client'
import DataTable from '../components/DataTable'
import { Card, Empty, ErrorBox, PageHeader } from '../components/ui'
import { useFilters } from '../context/FilterContext'
import { useApi } from '../hooks/useApi'
import { formatNumber } from '../utils/format'

const GROUP_LABELS = { year: 'Year', quarter: 'Quarter', month: 'Month', region: 'Region', business_unit: 'Business unit', category: 'Category', channel: 'Channel', customer_type: 'Customer type', product: 'Product' }

export default function Reports() {
  const { params, filters } = useFilters()
  const types = useApi('/reports/types')
  const [type, setType] = useState('sales_summary')
  const [groupBy, setGroupBy] = useState(['month', 'region'])
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState('')

  const filterBody = {
    start_date: filters.start_date || null, end_date: filters.end_date || null, regions: filters.region,
    business_units: filters.business_unit, categories: filters.category, channels: filters.channel,
  }
  const toggleGroup = (g) => setGroupBy((cur) => (cur.includes(g) ? cur.filter((x) => x !== g) : cur.length < 3 ? [...cur, g] : cur))

  const preview = async () => {
    setBusy('preview'); setError(null)
    try { setResult(await api.post('/reports/preview', { report_type: type, group_by: groupBy, filters: filterBody, preview_rows: 200 })) } catch (e) { setError(e) } finally { setBusy('') }
  }
  const exportAs = async (format) => {
    setBusy(format); setError(null)
    try { await api.download('/reports/export', { ...params, report_type: type, format, group_by: groupBy }, `report.${format}`) } catch (e) { setError(e) } finally { setBusy('') }
  }

  return (
    <div className="space-y-4">
      <PageHeader title="Reports" subtitle="Build a custom report with the filters above, preview it, then export to CSV or Excel" />
      <Card title="Report builder">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div>
            <label className="label" htmlFor="rtype">Report type</label>
            <select id="rtype" className="input" value={type} onChange={(e) => { setType(e.target.value); setResult(null) }}>
              {Object.entries(types.data?.report_types || {}).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <p className="text-xs text-ink-muted mt-2">Uses the global filters: {filters.start_date} → {filters.end_date}
              {['region', 'business_unit', 'category', 'channel'].map((k) => (filters[k].length ? `, ${k}: ${filters[k].join('/')}` : '')).join('')}</p>
          </div>
          {type === 'sales_summary' && (
            <div className="lg:col-span-2">
              <span className="label">Group by (up to 3, in order)</span>
              <div className="flex flex-wrap gap-2">
                {(types.data?.sales_group_by || []).map((g) => (
                  <button key={g} type="button" onClick={() => toggleGroup(g)}
                    className={`rounded-full px-3 py-1 text-xs border ${groupBy.includes(g) ? 'bg-brand-500 text-white border-brand-500' : 'bg-white border-slate-300 text-slate-700'}`}>
                    {groupBy.includes(g) && `${groupBy.indexOf(g) + 1}. `}{GROUP_LABELS[g] || g}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
        <div className="flex flex-wrap gap-2 mt-4">
          <button className="btn-primary" onClick={preview} disabled={!!busy}>{busy === 'preview' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />} Preview</button>
          <button className="btn-secondary" onClick={() => exportAs('csv')} disabled={!!busy}>{busy === 'csv' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />} Export CSV</button>
          <button className="btn-secondary" onClick={() => exportAs('xlsx')} disabled={!!busy}>{busy === 'xlsx' ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileSpreadsheet className="h-4 w-4" />} Export Excel</button>
        </div>
      </Card>
      {error && <ErrorBox error={error} />}
      {result && (
        <Card title="Preview" subtitle={`${formatNumber(result.total_rows)} rows · generated in ${result.duration_ms} ms${result.total_rows > result.rows.length ? ` · showing first ${result.rows.length}` : ''}`} bodyClass="p-0 pt-2">
          {result.rows.length ? (
            <DataTable dense maxHeight={520} rows={result.rows} columns={result.columns.map((c) => ({
              key: c, label: c, align: typeof result.rows[0][c] === 'number' ? 'right' : undefined,
              render: (v) => (typeof v === 'number' ? v.toLocaleString('en-IN', { maximumFractionDigits: 2 }) : v ?? '—'),
            }))} />
          ) : <Empty />}
        </Card>
      )}
    </div>
  )
}

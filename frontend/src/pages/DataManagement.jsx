import { CheckCircle2, Loader2, Play, Upload, XCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api/client'
import ChartTooltip from '../components/ChartTooltip'
import DataTable from '../components/DataTable'
import { Async, Badge, Card, KpiCard, Legend, PageHeader } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useApi } from '../hooks/useApi'
import { AXIS, GRID, SERIES } from '../utils/colors'
import { formatDateTime, formatNumber, formatPct } from '../utils/format'

export default function DataManagement() {
  const { user } = useAuth()
  const isAdmin = user.role === 'admin'
  const quality = useApi('/etl/quality')
  const [runsPage, setRunsPage] = useState(1)
  const runs = useApi('/etl/runs', { page: runsPage, page_size: 8 })
  const uploads = useApi('/uploads', { page_size: 8 })
  const types = useApi('/uploads/dataset-types')
  const [selectedRun, setSelectedRun] = useState(null)
  const detail = useApi(selectedRun ? `/etl/runs/${selectedRun}` : null, undefined, { enabled: !!selectedRun })
  const [rejPage, setRejPage] = useState(1)
  const [reason, setReason] = useState('')
  const rejected = useApi('/etl/rejected', { page: rejPage, page_size: 10, reason: reason || undefined })
  const [message, setMessage] = useState(null)
  const [running, setRunning] = useState(null)

  const reloadAll = () => { quality.reload(); runs.reload(); uploads.reload(); rejected.reload() }

  // poll a background run until it finishes
  useEffect(() => {
    if (!running) return
    const t = setInterval(async () => {
      try {
        const s = await api.get(`/etl/runs/${running}/status`)
        if (s.status !== 'RUNNING') {
          clearInterval(t); setRunning(null); setSelectedRun(running); reloadAll()
          setMessage({ ok: s.status === 'SUCCESS' || s.status === 'NO_DATA', text: `ETL run ${s.id} finished: ${s.status}, ${formatNumber(s.rows_loaded)} rows loaded. Analytics were refreshed.` })
        }
      } catch { clearInterval(t); setRunning(null) }
    }, 1500)
    return () => clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running])

  const runEtl = async () => {
    setMessage(null)
    try { const r = await api.post('/etl/run', { refresh_analytics: true }); setRunning(r.id) } catch (e) { setMessage({ ok: false, text: e.message }) }
  }

  const q = quality.data
  return (
    <div className="space-y-4">
      <PageHeader title="Data Management" subtitle="Upload source files, run the ETL pipeline and review data quality"
        actions={isAdmin && <button className="btn-primary" onClick={runEtl} disabled={!!running}>{running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />} {running ? `Running #${running}…` : 'Run ETL on pending files'}</button>} />
      {message && <div role="status" className={`flex items-center gap-2 rounded-lg px-3 py-2 text-sm ${message.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-red-50 text-red-800'}`}>{message.ok ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}{message.text}</div>}

      <div className="grid grid-cols-2 xl:grid-cols-5 gap-4">
        <KpiCard label="Rows processed" value={formatNumber(q?.totals.rows_read)} hint={`${q?.totals.runs ?? '—'} ETL runs`} />
        <KpiCard label="Rows loaded" value={formatNumber(q?.totals.rows_loaded)} hint="into the warehouse" />
        <KpiCard label="Duplicates removed" value={formatNumber(q?.totals.duplicates_removed)} hint="exact + repeated keys" />
        <KpiCard label="Rows rejected" value={formatNumber(q?.totals.rows_rejected)} hint="kept for review below" />
        <KpiCard label="Pending files" value={formatNumber(q?.pending_files)} hint={`${formatNumber(q?.totals.rows_skipped_existing)} rows skipped as already loaded`} />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        {isAdmin ? <UploadCard types={types.data || []} onUploaded={(t) => { setMessage({ ok: true, text: t }); reloadAll() }} onError={(t) => setMessage({ ok: false, text: t })} /> : (
          <Card title="Uploads"><p className="text-sm text-ink-muted">Only administrators can upload files and run ETL. You can review quality and history.</p></Card>
        )}
        <Card className="xl:col-span-2" title="Recent uploads" bodyClass="p-0 pt-2">
          <Async q={uploads} height={150}>{(d) => <DataTable dense rows={d.items} rowKey={(r) => r.id} columns={[
            { key: 'original_filename', label: 'File' },
            { key: 'dataset_type', label: 'Dataset' },
            { key: 'size_bytes', label: 'Size', align: 'right', render: (v) => `${(v / 1024).toFixed(0)} KB` },
            { key: 'status', label: 'Status', render: (v) => <Badge>{v}</Badge> },
            { key: 'uploaded_at', label: 'Uploaded', render: formatDateTime },
            { key: 'last_error', label: 'Error', wrap: true, render: (v) => <span className="text-xs text-red-700">{v || ''}</span> },
          ]} />}</Async>
        </Card>
      </div>

      <Card title="Data quality by dataset" subtitle="Latest successful load. Validity = % of rows passing every rule; before = as received (no cleaning), after = once cleaned and de-duplicated.">
        <Legend items={[{ label: 'Valid as received', color: SERIES[1] }, { label: 'Valid after cleaning', color: SERIES[0] }]} />
        <Async q={quality}>{(d) => (
          <>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={d.datasets} barGap={2}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="dataset_type" stroke={AXIS} tickLine={false} />
                <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} stroke={AXIS} tickLine={false} axisLine={false} />
                <Tooltip cursor={{ fill: '#f1f5f9' }} content={<ChartTooltip formatter={(v) => formatPct(v)} />} />
                <Bar dataKey="validity_before" name="Valid as received" fill={SERIES[1]} radius={[4, 4, 0, 0]} />
                <Bar dataKey="validity_after" name="Valid after cleaning" fill={SERIES[0]} radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
            <DataTable dense rows={d.datasets} rowKey={(r) => r.dataset_type} columns={[
              { key: 'dataset_type', label: 'Dataset' },
              { key: 'rows_read', label: 'Read', align: 'right', render: formatNumber },
              { key: 'exact_duplicates_removed', label: 'Exact dup.', align: 'right', render: formatNumber },
              { key: 'key_duplicates_removed', label: 'Key dup.', align: 'right', render: formatNumber },
              { key: 'rows_rejected', label: 'Rejected', align: 'right', render: formatNumber },
              { key: 'rows_loaded', label: 'Loaded', align: 'right', render: formatNumber },
              { key: 'completeness_before', label: 'Complete before', align: 'right', render: (v) => formatPct(v, 2) },
              { key: 'completeness_after', label: 'after', align: 'right', render: (v) => formatPct(v, 2) },
              { key: 'metrics', label: 'Cleaning applied', wrap: true, render: (m) => <span className="text-xs text-ink-muted">{Object.entries({ ...m.imputations, ...m.format_fixes }).map(([k, v]) => `${k}: ${formatNumber(v)}`).join(' · ') || '—'}</span> },
            ]} />
          </>
        )}</Async>
      </Card>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <Card title="ETL execution history" subtitle="Click a run for its per-file report and log" bodyClass="p-0 pt-2">
          <Async q={runs}>{(d) => <DataTable rows={d.items} page={d} onPage={setRunsPage} rowKey={(r) => r.id} onRowClick={(r) => setSelectedRun(r.id)} columns={[
            { key: 'id', label: 'Run' },
            { key: 'status', label: 'Status', render: (v) => <Badge>{v}</Badge> },
            { key: 'trigger', label: 'Trigger' },
            { key: 'started_at', label: 'Started', render: formatDateTime },
            { key: 'duration_seconds', label: 'Duration', align: 'right', render: (v) => (v == null ? '—' : `${v.toFixed(1)} s`) },
            { key: 'rows_loaded', label: 'Loaded', align: 'right', render: formatNumber },
            { key: 'rows_rejected', label: 'Rejected', align: 'right', render: formatNumber },
          ]} />}</Async>
        </Card>
        <Card title={selectedRun ? `Run #${selectedRun} details` : 'Run details'} bodyClass="p-3">
          {!selectedRun ? <p className="text-sm text-ink-muted">Select a run to see its files and log.</p> : (
            <Async q={detail} height={200}>{(d) => (
              <div className="space-y-3">
                {d.error_message && <div className="rounded bg-red-50 text-red-800 text-xs p-2">{d.error_message}</div>}
                <DataTable dense rows={d.files} rowKey={(r) => r.id} columns={[
                  { key: 'original_filename', label: 'File' },
                  { key: 'status', label: 'Status', render: (v) => <Badge>{v}</Badge> },
                  { key: 'rows_loaded', label: 'Loaded', align: 'right', render: formatNumber },
                  { key: 'rows_skipped_existing', label: 'Skipped', align: 'right', render: formatNumber },
                  { key: 'error_message', label: 'Error', wrap: true, render: (v) => <span className="text-xs text-red-700">{v || ''}</span> },
                ]} />
                <pre className="bg-slate-900 text-slate-100 text-[11px] rounded-lg p-3 max-h-56 overflow-auto whitespace-pre-wrap">
                  {d.logs.map((l) => `${formatDateTime(l.logged_at)} [${l.level}] ${l.step}: ${l.message}`).join('\n')}
                </pre>
              </div>
            )}</Async>
          )}
        </Card>
      </div>

      <Card title="Failed / rejected records" subtitle="Rows exactly as received, with the first rule they failed" bodyClass="p-0 pt-2"
        actions={<select className="input py-1 text-xs w-60" value={reason} onChange={(e) => { setReason(e.target.value); setRejPage(1) }} aria-label="Filter by reason">
          <option value="">All reasons</option>
          {(q?.rejection_reasons || []).map((r) => <option key={r.dataset_type + r.reason} value={r.reason}>{r.reason} ({r.rows})</option>)}
        </select>}>
        <Async q={rejected} empty="No rejected rows">{(d) => <DataTable rows={d.items} page={d} onPage={setRejPage} rowKey={(r) => r.id} columns={[
          { key: 'dataset_type', label: 'Dataset' },
          { key: 'source_row_number', label: 'Line', align: 'right' },
          { key: 'reason', label: 'Reason', render: (v) => <Badge tone="High">{v}</Badge> },
          { key: 'raw_record', label: 'Raw values', wrap: true, render: (v) => <code className="text-[11px] text-ink-muted">{Object.entries(v).map(([k, x]) => `${k}=${x ?? '∅'}`).join('  ')}</code> },
        ]} />}</Async>
      </Card>
    </div>
  )
}

function UploadCard({ types, onUploaded, onError }) {
  const [file, setFile] = useState(null)
  const [dataset, setDataset] = useState('')
  const [busy, setBusy] = useState(false)
  const input = useRef(null)
  const submit = async (e) => {
    e.preventDefault()
    if (!file) return
    setBusy(true)
    const form = new FormData()
    form.append('file', file)
    if (dataset) form.append('dataset_type', dataset)
    try {
      const r = await api.upload('/uploads', form)
      onUploaded(`Uploaded ${r.original_filename} as "${r.dataset_type}". Click "Run ETL" to process it.`)
      setFile(null); if (input.current) input.current.value = ''
    } catch (err) { onError(err.message) } finally { setBusy(false) }
  }
  const spec = types.find((t) => t.name === dataset)
  return (
    <Card title="Upload a file" subtitle="CSV or Excel (.xlsx). Identical files are rejected automatically.">
      <form onSubmit={submit} className="space-y-3">
        <input ref={input} type="file" accept=".csv,.xlsx,.xls" onChange={(e) => setFile(e.target.files[0])} className="block w-full text-sm file:btn-secondary file:mr-3" aria-label="File to upload" />
        <div>
          <label className="label" htmlFor="dataset">Dataset type</label>
          <select id="dataset" className="input" value={dataset} onChange={(e) => setDataset(e.target.value)}>
            <option value="">Detect from file name</option>
            {types.map((t) => <option key={t.name} value={t.name}>{t.label}</option>)}
          </select>
          {spec && <p className="text-[11px] text-ink-muted mt-1">Required columns: {spec.required_columns.join(', ')}</p>}
        </div>
        <button className="btn-primary" disabled={!file || busy}>{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />} Upload</button>
      </form>
    </Card>
  )
}

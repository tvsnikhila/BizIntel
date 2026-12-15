import { BarChart3, Loader2 } from 'lucide-react'
import { useState } from 'react'
import { useAuth } from '../context/AuthContext'

const DEMO = [
  { role: 'Administrator', email: 'admin@bizintel.local' },
  { role: 'Business Analyst', email: 'analyst@bizintel.local' },
  { role: 'Manager', email: 'manager@bizintel.local' },
]

export default function Login() {
  const { login } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setError('')
    try { await login(email, password) } catch (err) { setError(err.message) } finally { setBusy(false) }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between bg-brand-900 text-white p-12">
        <div className="flex items-center gap-2 text-lg font-semibold"><BarChart3 className="h-6 w-6 text-sky-300" /> BizIntel</div>
        <div>
          <h1 className="text-3xl font-semibold leading-tight">From disconnected spreadsheets<br />to decisions.</h1>
          <p className="mt-4 text-slate-300 max-w-md text-sm leading-relaxed">
            Automated ETL, a star-schema warehouse, interactive analytics, forecasting, anomaly detection and explainable
            recommendations for a multi-region retailer.
          </p>
        </div>
        <p className="text-xs text-slate-400">Portfolio project · Meridian Retail is fictional · all data is synthetic</p>
      </div>
      <div className="flex items-center justify-center p-8">
        <form onSubmit={submit} className="w-full max-w-sm space-y-4">
          <div>
            <h2 className="text-xl font-semibold text-ink">Sign in</h2>
            <p className="text-sm text-ink-muted">Use the demo credentials from your <code>.env</code> file.</p>
          </div>
          <div>
            <label className="label" htmlFor="email">Email</label>
            <input id="email" type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" />
          </div>
          <div>
            <label className="label" htmlFor="password">Password</label>
            <input id="password" type="password" className="input" value={password} onChange={(e) => setPassword(e.target.value)} required autoComplete="current-password" />
          </div>
          {error && <div className="rounded-lg bg-red-50 text-red-800 text-sm px-3 py-2" role="alert">{error}</div>}
          <button className="btn-primary w-full justify-center" disabled={busy}>{busy && <Loader2 className="h-4 w-4 animate-spin" />} Sign in</button>
          <div className="rounded-lg bg-slate-100 p-3 text-xs text-ink-muted">
            <div className="font-medium text-ink mb-1">Demo accounts (local only)</div>
            {DEMO.map((d) => (
              <button type="button" key={d.email} onClick={() => setEmail(d.email)} className="block hover:text-brand-600">
                {d.role}: <span className="font-mono">{d.email}</span>
              </button>
            ))}
          </div>
        </form>
      </div>
    </div>
  )
}

import { UserPlus } from 'lucide-react'
import { useState } from 'react'
import { api } from '../api/client'
import DataTable from '../components/DataTable'
import { Async, Badge, Card, PageHeader } from '../components/ui'
import { useAuth } from '../context/AuthContext'
import { useApi } from '../hooks/useApi'
import { formatDateTime } from '../utils/format'

const ROLES = { admin: 'Administrator', analyst: 'Business Analyst', manager: 'Manager' }

export default function UsersPage() {
  const { user: me } = useAuth()
  const users = useApi('/users')
  const [form, setForm] = useState({ email: '', full_name: '', role: 'analyst', password: '' })
  const [msg, setMsg] = useState(null)

  const create = async (e) => {
    e.preventDefault(); setMsg(null)
    try { await api.post('/users', form); setMsg({ ok: true, text: `Created ${form.email}` }); setForm({ email: '', full_name: '', role: 'analyst', password: '' }); users.reload() } catch (err) { setMsg({ ok: false, text: err.message }) }
  }
  const update = async (id, body) => {
    try { await api.patch(`/users/${id}`, body); users.reload() } catch (err) { setMsg({ ok: false, text: err.message }) }
  }

  return (
    <div className="space-y-4">
      <PageHeader title="User Management" subtitle="Role-based access: administrators manage users and data; analysts use analytics and reports; managers see executive views and recommendations" />
      {msg && <div className={`rounded-lg px-3 py-2 text-sm ${msg.ok ? 'bg-emerald-50 text-emerald-800' : 'bg-red-50 text-red-800'}`}>{msg.text}</div>}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <Card title="Add user">
          <form className="space-y-3" onSubmit={create}>
            <div><label className="label" htmlFor="fn">Full name</label><input id="fn" className="input" required minLength={2} value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></div>
            <div><label className="label" htmlFor="em">Email</label><input id="em" type="email" className="input" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            <div><label className="label" htmlFor="rl">Role</label><select id="rl" className="input" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>{Object.entries(ROLES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
            <div><label className="label" htmlFor="pw">Initial password (min 8 chars)</label><input id="pw" type="password" className="input" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></div>
            <button className="btn-primary"><UserPlus className="h-4 w-4" /> Create user</button>
          </form>
        </Card>
        <Card className="xl:col-span-2" title="Users" bodyClass="p-0 pt-2">
          <Async q={users}>{(d) => <DataTable rows={d} rowKey={(r) => r.id} columns={[
            { key: 'full_name', label: 'Name' },
            { key: 'email', label: 'Email' },
            { key: 'role', label: 'Role', render: (v, r) => (
              <select className="rounded-md border border-slate-300 px-2 py-1 text-xs" value={v} disabled={r.id === me.id} onChange={(e) => update(r.id, { role: e.target.value })} aria-label={`Role for ${r.email}`}>
                {Object.entries(ROLES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>) },
            { key: 'is_active', label: 'Status', render: (v) => <Badge tone={v ? 'SUCCESS' : 'FAILED'}>{v ? 'Active' : 'Disabled'}</Badge> },
            { key: 'last_login_at', label: 'Last login', render: formatDateTime },
            { key: 'id', label: '', render: (id, r) => (id === me.id ? <span className="text-xs text-ink-muted">you</span> : (
              <button className="text-xs text-brand-600 hover:underline" onClick={() => update(id, { is_active: !r.is_active })}>{r.is_active ? 'Disable' : 'Enable'}</button>)) },
          ]} />}</Async>
        </Card>
      </div>
    </div>
  )
}

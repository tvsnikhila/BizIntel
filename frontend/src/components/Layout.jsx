import { BarChart3, Boxes, Database, FileSpreadsheet, LayoutDashboard, Lightbulb, LogOut, Menu, TrendingUp, Users, UserCog } from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import FilterBar from './FilterBar'

export const NAV = [
  { key: 'executive', to: '/', label: 'Executive Overview', icon: LayoutDashboard },
  { key: 'sales', to: '/sales', label: 'Sales Analytics', icon: BarChart3 },
  { key: 'customers', to: '/customers', label: 'Customer Analytics', icon: Users },
  { key: 'inventory', to: '/inventory', label: 'Inventory & Operations', icon: Boxes },
  { key: 'forecasting', to: '/forecasting', label: 'Forecasting & Anomalies', icon: TrendingUp },
  { key: 'recommendations', to: '/recommendations', label: 'Recommendations', icon: Lightbulb },
  { key: 'data', to: '/data', label: 'Data Management', icon: Database },
  { key: 'reports', to: '/reports', label: 'Reports', icon: FileSpreadsheet },
  { key: 'users', to: '/users', label: 'User Management', icon: UserCog },
]

// Pages where the global filter bar applies, and which filters are meaningful there
const FILTERS_FOR = {
  '/': undefined, '/sales': undefined, '/customers': undefined, '/reports': undefined,
  '/inventory': ['date', 'region', 'business_unit', 'category'],
}

export default function Layout() {
  const { user, logout, can } = useAuth()
  const [collapsed, setCollapsed] = useState(false)
  const { pathname } = useLocation()
  const showFilters = pathname in FILTERS_FOR
  return (
    <div className="flex min-h-screen">
      <aside className={`${collapsed ? 'w-16' : 'w-60'} shrink-0 bg-brand-900 text-slate-200 transition-all duration-200`}>
        <div className="sticky top-0 h-screen flex flex-col">
        <div className="flex items-center gap-2 h-14 px-4 border-b border-white/10">
          <button onClick={() => setCollapsed((c) => !c)} aria-label="Toggle sidebar" className="p-1 rounded hover:bg-white/10"><Menu className="h-5 w-5" /></button>
          {!collapsed && <span className="font-semibold text-white tracking-tight">Biz<span className="text-sky-300">Intel</span></span>}
        </div>
        <nav className="flex-1 py-3 space-y-0.5 overflow-y-auto">
          {NAV.filter((n) => can(n.key)).map((n) => (
            <NavLink key={n.key} to={n.to} end={n.to === '/'} title={n.label}
              className={({ isActive }) => `flex items-center gap-3 mx-2 px-3 py-2 rounded-lg text-sm ${isActive ? 'bg-white/15 text-white font-medium' : 'hover:bg-white/10'}`}>
              <n.icon className="h-4 w-4 shrink-0" />{!collapsed && <span className="truncate">{n.label}</span>}
            </NavLink>
          ))}
        </nav>
        {!collapsed && <div className="px-4 py-3 text-[11px] text-slate-400 border-t border-white/10">Meridian Retail (fictional)<br />All data is synthetic</div>}
        </div>
      </aside>
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 bg-white border-b border-slate-200 flex items-center justify-between px-6 sticky top-0 z-20">
          <span className="text-xs rounded-full bg-amber-50 text-amber-800 ring-1 ring-amber-200 px-2 py-0.5">Synthetic demo data</span>
          <div className="flex items-center gap-3 text-sm">
            <div className="text-right leading-tight">
              <div className="font-medium text-ink">{user?.full_name}</div>
              <div className="text-xs text-ink-muted capitalize">{user?.role === 'analyst' ? 'Business Analyst' : user?.role === 'admin' ? 'Administrator' : 'Manager'}</div>
            </div>
            <button onClick={logout} className="btn-secondary px-2" title="Sign out" aria-label="Sign out"><LogOut className="h-4 w-4" /></button>
          </div>
        </header>
        {showFilters && <div className="sticky top-14 z-10"><FilterBar show={FILTERS_FOR[pathname]} /></div>}
        <main className="flex-1 p-6"><Outlet /></main>
      </div>
    </div>
  )
}

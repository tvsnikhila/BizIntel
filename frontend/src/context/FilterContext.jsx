import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'
import { useAuth } from './AuthContext'

// Global dashboard filters shared by every page. Changing a filter re-runs
// every query that depends on `params` (see hooks/useApi).
const FilterContext = createContext(null)
const EMPTY = { start_date: '', end_date: '', region: [], business_unit: [], category: [], channel: [] }

export function FilterProvider({ children }) {
  const { user } = useAuth()
  const [options, setOptions] = useState(null)
  const [filters, setFilters] = useState(EMPTY)

  useEffect(() => {
    if (!user) return
    api.get('/filters/options').then((o) => {
      setOptions(o)
      setFilters((f) => ({ ...f, start_date: f.start_date || o.default_start_date || '', end_date: f.end_date || o.default_end_date || '' }))
    }).catch(() => {})
  }, [user])

  const value = useMemo(() => ({
    options,
    filters,
    params: filters,
    setFilter: (key, val) => setFilters((f) => ({ ...f, [key]: val })),
    // drill-down helper: replace one dimension with a single value
    drill: (key, val) => setFilters((f) => ({ ...f, [key]: val ? [val] : [] })),
    reset: () => setFilters({ ...EMPTY, start_date: options?.default_start_date || '', end_date: options?.default_end_date || '' }),
    activeCount: ['region', 'business_unit', 'category', 'channel'].reduce((n, k) => n + filters[k].length, 0),
  }), [options, filters])

  return <FilterContext.Provider value={value}>{children}</FilterContext.Provider>
}

export const useFilters = () => useContext(FilterContext)

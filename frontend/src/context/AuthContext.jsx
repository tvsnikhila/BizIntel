import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, setUnauthorizedHandler, tokenStore } from '../api/client'

const AuthContext = createContext(null)

// What each role may see (mirrors the backend's authorisation rules)
export const ROLE_PAGES = {
  admin: ['executive', 'sales', 'customers', 'inventory', 'forecasting', 'recommendations', 'data', 'reports', 'users'],
  analyst: ['executive', 'sales', 'customers', 'inventory', 'forecasting', 'recommendations', 'data', 'reports'],
  manager: ['executive', 'recommendations'],
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  const logout = useCallback(() => { tokenStore.clear(); setUser(null) }, [])

  useEffect(() => {
    setUnauthorizedHandler(logout)
    if (!tokenStore.get()) { setLoading(false); return }
    api.get('/auth/me').then(setUser).catch(logout).finally(() => setLoading(false))
  }, [logout])

  const login = async (email, password) => {
    const data = await api.login(email, password)
    tokenStore.set(data.access_token)
    setUser(data.user)
    return data.user
  }

  const can = (page) => !!user && ROLE_PAGES[user.role]?.includes(page)

  return <AuthContext.Provider value={{ user, loading, login, logout, can }}>{children}</AuthContext.Provider>
}

export const useAuth = () => useContext(AuthContext)

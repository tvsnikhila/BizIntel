import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Loading } from './components/ui'
import { useAuth } from './context/AuthContext'
import Customers from './pages/Customers'
import DataManagement from './pages/DataManagement'
import Executive from './pages/Executive'
import Forecasting from './pages/Forecasting'
import Inventory from './pages/Inventory'
import Login from './pages/Login'
import Recommendations from './pages/Recommendations'
import Reports from './pages/Reports'
import Sales from './pages/Sales'
import UsersPage from './pages/Users'

// Route guard: hides pages the user's role may not access (backend enforces it too)
function Guard({ page, children }) {
  const { can } = useAuth()
  return can(page) ? children : <Navigate to="/" replace />
}

export default function App() {
  const { user, loading } = useAuth()
  if (loading) return <Loading height="100vh" />
  if (!user) return <Routes><Route path="*" element={<Login />} /></Routes>
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Executive />} />
        <Route path="sales" element={<Guard page="sales"><Sales /></Guard>} />
        <Route path="customers" element={<Guard page="customers"><Customers /></Guard>} />
        <Route path="inventory" element={<Guard page="inventory"><Inventory /></Guard>} />
        <Route path="forecasting" element={<Guard page="forecasting"><Forecasting /></Guard>} />
        <Route path="recommendations" element={<Guard page="recommendations"><Recommendations /></Guard>} />
        <Route path="data" element={<Guard page="data"><DataManagement /></Guard>} />
        <Route path="reports" element={<Guard page="reports"><Reports /></Guard>} />
        <Route path="users" element={<Guard page="users"><UsersPage /></Guard>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  )
}

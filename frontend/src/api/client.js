// Thin fetch wrapper: adds the JWT, serialises filters, normalises errors.
const BASE = import.meta.env.VITE_API_BASE || '/api/v1'
const TOKEN_KEY = 'bizintel_token'

export const tokenStore = {
  get() { try { return localStorage.getItem(TOKEN_KEY) } catch { return null } },
  set(t) { try { localStorage.setItem(TOKEN_KEY, t) } catch { /* storage unavailable */ } },
  clear() { try { localStorage.removeItem(TOKEN_KEY) } catch { /* ignore */ } },
}

let onUnauthorized = () => {}
export function setUnauthorizedHandler(fn) { onUnauthorized = fn }

export class ApiError extends Error {
  constructor(message, status, details) { super(message); this.status = status; this.details = details }
}

// {a: 1, region: ['NORTH','EAST']} -> "a=1&region=NORTH&region=EAST"
export function toQuery(params = {}) {
  const q = new URLSearchParams()
  Object.entries(params).forEach(([k, v]) => {
    if (v === null || v === undefined || v === '') return
    if (Array.isArray(v)) v.forEach((x) => q.append(k, x))
    else q.append(k, v)
  })
  const s = q.toString()
  return s ? `?${s}` : ''
}

async function request(path, { method = 'GET', body, params, form, raw } = {}) {
  const headers = {}
  const token = tokenStore.get()
  if (token) headers.Authorization = `Bearer ${token}`
  let payload
  if (form) payload = form
  else if (body !== undefined) { headers['Content-Type'] = 'application/json'; payload = JSON.stringify(body) }
  const res = await fetch(`${BASE}${path}${toQuery(params)}`, { method, headers, body: payload })
  if (res.status === 401) { onUnauthorized(); }
  if (!res.ok) {
    let message = `Request failed (${res.status})`
    let details
    try {
      const data = await res.json()
      message = data?.error?.message || (typeof data?.detail === 'string' ? data.detail : null)
        || (Array.isArray(data?.detail) ? data.detail.map((d) => `${d.loc?.slice(-1)[0]}: ${d.msg}`).join('; ') : message)
      details = data?.error?.details
    } catch { /* not JSON */ }
    throw new ApiError(message, res.status, details)
  }
  if (raw) return res
  if (res.status === 204) return null
  return res.json()
}

export const api = {
  get: (path, params) => request(path, { params }),
  post: (path, body, params) => request(path, { method: 'POST', body, params }),
  patch: (path, body) => request(path, { method: 'PATCH', body }),
  upload: (path, form) => request(path, { method: 'POST', form }),
  async login(email, password) {
    const form = new URLSearchParams({ username: email, password })
    const res = await fetch(`${BASE}/auth/login`, { method: 'POST', body: form })
    const data = await res.json().catch(() => ({}))
    if (!res.ok) throw new ApiError(data?.error?.message || data?.detail || 'Login failed', res.status)
    return data
  },
  async download(path, params, fallbackName) {
    const res = await request(path, { params, raw: true })
    const blob = await res.blob()
    const cd = res.headers.get('Content-Disposition') || ''
    const name = /filename="([^"]+)"/.exec(cd)?.[1] || fallbackName
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove()
    URL.revokeObjectURL(url)
  },
}

import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'

// Fetch `path` whenever it or `params` change. Returns {data, loading, error, reload}.
export function useApi(path, params, { enabled = true } = {}) {
  const [state, setState] = useState({ data: null, loading: !!enabled, error: null })
  const key = JSON.stringify([path, params])
  const counter = useRef(0)

  const load = useCallback(() => {
    if (!enabled || !path) return
    const id = ++counter.current
    setState((s) => ({ ...s, loading: true, error: null }))
    api.get(path, params)
      .then((data) => { if (id === counter.current) setState({ data, loading: false, error: null }) })
      .catch((error) => { if (id === counter.current) setState({ data: null, loading: false, error }) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled])

  useEffect(() => { load() }, [load])
  return { ...state, reload: load }
}

import { useCallback, useEffect, useRef, useState } from 'react'

const BASE = import.meta.env.VITE_API_URL || ''
const cache = new Map()
// Saved copy of each page's last data, so a reload paints instantly and then refreshes quietly.
const SAVED = 'bs-c:'
function saved(path) {
  if (cache.has(path)) return cache.get(path)
  try { const v = localStorage.getItem(SAVED + path); if (v) { const d = JSON.parse(v); cache.set(path, d); return d } } catch { /* ignore */ }
  return undefined
}
function save(path, d) {
  cache.set(path, d)
  try { const v = JSON.stringify(d); if (v.length < 300000) localStorage.setItem(SAVED + path, v) } catch { /* storage full or blocked */ }
}

// Online (Netlify + Render free plan) the backend sleeps when idle and takes up to a minute to wake.
const HOSTED = typeof location !== 'undefined' && !/^(localhost|127\.|192\.168\.|10\.)/.test(location.hostname)
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

export async function api(path, opts = {}, attempt = 0) {
  try {
    return await call(path, opts)
  } catch (e) {
    // while the hosted server is waking up, quietly try again (GET only, up to ~75 s)
    if (HOSTED && e.waking && (opts.method || 'GET') === 'GET' && attempt < 5) {
      await sleep(15000)
      return api(path, opts, attempt + 1)
    }
    throw e
  }
}

async function call(path, { method = 'GET', body, form } = {}) {
  const opts = { method, headers: {} }
  if (form) opts.body = form
  else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  let res
  try {
    res = await fetch(BASE + path, opts)
  } catch {
    throw new Error('Cannot reach the BreatheSmart server. Start the backend (see README) and try again.')
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`
    let isJson = false
    try { const j = await res.json(); isJson = true; msg = j.detail || msg } catch { /* not JSON */ }
    // the dev/preview server answers 500/502/504 with no JSON when the backend is not running
    if (!isJson && [500, 502, 503, 504].includes(res.status)) {
      const err = new Error(HOSTED
        ? 'The server is waking up (free hosting sleeps when idle). This takes up to a minute; please wait or try again.'
        : 'Cannot reach the BreatheSmart server. Start the backend: in the backend folder run .venv\\Scripts\\Activate.ps1 then python -m uvicorn app.main:app --port 8000')
      err.waking = true
      throw err
    }
    throw new Error(msg)
  }
  const type = res.headers.get('content-type') || ''
  return type.includes('json') ? res.json() : res.text()
}

/** GET with an in-memory cache so moving between pages feels instant. */
export function useApi(path, { deps = [], skip = false } = {}) {
  const [data, setData] = useState(() => (path ? saved(path) : undefined))
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(!data && !skip)
  const alive = useRef(true)
  useEffect(() => {
    alive.current = true // set again on remount (React StrictMode mounts twice in development)
    return () => { alive.current = false }
  }, [])

  const load = useCallback(async () => {
    if (!path || skip) return
    setLoading(true); setError(null)
    try {
      const d = await api(path)
      save(path, d)
      if (alive.current) setData(d)
    } catch (e) {
      if (alive.current) setError(e.message)
    } finally {
      if (alive.current) setLoading(false)
    }
  }, [path, skip])

  // `deps` lets a page reload this data when something else changes (e.g. the location).
  useEffect(() => { load() }, [load, ...deps]) // eslint-disable-line react-hooks/exhaustive-deps

  // The server answered instantly without AI (ai_pending) and is writing the AI version now:
  // ask again shortly and swap it in, without showing a loading state.
  const tries = useRef(0)
  useEffect(() => {
    if (!data?.ai_pending || !path) { tries.current = 0; return }
    if (tries.current >= 6) return
    const t = setTimeout(async () => {
      tries.current += 1
      try { const d = await api(path); save(path, d); if (alive.current) setData(d) } catch { /* keep what we have */ }
    }, 4000)
    return () => clearTimeout(t)
  }, [data, path])
  return { data, error, loading: loading && data === undefined, refreshing: loading, reload: load, setData }
}

export function clearCache() {
  cache.clear()
  try { Object.keys(localStorage).filter((k) => k.startsWith(SAVED)).forEach((k) => localStorage.removeItem(k)) } catch { /* ignore */ }
}

/** POST-style AI action with loading/error state. */
export function useAction(fn) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const run = useCallback(async (...args) => {
    setLoading(true); setError(null)
    try { const d = await fn(...args); setData(d); return d }
    catch (e) { setError(e.message) }
    finally { setLoading(false) }
  }, [fn])
  return { data, error, loading, run, setData }
}

export const hhmm = (t) => (t ? String(t).slice(11, 16) : '')
export const dayName = (t) => new Date(String(t).slice(0, 10) + 'T12:00').toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric' })
export const BANDS = [
  { max: 50, name: 'Good', color: '#55A84F' }, { max: 100, name: 'Satisfactory', color: '#A3C853' },
  { max: 200, name: 'Moderate', color: '#E8C441' }, { max: 300, name: 'Poor', color: '#F29C33' },
  { max: 400, name: 'Very poor', color: '#E5482F' }, { max: 999, name: 'Severe', color: '#A8261C' },
]
export const bandOf = (aqi) => BANDS.find((b) => (aqi ?? 0) <= b.max) || BANDS[5]
export const titleCase = (s) => String(s || '').replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())

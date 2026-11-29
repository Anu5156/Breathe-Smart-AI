import { createContext, lazy, Suspense, useContext, useEffect, useMemo, useState } from 'react'
import { NavLink, Route, Routes } from 'react-router-dom'
import { Bell, Bot, CalendarClock, CloudSun, Crosshair, Gauge, Home, Leaf, LineChart, Map, MapPin, Settings, Users, Wind } from 'lucide-react'
import { api, clearCache, useApi } from './api'
import { AqiPill, Skeleton, ToastProvider } from './components/ui'
import { T } from './i18n'

// Each page is its own download. The dashboard starts downloading right away; the rest are fetched
// quietly once the first screen is up, so switching pages later is instant.
const PAGES = {
  dashboard: () => import('./pages/Dashboard'), weather: () => import('./pages/Weather'),
  assistant: () => import('./pages/Assistant'), family: () => import('./pages/Family'),
  indoor: () => import('./pages/Indoor'), planner: () => import('./pages/Planner'),
  map: () => import('./pages/MapPage'), impact: () => import('./pages/Impact'),
  community: () => import('./pages/Community'), predictions: () => import('./pages/Predictions'),
  settings: () => import('./pages/Settings'),
}
const dashboardChunk = PAGES.dashboard()
const Dashboard = lazy(() => dashboardChunk)
const Weather = lazy(PAGES.weather)
const Assistant = lazy(PAGES.assistant)
const Family = lazy(PAGES.family)
const Indoor = lazy(PAGES.indoor)
const Planner = lazy(PAGES.planner)
const MapPage = lazy(PAGES.map)
const Impact = lazy(PAGES.impact)
const Community = lazy(PAGES.community)
const Predictions = lazy(PAGES.predictions)
const SettingsPage = lazy(PAGES.settings)

function prefetchPages() {
  const idle = window.requestIdleCallback || ((f) => setTimeout(f, 1200))
  idle(() => Object.values(PAGES).forEach((load, i) => setTimeout(() => load().catch(() => {}), i * 150)))
}

/** Shown for the moment a page's code is still arriving: a thin progress line and the page's outline. */
function PageLoading() {
  return (
    <div className="page-loading" role="status" aria-label="Loading page">
      <div className="page-bar" />
      <div className="pl-head"><Skeleton h={34} style={{ width: '38%' }} /><Skeleton h={16} style={{ width: '55%', marginTop: 10 }} /></div>
      <div className="pl-grid"><Skeleton h={220} /><Skeleton h={220} /></div>
      <Skeleton h={160} className="mt-18" />
    </div>
  )
}

const NAV = [
  ['/', 'dashboard', Gauge], ['/weather', 'weather', CloudSun], ['/assistant', 'assistant', Bot], ['/family', 'family', Users], ['/indoor', 'indoor', Home],
  ['/planner', 'planner', CalendarClock], ['/map', 'map', Map], ['/impact', 'impact', Leaf], ['/community', 'community', Wind],
  ['/predictions', 'predictions', LineChart], ['/settings', 'settings', Settings],
]

function AccuracyChip({ loc }) {
  if (!loc) return null
  if (loc.source === 'ip') return <span className="chip warn hide-sm" title="Approximate: allow location for street-level accuracy">≈ city level</span>
  if (loc.source !== 'device' || loc.accuracy_m == null) return null
  const m = Number(loc.accuracy_m)
  const txt = m < 1000 ? `±${Math.round(m)} m` : `±${(m / 1000).toFixed(1)} km`
  return <span className={`chip hide-sm ${m <= 200 ? 'ok' : m <= 2000 ? '' : 'warn'}`} title="How precise the detected location is">{txt}</span>
}

export const AppCtx = createContext(null)
export const useApp = () => useContext(AppCtx)

export default function App() {
  const health = useApi('/api/health')
  const air = useApi('/api/air/current')
  const settings = useApi('/api/settings')
  const alerts = useApi('/api/alerts')
  const [lang, setLang] = useState('en')
  const [geo, setGeo] = useState({ state: 'idle', msg: '' }) // idle | ask | locating | analysing | done | error
  const geoPref = () => { try { return localStorage.getItem('bs-geo') } catch { return null } }
  const setGeoPref = (v) => { try { localStorage.setItem('bs-geo', v) } catch { /* ignore */ } }

  const [dataKey, setDataKey] = useState(0)
  /** New place: drop old data and remount the open page so it loads the new place's data (no full page reload). */
  function switchPlace() {
    clearCache()
    air.setData(undefined) // never show the old place's reading while the new one loads
    health.reload(); air.reload(); settings.reload(); alerts.reload()
    setDataKey((k) => k + 1)
    setTimeout(() => setGeo({ state: 'idle', msg: '' }), 4000)
  }

  /** Read the device position, and if it moved >2 km (or force), analyse the air at the new spot. */
  // quiet = the automatic check on every page load: no banner unless you actually moved
  async function detectLocation(force = false, quiet = false) {
    if (!('geolocation' in navigator)) { if (quiet) return; setGeo({ state: 'error', msg: 'This browser cannot share location. Set your city in Settings.' }); return }
    if (!quiet) setGeo({ state: 'locating', msg: 'Finding your location…' })
    navigator.geolocation.getCurrentPosition(async (pos) => {
      setGeoPref('allow')
      const { latitude: lat, longitude: lon, accuracy } = pos.coords
      const cur = settings.data?.location
      const km = cur ? Math.hypot((lat - cur.lat) * 111, (lon - cur.lon) * 111 * Math.cos(lat * Math.PI / 180)) : 99
      if (!force && km < 2 && cur?.source === 'device') { setGeo({ state: 'idle', msg: '' }); return }
      setGeo({ state: 'analysing', msg: 'Analysing the air at your location…' })
      try {
        const r = await api('/api/location/detect', { method: 'POST', body: { lat, lon, accuracy: Math.round(accuracy) } })
        clearCache()
        setGeo({ state: 'done', msg: `Now showing ${r.location.city}: AQI ${r.aqi} (${r.band})` })
        switchPlace() // every page re-reads data for the new place, without reloading the app
      } catch (e) { setGeo({ state: 'error', msg: e.message }) }
    }, (err) => {
      if (quiet && settings.data?.location?.source === 'device') return // keep the last precise spot silently
      if (err.code === 1) setGeoPref('deny')
      ipFallback(err.code === 1 ? 'Location permission is off' : 'The device could not find its position')
    }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 60 * 1000 }) // GPS / Wi-Fi positioning, at most 1 min old
  }

  /** Backup: city-level location from the internet connection, when precise location is unavailable. */
  async function ipFallback(why) {
    if (settings.data?.location?.source === 'ip' || settings.data?.location?.source === 'device') {
      setGeo({ state: 'error', msg: `${why}. Showing your last known location. Allow location in the browser for street-level accuracy.` }); return
    }
    setGeo({ state: 'analysing', msg: `${why}; estimating your city from the internet connection…` })
    try {
      const r = await api('/api/location/ip', { method: 'POST' })
      clearCache()
      setGeo({ state: 'done', msg: `Approximate location: ${r.location.city} (city level). Allow location for street-level accuracy.` })
      switchPlace()
    } catch (e) { setGeo({ state: 'error', msg: e.message }) }
  }

  // The area name is looked up in the background after "Detect"; pick it up when it arrives
  const here = settings.data?.location
  const waitingForName = here?.source === 'device' && !here?.place?.label
  const reloadSettings = settings.reload
  useEffect(() => {
    if (!waitingForName) return
    const ids = [4000, 10000, 20000].map((ms) => setTimeout(reloadSettings, ms))
    return () => ids.forEach(clearTimeout)
  }, [here?.updated, waitingForName, reloadSettings])

  // On open: ask once; afterwards re-check silently (re-analyses only if you moved > 2 km)
  useEffect(() => {
    if (!settings.data) return
    const pref = geoPref()
    const precise = settings.data.location?.source === 'device'
    if (pref === 'allow') detectLocation(false, true)
    else if (!pref || (!precise && pref !== 'deny')) setGeo({ state: 'ask', msg: '' })
    // Runs once, when the settings first arrive; detectLocation is deliberately not a dependency
    // (it is recreated on every render and would ask for the location again and again).
  }, [!!settings.data]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => { prefetchPages() }, [])
  useEffect(() => { if (settings.data?.profile?.language) setLang(settings.data.profile.language) }, [settings.data])
  useEffect(() => {
    if (air.data?.band?.color) document.documentElement.style.setProperty('--band', air.data.band.color)
  }, [air.data])
  // hourly refresh, matching the backend's update cycle
  const reloadAir = air.reload
  const reloadAlerts = alerts.reload
  useEffect(() => {
    const id = setInterval(() => { reloadAir(); reloadAlerts() }, 30 * 60 * 1000)
    return () => clearInterval(id)
  }, [reloadAir, reloadAlerts])

  const ctx = useMemo(() => ({
    health: health.data, air: air.data, settings: settings.data, lang, alerts: alerts.data,
    refresh: () => { health.reload(); air.reload(); settings.reload(); alerts.reload() },
    detectLocation,
    setLang: async (l) => { setLang(l); await api('/api/settings', { method: 'PUT', body: { profile: { language: l } } }) },
    // Rebuilt only when the data changes; the helper functions inside always use the latest hooks.
  }), [health.data, air.data, settings.data, lang, alerts.data]) // eslint-disable-line react-hooks/exhaustive-deps
  const t = T[lang] || T.en
  const warnCount = (alerts.data?.alerts || []).filter((a) => a.severity === 'warning' || a.severity === 'critical').length

  return (
    <AppCtx.Provider value={ctx}>
      <ToastProvider>
        <div className="shell">
          <aside className="side" aria-label="Main navigation">
            <NavLink to="/" className="brand">
              <img src="/icon.svg" width="34" height="34" alt="" />
              <span><b>BreatheSmart</b><small>Clean-air family assistant</small></span>
            </NavLink>
            <nav className="nav">
              {NAV.map(([to, key, Icon]) => (
                <NavLink key={to} to={to} end={to === '/'}><Icon size={18} />{t[key]}</NavLink>
              ))}
            </nav>
            <div className="side-foot">
              <div><span className="air-dot" />{air.data ? `AQI ${air.data.aqi} · ${air.data.band.name}` : 'Loading air…'}</div>
              <div className="mt-6">{health.error ? 'Cannot reach the server. Is the backend running?'
                : !health.data ? 'AI: connecting…' : `AI: ${health.data.model || 'offline mode'}`}</div>
            </div>
          </aside>
          <div className="main">
            <header className="topbar">
              <div className="where"><MapPin size={17} /><span title={({ device: 'Detected from this device (GPS / Wi-Fi)', ip: 'Estimated from your internet connection (city level)' })[settings.data?.location?.source] || 'Set manually'}>{settings.data?.location?.city || '…'}</span>
                <AccuracyChip loc={settings.data?.location} />
                <button className="btn quiet sm" onClick={() => detectLocation(true)} disabled={geo.state === 'locating' || geo.state === 'analysing'}
                        aria-label="Detect my location" title="Detect my location"><Crosshair size={15} /><span className="hide-sm">Detect</span></button>
                {air.data && <AqiPill aqi={air.data.aqi} />}
                {air.data?.simulated && <span className="chip sim">Simulated data</span>}
              </div>
              <div className="right">
                <select className="input" style={{ width: 'auto', padding: '6px 10px' }} value={lang} aria-label="Language"
                        onChange={(e) => ctx.setLang(e.target.value)}>
                  <option value="en">English</option><option value="hi">हिन्दी</option><option value="kn">ಕನ್ನಡ</option>
                </select>
                <NavLink to="/settings?tab=alerts" className="btn quiet sm" aria-label={`${warnCount} alerts`}>
                  <Bell size={16} />{warnCount}
                </NavLink>
              </div>
            </header>
            {geo.state === 'ask' && (
              <div className="geo-bar" role="dialog" aria-label="Use your location">
                <Crosshair size={18} />
                <span>Use your current location? BreatheSmart will analyse the air, forecast and risks exactly where you are.</span>
                <button className="btn sm" onClick={() => detectLocation(true)}>Use my location</button>
                <button className="btn sm quiet" onClick={() => { setGeoPref('deny'); setGeo({ state: 'idle', msg: '' }) }}>Not now</button>
              </div>
            )}
            {['locating', 'analysing', 'done', 'error'].includes(geo.state) && geo.msg && (
              <div className={`geo-bar ${geo.state === 'error' ? 'err' : ''}`} role="status">
                {geo.state === 'locating' || geo.state === 'analysing' ? <span className="spin" /> : <Crosshair size={18} />}
                <span>{geo.msg}</span>
                {geo.state === 'error' && <button className="btn sm quiet" onClick={() => setGeo({ state: 'idle', msg: '' })}>Dismiss</button>}
              </div>
            )}
            <main className="content" key={dataKey}>
              <Suspense fallback={<PageLoading />}>
                <Routes>
                  <Route path="/" element={<Dashboard />} />
                  <Route path="/weather" element={<Weather />} />
                  <Route path="/assistant" element={<Assistant />} />
                  <Route path="/family" element={<Family />} />
                  <Route path="/indoor" element={<Indoor />} />
                  <Route path="/planner" element={<Planner />} />
                  <Route path="/map" element={<MapPage />} />
                  <Route path="/impact" element={<Impact />} />
                  <Route path="/community" element={<Community />} />
                  <Route path="/predictions" element={<Predictions />} />
                  <Route path="/settings" element={<SettingsPage />} />
                </Routes>
              </Suspense>
            </main>
          </div>
          <nav className="mobile-nav" aria-label="Main navigation">
            {NAV.map(([to, key, Icon]) => <NavLink key={to} to={to} end={to === '/'}><Icon size={18} />{t[key]}</NavLink>)}
          </nav>
        </div>
      </ToastProvider>
    </AppCtx.Provider>
  )
}

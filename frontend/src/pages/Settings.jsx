import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Bell, Check, X } from 'lucide-react'
import { useApp } from '../App'
import { api, clearCache, titleCase, useApi } from '../api'
import { ErrorBox, PageHead, Panel, Seg, Skeleton, useToast } from '../components/ui'

const CITIES = [['New Delhi', 28.6139, 77.209], ['Noida', 28.5355, 77.391], ['Gurugram', 28.4595, 77.0266], ['Lucknow', 26.8467, 80.9462],
  ['Kolkata', 22.5726, 88.3639], ['Mumbai', 19.076, 72.8777], ['Bengaluru', 12.9716, 77.5946], ['Chennai', 13.0827, 80.2707]]

export default function Settings() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') || 'profile'
  return (
    <>
      <PageHead title="Settings" sub="Your place, lifestyle, alerts and privacy. Institutions manage reports and users under Admin.">
        <Seg value={tab} onChange={(t) => setParams({ tab: t })} label="Settings sections"
             options={[['profile', 'Profile'], ['alerts', 'Alerts'], ['privacy', 'Privacy'], ['admin', 'Admin'], ['system', 'System']]} />
      </PageHead>
      {tab === 'profile' && <Profile />}
      {tab === 'alerts' && <Alerts />}
      {tab === 'privacy' && <Privacy />}
      {tab === 'admin' && <Admin />}
      {tab === 'system' && <System />}
    </>
  )
}

function Profile() {
  const { settings, refresh, detectLocation } = useApp()
  const toast = useToast()
  const [p, setP] = useState(null)
  const [q, setQ] = useState('')
  const [err, setErr] = useState(null)
  useEffect(() => { if (settings) setP(settings.profile) }, [settings])
  if (!p) return <Skeleton h={300} />
  const set = (k, num) => (e) => setP({ ...p, [k]: num ? +e.target.value : e.target.value })

  async function setLoc(city, lat, lon) {
    await api('/api/settings', { method: 'PUT', body: { location: { city, lat, lon } } })
    clearCache(); refresh(); toast(`Location set to ${city}. Forecast model retrains for this place.`)
  }
  async function search() {
    setErr(null)
    try { const g = await api(`/api/geocode?q=${encodeURIComponent(q)}`); await setLoc(q, g.lat, g.lon) } catch (e) { setErr(e.message) }
  }
  function gps() { detectLocation(true) }
  async function save() {
    await api('/api/settings', { method: 'PUT', body: { profile: p } }); clearCache(); refresh(); toast('Profile saved')
  }

  return (
    <div className="grid g2">
      <Panel title="Location" note={`Now: ${settings.location.city} (${settings.location.lat.toFixed(3)}, ${settings.location.lon.toFixed(3)})`}>
        <div className="row" style={{ flexWrap: 'nowrap' }}>
          <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search a city or area" onKeyDown={(e) => e.key === 'Enter' && search()} />
          <button className="btn" onClick={search}>Set</button>
        </div>
        <ErrorBox error={err} />
        <div className="row mt">{CITIES.map(([c, la, lo]) => <button key={c} className="chip" style={{ border: 0, cursor: 'pointer' }} onClick={() => setLoc(c, la, lo)}>{c}</button>)}</div>
        <button className="btn quiet mt" onClick={gps}>Use my current location</button>
      </Panel>
      <Panel title="Lifestyle" note="Used for personalised plans and carbon calculations">
        <div className="grid g2" style={{ gap: 12 }}>
          <label className="field">Your name<input value={p.name || ''} onChange={set('name')} /></label>
          <label className="field">Home type<select value={p.home_type} onChange={set('home_type')}>{['apartment', 'independent house', 'hostel / PG'].map((x) => <option key={x}>{x}</option>)}</select></label>
          <label className="field">Vehicle<select value={p.vehicle} onChange={set('vehicle')}>{['petrol_car', 'diesel_car', 'cng_car', 'ev_car', 'two_wheeler', 'none'].map((x) => <option key={x} value={x}>{titleCase(x)}</option>)}</select></label>
          <label className="field">Car km per week<input type="number" value={p.car_km_per_week} onChange={set('car_km_per_week', true)} /></label>
          <label className="field">Electricity kWh/month<input type="number" value={p.kwh_per_month} onChange={set('kwh_per_month', true)} /></label>
          <label className="field">Cooking fuel<select value={p.cooking_fuel} onChange={set('cooking_fuel')}>{['lpg', 'induction', 'png', 'biomass'].map((x) => <option key={x}>{x}</option>)}</select></label>
          <label className="field">Diet<select value={p.diet} onChange={set('diet')}>{['vegan', 'vegetarian', 'eggetarian', 'non_vegetarian'].map((x) => <option key={x} value={x}>{titleCase(x)}</option>)}</select></label>
          <label className="field">Waste kg/week<input type="number" value={p.waste_kg_week} onChange={set('waste_kg_week', true)} /></label>
        </div>
        <button className="btn mt" onClick={save}>Save profile</button>
      </Panel>
    </div>
  )
}

function Alerts() {
  const a = useApi('/api/alerts')
  const toast = useToast()
  const [ai, setAi] = useState(null)
  if (!a.data) return <Skeleton h={300} />
  const prefs = a.data.prefs

  async function update(next) {
    await api('/api/settings', { method: 'PUT', body: { alert_prefs: next } }); a.reload()
  }
  async function notify() {
    if (!('Notification' in window)) return toast('This browser does not support notifications.')
    const perm = await Notification.requestPermission()
    if (perm !== 'granted') return toast('Notifications are blocked for this site.')
    const top = a.data.alerts[0]
    new Notification(top ? top.title : 'BreatheSmart is set up', { body: top?.body || 'You will get air alerts here.', icon: '/icon.svg' })
  }
  async function aiText() { setAi(await api('/api/alerts?ai=true')) }
  const list = ai?.alerts || a.data.alerts

  return (
    <div className="grid g2">
      <Panel title="Active alerts" action={<div className="row"><button className="btn sm quiet" onClick={aiText}>Rewrite with AI</button><button className="btn sm" onClick={notify}><Bell size={14} />Push to this device</button></div>}>
        <div className="list">{list.map((x, i) => (
          <div key={i}><div className="between"><b style={{ fontSize: 14.5 }}>{x.title}</b><span className="chip">{x.code} · {x.audience}</span></div><p className="faint mt-s">{x.body}</p></div>))}</div>
      </Panel>
      <Panel title="Alert rules" note="15 rules run on every hourly update">
        <label className="field">PM2.5 warning threshold: <b>{prefs.pm25_threshold} µg/m³</b>
          <input type="range" min="30" max="250" step="10" value={prefs.pm25_threshold} onChange={(e) => update({ ...prefs, pm25_threshold: +e.target.value })} /></label>
        <div className="list mt">{a.data.rules.map((r) => (
          <label key={r.code} className="between" style={{ cursor: 'pointer' }}>
            <span><b style={{ fontSize: 14 }}>{r.code} {r.name}</b><div className="faint">{r.condition}</div></span>
            <input type="checkbox" checked={r.enabled} onChange={(e) => update({ ...prefs, enabled: e.target.checked ? [...prefs.enabled, r.code] : prefs.enabled.filter((c) => c !== r.code) })} />
          </label>))}</div>
      </Panel>
    </div>
  )
}

function Privacy() {
  const { settings, refresh } = useApp()
  const toast = useToast()
  if (!settings) return <Skeleton h={200} />
  const p = settings.profile
  async function set(k, v) { await api('/api/settings', { method: 'PUT', body: { profile: { [k]: v } } }); refresh(); toast('Privacy setting saved') }
  return (
    <div className="grid g2">
      <Panel title="Consent" note="You decide what the app may use">
        <div className="list">
          {[['consent_location', 'Use my location for air data and routes'], ['consent_health', 'Use family health conditions for risk scores'],
            ['coarse_location', 'Share only approximate location (~1 km) in community reports'], ['notifications', 'Send me alerts']].map(([k, l]) => (
            <label key={k} className="between" style={{ cursor: 'pointer' }}><span>{l}</span><input type="checkbox" checked={!!p[k]} onChange={(e) => set(k, e.target.checked)} /></label>))}
        </div>
      </Panel>
      <Panel title="Your data" note="Download everything the app stores">
        <div className="row">{['reports', 'ledger', 'exposure', 'trips', 'air'].map((k) => <a key={k} className="btn quiet sm" href={`/api/export/${k}.csv`}>{titleCase(k)} CSV</a>)}</div>
        <p className="faint mt">Data stays in the local database on your server (backend/breathesmart.db). Health fields are only used for risk scoring and are never sent to community or city feeds.</p>
      </Panel>
    </div>
  )
}

function Admin() {
  const o = useApi('/api/admin/overview')
  const users = useApi('/api/admin/users')
  const reps = useApi('/api/community/reports')
  const toast = useToast()
  async function review(r, status) {
    await api(`/api/community/reports/${r.id}`, { method: 'PATCH', body: { status } }); reps.reload(); o.reload(); toast(`Report ${status}`)
  }
  async function role(u, r) { await api(`/api/admin/users/${u.id}`, { method: 'PATCH', body: { role: r } }); users.reload() }
  const pending = (reps.data || []).filter((r) => r.status === 'pending')
  return (
    <>
      {!o.data ? <Skeleton h={120} /> : (
        <div className="grid g4">
          <Panel><div className="stat"><div className="v">{o.data.aqi}</div><div className="l">AQI now ({o.data.band})</div></div></Panel>
          <Panel><div className="stat"><div className="v">{o.data.reports_by_status.reduce((s, x) => s + x.n, 0)}</div><div className="l">Reports · {pending.length} awaiting review</div></div></Panel>
          <Panel><div className="stat"><div className="v">{o.data.volunteers}</div><div className="l">Volunteers in {o.data.campaigns} campaigns</div></div></Panel>
          <Panel><div className="stat"><div className="v">{o.data.co2_saved_kg}<small>kg</small></div><div className="l">Community CO₂ avoided</div></div></Panel>
        </div>
      )}
      <div className="grid g2 mt">
        <Panel title="Report verification queue" note="AI label and confidence help you decide">
          {pending.length === 0 ? <p className="empty">Nothing waiting. New reports appear here.</p> : <div className="list">{pending.map((r) => (
            <div key={r.id} className="between" style={{ alignItems: 'flex-start' }}>
              <div className="row" style={{ flexWrap: 'nowrap', alignItems: 'flex-start' }}>
                {r.image && <img className="report-img" src={`/uploads/${r.image}`} alt="" />}
                <span><b>{titleCase(r.kind)}</b><div style={{ fontSize: 14 }}>{r.description}</div><div className="faint">AI: {r.ai_label ? `${titleCase(r.ai_label)} ${Math.round(r.ai_confidence * 100)}%` : 'no photo'}</div></span>
              </div>
              <div className="row" style={{ gap: 6 }}><button className="btn sm" onClick={() => review(r, 'verified')}><Check size={14} />Verify</button><button className="btn sm danger" onClick={() => review(r, 'rejected')}><X size={14} />Reject</button></div>
            </div>))}</div>}
        </Panel>
        <Panel title="Users and institutions" note="Roles decide which dashboard each group sees">
          {!users.data ? <Skeleton h={200} /> : <table className="t"><thead><tr><th>Name</th><th>Area</th><th>Role</th></tr></thead><tbody>{users.data.map((u) => (
            <tr key={u.id}><td>{u.name}</td><td>{u.community}</td><td><select className="input" style={{ padding: '4px 8px' }} value={u.role} onChange={(e) => role(u, e.target.value)}>
              {['citizen', 'family_admin', 'school', 'college', 'workplace', 'rwa', 'ngo', 'community', 'municipal', 'super_admin'].map((r) => <option key={r} value={r}>{titleCase(r)}</option>)}</select></td></tr>))}</tbody></table>}
        </Panel>
        <Panel title="Data and sensor health">
          {o.data && <>
            <p>Source: {o.data.data_source}{o.data.simulated ? ' (simulated)' : ''}. Last fetch {o.data.last_fetch.replace('T', ' ')}.</p>
            <table className="t mt"><thead><tr><th>Sensor room</th><th>Samples</th><th>Indoor/outdoor</th><th>Status</th></tr></thead>
              <tbody>{o.data.sensor_health.length ? o.data.sensor_health.map((s) => <tr key={s.room}><td>{s.room}</td><td>{s.samples}</td><td>{s.io_ratio}</td><td><span className={`chip ${s.status === 'ok' ? 'ok' : 'warn'}`}>{s.status}</span></td></tr>)
                : <tr><td colSpan="4" className="faint">No live sensors yet. Run iot/simulator.py or connect an ESP32.</td></tr>}</tbody></table>
            <b className="mt" style={{ display: 'block', fontSize: 14 }}>Recent anomalies</b>
            {o.data.anomalies.map((e) => <p key={e.time} className="faint">{e.time.replace('T', ' ').slice(0, 16)} · {e.kind} · PM2.5 {e.pm25}</p>)}
          </>}
        </Panel>
        <Panel title="Municipal and smart-city feed" note="Aggregated and anonymised for schools, RWAs, NGOs and the city">
          <div className="row"><a className="btn quiet sm" href="/api/smartcity" target="_blank" rel="noreferrer">Open JSON feed</a><a className="btn quiet sm" href="/api/export/reports.csv">Ward report CSV</a></div>
          {o.data && <table className="t mt"><thead><tr><th>Issue</th><th>Reports</th></tr></thead><tbody>{o.data.reports_by_kind.map((k) => <tr key={k.kind}><td>{titleCase(k.kind)}</td><td>{k.n}</td></tr>)}</tbody></table>}
        </Panel>
      </div>
    </>
  )
}

function System() {
  const { health } = useApp()
  if (!health) return <Skeleton h={200} />
  return (
    <div className="grid g2">
      <Panel title="AI engine">
        <p><b>{health.model ? `${health.model} connected` : 'Offline AI mode'}</b></p>
        <p className="muted mt-s">{health.model ? `Agents, plans, explanations, vision and translations use ${health.model}; the backend switches to the other provider automatically if one fails. Numbers still come from the ML models and calculators.`
          : 'Add GEMINI_API_KEY or GROQ_API_KEY to backend/.env and restart the backend to enable generative answers, vision checks and multilingual replies. The ML forecaster, calculators and retrieval already work offline.'}</p>
        <a className="btn quiet sm mt" href="/api/health/ai" target="_blank" rel="noreferrer">Test AI connection</a>
      </Panel>
      <Panel title="Data">
        <p><b>{health.data_source}</b></p>
        <p className="muted mt-s">Air quality and weather come from Open-Meteo (CAMS model + weather, no key needed). If the server has no internet, simulated data keeps the app working and every screen says so.</p>
      </Panel>
      <Panel title="Connect a sensor" className="span2">
        <p className="muted">Flash <code>iot/esp32_air_sensor/esp32_air_sensor.ino</code> to an ESP32 with a PMS5003, MH-Z19B and DHT22, or run <code>python iot/simulator.py</code>. Readings post to <code>/api/iot/readings</code> and replace the modelled values in Indoor Air.</p>
      </Panel>
    </div>
  )
}

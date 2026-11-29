import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Circle, CircleMarker, MapContainer, Polyline, Popup, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet'
import { Route as RouteIcon } from 'lucide-react'
import { useApp } from '../App'
import { api, BANDS, bandOf, titleCase, useAction, useApi } from '../api'
import { ErrorBox, PageHead, Panel, SimTag, Skeleton } from '../components/ui'

import { BaseLayers, BaseToggle, SmoothAqi } from '../components/MapBits'

const GoogleMapView = lazy(() => import('../components/GoogleMapView'))
const GOOGLE_KEY = (import.meta.env.VITE_GOOGLE_MAPS_KEY || '').trim()

const MODES = [['petrol_car', 'Car'], ['two_wheeler', 'Two-wheeler'], ['cycle', 'Cycle'], ['walk', 'Walk'], ['bus', 'Bus'], ['metro', 'Metro']]
const KIND_COLOR = { garbage_burning: '#C0392B', construction_dust: '#B7791F', vehicle_smoke: '#4A5663', industrial_smoke: '#6C3483', crop_burning: '#A04000' }

function Picker({ onPick }) {
  const ref = useRef(onPick)
  ref.current = onPick // handlers are registered once, so read the latest callback from a ref
  useMapEvents({ click: (e) => ref.current({ lat: e.latlng.lat, lon: e.latlng.lng }) })
  return null
}

/** US-EPA AQI colours (used by monitoring stations). */
const usColor = (v) => (v <= 50 ? '#2E9E4F' : v <= 100 ? '#E8C441' : v <= 150 ? '#F29C33' : v <= 200 ? '#E5482F' : v <= 300 ? '#8E3B9E' : '#7E1F23')

const nearest = (pts, p) => pts?.reduce((best, q) => ((q.lat - p.lat) ** 2 + (q.lon - p.lon) ** 2 < (best.lat - p.lat) ** 2 + (best.lon - p.lon) ** 2 ? q : best), pts[0])

/** Shows which place a typed name was matched to, with the other matches one click away. */
function Resolved({ label, p, onPick }) {
  const [open, setOpen] = useState(false)
  if (!p) return null
  const short = (n) => (n || '').split(',').slice(0, 3).join(',')
  return (
    <div className="resolved-row">
      <div><span className="faint">{label}:</span> <b>{p.name ? short(p.name) : `${p.lat.toFixed(4)}, ${p.lon.toFixed(4)}`}</b>
        {p.km != null && <span className="faint"> · {p.km} km from you</span>}</div>
      {p.alternatives?.length > 0 && (
        <>
          <button type="button" className="linkish" onClick={() => setOpen(!open)}>{open ? 'Hide other matches' : 'Wrong place? See other matches'}</button>
          {open && (
            <div className="alts">
              {p.alternatives.map((x) => (
                <button key={`${x.lat},${x.lon}`} type="button" className="alt" onClick={() => { setOpen(false); onPick(x) }}>
                  {short(x.name)}{x.km != null && <span className="faint"> · {x.km} km</span>}
                </button>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  )
}

/** Zoom the map to show the whole trip after routes are scored. */
function FitTo({ a, b }) {
  const map = useMap()
  useEffect(() => {
    if (a && b) map.fitBounds([[a.lat, a.lon], [b.lat, b.lon]], { padding: [60, 60], maxZoom: 14 })
  }, [a?.lat, a?.lon, b?.lat, b?.lon]) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

export default function MapPage() {
  const { settings } = useApp()
  const grid = useApi('/api/air/grid')
  const reports = useApi('/api/community/reports')
  const [layers, setLayers] = useState({ heat: true, reports: true, hotspots: true, stations: true, samples: false, satellite: false })
  const hot = useApi(`/api/community/hotspots?samples=${layers.samples}`)
  const stations = useApi('/api/air/stations')
  const satDate = new Date(Date.now() - 2 * 86400000).toISOString().slice(0, 10)
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [pts, setPts] = useState({ a: null, b: null })
  const [mode, setMode] = useState('petrol_car')
  const [sel, setSel] = useState(0)
  const [base, setBase] = useState('streets')
  const [gFail, setGFail] = useState(null) // reason Google Maps could not be used (then OpenStreetMap is shown)
  const useGoogle = GOOGLE_KEY && !gFail
  const cmp = useAction((over = {}) => api('/api/routes/compare', {
    method: 'POST', body: { from: over.from || pts.a || from, to: over.to || pts.b || to, mode } }))
  /** User picked a different match for a typed place: use it and score the routes again. */
  function choose(which, place) {
    const p = { lat: place.lat, lon: place.lon, name: place.name }
    if (which === 'from') { setPts((x) => ({ ...x, a: p })); setFrom(place.name.split(',').slice(0, 2).join(',')) }
    else { setPts((x) => ({ ...x, b: p })); setTo(place.name.split(',').slice(0, 2).join(',')) }
    setSel(0)
    cmp.run({ [which]: p, [which === 'from' ? 'to' : 'from']: which === 'from' ? cmp.data?.to : cmp.data?.from })
  }
  const loc = settings?.location
  if (!loc) return <Skeleton h={560} />
  const step = grid.data?.points?.length > 1 ? (grid.data.span || 0.12) / ((grid.data.n || 7) - 1) : 0

  function pick(p) {
    if (!pts.a || (pts.a && pts.b)) { setPts({ a: p, b: null }); setFrom(`${p.lat.toFixed(4)}, ${p.lon.toFixed(4)}`); setTo('') }
    else { setPts({ ...pts, b: p }); setTo(`${p.lat.toFixed(4)}, ${p.lon.toFixed(4)}`) }
  }
  const routes = cmp.data?.routes || []

  return (
    <>
      <PageHead title="Pollution Map" sub="Hotspots, citizen reports and the AQI field. Click two points on the map (or type places) to find the cleanest route.">
        <span className="chip" title={gFail || ''}>{useGoogle ? 'Google Maps' : 'OpenStreetMap'}</span>
        {grid.data && (grid.data.live ? <span className="chip ok">Live AQI</span> : <SimTag on label="Indicative AQI (offline)" />)}
      </PageHead>
      {gFail && GOOGLE_KEY && <div className="error-box" style={{ marginBottom: 14 }}>{gFail}</div>}
      <ErrorBox error={grid.error} retry={grid.reload} />
      <div className="grid" style={{ gridTemplateColumns: 'minmax(0, 1fr) 360px' }}>
        <div className="map-wrap">
          {useGoogle ? (
            <Suspense fallback={<Skeleton h={560} />}>
              <GoogleMapView apiKey={GOOGLE_KEY} center={loc} gridPoints={grid.data?.points} step={step} layers={layers}
                             reports={reports.data} hotspots={hot.data} routes={routes} sel={sel} onSelectRoute={setSel}
                             pts={pts} onPick={pick} satDate={satDate} onFail={setGFail} />
            </Suspense>
          ) : (
          <MapContainer center={[loc.lat, loc.lon]} zoom={12} style={{ height: '100%' }} scrollWheelZoom>
            <BaseLayers kind={base} />
            {layers.satellite && (
              <TileLayer key={satDate} opacity={0.6} maxNativeZoom={6} maxZoom={18}
                         attribution="Aerosol optical depth: NASA GIBS / MODIS"
                         url={`https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/MODIS_Combined_Value_Added_AOD/default/${satDate}/GoogleMapsCompatible_Level6/{z}/{y}/{x}.png`} />
            )}
            <Picker onPick={pick} />
            <CircleMarker center={[loc.lat, loc.lon]} radius={9} pathOptions={{ color: '#fff', weight: 3, fillColor: '#2C5A85', fillOpacity: 1 }}>
              <Tooltip direction="top" offset={[0, -8]}>You are here{grid.data ? ` · AQI about ${Math.round(nearest(grid.data.points, loc)?.aqi ?? grid.data.base_aqi)}` : ''}</Tooltip>
            </CircleMarker>
            {layers.heat && grid.data && <SmoothAqi points={grid.data.points} n={grid.data.n || 7} span={grid.data.span || 0.12} opacity={base === 'satellite' ? 0.4 : 0.42} />}
            {layers.hotspots && hot.data?.map((h) => (
              <Circle key={h.id} center={[h.lat, h.lon]} radius={700} bubblingMouseEvents pathOptions={{ color: '#C0392B', dashArray: '6 6', fillOpacity: 0.06 }}>
                <Popup><b>Hotspot</b><br />{h.reports} reports · mainly {titleCase(h.main_issue)}</Popup>
              </Circle>
            ))}
            {layers.reports && reports.data?.filter((r) => layers.samples || !r.sample).map((r) => (
              <CircleMarker key={r.id} center={[r.lat, r.lon]} radius={7} pathOptions={{ color: '#fff', weight: 2, fillColor: KIND_COLOR[r.kind] || '#4A5663', fillOpacity: 1 }}>
                <Popup><b>{titleCase(r.kind)}</b>{r.sample && <i> (sample)</i>}<br />{r.description}<br /><i>{r.status}</i>{r.image && <><br /><img src={`/uploads/${r.image}`} alt="" width="160" /></>}</Popup>
              </CircleMarker>
            ))}
            {layers.stations && stations.data?.items?.map((st) => (
              <CircleMarker key={`${st.lat},${st.lon}`} center={[st.lat, st.lon]} radius={13}
                            pathOptions={{ color: '#fff', weight: 2, fillColor: usColor(st.us_aqi), fillOpacity: 0.95 }}>
                <Tooltip permanent direction="center" className="station-label">{st.us_aqi}</Tooltip>
                <Popup><b>{st.name}</b><br />AQI {st.us_aqi} (US-EPA scale){st.time && <><br />Updated {String(st.time).replace("T", " ").slice(0, 16)}</>}<br /><i>Ground monitoring station</i></Popup>
              </CircleMarker>
            ))}
            {routes.map((r, i) => (
              <Polyline key={r.id} positions={r.coords} eventHandlers={{ click: () => setSel(i) }}
                        pathOptions={{ color: i === sel ? (i === 0 ? '#3E8E41' : '#2C5A85') : '#8C97A3', weight: i === sel ? 6 : 4, opacity: i === sel ? 0.95 : 0.6 }} />
            ))}
            {cmp.data && <FitTo a={cmp.data.from} b={cmp.data.to} />}
            {!pts.a && cmp.data?.from && <CircleMarker center={[cmp.data.from.lat, cmp.data.from.lon]} radius={8} pathOptions={{ color: '#18222E', fillColor: '#fff', fillOpacity: 1, weight: 3 }}><Tooltip>Start: {cmp.data.from.name}</Tooltip></CircleMarker>}
            {!pts.b && cmp.data?.to && <CircleMarker center={[cmp.data.to.lat, cmp.data.to.lon]} radius={8} pathOptions={{ color: '#18222E', fillColor: '#18222E', fillOpacity: 1 }}><Tooltip>End: {cmp.data.to.name}</Tooltip></CircleMarker>}
            {pts.a && <CircleMarker center={[pts.a.lat, pts.a.lon]} radius={8} pathOptions={{ color: '#18222E', fillColor: '#fff', fillOpacity: 1, weight: 3 }} />}
            {pts.b && <CircleMarker center={[pts.b.lat, pts.b.lon]} radius={8} pathOptions={{ color: '#18222E', fillColor: '#18222E', fillOpacity: 1 }} />}
          </MapContainer>
          )}
          {!useGoogle && <BaseToggle value={base} onChange={setBase} />}
          {layers.heat && grid.data && (
            <div className="map-legend">
              <b>AQI</b>{BANDS.map((b) => <span key={b.name}><i style={{ background: b.color }} />{b.name}</span>)}
              <span className="faint">Range here {grid.data.min_aqi}–{grid.data.max_aqi}</span>
            </div>
          )}
          {grid.loading && !grid.data && <div className="map-loading">Loading air quality around you…</div>}
        </div>

        <div className="stack" style={{ gap: 18 }}>
          <Panel title="Clean route finder">
            <div className="stack">
              <label className="field">From<input value={from} onChange={(e) => { setFrom(e.target.value); setPts((p) => ({ ...p, a: null })) }} placeholder="Click the map or type a place" /></label>
              <label className="field">To<input value={to} onChange={(e) => { setTo(e.target.value); setPts((p) => ({ ...p, b: null })) }} placeholder="e.g. India Gate, New Delhi" /></label>
              <label className="field">Travel by<select value={mode} onChange={(e) => setMode(e.target.value)}>{MODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
              <button className="btn" disabled={cmp.loading || !(from && to)} onClick={() => { setSel(0); cmp.run() }}><RouteIcon size={16} />{cmp.loading ? 'Scoring routes…' : 'Compare routes'}</button>
            </div>
            <ErrorBox error={cmp.error} />
            {cmp.data?.from && (
              <div className="resolved mt-s">
                <Resolved label="From" p={cmp.data.from} onPick={(x) => choose('from', x)} />
                <Resolved label="To" p={cmp.data.to} onPick={(x) => choose('to', x)} />
              </div>
            )}
          </Panel>
          <Panel title="Layers">
            <div className="stack">
              {[['heat', 'AQI field (air-quality model)'], ['stations', 'Monitoring stations (measured)'], ['hotspots', 'Hotspot clusters'],
                ['reports', 'Citizen reports'], ['samples', 'Include sample reports (demo data)'], ['satellite', 'Satellite aerosol (NASA MODIS, 2 days ago)']].map(([k, l]) => (
                <label key={k} className="check"><input type="checkbox" checked={layers[k]} onChange={(e) => setLayers({ ...layers, [k]: e.target.checked })} />{l}</label>
              ))}
            </div>
            {grid.data && <p className="faint mt">{grid.data.method} The model works at about 10 km resolution, so it shows the area's air, not single streets.</p>}
            {stations.data && !stations.data.enabled && <p className="faint mt-s">{stations.data.note}</p>}
            {stations.data?.enabled && <p className="faint mt-s">{stations.data.error || `${stations.data.items.length} monitoring stations within ~50 km · ${stations.data.source}. Station values use the ${stations.data.scale} scale.`}</p>}
          </Panel>
        </div>
      </div>

      {cmp.data && (
        <div className="grid g2 mt">
          <Panel title="Routes by exposure" note={cmp.data.method} action={<SimTag on={cmp.data.simulated_routing} label="Offline routing" />}>
            <table className="t">
              <thead><tr><th>Route</th><th>Distance</th><th>Time</th><th>Avg AQI</th><th>Exposure</th><th>CO₂</th></tr></thead>
              <tbody>
                {routes.map((r, i) => (
                  <tr key={r.id} className={i === 0 ? 'best' : ''} onClick={() => setSel(i)} style={{ cursor: 'pointer' }}>
                    <td><b>{i === 0 ? 'Cleanest' : `Option ${i + 1}`}</b>{i === 0 && r.exposure_saving_pct > 0 && <div className="faint">{r.exposure_saving_pct}% less exposure</div>}</td>
                    <td>{r.km} km</td><td>{r.minutes} min</td><td>{r.avg_aqi}</td><td>{r.exposure}</td><td>{r.co2_kg} kg</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
          <Panel title="Same trip, other ways" note="CO₂ and exposure for each mode on the cleanest route">
            <table className="t">
              <thead><tr><th>Mode</th><th>Time</th><th>CO₂</th><th>Saved vs car</th><th>Exposure</th></tr></thead>
              <tbody>{cmp.data.modes.map((m) => <tr key={m.mode}><td>{titleCase(m.mode)}</td><td>{m.minutes} min</td><td>{m.co2_kg} kg</td><td>{m.co2_saved_kg} kg</td><td>{m.exposure_aqi_hours}</td></tr>)}</tbody>
            </table>
          </Panel>
        </div>
      )}
    </>
  )
}

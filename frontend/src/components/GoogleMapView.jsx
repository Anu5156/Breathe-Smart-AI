import { useEffect, useRef, useState } from 'react'
import { bandOf, titleCase } from '../api'

// Google Maps version of the Pollution Map. Used when VITE_GOOGLE_MAPS_KEY is set in frontend/.env.
// If the key is missing or Google rejects it, MapPage falls back to the free OpenStreetMap map.

let loading = null
function loadGoogleMaps(key) {
  if (window.google?.maps?.Map) return Promise.resolve(window.google.maps)
  if (!loading) {
    loading = new Promise((resolve, reject) => {
      window.__bsGoogleMapsReady = () => resolve(window.google.maps)
      const s = document.createElement('script')
      s.src = `https://maps.googleapis.com/maps/api/js?key=${encodeURIComponent(key)}&v=weekly&callback=__bsGoogleMapsReady`
      s.async = true
      s.onerror = () => { loading = null; reject(new Error('Google Maps could not load (check the internet connection).')) }
      document.head.appendChild(s)
    })
  }
  return loading
}

const esc = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])
const KIND_COLOR = { garbage_burning: '#C0392B', construction_dust: '#B7791F', vehicle_smoke: '#4A5663', industrial_smoke: '#6C3483', crop_burning: '#A04000' }

export default function GoogleMapView({ apiKey, center, gridPoints, step, layers, reports, hotspots, routes, sel, onSelectRoute,
  pts, onPick, satDate, onFail }) {
  const div = useRef(null)
  const map = useRef(null)
  const info = useRef(null)
  const drawn = useRef({ heat: [], hot: [], reports: [], routes: [], pts: [] })
  const pickRef = useRef(onPick)
  const selRef = useRef(onSelectRoute)
  pickRef.current = onPick
  selRef.current = onSelectRoute
  const [ready, setReady] = useState(false)

  // load the API and create the map once
  useEffect(() => {
    let cancelled = false
    window.gm_authFailure = () => onFail?.('Google rejected the Maps API key, so the free OpenStreetMap map is shown instead.')
    loadGoogleMaps(apiKey).then((g) => {
      if (cancelled || !div.current) return
      map.current = new g.Map(div.current, {
        center: { lat: center.lat, lng: center.lon }, zoom: 12, clickableIcons: false, streetViewControl: false,
        mapTypeControl: true, fullscreenControl: true, gestureHandling: 'greedy',
      })
      info.current = new g.InfoWindow()
      map.current.addListener('click', (e) => pickRef.current?.({ lat: e.latLng.lat(), lon: e.latLng.lng() }))
      setReady(true)
    }).catch((e) => onFail?.(e.message))
    return () => { cancelled = true }
  }, [apiKey]) // eslint-disable-line react-hooks/exhaustive-deps

  // follow location changes
  useEffect(() => { if (ready) map.current.panTo({ lat: center.lat, lng: center.lon }) }, [ready, center.lat, center.lon])

  const clear = (k) => { drawn.current[k].forEach((o) => o.setMap(null)); drawn.current[k] = [] }
  const popup = (html, pos) => { info.current.setContent(`<div style="font-family:system-ui;max-width:240px">${html}</div>`); info.current.setPosition(pos); info.current.open(map.current) }

  // AQI field
  useEffect(() => {
    if (!ready) return
    clear('heat')
    if (!layers.heat || !gridPoints) return
    const g = window.google.maps
    drawn.current.heat = gridPoints.map((p) => new g.Rectangle({
      map: map.current, clickable: false, strokeWeight: 0, fillColor: bandOf(p.aqi).color, fillOpacity: 0.32,
      bounds: { north: p.lat + step, south: p.lat - step, east: p.lon + step, west: p.lon - step },
    }))
  }, [ready, layers.heat, gridPoints, step])

  // hotspot clusters
  useEffect(() => {
    if (!ready) return
    clear('hot')
    if (!layers.hotspots || !hotspots) return
    const g = window.google.maps
    drawn.current.hot = hotspots.map((h) => {
      const c = new g.Circle({ map: map.current, center: { lat: h.lat, lng: h.lon }, radius: 700, strokeColor: '#C0392B',
        strokeOpacity: 0.8, strokeWeight: 1.5, fillColor: '#C0392B', fillOpacity: 0.06 })
      c.addListener('click', () => popup(`<b>Hotspot</b><br>${h.reports} reports · mainly ${esc(titleCase(h.main_issue))}`, { lat: h.lat, lng: h.lon }))
      return c
    })
  }, [ready, layers.hotspots, hotspots])

  // citizen reports
  useEffect(() => {
    if (!ready) return
    clear('reports')
    if (!layers.reports || !reports) return
    const g = window.google.maps
    drawn.current.reports = reports.map((r) => {
      const m = new g.Marker({ map: map.current, position: { lat: r.lat, lng: r.lon }, title: titleCase(r.kind),
        icon: { path: g.SymbolPath.CIRCLE, scale: 7, fillColor: KIND_COLOR[r.kind] || '#4A5663', fillOpacity: 1, strokeColor: '#fff', strokeWeight: 2 } })
      m.addListener('click', () => popup(`<b>${esc(titleCase(r.kind))}</b><br>${esc(r.description)}<br><i>${esc(r.status)}</i>` +
        (r.image ? `<br><img src="/uploads/${esc(r.image)}" alt="" width="200" style="margin-top:6px;border-radius:6px">` : ''), { lat: r.lat, lng: r.lon }))
      return m
    })
  }, [ready, layers.reports, reports])

  // compared routes: cleanest is green, selected is bold
  useEffect(() => {
    if (!ready) return
    clear('routes')
    if (!routes?.length) return
    const g = window.google.maps
    drawn.current.routes = routes.map((r, i) => {
      const on = i === sel
      const line = new g.Polyline({ map: map.current, path: r.coords.map(([lat, lng]) => ({ lat, lng })), zIndex: on ? 10 : 1,
        strokeColor: on ? (i === 0 ? '#3E8E41' : '#2C5A85') : '#8C97A3', strokeOpacity: on ? 0.95 : 0.6, strokeWeight: on ? 6 : 4 })
      line.addListener('click', () => selRef.current?.(i))
      return line
    })
    const b = new g.LatLngBounds()
    routes[sel]?.coords.forEach(([lat, lng]) => b.extend({ lat, lng }))
    if (!b.isEmpty()) map.current.fitBounds(b, 60)
  }, [ready, routes, sel])

  // picked start / end points
  useEffect(() => {
    if (!ready) return
    clear('pts')
    const g = window.google.maps
    ;[['a', '#fff', 'Start'], ['b', '#18222E', 'Destination']].forEach(([k, fill, title]) => {
      if (!pts[k]) return
      drawn.current.pts.push(new g.Marker({ map: map.current, position: { lat: pts[k].lat, lng: pts[k].lon }, title,
        icon: { path: g.SymbolPath.CIRCLE, scale: 8, fillColor: fill, fillOpacity: 1, strokeColor: '#18222E', strokeWeight: 3 } }))
    })
  }, [ready, pts])

  // NASA satellite aerosol layer (tiles exist up to zoom 6)
  useEffect(() => {
    if (!ready) return
    const g = window.google.maps
    const ov = map.current.overlayMapTypes
    for (let i = ov.getLength() - 1; i >= 0; i--) if (ov.getAt(i)?.name === 'aod') ov.removeAt(i)
    if (!layers.satellite) return
    ov.push(new g.ImageMapType({
      name: 'aod', tileSize: new g.Size(256, 256), opacity: 0.6, maxZoom: 18,
      getTileUrl: (c, z) => (z > 6 ? null : `https://gibs.earthdata.nasa.gov/wmts/epsg3857/best/MODIS_Combined_Value_Added_AOD/default/${satDate}/GoogleMapsCompatible_Level6/${z}/${c.y}/${c.x}.png`),
    }))
  }, [ready, layers.satellite, satDate])

  return <div ref={div} style={{ height: '100%', width: '100%' }} role="region" aria-label="Google map of air quality, reports and routes" />
}

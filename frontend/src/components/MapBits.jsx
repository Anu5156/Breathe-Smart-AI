import { useMemo } from 'react'
import { ImageOverlay, TileLayer } from 'react-leaflet'

/** Base maps that need no API key: OpenStreetMap streets, or Esri satellite imagery with Esri road and place labels on top. */
export function BaseLayers({ kind = 'streets' }) {
  if (kind === 'satellite') {
    return (
      <>
        <TileLayer key="sat" maxZoom={19}
                   attribution="Imagery &copy; Esri, Maxar, Earthstar Geographics"
                   url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}" />
        <TileLayer key="roads" maxZoom={19} attribution="Roads &copy; Esri"
                   url="https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}" />
        <TileLayer key="labels" maxZoom={19} attribution="Places &copy; Esri"
                   url="https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}" />
      </>
    )
  }
  return (
    <TileLayer key="streets" maxZoom={19} attribution="&copy; OpenStreetMap contributors"
               url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
  )
}

export function BaseToggle({ value, onChange }) {
  return (
    <div className="map-base" role="radiogroup" aria-label="Map style">
      {[['streets', 'Map'], ['satellite', 'Satellite']].map(([k, l]) => (
        <button key={k} type="button" role="radio" aria-checked={value === k} className={value === k ? 'on' : ''}
                onClick={() => onChange(k)}>{l}</button>
      ))}
    </div>
  )
}

// Continuous AQI colour scale through the CPCB band colours
const STOPS = [[0, [85, 168, 79]], [50, [85, 168, 79]], [100, [163, 200, 83]], [200, [232, 196, 65]],
  [300, [242, 156, 51]], [400, [229, 72, 47]], [500, [168, 38, 28]]]
function aqiRgb(v) {
  for (let i = 1; i < STOPS.length; i++) {
    const [a, ca] = STOPS[i - 1]; const [b, cb] = STOPS[i]
    if (v <= b) { const t = (v - a) / (b - a || 1); return ca.map((c, k) => Math.round(c + (cb[k] - c) * Math.max(0, t))) }
  }
  return STOPS[STOPS.length - 1][1]
}

/**
 * Smooth AQI surface: the n×n grid values are blended (bilinear) into a soft image, like a weather radar,
 * instead of hard squares. Edges fade out so it sits naturally on the map.
 */
export function SmoothAqi({ points, n, span, opacity = 0.55 }) {
  const img = useMemo(() => {
    if (!points?.length || !n) return null
    const g = []
    for (let i = 0; i < n; i++) g.push(points.slice(i * n, i * n + n).map((p) => p.aqi))
    if (g.some((r) => r.length !== n)) return null
    const W = 220, H = 220
    const cv = document.createElement('canvas'); cv.width = W; cv.height = H
    const ctx = cv.getContext('2d'); const im = ctx.createImageData(W, H)
    for (let y = 0; y < H; y++) {
      // row 0 of the image is the north edge = last grid row (grid rows go south -> north)
      const fy = (1 - y / (H - 1)) * (n - 1); const y0 = Math.min(n - 2, Math.floor(fy)); const ty = fy - y0
      for (let x = 0; x < W; x++) {
        const fx = (x / (W - 1)) * (n - 1); const x0 = Math.min(n - 2, Math.floor(fx)); const tx = fx - x0
        const v = (g[y0][x0] * (1 - tx) + g[y0][x0 + 1] * tx) * (1 - ty) + (g[y0 + 1][x0] * (1 - tx) + g[y0 + 1][x0 + 1] * tx) * ty
        const [r, gg, b] = aqiRgb(v)
        const edge = Math.min(x, y, W - 1 - x, H - 1 - y) / (W * 0.12) // fade the outer 12%
        const k = (y * W + x) * 4
        im.data[k] = r; im.data[k + 1] = gg; im.data[k + 2] = b; im.data[k + 3] = Math.round(255 * Math.min(1, edge))
      }
    }
    ctx.putImageData(im, 0, 0)
    return cv.toDataURL()
  }, [points, n])
  if (!img) return null
  const lats = points.map((p) => p.lat); const lons = points.map((p) => p.lon)
  const pad = span / (n - 1)
  const bounds = [[Math.min(...lats) - pad, Math.min(...lons) - pad], [Math.max(...lats) + pad, Math.max(...lons) + pad]]
  return <ImageOverlay url={img} bounds={bounds} opacity={opacity} interactive={false} className="aqi-surface" />
}

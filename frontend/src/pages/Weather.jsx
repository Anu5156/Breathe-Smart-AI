import { Cloud, CloudDrizzle, CloudFog, CloudLightning, CloudMoon, CloudRain, CloudSnow, CloudSun, Crosshair, Droplets,
  ExternalLink, Eye, Gauge, Moon, Navigation, Sun, Sunrise, Sunset, Umbrella, Wind } from 'lucide-react'
import { useState } from 'react'
import { Circle, CircleMarker, MapContainer, Tooltip } from 'react-leaflet'
import { BaseLayers, BaseToggle } from '../components/MapBits'
import { useApp } from '../App'
import { dayName, hhmm, useApi } from '../api'
import { ErrorBox, PageHead, Panel, SimTag, Skeleton } from '../components/ui'

const MAPS_KEY = import.meta.env.VITE_GOOGLE_MAPS_KEY

export function WeatherIcon({ icon, day = 1, size = 22, ...rest }) {
  const I = { clear: day ? Sun : Moon, partly: day ? CloudSun : CloudMoon, cloudy: Cloud, fog: CloudFog, drizzle: CloudDrizzle,
    rain: CloudRain, snow: CloudSnow, storm: CloudLightning }[icon] || Cloud
  const color = { clear: day ? '#E0A100' : '#7A8CB8', partly: day ? '#D9A21B' : '#7A8CB8', rain: '#2C5A85', drizzle: '#4F7FAF',
    storm: '#6C3483', snow: '#7FA7C9', fog: '#8C97A3', cloudy: '#7A8591' }[icon] || '#7A8591'
  return <I size={size} color={color} aria-hidden="true" {...rest} />
}

/**
 * Map of the place. Works with no API key: OpenStreetMap streets (CARTO tiles) through Leaflet.
 * If VITE_GOOGLE_MAPS_KEY is set in frontend/.env, the official Google Maps Embed API is used instead.
 */
export function GoogleMap({ lat, lon, zoom = 14, height = 360, title = 'Map of your location', aqi, color }) {
  const [base, setBase] = useState('satellite')
  const gmaps = `https://www.google.com/maps/search/?api=1&query=${lat},${lon}`
  if (MAPS_KEY) {
    return (
      <iframe title={title} src={`https://www.google.com/maps/embed/v1/place?key=${MAPS_KEY}&q=${lat},${lon}&zoom=${zoom}`}
              width="100%" height={height} loading="lazy" referrerPolicy="no-referrer-when-downgrade"
              style={{ border: 0, borderRadius: 14, display: 'block' }} allowFullScreen />
    )
  }
  return (
    <div style={{ position: 'relative' }}>
      <MapContainer key={`${lat},${lon}`} center={[lat, lon]} zoom={zoom} scrollWheelZoom={false}
                    style={{ height, borderRadius: 14 }} aria-label={title}>
        <BaseLayers kind={base} />
        {color && <Circle center={[lat, lon]} radius={900} pathOptions={{ stroke: false, fillColor: color, fillOpacity: 0.22 }} />}
        <CircleMarker center={[lat, lon]} radius={9} pathOptions={{ color: '#fff', weight: 3, fillColor: '#2C5A85', fillOpacity: 1 }}>
          <Tooltip direction="top" offset={[0, -8]} permanent={aqi != null}>{aqi != null ? `You · AQI ${aqi}` : 'You are here'}</Tooltip>
        </CircleMarker>
      </MapContainer>
      <BaseToggle value={base} onChange={setBase} />
      <a className="btn sm map-open" href={gmaps} target="_blank" rel="noreferrer"><ExternalLink size={14} />Open in Google Maps</a>
    </div>
  )
}

const t1 = (v) => (v == null ? '—' : Math.round(v))
const uvLabel = (uv) => (uv == null ? '' : uv < 3 ? 'Low' : uv < 6 ? 'Moderate' : uv < 8 ? 'High' : uv < 11 ? 'Very high' : 'Extreme')

export default function Weather() {
  const { settings, detectLocation, air } = useApp()
  const w = useApi('/api/weather', { deps: [settings?.location?.lat, settings?.location?.lon] })
  const loc = settings?.location
  const d = w.data
  const c = d?.current
  const today = d?.daily?.[0]

  return (
    <>
      <PageHead title="Weather" sub="Live weather where you are, and what it means for the air you breathe.">
        {d && <SimTag on={d.simulated} />}
        <button className="btn quiet" onClick={() => detectLocation(true)}><Crosshair size={16} />Detect my location</button>
        {loc && <a className="btn ghost" href={`https://www.google.com/maps/search/?api=1&query=${loc.lat},${loc.lon}`} target="_blank" rel="noreferrer"><ExternalLink size={16} />Open in Google Maps</a>}
      </PageHead>
      <ErrorBox error={w.error} retry={w.reload} />

      <div className="grid g2">
        {!c ? <Skeleton h={360} style={{ borderRadius: 22 }} /> : (
          <section className={`wx-hero ${c.is_day ? 'day' : 'night'}`} aria-label="Current weather">
            <div className="wx-place">{loc?.city}{loc?.accuracy_m ? <span> · ±{loc.accuracy_m < 1000 ? `${Math.round(loc.accuracy_m)} m` : `${(loc.accuracy_m / 1000).toFixed(1)} km`}</span> : null}</div>
            <div className="wx-now">
              <WeatherIcon icon={c.icon} day={c.is_day} size={76} />
              <div className="wx-temp">{t1(c.temp)}<sup>°C</sup></div>
              <div className="wx-side">
                <div>Rain: {c.precip_mm ?? 0} mm</div>
                <div>Humidity: {t1(c.humidity)}%</div>
                <div>Wind: {t1(c.wind_kmh)} km/h {c.wind_compass}</div>
              </div>
            </div>
            <div className="wx-desc">{c.desc}</div>
            <div className="wx-sub">Feels like {t1(c.feels_like)}° {today && <>· High {t1(today.max)}° · Low {t1(today.min)}°</>}</div>
            {today && (
              <div className="wx-facts">
                <span><Umbrella size={15} /> Rain {today.rain_pct ?? 0}%</span>
                {today.uv != null && <span><Sun size={15} /> UV {Math.round(today.uv)} {uvLabel(today.uv)}</span>}
                <span><Sunrise size={15} /> {hhmm(today.sunrise)}</span>
                <span><Sunset size={15} /> {hhmm(today.sunset)}</span>
              </div>
            )}
            <div className="wx-updated">Updated {hhmm(c.time)} · {d.source}</div>
          </section>
        )}
        <Panel title="Map" note={loc ? `${loc.lat.toFixed(4)}, ${loc.lon.toFixed(4)}` : ''} style={{ padding: 12 }}>
          {loc ? <GoogleMap lat={loc.lat} lon={loc.lon} aqi={air?.aqi} color={air?.band?.color} /> : <Skeleton h={360} />}
        </Panel>
      </div>

      <Panel className="mt" title="Next 24 hours">
        {!d ? <Skeleton h={120} /> : (
          <div className="wx-hours" role="list">
            {d.hourly.map((h, i) => (
              <div key={h.time} className="wx-hour" role="listitem">
                <span className="faint">{i === 0 ? 'Now' : hhmm(h.time)}</span>
                <WeatherIcon icon={h.icon} day={h.is_day} size={24} />
                <b className="num">{t1(h.temp)}°</b>
                <span className={`wx-rain ${h.rain_pct >= 50 ? 'hi' : ''}`}><Droplets size={11} />{h.rain_pct ?? 0}%</span>
              </div>
            ))}
          </div>
        )}
      </Panel>

      <div className="grid g2 mt">
        <Panel title="7-day forecast">
          {!d ? <Skeleton h={300} /> : (
            <div className="list">
              {d.daily.map((x, i) => {
                const lo = Math.min(...d.daily.map((y) => y.min)), hi = Math.max(...d.daily.map((y) => y.max))
                return (
                  <div key={x.date} className="wx-day">
                    <b>{i === 0 ? 'Today' : dayName(x.date)}</b>
                    <span className="row" style={{ gap: 6 }}><WeatherIcon icon={x.icon} size={22} /><span className="faint hide-sm">{x.desc}</span></span>
                    <span className={`wx-rain ${x.rain_pct >= 50 ? 'hi' : ''}`}><Droplets size={11} />{x.rain_pct ?? 0}%</span>
                    <span className="num faint">{t1(x.min)}°</span>
                    <div className="wx-range" aria-hidden="true"><span style={{ left: `${((x.min - lo) / (hi - lo || 1)) * 100}%`, right: `${100 - ((x.max - lo) / (hi - lo || 1)) * 100}%` }} /></div>
                    <span className="num"><b>{t1(x.max)}°</b></span>
                  </div>
                )
              })}
            </div>
          )}
        </Panel>

        <div className="stack" style={{ gap: 18 }}>
          <Panel title="Weather and your air" note="Weather decides whether smog builds up or clears">
            {!d ? <Skeleton h={120} /> : <ul className="stack" style={{ margin: 0, paddingLeft: 18, gap: 6 }}>{d.air_impact.map((n) => <li key={n}>{n}</li>)}</ul>}
          </Panel>
          {c && (
            <div className="wx-tiles">
              <Tile icon={<Wind size={18} />} label="Wind" value={`${t1(c.wind_kmh)} km/h`} note={c.wind_compass ? <>from {c.wind_compass} {c.wind_dir != null && <Navigation size={13} style={{ transform: `rotate(${c.wind_dir + 180}deg)`, verticalAlign: -2 }} />}{c.gusts_kmh ? ` · gusts ${t1(c.gusts_kmh)}` : ''}</> : ''} />
              <Tile icon={<Droplets size={18} />} label="Humidity" value={`${t1(c.humidity)}%`} note={c.humidity >= 80 ? 'Very humid' : c.humidity <= 30 ? 'Dry' : 'Comfortable'} />
              <Tile icon={<Sun size={18} />} label="UV index" value={today?.uv != null ? Math.round(today.uv) : '—'} note={`${uvLabel(today?.uv)} today`} />
              <Tile icon={<Umbrella size={18} />} label="Rain today" value={`${today?.rain_pct ?? 0}%`} note={`${today?.rain_mm ?? 0} mm expected`} />
              <Tile icon={<Sunrise size={18} />} label="Sunrise" value={hhmm(today?.sunrise)} note={<><Sunset size={13} style={{ verticalAlign: -2 }} /> Sunset {hhmm(today?.sunset)}</>} />
              <Tile icon={<Gauge size={18} />} label="Pressure" value={c.pressure ? `${Math.round(c.pressure)} hPa` : '—'} note={c.cloud_cover != null ? `Cloud cover ${c.cloud_cover}%` : ''} />
              {c.visibility_km != null && <Tile icon={<Eye size={18} />} label="Visibility" value={`${c.visibility_km} km`} note={c.visibility_km < 2 ? 'Haze or fog' : 'Clear'} />}
            </div>
          )}
        </div>
      </div>
    </>
  )
}

function Tile({ icon, label, value, note }) {
  return (
    <div className="panel wx-tile">
      <div className="faint row" style={{ gap: 6 }}>{icon}{label}</div>
      <div className="num" style={{ fontSize: 24, fontWeight: 600, marginTop: 4 }}>{value}</div>
      {note ? <div className="faint">{note}</div> : null}
    </div>
  )
}

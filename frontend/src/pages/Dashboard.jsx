import { useEffect, useRef } from 'react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Clock, Wind } from 'lucide-react'
import { useApp } from '../App'
import { BANDS, bandOf, dayName, hhmm, useApi } from '../api'
import { AiTag, AqiPill, ErrorBox, Panel, SimTag, Skeleton } from '../components/ui'

export default function Dashboard() {
  const { air: fullAir, settings } = useApp()
  const quick = useApi('/api/air/now')          // ~1 s even on a cold start, so the hero never waits
  const air = fullAir || quick.data
  const win = useApi('/api/forecast/windows?duration=2')
  const brief = useApi('/api/brief')
  const fc = useApi('/api/forecast')
  const hist = useApi('/api/air/history?days=30')
  const risk = useApi('/api/family/risk')
  const alerts = useApi('/api/alerts')
  const cities = useApi('/api/air/cities')

  return (
    <div className="stack" style={{ gap: 18 }}>
      {!air ? <Skeleton h={300} style={{ borderRadius: 22 }} /> : <Sky air={air} brief={brief} place={settings?.location?.city} win={win.data} />}

      <Panel title="Next 72 hours" note="Each bar is one hour of the ML forecast. Taller and darker means worse air."
             action={fc.data && <span className="faint">Smog risk: <b style={{ color: 'var(--ink)' }}>{fc.data.smog.level}</b></span>}>
        {fc.error && <ErrorBox error={fc.error} retry={fc.reload} />}
        {fc.loading && !fc.data ? <><p className="faint">Downloading 3 months of air data for this place and training the forecast model…</p><Skeleton h={90} style={{ marginTop: 8 }} /></> : fc.data && <HazeStrip hourly={fc.data.hourly} />}
      </Panel>

      <div className="grid g3">
        <Panel title="Pollutants now" note="Sub-index per CPCB breakpoints">
          {air ? (
            <div className="list">
              {air.pollutants.map((p) => (
                <div key={p.key} className="between">
                  <span><b>{p.name}</b> <span className="faint">{p.value} {p.unit}</span></span>
                  <AqiPill aqi={p.sub_index} label={p.band} />
                </div>
              ))}
              <div className="faint">{air.co2_note}</div>
            </div>
          ) : <Skeleton h={220} />}
        </Panel>

        <Panel title="Family right now" action={<Link to="/family" className="btn ghost sm">Open plans</Link>}>
          {risk.data ? (
            <div className="list">
              {risk.data.members.map((m) => (
                <div key={m.name}>
                  <div className="between"><b>{m.name}</b><span className={`chip ${m.level.includes('high') ? 'bad' : m.level === 'moderate' ? 'warn' : 'ok'}`}>{m.level} risk</span></div>
                  <div className="faint mt-s">{m.mode_label} · {m.outdoor_ok ? 'outdoors OK in clean hours' : 'keep indoors now'} · {m.mask}</div>
                </div>
              ))}
            </div>
          ) : <Skeleton h={220} />}
        </Panel>

        <Panel title="Alerts" action={<Link to="/settings?tab=alerts" className="faint">Manage</Link>}>
          {alerts.data ? (
            <div className="list">
              {alerts.data.alerts.slice(0, 5).map((a, i) => (
                <div key={i} className="row" style={{ alignItems: 'flex-start', flexWrap: 'nowrap' }}>
                  <AlertTriangle size={16} style={{ marginTop: 3, flex: 'none', color: a.severity === 'critical' ? 'var(--bad)' : a.severity === 'warning' ? 'var(--warn)' : a.severity === 'good' ? 'var(--good)' : 'var(--ink-3)' }} />
                  <div><b style={{ fontSize: 14 }}>{a.title}</b><div className="faint">{a.body}</div></div>
                </div>
              ))}
            </div>
          ) : <Skeleton h={220} />}
        </Panel>
      </div>

      <div className="grid g2">
        <Panel title="Last 30 days" note="Daily average AQI with the bands behind it">
          {hist.data ? (
            <ResponsiveContainer width="100%" height={230}>
              <AreaChart data={hist.data.daily} margin={{ left: -18, right: 8, top: 6 }}>
                <defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#E5482F" stopOpacity={.35} /><stop offset="1" stopColor="#E8C441" stopOpacity={.05} /></linearGradient></defs>
                <CartesianGrid stroke="#E3E8EC" vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d) => d.slice(8)} fontSize={12} stroke="#7A8591" />
                <YAxis fontSize={12} stroke="#7A8591" />
                <Tooltip formatter={(v) => [v, 'AQI']} labelFormatter={(d) => dayName(d)} />
                <Area dataKey="aqi" stroke="#C0392B" strokeWidth={2} fill="url(#g)" />
              </AreaChart>
            </ResponsiveContainer>
          ) : <Skeleton h={230} />}
          {hist.data && (
            <p className="faint mt-s">Wind vs PM2.5 correlation: <b>{hist.data.weather_correlation['Wind speed'] ?? '—'}</b> · Mixing height: <b>{hist.data.weather_correlation['Mixing height'] ?? '—'}</b>. Negative means more wind or mixing, cleaner air.</p>
          )}
        </Panel>
        <Panel title="Cities compared" note="Current AQI, worst first">
          {cities.data ? (
            <div className="stack" style={{ gap: 7 }}>
              {cities.data.map((c) => (
                <div key={c.city} style={{ display: 'grid', gridTemplateColumns: '92px 1fr 44px', gap: 10, alignItems: 'center', fontSize: 14 }}>
                  <span>{c.city}</span>
                  <div className="bar"><span style={{ width: `${Math.min(100, c.aqi / 5)}%`, background: c.color }} /></div>
                  <b className="num" style={{ textAlign: 'right' }}>{c.aqi}</b>
                </div>
              ))}
            </div>
          ) : <Skeleton h={230} />}
        </Panel>
      </div>
    </div>
  )
}

/** Berkeley Earth rule of thumb: breathing 22 µg/m³ of PM2.5 for a day ≈ smoking one cigarette. */
/** A window's last hour starts at `t`; it ends an hour later. */
const endOf = (t) => `${String((Number(hhmm(t).slice(0, 2)) + 1) % 24).padStart(2, '0')}:00`

const cigarettes = (pm25) => Math.max(0, pm25 / 22)

function Sky({ air, brief, place, win }) {
  const w = air.weather
  const up = (air.trend_3h ?? 0) > 0
  const pm = air.avg_24h_pm25 ?? air.pollutants.find((p) => p.key === 'pm2_5')?.value ?? 0
  const cig = cigarettes(pm)
  const best = win?.best?.[0]
  const worst = win?.worst?.[0]
  return (
    <section className="sky" aria-label="Air quality now">
      <Haze pm25={pm} />
      <div className="sky-main">
        <div className="sky-place">
          <span>Air in <b>{(place || 'your area').replace(/\s*\(.*\)$/, '')}</b></span>
          <span className="faint">updated {hhmm(air.time)}</span>
          <SimTag on={air.simulated} />
        </div>
        <div className="sky-reading">
          <div className="aqi-big">{air.aqi}</div>
          <div>
            <div className="band-name">{air.band.name}</div>
            {air.trend_3h != null && air.trend_3h !== 0 && (
              <span className={`chip ${up ? 'bad' : 'ok'}`} style={{ marginTop: 8 }}>
                {up ? <ArrowUpRight size={14} /> : <ArrowDownRight size={14} />}{up ? 'Worsening' : 'Improving'}: {Math.abs(air.trend_3h)} in 3 h
              </span>
            )}
          </div>
        </div>

        <p className="sky-cig" title="Berkeley Earth estimate: 22 µg/m³ of PM2.5 breathed for 24 hours ≈ 1 cigarette">
          Breathing this all day is like smoking <b>{cig < 0.1 ? 'almost no' : cig.toFixed(1)}</b> {cig >= 0.95 && cig < 1.05 ? 'cigarette' : 'cigarettes'}.
          <span className="cig-row" aria-hidden="true">
            {Array.from({ length: Math.min(10, Math.ceil(cig)) }, (_, k) => (
              <i key={k} style={{ '--fill': `${Math.min(1, cig - k) * 100}%` }} />
            ))}
          </span>
        </p>
        <p className="health">{air.band.health} Main pollutant: {air.dominant}.</p>

        <div className="sky-window">
          <Clock size={16} />
          {best ? (
            <span>Best 2 hours outside: <b>{hhmm(best.start)}–{endOf(best.end)}</b> (AQI ~{best.avg_aqi})
              {worst && worst.start !== best.start && <> · avoid <b>{hhmm(worst.start)}</b> (AQI ~{worst.avg_aqi})</>}
            </span>
          ) : <span className="faint">Working out the cleanest hours today…</span>}
        </div>

        <div className="meta">
          <div><b>{pm}</b>PM2.5 {air.quick ? 'now' : '24 h avg'} (µg/m³)</div>
          <div><b><Wind size={16} style={{ verticalAlign: -2 }} /> {w.wind_kmh ?? '—'}</b>Wind (km/h)</div>
          <div><b>{w.temperature ?? '—'}°</b>Temperature</div>
          <div><b>{w.boundary_layer_m ?? '—'}</b>Mixing height (m)</div>
        </div>
      </div>
      <div className="brief">
        <div className="between"><span className="faint">Today's brief</span><AiTag mode={brief.data?.mode} /></div>
        {brief.loading && !brief.data ? (
          <div className="mt-s"><p className="faint">Writing a plan for today from the live readings…</p><Skeleton h={120} style={{ marginTop: 8 }} /></div>
        ) : brief.data && (
          <>
            <h3 style={{ marginTop: 6 }}>{brief.data.headline}</h3>
            <p className="muted mt-s">{brief.data.why}</p>
            <ol>{brief.data.actions?.map((a, i) => <li key={i}>{a}</li>)}</ol>
            <Link to="/assistant" className="btn sm mt-s">Ask a follow-up</Link>
          </>
        )}
        <ErrorBox error={brief.error} retry={brief.reload} />
      </div>
    </section>
  )
}

/** The smog itself: drifting haze whose thickness follows the PM2.5 reading. Still when motion is reduced. */
function Haze({ pm25 }) {
  const ref = useRef(null)
  useEffect(() => {
    const cv = ref.current
    if (!cv) return
    const ctx = cv.getContext('2d')
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const density = Math.min(1, pm25 / 250)               // 0 = clear sky, 1 = severe smog
    const n = Math.round(6 + density * 34)
    let W = 0, H = 0, raf = 0
    const fit = () => {
      const r = cv.getBoundingClientRect(), d = Math.min(2, window.devicePixelRatio || 1)
      W = r.width; H = r.height; cv.width = W * d; cv.height = H * d; ctx.setTransform(d, 0, 0, d, 0, 0)
    }
    fit()
    const puffs = Array.from({ length: n }, () => ({
      x: Math.random() * W, y: Math.random() * H, r: 60 + Math.random() * 160,
      v: 0.08 + Math.random() * 0.25, a: (0.05 + Math.random() * 0.09) * (0.4 + density),
    }))
    const draw = () => {
      ctx.clearRect(0, 0, W, H)
      for (const p of puffs) {
        const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.r)
        g.addColorStop(0, `rgba(120,124,128,${p.a})`); g.addColorStop(1, 'rgba(120,124,128,0)')
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2); ctx.fill()
        if (!still) { p.x += p.v; if (p.x - p.r > W) { p.x = -p.r; p.y = Math.random() * H } }
      }
      if (!still) raf = requestAnimationFrame(draw)
    }
    draw()
    const onResize = () => { fit(); if (still) draw() }
    window.addEventListener('resize', onResize)
    return () => { cancelAnimationFrame(raf); window.removeEventListener('resize', onResize) }
  }, [pm25])
  return <canvas ref={ref} className="sky-haze" aria-hidden="true" />
}

export function HazeStrip({ hourly, height = 92 }) {
  const max = Math.max(300, ...hourly.map((h) => h.aqi))
  const days = []
  hourly.forEach((h, i) => { if (i === 0 || h.time.slice(11, 13) === '00') days.push({ i, label: i === 0 ? 'Now' : dayName(h.time) }) })
  return (
    <div>
      <div className="strip" style={{ height }} role="img" aria-label="Hourly AQI forecast for the next 72 hours">
        {hourly.map((h, i) => (
          <div key={h.time} className={`tile ${i === 0 ? 'now' : ''}`}
               title={`${dayName(h.time)} ${hhmm(h.time)} · AQI ${h.aqi} (${h.band}) · PM2.5 ${h.pm25}`}
               style={{ height: `${Math.max(10, (h.aqi / max) * 100)}%`, background: bandOf(h.aqi).color }} />
        ))}
      </div>
      <div className="strip-days" style={{ gridTemplateColumns: days.map((d, k) => `${((days[k + 1]?.i ?? hourly.length) - d.i)}fr`).join(' ') }}>
        {days.map((d) => <span key={d.i}>{d.label}</span>)}
      </div>
      <div className="legend mt">{BANDS.map((b) => <span key={b.name}><i style={{ background: b.color }} />{b.name}</span>)}</div>
    </div>
  )
}

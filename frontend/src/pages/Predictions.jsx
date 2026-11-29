import { useEffect, useState } from 'react'
import { Area, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis } from 'recharts'
import { api, dayName, hhmm, useApi } from '../api'
import { ErrorBox, PageHead, Panel, SimTag, Skeleton, Stat } from '../components/ui'
import { HazeStrip } from './Dashboard'

/** Forecast error card that says plainly whether the model beats the simple baseline. */
function Skill({ label, mae, base, pct }) {
  const better = pct != null && pct > 0
  return (
    <Panel>
      <Stat value={mae ?? '—'} unit="µg/m³" label={`${label}: average error`} />
      <p className="faint mt-s">
        Baseline {base ?? '—'} µg/m³:{' '}
        {pct == null ? '—' : <b style={{ color: better ? 'var(--good)' : 'var(--bad)' }}>{Math.abs(pct)}% {better ? 'more accurate' : 'less accurate'}</b>}
      </p>
    </Panel>
  )
}

export default function Predictions() {
  const fc = useApi('/api/forecast')
  const an = useApi('/api/forecast/anomalies')
  const hist = useApi('/api/air/history?days=90')
  const f = fc.data
  const m = f?.metrics

  return (
    <>
      <PageHead title="Predictions" sub="A machine-learning model trained on 3 months of hourly air data at your location forecasts PM2.5 and PM10 for the next 72 hours.">
        {f && <SimTag on={f.simulated} />}
      </PageHead>
      <ErrorBox error={fc.error} retry={fc.reload} />
      {!f ? <Skeleton h={420} /> : (
        <>
          <p className="muted" style={{ marginTop: -6, marginBottom: 14, maxWidth: '80ch' }}>
            Trained on real hourly readings for your location from Copernicus CAMS ({m.train_from} to today). The last 14 days
            ({m.test_from} onward) were hidden from the model and used to test it: {m.forecasts_tested} forecasts were made exactly as
            the app makes them live and compared with what actually happened.
          </p>
          <div className="grid g4">
            <Skill label="Next hour" mae={m.mae_1h} base={m.baseline_mae_1h} pct={m.improvement_1h_pct} />
            <Skill label="6 hours ahead" mae={m.mae_6h} base={m.baseline_mae_6h} pct={m.improvement_6h_pct} />
            <Skill label="24 hours ahead" mae={m.mae_24h} base={m.baseline_mae_24h} pct={m.improvement_24h_pct} />
            <Panel><Stat value={`${Math.round(f.smog.very_poor.probability * 100)}%`} label="Chance of 3+ h Very poor (48 h)" /><p className="faint mt-s">Severe (PM2.5 above 250): {Math.round(f.smog.severe.probability * 100)}% · {f.smog.very_poor.most_likely_start && f.smog.very_poor.probability > 0.05 ? `most likely from ${dayName(f.smog.very_poor.most_likely_start)} ${hhmm(f.smog.very_poor.most_likely_start)}` : 'no episode expected'}</p></Panel>
          </div>

          {f.backtest?.length > 0 && (
            <Panel className="mt" title="How the model did on days it never saw" note="Each point is a forecast made 24 hours earlier, compared with the real reading. Baseline = assume the air stays as it was.">
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={f.backtest} margin={{ left: -6, right: 8 }}>
                  <CartesianGrid stroke="#E3E8EC" vertical={false} />
                  <XAxis dataKey="time" tickFormatter={(t) => dayName(t)} interval={7} fontSize={12} stroke="#7A8591" />
                  <YAxis fontSize={12} stroke="#7A8591" />
                  <Tooltip labelFormatter={(t) => `${dayName(t)} ${hhmm(t)}`} formatter={(v, n) => [`${v} µg/m³`, n]} />
                  <Legend />
                  <Line dataKey="actual" name="What happened (PM2.5)" stroke="#18222E" strokeWidth={2.5} dot={false} />
                  <Line dataKey="predicted" name="Model, 24 h earlier" stroke="#2C5A85" strokeWidth={2} dot={false} />
                  <Line dataKey="baseline" name="Baseline" stroke="#A9B2BC" strokeDasharray="5 4" dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </Panel>
          )}

          <Panel className="mt" title="PM2.5 forecast with 80% interval" note={`${f.model}. Trained ${f.trained_at.replace('T', ' ')} on ${m.test_hours} held-out hours test set. Dashed line: CAMS physical model for comparison.`}>
            <ResponsiveContainer width="100%" height={300}>
              <ComposedChart data={f.hourly.map((h) => ({ ...h, t: h.time, range: [h.pm25_low, h.pm25_high] }))} margin={{ left: -6, right: 8 }}>
                <CartesianGrid stroke="#E3E8EC" vertical={false} />
                <XAxis dataKey="t" tickFormatter={(t) => (hhmm(t) === '00:00' ? dayName(t) : hhmm(t))} interval={11} fontSize={12} stroke="#7A8591" />
                <YAxis fontSize={12} stroke="#7A8591" unit="" />
                <Tooltip labelFormatter={(t) => `${dayName(t)} ${hhmm(t)}`} formatter={(v, n) => [Array.isArray(v) ? `${v[0]}–${v[1]}` : v, n]} />
                <Legend />
                <Area dataKey="range" name="80% interval" stroke="none" fill="#2C5A85" fillOpacity={0.14} />
                <Line dataKey="pm25" name="BreatheSmart ML" stroke="#2C5A85" strokeWidth={2.5} dot={false} />
                <Line dataKey="cams_pm25" name="CAMS model" stroke="#7A8591" strokeDasharray="5 4" dot={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </Panel>

          <div className="grid g3 mt">
            {f.daily.slice(0, 3).map((d) => (
              <Panel key={d.date} style={{ borderTop: `5px solid ${d.color}` }}>
                <div className="between"><b>{dayName(d.date)}</b><span className="chip">{d.band}</span></div>
                <div className="num" style={{ fontSize: 40, fontWeight: 700 }}>{d.aqi}</div>
                <p className="faint">Range {d.min_aqi}–{d.max_aqi} · PM2.5 {d.pm25} µg/m³</p>
              </Panel>
            ))}
          </div>

          <div className="grid g2 mt">
            <Panel title="What drives the forecast" note="How much the test error grows when each input is scrambled (permutation importance)">
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={f.importance} layout="vertical" margin={{ left: 30 }}>
                  <XAxis type="number" fontSize={12} stroke="#7A8591" /><YAxis type="category" dataKey="feature" width={120} fontSize={12.5} stroke="#4A5663" />
                  <Tooltip /><Bar dataKey="importance" fill="#2C5A85" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Panel>
            <Scenario />
          </div>
        </>
      )}

      <div className="grid g2 mt">
        <Panel title="Spike and anomaly detection" note={an.data?.method}>
          {!an.data ? <Skeleton h={260} /> : (
            <>
              <ResponsiveContainer width="100%" height={200}>
                <ComposedChart data={an.data.series.map((s) => ({ ...s, spike: s.flag ? s.pm25 : null }))} margin={{ left: -14 }}>
                  <CartesianGrid stroke="#E3E8EC" vertical={false} />
                  <XAxis dataKey="time" tickFormatter={(t) => t.slice(8, 10)} interval={23} fontSize={12} stroke="#7A8591" />
                  <YAxis fontSize={12} stroke="#7A8591" /><Tooltip labelFormatter={(t) => `${dayName(t)} ${hhmm(t)}`} />
                  <Line dataKey="pm25" stroke="#4A5663" dot={false} strokeWidth={1.5} name="PM2.5" />
                  <Scatter dataKey="spike" fill="#C0392B" name="Flagged" />
                </ComposedChart>
              </ResponsiveContainer>
              <div className="list mt" style={{ maxHeight: 150, overflowY: 'auto' }}>
                {an.data.events.slice(0, 6).map((e) => <div key={e.time} className="between" style={{ fontSize: 14 }}><span>{dayName(e.time)} {hhmm(e.time)} · {e.kind}</span><span className="faint">PM2.5 {e.pm25} · z {e.z}</span></div>)}
              </div>
            </>
          )}
        </Panel>
        <Panel title="Patterns in the last 90 days" note="Average PM2.5 by hour of day: when to avoid going out">
          {!hist.data ? <Skeleton h={260} /> : (
            <>
              <ResponsiveContainer width="100%" height={180}>
                <BarChart data={hist.data.hourly_profile} margin={{ left: -14 }}>
                  <XAxis dataKey="hour" fontSize={12} stroke="#7A8591" /><YAxis fontSize={12} stroke="#7A8591" /><Tooltip />
                  <Bar dataKey="pm25" fill="#C77712" radius={[3, 3, 0, 0]} name="PM2.5" />
                </BarChart>
              </ResponsiveContainer>
              <ResponsiveContainer width="100%" height={120}>
                <LineChart data={hist.data.daily} margin={{ left: -14 }}>
                  <XAxis dataKey="date" tickFormatter={(d) => d.slice(5)} interval={14} fontSize={12} stroke="#7A8591" /><YAxis fontSize={12} stroke="#7A8591" /><Tooltip />
                  <Line dataKey="pm25" stroke="#C0392B" dot={false} name="Daily PM2.5" />
                </LineChart>
              </ResponsiveContainer>
            </>
          )}
        </Panel>
      </div>
      {f && <Panel className="mt" title="72-hour outlook"><HazeStrip hourly={f.hourly} /></Panel>}
    </>
  )
}

function Scenario() {
  const [s, setS] = useState({ traffic_pct: -30, burning_pct: -50, wind_boost: 0 })
  const [r, setR] = useState(null)
  useEffect(() => { const id = setTimeout(async () => setR(await api('/api/forecast/scenario', { method: 'POST', body: s })), 300); return () => clearTimeout(id) }, [s])
  const set = (k) => (e) => setS({ ...s, [k]: +e.target.value })
  return (
    <Panel title="Future scenario model" note="Change emissions and weather, re-run the forecast">
      <div className="grid g3" style={{ gap: 12 }}>
        <label className="field">Traffic <b>{s.traffic_pct}%</b><input type="range" min="-80" max="50" step="5" value={s.traffic_pct} onChange={set('traffic_pct')} /></label>
        <label className="field">Open burning <b>{s.burning_pct}%</b><input type="range" min="-100" max="100" step="10" value={s.burning_pct} onChange={set('burning_pct')} /></label>
        <label className="field">Wind <b>+{s.wind_boost}%</b><input type="range" min="0" max="100" step="10" value={s.wind_boost} onChange={set('wind_boost')} /></label>
      </div>
      {r && (
        <>
          <div className="row mt" style={{ gap: 28 }}>
            <Stat value={r.baseline_avg} label="Forecast avg AQI" />
            <Stat value={r.scenario_avg} label="Scenario avg AQI" />
            <Stat value={`${r.change_pct}%`} label="Change" />
          </div>
          <ResponsiveContainer width="100%" height={120}>
            <LineChart data={r.hourly} margin={{ left: -14 }}>
              <XAxis dataKey="time" hide /><YAxis fontSize={12} stroke="#7A8591" /><Tooltip labelFormatter={(t) => `${dayName(t)} ${hhmm(t)}`} />
              <Line dataKey="baseline_aqi" stroke="#7A8591" dot={false} name="Forecast" /><Line dataKey="scenario_aqi" stroke="#3E8E41" strokeWidth={2} dot={false} name="Scenario" />
            </LineChart>
          </ResponsiveContainer>
          <p className="faint">{r.assumptions}</p>
        </>
      )}
    </Panel>
  )
}

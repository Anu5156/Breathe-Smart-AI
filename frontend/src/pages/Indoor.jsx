import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Fan, Lightbulb, Sparkles, Wind } from 'lucide-react'
import { api, BANDS, bandOf, hhmm, useAction, useApi } from '../api'
import { AiTag, ErrorBox, PageHead, Panel, SimTag, Skeleton, useToast } from '../components/ui'

export default function Indoor() {
  const st = useApi('/api/indoor')
  const plan = useAction(() => api('/api/indoor/plan', { method: 'POST' }))
  const [vol, setVol] = useState(40)
  const size = useApi(`/api/indoor/purifier?volume=${vol}`)
  const hacks = useApi(`/api/indoor/hacks?volume=${vol}`)
  const toast = useToast()
  useEffect(() => { const id = setInterval(st.reload, 30000); return () => clearInterval(id) }, []) // eslint-disable-line

  async function toggle(d, patch) {
    await api(`/api/devices/${d.id}`, { method: 'PATCH', body: patch })
    st.reload(); toast(`${d.name} updated`)
  }

  const d = st.data
  return (
    <>
      <PageHead title="Indoor Air" sub="Room sensors, the indoor air model and the forecast decide when to open windows and run purifiers.">
        {d && <SimTag on={d.simulated} label="Simulated sensors" />}
        <button className="btn" onClick={plan.run} disabled={plan.loading}><Sparkles size={16} />{plan.loading ? 'Planning…' : '7-day improvement plan'}</button>
      </PageHead>
      <ErrorBox error={st.error} retry={st.reload} />
      {!d ? <div className="grid g4">{[1, 2, 3, 4].map((i) => <Skeleton key={i} h={170} />)}</div> : (
        <>
          <div className="grid g4">
            {d.rooms.map((r) => (
              <div key={r.room} className="room" style={{ '--c': (BANDS.find((b) => b.name.toLowerCase() === String(r.band).toLowerCase()) || bandOf(0)).color }}>
                <div className="between"><b>{r.room}</b><span className={`chip ${r.live ? 'ok' : ''}`}>{r.live ? 'Live sensor' : 'Model'}</span></div>
                <div className="num" style={{ fontSize: 34, fontWeight: 600, marginTop: 6 }}>{r.pm25}<small className="faint" style={{ fontFamily: 'var(--body)', fontSize: 13 }}> µg/m³ PM2.5</small></div>
                <div className="faint">{r.band} · {Math.round((r.ratio || 0) * 100)}% of outdoor</div>
                <div className="row mt-s" style={{ gap: 6 }}>
                  {r.co2 != null && <span className="chip">CO₂ {r.co2} ppm</span>}{r.humidity != null && <span className="chip">{r.humidity}% RH</span>}{r.temp != null && <span className="chip">{r.temp}°C</span>}
                </div>
                <p className="faint mt-s">Likely source: {r.source_guess?.replace(/_/g, ' ')}</p>
                {r.co2_advice && <p style={{ fontSize: 13.5, marginTop: 4 }}>{r.co2_advice}</p>}
              </div>
            ))}
          </div>

          <div className="grid g2 mt">
            <Panel title="Smart window assistant" note={d.window_plan.rule}>
              <div className="between" style={{ marginBottom: 10 }}>
                <span>Best time to ventilate: <b className="num" style={{ fontSize: 20 }}>{hhmm(d.window_plan.best_hour.time)}</b> <span className="faint">(outdoor PM2.5 ~{d.window_plan.best_hour.outdoor_pm25})</span></span>
              </div>
              <div className="hours">
                {d.window_plan.hours.map((h) => (
                  <div key={h.time} className={h.action} title={`Outdoor PM2.5 ${h.outdoor_pm25}`}>
                    {hhmm(h.time)}<br /><b>{h.action === 'open' ? 'Open' : h.action === 'short' ? '10 min' : 'Shut'}</b>
                  </div>
                ))}
              </div>
              <div className="legend mt"><span><i style={{ background: '#DDEFD9' }} />Open windows</span><span><i style={{ background: '#FBEFD2' }} />Short purge</span><span><i style={{ background: 'var(--sunk)' }} />Keep closed</span></div>
            </Panel>

            <Panel title="Indoor vs outdoor" note={`Outdoor PM2.5 now: ${d.outdoor_pm25} µg/m³`}>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={d.rooms.map((r) => ({ room: r.room, Indoor: r.pm25, Outdoor: d.outdoor_pm25 }))} margin={{ left: -14 }}>
                  <CartesianGrid stroke="#E3E8EC" vertical={false} />
                  <XAxis dataKey="room" fontSize={12} stroke="#7A8591" /><YAxis fontSize={12} stroke="#7A8591" />
                  <Tooltip /><Legend />
                  <Bar dataKey="Indoor" fill="#2C5A85" radius={[4, 4, 0, 0]} /><Bar dataKey="Outdoor" fill="#C9D2DA" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Panel>

            <Panel title="Purifiers and fans" note="Automation turns devices on when a room crosses 35 µg/m³ (purifier) or 120 (exhaust)">
              <div className="list">
                {d.devices.map((dev) => (
                  <div key={dev.id}>
                    <div className="between">
                      <span className="row" style={{ gap: 8 }}><Fan size={17} /><b>{dev.name}</b><span className={`chip ${dev.state === 'on' ? 'ok' : ''}`}>{dev.state}</span></span>
                      <div className="row" style={{ gap: 6 }}>
                        <label className="row faint" style={{ gap: 5 }}><input type="checkbox" checked={!!dev.auto} onChange={(e) => toggle(dev, { auto: e.target.checked ? 1 : 0 })} />Auto</label>
                        <button className="btn sm quiet" onClick={() => toggle(dev, { state: dev.state === 'on' ? 'off' : 'on' })}>Turn {dev.state === 'on' ? 'off' : 'on'}</button>
                      </div>
                    </div>
                    {dev.filter && (
                      <div className="mt-s">
                        <div className="bar"><span style={{ width: `${Math.max(3, 100 - (dev.filter.used_load_hours / 40))}%`, background: dev.filter.replace_now ? 'var(--bad)' : 'var(--good)' }} /></div>
                        <div className="between faint mt-s"><span>Filter: about {dev.filter.days_left_at_12h} days left at 12 h/day</span>
                          <button className="btn sm ghost" onClick={() => toggle(dev, { filter_hours: 0 })}>Filter replaced</button></div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
              {d.automation?.length > 0 && <p className="faint mt">Automation just now: {d.automation.map((a) => `${a.device} → ${a.action}`).join(', ')}</p>}
            </Panel>

            <Panel title="Which purifier do I need?" note="CADR = room volume × 5 air changes per hour">
              <label className="field">Room volume: <b>{vol} m³</b> (e.g. 4 × 4 m room, 2.7 m high ≈ 43 m³)
                <input type="range" min="15" max="150" value={vol} onChange={(e) => setVol(+e.target.value)} /></label>
              {size.data && (
                <div className="row mt" style={{ gap: 28 }}>
                  <div className="stat"><div className="v">{size.data.cadr_m3h}<small>m³/h</small></div><div className="l">Minimum CADR</div></div>
                  <div className="stat"><div className="v">{size.data.cadr_cfm}<small>CFM</small></div><div className="l">Same in CFM</div></div>
                </div>
              )}
              <p className="muted mt-s">{size.data?.advice}</p>
            </Panel>
          </div>

          <Hacks data={hacks.data} error={hacks.error} retry={hacks.reload} />
        </>
      )}

      <ErrorBox error={plan.error} retry={plan.run} />
      {plan.loading && <Skeleton h={220} style={{ marginTop: 18 }} />}
      {plan.data && (
        <Panel className="mt" title="7-day indoor improvement plan" note={plan.data.summary} action={<AiTag mode={plan.data.mode} />}>
          <div className="grid g4">
            {plan.data.days.map((x) => (
              <div key={x.day} className="panel sunk">
                <span className="faint">{x.day}</span><h3>{x.focus}</h3>
                <ul style={{ paddingLeft: 18, margin: '8px 0 0', fontSize: 14 }}>{x.actions.map((a) => <li key={a}>{a}</li>)}</ul>
              </div>
            ))}
          </div>
          <p className="mt"><Wind size={16} style={{ verticalAlign: -3 }} /> {plan.data.expected_result}</p>
        </Panel>
      )}
    </>
  )
}

/** Low-cost hacks, each with the indoor PM2.5 change worked out by the indoor air model. */
function Hacks({ data, error, retry }) {
  if (error) return <ErrorBox error={error} retry={retry} />
  if (!data) return <Skeleton h={220} style={{ marginTop: 18 }} />
  const c = data.combined_low_cost
  return (
    <Panel className="mt" title="Indoor air hacks and their effect"
      note={`Model of a typical ${data.room_m3} m³ room with leaky windows and no purifier (${data.baseline} µg/m³ indoors) at today's outdoor PM2.5 of ${data.outdoor_pm25} µg/m³, with your cooking fuel (${data.cooking_fuel}). Change the room size above.`}>
      <div className="list">
        {data.hacks.map((h) => (
          <div key={h.key}>
            <div className="between">
              <b>{h.title}</b>
              <span className={`chip ${h.drop_pct > 0 ? 'ok' : 'warn'}`}>
                {h.drop_pct > 0 ? `${h.drop_pct}% lower` : `${-h.drop_pct}% higher on its own`}
              </span>
            </div>
            <p className="muted" style={{ fontSize: 14, margin: '4px 0' }}>{h.how}</p>
            <p className="faint">Indoor PM2.5 {h.before} → {h.after} µg/m³ · Cost {h.cost}</p>
            {h.note && <p className="faint">{h.note}</p>}
          </div>
        ))}
      </div>
      <p className="mt"><Lightbulb size={16} style={{ verticalAlign: -3 }} /> {c.titles.join(' + ')} together: indoor PM2.5 about <b>{c.after} µg/m³</b> ({c.drop_pct}% lower than now, from {data.baseline}).</p>
      <p className="faint mt-s">{data.myth}</p>
      <p className="faint mt-s">{data.method}</p>
    </Panel>
  )
}

import { useState } from 'react'
import { Car, Check, Sparkles } from 'lucide-react'
import { api, useAction, useApi } from '../api'
import { AiTag, ErrorBox, PageHead, Panel, Skeleton, useToast } from '../components/ui'

const CAT = { health: '#3E8E41', commute: '#2C5A85', indoor: '#8E44AD', sustainability: '#16808A', work: '#7A8591' }

export default function Planner() {
  const [p, setP] = useState({ wake: '06:30', exercise: 'Brisk walk', exercise_minutes: 45, commute_km: 14, has_metro: true, work_hours: '09:30-18:00', notes: '' })
  const plan = useAction(() => api('/api/planner/daily', { method: 'POST', body: p }))
  const habits = useApi('/api/habits')
  const car = useApi('/api/carpool')
  const toast = useToast()
  const set = (k) => (e) => setP({ ...p, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.type === 'number' ? +e.target.value : e.target.value })

  async function check(h) {
    const r = await api(`/api/habits/${h.key}`, { method: 'POST' })
    habits.setData(r)
    if (!h.done_today) toast(`+${h.points} points · ${h.co2_kg} kg CO₂ avoided`)
  }
  async function logTrip(mode, km) {
    const t = await api('/api/trips', { method: 'POST', body: { mode, km } })
    toast(`Trip logged: ${t.co2_saved_kg} kg CO₂ saved vs car`)
  }

  return (
    <>
      <PageHead title="Daily Planner" sub="The routine planner agent moves exercise to clean hours, picks a low-emission commute and adds green habits, with the impact of each.">
        <button className="btn" onClick={plan.run} disabled={plan.loading}><Sparkles size={16} />{plan.loading ? 'Planning tomorrow…' : 'Plan my day'}</button>
      </PageHead>

      <div className="grid" style={{ gridTemplateColumns: 'minmax(0, 340px) minmax(0, 1fr)' }}>
        <Panel title="Your day" note="The planner fits around these">
          <div className="stack">
            <label className="field">Wake-up time<input type="time" value={p.wake} onChange={set('wake')} /></label>
            <label className="field">Exercise<input value={p.exercise} onChange={set('exercise')} /></label>
            <label className="field">Exercise minutes<input type="number" min="10" max="180" value={p.exercise_minutes} onChange={set('exercise_minutes')} /></label>
            <label className="field">Work or school hours<input value={p.work_hours} onChange={set('work_hours')} /></label>
            <label className="field">Commute distance (km, one way)<input type="number" min="0" value={p.commute_km} onChange={set('commute_km')} /></label>
            <label className="row"><input type="checkbox" checked={p.has_metro} onChange={set('has_metro')} />Metro available on my route</label>
            <label className="field">Anything else<textarea rows="2" value={p.notes} onChange={set('notes')} placeholder="e.g. pick up Meera at 3 pm" /></label>
          </div>
        </Panel>

        <div className="stack" style={{ gap: 18 }}>
          <ErrorBox error={plan.error} retry={plan.run} />
          {!plan.data && !plan.loading && <Panel><div className="empty"><h3>No plan yet</h3><p className="mt-s">Set your day on the left, then choose Plan my day.</p></div></Panel>}
          {plan.loading && <Skeleton h={420} />}
          {plan.data && (
            <Panel title="Tomorrow, planned around the air" note={plan.data.summary} action={<AiTag mode={plan.data.mode} />}>
              <div className="row" style={{ gap: 28, marginBottom: 18 }}>
                <div className="stat"><div className="v">{plan.data.total_co2_saved_kg}<small>kg CO₂</small></div><div className="l">Saved vs your usual day</div></div>
                <p className="muted" style={{ flex: 1, minWidth: 200 }}>{plan.data.exposure_note}</p>
              </div>
              <div className="tl">
                {plan.data.items.map((it, i) => (
                  <div key={i} className="it" style={{ '--c': CAT[it.category] || 'var(--blue)' }}>
                    <div className="tm">{it.time}</div><div className="dot" />
                    <div><b>{it.title}</b> <span className="chip" style={{ marginLeft: 4 }}>{it.category}</span>
                      <div className="muted" style={{ fontSize: 14 }}>{it.detail}</div>
                      {it.impact && <div className="impact">{it.impact}</div>}
                    </div>
                  </div>
                ))}
              </div>
            </Panel>
          )}
          {plan.data?.facts?.commute_options && (
            <Panel title="Commute options" note={`${p.commute_km} km, compared with your usual mode`}>
              <table className="t">
                <thead><tr><th>Mode</th><th>Time</th><th>CO₂</th><th>Saved</th><th>Exposure</th><th /></tr></thead>
                <tbody>
                  {Object.values(plan.data.facts.commute_options).sort((a, b) => a.co2_kg - b.co2_kg).map((t) => (
                    <tr key={t.mode}><td>{t.mode.replace('_', ' ')}</td><td>{t.minutes} min</td><td>{t.co2_kg} kg</td><td>{t.co2_saved_kg} kg</td><td>{t.exposure_aqi_hours} AQI·h</td>
                      <td><button className="btn sm quiet" onClick={() => logTrip(t.mode, p.commute_km)}>Log trip</button></td></tr>
                  ))}
                </tbody>
              </table>
            </Panel>
          )}
        </div>
      </div>

      <div className="grid g2 mt">
        <Panel title="Green habits" note="Tick what you did today. Streaks and points update instantly.">
          {!habits.data ? <Skeleton h={300} /> : (
            <div className="list">
              {habits.data.map((h) => (
                <div key={h.key} className="between">
                  <label className="row" style={{ gap: 10, cursor: 'pointer', flexWrap: 'nowrap' }}>
                    <button className={`icon-btn`} style={{ width: 30, height: 30, background: h.done_today ? 'var(--good)' : 'var(--sunk)', color: '#fff' }}
                            onClick={() => check(h)} aria-pressed={h.done_today} aria-label={h.label}><Check size={16} /></button>
                    <span><b style={{ fontSize: 14.5 }}>{h.label}</b><div className="faint">+{h.points} pts · {h.co2_kg} kg CO₂ · {h.streak}-day streak</div></span>
                  </label>
                  <div className="week" aria-label="Last 7 days">{h.week.map((on, i) => <i key={i} className={on ? 'on' : ''} />)}</div>
                </div>
              ))}
            </div>
          )}
        </Panel>
        <Panel title="Carpool matches" note="Neighbours with overlapping routes who opted in">
          {!car.data ? <Skeleton h={300} /> : (
            <div className="list">
              {car.data.map((c) => (
                <div key={c.name} className="between">
                  <span className="row" style={{ gap: 10 }}><Car size={18} /><span><b style={{ fontSize: 14.5 }}>{c.name}</b><div className="faint">{Math.round(c.overlap * 100)}% route overlap · {c.detour_km} km detour · leaves {c.leaves}</div></span></span>
                  <span className="chip ok">−{c.co2_saved_week_kg} kg/wk</span>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>
    </>
  )
}

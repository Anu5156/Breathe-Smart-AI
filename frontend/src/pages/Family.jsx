import { useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Pencil, Plus, ShieldCheck, Trash2 } from 'lucide-react'
import { api, hhmm, useAction, useApi } from '../api'
import { AiTag, ErrorBox, PageHead, Panel, Skeleton, Sources, useToast } from '../components/ui'

const MODES = [['child', 'Child'], ['elderly', 'Elderly'], ['outdoor_worker', 'Outdoor worker'], ['student', 'Student'], ['commuter', 'Commuter'], ['adult', 'Adult']]
const COLORS = ['#2C5A85', '#C77712', '#3E8E41', '#8E44AD', '#C0392B', '#16808A']
// different line styles too, so two people with the same exposure are still both visible
const DASHES = [undefined, '6 3', '2 3', '10 4 2 4', undefined, '4 4']
const EMPTY = { name: '', relation: '', age: 30, mode: 'adult', conditions: 'none', outdoor_hours: 1, commute_mode: 'metro', commute_km: 8, school_or_work: '' }

/** 'Today' / 'Tomorrow' / '30 Nov' for a forecast time. */
function dayWord(t) {
  const d = new Date(t.slice(0, 10) + 'T00:00:00'); const now = new Date(); now.setHours(0, 0, 0, 0)
  const diff = Math.round((d - now) / 86400000)
  return diff === 0 ? 'Today' : diff === 1 ? 'Tomorrow' : d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
}

export default function Family() {
  const risk = useApi('/api/family/risk')
  const exp = useApi('/api/family/exposure')
  const win = useApi('/api/forecast/windows?duration=2&start=6&end=20')
  const plans = useAction(() => api('/api/family/plans', { method: 'POST' }))
  const [edit, setEdit] = useState(null)
  const [hidden, setHidden] = useState([])
  const toast = useToast()

  async function save(m) {
    if (!m.name.trim()) return toast('Add a name first.')
    if (m.id) await api(`/api/family/${m.id}`, { method: 'PUT', body: m })
    else await api('/api/family', { method: 'POST', body: m })
    setEdit(null); risk.reload(); exp.reload(); toast(m.id ? 'Member updated' : 'Member added')
  }
  const samples = (risk.data?.members || []).filter((m) => m.sample)
  // Removing asks inside the page (Remove / Cancel in the row), not with a browser pop-up:
  // some browsers and editor previews block pop-ups, which made Remove silently do nothing.
  const [asking, setAsking] = useState(null)   // member id, or 'samples'
  function dropLocally(ids) {
    risk.setData((d) => d && { ...d, members: d.members.filter((x) => !ids.includes(x.member.id)) })
    exp.setData((d) => d && { ...d, rows: d.rows.filter((r) => !ids.some((id) => (risk.data?.members || []).find((x) => x.member.id === id)?.name === r.name)) })
  }
  async function removeSamples() {
    setAsking(null)
    try {
      for (const m of samples) await api(`/api/family/${m.member.id}`, { method: 'DELETE' })
      dropLocally(samples.map((m) => m.member.id)); toast('Sample family removed')
    } catch (e) { toast(`Could not remove: ${e.message}`) }
    risk.reload(); exp.reload()
  }
  async function remove(m) {
    setAsking(null)
    try {
      await api(`/api/family/${m.id}`, { method: 'DELETE' })
      dropLocally([m.id]); toast(`${m.name} removed`)
    } catch (e) { toast(`Could not remove ${m.name}: ${e.message}`) }
    risk.reload(); exp.reload()
  }

  // People with exactly the same exposure every day share one line, labelled with both names,
  // so nobody disappears behind someone else's line.
  const rowsIn = exp.data?.rows || []
  const series = {}
  rowsIn.forEach((r) => { (series[r.name] = series[r.name] || []).push(r.dose) })
  const groupOf = {}
  Object.keys(series).forEach((n) => {
    const same = Object.keys(groupOf).find((g) => series[g.split(' & ')[0]].join() === series[n].join())
    if (same) { groupOf[`${same} & ${n}`] = true; delete groupOf[same] } else groupOf[n] = true
  })
  const labelFor = (n) => Object.keys(groupOf).find((g) => g.split(' & ').includes(n))
  const names = Object.keys(groupOf)
  const chart = Object.values(rowsIn.map((r) => ({ ...r, name: labelFor(r.name) })).reduce((acc, r) => {
    acc[r.day] = acc[r.day] || { day: new Date(r.day + 'T00:00:00').toLocaleDateString('en-IN', { day: 'numeric', month: 'short' }) }; acc[r.day][r.name] = r.dose; return acc
  }, {}))

  return (
    <>
      <PageHead title="Family Care" sub="Each member gets a protection mode, a personal risk score and an AI plan for today.">
        <button className="btn ghost" onClick={() => setEdit({ ...EMPTY })}><Plus size={16} />Add member</button>
        <button className="btn" onClick={plans.run} disabled={plans.loading}><ShieldCheck size={16} />{plans.loading ? 'Writing plans…' : "Create today's plans"}</button>
      </PageHead>

      {edit && <MemberForm m={edit} onSave={save} onCancel={() => setEdit(null)} />}

      <div className="grid g2">
        <Panel title="Family safety dashboard"
               note={risk.data ? `Air now: AQI ${risk.data.aqi} (${risk.data.band.name})${risk.data.today_aqi != null ? ` · today's daytime average ${risk.data.today_aqi}, worst hour ${risk.data.today_peak}` : ''}` : ''}
               action={samples.length > 0 && (asking === 'samples'
                 ? <div className="row" style={{ gap: 6 }}><span style={{ fontSize: 13.5 }}>Remove {samples.map((m) => m.name).join(', ')}?</span><button className="btn danger sm" onClick={removeSamples} autoFocus>Remove</button><button className="btn quiet sm" onClick={() => setAsking(null)}>Cancel</button></div>
                 : <button className="btn ghost sm" onClick={() => setAsking('samples')}>Remove sample family</button>)}>
          {risk.error && <ErrorBox error={risk.error} retry={risk.reload} />}
          {!risk.data ? <Skeleton h={300} /> : (
            <div className="list">
              {risk.data.members.map((m, i) => (
                <div key={m.member.id} className="member">
                  <div className="avatar" style={{ background: COLORS[i % COLORS.length] }}>{m.name[0]}</div>
                  <div style={{ minWidth: 0 }}>
                    <div className="row" style={{ gap: 8 }}><b>{m.name}</b>{m.sample && <span className="chip">Sample</span>}<span className="faint">{m.member.relation}, {m.member.age} · {m.mode_label}{m.member.conditions && m.member.conditions !== 'none' ? ` · ${m.member.conditions}` : ''}</span></div>
                    <div className="meter mt-s" aria-label={`Risk ${m.score} of 100`}><b style={{ left: `${m.score}%` }} /></div>
                    <div className="mt-s" style={{ fontSize: 14 }}><b>Risk {m.score}/100 ({m.level})</b> · {m.outdoor_ok ? 'OK to go out now' : 'Stay in for now'} · {m.mask}</div>
                    <div className="faint" style={{ fontSize: 12.5 }}>Why: {(m.why || []).join(' × ')} → today's dose {m.dose_today} AQI-hours</div>
                  </div>
                  {asking === m.member.id ? (
                    <div className="row" style={{ gap: 6 }} role="group" aria-label={`Confirm removing ${m.name}`}>
                      <span style={{ fontSize: 13.5 }}>Remove {m.name}?</span>
                      <button className="btn danger sm" onClick={() => remove(m.member)} autoFocus>Remove</button>
                      <button className="btn quiet sm" onClick={() => setAsking(null)}>Cancel</button>
                    </div>
                  ) : (
                    <div className="row" style={{ gap: 4 }}>
                      <button className="btn quiet sm" aria-label={`Edit ${m.name}`} onClick={() => setEdit(m.member)}><Pencil size={14} /></button>
                      <button className="btn danger sm" aria-label={`Remove ${m.name}`} onClick={() => setAsking(m.member.id)}><Trash2 size={14} /></button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
          {risk.data && <p className="faint mt">{risk.data.members[0]?.formula}</p>}
        </Panel>

        <Panel title="Exposure history" note={`Last 14 days, every day · ${exp.data?.unit || 'AQI-hours'}`}>
          {!exp.data ? <Skeleton h={300} /> : (
            <ResponsiveContainer width="100%" height={280}>
              <LineChart data={chart} margin={{ left: -10, right: 8 }}>
                <CartesianGrid stroke="#E3E8EC" vertical={false} />
                <XAxis dataKey="day" fontSize={12} stroke="#7A8591" />
                <YAxis fontSize={12} stroke="#7A8591" />
                <Tooltip /><Legend onClick={(e) => setHidden((h) => (h.includes(e.dataKey) ? h.filter((x) => x !== e.dataKey) : [...h, e.dataKey]))} wrapperStyle={{ cursor: 'pointer' }} />
                {names.map((n, i) => (
                  <Line key={n} dataKey={n} stroke={COLORS[i % COLORS.length]} strokeWidth={2.2}
                        strokeDasharray={DASHES[i % DASHES.length]} dot={{ r: 2.5, strokeWidth: 0, fill: COLORS[i % COLORS.length] }}
                        hide={hidden.includes(n)} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          )}
          {exp.data && <ExposureNotes rows={exp.data.rows} />}
          {win.data && (
            <div className="mt">
              <b style={{ fontSize: 14 }}>Best outdoor windows</b>
              <div className="row mt-s">{win.data.best.map((w) => <span key={w.start} className="chip ok">{dayWord(w.start)} {hhmm(w.start)}–{String((+hhmm(w.end).slice(0, 2) + 1) % 24).padStart(2, '0')}:00 · AQI {w.avg_aqi}</span>)}</div>
            </div>
          )}
        </Panel>
      </div>

      <ErrorBox error={plans.error} retry={plans.run} />
      {plans.loading && <div className="grid g2 mt"><Skeleton h={260} /><Skeleton h={260} /></div>}
      {plans.data && (
        <section className="mt">
          <div className="between" style={{ marginBottom: 12 }}>
            <div><h2>AI Family Guardian</h2><p className="muted">{plans.data.family_summary}</p></div>
            <AiTag mode={plans.data.mode} />
          </div>
          <div className="grid g2">
            {plans.data.plans.map((p, i) => (
              <Panel key={p.name} title={p.name} note={p.headline}>
                <div className="tl">
                  {p.schedule.map((s, k) => (
                    <div key={k} className="it" style={{ '--c': COLORS[i % COLORS.length] }}>
                      <div className="tm">{s.time}</div><div className="dot" /><div>{s.action}</div>
                    </div>
                  ))}
                </div>
                <b style={{ fontSize: 14 }}>Safety checklist</b>
                <ul className="stack" style={{ paddingLeft: 0, listStyle: 'none', margin: '8px 0', gap: 6 }}>
                  {p.checklist.map((c) => <li key={c}><label className="row" style={{ flexWrap: 'nowrap', alignItems: 'flex-start' }}><input type="checkbox" style={{ marginTop: 4 }} /> {c}</label></li>)}
                </ul>
                <p className="faint">{p.why}</p>
              </Panel>
            ))}
          </div>
          <Sources sources={plans.data.sources?.map((s, i) => ({ id: `S${i + 1}`, doc: s.doc, section: s.section, source: s.source }))} />
        </section>
      )}
    </>
  )
}

/** Explains lines that sit on top of each other or on zero, so no member seems to be missing. */
function ExposureNotes({ rows }) {
  const by = {}
  rows.forEach((r) => { (by[r.name] = by[r.name] || []).push(r.dose) })
  const names = Object.keys(by)
  const notes = []
  names.forEach((n) => { if (by[n].every((d) => d === 0)) notes.push(`${n} has 0 hours outdoors, so their line sits on zero.`) })
  for (let i = 0; i < names.length; i++) {
    for (let j = i + 1; j < names.length; j++) {
      const a = by[names[i]], b = by[names[j]]
      if (a.length === b.length && a.every((d, k) => d === b[k]) && a.some((d) => d > 0)) notes.push(`${names[i]} and ${names[j]} spend the same time outdoors, so they share one line.`)
    }
  }
  return (
    <p className="faint" style={{ fontSize: 12.5, margin: '4px 0 0' }}>
      {notes.join(' ')} Click a name to hide or show its line.
    </p>
  )
}

function MemberForm({ m, onSave, onCancel }) {
  const [f, setF] = useState(m)
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'number' ? +e.target.value : e.target.value })
  return (
    <Panel title={f.id ? `Edit ${f.name}` : 'Add a family member'} className="flat" style={{ marginBottom: 18 }}>
      <div className="grid g4">
        <label className="field">Name<input value={f.name} onChange={set('name')} autoFocus /></label>
        <label className="field">Relation<input value={f.relation} onChange={set('relation')} placeholder="son, mother…" /></label>
        <label className="field">Age<input type="number" min="0" max="110" value={f.age} onChange={set('age')} /></label>
        <label className="field">Protection mode<select value={f.mode} onChange={set('mode')}>{MODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label className="field">Health conditions<input value={f.conditions} onChange={set('conditions')} placeholder="asthma, heart, none" /></label>
        <label className="field">Hours outdoors a day<input type="number" step="0.5" min="0" max="16" value={f.outdoor_hours} onChange={set('outdoor_hours')} /></label>
        <label className="field">Commute<select value={f.commute_mode} onChange={set('commute_mode')}>{['walk', 'cycle', 'metro', 'bus', 'school_bus', 'two_wheeler', 'petrol_car', 'carpool'].map((v) => <option key={v}>{v}</option>)}</select></label>
        <label className="field">School or workplace<input value={f.school_or_work} onChange={set('school_or_work')} /></label>
      </div>
      <div className="row mt"><button className="btn" onClick={() => onSave(f)}>Save member</button><button className="btn quiet" onClick={onCancel}>Cancel</button></div>
    </Panel>
  )
}

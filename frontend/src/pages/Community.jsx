import { useRef, useState } from 'react'
import { Camera, MapPin, Sparkles, Users } from 'lucide-react'
import { api, titleCase, useAction, useApi } from '../api'
import { AiTag, ErrorBox, PageHead, Panel, Seg, Skeleton, useToast } from '../components/ui'

const KINDS = [['garbage_burning', 'Garbage burning'], ['construction_dust', 'Construction dust'], ['industrial_smoke', 'Industrial smoke'], ['vehicle_smoke', 'Vehicle smoke'], ['crop_burning', 'Crop burning']]
const STATUS = { verified: 'ok', pending: 'warn', rejected: 'bad', duplicate: '', resolved: 'ok' }

export default function Community() {
  const reports = useApi('/api/community/reports')
  const camps = useApi('/api/community/campaigns')
  const board = useApi('/api/community/leaderboard')
  const summary = useAction(() => api('/api/community/summary'))
  const toast = useToast()
  const [filter, setFilter] = useState('all')

  async function join(c) {
    await api(`/api/community/campaigns/${c.id}/join`, { method: 'POST' })
    camps.reload(); toast(`You joined "${c.title}". +40 points`)
  }
  const list = (reports.data || []).filter((r) => filter === 'all' || r.status === filter)

  return (
    <>
      <PageHead title="Community" sub="Report pollution with a photo. AI vision checks it, the map shows it, and your residents' association gets an action plan.">
        <button className="btn" onClick={summary.run} disabled={summary.loading}><Sparkles size={16} />{summary.loading ? 'Analysing reports…' : 'Weekly analysis + action plan'}</button>
      </PageHead>

      <ErrorBox error={summary.error} />
      {summary.data && (
        <Panel title="This week in the neighbourhood" note={summary.data.summary} action={<AiTag mode={summary.data.mode} />} style={{ marginBottom: 18 }}>
          <div className="grid g2">
            <table className="t"><thead><tr><th>Action</th><th>Owner</th><th>When</th></tr></thead>
              <tbody>{summary.data.action_plan.map((a, i) => <tr key={i}><td>{a.action}</td><td>{a.owner}</td><td>{a.when}</td></tr>)}</tbody></table>
            <div className="panel sunk"><b style={{ fontSize: 14 }}>Message for the society group</b><p className="mt-s">{summary.data.post}</p>
              <button className="btn sm ghost mt" onClick={() => { navigator.clipboard?.writeText(summary.data.post); toast('Message copied') }}>Copy message</button></div>
          </div>
        </Panel>
      )}

      <div className="grid" style={{ gridTemplateColumns: 'minmax(0, 380px) minmax(0, 1fr)' }}>
        <ReportForm onDone={() => reports.reload()} />
        <Panel title="Reports" action={<Seg value={filter} onChange={setFilter} label="Filter reports" options={[['all', 'All'], ['pending', 'Pending'], ['verified', 'Verified']]} />}>
          {!reports.data ? <Skeleton h={300} /> : list.length === 0 ? <p className="empty">No reports here yet.</p> : (
            <div className="list" style={{ maxHeight: 520, overflowY: 'auto' }}>
              {list.map((r) => (
                <div key={r.id} className="row" style={{ alignItems: 'flex-start', flexWrap: 'nowrap', gap: 12 }}>
                  {r.image ? <img className="report-img" src={`/uploads/${r.image}`} alt={titleCase(r.kind)} /> : <div className="report-img" style={{ display: 'grid', placeItems: 'center' }}><Camera size={20} color="#7A8591" /></div>}
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div className="between"><b>{titleCase(r.kind)}</b><span className={`chip ${STATUS[r.status] || ''}`}>{r.status}</span></div>
                    <p style={{ fontSize: 14 }}>{r.description}</p>
                    <p className="faint">{r.reporter} · {r.created_at.replace('T', ' ').slice(0, 16)}{r.ai_label ? ` · AI: ${titleCase(r.ai_label)} (${Math.round(r.ai_confidence * 100)}%)` : ''}</p>
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>
      </div>

      <div className="grid g2 mt">
        <Panel title="Campaigns and volunteering">
          {!camps.data ? <Skeleton h={200} /> : <div className="list">{camps.data.map((c) => (
            <div key={c.id}>
              <div className="between"><b>{c.title}</b><button className="btn sm ghost" onClick={() => join(c)}><Users size={14} />Join</button></div>
              <p className="faint">{c.date} · {c.place}</p><p style={{ fontSize: 14 }} className="mt-s">{c.description}</p>
              <div className="bar mt-s"><span style={{ width: `${Math.min(100, (c.volunteers / c.goal) * 100)}%`, background: 'var(--good)' }} /></div>
              <p className="faint mt-s">{c.volunteers} of {c.goal} volunteers</p>
            </div>))}</div>}
          <NewCampaign onDone={camps.reload} />
        </Panel>
        <Panel title="Neighbourhood leaderboard" note="Green points from habits, verified reports and campaigns">
          {!board.data ? <Skeleton h={200} /> : <table className="t"><thead><tr><th>#</th><th>Group</th><th>Area</th><th>Points</th></tr></thead>
            <tbody>{board.data.map((b, i) => <tr key={b.name}><td className="num">{i + 1}</td><td>{b.name}<div className="faint">{titleCase(b.role)}</div></td><td>{b.community}</td><td className="num">{b.points}</td></tr>)}</tbody></table>}
        </Panel>
      </div>
    </>
  )
}

function ReportForm({ onDone }) {
  const [kind, setKind] = useState('garbage_burning')
  const [desc, setDesc] = useState('')
  const [file, setFile] = useState(null)
  const [pos, setPos] = useState(null)
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState(null)
  const [err, setErr] = useState(null)
  const input = useRef()
  const toast = useToast()

  function locate() {
    if (!navigator.geolocation) return toast('Location is not available in this browser.')
    navigator.geolocation.getCurrentPosition((p) => setPos({ lat: p.coords.latitude, lon: p.coords.longitude }), () => toast('Location permission denied; the report will use your home area.'))
  }
  async function submit() {
    setBusy(true); setErr(null); setRes(null)
    const f = new FormData()
    f.append('kind', kind); f.append('description', desc)
    if (pos) { f.append('lat', pos.lat); f.append('lon', pos.lon) }
    if (file) f.append('image', file)
    try {
      const r = await api('/api/community/reports', { method: 'POST', form: f })
      setRes(r); setDesc(''); setFile(null); onDone(); toast('Report filed. +10 points')
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  return (
    <Panel title="Report pollution" note="Photos are checked by AI vision before they reach the map">
      <div className="stack">
        <label className="field">What did you see?<select value={kind} onChange={(e) => setKind(e.target.value)}>{KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label className="field">Details<textarea rows="3" value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Where exactly, since when, how big" /></label>
        <div className="drop" onClick={() => input.current.click()} role="button" tabIndex={0} onKeyDown={(e) => e.key === 'Enter' && input.current.click()}>
          <Camera size={20} /><div>{file ? file.name : 'Add a photo (optional, up to 8 MB)'}</div>
          <input ref={input} type="file" accept="image/*" capture="environment" hidden onChange={(e) => setFile(e.target.files[0])} />
        </div>
        <button className="btn quiet" onClick={locate}><MapPin size={16} />{pos ? `Location set (${pos.lat.toFixed(3)}, ${pos.lon.toFixed(3)})` : 'Use my location'}</button>
        <button className="btn" onClick={submit} disabled={busy}>{busy ? 'Checking photo…' : 'Submit report'}</button>
        <ErrorBox error={err} />
        {res?.ai && (
          <div className="panel sunk">
            <div className="between"><b>AI check</b><span className="faint">{res.ai.model}</span></div>
            <p className="mt-s">{titleCase(res.ai.label)} · {Math.round(res.ai.confidence * 100)}% confidence · severity {res.ai.severity}</p>
            <p className="faint mt-s">{res.ai.evidence}</p>
            <p className="mt-s">Status: <span className={`chip ${STATUS[res.status]}`}>{res.status}</span>{res.status === 'pending' && ' — an admin will review it.'}</p>
          </div>
        )}
      </div>
    </Panel>
  )
}

function NewCampaign({ onDone }) {
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ title: '', date: '', place: '', goal: 20, kind: 'plantation', description: '' })
  const toast = useToast()
  if (!open) return <button className="btn quiet sm mt" onClick={() => setOpen(true)}>Start a campaign</button>
  async function save() {
    if (!f.title || !f.date) return toast('Add a title and date.')
    await api('/api/community/campaigns', { method: 'POST', body: f }); setOpen(false); onDone(); toast('Campaign created')
  }
  return (
    <div className="panel sunk mt stack">
      <label className="field">Title<input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
      <div className="grid g2"><label className="field">Date<input type="date" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></label>
        <label className="field">Type<select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })}>{['plantation', 'awareness', 'challenge', 'cleanup'].map((k) => <option key={k}>{k}</option>)}</select></label></div>
      <label className="field">Place<input value={f.place} onChange={(e) => setF({ ...f, place: e.target.value })} /></label>
      <div className="row"><button className="btn sm" onClick={save}>Create campaign</button><button className="btn sm quiet" onClick={() => setOpen(false)}>Cancel</button></div>
    </div>
  )
}

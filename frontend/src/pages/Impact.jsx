import { useEffect, useState } from 'react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Award, FileDown, Sparkles } from 'lucide-react'
import { useApp } from '../App'
import { api, useApi } from '../api'
import { AiTag, PageHead, Panel, Skeleton } from '../components/ui'

export default function Impact() {
  const sum = useApi('/api/impact/summary')
  const fp = useApi('/api/impact/footprint')
  const ch = useApi('/api/challenges')
  const coach = useApi('/api/coach')
  const { settings } = useApp()
  const s = sum.data

  function report() {
    if (!s || !fp.data) return
    const name = settings?.profile?.name || 'Our family'
    const w = window.open('', '_blank')
    w.document.write(`<!doctype html><title>BreatheSmart monthly report</title>
      <style>body{font-family:'IBM Plex Sans',system-ui;max-width:720px;margin:40px auto;color:#18222E;line-height:1.5}
      h1{font-family:'Bricolage Grotesque',system-ui;margin:0}table{width:100%;border-collapse:collapse;margin-top:12px}
      td,th{border-bottom:1px solid #D5DBE0;padding:8px;text-align:left}.big{font-size:40px;font-weight:700}</style>
      <h1>Monthly sustainability report</h1><p>${name} · ${new Date().toLocaleDateString('en-IN', { month: 'long', year: 'numeric' })}</p>
      <p class="big">${s.green_score.score}/100 green score</p>
      <table><tr><th>Green points</th><td>${s.stats.points}</td></tr><tr><th>CO₂ avoided</th><td>${s.stats.co2} kg (≈ ${s.equivalents.trees} trees for a year)</td></tr>
      <tr><th>Clean trips</th><td>${s.trips_km} km, ${s.trips_co2_saved} kg CO₂ saved</td></tr>
      <tr><th>Yearly footprint</th><td>${fp.data.total_kg} kg CO₂e (India average ≈ ${fp.data.india_avg_kg})</td></tr>
      <tr><th>Badges</th><td>${s.badges.filter((b) => b.earned).map((b) => b.name).join(', ') || '—'}</td></tr></table>
      <h3>Footprint breakdown</h3><table>${fp.data.breakdown.map((b) => `<tr><td>${b.name}</td><td>${b.kg} kg</td></tr>`).join('')}</table>
      <p style="margin-top:24px;color:#4A5663">Method: ${s.green_score.formula}. Emission factors: car 0.17 kg/km, grid 0.71 kg/kWh, LPG 42 kg/cylinder.</p>
      <script>setTimeout(()=>print(),300)</script>`)
    w.document.close()
  }

  function certificate(b) {
    const w = window.open('', '_blank')
    w.document.write(`<!doctype html><title>Certificate</title><body style="font-family:system-ui;display:grid;place-items:center;height:90vh;text-align:center;color:#18222E">
      <div style="border:6px double #2C5A85;padding:60px 80px;border-radius:18px"><p style="letter-spacing:.02em">BreatheSmart AI</p>
      <h1 style="font-size:42px;margin:10px 0">${b.name}</h1><p>awarded to <b>${settings?.profile?.name || 'you'}</b> for: ${b.rule}</p>
      <p style="color:#4A5663">${new Date().toLocaleDateString('en-IN')}</p></div><script>setTimeout(()=>print(),300)</script>`)
    w.document.close()
  }

  return (
    <>
      <PageHead title="Green Impact" sub="What your choices change, measured with emission factors and explained by AI.">
        <a className="btn quiet" href="/api/export/ledger.csv"><FileDown size={16} />CSV</a>
        <button className="btn" onClick={report}><FileDown size={16} />Monthly report (PDF)</button>
      </PageHead>

      {!s ? <Skeleton h={160} /> : (
        <div className="grid g4">
          <Panel><ScoreRing score={s.green_score.score} /><p className="faint mt-s" title={s.green_score.formula}>Green score · how it is calculated ⓘ</p></Panel>
          <Panel><div className="stat"><div className="v">{s.stats.co2}<small>kg CO₂</small></div><div className="l">Avoided so far</div></div><p className="faint mt">≈ {s.equivalents.trees} trees for a year, or {s.equivalents.car_km} car-km not driven</p></Panel>
          <Panel><div className="stat"><div className="v">{s.stats.points}</div><div className="l">Green points</div></div><p className="faint mt">Family average {s.family_score}</p></Panel>
          <Panel><div className="stat"><div className="v">{s.trips_km}<small>km</small></div><div className="l">Clean trips logged</div></div><p className="faint mt">{s.trips_co2_saved} kg CO₂ saved vs car</p></Panel>
        </div>
      )}

      <div className="grid g2 mt">
        <WhatIf />
        <Panel title="Your yearly footprint" note={fp.data ? `${fp.data.total_kg} kg CO₂e a year · India average about ${fp.data.india_avg_kg}` : ''}>
          {!fp.data ? <Skeleton h={260} /> : (
            <ResponsiveContainer width="100%" height={260}>
              <BarChart data={fp.data.breakdown} layout="vertical" margin={{ left: 10 }}>
                <CartesianGrid stroke="#E3E8EC" horizontal={false} />
                <XAxis type="number" fontSize={12} stroke="#7A8591" unit=" kg" /><YAxis type="category" dataKey="name" fontSize={13} stroke="#4A5663" width={80} />
                <Tooltip formatter={(v) => [`${v} kg CO₂e`, 'Per year']} />
                <Bar dataKey="kg" radius={[0, 5, 5, 0]}>{fp.data.breakdown.map((b, i) => <Cell key={i} fill={['#2C5A85', '#16808A', '#C77712', '#3E8E41', '#7A8591'][i]} />)}</Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </Panel>
      </div>

      <div className="grid g3 mt">
        <Panel title="Challenges">
          {!ch.data ? <Skeleton h={200} /> : <div className="list">{ch.data.map((c) => (
            <div key={c.title}><div className="between"><b style={{ fontSize: 14.5 }}>{c.title}</b><span className="faint">{c.period} · +{c.reward}</span></div>
              <div className="bar mt-s"><span style={{ width: `${Math.min(100, (c.progress / c.goal) * 100)}%` }} /></div>
              <div className="faint mt-s">{c.progress}/{c.goal} {c.unit}</div></div>))}</div>}
        </Panel>
        <Panel title="Badges" note="Select an earned badge to print its certificate">
          {!s ? <Skeleton h={200} /> : <div className="grid g2" style={{ gap: 8 }}>{s.badges.map((b) => (
            <button key={b.key} className={`badge ${b.earned ? '' : 'off'}`} style={{ border: 0, textAlign: 'left', cursor: b.earned ? 'pointer' : 'default' }}
                    onClick={() => b.earned && certificate(b)} title={b.rule}><span className="ic"><Award size={18} /></span><span><b style={{ fontSize: 13.5 }}>{b.name}</b><div className="faint" style={{ fontSize: 12 }}>{b.rule}</div></span></button>))}</div>}
        </Panel>
        <Panel title="Family leaderboard" action={<AiTag mode={coach.data?.mode} />}>
          {!s ? <Skeleton h={200} /> : <div className="list">{s.family.map((f, i) => (
            <div key={f.name} className="between"><span><b className="num">{i + 1}</b>&nbsp; {f.name}</span><b className="num">{f.points}</b></div>))}</div>}
          {coach.data && <div className="panel sunk mt"><b style={{ fontSize: 14 }}>Coach</b><p style={{ fontSize: 14 }} className="mt-s">{coach.data.review} Try: {coach.data.new_habit} Stretch: {coach.data.stretch_goal}</p></div>}
        </Panel>
      </div>

      <div className="grid g2 mt">
        <Panel title="Weekly progress" note="CO₂ avoided per week (kg)">
          {!s ? <Skeleton h={220} /> : (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={s.weekly} margin={{ left: -14 }}>
                <CartesianGrid stroke="#E3E8EC" vertical={false} /><XAxis dataKey="wk" fontSize={12} stroke="#7A8591" /><YAxis fontSize={12} stroke="#7A8591" />
                <Tooltip /><Bar dataKey="co2" name="kg CO₂" fill="#3E8E41" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </Panel>
        <Panel title="Recent actions">
          {!s ? <Skeleton h={220} /> : <div className="list" style={{ maxHeight: 240, overflowY: 'auto' }}>{s.ledger.map((l) => (
            <div key={l.id} className="between"><span style={{ fontSize: 14 }}>{l.action}<div className="faint">{l.who} · {l.created_at.slice(0, 10)}</div></span><span className={`chip ${l.points >= 0 ? 'ok' : 'bad'}`}>{l.points >= 0 ? '+' : ''}{l.points}</span></div>))}</div>}
        </Panel>
      </div>
    </>
  )
}

function ScoreRing({ score }) {
  const r = 46, c = 2 * Math.PI * r
  return (
    <div className="row" style={{ gap: 16 }}>
      <svg width="110" height="110" viewBox="0 0 110 110" role="img" aria-label={`Green score ${score} out of 100`}>
        <circle cx="55" cy="55" r={r} fill="none" stroke="#E3E8EC" strokeWidth="10" />
        <circle cx="55" cy="55" r={r} fill="none" stroke="#3E8E41" strokeWidth="10" strokeLinecap="round" strokeDasharray={`${(score / 100) * c} ${c}`} transform="rotate(-90 55 55)" />
        <text x="55" y="62" textAnchor="middle" fontFamily="Bricolage Grotesque, system-ui" fontWeight="700" fontSize="28" fill="#18222E">{score}</text>
      </svg>
      <div className="stat"><div className="v" style={{ fontSize: 20 }}>Green score</div><div className="l">out of 100</div></div>
    </div>
  )
}

function WhatIf() {
  const [c, setC] = useState({ wfh_days: 1, switch_km_week: 30, switch_to: 'metro', kwh_cut_pct: 10, induction: false, waste_cut_pct: 20, carpool: false })
  const [res, setRes] = useState(null)
  const [ai, setAi] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const id = setTimeout(async () => { setRes(await api('/api/impact/whatif', { method: 'POST', body: c })); setAi(null) }, 250)
    return () => clearTimeout(id)
  }, [c])
  async function explain() {
    setBusy(true)
    try { setAi((await api('/api/impact/whatif', { method: 'POST', body: { ...c, explain: true } })).ai) } finally { setBusy(false) }
  }
  const set = (k, num = true) => (e) => setC({ ...c, [k]: e.target.type === 'checkbox' ? e.target.checked : num ? +e.target.value : e.target.value })
  return (
    <Panel title="What-if simulator" note="Move the sliders; the numbers recalculate instantly" action={<AiTag mode={ai?.mode} />}>
      <div className="grid g2" style={{ gap: 14 }}>
        <label className="field">Work from home: <b>{c.wfh_days} day(s)/week</b><input type="range" min="0" max="5" value={c.wfh_days} onChange={set('wfh_days')} /></label>
        <label className="field">Move <b>{c.switch_km_week} km/week</b> from car to
          <input type="range" min="0" max="150" step="5" value={c.switch_km_week} onChange={set('switch_km_week')} /></label>
        <label className="field">Alternative mode<select value={c.switch_to} onChange={set('switch_to', false)}>{['metro', 'bus', 'cycle', 'walk', 'ev_car', 'two_wheeler'].map((m) => <option key={m}>{m}</option>)}</select></label>
        <label className="field">Cut electricity by <b>{c.kwh_cut_pct}%</b><input type="range" min="0" max="50" value={c.kwh_cut_pct} onChange={set('kwh_cut_pct')} /></label>
        <label className="field">Cut waste by <b>{c.waste_cut_pct}%</b><input type="range" min="0" max="80" step="5" value={c.waste_cut_pct} onChange={set('waste_cut_pct')} /></label>
        <div className="stack" style={{ gap: 6, justifyContent: 'center' }}>
          <label className="row"><input type="checkbox" checked={c.carpool} onChange={set('carpool')} />Carpool the rest</label>
          <label className="row"><input type="checkbox" checked={c.induction} onChange={set('induction')} />Cook on induction</label>
        </div>
      </div>
      {res && (
        <div className="panel sunk mt">
          <div className="row" style={{ gap: 26 }}>
            <div className="stat"><div className="v" style={{ color: 'var(--good)' }}>−{res.saved_kg}<small>kg CO₂/yr</small></div><div className="l">{res.saved_pct}% of your footprint</div></div>
            <div className="stat"><div className="v">₹{res.money_saved_inr.toLocaleString('en-IN')}</div><div className="l">Fuel saved a year</div></div>
            <div className="stat"><div className="v">{res.car_km_avoided.toLocaleString('en-IN')}</div><div className="l">Car-km avoided</div></div>
            <div className="stat"><div className="v">{res.trees_equivalent}</div><div className="l">Trees' worth of CO₂</div></div>
          </div>
          <p className="faint mt-s">{res.notes.join(' · ')}</p>
        </div>
      )}
      <div className="row mt"><button className="btn" onClick={explain} disabled={busy}><Sparkles size={16} />{busy ? 'Explaining…' : 'Explain this impact'}</button></div>
      {ai && <div className="mt"><p>{ai.explanation}</p><p className="muted mt-s">{ai.comparison}</p><p className="mt-s"><b>Easiest next step:</b> {ai.next_step}</p></div>}
      {res && <p className="faint mt">{res.method}</p>}
    </Panel>
  )
}

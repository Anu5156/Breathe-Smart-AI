import { useEffect, useRef, useState } from 'react'
import Markdown from 'react-markdown'
import { AlertOctagon, BookOpen, ExternalLink, HeartPulse, MapPin, Mic, Navigation, Phone, RefreshCw, Send, Siren, Volume2 } from 'lucide-react'
import { useApp } from '../App'
import { api, useApi } from '../api'
import { AiTag, ErrorBox, PageHead, Panel, Seg, Skeleton, Sources, useToast } from '../components/ui'
import { SPEECH_LANG } from '../i18n'

const SUGGEST = [
  'Is it safe for Meera to play outside this evening? She has asthma.',
  'Plan tomorrow for my mother so she avoids the worst smog.',
  'When should I open the windows today?',
  'Why is the air so bad today?',
  'If I take the metro instead of my car for 14 km, what is the impact?',
  'What does GRAP stage 3 mean for my family?',
]

export default function Assistant() {
  const [tab, setTab] = useState('chat')
  return (
    <>
      <PageHead title="AI Assistant" sub="A team of AI agents answers using live air data, the ML forecast, your family profile and trusted guidance. Every number comes from a tool, never guessed.">
        <Seg value={tab} onChange={setTab} label="Assistant sections" options={[['chat', 'Chat'], ['learn', 'Learn'], ['news', 'News'], ['emergency', 'Emergency']]} />
      </PageHead>
      {tab === 'chat' && <Chat />}
      {tab === 'learn' && <Learn />}
      {tab === 'news' && <News />}
      {tab === 'emergency' && <Emergency />}
    </>
  )
}

function Chat() {
  const { lang } = useApp()
  const toast = useToast()
  const [msgs, setMsgs] = useState(() => { try { return JSON.parse(sessionStorage.getItem('bs-chat') || '[]') } catch { return [] } })
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [rec, setRec] = useState(false)
  const end = useRef(null)
  const recog = useRef(null)
  const agents = useApi('/api/assistant/agents')
  const last = [...msgs].reverse().find((m) => m.role === 'assistant')

  useEffect(() => { const box = end.current?.parentElement; if (box) box.scrollTo({ top: box.scrollHeight, behavior: 'smooth' }); try { sessionStorage.setItem('bs-chat', JSON.stringify(msgs.slice(-30))) } catch { /* ignore */ } }, [msgs, busy])

  async function send(q) {
    const message = (q ?? text).trim()
    if (!message || busy) return
    setText(''); setErr(null)
    const history = msgs.map((m) => ({ role: m.role, content: m.content }))
    setMsgs((m) => [...m, { role: 'user', content: message }])
    setBusy(true)
    try {
      const r = await api('/api/assistant/chat', { method: 'POST', body: { message, history, language: lang } })
      setMsgs((m) => [...m, { role: 'assistant', content: r.answer, meta: r }])
    } catch (e) { setErr(e.message) } finally { setBusy(false) }
  }

  function voice() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SR) { toast('Voice input needs Chrome or Edge.'); return }
    if (rec) { recog.current?.stop(); return }
    const r = new SR(); r.lang = SPEECH_LANG[lang] || 'en-IN'; r.interimResults = false
    r.onresult = (e) => { const t = e.results[0][0].transcript; setText(t); send(t) }
    r.onend = () => setRec(false); r.onerror = () => setRec(false)
    recog.current = r; r.start(); setRec(true)
  }

  function speak(t) {
    if (!window.speechSynthesis) return
    speechSynthesis.cancel()
    const u = new SpeechSynthesisUtterance(t.replace(/[*_#[\]]/g, '').replace(/\[S\d+\]/g, ''))
    u.lang = SPEECH_LANG[lang] || 'en-IN'
    speechSynthesis.speak(u)
  }

  return (
    <div className="chat">
      <div className="chat-main">
        <div className="msgs" aria-live="polite">
          {msgs.length === 0 && (
            <div className="stack" style={{ margin: 'auto 0', gap: 14 }}>
              <h2>Ask about the air, your family, your home or your commute.</h2>
              <p className="muted">Try one of these, or use the microphone to ask in English, हिन्दी or ಕನ್ನಡ.</p>
              <div className="suggest">{SUGGEST.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}</div>
            </div>
          )}
          {msgs.map((m, i) => m.role === 'user'
            ? <div key={i} className="msg user">{m.content}</div>
            : (
              <div key={i} className="msg bot">
                <div className="by"><AiTag mode={m.meta?.mode} />{m.meta?.agents?.join(' + ')} · {(m.meta?.ms / 1000).toFixed(1)} s
                  <button className="btn sm quiet" style={{ padding: '2px 8px' }} onClick={() => speak(m.content)} aria-label="Read aloud"><Volume2 size={14} /></button>
                </div>
                {m.meta?.notice && <div className="chip warn" style={{ whiteSpace: 'normal', borderRadius: 10, padding: '6px 10px', marginBottom: 6, display: 'block' }}>AI service unavailable, answered offline: {m.meta.notice}</div>}
                <div className="bubble md"><Markdown>{m.content}</Markdown><Sources sources={m.meta?.sources} /></div>
              </div>
            ))}
          {busy && <div className="msg bot"><div className="by">Agents are working…</div><div className="typing"><i /><i /><i /></div></div>}
          <ErrorBox error={err} />
          <div ref={end} />
        </div>
        <form className="composer" onSubmit={(e) => { e.preventDefault(); send() }}>
          <button type="button" className={`icon-btn ${rec ? 'rec' : ''}`} onClick={voice} aria-label={rec ? 'Stop listening' : 'Speak your question'}><Mic size={18} /></button>
          <textarea rows={1} value={text} placeholder="Ask BreatheSmart…" aria-label="Your question"
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send() } }} />
          <button className="btn" disabled={busy || !text.trim()} style={{ height: 44 }}><Send size={16} />Send</button>
        </form>
      </div>

      <div className="stack" style={{ gap: 18, minHeight: 0, overflowY: 'auto' }}>
        <Panel title="How the last answer was made" note="Supervisor → specialist agents → tools → synthesiser">
          {!last ? <p className="faint">Ask something to see the agents and tool calls.</p> : (
            <div className="trace">
              {last.meta.trace.map((s, i) => (
                <div key={i} className="step">
                  <b>{s.step}</b>{s.ms ? <span className="faint"> · {(s.ms / 1000).toFixed(1)} s</span> : null}
                  {s.calls?.map((c, k) => <div key={k} className="tool" title={c.result_preview}>{c.tool}({Object.keys(c.args || {}).length ? JSON.stringify(c.args) : ''})</div>)}
                  <div className="d">{String(s.detail || '').slice(0, 600)}</div>
                </div>
              ))}
            </div>
          )}
        </Panel>
        <Panel title="Agent team">
          {agents.data ? (
            <div className="list">
              {agents.data.map((a) => <div key={a.key}><b style={{ fontSize: 14 }}>{a.name}</b><div className="faint">{a.role}</div></div>)}
            </div>
          ) : <Skeleton h={200} />}
        </Panel>
      </div>
    </div>
  )
}

function Learn() {
  const quiz = useApi('/api/education/quiz')
  const [newQuiz, setNewQuiz] = useState(false)
  async function makeNewQuiz() {
    setAns({}); setNewQuiz(true)
    try { quiz.setData(await api('/api/education/quiz?fresh=true')) } catch { quiz.reload() } finally { setNewQuiz(false) }
  }
  const docs = useApi('/api/education/docs')
  const toast = useToast()
  const [ans, setAns] = useState({})
  const [q, setQ] = useState('')
  const [tutor, setTutor] = useState(null)
  const [busy, setBusy] = useState(false)
  const qs = quiz.data?.questions || []
  const done = qs.length > 0 && Object.keys(ans).length === qs.length
  const score = qs.filter((x, i) => ans[i] === x.answer).length

  async function ask() {
    if (!q.trim()) return
    setBusy(true)
    try { setTutor(await api('/api/education/tutor', { method: 'POST', body: { question: q } })) } finally { setBusy(false) }
  }
  async function finish() {
    const r = await api('/api/education/quiz/complete', { method: 'POST', body: { score } })
    toast(`Quiz saved. +${r.points} green points`)
  }

  return (
    <div className="grid g2">
      <Panel title="Pollution tutor" note="Explains with everyday examples, then checks understanding" action={<AiTag mode={tutor?.mode} />}>
        <div className="row" style={{ flexWrap: 'nowrap' }}>
          <input className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. Why is smog worse in winter?"
                 onKeyDown={(e) => e.key === 'Enter' && ask()} />
          <button className="btn" onClick={ask} disabled={busy}><BookOpen size={16} />{busy ? 'Thinking…' : 'Explain'}</button>
        </div>
        {tutor && <div className="md mt"><Markdown>{tutor.answer}</Markdown><Sources sources={tutor.sources?.map((s) => ({ doc: s.doc, section: s.section, source: s.source }))} /></div>}
      </Panel>
      <Panel title="Quiz" note="Questions generated from the knowledge base" action={<div className="row"><AiTag mode={quiz.data?.mode} /><button className="btn ghost sm" onClick={makeNewQuiz} disabled={newQuiz}>{newQuiz ? 'Writing…' : 'New quiz'}</button></div>}>
        {quiz.loading && !quiz.data && <Skeleton h={260} />}
        {newQuiz && <p className="faint">Writing a new set of questions…</p>}
        {qs.map((x, i) => (
          <div key={i} style={{ marginBottom: 14 }}>
            <b style={{ fontSize: 14.5 }}>{i + 1}. {x.q}</b>
            <div className="row mt-s">
              {x.options.map((o, k) => {
                const picked = ans[i] === k
                const show = ans[i] !== undefined
                const cls = show && k === x.answer ? 'ok' : picked ? 'bad' : ''
                return <button key={k} className={`chip ${cls}`} style={{ border: 0, cursor: show ? 'default' : 'pointer' }}
                               disabled={show} onClick={() => setAns((a) => ({ ...a, [i]: k }))}>{o}</button>
              })}
            </div>
            {ans[i] !== undefined && <p className="faint mt-s">{x.why}</p>}
          </div>
        ))}
        {done && <div className="between"><b>Score {score}/{qs.length}</b><button className="btn sm" onClick={finish}>Claim points</button></div>}
      </Panel>
      <Panel title="Safety guides" note="The trusted documents the AI retrieves from" className="span2">
        {docs.data ? (
          <div className="grid g2">
            {docs.data.map((d) => (
              <details key={d.title} className="panel sunk">
                <summary style={{ cursor: 'pointer', fontWeight: 600 }}>{d.title}</summary>
                <p className="faint mt-s">{d.source}</p>
                {d.sections.map((s) => <div key={s.heading} className="mt-s"><b style={{ fontSize: 14 }}>{s.heading}</b><p className="muted" style={{ fontSize: 14 }}>{s.text}</p></div>)}
              </details>
            ))}
          </div>
        ) : <Skeleton h={160} />}
      </Panel>
    </div>
  )
}

function News() {
  const n = useApi('/api/news')
  const [busy, setBusy] = useState(false)
  async function refresh() {
    setBusy(true)
    try { n.setData(await api('/api/news?refresh=true')) } catch { n.reload() } finally { setBusy(false) }
  }
  const d = n.data
  return (
    <div className="stack" style={{ gap: 18 }}>
      <Panel title={d ? `Weather & air news for ${d.place}` : 'Weather & air news'}
             note={d?.papers?.length ? `From ${d.papers.join(', ')}${d.updated ? ` · updated ${d.updated}` : ''}` : 'Collecting weather and air-quality stories from India\'s major newspapers'}
             action={<div className="row"><AiTag mode={d?.mode} /><button className="btn ghost sm" onClick={refresh} disabled={busy || n.loading}><RefreshCw size={14} className={busy ? 'spinning' : ''} />Refresh</button></div>}>
        <ErrorBox error={n.error} retry={n.reload} />
        {n.loading && !d && <><p className="faint">Reading weather and air-quality stories from The Hindu, Times of India, Hindustan Times, Indian Express, NDTV and more…</p><Skeleton h={160} style={{ marginTop: 8 }} /></>}
        {d && <div className="md news-brief"><Markdown>{d.summary}</Markdown></div>}
      </Panel>
      {d?.items?.length > 0 && (
        <div className="news-list">
          {d.items.map((i) => (
            <a key={i.link} className="news-card" href={i.link} target="_blank" rel="noreferrer">
              <div className="between">
                <span className="news-paper">{i.paper}</span>
                <span className={`chip ${i.scope === 'local' ? 'ok' : ''}`}>{i.scope === 'local' ? 'Near you' : i.scope === 'state' ? 'Your state' : 'India'}</span>
              </div>
              <b className="news-title">{i.title}</b>
              {i.note && <p className="news-note">{i.note}</p>}
              <div className="between faint" style={{ fontSize: 12.5 }}><span>{i.date}</span><span>Read <ExternalLink size={12} style={{ verticalAlign: -1 }} /></span></div>
            </a>
          ))}
        </div>
      )}
    </div>
  )
}

function Emergency() {
  const e = useApi('/api/assistant/emergency')
  const h = useApi('/api/emergency/hospitals')
  if (e.error) return <ErrorBox error={e.error} retry={e.reload} />
  if (!e.data) return <Skeleton h={300} />
  const d = e.data
  const tone = d.level === 'severe' ? 'bad' : d.level === 'very_poor' ? 'warn' : 'ok'
  return (
    <div className="stack" style={{ gap: 18 }}>
      <section className={`em-banner ${tone}`}>
        <Siren size={26} />
        <div style={{ flex: 1 }}>
          <b style={{ fontSize: 18 }}>{d.title}</b>
          <div className="muted">AQI right now: <b>{d.aqi}</b>{d.band?.name ? ` (${d.band.name})` : ''}. Emergency steps switch on automatically above 400.</div>
        </div>
        <div className="row">
          {d.contacts.map((c) => <CallButton key={c.number} number={c.number} label={c.label} primary={c.number === '112'} />)}
        </div>
      </section>

      <div className="grid g2">
        <Panel title="What to do now">
          <ol className="stack" style={{ paddingLeft: 20, margin: 0, gap: 8 }}>{d.steps.map((s) => <li key={s}>{s}</li>)}</ol>
        </Panel>
        <Panel title="Get help immediately if" note="Call 112 or 108, or go to the nearest hospital">
          <ul className="em-danger">{d.danger_signs.map((s) => <li key={s}><AlertOctagon size={15} />{s}</li>)}</ul>
        </Panel>
      </div>

      {d.family.length > 0 && (
        <Panel title="Watch your family" note="From the health details in Family Care">
          <div className="grid g3">
            {d.family.map((m) => (
              <div key={m.name} className="em-member">
                <div className="row"><HeartPulse size={16} /><b>{m.name}</b>{m.conditions && m.conditions !== 'none' && <span className="chip">{m.conditions}</span>}</div>
                {m.notes.map((t) => <p key={t} className="muted mt-s" style={{ fontSize: 14 }}>{t}</p>)}
              </div>
            ))}
          </div>
        </Panel>
      )}

      <Panel title="Nearest hospitals" note={h.data?.items?.length ? `Within ${h.data.radius_km} km, from OpenStreetMap` : 'Looking up hospitals near your location'}
             action={h.data?.maps && <a className="btn ghost sm" href={h.data.maps} target="_blank" rel="noreferrer"><MapPin size={14} />Open in Google Maps</a>}>
        <ErrorBox error={h.error} retry={h.reload} />
        {h.loading && !h.data && <Skeleton h={140} />}
        {h.data?.error && <p className="faint">{h.data.error}</p>}
        {h.data?.items?.length > 0 && (
          <div className="list">
            {h.data.items.map((x) => (
              <div key={x.name + x.lat} className="between" style={{ gap: 12, flexWrap: 'wrap' }}>
                <div>
                  <b>{x.name}</b> {x.emergency && <span className="chip bad">Emergency dept</span>}
                  <div className="faint">{x.kind} · {x.km} km away{x.address ? ` · ${x.address}` : ''}</div>
                </div>
                <div className="row">
                  {x.phone && <CallButton number={x.phone.split(/[;,]/)[0].replace(/\s/g, '')} label={x.name} small text="Call" />}
                  <a className="btn sm" href={x.directions} target="_blank" rel="noreferrer"><Navigation size={14} />Directions</a>
                </div>
              </div>
            ))}
          </div>
        )}
        {h.data && !h.data.error && h.data.items.length === 0 && <p className="faint">No hospitals are mapped nearby. Use Open in Google Maps.</p>}
      </Panel>

      <Panel title="Why these steps" note="Retrieved guidance">
        {d.sources.map((s) => <div key={s.section} className="mt-s"><b style={{ fontSize: 14 }}>{s.section}</b><p className="muted" style={{ fontSize: 14 }}>{s.text}</p><p className="faint">{s.source}</p></div>)}
      </Panel>
    </div>
  )
}

const IS_PHONE = typeof window !== 'undefined' &&
  (/Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || window.matchMedia?.('(pointer: coarse)').matches)

/**
 * Call button. On a phone, tapping opens the dialer with the number ready (browsers always ask for one
 * confirm tap before a call, for safety). A laptop cannot place phone calls itself, so there we also hand the
 * number to Windows (Phone Link / Skype take it if set up) and show a code to scan with a phone to call at once.
 */
function CallButton({ number, label, primary, small, text }) {
  const [open, setOpen] = useState(false)
  const [qrOk, setQrOk] = useState(true)
  const tel = `tel:${number}`
  return (
    <>
      <a className={`btn ${primary ? '' : 'ghost'} ${small ? 'sm' : ''}`} href={tel} title={`Call ${label || number}`}
         onClick={() => { if (!IS_PHONE) setOpen(true) }}>
        <Phone size={small ? 14 : 15} />{text || number}
      </a>
      {open && (
        <div className="call-sheet" role="dialog" aria-modal="true" aria-label={`Call ${number}`} onClick={() => setOpen(false)}>
          <div className="call-card" onClick={(e) => e.stopPropagation()}>
            <div className="call-num">{number}</div>
            <div className="muted">{label}</div>
            <img src={`https://api.qrserver.com/v1/create-qr-code/?size=180x180&margin=8&data=${encodeURIComponent(tel)}`}
                 width="180" height="180" alt={`QR code to call ${number}`} onError={() => setQrOk(false)}
                 style={{ display: qrOk ? 'block' : 'none' }} />
            <p style={{ margin: 0 }}>{qrOk ? <>Scan with your phone camera to call <b>{number}</b> right away.</> : <>Dial <b>{number}</b> on your phone now.</>}</p>
            <p className="faint" style={{ margin: 0, fontSize: 13 }}>Computers can’t make phone calls. If your phone is linked with Windows Phone Link, the call has already been sent to it.</p>
            <div className="row" style={{ justifyContent: 'center' }}>
              <a className="btn" href={tel}><Phone size={15} />Try again</a>
              <button className="btn ghost" onClick={() => setOpen(false)}>Close</button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

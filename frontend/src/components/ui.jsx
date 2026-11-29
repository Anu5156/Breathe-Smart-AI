import { createContext, useCallback, useContext, useState } from 'react'
import { Sparkles } from 'lucide-react'
import { bandOf } from '../api'

export function Panel({ title, note, action, children, className = '', ...rest }) {
  return (
    <section className={`panel ${className}`} {...rest}>
      {(title || action) && (
        <div className="panel-head">
          <div>
            {title && <h3>{title}</h3>}
            {note && <p className="faint" style={{ whiteSpace: 'normal', marginTop: 2 }}>{note}</p>}
          </div>
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function PageHead({ title, sub, children }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {sub && <p className="muted">{sub}</p>}
      </div>
      {children && <div className="row">{children}</div>}
    </header>
  )
}

export function Stat({ value, unit, label }) {
  return (
    <div className="stat">
      <div className="v">{value ?? '—'}{unit && <small>{unit}</small>}</div>
      <div className="l">{label}</div>
    </div>
  )
}

export function AqiPill({ aqi, label }) {
  const b = bandOf(aqi)
  return (
    <span className="aqi-pill" title={`AQI ${aqi}: ${b.name}`}>
      <i style={{ background: b.color, color: aqi > 100 && aqi <= 200 ? '#3B2F05' : '#fff' }}>{aqi ?? '—'}</i>
      {label ?? b.name}
    </span>
  )
}

export function AiTag({ mode }) {
  if (!mode) return null
  return mode !== 'offline'
    ? <span className="chip ai"><Sparkles size={13} /> {mode === 'groq' ? 'Groq' : 'Gemini'}</span>
    : <span className="chip" title="Add GEMINI_API_KEY or GROQ_API_KEY to backend/.env for full GenAI">Offline AI</span>
}

export function SimTag({ on, label = 'Simulated' }) {
  return on ? <span className="chip sim" title="Live data was not reachable or the feature uses simulated input">{label}</span> : null
}

export function Skeleton({ h = 120, className = '', style }) {
  return <div className={`skeleton ${className}`} style={{ height: h, ...style }} />
}

export function ErrorBox({ error, retry }) {
  if (!error) return null
  return (
    <div className="error-box row" role="alert">
      <span className="grow">{error}</span>
      {retry && <button className="btn sm quiet" onClick={retry}>Try again</button>}
    </div>
  )
}

export function Seg({ value, options, onChange, label }) {
  return (
    <div className="seg" role="tablist" aria-label={label}>
      {options.map((o) => {
        const [v, l] = Array.isArray(o) ? o : [o, o]
        return <button key={v} role="tab" aria-selected={value === v} className={value === v ? 'on' : ''} onClick={() => onChange(v)}>{l}</button>
      })}
    </div>
  )
}

export function Sources({ sources }) {
  if (!sources?.length) return null
  return (
    <details className="mt-s faint">
      <summary className="clickable">Sources ({sources.length})</summary>
      <ul style={{ margin: '6px 0 0', paddingLeft: 18 }}>
        {sources.map((s, i) => <li key={i}>{s.id ? `[${s.id}] ` : ''}{s.doc} — {s.section}. <em>{s.source}</em></li>)}
      </ul>
    </details>
  )
}

const ToastCtx = createContext(() => {})
export function ToastProvider({ children }) {
  const [msg, setMsg] = useState(null)
  const show = useCallback((m) => { setMsg(m); setTimeout(() => setMsg(null), 3200) }, [])
  return (
    <ToastCtx.Provider value={show}>
      {children}
      {msg && <div className="toast" role="status">{msg}</div>}
    </ToastCtx.Provider>
  )
}
export const useToast = () => useContext(ToastCtx)

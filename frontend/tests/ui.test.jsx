// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AiTag, AqiPill, ErrorBox, Panel, SimTag, Stat } from '@/components/ui'

afterEach(cleanup)

// ── AqiPill ──────────────────────────────────────────────────────────────────
describe('AqiPill', () => {
  it('shows the number and band name, with a text label (not colour only)', () => {
    render(<AqiPill aqi={156} />)
    expect(screen.getByText('156')).toBeTruthy()
    expect(screen.getByText('Moderate')).toBeTruthy()
    expect(screen.getByTitle('AQI 156: Moderate')).toBeTruthy()
  })
  it('handles a missing reading gracefully', () => {
    render(<AqiPill aqi={undefined} />)
    expect(screen.getByText('—')).toBeTruthy()
  })
  it('shows Good for AQI 0', () => {
    render(<AqiPill aqi={0} />)
    expect(screen.getByText('Good')).toBeTruthy()
  })
  it('shows Very poor for AQI 400', () => {
    render(<AqiPill aqi={400} />)
    expect(screen.getByText('Very poor')).toBeTruthy()
  })
})

// ── AiTag ────────────────────────────────────────────────────────────────────
describe('AiTag', () => {
  it('names the AI that wrote the text (Groq)', () => {
    render(<AiTag mode="groq" />)
    expect(screen.getByText(/Groq/)).toBeTruthy()
  })
  it('names the AI that wrote the text (Gemini)', () => {
    render(<AiTag mode="gemini" />)
    expect(screen.getByText(/Gemini/)).toBeTruthy()
  })
  it('says clearly when the answer was written offline', () => {
    render(<AiTag mode="offline" />)
    expect(screen.getByText('Offline AI')).toBeTruthy()
  })
  it('shows nothing while loading', () => {
    const { container } = render(<AiTag />)
    expect(container.innerHTML).toBe('')
  })
})

// ── ErrorBox ─────────────────────────────────────────────────────────────────
describe('ErrorBox', () => {
  it('is announced to screen readers and retries on click', () => {
    const retry = vi.fn()
    render(<ErrorBox error="Cannot reach the server" retry={retry} />)
    expect(screen.getByRole('alert').textContent).toContain('Cannot reach the server')
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    expect(retry).toHaveBeenCalledOnce()
  })
  it('renders nothing when there is no error', () => {
    const { container } = render(<ErrorBox error={null} />)
    expect(container.innerHTML).toBe('')
  })
  it('renders nothing when error is undefined', () => {
    const { container } = render(<ErrorBox />)
    expect(container.innerHTML).toBe('')
  })
})

// ── Panel, Stat, SimTag ───────────────────────────────────────────────────────
describe('Panel', () => {
  it('shows title, note and children', () => {
    render(<Panel title="Exposure history" note="Last 14 days"><p>chart</p></Panel>)
    expect(screen.getByRole('heading', { name: 'Exposure history' })).toBeTruthy()
    expect(screen.getByText('Last 14 days')).toBeTruthy()
    expect(screen.getByText('chart')).toBeTruthy()
  })
  it('renders without a note', () => {
    render(<Panel title="Stats"><p>data</p></Panel>)
    expect(screen.getByRole('heading', { name: 'Stats' })).toBeTruthy()
  })
})

describe('Stat', () => {
  it('shows a dash for missing values', () => {
    render(<Stat value={null} label="Wind" />)
    expect(screen.getByText('—')).toBeTruthy()
  })
  it('shows the value and label when present', () => {
    render(<Stat value="42" label="Humidity" unit="%" />)
    expect(screen.getByText('42')).toBeTruthy()
    expect(screen.getByText('Humidity')).toBeTruthy()
  })
})

describe('SimTag', () => {
  it('only appears for simulated data', () => {
    const { container, rerender } = render(<SimTag on={false} />)
    expect(container.innerHTML).toBe('')
    rerender(<SimTag on />)
    expect(screen.getByText('Simulated')).toBeTruthy()
  })
})

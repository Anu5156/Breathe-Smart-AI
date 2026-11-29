// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AiTag, AqiPill, ErrorBox, Panel, SimTag, Stat } from './ui'

afterEach(cleanup)

describe('AqiPill', () => {
  it('shows the number and band name, with a text label (not colour only)', () => {
    render(<AqiPill aqi={156} />)
    expect(screen.getByText('156')).toBeTruthy()
    expect(screen.getByText('Moderate')).toBeTruthy()
    expect(screen.getByTitle('AQI 156: Moderate')).toBeTruthy()
  })
  it('handles a missing reading', () => {
    render(<AqiPill aqi={undefined} />)
    expect(screen.getByText('—')).toBeTruthy()
  })
})

describe('AiTag', () => {
  it('names the AI that wrote the text', () => {
    render(<AiTag mode="groq" />)
    expect(screen.getByText(/Groq/)).toBeTruthy()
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
})

describe('Panel, Stat and SimTag', () => {
  it('Panel shows title, note and content', () => {
    render(<Panel title="Exposure history" note="Last 14 days"><p>chart</p></Panel>)
    expect(screen.getByRole('heading', { name: 'Exposure history' })).toBeTruthy()
    expect(screen.getByText('Last 14 days')).toBeTruthy()
    expect(screen.getByText('chart')).toBeTruthy()
  })
  it('Stat shows a dash for missing values', () => {
    render(<Stat value={null} label="Wind" />)
    expect(screen.getByText('—')).toBeTruthy()
  })
  it('SimTag only appears for simulated data', () => {
    const { container, rerender } = render(<SimTag on={false} />)
    expect(container.innerHTML).toBe('')
    rerender(<SimTag on />)
    expect(screen.getByText('Simulated')).toBeTruthy()
  })
})

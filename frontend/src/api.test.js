import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, BANDS, bandOf, hhmm, titleCase } from './api'

describe('AQI bands (CPCB)', () => {
  it('maps AQI values to the right band', () => {
    expect(bandOf(0).name).toBe('Good')
    expect(bandOf(50).name).toBe('Good')
    expect(bandOf(51).name).toBe('Satisfactory')
    expect(bandOf(150).name).toBe('Moderate')
    expect(bandOf(450).name).toBe('Severe')
  })
  it('treats a missing AQI as 0 instead of crashing', () => {
    expect(bandOf(undefined).name).toBe('Good')
  })
  it('has six bands in increasing order', () => {
    expect(BANDS).toHaveLength(6)
    BANDS.slice(1).forEach((b, i) => expect(b.max).toBeGreaterThan(BANDS[i].max))
  })
})

describe('formatting helpers', () => {
  it('hhmm takes the clock time from an ISO timestamp', () => {
    expect(hhmm('2026-11-29T08:30:00')).toBe('08:30')
    expect(hhmm(null)).toBe('')
  })
  it('titleCase turns API keys into readable labels', () => {
    expect(titleCase('garbage_burning')).toBe('Garbage burning')
    expect(titleCase(undefined)).toBe('')
  })
})

describe('api()', () => {
  afterEach(() => vi.unstubAllGlobals())

  it('sends JSON and returns the parsed reply', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ ok: true }), {
      status: 200, headers: { 'content-type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(api('/api/ping', { method: 'POST', body: { a: 1 } })).resolves.toEqual({ ok: true })
    const [, opts] = fetchMock.mock.calls[0]
    expect(opts.method).toBe('POST')
    expect(opts.headers['Content-Type']).toBe('application/json')
    expect(JSON.parse(opts.body)).toEqual({ a: 1 })
  })

  it('shows the server\'s own error message', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ detail: 'That family member no longer exists.' }), {
      status: 404, headers: { 'content-type': 'application/json' } })))
    await expect(api('/api/family/9', { method: 'DELETE' })).rejects.toThrow('no longer exists')
  })

  it('explains clearly when the backend is not running', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api('/api/health')).rejects.toThrow('Cannot reach the BreatheSmart server')
  })
})

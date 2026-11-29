// @vitest-environment jsdom
import { StrictMode } from 'react'
import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { useApi } from '@/api'

function Show({ path }) {
  const { data, loading } = useApi(path)
  return <p>{loading ? 'loading' : data?.value}</p>
}

afterEach(() => vi.unstubAllGlobals())

describe('useApi', () => {
  it('shows the data in React StrictMode (components mount twice in development)', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify({ value: 'ready' }), {
      status: 200, headers: { 'content-type': 'application/json' },
    })))
    render(<StrictMode><Show path={`/api/test-${Date.now()}`} /></StrictMode>)
    expect(await screen.findByText('ready')).toBeTruthy()
  })
})

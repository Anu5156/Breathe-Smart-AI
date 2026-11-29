// Global test setup for Vitest + jsdom
import { afterEach, vi } from 'vitest'
import { cleanup } from '@testing-library/react'

// Auto-cleanup after every test
afterEach(cleanup)

// Stub browser APIs that jsdom does not implement
Object.defineProperty(window, 'matchMedia', {
  writable: true,
  value: vi.fn().mockImplementation((query) => ({
    matches: false,
    media: query,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(),
  })),
})

// Silence noisy console.error from React in tests
const originalError = console.error
beforeEach(() => {
  console.error = (...args) => {
    if (args[0]?.includes?.('Warning:') || args[0]?.includes?.('ReactDOM')) return
    originalError(...args)
  }
})
afterEach(() => { console.error = originalError })

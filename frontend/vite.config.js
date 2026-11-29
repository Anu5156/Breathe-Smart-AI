import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'

// 127.0.0.1, not localhost: on Windows, Node resolves localhost to IPv6 (::1) but uvicorn listens on IPv4
const API = process.env.VITE_API_URL || 'http://127.0.0.1:8000'
const isTesting = process.env.VITEST !== undefined

export default defineConfig({
  plugins: [
    react(),
    // Offline Protection Mode: skip PWA plugin during tests (it causes worker errors in jsdom)
    ...(!isTesting ? [VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        name: 'BreatheSmart AI', short_name: 'BreatheSmart', theme_color: '#18222E', background_color: '#EDF0F2',
        display: 'standalone', icons: [{ src: '/icon.svg', sizes: 'any', type: 'image/svg+xml' }]
      },
      workbox: {
        navigateFallbackDenylist: [/^\/api/],
        runtimeCaching: [{
          urlPattern: ({ url }) => url.pathname.startsWith('/api/') && !url.pathname.startsWith('/api/assistant'),
          handler: 'NetworkFirst',
          options: { cacheName: 'api', networkTimeoutSeconds: 8, expiration: { maxEntries: 80, maxAgeSeconds: 86400 * 2 } }
        }]
      }
    })] : []),
  ],
  // Pre-bundle every library up front. Pages are lazy-loaded, so without this Vite discovers
  // recharts/leaflet/markdown on first visit and reloads the whole page to re-optimise.
  optimizeDeps: {
    include: ['react', 'react-dom', 'react-dom/client', 'react-router-dom', 'recharts', 'leaflet',
      'react-leaflet', 'react-markdown', 'lucide-react']
  },
  server: {
    port: 5173,
    proxy: { '/api': API, '/uploads': API },
    // Compile all pages when the dev server starts, not when you first click them
    warmup: { clientFiles: ['./src/App.jsx', './src/pages/*.jsx'] }
  },
  preview: { port: 4173, proxy: { '/api': API, '/uploads': API } },

  // ── Vitest ───────────────────────────────────────────────────────────────
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.js'],
    include: ['src/**/*.test.{js,jsx}'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'lcov'],
      include: ['src/**/*.{js,jsx}'],
      exclude: ['src/main.jsx', 'src/**/*.test.*'],
    },
  },
})

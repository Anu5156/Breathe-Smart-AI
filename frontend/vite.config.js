import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import path from 'path'
import { fileURLToPath } from 'url'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const API = process.env.VITE_API_URL || 'http://127.0.0.1:8000'
const isTesting = process.env.VITEST !== undefined

export default defineConfig({
  plugins: [
    react(),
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
  optimizeDeps: {
    include: ['react', 'react-dom', 'react-dom/client', 'react-router-dom', 'recharts', 'leaflet',
      'react-leaflet', 'react-markdown', 'lucide-react']
  },
  server: {
    port: 5173,
    proxy: { '/api': API, '/uploads': API },
    warmup: { clientFiles: ['./src/App.jsx', './src/pages/*.jsx'] }
  },
  preview: { port: 4173, proxy: { '/api': API, '/uploads': API } },

  // ── Vitest: tests live in frontend/tests/ ────────────────────────────────
  test: {
    globals: true,
    environment: 'jsdom',
    setupFiles: ['./src/test-setup.js'],
    include: ['tests/**/*.test.{js,jsx}'],
    alias: {
      '@': path.join(__dirname, 'src'),
    },
    coverage: {
      provider: 'v8',
      reporter: ['text', 'lcov'],
      include: ['src/**/*.{js,jsx}'],
      exclude: ['src/main.jsx'],
    },
  },
})

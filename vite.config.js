import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The backend refuses /api calls without its per-run token (backend/api_security.py).
// Run from source, it writes the token to .backend-token beside its database,
// which is backend/ unless PORTFOLIO_DB_DIR points elsewhere.
const ROOT = path.dirname(fileURLToPath(import.meta.url))
const TOKEN_FILE = path.join(process.env.PORTFOLIO_DB_DIR || path.join(ROOT, 'backend'), '.backend-token')
const DEV_UI_ORIGINS = new Set(['http://localhost:5173', 'http://127.0.0.1:5173'])

function readBackendToken() {
  try {
    return fs.readFileSync(TOKEN_FILE, 'utf8').trim()
  } catch {
    return ''
  }
}

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // The native file watcher missed edits several times on this Windows
    // checkout, leaving the window on an old or empty module until a touch
    // and reload. Polling is slower to notice a change but doesn't miss one.
    // Set VITE_NO_POLLING=1 to go back to native events. The ignored folders
    // hold no UI source and several thousand files (the backend and its live
    // database included), which polling would otherwise stat every cycle.
    watch: process.env.VITE_NO_POLLING
      ? undefined
      : {
          usePolling: true,
          interval: 300,
          binaryInterval: 1000,
          ignored: [
            '**/backend/**', '**/release/**', '**/installer/**', '**/marketing_video/**',
            '**/dist/**', '**/build/**', '**/docs/**', '**/tmp_*', '**/tmp_*/**',
            '**/*.db', '**/*.db-*', '**/*.log',
          ],
        },
    proxy: {
      '/api': {
        // 127.0.0.1, not localhost: Flask listens on IPv4 only, and on macOS
        // Node resolves localhost to ::1 first, so every proxied call failed.
        // VITE_API_TARGET points the page smoke tests (e2e/) at their own backend.
        target: process.env.VITE_API_TARGET || 'http://127.0.0.1:5001',
        // Long scanner force-refresh requests (500+ tickers × yfinance
        // rate-limited batches) can take ~5–10 minutes.  Bump both timeouts
        // — `timeout` is the socket read timeout to the target, and
        // `proxyTimeout` is how long http-proxy itself waits for the
        // backend response.  If either is short the proxy returns a
        // "<!doctype" HTML error page instead of the Flask JSON.
        timeout: 900000,       // 15 min
        proxyTimeout: 900000,  // 15 min
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq, req) => {
            // Only the dev UI's own requests get the token. Another site can
            // send requests through this proxy too; those carry its Origin or
            // a cross-site fetch marker and go on without the token.
            const origin = req.headers.origin
            if ((origin && !DEV_UI_ORIGINS.has(origin)) || req.headers['sec-fetch-site'] === 'cross-site') return
            const token = readBackendToken()
            if (token) proxyReq.setHeader('X-Portfolio-Token', token)
          })
        },
      },
    },
  },
  base: './',
  build: {
    outDir: 'dist',
  },
})

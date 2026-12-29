// Page smoke tests: open every page against a fresh, empty database and fail
// on a crash. Run with `npm run test:pages`. See e2e/pages.spec.mjs.
import os from 'node:os'
import path from 'node:path'
import { defineConfig } from '@playwright/test'

const BACKEND_PORT = Number(process.env.SMOKE_BACKEND_PORT || 5011)
const UI_PORT = Number(process.env.SMOKE_UI_PORT || 5183)
const PYTHON = process.env.SMOKE_PYTHON || (process.platform === 'win32' ? 'py' : 'python3')
const DB_DIR = path.join(os.tmpdir(), `portfolio-page-smoke-db-${BACKEND_PORT}`)

export default defineConfig({
  testDir: 'e2e',
  testMatch: '*.spec.mjs',
  timeout: 60_000,
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['github']] : 'list',
  use: {
    baseURL: `http://localhost:${UI_PORT}`,
    // Edge ships with Windows and GitHub's runners, so no browser download is needed.
    channel: process.env.SMOKE_BROWSER_CHANNEL || 'msedge',
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
  },
  webServer: [
    {
      command: `${PYTHON} scripts/smoke-backend.py "${DB_DIR}" ${BACKEND_PORT}`,
      url: `http://127.0.0.1:${BACKEND_PORT}/api/health`,
      timeout: 180_000,
      reuseExistingServer: false,
      stdout: 'ignore',
      stderr: 'pipe',
    },
    {
      command: `npx vite --port ${UI_PORT} --strictPort`,
      url: `http://localhost:${UI_PORT}`,
      env: { VITE_API_TARGET: `http://127.0.0.1:${BACKEND_PORT}`, VITE_NO_POLLING: '1' },
      timeout: 120_000,
      reuseExistingServer: false,
    },
  ],
})

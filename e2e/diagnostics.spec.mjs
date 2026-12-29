import { test, expect } from '@playwright/test'
import { readFile } from 'node:fs/promises'

async function download(page) {
  const file = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Save diagnostics' }).click()
  const result = await file
  expect(result.suggestedFilename()).toMatch(/^portfolio-diagnostics-.*\.json$/)
  return JSON.parse(await readFile(await result.path(), 'utf8'))
}

test('save a private health report locally, even if a later health check fails', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted')
    window.portfolioDesktop = {
      diagnosticEvents: async () => [
        { event: 'database error', at: new Date().toISOString(), message: 'private-content' },
      ],
    }
  })
  await page.goto('/#/health-of-data')
  const report = await download(page)
  const pkg = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8'))
  expect(report.app_version).toBe(pkg.version)
  expect(report.data_health.providers.some(p => p.check === 'Yahoo Finance')).toBe(true)
  expect(report.request_log).toContainEqual(expect.objectContaining({ area: 'data-health', outcome: 200 }))
  expect(report.desktop_log[0].event).toBe('database error')
  expect(JSON.stringify(report)).not.toContain('private-content')

  await page.route('**/api/data-health?*', route => route.fulfill({ status: 503, body: 'private-content' }))
  await page.getByRole('button', { name: 'Check again' }).click()
  await expect(page.getByText(/Health check failed/)).toBeVisible()
  const fallback = await download(page)
  expect(fallback.data_health.status).toBe('unavailable')
  expect(fallback.request_log).toContainEqual(expect.objectContaining({ area: 'data-health', outcome: 503 }))
  expect(JSON.stringify(fallback)).not.toContain('private-content')
})

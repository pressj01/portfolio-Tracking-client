import { test, expect } from '@playwright/test'
import { readFile } from 'node:fs/promises'

async function download(page, format) {
  const file = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Save diagnostics' }).click()
  const result = await file
  expect(result.suggestedFilename()).toMatch(/^portfolio-diagnostics-/)
  expect(result.suggestedFilename().endsWith('.' + format)).toBe(true)
  const text = await readFile(await result.path(), 'utf8')
  expect(text).not.toContain('private-content')
  return format === 'json' ? JSON.parse(text) : text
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
  const pkg = JSON.parse(await readFile(new URL('../package.json', import.meta.url), 'utf8'))
  const format = page.getByRole('combobox', { name: 'Diagnostics format' })
  await expect(format).toHaveValue('csv')
  const csv = await download(page, 'csv')
  expect(csv).toMatch(/^\uFEFFSection,Check or event,/)
  expect(csv).toContain('Details,Duration (ms)')
  expect(csv).toContain('Sources,Real GDP and contributions,')
  expect(csv).toMatch(/Request log,data-health,200,[^,]+Z,,,,,\d+/)
  expect(csv).toContain('Report,App version,' + pkg.version + ',')
  expect(csv).toContain('Providers,Yahoo Finance,')
  expect(csv).toContain('Request log,data-health,200,')
  expect(csv).toContain('Desktop log,database error,')

  await format.selectOption('json')
  const report = await download(page, 'json')
  expect(report.data_health.checked_at).toMatch(/Z$/)
  expect(report.request_log.every(row => Number.isInteger(row.duration_ms) && row.duration_ms >= 0)).toBe(true)
  expect(report.app_version).toBe(pkg.version)
  expect(report.data_health.providers.some(p => p.check === 'Yahoo Finance')).toBe(true)
  expect(report.request_log).toContainEqual(expect.objectContaining({ area: 'data-health', outcome: 200 }))
  expect(report.desktop_log[0].event).toBe('database error')

  await page.route('**/api/data-health?*', route => route.fulfill({ status: 503, body: 'private-content' }))
  await page.getByRole('button', { name: 'Check again' }).click()
  await expect(page.getByText(/Health check failed/)).toBeVisible()
  const fallback = await download(page, 'json')
  expect(fallback.data_health.status).toBe('unavailable')
  expect(fallback.request_log).toContainEqual(expect.objectContaining({ area: 'data-health', outcome: 503 }))
  await format.selectOption('csv')
  const fallbackCsv = await download(page, 'csv')
  expect(fallbackCsv).toContain('Data health,Overall,unavailable,')
  expect(fallbackCsv).toContain('Request log,data-health,503,')
  expect(fallbackCsv).toContain('Server error,')
})

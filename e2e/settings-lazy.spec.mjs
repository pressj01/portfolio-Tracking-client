import { test, expect } from '@playwright/test'

// Settings cards that read their own data (API keys, outside services) load
// only when scrolled near the screen (src/components/LazySection.jsx).
test('settings cards load when scrolled to, not when the page opens', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted'))
  const asked = []
  page.on('request', request => {
    const path = new URL(request.url()).pathname
    if (/\/api\/(alpha-vantage|assistant)\/provider/.test(path)) asked.push(path)
  })
  await page.goto('/#/settings')
  await expect(page.getByRole('heading', { name: 'Appearance' })).toBeVisible()
  await page.waitForTimeout(1500)
  expect(asked).toEqual([])

  await page.getByLabel('Alpha Vantage', { exact: true }).scrollIntoViewIfNeeded()
  await expect(page.getByRole('heading', { name: 'Alpha Vantage Analyst Estimates' })).toBeVisible()
  await expect(page.getByRole('heading', { name: /Ask Your Portfolio \(Claude\)/ })).toBeVisible()
  expect(asked).toContain('/api/alpha-vantage/provider')
  expect(asked).toContain('/api/assistant/provider')
})

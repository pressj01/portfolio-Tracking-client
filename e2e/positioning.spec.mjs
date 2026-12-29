import { test, expect } from '@playwright/test'

test('Options Positioning reports unavailable chains and retries on Refresh', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted'))
  const endpoint = '**/api/macro/positioning*'
  const message = 'No current option chains. Check Yahoo availability and retry.'
  await page.route(endpoint, route => route.fulfill({ status: 503, json: { error: message } }))
  await page.goto('/#/options-positioning')
  const panel = page.locator('.positioning')
  await expect(panel.getByRole('alert')).toHaveText(message)
  const levels = panel.getByRole('heading', { name: 'Market levels · USD' })
  await expect(levels).toHaveCount(0)

  // Retry against Flask using the smoke server's deterministic market feed.
  await page.unroute(endpoint)
  const retry = page.waitForRequest(r => new URL(r.url()).pathname === '/api/macro/positioning')
  await panel.getByRole('button', { name: 'Refresh' }).click()
  expect((await retry).postDataJSON()).toEqual({ force: true })
  await expect(levels).toBeVisible()
  await expect(panel.getByRole('alert')).toHaveCount(0)
})

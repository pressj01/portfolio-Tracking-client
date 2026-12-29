import { test, expect } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted'))
})

test('income dependency uses annual income shares and links to concentration', async ({ page }) => {
  const holdings = Array.from({ length: 12 }, (_, i) => ({
    ticker: 'TEST' + i, quantity: 10, current_value: 1000, estim_payment_per_year: 10,
  }))
  await page.route('**/api/holdings?*', route => route.fulfill({ json: holdings }))
  await page.goto('/#/')
  const card = n => page.locator('.summary-card').filter({ hasText: 'Top ' + n + ' Income Dependency' })
  await expect(card(5)).toContainText('41.67%', { timeout: 45000 })
  await expect(card(10)).toContainText('83.33%')
  await card(5).getByRole('link').click()
  await expect(page).toHaveURL(/income-health\?tab=concentration/)
})

test('monitor a purchase, follow its alert and resolve it', async ({ page, request }) => {
  // This scenario needs an isolated smoke DB so other empty-portfolio tests stay independent.
  test.skip(process.env.THESIS_SMOKE !== '1', 'Run alone with THESIS_SMOKE=1')
  const added = await request.post('/api/holdings?profile_id=1', { data: {
    ticker: 'TSTX', current_value: 1000, quantity: 10, current_price: 100, div: 1, div_frequency: 'Q', estim_payment_per_year: 40,
  } })
  expect(added.ok()).toBeTruthy()
  await page.goto('/#/decision-journal')
  await page.getByText('+ New decision').click()
  for (const [name, value] of Object.entries({ chosen: 'TSTX', amount: '1000', rationale: 'Income', expectations: 'Stable' })) {
    await page.locator('[name="' + name + '"]').fill(value)
  }
  await page.getByLabel('Monitor the purchased ticker').check()
  await page.getByLabel('Minimum annual yield').fill('8')
  await page.getByText('Save decision').click()
  await expect(page.locator('.dj-thesis')).toContainText('Broken')
  await expect(page.locator('.dj-thesis')).toContainText('4.00%')
  await page.goto('/#/action-center')
  await page.getByRole('link', { name: 'Review thesis' }).click()
  await expect(page).toHaveURL(/decision-journal\?entry=/)
  await page.getByText('Edit / review').click()
  await page.getByLabel('Minimum annual yield').fill('4')
  await page.getByText('Save decision').click()
  await expect(page.locator('.dj-thesis')).toContainText('Met')
  const response = await request.get('/api/action-center?profile_id=1')
  expect((await response.json()).items.some(item => item.kind === 'thesis')).toBe(false)
})

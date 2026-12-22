import { test, expect } from '@playwright/test'

test('trade-preview counts only deposits toward account value while both sources buy shares', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted'))
  await page.route('**/api/holdings?*', route => route.fulfill({
    json: [{ ticker: 'QQQI', quantity: 200, current_value: 10000, estim_payment_per_year: 1200 }],
  }))
  await page.route('**/api/portfolio-value?*', route => route.fulfill({
    json: { holdings_value: 10000, cash_value: 1200, account_value: 11200 },
  }))
  await page.route('**/api/trade-preview?*', route => route.fulfill({ json: { rules: [], facts: {} } }))
  await page.goto('/#/trade-preview')
  const form = page.locator('.tp form')
  await form.getByLabel('Ticker 1').fill('QQQI')
  await form.getByLabel('Distributions (USD)').fill('1000')
  const preview = form.getByRole('button', { name: 'Preview purchase' })
  const balance = page.getByRole('row', { name: /Account value \(including cash\)/ }).getByRole('cell')
  const shares = page.getByRole('table', { name: 'Proposed purchases' }).locator('tbody td').nth(2)
  await preview.click()
  await expect(balance).toHaveText(['$11,200.00', '$11,200.00', '$0.00'])
  await expect(shares).toHaveText('20')

  await form.getByLabel('New money (USD)').fill('250')
  await preview.click()
  await expect(balance).toHaveText(['$11,200.00', '$11,450.00', '+$250.00'])
  await expect(shares).toHaveText('25')
})

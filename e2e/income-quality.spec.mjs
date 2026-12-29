import { test, expect } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted'))
})

test('income quality, cut overrides and historical details', async ({ page }) => {
  const stub = (path, json) => page.route('**/api/' + path + '?*', route => route.fulfill({ json }))
  await stub('holdings', [{ ticker: 'ABC', quantity: 100, estim_payment_per_year: 1200, div_frequency: 'M' }])
  await stub('portfolio-distributions/analyzer', { rows: [] })
  await stub('distribution-health', { as_of: '2026-06-15', funds: [{ ticker: 'ABC', status: 'covered' }] })
  await stub('nav-assessment', { summary: {}, overall: {}, verdict: {}, results: [{ ticker: 'ABC',
    metrics: { capital_change_rate: -.02 }, price_screen: { persistence: { windows: [{
      start: '2026-04-30', end: '2026-05-29', distribution_rate: .01, price_change_rate: -.03,
      cash_total_return: -.02, reference_return: .02,
    }] } } }] })
  await page.goto('/#/distributions?tab=quality&ticker=ABC')
  await expect(page).toHaveURL(/income-health\?tab=sustainability&ticker=ABC/)
  await expect(page.getByLabel('Find a ticker')).toHaveValue('ABC')
  await page.getByRole('button', { name: 'ABC 2026-05 Over' }).click()
  await expect(page.getByText('Published NAV change · -2.0%')).toBeVisible()
  await page.getByRole('button', { name: 'Income Quality', exact: true }).click()
  await expect(page.getByText('100 / 100', { exact: true }).first()).toBeVisible({ timeout: 20000 })
  await page.getByRole('button', { name: 'Income at Risk', exact: true }).click()
  await page.getByLabel('ABC cut percent').fill('25')
  await expect(page.locator('.iq').getByText('$300.00', { exact: true }).first()).toBeVisible()
  await page.getByRole('button', { name: 'Reset assumptions' }).click()
  await expect(page.getByLabel('ABC cut percent')).toHaveValue('')
})

test('opportunity saves and compares a custom blend, then updates and deletes it', async ({ page }) => {
  const account = { ending: 1000, income: 50, total_return: .05, drawdown: -.02 }
  let query
  await page.route('**/api/total-return/opportunity?*', route => {
    query = new URL(route.request().url()).searchParams
    return route.fulfill({ json: {
      available: true, start: '2026-01-01', end: '2026-02-27', observations: 40, flows: 0, net: 0,
      opening: 950, account, allocations: { SCHD: 3000, JEPI: 2500, JEPQ: 2500, VOO: 2000 },
      alternatives: { SCHD: account, JEPI: account, JEPQ: account, VOO: account, Blend: { ...account, ending: 1050 } },
    } })
  })
  await page.goto('/#/total-return')
  await expect(page).toHaveURL(/performance\?tab=total-return/)
  await page.getByRole('button', { name: 'Opportunity cost', exact: true }).click()
  const panel = page.locator('.whole-account-performance .oc')
  const button = name => panel.getByRole('button', { name })
  const field = name => panel.getByLabel(name, { exact: true })
  await expect(panel).toHaveAttribute('open', '')
  await expect(field('Fund 1')).toHaveValue('SPY')
  await expect(field('Fund 2')).toHaveValue('SCHD')
  await field('Fund 1').fill('schd')
  await expect(button('Compare alternatives')).toBeDisabled()
  await button('Add fund').click()
  await button('Equal weights').click()
  await expect(field('Fund 1 weight percent')).toHaveValue('33.34')
  await button('Add fund').click()
  for (const [i, symbol, percent] of [[1,'SCHD',30],[2,'JEPI',25],[3,'JEPQ',25],[4,'VOO',20]]) {
    await field('Fund ' + i).fill(symbol)
    await field('Fund ' + i + ' weight percent').fill(String(percent))
  }
  await field('Reinvest benchmark payouts').uncheck()
  await field('Comparison name').fill('Monthly income')
  await button('Save comparison').click()
  await expect(panel.getByText('Saved on this computer.')).toBeVisible()
  await page.reload()
  await expect(panel).toHaveAttribute('open', '')
  await panel.locator('select').selectOption('Monthly income')
  await expect(field('Reinvest benchmark payouts')).not.toBeChecked()
  await button('Compare alternatives').click()
  await expect(panel.getByRole('row', { name: /Blend.*1,050/ })).toBeVisible()
  expect(query.getAll('fund')).toEqual(['SCHD:3000', 'JEPI:2500', 'JEPQ:2500', 'VOO:2000'])
  expect(query.get('reinvest')).toBe('0')
  await expect(panel.locator('tbody tr')).toHaveCount(6)
  await button('Remove fund 4').click()
  await expect(button('Compare alternatives')).toBeDisabled()
  await expect(panel.locator('table')).toHaveCount(0)
  await button('Equal weights').click()
  await button('Update comparison').click()
  await page.locator('.dialog-buttons').getByText('OK').click()
  await button('Delete saved').click()
  await page.locator('.dialog-buttons').getByText('OK').click()
  await expect(panel.getByText('Deleted saved comparison.')).toBeVisible()
})

test('review a single sweep and refresh the opportunity results', async ({ page }) => {
  const account = { ending: 1000, income: 50, total_return: .05, drawdown: -.02 }
  let decision
  await page.route('**/api/account-activity/123/review?*', route => {
    decision = route.request().postDataJSON()
    return route.fulfill({ json: { resolved: 123 } })
  })
  await page.route('**/api/total-return/opportunity?*', route => route.fulfill({ json: {
    available: true, start: '2026-01-01', end: '2026-02-27', observations: 40, flows: decision ? 1 : 0, net: 0,
    opening: 950, account, allocations: { SPY: 5000, SCHD: 5000 }, alternatives: { SPY: account, SCHD: account, Blend: account },
    review: decision ? 0 : 1, review_items: decision ? [] : [{ id: 123, profile_id: 2, profile_name: 'Test account',
      activity_date: '2026-02-01', raw_type: 'Futures MM Sweep', source_format: 'schwab_transactions', base_amount: -20 }],
  } }))
  await page.goto('/#/total-return')
  await expect(page).toHaveURL(/performance\?tab=total-return/)
  await page.getByRole('button', { name: 'Opportunity cost', exact: true }).click()
  const panel = page.locator('.whole-account-performance .oc')
  await expect(panel).toHaveAttribute('open', '')
  await panel.getByRole('button', { name: 'Compare alternatives' }).click()
  await panel.getByRole('button', { name: /Review Unclassified/ }).click()
  await panel.getByLabel('Classify activity 123').selectOption('external')
  await panel.getByLabel(/Apply to future Schwab/).check()
  await panel.getByRole('button', { name: 'Save classification' }).click()
  await page.locator('.dialog-buttons').getByText('OK').click()
  await expect(panel.getByText(/Classification saved for Test account/)).toBeVisible()
  await expect(panel.getByText(/1 external movements/)).toBeVisible()
  await expect(panel.getByText(/Provisional comparison/)).toHaveCount(0)
  expect(decision).toEqual({ profile_id: 2, classification: 'external', remember: true })
})

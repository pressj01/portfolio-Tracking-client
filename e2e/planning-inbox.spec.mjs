import { test, expect } from '@playwright/test'

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted'))
})

test('Action Center sorts impact, saves a review and restores a snoozed item', async ({ page }) => {
  const a = { id:'test-a', kind:'risk', priority:'warning', title:'Check ABC', ticker:'ABC', detail:'A', impact:100, impact_label:'Position value' }
  const b = { id:'test-b', kind:'income', priority:'info', title:'Check DEF', detail:'B', impact:500, impact_label:'Annual income' }
  let deferred = false
  await page.route('**/api/action-center?*', route => route.fulfill({ json: {
    summary:{ counts:{ warning:1 }, holding_count:2, as_of:'2026-12-27' },
    items:deferred ? [b] : [a,b], deferred_items:deferred ? [{ ...a, resume_on:'2027-01-03' }] : [],
  }}))
  await page.route('**/api/action-center/defer?*', route => {
    deferred = route.request().postDataJSON().when === '7'
    return route.fulfill({ json:{ ok:true } })
  })
  await page.goto('/#/action-center')
  await page.getByLabel('Sort by').selectOption('impact')
  await expect(page.locator('.ac-item h2').first()).toHaveText('Check DEF')
  await page.getByText('Mark reviewed', {exact:true}).click()
  await page.getByLabel('Defer Check ABC').selectOption('7')
  await page.getByText('Investigate later (1)',{exact:true}).click()
  await expect(page.getByText('Returns 2027-01-03')).toBeVisible()
  await page.getByText('Return to inbox').click()
  await page.getByText('All (2)',{exact:true}).click()
  await expect(page.getByText('Check ABC',{exact:true})).toBeVisible()
  b.impact = 600
  await page.reload()
  await page.getByText('New or changed (1)',{exact:true}).click()
  await expect(page.getByText('Previous review')).toBeVisible()
})

test('Action Center search narrows the list and the view counts', async ({ page }) => {
  const items = [
    { id:'thesis-13', kind:'thesis', priority:'info', title:'CSHI investment thesis · Watch', ticker:'CSHI',
      detail:'1Y payout coverage ≥ 100% (actual 89.03%, Watch)' },
    { id:'risk-1', kind:'risk', priority:'warning', title:'Check ABC concentration', ticker:'ABC', detail:'A' },
    { id:'income-1', kind:'income', priority:'warning', title:'Income sources', tickers:['SPYI', 'QQQI'], detail:'B' },
  ]
  await page.route('**/api/action-center?*', route => route.fulfill({ json: {
    summary:{ counts:{ warning:2, info:1 }, holding_count:3, as_of:'2027-01-01' }, items, deferred_items:[],
  }}))
  await page.goto('/#/action-center')
  const search = page.getByLabel('Search action items')
  await search.fill('qqqi')
  await expect(page.locator('.ac-item h2')).toHaveText(['Income sources'])
  await expect(page.getByText('Needs Review (1)', { exact:true })).toBeVisible()
  await expect(page.getByText('Watch (0)', { exact:true })).toBeVisible()
  await search.fill('cshi thesis')
  await expect(page.locator('.ac-item h2')).toHaveText(['CSHI investment thesis · Watch'])
  await search.fill('nothing like this')
  await expect(page.getByText('No action items in this view match “nothing like this”.')).toBeVisible()
  await search.press('Escape')
  await expect(page.locator('.ac-item')).toHaveCount(3)
})

test('sandbox funds a purchase from a sale and reloads a named plan', async ({page}) => {
  const stub = (path, json) => page.route('**/api/' + path + '?*', route => route.fulfill({ json }))
  await stub('what-if', { positions:[{ticker:'ABC',quantity:100,current_value:1000,estim_payment_per_year:120,category:'Example',reinvest:'Y'}],cash:50,as_of:'2026-12-27' })
  await stub('dividend-calc/lookup/XYZ', { ticker:'XYZ',price:10,yield_pct:5 })
  await stub('portfolio-distributions/analyzer',{ rows:[] })
  await stub('distribution-health',{funds:[{ticker:'ABC',status:'covered'}]})
  await stub('nav-assessment',{results:[]})
  await stub('portfolio-distributions/forecast-accuracy',{months:[]})
  const writes = []
  page.on('request', r => { if (r.method() !== 'GET' && /holdings|transactions|trade-preview|what-if/.test(r.url())) writes.push(r.url()) })
  await page.goto('/#/what-if')
  const form=page.locator('.wi')
  await form.getByLabel('Ticker 1').fill('ABC')
  await form.getByLabel('Sell %',{exact:true}).fill('50')
  // Buttons by role: the page's help names them in bold text too.
  await form.getByRole('button', { name: '+ Add change' }).click()
  await form.getByLabel('Change 2').selectOption('buy')
  await form.getByLabel('Ticker 2').fill('XYZ')
  await form.getByLabel('Purchase USD').fill('600')
  await expect(form.getByRole('button', { name: 'Compare portfolios' })).toBeDisabled()
  await form.getByLabel('Purchase USD').fill('400')
  await form.getByLabel('Scenario name').fill('Test mix')
  await form.getByRole('button', { name: 'Save scenario', exact: true }).click()
  await page.reload()
  await form.getByLabel('Saved scenarios').selectOption('Test mix')
  await form.getByRole('button', { name: 'Compare portfolios' }).click()
  await expect(form.getByRole('row',{name:/Annual income.*120.00.*80.00/})).toBeVisible()
  await expect(form.getByRole('row',{name:/Cash balance.*50.00.*150.00/})).toBeVisible()
  await expect(form.getByRole('row',{name:/Income scored.*100.00%.*75.00%/})).toBeVisible()
  expect(writes).toEqual([])
})

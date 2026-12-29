import { rm } from 'node:fs/promises'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import { once } from 'node:events'
import { test as base, expect } from '@playwright/test'

// Each test owns a database and port, even when running alongside the empty-page suite.
const test = base.extend({
  portfolio: async ({ page, request }, use, testInfo) => {
    const python = process.env.SMOKE_PYTHON || (process.platform === 'win32' ? 'py' : 'python3')
    const database = testInfo.outputPath('database')
    const child = spawn(python, ['e2e/money_backend.py', database], {
      stdio: ['pipe', 'pipe', 'inherit'], windowsHide: true,
    })
    const exited = once(child, 'close')
    try {
      let host
      for await (const line of createInterface({ input: child.stdout })) {
        if (line.startsWith('READY ')) {
          host = line.slice(6)
          break
        }
      }
      if (!host) throw new Error('Financial test server failed to start')
      await page.route('**/api/**', async route => {
        const url = new URL(route.request().url())
        await route.continue({ url: host + url.pathname + url.search })
      })
      async function profile(name) {
        const res = await request.post(host + '/api/profiles', { data: { name, broker_source: 'schwab' } })
        await expect(res).toBeOK()
        return (await res.json()).id
      }
      const taxable = await profile('Taxable')
      const ira = await profile('Retirement')
      await page.addInitScript(id => {
        localStorage.setItem('portfolio-tracker-not-financial-advice-v1', 'accepted')
        localStorage.setItem('portfolio_selectedProfileId', 'p:' + id)
      }, taxable)
      await use({ host, taxable, ira })
    } finally {
      child.stdin.end()
      const [code] = await exited
      // On Windows all SQLite handles must close before the files can be removed.
      await rm(database, { recursive: true, force: true, maxRetries: 3 })
      expect(code).toBe(0)
    }
  },
})

const header = 'Symbol,Description,Qty (Quantity),Cost/Share,Price,Prev Close,Mkt Val (Market Value),Asset Type'
const csv = [
  '"Positions for All-Accounts"', '',
  'Account ...222', header,
  'E2EBB,Second Fund,4,21,25,24,100,Equity',
  'Cash & Cash Investments,--,--,--,--,--,7.50,Cash and Money Market', '', '',
  'Account ...111', header,
  'E2EAA,First Fund,10,8,10,9,100,Equity',
  'Cash & Cash Investments,--,--,--,--,--,23.75,Cash and Money Market', '',
].join('\n')

async function importAccounts(page) {
  await page.goto('/#/import')
  await page.getByRole('button', { name: 'Charles Schwab', exact: true }).click()
  await page.getByRole('button', { name: 'All Accounts', exact: true }).click()
  await page.locator('input[type=file]').setInputFiles({
    name: 'All-Accounts-Positions.csv', mimeType: 'text/csv', buffer: Buffer.from(csv),
  })
  for (const name of ['Taxable', 'Retirement']) {
    await page.getByRole('checkbox', { name }).check()
  }
  await page.getByRole('button', { name: 'Preview', exact: true }).click()
  // Reverse file order so matching by row position cannot pass.
  for (const [name, suffix] of [['Taxable', '111'], ['Retirement', '222']]) {
    const select = page.locator('div:has(> label)').filter({
      has: page.getByRole('checkbox', { name, exact: true }),
    }).getByRole('combobox')
    await select.selectOption(await select.locator('option').filter({ hasText: suffix }).getAttribute('value'))
  }
  const imported = page.waitForResponse(r => new URL(r.url()).pathname === '/api/import/transactions')
  await page.getByRole('button', { name: 'Import 2 accounts' }).click()
  const res = await imported
  expect(res.ok(), await res.text()).toBeTruthy()
}

test('mapped positions refresh into the correct Dashboard totals', async ({ page, portfolio }) => {
  await importAccounts(page)
  await page.getByRole('tablist', { name: 'Import steps' }).getByText('Refresh', { exact: true }).click()
  const refreshed = page.waitForResponse(r => new URL(r.url()).pathname === '/api/refresh')
  await page.getByRole('button', { name: 'Refresh Prices & Divs' }).click()
  const res = await refreshed
  expect(res.ok(), await res.text()).toBeTruthy()
  expect((await res.json()).updated).toBe(1)
  // Dashboard also refreshes on entry. Verify the explicit refresh first.
  await checkValue(page.request, portfolio.host, portfolio.taxable, 23.75, 148.75)
  await checkValue(page.request, portfolio.host, portfolio.ira, 7.50, 107.50)
  await page.goto('/#/')
  const value = page.locator('.dashboard-headline-card').filter({ hasText: 'Portfolio Value' })
  await expect(value).toContainText('$148.75', { timeout: 15000 })
  await expect(value).toContainText('$23.75 cash')
  await page.locator('.profile-selector select').selectOption('p:' + portfolio.ira)
  await expect(value).toContainText('$132.50', { timeout: 15000 })
  await expect(value).toContainText('$7.50 cash')
})

async function checkValue(request, host, id, cash, total) {
  const response = await request.get(host + '/api/portfolio-value?profile_id=' + id)
  await expect(response).toBeOK()
  expect(await response.json()).toMatchObject({ cash_value: cash, account_value: total })
}

async function restore(page, label, retirementChange) {
  const backups = page.locator('.database-backups')
  await backups.getByRole('row').filter({ hasText: label }).getByRole('button', { name: 'Preview' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByText(/Integrity check passed/)).toBeVisible()
  await expect(dialog.getByRole('row', { name: /Retirement/ })).toContainText(retirementChange)
  await dialog.getByRole('button', { name: 'Restore all profiles' }).click()
  await expect(dialog.getByRole('status')).toContainText(/portfolio_backup_before_restore_.*\.db/)
  await Promise.all([
    page.waitForEvent('load'),
    dialog.getByRole('button', { name: 'Reload restored data' }).click(),
  ])
  await expect(backups.getByText('Before restore').first()).toBeVisible()
}

test('restore replaces both accounts and the recovery snapshot undoes it', async ({ page, request, portfolio }) => {
  const { host, taxable, ira } = portfolio
  const holdings = id => host + '/api/holdings?profile_id=' + id
  const original = { ticker: 'E2EOLD', quantity: 3, price_paid: 6, current_price: 9 }
  await expect(await request.post(holdings(taxable), { data: original })).toBeOK()

  async function check(id, expected) {
    const response = await request.get(holdings(id))
    await expect(response).toBeOK()
    expect(await response.json()).toEqual(expected.map(row => expect.objectContaining(row)))
  }
  async function checkImported() {
    await checkValue(request, host, taxable, 23.75, 123.75)
    await checkValue(request, host, ira, 7.50, 107.50)
    await check(taxable, [{ ticker: 'E2EAA', quantity: 10, price_paid: 8, current_price: 10 }])
    await check(ira, [{ ticker: 'E2EBB', quantity: 4, price_paid: 21, current_price: 25 }])
  }
  await expect(await request.put(host + '/api/profiles/' + taxable + '/cash', {
    data: { cash_value: 4.25 },
  })).toBeOK()
  await importAccounts(page)
  await checkImported()
  await restore(page, 'All profiles', '1 → 0')
  await check(taxable, [original])
  await check(ira, [])
  await checkValue(request, host, taxable, 4.25, 31.25)
  await checkValue(request, host, ira, 0, 0)
  await restore(page, 'Before restore', '0 → 1')
  await checkImported()
})

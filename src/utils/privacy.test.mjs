import test from 'node:test'
import assert from 'node:assert/strict'
import { privacyDefaults, privacyFormatter, readPrivacyOptions } from './privacy.js'
import { rememberSecurities, labelVersion } from './securityLabels.js'
import { wrapFetchForPending } from './pendingRequests.js'

test('ticker and company choices redact independently without changing API results', async () => {
  const data = { rows: [{ ticker: 'TST.A', description: 'Evergreen Fund' }, { symbol: 'O', name: 'Example (REIT)' }] }
  const fetch = wrapFetchForPending(async () => ({ ok: true, json: async () => data }), rememberSecurities)
  const response = await fetch('/api/holdings')
  assert.equal(await response.json(), data)
  const version = labelVersion()
  rememberSecurities(data)
  assert.equal(labelVersion(), version)
  const text = 'TST.A — Evergreen Fund, O — Example (REIT) · 4.7%'
  assert.equal(privacyFormatter([], [])(text), text)
  assert.equal(privacyFormatter([], [], { tickers: true })(text), '•••• — Evergreen Fund, •••• — Example (REIT) · 4.7%')
  assert.equal(privacyFormatter([], [], { companies: true })(text), 'TST.A — ••••, O — •••• · 4.7%')
  const both = privacyFormatter([], [], { tickers: true, companies: true })
  assert.equal(both(text), '•••• — ••••, •••• — •••• · 4.7%')
  assert.equal(both('Other TST.ABC · EVERGREEN FUND'), 'Other TST.ABC · ••••')
  assert.equal(data.rows[0].ticker, 'TST.A')
})

test('privacy choices separate money, shares, accounts and percentages', () => {
  const showMoney = privacyFormatter([{ name: 'IRA' }], [], { money: false, percentages: true })
  assert.equal(showMoney('IRA 50 shares $450.00 7%'), 'Portfolio 1 •••• shares $450.00 ••••')
  assert.equal(showMoney('450', false, false, true), '450')
  assert.equal(showMoney('7', true), '••••')
  const showShares = privacyFormatter([{ name: 'IRA' }], [], { quantities: false })
  assert.equal(showShares('IRA 50 shares $450.00 7%'), 'Portfolio 1 50 shares •••• 7%')
  assert.equal(showShares('Account ****1234'), 'Account ****••••')
  assert.equal(privacyFormatter([{ name: 'IRA 123' }], [], { accounts: false })('IRA 123 $15'), 'IRA 123 ••••')
})

test('saved choices accept booleans and use safe defaults for damaged settings', () => {
  assert.deepEqual(readPrivacyOptions('{"money":false,"accounts":"false"}'), { ...privacyDefaults, money: false })
  assert.deepEqual(readPrivacyOptions('invalid'), privacyDefaults)
  assert.deepEqual(readPrivacyOptions(JSON.stringify(privacyDefaults).replaceAll('true', 'false')), privacyDefaults)
})

const redact = privacyFormatter([{ name: 'IRA' }, { name: 'IRA (Alice)' }], [{ name: 'Shared' }])

test('privacy masks account names, quantities and money while preserving yields and dates', () => {
  assert.equal(redact('IRA (Alice) · 125.75 shares · $3,012.45 · +4.82%'), 'Portfolio 2 · •••• shares · •••• · +4.82%')
  assert.equal(redact('Shared / ira on 2026-11-30'), 'Group 1 / Portfolio 1 on 2026-11-30')
  assert.equal(redact('VIRAL · Nov 2026 · 12 months · 5.7%'), 'VIRAL · Nov 2026 · 12 months · 5.7%')
  assert.equal(redact('Account ****1234'), 'Account ****••••')
  assert.equal(redact('Account Z12345678'), 'Account ••••')
  assert.equal(redact('1.02x · 1,500.26%'), '1.02x · 1,500.26%')
  assert.equal(redact('-$14.8K'), '-••••')
  assert.equal(redact('0'), '••••')
})

test('separate percent suffixes and selection controls stay usable', () => {
  assert.equal(redact('12.5', true), '12.5')
  assert.equal(redact('2026', false, true), '2026')
  assert.equal(redact('2026'), '••••')
  assert.equal(privacyFormatter([], [])('$355.20 / 18%'), '•••• / 18%')
})

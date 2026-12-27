import test from 'node:test'
import assert from 'node:assert/strict'
import { grade, qualityRows, summarize, stress, monthlySignal } from './incomeQuality.js'

test('weights available evidence and only deducts counted over-distribution', () => {
  assert.equal(grade(100, 'covered', { tone: 'neg' }, { counted: true }, { score: 100 }).score, 70)
  assert.equal(grade(100, 'covered', { tone: 'ok' }, { counted: false }).score, 100)
  assert.equal(grade(null, 'unknown', { tone: 'ok' }).score, null)
})

test('groups recurring income, excludes sold and one-time payouts and keeps unscored income in stress', () => {
  const h = { ticker: 'A', quantity: 2, estim_payment_per_year: 100 }
  const holdings = [h, h, { ...h, quantity: 0 }, { ...h, one_time_distribution: true },
    { ...h, ticker: 'B' }, { ...h, ticker: 'C' }]
  const rows = qualityRows(holdings, new Map(), { funds: [{ ticker: 'A', status: 'covered' },
    { ticker: 'B', status: 'uncovered' }] }, null, [], '2026-05-31', .03)
  const result = summarize(stress(rows, [0, 5, 10, 25, 5], { A: 10 }))
  assert.equal(result.total, 400)
  assert.equal(result.score, 67)
  assert.equal(result.scored, 300)
  assert.equal(result.lost, 50)
})

test('market exception does not extend to manual benchmark or missing prices', () => {
  const window = { start: '2026-04-30', end: '2026-05-29', price_change_rate: -.06,
    cash_total_return: -.04, distribution_rate: .02, reference_return: -.05 }
  const row = { frequency: 'M', history: {}, meta: { price_screen: { persistence: { windows: [window] } } } }
  assert.equal(monthlySignal(row, '2026-05', .03).label, 'Market')
  row.meta.reference = { manual: true }
  assert.equal(monthlySignal(row, '2026-05', .03).label, 'Over')
  assert.equal(monthlySignal(row, '2026-04', .03).label, '—')
})

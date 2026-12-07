import assert from 'node:assert/strict'
import test from 'node:test'

import { payoutYieldSeries } from './distributionYieldChart.js'

test('regular payouts form the annualized line and specials are split out', () => {
  const { regular, specials, unpricedSpecials } = payoutYieldSeries([
    { date: '2025-10-10', amount: 0.1, close: 10, annualized_yield: 12, special: false },
    { date: '2025-11-10', amount: 0.1, close: 10, annualized_yield: 12, special: false },
    { date: '2025-12-10', amount: 0.5, close: 10, annualized_yield: null, special: true },
    { date: '2026-01-10', amount: 0.1, close: 8, annualized_yield: 15, special: false },
  ])
  assert.deepEqual(regular.map(point => point.date), ['2025-10-10', '2025-11-10', '2026-01-10'])
  assert.deepEqual(regular.map(point => point.annualizedYield), [12, 12, 15])
  assert.equal(specials.length, 1)
  assert.equal(specials[0].date, '2025-12-10')
  assert.equal(specials[0].pctOfPrice, 5)
  assert.equal(unpricedSpecials, 0)
})

test('a special without a prior close is counted but not plotted', () => {
  const { specials, unpricedSpecials } = payoutYieldSeries([
    { date: '2025-12-10', amount: 0.5, close: null, annualized_yield: null, special: true },
  ])
  assert.equal(specials.length, 0)
  assert.equal(unpricedSpecials, 1)
})

test('a regular payout with no annualized yield is left off the line', () => {
  const { regular } = payoutYieldSeries([
    { date: '2025-10-10', amount: 0.1, close: null, annualized_yield: null, special: false },
    { date: '2025-11-10', amount: 0.1, close: 10, annualized_yield: 12, special: false },
  ])
  assert.deepEqual(regular.map(point => point.date), ['2025-11-10'])
})

test('missing events give empty series', () => {
  assert.deepEqual(payoutYieldSeries(undefined), { regular: [], specials: [], unpricedSpecials: 0 })
})

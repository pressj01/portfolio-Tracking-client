import test from 'node:test'
import assert from 'node:assert/strict'
import { changes, incomeCoverage, payoutImpactTotal, priorities, shiftMonth } from './monthlyReport.js'

test('month navigation crosses the year boundary both ways', () => {
  assert.equal(shiftMonth('2026-01', -1), '2025-12')
  assert.equal(shiftMonth('2025-12', 1), '2026-01')
})

test('coverage distinguishes unknown income from a confirmed zero', () => {
  const coverage = (received, expenses) => incomeCoverage({ income: { received }, expenses })
  assert.equal(coverage(null, 100), null)
  assert.equal(coverage(0, 100), 0)
  assert.equal(coverage(25, 0), null)
  assert.equal(coverage(25, 100), 25)
})

test('rankings include receipts, exclude missing prices and keep independently known cuts', () => {
  const result = changes([
    { ticker: 'A', price_gain: -2 },
    { ticker: 'B', price_gain: -10 },
    { ticker: 'C', price_gain: null, status: 'ok', start_income: 20, end_income: 10,
      events: [{ kind: 'cuts', before: 2, after: 1, impact: -10 }] },
  ], { A: 5, C: 100 })
  assert.equal(result.winners[0].gain, 3)
  assert.equal(result.losers[0].ticker, 'B')
  assert.equal(result.priced, 2)
  assert.equal(result.projected, 10)
  assert.equal(result.payouts[0].percent, -50)
  const current = { income: { covered: true, captured: '2026-01-01' }, performance: { gain: 1 }, options: { net: 0 } }
  assert.match(priorities({ current, previous: current }, result)[0], /reduction at C/)
})

test('payout changes omit rate moves whose monthly impact rounds to zero', () => {
  const result = changes([
    { ticker: 'SEPI', price_gain: 1, status: 'ok', start_income: 10, end_income: 10,
      events: [
        { kind: 'cuts', date: '2026-11-27', before: 0.200011, after: 0.2, impact: -0.00285 },
        { kind: 'cuts', date: '2026-11-12', before: 2, after: 1, impact: -10 },
      ] },
  ], {})
  assert.equal(result.payouts.length, 1)
  assert.equal(result.payouts[0].impact, -10)
})

test('the payout table total adds every row exactly', () => {
  assert.equal(payoutImpactTotal([{ impact: -100.11 }, { impact: -81.47 }, { impact: 66.12 }, { impact: 0.1 }, { impact: 0.2 }]), -115.16)
  assert.equal(payoutImpactTotal([]), 0)
  assert.equal(payoutImpactTotal(undefined), 0)
  assert.equal(payoutImpactTotal([{ impact: null }, { impact: 5 }]), 5)
})

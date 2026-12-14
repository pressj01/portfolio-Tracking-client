import assert from 'node:assert/strict'
import test from 'node:test'
import { amountOf, incomeDates, incomeSteps, shareBalances, tradeShares } from './incomeChanges.js'

test('fractional DRIP balances follow trades, excluding payout changes', () => {
  const row = { start_shares: 39.221, end_shares: 39.361, events: [
    { kind: 'cuts', shares: 39.221 }, { kind: 'drip', shares: 0.33 },
    { kind: 'drip', shares: 0.01 }, { kind: 'raises', shares: 39.561 }, { kind: 'sales', shares: -0.2 },
  ] }
  assert.equal(amountOf(row, 'net_shares'), 0.14)
  assert.equal(tradeShares(row, 'drip'), 0.34)
  assert.deepEqual(shareBalances(row).map(e => [e.sharesBefore, e.sharesAfter].map(n => Number(n.toFixed(6)))),
    [[39.221, 39.221], [39.221, 39.551], [39.551, 39.561], [39.561, 39.561], [39.561, 39.361]])
})

test('year to date includes activity on January 1 and custom dates stay as entered', () => {
  assert.deepEqual(incomeDates({ period: 'ytd' }, '2026-01-01'), { start: '2025-12-31', end: '2026-01-01' })
  const dates = { start: '2026-03-31', end: '2026-04-30' }
  assert.deepEqual(incomeDates({ period: 'custom', ...dates }, '2026-05-01'), dates)
  assert.deepEqual(incomeDates({ period: '90d' }, '2026-05-01'), { start: '2026-01-31', end: '2026-05-01' })
})

test('portfolio waterfall ties the five sources to the change including sold positions', () => {
  const { steps, start, end, net } = incomeSteps([
    { start_income: 8350, end_income: 8700, impacts: { buys: 350, drip: 125, raises: 85, cuts: -210 } },
    { start_income: 150, end_income: 0, impacts: { sales: -150 } },
  ])
  assert.deepEqual([start, net, end], [8500, 200, 8700])
  assert.deepEqual(steps.map(s => s.to), [8500, 8850, 8975, 9060, 8850, 8700, 8700])
  assert.equal(steps.find(s => s.key === 'sales').count, 1)
})

test('adjustments can offset and remain selectable, models show only changes in payout', () => {
  const rows = [
    { start_income: 40, end_income: 50, impacts: { adjustments: 10 } },
    { start_income: 10, end_income: 0, impacts: { adjustments: -10 } },
  ]
  const adjustment = incomeSteps(rows).steps.find(s => s.key === 'adjustments')
  assert.deepEqual([adjustment.amount, adjustment.count], [0, 2])
  assert.deepEqual(incomeSteps([], true).steps.map(s => s.key), ['start_income', 'raises', 'cuts', 'end_income'])
})

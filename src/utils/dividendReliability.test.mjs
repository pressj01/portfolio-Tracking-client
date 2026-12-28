import test from 'node:test'
import assert from 'node:assert/strict'
import { dividendReliability, forecastEvidence, windowStart } from './dividendReliability.js'

const monthly = Array.from({ length: 12 }, (_, i) => ({
  date: '2025-' + String(i + 1).padStart(2, '0') + '-10', amount: 1,
}))
const row = { ticker: 'ABC', status: 'ok', payments_per_year: 12, frequency: 'Monthly', events: monthly }
const score = (events, asOf = '2025-12-20', evidence) =>
  dividendReliability({ ...row, events }, '2025-01-01', asOf, evidence)

test('steady per-share payouts score 100 without forecast data and ignore special or future payments', () => {
  const result = score([...monthly, { date: '2025-07-14', special: true, amount: 8 },
    { date: '2026-01-10', amount: 0.01 }, { date: '2024-12-05', amount: 3 }].reverse())
  assert.equal(result.score, 100)
  assert.equal(result.count, 12)
  assert.equal(result.forecast, null)
  assert.equal(result.band, 'High')
  assert.equal(windowStart('2026-12-01', 3), '2023-12-01')
})

test('separates skipped periods, schedule irregularity, payout cuts and variability', () => {
  const events = monthly.filter((_, i) => i !== 4).map((e, i) => i > 6 ? { ...e, amount: .6 } : e)
  const result = score(events)
  assert.equal(result.missing, 1)
  assert.equal(result.cuts, 1)
  assert.equal(result.largestCut, .4)
  assert.equal(result.onTime, 9)
  assert.ok(result.stability < 100 && result.consistency < 100 && result.schedule < 100)
  assert.ok(result.score < 100)
})

test('missing history is unscored, thin samples and overdue payouts are capped', () => {
  assert.equal(score(monthly.slice(-3)).score, null)
  assert.equal(score(monthly.slice(-5)).score, 79)
  assert.equal(score(monthly.slice(0, -1)).score, 69)
  assert.equal(score(monthly.slice(0, -2)).score, 49)
  assert.equal(score(monthly.slice(0, -3)).schedule, 100 * 8 / 11)
  assert.equal(dividendReliability({ ...row, payments_per_year: null }, '2024-01-01', '2026-01-01').score, null)
  assert.equal(dividendReliability({ ...row, status: 'unavailable' }, '2024-01-01', '2026-01-01').score, null)
})

test('forecast months require complete imports, full coverage and unchanged shares', () => {
  const month = (n, cents, trades = []) => ({
    captured: '2025-01-01', start: '2025-0' + n + '-01', end: '2025-0' + n + '-28', status: 'complete',
    rows: [{ ticker: 'ABC', expected: [['', 1000]], received: [['', cents]], trades }],
  })
  const evidence = forecastEvidence([month(2, 500), month(3, 1500), month(4, 0),
    { ...month(5, 1000), partial: true }, { ...month(6, 1000), status: 'incomplete' },
    month(7, 500, [['2025-07-02', 'SELL', 1]]), month(9, 1000)], '2025-01-01', '2025-08-01').get('ABC')
  assert.equal(evidence.count, 3)
  assert.ok(Math.abs(evidence.accuracy - 100 / 3) < 1e-6)
  assert.equal(score(monthly, undefined, evidence).score, 90)
  assert.equal(score(monthly, undefined, { count: 2, accuracy: 0 }).score, 100)
})

test('daily cadence counts Friday to Monday as one interval', () => {
  const events = ['2025-01-02', '2025-01-03', '2025-01-06', '2025-01-07'].map(date => ({ date, amount: 1 }))
  const result = dividendReliability({ ...row, payments_per_year: 252, events }, '2025-01-01', '2025-01-07')
  assert.equal(result.missing, 0)
  assert.equal(result.schedule, 100)
})

test('a special paid where a regular payout was due counts for timing but not amounts', () => {
  // October skipped, then a year-end payout that combines November's regular
  // amount with gains. November was paid, so nothing is overdue in December.
  const events = [...monthly.slice(0, 9), { date: '2025-11-10', special: true, amount: 14 }]
  const result = score(events, '2025-12-05')
  assert.equal(result.overdue, 0)
  assert.equal(result.missing, 1)
  assert.equal(result.cap, 100)
  assert.equal(result.variation, 0)
  assert.equal(result.count, 9)
  // An extra special between two regular payouts is not a payout slot.
  const extra = score([...monthly, { date: '2025-11-25', special: true, amount: 5 }])
  assert.equal(extra.overdue, 0)
  assert.equal(extra.schedule, 100)
  // Before the change, the year-end special was ignored and two payouts looked overdue.
  assert.equal(score(monthly.slice(0, 9), '2025-12-05').cap, 49)
})

test('a locked frequency is flagged when market data shows a different schedule', () => {
  const base = { ...row, frequency_locked: true }
  const flagged = dividendReliability({ ...base, detected_frequency: 'Weekly' }, '2025-01-01', '2025-12-20')
  assert.deepEqual([flagged.locked, flagged.detected, flagged.lockMismatch], [true, 'Weekly', true])
  assert.equal(flagged.score, 100)  // still scored on the locked schedule
  assert.equal(dividendReliability({ ...base, detected_frequency: 'Monthly' }, '2025-01-01', '2025-12-20').lockMismatch, false)
  assert.equal(dividendReliability({ ...row, detected_frequency: 'Weekly' }, '2025-01-01', '2025-12-20').lockMismatch, false)
  assert.equal(dividendReliability({ ...base, status: 'unavailable' }, '2025-01-01', '2025-12-20').lockMismatch, false)
})

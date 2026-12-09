import assert from 'node:assert/strict'
import test from 'node:test'

import { direction, fundDirection, payoutComparisons, paymentsPerYearOf, periodRange, summarizeChanges, summarizeFund } from './distributionChanges.js'

const monthly = (amounts, startMonth = 1, year = 2026) => amounts.map((amount, i) => {
  const month = startMonth + i
  const y = year + Math.floor((month - 1) / 12)
  const m = ((month - 1) % 12) + 1
  return payout(`${y}-${String(m).padStart(2, '0')}-01`, amount, 12)
})
// A priced payout annualized the way the backend does: amount / close × payments per year.
const payout = (date, amount, perYear) => ({ date, amount, close: 50, annualized_yield: amount / 50 * perYear * 100, special: false })

test('periods end today and custom ranges are ordered', () => {
  assert.deepEqual(periodRange('30d', '2026-12-09'), { start: '2026-11-09', end: '2026-12-09' })
  assert.deepEqual(periodRange('ytd', '2026-12-09'), { start: '2026-01-01', end: '2026-12-09' })
  assert.deepEqual(periodRange('1y', '2026-12-09'), { start: '2025-12-09', end: '2026-12-09' })
  assert.deepEqual(periodRange('custom', '2026-12-09', { start: '2026-06-30', end: '2026-03-01' }), { start: '2026-03-01', end: '2026-06-30' })
  assert.deepEqual(periodRange('custom', '2026-12-09', { start: '2026-03-01' }), { start: '2026-03-01', end: '2026-12-09' })
})

test('the threshold treats small moves as unchanged', () => {
  assert.equal(direction(0.5, 1), 'unchanged')
  assert.equal(direction(1, 1), 'raised')
  assert.equal(direction(-9.2, 1), 'cut')
  assert.equal(direction(0, 0), 'unchanged')
  assert.equal(direction(null, 1), 'unchanged')
})

test('a special is skipped so the next payout compares with the last regular one', () => {
  const events = [...monthly([0.5, 0.5]), { date: '2026-02-20', amount: 2, close: 50, annualized_yield: null, special: true }, ...monthly([0.5], 3)]
  const comparisons = payoutComparisons(events)
  assert.deepEqual(comparisons.map(c => [c.date, c.previousDate, c.pct]), [['2026-02-01', '2026-01-01', 0], ['2026-03-01', '2026-02-01', 0]])
  const fund = summarizeFund({ ticker: 'X', events }, { start: '2026-01-15', end: '2026-12-09', threshold: 1 })
  assert.equal(fund.changes.length, 0)
  assert.equal(fund.direction, 'unchanged')
  assert.deepEqual(fund.specials, [{ date: '2026-02-20', amount: 2 }])
})

test('current payout, latest change and net change over the period', () => {
  // Jan .50, Feb .50, Mar .45 (cut 10%), Apr .45, May .4725 (raise 5%)
  const events = monthly([0.5, 0.5, 0.45, 0.45, 0.4725])
  const fund = summarizeFund({ ticker: 'X', events, paymentsPerYear: 12, shares: 100 }, { start: '2026-02-15', end: '2026-12-09', threshold: 1 })
  assert.equal(fund.current, 0.4725)
  assert.equal(fund.currentDate, '2026-05-01')
  assert.equal(fund.baseline, 0.5)
  assert.equal(fund.baselineDate, '2026-02-01')
  assert.ok(Math.abs(fund.netPct - -5.5) < 1e-9)
  assert.equal(fund.direction, 'cut')
  assert.deepEqual(fund.changes.map(c => c.direction), ['raised', 'cut'])
  assert.equal(fund.latestChange.date, '2026-05-01')
  assert.equal(fund.raises, 1)
  assert.equal(fund.cuts, 1)
  assert.ok(Math.abs(fund.incomeImpact - (0.4725 - 0.5) * 100 * 12) < 1e-9)
})

test('payouts after the period end are ignored', () => {
  const events = monthly([0.5, 0.4, 0.3])
  const fund = summarizeFund({ ticker: 'X', events }, { start: '2026-01-15', end: '2026-02-15', threshold: 0 })
  assert.equal(fund.current, 0.4)
  assert.equal(fund.changes.length, 1)
  assert.equal(fund.latestChange.pct.toFixed(1), '-20.0')
})

test('a fund that started paying in the period uses its first payout as the baseline', () => {
  const fund = summarizeFund({ ticker: 'NEW', events: monthly([0.2, 0.25], 6) }, { start: '2026-01-01', end: '2026-12-09', threshold: 1 })
  assert.equal(fund.baselineDate, '2026-06-01')
  assert.equal(fund.direction, 'raised')
})

test('a single payout has a current amount but no change', () => {
  const fund = summarizeFund({ ticker: 'ONE', events: monthly([0.3], 11) }, { start: '2026-09-01', end: '2026-12-09', threshold: 1 })
  assert.equal(fund.current, 0.3)
  assert.equal(fund.netPct, null)
  assert.equal(fund.latestChange, null)
  assert.equal(fund.direction, 'unchanged')
})

test('a switch from monthly to weekly is not counted as a cut', () => {
  const events = [...monthly([0.4, 0.4, 0.4]),
    ...['2026-03-08', '2026-03-15', '2026-03-22'].map(date => payout(date, 0.1, 52))]
  const fund = summarizeFund({ ticker: 'W', events, paymentsPerYear: 52, shares: 10 }, { start: '2026-02-15', end: '2026-12-09', threshold: 1 })
  assert.equal(fund.cadenceChanged, true)
  assert.equal(fund.cuts, 0)
  assert.equal(fund.netPct, null)
  assert.equal(fund.incomeImpact, null)
})

test('funds without payouts and comparison funds without shares', () => {
  const none = summarizeFund({ ticker: 'NONE', events: [] }, { start: '2026-01-01', end: '2026-12-09' })
  assert.equal(none.status, 'no_payouts')
  const compared = summarizeFund({ ticker: 'CMP', events: monthly([0.5, 0.6]), paymentsPerYear: 12 }, { start: '2026-01-15', end: '2026-12-09', threshold: 1 })
  assert.equal(compared.incomeImpact, null)
  const held = summarizeFund({ ticker: 'H', events: monthly([0.5, 0.4]), paymentsPerYear: 12, shares: 10 }, { start: '2026-01-15', end: '2026-12-09', threshold: 1 })
  const summary = summarizeChanges([none, compared, held])
  assert.deepEqual({ raised: summary.raised, cut: summary.cut, unchanged: summary.unchanged, withData: summary.withData, impactCount: summary.impactCount },
    { raised: 1, cut: 1, unchanged: 0, withData: 2, impactCount: 1 })
  assert.ok(Math.abs(summary.incomeImpact - -12) < 1e-9)
})

test('a weekly fund whose ex-date moves a few days is not a frequency change', () => {
  // GLDN-like: Sep 4 then Sep 14 (4- and 10-day gaps); the backend still annualizes both as weekly.
  const events = [['2026-08-31', 0.052], ['2026-09-04', 0.049], ['2026-09-14', 0.05], ['2026-09-21', 0.047], ['2026-10-05', 0.045], ['2026-10-09', 0.045], ['2026-10-19', 0.042]]
    .map(([date, amount]) => payout(date, amount, 52))
  const fund = summarizeFund({ ticker: 'GLDN', events, paymentsPerYear: 52, shares: 100 }, { start: '2026-09-01', end: '2026-12-09', threshold: 1 })
  assert.equal(fund.cadenceChanged, false)
  assert.ok(fund.netPct < 0)
  assert.equal(fund.direction, 'cut')
})

test('payments per year come back from the annualized yield, and unpriced payouts are unknown', () => {
  assert.equal(paymentsPerYearOf(payout('2026-01-01', 0.3, 12)), 12)
  assert.equal(paymentsPerYearOf(payout('2026-01-01', 0.05, 52)), 52)
  assert.equal(paymentsPerYearOf({ date: '2026-01-01', amount: 0.3, close: null, annualized_yield: null }), null)
})

test('latest change and net change can point different ways', () => {
  // Cut 40% over the period, then raised 5% last time (like BLOX in the app).
  const events = monthly([0.5, 0.5, 0.3, 0.315])
  const fund = summarizeFund({ ticker: 'X', events }, { start: '2026-01-15', end: '2026-12-09', threshold: 1 })
  assert.equal(fundDirection(fund, 'latest'), 'raised')
  assert.equal(fundDirection(fund, 'net'), 'cut')
  assert.equal(summarizeChanges([fund], 'latest').raised, 1)
  assert.equal(summarizeChanges([fund], 'net').cut, 1)
})

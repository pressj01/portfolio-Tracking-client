import assert from 'node:assert/strict'
import test from 'node:test'

import { direction, fundDirection, incomeRunRate, payoutComparisons, payoutSensitivity, paymentsPerYearOf, periodRange, portfolioSensitivity, summarizeChanges, summarizeFund } from './distributionChanges.js'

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

test('a switch from monthly to weekly is not a cut: net compares annual rates', () => {
  const events = [...monthly([0.4, 0.4, 0.4]),
    ...['2026-03-08', '2026-03-15', '2026-03-22'].map(date => payout(date, 0.1, 52))]
  const fund = summarizeFund({ ticker: 'W', events, paymentsPerYear: 52, shares: 10 }, { start: '2026-02-15', end: '2026-12-09', threshold: 1 })
  assert.equal(fund.cadenceChanged, true)
  assert.equal(fund.cuts, 0)
  // $0.40 × 12 = $4.80/yr before, $0.10 × 52 = $5.20/yr after.
  assert.equal(fund.netAnnualized, true)
  assert.ok(Math.abs(fund.netPct - (5.2 / 4.8 - 1) * 100) < 1e-9)
  assert.equal(fund.direction, 'raised')
  assert.ok(Math.abs(fund.incomeImpact - 0.4 * 10) < 1e-9)
  assert.ok(Math.abs(fund.incomeBefore - 48) < 1e-9)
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

test('1-year change compares the current payout with the one in effect a year earlier', () => {
  // Monthly from Jan 2025 (.50) to Dec 2026; cut to .45 in Jul 2025, .40 in Jun 2026.
  const amounts = Array.from({ length: 24 }, (_, i) => i < 6 ? 0.5 : i < 17 ? 0.45 : 0.4)
  const fund = summarizeFund({ ticker: 'X', events: monthly(amounts, 1, 2025) }, { start: '2026-11-01', end: '2026-12-09', threshold: 1 })
  assert.equal(fund.currentDate, '2026-12-01')
  assert.equal(fund.yearAgoDate, '2025-12-01')
  assert.equal(fund.yearAgo, 0.45)
  assert.ok(Math.abs(fund.yearChange - -0.05) < 1e-9)
  assert.ok(Math.abs(fund.yearPct - (0.4 / 0.45 - 1) * 100) < 1e-9)
  // No change inside a 30-day period, but the 1-year view still shows the cut.
  assert.equal(fund.changes.length, 0)
})

test('1-year change is empty under a year of history and annualized across a frequency change', () => {
  const young = summarizeFund({ ticker: 'NEW', events: monthly([0.2, 0.25], 6) }, { start: '2026-01-01', end: '2026-12-09' })
  assert.equal(young.yearPct, null)
  // OVL-like: quarterly $0.42 a year ago, monthly $0.456 now.
  const events = [payout('2025-09-26', 0.41, 4), payout('2025-12-23', 0.42, 4), ...['2026-10-27', '2026-11-25', '2026-12-08'].map(date => payout(date, 0.456, 12))]
  const switched = summarizeFund({ ticker: 'OVL', events }, { start: '2026-09-10', end: '2026-12-09' })
  assert.equal(switched.yearAgoDate, '2025-09-26')
  assert.equal(switched.yearAnnualized, true)
  assert.ok(Math.abs(switched.yearChange - (0.456 * 12 - 0.41 * 4)) < 1e-9)
  assert.ok(Math.abs(switched.yearPct - ((0.456 * 12) / (0.41 * 4) - 1) * 100) < 1e-9)
})

test('income impact as a percent of the annual income at the start of the period', () => {
  const period = { start: '2026-01-15', end: '2026-12-09', threshold: 1 }
  const a = summarizeFund({ ticker: 'A', events: monthly([0.5, 0.4]), paymentsPerYear: 12, shares: 100 }, period) // 600/yr -> 480/yr
  const b = summarizeFund({ ticker: 'B', events: monthly([1, 1.1]), paymentsPerYear: 12, shares: 50 }, period) // 600/yr -> 660/yr
  assert.ok(Math.abs(a.incomeBefore - 600) < 1e-9)
  assert.ok(Math.abs(a.incomeImpact / a.incomeBefore * 100 - -20) < 1e-9)
  const summary = summarizeChanges([a, b])
  assert.ok(Math.abs(summary.incomeImpact - -60) < 1e-9)
  assert.ok(Math.abs(summary.incomeImpactPct - -5) < 1e-9)
})

test('income run rate steps at each payout change on current shares', () => {
  const funds = [
    { ticker: 'A', shares: 100, paymentsPerYear: 12, events: monthly([0.5, 0.5, 0.4]) }, // $600/yr, cut to $480/yr on Mar 1
    { ticker: 'B', shares: 10, paymentsPerYear: 12, events: monthly([1, 1.2], 2) }, // first pays Feb 1 ($120/yr, counted from the start), $144/yr on Mar 1
    { ticker: 'SOLD', shares: 0, paymentsPerYear: 12, events: monthly([9, 9, 9]) },
  ]
  const points = incomeRunRate(funds, { start: '2026-01-15', end: '2026-04-01' })
  assert.deepEqual(points.map(p => p.date), ['2026-01-15', '2026-02-01', '2026-03-01', '2026-04-01'])
  assert.deepEqual(points.map(p => Math.round(p.income * 100) / 100), [720, 720, 624, 624])
  // The line's change matches the summed income impact of the funds.
  const impact = funds.map(f => summarizeFund(f, { start: '2026-01-15', end: '2026-04-01', threshold: 0 }).incomeImpact).filter(v => v != null).reduce((x, y) => x + y, 0)
  assert.ok(Math.abs(points.at(-1).income - points[0].income - impact) < 1e-9)
})

test('income run rate drops a fund that stopped paying over 400 days ago', () => {
  const points = incomeRunRate([{ ticker: 'OLD', shares: 10, paymentsPerYear: 12, events: monthly([1], 1, 2025) }], { start: '2025-06-01', end: '2026-12-09' })
  assert.equal(points[0].income, 120)
  assert.equal(points.at(-1).income, 0)
})

test('distribution rate and current distribution percent', () => {
  // Monthly $0.45, last priced before ex-date at $50; latest close $45.
  const events = monthly([0.5, 0.45])
  const today = summarizeFund({ ticker: 'X', events, paymentsPerYear: 12, price: 45, priceDate: '2026-12-08' }, { start: '2026-01-15', end: '2026-12-09' })
  assert.ok(Math.abs(today.distRate - 5.4) < 1e-9)
  assert.equal(today.distPriceIsLatest, true)
  assert.ok(Math.abs(today.distPct - 12) < 1e-9)
  // A custom period ending before the latest close uses the close before the current payout's ex-date.
  const past = summarizeFund({ ticker: 'X', events, paymentsPerYear: 12, price: 45, priceDate: '2026-12-08' }, { start: '2026-01-15', end: '2026-03-01' })
  assert.equal(past.distPriceIsLatest, false)
  assert.ok(Math.abs(past.distPct - 5.4 / 50 * 100) < 1e-9)
  // Weekly payouts annualize at 52.
  const weekly = summarizeFund({ ticker: 'W', events: [payout('2026-11-30', 0.1, 52)], paymentsPerYear: 52, price: 20, priceDate: '2026-12-08' }, { start: '2026-11-01', end: '2026-12-09' })
  assert.ok(Math.abs(weekly.distPct - 26) < 1e-9)
})

// Monthly payouts set at 1% of the close before each ex-date (a NAV-linked fund), or fixed.
const pricedMonthly = (closes, payoutOf, year = 2025) => closes.map((close, i) => {
  const m = i + 1, y = year + Math.floor((m - 1) / 12), mm = ((m - 1) % 12) + 1
  const amount = payoutOf(close, i)
  return { date: `${y}-${String(mm).padStart(2, '0')}-01`, amount, close, annualized_yield: amount / close * 12 * 100, special: false }
})
const swings = [100, 96, 92, 95, 99, 104, 100, 94, 90, 93, 98, 103, 108, 104, 99, 95, 98, 102, 106, 101, 97, 93, 97, 101]

test('a payout set as a percent of NAV moves one for one with price', () => {
  const s = payoutSensitivity(pricedMonthly(swings, close => close * 0.01), { end: '2026-12-31' })
  assert.ok(Math.abs(s.down - 1) < 1e-9)
  assert.ok(Math.abs(s.up - 1) < 1e-9)
  assert.ok(s.downCount >= 4 && s.upCount >= 4)
})

test('a fixed payout does not move with price', () => {
  const s = payoutSensitivity(pricedMonthly(swings, () => 0.25), { end: '2026-12-31' })
  assert.equal(s.down, 0)
  assert.equal(s.up, 0)
})

test('cuts on price falls but no raises on rises show as different down and up sensitivity', () => {
  // Cut 1:1 when the close is below the last high-water payout basis; never raise.
  let payout = 1
  const events = pricedMonthly(swings, close => { payout = Math.min(payout, close * 0.01); return payout })
  const s = payoutSensitivity(events, { end: '2026-12-31' })
  // Cuts only while price makes new lows, so down is positive but well under 1. Rises never
  // lift it; a rising span can still hold a cut from a dip inside it, so up is only near zero.
  assert.ok(s.down > 0.1 && s.down < 1)
  assert.ok(Math.abs(s.up) < 0.1)
  assert.ok(s.down > s.up + 0.1)
})

test('too little history gives no sensitivity', () => {
  const s = payoutSensitivity(pricedMonthly([100, 95, 90], close => close * 0.01), { end: '2026-12-31' })
  assert.equal(s.down, null)
  assert.equal(s.up, null)
})

test('portfolio sensitivity weights funds by their income', () => {
  const funds = [
    { status: 'ok', distRate: 10, shares: 100, sensitivity: { down: 1, up: 1 } }, // $1,000/yr
    { status: 'ok', distRate: 3, shares: 100, sensitivity: { down: 0, up: 0 } }, // $300/yr
    { status: 'ok', distRate: 5, shares: 0, sensitivity: { down: 2, up: 2 } }, // not held
    { status: 'ok', distRate: 2, shares: 100, sensitivity: { down: null, up: null } }, // $200/yr, too little history
  ]
  const p = portfolioSensitivity(funds)
  assert.ok(Math.abs(p.down.beta - 1000 / 1300) < 1e-9)
  assert.equal(p.down.funds, 2)
  assert.ok(Math.abs(p.down.coverage - 1300 / 1500) < 1e-9)
  assert.equal(p.totalIncome, 1500)
})

test('a switch in payment frequency is not read as a price response', () => {
  // OVL-like: quarterly $0.42 while the price rises, then monthly $0.456 (triple the annual rate).
  const q = [['2024-12-20', 50], ['2025-03-20', 51], ['2025-06-20', 52], ['2025-09-19', 53], ['2025-12-19', 54]].map(([date, close]) => ({ date, amount: 0.42, close, annualized_yield: 0.42 / close * 4 * 100, special: false }))
  const m = ['2026-01-27', '2026-02-25', '2026-03-27', '2026-04-27', '2026-05-27', '2026-06-26', '2026-07-28', '2026-08-27', '2026-09-28', '2026-10-27', '2026-11-25']
    .map((date, i) => { const close = 55 + i * 0.5; return { date, amount: 0.456, close, annualized_yield: 0.456 / close * 12 * 100, special: false } })
  const s = payoutSensitivity([...q, ...m], { end: '2026-12-09' })
  assert.ok(s.up == null || Math.abs(s.up) < 1e-9)
})

test('one uneven payout does not swamp the sensitivity', () => {
  // A NAV-linked fund (1% of price) with one oversized payout in the middle.
  const events = pricedMonthly(swings, (close, i) => i === 12 ? close * 0.05 : close * 0.01)
  const s = payoutSensitivity(events, { end: '2026-12-31' })
  assert.ok(Math.abs(s.down - 1) < 0.25)
  assert.ok(Math.abs(s.up - 1) < 0.25)
})

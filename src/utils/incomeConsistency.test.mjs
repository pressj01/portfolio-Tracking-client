// Every screen's annual income agrees for a steady portfolio.
//
// The frontend half of backend/test_income_consistency.py: the same made-up
// two-account view (a ticker held in both accounts, and a sold position), as
// /api/holdings returns its rows and /api/div-calendar/forward-income its
// totals. On a portfolio that pays the same amount on schedule, the
// Dashboard card, the Holdings totals row, Income Concentration, Income
// Quality and the What-If Sandbox must all report the same annual income.
import test from 'node:test'
import assert from 'node:assert/strict'
import { forwardIncomeTotals } from './forwardIncome.js'
import { computeHoldingsTableTotals } from './holdingsTableTotals.js'
import { incomeDependency } from './incomeConcentration.js'
import { qualityRows } from './incomeQuality.js'
import { portfolioBook } from './whatIf.js'
import { withPlanningIncome } from './planningIncome.js'

const row = (profile_id, ticker, quantity, price, estim_payment_per_year, div_frequency) => ({
  profile_id, ticker, quantity, current_price: price, current_value: quantity * price,
  purchase_value: quantity * price, estim_payment_per_year, approx_monthly_income: estim_payment_per_year / 12,
  div_frequency, reinvest: 'N', one_time_distribution: false,
})

const holdings = [
  row(1, 'MTHLY', 100, 10, 120, 'M'),
  row(1, 'WEEKY', 200, 20, 520, 'W'),
  row(1, 'QTRLY', 50, 40, 120, 'Q'),
  row(2, 'MTHLY', 40, 10, 48, 'M'),
  row(2, 'SOLDX', 0, 10, 0, 'M'),
]
const held = holdings.filter(h => h.quantity > 0)
const forward = {
  annual_income: 808, monthly_income: 808 / 12, start_date: '2026-12-29', end_date: '2027-12-28',
  ticker_income: { MTHLY: 168, WEEKY: 520, QTRLY: 120 },
  planning_annual_income: 808, planning_ticker_income: { MTHLY: 168, WEEKY: 520, QTRLY: 120 },
}
const ANNUAL = 808
const total = values => values.reduce((a, b) => a + b, 0)

test('every screen reports the same annual income', () => {
  const screens = {
    'Dashboard card': forwardIncomeTotals(forward, holdings).annualIncome,
    'Holdings totals row': computeHoldingsTableTotals(holdings).estim_payment_per_year,
    'Income Concentration': incomeDependency(holdings).find(top => top.n === 10).annual,
    'Income Quality': total(qualityRows(holdings, new Map(), null, null, [], '2026-12-28', 0).map(r => r.income)),
    'What-If Sandbox': total(portfolioBook({ positions: held }).map(r => r.income)),
  }
  for (const [screen, annual] of Object.entries(screens)) {
    assert.ok(Math.abs(annual - ANNUAL) < 0.005, `${screen}: ${annual} (all: ${JSON.stringify(screens)})`)
  }
})

test('per fund, the screens that group by ticker match the calendar', () => {
  const quality = Object.fromEntries(
    qualityRows(holdings, new Map(), null, null, [], '2026-12-28', 0).map(r => [r.ticker, r.income]))
  const sandbox = Object.fromEntries(portfolioBook({ positions: held }).map(r => [r.ticker, r.income]))
  assert.deepEqual(quality, forward.ticker_income)
  assert.deepEqual(sandbox, forward.ticker_income)
})

test('when a stored estimate lags the calendar, every planning screen follows the calendar', () => {
  // MTHLY's trailing-year estimate still says $210 across both accounts; its
  // declared payout projects $168. The screens get the rows the pages pass them.
  const lagging = holdings.map(h => (h.ticker === 'MTHLY' ? { ...h, estim_payment_per_year: h.estim_payment_per_year * 1.25 } : h))
  const planned = withPlanningIncome(lagging, forward)
  const plannedHeld = planned.filter(h => h.quantity > 0)
  const screens = {
    'Dashboard card': forwardIncomeTotals(forward, lagging).annualIncome,
    'Dashboard dependency card': incomeDependency(planned).find(top => top.n === 10).annual,
    'Income Quality': total(qualityRows(planned, new Map(), null, null, [], '2026-12-28', 0).map(r => r.income)),
    'What-If Sandbox': total(portfolioBook({ positions: plannedHeld }).map(r => r.income)),
  }
  for (const [screen, annual] of Object.entries(screens)) {
    assert.ok(Math.abs(annual - ANNUAL) < 0.005, `${screen}: ${annual} (all: ${JSON.stringify(screens)})`)
  }
  // The Holdings screen keeps the trailing-year rate.
  assert.equal(computeHoldingsTableTotals(lagging).estim_payment_per_year, ANNUAL + 42)
})

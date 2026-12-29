import test from 'node:test'
import assert from 'node:assert/strict'
import { planningAnnualIncome, planningIncomeByTicker, withPlanningIncome } from './planningIncome.js'
import { forwardIncomeTotals } from './forwardIncome.js'
import { incomeDependency } from './incomeConcentration.js'

const forward = {
  annual_income: 120, ticker_income: { MTHLY: 120 },
  planning_annual_income: 156, planning_ticker_income: { MTHLY: 120, HANDX: 36 },
}

test('planning figures win, with the calendar-only ones as a fallback for older backends', () => {
  assert.equal(planningAnnualIncome(forward), 156)
  assert.deepEqual(planningIncomeByTicker(forward), { MTHLY: 120, HANDX: 36 })
  assert.equal(planningAnnualIncome({ annual_income: 90, ticker_income: { A: 90 } }), 90)
  assert.equal(planningAnnualIncome(null), null)
  assert.equal(forwardIncomeTotals(forward, []).annualIncome, 156)
})

test('splits each fund across its accounts by shares and keeps the trailing rate', () => {
  const rows = [
    { ticker: 'mthly', quantity: 75, estim_payment_per_year: 100 },
    { ticker: 'MTHLY', quantity: 25, estim_payment_per_year: 50 },
    { ticker: 'OTHER', quantity: 5, estim_payment_per_year: null },
  ]
  const planned = withPlanningIncome(rows, forward)
  assert.deepEqual(planned.map(r => r.estim_payment_per_year), [90, 30, null])
  assert.deepEqual(planned.map(r => r.approx_monthly_income), [7.5, 2.5, undefined])
  assert.deepEqual(planned.map(r => r.trailing_estim_payment_per_year), [100, 50, undefined])
  assert.equal(rows[0].estim_payment_per_year, 100, 'the input rows are not changed')
})

test('without calendar figures the rows keep their stored estimates', () => {
  const rows = [{ ticker: 'A', quantity: 1, estim_payment_per_year: 12 }]
  assert.equal(withPlanningIncome(rows, null), rows)
  assert.equal(withPlanningIncome(rows, { error: 'boom' }), rows)
})

test('the Dashboard dependency card and income card use the same total', () => {
  const rows = [{ ticker: 'MTHLY', quantity: 100, estim_payment_per_year: 150 },
    { ticker: 'HANDX', quantity: 10, estim_payment_per_year: 36 }]
  const card = forwardIncomeTotals(forward, rows).annualIncome
  const top = incomeDependency(withPlanningIncome(rows, forward)).find(t => t.n === 10).annual
  assert.equal(top, card)
})

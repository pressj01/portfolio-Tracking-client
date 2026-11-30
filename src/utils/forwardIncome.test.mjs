import assert from 'node:assert/strict'
import test from 'node:test'
import { forwardIncomeTotals } from './forwardIncome.js'

test('monthly income is the calendar year / 12', () => {
  const totals = forwardIncomeTotals(
    { annual_income: 1200, ticker_income: { AAA: 1200 }, start_date: '2026-12-01', end_date: '2027-11-30' },
    [{ ticker: 'AAA', monthly_income_reinvested: 0, monthly_income_not_reinvested: 150 }],
  )
  assert.equal(totals.annualIncome, 1200)
  assert.equal(totals.monthlyIncome, 100)
  assert.equal(totals.startDate, '2026-12-01')
})

test('the reinvested split follows each holding\'s own DRIP share', () => {
  const totals = forwardIncomeTotals(
    { annual_income: 2400, ticker_income: { DRIP: 1200, CASH: 1200 } },
    [
      { ticker: 'DRIP', monthly_income_reinvested: 90, monthly_income_not_reinvested: 0 },
      { ticker: 'CASH', monthly_income_reinvested: 0, monthly_income_not_reinvested: 90 },
    ],
  )
  assert.equal(totals.monthlyReinvested, 100)
  assert.equal(totals.monthlyNotReinvested, 100)
  assert.equal(totals.reinvestPct, 0.5)
})

test('a partly reinvested aggregate ticker keeps its blended share', () => {
  const totals = forwardIncomeTotals(
    { annual_income: 1200, ticker_income: { MIX: 1200 } },
    [{ ticker: 'mix', monthly_income_reinvested: 30, monthly_income_not_reinvested: 90 }],
  )
  assert.equal(totals.monthlyReinvested, 25)
  assert.equal(totals.monthlyNotReinvested, 75)
})

test('a holding with no run-rate falls back to its DRIP flag', () => {
  const totals = forwardIncomeTotals(
    { annual_income: 600, ticker_income: { MMF: 600 } },
    [{ ticker: 'MMF', reinvest: 'Y', monthly_income_reinvested: 0, monthly_income_not_reinvested: 0 }],
  )
  assert.equal(totals.monthlyReinvested, 50)
  assert.equal(totals.reinvestPct, 1)
})

test('no calendar answer leaves the estimate to the caller', () => {
  assert.equal(forwardIncomeTotals(null, []), null)
  assert.equal(forwardIncomeTotals({ error: 'boom' }, []), null)
})

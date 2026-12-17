import { test } from 'node:test'
import assert from 'node:assert/strict'
import { forecast, shiftDay } from './cashCalendar.js'
import { stressEvents, runway, extraBills, marketImpact } from './incomeStress.js'

const start = '2028-01-31'
const end = shiftDay(start, 89)
const dividend = { kind: 'dividend', name: 'ABC', id: 1, date: start, cents: 10001 }
const events = [dividend, { ...dividend, id: 2, name: 'XYZ' },
  { kind: 'income', id: 3, name: 'Pension', date: start, cents: 20000 }]
const drip = [{ ...dividend, id: 'drip-0', cents: 4000, estimated: true }]
const inputs = { start, end, minimum: 5000, opening: 10000, events: [], delays: {}, estimates: true, expenses: [] }

test('market ratios adjust ticker payouts before cuts, never cash balances or outside income', () => {
  const market = marketImpact({ scenario: { label: 'Custom' }, market_move: -30,
    totals: { value: 100000, value_after: 70000 },
    holdings: [{ ticker: 'ABC', annual_income: 100, income_after: 80 },
      { ticker: 'XYZ', annual_income: 0, income_after: 0 }] })
  const changed = stressEvents(events, drip, { ticker: 'ABC', cut: 25, market, pause: true })
  assert.deepEqual(changed.map(e => e.cents), [6001, 10001, 20000, 2400])
  assert.equal(forecast({ ...inputs, events: changed, estimates: false }).closing, 46002)
  assert.equal(dividend.cents, 10001)
  assert.equal(market.valueChange, -30000)
})

test('suspension and pausing reinvestment work independently', () => {
  assert.deepEqual(stressEvents(events, drip, { cut: 100 }).map(e => e.cents), [0, 0, 20000])
  assert.deepEqual(stressEvents(events, drip, { cut: 100, ticker: 'ABC', pause: true }).map(e => e.cents), [0, 10001, 20000, 0])
  assert.deepEqual(stressEvents(events, drip, { pause: true }).map(e => e.cents), [10001, 10001, 20000, 4000])
})

test('monthly extras clamp leap day and recover on the 31st', () => {
  const bills = extraBills(start, end, start, 5000, true)
  assert.deepEqual(bills.map(b => b.date), [start, '2028-02-29', '2028-03-31'])
  assert.equal(extraBills(start, end, end, 30, false).length, 1)
  assert.equal(extraBills(start, end, shiftDay(end, 1), 30, false).length, 0)
  const base = forecast(inputs)
  const result = runway(base, forecast({ ...inputs, expenses: bills }), inputs.opening, inputs.minimum)
  assert.equal(result.breach, '2028-02-29')
  assert.equal(result.negative, '2028-03-31')
  assert.equal(result.safeDays, 60)
  assert.equal(result.buffer, 10000)
  assert.deepEqual(result.months.map(m => m.net), [-5000, -5000, -5000, 0])
  assert.equal(result.months.at(-1).closing, -5000)
  assert.equal(result.months.at(-1).end, end)
})

test('cash at zero lasts through the horizon and a negative opening is flagged immediately', () => {
  const flat = forecast({ ...inputs, opening: 0, minimum: 0 })
  assert.equal(runway(flat, flat, 0, 0).safeDays, 90)
  assert.equal(runway(flat, flat, 0, 0).breach, undefined)
  const recovery = forecast({ ...inputs, opening: -50, events })
  const report = runway(recovery, recovery, -50, 5000)
  assert.equal(report.negative, '2028-01-30')
  assert.equal(report.safeDays, 0)
  assert.equal(report.buffer, 5050)
})

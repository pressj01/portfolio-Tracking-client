import { test } from 'node:test'
import assert from 'node:assert/strict'
import { forecast, shiftDay } from './cashCalendar.js'

const start = '2028-02-28'
const plan = {
  start, end: shiftDay(start, 89), opening: 10000, minimum: 5000,
  expenses: [], estimates: true, delays: {},
  events: [
    { id: 1, date: start, cents: -5000 },
    { id: 2, date: '2028-02-29', cents: 10000, estimated: true },
    { id: 3, date: '2028-03-01', cents: -8000 },
  ],
}

test('90 closing balances include leap day and equality is safe', () => {
  const result = forecast(plan)
  assert.equal(result.days.length, 90)
  assert.equal(result.lowest.date, start)
  assert.equal(result.below.length, 0)
  assert.equal(result.closing, 7000)
})

test('delaying a deposit and adding an expense expose a temporary shortfall', () => {
  const result = forecast({ ...plan, delays: { 2: '2028-03-02' },
    expenses: [{ id: 'x', date: '2028-03-01', cents: -101 }] })
  assert.equal(result.lowest.balance, -3101)
  assert.equal(result.below.length, 1)
  assert.equal(result.closing, 6899)
  assert.equal(forecast(plan).closing, 7000)
})

test('omitted estimates and deposits delayed past the horizon do not count', () => {
  assert.equal(forecast({ ...plan, estimates: false }).closing, -3000)
  assert.equal(forecast({ ...plan, delays: { 2: shiftDay(plan.end, 1) } }).closing, -3000)
})

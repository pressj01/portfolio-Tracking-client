import test from 'node:test'
import assert from 'node:assert/strict'
import { scheduleEstimator, tradeHistory } from './incomeSchedule.js'

// One record per payment month, shaped like the forecast-accuracy endpoint.
const records = (ticker, payments) => payments.map(([date, cents]) => ({
  month: date.slice(0, 7), status: 'complete',
  rows: [{ ticker, provider: 'Funds', received: [[date, cents]] }],
}))
const trade = (ticker, date, kind, shares, profile = 2) =>
  ({ ticker, transaction_date: date, transaction_type: kind, shares, profile_id: profile })

test('a monthly payer is scaled to the shares held when the month starts', () => {
  const trades = tradeHistory([trade('AAA', '2026-01-01', 'BUY', 100), trade('AAA', '2026-03-10', 'BUY', 100)])
  const estimate = scheduleEstimator(records('AAA', [
    ['2026-01-15', 1000], ['2026-02-15', 1000], ['2026-03-15', 2000],
  ]), trades)('2026-04-01', 3).get('AAA')
  assert.equal(estimate.type, 'Monthly')
  assert.equal(estimate.count, 1)
  assert.equal(estimate.opening, 200)
  assert.equal(estimate.estimate, 2000)
  assert.equal(estimate.scaled, 2)
})

test('a quarterly payer is due only in its payment month', () => {
  const estimator = scheduleEstimator(records('QQQQ', [
    ['2026-02-15', 100], ['2026-05-15', 100], ['2026-08-15', 100],
  ]), new Map())
  const september = estimator('2026-09-01', 3).get('QQQQ')
  assert.equal(september.type, 'Quarterly')
  assert.equal(september.estimate, 0)
  assert.equal(estimator('2026-11-01', 3).get('QQQQ').estimate, 100)
})

test('a weekly payer counts the usual weekday in the target month', () => {
  const fridays = []
  for (let day = Date.UTC(2026, 9, 2); day <= Date.UTC(2026, 10, 27); day += 7 * 86400000) {
    fridays.push([new Date(day).toISOString().slice(0, 10), 50])
  }
  const estimator = scheduleEstimator(records('WWW', fridays), new Map())
  const december = estimator('2026-12-01', 3).get('WWW')
  assert.equal(december.type, 'Weekly')
  assert.equal(december.count, 4)
  assert.equal(december.estimate, 200)
  // January 2027 has five Fridays.
  assert.equal(scheduleEstimator(records('WWW', [...fridays, ['2026-12-25', 50]]), new Map())('2027-01-01', 3)
    .get('WWW').count, 5)
})

test('estimates use only payments before the month and skip partial periods', () => {
  const months = [
    ...records('AAA', [['2026-01-15', 100], ['2026-02-15', 100]]),
    { month: '2026-03', partial: true, status: 'complete', rows: [{ ticker: 'AAA', received: [['2026-03-15', 9999]] }] },
  ]
  const estimate = scheduleEstimator(months, new Map())('2026-03-01', 3).get('AAA')
  assert.deepEqual(estimate.dates, ['2026-01-15', '2026-02-15'])
})

test('the trade history leaves out the Owner rollup and ignores other entries', () => {
  const trades = tradeHistory([
    trade('aaa ', '2026-01-02', 'BUY', 10),
    trade('AAA', '2026-01-01', 'BUY', 99, 1),
    trade('AAA', '2026-02-01', 'SELL', 4),
    trade('AAA', '2026-02-02', 'DIVIDEND', 5),
  ], true)
  assert.deepEqual(trades.get('AAA'), [['2026-01-02', 10], ['2026-02-01', -4]])
})

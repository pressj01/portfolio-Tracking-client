import test from 'node:test'
import assert from 'node:assert/strict'
import { periods, trackRecord, breakdown, paymentComparison, calendarMonths, compareLookbacks, methodComparison } from './forecastAccuracy.js'

const row = (ticker, forecast, actual, provider = 'Funds') => ({
  ticker, provider, expected: [['2027-01-03', forecast]], received: [['2027-01-04', actual]],
})
const month = (...rows) => ({ rows, status: 'complete' })

test('December start still lets users select January through December and years with only receipts', () => {
  const months = calendarMonths([
    { ...month(row('A', 5000, 0)), month: '2026-12', status: 'open' },
    { ...month(row('A', 0, 345)), month: '2024-02', status: 'untracked' },
  ], '2026-12-16')
  assert.equal(months.length, 36)
  assert.equal(months[11].month, '2026-01')
  assert.equal(months[12].month, '2025-12')
  assert.equal(months[22].end, '2025-02-28')
  const february = months[34]
  assert.equal(february.actual, 345)
  assert.equal(february.forecast, null)
  assert.equal(february.accuracy, null)
  assert.equal(breakdown(months, february, false)[0].forecast, null)
  assert.equal(trackRecord(months), null)
  assert.equal(calendarMonths([], '2024-01-01')[10].end, '2024-02-29')
})

test('separates a date change from a smaller payment and avoids ambiguous weekly matches', () => {
  const item = row('AB', 100, 90)
  assert.equal(paymentComparison(item), '1 day later · lower amount')
  item.received.push(['2027-01-04', 10])
  assert.equal(paymentComparison(item), '1 day later · same amount')
  item.received.push(['2027-01-11', 100])
  assert.equal(paymentComparison(item), null)
})

test('uses the frozen forecast denominator and caps the downside at zero', () => {
  const [first, second] = periods([month(row('AB', 850000, 842000)), month(row('AB', 100, 301))])
  assert.equal(first.accuracy.toFixed(1), '99.1')
  assert.equal(first.difference, -8000)
  assert.equal(second.accuracy, 0)
})

const receipt = (month, ...rows) => ({ month, start: month + '-01', end: month + '-28', status: 'untracked', rows })

test('lookbacks compete on the same months with only earlier receipts, regardless of selection', () => {
  const records = [100, 300, 200, 250, 225].map((v, i) => receipt('2026-0' + (i + 1), row('A', 0, v)))
  const run = n => compareLookbacks(calendarMonths(records, '2026-06-01', n))
  const { scores, sample } = run(1)
  assert.deepEqual(sample.map(m => m.month), ['2026-05', '2026-04', '2026-03'])
  assert.deepEqual(scores.map(s => s.length), [2, 1])
  assert.equal(scores[0].accuracy, 100)
  assert.equal(scores[0].meanError, 0)
  assert.equal(scores[1].meanError, 175 / 3)
  assert.deepEqual(run(12).scores, scores)
  records[1].partial = true
  assert.equal(run(1), null)
})

test('comparison caps the sample at twelve, excludes incomplete months and retains ties', () => {
  const months = Array.from({ length: 28 }, () => ({ status: 'historical', actual: 200 }))
  months[0] = { status: 'incomplete', actual: 1000 }
  months[1] = { status: 'open', actual: 900 }
  const { scores, sample } = compareLookbacks(months)
  assert.equal(scores.length, 12)
  assert.equal(sample.length, 12)
  assert.equal(sample[0], months[2])
  assert.ok(scores.every(s => s.accuracy === 100))
  months[10].actual = 0
  assert.ok(!compareLookbacks(months).sample.includes(months[9]))
})

test('portfolio accuracy compares total receipts with total estimates across providers', () => {
  const months = calendarMonths([
    receipt('2026-09', row('A', 0, 10001), row('B', 0, 20001, 'Other')),
    receipt('2026-10', row('A', 0, 10000), row('B', 0, 20000, 'Other')),
    receipt('2026-11', row('A', 0, 26500), row('C', 0, 500, 'Other')),
  ], '2026-12-10', 2)
  const november = months.find(m => m.month === '2026-11')
  assert.equal(november.forecast, 30001)
  assert.equal(november.actual, 27000)
  assert.equal(november.difference, -3001)
  assert.equal(november.accuracy.toFixed(1), '90.0')
  for (const providers of [true, false]) {
    const groups = breakdown(months, november, providers)
    assert.equal(groups.reduce((n, g) => n + g.actual, 0), november.actual)
    assert.equal(november.forecast, 30001)
  }
})

test('lookback adjusts historical amounts, grouping and scores while preserving saved forecasts', () => {
  const records = Array.from({ length: 12 }, (_, i) =>
    receipt('2025-' + String(i + 1).padStart(2, '0'), row('A', 0, (i + 1) * 100)))
  records.push(receipt('2026-01', row('A', 0, 990)),
    { ...receipt('2026-02', row('A', 800, 720)), status: 'complete' })
  const calculate = n => calendarMonths(records, '2026-03-01', n)
  for (const [n, expected] of [[1, 1200], [2, 1150], [6, 950], [12, 650], [0, 1100], [13, 1100], ['bad', 1100]]) {
    const months = calculate(n)
    const jan = months.find(m => m.month === '2026-01')
    assert.equal(jan.forecast, expected)
    assert.equal(breakdown(months, jan, true)[0].forecast, expected)
    assert.equal(jan.difference, 990 - expected)
    assert.equal(trackRecord(months).accuracy, 90)
  }
  assert.notEqual(trackRecord(calculate(1), true).accuracy, trackRecord(calculate(12), true).accuracy)
  assert.equal(calculate(12).find(m => m.month === '2025-02').basis.length, 1)
})

test('November estimate uses August through October and ignores later payments and current holdings', () => {
  const records = [
    receipt('2026-08', row('SOLD', 0, 92000)),
    receipt('2026-09', row('B', 0, 105000)),
    receipt('2026-10', row('B', 0, 103002)),
    receipt('2026-11', row('B', 0, 75000), row('NEW', 0, 6701)),
    { ...receipt('2026-12', row('B', 900000, 890000)), status: 'complete' },
  ]
  const months = calendarMonths(records, '2027-01-04')
  const nov = months.find(m => m.month === '2026-11')
  assert.equal(nov.status, 'historical')
  assert.equal(nov.forecast, 100001)
  assert.equal(nov.difference, -18300)
  assert.equal(nov.accuracy.toFixed(1), '81.7')
  assert.equal(trackRecord(months).count, 1)
  assert.equal(trackRecord(months, true).count, 3)
  assert.equal(breakdown(months, nov, true)[0].forecast, nov.forecast)
  const tickers = breakdown(months, nov, false)
  assert.equal(tickers.find(t => t.name === 'SOLD').actual, 0)
  assert.equal(tickers.find(t => t.name === 'NEW').accuracy, null)
  assert.equal(months.find(m => m.month === '2026-12').forecast, 900000)
})

test('historical comparison stops at ledger gaps and never estimates an unfinished month', () => {
  const months = calendarMonths(['01','03','04','05'].map(m =>
    receipt('2026-' + m, row('A', 0, 100 * Number(m)))), '2026-05-14')
  const find = m => months.find(item => item.month === '2026-' + m)
  assert.equal(find('03').forecast, null)
  assert.equal(find('04').forecast, 300)
  assert.equal(find('05').forecast, null)
})

test('partial months and incomplete imports do not contribute to the track record', () => {
  const m = month(row('AB', 100, 90))
  const months = periods([m, month(row('AB', 200, 210)), { ...m, partial: true },
    { ...m, status: 'open' }, { ...m, status: 'incomplete' }])
  assert.equal(months[3].difference, null)
  assert.equal(months[4].accuracy, null)
  const history = trackRecord(months)
  assert.equal(history.count, 2)
  assert.equal(history.accuracy.toFixed(1), '93.3')
  assert.deepEqual([history.low, history.high], [-10, 5])
  assert.equal(trackRecord(months.slice(2)), null)
})

test('group by provider before scoring and count overestimates only for forecast months', () => {
  const months = periods([month(row('A', 100, 90), row('B', 100, 110), row('C', 0, 15, null)),
    month(row('A', 100, 75)), { ...month(row('A', 100, 0)), status: 'open' }])
  const provider = breakdown(months, months[0], true)
  const funds = provider.find(r => r.name === 'Funds')
  assert.equal(funds.accuracy, 100)
  assert.equal(funds.over, 1)
  assert.equal(funds.count, 2)
  assert.equal(provider.find(r => r.name === 'Unmapped').accuracy, null)
  const ticker = breakdown(months, months[0], false).find(r => r.name === 'A')
  assert.equal(ticker.over, 2)
  assert.equal(ticker.accuracy, 90)
})

test('trailing-rate scores sit beside the calendar on full months only', () => {
  const saved = {
    ...month(row('AB', 100, 90)), month: '2027-01', start: '2027-01-01', end: '2027-01-31',
    captured: '2026-12-16', trailing_captured: '2026-12-16',
    rows: [{ ...row('AB', 100, 90), trailing: 120 }],
  }
  const [scored] = periods([saved])
  assert.equal(scored.forecast, 100)
  assert.equal(scored.trailing, 120)
  assert.equal(scored.difference, -10)
  assert.equal(scored.trailingDifference, -30)
  assert.equal(scored.accuracy, 90)
  assert.equal(scored.trailingAccuracy, 75)
  const [partial] = periods([{ ...saved, partial: true }])
  assert.equal(partial.accuracy, 90)
  assert.equal(partial.trailing, 120)
  assert.equal(partial.trailingAccuracy, null)
  const history = trackRecord(periods([saved]), false, 'trailing')
  assert.equal(history.count, 1)
  assert.equal(history.accuracy, 75)
  const comparison = methodComparison(periods([saved, { ...saved, month: '2027-02',
    rows: [{ ...row('AB', 80, 80), trailing: 50 }] }]))
  assert.equal(comparison.count, 2)
  assert.equal(comparison.calendarCloser, 2)
  assert.equal(comparison.trailingCloser, 0)
})

test('a month with missing income records is never scored and is not used for later estimates', () => {
  const paid = (key, cents) => ({ month: key, start: key + '-01', end: key + '-28', status: 'untracked', captured: null,
    rows: [{ ticker: 'A', provider: 'Funds', expected: [], received: [[key + '-10', cents]], trades: [] }] })
  const gap = { ...paid('2024-02', 100), status: 'incomplete', income_gaps: [{ account: 'IRA', reason: 'marked as missing' }] }
  const months = calendarMonths([paid('2024-04', 3000), paid('2024-03', 3000), gap, paid('2024-01', 3000)], '2024-12-01')
  const find = key => months.find(m => m.month === key)
  assert.equal(find('2024-02').forecast, null)
  assert.equal(find('2024-02').accuracy, null)
  assert.deepEqual(find('2024-03').basis, undefined)
  assert.deepEqual(find('2024-04').basis, ['2024-03'])
  assert.equal(trackRecord(months, true).count, 1)
})

import assert from 'node:assert/strict'
import test from 'node:test'

import {
  availableNavChartRanges,
  effectiveNavChartRange,
  navChartRangeWindow,
  navHistoryCallouts,
  navHistoryForWindow,
  resampleNavHistory,
  totalReturnGapLines,
  withLiveNavPoint,
} from './navHistoryInterval.js'

const point = (date, value) => ({ date, value })
const dates = points => points.map(item => item.date)

test('daily history keeps every valid point in chronological order', () => {
  const result = resampleNavHistory([
    point('2026-05-20', 2),
    point('not-a-date', 99),
    point('2026-05-19', 1),
  ], 'daily')

  assert.deepEqual(dates(result), ['2026-05-19', '2026-05-20'])
})

test('weekly history keeps the last available trading-day value in each calendar week', () => {
  const result = resampleNavHistory([
    point('2026-05-22', 2),
    point('2026-05-18', 1),
    point('2026-05-29', 4),
    point('2026-05-25', 3),
  ], 'weekly')

  assert.deepEqual(result, [point('2026-05-22', 2), point('2026-05-29', 4)])
})

const labels = points => navHistoryCallouts(points).map(callout => [callout.label, callout.point.date])

test('portfolio value callouts mark the high, the low, and the latest value', () => {
  assert.deepEqual(labels([
    point('2026-05-19', 560000),
    point('2026-05-28', 575037.19),
    point('2026-07-23', 517659.39),
    point('2026-09-21', 569000),
  ]), [
    ['High', '2026-05-28'],
    ['Low', '2026-07-23'],
    ['Current', '2026-09-21'],
  ])
})

test('the current label says so when that value is the high or the low', () => {
  assert.deepEqual(labels([
    point('2026-05-19', 560000),
    point('2026-07-23', 517659.39),
    point('2026-09-21', 575037.19),
  ]), [
    ['Current is the high', '2026-09-21'],
    ['Low', '2026-07-23'],
  ])

  assert.deepEqual(labels([
    point('2026-05-19', 575037.19),
    point('2026-07-23', 540000),
    point('2026-09-21', 517659.39),
  ]), [
    ['High', '2026-05-19'],
    ['Current is the low', '2026-09-21'],
  ])

  assert.deepEqual(labels([
    point('2026-05-28', 575037.19),
    point('2026-07-23', 517659.39),
    point('2026-09-21', 575037.19),
  ]), [
    ['High', '2026-05-28'],
    ['Low', '2026-07-23'],
    ['Current is the high', '2026-09-21'],
  ])
})

test('a zoomed range does not call an older endpoint the current value', () => {
  const points = [
    point('2026-05-28', 575037.19),
    point('2026-06-15', 540000),
    point('2026-07-23', 517659.39),
    point('2026-09-21', 569000),
  ]
  const dateTime = value => new Date(`${value}T00:00:00`).getTime()
  const callouts = navHistoryCallouts(points, {
    start: dateTime('2026-06-01'),
    end: dateTime('2026-08-01'),
    dateTime,
  })

  assert.deepEqual(callouts.map(callout => callout.label), ['High', 'Low'])
})

test('a narrow chart moves the current label below the latest point so it does not cover the high', () => {
  const points = [
    point('2026-05-19', 560000),
    point('2026-05-28', 575037.19),
    point('2026-07-23', 517659.39),
    point('2026-09-21', 569000),
  ]
  const dateTime = value => new Date(`${value}T00:00:00`).getTime()
  const range = {
    start: dateTime('2026-04-15'),
    end: dateTime('2026-10-05'),
    dateTime,
  }
  const narrow = navHistoryCallouts(points, { ...range, plotWidth: 260 })
  const wide = navHistoryCallouts(points, { ...range, plotWidth: 1200 })

  assert.equal(narrow.find(callout => callout.role === 'current').offset, 28)
  assert.equal(wide.find(callout => callout.role === 'current').offset, -28)
})

test('one recorded value admits that it is both the high and the low', () => {
  assert.deepEqual(labels([point('2026-09-21', 569000)]), [
    ['Current is the high and the low', '2026-09-21'],
  ])
})

test('monthly history keeps the last available trading-day value in each month', () => {
  const result = resampleNavHistory([
    point('2026-06-01', 3),
    point('2026-05-19', 1),
    point('2026-06-30', 4),
    point('2026-05-29', 2),
  ], 'monthly')

  assert.deepEqual(result, [point('2026-05-29', 2), point('2026-06-30', 4)])
})

const saved = (date, value, source = 'snapshot') => ({
  date, value, total_return_value: value - 5, net_withdrawn_after: 5, source,
})

test('live value replaces today\'s intraday snapshot', () => {
  const result = withLiveNavPoint(
    [saved('2026-09-25', 100), saved('2026-09-28', 110)],
    { date: '2026-09-28', value: 112 },
  )

  assert.equal(result.length, 2)
  assert.deepEqual(result[1], {
    date: '2026-09-28', value: 112, total_return_value: 112, net_withdrawn_after: 0, source: 'live',
  })
})

test('live value is appended when today has no recorded point yet', () => {
  const result = withLiveNavPoint([saved('2026-09-25', 100)], { date: '2026-09-28', value: 104 })

  assert.deepEqual(dates(result), ['2026-09-25', '2026-09-28'])
  assert.equal(result[1].value, 104)
})

test('the last point matches the card over a recorded close, and keeps the close for the hover', () => {
  const history = [saved('2026-10-29', 100, 'close'), saved('2026-10-30', 110, 'close')]
  const result = withLiveNavPoint(history, { date: '2026-10-30', value: 112 })

  assert.equal(result.length, 2)
  assert.deepEqual(result[1], {
    date: '2026-10-30',
    value: 112,
    total_return_value: 112,
    net_withdrawn_after: 0,
    source: 'live',
    recorded_close: 110,
  })
  assert.equal(history[1].value, 110)
})

test('once the next session opens, the earlier close shows its recorded value again', () => {
  const history = [saved('2026-10-30', 110, 'close')]
  const result = withLiveNavPoint(history, { date: '2026-11-02', value: 112 })

  assert.deepEqual(dates(result), ['2026-10-30', '2026-11-02'])
  assert.equal(result[0], history[0])
  assert.equal(result[1].value, 112)
})

test('a close that already equals the card is left alone, with no live note', () => {
  const history = [saved('2026-10-30', 112, 'close')]

  assert.equal(withLiveNavPoint(history, { date: '2026-10-30', value: 112 }), history)
})

test('no live date, a stale live date, or an empty history change nothing', () => {
  const history = [saved('2026-09-28', 110)]

  assert.equal(withLiveNavPoint(history, { date: null, value: 112 }), history)
  assert.equal(withLiveNavPoint(history, { date: '2026-09-25', value: 90 }), history)
  assert.deepEqual(withLiveNavPoint([], { date: '2026-09-28', value: 112 }), [])
})

test('total-return gap lines name each account and what its history covers', () => {
  const lines = totalReturnGapLines([{
    date: '2026-05-19',
    flow_gaps: [
      { name: 'Etrade Trading', covered_from: '2026-06-29', covered_to: '2026-09-24' },
      { name: 'Roth IRA', covered_from: null, covered_to: null },
    ],
  }, { date: '2026-05-20' }])

  assert.deepEqual(lines, [
    'Etrade Trading: history only covers Jun 29, 2026 to Sep 24, 2026',
    'Roth IRA: no deposit or withdrawal history imported',
  ])
})

test('no flow gaps means no total-return notice', () => {
  assert.deepEqual(totalReturnGapLines([{ date: '2026-05-19' }]), [])
  assert.deepEqual(totalReturnGapLines([]), [])
})

test('a shared range keeps its points plus the baseline close before its start', () => {
  const history = [
    point('2026-01-02', 1),
    point('2026-04-17', 2),
    point('2026-04-20', 3),
    point('2026-04-24', 4),
    point('2026-07-23', 5),
  ]
  // 3M from Thursday 2026-04-23: Monday the 20th is the last close before it.
  assert.deepEqual(
    dates(navHistoryForWindow(history, { start: '2026-04-23', end: '2026-07-23', anchored: true })),
    ['2026-04-20', '2026-04-24', '2026-07-23'],
  )
  // 1D is already two sessions, so it has no extra baseline.
  assert.deepEqual(
    dates(navHistoryForWindow(history, { start: '2026-04-24', end: '2026-07-23', anchored: false })),
    ['2026-04-24', '2026-07-23'],
  )
  // All Market and Open G/L show everything recorded.
  assert.equal(navHistoryForWindow(history, null), history)
})

test('a baseline older than the reach-back is not stretched into the range', () => {
  const history = [point('2025-06-02', 1), point('2026-05-19', 2), point('2026-10-23', 3)]
  // 1Y with history that only starts in May: no 2025 point drags the axis back.
  assert.deepEqual(
    dates(navHistoryForWindow(history, { start: '2025-10-23', end: '2026-10-23', anchored: true })),
    ['2026-05-19', '2026-10-23'],
  )
})

test('a custom range that ends in the past drops later points and renames Current', () => {
  const history = [point('2026-03-02', 10), point('2026-03-31', 12), point('2026-04-30', 9), point('2026-10-23', 20)]
  const ranged = navHistoryForWindow(history, { start: '2026-03-01', end: '2026-04-30', anchored: true })
  assert.deepEqual(dates(ranged), ['2026-03-02', '2026-03-31', '2026-04-30'])
  assert.deepEqual(
    navHistoryCallouts(ranged, { latestName: 'End' }).map(callout => callout.label),
    ['High', 'End is the low'],
  )
})

test('chart ranges end today and start the same day months back', () => {
  assert.deepEqual(navChartRangeWindow('ytd', '2026-12-15'), { start: '2026-01-01', end: '2026-12-15' })
  assert.deepEqual(navChartRangeWindow('6m', '2026-12-15'), { start: '2026-06-15', end: '2026-12-15' })
  assert.deepEqual(navChartRangeWindow('4y', '2026-12-15'), { start: '2022-12-15', end: '2026-12-15' })
  assert.deepEqual(navChartRangeWindow('max', '2026-12-15'), { start: '2006-12-15', end: '2026-12-15' })
  // A shorter month clamps to its last day.
  assert.deepEqual(navChartRangeWindow('6m', '2026-08-31'), { start: '2026-02-28', end: '2026-08-31' })
  assert.equal(navChartRangeWindow('7y', '2026-12-15'), null)
})

test('only ranges the recorded history reaches back to are offered', () => {
  // Values from May 29: 6M (from June 15) is covered, YTD and 1Y are not.
  assert.deepEqual(
    availableNavChartRanges([point('2026-05-29', 1), point('2026-12-15', 2)], '2026-12-15'),
    ['6m', 'max'],
  )
  // A first close a few days after the start still covers it.
  assert.deepEqual(
    availableNavChartRanges([point('2025-12-19', 1), point('2026-12-15', 2)], '2026-12-15'),
    ['ytd', '6m', '1y', 'max'],
  )
  assert.deepEqual(
    availableNavChartRanges([point('2021-03-01', 1)], '2026-12-15'),
    ['ytd', '6m', '1y', '2y', '3y', '4y', '5y', 'max'],
  )
  assert.deepEqual(availableNavChartRanges([], '2026-12-15'), ['max'])
})

test('a picked range the history does not cover falls back to Max', () => {
  assert.equal(effectiveNavChartRange('1y', ['6m', 'max']), 'max')
  assert.equal(effectiveNavChartRange('6m', ['6m', 'max']), '6m')
})

import assert from 'node:assert/strict'
import test from 'node:test'
import {
  formatMacroChange,
  formatMacroDate,
  formatMacroValue,
  pointsInTimeFrame,
  timeFrameById,
} from './macroHistory.js'

test('values read in their unit', () => {
  assert.equal(formatMacroValue('pct', 4.14), '4.14%')
  assert.equal(formatMacroValue('pct', -0.5), '−0.50%')
  assert.equal(formatMacroValue('index', 102.2421), '102.24')
  assert.equal(formatMacroValue('index', -0.4519), '−0.45')
  assert.equal(formatMacroValue('usd_bn', 6743.107), '$6.74T')
  assert.equal(formatMacroValue('usd_bn', 867.519), '$867.5B')
  assert.equal(formatMacroValue('usd_bn', 0.329), '$0.33B')
  assert.equal(formatMacroValue('pct', null), '—')
})

test('changes carry a sign and their unit', () => {
  assert.equal(formatMacroChange('pct', 0.5), '+0.50 pts')
  assert.equal(formatMacroChange('pct', -0.53), '−0.53 pts')
  assert.equal(formatMacroChange('usd_bn', 1309.7), '+$1.31T')
  assert.equal(formatMacroChange('usd_bn', -69.648), '−$69.65B')
  assert.equal(formatMacroChange('usd_bn', -169.648), '−$169.6B')
  assert.equal(formatMacroChange('index', 0), '0.00')
  assert.equal(formatMacroChange('index', undefined), '—')
})

test('dates read like "Dec 11 2026"', () => {
  assert.equal(formatMacroDate('2026-12-11'), 'Dec 11 2026')
  assert.equal(formatMacroDate(''), '')
})

test('time frames count back from the last point and keep one point before the window', () => {
  const points = [
    ['2015-01-01', 1], ['2020-06-01', 2], ['2021-12-01', 3], ['2022-01-01', 4],
    ['2026-11-01', 5], ['2026-12-11', 6],
  ]
  // The window starts 2025-12-11; 2022-01-01 is the one point kept before it.
  assert.deepEqual(pointsInTimeFrame(points, '1y').map(p => p[1]), [4, 5, 6])
  // 5Y starts 2021-12-11: 2021-12-01 is the point kept before it.
  assert.deepEqual(pointsInTimeFrame(points, '5y').map(p => p[1]), [3, 4, 5, 6])
  // A window longer than the history shows all of it.
  assert.equal(pointsInTimeFrame(points, '20y'), points)
  assert.equal(pointsInTimeFrame(points, 'all'), points)
  assert.deepEqual(pointsInTimeFrame([], '1y'), [])
})

test('an unknown time frame falls back to the whole history', () => {
  assert.equal(timeFrameById('nope').id, 'all')
  assert.equal(timeFrameById('10y').years, 10)
})

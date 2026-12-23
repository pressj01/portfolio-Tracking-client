import assert from 'node:assert/strict'
import test from 'node:test'
import {
  commodityChartFormat,
  formatAsOf,
  formatCommodityChange,
  formatCommodityPrice,
  formatDailyChange,
  formatVsBase,
} from './commodityHistory.js'

test('prices keep fewer digits as they grow', () => {
  assert.equal(formatCommodityPrice(3692.2), '3,692')
  assert.equal(formatCommodityPrice(319.783), '319.8')
  assert.equal(formatCommodityPrice(5.38), '5.38')
  assert.equal(formatCommodityPrice(null), '—')
})

test('changes read whole, with a decimal under one percent', () => {
  assert.equal(formatCommodityChange(44.2), '+44%')
  assert.equal(formatCommodityChange(-27.5), '−28%')
  assert.equal(formatCommodityChange(-0.39), '−0.4%')
  assert.equal(formatCommodityChange(0), '0.0%')
  assert.equal(formatCommodityChange(1234), '+1,234%')
  assert.equal(formatCommodityChange(undefined), '—')
})

test('daily changes keep two decimals', () => {
  assert.equal(formatDailyChange(1.1364), '+1.14%')
  assert.equal(formatDailyChange(-0.05), '−0.05%')
  assert.equal(formatDailyChange(0), '0.00%')
  assert.equal(formatDailyChange(null), '—')
})

test('premiums show one decimal and the base row reads "base"', () => {
  assert.equal(formatVsBase(21.63), '+21.6%')
  assert.equal(formatVsBase(-0.6), '−0.6%')
  assert.equal(formatVsBase(0, true), 'base')
  assert.equal(formatVsBase(null), '—')
})

test('as-of dates: a month for World Bank prices, a day for futures', () => {
  assert.equal(formatAsOf('2026-11'), 'Nov 2026')
  assert.equal(formatAsOf('2026-12-12'), 'Dec 12')
  assert.equal(formatAsOf(null), '')
})

test('chart formats follow the size of the prices', () => {
  assert.deepEqual(commodityChartFormat('$/oz', [['2026-01-01', 3692]]), { axis: { tickformat: ',.0f' }, hover: '%{y:,.0f} $/oz' })
  assert.deepEqual(commodityChartFormat('¢/lb', [['2026-01-01', 319.8]]), { axis: { tickformat: ',.0f' }, hover: '%{y:,.1f} ¢/lb' })
  assert.deepEqual(commodityChartFormat('$/bu', [['2026-01-01', 5.38]]), { axis: { tickformat: ',.2f' }, hover: '%{y:,.2f} $/bu' })
})

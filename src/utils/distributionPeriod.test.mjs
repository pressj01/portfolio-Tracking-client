import assert from 'node:assert/strict'
import test from 'node:test'
import {
  distributionPeriodsPerYear,
  distributionYieldPeriodLabel,
  formatDistributionFrequencyLabel,
  resolveDistributionFrequency,
} from './distributionPeriod.js'

test('uses authoritative quarterly metadata for a one-payment fund', () => {
  const label = distributionYieldPeriodLabel(['2026-06'], 'Quarterly')

  assert.equal(label, 'Quarterly')
  assert.equal(distributionPeriodsPerYear(label), 4)
})

test('does not call a one-payment fund monthly when frequency is unknown', () => {
  const label = distributionYieldPeriodLabel(['2026-06'])

  assert.equal(label, 'Distribution')
  assert.equal(distributionPeriodsPerYear(label), null)
})

test('formats issuer cadence codes including daily', () => {
  assert.equal(formatDistributionFrequencyLabel('M'), 'Monthly')
  assert.equal(formatDistributionFrequencyLabel('weekly'), 'Weekly')
  assert.equal(formatDistributionFrequencyLabel('Quarterly'), 'Quarterly')
  assert.equal(formatDistributionFrequencyLabel('D'), 'Daily')
  assert.equal(formatDistributionFrequencyLabel('daily'), 'Daily')
})

test('infers daily cadence from trading-day payment history', () => {
  const history = [
    '2026-08-24', '2026-08-25', '2026-08-26', '2026-08-27', '2026-08-28',
    '2026-08-31', '2026-09-01',
  ].map(date => ({ date, amount: 0.01 }))
  assert.equal(formatDistributionFrequencyLabel(null, history), 'Daily')
})

test('a holdings weekly cadence is kept even when research said annual', () => {
  const history = [
    '2026-08-12', '2026-08-19', '2026-08-26', '2026-09-02', '2026-09-09',
  ].map(date => ({ date, amount: 0.3 }))

  assert.equal(resolveDistributionFrequency('W', history), 'Weekly')
  assert.equal(
    distributionYieldPeriodLabel(['2026-08', '2026-09'], 'W', history),
    'Monthly',
  )
  assert.equal(distributionPeriodsPerYear('Monthly'), 12)
})

test('payment history supplies cadence only when holdings left it blank', () => {
  const history = [
    '2026-08-12', '2026-08-19', '2026-08-26',
  ].map(date => ({ date, amount: 0.3 }))

  assert.equal(resolveDistributionFrequency('', history), 'Weekly')
})

test('infers monthly and quarterly periods from observed payment months', () => {
  assert.equal(
    distributionYieldPeriodLabel(['2026-01', '2026-02', '2026-03']),
    'Monthly',
  )
  assert.equal(
    distributionYieldPeriodLabel(['2025-09', '2025-12', '2026-03', '2026-06']),
    'Quarterly',
  )
})

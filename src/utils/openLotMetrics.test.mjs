import assert from 'node:assert/strict'
import test from 'node:test'

import { buildOpenLotMetrics, findLotShortfalls } from './openLotMetrics.js'

test('open lot metrics exclude sells, dividends, and fully closed buys', () => {
  const result = buildOpenLotMetrics([
    { id: 1, transaction_type: 'BUY', shares: 10, shares_remaining: 4, price_per_share: 20, fees: 1, transaction_date: '2024-01-01' },
    { id: 2, transaction_type: 'BUY', shares: 3, shares_remaining: 0, price_per_share: 30, transaction_date: '2024-02-01' },
    { id: 3, transaction_type: 'SELL', shares: 6, shares_remaining: null, price_per_share: 25, transaction_date: '2024-03-01' },
    { id: 4, record_type: 'dividend', transaction_type: 'DIVIDEND', dividend_amount: 2 },
  ], {
    quantity: 4,
    purchase_value: 80.4,
    current_price: 30,
  })

  assert.equal(result.rows.length, 1)
  assert.equal(result.rows[0].shares, 4)
  assert.equal(result.totals.cost_basis, 80.4)
  assert.equal(result.totals.market_value, 120)
  assert.ok(Math.abs(result.totals.gain_loss - 39.6) < 1e-9)
  assert.ok(Math.abs(result.totals.gain_loss_pct - 49.25373134328358) < 1e-9)
})

test('selected broker basis is allocated across reconciled open lots', () => {
  const result = buildOpenLotMetrics([
    { id: 2, transaction_type: 'BUY', shares: 1, shares_remaining: 1, price_per_share: 60, transaction_date: '2024-02-01' },
    { id: 1, transaction_type: 'BUY', shares: 1, shares_remaining: 1, price_per_share: 40, transaction_date: '2024-01-01' },
  ], {
    quantity: 2,
    purchase_value: 90,
    current_price: 100,
    current_value: 201,
  })

  assert.equal(result.basis_adjusted, true)
  assert.equal(result.shares_match_holding, true)
  assert.deepEqual(result.rows.map(row => row.id), [1, 2])
  assert.ok(Math.abs(result.rows[0].cost_basis - 36) < 1e-9)
  assert.ok(Math.abs(result.rows[1].cost_basis - 54) < 1e-9)
  assert.ok(Math.abs(result.totals.cost_basis - 90) < 1e-9)
  assert.ok(Math.abs(result.totals.market_value - 201) < 1e-9)
  assert.ok(Math.abs(result.totals.gain_loss - 111) < 1e-9)
})

test('a holding share count rounded upstream still reconciles to its lots', () => {
  const lots = [
    { id: 1, transaction_type: 'BUY', shares: 1.234567, shares_remaining: 1.234567, price_per_share: 40 },
    { id: 2, transaction_type: 'BUY', shares: 0.000021, shares_remaining: 0.000021, price_per_share: 40 },
  ]
  const holding = { quantity: 1.2346, purchase_value: 50, current_price: 100, current_value: 123.46 }

  assert.equal(buildOpenLotMetrics(lots, holding).shares_match_holding, false)

  const result = buildOpenLotMetrics(lots, { ...holding, share_tolerance: 0.0001 })
  assert.equal(result.shares_match_holding, true)
  assert.ok(Math.abs(result.totals.cost_basis - 50) < 1e-9)
  assert.ok(Math.abs(result.totals.market_value - 123.46) < 1e-9)
})

test('an incomplete ledger is not stretched to the holding basis', () => {
  const result = buildOpenLotMetrics([
    { id: 1, transaction_type: 'BUY', shares: 1, shares_remaining: 1, price_per_share: 40 },
  ], {
    quantity: 2,
    purchase_value: 90,
    current_price: 100,
  })

  assert.equal(result.shares_match_holding, false)
  assert.equal(result.basis_adjusted, false)
  assert.equal(result.totals.cost_basis, 40)
  assert.equal(result.totals.shares, 1)
})

const txn = (id, transaction_type, transaction_date, shares, extra = {}) => ({
  id, transaction_type, transaction_date, shares, profile_id: 1, price_per_share: 10, ...extra,
})

test('a shortage is traced to the oversold sale, not the later lot that absorbs it', () => {
  const result = buildOpenLotMetrics([
    txn(1, 'BUY', '2025-08-05', 1677.5972, { shares_remaining: 0 }),
    { id: 'DIV-1', record_type: 'dividend', transaction_type: 'DIVIDEND', profile_id: 1, dividend_amount: 774 },
    txn(2, 'SELL', '2025-10-17', 1720),
    txn(3, 'BUY', '2026-02-12', 467, { shares_remaining: 0 }),
    txn(4, 'SELL', '2026-02-17', 467),
    txn(5, 'BUY', '2026-08-13', 256, { shares_remaining: 213.5972 }),
  ], { quantity: 256, current_price: 5 })

  assert.equal(result.shares_match_holding, false)
  assert.equal(result.shortfalls.length, 1)
  assert.equal(result.shortfalls[0].transaction.id, 2)
  assert.ok(Math.abs(result.shortfalls[0].missing_shares - 42.4028) < 1e-6)
  assert.equal(result.shortfall_explains_gap, true)
})

test('shortages are found per account and transfers out are labelled', () => {
  const shortfalls = findLotShortfalls([
    txn(1, 'BUY', '2025-01-01', 100, { profile_id: 2 }),
    txn(2, 'BUY', '2025-01-01', 10),
    txn(3, 'SELL', '2025-02-01', 15, { notes: '[Transfer out] ACAT' }),
  ])
  assert.deepEqual(shortfalls.map(s => [s.transaction.id, s.missing_shares, s.is_transfer]), [[3, 5, true]])
})

test('no sale is blamed when the history never oversells or the lots exceed the holding', () => {
  const clean = buildOpenLotMetrics([
    txn(1, 'BUY', '2025-01-01', 10, { shares_remaining: 4 }),
    txn(2, 'SELL', '2025-02-01', 6),
  ], { quantity: 7, current_price: 5 })
  assert.deepEqual(clean.shortfalls, [])
  assert.equal(clean.shortfall_explains_gap, false)

  const extraLots = buildOpenLotMetrics([
    txn(1, 'SELL', '2025-01-01', 5),
    txn(2, 'BUY', '2025-02-01', 20, { shares_remaining: 15 }),
  ], { quantity: 12, current_price: 5 })
  assert.deepEqual(extraLots.shortfalls, [])
})

test('a shortage that differs from the gap is reported as partial', () => {
  const result = buildOpenLotMetrics([
    txn(1, 'SELL', '2025-01-01', 5),
    txn(2, 'BUY', '2025-02-01', 20, { shares_remaining: 15 }),
  ], { quantity: 30, current_price: 5 })
  assert.equal(result.shortfalls.length, 1)
  assert.equal(result.shortfall_explains_gap, false)
})

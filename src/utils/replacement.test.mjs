import test from 'node:test'
import assert from 'node:assert/strict'
import { basketOverlap, compareHistory, equalWeights, navSummary, positions, replacementPlan, validatePlan } from './replacement.js'

const book = positions([
  { ticker: 'AAA', quantity: 100, current_value: 2000, purchase_value: 1600, estim_payment_per_year: 100 },
  { ticker: 'BBB', quantity: 20, current_value: 1000, purchase_value: 1500, estim_payment_per_year: 100 },
  { ticker: 'OLD', quantity: 0, current_value: 0 },
])
const legs = [{ ticker: 'BBB', price: 50, weight: 60, yieldPct: 10 }, { ticker: 'CCC', price: 80, weight: 40, yieldPct: 0 }]

test('retained fund overlap combines buyers before taking shared weights', () => {
  const fund = (x, y) => ({ holdings: [{ key: 'X', weight_a: 50, weight_b: x }, { key: 'Y', weight_a: 50, weight_b: y }] })
  assert.equal(basketOverlap(legs, [fund(100, 0), fund(0, 100)]), 90)
  assert.equal(basketOverlap(legs, [fund(100, 0), null]), null)
})

test('partial replacement merges existing exposure and preserves capital and input records', () => {
  const plan = replacementPlan(book, book[0], 50, legs)
  assert.equal(plan.sold.shares, 50)
  assert.equal(plan.gain, 200)
  assert.equal(plan.before.value, 3000)
  assert.equal(plan.after.value, 3000)
  assert.equal(plan.before.income, 200)
  assert.equal(plan.after.income, 210)
  assert.equal(plan.after.largest, 'BBB')
  assert.equal(plan.after.largestPct, 1600 / 3000 * 100)
  assert.equal(plan.buys[1].shares, 5)
  assert.equal(book[0].income, 100)
  assert.equal(book.length, 2)
})

test('full sale handles losses and preserves unknown income or cost basis', () => {
  const plan = replacementPlan(book, book[1], 100, [{ ...legs[1], weight: 100 }])
  assert.equal(plan.gain, -500)
  assert.equal(plan.after.income, 100)
  const unknown = [{ ...book[0], income: null, basis: null }]
  const swap = replacementPlan(unknown, unknown[0], 100, legs)
  assert.equal(swap.before.income, null)
  assert.equal(swap.gain, null)
  assert.equal(swap.after.income, 120)
})

test('allocations must balance, tickers must be distinct and prices must be positive', () => {
  assert.deepEqual(equalWeights([{}, {}, {}]).map(r => r.weight), [33.34, 33.33, 33.33])
  assert.match(validatePlan(book[0], 100, [legs[0]]), /100%/)
  assert.match(validatePlan(book[0], 100, [legs[0], legs[0]]), /unique/)
  assert.match(validatePlan(book[1], 100, legs), /unique/)
  assert.throws(() => replacementPlan(book, book[0], 0, legs))
  assert.throws(() => replacementPlan(book, book[0], 50, [{ ...legs[0], price: 0, weight: 100 }]))
})

test('cash return rebases to the first shared price and drawdown uses the previous peak', () => {
  const plan = replacementPlan(book, book[0], 100, legs)
  const data = {
    AAA: { dates: ['a', 'b', 'c', 'd'], price_return: [0, 10, 30, 5], total_return: [0, 12, 34, 12] },
    BBB: { dates: ['b', 'c', 'd'], price_return: [0, 5, 10], total_return: [0, 5, 10] },
    CCC: { dates: ['b', 'c', 'd'], price_return: [0, 0, 0], total_return: [0, 0, 0] },
  }
  const result = compareHistory(plan, data)
  assert.deepEqual(result.before.values, [0, 20, 0])
  assert.ok(Math.abs(result.before.drawdown + 100 / 6) < 1e-8)
  assert.equal(result.after.total, 6)
  assert.equal(compareHistory(plan, { ...data, CCC: null }), null)
})

test('NAV payout coverage weights underlying dollars and needs complete observations', () => {
  const { buys } = replacementPlan(book, book[0], 100, legs)
  const nav = [{ ticker: 'BBB', published_nav_change_rate: -0.1, nav_distribution_rate: 0.2 },
    { ticker: 'CCC', published_nav_change_rate: 0.05, nav_distribution_rate: 0.1 }]
  assert.deepEqual(navSummary(buys, nav), { trend: -4, coverage: 75 })
  assert.deepEqual(navSummary(buys, nav.slice(1)), {})
  assert.equal(navSummary(buys, nav.map(r => ({ ...r, nav_distribution_rate: 0 }))).coverage, null)
})

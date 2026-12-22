import test from 'node:test'
import assert from 'node:assert/strict'

import { purchasePlan, sectorMoves, validatePurchases } from './tradePreview.js'

const book = [
  { ticker: 'AAA', value: 8000, income: 400 },
  { ticker: 'BBB', value: 2000, income: 200 },
]
const buy = (ticker, amount, yieldPct = 10, price = 20) => ({ ticker, amount, price, yieldPct, override: '' })

test('a new symbol adds value and income and reports its weight', () => {
  const plan = purchasePlan(book, [buy('CCC', 10000, 12)])
  assert.equal(plan.after.value, 20000)
  assert.equal(plan.after.income, 1800)
  assert.equal(plan.before.income, 600)
  assert.equal(plan.added.income, 1200)
  const [row] = plan.buys
  assert.equal(row.shares, 500)
  assert.equal(row.weightPct, 50)
  assert.equal(row.held, false)
  assert.ok(Math.abs(row.incomeSharePct - 1200 / 1800 * 100) < 1e-9)
  assert.equal(plan.after.largest, 'CCC')
})

test('buying a held symbol adds to the existing position', () => {
  const plan = purchasePlan(book, [buy('BBB', 2000, 5)])
  const [row] = plan.buys
  assert.equal(row.held, true)
  assert.equal(row.weightPct, 4000 / 12000 * 100)
  assert.equal(plan.after.income, 700)
})

test('missing income on a held position leaves income totals unknown', () => {
  const plan = purchasePlan([{ ticker: 'AAA', value: 100, income: null }], [buy('AAA', 100)])
  assert.equal(plan.after.income, null)
  assert.equal(plan.buys[0].incomeSharePct, null)
})

test('an empty portfolio has no before totals', () => {
  const plan = purchasePlan([], [buy('AAA', 100)])
  assert.equal(plan.before, null)
  assert.equal(plan.after.largestPct, 100)
})

test('validation catches bad rows', () => {
  assert.match(validatePurchases([]), /Add a purchase/)
  assert.match(validatePurchases([{ ticker: 'a b', amount: 1, override: '' }]), /valid ticker/)
  assert.match(validatePurchases([buy('AAA', 1), buy('AAA', 2)]), /more than once/)
  assert.match(validatePurchases([buy('AAA', 0)]), /above zero/)
  assert.match(validatePurchases([{ ...buy('AAA', 1), override: '-2' }]), /negative/)
  assert.match(validatePurchases(['A', 'B', 'C', 'D', 'E', 'F'].map(t => buy(t, 1))), /up to 5/)
  assert.equal(validatePurchases([buy('BRK.B', 1)]), '')
  assert.throws(() => purchasePlan(book, [buy('AAA', 1, 5, 0)]), /Check price/)
})

test('sector moves drop tiny changes and keep the order given', () => {
  const rows = [{ name: 'Energy', change_pp: 4 }, { name: 'Tech', change_pp: -1.2 }, { name: 'Cash', change_pp: 0.01 }]
  assert.deepEqual(sectorMoves(rows).map(r => r.name), ['Energy', 'Tech'])
})

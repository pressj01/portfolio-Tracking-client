import test from 'node:test'
import assert from 'node:assert/strict'

import { accountImpact, blankPurchase, purchaseFunding, purchasePlan, sectorMoves, validatePurchases } from './tradePreview.js'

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
  assert.equal(plan.added.newMoney, 10000)
  assert.equal(plan.added.distributions, 0)
  assert.deepEqual(accountImpact(10500, plan.added), { before: 10500, after: 20500, change: 10000 })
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

test('cash distributions alone buy additional shares without requiring a deposit', () => {
  const plan = purchasePlan(book, [{ ...buy('BBB', ''), distributions: '250' }])
  assert.deepEqual(plan.added, { newMoney: 0, distributions: 250, value: 250, income: 25 })
  assert.equal(plan.buys[0].shares, 12.5)
  assert.equal(plan.after.value, 10250)
  assert.deepEqual(accountImpact(10500, plan.added), { before: 10500, after: 10500, change: 0 })
  assert.equal(plan.after.income, 625)
  assert.equal(plan.buys[0].weightPct, 2250 / 10250 * 100)
})

test('mixed funding buys the combined amount once and totals both sources across tickers', () => {
  const rows = [
    { ...buy('BBB', '200.25'), distributions: '299.75' },
    { ...buy('CCC', '0', 5), distributions: '100' },
  ]
  assert.deepEqual(purchaseFunding(rows), { newMoney: 200.25, distributions: 399.75, value: 600 })
  const plan = purchasePlan(book, rows)
  assert.deepEqual(plan.buys.map(b => b.shares), [25, 5])
  assert.equal(plan.after.value, 10600)
  assert.deepEqual(accountImpact(10500, plan.added), { before: 10500, after: 10700.25, change: 200.25 })
  assert.equal(plan.after.income, 655)
})

test('missing account balance still shows the deposit change without substituting holdings', () => {
  const plan = purchasePlan(book, [{ ...buy('BBB', 100), distributions: 900 }])
  assert.deepEqual(accountImpact(null, plan.added), { before: null, after: null, change: 100 })
  assert.deepEqual(accountImpact(0, plan.added), { before: 0, after: 100, change: 100 })
})

test('each purchase needs positive funding and neither source can offset a negative input', () => {
  const row = { ...blankPurchase(), ticker: 'BBB' }
  assert.match(validatePurchases([row]), /above zero/)
  assert.match(validatePurchases([{ ...row, distributions: '0' }]), /above zero/)
  for (const [amount, distributions] of [[-1, 5], [5, -1], [Infinity, 1], [1, 'invalid']]) {
    const invalid = { ...buy('BBB', amount), distributions }
    assert.equal(purchaseFunding([buy('AAA', 100), invalid]), null)
    assert.throws(() => purchasePlan(book, [invalid]), /zero or more/)
  }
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

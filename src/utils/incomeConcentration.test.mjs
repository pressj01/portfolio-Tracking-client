import assert from 'node:assert/strict'
import test from 'node:test'
import { incomeDependency, effectiveCount, groupIncome, headline, holdingsForShare } from './incomeConcentration.js'

const positions = [
  { ticker: 'SPYI', income: 600, value: 5000, issuer: 'NEOS Investments', frequency: 'M', sectors: { Technology: 0.3, Financials: 0.7 } },
  { ticker: 'QQQI', income: 300, value: 2500, issuer: 'NEOS Investments', frequency: 'M', sectors: { Technology: 1 } },
  { ticker: 'KGLD', income: 60, value: 1000, issuer: 'Kurv Investment Management', frequency: 'W', sectors: { Commodities: 1 } },
  { ticker: 'JNJ', income: 40, value: 1500, issuer: 'JOHNSON & JOHNSON (company)', issuer_source: 'company', frequency: 'Q', sectors: {} },
  { ticker: 'CASHY', income: 0, value: 800, issuer: 'Bank', frequency: null, sectors: {} },
]
const meta = {
  SPYI: { underlying: { selected: 'SPY' }, guidance: { family: 'Broad equity with income overlay', holdings_strategy: 'calls' } },
  QQQI: { underlying: { selected: 'QQQ' }, guidance: { family: 'Broad equity with income overlay', holdings_strategy: 'calls' } },
  KGLD: { underlying: { selected: 'GLD' }, guidance: { family: 'Metals / mining income', holdings_strategy: 'both' } },
  JNJ: { guidance: { family: 'Operating-company stock' } },
}

test('groups income by issuer, largest first, with shares', () => {
  const r = groupIncome(positions, meta, 'issuer')
  assert.equal(r.total, 1000)
  assert.deepEqual(r.groups.map(g => g.key), ['NEOS Investments', 'Kurv Investment Management', 'JOHNSON & JOHNSON (company)'])
  assert.equal(r.groups[0].share, 0.9)
  assert.deepEqual(r.groups[0].holdings.map(h => h.ticker), ['SPYI', 'QQQI'])
  assert.equal(r.count, 3)
})

test('a non-paying holding is left out of every grouping', () => {
  for (const d of ['holding', 'issuer', 'frequency', 'sector']) {
    assert.ok(!groupIncome(positions, meta, d).groups.some(g => g.holdings.some(h => h.ticker === 'CASHY')))
  }
})

test('sectors split a fund\'s income by its sector weights', () => {
  const r = groupIncome(positions, meta, 'sector')
  const by = Object.fromEntries(r.groups.map(g => [g.key, g.income]))
  assert.equal(Math.round(by.Technology), 480) // 600 × 30% + 300
  assert.equal(Math.round(by.Financials), 420)
  assert.equal(by.Commodities, 60)
  assert.equal(by.Unclassified, 40) // JNJ has no sector data cached
  assert.equal(Math.round(r.groups.reduce((s, g) => s + g.income, 0)), 1000)
})

test('underlying, strategy and option selling come from the NAV assessment', () => {
  const und = groupIncome(positions, meta, 'underlying')
  assert.deepEqual(und.groups.map(g => g.key), ['SPY', 'QQQ', 'GLD', 'JNJ (the company itself)'])
  const strat = groupIncome(positions, meta, 'strategy')
  assert.equal(strat.groups[0].key, 'Broad equity with income overlay')
  assert.equal(strat.groups[0].share, 0.9)
  const opt = Object.fromEntries(groupIncome(positions, meta, 'options').groups.map(g => [g.key, g.income]))
  assert.deepEqual(opt, { 'Sells covered calls': 900, 'Sells calls and puts': 60, 'No option selling': 40 })
  // Before the NAV assessment loads, a fund's option selling is not known yet.
  const early = Object.fromEntries(groupIncome(positions, {}, 'options').groups.map(g => [g.key, g.income]))
  assert.deepEqual(early, { 'Not known yet': 960, 'No option selling': 40 })
})

test('payment frequency labels', () => {
  const r = groupIncome(positions, meta, 'frequency')
  assert.deepEqual(r.groups.map(g => g.key), ['Monthly', 'Weekly', 'Quarterly'])
})

test('effective number of sources and the fewest holdings for half the income', () => {
  assert.equal(effectiveCount([0.5, 0.5]), 2)
  assert.equal(effectiveCount([1]), 1)
  assert.ok(Math.abs(effectiveCount(Array(10).fill(0.1)) - 10) < 1e-9)
  assert.equal(effectiveCount([]), 0)
  assert.equal(holdingsForShare(positions, 0.5), 1) // SPYI alone pays 60%
  assert.equal(holdingsForShare(positions, 0.8), 2)
  assert.equal(holdingsForShare([], 0.5), null)
})

test('headline: holdings, how few pay half, and the biggest shared strategy', () => {
  const h = headline(positions, meta)
  assert.equal(h.held, 5)
  assert.equal(h.paying, 4)
  assert.equal(h.half, 1)
  assert.equal(h.topN, 4)
  assert.equal(h.topShare, 1)
  assert.deepEqual(h.strategy, { label: 'Broad equity with income overlay', share: 0.9, funds: 2 })
  assert.equal(headline(positions, null).strategy, null)
})

test('income dependency groups tickers before ranking and excludes closed positions', () => {
  const row = (ticker, annual, quantity = 1) => ({ ticker, estim_payment_per_year: annual, quantity })
  const holdings = Array.from({ length: 10 }, (_, i) => row(String(i), 10))
  const [five, ten] = incomeDependency([...holdings, row('A', 12), row(' a ', 8), row('B', 500, 0), row('', 20)])
  assert.equal(five.share, 60 / 120)
  assert.equal(ten.share, 110 / 120)
  assert.equal(incomeDependency([row('A', 0)])[0].share, null)
  assert.deepEqual(incomeDependency([row('A', 1)])[1], { n: 10, count: 1, annual: 1, share: 1 })
})

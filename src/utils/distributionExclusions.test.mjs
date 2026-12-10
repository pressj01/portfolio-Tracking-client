import test from 'node:test'
import assert from 'node:assert/strict'
import { excludeFromHistory, excludeHoldings, exclusionCandidates, soldTickers, toggleExcluded } from './distributionExclusions.js'

const history = {
  year: 2026, as_of: '2026-03-15',
  rows: [
    { ticker: 'AAA', actual: [100, 50, 25, null], estimated: [0, 0, 10, null] },
    { ticker: 'BBB', actual: [40, 40, 0, null], estimated: [0, 0, 0, null] },
  ],
  previous_december: { actual: 130, estimated: null },
  past_30_days: { actual: 25, estimated: 10 },
  yearly: [
    { year: 2025, actual: 130, estimated: 0, realized_gain: -20 },
    { year: 2026, actual: 255, estimated: 10, realized_gain: null },
  ],
  by_ticker: {
    AAA: { previous_december: { actual: 100, estimated: 0 }, past_30_days: { actual: 25, estimated: 10 },
      yearly: { 2025: { actual: 100, estimated: 0, realized_gain: -30 }, 2026: { actual: 175, estimated: 10, realized_gain: null } } },
    BBB: { previous_december: { actual: 30, estimated: 0 }, yearly: { 2025: { actual: 30, estimated: 0, realized_gain: 10 }, 2026: { actual: 80, estimated: 0, realized_gain: null } } },
  },
}

test('no exclusions returns the same objects', () => {
  assert.equal(excludeFromHistory(history, []), history)
  const holdings = [{ ticker: 'AAA' }]
  assert.equal(excludeHoldings(holdings, []), holdings)
})

test('excluding a ticker drops its rows and its share of every aggregate', () => {
  const out = excludeFromHistory(history, ['aaa'])
  assert.deepEqual(out.rows.map(r => r.ticker), ['BBB'])
  assert.deepEqual(out.previous_december, { actual: 30, estimated: null })
  assert.deepEqual(out.past_30_days, { actual: 0, estimated: 0 })
  assert.deepEqual(out.yearly, [
    { year: 2025, actual: 30, estimated: 0, realized_gain: 10 },
    { year: 2026, actual: 80, estimated: 0, realized_gain: null },
  ])
  assert.equal(history.rows.length, 2, 'input is not mutated')
})

test('an old backend without by_ticker blanks the January comparison and flags the totals', () => {
  const { by_ticker: _ignored, ...old } = history
  const out = excludeFromHistory(old, ['BBB'])
  assert.deepEqual(out.rows.map(r => r.ticker), ['AAA'])
  assert.deepEqual(out.previous_december, { actual: null, estimated: null })
  assert.equal(out.aggregatesUnadjusted, true)
})

test('candidates cover history rows, income holdings and already-excluded tickers', () => {
  const holdings = [
    { ticker: 'CCC', quantity: 5, div: 1 }, { ticker: 'GROWTH', quantity: 5, div: 0 }, { ticker: 'SOLD', quantity: 0, div: 1 },
  ]
  assert.deepEqual(exclusionCandidates(history, holdings, ['ZZZ']), ['AAA', 'BBB', 'CCC', 'ZZZ'])
  assert.deepEqual(exclusionCandidates(history, holdings, [], { allHoldings: true }), ['AAA', 'BBB', 'CCC', 'GROWTH'])
  assert.deepEqual(excludeHoldings(holdings, ['ccc']).map(h => h.ticker), ['GROWTH', 'SOLD'])
})

test('toggle adds and removes a ticker, keeping the list sorted', () => {
  assert.deepEqual(toggleExcluded(['BBB'], 'aaa'), ['AAA', 'BBB'])
  assert.deepEqual(toggleExcluded(['AAA', 'BBB'], 'AAA'), ['BBB'])
})

test('sold tickers are those with records this year or in any year that are not held', () => {
  const withOld = { ...history, by_ticker: { ...history.by_ticker, OLD: { yearly: { 2023: { actual: 5, estimated: 0, realized_gain: 2 } } } } }
  assert.deepEqual([...soldTickers(withOld, new Set(['AAA']))].sort(), ['BBB', 'OLD'])
  assert.deepEqual([...soldTickers(null, new Set())], [])
  // Hiding them takes their whole history out of the yearly totals.
  const out = excludeFromHistory(withOld, [...soldTickers(withOld, new Set(['AAA']))])
  assert.deepEqual(out.rows.map(r => r.ticker), ['AAA'])
  assert.deepEqual(out.yearly[0], { year: 2025, actual: 100, estimated: 0, realized_gain: -30 })
})

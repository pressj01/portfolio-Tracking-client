import test from 'node:test'
import assert from 'node:assert/strict'
import { changesFor, startVisit } from './portfolioVisit.js'

test('refreshes use the same baseline and accounts stay separate', t => {
  const store = new Map()
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: k => store.get(k), setItem: (k, v) => store.set(k, v),
  } })
  t.after(() => delete globalThis.localStorage)
  const first = startVisit('profile_id=5')
  assert.deepEqual(first({ value: 110 }).previous, {})
  first({ income: 12 })
  first({ value: 120 })
  assert.deepEqual(startVisit('aggregate_id=5')({ value: 10 }).previous, {})
  const next = startVisit('profile_id=5')
  assert.equal(next({ value: 105 }).previous.value.data, 120)
  assert.equal(next({ value: 0, income: null }).previous.value.data, 120)
  const saved = startVisit('profile_id=5')({}).previous
  assert.equal(saved.income.data, 12)
  assert.equal(saved.value.data, 0)
})

test('unavailable storage does not break Dashboard readings', () => {
  const visit = startVisit('test')({ value: 27 })
  assert.equal(visit.current.value, 27)
  assert.equal(visit.failed, true)
})

test('announcements detect revisions and additions but ignore retired cycles', () => {
  const a = { ticker: 'A', day: '2026-03-02', amount: 1 }
  const b = { ...a, amount: 0.5 }
  assert.deepEqual(changesFor('payouts', { a, past: a }, { a: b, fresh: a }),
    [{ old: a, row: b }, { old: null, row: a }])
})

test('health detects recoveries as well as downgrades, ignoring date alone', () => {
  const watch = { ticker: 'ABC', status: 'watch' }
  const covered = { ...watch, status: 'covered' }
  assert.equal(changesFor('health', { watch }, { watch: { ...watch, day: '2026-02-02' } }).length, 0)
  for (const [old, row] of [[watch, covered], [covered, watch]]) {
    assert.deepEqual(changesFor('health', { a: old }, { a: row }), [{ old, row }])
  }
})

test('limits track crossings without counting drift on the same side', () => {
  const item = { category: 'Funds', target: 20, direction: 'over', actual: 28 }
  assert.equal(changesFor('limits', { item }, { item: { ...item, actual: 29 } }).length, 0)
  assert.equal(changesFor('limits', { item }, { item: { ...item, direction: 'under' } }).length, 1)
  assert.deepEqual(changesFor('limits', { item }, {}), [{ old: item, row: null }])
})

test('expiration changes are keyed by trade even when counts stay the same', () => {
  const item = { ticker: 'ABC', day: '2026-07-17' }
  assert.equal(changesFor('options', { a: item }, { b: item }).length, 2)
  assert.equal(changesFor('options', { a: item }, { a: { ...item, day: '2026-08-21' } }).length, 1)
})

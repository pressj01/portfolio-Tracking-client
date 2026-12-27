import assert from 'node:assert/strict'
import test from 'node:test'

// One saved value shared by the Dashboard panel and the Settings card.
const store = new Map()
const events = []
globalThis.window = {
  localStorage: {
    getItem: key => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: key => store.delete(key),
  },
  dispatchEvent: event => events.push(event),
  addEventListener() {},
  removeEventListener() {},
}

const { OVER_DISTRIBUTION_EVENT, readThresholdPerYear, writeThresholdPerYear } = await import('./overDistributionPreference.js')

test('a value saved in one place is read in the other, and open views are told', () => {
  assert.equal(readThresholdPerYear(), 0.03)
  writeThresholdPerYear(0.045)
  assert.equal(readThresholdPerYear(), 0.045)
  const last = events.at(-1)
  assert.equal(last.type, OVER_DISTRIBUTION_EVENT)
  assert.equal(last.detail, 0.045)
})

test('out-of-range values are clamped, and the default clears the saved value', () => {
  assert.equal(writeThresholdPerYear(0.5), 0.10)
  assert.equal(readThresholdPerYear(), 0.10)
  writeThresholdPerYear(0.03)
  assert.equal(store.size, 0)
  assert.equal(readThresholdPerYear(), 0.03)
})

import test from 'node:test'
import assert from 'node:assert/strict'
import { marketPolling, regularHours } from './marketPolling.js'

test('regular hours follow New York across daylight saving changes', () => {
  assert.equal(regularHours(Date.parse('2026-12-14T14:29:00Z')), false)
  assert.equal(regularHours(Date.parse('2026-12-14T14:30:00Z')), true)
  assert.equal(regularHours(Date.parse('2026-12-14T21:00:00Z')), false)
  assert.equal(regularHours(Date.parse('2026-07-01T19:59:00Z')), true)
  assert.equal(regularHours(Date.parse('2026-07-01T20:00:00Z')), false)
  assert.equal(regularHours(Date.parse('2026-12-13T16:00:00Z')), false)
})

test('closed polling slows down, skips hidden pages and resumes on opening', t => {
  const minute = 60000
  let now = Date.parse('2026-12-14T14:13:00Z')
  const load = t.mock.fn()
  t.mock.method(Date, 'now', () => now)
  let tick
  t.mock.method(globalThis, 'setInterval', fn => { tick = fn })
  globalThis.document = { hidden: false }
  t.after(() => { delete globalThis.document })
  const stop = marketPolling(load, minute)
  now += 14 * minute
  tick()
  assert.equal(load.mock.callCount(), 0)
  now += minute
  tick()
  assert.equal(load.mock.callCount(), 1)
  now += 2 * minute
  tick()
  assert.equal(load.mock.callCount(), 2)
  globalThis.document.hidden = true
  now += minute
  tick()
  assert.equal(load.mock.callCount(), 2)
  stop()
})

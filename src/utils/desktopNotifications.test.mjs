import test from 'node:test'
import assert from 'node:assert/strict'
import {
  MAX_REMEMBERED_ALERTS,
  MAX_SEPARATE_NOTIFICATIONS,
  RESURFACE_AFTER_MS,
  normalizeLevel,
  notificationsFor,
  planNotifications,
  priorityAllowed,
  scopeKeyFor,
} from './desktopNotifications.js'

const HOUR = 60 * 60 * 1000
const alert = (id, priority = 'warning', extra = {}) => ({ id, priority, title: `Title ${id}`, detail: `Detail ${id}`, ...extra })

test('the first check of a portfolio announces nothing and remembers everything', () => {
  const items = [alert('a'), alert('b', 'info'), alert('all-clear', 'success')]
  const { announce, seen } = planNotifications(items, undefined, { level: 'all', now: 1000 })
  assert.deepEqual(announce, [])
  assert.deepEqual(Object.keys(seen).sort(), ['a', 'all-clear', 'b'])
})

test('a new warning is announced once', () => {
  let seen = planNotifications([alert('a')], undefined, { level: 'warnings', now: 0 }).seen
  const second = planNotifications([alert('a'), alert('b')], seen, { level: 'warnings', now: HOUR })
  assert.deepEqual(second.announce.map(a => a.id), ['b'])
  seen = second.seen
  const third = planNotifications([alert('a'), alert('b')], seen, { level: 'warnings', now: 2 * HOUR })
  assert.deepEqual(third.announce, [])
})

test('the setting decides which priorities are announced', () => {
  const seen = planNotifications([], undefined, { level: 'warnings', now: 0 }).seen
  const items = [alert('w', 'warning'), alert('c', 'critical'), alert('i', 'info'), alert('s', 'success')]
  assert.deepEqual(planNotifications(items, seen, { level: 'warnings', now: 1 }).announce.map(a => a.id), ['w', 'c'])
  assert.deepEqual(planNotifications(items, seen, { level: 'all', now: 1 }).announce.map(a => a.id), ['w', 'c', 'i'])
  assert.deepEqual(planNotifications(items, seen, { level: 'off', now: 1 }).announce, [])
})

test('alerts are remembered even when the setting hides them', () => {
  let seen = planNotifications([], undefined, { level: 'warnings', now: 0 }).seen
  seen = planNotifications([alert('i', 'info')], seen, { level: 'warnings', now: HOUR }).seen
  // Switching to "all" later must not announce an alert that was already there.
  const later = planNotifications([alert('i', 'info')], seen, { level: 'all', now: 2 * HOUR })
  assert.deepEqual(later.announce, [])
})

test('quiet checks record new alerts without announcing them', () => {
  let seen = planNotifications([], undefined, { level: 'warnings', now: 0 }).seen
  const quiet = planNotifications([alert('a')], seen, { level: 'warnings', now: HOUR, quiet: true })
  assert.deepEqual(quiet.announce, [])
  seen = quiet.seen
  assert.deepEqual(planNotifications([alert('a')], seen, { level: 'warnings', now: 2 * HOUR }).announce, [])
})

test('an alert that blinks out briefly is not announced again', () => {
  let seen = planNotifications([alert('a')], undefined, { level: 'warnings', now: 0 }).seen
  seen = planNotifications([], seen, { level: 'warnings', now: HOUR }).seen
  const back = planNotifications([alert('a')], seen, { level: 'warnings', now: RESURFACE_AFTER_MS })
  assert.deepEqual(back.announce, [])
})

test('an alert that was gone for longer than the resurface window is news again', () => {
  let seen = planNotifications([alert('a')], undefined, { level: 'warnings', now: 0 }).seen
  seen = planNotifications([], seen, { level: 'warnings', now: RESURFACE_AFTER_MS + 1 }).seen
  assert.equal('a' in seen, false)
  const back = planNotifications([alert('a')], seen, { level: 'warnings', now: RESURFACE_AFTER_MS + 2 })
  assert.deepEqual(back.announce.map(a => a.id), ['a'])
})

test('an alert that stays put is never announced again, however long it lasts', () => {
  let seen = planNotifications([alert('a')], undefined, { level: 'warnings', now: 0 }).seen
  for (let day = 1; day <= 10; day++) {
    const result = planNotifications([alert('a')], seen, { level: 'warnings', now: day * 24 * HOUR })
    assert.deepEqual(result.announce, [])
    seen = result.seen
  }
})

test('malformed alerts and state are ignored', () => {
  const seen = { a: Number.NaN, b: 'yesterday' }
  const result = planNotifications([null, { priority: 'warning' }, alert('a')], seen, { level: 'warnings', now: 5 })
  assert.deepEqual(result.announce.map(a => a.id), ['a'])
  assert.deepEqual(Object.keys(result.seen), ['a'])
  assert.deepEqual(planNotifications('not a list', {}, { level: 'warnings', now: 1 }).announce, [])
})

test('the remembered set stays bounded, keeping the most recent alerts', () => {
  const old = {}
  for (let i = 0; i < MAX_REMEMBERED_ALERTS; i++) old[`old-${i}`] = 1
  const result = planNotifications([alert('fresh')], old, { level: 'warnings', now: 2 })
  assert.equal(Object.keys(result.seen).length, MAX_REMEMBERED_ALERTS)
  assert.equal(result.seen.fresh, 2)
})

test('unknown settings fall back to warnings only', () => {
  assert.equal(normalizeLevel('loud'), 'warnings')
  assert.equal(normalizeLevel(undefined), 'warnings')
  assert.equal(priorityAllowed('warning', 'loud'), true)
  assert.equal(priorityAllowed('info', 'loud'), false)
  assert.equal(priorityAllowed('success', 'all'), false)
})

test('portfolios and aggregates are remembered separately', () => {
  assert.equal(scopeKeyFor({ isAggregate: false, profileId: 3 }), 'p:3')
  assert.equal(scopeKeyFor({ isAggregate: true, aggregateId: 3 }), 'a:3')
})

test('a few alerts become one notification each, opening the Action Center', () => {
  const shown = notificationsFor([alert('a'), alert('b')], 'Retirement')
  assert.deepEqual(shown, [
    { title: 'Title a', body: 'Retirement: Detail a', route: '/action-center' },
    { title: 'Title b', body: 'Retirement: Detail b', route: '/action-center' },
  ])
})

test('a larger batch becomes one summary notification', () => {
  const alerts = Array.from({ length: MAX_SEPARATE_NOTIFICATIONS + 2 }, (_, i) => alert(String(i)))
  const shown = notificationsFor(alerts, 'Retirement')
  assert.equal(shown.length, 1)
  assert.equal(shown[0].title, `${alerts.length} new alerts in the Action Center`)
  assert.equal(shown[0].body, 'Retirement: Title 0 · Title 1 · Title 2 and 2 more')
  assert.equal(shown[0].route, '/action-center')
})

test('long text is shortened and whitespace collapsed', () => {
  const [shown] = notificationsFor([alert('a', 'warning', { title: 'T '.repeat(200), detail: 'line\n\nbreak' })], '')
  assert.equal(shown.title.length, 120)
  assert.ok(shown.title.endsWith('…'))
  assert.equal(shown.body, 'line break')
})

test('an alert with no detail still says where to look', () => {
  const [shown] = notificationsFor([alert('a', 'warning', { detail: '' })], '')
  assert.equal(shown.body, 'Open the Action Center to review it.')
})

test('nothing new means nothing to show', () => {
  assert.deepEqual(notificationsFor([], 'Retirement'), [])
})

// Which Action Center alerts become Windows desktop notifications.
//
// The app checks the Action Center for the selected portfolio now and then
// (components/DesktopNotifier.jsx). An alert is announced once, the first time
// it is seen. It is announced again only if it goes away for longer than
// RESURFACE_AFTER_MS and then comes back, so a condition that clears and
// returns is news again, while one that blinks out for a failed data refresh
// is not.
//
// The first check of a portfolio only records what is already there: those
// alerts are on the Action Center page, and announcing all of them at once on
// first launch, or after switching portfolios, would be noise.
//
// Pure functions only, so the rules can be tested without React or Electron.

export const NOTIFICATION_LEVELS = ['off', 'warnings', 'all']
export const DEFAULT_NOTIFICATION_LEVEL = 'warnings'
export const NOTIFICATION_LEVEL_KEY = 'desktopNotificationLevel'
export const NOTIFICATION_STATE_KEY = 'desktopNotificationState:v1'
export const NOTIFICATION_LEVEL_EVENT = 'desktop-notification-level-change'

export const RESURFACE_AFTER_MS = 3 * 24 * 60 * 60 * 1000
// More new alerts than this at once become one summary notification.
export const MAX_SEPARATE_NOTIFICATIONS = 3
// Keep the stored state bounded however many alerts a portfolio accumulates.
export const MAX_REMEMBERED_ALERTS = 500

const WARNING_PRIORITIES = new Set(['critical', 'warning'])
const ALL_PRIORITIES = new Set(['critical', 'warning', 'info'])

export function normalizeLevel(level) {
  return NOTIFICATION_LEVELS.includes(level) ? level : DEFAULT_NOTIFICATION_LEVEL
}

/** Whether an alert of this priority is announced at this setting. "success"
 * (the all-clear card) never is. */
export function priorityAllowed(priority, level) {
  const normalized = normalizeLevel(level)
  if (normalized === 'off') return false
  return (normalized === 'all' ? ALL_PRIORITIES : WARNING_PRIORITIES).has(priority)
}

/** The key one portfolio's or aggregate's alerts are remembered under. */
export function scopeKeyFor({ isAggregate, aggregateId, profileId }) {
  return isAggregate ? `a:${aggregateId}` : `p:${profileId}`
}

/**
 * Compare the Action Center's current alerts with what was seen before.
 *
 * @param {Array<{id: string, priority: string}>} items  Current alerts.
 * @param {Record<string, number> | undefined} seen
 *   Alert id -> last time it was seen (ms), for this portfolio. Undefined when
 *   the portfolio has never been checked.
 * @param {{level: string, now: number, quiet?: boolean}} options
 *   quiet: record without announcing (the user is already looking at the
 *   Action Center).
 * @returns {{announce: object[], seen: Record<string, number>}}
 */
export function planNotifications(items, seen, { level, now, quiet = false }) {
  const firstCheck = seen == null
  const previous = seen || {}
  const next = {}
  const announce = []

  for (const [id, lastSeen] of Object.entries(previous)) {
    if (Number.isFinite(lastSeen) && now - lastSeen <= RESURFACE_AFTER_MS) next[id] = lastSeen
  }

  for (const item of Array.isArray(items) ? items : []) {
    const id = item && typeof item.id === 'string' ? item.id : ''
    if (!id) continue
    const isNew = !(id in next)
    // Every alert is remembered, whatever the setting, so turning "all" on
    // later does not announce information alerts that have sat there for days.
    next[id] = now
    if (isNew && !firstCheck && !quiet && priorityAllowed(item.priority, level)) {
      announce.push(item)
    }
  }

  return { announce, seen: trimSeen(next) }
}

function trimSeen(seen) {
  const entries = Object.entries(seen)
  if (entries.length <= MAX_REMEMBERED_ALERTS) return seen
  entries.sort((a, b) => b[1] - a[1])
  return Object.fromEntries(entries.slice(0, MAX_REMEMBERED_ALERTS))
}

function clip(text, max) {
  const value = String(text ?? '').replace(/\s+/g, ' ').trim()
  return value.length > max ? `${value.slice(0, max - 1)}…` : value
}

/**
 * Turn newly found alerts into the notifications to show. A few alerts are
 * shown one by one; a larger batch becomes a single summary, so a big data
 * change does not bury the user's screen. Every notification opens the Action
 * Center, where the alert and its own link are.
 */
export function notificationsFor(alerts, portfolioName) {
  if (!alerts.length) return []
  const where = portfolioName ? `${portfolioName}: ` : ''
  if (alerts.length <= MAX_SEPARATE_NOTIFICATIONS) {
    return alerts.map(alert => ({
      title: clip(alert.title, 120),
      body: clip(`${where}${alert.detail || 'Open the Action Center to review it.'}`, 300),
      route: '/action-center',
    }))
  }
  const names = alerts.slice(0, MAX_SEPARATE_NOTIFICATIONS).map(alert => clip(alert.title, 60))
  const more = alerts.length - names.length
  return [{
    title: `${alerts.length} new alerts in the Action Center`,
    body: clip(`${where}${names.join(' · ')}${more ? ` and ${more} more` : ''}`, 300),
    route: '/action-center',
  }]
}

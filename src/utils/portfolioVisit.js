export const sections = {
  value: ['Portfolio value', '/holdings'],
  income: ['Est. annual income', '/distributions?tab=income-changes'],
  payouts: ['Payout announcements', '/div-calendar'],
  health: ['Distribution health', '/distributions?tab=health'],
  limits: ['Allocation limits', '/action-center'],
  options: ['Option expirations', '/option-trades'],
}

export const visitKey = selection => 'portfolio_visit_v1_' + selection

export function validReading(key, value) {
  if (key === 'value' || key === 'income') return Number.isFinite(value)
  return value != null && typeof value === 'object' && !Array.isArray(value) &&
    Object.values(value).every(row => row && typeof row === 'object' &&
      typeof (row.ticker ?? row.category) === 'string')
}

// Merge fresh sources independently. Unavailable sources keep their own last
// successful timestamp and never generate false removals.
export function saveReadings(previous, current, at) {
  const next = { ...previous }
  for (const key of Object.keys(sections)) {
    if (validReading(key, current[key])) next[key] = { at, data: current[key] }
  }
  return next
}

export function changesFor(key, before, now) {
  const changes = []
  for (const [id, row] of Object.entries(now)) {
    const old = Object.hasOwn(before, id) ? before[id] : null
    if (!old ||
        (key === 'health' && old.status !== row.status) ||
        (key === 'payouts' && old.amount !== row.amount) ||
        (key === 'limits' && (old.direction !== row.direction || old.target !== row.target)) ||
        (key === 'options' && (old.day !== row.day || old.ticker !== row.ticker))) {
      changes.push({ old, row })
    }
  }
  // A past declaration dropping off the calendar is not a cancellation.
  if (key === 'limits' || key === 'options') {
    for (const [id, old] of Object.entries(before)) {
      if (!Object.hasOwn(now, id)) changes.push({ old, row: null })
    }
  }
  return changes
}

// One session per Dashboard mount and resolved portfolio. Keep the starting
// point fixed even if prices refresh more than once during a visit.
export function startVisit(scope) {
  let previous = {}
  try {
    const saved = JSON.parse(localStorage.getItem(visitKey(scope)))
    for (const key of Object.keys(sections)) {
      if (Number.isFinite(saved?.[key]?.at) && validReading(key, saved[key].data)) previous[key] = saved[key]
    }
  } catch { /* No usable baseline. */ }
  const openedAt = Date.now()
  let latest = previous
  let current = {}
  return readings => {
    current = { ...current, ...readings }
    latest = saveReadings(latest, readings, openedAt)
    try {
      localStorage.setItem(visitKey(scope), JSON.stringify(latest))
      return { scope, previous, current }
    } catch {
      return { scope, previous, current, failed: true }
    }
  }
}

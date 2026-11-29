// Counts backend (/api) requests in flight, so one indicator can show the
// app is waiting whichever page, button or background refresh started the
// request (see components/PendingRequestsIndicator.jsx).

const listeners = new Set()
let pending = 0

function notify() {
  listeners.forEach((listener) => listener())
}

function requestUrl(input) {
  if (typeof input === 'string') return input
  if (input && typeof input.url === 'string') return input.url
  return String(input ?? '')
}

export function isBackendRequest(input) {
  return requestUrl(input).includes('/api/')
}

// Wrap a fetch so each backend request counts as pending until it settles,
// whether it succeeds, fails or is aborted.
export function wrapFetchForPending(originalFetch) {
  return function trackedFetch(input, init) {
    if (!isBackendRequest(input)) return originalFetch(input, init)
    pending += 1
    notify()
    let settled = false
    const settle = () => {
      if (settled) return
      settled = true
      pending -= 1
      notify()
    }
    let result
    try {
      result = originalFetch(input, init)
    } catch (error) {
      settle()
      throw error
    }
    return Promise.resolve(result).then(
      (response) => { settle(); return response },
      (error) => { settle(); throw error },
    )
  }
}

export function installPendingRequestTracking(target = globalThis) {
  if (!target?.fetch || target.fetch.__pendingTracked) return
  const tracked = wrapFetchForPending(target.fetch.bind(target))
  tracked.__pendingTracked = true
  target.fetch = tracked
}

export function subscribePendingRequests(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function pendingRequestCount() {
  return pending
}

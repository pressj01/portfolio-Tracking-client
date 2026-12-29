// Counts backend (/api) requests in flight, so one indicator can show the
// app is waiting whichever page, button or background refresh started the
// request (see components/PendingRequestsIndicator.jsx).

import { recordRequest } from './diagnosticLog.js'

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
export function wrapFetchForPending(originalFetch, onJson) {
  return function trackedFetch(input, init) {
    const url = requestUrl(input)
    if (!isBackendRequest(url)) return originalFetch(input, init)
    pending += 1
    notify()
    const signal = init?.signal === undefined ? input?.signal : init.signal
    // Measure to response headers (or rejection), without reading the body.
    const started = performance.now()
    let settled = false
    const settle = (status, error) => {
      if (settled) return
      settled = true
      recordRequest(url, performance.now() - started, status, error, signal)
      pending -= 1
      notify()
    }
    let result
    try {
      result = originalFetch(input, init)
    } catch (error) {
      settle(undefined, error)
      throw error
    }
    return Promise.resolve(result).then(
      (response) => {
        settle(response?.status)
        // Observe only JSON the caller already reads, without cloning large
        // responses or consuming downloads and streaming bodies.
        if (onJson && response?.ok && typeof response.json === 'function') {
          const read = response.json.bind(response)
          response.json = async () => {
            const data = await read()
            try { onJson(data) } catch { /* A display observer must not break a request. */ }
            return data
          }
        }
        return response
      },
      (error) => { settle(undefined, error); throw error },
    )
  }
}

export function installPendingRequestTracking(target = globalThis, onJson) {
  if (!target?.fetch || target.fetch.__pendingTracked) return
  const tracked = wrapFetchForPending(target.fetch.bind(target), onJson)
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

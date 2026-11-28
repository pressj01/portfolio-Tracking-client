import test from 'node:test'
import assert from 'node:assert/strict'

import {
  isBackendRequest,
  pendingRequestCount,
  subscribePendingRequests,
  wrapFetchForPending,
} from './pendingRequests.js'

function deferred() {
  let resolve, reject
  const promise = new Promise((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

test('only backend requests count', () => {
  assert.equal(isBackendRequest('/api/nav/backfill?aggregate_id=2'), true)
  assert.equal(isBackendRequest('http://127.0.0.1:5001/api/holdings'), true)
  assert.equal(isBackendRequest({ url: '/api/settings' }), true)
  assert.equal(isBackendRequest('/src/pages/Dashboard.jsx'), false)
})

test('a backend request is pending until it settles, success or failure', async () => {
  const calls = []
  const fetchImpl = (url) => {
    const pending = deferred()
    calls.push(pending)
    return pending.promise
  }
  const tracked = wrapFetchForPending(fetchImpl)
  let notified = 0
  const unsubscribe = subscribePendingRequests(() => { notified += 1 })
  const start = pendingRequestCount()

  const ok = tracked('/api/nav/backfill')
  const failed = tracked('/api/nav/repair')
  const asset = tracked('/assets/logo.svg')
  assert.equal(pendingRequestCount(), start + 2)

  calls[0].resolve('done')
  assert.equal(await ok, 'done')
  assert.equal(pendingRequestCount(), start + 1)

  calls[1].reject(new Error('offline'))
  await assert.rejects(failed, /offline/)
  assert.equal(pendingRequestCount(), start)

  calls[2].resolve('asset')
  assert.equal(await asset, 'asset')
  assert.equal(pendingRequestCount(), start)
  assert.equal(notified, 4)
  unsubscribe()
})

test('a fetch that throws before returning is not left pending', () => {
  const tracked = wrapFetchForPending(() => { throw new TypeError('bad url') })
  const start = pendingRequestCount()
  assert.throws(() => tracked('/api/oops'), /bad url/)
  assert.equal(pendingRequestCount(), start)
})

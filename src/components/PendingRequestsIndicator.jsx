import React, { useEffect, useState, useSyncExternalStore } from 'react'
import { pendingRequestCount, subscribePendingRequests } from '../utils/pendingRequests'

// Shown only once a request has been pending this long, so quick requests
// and background polls do not flicker it on and off.
const SHOW_AFTER_MS = 400

// A spinner in the window's bottom-right corner while the backend is working
// on anything: a page loading its data, a button's action, a background
// refresh. The nav bar's end runs off-screen below about 1,500px, so the
// corner is the one place visible at every width.
export default function PendingRequestsIndicator() {
  const count = useSyncExternalStore(subscribePendingRequests, pendingRequestCount)
  const busy = count > 0
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    if (!busy) return undefined
    const timer = setTimeout(() => setVisible(true), SHOW_AFTER_MS)
    return () => {
      clearTimeout(timer)
      setVisible(false)
    }
  }, [busy])

  if (!visible) return null
  return (
    <div
      className="pending-requests"
      role="status"
      aria-live="polite"
      data-busy-label-off=""
      title={`Waiting for ${count} request${count === 1 ? '' : 's'} to finish`}
    >
      <span className="spinner-inline" aria-hidden="true" />
      Working…
    </div>
  )
}

// Helpers for the Specific Lots picker on a SELL transaction.
// lotAlloc maps buy_txn_id -> the shares-to-sell text typed for that lot.

const EPSILON = 0.000001

export const lotAllocTotal = (alloc) =>
  Object.values(alloc || {}).reduce((sum, value) => sum + (parseFloat(value) || 0), 0)

// True when the amount entered for a lot is the lot's whole remaining share count.
export const isWholeLot = (value, sharesRemaining) => {
  const entered = parseFloat(value)
  const available = parseFloat(sharesRemaining)
  if (!Number.isFinite(entered) || !Number.isFinite(available) || available <= 0) return false
  return Math.abs(entered - available) <= EPSILON
}

// Check or uncheck "sell the whole lot". Checking fills in the lot's remaining
// shares and remembers what was typed before; unchecking puts that back (or
// clears the lot when nothing was typed). Returns the new alloc and saved maps.
export const toggleWholeLot = ({ alloc, saved, lotId, sharesRemaining, checked }) => {
  const key = String(lotId)
  const nextAlloc = { ...(alloc || {}) }
  const nextSaved = { ...(saved || {}) }
  if (checked) {
    nextSaved[key] = nextAlloc[key] || ''
    nextAlloc[key] = String(sharesRemaining)
  } else {
    const previous = nextSaved[key]
    delete nextSaved[key]
    if (previous && !isWholeLot(previous, sharesRemaining)) nextAlloc[key] = previous
    else delete nextAlloc[key]
  }
  return { alloc: nextAlloc, saved: nextSaved }
}

// Tickers the user has switched off on the Distributions page. The history
// payload's per-ticker rows are filtered; its pre-aggregated totals (previous
// December, past 30 days, yearly) have each excluded ticker's share taken out
// using the backend's `by_ticker` breakdown.

const tickerKey = value => String(value || '').trim().toUpperCase()
const cents = value => Math.round(value * 100) / 100 || 0

export const exclusionStorageKey = (profileQueryString, builderId) =>
  `distributions.excludedTickers:${builderId ? `model:${builderId}` : profileQueryString || 'default'}`

export function readExcluded(key) {
  try {
    const list = JSON.parse(localStorage.getItem(key) || '[]')
    return Array.isArray(list) ? [...new Set(list.map(tickerKey).filter(Boolean))].sort() : []
  } catch { return [] }
}

export function saveExcluded(key, list) {
  try { localStorage.setItem(key, JSON.stringify(list)) } catch { /* storage may be unavailable */ }
}

export function toggleExcluded(list, ticker) {
  const key = tickerKey(ticker)
  return list.includes(key) ? list.filter(t => t !== key) : [...list, key].sort()
}

// Every ticker that pays (or paid) income here, for the exclusion picker;
// with allHoldings, every held ticker (the Analyzer can show non-payers).
export function exclusionCandidates(history, holdings, excluded = [], { allHoldings = false } = {}) {
  const out = new Set(excluded.map(tickerKey))
  for (const row of history?.rows || []) if (row.ticker) out.add(tickerKey(row.ticker))
  for (const h of holdings || []) {
    if (Number(h.quantity) > 0 && (allHoldings || Number(h.div) > 0 || Number(h.estim_payment_per_year) > 0)) out.add(tickerKey(h.ticker))
  }
  return [...out].filter(Boolean).sort()
}

// Tickers with payment records (this year's rows or any year's totals) that no
// account holds any more.
export function soldTickers(history, heldTickers) {
  const all = [...(history?.rows || []).map(r => r.ticker), ...Object.keys(history?.by_ticker || {})]
  return new Set(all.map(tickerKey).filter(t => t && !heldTickers.has(t)))
}

export function excludeHoldings(holdings, excluded) {
  if (!excluded?.length) return holdings
  const skip = new Set(excluded.map(tickerKey))
  return (holdings || []).filter(h => !skip.has(tickerKey(h.ticker)))
}

function subtract(total, parts, field) {
  if (total == null) return total
  const removed = parts.reduce((s, p) => s + (Number(p?.[field]) || 0), 0)
  return removed ? cents(total - removed) : total
}

export function excludeFromHistory(history, excluded) {
  if (!history || !excluded?.length) return history
  const skip = new Set(excluded.map(tickerKey))
  const breakdown = history.by_ticker
  const rows = (history.rows || []).filter(r => !skip.has(tickerKey(r.ticker)))
  const removed = rows.length !== (history.rows || []).length
  // A backend without the breakdown cannot separate the aggregates: leave them
  // out rather than show totals that still include the excluded tickers.
  if (!breakdown) {
    return { ...history, rows, aggregatesUnadjusted: true, previous_december: { actual: null, estimated: null } }
  }
  const parts = [...skip].map(t => breakdown[t]).filter(Boolean)
  if (!parts.length && !removed) return history
  const pair = (totals, key) => totals && {
    actual: subtract(totals.actual, parts.map(p => p[key]), 'actual'),
    estimated: subtract(totals.estimated, parts.map(p => p[key]), 'estimated'),
  }
  const yearly = (history.yearly || []).map(row => {
    const yearParts = parts.map(p => p.yearly?.[String(row.year)]).filter(Boolean)
    if (!yearParts.length) return row
    const gains = yearParts.filter(p => p.realized_gain != null)
    return { ...row,
      actual: subtract(row.actual, yearParts, 'actual'),
      estimated: subtract(row.estimated, yearParts, 'estimated'),
      realized_gain: gains.length ? subtract(row.realized_gain, gains, 'realized_gain') : row.realized_gain }
  })
  return { ...history, rows, yearly,
    previous_december: pair(history.previous_december, 'previous_december'),
    past_30_days: pair(history.past_30_days, 'past_30_days') }
}

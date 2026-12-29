// Record only approved categories, never raw paths, parameters, or error messages.
const areas = new Set(`
  account-activity account-alpha accumulation-compare action-center aggregates alpha-vantage
  analytics assistant backups builder buy-sell-signals cash-flow categories cef closed-cef
  commodity-history consolidation correlation cusip-holdings data data-health decisions
  distribution-compare distribution-health div-calendar diversification dividend-analysis
  dividend-calc dividend-compare dividend-history dividend-ledger dividends drip-contribution-settings
  drip-matrix drip-redirects drip-score drip-settings earnings-calendar etf etf-evaluate etf-funds
  etf-overlap etf-providers etf-screen etf-type-overrides exchange-rates export financial-news
  fred fundamentals gains-losses general-scanner growth growth-2 health holdings import income
  income-concentration income-summary income-trend iv-rank license live-quotes lookup macro
  macro-history market-feed market-snapshot menu-order monthly-report nav nav-assessment
  nav-erosion nav-erosion-portfolio option-income option-trades options owner payouts performance
  pis portfolio-coverage portfolio-distributions portfolio-summary portfolio-tester portfolio-value
  profiles rebalance records-check refresh reinvestment-actual-pct reinvestment-impact
  repair-dividends-from-transactions repair-dividends-preview saved-comparisons scanner
  sector-exposure security-research settings single-stock-etfs sp500-performance stock-checklist
  stock-evaluate stock-valuation stress-test subcategories symbol-map sync-drip-to-owner tax-loss
  tax-report template terms_of_use ticker-research ticker-return ticker-return-1y ticker-tape
  time-machine total-return trade-preview transaction-accounts transactions watchlist watchlists what-if
`.trim().split(/\s+/))
const requests = []

function result(status, error, signal) {
  if (Number.isInteger(status) && status >= 100 && status <= 599) {
    const details = status >= 500 ? 'Server error' : status === 429 ? 'Request limit reached'
      : status >= 400 ? 'Request rejected' : undefined
    return { outcome: status, details }
  }
  const aborted = error?.name === 'AbortError'
  const signaled = signal?.aborted && (aborted || error === signal.reason)
  if (error?.name === 'TimeoutError' || (signaled && signal.reason?.name === 'TimeoutError')) {
    return { outcome: 'timeout', details: 'Request exceeded its time limit' }
  }
  if (signaled) return { outcome: 'cancelled', details: 'Cancelled by the app' }
  if (aborted) return { outcome: 'interrupted', details: 'Unexpected abort without a cancellation signal' }
  return { outcome: 'network error', details: 'No HTTP response received' }
}

export function recordRequest(url, duration, status, error, signal) {
  const area = url.split(/[?#]/, 1)[0].match(/\/api\/([^/?#]+)/)?.[1]
  requests.push({
    at: new Date().toISOString(),
    area: areas.has(area) ? area : 'Unclassified API request',
    duration_ms: Math.max(0, Math.round(duration)),
    ...result(status, error, signal),
  })
  if (requests.length > 100) requests.shift()
}

export function requestLog() {
  return requests.map(row => ({ ...row }))
}

// Never retain URLs, headers, request bodies, exception messages or responses.
// Classify at collection time so private data cannot survive in the log.
const areas = new Set([
  'data-health', 'refresh', 'import', 'holdings', 'portfolio-value', 'portfolio-summary',
  'income-summary', 'income-trend', 'div-calendar', 'dividends', 'transactions',
  'profiles', 'nav', 'backups', 'settings', 'cash-flow', 'account-alpha', 'health',
])
const requests = []

export function recordRequest(url, status) {
  const area = url.split(/[?#]/, 1)[0].match(/\/api\/([^/?#]+)/)?.[1]
  requests.push({
    at: new Date().toISOString(),
    area: areas.has(area) ? area : 'other',
    outcome: Number.isInteger(status) && status >= 100 && status <= 599 ? status
      : status === 'aborted' ? 'aborted' : 'network error',
  })
  if (requests.length > 100) requests.shift()
}

export function requestLog() {
  return requests.map(row => ({ ...row }))
}

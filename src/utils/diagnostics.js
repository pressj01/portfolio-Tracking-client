// Build a new report from known fields. Health notes, provider messages,
// issue values, file paths and even the headline can contain private data.
import { requestLog } from './diagnosticLog.js'

const labels = new Set([
  'Tiingo', 'Yahoo Finance', 'FRED', 'Alpha Vantage',
  'Index and sector quotes', 'Futures and monthly history', 'Business and policy headlines',
  'Fear & Greed Index', 'Option chains', 'Macro conditions', 'Regime quadrants',
  'Risk consensus models', 'S&P 500 members', 'Macro pulse', 'Orca rule inputs',
  'VIX indexes and SPX skew', 'Breadth', 'Futures positioning', 'Liquidity',
  'Put/call ratios', 'Fundamentals', 'Daily breadth log',
  "Breadth history rebuilt from today's members", 'Daily SPX skew log',
  'CBOE put/call history', 'Daily IV rank log', 'Fundamentals saved for the day',
])
const reasons = new Set([
  'Not checked yet', 'Dividends unverified', 'No new price', 'Price changed since refresh',
  'Invalid quote date', 'Checked before the close', 'Price over 4 days old',
])
const desktopEvents = new Set([
  'backend starting', 'backend ready', 'backend start failed', 'backend exited',
  'backend exception', 'database error', 'update failed', 'notification failed',
])

function status(value) {
  return ['green', 'amber', 'grey'].includes(value) ? value : 'unknown'
}

function date(value) {
  return typeof value === 'string' && /^\d{4}-\d\d-\d\d(?: \d\d:\d\d)?$/.test(value) ? value : undefined
}

function check(row) {
  const name = row.name?.split(' · ')[0]
  return {
    check: labels.has(name) ? name : 'other',
    status: status(row.status),
    updated: date(row.updated ?? row.latest),
    data_through: date(row.data_through),
  }
}

function portfolioCheck(row) {
  const issues = Object.entries(row.issues || {}).map(([reason, tickers]) => ({
    reason: reasons.has(reason) ? reason
      : /^Behind the \d{4}-\d\d-\d\d session$/.test(reason) ? 'Behind latest session' : 'other',
    affected: Array.isArray(tickers) ? tickers.length : 0,
  }))
  return {
    check: row.came_from === 'Broker import' ? 'broker positions' : 'prices and dividends',
    status: status(row.status),
    updated: date(row.updated),
    time: typeof row.updated_time === 'string' && /^\d\d:\d\d$/.test(row.updated_time) ? row.updated_time : undefined,
    data_through: date(row.data_through),
    issues,
  }
}

function yahooTotals(activity) {
  if (!Array.isArray(activity?.rows)) return undefined
  const totals = { attempts: 0, throttled: 0, blocked: 0 }
  for (const row of activity.rows) {
    for (const key of Object.keys(totals)) {
      if (Number.isSafeInteger(row[key]) && row[key] >= 0) totals[key] += row[key]
    }
  }
  return totals
}

export function diagnostics(version, data, desktop) {
  return {
    app_version: version,
    generated_at: new Date().toISOString(),
    desktop_log: Array.isArray(desktop) ? desktop.slice(-50)
      .filter(row => desktopEvents.has(row?.event) && typeof row.at === 'string'
        && /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$/.test(row.at))
      .map(({ at, event }) => ({ at, event })) : null,
    request_log: requestLog(),
    data_health: data ? {
      checked_at: date(data.checked_at),
      status: status(data.headline?.status),
      portfolio: (data.portfolio ?? data.timestamps ?? []).map(portfolioCheck),
      providers: data.connections.map(check),
      yahoo_requests: yahooTotals(data.yahoo_activity),
      markets: (data.markets ?? []).map(check),
      sources: data.sources.map(check),
      history: data.records.map(check),
      backup: { status: status(data.backup?.status), latest: date(data.backup?.latest) },
    } : { status: 'unavailable' },
  }
}

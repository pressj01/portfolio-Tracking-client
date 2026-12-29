// Build a new report from known fields. Health notes, provider messages,
// issue values, file paths and even the headline can contain private data.
import { tableToDelimited } from './chartMetrics.js'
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

// Only flatten the filtered report. Never read raw health rows or log messages here.
export function diagnosticsCsv(report) {
  const health = report.data_health
  const columns = ['Section', 'Check or event', 'Status or value', 'Timestamp', 'Data through', 'Issue', 'Affected count']
  const rows = []
  function add(section, item, value, timestamp, through, issue, affected) {
    rows.push([section, item, value, timestamp, through, issue, affected])
  }

  add('Report', 'App version', report.app_version)
  add('Report', 'Generated', null, report.generated_at)
  add('Data health', 'Overall', health.status, health.checked_at)
  for (const [index, row] of (health.portfolio ?? []).entries()) {
    const timestamp = [row.updated, row.time].filter(Boolean).join(' ')
    // Keep multiple warnings tied to one anonymous check when sorting in Excel.
    const item = `Check ${index + 1} · ${row.check}`
    for (const issue of row.issues.length ? row.issues : [{}]) {
      add('Portfolio', item, row.status, timestamp, row.data_through, issue.reason, issue.affected)
    }
  }
  for (const [section, checks] of [
    ['Providers', health.providers], ['Markets', health.markets],
    ['Sources', health.sources], ['History', health.history],
  ]) {
    for (const row of checks ?? []) add(section, row.check, row.status, row.updated, row.data_through)
  }
  if (health.backup) add('Backup', 'Latest backup', health.backup.status, health.backup.latest)
  if (health.yahoo_requests) {
    for (const metric of ['attempts', 'throttled', 'blocked']) {
      add('Yahoo requests', metric, health.yahoo_requests[metric])
    }
  }
  if (!report.desktop_log?.length) {
    add('Desktop log', 'Events', report.desktop_log ? 'No events' : 'Unavailable')
  }
  for (const row of report.desktop_log ?? []) add('Desktop log', row.event, null, row.at)
  for (const row of report.request_log) add('Request log', row.area, row.outcome, row.at)

  // Excel detects UTF-8 from the BOM. Keep formula-like strings as literal text.
  const literal = value => typeof value === 'string' && /^\s*[=+@-]/.test(value) ? "'" + value : value
  return '\uFEFF' + tableToDelimited({ columns, rows: rows.map(row => row.map(literal)) })
}

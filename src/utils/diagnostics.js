// Build a new report from known fields. Health notes, provider messages,
// issue values, file paths and even the headline can contain private data.
import { tableToDelimited } from './chartMetrics.js'
import { requestLog } from './diagnosticLog.js'

const labels = new Set([
  'Real GDP and contributions', 'GDPNow', 'Household spending, income and saving',
  'Nonfarm payrolls', 'Initial and continuing jobless claims', 'Housing permits and starts',
  '30-year mortgage rate', 'Headline CPI, shelter, food and energy',
  'CPI excluding food, shelter and energy', 'Bank lending standards and credit card delinquencies',
  'U.S. recession dates',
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
  'backend restarting', 'backend restart failed',
])

function status(value) {
  return ['green', 'amber', 'grey'].includes(value) ? value : 'unknown'
}

// The desktop backend reports local wall times. Convert them using the offset
// for that date. A trading day without a time is a calendar date, not midnight.
function date(value, time) {
  if (typeof value !== 'string') return undefined
  if (/^\d{4}-\d\d-\d\d$/.test(value)) {
    if (typeof time !== 'string' || !/^\d\d:\d\d$/.test(time)) return value
    value += ' ' + time
  }
  if (!/^\d{4}-\d\d-\d\d \d\d:\d\d$/.test(value)) return undefined
  const local = new Date(value.replace(' ', 'T'))
  return Number.isNaN(local.getTime()) ? undefined : local.toISOString()
}

// Match known health messages only to select fixed descriptions. Never copy
// notes, account labels, provider errors or fragments of them into the report.
function details(row, section, name) {
  if (row.status === 'grey') {
    if (section === 'Provider') return 'Optional provider inactive or not yet used'
    return section === 'History' ? 'No entries saved' : 'Not loaded this session'
  }
  if (row.status !== 'amber') return undefined
  if (section === 'Provider') {
    if (row.text === 'Could not read provider status') return 'Provider status unavailable'
    if (name === 'Tiingo') {
      if (/^paused \d+ min after /.test(row.text)) return 'Tiingo paused after an error. Yahoo is filling in.'
      if (/^\d+ of \d+ requests worked this session$/.test(row.text)) return 'Tiingo key not validated. Check Settings.'
    }
    if (name === 'Yahoo Finance') return 'Yahoo is temporarily throttling requests'
    if (name === 'FRED') return 'FRED key missing or not validated. Check Settings.'
    if (name === 'Alpha Vantage') return 'Daily request limit reached'
    return 'Provider reported a problem. Check provider status.'
  }
  if (section === 'History') return 'History is behind the last completed trading session'
  if (section === 'Portfolio') {
    if (name === 'broker positions') return 'Reimport positions to update reinvested shares'
    return row.came_from === 'Refresh log' ? 'Only refresh times could be checked'
      : 'One or more price or dividend checks failed'
  }
  const notes = typeof row.notes === 'string' ? row.notes : ''
  if (/^data is \d+ days old/.test(notes)) return 'Data is older than the expected update interval'
  if (notes.startsWith('No date available')) return 'Missing date prevents a freshness check'
  if (notes.startsWith('Could not read this source')) return 'Source status unavailable'
  if (notes.startsWith('no FRED key')) return 'FRED data unavailable. Check Settings.'
  if (notes.startsWith('Last Macro History fetch failed')) return 'One or more economic series failed to load'
  if (notes.startsWith('Showing saved quotes')) return 'Using saved quotes after a feed problem'
  if (notes.startsWith('Behind the latest') || notes.startsWith('S&P 500 quote behind')) return 'Behind the latest trading session'
  if (notes.startsWith('SPX option chain')) return 'SPX option chain missing'
  if (notes.includes('member prices')) return 'Some index member prices are missing'
  return 'Latest feed check failed or returned incomplete data'
}

function check(row, section) {
  const label = row.name?.split(' · ')[0]
  const name = labels.has(label) ? label
    : section === 'Provider' && row.name?.endsWith(' · backup options data') ? 'Backup options provider'
      : `${section} check`
  return {
    check: name,
    status: status(row.status),
    details: details(row, section, name),
    updated: date(row.updated ?? row.latest, row.updated_time),
    data_through: date(row.data_through),
  }
}

function portfolioCheck(row) {
  const issues = Object.entries(row.issues || {}).map(([reason, tickers]) => ({
    reason: reasons.has(reason) ? reason
      : /^Behind the \d{4}-\d\d-\d\d session$/.test(reason) ? 'Behind latest session' : 'Unclassified portfolio issue',
    affected: Array.isArray(tickers) ? tickers.length : 0,
  }))
  const name = row.came_from === 'Broker import' ? 'broker positions' : 'prices and dividends'
  return {
    check: name,
    details: details(row, 'Portfolio', name),
    status: status(row.status),
    updated: date(row.updated, row.updated_time),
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

function healthSummary(data) {
  if (data.headline?.status !== 'amber') return undefined
  const groups = [
    ['portfolio', data.portfolio ?? data.timestamps], ['providers', data.connections],
    ['markets', data.markets], ['sources', data.sources], ['history', data.records],
  ]
  const warnings = groups.flatMap(([label, rows]) => {
    const count = rows?.filter(row => row.status === 'amber').length
    return count ? [`${label} (${count})`] : []
  })
  return 'Needs attention in ' + (warnings.join(' / ') || 'health checks')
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
      details: healthSummary(data),
      checked_at: date(data.checked_at),
      status: status(data.headline?.status),
      portfolio: (data.portfolio ?? data.timestamps ?? []).map(portfolioCheck),
      providers: data.connections.map(row => check(row, 'Provider')),
      yahoo_requests: yahooTotals(data.yahoo_activity),
      markets: (data.markets ?? []).map(row => check(row, 'Market')),
      sources: data.sources.map(row => check(row, 'Source')),
      history: data.records.map(row => check(row, 'History')),
      backup: {
        status: status(data.backup?.status), latest: date(data.backup?.latest),
        details: data.backup?.status === 'amber'
          ? (data.backup.latest ? 'Latest backup is over 30 days old' : 'No database backups found') : undefined,
      },
    } : { status: 'unavailable', details: 'Health check could not be completed' },
  }
}

// Only flatten the filtered report. Never read raw health rows or log messages here.
export function diagnosticsCsv(report) {
  const health = report.data_health
  const columns = ['Section', 'Check or event', 'Status or value', 'Timestamp (UTC)', 'Data through', 'Issue', 'Affected count', 'Details', 'Duration (ms)']
  const rows = []
  function add(section, item, value, timestamp, row = {}, issue = {}) {
    rows.push([section, item, value, timestamp, row.data_through, issue.reason, issue.affected,
      row.details, row.duration_ms])
  }

  add('Report', 'App version', report.app_version)
  add('Report', 'Generated', null, report.generated_at)
  add('Data health', 'Overall', health.status, health.checked_at, health)
  for (const [index, row] of (health.portfolio ?? []).entries()) {
    // Keep multiple warnings tied to one anonymous check when sorting in Excel.
    const item = `Check ${index + 1} · ${row.check}`
    for (const issue of row.issues.length ? row.issues : [{}]) {
      add('Portfolio', item, row.status, row.updated, row, issue)
    }
  }
  for (const [section, checks] of [
    ['Providers', health.providers], ['Markets', health.markets],
    ['Sources', health.sources], ['History', health.history],
  ]) {
    for (const row of checks ?? []) add(section, row.check, row.status, row.updated, row)
  }
  if (health.backup) add('Backup', 'Latest backup', health.backup.status, health.backup.latest, health.backup)
  if (health.yahoo_requests) {
    for (const metric of ['attempts', 'throttled', 'blocked']) {
      add('Yahoo requests', metric, health.yahoo_requests[metric])
    }
  }
  if (!report.desktop_log?.length) {
    add('Desktop log', 'Events', report.desktop_log ? 'No events' : 'Unavailable')
  }
  for (const row of report.desktop_log ?? []) add('Desktop log', row.event, null, row.at)
  for (const row of report.request_log) add('Request log', row.area, row.outcome, row.at, row)

  // Excel detects UTF-8 from the BOM. Keep formula-like strings as literal text.
  const literal = value => typeof value === 'string' && /^\s*[=+@-]/.test(value) ? "'" + value : value
  return '\uFEFF' + tableToDelimited({ columns, rows: rows.map(row => row.map(literal)) })
}

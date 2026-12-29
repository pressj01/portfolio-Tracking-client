// Amounts stay in cents until display. Score the net difference within a
// period, then use absolute errors across periods so misses cannot cancel.
function totals(rows, complete) {
  const sum = key => rows.reduce((total, row) =>
    total + row[key].reduce((n, [, cents]) => n + cents, 0), 0)
  const forecast = rows[0]?.scheduled
    ? rows.reduce((n, row) => n + row.estimate, 0)
    : rows[0]?.inputs ? Math.round(sum('inputs') / rows[0].inputs.length) : sum('expected')
  const actual = sum('received')
  const difference = complete ? actual - forecast : null
  const error = complete && forecast > 0 ? difference / forecast * 100 : null
  return { forecast, actual, difference, error, accuracy: error == null ? null : Math.max(0, 100 - Math.abs(error)) }
}

export function periods(months) {
  return months.map(m => ({ ...m, ...periodTotals(m, m.rows) }))
}

function periodTotals(month, rows) {
  const result = totals(rows, month.status === 'complete' || month.status === 'historical')
  // Months with missing income records arrive as incomplete, never estimated.
  if (month.status === 'untracked' || (month.status === 'incomplete' && !month.captured)) result.forecast = null
  return { ...result, ...trailingTotals(month, rows) }
}

// Trailing-rate is a full-month run-rate, so a partial window cannot score it.
function trailingTotals(month, rows) {
  if (!month.trailing_captured) {
    return { trailing: null, trailingDifference: null, trailingError: null, trailingAccuracy: null }
  }
  const trailing = rows.reduce((total, row) => total + (row.trailing || 0), 0)
  const complete = month.status === 'complete' && !month.partial
  const actual = rows.reduce((total, row) =>
    total + row.received.reduce((n, [, cents]) => n + cents, 0), 0)
  const trailingDifference = complete ? actual - trailing : null
  const trailingError = complete && trailing > 0 ? trailingDifference / trailing * 100 : null
  return {
    trailing, trailingDifference, trailingError,
    trailingAccuracy: trailingError == null ? null : Math.max(0, 100 - Math.abs(trailingError)),
  }
}

export const MAX_LOOKBACK = 12
export const DEFAULT_LOOKBACK = 3
const MIN_COMPARISONS = 3

export function lookbackMonths(value) {
  const n = Number(value)
  return Number.isInteger(n) && n >= 1 && n <= MAX_LOOKBACK ? n : DEFAULT_LOOKBACK
}

// Navigation is independent of the dates on which a forecast was saved.
// Include quiet months and whole calendar years, even before tracking began.
export function calendarMonths(records, today, lookback = DEFAULT_LOOKBACK, estimator = null) {
  const limit = lookbackMonths(lookback)
  const known = new Map(records.map(m => [m.month, m]))
  const years = [today, ...known.keys()].map(d => Number(d.slice(0, 4)))
  const first = Math.min(...years)
  const months = []
  for (let y = Math.max(...years); y >= first; y--) {
    for (let i = 12; i >= 1; i--) {
      const month = y + '-' + String(i).padStart(2, '0')
      months.push(known.get(month) || {
        month, start: month + '-01', end: new Date(Date.UTC(y, i, 0)).toISOString().slice(0, 10),
        status: 'untracked', rows: [], captured: null,
      })
    }
  }
  return periods(months.map((month, index) => {
    if (month.status !== 'untracked' || month.end >= today || !month.rows.length) return month
    const prior = []
    for (const previous of months.slice(index + 1, index + 1 + limit)) {
      // Stop at a hole in the ledger. Never fill a quiet month with a
      // payment from an older month or use a partial period as a full one.
      if (previous.partial || previous.status === 'incomplete' || !previous.rows.some(r => r.received.length)) break
      prior.push(previous)
    }
    if (!prior.length) return month
    return historicalEstimate(month, prior, estimator)
  }))
}

// A retrospective comparison, computed only from earlier receipts. A fund
// that paid in just one of three months contributes a third of that amount.
// Retain sold holdings and unexpected new payments on opposite sides.
function historicalEstimate(month, prior, estimator) {
  const basis = prior.map(m => m.month)
  const projected = estimator?.(month.start, prior.length)
  const byTicker = new Map()
  for (const earlier of prior) {
    for (const { ticker, provider, received } of earlier.rows) {
      if (!received.length) continue
      if (!byTicker.has(ticker)) byTicker.set(ticker, { ticker, provider, received: [], trades: [], amounts: {} })
      byTicker.get(ticker).amounts[earlier.month] = received.reduce((sum, [, cents]) => sum + cents, 0)
    }
  }
  for (const row of month.rows) {
    if (!byTicker.has(row.ticker)) byTicker.set(row.ticker, { ...row, amounts: {} })
    else byTicker.get(row.ticker).received = row.received
  }
  for (const [ticker, item] of projected || []) {
    if (!byTicker.has(ticker)) byTicker.set(ticker, { ticker, provider: item.provider, received: [], trades: [], amounts: {} })
  }
  const rows = [...byTicker.values()].map(({ amounts, ...row }) => {
    const inputs = basis.map(key => [key, amounts[key] || 0])
    const mean = inputs.reduce((sum, [, cents]) => sum + cents, 0) / basis.length
    if (projected) {
      const scheduled = projected.get(row.ticker) || { type: 'No previous payment', estimate: 0 }
      return { ...row, inputs, scheduled, estimate: scheduled.estimate }
    }
    return { ...row, inputs, estimate: mean }
  })
  if (!projected && !rows.some(r => r.estimate > 0)) return month
  return { ...month, rows, basis, status: 'historical' }
}

// Combine same-day deposits from different accounts. Avoid guessing which
// weekly payment moved when more than one date could be the match.
export function paymentComparison(row) {
  const dates = entries => [...new Set(entries.map(([date]) => date))]
  const planned = dates(row.expected)
  const paid = dates(row.received)
  if (!planned.length) return 'No payment forecast for this ticker.'
  if (!paid.length) return 'No payment recorded in this period.'
  if (planned.length !== 1 || paid.length !== 1) return null
  const days = (Date.parse(paid[0]) - Date.parse(planned[0])) / 86400000
  const timing = days === 0 ? 'On the forecast date' :
    Math.abs(days) + (Math.abs(days) === 1 ? ' day ' : ' days ') + (days > 0 ? 'later' : 'earlier')
  const { difference } = totals([row], true)
  const amount = difference === 0 ? 'same amount' : difference < 0 ? 'lower amount' : 'higher amount'
  return timing + ' · ' + amount
}

export function trackRecord(months, historical = false, method = 'calendar') {
  const scored = method === 'trailing'
    ? months.filter(m => !m.partial && m.trailingAccuracy != null)
    : months.filter(m => !m.partial && m.accuracy != null && (m.status === 'historical') === historical)
  if (!scored.length) return null
  const errors = scored.map(m => method === 'trailing' ? m.trailingError : m.error)
  return {
    count: scored.length, low: Math.min(...errors), high: Math.max(...errors),
    ...errorStats(scored.map(m => method === 'trailing'
      ? { forecast: m.trailing, difference: m.trailingDifference } : m)),
  }
}

// Score only months where both saved methods can be compared with the same receipts.
export function methodComparison(months) {
  const both = months.filter(m => !m.partial && m.accuracy != null && m.trailingAccuracy != null)
  if (!both.length) return null
  let calendarCloser = 0, trailingCloser = 0, ties = 0
  for (const month of both) {
    const calendar = Math.abs(month.difference)
    const trailing = Math.abs(month.trailingDifference)
    if (calendar < trailing) calendarCloser++
    else if (trailing < calendar) trailingCloser++
    else ties++
  }
  return {
    count: both.length, calendarCloser, trailingCloser, ties,
    calendar: errorStats(both),
    trailing: errorStats(both.map(m => ({ forecast: m.trailing, difference: m.trailingDifference }))),
  }
}

function errorStats(scored) {
  const absolute = scored.reduce((n, m) => n + Math.abs(m.difference), 0)
  const forecast = scored.reduce((n, m) => n + m.forecast, 0)
  return { accuracy: Math.max(0, 100 - absolute / forecast * 100), meanError: absolute / scored.length }
}

// calendarMonths supplies every calendar month in descending order. Use only
// receipts, so changing the displayed lookback never changes the test sample.
export function compareLookbacks(months, estimator = null) {
  const usable = m => !m.partial && m.actual > 0 && ['historical', 'untracked', 'complete'].includes(m.status)
  const tests = []
  for (const [i, target] of months.entries()) {
    if (!usable(target)) continue
    const forecasts = []
    let total = 0
    for (const prior of months.slice(i + 1, i + 1 + MAX_LOOKBACK)) {
      if (!usable(prior)) break
      total += prior.actual
      forecasts.push(Math.round(total / (forecasts.length + 1)))
    }
    if (forecasts.length >= 2) tests.push({ target, forecasts })
  }
  if (tests.length < MIN_COMPARISONS) return null
  // The longest window with at least three test months sets eligibility for
  // every candidate. Never let a shorter window compete on extra observations.
  const limit = tests.map(t => t.forecasts.length).sort((a, b) => b - a)[MIN_COMPARISONS - 1]
  const sample = tests.filter(t => t.forecasts.length >= limit).slice(0, 12)
  const scores = Array.from({ length: limit }, (_, i) => {
    const plain = sample.map(({ target, forecasts }) => ({
      forecast: forecasts[i], difference: target.actual - forecasts[i],
    }))
    if (!estimator) return { length: i + 1, ...errorStats(plain) }
    const adjusted = sample.map(({ target }) => {
      let forecast = 0
      for (const row of estimator(target.start, i + 1).values()) forecast += row.estimate
      return { forecast, difference: target.actual - forecast }
    })
    return { length: i + 1, ...errorStats(adjusted), plain: errorStats(plain) }
  }).sort((a, b) => b.accuracy - a.accuracy || a.meanError - b.meanError || a.length - b.length)
  return { scores, sample: sample.map(t => t.target) }
}

export function breakdown(months, selected, byProvider) {
  const records = new Map()
  for (const month of months) {
    const comparison = selected.status === 'historical' ? 'historical' : 'complete'
    if (month !== selected && (month.partial || month.status !== comparison)) continue
    const groups = new Map()
    for (const row of month.rows) {
      const name = byProvider ? row.provider || 'Unmapped' : row.ticker
      if (!groups.has(name)) groups.set(name, [])
      groups.get(name).push(row)
    }
    for (const [name, rows] of groups) {
      if (!records.has(name)) records.set(name, { name, over: 0, count: 0 })
      const item = records.get(name)
      const result = periodTotals(month, rows)
      if (month === selected) Object.assign(item, result, { rows })
      if (!month.partial && result.accuracy != null) {
        item.count++
        if (result.difference < 0) item.over++
      }
      if (!month.partial && result.trailingAccuracy != null) {
        item.trailingCount = (item.trailingCount || 0) + 1
        if (result.trailingDifference < 0) item.trailingOver = (item.trailingOver || 0) + 1
      }
    }
  }
  return [...records.values()].filter(r => r.rows).sort((a, b) =>
    Math.abs(b.difference) - Math.abs(a.difference) || b.forecast - a.forecast)
}

import { periods, trackRecord } from './forecastAccuracy.js'

const DAY = 86400000
const time = iso => Date.parse(iso + 'T00:00:00Z')
const clamp = value => Math.max(0, Math.min(100, value))
const mean = values => values.reduce((a, b) => a + b, 0) / values.length

export const reliabilityWeights = {
  stability: 25, consistency: 25, reductions: 20, schedule: 15, forecast: 15,
}

// Only score saved, complete months with no share changes after capture.
export function forecastEvidence(months, start, asOf) {
  const byTicker = new Map()
  for (const month of months) {
    if (!month.captured || month.status !== 'complete' || month.partial ||
        month.start < start || month.end >= asOf) continue
    for (const row of month.rows) {
      if (row.trades?.length) continue
      const ticker = row.ticker.toUpperCase()
      if (!byTicker.has(ticker)) byTicker.set(ticker, [])
      byTicker.get(ticker).push({ ...month, rows: [row] })
    }
  }
  return new Map([...byTicker].map(([ticker, rows]) => [ticker, trackRecord(periods(rows))]))
}

export function windowStart(asOf, years) {
  const date = new Date(time(asOf))
  date.setUTCFullYear(date.getUTCFullYear() - years)
  return date.toISOString().slice(0, 10)
}

// Monthly and quarterly payers can move a few days around weekends and holidays.
// For daily payers count weekdays, so Friday to Monday is one interval.
function interval(a, b, frequency) {
  const days = (time(b) - time(a)) / DAY
  if (frequency !== 252) return days * frequency / 365.25
  let weekdays = Math.floor(days / 7) * 5
  for (let i = 1; i <= days % 7; i++) {
    const day = new Date(time(a) + i * DAY).getUTCDay()
    if (day !== 0 && day !== 6) weekdays++
  }
  return weekdays
}

// A special that lands where a regular payout was due (a year-end payout that
// combines the regular amount with gains) still shows the fund paid on time.
// Use its date for timing but never its amount. A special between two
// regular payouts, or just before the next one, is an extra and is skipped.
function onSchedule(regular, specials, perYear) {
  const dates = regular.map(e => e.date)
  for (const special of specials) {
    const previous = dates.filter(d => d < special.date).at(-1)
    const next = regular.find(e => e.date > special.date)?.date
    if (previous && interval(previous, special.date, perYear) >= .75 &&
        (!next || interval(special.date, next, perYear) >= .75)) dates.push(special.date)
  }
  return [...new Set(dates)].sort()
}

export function dividendReliability(row, start, asOf, evidence) {
  const inWindow = (row.events || []).filter(e => e.amount > 0 && e.date >= start && e.date <= asOf)
    .sort((a, b) => a.date.localeCompare(b.date))
  const events = inWindow.filter(e => !e.special)
  const count = events.length
  const perYear = row.payments_per_year
  const base = { ticker: row.ticker, count, frequency: row.frequency, score: null,
    first: events[0]?.date, last: events.at(-1)?.date, forecastMonths: evidence?.count || 0,
    recorded: row.recorded_dates?.filter(d => d >= start && d <= asOf).length || 0,
    // A frequency locked on the holdings screen is used for scoring; flag it
    // when the provider's own listings show a different schedule.
    locked: !!row.frequency_locked, detected: row.detected_frequency || null,
    lockMismatch: !!row.frequency_locked && !!row.detected_frequency && row.detected_frequency !== row.frequency }
  if (row.status !== 'ok') return { ...base, reason: row.message || 'Market history unavailable' }
  if (count < 4 || !(perYear > 0)) return { ...base,
    reason: count < 4 ? 'Need four regular payouts in this period' : 'Unknown payout frequency' }

  const average = mean(events.map(e => e.amount))
  const variation = Math.sqrt(mean(events.map(e => (e.amount - average) ** 2))) / average
  let cuts = 0, largestCut = 0, omitted = 0, onTime = 0
  for (let i = 1; i < count; i++) {
    const previous = events[i - 1], current = events[i]
    const cut = (previous.amount - current.amount) / previous.amount
    if (cut >= .05 - 1e-10) {
      cuts++
      largestCut = Math.max(largestCut, cut)
    }
  }
  const paid = onSchedule(events, inWindow.filter(e => e.special), perYear)
  const gaps = paid.length - 1
  for (let i = 1; i < paid.length; i++) {
    const spacing = interval(paid[i - 1], paid[i], perYear)
    omitted += Math.max(0, Math.round(spacing) - 1)
    if (Math.abs(spacing - 1) <= .2) onTime++
  }
  const overdue = Math.max(0, Math.floor(interval(paid.at(-1), asOf, perYear) - .25))
  const missing = omitted + overdue
  const factors = {
    stability: clamp(100 * (1 - variation)),
    consistency: 100 * paid.length / (paid.length + missing),
    reductions: clamp(100 * (1 - cuts / (count - 1) - largestCut)),
    schedule: 100 * onTime / (gaps + overdue),
    forecast: evidence?.count >= 3 ? evidence.accuracy : null,
  }
  let sum = 0, weight = 0
  for (const [key, value] of Object.entries(factors)) {
    if (value == null) continue
    sum += value * reliabilityWeights[key]
    weight += reliabilityWeights[key]
  }
  const days = (time(base.last) - time(base.first)) / DAY
  const limited = days < 180 || count < 6
  const cap = overdue >= 2 ? 49 : overdue === 1 ? 69 : limited ? 79 : 100
  const score = Math.min(Math.round(sum / weight), cap)
  return { ...base, ...factors, score, cuts, largestCut, missing, overdue, onTime, gaps, variation, limited, cap,
    band: score >= 85 ? 'High' : score >= 65 ? 'Moderate' : 'Low' }
}

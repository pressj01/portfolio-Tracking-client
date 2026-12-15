export const NAV_HISTORY_INTERVALS = [
  { value: 'daily', label: 'Daily', title: 'Show every recorded trading-day value' },
  { value: 'weekly', label: 'Weekly', title: 'Show the last recorded value in each calendar week' },
  { value: 'monthly', label: 'Monthly', title: 'Show the last recorded value in each calendar month' },
]

const isoDateParts = (value) => {
  const match = String(value || '').match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (!match) return null
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const date = new Date(Date.UTC(year, month - 1, day))
  if (
    date.getUTCFullYear() !== year
    || date.getUTCMonth() !== month - 1
    || date.getUTCDate() !== day
  ) return null
  return { date, iso: `${match[1]}-${match[2]}-${match[3]}` }
}

const intervalKey = (value, interval) => {
  const parsed = isoDateParts(value)
  if (!parsed) return null
  if (interval === 'monthly') return parsed.iso.slice(0, 7)
  if (interval === 'weekly') {
    const monday = new Date(parsed.date)
    monday.setUTCDate(monday.getUTCDate() - ((monday.getUTCDay() + 6) % 7))
    return monday.toISOString().slice(0, 10)
  }
  return parsed.iso
}

export const isNavHistoryInterval = value => NAV_HISTORY_INTERVALS.some(option => option.value === value)

const sameCalloutPoint = (left, right) => Boolean(left && right && left.date === right.date)

const calloutLabelWidth = (label, value) => {
  const amount = Number.isFinite(value)
    ? Number(value).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : String(value)
  return `${label}: $${amount}`.length * 6.8 + 12
}

const calloutSpansOverlap = (timeA, widthA, timeB, widthB, start, end, plotWidth) => {
  if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start || !(plotWidth > 0)) return false
  const box = (time, width) => {
    const x = ((time - start) / (end - start)) * plotWidth
    return time <= (start + end) / 2 ? [x, x + width] : [x - width, x]
  }
  const [leftA, rightA] = box(timeA, widthA)
  const [leftB, rightB] = box(timeB, widthB)
  return leftA < rightB + 8 && leftB < rightA + 8
}

// High, low, and the latest recorded value for the dashboard portfolio chart.
// The latest value is "current" only when that point is inside the visible
// range, so a zoom into older history does not label an off-screen point.
// `latestName` renames it for a range that ends before today, where the last
// point is the range's end rather than the current value.
export const navHistoryCallouts = (points = [], {
  start = -Infinity,
  end = Infinity,
  dateTime,
  plotWidth = 0,
  latestName = 'Current',
} = {}) => {
  const timeOf = dateTime || (value => new Date(`${value}T00:00:00`).getTime())
  const visible = points.filter((point) => {
    const time = timeOf(point.date)
    return Number.isFinite(time) && time >= start && time <= end
  })
  if (!visible.length) return []

  const high = visible.reduce((best, point) => point.value > best.value ? point : best)
  const low = visible.reduce((best, point) => point.value < best.value ? point : best)
  const latest = points[points.length - 1]
  const current = visible.find(point => point.date === latest?.date) || null
  const highIsCurrent = sameCalloutPoint(high, current)
  const lowIsCurrent = sameCalloutPoint(low, current)
  const currentIsHigh = Boolean(current) && current.value === high.value
  const currentIsLow = Boolean(current) && current.value === low.value
  const currentLabel = currentIsHigh && currentIsLow
    ? `${latestName} is the high and the low`
    : currentIsHigh
      ? `${latestName} is the high`
      : currentIsLow
        ? `${latestName} is the low`
        : latestName

  if (high.value === low.value) {
    const callouts = [{
      role: 'flat',
      label: highIsCurrent || lowIsCurrent ? currentLabel : 'High / Low',
      point: high,
      offset: -28,
    }]
    if (current && !highIsCurrent && !lowIsCurrent) {
      callouts.push({ role: 'current', label: currentLabel, point: current, offset: -28 })
    }
    return callouts
  }

  const highLabel = highIsCurrent ? currentLabel : 'High'
  const lowLabel = lowIsCurrent ? currentLabel : 'Low'
  const callouts = [
    { role: 'high', label: highLabel, point: high, offset: -28 },
    { role: 'low', label: lowLabel, point: low, offset: 28 },
  ]
  if (current && !highIsCurrent && !lowIsCurrent) {
    const valueSpan = Math.max(high.value - low.value, 1)
    const sameBand = (value) => Math.abs(current.value - value) <= valueSpan * 0.18
    const currentWidth = calloutLabelWidth(currentLabel, current.value)
    const coversHigh = sameBand(high.value) && calloutSpansOverlap(
      timeOf(current.date), currentWidth,
      timeOf(high.date), calloutLabelWidth(highLabel, high.value),
      start, end, plotWidth,
    )
    const coversLow = sameBand(low.value) && calloutSpansOverlap(
      timeOf(current.date), currentWidth,
      timeOf(low.date), calloutLabelWidth(lowLabel, low.value),
      start, end, plotWidth,
    )
    // Keep Current above the latest point unless that box would cover High.
    let offset = -28
    if (coversHigh && !coversLow) offset = 28
    else if (coversHigh && coversLow) offset = -52
    callouts.push({ role: 'current', label: currentLabel, point: current, offset })
  }
  return callouts
}

export const resampleNavHistory = (points = [], interval = 'daily') => {
  const validPoints = points
    .map((point, index) => ({ point, index, date: isoDateParts(point?.date)?.iso || null }))
    .filter(item => item.date)
    .sort((a, b) => a.date.localeCompare(b.date) || a.index - b.index)

  if (interval === 'daily') return validPoints.map(item => item.point)

  const lastByPeriod = new Map()
  validPoints.forEach((item) => {
    const key = intervalKey(item.date, interval)
    if (key) lastByPeriod.set(key, item.point)
  })
  return [...lastByPeriod.values()]
}

// The Dashboard's Shared Performance Date Range applied to the recorded
// history. `window` is performancePeriodWindow's { start, end, anchored }, or
// null for All Market and Open G/L, which show everything recorded. An
// anchored window also keeps the last value on or before its start, the same
// close every return on the page is measured from, when one was recorded
// within the backend's 10-day reach-back; an older one would stretch the chart
// across a gap the selected range never asked for.
const BASELINE_REACH_DAYS = 10

export const navHistoryForWindow = (points = [], window = null) => {
  if (!window) return points
  const sorted = points
    .map((point, index) => ({ point, index, date: isoDateParts(point?.date)?.iso || null }))
    .filter(item => item.date && (!window.end || item.date <= window.end))
    .sort((a, b) => a.date.localeCompare(b.date) || a.index - b.index)
  const inside = sorted.filter(item => item.date >= window.start)
  const before = sorted.filter(item => item.date < window.start)
  const baseline = before[before.length - 1]
  const reach = isoDateParts(window.start)?.date
  if (reach) reach.setUTCDate(reach.getUTCDate() - BASELINE_REACH_DAYS)
  const keepBaseline = window.anchored && baseline && reach && baseline.date >= reach.toISOString().slice(0, 10)
  return [...(keepBaseline ? [baseline] : []), ...inside].map(item => item.point)
}

// The Portfolio Value chart's own range buttons. Each one is offered only when
// the recorded history reaches back to its start, so a portfolio with seven
// months of values sees YTD (in July) and 6M but not 1Y. Max is always offered
// and shows every recorded value, up to 20 years.
export const NAV_CHART_RANGES = [
  { value: 'ytd', label: 'YTD', title: 'Values since January 1 of this year' },
  { value: '6m', label: '6M', months: 6, title: 'Values from the last 6 months' },
  { value: '1y', label: '1Y', months: 12, title: 'Values from the last year' },
  { value: '2y', label: '2Y', months: 24, title: 'Values from the last 2 years' },
  { value: '3y', label: '3Y', months: 36, title: 'Values from the last 3 years' },
  { value: '4y', label: '4Y', months: 48, title: 'Values from the last 4 years' },
  { value: '5y', label: '5Y', months: 60, title: 'Values from the last 5 years' },
  { value: 'max', label: 'Max', months: 240, title: 'Every recorded value, up to 20 years' },
]

export const DEFAULT_NAV_CHART_RANGE = '1y'
export const isNavChartRange = value => NAV_CHART_RANGES.some(range => range.value === value)

// A range still counts as covered when the first value lands a few days after
// its start: a YTD chart whose first close is January 2, or a 1Y chart whose
// start fell on a weekend.
const RANGE_START_GRACE_DAYS = 7

const shiftMonths = (date, months) => {
  const year = date.getUTCFullYear()
  const month = date.getUTCMonth() - months
  const lastDay = new Date(Date.UTC(year, month + 1, 0)).getUTCDate()
  return new Date(Date.UTC(year, month, Math.min(date.getUTCDate(), lastDay)))
}

// { start, end } (ISO dates) for a chart range ending on `today` (YYYY-MM-DD).
// The same day N months back, clamped to the end of a shorter month.
export const navChartRangeWindow = (range, today) => {
  const end = isoDateParts(today)
  const option = NAV_CHART_RANGES.find(item => item.value === range)
  if (!end || !option) return null
  if (range === 'ytd') return { start: `${end.iso.slice(0, 4)}-01-01`, end: end.iso }
  return { start: shiftMonths(end.date, option.months).toISOString().slice(0, 10), end: end.iso }
}

// The ranges the recorded history covers, in button order. Max is always
// included; nothing else is without at least one recorded value.
export const availableNavChartRanges = (points = [], today) => {
  const first = points
    .map(point => isoDateParts(point?.date)?.iso)
    .filter(Boolean)
    .sort()[0]
  return NAV_CHART_RANGES
    .filter((range) => {
      if (range.value === 'max') return true
      if (!first) return false
      const window = navChartRangeWindow(range.value, today)
      const latestStart = isoDateParts(window?.start)?.date
      if (!latestStart) return false
      latestStart.setUTCDate(latestStart.getUTCDate() + RANGE_START_GRACE_DAYS)
      return first <= latestStart.toISOString().slice(0, 10)
    })
    .map(range => range.value)
}

// The range to draw: the one picked when the history covers it, otherwise
// Max, which shows everything recorded so far.
export const effectiveNavChartRange = (picked, available = []) => (
  available.includes(picked) ? picked : 'max'
)

// The latest session's chart point shows the Dashboard account value, so the
// chart's "Current" always matches Portfolio Value. That holds even over a
// recorded close, which can differ when the card includes after-hours trades:
// the close stays in the history and carries `recorded_close` for the hover, and
// the point falls back to it once the next session opens. A live date older than
// the history (a stale cached value) changes nothing, and an empty history stays
// empty so a portfolio with no recorded snapshots still says so.
export const withLiveNavPoint = (history = [], live = null) => {
  const date = live?.date
  const value = Number(live?.value)
  if (!history.length || !date || !Number.isFinite(value) || value <= 0) return history
  const last = history[history.length - 1]
  const livePoint = { date, value, total_return_value: value, net_withdrawn_after: 0, source: 'live' }
  if (last.date > date) return history
  if (last.date === date) {
    if (last.source !== 'close') return [...history.slice(0, -1), { ...last, ...livePoint }]
    if (last.value === value) return history
    return [...history.slice(0, -1), { ...last, ...livePoint, recorded_close: last.value }]
  }
  return [...history, livePoint]
}

const gapDate = value => {
  const date = new Date(`${value}T00:00:00`)
  if (Number.isNaN(date.getTime())) return value
  return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
}

// Total Return can only tell a deposit from a gain where the broker's activity
// was imported. The history endpoint names the broker accounts whose record
// misses part of the chart (on its first point); this turns them into the
// lines the chart notice lists, one per account.
export const totalReturnGapLines = (history = []) => {
  const gaps = history?.[0]?.flow_gaps
  if (!Array.isArray(gaps)) return []
  return gaps.map(gap => {
    const name = gap?.name || 'An account'
    if (!gap?.covered_from || !gap?.covered_to) return `${name}: no deposit or withdrawal history imported`
    return `${name}: history only covers ${gapDate(gap.covered_from)} to ${gapDate(gap.covered_to)}`
  })
}

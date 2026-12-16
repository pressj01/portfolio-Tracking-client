// Formatting and time frames for the Macro History page (backend/macro_history.py).
// kind "pct" is a rate in percent, "index" a plain number, "usd_bn" dollars in billions.

const fixed = (value, digits) => Math.abs(value).toLocaleString('en-US', {
  minimumFractionDigits: digits,
  maximumFractionDigits: digits,
})

function dollarsFromBillions(bn) {
  const abs = Math.abs(bn)
  if (abs >= 1000) return `$${fixed(bn / 1000, 2)}T`
  return `$${fixed(bn, abs >= 100 ? 1 : 2)}B`
}

export function formatMacroValue(kind, value) {
  if (value == null || !Number.isFinite(Number(value))) return '—'
  const v = Number(value)
  const sign = v < 0 ? '−' : ''
  if (kind === 'pct') return `${sign}${fixed(v, 2)}%`
  if (kind === 'usd_bn') return `${sign}${dollarsFromBillions(v)}`
  return `${sign}${fixed(v, 2)}`
}

// A difference: "+0.50 pts" for rates, "+$0.21T" for dollars, "−0.07" for indexes.
export function formatMacroChange(kind, value) {
  if (value == null || !Number.isFinite(Number(value))) return '—'
  const v = Number(value)
  const sign = v > 0 ? '+' : v < 0 ? '−' : ''
  if (kind === 'pct') return `${sign}${fixed(v, 2)} pts`
  if (kind === 'usd_bn') return `${sign}${dollarsFromBillions(v)}`
  return `${sign}${fixed(v, 2)}`
}

// "Dec 11 2026" from "2026-12-11".
export function formatMacroDate(iso) {
  if (!iso) return ''
  const [y, m, d] = iso.split('-').map(Number)
  const month = new Date(Date.UTC(y, m - 1, 1)).toLocaleString('en-US', { month: 'short', timeZone: 'UTC' })
  return `${month} ${d} ${y}`
}

// Plotly axis and hover formats per kind.
export function macroAxisFormat(kind) {
  if (kind === 'pct') return { axis: { ticksuffix: '%', tickformat: '.2f' }, hover: '%{y:.2f}%' }
  if (kind === 'usd_bn') return { axis: { tickprefix: '$', tickformat: ',.0f', ticksuffix: 'B' }, hover: '$%{y:,.1f}B' }
  return { axis: { tickformat: ',.2f' }, hover: '%{y:,.2f}' }
}

export const MACRO_DEFAULT_SECTION = 'rates'

// Time frames for the charts. ``years: null`` is the whole history.
export const MACRO_TIME_FRAMES = [
  { id: '1y', label: '1Y', years: 1 },
  { id: '5y', label: '5Y', years: 5 },
  { id: '10y', label: '10Y', years: 10 },
  { id: '20y', label: '20Y', years: 20 },
  { id: '50y', label: '50Y', years: 50 },
  { id: 'all', label: 'All', years: null },
]
export const MACRO_DEFAULT_TIME_FRAME = 'all'
const TIME_FRAME_KEY = 'macro_history_time_frame_v1'

export function timeFrameById(id) {
  return MACRO_TIME_FRAMES.find(frame => frame.id === id) || MACRO_TIME_FRAMES.find(frame => frame.id === MACRO_DEFAULT_TIME_FRAME)
}

// The ``[[date, value], ...]`` points inside the time frame, counted back from
// the last point. The point just before the window is kept so the line starts
// at the window's left edge instead of partway in.
export function pointsInTimeFrame(points, frameId) {
  const frame = timeFrameById(frameId)
  if (!frame.years || !points?.length) return points || []
  const [y, m, d] = points[points.length - 1][0].split('-').map(Number)
  const start = `${String(y - frame.years).padStart(4, '0')}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`
  const first = points.findIndex(([day]) => day >= start)
  if (first <= 0) return points
  return points.slice(first - 1)
}

export function comparisonDateRange(comparisons, frameId) {
  const histories = Object.values(comparisons || {}).flat().map(series => series.points).filter(points => points.length)
  if (!histories.length) return null
  const first = histories.map(points => points[0][0]).sort()[0]
  const last = histories.map(points => points.at(-1)[0]).sort().at(-1)
  const years = timeFrameById(frameId).years
  const start = years ? `${Number(last.slice(0, 4)) - years}${last.slice(4)}` : first
  const paddedEnd = new Date(`${last}T00:00:00Z`)
  paddedEnd.setUTCDate(paddedEnd.getUTCDate() + 31)
  return [start > first ? start : first, paddedEnd.toISOString().slice(0, 10)]
}

export function readMacroTimeFrame() {
  try {
    return timeFrameById(window.localStorage.getItem(TIME_FRAME_KEY)).id
  } catch {
    return MACRO_DEFAULT_TIME_FRAME
  }
}

export function writeMacroTimeFrame(id) {
  try {
    window.localStorage.setItem(TIME_FRAME_KEY, timeFrameById(id).id)
  } catch {
    // Storage unavailable: the choice lasts until the page reloads.
  }
}

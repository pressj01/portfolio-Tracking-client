// Formatting for the Commodities page (backend/commodity_history.py).

export const COMMODITY_DEFAULT_SECTION = 'energy'

// Digits by size: "3,692", "319.8", "5.38".
export function priceDigits(value) {
  const abs = Math.abs(Number(value))
  if (abs >= 1000) return 0
  if (abs >= 100) return 1
  return 2
}

export function formatCommodityPrice(value) {
  if (value == null || !Number.isFinite(Number(value))) return '—'
  const digits = priceDigits(value)
  return Number(value).toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

// Percent changes read whole ("+44%"); under 1% keeps a decimal ("−0.4%").
export function formatCommodityChange(value) {
  if (value == null || !Number.isFinite(Number(value))) return '—'
  const v = Number(value)
  const abs = Math.abs(v)
  const sign = v > 0 ? '+' : v < 0 ? '−' : ''
  return `${sign}${abs < 1 ? abs.toFixed(1) : Math.round(abs).toLocaleString('en-US')}%`
}

// Today's move keeps two decimals, like Market Snapshot ("+1.14%", "−0.05%").
export function formatDailyChange(value) {
  if (value == null || !Number.isFinite(Number(value))) return '—'
  const v = Number(value)
  const sign = v > 0 ? '+' : v < 0 ? '−' : ''
  return `${sign}${Math.abs(v).toFixed(2)}%`
}

// Premium or discount to the card's first price ("+21.6%", "−0.6%"); the base itself reads "base".
export function formatVsBase(value, isBase) {
  if (isBase) return 'base'
  if (value == null || !Number.isFinite(Number(value))) return '—'
  const v = Number(value)
  const sign = v > 0 ? '+' : v < 0 ? '−' : ''
  return `${sign}${Math.abs(v).toFixed(1)}%`
}

// "2026-11" reads "Nov 2026"; "2026-12-12" reads "Dec 12".
export function formatAsOf(asOf) {
  if (!asOf) return ''
  const [y, m, d] = asOf.split('-').map(Number)
  const month = new Date(Date.UTC(y, m - 1, 1)).toLocaleString('en-US', { month: 'short', timeZone: 'UTC' })
  return d ? `${month} ${d}` : `${month} ${y}`
}

// Plotly formats for a card's chart: whole numbers once prices run into the hundreds.
export function commodityChartFormat(unit, points) {
  const high = Math.max(0, ...(points || []).map(p => Math.abs(p[1])))
  const digits = high >= 100 ? 0 : 2
  return {
    axis: { tickformat: `,.${digits}f` },
    hover: `%{y:,.${digits === 0 && high < 1000 ? 1 : digits}f} ${unit}`,
  }
}

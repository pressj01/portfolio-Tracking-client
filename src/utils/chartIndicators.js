// Shared technical-indicator math for price charts.
//
// Stock and ETF Analysis (ETFScreen) and the Put Selling Scanner's price popup
// both draw from here so the same ticker shows the same MACD, RSI, and moving
// averages on either screen. ETFScreen's indicator registry delegates to these
// functions rather than keeping a second copy.

/** Simple moving average with warm-up: plots from bar 0 using a partial window. */
export function sma(values, period) {
  const result = new Array(values.length).fill(null)
  for (let i = 0; i < values.length; i++) {
    const window = Math.min(period, i + 1)
    let sum = 0
    for (let j = i - window + 1; j <= i; j++) sum += values[j]
    result[i] = sum / window
  }
  return result
}

export const PRICE_CHART_SMAS = [
  { period: 50, color: '#FF6B35' },
  { period: 200, color: '#2EC4B6' },
]

/** SMA 50 and SMA 200 overlays used on ticker price charts. */
export function smaOverlayTraces(records, options = {}) {
  const skipNames = new Set(options.skipNames || [])
  const transform = typeof options.transform === 'function' ? options.transform : value => value
  const dates = (records || []).map(record => record.date)
  const closes = (records || []).map(record => Number(record.close))
  return PRICE_CHART_SMAS.flatMap(({ period, color }) => {
    const name = `SMA ${period}`
    if (skipNames.has(name)) return []
    return [{
      x: dates,
      y: sma(closes, period).map(value => (value == null || !Number.isFinite(value) ? null : transform(value))),
      type: 'scatter',
      mode: 'lines',
      name,
      line: { color, width: 1.5 },
    }]
  })
}

/** Exponential moving average seeded with the first value so it starts at bar 0. */
export function ema(values, period) {
  const result = new Array(values.length).fill(null)
  if (!values.length) return result
  const k = 2 / (period + 1)
  let prev = values[0]
  result[0] = prev
  for (let i = 1; i < values.length; i++) {
    prev = values[i] * k + prev * (1 - k)
    result[i] = prev
  }
  return result
}

/**
 * MACD line, signal line, and histogram.
 * Returns Plotly traces for a lower panel plus a panel title.
 */
export function computeMacd(records, params = {}) {
  const { fast = 12, slow = 26, signal = 9 } = params
  const closes = records.map(r => r.close)
  const dates = records.map(r => r.date)
  const emaFast = ema(closes, fast)
  const emaSlow = ema(closes, slow)
  const macdLine = closes.map((_, i) => emaFast[i] != null && emaSlow[i] != null ? emaFast[i] - emaSlow[i] : null)
  const macdValid = macdLine.filter(v => v != null)
  const signalFull = ema(macdValid, signal)
  const signalLine = new Array(closes.length).fill(null)
  let si = 0
  for (let i = 0; i < closes.length; i++) {
    if (macdLine[i] != null) { signalLine[i] = signalFull[si] || null; si++ }
  }
  const histogram = closes.map((_, i) => macdLine[i] != null && signalLine[i] != null ? macdLine[i] - signalLine[i] : null)
  const histColors = histogram.map(v => v != null && v >= 0 ? '#26A69A' : '#EF5350')
  return {
    mainTraces: [],
    subTraces: [
      { x: dates, y: histogram, type: 'bar', name: 'Histogram', marker: { color: histColors }, showlegend: false },
      { x: dates, y: macdLine, type: 'scatter', mode: 'lines', name: 'MACD', line: { color: '#2962FF', width: 1.5 } },
      { x: dates, y: signalLine, type: 'scatter', mode: 'lines', name: 'Signal', line: { color: '#FF6D00', width: 1.5 } },
    ],
    subTitle: `MACD (${fast},${slow},${signal})`,
  }
}

/** Wilder RSI with 70/30 guide lines. Returns Plotly traces for a lower panel. */
export function computeRsi(records, params = {}) {
  const { period = 14 } = params
  const dates = records.map(r => r.date)
  const closes = records.map(r => r.close)
  const rsi = new Array(closes.length).fill(null)
  if (closes.length < 2) return { mainTraces: [], subTraces: [], subTitle: '' }
  let avgGain = 0, avgLoss = 0
  for (let i = 1; i < closes.length; i++) {
    const change = closes[i] - closes[i - 1]
    const gain = change > 0 ? change : 0
    const loss = change < 0 ? -change : 0
    if (i <= period) {
      avgGain += gain / period
      avgLoss += loss / period
      rsi[i] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss)
    } else {
      avgGain = (avgGain * (period - 1) + gain) / period
      avgLoss = (avgLoss * (period - 1) + loss) / period
      rsi[i] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss)
    }
  }
  return {
    mainTraces: [],
    subTraces: [
      { x: dates, y: rsi, type: 'scatter', mode: 'lines', name: `RSI ${period}`, line: { color: '#AB47BC', width: 1.5 }, showlegend: false },
      { x: [dates[0], dates[dates.length - 1]], y: [70, 70], type: 'scatter', mode: 'lines', line: { color: '#ef5350', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
      { x: [dates[0], dates[dates.length - 1]], y: [30, 30], type: 'scatter', mode: 'lines', line: { color: '#26A69A', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
    ],
    subTitle: `RSI (${period})`,
  }
}

/**
 * Plotly rangebreaks that close the weekend/holiday gaps on a daily series, so
 * Friday's candle sits beside Monday's the way thinkorswim draws it. Weekly and
 * monthly series are left alone — their wider cadence is intentional.
 */
export function tradingSessionRangeBreaks(dates) {
  if (isIntradaySeries(dates)) return intradayGapRangeBreaks(dates)
  const gapDays = dates.slice(1)
    .map((date, index) => (new Date(date) - new Date(dates[index])) / 86400000)
    .filter(gap => Number.isFinite(gap) && gap > 0)
    .sort((a, b) => a - b)
  const medianGapDays = gapDays.length ? gapDays[Math.floor(gapDays.length / 2)] : null
  const breaks = []
  if (medianGapDays == null || medianGapDays >= 4) return breaks

  breaks.push({ bounds: ['sat', 'mon'] })
  // Only daily data gets whole-day holiday breaks; intraday medians are sub-day.
  if (medianGapDays >= 0.75) {
    const key = (v) => String(v).slice(0, 10)
    const presentDates = new Set(dates.map(key))
    const firstDay = new Date(`${key(dates[0])}T00:00:00Z`)
    const lastDay = new Date(`${key(dates[dates.length - 1])}T00:00:00Z`)
    const missingWeekdays = []
    for (const day = new Date(firstDay); day <= lastDay; day.setUTCDate(day.getUTCDate() + 1)) {
      const weekday = day.getUTCDay()
      const iso = day.toISOString().slice(0, 10)
      if (weekday !== 0 && weekday !== 6 && !presentDates.has(iso)) missingWeekdays.push(iso)
    }
    if (missingWeekdays.length) breaks.push({ values: missingWeekdays, dvalue: 86400000 })
  }
  return breaks
}

// ── Intraday bars ───────────────────────────────────────────────────────────
// Intraday bar dates are exchange-local "YYYY-MM-DD HH:MM" strings with no
// time zone, and Plotly draws them as given. They are read and written here as
// if they were UTC so the arithmetic never shifts them by the viewer's offset.

/** True for "YYYY-MM-DD HH:MM" bars, false for daily "YYYY-MM-DD" ones. */
export function isIntradaySeries(dates) {
  return String(dates?.[0] ?? '').length > 10
}

/** Milliseconds for an exchange-local bar date, read as UTC. */
export function barTimeMs(date) {
  const s = String(date ?? '')
  return Date.parse(`${s.slice(0, 10)}T${s.length > 10 ? s.slice(11, 19).padEnd(8, ':00') : '00:00:00'}Z`)
}

/** The inverse of barTimeMs: "YYYY-MM-DD HH:MM", with seconds when there are any. */
export function formatBarTime(ms) {
  const iso = new Date(ms).toISOString()
  return iso.slice(17, 19) === '00' ? iso.slice(0, 16).replace('T', ' ') : iso.slice(0, 19).replace('T', ' ')
}

/** The usual spacing of the bars in ms (the median gap), or null. */
export function medianBarMs(dates) {
  const gaps = []
  for (let i = 1; i < dates.length; i += 1) {
    const gap = barTimeMs(dates[i]) - barTimeMs(dates[i - 1])
    if (Number.isFinite(gap) && gap > 0) gaps.push(gap)
  }
  if (!gaps.length) return null
  gaps.sort((a, b) => a - b)
  return gaps[Math.floor(gaps.length / 2)]
}

/**
 * Plotly rangebreaks that close each time the market was shut between two
 * intraday bars (nights, weekends, holidays and the futures' daily halt), so the
 * bars sit side by side. Read from the bars themselves rather than fixed hours:
 * futures trade nearly around the clock, Sunday evenings included, and a fixed
 * 4 pm to 9:30 am or weekend break would hide real bars. A few missing minutes
 * in quiet trading are left as they are.
 */
export function intradayGapRangeBreaks(dates) {
  const barMs = medianBarMs(dates)
  if (!barMs) return []
  const minGap = Math.max(barMs * 1.5, 30 * 60000)
  const breaks = []
  for (let i = 1; i < dates.length; i += 1) {
    const prev = barTimeMs(dates[i - 1])
    const next = barTimeMs(dates[i])
    if (!(next - prev > minGap)) continue
    // Keep half a bar either side so neither candle at the gap is clipped.
    breaks.push({ values: [formatBarTime(prev + barMs / 2)], dvalue: next - prev - barMs })
  }
  return breaks
}

const MONTH_ABBR = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const TICK_STEPS_MIN = [5, 10, 15, 30, 60, 120, 180, 240, 360, 720, 1440]

/**
 * X-axis ticks for intraday bars: the date ("Dec 17") on the first bar of each
 * day and times ("10:30") between, at the finest whole step (5 minutes to a
 * day) that keeps to `maxTicks`. A tick goes on the first bar of each step, so
 * bars that start on the half hour (9:30, 10:30) still get labels.
 */
export function intradayAxisTicks(dates, maxTicks = 12) {
  const barMin = (medianBarMs(dates) || 60000) / 60000
  const build = (step) => {
    const vals = []
    const texts = []
    let prevDay = null
    let prevBucket = null
    dates.forEach((date) => {
      const day = String(date).slice(0, 10)
      const hh = Number(String(date).slice(11, 13))
      const mm = Number(String(date).slice(14, 16))
      const bucket = Math.floor((hh * 60 + mm) / step)
      if (day !== prevDay) {
        vals.push(date)
        texts.push(`${MONTH_ABBR[Number(day.slice(5, 7)) - 1]} ${Number(day.slice(8, 10))}`)
      } else if (bucket !== prevBucket && step < 1440) {
        vals.push(date)
        texts.push(String(date).slice(11, 16))
      }
      prevDay = day
      prevBucket = bucket
    })
    return { vals, texts }
  }
  const steps = TICK_STEPS_MIN.filter(step => step >= barMin)
  for (const step of steps) {
    const ticks = build(step)
    if (ticks.vals.length <= maxTicks) return ticks
  }
  return build(1440)
}

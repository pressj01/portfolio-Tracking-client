import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import Plot from '../components/ThemedPlot'
import { useTheme } from '../context/ThemeContext'
import { resolveCssColor, themedPlotlyLayout } from '../utils/chartTheme'
import MarkovPanel from '../components/MarkovPanel'
import YieldOnCostChart from '../components/YieldOnCostChart'
import { computeMarkov, REGIME_COLORS } from '../utils/markov'
import { formatMoney } from '../utils/money'
import NotFinancialAdviceNotice from '../components/NotFinancialAdviceNotice'
import useTickerQueryParam from '../utils/useTickerQueryParam'
import {
  comparerActualCloses,
  comparerLogHoverData,
  comparerStatsForMode,
  rebasedComparerTrace,
  selectComparerTraces,
  shouldUseComparerLogScale,
} from '../utils/comparerTraces'
import {
  GROWTH_START_VALUE,
  RETURN_LINE_MODES,
  applyLineModeChoice,
  chartMetricInfo,
  chartTableFromTraces,
  dividendEvents,
  dividendMetricSeries,
  exportFileStem,
  isDividendMetric,
  normalizeChartMetric,
  returnModeForMetric,
  totalReturnDollarSeries,
} from '../utils/chartMetrics'
import { INTRADAY_RANGEBREAKS, endBadgeAxisSpacing, placeEndLabelBadges, signedPct, signedPercentTicks } from '../utils/comparerChart'
import { readStoredFlag, storeFlag } from '../utils/chartActions'
import {
  ChartDownloadMenu,
  ChartMetricMenu,
  ChartOptionsMenu,
  ChartToolStatus,
  SavedComparisonsMenu,
  chartDownloadActions,
  chartOptionGroups,
  useChartTools,
} from '../components/ChartToolbar'
// Shared with the Put Selling Scanner's price popup so both screens draw the
// same MACD, RSI, and moving averages for a given ticker.
import {
  sma,
  ema,
  computeMacd,
  computeRsi,
  smaOverlayTraces,
  tradingSessionRangeBreaks,
  barTimeMs,
  formatBarTime,
  intradayAxisTicks,
  medianBarMs,
} from '../utils/chartIndicators'
import {
  DEFAULT_PERCENT_LEVEL_KEYS,
  OFF_HIGH_COLOR,
  PERIOD_HIGH_COLOR,
  PERIOD_LOW_COLOR,
  drawdownFromHigh,
  drawdownLabel,
  findSupportResistance,
  isPercentLevelKey,
  normalizeSrSides,
  percentLevelBase,
  percentLevelLabel,
  levelDateLabel,
  levelDistanceLabel,
  percentLevels,
  periodHighLow,
  sanitizeCustomPercentLevels,
  sanitizePercentLevelColors,
  sanitizeSrColors,
  spreadLabelPositions,
  srHistoryPeriod,
  srLevelColor,
  srLevelsForSides,
} from '../utils/priceLevels'
import { CandlePatternsControl, CandlePatternsStatus, HighLowToggle, OffHighToggle, PatternsControl, PatternsStatus, PercentLevelsControl, SupportResistanceControl } from '../components/ChartLevelControls'
import { findChartPatterns, sanitizePatternKeys } from '../utils/chartPatterns'
import { accumulateLiveBars, lastFinite, liveQuotePollMs, LIVE_QUOTE_IDLE_MS, LIVE_QUOTE_POLL_MS, stackAxisTags, tagTextColor } from '../utils/liveQuote'
import {
  candleBoxX,
  candlePatternHover,
  findCandlestickPatterns,
  sanitizeCandleMinOdds,
  sanitizeCandlePatternKeys,
  placeCandleLabels,
  summarizeCandlePatterns,
} from '../utils/candlestickPatterns'

// % level and support / resistance labels sit in gutters either side of the price plot.
const LEVEL_LABEL_FONT_SIZE = 11
const LEVEL_GUTTER_SHIFT = 6
// Hi/Lo labels sit this many px above the high bar / below the low bar, on an arrow.
const HILO_ARROW_PX = 26
// Candlestick-pattern codes sit on an arrow this long beyond the pattern's box; a code
// label is about this tall.
const CANDLE_ARROW_PX = 16
const CANDLE_LABEL_PX = 15
// The technical chart's base margins; level labels widen the sides from here.
const PLOT_MARGIN = { l: 60, r: 30, t: 40, b: 40 }
// The technical chart's height with no lower panes, and what each volume or
// indicator pane adds. The chart grows past this to fill the screen.
const TECH_CHART_BASE_PX = 500
const TECH_CHART_PANE_PX = 130

/** The element that scrolls `el` (a Split View pane), or null when the window does. */
function scrollParentOf(el) {
  for (let node = el.parentElement; node && node !== document.body && node !== document.documentElement; node = node.parentElement) {
    const overflowY = getComputedStyle(node).overflowY
    if (overflowY === 'auto' || overflowY === 'scroll' || overflowY === 'overlay') return node
  }
  return null
}
const PLOTLY_FONT_FAMILY = '"Open Sans", verdana, arial, sans-serif'
let labelMeasureCtx = null

/** Width in px of the widest line of a Plotly annotation's text, measured bold to be safe. */
function measureLabelPx(html, fontSize) {
  const lines = String(html).split(/<br\s*\/?>/i).map(l => l.replace(/<[^>]+>/g, ''))
  try {
    labelMeasureCtx = labelMeasureCtx || document.createElement('canvas').getContext('2d')
    labelMeasureCtx.font = `bold ${fontSize}px ${PLOTLY_FONT_FAMILY}`
    return Math.max(...lines.map(l => labelMeasureCtx.measureText(l).width))
  } catch {
    return Math.max(...lines.map(l => l.length)) * fontSize * 0.7
  }
}

// ── Study Templates (TOS-style: add multiple instances of the same type) ─────

const MA_COLORS = ['#FF6B35', '#2EC4B6', '#E71D36', '#FFD700', '#9B59B6', '#00BCD4', '#FF9800', '#4CAF50']

const STUDY_TEMPLATES = [
  {
    type: 'atr', label: 'Average True Range', group: 'Volatility', panel: 'lower',
    multi: false, defaultParams: { period: 14 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const period = params.period
      const tr = records.map((r, i) => {
        const prevClose = i > 0 ? records[i - 1].close : r.close
        return Math.max(r.high - r.low, Math.abs(r.high - prevClose), Math.abs(r.low - prevClose))
      })
      const atr = new Array(records.length).fill(null)
      if (tr.length === 0) return { mainTraces: [], subTraces: [], subTitle: '' }
      atr[0] = tr[0]
      const k = 1 / period
      for (let i = 1; i < tr.length; i++) {
        atr[i] = tr[i] * k + atr[i - 1] * (1 - k)
      }
      return {
        mainTraces: [],
        subTraces: [{ x: dates, y: atr, type: 'scatter', mode: 'lines', name: `ATR ${period}`, line: { color: '#FF9800', width: 1.5 }, showlegend: false }],
        subTitle: `ATR (${period})`,
      }
    },
  },
  {
    type: 'bb', label: 'Bollinger Bands', group: 'Volatility', panel: 'price',
    multi: false, defaultParams: { period: 20, stdDev: 2 },
    paramFields: [
      { key: 'period', label: 'Period', type: 'number', min: 1, max: 200 },
      { key: 'stdDev', label: 'Std Dev', type: 'number', min: 0.5, max: 5 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const { period, stdDev } = params
      const mid = sma(closes, period)
      const upper = new Array(closes.length).fill(null)
      const lower = new Array(closes.length).fill(null)
      for (let i = 0; i < closes.length; i++) {
        if (mid[i] == null) continue
        const w = Math.min(period, i + 1)
        let sumSq = 0
        for (let j = i - w + 1; j <= i; j++) sumSq += (closes[j] - mid[i]) ** 2
        const sd = Math.sqrt(sumSq / w)
        upper[i] = mid[i] + stdDev * sd
        lower[i] = mid[i] - stdDev * sd
      }
      return {
        mainTraces: [
          { x: dates, y: upper, type: 'scatter', mode: 'lines', name: `BB Upper`, line: { color: '#7986CB', width: 1, dash: 'dash' }, showlegend: false },
          { x: dates, y: mid, type: 'scatter', mode: 'lines', name: `BB Mid (${period})`, line: { color: '#7986CB', width: 1 } },
          { x: dates, y: lower, type: 'scatter', mode: 'lines', name: `BB Lower`, line: { color: '#7986CB', width: 1, dash: 'dash' }, showlegend: false, fill: 'tonexty', fillcolor: 'rgba(121,134,203,0.1)' },
        ],
        subTraces: [], subTitle: '',
      }
    },
  },
  {
    type: 'ao', label: 'Awesome Oscillator', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: {}, paramFields: [],
    compute(records) {
      const dates = records.map(r => r.date)
      const midpoints = records.map(r => (r.high + r.low) / 2)
      const sma5 = sma(midpoints, 5)
      const sma34 = sma(midpoints, 34)
      const ao = midpoints.map((_, i) => sma5[i] - sma34[i])
      const colors = ao.map((v, i) => {
        if (v == null) return '#999'
        const prev = i > 0 ? ao[i - 1] : null
        if (prev == null) return v >= 0 ? '#26A69A' : '#EF5350'
        return v >= prev ? '#26A69A' : '#EF5350'
      })
      return {
        mainTraces: [],
        subTraces: [{ x: dates, y: ao, type: 'bar', name: 'AO', marker: { color: colors }, showlegend: false }],
        subTitle: 'Awesome Oscillator',
      }
    },
  },
  {
    type: 'dss', label: 'BressertDSS', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { stochLen: 13, emaLen: 8 },
    paramFields: [
      { key: 'stochLen', label: 'Stoch Length', type: 'number', min: 1, max: 100 },
      { key: 'emaLen', label: 'EMA Length', type: 'number', min: 1, max: 50 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const n = closes.length
      const { stochLen, emaLen } = params

      // Helper: rolling highest/lowest of an array
      const rolling = (arr, len, fn) => {
        const out = new Array(arr.length).fill(null)
        for (let i = 0; i < arr.length; i++) {
          const w = Math.min(len, i + 1)
          let val = arr[i]
          for (let j = i - w + 1; j < i; j++) if (arr[j] != null) val = fn(val, arr[j])
          out[i] = val
        }
        return out
      }
      const hh = rolling(highs, stochLen, Math.max)
      const ll = rolling(lows, stochLen, Math.min)

      // Step 1: Raw stochastic
      const k1 = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        const range = hh[i] - ll[i]
        k1[i] = range > 0 ? (closes[i] - ll[i]) / range * 100 : 0
      }
      // Step 2: EMA of K1
      const emaK1 = ema(k1, emaLen)

      // Step 3: Stochastic of EMA K1
      const hhEma = rolling(emaK1, stochLen, Math.max)
      const llEma = rolling(emaK1, stochLen, Math.min)
      const k2 = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        if (emaK1[i] == null) continue
        const range = hhEma[i] - llEma[i]
        k2[i] = range > 0 ? (emaK1[i] - llEma[i]) / range * 100 : 0
      }
      // Step 4: EMA of K2 = DSS
      const dss = ema(k2.map(v => v ?? 0), emaLen)

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: dss, type: 'scatter', mode: 'lines', name: `DSS (${stochLen},${emaLen})`, line: { color: '#E040FB', width: 1.5 }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [80, 80], type: 'scatter', mode: 'lines', line: { color: '#ef5350', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
          { x: [dates[0], dates[dates.length - 1]], y: [20, 20], type: 'scatter', mode: 'lines', line: { color: '#26A69A', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `BressertDSS (${stochLen},${emaLen})`,
      }
    },
  },
  {
    type: 'cmf', label: 'Chaikin Money Flow', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 20 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const period = params.period
      const mfm = records.map(r => {
        const hl = r.high - r.low
        return hl > 0 ? ((r.close - r.low) - (r.high - r.close)) / hl : 0
      })
      const mfv = records.map((r, i) => mfm[i] * (r.volume || 0))
      const cmf = new Array(records.length).fill(null)
      for (let i = 0; i < records.length; i++) {
        const window = Math.min(period, i + 1)
        let sumMfv = 0, sumVol = 0
        for (let j = i - window + 1; j <= i; j++) {
          sumMfv += mfv[j]
          sumVol += (records[j].volume || 0)
        }
        cmf[i] = sumVol > 0 ? sumMfv / sumVol : 0
      }
      const colors = cmf.map(v => v != null && v >= 0 ? '#26A69A' : '#EF5350')
      return {
        mainTraces: [],
        subTraces: [{ x: dates, y: cmf, type: 'bar', name: 'CMF', marker: { color: colors }, showlegend: false }],
        subTitle: `Chaikin Money Flow (${period})`,
      }
    },
  },
  {
    type: 'chaikin_osc', label: 'Chaikin Oscillator', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { fast: 3, slow: 10 },
    paramFields: [
      { key: 'fast', label: 'Fast', type: 'number', min: 1, max: 50 },
      { key: 'slow', label: 'Slow', type: 'number', min: 1, max: 50 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const adl = new Array(records.length).fill(0)
      let cumAD = 0
      for (let i = 0; i < records.length; i++) {
        const r = records[i]
        const hl = r.high - r.low
        const mfm = hl > 0 ? ((r.close - r.low) - (r.high - r.close)) / hl : 0
        cumAD += mfm * (r.volume || 0)
        adl[i] = cumAD
      }
      const emaFast = ema(adl, params.fast)
      const emaSlow = ema(adl, params.slow)
      const osc = adl.map((_, i) => emaFast[i] != null && emaSlow[i] != null ? emaFast[i] - emaSlow[i] : null)
      const colors = osc.map(v => v != null && v >= 0 ? '#26A69A' : '#EF5350')
      return {
        mainTraces: [],
        subTraces: [{ x: dates, y: osc, type: 'bar', name: 'Chaikin Osc', marker: { color: colors }, showlegend: false }],
        subTitle: `Chaikin Oscillator (${params.fast},${params.slow})`,
      }
    },
  },
  {
    type: 'chop', label: 'Choppiness Index', group: 'Volatility', panel: 'lower',
    multi: false, defaultParams: { period: 14 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const period = params.period
      const tr = records.map((r, i) => {
        const prevClose = i > 0 ? records[i - 1].close : r.close
        return Math.max(r.high - r.low, Math.abs(r.high - prevClose), Math.abs(r.low - prevClose))
      })
      const chop = new Array(records.length).fill(null)
      for (let i = 0; i < records.length; i++) {
        const lookback = Math.min(period, i + 1)
        const log10Lb = Math.log10(lookback)
        let sumTR = 0, hh = -Infinity, ll = Infinity
        for (let j = i - lookback + 1; j <= i; j++) {
          sumTR += tr[j]
          if (records[j].high > hh) hh = records[j].high
          if (records[j].low < ll) ll = records[j].low
        }
        const range = hh - ll
        chop[i] = range > 0 ? 100 * Math.log10(sumTR / range) / log10Lb : 50
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: chop, type: 'scatter', mode: 'lines', name: `CHOP ${period}`, line: { color: '#29B6F6', width: 1.5 }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [61.8, 61.8], type: 'scatter', mode: 'lines', line: { color: '#ef5350', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
          { x: [dates[0], dates[dates.length - 1]], y: [38.2, 38.2], type: 'scatter', mode: 'lines', line: { color: '#26A69A', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `Choppiness Index (${period})`,
      }
    },
  },
  {
    type: 'ehlers_2pbf', label: 'Ehlers2PoleButterworthFilter', group: 'Moving Averages', panel: 'price',
    multi: true, defaultParams: { period: 14 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 200 }],
    compute(records, params, color) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const period = params.period
      const a = Math.exp(-Math.sqrt(2) * Math.PI / period)
      const b = 2 * a * Math.cos(Math.sqrt(2) * Math.PI / period)
      const c2 = b
      const c3 = -(a * a)
      const c1 = 1 - c2 - c3
      const filt = new Array(n).fill(null)
      if (n > 0) filt[0] = closes[0]
      if (n > 1) filt[1] = closes[1]
      for (let i = 2; i < n; i++) {
        filt[i] = c1 * (closes[i] + closes[i - 1]) / 2 + c2 * filt[i - 1] + c3 * filt[i - 2]
      }
      return {
        mainTraces: [{ x: dates, y: filt, type: 'scatter', mode: 'lines', name: `E2PBF ${period}`, line: { width: 1.5, color: color || '#00E5FF' } }],
        subTraces: [], subTitle: '',
      }
    },
  },
  {
    type: 'ehlers_ac', label: 'EhlersAutoCorrelation', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { lag: 10, hpPeriod: 48, window: 48 },
    paramFields: [
      { key: 'lag', label: 'Lag', type: 'number', min: 1, max: 100 },
      { key: 'hpPeriod', label: 'HP Period', type: 'number', min: 5, max: 200 },
      { key: 'window', label: 'Window', type: 'number', min: 10, max: 200 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { lag, hpPeriod, window } = params
      // Ehlers high-pass filter (detrend)
      const alpha1 = (Math.cos(0.707 * 2 * Math.PI / hpPeriod) + Math.sin(0.707 * 2 * Math.PI / hpPeriod) - 1) / Math.cos(0.707 * 2 * Math.PI / hpPeriod)
      const hp = new Array(n).fill(0)
      for (let i = 2; i < n; i++) {
        hp[i] = (1 - alpha1 / 2) * (1 - alpha1 / 2) * (closes[i] - 2 * closes[i - 1] + closes[i - 2]) + 2 * (1 - alpha1) * hp[i - 1] - (1 - alpha1) * (1 - alpha1) * hp[i - 2]
      }
      // Super smoother
      const ssP = 10
      const a = Math.exp(-Math.sqrt(2) * Math.PI / ssP)
      const b2 = 2 * a * Math.cos(Math.sqrt(2) * Math.PI / ssP)
      const c3 = -(a * a)
      const c1 = 1 - b2 - c3
      const filt = new Array(n).fill(0)
      for (let i = 2; i < n; i++) {
        filt[i] = c1 * (hp[i] + hp[i - 1]) / 2 + b2 * filt[i - 1] + c3 * filt[i - 2]
      }
      // Autocorrelation at specified lag — progressive window from bar 0
      const ac = new Array(n).fill(null)
      for (let i = lag; i < n; i++) {
        const w = Math.min(window, i - lag + 1)
        if (w < 2) { ac[i] = 0; continue }
        let sumXY = 0, sumX = 0, sumY = 0, sumX2 = 0, sumY2 = 0
        for (let j = 0; j < w; j++) {
          const x = filt[i - j]
          const y = filt[i - j - lag]
          sumXY += x * y
          sumX += x
          sumY += y
          sumX2 += x * x
          sumY2 += y * y
        }
        const denom = Math.sqrt((sumX2 - sumX * sumX / w) * (sumY2 - sumY * sumY / w))
        ac[i] = denom > 0 ? (sumXY - sumX * sumY / w) / denom : 0
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: ac, type: 'scatter', mode: 'lines', name: `AC (${lag})`, line: { color: '#76FF03', width: 1.5 }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [0.5, 0.5], type: 'scatter', mode: 'lines', line: { color: '#ef5350', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
          { x: [dates[0], dates[dates.length - 1]], y: [-0.5, -0.5], type: 'scatter', mode: 'lines', line: { color: '#26A69A', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
          { x: [dates[0], dates[dates.length - 1]], y: [0, 0], type: 'scatter', mode: 'lines', line: { color: '#555', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `EhlersAutoCorrelation (${lag},${hpPeriod},${window})`,
      }
    },
  },
  {
    type: 'ehlers_acp', label: 'EhlersAutoCorrelationPeriodogram', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { minPeriod: 8, maxPeriod: 48, hpPeriod: 48 },
    paramFields: [
      { key: 'minPeriod', label: 'Min Period', type: 'number', min: 2, max: 50 },
      { key: 'maxPeriod', label: 'Max Period', type: 'number', min: 10, max: 100 },
      { key: 'hpPeriod', label: 'HP Period', type: 'number', min: 5, max: 200 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { minPeriod, maxPeriod, hpPeriod } = params

      // Ehlers high-pass filter
      const alpha1 = (Math.cos(0.707 * 2 * Math.PI / hpPeriod) + Math.sin(0.707 * 2 * Math.PI / hpPeriod) - 1) / Math.cos(0.707 * 2 * Math.PI / hpPeriod)
      const hp = new Array(n).fill(0)
      for (let i = 2; i < n; i++) {
        hp[i] = (1 - alpha1 / 2) * (1 - alpha1 / 2) * (closes[i] - 2 * closes[i - 1] + closes[i - 2]) + 2 * (1 - alpha1) * hp[i - 1] - (1 - alpha1) * (1 - alpha1) * hp[i - 2]
      }
      // Super smoother
      const ssP = 10
      const a = Math.exp(-Math.sqrt(2) * Math.PI / ssP)
      const b2 = 2 * a * Math.cos(Math.sqrt(2) * Math.PI / ssP)
      const c3ss = -(a * a)
      const c1ss = 1 - b2 - c3ss
      const filt = new Array(n).fill(0)
      for (let i = 2; i < n; i++) {
        filt[i] = c1ss * (hp[i] + hp[i - 1]) / 2 + b2 * filt[i - 1] + c3ss * filt[i - 2]
      }

      // Dominant cycle via autocorrelation periodogram — progressive from bar 0
      const domCycle = new Array(n).fill(null)

      for (let i = 2; i < n; i++) {
        // Determine which candidate periods fit: we need i - (avgLen-1) - p >= 0
        const usableMax = Math.min(maxPeriod, i)
        if (usableMax < minPeriod) {
          domCycle[i] = minPeriod
          continue
        }
        const corrs = []
        for (let p = minPeriod; p <= usableMax; p++) {
          // max avgLen so that filt[i - j - p] stays >= 0: i - (avgLen-1) - p >= 0 => avgLen <= i - p + 1
          const avgLen = Math.min(maxPeriod, i - p + 1)
          if (avgLen < 2) continue
          let sumXY = 0, sumX = 0, sumY = 0, sumX2 = 0, sumY2 = 0
          for (let j = 0; j < avgLen; j++) {
            const x = filt[i - j]
            const y = filt[i - j - p]
            sumXY += x * y
            sumX += x
            sumY += y
            sumX2 += x * x
            sumY2 += y * y
          }
          const denom = Math.sqrt((sumX2 - sumX * sumX / avgLen) * (sumY2 - sumY * sumY / avgLen))
          const r = denom > 0 ? (sumXY - sumX * sumY / avgLen) / denom : 0
          corrs.push({ period: p, r: Math.max(r, 0) })
        }
        if (corrs.length === 0) {
          domCycle[i] = minPeriod
          continue
        }
        let num = 0, den = 0
        for (const c of corrs) {
          const w = c.r * c.r
          num += c.period * w
          den += w
        }
        domCycle[i] = den > 0 ? num / den : (minPeriod + usableMax) / 2
      }

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: domCycle, type: 'scatter', mode: 'lines', name: 'Dominant Cycle', line: { color: '#FFD740', width: 1.5 }, showlegend: false },
        ],
        subTitle: `EhlersACPeriodogram (${minPeriod}-${maxPeriod})`,
      }
    },
  },
  {
    type: 'ehlers_hp', label: 'EhlersHighpassFilter', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 48 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 5, max: 200 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const period = params.period
      const alpha1 = (Math.cos(0.707 * 2 * Math.PI / period) + Math.sin(0.707 * 2 * Math.PI / period) - 1) / Math.cos(0.707 * 2 * Math.PI / period)
      const hp = new Array(n).fill(null)
      if (n > 0) hp[0] = 0
      if (n > 1) hp[1] = 0
      for (let i = 2; i < n; i++) {
        hp[i] = (1 - alpha1 / 2) * (1 - alpha1 / 2) * (closes[i] - 2 * closes[i - 1] + closes[i - 2]) + 2 * (1 - alpha1) * hp[i - 1] - (1 - alpha1) * (1 - alpha1) * hp[i - 2]
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: hp, type: 'scatter', mode: 'lines', name: `HP (${period})`, line: { color: '#FF4081', width: 1.5 }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [0, 0], type: 'scatter', mode: 'lines', line: { color: '#555', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `EhlersHighpassFilter (${period})`,
      }
    },
  },
  {
    type: 'ehlers_stoch', label: 'EhlersStochastic', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 14 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const period = params.period
      // Ehlers 2-pole Butterworth filter (super smoother)
      const a = Math.exp(-Math.sqrt(2) * Math.PI / period)
      const b = 2 * a * Math.cos(Math.sqrt(2) * Math.PI / period)
      const c2 = b
      const c3 = -(a * a)
      const c1 = 1 - c2 - c3
      // Apply super smoother to close
      const filt = new Array(n).fill(0)
      filt[0] = closes[0]
      if (n > 1) filt[1] = closes[1]
      for (let i = 2; i < n; i++) {
        filt[i] = c1 * (closes[i] + closes[i - 1]) / 2 + c2 * filt[i - 1] + c3 * filt[i - 2]
      }
      // Stochastic of the filtered data
      const stoch = new Array(n).fill(null)
      for (let i = period - 1; i < n; i++) {
        let hh = -Infinity, ll = Infinity
        for (let j = i - period + 1; j <= i; j++) {
          if (filt[j] > hh) hh = filt[j]
          if (filt[j] < ll) ll = filt[j]
        }
        const range = hh - ll
        stoch[i] = range > 0 ? (filt[i] - ll) / range * 100 : 50
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: stoch, type: 'scatter', mode: 'lines', name: `Ehlers Stoch (${period})`, line: { color: '#00E5FF', width: 1.5 }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [80, 80], type: 'scatter', mode: 'lines', line: { color: '#ef5350', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
          { x: [dates[0], dates[dates.length - 1]], y: [20, 20], type: 'scatter', mode: 'lines', line: { color: '#26A69A', width: 1, dash: 'dash' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `EhlersStochastic (${period})`,
      }
    },
  },
  {
    type: 'ehlers_ssf', label: 'EhlersSuperSmoothFilter', group: 'Moving Averages', panel: 'price',
    multi: true, defaultParams: { period: 20 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 200 }],
    compute(records, params, color) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const period = params.period
      const a = Math.exp(-Math.sqrt(2) * Math.PI / period)
      const b = 2 * a * Math.cos(Math.sqrt(2) * Math.PI / period)
      const c2 = b
      const c3 = -(a * a)
      const c1 = 1 - c2 - c3
      const filt = new Array(n).fill(null)
      if (n > 0) filt[0] = closes[0]
      if (n > 1) filt[1] = closes[1]
      for (let i = 2; i < n; i++) {
        filt[i] = c1 * (closes[i] + closes[i - 1]) / 2 + c2 * filt[i - 1] + c3 * filt[i - 2]
      }
      return {
        mainTraces: [{ x: dates, y: filt, type: 'scatter', mode: 'lines', name: `SSF ${period}`, line: { width: 1.5, color: color || '#18FFFF' } }],
        subTraces: [], subTitle: '',
      }
    },
  },
  {
    type: 'elder_impulse', label: 'EldersImpulseSystem', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { emaPeriod: 13, macdFast: 12, macdSlow: 26, macdSignal: 9 },
    paramFields: [
      { key: 'emaPeriod', label: 'EMA', type: 'number', min: 1, max: 100 },
      { key: 'macdFast', label: 'MACD Fast', type: 'number', min: 1, max: 100 },
      { key: 'macdSlow', label: 'MACD Slow', type: 'number', min: 1, max: 100 },
      { key: 'macdSignal', label: 'Signal', type: 'number', min: 1, max: 100 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const { emaPeriod, macdFast, macdSlow, macdSignal } = params
      // EMA of close
      const emaLine = ema(closes, emaPeriod)
      // MACD histogram
      const emaF = ema(closes, macdFast)
      const emaS = ema(closes, macdSlow)
      const macdLine = closes.map((_, i) => emaF[i] != null && emaS[i] != null ? emaF[i] - emaS[i] : 0)
      const sigLine = ema(macdLine, macdSignal)
      const hist = macdLine.map((v, i) => sigLine[i] != null ? v - sigLine[i] : 0)
      // Impulse: +1 green, -1 red, 0 neutral
      const impulse = new Array(closes.length).fill(0)
      const colors = new Array(closes.length).fill('#2196F3')
      for (let i = 1; i < closes.length; i++) {
        const emaRising = emaLine[i] != null && emaLine[i - 1] != null && emaLine[i] > emaLine[i - 1]
        const emaFalling = emaLine[i] != null && emaLine[i - 1] != null && emaLine[i] < emaLine[i - 1]
        const histRising = hist[i] > hist[i - 1]
        const histFalling = hist[i] < hist[i - 1]
        if (emaRising && histRising) {
          impulse[i] = 1
          colors[i] = '#26A69A'
        } else if (emaFalling && histFalling) {
          impulse[i] = -1
          colors[i] = '#EF5350'
        } else {
          impulse[i] = 0
          colors[i] = '#2196F3'
        }
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: impulse, type: 'bar', name: 'Impulse', marker: { color: colors }, showlegend: false },
        ],
        subTitle: `Elder Impulse (${emaPeriod},${macdFast},${macdSlow},${macdSignal})`,
      }
    },
  },
  {
    type: 'elliott_osc', label: 'Elliott Wave Oscillator', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { fast: 5, slow: 34 },
    paramFields: [
      { key: 'fast', label: 'Fast', type: 'number', min: 1, max: 50 },
      { key: 'slow', label: 'Slow', type: 'number', min: 1, max: 100 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const smaFast = sma(closes, params.fast)
      const smaSlow = sma(closes, params.slow)
      const osc = closes.map((_, i) => smaFast[i] - smaSlow[i])
      const colors = osc.map((v, i) => {
        if (v == null) return '#999'
        const prev = i > 0 ? osc[i - 1] : null
        if (prev == null) return v >= 0 ? '#26A69A' : '#EF5350'
        return v >= prev ? '#26A69A' : '#EF5350'
      })
      return {
        mainTraces: [],
        subTraces: [{ x: dates, y: osc, type: 'bar', name: 'EWO', marker: { color: colors }, showlegend: false }],
        subTitle: `Elliott Wave Osc (${params.fast},${params.slow})`,
      }
    },
  },
  {
    type: 'ema', label: 'ExpMovingAvg', group: 'Moving Averages', panel: 'price',
    multi: true, defaultParams: { period: 20 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 500 }],
    compute(records, params, color) {
      const vals = ema(records.map(r => r.close), params.period)
      return {
        mainTraces: [{ x: records.map(r => r.date), y: vals, type: 'scatter', mode: 'lines', name: `EMA ${params.period}`, line: { width: 1.5, color: color || '#2EC4B6' } }],
        subTraces: [], subTitle: '',
      }
    },
  },
  {
    type: 'fir_hamming', label: 'FIR_Hamming', group: 'Moving Averages', panel: 'price',
    multi: true, defaultParams: { period: 20 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 3, max: 200 }],
    compute(records, params, color) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const period = params.period
      // Build Hamming window coefficients
      const coeffs = []
      let sum = 0
      for (let k = 0; k < period; k++) {
        const w = 0.54 - 0.46 * Math.cos(2 * Math.PI * k / (period - 1))
        coeffs.push(w)
        sum += w
      }
      // Normalize
      for (let k = 0; k < period; k++) coeffs[k] /= sum
      // Apply FIR filter with warm-up
      const filt = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        const w = Math.min(period, i + 1)
        let val = 0, wSum = 0
        for (let j = 0; j < w; j++) {
          val += closes[i - j] * coeffs[j]
          wSum += coeffs[j]
        }
        filt[i] = val / wSum
      }
      return {
        mainTraces: [{ x: dates, y: filt, type: 'scatter', mode: 'lines', name: `Hamming ${period}`, line: { width: 1.5, color: color || '#F06292' } }],
        subTraces: [], subTitle: '',
      }
    },
  },
  {
    type: 'fm_demod', label: 'FM_Demodulator', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { hpPeriod: 48, ssPeriod: 10 },
    paramFields: [
      { key: 'hpPeriod', label: 'HP Period', type: 'number', min: 5, max: 200 },
      { key: 'ssPeriod', label: 'SS Period', type: 'number', min: 2, max: 50 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { hpPeriod, ssPeriod } = params
      // High-pass filter
      const alpha1 = (Math.cos(0.707 * 2 * Math.PI / hpPeriod) + Math.sin(0.707 * 2 * Math.PI / hpPeriod) - 1) / Math.cos(0.707 * 2 * Math.PI / hpPeriod)
      const hp = new Array(n).fill(0)
      for (let i = 2; i < n; i++) {
        hp[i] = (1 - alpha1 / 2) * (1 - alpha1 / 2) * (closes[i] - 2 * closes[i - 1] + closes[i - 2]) + 2 * (1 - alpha1) * hp[i - 1] - (1 - alpha1) * (1 - alpha1) * hp[i - 2]
      }
      // Super smoother
      const a = Math.exp(-Math.sqrt(2) * Math.PI / ssPeriod)
      const b2 = 2 * a * Math.cos(Math.sqrt(2) * Math.PI / ssPeriod)
      const c3 = -(a * a)
      const c1 = 1 - b2 - c3
      const filt = new Array(n).fill(0)
      for (let i = 2; i < n; i++) {
        filt[i] = c1 * (hp[i] + hp[i - 1]) / 2 + b2 * filt[i - 1] + c3 * filt[i - 2]
      }
      // Hilbert transform approximation for I and Q
      const inPhase = new Array(n).fill(0)
      const quad = new Array(n).fill(0)
      for (let i = 7; i < n; i++) {
        // Compute quadrature using Hilbert FIR coefficients
        quad[i] = (filt[i] - filt[i - 6]) * (0.707 + 0.007 * (filt[i] - filt[i - 6]))
        inPhase[i] = filt[i - 3]
      }
      // Smooth I and Q
      const smoothI = new Array(n).fill(0)
      const smoothQ = new Array(n).fill(0)
      for (let i = 1; i < n; i++) {
        smoothI[i] = 0.15 * inPhase[i] + 0.85 * smoothI[i - 1]
        smoothQ[i] = 0.15 * quad[i] + 0.85 * smoothQ[i - 1]
      }
      // Phase angle and FM demodulation (delta phase)
      const fm = new Array(n).fill(null)
      let prevPhase = 0
      for (let i = 7; i < n; i++) {
        let phase = 0
        if (Math.abs(smoothI[i]) > 0.001) {
          phase = Math.atan2(smoothQ[i], smoothI[i]) * 180 / Math.PI
        }
        // Unwrap phase and compute delta
        let delta = phase - prevPhase
        if (delta < -180) delta += 360
        if (delta > 180) delta -= 360
        fm[i] = delta
        prevPhase = phase
      }
      // Smooth the output
      const smoothFm = new Array(n).fill(null)
      for (let i = 8; i < n; i++) {
        smoothFm[i] = fm[i] != null && fm[i - 1] != null ? 0.2 * fm[i] + 0.8 * (smoothFm[i - 1] || 0) : null
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: smoothFm, type: 'scatter', mode: 'lines', name: 'FM Demod', line: { color: '#EA80FC', width: 1.5 }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [0, 0], type: 'scatter', mode: 'lines', line: { color: '#555', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `FM Demodulator (${hpPeriod},${ssPeriod})`,
      }
    },
  },
  {
    type: 'force_index', label: 'ForceIndex', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 13 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const n = records.length
      // Raw Force Index = (Close - PrevClose) * Volume
      const rawFI = new Array(n).fill(0)
      for (let i = 1; i < n; i++) {
        rawFI[i] = (records[i].close - records[i - 1].close) * (records[i].volume || 0)
      }
      // Smooth with EMA
      const fi = ema(rawFI, params.period)
      const colors = fi.map(v => v != null && v >= 0 ? '#26A69A' : '#EF5350')
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: fi, type: 'bar', name: `Force (${params.period})`, marker: { color: colors }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [0, 0], type: 'scatter', mode: 'lines', line: { color: '#555', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `ForceIndex (${params.period})`,
      }
    },
  },
  {
    type: 'fw_dpo_mobo', label: 'FW_DPO_MOBO', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { dpoPeriod: 20, moboLength: 10, numDevs: 0.8 },
    paramFields: [
      { key: 'dpoPeriod', label: 'DPO Period', type: 'number', min: 2, max: 100 },
      { key: 'moboLength', label: 'MOBO Length', type: 'number', min: 2, max: 100 },
      { key: 'numDevs', label: 'Num Devs', type: 'number', min: 0.1, max: 5 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { dpoPeriod, moboLength, numDevs } = params
      // DPO = Close - SMA(dpoPeriod) shifted back by dpoPeriod/2 + 1
      const smaVals = sma(closes, dpoPeriod)
      const shift = Math.floor(dpoPeriod / 2) + 1
      const dpo = new Array(n).fill(null)
      for (let i = shift; i < n; i++) {
        if (smaVals[i - shift] != null) dpo[i] = closes[i] - smaVals[i - shift]
      }
      // MOBO bands: SMA and StdDev of DPO over moboLength
      const upper = new Array(n).fill(null)
      const lower = new Array(n).fill(null)
      const mid = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        if (dpo[i] == null) continue
        const w = Math.min(moboLength, i + 1)
        let sum = 0, cnt = 0
        for (let j = i - w + 1; j <= i; j++) {
          if (dpo[j] != null) { sum += dpo[j]; cnt++ }
        }
        if (cnt === 0) continue
        const avg = sum / cnt
        let sumSq = 0
        for (let j = i - w + 1; j <= i; j++) {
          if (dpo[j] != null) sumSq += (dpo[j] - avg) ** 2
        }
        const sd = Math.sqrt(sumSq / cnt)
        mid[i] = avg
        upper[i] = avg + numDevs * sd
        lower[i] = avg - numDevs * sd
      }
      // Color DPO bars: green above upper, red below lower, blue in between
      const colors = dpo.map((v, i) => {
        if (v == null) return '#999'
        if (upper[i] != null && v > upper[i]) return '#26A69A'
        if (lower[i] != null && v < lower[i]) return '#EF5350'
        return '#2196F3'
      })
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: dpo, type: 'bar', name: 'DPO', marker: { color: colors }, showlegend: false },
          { x: dates, y: upper, type: 'scatter', mode: 'lines', name: 'MOBO Upper', line: { color: '#ef5350', width: 1, dash: 'dash' }, showlegend: false },
          { x: dates, y: lower, type: 'scatter', mode: 'lines', name: 'MOBO Lower', line: { color: '#26A69A', width: 1, dash: 'dash' }, showlegend: false },
        ],
        subTitle: `DPO MOBO (${dpoPeriod},${moboLength},${numDevs})`,
      }
    },
  },
  {
    type: 'fw_fisher', label: 'FW_FisherTransform', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 10 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 2, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const period = params.period
      // Normalize close to -1..1 range over lookback period
      const norm = new Array(n).fill(0)
      let prevNorm = 0
      for (let i = 0; i < n; i++) {
        const w = Math.min(period, i + 1)
        let hh = -Infinity, ll = Infinity
        for (let j = i - w + 1; j <= i; j++) {
          if (closes[j] > hh) hh = closes[j]
          if (closes[j] < ll) ll = closes[j]
        }
        const range = hh - ll
        let val = range > 0 ? 2 * ((closes[i] - ll) / range - 0.5) : 0
        // Smooth
        val = 0.33 * val + 0.67 * prevNorm
        // Clamp to avoid infinity in log
        if (val > 0.99) val = 0.99
        if (val < -0.99) val = -0.99
        norm[i] = val
        prevNorm = val
      }
      // Fisher Transform: 0.5 * ln((1+x)/(1-x))
      const fisher = new Array(n).fill(null)
      const signal = new Array(n).fill(null)
      let prevFisher = 0
      for (let i = 0; i < n; i++) {
        const ft = 0.5 * Math.log((1 + norm[i]) / (1 - norm[i])) + 0.5 * prevFisher
        fisher[i] = ft
        signal[i] = prevFisher
        prevFisher = ft
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: fisher, type: 'scatter', mode: 'lines', name: 'Fisher', line: { color: '#00E676', width: 1.5 }, showlegend: false },
          { x: dates, y: signal, type: 'scatter', mode: 'lines', name: 'Signal', line: { color: '#FF5252', width: 1.5, dash: 'dash' }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [0, 0], type: 'scatter', mode: 'lines', line: { color: '#555', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `FW_FisherTransform (${period})`,
      }
    },
  },
  {
    type: 'hist_vol', label: 'HistoricalVolatility', group: 'Volatility', panel: 'lower',
    multi: false, defaultParams: { period: 20, annualize: 252 },
    paramFields: [
      { key: 'period', label: 'Period', type: 'number', min: 2, max: 200 },
      { key: 'annualize', label: 'Trading Days', type: 'number', min: 1, max: 365 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { period, annualize } = params
      // Log returns
      const logRet = new Array(n).fill(0)
      for (let i = 1; i < n; i++) {
        logRet[i] = closes[i - 1] > 0 ? Math.log(closes[i] / closes[i - 1]) : 0
      }
      // Rolling std dev of log returns, annualized, as percentage
      const hv = new Array(n).fill(null)
      for (let i = period; i < n; i++) {
        let sum = 0, sumSq = 0
        for (let j = i - period + 1; j <= i; j++) {
          sum += logRet[j]
          sumSq += logRet[j] * logRet[j]
        }
        const mean = sum / period
        const variance = sumSq / period - mean * mean
        hv[i] = Math.sqrt(Math.max(0, variance) * annualize) * 100
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: hv, type: 'scatter', mode: 'lines', name: `HV ${period}`, line: { color: '#FF6E40', width: 1.5 }, showlegend: false },
        ],
        subTitle: `Historical Volatility (${period}d, ${annualize}d ann.)`,
      }
    },
  },
  {
    type: 'hma', label: 'HullMovingAvg', group: 'Moving Averages', panel: 'price',
    multi: true, defaultParams: { period: 20 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 2, max: 500 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const period = params.period
      // WMA helper (weighted moving average)
      const wma = (arr, len) => {
        const out = new Array(arr.length).fill(null)
        for (let i = 0; i < arr.length; i++) {
          const w = Math.min(len, i + 1)
          let sum = 0, wSum = 0
          for (let j = 0; j < w; j++) {
            const weight = w - j
            sum += arr[i - j] * weight
            wSum += weight
          }
          out[i] = sum / wSum
        }
        return out
      }
      // HMA = WMA(2*WMA(n/2) - WMA(n), sqrt(n))
      const halfLen = Math.max(1, Math.floor(period / 2))
      const sqrtLen = Math.max(1, Math.round(Math.sqrt(period)))
      const wmaHalf = wma(closes, halfLen)
      const wmaFull = wma(closes, period)
      const diff = closes.map((_, i) => wmaHalf[i] != null && wmaFull[i] != null ? 2 * wmaHalf[i] - wmaFull[i] : closes[i])
      const hull = wma(diff, sqrtLen)

      // Split into colored segments: green when rising, red when falling
      const traces = []
      let segStart = 0
      for (let i = 1; i <= n; i++) {
        const prevRising = i > 1 && hull[i - 1] != null && hull[i - 2] != null ? hull[i - 1] >= hull[i - 2] : true
        const currRising = i < n && hull[i] != null && hull[i - 1] != null ? hull[i] >= hull[i - 1] : prevRising
        if (currRising !== prevRising || i === n) {
          // Close out segment
          const end = Math.min(i, n - 1)
          const segDates = dates.slice(segStart, end + 1)
          const segVals = hull.slice(segStart, end + 1)
          const color = prevRising ? '#26A69A' : '#EF5350'
          traces.push({
            x: segDates, y: segVals, type: 'scatter', mode: 'lines',
            name: `HMA ${period}`,
            line: { width: 2, color },
            showlegend: traces.length === 0,
            legendgroup: `hma_${period}`,
          })
          segStart = i - 1 // overlap by 1 for continuity
        }
      }
      return { mainTraces: traces, subTraces: [], subTitle: '' }
    },
  },
  {
    type: 'ichimoku', label: 'IchimokuCloud', group: 'Trend', panel: 'price',
    multi: false, defaultParams: { tenkan: 9, kijun: 26, senkou: 52 },
    paramFields: [
      { key: 'tenkan', label: 'Tenkan (Conversion)', type: 'number', min: 2, max: 100 },
      { key: 'kijun', label: 'Kijun (Base)', type: 'number', min: 2, max: 100 },
      { key: 'senkou', label: 'Senkou B Period', type: 'number', min: 2, max: 200 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { tenkan: tp, kijun: kp, senkou: sp } = params
      const displacement = kp

      // Donchian midline helper
      const donchian = (len) => {
        const out = new Array(n).fill(null)
        for (let i = len - 1; i < n; i++) {
          let hh = -Infinity, ll = Infinity
          for (let j = i - len + 1; j <= i; j++) { hh = Math.max(hh, highs[j]); ll = Math.min(ll, lows[j]) }
          out[i] = (hh + ll) / 2
        }
        return out
      }

      const tenkanSen = donchian(tp)
      const kijunSen = donchian(kp)

      // Senkou Span A = (Tenkan + Kijun) / 2, displaced forward
      // Senkou Span B = Donchian(senkou period) / 2, displaced forward
      const senkouBRaw = donchian(sp)

      // Build displaced dates (extend into future)
      const extDates = [...dates]
      if (n > 1) {
        const lastDate = new Date(dates[n - 1])
        for (let i = 1; i <= displacement; i++) {
          const d = new Date(lastDate)
          d.setDate(d.getDate() + i)
          extDates.push(d.toISOString().split('T')[0])
        }
      }

      const spanA = new Array(n + displacement).fill(null)
      const spanB = new Array(n + displacement).fill(null)
      for (let i = 0; i < n; i++) {
        if (tenkanSen[i] != null && kijunSen[i] != null) spanA[i + displacement] = (tenkanSen[i] + kijunSen[i]) / 2
        if (senkouBRaw[i] != null) spanB[i + displacement] = senkouBRaw[i]
      }

      // Chikou Span = close displaced backwards
      const chikou = new Array(n).fill(null)
      for (let i = 0; i < n - displacement; i++) chikou[i] = closes[i + displacement]

      return {
        mainTraces: [
          { x: dates, y: tenkanSen, type: 'scatter', mode: 'lines', name: 'Tenkan', line: { color: '#2962FF', width: 1 }, showlegend: false },
          { x: dates, y: kijunSen, type: 'scatter', mode: 'lines', name: 'Kijun', line: { color: '#E91E63', width: 1 }, showlegend: false },
          { x: dates, y: chikou, type: 'scatter', mode: 'lines', name: 'Chikou', line: { color: '#9C27B0', width: 1, dash: 'dot' }, showlegend: false },
          { x: extDates, y: spanA, type: 'scatter', mode: 'lines', name: 'Senkou A', line: { color: '#4CAF50', width: 1 }, showlegend: false },
          { x: extDates, y: spanB, type: 'scatter', mode: 'lines', name: 'Senkou B', line: { color: '#FF5722', width: 1 }, fill: 'tonexty', fillcolor: 'rgba(76,175,80,0.15)', showlegend: false },
        ],
        subTraces: [],
      }
    },
  },
  {
    type: 'implied_vol', label: 'ImpliedVolatility', group: 'Volatility', panel: 'lower',
    multi: false, defaultParams: { hvPeriod: 20, annualize: 252 },
    paramFields: [
      { key: 'hvPeriod', label: 'HV Period', type: 'number', min: 2, max: 200 },
      { key: 'annualize', label: 'Trading Days', type: 'number', min: 1, max: 365 },
    ],
    compute(records, params, _color, extra) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { hvPeriod, annualize } = params
      const iv = extra?.ivData

      // HV line for comparison
      const logRet = new Array(n).fill(0)
      for (let i = 1; i < n; i++) {
        logRet[i] = closes[i - 1] > 0 ? Math.log(closes[i] / closes[i - 1]) : 0
      }
      const hv = new Array(n).fill(null)
      for (let i = hvPeriod; i < n; i++) {
        let sum = 0, sumSq = 0
        for (let j = i - hvPeriod + 1; j <= i; j++) {
          sum += logRet[j]
          sumSq += logRet[j] * logRet[j]
        }
        const mean = sum / hvPeriod
        const variance = sumSq / hvPeriod - mean * mean
        hv[i] = Math.sqrt(Math.max(0, variance) * annualize) * 100
      }

      const traces = [
        { x: dates, y: hv, type: 'scatter', mode: 'lines', name: `HV ${hvPeriod}`, line: { color: '#FF6E40', width: 1.5 }, showlegend: false },
      ]

      // ATM IV as horizontal reference line
      if (iv?.atm_iv) {
        traces.push({
          x: [dates[0], dates[dates.length - 1]], y: [iv.atm_iv, iv.atm_iv],
          type: 'scatter', mode: 'lines',
          name: `ATM IV ${iv.atm_iv}%`,
          line: { color: '#B388FF', width: 2, dash: 'dash' },
          showlegend: false,
        })
        // Call IV line
        if (iv.call_iv) {
          traces.push({
            x: [dates[0], dates[dates.length - 1]], y: [iv.call_iv, iv.call_iv],
            type: 'scatter', mode: 'lines',
            name: `Call IV ${iv.call_iv}%`,
            line: { color: '#69F0AE', width: 1, dash: 'dot' },
            showlegend: false,
          })
        }
        // Put IV line
        if (iv.put_iv) {
          traces.push({
            x: [dates[0], dates[dates.length - 1]], y: [iv.put_iv, iv.put_iv],
            type: 'scatter', mode: 'lines',
            name: `Put IV ${iv.put_iv}%`,
            line: { color: '#FF8A80', width: 1, dash: 'dot' },
            showlegend: false,
          })
        }
      }

      const ivLabel = iv?.atm_iv ? ` | ATM IV: ${iv.atm_iv}%` : ' | IV: N/A'
      return {
        mainTraces: [],
        subTraces: traces,
        subTitle: `IV vs HV (${hvPeriod}d)${ivLabel}`,
      }
    },
  },
  {
    type: 'keltner', label: 'KeltnerChannels', group: 'Volatility', panel: 'price',
    multi: false, defaultParams: { period: 20, atrPeriod: 10, multiplier: 1.5 },
    paramFields: [
      { key: 'period', label: 'EMA Period', type: 'number', min: 2, max: 200 },
      { key: 'atrPeriod', label: 'ATR Period', type: 'number', min: 1, max: 100 },
      { key: 'multiplier', label: 'Multiplier', type: 'number', min: 0.1, max: 10, step: 0.1 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const n = closes.length
      const { period, atrPeriod, multiplier } = params

      // EMA of close
      const emaLine = ema(closes, period)

      // ATR calculation
      const tr = []
      for (let i = 0; i < n; i++) {
        if (i === 0) { tr.push(highs[i] - lows[i]); continue }
        tr.push(Math.max(highs[i] - lows[i], Math.abs(highs[i] - closes[i - 1]), Math.abs(lows[i] - closes[i - 1])))
      }
      // EMA of TR for ATR
      const atr = ema(tr, atrPeriod)

      const upper = [], lower = [], mid = []
      for (let i = 0; i < n; i++) {
        if (emaLine[i] == null || atr[i] == null) { upper.push(null); lower.push(null); mid.push(null); continue }
        mid.push(emaLine[i])
        upper.push(emaLine[i] + multiplier * atr[i])
        lower.push(emaLine[i] - multiplier * atr[i])
      }

      return {
        mainTraces: [
          { x: dates, y: upper, type: 'scatter', mode: 'lines', name: 'Keltner Upper', line: { color: '#42A5F5', width: 1 }, showlegend: false },
          { x: dates, y: mid, type: 'scatter', mode: 'lines', name: 'Keltner Mid', line: { color: '#FFA726', width: 1, dash: 'dash' }, showlegend: false },
          { x: dates, y: lower, type: 'scatter', mode: 'lines', name: 'Keltner Lower', line: { color: '#42A5F5', width: 1 }, showlegend: false },
        ],
        subTraces: [],
      }
    },
  },
  {
    type: 'linregchannel', label: 'LinearRegChannel', group: 'Trend', panel: 'price',
    multi: true, defaultParams: { period: 0 },
    paramFields: [
      { key: 'period', label: 'Period (0=all)', type: 'number', min: 0, max: 2000 },
    ],
    compute(records, params, color) {
      const dates = records.map(r => r.date)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const closes = records.map(r => r.close)
      const n = closes.length
      const lineColor = color || '#AB47BC'
      // period 0 means use all bars
      const period = params.period > 0 ? Math.min(params.period, n) : n

      if (n < 2) return { mainTraces: [], subTraces: [] }

      // Regression over the last `period` bars
      const startIdx = n - period
      let sumX = 0, sumY = 0, sumXY = 0, sumX2 = 0
      for (let j = 0; j < period; j++) {
        const y = closes[startIdx + j]
        sumX += j; sumY += y; sumXY += j * y; sumX2 += j * j
      }
      const slope = (period * sumXY - sumX * sumY) / (period * sumX2 - sumX * sumX)
      const intercept = (sumY - slope * sumX) / period

      // Find max deviation above and below using highs/lows to enclose all price
      let maxAbove = 0, maxBelow = 0
      for (let j = 0; j < period; j++) {
        const regVal = intercept + slope * j
        const aboveDev = highs[startIdx + j] - regVal
        const belowDev = regVal - lows[startIdx + j]
        if (aboveDev > maxAbove) maxAbove = aboveDev
        if (belowDev > maxBelow) maxBelow = belowDev
      }
      const channelWidth = Math.max(maxAbove, maxBelow)

      // Build arrays: null before channel, straight lines within channel
      const mid = new Array(n).fill(null)
      const upper = new Array(n).fill(null)
      const lower = new Array(n).fill(null)
      for (let j = 0; j < period; j++) {
        const regVal = intercept + slope * j
        mid[startIdx + j] = regVal
        upper[startIdx + j] = regVal + channelWidth
        lower[startIdx + j] = regVal - channelWidth
      }

      return {
        mainTraces: [
          { x: dates, y: upper, type: 'scatter', mode: 'lines', name: `LinReg Upper (${period})`, line: { color: lineColor, width: 1, dash: 'dot' }, showlegend: false },
          { x: dates, y: mid, type: 'scatter', mode: 'lines', name: `LinReg (${period})`, line: { color: lineColor, width: 2 }, showlegend: false },
          { x: dates, y: lower, type: 'scatter', mode: 'lines', name: `LinReg Lower (${period})`, line: { color: lineColor, width: 1, dash: 'dot' }, showlegend: false },
        ],
        subTraces: [],
      }
    },
  },
  {
    type: 'macd', label: 'MACD', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { fast: 12, slow: 26, signal: 9 },
    paramFields: [
      { key: 'fast', label: 'Fast', type: 'number', min: 1, max: 100 },
      { key: 'slow', label: 'Slow', type: 'number', min: 1, max: 100 },
      { key: 'signal', label: 'Signal', type: 'number', min: 1, max: 100 },
    ],
    compute: (records, params) => computeMacd(records, params),
  },
  {
    type: 'marketforecast', label: 'MarketForecast', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 14 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 2, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const n = closes.length
      const p = params.period

      // Stochastic helper: %K = (close - LL) / (HH - LL) * 100
      const stoch = (len) => {
        const out = new Array(n).fill(null)
        for (let i = len - 1; i < n; i++) {
          let hh = -Infinity, ll = Infinity
          for (let j = i - len + 1; j <= i; j++) { hh = Math.max(hh, highs[j]); ll = Math.min(ll, lows[j]) }
          out[i] = hh === ll ? 50 : ((closes[i] - ll) / (hh - ll)) * 100
        }
        return out
      }

      // SMA helper
      const smaArr = (arr, len) => {
        const out = new Array(n).fill(null)
        for (let i = len - 1; i < n; i++) {
          let sum = 0, count = 0
          for (let j = i - len + 1; j <= i; j++) { if (arr[j] != null) { sum += arr[j]; count++ } }
          out[i] = count > 0 ? sum / count : null
        }
        return out
      }

      // Momentum: fast stochastic (period)
      const momentum = stoch(p)
      // NearTerm: smoothed stochastic (period, 3-bar SMA)
      const nearTerm = smaArr(stoch(p), 3)
      // Intermediate: longer smoothed stochastic (period * 2, 5-bar SMA)
      const intermediate = smaArr(stoch(p * 2), 5)

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: momentum, type: 'scatter', mode: 'lines', name: 'Momentum', line: { color: '#00E676', width: 1.5 } },
          { x: dates, y: nearTerm, type: 'scatter', mode: 'lines', name: 'NearTerm', line: { color: '#2979FF', width: 1.5 } },
          { x: dates, y: intermediate, type: 'scatter', mode: 'lines', name: 'Intermediate', line: { color: '#FF5252', width: 1.5 } },
        ],
        subTitle: `MarketForecast (${p})`,
        shapes: [
          { type: 'line', y0: 80, y1: 80, x0: 0, x1: 1, xref: 'paper', line: { color: '#888', width: 1, dash: 'dot' } },
          { type: 'line', y0: 20, y1: 20, x0: 0, x1: 1, xref: 'paper', line: { color: '#888', width: 1, dash: 'dot' } },
        ],
      }
    },
  },
  {
    type: 'moneyflow', label: 'MoneyFlowIndex', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 14 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const volumes = records.map(r => r.volume || 0)
      const n = closes.length
      const p = params.period

      // Money Flow Index (MFI) - volume-weighted RSI
      // Typical price = (H + L + C) / 3
      // Raw MF = TP * Volume
      // MFI = 100 - 100 / (1 + positive MF / negative MF)
      const tp = closes.map((c, i) => (highs[i] + lows[i] + c) / 3)
      const rawMF = tp.map((t, i) => t * volumes[i])

      const mfi = new Array(n).fill(null)
      for (let i = p; i < n; i++) {
        let posMF = 0, negMF = 0
        for (let j = i - p + 1; j <= i; j++) {
          if (tp[j] > tp[j - 1]) posMF += rawMF[j]
          else if (tp[j] < tp[j - 1]) negMF += rawMF[j]
        }
        mfi[i] = negMF === 0 ? 100 : 100 - 100 / (1 + posMF / negMF)
      }

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: mfi, type: 'scatter', mode: 'lines', name: 'MFI', line: { color: '#FFD740', width: 1.5 } },
        ],
        subTitle: `MoneyFlow (${p})`,
        shapes: [
          { type: 'line', y0: 80, y1: 80, x0: 0, x1: 1, xref: 'paper', line: { color: '#888', width: 1, dash: 'dot' } },
          { type: 'line', y0: 20, y1: 20, x0: 0, x1: 1, xref: 'paper', line: { color: '#888', width: 1, dash: 'dot' } },
        ],
      }
    },
  },
  {
    type: 'obv', label: 'OnBalanceVolume', group: 'Volume', panel: 'lower',
    multi: false, defaultParams: {},
    paramFields: [],
    compute(records) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const volumes = records.map(r => r.volume || 0)
      const obv = [0]
      for (let i = 1; i < closes.length; i++) {
        if (closes[i] > closes[i - 1]) obv.push(obv[i - 1] + volumes[i])
        else if (closes[i] < closes[i - 1]) obv.push(obv[i - 1] - volumes[i])
        else obv.push(obv[i - 1])
      }
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: obv, type: 'scatter', mode: 'lines', name: 'OBV', line: { color: '#26C6DA', width: 1.5 } },
        ],
        subTitle: 'On Balance Volume',
      }
    },
  },
  {
    type: 'ray_bull_bear', label: 'RayBullBearPower', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 13 },
    paramFields: [{ key: 'period', label: 'EMA Period', type: 'number', min: 2, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const emaLine = ema(closes, params.period)

      // Bull Power = High - EMA, Bear Power = Low - EMA
      const bull = [], bear = []
      for (let i = 0; i < closes.length; i++) {
        if (emaLine[i] == null) { bull.push(null); bear.push(null); continue }
        bull.push(highs[i] - emaLine[i])
        bear.push(lows[i] - emaLine[i])
      }

      const bullColors = bull.map(v => v != null && v >= 0 ? 'rgba(38,166,154,0.7)' : 'rgba(239,83,80,0.7)')
      const bearColors = bear.map(v => v != null && v >= 0 ? 'rgba(38,166,154,0.7)' : 'rgba(239,83,80,0.7)')

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: bull, type: 'bar', name: 'Bull Power', marker: { color: bullColors }, showlegend: true },
          { x: dates, y: bear, type: 'bar', name: 'Bear Power', marker: { color: bearColors }, showlegend: true },
        ],
        subTitle: `Ray Bull/Bear Power (${params.period})`,
      }
    },
  },
  {
    type: 'rsi', label: 'RSI', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { period: 14 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 100 }],
    compute: (records, params) => computeRsi(records, params),
  },
  {
    type: 'stoch', label: 'Stochastic', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { kPeriod: 14, dPeriod: 3, smooth: 3 },
    paramFields: [
      { key: 'kPeriod', label: '%K Period', type: 'number', min: 1, max: 100 },
      { key: 'dPeriod', label: '%D Period', type: 'number', min: 1, max: 50 },
      { key: 'smooth', label: 'Smooth', type: 'number', min: 1, max: 50 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const { kPeriod, dPeriod, smooth } = params
      const n = records.length
      // Raw %K — progressive window from bar 0
      const rawK = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        const start = Math.max(0, i - kPeriod + 1)
        let hh = -Infinity, ll = Infinity
        for (let j = start; j <= i; j++) {
          if (records[j].high > hh) hh = records[j].high
          if (records[j].low < ll) ll = records[j].low
        }
        const range = hh - ll
        rawK[i] = range > 0 ? (records[i].close - ll) / range * 100 : 50
      }
      // Slow %K = SMA of raw %K (progressive)
      const slowK = sma(rawK, smooth)
      // %D = SMA of slow %K (progressive)
      const pctD = sma(slowK, dPeriod)
      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: slowK, type: 'scatter', mode: 'lines', name: `%K`, line: { color: '#2196F3', width: 1.5 }, showlegend: false },
          { x: dates, y: pctD, type: 'scatter', mode: 'lines', name: `%D`, line: { color: '#FF6D00', width: 1.5, dash: 'dash' }, showlegend: false },
          { x: [dates[0], dates[dates.length - 1]], y: [80, 80], type: 'scatter', mode: 'lines', line: { color: '#ef5350', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
          { x: [dates[0], dates[dates.length - 1]], y: [20, 20], type: 'scatter', mode: 'lines', line: { color: '#26A69A', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `Stochastic (${kPeriod},${dPeriod},${smooth})`,
      }
    },
  },
  {
    type: 'stoch_macd', label: 'StochasticMACD', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { fast: 12, slow: 26, signal: 9, stochPeriod: 45 },
    paramFields: [
      { key: 'fast', label: 'MACD Fast', type: 'number', min: 1, max: 100 },
      { key: 'slow', label: 'MACD Slow', type: 'number', min: 1, max: 100 },
      { key: 'signal', label: 'Signal', type: 'number', min: 1, max: 50 },
      { key: 'stochPeriod', label: 'Stoch Period', type: 'number', min: 2, max: 100 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { fast, slow, signal, stochPeriod } = params

      // Step 1: Compute MACD line (EMA starts from bar 0)
      const emaFast = ema(closes, fast)
      const emaSlow = ema(closes, slow)
      const macdLine = closes.map((_, i) => emaFast[i] != null && emaSlow[i] != null ? emaFast[i] - emaSlow[i] : null)

      // Step 2: Apply Stochastic to MACD line — progressive window from bar 0
      const stochMACD = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        if (macdLine[i] == null) continue
        const lookback = Math.min(stochPeriod, i + 1)
        let hh = -Infinity, ll = Infinity
        for (let j = i - lookback + 1; j <= i; j++) {
          if (macdLine[j] == null) continue
          if (macdLine[j] > hh) hh = macdLine[j]
          if (macdLine[j] < ll) ll = macdLine[j]
        }
        if (hh === -Infinity) continue
        stochMACD[i] = hh === ll ? 50 : ((macdLine[i] - ll) / (hh - ll)) * 100
      }

      // Step 3: Signal line = EMA of Stochastic MACD
      const validStoch = stochMACD.filter(v => v != null)
      const sigFull = ema(validStoch, signal)
      const sigLine = new Array(n).fill(null)
      let si = 0
      for (let i = 0; i < n; i++) { if (stochMACD[i] != null) { sigLine[i] = sigFull[si] || null; si++ } }

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: stochMACD, type: 'scatter', mode: 'lines', name: 'Stoch MACD', line: { color: '#2962FF', width: 1.5 } },
          { x: dates, y: sigLine, type: 'scatter', mode: 'lines', name: 'Signal', line: { color: '#FF6D00', width: 1.5, dash: 'dash' } },
          { x: [dates[0], dates[n - 1]], y: [80, 80], type: 'scatter', mode: 'lines', line: { color: '#ef5350', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
          { x: [dates[0], dates[n - 1]], y: [20, 20], type: 'scatter', mode: 'lines', line: { color: '#26A69A', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `StochMACD (${fast},${slow},${signal},${stochPeriod})`,
      }
    },
  },
  {
    type: 'sma', label: 'SimpleMovingAvg', group: 'Moving Averages', panel: 'price',
    multi: true, defaultParams: { period: 50 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 1, max: 500 }],
    compute(records, params, color) {
      const vals = sma(records.map(r => r.close), params.period)
      return {
        mainTraces: [{ x: records.map(r => r.date), y: vals, type: 'scatter', mode: 'lines', name: `SMA ${params.period}`, line: { width: 1.5, color: color || '#FF6B35' } }],
        subTraces: [], subTitle: '',
      }
    },
  },
  {
    type: 'ulcer_index', label: 'UlcerIndex', group: 'Volatility', panel: 'lower',
    multi: false, defaultParams: { period: 14 },
    paramFields: [{ key: 'period', label: 'Period', type: 'number', min: 2, max: 100 }],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const p = params.period
      const ui = new Array(n).fill(null)

      for (let i = 0; i < n; i++) {
        // Progressive window: use available bars from 0..i, up to period
        const start = Math.max(0, i - p + 1)
        const len = i - start + 1
        let maxClose = -Infinity
        for (let j = start; j <= i; j++) { if (closes[j] > maxClose) maxClose = closes[j] }
        let sumSq = 0
        for (let j = start; j <= i; j++) {
          const pctDD = ((closes[j] - maxClose) / maxClose) * 100
          sumSq += pctDD * pctDD
        }
        ui[i] = Math.sqrt(sumSq / len)
      }

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: ui, type: 'scatter', mode: 'lines', name: 'Ulcer Index', line: { color: '#CE93D8', width: 1.5 } },
        ],
        subTitle: `Ulcer Index (${p})`,
      }
    },
  },
  {
    type: 'ultimate_bands', label: 'UltimateBands', group: 'Volatility', panel: 'price',
    multi: false, defaultParams: { period: 14, multiplier: 2 },
    paramFields: [
      { key: 'period', label: 'Period', type: 'number', min: 2, max: 200 },
      { key: 'multiplier', label: 'Multiplier', type: 'number', min: 0.5, max: 5, step: 0.5 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const n = closes.length
      const { period, multiplier } = params

      // True Range
      const tr = []
      for (let i = 0; i < n; i++) {
        if (i === 0) { tr.push(highs[i] - lows[i]); continue }
        tr.push(Math.max(highs[i] - lows[i], Math.abs(highs[i] - closes[i - 1]), Math.abs(lows[i] - closes[i - 1])))
      }

      // EMA of close, EMA of TR
      const midLine = ema(closes, period)
      const atr = ema(tr, period)

      const upper = [], lower = [], mid = []
      for (let i = 0; i < n; i++) {
        if (midLine[i] == null || atr[i] == null) { upper.push(null); lower.push(null); mid.push(null); continue }
        mid.push(midLine[i])
        upper.push(midLine[i] + multiplier * atr[i])
        lower.push(midLine[i] - multiplier * atr[i])
      }

      return {
        mainTraces: [
          { x: dates, y: upper, type: 'scatter', mode: 'lines', name: 'UB Upper', line: { color: '#42A5F5', width: 1 }, showlegend: false },
          { x: dates, y: mid, type: 'scatter', mode: 'lines', name: 'UB Mid', line: { color: '#FFA726', width: 1, dash: 'dash' }, showlegend: false },
          { x: dates, y: lower, type: 'scatter', mode: 'lines', name: 'UB Lower', line: { color: '#42A5F5', width: 1 }, fill: 'tonexty', fillcolor: 'rgba(66,165,245,0.08)', showlegend: false },
        ],
        subTraces: [],
      }
    },
  },
  {
    type: 'ultimate_channels', label: 'UltimateChannels', group: 'Volatility', panel: 'price',
    multi: false, defaultParams: { period: 20 },
    paramFields: [
      { key: 'period', label: 'Period', type: 'number', min: 2, max: 200 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const closes = records.map(r => r.close)
      const n = closes.length
      const p = params.period

      // Upper channel = highest high over period, Lower = lowest low over period
      // Mid = (upper + lower) / 2
      const upper = new Array(n).fill(null)
      const lower = new Array(n).fill(null)
      const mid = new Array(n).fill(null)

      for (let i = p - 1; i < n; i++) {
        let hh = -Infinity, ll = Infinity
        for (let j = i - p + 1; j <= i; j++) {
          if (highs[j] > hh) hh = highs[j]
          if (lows[j] < ll) ll = lows[j]
        }
        upper[i] = hh
        lower[i] = ll
        mid[i] = (hh + ll) / 2
      }

      return {
        mainTraces: [
          { x: dates, y: upper, type: 'scatter', mode: 'lines', name: 'UC Upper', line: { color: '#26A69A', width: 1 }, showlegend: false },
          { x: dates, y: mid, type: 'scatter', mode: 'lines', name: 'UC Mid', line: { color: '#BDBDBD', width: 1, dash: 'dash' }, showlegend: false },
          { x: dates, y: lower, type: 'scatter', mode: 'lines', name: 'UC Lower', line: { color: '#EF5350', width: 1 }, fill: 'tonexty', fillcolor: 'rgba(189,189,189,0.06)', showlegend: false },
        ],
        subTraces: [],
      }
    },
  },
  {
    type: 'ultimate_osc', label: 'UltimateOscillator', group: 'Oscillators', panel: 'lower',
    multi: false, defaultParams: { p1: 7, p2: 14, p3: 28 },
    paramFields: [
      { key: 'p1', label: 'Period 1', type: 'number', min: 1, max: 50 },
      { key: 'p2', label: 'Period 2', type: 'number', min: 1, max: 100 },
      { key: 'p3', label: 'Period 3', type: 'number', min: 1, max: 200 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const n = closes.length
      const { p1, p2, p3 } = params

      // Buying Pressure = Close - Min(Low, Prior Close)
      // True Range = Max(High, Prior Close) - Min(Low, Prior Close)
      const bp = new Array(n).fill(0)
      const tr = new Array(n).fill(0)
      for (let i = 1; i < n; i++) {
        const minLC = Math.min(lows[i], closes[i - 1])
        const maxHC = Math.max(highs[i], closes[i - 1])
        bp[i] = closes[i] - minLC
        tr[i] = maxHC - minLC
      }

      // Rolling sums for each period — progressive window from bar 1
      const uo = new Array(n).fill(null)
      for (let i = 1; i < n; i++) {
        const s1 = Math.max(1, i - p1 + 1), s2 = Math.max(1, i - p2 + 1), s3 = Math.max(1, i - p3 + 1)
        let bpSum1 = 0, trSum1 = 0, bpSum2 = 0, trSum2 = 0, bpSum3 = 0, trSum3 = 0
        for (let j = s1; j <= i; j++) { bpSum1 += bp[j]; trSum1 += tr[j] }
        for (let j = s2; j <= i; j++) { bpSum2 += bp[j]; trSum2 += tr[j] }
        for (let j = s3; j <= i; j++) { bpSum3 += bp[j]; trSum3 += tr[j] }
        const avg1 = trSum1 > 0 ? bpSum1 / trSum1 : 0
        const avg2 = trSum2 > 0 ? bpSum2 / trSum2 : 0
        const avg3 = trSum3 > 0 ? bpSum3 / trSum3 : 0
        uo[i] = ((4 * avg1 + 2 * avg2 + avg3) / 7) * 100
      }

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: uo, type: 'scatter', mode: 'lines', name: 'UO', line: { color: '#7E57C2', width: 1.5 } },
          { x: [dates[0], dates[n - 1]], y: [70, 70], type: 'scatter', mode: 'lines', line: { color: '#ef5350', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
          { x: [dates[0], dates[n - 1]], y: [30, 30], type: 'scatter', mode: 'lines', line: { color: '#26A69A', width: 1, dash: 'dot' }, showlegend: false, hoverinfo: 'skip' },
        ],
        subTitle: `Ultimate Osc (${p1},${p2},${p3})`,
      }
    },
  },
  {
    type: 'vectorvest', label: 'VectorVest', group: 'Signals', panel: 'price',
    multi: false, defaultParams: { fastEma: 8, slowEma: 21, rsiPeriod: 14, rsiOB: 70, rsiOS: 30 },
    paramFields: [
      { key: 'fastEma', label: 'Fast EMA', type: 'number', min: 2, max: 50 },
      { key: 'slowEma', label: 'Slow EMA', type: 'number', min: 5, max: 200 },
      { key: 'rsiPeriod', label: 'RSI Period', type: 'number', min: 2, max: 50 },
      { key: 'rsiOB', label: 'RSI Overbought', type: 'number', min: 50, max: 95 },
      { key: 'rsiOS', label: 'RSI Oversold', type: 'number', min: 5, max: 50 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const n = closes.length
      const { fastEma: fp, slowEma: sp, rsiPeriod: rp, rsiOB, rsiOS } = params

      const emaF = ema(closes, fp)
      const emaS = ema(closes, sp)

      // RSI
      const rsi = new Array(n).fill(null)
      let avgGain = 0, avgLoss = 0
      for (let i = 1; i < n; i++) {
        const change = closes[i] - closes[i - 1]
        const gain = change > 0 ? change : 0
        const loss = change < 0 ? -change : 0
        if (i <= rp) {
          avgGain += gain / rp; avgLoss += loss / rp
          if (i === rp) rsi[i] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss)
        } else {
          avgGain = (avgGain * (rp - 1) + gain) / rp
          avgLoss = (avgLoss * (rp - 1) + loss) / rp
          rsi[i] = avgLoss === 0 ? 100 : 100 - 100 / (1 + avgGain / avgLoss)
        }
      }

      // Mark EMA crossovers. These are chart markers, not trade instructions.
      // Bullish: fast EMA crosses above slow EMA AND RSI not overbought
      // Bearish: fast EMA crosses below slow EMA AND RSI not oversold
      const buyDates = [], buyPrices = [], buyText = []
      const sellDates = [], sellPrices = [], sellText = []

      for (let i = 1; i < n; i++) {
        if (emaF[i] == null || emaS[i] == null || emaF[i - 1] == null || emaS[i - 1] == null) continue
        // Bullish crossover
        if (emaF[i - 1] <= emaS[i - 1] && emaF[i] > emaS[i]) {
          if (rsi[i] == null || rsi[i] < rsiOB) {
            buyDates.push(dates[i]); buyPrices.push(closes[i] * 0.97)
            buyText.push(`Bullish ${formatMoney(closes[i])}`)
          }
        }
        // Bearish crossover
        if (emaF[i - 1] >= emaS[i - 1] && emaF[i] < emaS[i]) {
          if (rsi[i] == null || rsi[i] > rsiOS) {
            sellDates.push(dates[i]); sellPrices.push(closes[i] * 1.03)
            sellText.push(`Bearish ${formatMoney(closes[i])}`)
          }
        }
      }

      // Background color bands: green when fast > slow, red when fast < slow
      const bgShapes = []
      let bandStart = null, bandBull = null
      for (let i = 0; i < n; i++) {
        if (emaF[i] == null || emaS[i] == null) continue
        const isBull = emaF[i] > emaS[i]
        if (bandStart === null) { bandStart = i; bandBull = isBull; continue }
        if (isBull !== bandBull) {
          bgShapes.push({
            type: 'rect', x0: dates[bandStart], x1: dates[i - 1],
            y0: 0, y1: 1, yref: 'paper',
            fillcolor: bandBull ? 'rgba(76,175,80,0.08)' : 'rgba(244,67,54,0.08)',
            line: { width: 0 }, layer: 'below',
          })
          bandStart = i; bandBull = isBull
        }
      }
      if (bandStart !== null) {
        bgShapes.push({
          type: 'rect', x0: dates[bandStart], x1: dates[n - 1],
          y0: 0, y1: 1, yref: 'paper',
          fillcolor: bandBull ? 'rgba(76,175,80,0.08)' : 'rgba(244,67,54,0.08)',
          line: { width: 0 }, layer: 'below',
        })
      }

      return {
        mainTraces: [
          { x: dates, y: emaF, type: 'scatter', mode: 'lines', name: `VV Fast (${fp})`, line: { color: '#4CAF50', width: 1 }, showlegend: false },
          { x: dates, y: emaS, type: 'scatter', mode: 'lines', name: `VV Slow (${sp})`, line: { color: '#F44336', width: 1 }, showlegend: false },
          { x: buyDates, y: buyPrices, type: 'scatter', mode: 'markers+text', name: 'Bullish',
            marker: { symbol: 'triangle-up', size: 14, color: '#00E676' },
            text: buyText, textposition: 'bottom center', textfont: { color: '#00E676', size: 10 },
            showlegend: false },
          { x: sellDates, y: sellPrices, type: 'scatter', mode: 'markers+text', name: 'Bearish',
            marker: { symbol: 'triangle-down', size: 14, color: '#FF1744' },
            text: sellText, textposition: 'top center', textfont: { color: '#FF1744', size: 10 },
            showlegend: false },
        ],
        subTraces: [],
        shapes: bgShapes,
      }
    },
  },
  {
    type: 'ttm_squeeze', label: 'TTM Squeeze', group: 'Volatility', panel: 'lower',
    multi: false,
    defaultParams: { bbPeriod: 20, bbMult: 2.0, kcPeriod: 20, kcMult: 1.5, momPeriod: 12 },
    paramFields: [
      { key: 'bbPeriod', label: 'BB Period', type: 'number', min: 2, max: 100 },
      { key: 'bbMult', label: 'BB Mult', type: 'number', min: 0.5, max: 5, step: 0.1 },
      { key: 'kcPeriod', label: 'KC Period', type: 'number', min: 2, max: 100 },
      { key: 'kcMult', label: 'KC Mult', type: 'number', min: 0.1, max: 5, step: 0.1 },
      { key: 'momPeriod', label: 'Mom Period', type: 'number', min: 2, max: 50 },
    ],
    compute(records, params) {
      const dates = records.map(r => r.date)
      const closes = records.map(r => r.close)
      const highs = records.map(r => r.high)
      const lows = records.map(r => r.low)
      const n = closes.length
      const { bbPeriod, bbMult, kcPeriod, kcMult, momPeriod } = params

      if (n < 2) return { mainTraces: [], subTraces: [], subTitle: '' }

      // Bollinger Bands
      const bbMid = sma(closes, bbPeriod)
      const bbUpper = new Array(n).fill(null)
      const bbLower = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        if (bbMid[i] == null) continue
        const w = Math.min(bbPeriod, i + 1)
        let sumSq = 0
        for (let j = i - w + 1; j <= i; j++) sumSq += (closes[j] - bbMid[i]) ** 2
        const sd = Math.sqrt(sumSq / w)
        bbUpper[i] = bbMid[i] + bbMult * sd
        bbLower[i] = bbMid[i] - bbMult * sd
      }

      // Keltner Channels
      const kcMid = ema(closes, kcPeriod)
      const tr = []
      for (let i = 0; i < n; i++) {
        if (i === 0) { tr.push(highs[i] - lows[i]); continue }
        tr.push(Math.max(highs[i] - lows[i], Math.abs(highs[i] - closes[i - 1]), Math.abs(lows[i] - closes[i - 1])))
      }
      const atr = ema(tr, kcPeriod)
      const kcUpper = new Array(n).fill(null)
      const kcLower = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        if (kcMid[i] == null || atr[i] == null) continue
        kcUpper[i] = kcMid[i] + kcMult * atr[i]
        kcLower[i] = kcMid[i] - kcMult * atr[i]
      }

      // Squeeze detection: BB inside KC = squeeze on
      const sqzOn = new Array(n).fill(false)
      for (let i = 0; i < n; i++) {
        if (bbLower[i] != null && kcLower[i] != null) {
          sqzOn[i] = bbLower[i] > kcLower[i] && bbUpper[i] < kcUpper[i]
        }
      }

      // Momentum: linear regression of (close - avg(highest high, lowest low, KC midline))
      const mom = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        const w = Math.min(kcPeriod, i + 1)
        let hh = -Infinity, ll = Infinity
        for (let j = i - w + 1; j <= i; j++) { hh = Math.max(hh, highs[j]); ll = Math.min(ll, lows[j]) }
        const donchianMid = (hh + ll) / 2
        const avg = (donchianMid + (kcMid[i] || closes[i])) / 2
        mom[i] = closes[i] - avg
      }

      // Linear regression value of momentum over momPeriod
      const linreg = new Array(n).fill(null)
      for (let i = 0; i < n; i++) {
        const len = Math.min(momPeriod, i + 1)
        if (len < 2) { linreg[i] = mom[i]; continue }
        let sumX = 0, sumY = 0, sumXY = 0, sumX2 = 0
        for (let j = 0; j < len; j++) {
          const y = mom[i - len + 1 + j]
          sumX += j; sumY += y; sumXY += j * y; sumX2 += j * j
        }
        const slope = (len * sumXY - sumX * sumY) / (len * sumX2 - sumX * sumX)
        const intercept = (sumY - slope * sumX) / len
        linreg[i] = intercept + slope * (len - 1)
      }

      // Momentum histogram colors: increasing positive = aqua, decreasing positive = dark blue,
      // increasing negative (toward zero) = dark red, decreasing negative = red
      const momColors = linreg.map((v, i) => {
        if (v == null) return '#999'
        const prev = i > 0 ? linreg[i - 1] : 0
        if (v >= 0) return v > prev ? '#00BCD4' : '#0D47A1'
        return v < prev ? '#F44336' : '#B71C1C'
      })

      // Squeeze dots on zero line
      const sqzColors = sqzOn.map(on => on ? '#F44336' : '#4CAF50')
      const sqzY = new Array(n).fill(0)

      return {
        mainTraces: [],
        subTraces: [
          { x: dates, y: linreg, type: 'bar', name: 'Momentum', marker: { color: momColors }, showlegend: false },
          { x: dates, y: sqzY, type: 'scatter', mode: 'markers', name: 'Squeeze',
            marker: { color: sqzColors, size: 5, symbol: 'circle' }, showlegend: false },
        ],
        subTitle: `TTM Squeeze (${bbPeriod}, ${bbMult}, ${kcPeriod}, ${kcMult})`,
      }
    },
  },
]

// ── Constants ────────────────────────────────────────────────────────────────

const PERIODS = [
  { value: '1mo', label: '1M' }, { value: '3mo', label: '3M' },
  { value: '6mo', label: '6M' }, { value: 'ytd', label: 'YTD' },
  { value: '1y', label: '1Y' }, { value: '2y', label: '2Y' },
  { value: '5y', label: '5Y' }, { value: 'max', label: 'Max' },
]
// The Returns tab adds intraday 1D/5D windows (time-stamped bars) and the 3Y
// and 10Y windows the comparers offer.
const RETURN_PERIODS = [
  { value: '1d', label: '1D' }, { value: '5d', label: '5D' },
  { value: '1mo', label: '1M' }, { value: '3mo', label: '3M' },
  { value: '6mo', label: '6M' }, { value: 'ytd', label: 'YTD' },
  { value: '1y', label: '1Y' }, { value: '2y', label: '2Y' },
  { value: '3y', label: '3Y' }, { value: '5y', label: '5Y' },
  { value: '10y', label: '10Y' }, { value: 'max', label: 'Max' },
  { value: 'all', label: 'All' },
]

const RETURN_MODES = [
  { value: 'total', label: 'Total Return', desc: 'Full dividend-reinvested total return' },
  { value: 'price', label: 'Price Only', desc: 'Share price change only — dividends ignored' },
  { value: 'actual', label: 'Actual Price', desc: "Each ticker's actual share price in dollars, not a relative return" },
  { value: 'pricediv', label: 'Price + Divs', desc: 'Price change plus dividends as cash — no reinvestment' },
  { value: 'both', label: 'Both', desc: 'Overlays full total return and Price Only' },
  { value: 'all3', label: 'All Three', desc: 'Price Only, blended %, 100% DRIP' },
  { value: 'all4', label: 'All Four', desc: 'Price Only, Price+Div, blended %, 100% DRIP' },
]

const CHIP_COLORS = ['#a0f0c0', '#FFD700', '#ff7eb3', '#b39ddb', '#ff8a65', '#4dd0e1', '#aed581', '#f48fb1']
const DIMMED_RETURN_COLOR = '#7c8595'

// Match the web version: same blue family, distinct dash patterns
const TRACE_STYLES = {
  price:    { dash: 'dot',       color: 'var(--accent-bright)', width: 2,   label: 'Price' },
  actual:   { dash: 'solid',     color: 'var(--accent-bright)', width: 2.6, label: 'Actual Price' },
  pricediv: { dash: 'longdash',  color: 'var(--accent-bright)', width: 2.5, label: 'Price + Divs' },
  blend:    { dash: 'dash',      color: 'var(--accent-bright)', width: 2.5, label: '' },  // label set dynamically with %
  total:    { dash: 'solid',     color: 'var(--accent-bright)', width: 3,   label: 'Total Return' },
  drip:     { dash: 'solid',     color: 'var(--accent-bright)', width: 3,   label: '100% DRIP' },
}

function pct(v) { return v != null ? `${v >= 0 ? '+' : ''}${v.toFixed(2)}%` : '—' }
function pctColor(v) { return v >= 0 ? '#4caf50' : '#ef5350' }

const ANALYSIS_COLUMNS = [
  { key: 'symbol', label: 'Symbol', locked: true },
  { key: 'name', label: 'Fund Name', locked: true },
  { key: 'price', label: 'Stock Price' },
  { key: 'change_pct', label: 'Price Change 1D (%)' },
  { key: 'assets', label: 'Assets Under Management' },
  { key: 'expense_ratio', label: 'Expense Ratio' },
  { key: 'pe_ratio', label: 'PE Ratio' },
  { key: 'dividend_yield', label: 'Dividend Yield' },
  { key: 'volume', label: 'Volume' },
  { key: 'dollar_volume', label: 'Dollar Volume' },
  { key: 'open', label: 'Open Price' },
  { key: 'previous_close', label: 'Previous Close' },
  { key: 'low_price', label: 'Low Price' },
  { key: 'high_price', label: 'High Price' },
  { key: 'fifty_two_week_low', label: '52 Week Low' },
  { key: 'fifty_two_week_high', label: '52 Week High' },
  { key: 'beta', label: 'Beta' },
  { key: 'category', label: 'Category' },
  { key: 'issuer', label: 'Issuer' },
  { key: 'inception_date', label: 'Inception Date' },
  { key: 'return_1y', label: 'Return CAGR 1Y' },
  { key: 'return_annualized', label: 'Annualized Return' },
  { key: 'max_drawdown', label: 'Max Drawdown' },
]

const DEFAULT_ANALYSIS_COLUMNS = [
  'symbol', 'name', 'price', 'change_pct', 'assets', 'expense_ratio',
  'pe_ratio', 'dividend_yield', 'volume', 'dollar_volume', 'open', 'return_1y',
]

function compactNumber(value) {
  if (value == null || value === '') return '—'
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 2 }).format(n)
}

function money(value) {
  if (value == null || value === '') return '—'
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function ratioPct(value) {
  if (value == null || value === '') return '—'
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  const pctValue = Math.abs(n) <= 1 ? n * 100 : n
  return `${pctValue.toFixed(2)}%`
}

function dateKey(value) {
  return String(value || '').slice(0, 10)
}

function normalizeReturnRange(range) {
  if (!range?.[0] || !range?.[1]) return null
  const start = dateKey(range[0])
  const end = dateKey(range[1])
  return start <= end ? [start, end] : [end, start]
}

function returnRangeFromRelayout(eventData) {
  return normalizeReturnRange(
    eventData?.['xaxis.range'] || (
      eventData?.['xaxis.range[0]'] && eventData?.['xaxis.range[1]']
        ? [eventData['xaxis.range[0]'], eventData['xaxis.range[1]']]
        : null
    ),
  )
}

// Returns undefined when no slider is available, null when it spans the full
// data window, or the displayed date range when either handle is inset.
function returnRangeFromSliderHandles(graphDiv, bounds) {
  if (!graphDiv?.querySelector || !bounds?.[0] || !bounds?.[1]) return undefined
  const bg = graphDiv.querySelector('.rangeslider-bg')?.getBoundingClientRect()
  const minHandle = graphDiv.querySelector('.rangeslider-handle-min')?.getBoundingClientRect()
  const maxHandle = graphDiv.querySelector('.rangeslider-handle-max')?.getBoundingClientRect()
  if (!bg || !minHandle || !maxHandle || bg.width <= 0) return undefined

  const clamp = value => Math.max(0, Math.min(1, value))
  const minRatio = clamp((minHandle.left + minHandle.width / 2 - bg.left) / bg.width)
  const maxRatio = clamp((maxHandle.left + maxHandle.width / 2 - bg.left) / bg.width)
  if (minRatio <= 0.005 && maxRatio >= 0.995) return null

  const minTime = new Date(`${bounds[0]}T00:00:00Z`).getTime()
  const maxTime = new Date(`${bounds[1]}T00:00:00Z`).getTime()
  if (!Number.isFinite(minTime) || !Number.isFinite(maxTime) || maxTime <= minTime) return undefined
  return normalizeReturnRange([
    new Date(minTime + (maxTime - minTime) * minRatio).toISOString(),
    new Date(minTime + (maxTime - minTime) * maxRatio).toISOString(),
  ])
}

// Concise duration label for a date window, e.g. "12D", "5M", "1.5Y".
function formatSpanLabel(start, end) {
  if (!start || !end) return ''
  const days = Math.round((new Date(end) - new Date(start)) / 86400000)
  if (days <= 0) return ''
  if (days < 31) return `${days}D`
  if (days < 365) return `${Math.round(days / 30.44)}M`
  const years = Math.round((days / 365.25) * 10) / 10
  return `${years % 1 === 0 ? years.toFixed(0) : years.toFixed(1)}Y`
}

function getVisibleDateRange(returnData, returnXRange, useRange = false) {
  const range = useRange ? normalizeReturnRange(returnXRange) : null
  if (range) return range
  const allDates = Object.values(returnData?.series || {}).flatMap(sr => sr.dates || [])
  if (!allDates.length) return [null, null]
  return [
    allDates.reduce((a, b) => a < b ? a : b),
    allDates.reduce((a, b) => a > b ? a : b),
  ]
}

function firstVisibleIndex(dates, start, end) {
  if (!dates?.length) return -1
  return dates.findIndex(d => (!start || dateKey(d) >= start) && (!end || dateKey(d) <= end))
}

function lastVisibleIndex(dates, start, end) {
  if (!dates?.length) return -1
  for (let i = dates.length - 1; i >= 0; i--) {
    const d = dateKey(dates[i])
    if ((!start || d >= start) && (!end || d <= end)) return i
  }
  return -1
}

// ── Main Component ───────────────────────────────────────────────────────────

// `embedded` drops the page title for use inside another screen (the Breadth
// tab's sector drill-down). `request` ({ ticker, period, interval, nonce }) loads
// a ticker on the Technical tab from outside; each new nonce is one load. Leave
// period out to keep the chart's current timeframe.
export default function ETFScreen({ embedded = false, request = null } = {}) {
  const pf = useProfileFetch()
  const { selection } = useProfile()
  const { isDark } = useTheme()
  const [tab, setTab] = useState('technical') // 'technical' | 'returns'
  const [ticker, setTicker] = useState('')
  const [period, setPeriod] = useState('1y')
  const [interval, setInterval_] = useState('') // '' = auto
  const [chartType, setChartType] = useState('candlestick')
  const [chartScale, setChartScale] = useState(() => localStorage.getItem('etf_chartScale') || 'linear')
  const [yExpandTop, setYExpandTop] = useState(() => localStorage.getItem('etf_yExpandTop') ?? '10')
  const [yExpandBot, setYExpandBot] = useState(() => localStorage.getItem('etf_yExpandBot') ?? '10')
  const [xExpand, setXExpand] = useState(() => localStorage.getItem('etf_xExpand') ?? '0')
  const yExpandTopNum = Math.max(0, parseInt(yExpandTop) || 0)
  const yExpandBotNum = Math.max(0, parseInt(yExpandBot) || 0)
  const xExpandNum = Math.max(0, parseInt(xExpand) || 0)
  // The bars as downloaded. `records` (below) is these with the live quotes folded in.
  const [loadedRecords, setRecords] = useState([])
  // What the loaded bars are: { ticker, period, interval, loadId } with the bar size
  // the backend actually used, so S/R history can be fetched at the same bar size.
  // loadId counts loads, so a Load resets the chart's zoom but a live tick doesn't.
  const [recordsSource, setRecordsSource] = useState(null)
  const techLoadCountRef = useRef(0)
  // Yahoo's latest quote for the loaded ticker, polled while the chart is open.
  const [liveQuote, setLiveQuote] = useState(null)
  // The bars with every quote since the last Load folded in ({ loadId, records }),
  // built up poll by poll so a live bar keeps its open, high and low. Bars from an
  // earlier load are ignored, so a Load starts again from what it downloaded.
  const [liveBars, setLiveBars] = useState(null)
  const records = liveBars && recordsSource && liveBars.loadId === recordsSource.loadId
    ? liveBars.records
    : loadedRecords
  const [srHistory, setSrHistory] = useState(null) // { key, records }
  const [tickerName, setTickerName] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [portfolioTickers, setPortfolioTickers] = useState([])
  const [ivData, setIvData] = useState(null) // { atm_iv, call_iv, put_iv, expiration }
  const requestedTickerLoadedRef = useRef('')
  // Embedded, the studies sidebar starts folded away so the chart gets the full width.
  const [studiesOpen, setStudiesOpen] = useState(false)

  const prefillRequestedTicker = useCallback((nextTicker) => {
    setTicker(nextTicker)
    setTab('technical')
  }, [])
  const requestedTicker = useTickerQueryParam(prefillRequestedTicker)

  // Drawing tools state
  const [drawMode, setDrawMode] = useState(null) // 'trendline', 'hline', 'rect', 'path', 'fib', null
  const [drawColor, setDrawColor] = useState('#FFD740')
  const [drawDash, setDrawDash] = useState('solid') // 'solid', 'dash', 'dot'
  const [drawnShapes, setDrawnShapes] = useState([])
  const [fibClicks, setFibClicks] = useState([]) // [{x, y}, {x, y}] for fib retracement
  const [fibSets, setFibSets] = useState([]) // array of { shapes, annotations } for each fib drawing
  const plotRef = useRef(null)
  // The technical chart's width in px (0 until measured), so labels can be kept off
  // each other in screen terms.
  const [techPlotWidth, setTechPlotWidth] = useState(0)
  // Height in px the technical chart can take and still end at the bottom of the
  // screen with the page scrolled to the top (0 until measured).
  const [techFitHeight, setTechFitHeight] = useState(0)
  const techPlotBoxRef = useRef(null)

  // Price-level overlays: percent up/down levels and support / resistance.
  const [showPctLevels, setShowPctLevels] = useState(() => localStorage.getItem('etf_showPctLevels') === 'true')
  const [pctLevelKeys, setPctLevelKeys] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem('etf_pctLevelKeys'))
      if (Array.isArray(saved)) return saved.filter(isPercentLevelKey)
    } catch { /* ignore */ }
    return DEFAULT_PERCENT_LEVEL_KEYS
  })
  const [pctLevelBase, setPctLevelBase] = useState(() => localStorage.getItem('etf_pctLevelBase') === 'high' ? 'high' : 'close')
  const [showSR, setShowSR] = useState(() => localStorage.getItem('etf_showSR') === 'true')
  const [srPerSide, setSrPerSide] = useState(() => {
    const v = Number(localStorage.getItem('etf_srPerSide'))
    return Number.isInteger(v) && v >= 1 && v <= 5 ? v : 3
  })
  useEffect(() => { localStorage.setItem('etf_showPctLevels', String(showPctLevels)) }, [showPctLevels])
  useEffect(() => { localStorage.setItem('etf_pctLevelKeys', JSON.stringify(pctLevelKeys)) }, [pctLevelKeys])
  useEffect(() => { localStorage.setItem('etf_pctLevelBase', pctLevelBase) }, [pctLevelBase])
  // Per-line % level colors keyed by option (u20, d5…); a key with no entry uses its default.
  const [pctLevelColors, setPctLevelColors] = useState(() => {
    try { return sanitizePercentLevelColors(JSON.parse(localStorage.getItem('etf_pctLevelColors'))) } catch { return {} }
  })
  useEffect(() => { localStorage.setItem('etf_pctLevelColors', JSON.stringify(pctLevelColors)) }, [pctLevelColors])
  // Typed sizes for the custom upside / downside rows ({ uc: 15, dc: -30 }).
  const [pctLevelCustom, setPctLevelCustom] = useState(() => {
    try { return sanitizeCustomPercentLevels(JSON.parse(localStorage.getItem('etf_pctLevelCustom'))) } catch { return sanitizeCustomPercentLevels(null) }
  })
  useEffect(() => { localStorage.setItem('etf_pctLevelCustom', JSON.stringify(pctLevelCustom)) }, [pctLevelCustom])
  const [showOffHigh, setShowOffHigh] = useState(() => localStorage.getItem('etf_showOffHigh') === 'true')
  useEffect(() => { localStorage.setItem('etf_showOffHigh', String(showOffHigh)) }, [showOffHigh])
  const [showHighLow, setShowHighLow] = useState(() => localStorage.getItem('etf_showHighLow') === 'true')
  useEffect(() => { localStorage.setItem('etf_showHighLow', String(showHighLow)) }, [showHighLow])
  // Chart patterns: the overlay switch and which pattern types it draws (none until the
  // user ticks some). A fresh key, so a selection saved while every type started ticked
  // doesn't carry over.
  const [showPatterns, setShowPatterns] = useState(() => localStorage.getItem('etf_showPatterns') === 'true')
  useEffect(() => { localStorage.setItem('etf_showPatterns', String(showPatterns)) }, [showPatterns])
  const [patternKeys, setPatternKeys] = useState(() => {
    try { return sanitizePatternKeys(JSON.parse(localStorage.getItem('etf_patternSelection'))) } catch { return sanitizePatternKeys(null) }
  })
  useEffect(() => { localStorage.setItem('etf_patternSelection', JSON.stringify(patternKeys)) }, [patternKeys])
  // Candlestick patterns: the overlay switch, which patterns it marks (none until the
  // user ticks some)
  // and the minimum odds a pattern needs to be drawn (0 = any).
  const [showCandlePatterns, setShowCandlePatterns] = useState(() => localStorage.getItem('etf_showCandlePatterns') === 'true')
  useEffect(() => { localStorage.setItem('etf_showCandlePatterns', String(showCandlePatterns)) }, [showCandlePatterns])
  const [candlePatternKeys, setCandlePatternKeys] = useState(() => {
    try { return sanitizeCandlePatternKeys(JSON.parse(localStorage.getItem('etf_candlePatternSelection'))) } catch { return sanitizeCandlePatternKeys(null) }
  })
  useEffect(() => { localStorage.setItem('etf_candlePatternSelection', JSON.stringify(candlePatternKeys)) }, [candlePatternKeys])
  const [candleMinOdds, setCandleMinOdds] = useState(() => sanitizeCandleMinOdds(localStorage.getItem('etf_candleMinOdds')))
  useEffect(() => { localStorage.setItem('etf_candleMinOdds', String(candleMinOdds)) }, [candleMinOdds])
  useEffect(() => { localStorage.setItem('etf_showSR', String(showSR)) }, [showSR])
  useEffect(() => { localStorage.setItem('etf_srPerSide', String(srPerSide)) }, [srPerSide])
  // Which side(s) of the last close S/R draws: both, support only, or resistance only.
  const [srSides, setSrSides] = useState(() => normalizeSrSides(localStorage.getItem('etf_srSides')))
  useEffect(() => { localStorage.setItem('etf_srSides', srSides) }, [srSides])
  // Per-line S/R colors keyed by label (S1, R2…); a label with no entry uses the side default.
  const [srColors, setSrColors] = useState(() => {
    try { return sanitizeSrColors(JSON.parse(localStorage.getItem('etf_srColors'))) } catch { return {} }
  })
  useEffect(() => { localStorage.setItem('etf_srColors', JSON.stringify(srColors)) }, [srColors])

  const fibClicksRef = useRef(fibClicks)
  fibClicksRef.current = fibClicks

  // Fib retracement — build levels from two clicks
  const buildFib = useCallback((p1, p2) => {
    const high = Math.max(p1.y, p2.y)
    const low = Math.min(p1.y, p2.y)
    const diff = high - low
    if (diff === 0) return
    const levels = [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1]
    const colors = ['#EF5350', '#FF9800', '#FFD740', '#4CAF50', '#2196F3', '#9C27B0', '#EF5350']
    const xLeft = p1.x < p2.x ? p1.x : p2.x
    const xRight = p1.x < p2.x ? p2.x : p1.x
    const newShapes = levels.map((lvl, idx) => ({
      type: 'line', x0: xLeft, x1: xRight,
      y0: high - diff * lvl, y1: high - diff * lvl,
      xref: 'x', yref: 'y',
      line: { color: colors[idx], width: 1.5, dash: lvl === 0 || lvl === 1 ? 'solid' : 'dash' },
    }))
    const newAnnotations = levels.map((lvl, idx) => ({
      x: xRight, y: high - diff * lvl,
      xref: 'x', yref: 'y', xanchor: 'left',
      text: ` ${(lvl * 100).toFixed(1)}% (${formatMoney(high - diff * lvl)})`,
      showarrow: false,
      font: { color: colors[idx], size: 10 },
    }))
    setFibSets(prev => [...prev, { shapes: newShapes, annotations: newAnnotations }])
  }, [])

  // Fib click via transparent overlay — bypasses Plotly completely
  // Overlay click handler for Fib and H-Line modes
  const handleOverlayClick = useCallback((evt) => {
    const container = plotRef.current
    if (!container) return
    const plotEl = container.querySelector('.js-plotly-plot')
    if (!plotEl || !plotEl._fullLayout) return
    const xa = plotEl._fullLayout.xaxis
    const ya = plotEl._fullLayout.yaxis
    if (!xa || !ya) return

    const plotArea = plotEl.querySelector('.draglayer .nsewdrag')
    if (!plotArea) return
    const rect = plotArea.getBoundingClientRect()

    const px = evt.clientX - rect.left
    const py = evt.clientY - rect.top
    const w = rect.width
    const h = rect.height

    if (px < 0 || py < 0 || px > w || py > h) return

    const xRange = xa.range
    const yRange = ya.range
    if (!xRange || !yRange) return

    const x0ms = new Date(xRange[0]).getTime()
    const x1ms = new Date(xRange[1]).getTime()
    const xDate = new Date(x0ms + (px / w) * (x1ms - x0ms)).toISOString().split('T')[0]

    const y0 = yRange[0]
    const y1 = yRange[1]
    const yVal = y1 - (py / h) * (y1 - y0)

    if (drawMode === 'hline') {
      // Draw horizontal line spanning entire x-axis at clicked y-value
      setDrawnShapes(prev => [...prev, {
        type: 'line', x0: 0, x1: 1, xref: 'paper',
        y0: yVal, y1: yVal, yref: 'y',
        line: { color: drawColor, width: 2, dash: drawDash },
      }])
      return
    }

    // Fib mode
    const click = { x: xDate, y: yVal }
    if (fibClicksRef.current.length === 0) {
      setFibClicks([click])
    } else {
      buildFib(fibClicksRef.current[0], click)
      setFibClicks([])
    }
  }, [buildFib, drawMode, drawColor, drawDash])

  // Technical indicators — TOS-style: dynamic instances keyed by unique ID
  // Each entry: { type, enabled, visible, params, color, settingsOpen }
  const [indicators, setIndicators] = useState(() => {
    try {
      const saved = localStorage.getItem('etf-indicators')
      if (saved) {
        const parsed = JSON.parse(saved)
        // Reset settingsOpen on reload
        Object.values(parsed).forEach(s => { s.settingsOpen = false })
        return parsed
      }
    } catch { /* ignore */ }
    // Default: StochasticMACD enabled
    return {
      stoch_macd: { type: 'stoch_macd', enabled: true, visible: true, params: { fast: 12, slow: 26, signal: 9, stochPeriod: 45 }, color: null, settingsOpen: false },
    }
  })
  // Persist indicators to localStorage on every change
  useEffect(() => {
    localStorage.setItem('etf-indicators', JSON.stringify(indicators))
  }, [indicators])

  const [showVolume, setShowVolume] = useState(() => {
    try { return localStorage.getItem('etf-show-volume') !== 'false' } catch { return true }
  })
  useEffect(() => { localStorage.setItem('etf-show-volume', showVolume) }, [showVolume])
  useEffect(() => { localStorage.setItem('etf_chartScale', chartScale) }, [chartScale])
  useEffect(() => { localStorage.setItem('etf_yExpandTop', String(yExpandTop)) }, [yExpandTop])
  useEffect(() => { localStorage.setItem('etf_yExpandBot', String(yExpandBot)) }, [yExpandBot])
  useEffect(() => { localStorage.setItem('etf_xExpand', String(xExpand)) }, [xExpand])

  const [studySearch, setStudySearch] = useState('')
  const [studiesPanelOpen, setStudiesPanelOpen] = useState(false)

  // Markov regime params (Markov tab) — persisted like the other chart settings.
  const [mkWindow, setMkWindow] = useState(() => {
    const v = Number(localStorage.getItem('etf-markov-window'))
    return Number.isInteger(v) && v >= 5 && v <= 250 ? v : 20
  })
  const [mkThr, setMkThr] = useState(() => {
    const v = Number(localStorage.getItem('etf-markov-thr'))
    return Number.isFinite(v) && v >= 0.5 && v <= 50 ? v : 5
  })
  useEffect(() => { localStorage.setItem('etf-markov-window', String(mkWindow)) }, [mkWindow])
  useEffect(() => { localStorage.setItem('etf-markov-thr', String(mkThr)) }, [mkThr])

  // Regime model + background shading for the Markov tab. Computed from the same
  // OHLCV records the chart already holds, so the ribbon always matches the bars.
  const markovResult = useMemo(
    () => (tab === 'markov' ? computeMarkov(records, mkWindow, mkThr) : null),
    [tab, records, mkWindow, mkThr],
  )
  // Contiguous runs of the same regime, as bar-index ranges. The actual chart
  // shapes are built in the techData memo, where the price-pane y-domain is known
  // (the shading must sit behind the candles only, not over the volume/indicator
  // panes below it).
  const regimeRuns = useMemo(() => {
    if (tab !== 'markov' || !markovResult?.ok || !records.length) return []
    const regimes = markovResult.regimes
    const runs = []
    let runStart = null, runRegime = null
    for (let i = 0; i < regimes.length; i++) {
      const r = regimes[i]
      if (r === null) continue
      if (runRegime === null) { runStart = i; runRegime = r }
      else if (r !== runRegime) {
        runs.push({ start: runStart, end: i, regime: runRegime }) // seamless: extend to next run
        runStart = i; runRegime = r
      }
    }
    if (runStart !== null) runs.push({ start: runStart, end: regimes.length - 1, regime: runRegime })
    return runs
  }, [tab, markovResult, records])

  // Returns tab state
  // The metric menu picks the y-axis (Total Return (%), Growth of $10K,
  // Dividends (TTM), ...); lineMode picks which return lines a percentage or
  // growth metric draws (Total Return, Both, All Three, ...).
  const [metric, setMetric] = useState('total_pct')
  const [lineMode, setLineMode] = useState('total')
  const returnMode = returnModeForMetric(metric, lineMode)
  const [showDatePicker, setShowDatePicker] = useState(() => readStoredFlag('comparer-date-picker', true))
  const [scaleRight, setScaleRight] = useState(() => readStoredFlag('comparer-scale-right', true))
  const [divHistory, setDivHistory] = useState({})
  const returnChartCardRef = useRef(null)
  const [savedLoadNonce, setSavedLoadNonce] = useState(0)
  const [reinvest, setReinvest] = useState(100)
  const [debouncedReinvest, setDebouncedReinvest] = useState(100)
  const [compareTickers, setCompareTickers] = useState([])
  const [compareInput, setCompareInput] = useState('')
  const [returnData, setReturnData] = useState(null)
  const [returnLoading, setReturnLoading] = useState(false)
  const [showReturnLabels, setShowReturnLabels] = useState(true)
  const [returnHoverMode, setReturnHoverMode] = useState('x unified')
  const [returnScalePreference, setReturnScalePreference] = useState('auto')
  const [showRangeSlider, setShowRangeSlider] = useState(false)
  const [returnXRange, setReturnXRange] = useState([null, null])
  const [highlightedSymbol, setHighlightedSymbol] = useState('')
  const [showYieldOnCost, setShowYieldOnCost] = useState(true)
  const [indicatorMenuOpen, setIndicatorMenuOpen] = useState(false)
  const [indicatorSearch, setIndicatorSearch] = useState('')
  const [visibleAnalysisColumns, setVisibleAnalysisColumns] = useState(DEFAULT_ANALYSIS_COLUMNS)
  const returnXRangeRef = useRef([null, null])
  const returnDataDateBoundsRef = useRef([null, null])
  const returnSliderDataBoundsRef = useRef([null, null])
  const returnRelayoutTimerRef = useRef(null)
  const returnPlotElementRef = useRef(null)
  const returnRangeLoadGuardRef = useRef(null)
  const returnRangeGuardTimerRef = useRef(null)
  const returnAbortRef = useRef(null)
  // The window the data is actually fetched for (from the date inputs). Kept
  // separate from returnXRange (the on-chart zoom set by the range slider) so
  // sliding to zoom in never shrinks the underlying fetched data.
  const fetchRangeRef = useRef(null)
  const loadReturnsRef = useRef(null)

  const resetReturnRange = useCallback(() => {
    if (returnRelayoutTimerRef.current) {
      clearTimeout(returnRelayoutTimerRef.current)
      returnRelayoutTimerRef.current = null
    }
    if (returnRangeGuardTimerRef.current) {
      clearTimeout(returnRangeGuardTimerRef.current)
      returnRangeGuardTimerRef.current = null
    }
    returnRangeLoadGuardRef.current = null
    returnXRangeRef.current = [null, null]
    fetchRangeRef.current = null
    setReturnXRange([null, null])
  }, [])

  useEffect(() => () => {
    if (returnRelayoutTimerRef.current) clearTimeout(returnRelayoutTimerRef.current)
    if (returnRangeGuardTimerRef.current) clearTimeout(returnRangeGuardTimerRef.current)
    const activeController = returnAbortRef.current
    returnAbortRef.current = null
    if (activeController) activeController.abort()
  }, [])

  useEffect(() => {
    returnXRangeRef.current = returnXRange
  }, [returnXRange])

  const returnRawDataDateBounds = useMemo(() => {
    if (!returnData?.series) return [null, null]
    const allDates = Object.values(returnData.series).flatMap(s => s.dates || [])
    if (!allDates.length) return [null, null]
    return [dateKey(allDates.reduce((a, b) => a < b ? a : b)), dateKey(allDates.reduce((a, b) => a > b ? a : b))]
  }, [returnData])

  const returnDataDateBounds = useMemo(() => {
    if (!returnData?.series) return [null, null]
    const dateSeries = Object.values(returnData.series)
      .map(s => (s.dates || []).map(dateKey).filter(Boolean))
      .filter(dates => dates.length)
    if (!dateSeries.length) return [null, null]
    const commonStart = dateSeries
      .map(dates => dates.reduce((a, b) => a < b ? a : b))
      .reduce((a, b) => a > b ? a : b)
    // Guard against a zero-width common window (a series with a single
    // observation would collapse the date axis to one instant).
    const useCommonHistory = period === 'max' && !normalizeReturnRange(fetchRangeRef.current)
      && commonStart < returnRawDataDateBounds[1]
    return [
      useCommonHistory ? commonStart : returnRawDataDateBounds[0],
      returnRawDataDateBounds[1],
    ]
  }, [returnData, returnRawDataDateBounds, period])

  returnDataDateBoundsRef.current = returnDataDateBounds
  returnSliderDataBoundsRef.current = returnRawDataDateBounds
  const rangeStart = returnXRange[0] || returnDataDateBounds[0] || ''
  const rangeEnd = returnXRange[1] || returnDataDateBounds[1] || ''

  const handleRangeDateChange = useCallback((which, value) => {
    // Clearing a date input drops the custom window and reloads the period.
    if (!value) {
      resetReturnRange()
      loadReturnsRef.current?.()
      return
    }
    const s = which === 'start' ? value : (returnXRange[0] || returnDataDateBounds[0])
    const e = which === 'end' ? value : (returnXRange[1] || returnDataDateBounds[1])
    if (s && e) {
      const next = normalizeReturnRange([s, e]) || [s, e]
      returnXRangeRef.current = next
      fetchRangeRef.current = next
      setReturnXRange(next)
      // Re-fetch over the requested window so returns are computed for it
      // (the date inputs are not just a client-side zoom).
      loadReturnsRef.current?.()
    }
  }, [returnXRange, returnDataDateBounds, resetReturnRange])

  // Reset the on-chart zoom only when the period changes — NOT when the ticker
  // changes. Typing a new ticker should keep whatever range-slider window the
  // user set (matches the ETF Comparer screen).
  useEffect(() => {
    resetReturnRange()
  }, [period, resetReturnRange])

  // Debounce the reinvest slider — wait 300ms after user stops dragging
  useEffect(() => {
    const timer = setTimeout(() => setDebouncedReinvest(reinvest), 300)
    return () => clearTimeout(timer)
  }, [reinvest])

  useEffect(() => {
    pf('/api/etf-screen/tickers')
      .then(r => r.json())
      .then(d => setPortfolioTickers(d.tickers || []))
      .catch(() => {})
  }, [pf, selection])

  // Load OHLCV for technical tab
  // Counts technical loads so a slow earlier response (an earlier ticker clicked
  // in quick succession) can't replace the chart the user asked for last.
  const techRequestSeqRef = useRef(0)
  const loadTechnical = useCallback(() => {
    if (!ticker.trim()) return
    setLoading(true)
    setError('')
    const intParam = interval ? `&interval=${interval}` : ''
    const requested = ticker.trim()
    const seq = ++techRequestSeqRef.current
    pf(`/api/etf-screen/data?ticker=${encodeURIComponent(requested)}&period=${period}&mode=ohlcv${intParam}`)
      .then(r => r.json())
      .then(d => {
        if (seq !== techRequestSeqRef.current) return
        if (d.error) { setError(d.error); setRecords([]); setRecordsSource(null); setTickerName(''); setIvData(null) }
        else {
          setRecords(d.records)
          techLoadCountRef.current += 1
          setRecordsSource({ ticker: requested, period, interval: interval || d.interval || '', loadId: techLoadCountRef.current })
          setTickerName(d.name || d.ticker)
          setIvData(d.iv || null)
        }
      })
      .catch(e => { if (seq === techRequestSeqRef.current) setError(e.message) })
      .finally(() => { if (seq === techRequestSeqRef.current) setLoading(false) })
  }, [ticker, period, interval])

  // Poll Yahoo's quote for the loaded ticker while the chart is showing, so the last
  // bar, the moving averages and the price tag follow the market. Every 15 s in the
  // regular session, once a minute outside it, and not at all while the window is
  // hidden. A quote the server could only answer from cache (stale) is not used.
  // Each quote is folded into the bars the earlier polls built (see liveBars).
  const liveTicker = recordsSource?.ticker?.toUpperCase() || ''
  const liveLoadId = recordsSource?.loadId ?? 0
  const liveInterval = recordsSource?.interval || ''
  const liveQuoteWanted = tab !== 'returns' && !!liveTicker && loadedRecords.length > 0
  useEffect(() => {
    if (!liveQuoteWanted) return undefined
    let cancelled = false
    let timer = null
    let ctrl = null
    const schedule = (ms) => { if (!cancelled) timer = setTimeout(poll, ms) }
    function poll() {
      if (typeof document !== 'undefined' && document.hidden) { schedule(LIVE_QUOTE_POLL_MS); return }
      ctrl = new AbortController()
      pf(`/api/etf-screen/quote?ticker=${encodeURIComponent(liveTicker)}`, { signal: ctrl.signal })
        .then(r => (r.ok ? r.json() : null))
        .then(q => {
          if (cancelled) return
          if (q && !q.stale && Number.isFinite(q.price) && q.price > 0) {
            setLiveQuote(prev => (prev && prev.ticker === liveTicker && prev.epoch === q.epoch && prev.price === q.price
              && prev.day_high === q.day_high && prev.day_low === q.day_low && prev.volume === q.volume
              ? prev
              : { ...q, ticker: liveTicker }))
            setLiveBars(prev => accumulateLiveBars(prev, liveLoadId, loadedRecords, q, liveInterval))
          }
          // No quote for this symbol (or Yahoo cooling down): check back slowly.
          schedule(q && !q.error ? liveQuotePollMs(q) : LIVE_QUOTE_IDLE_MS)
        })
        .catch(() => schedule(LIVE_QUOTE_IDLE_MS))
    }
    poll()
    return () => {
      cancelled = true
      clearTimeout(timer)
      ctrl?.abort()
    }
  }, [pf, liveQuoteWanted, liveTicker, liveLoadId, liveInterval, loadedRecords])

  useEffect(() => {
    if (!requestedTicker || ticker.trim().toUpperCase() !== requestedTicker) return
    if (requestedTickerLoadedRef.current === requestedTicker) return
    requestedTickerLoadedRef.current = requestedTicker
    loadTechnical()
  }, [loadTechnical, requestedTicker, ticker])

  // Load return data — cancel any in-flight request to prevent stale data
  const loadReturns = useCallback(() => {
    // Use primary ticker, or fall back to first comparison ticker
    const primary = ticker.trim().toUpperCase() || (compareTickers.length ? compareTickers[0] : '')
    if (!primary) return
    // Read the chart's displayed range before replacing its data. Plotly can
    // move a range-slider handle without emitting a final relayout event, so
    // React state alone is not always the source of truth here.
    const bounds = returnDataDateBoundsRef.current
    const sliderBounds = returnSliderDataBoundsRef.current
    const sliderRange = returnRangeFromSliderHandles(returnPlotElementRef.current, sliderBounds)
    const plottedRange = normalizeReturnRange(returnPlotElementRef.current?._fullLayout?.xaxis?.range)
    const rememberedRange = normalizeReturnRange(returnXRangeRef.current)
    const plottedRangeIsFull = plottedRange && bounds[0] && bounds[1]
      && plottedRange[0] <= bounds[0] && plottedRange[1] >= bounds[1]
    const displayedRangeIsFull = sliderRange === null
      || (sliderRange === undefined && plottedRangeIsFull)
    const visibleRange = sliderRange === null
      ? null
      : (
          rememberedRange
          || sliderRange
          || (
            plottedRangeIsFull
              ? null
              : plottedRange
          )
        )
    if (visibleRange) {
      returnXRangeRef.current = visibleRange
      setReturnXRange(prev => (
        prev[0] === visibleRange[0] && prev[1] === visibleRange[1]
          ? prev
          : visibleRange
      ))
    } else if (displayedRangeIsFull) {
      returnXRangeRef.current = [null, null]
      setReturnXRange([null, null])
    }
    // Abort previous request
    if (returnAbortRef.current) returnAbortRef.current.abort()
    const controller = new AbortController()
    returnAbortRef.current = controller
    if (returnRangeGuardTimerRef.current) clearTimeout(returnRangeGuardTimerRef.current)
    returnRangeGuardTimerRef.current = null
    returnRangeLoadGuardRef.current = visibleRange
    const releaseRangeLoadGuard = () => {
      const guardedRange = returnRangeLoadGuardRef.current
      if (!guardedRange || returnAbortRef.current !== controller) return
      returnRangeGuardTimerRef.current = setTimeout(() => {
        if (returnRangeLoadGuardRef.current === guardedRange) {
          returnRangeLoadGuardRef.current = null
        }
        returnRangeGuardTimerRef.current = null
      }, 750)
    }
    setReturnLoading(true)
    setError('')
    const extra = compareTickers.filter(t => t !== primary).join(',')
    // Custom date window (from the date inputs) overrides `period` on the server.
    const fr = normalizeReturnRange(fetchRangeRef.current)
    const rangeParam = fr ? `&start=${fr[0]}&end=${fr[1]}` : ''
    const requestPeriod = period === 'all' ? 'max' : period
    const url = `/api/etf-screen/data?ticker=${encodeURIComponent(primary)}&period=${requestPeriod}&mode=all4&reinvest=${debouncedReinvest}&extra=${encodeURIComponent(extra)}&defer_details=1${rangeParam}`
    pf(url, { signal: controller.signal })
      .then(r => r.json())
      .then(d => {
        if (returnAbortRef.current !== controller) return
        if (d.error) {
          if (returnAbortRef.current === controller) returnRangeLoadGuardRef.current = null
          setError(d.error)
          setReturnData(null)
        } else {
          setReturnData(d)
          releaseRangeLoadGuard()
        }
      })
      .catch(e => {
        if (e.name !== 'AbortError') {
          if (returnAbortRef.current === controller) returnRangeLoadGuardRef.current = null
          setError(e.message)
        }
      })
      .finally(() => {
        if (returnAbortRef.current === controller) {
          returnAbortRef.current = null
          setReturnLoading(false)
        }
      })
  }, [ticker, period, debouncedReinvest, compareTickers])

  // Keep a stable handle to the latest loadReturns so date-input handlers can
  // trigger a re-fetch without capturing a stale closure.
  loadReturnsRef.current = loadReturns

  useEffect(() => { storeFlag('comparer-date-picker', showDatePicker) }, [showDatePicker])
  useEffect(() => { storeFlag('comparer-scale-right', scaleRight) }, [scaleRight])

  // A saved comparison sets the tickers, period and metric in one render and
  // bumps this nonce; the effect then runs with loadReturns already rebuilt
  // from those settings.
  useEffect(() => {
    if (savedLoadNonce) loadReturnsRef.current?.()
  }, [savedLoadNonce])

  // The dividend metrics need each ticker's full payment history (a TTM value
  // on the window's first day sums the year before it), fetched only once a
  // dividend metric is chosen.
  const returnSymbolsKey = (returnData?.requested_symbols || []).join(',')
  useEffect(() => {
    if (tab !== 'returns' || !isDividendMetric(metric) || !returnSymbolsKey) return undefined
    const missing = returnSymbolsKey.split(',').filter(sym => sym && !divHistory[sym])
    if (!missing.length) return undefined
    let cancelled = false
    pf(`/api/etf-screen/dividends?tickers=${encodeURIComponent(missing.join(','))}`)
      .then(r => r.json())
      .then(d => {
        if (cancelled || d.error || !d.series) return
        setDivHistory(prev => ({ ...prev, ...d.series }))
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [pf, tab, metric, returnSymbolsKey, divHistory])

  const chooseMetric = useCallback((next) => setMetric(normalizeChartMetric(next)), [])
  const chooseLineMode = useCallback((mode) => {
    const choice = applyLineModeChoice(mode, metric)
    setMetric(choice.metric)
    if (choice.lineMode) setLineMode(choice.lineMode)
  }, [metric])

  // The complete trace bundle makes mode changes local. Only a custom
  // reinvestment percentage needs the server to recompute the blend trace.
  useEffect(() => {
    if (tab === 'returns' && returnData) loadReturns()
  }, [debouncedReinvest]) // eslint-disable-line react-hooks/exhaustive-deps

  // A load requested from outside (the `request` prop): set the ticker and
  // timeframe, then load once the state has them (the effect after this one).
  const externalLoadRef = useRef(null)
  useEffect(() => {
    if (!request?.ticker) return
    const next = String(request.ticker).trim().toUpperCase()
    // No period in the request keeps the timeframe the chart is on.
    const nextPeriod = request.period ?? period
    const nextInterval = request.interval ?? (request.period ? '' : interval)
    externalLoadRef.current = { ticker: next, period: nextPeriod, interval: nextInterval }
    setTab('technical')
    setTicker(next)
    setPeriod(nextPeriod)
    setInterval_(nextInterval)
    setDrawnShapes([])
    setFibSets([])
    setFibClicks([])
  }, [request?.nonce]) // eslint-disable-line react-hooks/exhaustive-deps

  // Auto-reload chart when period or interval changes (only if data already loaded)
  useEffect(() => {
    if (externalLoadRef.current) return // the external load below covers it
    if (tab !== 'returns' && records.length) loadTechnical()
    else if (tab === 'returns' && returnData) loadReturns()
  }, [period, interval]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const want = externalLoadRef.current
    if (!want || tab !== 'technical') return
    if (ticker !== want.ticker || period !== want.period || interval !== want.interval) return
    externalLoadRef.current = null
    loadTechnical()
  }, [loadTechnical, tab, ticker, period, interval])

  const loadChart = tab === 'returns' ? loadReturns : loadTechnical
  const isLoading = tab === 'returns' ? returnLoading : loading
  const canLoad = tab === 'returns' ? !!(ticker.trim() || compareTickers.length) : !!ticker.trim()

  const normalizeTicker = (value) => (value || '').trim().toUpperCase()
  const primaryTicker = normalizeTicker(ticker)

  const setPrimaryTicker = (value) => {
    const next = normalizeTicker(value)
    setTicker(next)
    // Keep the current range-slider window when switching tickers (the period
    // effect handles resets); preserving the zoom is the desired behavior.
    if (next) setCompareTickers(prev => prev.filter(t => t !== next))
    setHighlightedSymbol(prev => prev === primaryTicker ? '' : prev)
  }

  const toggleHighlight = (sym) => {
    setHighlightedSymbol(prev => prev === sym ? '' : sym)
  }

  const addCompareSymbols = (value) => {
    const symbols = String(value || '')
      .split(/[\s,]+/)
      .map(normalizeTicker)
      .filter(Boolean)
    if (!symbols.length) return
    setCompareTickers(prev => {
      const next = [...prev]
      symbols.forEach(s => {
        if (s !== primaryTicker && !next.includes(s)) next.push(s)
      })
      return next
    })
  }

  const handleKeyDown = (e) => { if (e.key === 'Enter') loadChart() }

  const addCompare = () => {
    addCompareSymbols(compareInput)
    setCompareInput('')
  }
  const removeCompare = (s) => {
    setCompareTickers(prev => prev.filter(t => t !== s))
    setHighlightedSymbol(prev => prev === s ? '' : prev)
  }

  const addStudy = (type) => {
    const template = STUDY_TEMPLATES.find(t => t.type === type)
    if (!template) return
    if (!template.multi) {
      // Single-instance: use type as ID, skip if already active
      if (Object.values(indicators).some(s => s.type === type && s.enabled)) return
      setIndicators(prev => ({ ...prev, [type]: { type, enabled: true, visible: true, params: { ...template.defaultParams }, color: null, settingsOpen: false } }))
      return
    }
    // Multi-instance: generate unique ID, pick next color
    setIndicators(prev => {
      const existing = Object.keys(prev).filter(k => k.startsWith(type + '_'))
      const maxNum = existing.reduce((max, k) => Math.max(max, parseInt(k.split('_').pop()) || 0), 0)
      const id = `${type}_${maxNum + 1}`
      // Count ALL multi-instance studies so SMA and EMA don't share colors
      const allMultiCount = Object.values(prev).filter(s => {
        const t = STUDY_TEMPLATES.find(st => st.type === s.type)
        return t?.multi && s.enabled
      }).length
      const color = MA_COLORS[allMultiCount % MA_COLORS.length]
      return { ...prev, [id]: { type, enabled: true, visible: true, params: { ...template.defaultParams }, color, settingsOpen: false } }
    })
  }
  const removeStudy = (id) => setIndicators(prev => { const next = { ...prev }; delete next[id]; return next })
  const toggleVisibility = (id) => setIndicators(prev => ({ ...prev, [id]: { ...prev[id], visible: !prev[id].visible } }))
  const toggleSettings = (id) => setIndicators(prev => ({ ...prev, [id]: { ...prev[id], settingsOpen: !prev[id].settingsOpen } }))
  const setIndicatorParam = (id, key, value) => setIndicators(prev => ({ ...prev, [id]: { ...prev[id], params: { ...prev[id].params, [key]: Number(value) || 0 } } }))
  const setStudyColor = (id, color) => setIndicators(prev => ({ ...prev, [id]: { ...prev[id], color } }))

  // ── Technical chart traces ─────────────────────────────────────────────────

  const { mainTraces, maTraces, subplots, indicatorShapes } = useMemo(() => {
    if (!records.length) return { mainTraces: [], maTraces: [], subplots: [], indicatorShapes: [] }
    const mains = [], mas = [], subs = [], shps = []
    const extra = { ivData }
    Object.entries(indicators).forEach(([, state]) => {
      if (!state.enabled || !state.visible) return
      const template = STUDY_TEMPLATES.find(t => t.type === state.type)
      if (!template) return
      const result = template.compute(records, state.params, state.color, extra)
      mains.push(...result.mainTraces)
      // Moving-average studies get a value tag at the chart's right edge.
      if (template.group === 'Moving Averages') mas.push(...result.mainTraces.filter(t => Array.isArray(t.y)))
      if (result.subTraces.length) subs.push({ title: result.subTitle, traces: result.subTraces })
      if (result.shapes) shps.push(...result.shapes)
    })
    return { mainTraces: mains, maTraces: mas, subplots: subs, indicatorShapes: shps }
  }, [records, indicators, ivData])

  // Longer history at the same bar size, so S/R can still show levels on a side the
  // loaded period has run out of (e.g. support after price breaks to a new low).
  const srHistoryKey = useMemo(() => {
    if (!recordsSource?.interval) return null
    const histPeriod = srHistoryPeriod(recordsSource.period, recordsSource.interval)
    return histPeriod ? `${recordsSource.ticker}|${histPeriod}|${recordsSource.interval}` : null
  }, [recordsSource])

  useEffect(() => {
    if (!showSR || !srHistoryKey || srHistory?.key === srHistoryKey) return undefined
    const [histTicker, histPeriod, histInterval] = srHistoryKey.split('|')
    const ctrl = new AbortController()
    pf(`/api/etf-screen/data?ticker=${encodeURIComponent(histTicker)}&period=${histPeriod}&mode=ohlcv&interval=${histInterval}&iv=0`, { signal: ctrl.signal })
      .then(r => r.json())
      .then(d => setSrHistory({ key: srHistoryKey, records: Array.isArray(d.records) ? d.records : [] }))
      .catch(() => { /* aborted or offline: S/R falls back to the loaded period alone */ })
    return () => ctrl.abort()
  }, [pf, showSR, srHistoryKey, srHistory])

  const srLevels = useMemo(() => {
    if (!showSR || !records.length) return null
    const history = srHistory && srHistory.key === srHistoryKey ? srHistory.records : undefined
    return findSupportResistance(records, { maxPerSide: srPerSide, history })
  }, [showSR, records, srPerSide, srHistory, srHistoryKey])
  // Only the side(s) the user chose to show; S1/R1 labels keep their ranking either way.
  const srShown = useMemo(() => srLevelsForSides(srLevels, srSides), [srLevels, srSides])

  // Watch the technical chart's width (its container mounts once bars are loaded)
  // and the room left below its top, so a chart with few panes can fill the screen.
  const techPlotShown = tab !== 'returns' && records.length > 0
  useEffect(() => {
    const el = plotRef.current
    if (!techPlotShown || !el || typeof ResizeObserver === 'undefined') return undefined
    const scroller = scrollParentOf(el)
    const page = el.closest('.page')
    const measureFit = () => {
      const box = techPlotBoxRef.current
      if (!box) return
      // Offsets in the scrolled content, so the answer is the same at any scroll position.
      const viewTop = scroller ? scroller.getBoundingClientRect().top + scroller.clientTop : 0
      const scrollTop = scroller ? scroller.scrollTop : window.scrollY
      const viewHeight = scroller ? scroller.clientHeight : document.documentElement.clientHeight
      const boxTop = box.getBoundingClientRect().top - viewTop + scrollTop
      const padBottom = page ? parseFloat(getComputedStyle(page).paddingBottom) || 0 : 0
      // A few px spare so rounding never adds a scrollbar.
      const fit = Math.max(0, Math.floor(viewHeight - boxTop - padBottom - 8))
      setTechFitHeight(prev => (Math.abs(prev - fit) >= 4 ? fit : prev))
    }
    const observer = new ResizeObserver(entries => {
      const own = entries.find(entry => entry.target === el)
      if (own) {
        const w = Math.round(own.contentRect?.width || 0)
        setTechPlotWidth(prev => (Math.abs(prev - w) >= 8 ? w : prev))
      }
      measureFit()
    })
    observer.observe(el)
    // Anything above the chart that changes height moves it: watch the page (and the
    // Split View pane, whose height is the screen there).
    if (page) observer.observe(page)
    if (scroller) observer.observe(scroller)
    window.addEventListener('resize', measureFit)
    measureFit()
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', measureFit)
    }
  }, [techPlotShown])

  // Chart patterns in the loaded bars: found for every type (so the menu can count
  // them), drawn for the types that are ticked. New bars re-run the search.
  const chartPatterns = useMemo(
    () => (showPatterns && records.length ? findChartPatterns(records) : []),
    [showPatterns, records],
  )
  const patternCounts = useMemo(() => {
    const counts = {}
    chartPatterns.forEach(p => { counts[p.key] = (counts[p.key] || 0) + 1 })
    return counts
  }, [chartPatterns])
  const patternsShown = useMemo(
    () => chartPatterns.filter(p => patternKeys.includes(p.key)),
    [chartPatterns, patternKeys],
  )

  // Candlestick patterns in the loaded bars: found for every type (so the menu can
  // count them and give each type's odds), drawn for the ticked types whose odds meet
  // the minimum.
  const candleFinds = useMemo(
    () => (showCandlePatterns && records.length ? findCandlestickPatterns(records) : []),
    [showCandlePatterns, records],
  )
  const candleStats = useMemo(() => summarizeCandlePatterns(candleFinds), [candleFinds])
  const candlesShown = useMemo(
    () => candleFinds.filter(f => candlePatternKeys.includes(f.key) && Math.round(f.odds.pct) >= candleMinOdds),
    [candleFinds, candlePatternKeys, candleMinOdds],
  )

  const { data: techData, layout: techLayout, regimeShapes = [], levelShapes = [] } = useMemo(() => {
    if (!records.length) return { data: [], layout: {}, regimeShapes: [], levelShapes: [] }
    const dates = records.map(r => r.date)
    const hasVolume = showVolume && records.some(r => r.volume > 0)
    const lowerCount = subplots.length + (hasVolume ? 1 : 0)
    const baseChartHeight = TECH_CHART_BASE_PX + lowerCount * TECH_CHART_PANE_PX
    // Embedded below other content, the chart keeps its base height rather than
    // stretching to the bottom of the screen.
    const chartHeight = Math.max(baseChartHeight, embedded ? 0 : techFitHeight)
    const totalRows = 1 + lowerCount
    const priceWeight = 3, volWeight = 1, subWeight = 1
    const totalWeight = priceWeight + (hasVolume ? volWeight : 0) + subplots.length * subWeight
    // Pane sizes are set at the base height; on a taller chart the volume and
    // indicator panes keep their pixel height and the price pane takes the rest.
    const paneScale = (baseChartHeight - PLOT_MARGIN.t - PLOT_MARGIN.b) / (chartHeight - PLOT_MARGIN.t - PLOT_MARGIN.b)
    const traces = []

    const chartLabel = ticker.trim().toUpperCase()
    const basePrice = records[0]?.close || 1
    const toPct = (v) => ((v - basePrice) / basePrice) * 100
    const isPct = chartScale === 'percent'

    if (isPct) {
      // Percentage mode — always line chart
      traces.push({ x: dates, y: records.map(r => toPct(r.close)), type: 'scatter', mode: 'lines', name: chartLabel, line: { color: '#2196F3', width: 2 }, xaxis: 'x', yaxis: 'y' })
    } else if (chartType === 'candlestick') {
      traces.push({ x: dates, open: records.map(r => r.open), high: records.map(r => r.high), low: records.map(r => r.low), close: records.map(r => r.close), type: 'candlestick', name: chartLabel, increasing: { line: { color: '#26A69A' } }, decreasing: { line: { color: '#EF5350' } }, xaxis: 'x', yaxis: 'y', hoverinfo: 'skip' })
      // Invisible scatter overlay for consistent OHLC hover on every bar
      traces.push({ x: dates, y: records.map(r => r.close), type: 'scatter', mode: 'markers', marker: { size: 0.1, color: 'rgba(0,0,0,0)' }, showlegend: false, hovertemplate: records.map(r => `<b>%{x|%a %b %d, %Y}</b><br>O: ${formatMoney(r.open)}<br>H: ${formatMoney(r.high)}<br>L: ${formatMoney(r.low)}<br>C: ${formatMoney(r.close)}<extra></extra>`), xaxis: 'x', yaxis: 'y' })
    } else {
      traces.push({ x: dates, y: records.map(r => r.close), type: 'scatter', mode: 'lines', name: chartLabel, line: { color: '#2196F3', width: 2 }, xaxis: 'x', yaxis: 'y' })
    }
    const studyNames = new Set(mainTraces.map(trace => trace.name))
    // SMA 50 / 200 in dollars (their value tags read these), drawn in % on a % chart.
    const smaTraces = smaOverlayTraces(records, { skipNames: studyNames })
    smaTraces.forEach(trace => traces.push({
      ...trace,
      y: isPct ? trace.y.map(v => (v == null ? null : toPct(v))) : trace.y,
      xaxis: 'x', yaxis: 'y',
    }))
    // Transform indicator overlays for percent mode
    mainTraces.forEach(t => {
      if (isPct && t.y) {
        traces.push({ ...t, y: t.y.map(v => v != null ? toPct(v) : null), xaxis: 'x', yaxis: 'y' })
      } else {
        traces.push({ ...t, xaxis: 'x', yaxis: 'y' })
      }
    })

    // Volume subplot
    let volAxisIdx = 2
    if (hasVolume) {
      const volumes = records.map(r => r.volume || 0)
      const volColors = records.map(r => r.close >= r.open ? 'rgba(38,166,154,0.6)' : 'rgba(239,83,80,0.6)')
      traces.push({ x: dates, y: volumes, type: 'bar', name: 'Volume', marker: { color: volColors }, yaxis: `y${volAxisIdx}`, xaxis: 'x', showlegend: false })
      volAxisIdx++
    }

    // Lower indicator subplots
    subplots.forEach((sub, i) => {
      const axisIdx = hasVolume ? i + 3 : i + 2
      sub.traces.forEach(t => traces.push({ ...t, xaxis: 'x', yaxis: `y${axisIdx}` }))
    })

    const gap = 0.03 * paneScale, domains = []
    const volH = (volWeight / totalWeight) * paneScale
    const subH = (subWeight / totalWeight) * paneScale
    let cursor = 1
    const priceH = 1 - (hasVolume ? volH : 0) - subplots.length * subH
    domains.push([cursor - priceH + (totalRows > 1 ? gap / 2 : 0), cursor])
    cursor -= priceH
    if (hasVolume) {
      const h = volH
      const top = cursor, bottom = cursor - h
      domains.push([Math.max(0, bottom + gap / 2), top - gap / 2])
      cursor -= h
    }
    subplots.forEach((_, i) => {
      const h = subH, top = cursor
      const bottom = cursor - h + (i < subplots.length - 1 ? gap / 2 : 0)
      domains.push([Math.max(0, bottom), top - gap / 2])
      cursor -= h
    })

    // Compute axis expansion ranges
    const closes = records.map(r => r.close)
    const highs = records.map(r => r.high)
    const lows = records.map(r => r.low)
    const priceMin = Math.min(...(isPct ? closes.map(v => toPct(v)) : lows))
    const priceMax = Math.max(...(isPct ? closes.map(v => toPct(v)) : highs))
    const priceRange = priceMax - priceMin || 1
    const yPadTop = priceRange * (yExpandTopNum / 100)
    const yPadBot = priceRange * (yExpandBotNum / 100)

    // Percent levels sit at fixed moves from a reference price; extend the price
    // axis so every selected level is on screen.
    const pctBase = showPctLevels ? percentLevelBase(records, pctLevelBase) : null
    const pctLevelList = showPctLevels ? percentLevels(pctBase, pctLevelKeys, pctLevelColors, pctLevelCustom) : []
    const toAxisY = (price) => (isPct ? toPct(price) : price)
    let yLo = priceMin - yPadBot
    let yHi = priceMax + yPadTop
    // Support / resistance from older history can sit outside the loaded period's
    // range too, so its lines and bands get the same treatment.
    const lvlYs = pctLevelList.map(l => toAxisY(l.price))
    if (srShown) {
      ;[...srShown.support, ...srShown.resistance].forEach(l => {
        if (Number.isFinite(l.low) && Number.isFinite(l.high)) lvlYs.push(toAxisY(l.low), toAxisY(l.high))
      })
    }
    if (lvlYs.length) {
      const lvlMin = Math.min(...lvlYs)
      const lvlMax = Math.max(...lvlYs)
      const span = Math.max(yHi, lvlMax) - Math.min(yLo, lvlMin)
      if (lvlMin < yLo) yLo = lvlMin - span * 0.03
      if (lvlMax > yHi) yHi = lvlMax + span * 0.03
    }
    const canPlot = (price) => Number.isFinite(price) && (chartScale !== 'log' || price > 0)

    // Price and moving-average tags at the right edge of the price pane, like a
    // broker's price axis. The price tag is green when the price is up on the day
    // (from Yahoo's previous close, else the prior bar's close) and red when it is
    // down; each moving average's tag is filled in its line's color. The bars carry
    // the live quote, so the tags move with it.
    const lastClose = lastFinite(closes)
    const quoteForBars = liveQuote && liveQuote.ticker === String(recordsSource?.ticker || '').toUpperCase()
      && liveQuote.price === lastClose ? liveQuote : null
    const priorClose = Number.isFinite(quoteForBars?.previous_close)
      ? quoteForBars.previous_close
      : records.length > 1 ? records[records.length - 2].close : null
    let priceTag = null
    if (canPlot(lastClose)) {
      const up = !Number.isFinite(priorClose) || lastClose >= priorClose
      const hover = [`<b>${chartLabel} ${formatMoney(lastClose)}</b>`]
      if (Number.isFinite(priorClose) && priorClose > 0) {
        const chg = lastClose - priorClose
        hover.push(`${chg >= 0 ? '+' : ''}${formatMoney(chg)} (${chg >= 0 ? '+' : ''}${((chg / priorClose) * 100).toFixed(2)}%) from ${formatMoney(priorClose)}`)
      }
      if (quoteForBars?.time) hover.push(`Yahoo quote, ${quoteForBars.time} ET`)
      priceTag = { value: lastClose, color: up ? '#26A69A' : '#EF5350', text: `<b>${formatMoney(lastClose)}</b>`, hover: hover.join('<br>') }
    }
    // One tag per line, at its value on the last bar. Some studies draw a line as
    // several traces (the Hull MA is a run of green/red segments sharing one name),
    // so only a trace that reaches the last bar counts, and the last such trace for a
    // name wins: the segment the line is on now, in its current color.
    const lastBarDate = dates[dates.length - 1]
    const maTagsByName = new Map()
    ;[...smaTraces, ...maTraces].forEach(t => {
      const xs = Array.isArray(t.x) ? t.x : []
      if (!xs.length || xs[xs.length - 1] !== lastBarDate) return
      const value = t.y[t.y.length - 1]
      if (!canPlot(value)) return
      const color = t.line?.color || '#9E9E9E'
      maTagsByName.set(t.name, { value, color, text: `<b>${formatMoney(value)}</b> ${t.name}`, hover: `${t.name}: ${formatMoney(value)}` })
    })
    const maTags = [...maTagsByName.values()]
    // The tag column: a 2px gap off the plot, the widest tag (text, 2px pad and 1px
    // border each side) and a little air before anything further right.
    const AXIS_TAG_SHIFT = 2
    const tagTexts = [priceTag, ...maTags].filter(Boolean).map(t => t.text)
    const tagGutterPx = tagTexts.length
      ? AXIS_TAG_SHIFT + Math.ceil(Math.max(...tagTexts.map(t => measureLabelPx(t, LEVEL_LABEL_FONT_SIZE)))) + 6 + 4
      : 0

    // Gutter label text, shared by the margin estimate just below and the labels
    // themselves further down.
    const pctLevelText = (lvl) => `<b>${percentLevelLabel(lvl.pct)}</b> ${formatMoney(lvl.price)}`
    const pctBaseText = `0% (period high) ${formatMoney(pctBase)}`
    const srLevelLines = (lvl) => {
      const kind = lvl.label.startsWith('S') ? 'Support' : 'Resistance'
      // How far the last close has to fall (support) or rise (resistance) to reach it.
      const distance = levelDistanceLabel(lvl.pctFromClose)
      const touches = `${lvl.touches} touch${lvl.touches === 1 ? '' : 'es'}`
      const lines = [
        `<b>${lvl.label}</b> ${kind} ${formatMoney(lvl.price)}${lvl.testing ? ' · testing' : ''}`,
        distance ? `<b>${distance}</b> · ${touches}` : touches,
      ]
      if (lvl.fromHistory && lvl.lastDate) lines.push(`last touch ${levelDateLabel(lvl.lastDate)}`)
      return lines
    }
    // Room the price-axis numbers and the "Price" title need left of the plot; the
    // % level labels go beyond it. The original margin is the floor.
    const tickReserveFor = (lo, hi) => {
      const widestTick = isPct
        ? `-${Math.round(Math.max(Math.abs(lo), Math.abs(hi)))}%`
        : `$${Math.round(Math.max(Math.abs(lo), Math.abs(hi)))}.0`
      return Math.max(PLOT_MARGIN.l, Math.ceil(measureLabelPx(widestTick, 12)) + 34)
    }
    // Gutter width: gutter shift + label box (text, 2px pad and 1px border each
    // side) + a little air.
    const gutterTextPx = (texts) => (texts.length
      ? LEVEL_GUTTER_SHIFT + Math.ceil(Math.max(...texts.map(t => measureLabelPx(t, LEVEL_LABEL_FONT_SIZE)))) + 8
      : 0)
    const pctGutterTexts = pctLevelList.filter(l => canPlot(l.price)).map(pctLevelText)
    if (pctLevelList.length && pctLevelBase === 'high' && canPlot(pctBase)) pctGutterTexts.push(pctBaseText)
    const srGutterTexts = srShown
      ? [...srShown.resistance, ...srShown.support].filter(l => canPlot(l.price)).map(l => srLevelLines(l).join('<br>'))
      : []
    // The side margins the gutters will need, so the label geometry below works
    // from the plot's real width rather than the chart's.
    const rightMarginPx = PLOT_MARGIN.r + tagGutterPx + gutterTextPx(srGutterTexts)
    const leftMarginPx = pctGutterTexts.length ? tickReserveFor(yLo, yHi) + gutterTextPx(pctGutterTexts) : PLOT_MARGIN.l

    // Hi/Lo labels mark the period's highest and lowest bar: the wicks on a candle
    // chart, the closes on line and % charts, where the closes are what's drawn. Each
    // label sits on an arrow above the high / below the low, so a fixed (non-log) axis
    // gets room for it; a log axis autoranges, and Plotly fits annotations itself.
    const hiLoClosesOnly = isPct || chartType !== 'candlestick'
    const hiLo = showHighLow ? periodHighLow(records, hiLoClosesOnly ? 'close' : 'bar') : null
    if (hiLo && chartScale !== 'log') {
      const panePx = (chartHeight - PLOT_MARGIN.t - PLOT_MARGIN.b) * (domains[0][1] - domains[0][0])
      const roomFrac = panePx > 0 ? Math.min(0.3, (HILO_ARROW_PX + LEVEL_LABEL_FONT_SIZE * 1.3 + 18) / panePx) : 0
      const hiY = toAxisY(hiLo.high.price)
      const loY = toAxisY(hiLo.low.price)
      // Widening one end shrinks the room at the other in pixel terms, so settle it in a few passes.
      for (let pass = 0; pass < 3; pass += 1) {
        const span = yHi - yLo
        yHi = Math.max(yHi, hiY + span * roomFrac)
        yLo = Math.min(yLo, loY - span * roomFrac)
      }
    }

    // Label geometry in screen pixels, so labels can be kept off each other: px per bar
    // from the measured plot width (estimated until it has been measured) and price-axis
    // units per px from the current range (estimated on a log axis, which autoranges).
    const paneHeightPx = (chartHeight - PLOT_MARGIN.t - PLOT_MARGIN.b) * (domains[0][1] - domains[0][0])
    const plotWidthPx = Math.max(200, (techPlotWidth || 1000) - leftMarginPx - rightMarginPx)
    // Leave about 2.5% of the plot clear unless the user chose a bar count.
    const intraday = (dates[0] || '').length > 10
    const rightBars = xExpandNum || Math.ceil(dates.length / 40)
    const barPx = plotWidthPx / (dates.length + 1.5 + rightBars)
    const axisUnit = (price) => (chartScale === 'log' ? Math.log10(price) : toAxisY(price))
    const axisUnitsPerPx = () => {
      let lo = yLo
      let hi = yHi
      if (chartScale === 'log') {
        const l = Math.log10(Math.min(...lows.filter(v => v > 0)))
        const h = Math.log10(Math.max(...highs))
        lo = l - (h - l) * 0.05
        hi = h + (h - l) * 0.05
      }
      return paneHeightPx > 0 && hi > lo ? (hi - lo) / paneHeightPx : 0
    }
    const levelLabelHeightPx = LEVEL_LABEL_FONT_SIZE * 1.3 + 8
    const labelWidthPx = (html, size) => measureLabelPx(html, size) + 10
    const hiLoText = (pt, name) => {
      const when = levelDateLabel(pt.date)
      return `<b>${name}</b> ${formatMoney(pt.price)}${when ? ` · ${when}` : ''}`
    }
    const hiLoNames = hiLoClosesOnly ? ['High close', 'Low close'] : ['High', 'Low']
    // Hi/Lo labels hang inward near either end of the chart, centered elsewhere.
    const hiLoAnchor = (index) => {
      const frac = dates.length > 1 ? index / (dates.length - 1) : 0.5
      return frac > 0.85 ? 'right' : frac < 0.15 ? 'left' : 'center'
    }

    // Off High label: normally just above its line, hanging left from the drop line.
    // When the Hi/Lo high label's arrow would come up through it (the period high sits
    // under the label and barely above the line), it stacks above the High label
    // instead, on a connector rising from the same point, so it covers neither
    // the arrow nor the bars.
    const offHigh = showOffHigh ? drawdownFromHigh(records) : null
    const offHighText = offHigh
      ? `<b>${drawdownLabel(offHigh.pct)}</b> ${formatMoney(offHigh.high)} · ${levelDateLabel(offHigh.highDate)}`
      : ''
    const offHighShiftPx = offHigh?.pct < 0 ? Math.min(barPx * rightBars * 0.75, barPx / 2 + 10) : 0
    const offHighRight = offHigh ? offHigh.closeIndex + offHighShiftPx / barPx : 0
    const offHighSpanBars = offHigh ? labelWidthPx(offHighText, LEVEL_LABEL_FONT_SIZE) / barPx : 0
    // How far above its line the High label's arrow starts, in px (0 on a line chart).
    const hiLoRisePx = (upp) => (hiLo && offHigh && upp > 0
      ? Math.max(0, (axisUnit(hiLo.high.price) - axisUnit(offHigh.high)) / upp)
      : 0)
    let offHighStacked = false
    if (offHigh && hiLo) {
      // The arrow's head is about 8px wide and px per bar is an estimate, so the arrow
      // counts as under the label from 12px beyond its left end; likewise its tip
      // counts as clear of the label only once it rises 6px above the label's top.
      const slackBars = Math.max(0.5, 12 / barPx)
      const underLabel = hiLo.high.index >= offHighRight - offHighSpanBars - slackBars
      offHighStacked = underLabel && hiLoRisePx(axisUnitsPerPx()) < levelLabelHeightPx + 6
    }
    // The stacked label's bottom, in px above its line: over the High label and its arrow.
    const offHighLiftPx = (upp) => hiLoRisePx(upp) + HILO_ARROW_PX + levelLabelHeightPx + 4
    if (offHighStacked && chartScale !== 'log' && paneHeightPx > 0) {
      const lineY = toAxisY(offHigh.high)
      for (let pass = 0; pass < 3; pass += 1) {
        const span = yHi - yLo
        const needPx = offHighLiftPx(axisUnitsPerPx()) + levelLabelHeightPx + 6
        yHi = Math.max(yHi, lineY + span * Math.min(0.4, needPx / paneHeightPx))
      }
    }

    // Labels already on the chart that candlestick codes (and their arrows) must stay
    // off: the Hi/Lo labels and the Off High label, each as its text box plus, where it
    // has one, a thin arrow or connector. In bar indexes across and, for a given axis
    // scale, px up and down.
    const fixedLabelBoxes = (upp) => {
      if (!(upp > 0)) return []
      const boxes = []
      const thin = 3 / barPx // an arrow is a few px wide
      if (hiLo) {
        [[hiLo.high, hiLoNames[0], true], [hiLo.low, hiLoNames[1], false]].forEach(([pt, name, above]) => {
          const base = axisUnit(pt.price) / upp
          if (!Number.isFinite(base)) return
          const w = labelWidthPx(hiLoText(pt, name), LEVEL_LABEL_FONT_SIZE) / barPx
          const anchor = hiLoAnchor(pt.index)
          const from = anchor === 'right' ? pt.index - w : anchor === 'left' ? pt.index : pt.index - w / 2
          const arrow = above ? [base, base + HILO_ARROW_PX] : [base - HILO_ARROW_PX, base]
          const box = above
            ? [base + HILO_ARROW_PX, base + HILO_ARROW_PX + levelLabelHeightPx]
            : [base - HILO_ARROW_PX - levelLabelHeightPx, base - HILO_ARROW_PX]
          boxes.push({ from: pt.index - thin, to: pt.index + thin, box: arrow })
          boxes.push({ from, to: from + w, box })
        })
      }
      if (offHigh) {
        const base = axisUnit(offHigh.high) / upp
        if (Number.isFinite(base)) {
          const lift = offHighStacked ? offHighLiftPx(upp) : 0
          if (offHighStacked) {
            boxes.push({ from: offHighRight - thin, to: offHighRight + thin, box: [base, base + lift] })
          }
          boxes.push({
            from: offHighRight - offHighSpanBars,
            to: offHighRight,
            box: [base + lift, base + lift + levelLabelHeightPx],
          })
        }
      }
      return boxes
    }

    // Candlestick-pattern codes hang below bullish patterns and sit above bearish ones,
    // moved outward in pixels where they would land on another label. A fixed (non-log)
    // axis gets room for each one, then the labels are placed again on the final
    // scale; a log axis autoranges around the annotations itself.
    let candleOffsets = []
    if (candlesShown.length) {
      const panePx = paneHeightPx
      const anchorPrice = (f) => (f.bias === 'bullish' ? f.bottom : f.top)
      const placeLabels = () => {
        const upp = axisUnitsPerPx()
        return placeCandleLabels(candlesShown, {
          barCount: dates.length,
          unitsPerPx: upp,
          axisValue: f => axisUnit(anchorPrice(f)),
          arrowPx: CANDLE_ARROW_PX,
          labelPx: CANDLE_LABEL_PX,
          halfBars: f => labelWidthPx(`<b>${f.code}</b>`, 10) / 2 / barPx,
          obstacles: fixedLabelBoxes(upp),
        })
      }
      const makeRoom = () => {
        for (let pass = 0; pass < 3; pass += 1) {
          const span = yHi - yLo
          candlesShown.forEach((f, k) => {
            const room = span * Math.min(0.35, (CANDLE_ARROW_PX + candleOffsets[k] + CANDLE_LABEL_PX + 4) / panePx)
            if (f.bias === 'bullish') yLo = Math.min(yLo, toAxisY(f.bottom) - room)
            else yHi = Math.max(yHi, toAxisY(f.top) + room)
          })
        }
      }
      candleOffsets = placeLabels()
      if (chartScale !== 'log' && panePx > 0) {
        makeRoom()
        candleOffsets = placeLabels()
        makeRoom()
      }
    }

    // X-axis range: pad ~1.5 bars before the first bar so it clears the y-axis labels.
    const sessionRangeBreaks = tradingSessionRangeBreaks(dates)
    const lastDate = dates[dates.length - 1]
    let xRange = undefined
    if (lastDate && dates.length > 1 && intraday) {
      // Pad by the bars' own spacing (not a day), in exchange time as the bars are drawn.
      const barMs = medianBarMs(dates) || 60000
      xRange = [
        formatBarTime(barTimeMs(dates[0]) - barMs * 1.5),
        formatBarTime(barTimeMs(lastDate) + barMs * rightBars),
      ]
    } else if (lastDate && dates.length > 1) {
      const d1 = new Date(dates[Math.max(0, dates.length - 2)])
      const d2 = new Date(lastDate)
      const barMs = Math.max(d2 - d1, 86400000) // at least 1 day
      const fmtX = (ms) => new Date(ms).toISOString().slice(0, 10)
      const leftMs = new Date(dates[0]).getTime() - barMs * 1.5
      let rightMs = d2.getTime() + barMs * rightBars
      if (!xExpandNum && sessionRangeBreaks.length) {
        // Count visible weekdays even when the last two candles straddle a weekend.
        const end = new Date(d2)
        for (let remaining = rightBars; remaining > 0;) {
          end.setUTCDate(end.getUTCDate() + 1)
          if (end.getUTCDay() !== 0 && end.getUTCDay() !== 6) remaining--
        }
        rightMs = end.getTime()
      }
      xRange = [fmtX(leftMs), fmtX(rightMs)]
    }

    // Build TOS-style x-axis ticks: month labels + spaced day numbers; intraday
    // bars get the date at each new day and times between.
    const intradayTicks = intraday ? intradayAxisTicks(dates, Math.max(4, Math.floor(plotWidthPx / 70))) : null
    const xTickVals = intradayTicks ? intradayTicks.vals : []
    const xTickTexts = intradayTicks ? intradayTicks.texts : []
    const monthNames = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
    let prevMonth = null
    // Show day numbers spaced every N bars so they don't crowd
    const dayStep = dates.length > 300 ? 10 : dates.length > 120 ? 5 : dates.length > 60 ? 3 : 2
    // Pre-scan to find which indices are month boundaries so we can skip day ticks near them
    const monthBoundaries = new Set()
    for (let i = 0; i < dates.length; i++) {
      const mo = new Date(dates[i]).getMonth()
      if (i > 0 && mo !== new Date(dates[i - 1]).getMonth()) monthBoundaries.add(i)
    }
    const buf = Math.max(3, dayStep) // buffer zone around month labels
    for (let i = 0; i < dates.length && !intradayTicks; i++) {
      const d = new Date(dates[i])
      const mo = d.getMonth()
      const day = d.getDate()
      if (mo !== prevMonth) {
        xTickVals.push(dates[i])
        xTickTexts.push(monthNames[mo])
        prevMonth = mo
      } else if (i % dayStep === 0) {
        // Skip day tick if it's too close (before or after) a month boundary
        let nearMonth = false
        for (const b of monthBoundaries) {
          if (Math.abs(i - b) <= buf) { nearMonth = true; break }
        }
        if (!nearMonth) {
          xTickVals.push(dates[i])
          xTickTexts.push(String(day))
        }
      }
    }

    // A log price axis gets the same explicit range as a linear one, in log10 units.
    // Left to autorange, Plotly stretched it to fit the % level and S/R lines, but the
    // code that spaces labels and tags could only guess that range from the candles,
    // so on a tall axis it spaced them too closely and they overlapped.
    const logAxisRange = chartScale === 'log' && !isPct ? (() => {
      const positiveLows = lows.filter(v => v > 0)
      if (!positiveLows.length) return null
      const lo = yLo > 0 ? yLo : Math.min(...positiveLows) * 0.95
      const hi = yHi > lo ? yHi : Math.max(...highs) * 1.05
      return hi > lo ? [Math.log10(lo), Math.log10(hi)] : null
    })() : null

    const layout = {
      template: 'plotly_dark', paper_bgcolor: '#1e1e2f', plot_bgcolor: '#1e1e2f',
      font: { color: '#e0e0e0', size: 12 }, margin: { ...PLOT_MARGIN },
      height: chartHeight,
      xaxis: { rangeslider: { visible: false }, type: 'date', rangebreaks: sessionRangeBreaks, gridcolor: '#333', hoverformat: intraday ? '%a %b %d, %H:%M' : '%a %b %d, %Y', tickvals: xTickVals, ticktext: xTickTexts, tickfont: { size: 9, color: '#aaa' }, tickangle: 0, showspikes: true, spikemode: 'across', spikethickness: 1, spikecolor: '#888', spikedash: 'dot', ...(xRange ? { range: xRange } : {}) },
      yaxis: {
        title: isPct ? 'Change (%)' : 'Price',
        domain: domains[0], gridcolor: '#333',
        tickprefix: isPct ? '' : '$',
        type: chartScale === 'log' ? 'log' : 'linear',
        ticksuffix: isPct ? '%' : '',
        range: chartScale !== 'log' ? [yLo, yHi] : (logAxisRange || undefined),
        showspikes: true, spikemode: 'across', spikethickness: 1, spikecolor: '#888', spikedash: 'dot',
      },
      // Same gap above the price pane at any chart height.
      legend: { orientation: 'h', y: 1 + 0.08 * paneScale, x: 0.5, xanchor: 'center', font: { size: 11 } },
      hovermode: 'closest',
      newshape: { line: { color: drawColor, width: 2, dash: drawDash }, fillcolor: `${drawColor}26`, opacity: 0.8 },
      modebar: { orientation: 'v', bgcolor: 'rgba(30,30,47,0.8)', color: '#aaa', activecolor: '#FFD740' },
      dragmode: drawMode === 'trendline' ? 'drawline' : drawMode === 'hline' ? 'drawline' : drawMode === 'rect' ? 'drawrect' : drawMode === 'path' ? 'drawopenpath' : 'zoom',
      // Keeps a zoom or pan through live-price redraws; a new Load, chart type or
      // scale starts from the full view again.
      uirevision: `tech-${recordsSource?.loadId ?? 0}-${chartType}-${chartScale}`,
    }
    if (hasVolume) {
      layout.yaxis2 = { title: 'Volume', domain: domains[1], gridcolor: '#333', showspikes: true, spikemode: 'across', spikethickness: 1, spikecolor: '#888', spikedash: 'dot' }
    }
    subplots.forEach((sub, i) => {
      const domainIdx = hasVolume ? i + 2 : i + 1
      const axisIdx = hasVolume ? i + 3 : i + 2
      layout[`yaxis${axisIdx}`] = { title: sub.title, domain: domains[domainIdx], gridcolor: '#333', showspikes: true, spikemode: 'across', spikethickness: 1, spikecolor: '#888', spikedash: 'dot' }
    })
    // Markov regime shading — confined to the price pane (domains[0]) so it sits
    // behind the candles only, not over the volume / indicator panes below.
    const [priceBot, priceTop] = domains[0]
    const regimeShapes = regimeRuns.map(run => ({
      type: 'rect', xref: 'x', yref: 'paper', layer: 'below',
      x0: dates[run.start], x1: dates[run.end], y0: priceBot, y1: priceTop,
      fillcolor: REGIME_COLORS[run.regime], line: { width: 0 },
    }))

    // Percent / support-resistance overlays. Shapes on a log axis take data values,
    // annotations take log10 values.
    const levelShapes = []
    const levelAnnotations = []
    const annotY = (price) => (chartScale === 'log' ? Math.log10(price) : toAxisY(price))
    const labelBg = isDark ? 'rgba(30,30,47,0.85)' : 'rgba(255,255,255,0.88)'
    const levelLabel = (price, text, color, side) => ({
      x: side === 'left' ? 0 : 1, xref: 'paper', xanchor: side,
      xshift: side === 'left' ? 4 : -4,
      y: annotY(price), yref: 'y', yanchor: 'bottom',
      text, showarrow: false,
      font: { color, size: 11 },
      bgcolor: labelBg, bordercolor: color, borderwidth: 1, borderpad: 2,
    })

    // Off High: the drop from the period's highest close to the last close.
    if (offHigh && canPlot(offHigh.high) && canPlot(offHigh.close)) {
      const highY = toAxisY(offHigh.high)
      const lastX = dates[offHigh.closeIndex]
      levelShapes.push({
        type: 'line', layer: 'between', xref: 'x', x0: dates[offHigh.highIndex], x1: lastX, yref: 'y', y0: highY, y1: highY,
        line: { color: OFF_HIGH_COLOR, width: 1.5, dash: 'dot' },
      })
      if (offHigh.pct < 0) {
        // Anchor both segments to the last date so weekends don't swallow the gap.
        const guide = {
          type: 'line', layer: 'between', xref: 'x', xsizemode: 'pixel', xanchor: lastX,
          x1: offHighShiftPx, yref: 'y', y0: highY,
        }
        levelShapes.push({
          ...guide, x0: 0, y1: highY,
          line: { color: OFF_HIGH_COLOR, width: 1.5, dash: 'dot' },
        }, {
          ...guide, x0: offHighShiftPx, y1: toAxisY(offHigh.close),
          line: { color: OFF_HIGH_COLOR, width: 2, dash: 'dash' },
        })
      }
      levelAnnotations.push({
        ...levelLabel(offHigh.high, offHighText, OFF_HIGH_COLOR, 'right'),
        x: lastX, xref: 'x', xshift: offHighShiftPx,
        ...(offHighStacked && {
          showarrow: true, arrowhead: 0, arrowwidth: 1.5, arrowcolor: OFF_HIGH_COLOR, standoff: 0,
          ax: 0, ay: -offHighLiftPx(axisUnitsPerPx()),
        }),
      })
    }

    // Hi/Lo: a label on an arrow above the period's high bar and below its low bar.
    // Near either end of the chart a label hangs inward so it isn't cut off.
    const hiLoAnnotations = []
    if (hiLo) {
      const hiLoLabel = (pt, name, color, above) => {
        return {
          x: dates[pt.index], xref: 'x', y: annotY(pt.price), yref: 'y',
          text: hiLoText(pt, name),
          showarrow: true, arrowhead: 2, arrowsize: 1, arrowwidth: 1.5, arrowcolor: color,
          ax: 0, ay: above ? -HILO_ARROW_PX : HILO_ARROW_PX,
          xanchor: hiLoAnchor(pt.index),
          yanchor: above ? 'bottom' : 'top',
          font: { color, size: LEVEL_LABEL_FONT_SIZE },
          bgcolor: labelBg, bordercolor: color, borderwidth: 1, borderpad: 2,
        }
      }
      if (canPlot(hiLo.high.price)) {
        hiLoAnnotations.push(hiLoLabel(hiLo.high, hiLoNames[0], PERIOD_HIGH_COLOR, true))
      }
      if (canPlot(hiLo.low.price)) {
        hiLoAnnotations.push(hiLoLabel(hiLo.low, hiLoNames[1], PERIOD_LOW_COLOR, false))
      }
    }

    // Chart patterns, each in its own color: solid once it broke out the way it
    // points, dotted while still forming, dashed if it broke the other way. Point tags
    // (LS / H / RS) mark the shoulders and head; the name label's hover text gives the
    // dates, the measurements and, once confirmed, the measured move.
    const patternAnnotations = []
    const patternNameLabels = [] // { ann, index, side } for the overlap pass below
    patternsShown.forEach(p => {
      const dash = p.status === 'forming' ? 'dot' : p.status === 'failed' ? 'dash' : 'solid'
      const polyline = (pts, width) => pts.forEach((b, i) => {
        const a = pts[i - 1]
        if (!a || !dates[a.index] || !dates[b.index] || !canPlot(a.price) || !canPlot(b.price)) return
        levelShapes.push({
          type: 'line', xref: 'x', yref: 'y',
          x0: dates[a.index], x1: dates[b.index], y0: toAxisY(a.price), y1: toAxisY(b.price),
          line: { color: p.color, width, dash },
        })
      })
      polyline(p.outline, 1.5)
      p.lines.forEach(l => polyline(l.pts, l.width || 2))
      p.tags.forEach(t => {
        if (!dates[t.index] || !canPlot(t.price)) return
        patternAnnotations.push({
          x: dates[t.index], xref: 'x', y: annotY(t.price), yref: 'y',
          text: t.text, showarrow: false,
          yanchor: t.side === 'above' ? 'bottom' : 'top', yshift: t.side === 'above' ? 2 : -2,
          font: { color: p.color, size: 10 },
        })
      })
      const at = p.labelAt
      if (!dates[at.index] || !canPlot(at.price)) return
      const statusTag = p.status === 'forming' ? ' (forming)' : p.status === 'failed' ? ' (broke down)' : ''
      const statusLine = p.status === 'forming'
        ? 'Forming: no breakout yet'
        : p.status === 'failed'
          ? 'Broke down instead of out'
          : `Confirmed: broke ${p.bias === 'bearish' ? 'down' : 'out'}`
      const hover = [
        `<b>${p.name}</b>`,
        `${levelDateLabel(dates[p.startIndex])} to ${levelDateLabel(dates[p.endIndex])}`,
        statusLine,
        p.summary,
      ]
      if (p.target != null) hover.push(`Measured move: ${formatMoney(p.target)}`)
      const nameLabel = {
        x: dates[at.index], xref: 'x', y: annotY(at.price), yref: 'y',
        text: `<b>${p.short}</b>${statusTag}`, showarrow: false,
        yanchor: at.side === 'above' ? 'bottom' : 'top',
        yshift: (at.side === 'above' ? 1 : -1) * (at.shift || 6),
        font: { color: p.color, size: 10 },
        bgcolor: labelBg, bordercolor: p.color, borderwidth: 1, borderpad: 2,
        hovertext: hover.join('<br>'),
        hoverlabel: { bgcolor: '#1e1e2f', bordercolor: p.color, font: { color: '#e0e0e0', size: 11 } },
      }
      patternAnnotations.push(nameLabel)
      patternNameLabels.push({ ann: nameLabel, index: at.index, side: at.side })
    })
    // Name labels that would land on each other (close in time, same side, within a
    // label's height) move one label height at a time: outward first, then inward,
    // never out of the price pane. A label is about a tenth of the plot wide; heights
    // use the price pane's units per pixel (on a log axis, an estimate of its range).
    if (patternNameLabels.length > 1) {
      const panePx = (chartHeight - PLOT_MARGIN.t - PLOT_MARGIN.b) * (priceTop - priceBot)
      let paneLo = yLo
      let paneHi = yHi
      if (logAxisRange) {
        ;[paneLo, paneHi] = logAxisRange
      } else if (chartScale === 'log') {
        const lo = Math.log10(Math.min(...lows.filter(v => v > 0)))
        const hi = Math.log10(Math.max(...highs))
        paneLo = lo - (hi - lo) * 0.05
        paneHi = hi + (hi - lo) * 0.05
      }
      const unitsPerPx = panePx > 0 && paneHi > paneLo ? (paneHi - paneLo) / panePx : 0
      const labelBars = Math.max(3, dates.length * 0.1)
      const labelPx = 17
      const placed = []
      if (unitsPerPx > 0) {
        const loPx = paneLo / unitsPerPx
        const hiPx = paneHi / unitsPerPx
        patternNameLabels.sort((a, b) => a.index - b.index).forEach(m => {
          const basePx = m.ann.y / unitsPerPx
          const outward = m.side === 'above' ? labelPx : -labelPx
          const start = m.ann.yshift
          // Label box in px: from its anchor up (above) or down (below).
          const fits = (px) => (m.side === 'above' ? px >= loPx && px + labelPx <= hiPx : px - labelPx >= loPx && px <= hiPx)
          const free = (px) => !placed.some(q => q.side === m.side && Math.abs(q.index - m.index) < labelBars && Math.abs(q.px - px) < labelPx)
          for (const k of [0, 1, -1, 2, -2, 3, -3, 4]) {
            const px = basePx + start + k * outward
            if (fits(px) && free(px)) { m.ann.yshift = start + k * outward; break }
          }
          placed.push({ index: m.index, side: m.side, px: basePx + m.ann.yshift })
        })
      }
    }

    // Candlestick patterns: a faint box around each pattern's candles, and its code on
    // an arrow, below the box for bullish patterns (green ▲) and above it for bearish
    // ones (red ▼). Hovering the code gives the name, the dates, the chance of the
    // expected move and how this one turned out.
    const candleAnnotations = []
    candlesShown.forEach((f, k) => {
      if (!canPlot(f.top) || !canPlot(f.bottom) || !dates[f.endIndex]) return
      const box = candleBoxX(dates, f.startIndex, f.endIndex)
      if (box) {
        levelShapes.push({
          type: 'rect', xref: 'x', yref: 'y', layer: 'below',
          x0: box.x0, x1: box.x1, y0: toAxisY(f.bottom), y1: toAxisY(f.top),
          line: { color: f.color, width: 1 }, fillcolor: f.fill,
        })
      }
      const above = f.bias === 'bearish'
      candleAnnotations.push({
        x: dates[f.endIndex], xref: 'x', y: annotY(above ? f.top : f.bottom), yref: 'y',
        text: `<b>${f.code}</b>`,
        showarrow: true, arrowhead: 0, arrowwidth: 1, arrowcolor: f.color, standoff: 1,
        ax: 0, ay: (CANDLE_ARROW_PX + (candleOffsets[k] || 0)) * (above ? -1 : 1),
        xanchor: 'center', yanchor: above ? 'bottom' : 'top',
        font: { color: f.color, size: 10 },
        bgcolor: labelBg, bordercolor: f.color, borderwidth: 1, borderpad: 1,
        hovertext: candlePatternHover(f, dates, levelDateLabel).join('<br>'),
        hoverlabel: { bgcolor: '#1e1e2f', bordercolor: f.color, font: { color: '#e0e0e0', size: 11 } },
      })
    })
    // Outermost codes first, so a code nearer its bars is drawn over a stacked
    // neighbor's arrow rather than under it.
    candleAnnotations.sort((a, b) => Math.abs(b.ay) - Math.abs(a.ay))

    // Level labels sit in gutters outside the plot area so they never cover bars:
    // % levels on the left, beyond the price-axis numbers, and S/R on the right,
    // beyond the price and moving-average tags. The margins widen below to fit the
    // longest label on each side.
    const gutterLabel = (price, text, color, side) => ({
      x: side === 'left' ? 0 : 1, xref: 'paper',
      xanchor: side === 'left' ? 'right' : 'left',
      xshift: side === 'left' ? -(tickReservePx + LEVEL_GUTTER_SHIFT) : tagGutterPx + LEVEL_GUTTER_SHIFT,
      y: annotY(price), yref: 'y', yanchor: 'middle',
      text, align: side === 'left' ? 'right' : 'left', showarrow: false,
      font: { color, size: LEVEL_LABEL_FONT_SIZE },
      bgcolor: labelBg, bordercolor: color, borderwidth: 1, borderpad: 2,
    })
    const tickReservePx = tickReserveFor(yLo, yHi)

    const pctGutter = []
    if (pctLevelList.length) {
      if (pctLevelBase === 'high' && canPlot(pctBase)) {
        levelShapes.push({
          type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: toAxisY(pctBase), y1: toAxisY(pctBase),
          line: { color: '#9E9E9E', width: 1, dash: 'dot' },
        })
        pctGutter.push(gutterLabel(pctBase, pctBaseText, '#9E9E9E', 'left'))
      }
      pctLevelList.forEach(lvl => {
        if (!canPlot(lvl.price)) return
        levelShapes.push({
          type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: toAxisY(lvl.price), y1: toAxisY(lvl.price),
          line: { color: lvl.color, width: 1.5, dash: 'dash' },
        })
        pctGutter.push(gutterLabel(lvl.price, pctLevelText(lvl), lvl.color, 'left'))
      })
    }

    const srGutter = []
    let srGutterLines = 1
    if (srShown) {
      const addSR = (lvl, color) => {
        if (!canPlot(lvl.price)) return
        const half = srShown.tolerance * 0.25
        const bandLo = Math.min(lvl.low, lvl.price - half)
        const bandHi = Math.max(lvl.high, lvl.price + half)
        if (canPlot(bandLo)) {
          levelShapes.push({
            type: 'rect', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: toAxisY(bandLo), y1: toAxisY(bandHi),
            fillcolor: color, opacity: 0.12, line: { width: 0 }, layer: 'below',
          })
        }
        // Levels pulled from older history (before the loaded period ran out) are dotted.
        levelShapes.push({
          type: 'line', xref: 'paper', x0: 0, x1: 1, yref: 'y', y0: toAxisY(lvl.price), y1: toAxisY(lvl.price),
          line: { color, width: 2, dash: lvl.fromHistory ? 'dot' : 'solid' },
        })
        const lines = srLevelLines(lvl)
        srGutterLines = Math.max(srGutterLines, lines.length)
        srGutter.push(gutterLabel(lvl.price, lines.join('<br>'), color, 'right'))
      }
      srShown.resistance.forEach(l => addSR(l, srLevelColor(l.label, srColors)))
      srShown.support.forEach(l => addSR(l, srLevelColor(l.label, srColors)))
    }

    // Widen each margin to fit its gutter. On the right the original margin stays for
    // the vertical modebar, past the price tags and the S/R labels; on the left the
    // labels sit beyond the price-axis numbers.
    const gutterPx = (labels) => gutterTextPx(labels.map(a => a.text))
    layout.margin = { ...layout.margin, r: PLOT_MARGIN.r + tagGutterPx + (srGutter.length ? gutterPx(srGutter) : 0) }
    if (pctGutter.length) layout.margin = { ...layout.margin, l: tickReservePx + gutterPx(pctGutter) }

    // The price and moving-average tags, in the column just right of the plot. The
    // price tag sits at the price; a moving average's tag sits at its value unless it
    // would overlap another tag, in which case it moves away from the price (staying
    // on its side) one tag height at a time, kept inside the price pane.
    const axisTagAnnotations = []
    if (priceTag || maTags.length) {
      // A tag is about 20px tall; stacked tags keep a few px apart.
      const tagHeightPx = LEVEL_LABEL_FONT_SIZE * 1.3 + 10
      const tagPanePx = (layout.height - layout.margin.t - layout.margin.b) * (priceTop - priceBot)
      let paneLo = yLo
      let paneHi = yHi
      if (logAxisRange) {
        ;[paneLo, paneHi] = logAxisRange
      } else if (chartScale === 'log') {
        const ys = [...lows, ...highs, ...maTags.map(t => t.value)].filter(v => v > 0)
        const l = Math.log10(Math.min(...ys))
        const h = Math.log10(Math.max(...ys))
        paneLo = l - (h - l) * 0.05
        paneHi = h + (h - l) * 0.05
      }
      const upp = tagPanePx > 0 && paneHi > paneLo ? (paneHi - paneLo) / tagPanePx : 0
      const priceY = priceTag ? annotY(priceTag.value) : null
      const maYs = upp > 0
        ? stackAxisTags(priceY, maTags.map(t => annotY(t.value)), tagHeightPx * upp, paneLo, paneHi)
        : maTags.map(t => annotY(t.value))
      const axisTag = (y, tag) => ({
        x: 1, xref: 'paper', xanchor: 'left', xshift: AXIS_TAG_SHIFT,
        y, yref: 'y', yanchor: 'middle',
        text: tag.text, align: 'left', showarrow: false,
        font: { color: tagTextColor(tag.color), size: LEVEL_LABEL_FONT_SIZE },
        bgcolor: tag.color, bordercolor: tag.color, borderwidth: 1, borderpad: 2,
        hovertext: tag.hover,
        hoverlabel: { bgcolor: '#1e1e2f', bordercolor: tag.color, font: { color: '#e0e0e0', size: 11 } },
      })
      maTags.forEach((tag, i) => axisTagAnnotations.push(axisTag(maYs[i], tag)))
      // Last, so the price tag draws over a moving-average tag it can't avoid.
      if (priceTag) axisTagAnnotations.push(axisTag(priceY, priceTag))
    }

    // Keep level labels from overlapping: estimate axis units per pixel in the price
    // pane, then push labels in the same column apart by roughly one label height.
    const columns = [
      // In-plot labels (Off High) sit above their line.
      { labels: levelAnnotations, gapPx: 19, centered: false },
      // Gutter labels are centered on their line; S/R ones run to three lines tall.
      { labels: pctGutter, gapPx: LEVEL_LABEL_FONT_SIZE * 1.3 + 8, centered: true },
      { labels: srGutter, gapPx: srGutterLines * LEVEL_LABEL_FONT_SIZE * 1.3 + 8, centered: true },
    ]
    const allLabels = columns.flatMap(c => c.labels)
    if (allLabels.length > 1) {
      const panePx = (layout.height - layout.margin.t - layout.margin.b) * (priceTop - priceBot)
      let axisLo = yLo
      let axisHi = yHi
      if (logAxisRange) {
        ;[axisLo, axisHi] = logAxisRange
      } else if (chartScale === 'log') {
        const ys = [...lows, ...highs, ...allLabels.map(a => 10 ** a.y)].filter(v => v > 0)
        axisLo = Math.log10(Math.min(...ys))
        axisHi = Math.log10(Math.max(...ys))
        const pad = (axisHi - axisLo) * 0.05
        axisLo -= pad
        axisHi += pad
      }
      const unitsPerPx = panePx > 0 ? (axisHi - axisLo) / panePx : 0
      if (unitsPerPx > 0) {
        columns.forEach(({ labels, gapPx, centered }) => {
          if (labels.length < 2) return
          const top = axisHi - (centered ? gapPx / 2 : gapPx) * unitsPerPx
          const ys = spreadLabelPositions(labels.map(a => a.y), gapPx * unitsPerPx, top)
          labels.forEach((a, i) => { a.y = ys[i] })
        })
      }
    }

    const fibShapes = fibSets.flatMap(f => f.shapes)
    const fibAnnotations = fibSets.flatMap(f => f.annotations)
    layout.shapes = [...regimeShapes, ...levelShapes, ...drawnShapes, ...indicatorShapes, ...fibShapes]
    const extraAnnotations = [...levelAnnotations, ...hiLoAnnotations, ...patternAnnotations, ...candleAnnotations, ...pctGutter, ...srGutter, ...axisTagAnnotations, ...fibAnnotations]
    if (extraAnnotations.length) layout.annotations = [...(layout.annotations || []), ...extraAnnotations]
    return { data: traces, layout, regimeShapes, levelShapes }
  }, [records, chartType, chartScale, yExpandTopNum, yExpandBotNum, xExpandNum, tickerName, mainTraces, maTraces, subplots, showVolume, indicatorShapes, regimeRuns, drawColor, drawDash, drawMode, drawnShapes, fibSets, showPctLevels, pctLevelKeys, pctLevelBase, pctLevelColors, pctLevelCustom, srShown, srColors, showOffHigh, showHighLow, patternsShown, candlesShown, techPlotWidth, techFitHeight, embedded, isDark, liveQuote, recordsSource])

  // ── Return chart traces ────────────────────────────────────────────────────

  // The window the return chart is actually showing — typed dates, a
  // range-slider zoom, or the full data bounds. Shared with the yield-on-cost
  // chart so both rebase on the same first visible close. 1D/5D charts plot
  // time-stamped intraday bars, where a day-granular zoom does not apply.
  const intradayReturns = Boolean(returnData?.intraday)
  const returnVisibleWindow = useMemo(() => {
    const fallbackRange = returnDataDateBounds[0] && returnDataDateBounds[1] ? returnDataDateBounds : null
    const zoom = intradayReturns ? null : normalizeReturnRange(returnXRange)
    return getVisibleDateRange(returnData, zoom || fallbackRange, true)
  }, [returnData, returnXRange, returnDataDateBounds, intradayReturns])

  // Options / Download tools for the return chart. The export reads whatever
  // chart is current when a menu item is clicked.
  const latestReturnChartRef = useRef(null)
  const getReturnChartTable = useCallback(() => {
    const current = latestReturnChartRef.current
    if (!current?.chart?.data?.length) return null
    return chartTableFromTraces(current.chart.data, {
      start: current.intraday ? null : current.visibleWindow[0],
      end: current.intraday ? null : current.visibleWindow[1],
      unit: current.chart.unit,
    })
  }, [])
  const returnMetricInfo = chartMetricInfo(metric)
  const returnSymbolsForTools = [ticker.trim().toUpperCase(), ...compareTickers].filter(Boolean)
  const returnChartTools = useChartTools({
    graphDivRef: returnPlotElementRef,
    cardRef: returnChartCardRef,
    getTable: getReturnChartTable,
    fileStem: exportFileStem(['analysis', ...returnSymbolsForTools, returnMetricInfo.label.replace(/[()$%]/g, ''), new Date().toISOString().slice(0, 10)]),
    sheetName: returnMetricInfo.label,
    printTitle: `${returnSymbolsForTools.join(' vs. ')} — ${returnMetricInfo.label}`,
  })
  const returnChartHeight = returnChartTools.isFullscreen ? returnChartTools.fullscreenHeight - 70 : 520

  const returnChart = useMemo(() => {
    if (!returnData?.series) return { data: [], layout: {}, logScaleActive: false, notes: [], unit: '' }
    const info = chartMetricInfo(metric)
    const isDividend = info.kind === 'dividend'
    const isDollar = info.kind === 'dollar'
    const isGrowth = metric === 'growth'
    const growthScale = isGrowth ? GROWTH_START_VALUE / 100 : 1
    const intraday = Boolean(returnData.intraday)
    const traces = []
    const labelCandidates = []
    const visibleYValues = []
    const notes = []
    // Flask's jsonify() alphabetically sorts object keys, so `series`'s own
    // key order can't be trusted to put the primary ticker first (e.g.
    // primary=SPY, extra=QQQ comes back as QQQ-then-SPY). `requested_symbols`
    // is a plain array (unaffected by that sort) carrying the true order.
    const seriesKeys = Object.keys(returnData.series)
    const allSymbols = returnData.requested_symbols?.length
      ? returnData.requested_symbols.filter(s => seriesKeys.includes(s))
      : seriesKeys
    // Comparison ticker colors — cycling distinct hues
    const compColors = ['#a0f0c0', '#FFD700', '#ff7eb3', '#b39ddb', '#ff8a65', '#4dd0e1', '#aed581', '#f48fb1']
    const activeReturnRange = intraday ? null : normalizeReturnRange(returnXRange)
    const fallbackRange = returnDataDateBounds[0] && returnDataDateBounds[1] ? returnDataDateBounds : null
    const effectiveReturnRange = intraday ? null : (activeReturnRange || fallbackRange)
    // Rebasing, end labels and y-scaling always follow the active date window
    // (typed dates or slider), so the chart visually aligns with the date set.
    const [visibleStart, visibleEnd] = returnVisibleWindow
    const autoLogScale = !isDividend && shouldUseComparerLogScale(
      returnData.series,
      allSymbols,
      metric === 'total_value' ? 'total' : returnMode,
      visibleStart,
      visibleEnd,
    )
    const logScaleActive = !isDividend && (returnScalePreference === 'log'
      || (returnScalePreference === 'auto' && autoLogScale))
    const hoverDate = intraday ? '%{x|%b %d, %H:%M}' : '%{x|%b %d, %Y}'
    const symbolColor = (si, isDimmed) => {
      if (isDimmed) return DIMMED_RETURN_COLOR
      return (si === 0 || allSymbols.length === 1)
        ? resolveCssColor(TRACE_STYLES.total.color, isDark)
        : compColors[(si - 1) % compColors.length]
    }
    const recordVisible = (dates, ys) => {
      dates.forEach((date, i) => {
        if (ys[i] == null) return
        const value = Number(ys[i])
        if (!Number.isFinite(value)) return
        const d = dateKey(date)
        if ((!visibleStart || d >= visibleStart) && (!visibleEnd || d <= visibleEnd)) visibleYValues.push(value)
      })
    }

    // When a symbol is highlighted, draw it last so its line sits on top of
    // the dimmed ones instead of being covered by them.
    const orderedSymbols = highlightedSymbol && allSymbols.includes(highlightedSymbol)
      ? [...allSymbols.filter(s => s !== highlightedSymbol), highlightedSymbol]
      : allSymbols
    orderedSymbols.forEach((sym) => {
      const si = allSymbols.indexOf(sym)
      const series = returnData.series[sym] || {}
      const dates = series.dates || []
      const isPrimary = si === 0
      const isDimmed = highlightedSymbol && highlightedSymbol !== sym
      const labelIdx = lastVisibleIndex(dates, visibleStart, visibleEnd)

      if (isDividend) {
        const color = symbolColor(si, isDimmed)
        const events = dividendEvents(divHistory?.[sym], series)
        if (!events.length) notes.push(`${sym} has no dividend history.`)
        const ys = dividendMetricSeries(metric, dates, events, visibleStart)
        if (events.length && metric === 'div_growth_yoy' && !ys.some(value => value != null)) {
          notes.push(`${sym} needs two years of dividends for a year-over-year comparison.`)
        }
        recordVisible(dates, ys)
        const isTtm = metric === 'div_ttm'
        traces.push({
          x: dates, y: ys, type: 'scatter', mode: 'lines', name: sym,
          line: { color, width: 2.6, shape: 'hv' },
          hovertemplate: isTtm
            ? `<b>${hoverDate}</b><br>${sym} Dividends (TTM): $%{y:,.4f}<extra></extra>`
            : `<b>${hoverDate}</b><br>${sym} ${info.label}: %{y:,.2f}%<extra></extra>`,
        })
        const last = labelIdx >= 0 && ys[labelIdx] != null ? Number(ys[labelIdx]) : NaN
        if (showReturnLabels && Number.isFinite(last)) {
          labelCandidates.push({
            y: last,
            text: isTtm ? formatMoney(last, { convert: false, digits: last < 1 ? 4 : 2 }) : signedPct(last),
            color,
          })
        }
        return
      }

      if (isDollar) {
        const values = metric === 'price'
          ? comparerActualCloses(series, returnData.profiles?.[sym]?.price)
          : totalReturnDollarSeries(series, 100, returnData.profiles?.[sym]?.price)
        if (!values.length) return
        const style = TRACE_STYLES.actual
        const color = symbolColor(si, isDimmed)
        recordVisible(dates, values)
        traces.push({
          x: dates, y: values, type: 'scatter', mode: 'lines',
          name: metric === 'price' ? `${sym} (${style.label})` : `${sym} (Total Return)`,
          line: { color, dash: style.dash, width: style.width },
          hovertemplate: metric === 'price'
            ? `<b>${hoverDate}</b><br>Share Price: $%{y:,.2f}<extra></extra>`
          : `<b>${hoverDate}</b><br>Dividend-Adjusted Price: $%{y:,.2f}<extra></extra>`,
        })
        const last = labelIdx >= 0 ? Number(values[labelIdx]) : NaN
        if (showReturnLabels && Number.isFinite(last)) {
          labelCandidates.push({ y: last, text: formatMoney(last, { convert: false }), color })
        }
        return
      }

      const traceMap = series.traces || {}
      selectComparerTraces(traceMap, returnMode).forEach(([key, rawValues]) => {
        // Cash-holding lines restart at the first visible point so dividends
        // paid before the window stay out of the rebase (see comparerTraces).
        const values = rebasedComparerTrace(
          key, rawValues, traceMap, series.div_ratio, returnData.reinvest_pct,
          firstVisibleIndex(dates, visibleStart, visibleEnd),
        )
        const style = TRACE_STYLES[key] || { dash: 'solid', color: '#7ecfff', width: 2.5, label: key }

        let color, dash, width, name
        if (isPrimary || allSymbols.length === 1) {
          // Primary ticker: use web-style blue with dash pattern per trace type
          color = isDimmed ? DIMMED_RETURN_COLOR : resolveCssColor(style.color, isDark)
          dash = style.dash
          width = style.width
          if (key === 'blend') {
            name = `${sym} (${returnData.reinvest_pct}%)`
          } else if (key === 'drip') {
            name = `${sym} (100% DRIP)`
          } else if (key === 'price') {
            name = `${sym} (Price)`
          } else if (key === 'pricediv') {
            name = `${sym} (Price+Div)`
          } else {
            name = `${sym} (${style.label})`
          }
        } else {
          // Comparison tickers: distinct color per ticker, dash per trace type
          color = isDimmed ? DIMMED_RETURN_COLOR : compColors[(si - 1) % compColors.length]
          dash = style.dash  // keep trace-type dash
          width = style.width
          name = `${sym} (${key === 'blend' ? returnData.reinvest_pct + '%' : style.label || key})`
        }
        const lineLabel = allSymbols.length > 1
          ? name.replace(/\s*\(([^)]*)\)$/, ' $1')
          : (key === 'blend' ? 'Total Return' : style.label || key)

        const baseIdx = firstVisibleIndex(dates, visibleStart, visibleEnd)
        const baseVal = baseIdx >= 0 ? values[baseIdx] : values[0]
        const normalizedValues = baseVal ? values.map(v => (v / baseVal) * 100 * growthScale) : values
        const returnValues = normalizedValues.map(v => Number(v) / growthScale - 100)
        const yVals = logScaleActive || isGrowth ? normalizedValues : returnValues
        recordVisible(dates, yVals)
        let customdata
        let hovertemplate
        if (isGrowth) {
          customdata = returnValues
          hovertemplate = `<b>${hoverDate}</b><br>${lineLabel}: $%{y:,.2f} (%{customdata:,.2f}%)<extra></extra>`
        } else if (logScaleActive) {
          customdata = comparerLogHoverData(returnValues, normalizedValues)
          hovertemplate = `<b>${hoverDate}</b><br>${lineLabel}: %{customdata[0]}<br>Growth of $100: %{customdata[1]}<extra></extra>`
        } else {
          customdata = returnValues
          hovertemplate = `<b>${hoverDate}</b><br>${lineLabel}: %{y:.2f}%<extra></extra>`
        }
        traces.push({
          x: dates, y: yVals, type: 'scatter', mode: 'lines', name,
          customdata,
          exportY: !isGrowth && logScaleActive ? returnValues : undefined,
          line: { color, dash, width },
          hovertemplate,
        })

        if (showReturnLabels && labelIdx >= 0) {
          const labelVal = Number(yVals[labelIdx])
          if (Number.isFinite(labelVal)) {
            labelCandidates.push({
              y: labelVal,
              text: isGrowth ? formatMoney(labelVal, { convert: false, digits: 0 }) : signedPct(returnValues[labelIdx]),
              color,
              fontFamily: isGrowth ? undefined : 'monospace',
            })
          }
        }
      })
    })

    // Baseline reference: 0% (or the $10K / 100 start) for relative charts,
    // 0% for dividend growth; dollar charts have no useful baseline.
    let baselineY = null
    if (info.kind === 'return') baselineY = logScaleActive || isGrowth ? 100 * growthScale : 0
    else if (metric === 'div_growth' || metric === 'div_growth_yoy') baselineY = 0
    if (traces.length && baselineY != null) {
      const allDates = Object.values(returnData.series).flatMap(s => s.dates)
      const minDate = allDates.reduce((a, b) => a < b ? a : b)
      const maxDate = allDates.reduce((a, b) => a > b ? a : b)
      traces.push({
        x: [minDate, maxDate], y: [baselineY, baselineY], type: 'scatter', mode: 'lines',
        name: 'Baseline', line: { color: '#555', dash: 'dash', width: 1 }, showlegend: false,
        // A guide line, not a fund: keep it out of the ranked hover box.
        hoverinfo: 'skip',
      })
    }
    const axisBase = metric === 'div_ttm' ? 0 : baselineY

    // Build title like web version. When a custom date window is active, show
    // the actual span instead of the (now stale) period button label.
    const modeInfo = RETURN_MODES.find(m => m.value === returnMode) || {}
    const periodLabel = activeReturnRange
      ? `${activeReturnRange[0]} → ${activeReturnRange[1]}`
      : (RETURN_PERIODS.find(p => p.value === period)?.label || period)
    const titleSymbol = allSymbols[0] || ticker.toUpperCase()
    let titleText = `${titleSymbol} — ${periodLabel}`
    if (info.kind === 'return') {
      if (isGrowth) titleText += ' — Growth of $10K'
      if (returnMode === 'all3' || returnMode === 'all4') {
        titleText += ` — Price vs Custom vs DRIP (${returnData.reinvest_pct}% reinvest)`
      } else if (returnMode === 'both') {
        titleText += ' — Total Return & Price'
      } else if (!isGrowth || returnMode !== 'total') {
        titleText += ` — ${modeInfo.label || returnMode}`
      }
    } else {
      titleText += ` - ${info.label}`
    }
    if (logScaleActive) titleText += ' — Log Scale'

    const badges = showReturnLabels
      ? placeEndLabelBadges(labelCandidates, { visibleYValues, axisBase, logScaleActive, xshift: scaleRight ? 3 : 6 })
      : { annotations: [], width: 0 }
    const { tickStandoff, rightMargin } = endBadgeAxisSpacing(badges, scaleRight)

    // Constrain the y-axis to the visible date window. Plotly autoranges y over
    // all trace data (not just the x-visible portion), so without this the curve
    // stays scaled to the full series and looks misaligned after zooming.
    let yAxisRange = null
    let visibleAbsMax = 0
    if (visibleYValues.length) {
      const labelYs = labelCandidates.map(l => l.y)
      const rangeValues = axisBase == null
        ? [...visibleYValues, ...labelYs]
        : [axisBase, ...visibleYValues, ...labelYs]
      const yLo = Math.min(...rangeValues)
      const yHi = Math.max(...rangeValues)
      visibleAbsMax = Math.max(Math.abs(yLo), Math.abs(yHi))
      if (logScaleActive) {
        const logLo = Math.log10(Math.max(yLo, Number.MIN_VALUE))
        const logHi = Math.log10(Math.max(yHi, Number.MIN_VALUE))
        const pad = Math.max((logHi - logLo) * 0.08, 0.04)
        yAxisRange = [logLo - pad, logHi + pad]
      } else {
        const minPad = metric === 'div_ttm' ? Math.max(Math.abs(yHi) * 0.03, 0.001) : 1
        const pad = Math.max((yHi - yLo) * 0.08, minPad)
        yAxisRange = [yLo - pad, yHi + pad]
      }
    }

    const yaxis = {
      type: logScaleActive ? 'log' : 'linear',
      side: scaleRight ? 'right' : 'left',
      ticklabelstandoff: tickStandoff,
      automargin: true,
      ...(yAxisRange ? { range: yAxisRange, autorange: false } : {}),
      gridcolor: '#333', showspikes: true, spikemode: 'across', spikethickness: 1, spikecolor: '#888', spikedash: 'dot',
    }
    if (isGrowth || isDollar || metric === 'div_ttm') {
      yaxis.tickprefix = '$'
      yaxis.tickformat = isGrowth ? ',.0f' : (metric === 'div_ttm' && visibleAbsMax < 1 ? ',.3f' : ',.2f')
    } else if (logScaleActive) {
      yaxis.tickformat = ',.0f'
    } else {
      const large = visibleAbsMax >= 1000
      Object.assign(yaxis, signedPercentTicks(yAxisRange, { decimals: large ? 0 : 2 }) || { ticksuffix: '%', tickformat: ',.2f' })
    }
    if (!scaleRight) {
      let axisTitle
      if (isGrowth) axisTitle = logScaleActive ? 'Growth of $10K (log scale)' : 'Value ($)'
      else if (metric === 'total_value') axisTitle = logScaleActive ? `${info.label} (log scale)` : info.label
      else if (metric === 'price') axisTitle = logScaleActive ? 'Share Price ($) (log scale)' : 'Share Price ($)'
      else if (metric === 'div_ttm') axisTitle = 'Dividends per Share, TTM ($)'
      else if (isDividend) axisTitle = `${info.label} (%)`
      else if (logScaleActive) axisTitle = 'Growth of $100 (log scale)'
      else axisTitle = `${modeInfo.label || 'Return'} (%)`
      yaxis.title = { text: axisTitle }
    }

    const layout = {
      template: 'plotly_dark', paper_bgcolor: '#1e1e2f', plot_bgcolor: '#1e1e2f',
      // Preserve Plotly's interactive range across unrelated renders (such as
      // typing a ticker). Period, metric and range-slider visibility changes
      // are the intentional reset boundaries.
      uirevision: `returns-${period}-${metric}-${showRangeSlider ? 'slider' : 'plain'}-${logScaleActive ? 'log' : 'linear'}`,
      font: { color: '#e0e0e0', size: 12 },
      margin: scaleRight
        ? { l: 20, r: rightMargin, t: 70, b: 40 }
        : { l: 60, r: rightMargin, t: 70, b: 40 },
      height: returnChartHeight,
      title: { text: titleText, font: { size: 14, color: '#e0e0e0' }, y: 0.98, x: 0.5, xanchor: 'center' },
      xaxis: {
        type: 'date',
        rangeslider: showRangeSlider ? { visible: true, bgcolor: '#252540', bordercolor: '#555', borderwidth: 1 } : { visible: false },
        ...(intraday ? { rangebreaks: INTRADAY_RANGEBREAKS } : {}),
        ...(effectiveReturnRange ? { range: effectiveReturnRange, autorange: false } : {}),
        gridcolor: '#333', showspikes: true, spikemode: 'across', spikethickness: 1, spikecolor: '#888', spikedash: 'dot',
      },
      yaxis,
      legend: { orientation: 'h', y: 1.06, x: 0.5, xanchor: 'center', font: { size: 11 } },
      hovermode: returnHoverMode,
      annotations: badges.annotations,
    }
    return {
      data: traces,
      layout,
      logScaleActive,
      notes,
      unit: isGrowth || isDollar || metric === 'div_ttm' ? '$' : '%',
    }
    // isDark is a dependency because resolveCssColor reads the live CSS variables.
  }, [returnData, ticker, period, metric, returnMode, returnScalePreference, showReturnLabels, returnHoverMode, showRangeSlider, returnXRange, returnDataDateBounds, highlightedSymbol, returnVisibleWindow, isDark, divHistory, scaleRight, returnChartHeight])
  const { data: returnPlotData, layout: returnPlotLayout, logScaleActive: returnLogScaleActive } = returnChart
  useEffect(() => {
    latestReturnChartRef.current = { chart: returnChart, visibleWindow: returnVisibleWindow, intraday: intradayReturns }
  }, [returnChart, returnVisibleWindow, intradayReturns])

  const yieldOnCostEntries = useMemo(() => {
    if (!returnData?.series) return []
    const seriesKeys = Object.keys(returnData.series)
    const allSymbols = returnData.requested_symbols?.length
      ? returnData.requested_symbols.filter(sym => seriesKeys.includes(sym))
      : seriesKeys
    return allSymbols.map((sym, idx) => ({
      symbol: sym,
      series: returnData.series[sym],
      // Match the return chart: the primary ticker keeps the accent color and
      // comparison tickers cycle the chip palette.
      color: idx === 0 ? TRACE_STYLES.total.color : CHIP_COLORS[(idx - 1) % CHIP_COLORS.length],
      frequency: returnData.profiles?.[sym]?.distribution_frequency,
      dimmed: Boolean(highlightedSymbol && highlightedSymbol !== sym),
    }))
  }, [returnData, highlightedSymbol])

  const displayedReturnStats = useMemo(() => {
    if (!returnData?.series) return null
    const seriesSymbols = Object.keys(returnData.series)
    const orderedSymbols = [
      ...(returnData.requested_symbols || []).filter(sym => seriesSymbols.includes(sym)),
      ...seriesSymbols.filter(sym => !(returnData.requested_symbols || []).includes(sym)),
    ]
    return Object.fromEntries(orderedSymbols.map(sym => [
      sym,
      comparerStatsForMode(returnData.series[sym], returnData.stats?.[sym] || {}, returnMode),
    ]))
  }, [returnData, returnMode])


  const handleReturnRelayout = useCallback((eventData) => {
    const guardedRange = normalizeReturnRange(returnRangeLoadGuardRef.current)
    if (eventData?.['xaxis.autorange']) {
      if (guardedRange) {
        returnXRangeRef.current = guardedRange
        setReturnXRange(guardedRange)
        return
      }
      returnXRangeRef.current = [null, null]
      setReturnXRange([null, null])
      return
    }
    const normalized = returnRangeFromRelayout(eventData)
    if (normalized) {
      const [s, e] = normalized
      if (
        guardedRange
        && (s !== guardedRange[0] || e !== guardedRange[1])
      ) return
      // Ignore the initial full-window echo when no custom range exists. Plotly
      // can pad that echo slightly outside the data bounds.
      const bounds = returnDataDateBoundsRef.current
      const hasActiveRange = returnXRangeRef.current[0] || returnXRangeRef.current[1]
      if (!hasActiveRange && bounds[0] && bounds[1] && s <= bounds[0] && e >= bounds[1]) return
      if (s !== returnXRangeRef.current[0] || e !== returnXRangeRef.current[1]) {
        returnXRangeRef.current = [s, e]
        setReturnXRange([s, e])
      }
    }
  }, [])

  // Plotly emits this continuously while a range-slider handle moves. Some
  // handle drags do not emit a final plotly_relayout event, so remember the
  // live position immediately and commit it after the drag settles.
  const handleReturnRelayouting = useCallback((eventData) => {
    const normalized = returnRangeFromRelayout(eventData)
    if (!normalized) return
    returnXRangeRef.current = normalized
    if (returnRelayoutTimerRef.current) clearTimeout(returnRelayoutTimerRef.current)
    returnRelayoutTimerRef.current = setTimeout(() => {
      returnRelayoutTimerRef.current = null
      setReturnXRange(prev => (
        prev[0] === normalized[0] && prev[1] === normalized[1]
          ? prev
          : normalized
      ))
    }, 150)
  }, [])

  const rememberReturnPlotElement = useCallback((_figure, graphDiv) => {
    returnPlotElementRef.current = graphDiv
  }, [])

  const isActualPrice = returnMode === 'actual'
  const sliderDisabled = !['all3', 'all4'].includes(returnMode)
  const selectTab = useCallback((nextTab) => {
    if (nextTab !== 'returns') {
      if (period === 'all') setPeriod('max')
      // The Returns tab's 1D/5D are intraday windows; the technical chart
      // needs the bar size spelled out or it draws one daily candle.
      if ((period === '1d' || period === '5d') && !interval) setInterval_(period === '1d' ? '5m' : '15m')
    }
    setTab(nextTab)
  }, [period, interval])

  // Saved comparisons: the primary ticker plus the comparison chips.
  const savedSymbols = useMemo(
    () => [...new Set([ticker.trim().toUpperCase(), ...compareTickers].filter(Boolean))],
    [ticker, compareTickers],
  )
  const loadSavedComparison = useCallback((item) => {
    const [primary, ...rest] = item.symbols || []
    if (!primary) return
    const settings = item.settings || {}
    setTicker(primary)
    setCompareTickers(rest.filter(sym => sym !== primary))
    setHighlightedSymbol('')
    setMetric(normalizeChartMetric(item.metric))
    if (RETURN_LINE_MODES.includes(settings.lineMode)) setLineMode(settings.lineMode)
    if (RETURN_PERIODS.some(p => p.value === settings.period)) {
      setPeriod(settings.period)
      setInterval_('')
    }
    if (Number.isFinite(Number(settings.reinvest))) setReinvest(Math.max(0, Math.min(100, Number(settings.reinvest))))
    resetReturnRange()
    setSavedLoadNonce(value => value + 1)
  }, [resetReturnRange])
  const describeSaved = useCallback((item) => {
    const periodLabel = RETURN_PERIODS.find(p => p.value === item.settings?.period)?.label
    return [chartMetricInfo(item.metric).label, periodLabel].filter(Boolean).join(' · ')
  }, [])
  const returnOptionToggles = [
    { key: 'labels', label: 'Labels', checked: showReturnLabels, onChange: setShowReturnLabels, title: 'Value badges at the end of each line' },
    { key: 'datepicker', label: 'Date Picker', checked: showDatePicker, onChange: setShowDatePicker, title: 'Start and end date inputs beside the periods' },
    { key: 'slider', label: 'Range Slider', checked: showRangeSlider, onChange: (v) => { setShowRangeSlider(v); resetReturnRange() } },
    {
      key: 'log',
      label: returnLogScaleActive && returnScalePreference === 'auto' ? 'Log Scale (Auto)' : 'Log Scale',
      checked: returnLogScaleActive,
      disabled: isDividendMetric(metric),
      onChange: (v) => setReturnScalePreference(v ? 'log' : 'linear'),
      title: returnScalePreference === 'auto' && returnLogScaleActive ? 'Turned on automatically because the visible range is extreme' : 'Logarithmic growth scale',
    },
    { key: 'hover', label: 'Unified Hover', checked: returnHoverMode === 'x unified', onChange: (v) => setReturnHoverMode(v ? 'x unified' : 'closest'), title: 'One hover box listing every line at the hovered date' },
    { key: 'side', label: 'Scale on Right', checked: scaleRight, onChange: setScaleRight, title: 'Show the value scale on the right-hand side of the chart' },
  ]

  return (
    <div className={`page etf-screen${embedded ? ' etf-screen-embedded' : ''}`}>
      {!embedded && <NotFinancialAdviceNotice />}
      {!embedded && <h2>Stock and ETF Analysis</h2>}

      {/* Tab bar */}
      <div className="etf-tabs">
        <button className={`btn btn-sm${tab === 'technical' ? ' btn-active' : ''}`} onClick={() => selectTab('technical')}>Technical</button>
        <button className={`btn btn-sm${tab === 'returns' ? ' btn-active' : ''}`} onClick={() => setTab('returns')}>Returns</button>
        <button className={`btn btn-sm${tab === 'markov' ? ' btn-active' : ''}`} onClick={() => selectTab('markov')}>Markov</button>
      </div>

      {/* Controls bar */}
      <div className="etf-controls">
        <div className="etf-ticker-input">
          <span className="etf-control-label">Primary</span>
          {tab !== 'markov' && (
            <select value="" onChange={e => setPrimaryTicker(e.target.value)} title="Pick from portfolio">
              <option value="">Portfolio...</option>
              {portfolioTickers.map(t => (
                <option key={t.ticker} value={t.ticker}>{t.ticker} — {t.description}</option>
              ))}
            </select>
          )}
          <input type="text" placeholder="Ticker (e.g. SPY)" value={ticker} onChange={e => setPrimaryTicker(e.target.value)} onKeyDown={handleKeyDown} />
          {primaryTicker && (
            <button
              type="button"
              className={`primary-chip${highlightedSymbol === primaryTicker ? ' is-highlighted' : ''}`}
              onClick={() => toggleHighlight(primaryTicker)}
              title={highlightedSymbol === primaryTicker ? 'Click to show all tickers' : 'Click to highlight this ticker on the returns chart'}
            >
              {primaryTicker}
            </button>
          )}
          <button className="btn btn-primary" onClick={loadChart} disabled={isLoading || !canLoad}>
            {isLoading ? 'Loading...' : 'Load'}
          </button>
        </div>

        <div className="etf-period-bar">
          {(tab === 'returns' ? RETURN_PERIODS : PERIODS).map(p => {
            // On the returns tab a custom date window overrides the period, so
            // don't show a period button as selected while one is active.
            const customActive = tab === 'returns' && (returnXRange[0] || returnXRange[1])
            return (
            <button key={p.value} className={`btn btn-sm${period === p.value && !interval && !customActive ? ' btn-active' : ''}`} onClick={() => {
              if (tab === 'returns') resetReturnRange()
              setPeriod(p.value)
              setInterval_('')
              setDrawnShapes([])
              setFibSets([])
              setFibClicks([])
            }}>{p.label}</button>
          )})}
          <span className="etf-draw-sep">|</span>
          {tab === 'returns' && showDatePicker && returnDataDateBounds[0] && (
            <>
              <input type="date" className="range-date-input" value={rangeStart} max={rangeEnd}
                onChange={e => handleRangeDateChange('start', e.target.value)} title="Start date" />
              <span className="range-date-arrow">→</span>
              <input type="date" className="range-date-input" value={rangeEnd} min={rangeStart}
                onChange={e => handleRangeDateChange('end', e.target.value)} title="End date" />
              {(returnXRange[0] || returnXRange[1]) && (
                <button className="btn btn-sm" onClick={() => { resetReturnRange(); loadReturnsRef.current?.() }} title="Clear custom dates">&times;</button>
              )}
              <span className="etf-draw-sep">|</span>
            </>
          )}
          {tab !== 'returns' && (
            <select className="etf-draw-select" value={period === '1d' || period === '5d' ? `${period}|${interval}` : ''} onChange={e => {
              if (!e.target.value) return
              const [p, i] = e.target.value.split('|')
              setPeriod(p); setInterval_(i); setDrawnShapes([]); setFibSets([]); setFibClicks([])
            }}>
              <option value="">Intraday</option>
              <option value="1d|1m">1 Day / 1min</option>
              <option value="1d|2m">1 Day / 2min</option>
              <option value="1d|5m">1 Day / 5min</option>
              <option value="1d|15m">1 Day / 15min</option>
              <option value="1d|30m">1 Day / 30min</option>
              <option value="1d|60m">1 Day / 1hr</option>
              <option value="5d|1m">5 Day / 1min</option>
              <option value="5d|5m">5 Day / 5min</option>
              <option value="5d|15m">5 Day / 15min</option>
              <option value="5d|30m">5 Day / 30min</option>
              <option value="5d|60m">5 Day / 1hr</option>
            </select>
          )}
          <select className="etf-draw-select" value={interval === '1d' ? `${period}|${interval}` : ''} onChange={e => {
            if (!e.target.value) return
            const [p, i] = e.target.value.split('|')
            setPeriod(p); setInterval_(i); setDrawnShapes([]); setFibSets([]); setFibClicks([])
          }}>
            <option value="">Daily</option>
            <option value="1mo|1d">1 Month / Daily</option>
            <option value="3mo|1d">3 Month / Daily</option>
            <option value="6mo|1d">6 Month / Daily</option>
            <option value="9mo|1d">9 Month / Daily</option>
            <option value="ytd|1d">YTD / Daily</option>
            <option value="1y|1d">1 Year / Daily</option>
            <option value="2y|1d">2 Year / Daily</option>
            <option value="5y|1d">5 Year / Daily</option>
            <option value="10y|1d">10 Year / Daily</option>
            <option value="max|1d">Max / Daily</option>
          </select>
          <select className="etf-draw-select" value={interval === '1wk' || interval === '1mo' || interval === '3mo' ? `${period}|${interval}` : ''} onChange={e => {
            if (!e.target.value) return
            const [p, i] = e.target.value.split('|')
            setPeriod(p); setInterval_(i); setDrawnShapes([]); setFibSets([]); setFibClicks([])
          }}>
            <option value="">Weekly/Monthly</option>
            <option value="3mo|1wk">3 Month / Weekly</option>
            <option value="6mo|1wk">6 Month / Weekly</option>
            <option value="1y|1wk">1 Year / Weekly</option>
            <option value="2y|1wk">2 Year / Weekly</option>
            <option value="5y|1wk">5 Year / Weekly</option>
            <option value="10y|1wk">10 Year / Weekly</option>
            <option value="max|1wk">Max / Weekly</option>
            <option value="1y|1mo">1 Year / Monthly</option>
            <option value="2y|1mo">2 Year / Monthly</option>
            <option value="5y|1mo">5 Year / Monthly</option>
            <option value="10y|1mo">10 Year / Monthly</option>
            <option value="max|1mo">Max / Monthly</option>
            <option value="max|3mo">Max / Quarterly</option>
          </select>
        </div>

        {tab !== 'returns' && (
          <div className="etf-chart-toggle">
            <button className={`btn btn-sm${chartType === 'line' ? ' btn-active' : ''}`} onClick={() => setChartType('line')}>Line</button>
            <button className={`btn btn-sm${chartType === 'candlestick' ? ' btn-active' : ''}`} onClick={() => setChartType('candlestick')}>Candle</button>
            <button className={`btn btn-sm${showVolume ? ' btn-active' : ''}`} onClick={() => setShowVolume(v => !v)}>Vol</button>
            <span className="etf-draw-sep">|</span>
            <button className={`btn btn-sm${chartScale === 'linear' ? ' btn-active' : ''}`} onClick={() => setChartScale('linear')}>Linear</button>
            <button className={`btn btn-sm${chartScale === 'log' ? ' btn-active' : ''}`} onClick={() => setChartScale('log')}>Log</button>
            <button className={`btn btn-sm${chartScale === 'percent' ? ' btn-active' : ''}`} onClick={() => setChartScale('percent')}>%</button>
            <span className="etf-draw-sep">|</span>
            <label style={{ fontSize: '0.75rem', color: 'var(--p-aaa)', marginRight: 2 }}>Y↑</label>
            <div style={{ display: 'inline-flex', alignItems: 'center', position: 'relative' }}>
              <input className="etf-draw-select" value={yExpandTop}
                style={{ width: 62, textAlign: 'center', paddingRight: 18 }}
                onChange={e => setYExpandTop(e.target.value)}
                onBlur={e => { const v = parseInt(e.target.value); if (isNaN(v) || v < 0) setYExpandTop('10') }}
                title="Top price axis expansion %" />
              <select className="etf-draw-select"
                style={{ position: 'absolute', right: 0, top: 0, bottom: 0, width: 20, opacity: 0, cursor: 'pointer' }}
                value="" onChange={e => { if (e.target.value) setYExpandTop(e.target.value) }}>
                <option value="">▼</option>
                <option value="0">0%</option>
                <option value="10">10%</option>
                <option value="20">20%</option>
                <option value="30">30%</option>
                <option value="50">50%</option>
              </select>
              <span style={{ position: 'absolute', right: 4, top: '50%', transform: 'translateY(-50%)', fontSize: '0.6rem', color: 'var(--p-666)', pointerEvents: 'none' }}>▼</span>
            </div>
            <span style={{ fontSize: '0.7rem', color: 'var(--p-666)', marginLeft: 2, marginRight: 2 }}>%</span>
            <label style={{ fontSize: '0.75rem', color: 'var(--p-aaa)', marginRight: 2 }}>Y↓</label>
            <div style={{ display: 'inline-flex', alignItems: 'center', position: 'relative' }}>
              <input className="etf-draw-select" value={yExpandBot}
                style={{ width: 62, textAlign: 'center', paddingRight: 18 }}
                onChange={e => setYExpandBot(e.target.value)}
                onBlur={e => { const v = parseInt(e.target.value); if (isNaN(v) || v < 0) setYExpandBot('10') }}
                title="Bottom price axis expansion %" />
              <select className="etf-draw-select"
                style={{ position: 'absolute', right: 0, top: 0, bottom: 0, width: 20, opacity: 0, cursor: 'pointer' }}
                value="" onChange={e => { if (e.target.value) setYExpandBot(e.target.value) }}>
                <option value="">▼</option>
                <option value="0">0%</option>
                <option value="10">10%</option>
                <option value="20">20%</option>
                <option value="30">30%</option>
                <option value="50">50%</option>
              </select>
              <span style={{ position: 'absolute', right: 4, top: '50%', transform: 'translateY(-50%)', fontSize: '0.6rem', color: 'var(--p-666)', pointerEvents: 'none' }}>▼</span>
            </div>
            <span style={{ fontSize: '0.7rem', color: 'var(--p-666)', marginLeft: 2, marginRight: 4 }}>%</span>
            <label style={{ fontSize: '0.75rem', color: 'var(--p-aaa)', marginRight: 2 }}>X→</label>
            <div style={{ display: 'inline-flex', alignItems: 'center', position: 'relative' }}>
              <input className="etf-draw-select" value={xExpand}
                style={{ width: 62, textAlign: 'center', paddingRight: 18 }}
                onChange={e => setXExpand(e.target.value)}
                onBlur={e => { const v = parseInt(e.target.value); if (isNaN(v) || v < 0) setXExpand('0') }}
                title="Bars to extend right" />
              <select className="etf-draw-select"
                style={{ position: 'absolute', right: 0, top: 0, bottom: 0, width: 20, opacity: 0, cursor: 'pointer' }}
                value="" onChange={e => { if (e.target.value) setXExpand(e.target.value) }}>
                <option value="">▼</option>
                <option value="0">0</option>
                <option value="50">50</option>
                <option value="100">100</option>
                <option value="500">500</option>
              </select>
              <span style={{ position: 'absolute', right: 4, top: '50%', transform: 'translateY(-50%)', fontSize: '0.6rem', color: 'var(--p-666)', pointerEvents: 'none' }}>▼</span>
            </div>
            <span style={{ fontSize: '0.7rem', color: 'var(--p-666)', marginLeft: 2, marginRight: 4 }}>bars</span>
            <span className="etf-draw-sep">|</span>
            <button className={`btn btn-sm${drawMode === 'trendline' ? ' btn-active' : ''}`} onClick={() => setDrawMode(m => m === 'trendline' ? null : 'trendline')}>Trendline</button>
            <button className={`btn btn-sm${drawMode === 'hline' ? ' btn-active' : ''}`} onClick={() => setDrawMode(m => m === 'hline' ? null : 'hline')}>H-Line</button>
            <button className={`btn btn-sm${drawMode === 'rect' ? ' btn-active' : ''}`} onClick={() => setDrawMode(m => m === 'rect' ? null : 'rect')}>Rect</button>
            <button className={`btn btn-sm${drawMode === 'path' ? ' btn-active' : ''}`} onClick={() => setDrawMode(m => m === 'path' ? null : 'path')}>Path</button>
            <button className={`btn btn-sm${drawMode === 'fib' ? ' btn-active' : ''}`} onClick={() => { setDrawMode(m => m === 'fib' ? null : 'fib'); setFibClicks([]) }}>Fib</button>
            <select className="etf-draw-select" value={drawDash} onChange={e => setDrawDash(e.target.value)}>
              <option value="solid">Solid</option>
              <option value="dash">Dash</option>
              <option value="dot">Dot</option>
            </select>
            <input type="color" className="etf-draw-color" value={drawColor} onChange={e => setDrawColor(e.target.value)} title="Line Color" />
            <button className="btn btn-sm btn-danger" onClick={() => { setDrawnShapes([]); setFibSets([]); setFibClicks([]); setDrawMode(null) }}>Clear All</button>
            <span className="etf-draw-sep">|</span>
            <PercentLevelsControl
              active={showPctLevels}
              onToggle={() => setShowPctLevels(v => !v)}
              selectedKeys={pctLevelKeys}
              onChangeKeys={setPctLevelKeys}
              base={pctLevelBase}
              onChangeBase={setPctLevelBase}
              colors={pctLevelColors}
              onChangeColor={(key, color) => setPctLevelColors(prev => ({ ...prev, [key]: color }))}
              onResetColors={() => setPctLevelColors({})}
              customPcts={pctLevelCustom}
              onChangeCustomPct={(key, pct) => setPctLevelCustom(prev => ({ ...prev, [key]: pct }))}
            />
            <SupportResistanceControl
              active={showSR}
              onToggle={() => setShowSR(v => !v)}
              perSide={srPerSide}
              onChangePerSide={setSrPerSide}
              sides={srSides}
              onChangeSides={setSrSides}
              colors={srColors}
              onChangeColor={(label, color) => setSrColors(prev => ({ ...prev, [label]: color }))}
              onResetColors={() => setSrColors({})}
              levels={srShown}
            />
            <OffHighToggle active={showOffHigh} onToggle={() => setShowOffHigh(v => !v)} />
            <HighLowToggle active={showHighLow} onToggle={() => setShowHighLow(v => !v)} />
            <PatternsControl
              active={showPatterns}
              onToggle={() => setShowPatterns(v => !v)}
              selectedKeys={patternKeys}
              onChangeKeys={setPatternKeys}
              counts={patternCounts}
            />
            <CandlePatternsControl
              active={showCandlePatterns}
              onToggle={() => setShowCandlePatterns(v => !v)}
              selectedKeys={candlePatternKeys}
              onChangeKeys={setCandlePatternKeys}
              minOdds={candleMinOdds}
              onChangeMinOdds={setCandleMinOdds}
              stats={candleStats}
            />
          </div>
        )}
      </div>

      {/* Returns-only controls */}
      {tab === 'returns' && (
        <div className="etf-return-controls">
          <div className="etf-chart-options ctb-bar etf-chart-toolbar">
            <ChartMetricMenu metric={metric} onChange={chooseMetric} />
            <SavedComparisonsMenu
              scope="analysis"
              current={{ symbols: savedSymbols, metric, settings: { period, lineMode, reinvest } }}
              onLoad={loadSavedComparison}
              describe={describeSaved}
            />
            <ChartOptionsMenu toggles={returnOptionToggles} groups={chartOptionGroups(returnChartTools)} />
            <ChartDownloadMenu actions={chartDownloadActions(returnChartTools)} disabled={!returnPlotData.length} />
            <span className="etf-metric-note">{returnMetricInfo.desc}</span>
          </div>

          <div className="etf-mode-bar" title="Which return lines a percentage or growth chart draws">
            {RETURN_MODES.map(m => (
              <button
                key={m.value}
                className={`btn btn-sm${returnMode === m.value && !isDividendMetric(metric) && metric !== 'total_value' ? ' btn-active' : ''}`}
                onClick={() => chooseLineMode(m.value)}
                title={m.desc}
              >{m.label}</button>
            ))}
          </div>

          <div className={`etf-reinvest${sliderDisabled ? ' is-disabled' : ''}`}>
            <label title="% of dividends reinvested (DRIP). 0% = cash, 100% = full DRIP. Higher reinvestment compounds gains in rising markets but can underperform in declining markets.">Reinvest: <strong>{reinvest}%</strong></label>
            <input type="range" min={0} max={100} value={reinvest} onChange={e => setReinvest(Number(e.target.value))} disabled={sliderDisabled} />
            <input type="number" min={0} max={100} value={reinvest} onChange={e => setReinvest(Math.min(100, Math.max(0, Number(e.target.value) || 0)))} disabled={sliderDisabled} className="reinvest-num" />
          </div>
          <details className="reinvest-note">
            <summary>What does Reinvest % do?</summary>
            <p>
              Controls what percentage of dividends are reinvested (DRIP) vs kept as cash.
              <strong> 0%</strong> = all dividends kept as cash.
              <strong> 100%</strong> = full DRIP — all dividends buy more shares.
            </p>
            <p>
              In <strong>rising markets</strong>, higher reinvestment compounds gains (more shares x rising price).
              In <strong>declining markets</strong>, lower reinvestment can outperform because cash retains its value while reinvested dividends lose value with the stock.
            </p>
          </details>

          <div className="etf-compare">
            <span className="etf-control-label">Compare</span>
            <select value="" onChange={e => addCompareSymbols(e.target.value)}>
              <option value="">Add from portfolio...</option>
              {portfolioTickers.filter(t => t.ticker !== primaryTicker && !compareTickers.includes(t.ticker)).map(t => (
                <option key={t.ticker} value={t.ticker}>{t.ticker} — {t.description}</option>
              ))}
            </select>
            <input type="text" placeholder="Type ticker..." value={compareInput} onChange={e => setCompareInput(e.target.value.toUpperCase())} onKeyDown={e => { if (e.key === 'Enter') addCompare() }} />
            <button className="btn btn-sm" onClick={addCompare}>Add</button>
            {compareTickers.map((s, i) => (
              <span
                key={s}
                className={`compare-chip${highlightedSymbol === s ? ' is-highlighted' : ''}`}
                style={{ background: CHIP_COLORS[i % CHIP_COLORS.length], color: 'var(--p-111)' }}
              >
                <button
                  type="button"
                  className="compare-chip-symbol"
                  onClick={() => toggleHighlight(s)}
                  title={highlightedSymbol === s ? 'Click to show all tickers' : 'Click to highlight this ticker on the returns chart'}
                >
                  {s}
                </button>
                {' '}<button onClick={() => removeCompare(s)}>&times;</button>
              </span>
            ))}
          </div>
        </div>
      )}

      {error && <div className="etf-error">{error}</div>}

      {embedded && (
        <div style={{ margin: '0 0 0.4rem' }}>
          <button type="button" className={`btn btn-sm${studiesOpen ? ' btn-active' : ''}`} onClick={() => {
              setStudiesOpen(v => !v)
              // Plotly resizes on window resize only; tell it the chart's column changed.
              setTimeout(() => window.dispatchEvent(new Event('resize')), 0)
            }}
            title={studiesOpen ? 'Hide the studies panel so the chart uses the full width' : 'Show the studies panel'}>
            {tab === 'returns' ? 'Stats' : 'Studies'} {studiesOpen ? '◂' : '▸'}
          </button>
        </div>
      )}
      <div className="etf-body">
        {/* Sidebar: TOS-style studies (technical/markov) or stats (returns) */}
        <aside className="etf-indicators" style={embedded && !studiesOpen ? { display: 'none' } : undefined}>
          {tab !== 'returns' ? (
            <>
              {/* Added Studies panel */}
              <h3>Added Studies</h3>
              {(() => {
                const added = Object.entries(indicators)
                  .filter(([, s]) => s.enabled)
                  .map(([id, s]) => ({ id, ...s, template: STUDY_TEMPLATES.find(t => t.type === s.type) }))
                  .filter(s => s.template)
                const priceStudies = added.filter(s => s.template.panel === 'price')
                const lowerStudies = added.filter(s => s.template.panel === 'lower')

                const renderStudy = (study) => {
                  const { id, template, params, visible, settingsOpen, color } = study
                  const paramStr = template.paramFields.length
                    ? ' (' + template.paramFields.map(f => params[f.key]).join(', ') + ')'
                    : ''
                  return (
                    <div key={id} className="tos-study-row">
                      <div className="tos-study-header">
                        {color && <span className="tos-study-swatch" style={{ background: color }} />}
                        <span className="tos-study-name" onClick={() => template.paramFields.length > 0 && toggleSettings(id)} style={template.paramFields.length > 0 ? { cursor: 'pointer' } : {}}>{template.label}{paramStr}</span>
                        <div className="tos-study-actions">
                          <button
                            className={`tos-btn-icon${visible ? '' : ' tos-hidden'}`}
                            onClick={() => toggleVisibility(id)}
                            title={visible ? 'Hide' : 'Show'}
                          >
                            {visible ? '\u{1F441}' : '\u{1F441}\u{200D}\u{1F5E8}'}
                          </button>
                          <button className="tos-btn-icon tos-btn-remove" onClick={() => removeStudy(id)} title="Remove">&times;</button>
                        </div>
                      </div>
                      {settingsOpen && (template.paramFields.length > 0 || color) && (
                        <div className="tos-study-settings">
                          {template.paramFields.map(f => (
                            <label key={f.key} className="param-field">
                              <span>{f.label}</span>
                              <input type="number" min={f.min} max={f.max} value={params[f.key]} onChange={e => setIndicatorParam(id, f.key, e.target.value)} />
                            </label>
                          ))}
                          {color && (
                            <label className="param-field">
                              <span>Color</span>
                              <input type="color" value={color} onChange={e => setStudyColor(id, e.target.value)} className="tos-color-picker" />
                            </label>
                          )}
                        </div>
                      )}
                    </div>
                  )
                }

                return added.length === 0 ? (
                  <p className="sidebar-hint">No studies added. Use the list below to add.</p>
                ) : (
                  <>
                    {priceStudies.length > 0 && (
                      <div className="tos-panel-section">
                        <div className="tos-panel-label">Price</div>
                        {priceStudies.map(renderStudy)}
                      </div>
                    )}
                    {lowerStudies.length > 0 && (
                      <div className="tos-panel-section">
                        <div className="tos-panel-label">Lower</div>
                        {lowerStudies.map(renderStudy)}
                      </div>
                    )}
                  </>
                )
              })()}

              {/* Available Studies list */}
              <div className="tos-available">
                <button className="tos-toggle-available" onClick={() => setStudiesPanelOpen(o => !o)}>
                  {studiesPanelOpen ? '\u25B4' : '\u25BE'} Available Studies
                </button>
                {studiesPanelOpen && (
                  <div className="tos-study-list">
                    <input
                      type="text"
                      className="tos-search"
                      placeholder="Search studies..."
                      value={studySearch}
                      onChange={e => setStudySearch(e.target.value)}
                    />
                    {STUDY_TEMPLATES
                      .filter(t => {
                        if (t.multi) return true
                        return !Object.values(indicators).some(s => s.type === t.type && s.enabled)
                      })
                      .filter(t => !studySearch || t.label.toLowerCase().includes(studySearch.toLowerCase()))
                      .map(t => (
                        <div key={t.type} className="tos-available-item" onClick={() => addStudy(t.type)}>
                          {t.label}
                        </div>
                      ))
                    }
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <h3>Statistics</h3>
              {displayedReturnStats && Object.entries(displayedReturnStats).map(([sym, st]) => {
                const lastPx = Number(comparerActualCloses(returnData?.series?.[sym], returnData?.profiles?.[sym]?.price).at(-1))
                return (
                <div key={sym} className="stat-card">
                  <h4>{sym}</h4>
                  {isActualPrice ? (
                    <div className="stat-row"><span>Last Price</span><span>{Number.isFinite(lastPx) ? formatMoney(lastPx, { convert: false }) : '—'}</span></div>
                  ) : (
                    <div className="stat-row"><span>{RETURN_MODES.find(mode => mode.value === returnMode)?.label || 'Return'}</span><span style={{ color: pctColor(st.total_ret) }}>{pct(st.total_ret)}</span></div>
                  )}
                  <div className="stat-row"><span>Price Return</span><span style={{ color: pctColor(st.price_ret) }}>{pct(st.price_ret)}</span></div>
                  <div className="stat-row"><span>Div Contrib</span><span style={{ color: pctColor(st.div_contrib) }}>{pct(st.div_contrib)}</span></div>
                  <div className="stat-row"><span>Annualised</span><span style={{ color: st.annualized != null ? pctColor(st.annualized) : 'var(--p-888)' }}>{pct(st.annualized)}</span></div>
                  <div className="stat-row"><span>Max Drawdown</span><span style={{ color: 'var(--neg-2)' }}>{pct(st.max_drawdown)}</span></div>
                </div>
                )
              })}
              {returnData?.warnings?.length > 0 && (
                <div className="stat-warnings">
                  {returnData.warnings.map((w, i) => <div key={i} className="stat-warning">{w}</div>)}
                </div>
              )}
              {!returnData && <p className="sidebar-hint">Load a ticker to see return statistics.</p>}
            </>
          )}
        </aside>

        {/* Chart area */}
        <div className="etf-chart-area">
          {/* Summary cards strip (Returns tab) */}
          {tab === 'returns' && displayedReturnStats && (() => {
            const primarySym = Object.keys(displayedReturnStats)[0]
            const st = displayedReturnStats[primarySym]
            if (!st) return null
            const lastPx = Number(comparerActualCloses(returnData?.series?.[primarySym], returnData?.profiles?.[primarySym]?.price).at(-1))
            const customWin = normalizeReturnRange(returnXRange)
            const periodLabel = customWin
              ? formatSpanLabel(customWin[0], customWin[1])
              : (RETURN_PERIODS.find(p => p.value === period)?.label || period)
            return (
              <div className="return-summary-strip">
                <div className="return-summary-card">
                  <div className="rsc-label">PERIOD</div>
                  <div className="rsc-value" style={{ color: 'var(--accent-2)' }}>{periodLabel}</div>
                  {customWin && <div className="rsc-sub">{customWin[0]} → {customWin[1]}</div>}
                </div>
                <div className="return-summary-card">
                  <div className="rsc-label">{isActualPrice ? `${primarySym} LAST` : `${primarySym} RETURN`}</div>
                  <div className="rsc-value" style={{ color: isActualPrice ? 'var(--accent-2)' : pctColor(st.total_ret) }}>
                    {isActualPrice
                      ? (Number.isFinite(lastPx) ? formatMoney(lastPx, { convert: false }) : '—')
                      : pct(st.total_ret)}
                  </div>
                  <div className="rsc-sub">{
                    returnMode === 'actual'
                      ? 'actual share price'
                      : returnMode === 'price'
                        ? 'price only'
                        : returnMode === 'pricediv'
                          ? 'price + cash dividends'
                          : returnMode === 'all3' || returnMode === 'all4'
                            ? returnData.reinvest_pct + '% custom reinvest'
                            : '100% DRIP'
                  }</div>
                </div>
                <div className="return-summary-card">
                  <div className="rsc-label">{primarySym} PRICE</div>
                  <div className="rsc-value" style={{ color: pctColor(st.price_ret) }}>{pct(st.price_ret)}</div>
                  <div className="rsc-sub">{isActualPrice ? 'price return' : 'price only (dotted)'}</div>
                </div>
                <div className="return-summary-card">
                  <div className="rsc-label">{primarySym} DIV</div>
                  <div className="rsc-value" style={{ color: pctColor(st.div_contrib) }}>{pct(st.div_contrib)}</div>
                  <div className="rsc-sub">dividend portion</div>
                </div>
                <div className="return-summary-card">
                  <div className="rsc-label">{primarySym} ANN.</div>
                  <div className="rsc-value" style={{ color: st.annualized != null ? pctColor(st.annualized) : 'var(--p-888)' }}>{pct(st.annualized)}</div>
                  <div className="rsc-sub">annualized</div>
                </div>
                <div className="return-summary-card">
                  <div className="rsc-label">{primarySym} MAX DD</div>
                  <div className="rsc-value" style={{ color: 'var(--neg-2)' }}>{pct(st.max_drawdown)}</div>
                  <div className="rsc-sub">max drawdown</div>
                </div>
              </div>
            )
          })()}

          {tab !== 'returns' ? (
            records.length > 0 ? (
              <div ref={plotRef}>
                <div className="etf-chart-title" style={{ display: 'flex', alignItems: 'center', gap: '1.2rem', flexWrap: 'wrap' }}>
                  <span>{ticker.trim().toUpperCase()}{tickerName && tickerName !== ticker.trim().toUpperCase() ? ` — ${tickerName}` : ''}</span>
                  {(() => {
                    const last = records[records.length - 1]
                    if (!last) return null
                    const prev = records.length > 1 ? records[records.length - 2] : null
                    const chg = prev ? last.close - prev.close : null
                    const chgPct = prev && prev.close ? (chg / prev.close) * 100 : null
                    const chgColor = chg >= 0 ? '#26A69A' : '#EF5350'
                    return (
                      <span style={{ fontSize: '0.82rem', fontWeight: 400, display: 'flex', gap: '0.8rem', alignItems: 'center' }}>
                        <span style={{ color: 'var(--accent-2)' }}>H <span style={{ color: 'var(--text)' }}>{last.high?.toFixed(2)}</span></span>
                        <span style={{ color: 'var(--accent-2)' }}>L <span style={{ color: 'var(--text)' }}>{last.low?.toFixed(2)}</span></span>
                        <span style={{ color: 'var(--accent-2)' }}>C <span style={{ color: 'var(--text)' }}>{last.close?.toFixed(2)}</span></span>
                        {chg != null && (
                          <span style={{ color: chgColor, fontWeight: 500 }}>
                            {chg >= 0 ? '+' : ''}{chg.toFixed(2)} ({chgPct >= 0 ? '+' : ''}{chgPct.toFixed(2)}%)
                          </span>
                        )}
                      </span>
                    )
                  })()}
                </div>
                {tab === 'markov' && (
                  <MarkovPanel
                    result={markovResult}
                    windowBars={mkWindow}
                    thr={mkThr}
                    onChangeWindow={setMkWindow}
                    onChangeThr={setMkThr}
                  />
                )}
                {showPatterns && records.length > 0 && <PatternsStatus selectedKeys={patternKeys} counts={patternCounts} />}
                {showCandlePatterns && records.length > 0 && (
                  <CandlePatternsStatus
                    selectedKeys={candlePatternKeys}
                    finds={candleFinds}
                    shownCount={candlesShown.length}
                    minOdds={candleMinOdds}
                  />
                )}
                {drawMode === 'fib' && (
                  <div style={{ color: 'var(--p-ffd740)', fontSize: '0.8rem', padding: '4px 8px', background: 'var(--p-2a2a3d)', borderRadius: 4, marginBottom: 4 }}>
                    {fibClicks.length === 0 ? 'Click the first point (swing high or low)' : 'Click the second point to complete Fibonacci retracement'}
                  </div>
                )}
                {/* Plotly's responsive mode sizes to this box, which has no height of its own;
                    embedded, content follows the chart, so the box takes the chart's height. */}
                <div ref={techPlotBoxRef} style={{ position: 'relative', ...(embedded && techLayout.height ? { height: techLayout.height } : {}) }}>
                  <Plot data={techData} layout={themedPlotlyLayout(techLayout, isDark)} config={{
                    responsive: true, displayModeBar: true, displaylogo: false,
                    modeBarButtonsToAdd: ['eraseshape'],
                  }} useResizeHandler style={{ width: '100%' }}
                  onRelayout={(e) => {
                    // Shapes the user did not draw (indicator overlays + Markov regime bands)
                    // must be excluded so they aren't captured as user drawings.
                    const bgShapes = [...indicatorShapes, ...regimeShapes, ...levelShapes]
                    if (e.shapes) {
                      setDrawnShapes(e.shapes.filter(s => !bgShapes.includes(s)))
                    } else if (e['shapes[0]'] !== undefined || Object.keys(e).some(k => k.startsWith('shapes['))) {
                      const plotEl = plotRef.current?.querySelector('.js-plotly-plot')
                      if (plotEl && plotEl._fullLayout && plotEl._fullLayout.shapes) {
                        const allShapes = plotEl._fullLayout.shapes.map(s => ({
                          type: s.type, x0: s.x0, y0: s.y0, x1: s.x1, y1: s.y1,
                          xref: s.xref, yref: s.yref,
                          line: { color: s.line?.color, width: s.line?.width, dash: s.line?.dash },
                          fillcolor: s.fillcolor, opacity: s.opacity, path: s.path,
                        }))
                        setDrawnShapes(allShapes.filter(s => !bgShapes.some(is => is.x0 === s.x0 && is.y0 === s.y0 && is.x1 === s.x1 && is.y1 === s.y1)))
                      }
                    }
                  }} />
                  {(drawMode === 'fib' || drawMode === 'hline') && (
                    <div
                      onClick={handleOverlayClick}
                      style={{
                        position: 'absolute', top: 0, left: 0, right: 0, bottom: 0,
                        cursor: 'crosshair', zIndex: 10,
                      }}
                    />
                  )}
                </div>
              </div>
            ) : (
              !loading && <div className="etf-placeholder">Enter a ticker and click Load to view the chart.</div>
            )
          ) : (
            returnData?.series ? (
              <>
                {(returnMode === 'all3' || returnMode === 'all4') && returnData.reinvest_pct === 100 && (
                  <div style={{ background: 'rgba(255,152,0,0.1)', border: '1px solid rgba(255,152,0,0.3)', borderRadius: 6, padding: '0.4rem 0.75rem', marginBottom: '0.5rem', fontSize: '0.8rem', color: 'var(--p-ff9800)' }}>
                    Reinvest is 100% — the Custom and DRIP lines are identical and overlap. Adjust the slider below 100% to see them diverge.
                  </div>
                )}
                <ChartToolStatus status={returnChartTools.status} onDismiss={returnChartTools.clearStatus} />
                {returnChart.notes?.length > 0 && <div className="etfc-chart-notes">{returnChart.notes.join(' ')}</div>}
                <div className="ctb-chart-card" ref={returnChartCardRef}>
                  {returnChartTools.isFullscreen && (
                    <button type="button" className="ctb-trigger ctb-exit-fullscreen" onClick={returnChartTools.fullscreen}>Exit Full Screen</button>
                  )}
                  <Plot data={returnPlotData} layout={themedPlotlyLayout(returnPlotLayout, isDark)} config={{ responsive: true, displayModeBar: true, displaylogo: false }} useResizeHandler style={{ width: '100%', height: returnChartHeight }} rankUnifiedHover onInitialized={rememberReturnPlotElement} onUpdate={rememberReturnPlotElement} onRelayout={handleReturnRelayout} onRelayouting={handleReturnRelayouting} />
                </div>
                <div className="etfc-section" style={{ marginTop: '1rem' }}>
                  <div className="etfc-section-head">
                    <h2 style={{ fontSize: '1.1rem' }}>Yield on Cost</h2>
                    <button className="btn btn-sm" onClick={() => setShowYieldOnCost(v => !v)}>
                      {showYieldOnCost ? 'Hide Chart' : 'Show Chart'}
                    </button>
                  </div>
                  {showYieldOnCost && (
                    <YieldOnCostChart
                      entries={yieldOnCostEntries}
                      visibleStart={returnVisibleWindow[0]}
                      visibleEnd={returnVisibleWindow[1]}
                      hovermode={returnHoverMode}
                      height={340}
                    />
                  )}
                </div>
              </>
            ) : (
              !returnLoading && <div className="etf-placeholder">Select a return mode and click Load to compare returns.</div>
            )
          )}
        </div>
      </div>

    </div>
  )
}


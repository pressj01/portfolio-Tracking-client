import { ETRADE_DATA } from '../features'
import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { API_BASE } from '../config'
import { useTheme } from '../context/ThemeContext'
import { assignBrokerImportSides, mapBrokerOptionUnderlying, parseBrokerOptionDescriptor } from '../utils/brokerOptions'
import { smaOverlayTraces } from '../utils/chartIndicators'
import { chartTheme } from '../utils/chartTheme'
import { atmImpliedVolatility, interpolateRiskPnl, matchingSigmaPreset, matchingSlicePreset, nearestRiskHandleIndex, PRICE_SLICE_PRESETS, PROBABILITY_SIGMA_PRESETS, priceSliceOffsetFromPrice, priceSlicePresetOffsets, RISK_CHART_SLICE_COLOR, RISK_CHART_SPOT_COLOR, riskChartFocusRange, riskChartMinimumPriceSpan, riskChartMoneynessFills, riskChartRangeWithPrices, riskChartSpotValue, riskChartViewRevision, sliceZoneProbabilities, widenRiskChartPriceRange } from '../utils/optionsRiskChart'
import { resizeOptionStructure } from '../utils/optionsStrategy'
import { hydrateTrackedTradeLegs, isCoveredCallTrade, resolveStrategyLabProbabilities, scannerProbabilitySuccessMode, scannerTradeKey, takeScannerTrade } from '../utils/optionTradeHandoff'
import { moneynessPercentFromPrice, optionMoneyness, optionMoneynessRange } from '../utils/optionMoneyness'
import {
  applyVolatilitySurfaceShock,
  buildVolatilityScenarioLeg,
  clampVolatilitySkewPoints,
  clampVolatilitySurfaceShock,
  clampVolatilityTermPoints,
  CRASH_VOLATILITY_PRESET,
  estimateVolatilitySkewByExpiration,
  MAX_VOLATILITY_SURFACE_SHOCK_PCT,
  MAX_VOLATILITY_SKEW_POINTS,
  MAX_VOLATILITY_TERM_POINTS,
  MIN_VOLATILITY_SURFACE_SHOCK_PCT,
  MIN_VOLATILITY_SKEW_POINTS,
  MIN_VOLATILITY_TERM_POINTS,
  VOLATILITY_DYNAMICS,
} from '../utils/optionsVolatility'
import GreekSurfaceExplorer from '../components/GreekSurfaceExplorer'
import OptionBacktest from '../components/OptionBacktest'
import OptionProbabilityCards from '../components/OptionProbabilityCards'

const TODAY = () => {
  const now = new Date()
  now.setMinutes(now.getMinutes() - now.getTimezoneOffset())
  return now.toISOString().slice(0, 10)
}

const fmt = (value, digits = 2) => value == null || !Number.isFinite(Number(value))
  ? '—'
  : Number(value).toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits })
const money = (value, digits = 2) => value == null || !Number.isFinite(Number(value))
  ? '—'
  : Number(value).toLocaleString(undefined, { style: 'currency', currency: 'USD', minimumFractionDigits: digits, maximumFractionDigits: digits })
const signedMoney = value => value == null || !Number.isFinite(Number(value))
  ? '—'
  : `${Number(value) > 0 ? '+' : ''}${money(value)}`
const percent = (value, digits = 1) => value == null || !Number.isFinite(Number(value))
  ? '—'
  : `${(Number(value) * 100).toFixed(digits)}%`
const MONTH_LABELS = ['Jan', 'Feb', 'March', 'April', 'May', 'June', 'July', 'Aug', 'Sept', 'Oct', 'Nov', 'Dec']
const ordinal = value => {
  const remainder = value % 100
  if (remainder >= 11 && remainder <= 13) return `${value}th`
  return `${value}${value % 10 === 1 ? 'st' : value % 10 === 2 ? 'nd' : value % 10 === 3 ? 'rd' : 'th'}`
}
const formatExpiration = expiration => {
  if (!expiration) return '—'
  const value = new Date(`${expiration}T00:00:00`)
  return Number.isNaN(value.getTime())
    ? expiration
    : `${MONTH_LABELS[value.getMonth()]} ${ordinal(value.getDate())} ${value.getFullYear()}`
}
const formatShortDate = value => {
  return formatExpiration(value)
}
const daysBetween = (start, end) => {
  const a = new Date(`${start}T00:00:00`)
  const b = new Date(`${end}T00:00:00`)
  return Number.isNaN(a.getTime()) || Number.isNaN(b.getTime()) ? 0 : Math.max(0, Math.round((b - a) / 86400000))
}
const addDays = (dateString, days) => {
  const value = new Date(`${dateString}T00:00:00`)
  value.setDate(value.getDate() + Number(days || 0))
  value.setMinutes(value.getMinutes() - value.getTimezoneOffset())
  return value.toISOString().slice(0, 10)
}
const uniqueId = () => globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`
const OPTION_CHAIN_COLUMN_PREF_KEY = 'options_chain_visible_columns_v1'
const RISK_PRICE_CHART_PREF_KEY = 'options_risk_price_chart_v1'
const CHAIN_COLUMNS = [
  { id: 'last', label: 'Last', name: 'Last price', tip: 'Most recent traded option price' },
  { id: 'mid', label: 'Mark', name: 'Mark / midpoint', tip: 'Midpoint of the bid and ask' },
  { id: 'delta', label: 'Delta', name: 'Delta', tip: 'Approximate option-price change for a $1 underlying move' },
  { id: 'gamma', label: 'Gamma', name: 'Gamma', tip: 'Approximate change in delta for a $1 underlying move' },
  { id: 'theta', label: 'Theta', name: 'Theta per day', tip: 'Estimated one-day time decay per share' },
  { id: 'vega', label: 'Vega', name: 'Vega per volatility point', tip: 'Approximate price change for a one-point IV move' },
  { id: 'rho', label: 'Rho', name: 'Rho per rate point', tip: 'Approximate price change for a one-point interest-rate move' },
  { id: 'prob_otm', label: 'Prob OTM', name: 'Probability OTM', tip: 'Delta-based first-order probability of expiring out of the money' },
  { id: 'iv', label: 'IV', name: 'Implied volatility', tip: 'Market-implied annualized volatility' },
  { id: 'volume', label: 'Volume', name: 'Volume', tip: 'Contracts traded today' },
  { id: 'open_interest', label: 'Open Int', name: 'Open interest', tip: 'Open contracts reported by the market' },
  { id: 'bid', label: 'Bid', name: 'Bid', tip: 'Highest displayed buyer; click to add a simulated sell' },
  { id: 'ask', label: 'Ask', name: 'Ask', tip: 'Lowest displayed seller; click to add a simulated buy' },
]
const DEFAULT_CHAIN_COLUMNS = ['last', 'delta', 'prob_otm', 'iv', 'bid', 'ask']
const CHAIN_COLUMN_PRESETS = {
  Basic: DEFAULT_CHAIN_COLUMNS,
  Greeks: ['bid', 'ask', 'iv', 'delta', 'gamma', 'theta', 'vega', 'rho'],
  Liquidity: ['bid', 'ask', 'mid', 'last', 'volume', 'open_interest', 'iv'],
  All: CHAIN_COLUMNS.map(column => column.id),
}
const standardNormalCdf = value => {
  const sign = value < 0 ? -1 : 1
  const x = Math.abs(Number(value)) / Math.sqrt(2)
  const t = 1 / (1 + 0.3275911 * x)
  const erf = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x)
  return 0.5 * (1 + sign * erf)
}
const expirationSeriesLabel = expiration => {
  const value = new Date(`${expiration}T00:00:00`)
  if (Number.isNaN(value.getTime())) return ''
  const day = value.getDate()
  return value.getDay() === 5 && day >= 15 && day <= 21 ? 'Monthly' : 'Weekly'
}
const isStockLeg = leg => String(leg?.opt_type || '').toUpperCase() === 'STOCK'
const compareRiskLegs = (a, b) => {
  const stockOrder = Number(isStockLeg(b)) - Number(isStockLeg(a))
  if (stockOrder) return stockOrder
  const expirationOrder = String(a?.expiration || '').localeCompare(String(b?.expiration || ''))
  if (expirationOrder) return expirationOrder
  const strikeOrder = Number(a?.strike || 0) - Number(b?.strike || 0)
  if (strikeOrder) return strikeOrder
  const typeOrder = String(a?.opt_type || '').localeCompare(String(b?.opt_type || ''))
  if (typeOrder) return typeOrder
  const sideOrder = String(a?.side || '').localeCompare(String(b?.side || ''))
  if (sideOrder) return sideOrder
  const quantityOrder = Number(a?.qty || 0) - Number(b?.qty || 0)
  if (quantityOrder) return quantityOrder
  return Number(a?.entry_price || 0) - Number(b?.entry_price || 0)
}
const modeledLegIv = (leg, surfaceShockPct = 0) => applyVolatilitySurfaceShock(
  leg.iv,
  leg.iv_adjustment,
  surfaceShockPct,
)
const contractEntryPrice = (contract, side, fallback = 0) => Number(
  (side === 'BUY' ? contract?.ask : contract?.bid)
  || contract?.mid
  || contract?.last
  || fallback
  || 0,
)
const BROKER_IMPORT_EXAMPLE = 'NDX 260821C31250000\nNDX 260821P26800000\nNDX 260821P28775000'
async function fetchJson(path, options) {
  const response = await fetch(`${API_BASE}${path}`, options)
  let data
  try {
    data = await response.json()
  } catch {
    throw new Error(`Request failed (${response.status})`)
  }
  if (!response.ok || data?.error) throw new Error(data?.error || `Request failed (${response.status})`)
  return data
}

function riskPnlRange(result) {
  const curveGroups = [
    result?.curves?.today || [],
    result?.curves?.expiration || [],
    ...(result?.curves?.day_steps || []).map(step => step.curve || []),
  ]
  const values = curveGroups
    .flatMap(curve => curve)
    .map(point => Number(point.pnl))
    .filter(Number.isFinite)
  for (const bound of [result?.max_loss, result?.max_profit]) {
    const value = Number(bound)
    if (Number.isFinite(value)) values.push(value)
  }
  if (!values.length) return [-1, 1]

  let lower = Math.min(0, ...values)
  let upper = Math.max(0, ...values)
  let span = upper - lower
  if (span < 1) {
    const center = (lower + upper) / 2
    lower = center - 0.5
    upper = center + 0.5
    span = 1
  }
  const padding = Math.max(span * 0.08, 1)
  return [lower - padding, upper + padding]
}

const PROBABILITY_COLORS = {
  ITM: { line: '#35d07f', fill: 'rgba(53, 208, 127, 0.13)' },
  OTM: { line: '#f0b429', fill: 'rgba(240, 180, 41, 0.13)' },
  TOUCH: { line: '#d46adf', fill: 'rgba(212, 106, 223, 0.13)' },
}

function probabilityHandleColor(probability, label) {
  const modeColor = (PROBABILITY_COLORS[String(probability?.probability_mode || 'ITM').toUpperCase()] || PROBABILITY_COLORS.ITM).line
  if (probability?.range_mode === 'probability') return modeColor
  return String(label).endsWith('ITM') ? PROBABILITY_COLORS.ITM.line : PROBABILITY_COLORS.OTM.line
}

// One row per label type above the plot, offset in pixels: the reference
// option and a range edge near its strike shared a row and printed over each
// other. Pixel offsets also keep the spacing when the graph is expanded.
const TOP_LABEL_ROW_OFFSETS = { reference: 4, range: 21, breakeven: 38, structure: 55 }
const topLabelRow = row => ({ y: 1, yref: 'paper', yanchor: 'bottom', yshift: TOP_LABEL_ROW_OFFSETS[row] })

// Grab strips are wider than the drawn lines: Plotly only starts a shape drag
// after the line is clicked once, so a direct drag fell through to the zoom box.
const RISK_HANDLE_GRAB_PX = 9
const RISK_HANDLE_MIN_MOVE_PX = 2

function readRiskAxisBox(chartElement, eventData) {
  const xAxis = chartElement?._fullLayout?.xaxis
  const yAxis = chartElement?._fullLayout?.yaxis
  if (!xAxis || !yAxis || !(xAxis._length > 0)) return null
  const low = Number(eventData?.['xaxis.range[0]'] ?? xAxis.range?.[0])
  const high = Number(eventData?.['xaxis.range[1]'] ?? xAxis.range?.[1])
  const pnlLow = Number(yAxis.range?.[0])
  const pnlHigh = Number(yAxis.range?.[1])
  if (![low, high, pnlLow, pnlHigh].every(Number.isFinite) || high === low || pnlHigh === pnlLow) return null
  return { left: xAxis._offset, width: xAxis._length, top: yAxis._offset, height: yAxis._length, low, high, pnlLow, pnlHigh }
}

const sameAxisBox = (left, right) => Boolean(left && right)
  && ['left', 'width', 'top', 'height', 'low', 'high', 'pnlLow', 'pnlHigh'].every(key => Math.abs(left[key] - right[key]) < 1e-6)

function RiskChart({ result, evaluationDate, controls, loading, strikeStructure, positionStrikes, priceSlices, onResizeStructure, onAdjustProbabilityBoundary, onMoveSlice, onSetSlices, slicePreset, sliceSpacing, probabilityControl }) {
  const ref = useRef(null)
  const shellRef = useRef(null)
  const { isDark } = useTheme()
  const [hover, setHover] = useState(null)
  // thinkorswim: drag the chart to pan it. A zoom box started by a missed line
  // grab is what made the graph look like it disappeared.
  const [dragMode, setDragMode] = useState('pan')
  const [isExpanded, setIsExpanded] = useState(false)
  const [axisBox, setAxisBox] = useState(null)
  const [dragging, setDragging] = useState(null)
  const [pendingDrop, setPendingDrop] = useState(null)
  const dragRef = useRef(null)
  // The visible price window, re-applied on every repricing. Plotly's
  // uirevision only keeps mouse zooms, so +, −, Fit and Set slices used to
  // snap back the next time any control repriced the graph.
  const viewRef = useRef({ revision: null, range: null, slicesKey: '' })

  const scaleView = useCallback(factor => {
    const chartElement = ref.current
    const xRange = chartElement?._fullLayout?.xaxis?.range?.map(Number)
    if (!window.Plotly || xRange?.length !== 2) return
    const scaleRange = range => {
      const center = (range[0] + range[1]) / 2
      const halfSpan = Math.max(Math.abs(range[1] - range[0]) * factor / 2, Number.EPSILON)
      return [center - halfSpan, center + halfSpan]
    }
    window.Plotly.relayout(chartElement, {
      'xaxis.autorange': false,
      'xaxis.range': scaleRange(xRange),
    })
  }, [])

  const fitView = useCallback(() => {
    const evaluation = result?.curves?.today || []
    if (!window.Plotly || !ref.current || !evaluation.length) return
    const yRange = riskPnlRange(result)
    window.Plotly.relayout(ref.current, {
      'xaxis.autorange': false,
      'xaxis.range': [evaluation[0].s, evaluation[evaluation.length - 1].s],
      'yaxis.autorange': false,
      'yaxis.range': yRange,
    })
  }, [result])

  // Every line the user can move: probability boundaries, the structure's
  // outer strikes, and the price slices.
  const dragHandles = useMemo(() => {
    const handles = []
    const probability = result?.probability_range
    if (probability && Number(probability.high) > Number(probability.low)) {
      ;[
        { edge: 'low', value: Number(probability.low), label: probability.lower_label },
        { edge: 'high', value: Number(probability.high), label: probability.upper_label },
      ].forEach(handle => handles.push({
        ...handle,
        key: `probability-${handle.edge}`,
        kind: 'probability',
        // Matches the neutral boundary line, so only slices highlight orange.
        color: chartTheme(isDark).font,
        label: handle.label || `${handle.edge === 'low' ? 'Lower' : 'Upper'} boundary`,
      }))
    }
    if (strikeStructure) {
      ;[['low', strikeStructure.low], ['high', strikeStructure.high]].forEach(([edge, value]) => handles.push({
        key: `structure-${edge}`,
        kind: 'structure',
        edge,
        value: Number(value),
        color: '#7ecfff',
        label: `${edge === 'low' ? 'Low' : 'High'} strike`,
      }))
    }
    ;(priceSlices || []).forEach(slice => handles.push({
      key: `slice-${slice.index}`,
      kind: 'slice',
      index: slice.index,
      value: Number(slice.price),
      color: RISK_CHART_SLICE_COLOR,
      label: `Price slice ${Number(slice.offset) > 0 ? '+' : ''}${fmt(slice.offset, 2)}%`,
    }))
    return handles.filter(handle => Number.isFinite(handle.value) && handle.value > 0)
  }, [result?.probability_range, strikeStructure, priceSlices, isDark])

  // A dropped boundary keeps its line where it was released until the new
  // value arrives (probability boundaries wait for the repriced graph). Render
  // drops the ghost as soon as the handle's value changes.
  useEffect(() => {
    if (!pendingDrop) return undefined
    const timer = setTimeout(() => setPendingDrop(null), 3000)
    return () => clearTimeout(timer)
  }, [pendingDrop])

  const priceToPixel = useCallback(price => (
    axisBox ? axisBox.left + (Number(price) - axisBox.low) / (axisBox.high - axisBox.low) * axisBox.width : NaN
  ), [axisBox])

  // What the dragged line crosses, thinkorswim style: the day-step (analysis
  // date) and expiration P/L at the line's price.
  const dragReading = useMemo(() => {
    if (!dragging || !result?.curves?.today?.length) return null
    const today = interpolateRiskPnl(result.curves.today, dragging.price)
    const expiry = interpolateRiskPnl(result.curves.expiration || [], dragging.price)
    return {
      today,
      expiry,
      rows: [{ value: signedMoney(today) }, { value: signedMoney(expiry) }],
    }
  }, [dragging, result])
  const readoutRows = dragReading?.rows || hover?.rows

  const pointerToPrice = useCallback(clientX => {
    const rect = ref.current?.getBoundingClientRect()
    if (!rect || !axisBox) return null
    const x = Math.min(axisBox.left + axisBox.width, Math.max(axisBox.left, clientX - rect.left))
    return { x, price: axisBox.low + (x - axisBox.left) / axisBox.width * (axisBox.high - axisBox.low) }
  }, [axisBox])

  const commitHandle = useCallback((handle, price) => {
    if (!(Number(price) > 0)) return
    setPendingDrop({ key: handle.key, from: handle.value, price })
    if (handle.kind === 'probability') onAdjustProbabilityBoundary?.(handle.edge, price)
    else if (handle.kind === 'structure') onResizeStructure?.(handle.edge, price)
    else onMoveSlice?.(handle.index, price)
  }, [onAdjustProbabilityBoundary, onResizeStructure, onMoveSlice])

  const beginHandleDrag = event => {
    if (event.button !== 0 || !axisBox) return
    event.preventDefault()
    event.stopPropagation()
    const rect = ref.current?.getBoundingClientRect()
    if (!rect) return
    const x = event.clientX - rect.left
    // Strips overlap where lines sit close together; take the nearest line.
    const index = nearestRiskHandleIndex(dragHandles.map(handle => priceToPixel(handle.value)), x, RISK_HANDLE_GRAB_PX)
    if (index < 0) return
    const handle = dragHandles[index]
    try { event.currentTarget.setPointerCapture?.(event.pointerId) } catch { /* capture is a nicety, not required */ }
    dragRef.current = { handle, startX: x, price: handle.value, moved: false }
    setHover(null)
    setDragging({ key: handle.key, price: handle.value })
  }

  const continueHandleDrag = event => {
    const drag = dragRef.current
    if (!drag) return
    const point = pointerToPrice(event.clientX)
    if (!point) return
    drag.price = point.price
    drag.moved = drag.moved || Math.abs(point.x - drag.startX) >= RISK_HANDLE_MIN_MOVE_PX
    setDragging({ key: drag.handle.key, price: point.price })
  }

  const finishHandleDrag = event => {
    const drag = dragRef.current
    if (!drag) return
    dragRef.current = null
    try { event.currentTarget.releasePointerCapture?.(event.pointerId) } catch { /* already released */ }
    setDragging(null)
    if (drag.moved) commitHandle(drag.handle, drag.price)
  }

  const cancelHandleDrag = () => {
    dragRef.current = null
    setDragging(null)
  }

  const nudgeHandle = (event, handle) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key) || !axisBox) return
    event.preventDefault()
    const step = Math.abs(axisBox.high - axisBox.low) / 200 * (event.shiftKey ? 10 : 1)
    commitHandle(handle, handle.value + (event.key === 'ArrowRight' ? step : -step))
  }

  useEffect(() => {
    const chartElement = ref.current
    if (!chartElement?._fullLayout || !window.Plotly) return undefined
    const resizeChart = () => {
      const shell = shellRef.current
      const frameHeight = shell?.querySelector('.opt-risk-chart-frame')?.clientHeight || 0
      const height = isExpanded
        ? Math.max(260, frameHeight - 2)
        : 520
      if (isExpanded && shell) shell.scrollTop = 0
      Promise.resolve(window.Plotly.relayout(chartElement, { height })).then(() => {
        window.Plotly.Plots?.resize(chartElement)
      })
    }
    const frame = window.requestAnimationFrame(resizeChart)
    if (isExpanded) window.addEventListener('resize', resizeChart)
    return () => {
      window.cancelAnimationFrame(frame)
      window.removeEventListener('resize', resizeChart)
    }
  }, [isExpanded])

  useEffect(() => {
    if (!isExpanded) return undefined
    const previousOverflow = document.body.style.overflow
    const closeOnEscape = event => {
      if (event.key === 'Escape') setIsExpanded(false)
    }
    document.body.style.overflow = 'hidden'
    window.addEventListener('keydown', closeOnEscape)
    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', closeOnEscape)
    }
  }, [isExpanded])

  useEffect(() => {
    if (!ref.current || !window.Plotly || !result?.curves?.today?.length) return undefined
    const ct = chartTheme(isDark)
    const evaluation = result.curves.today
    const expiration = result.curves.expiration || []
    const daySteps = result.curves.day_steps || []
    const horizonDate = result.curves.expiration_date || result.analysis_horizon
    const horizonName = result.mixed_expirations && horizonDate
      ? `First expiration · ${formatExpiration(horizonDate)}`
      : 'At expiration'
    const displayEvaluationDate = result.eval_date || evaluationDate
    const evaluationShortDate = formatShortDate(displayEvaluationDate)
    const horizonShortDate = formatShortDate(horizonDate)
    const strategyViewRevision = riskChartViewRevision(result, evaluation)
    const fixedPnlRange = riskPnlRange(result)
    const pnlSpan = fixedPnlRange[1] - fixedPnlRange[0]
    const strikeTickHalfHeight = Math.max(pnlSpan * 0.018, 1)
    const dayStepTraces = daySteps.map((step, index) => ({
      x: step.curve.map(point => point.s),
      y: step.curve.map(point => point.pnl),
      type: 'scatter',
      mode: 'lines',
      name: index === 0 ? `${result.day_step}-day steps` : step.date,
      legendgroup: 'day-steps',
      showlegend: index === 0,
      line: { color: `rgba(126, 207, 255, ${Math.min(0.72, 0.28 + index * 0.07)})`, width: 1.4 },
      hoverinfo: 'skip',
    }))
    const probability = result.probability_range
    const spotValue = riskChartSpotValue(result.spot)
    const todayPnlAtSpot = spotValue == null ? null : interpolateRiskPnl(evaluation, spotValue)
    const expiryPnlAtSpot = spotValue == null ? null : interpolateRiskPnl(expiration, spotValue)
    const xRange = riskChartFocusRange({
      spot: spotValue,
      strikes: [
        ...(positionStrikes || []),
        Number(probability?.anchor_strike),
        Number(probability?.low),
        Number(probability?.high),
      ],
      evaluationLow: evaluation[0].s,
      evaluationHigh: evaluation[evaluation.length - 1].s,
    }) || [evaluation[0].s, evaluation[evaluation.length - 1].s]
    const traces = [
      {
        x: expiration.map(point => point.s),
        y: expiration.map(point => point.pnl),
        type: 'scatter',
        mode: 'lines',
        name: horizonName,
        line: { color: '#20c7c7', width: 3 },
        hoverinfo: 'skip',
      },
      ...dayStepTraces,
      {
        x: evaluation.map(point => point.s),
        y: evaluation.map(point => point.pnl),
        customdata: evaluation.map((point, index) => [point.pnl, expiration[index]?.pnl]),
        type: 'scatter',
        mode: 'lines',
        name: displayEvaluationDate,
        line: { color: '#d46adf', width: 3 },
        hovertemplate: `<b>Underlying %{x:$,.2f}</b><br>${displayEvaluationDate} · P/L open: %{customdata[0]:$,.2f}<br>${horizonName}: %{customdata[1]:$,.2f}<extra></extra>`,
      },
      ...(spotValue != null && Number.isFinite(todayPnlAtSpot) ? [{
        x: [spotValue],
        y: [todayPnlAtSpot],
        type: 'scatter',
        mode: 'markers',
        name: 'Current price',
        showlegend: false,
        hoverinfo: 'skip',
        marker: {
          color: '#d46adf',
          size: 11,
          line: { color: RISK_CHART_SPOT_COLOR, width: 2 },
        },
      }] : []),
      ...(spotValue != null && Number.isFinite(expiryPnlAtSpot) ? [{
        x: [spotValue],
        y: [expiryPnlAtSpot],
        type: 'scatter',
        mode: 'markers',
        name: 'Current price at expiration',
        showlegend: false,
        hoverinfo: 'skip',
        marker: {
          color: '#20c7c7',
          size: 11,
          line: { color: RISK_CHART_SPOT_COLOR, width: 2 },
        },
      }] : []),
    ]
    const probabilityAnchorMoneyness = (() => {
      const anchorStrike = Number(probability?.anchor_strike)
      const anchorType = String(probability?.opt_type || '').toUpperCase()
      if (!(spotValue > 0) || !(anchorStrike > 0) || !['CALL', 'PUT'].includes(anchorType)) return ''
      const distancePct = Math.abs(spotValue - anchorStrike) / spotValue * 100
      let status = 'ATM'
      if (distancePct >= 0.01) {
        const inTheMoney = anchorType === 'CALL' ? spotValue > anchorStrike : spotValue < anchorStrike
        status = inTheMoney ? 'ITM' : 'OTM'
      }
      return ` · currently ${fmt(distancePct, 1)}% ${status}`
    })()
    const probabilityMode = String(probability?.probability_mode || 'ITM').toUpperCase()
    const probabilityColors = PROBABILITY_COLORS
    const probabilityColor = probabilityColors[probabilityMode] || probabilityColors.ITM
    const shapes = []
    const probabilityLineAnnotations = []
    const annotationTag = color => ({
      showarrow: false,
      captureevents: false,
      bgcolor: 'rgba(0, 0, 0, 0)',
      borderwidth: 0,
      borderpad: 1,
      font: { color, size: 10 },
    })
    if (probability && Number(probability.high) > Number(probability.low)) {
      const moneynessFills = riskChartMoneynessFills({
        low: probability.low,
        high: probability.high,
        strike: probability.anchor_strike,
        optType: probability.opt_type,
        spot: spotValue,
        rangeMode: probability.range_mode,
      })
      moneynessFills.forEach(fill => {
        // The probability range is one neutral band, as in thinkorswim: lighter
        // inside the expected move, the chart's own background outside it.
        const fillColor = fill.kind === 'band'
          ? (isDark ? 'rgba(255, 255, 255, 0.075)' : 'rgba(15, 23, 42, 0.07)')
          : probabilityColors[fill.kind]?.fill || probabilityColor.fill
        shapes.push({
          type: 'rect', x0: fill.x0, x1: fill.x1, y0: 0, y1: 1, yref: 'paper',
          editable: false, fillcolor: fillColor, line: { width: 0 }, layer: 'below',
        })
        if (fill.kind === 'OTM' || fill.kind === 'ITM') {
          probabilityLineAnnotations.push({
            x: (Number(fill.x0) + Number(fill.x1)) / 2,
            y: 0.86,
            yref: 'paper',
            text: `<b>${fill.kind}</b>`,
            xanchor: 'center',
            yanchor: 'middle',
            ...annotationTag(probabilityColors[fill.kind].line),
          })
        }
      })
      shapes.push({
        type: 'line', x0: probability.anchor_strike, x1: probability.anchor_strike, y0: 0, y1: 1, yref: 'paper',
        editable: false,
        line: { color: '#7ecfff', width: 2, dash: 'dot' },
      })
      probabilityLineAnnotations.push({
        x: probability.anchor_strike,
        ...topLabelRow('reference'),
        text: `<b>Reference ${String(probability.opt_type || 'option').toLowerCase()}</b> · $${fmt(probability.anchor_strike)}${probabilityAnchorMoneyness}`,
        xanchor: 'center',
        ...annotationTag('#7ecfff'),
      })
      ;[
        { edge: 'low', value: probability.low, label: probability.lower_label },
        { edge: 'high', value: probability.high, label: probability.upper_label },
      ].forEach(handle => {
        const handleColor = probabilityHandleColor(probability, handle.label)
        // Neutral, not the ITM/OTM color: an amber dashed OTM edge read as a
        // fourth price slice. The label above keeps the ITM/OTM color.
        shapes.push({
          type: 'line', x0: handle.value, x1: handle.value, y0: 0, y1: 1, yref: 'paper',
          editable: false,
          line: { color: ct.font, width: 2, dash: 'dash' },
        })
        probabilityLineAnnotations.push({
          x: handle.value,
          ...topLabelRow('range'),
          text: `<b>${handle.label}</b> · $${fmt(handle.value)}`,
          xanchor: handle.edge === 'low' ? 'right' : 'left',
          // The σ band is neutral like its shading; moneyness edges keep ITM/OTM color.
          ...annotationTag(probability.range_mode === 'probability' ? ct.title : handleColor),
        })
      })
    }
    shapes.push(
      // Break-even reference. Paper-width so it stays drawn while the price axis
      // is zoomed or panned past the modeled range.
      {
        type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0,
        editable: false, layer: 'below', line: { color: ct.font, width: 1.5, dash: 'dot' },
      },
      ...(result.breakevens || []).map(value => ({
        type: 'line', x0: value, x1: value, y0: 0, y1: 1, yref: 'paper',
        editable: false, line: { color: '#ff6b6b', width: 1, dash: 'dash' },
      })),
      ...(positionStrikes || []).map(value => ({
        type: 'line', x0: value, x1: value, y0: -strikeTickHalfHeight, y1: strikeTickHalfHeight,
        editable: false, line: { color: '#ff5d6c', width: 2.5 },
      })),
    )
    const resizeHandles = strikeStructure ? [
      { edge: 'low', value: strikeStructure.low },
      { edge: 'high', value: strikeStructure.high },
    ] : []
    const structureLineAnnotations = []
    resizeHandles.forEach(handle => {
      shapes.push({
        type: 'line', x0: handle.value, x1: handle.value, y0: 0, y1: 1, yref: 'paper',
        editable: false,
        line: { color: '#7ecfff', width: 4, dash: 'dot' },
      })
      structureLineAnnotations.push({
        x: handle.value,
        ...topLabelRow('structure'),
        text: `<b>↔ ${handle.edge === 'low' ? 'Low' : 'High'} strike</b> · $${fmt(handle.value)}`,
        xanchor: handle.edge === 'low' ? 'right' : 'left',
        ...annotationTag('#7ecfff'),
      })
    })
    // Price slices, thinkorswim style: orange dashed lines with the price rotated
    // at the axis — the only orange dashed lines on the graph. Drawn over the
    // current-price line so the middle slice still shows there as a slice; its
    // label is left to the current price's.
    const sliceSpotTolerance = spotValue != null ? spotValue * 0.0005 : 0
    const visibleSlices = (priceSlices || []).filter(slice => Number(slice.price) > 0)
    const sliceAnnotations = visibleSlices
      .filter(slice => spotValue == null || Math.abs(slice.price - spotValue) > sliceSpotTolerance)
      .map(slice => ({
        x: slice.price,
        y: 0,
        yref: 'paper',
        text: `${fmt(slice.price)}`,
        textangle: -90,
        xanchor: 'right',
        yanchor: 'bottom',
        xshift: -1,
        yshift: 5,
        ...annotationTag(RISK_CHART_SLICE_COLOR),
      }))
    if (spotValue != null) {
      shapes.push({
        type: 'line', x0: spotValue, x1: spotValue, y0: 0, y1: 1, yref: 'paper',
        editable: false, layer: 'above',
        line: { color: RISK_CHART_SPOT_COLOR, width: 2.5, dash: 'solid' },
      })
    }
    visibleSlices.forEach(slice => {
      shapes.push({
        type: 'line', x0: slice.price, x1: slice.price, y0: 0, y1: 1, yref: 'paper',
        editable: false, layer: 'above',
        line: { color: RISK_CHART_SLICE_COLOR, width: 1.5, dash: 'dash' },
      })
    })
    // thinkorswim's percentages across the top: the chance the price finishes
    // between each pair of slices (tails included), on the band's distribution.
    const zoneDistribution = probability && Number(probability.iv) > 0 && probability.years != null && spotValue != null
      ? { spot: spotValue, iv: Number(probability.iv), years: Number(probability.years), rate: Number(probability.rate) || 0, dividendYield: Number(probability.dividend_yield) || 0 }
      : null
    const zoneAnnotations = zoneDistribution
      ? sliceZoneProbabilities(visibleSlices.map(slice => slice.price), zoneDistribution).map(zone => ({
        x: zone.low == null ? zone.high : zone.high == null ? zone.low : (zone.low + zone.high) / 2,
        y: 0.985,
        yref: 'paper',
        text: `${zone.pct.toFixed(2)}%`,
        xanchor: zone.low == null ? 'right' : zone.high == null ? 'left' : 'center',
        xshift: zone.low == null ? -6 : zone.high == null ? 6 : 0,
        yanchor: 'top',
        ...annotationTag(RISK_CHART_SLICE_COLOR),
        font: { color: RISK_CHART_SLICE_COLOR, size: 11 },
      }))
      : []
    const annotations = [
      ...zoneAnnotations,
      ...sliceAnnotations,
      ...(spotValue != null ? [{
        x: spotValue,
        y: 0,
        yref: 'paper',
        text: `${fmt(spotValue)}`,
        textangle: -90,
        xanchor: 'right',
        yanchor: 'bottom',
        xshift: -1,
        yshift: 5,
        ...annotationTag(RISK_CHART_SPOT_COLOR),
      }] : []),
      ...(result.breakevens || []).map((value, index, values) => ({
        x: value, ...topLabelRow('breakeven'), text: `<b>B/E</b> · $${fmt(value)}`,
        xanchor: index < values.length / 2 ? 'right' : 'left',
        ...annotationTag('#ff8a8a'),
      })),
      ...probabilityLineAnnotations,
      ...structureLineAnnotations,
    ]
    const chartElement = ref.current
    let mounted = true
    let restoringYAxis = false
    let restoringXAxis = false
    const minimumPriceSpan = riskChartMinimumPriceSpan(spotValue, evaluation[0].s, evaluation[evaluation.length - 1].s)
    const syncAxisBox = eventData => {
      const next = readRiskAxisBox(chartElement, eventData)
      if (next) setAxisBox(previous => (sameAxisBox(previous, next) ? previous : next))
    }
    const recordView = () => {
      const range = chartElement?._fullLayout?.xaxis?.range?.map(Number)
      if (range?.length === 2 && range.every(Number.isFinite) && viewRef.current.revision === strategyViewRevision) {
        viewRef.current = { ...viewRef.current, range }
      }
    }
    const handleAfterPlot = () => {
      recordView()
      syncAxisBox()
    }
    const handleRelayout = update => {
      const updateKeys = Object.keys(update || {})
      const changedXAxis = updateKeys.some(key => key === 'xaxis.range' || key.startsWith('xaxis.range['))
      if (changedXAxis && !restoringXAxis) {
        const widened = widenRiskChartPriceRange(chartElement?._fullLayout?.xaxis?.range, minimumPriceSpan)
        if (widened) {
          restoringXAxis = true
          Promise.resolve(window.Plotly.relayout(chartElement, {
            'xaxis.autorange': false,
            'xaxis.range': widened,
          })).finally(() => { restoringXAxis = false })
        }
      }
      const changedYAxis = updateKeys.some(key => key === 'yaxis.autorange' || key.startsWith('yaxis.range'))
      if (changedYAxis && !restoringYAxis) {
        const visibleRange = chartElement?._fullLayout?.yaxis?.range?.map(Number)
        const tolerance = Math.max((fixedPnlRange[1] - fixedPnlRange[0]) * 0.001, 0.01)
        const isOutsideFixedRange = visibleRange?.length === 2 && (
          Math.abs(Math.min(...visibleRange) - fixedPnlRange[0]) > tolerance
          || Math.abs(Math.max(...visibleRange) - fixedPnlRange[1]) > tolerance
        )
        if (isOutsideFixedRange) {
          restoringYAxis = true
          Promise.resolve(window.Plotly.relayout(chartElement, {
            'yaxis.autorange': false,
            'yaxis.range': fixedPnlRange,
          })).finally(() => { restoringYAxis = false })
        }
      }
      recordView()
      syncAxisBox()
    }
    // Custom thinkorswim-style crosshair: a price tag pinned to the x-axis and
    // a color-coded date/P&L legend that track the cursor across the graph.
    const handlePointerMove = event => {
      const fullLayout = chartElement?._fullLayout
      const xAxis = fullLayout?.xaxis
      const yAxis = fullLayout?.yaxis
      if (!xAxis || !yAxis || typeof xAxis.p2d !== 'function') return
      const rect = chartElement.getBoundingClientRect()
      const px = event.clientX - rect.left
      const py = event.clientY - rect.top
      const plotLeft = xAxis._offset
      const plotRight = xAxis._offset + xAxis._length
      const plotTop = yAxis._offset
      const plotBottom = yAxis._offset + yAxis._length
      if (px < plotLeft || px > plotRight || py < plotTop || py > plotBottom) {
        setHover(null)
        return
      }
      const underlying = xAxis.p2d(Math.min(plotRight, Math.max(plotLeft, px)) - plotLeft)
      if (!Number.isFinite(underlying)) return
      const todayPnl = interpolateRiskPnl(evaluation, underlying)
      const expiryPnl = interpolateRiskPnl(expiration, underlying)
      const tagX = Math.min(plotRight - 42, Math.max(plotLeft + 42, px))
      setHover({
        x: px,
        tagX,
        top: plotTop,
        bottom: plotBottom,
        left: plotLeft,
        price: money(underlying, 2),
        markers: [
          { color: '#d46adf', y: Number.isFinite(todayPnl) ? yAxis._offset + yAxis.d2p(todayPnl) : null },
          { color: '#20c7c7', y: Number.isFinite(expiryPnl) ? yAxis._offset + yAxis.d2p(expiryPnl) : null },
        ],
        rows: [
          { color: '#d46adf', label: evaluationShortDate, value: signedMoney(todayPnl) },
          { color: '#20c7c7', label: horizonShortDate, value: signedMoney(expiryPnl) },
        ],
      })
    }
    const handlePointerLeave = () => setHover(null)
    const frameHeight = shellRef.current?.querySelector('.opt-risk-chart-frame')?.clientHeight || 0
    const chartHeight = isExpanded ? Math.max(260, frameHeight - 2) : 520
    // Keep the user's window while the trade is unchanged; a new or changed set
    // of slices only ever widens it so every slice line stays on screen.
    const modeledLow = evaluation[0].s
    const modeledHigh = evaluation[evaluation.length - 1].s
    const slicePrices = visibleSlices.map(slice => Number(slice.price))
    const slicesKey = slicePrices.map(price => price.toFixed(4)).join(',')
    const keptRange = viewRef.current.revision === strategyViewRevision ? viewRef.current.range : null
    const viewRange = !keptRange || slicesKey !== viewRef.current.slicesKey
      ? riskChartRangeWithPrices(keptRange || xRange, slicePrices, modeledLow, modeledHigh)
      : keptRange
    viewRef.current = { revision: strategyViewRevision, range: viewRange, slicesKey }
    const plotPromise = window.Plotly.react(chartElement, traces, {
      template: ct.template,
      paper_bgcolor: ct.surface,
      plot_bgcolor: ct.plot,
      font: { color: ct.font, family: 'Inter, system-ui, sans-serif' },
      margin: { l: 70, r: 25, t: 130, b: 55 },
      height: chartHeight,
      hovermode: 'x unified',
      hoverdistance: -1,
      spikedistance: -1,
      hoverlabel: {
        bgcolor: ct.surface,
        bordercolor: ct.grid,
        font: { color: ct.title, size: 12 },
        align: 'left',
      },
      legend: { orientation: 'h', x: 0, y: 1.34 },
      // From state: a hard-coded mode here reset a chosen Pan back to Zoom on
      // every repricing.
      dragmode: dragMode,
      uirevision: strategyViewRevision,
      xaxis: {
        title: 'Underlying price', gridcolor: ct.grid, tickprefix: '$', zerolinecolor: ct.zeroline,
        autorange: false,
        range: viewRange,
        showspikes: true,
        spikemode: 'across+toaxis',
        spikesnap: 'cursor',
        spikecolor: ct.zeroline,
        spikethickness: 1,
        spikedash: 'dot',
        uirevision: strategyViewRevision,
      },
      yaxis: {
        title: 'Profit / Loss', gridcolor: ct.grid, tickprefix: '$', zerolinecolor: ct.zeroline,
        autorange: false,
        fixedrange: true,
        range: fixedPnlRange,
        uirevision: `${strategyViewRevision}:${displayEvaluationDate}:${isExpanded ? 'expanded' : 'embedded'}`,
      },
      shapes,
      annotations,
    }, {
      responsive: true,
      displaylogo: false,
      scrollZoom: true,
      doubleClick: 'reset',
      // No shape is Plotly-editable: the grab strips in `.opt-risk-handles` move
      // the lines. Plotly's shapePosition edit mode would also capture the shaded
      // rectangle and block P/L hover events from reaching the traces beneath it.
      modeBarButtonsToRemove: ['lasso2d', 'select2d'],
    })
    Promise.resolve(plotPromise).then(async () => {
      if (!mounted) return
      const visibleRange = chartElement?._fullLayout?.yaxis?.range?.map(Number)
      const tolerance = Math.max((fixedPnlRange[1] - fixedPnlRange[0]) * 0.001, 0.01)
      if (visibleRange?.length === 2 && (
        Math.min(...visibleRange) > fixedPnlRange[0] + tolerance
        || Math.max(...visibleRange) < fixedPnlRange[1] - tolerance
      )) {
        await window.Plotly.relayout(chartElement, {
          'yaxis.autorange': false,
          'yaxis.range': fixedPnlRange,
        })
      }
      if (!mounted) return
      if (chartElement?.on) {
        chartElement.on('plotly_relayout', handleRelayout)
        // Panning redraws the axis without an afterplot, so the grab strips
        // follow the in-progress range to stay on their lines.
        chartElement.on('plotly_relayouting', syncAxisBox)
        chartElement.on('plotly_afterplot', handleAfterPlot)
      }
      chartElement?.addEventListener('mousemove', handlePointerMove)
      chartElement?.addEventListener('mouseleave', handlePointerLeave)
      syncAxisBox()
    })
    return () => {
      mounted = false
      if (chartElement?.removeListener) {
        chartElement.removeListener('plotly_relayout', handleRelayout)
        chartElement.removeListener('plotly_relayouting', syncAxisBox)
        chartElement.removeListener('plotly_afterplot', handleAfterPlot)
      }
      chartElement?.removeEventListener('mousemove', handlePointerMove)
      chartElement?.removeEventListener('mouseleave', handlePointerLeave)
      setHover(null)
    }
  }, [result, evaluationDate, isDark, isExpanded, strikeStructure, positionStrikes, priceSlices, dragMode])

  useEffect(() => () => {
    const chartElement = ref.current
    if (chartElement && window.Plotly) window.Plotly.purge(chartElement)
  }, [])

  const evaluationLabel = formatShortDate(result?.eval_date || evaluationDate)
  const horizonLabel = formatShortDate(result?.curves?.expiration_date || result?.analysis_horizon)

  return (
    <div ref={shellRef} className={`opt-risk-chart-shell${isExpanded ? ' is-expanded' : ''}`}>
      {controls}
      <div className="opt-risk-chart-tools" role="toolbar" aria-label="Risk graph view controls">
        <span className="opt-risk-chart-tool-group">
          <button type="button" className={dragMode === 'zoom' ? 'active' : ''} onClick={() => setDragMode('zoom')} aria-pressed={dragMode === 'zoom'} title="Drag over the plot to zoom the underlying-price axis">Zoom</button>
          <button type="button" className={dragMode === 'pan' ? 'active' : ''} onClick={() => setDragMode('pan')} aria-pressed={dragMode === 'pan'} title="Drag the plot left or right through the visible price range">Pan</button>
        </span>
        <span className="opt-risk-chart-tool-group">
          <button type="button" onClick={() => scaleView(0.75)} aria-label="Zoom risk graph in" title="Zoom in on the underlying-price axis">+</button>
          <button type="button" onClick={() => scaleView(1.35)} aria-label="Zoom risk graph out" title="Zoom out on the underlying-price axis">−</button>
          <button type="button" onClick={fitView} title="Restore the full modeled price and profit/loss range">Fit</button>
        </span>
        {onSetSlices && (
          <label className="opt-risk-chart-slice-control" title="Put the outer price slices this far below and above the current price and return the middle slice to the current price">
            <span>Set slices</span>
            {/* Shows the spacing the slices sit on. Once a slice is moved it reads
                "moved", so picking that same spacing again still resets them. */}
            <select
              className="opt-risk-chart-slice-menu"
              value={slicePreset != null ? String(slicePreset) : 'moved'}
              onChange={event => onSetSlices(Number(event.target.value))}
              aria-label="Set price slices"
            >
              {slicePreset == null && <option value="moved" disabled hidden>{sliceSpacing ? `±${sliceSpacing}% · moved` : 'Custom'}</option>}
              {PRICE_SLICE_PRESETS.map(percent => <option key={percent} value={percent}>±{percent}%</option>)}
            </select>
          </label>
        )}
        {probabilityControl}
        <span className="opt-risk-chart-mouse-hint">Drag a line to move it · drag elsewhere to {dragMode === 'zoom' ? 'zoom' : 'pan'} price · mouse wheel changes price scale</span>
        <button type="button" className="opt-risk-chart-expand" onClick={() => setIsExpanded(value => !value)} aria-pressed={isExpanded} title={isExpanded ? 'Return the graph to the page' : 'Expand the graph to the window'}>{isExpanded ? 'Contract' : 'Expand'}</button>
      </div>
      <div className="opt-risk-readout" aria-hidden="true">
        <span className="opt-risk-readout-price opt-risk-readout-current"><small>Current price · {result?.underlying || 'Underlying'}</small><strong>{fmt(result?.spot)}</strong></span>
        {hover && !dragging && <span className="opt-risk-readout-price opt-risk-readout-hover"><small>Cursor</small><strong>{hover.price}</strong></span>}
        {dragging && <span className="opt-risk-readout-price opt-risk-readout-hover"><small>{dragHandles.find(handle => handle.key === dragging.key)?.label || 'Moving'}</small><strong>{money(dragging.price, 2)}</strong></span>}
        <span className="opt-risk-readout-chip" style={{ borderColor: '#d46adf' }}>
          <span className="opt-risk-readout-swatch" style={{ background: '#d46adf' }} />
          <small style={{ color: '#d46adf' }}>{evaluationLabel}</small>
          <strong>{readoutRows ? readoutRows[0].value : '—'}</strong>
        </span>
        <span className="opt-risk-readout-chip" style={{ borderColor: '#20c7c7' }}>
          <span className="opt-risk-readout-swatch" style={{ background: '#20c7c7' }} />
          <small style={{ color: '#20c7c7' }}>{horizonLabel}</small>
          <strong>{readoutRows ? readoutRows[1].value : '—'}</strong>
        </span>
        {loading && <span className="opt-risk-readout-busy">Repricing…</span>}
        {!hover && !dragging && !loading && <span className="opt-risk-readout-hint">Move across the graph to read the price and P/L</span>}
      </div>
      <div className={`opt-risk-chart-frame is-${dragMode}${loading ? ' is-busy' : ''}`}>
        <div ref={ref} className="opt-risk-chart" role="img" aria-label="Interactive option strategy profit and loss graph. Drag or use the mouse wheel to adjust the underlying-price axis while the profit-and-loss height stays fixed, and drag probability or strike handles to adjust the strategy." />
        {hover && (
          <div className="opt-risk-crosshair" aria-hidden="true">
            <span className="opt-risk-crosshair-line" style={{ left: `${hover.x}px`, top: `${hover.top}px`, height: `${hover.bottom - hover.top}px` }} />
            {hover.markers.map((marker, index) => (
              Number.isFinite(marker.y) && marker.y >= hover.top && marker.y <= hover.bottom
                ? <span key={index} className="opt-risk-crosshair-dot" style={{ left: `${hover.x}px`, top: `${marker.y}px`, borderColor: marker.color }} />
                : null
            ))}
            <span className="opt-risk-price-tag" style={{ left: `${hover.tagX}px`, top: `${hover.bottom}px` }}>{hover.price}</span>
          </div>
        )}
        {axisBox && !!dragHandles.length && (
          <div className="opt-risk-handles">
            {dragHandles.map(handle => {
              const isDragging = dragging?.key === handle.key
              const pendingPrice = !isDragging && pendingDrop?.key === handle.key && pendingDrop.from === handle.value ? pendingDrop.price : null
              const price = isDragging ? dragging.price : pendingPrice ?? handle.value
              const x = priceToPixel(price)
              if (!Number.isFinite(x) || x < axisBox.left - 1 || x > axisBox.left + axisBox.width + 1) return null
              return (
                <span
                  key={handle.key}
                  role="slider"
                  tabIndex={0}
                  aria-label={`${handle.label}. Drag, or use the left and right arrow keys, to move it.`}
                  aria-valuenow={Math.round(price * 100) / 100}
                  aria-valuetext={money(price, 2)}
                  title={`${handle.label} · ${money(price, 2)} · drag to move`}
                  className={`opt-risk-handle is-${handle.kind}${isDragging ? ' is-dragging' : ''}${pendingPrice != null ? ' is-pending' : ''}`}
                  style={{ left: `${x}px`, top: `${axisBox.top}px`, height: `${axisBox.height}px`, '--handle-color': handle.color }}
                  onPointerDown={beginHandleDrag}
                  onPointerMove={continueHandleDrag}
                  onPointerUp={finishHandleDrag}
                  onPointerCancel={cancelHandleDrag}
                  onLostPointerCapture={cancelHandleDrag}
                  onKeyDown={event => nudgeHandle(event, handle)}
                >
                  {isDragging && <b className="opt-risk-handle-tag" style={{ top: `${axisBox.height}px` }}>{money(price, 2)}</b>}
                  {isDragging && dragReading && (() => {
                    const pnlOffset = value => (axisBox.pnlHigh - Number(value)) / (axisBox.pnlHigh - axisBox.pnlLow) * axisBox.height
                    const onPlot = offset => Number.isFinite(offset) && offset >= 0 && offset <= axisBox.height
                    const todayOffset = pnlOffset(dragReading.today)
                    const expiryOffset = pnlOffset(dragReading.expiry)
                    const flipped = x > axisBox.left + axisBox.width - 120
                    return <>
                      {onPlot(expiryOffset) && <i className="opt-risk-handle-dot" style={{ top: `${expiryOffset}px`, borderColor: '#20c7c7' }} />}
                      {onPlot(todayOffset) && <i className="opt-risk-handle-dot" style={{ top: `${todayOffset}px`, borderColor: '#d46adf' }} />}
                      {onPlot(todayOffset) && <b className={`opt-risk-handle-pnl${flipped ? ' is-flipped' : ''}`} style={{ top: `${Math.min(axisBox.height - 10, Math.max(10, todayOffset))}px` }}>{signedMoney(dragReading.today)}</b>}
                    </>
                  })()}
                </span>
              )
            })}
          </div>
        )}
      </div>
    </div>
  )
}

function spreadMoneynessLabelOffsets(rows, axisLow, axisHigh) {
  if (!rows.length || !(axisHigh > axisLow)) return []

  const plotHeight = 430
  const axisSpan = axisHigh - axisLow
  const desiredGap = axisSpan * (28 / plotHeight)
  const availableGap = rows.length > 1 ? axisSpan / (rows.length - 1) : desiredGap
  const minimumGap = Math.min(desiredGap, availableGap)
  const sorted = rows
    .map((row, index) => ({ index, strike: Number(row.value.strike) }))
    .sort((a, b) => a.strike - b.strike)
  const positions = sorted.map(item => item.strike)

  for (let index = 1; index < positions.length; index += 1) {
    positions[index] = Math.max(positions[index], positions[index - 1] + minimumGap)
  }

  if (positions.at(-1) > axisHigh) {
    positions[positions.length - 1] = axisHigh
    for (let index = positions.length - 2; index >= 0; index -= 1) {
      positions[index] = Math.min(positions[index], positions[index + 1] - minimumGap)
    }
  }

  if (positions[0] < axisLow) {
    positions[0] = axisLow
    for (let index = 1; index < positions.length; index += 1) {
      positions[index] = Math.max(positions[index], positions[index - 1] + minimumGap)
    }
  }

  const offsets = Array(rows.length).fill(0)
  sorted.forEach((item, sortedIndex) => {
    offsets[item.index] = -((positions[sortedIndex] - item.strike) / axisSpan) * plotHeight
  })
  return offsets
}

function BrokerMoneynessChart({ ticker, spot, legs, records, chartType }) {
  const ref = useRef(null)
  const { isDark } = useTheme()
  const moneynessRows = useMemo(() => legs.map(leg => ({ leg, value: optionMoneyness(leg, spot) })).filter(row => row.value), [legs, spot])

  useEffect(() => {
    if (!ref.current || !window.Plotly || !records?.length || !moneynessRows.length) return undefined
    const ct = chartTheme(isDark)
    const dates = records.map(row => row.date)
    const firstDate = dates[0]
    const lastDate = dates.at(-1)
    const statusColors = { ITM: '#35d07f', OTM: '#f0b429', ATM: '#7ecfff' }
    const priceTrace = chartType === 'line'
      ? {
          x: dates,
          y: records.map(row => row.close),
          type: 'scatter',
          mode: 'lines',
          name: `${ticker} close`,
          line: { color: '#2196F3', width: 2 },
          customdata: records.map(row => [row.open, row.high, row.low, row.close]),
          hovertemplate: '<b>%{x|%a %b %d, %Y}</b><br>Open %{customdata[0]:$,.2f}<br>High %{customdata[1]:$,.2f}<br>Low %{customdata[2]:$,.2f}<br>Close %{customdata[3]:$,.2f}<extra></extra>',
        }
      : {
          x: dates,
          open: records.map(row => row.open),
          high: records.map(row => row.high),
          low: records.map(row => row.low),
          close: records.map(row => row.close),
          type: 'candlestick',
          name: ticker,
          increasing: { line: { color: '#26A69A' } },
          decreasing: { line: { color: '#EF5350' } },
          hoverinfo: 'skip',
        }
    const ohlcHoverTrace = {
      x: dates,
      y: records.map(row => row.close),
      customdata: records.map(row => [row.open, row.high, row.low, row.close]),
      type: 'scatter',
      mode: 'markers',
      marker: { size: 0.1, color: 'rgba(0,0,0,0)' },
      showlegend: false,
      hovertemplate: '<b>%{x|%a %b %d, %Y}</b><br>Open %{customdata[0]:$,.2f}<br>High %{customdata[1]:$,.2f}<br>Low %{customdata[2]:$,.2f}<br>Close %{customdata[3]:$,.2f}<extra></extra>',
    }
    const strikeTraces = moneynessRows.map(({ leg, value }) => {
      const color = statusColors[value.status]
      const label = `${leg.side} ${leg.qty} ${value.optType} $${fmt(value.strike)} · ${fmt(value.percentDistance, 1)}% ${value.status}`
      return {
        x: [firstDate, lastDate],
        y: [value.strike, value.strike],
        type: 'scatter',
        mode: 'lines',
        name: label,
        line: { color, width: 2, dash: leg.side === 'SELL' ? 'dash' : 'dot' },
        hovertemplate: `<b>${label}</b><br>${money(value.dollarDistance)} ${value.relativePosition} ${ticker} current<br>Expires ${formatExpiration(leg.expiration)}<extra></extra>`,
      }
    })
    const currentTrace = {
      x: [firstDate, lastDate],
      y: [spot, spot],
      type: 'scatter',
      mode: 'lines',
      name: `${ticker} current ${money(spot)}`,
      line: { color: '#7ecfff', width: 2.5, dash: 'solid' },
      hovertemplate: `<b>${ticker} current</b><br>${money(spot)}<extra></extra>`,
    }
    const maTraces = smaOverlayTraces(records)
    const values = [
      ...records.flatMap(row => [Number(row.low), Number(row.high)]),
      ...maTraces.flatMap(trace => trace.y),
      ...moneynessRows.map(row => row.value.strike),
      Number(spot),
    ].filter(Number.isFinite)
    const yLow = Math.min(...values)
    const yHigh = Math.max(...values)
    const yPad = Math.max((yHigh - yLow) * 0.08, 1)
    const axisLow = yLow - yPad
    const axisHigh = yHigh + yPad
    const annotationOffsets = spreadMoneynessLabelOffsets(moneynessRows, axisLow, axisHigh)
    const annotations = moneynessRows.map(({ leg, value }, index) => {
      const color = statusColors[value.status]
      const verticalOffset = annotationOffsets[index]
      return {
        x: 1.01,
        xref: 'paper',
        y: value.strike,
        yref: 'y',
        text: `<b>${fmt(value.strike)} ${value.optType}</b> · ${fmt(value.percentDistance, 1)}% ${value.status}`,
        showarrow: Math.abs(verticalOffset) >= 1,
        ax: 0,
        ay: verticalOffset,
        arrowhead: 0,
        arrowsize: 0.5,
        arrowwidth: 1,
        arrowcolor: color,
        xanchor: 'left',
        yanchor: 'middle',
        bgcolor: ct.surface,
        bordercolor: color,
        borderwidth: 1,
        borderpad: 3,
        font: { color, size: 10 },
      }
    })
    const gapDays = dates.slice(1).map((value, index) => (new Date(value) - new Date(dates[index])) / 86400000).filter(Number.isFinite)
    const rangebreaks = gapDays.length && Math.min(...gapDays) < 4 ? [{ bounds: ['sat', 'mon'] }] : []
    const traces = [priceTrace, ...(chartType === 'candlestick' ? [ohlcHoverTrace] : []), ...maTraces, currentTrace, ...strikeTraces]
    window.Plotly.react(ref.current, traces, {
      template: ct.template,
      paper_bgcolor: ct.surface,
      plot_bgcolor: ct.plot,
      font: { color: ct.font, family: 'Inter, system-ui, sans-serif' },
      margin: { l: 70, r: 230, t: 55, b: 55 },
      height: 540,
      hovermode: 'closest',
      hoverlabel: { bgcolor: ct.surface, bordercolor: ct.grid, font: { color: ct.title, size: 12 }, align: 'left' },
      legend: { orientation: 'h', x: 0, y: 1.12, font: { size: 10 } },
      xaxis: {
        type: 'date',
        title: 'Date',
        rangeslider: { visible: false },
        rangebreaks,
        gridcolor: ct.grid,
        showspikes: true,
        spikemode: 'across',
        spikecolor: ct.zeroline,
        spikedash: 'dot',
      },
      yaxis: {
        title: `${ticker} price`,
        tickprefix: '$',
        range: [axisLow, axisHigh],
        gridcolor: ct.grid,
        zerolinecolor: ct.zeroline,
        showspikes: true,
        spikemode: 'across',
        spikecolor: ct.zeroline,
        spikedash: 'dot',
      },
      annotations,
      uirevision: `${ticker}-${chartType}`,
    }, { responsive: true, displaylogo: false, modeBarButtonsToRemove: ['lasso2d', 'select2d'] })
    const chartElement = ref.current
    return () => { if (chartElement) window.Plotly.purge(chartElement) }
  }, [ticker, spot, records, chartType, moneynessRows, isDark])

  return <div ref={ref} className="opt-broker-price-chart" role="img" aria-label={`${ticker} historical price chart with option strike and moneyness lines`} />
}

function QuoteMetric({ label, value, tone }) {
  return (
    <div className="opt-quote-metric">
      <span>{label}</span>
      <strong className={tone ? `opt-${tone}` : ''}>{value}</strong>
    </div>
  )
}

function SummaryMetric({ label, value, tone, helper }) {
  return (
    <div className="opt-summary-metric">
      <span>{label}</span>
      <strong className={tone ? `opt-${tone}` : ''}>{value}</strong>
      {helper && <small>{helper}</small>}
    </div>
  )
}

function ScannerProbabilityPanel({ probabilities, risk, tradeKind, tradeLabel }) {
  const combined = resolveStrategyLabProbabilities(probabilities, risk)
  const campaignSuccess = combined.success_mode === 'profit-or-untested'
  const coveredCall = isCoveredCallTrade(tradeKind) || isCoveredCallTrade(tradeLabel)
  const metrics = [
    ['Probability of success', combined.prob_success, 'positive', coveredCall
      ? 'Stock finishes above the credit breakeven (spot minus premium). A drop larger than the credit loses money even if the call expires worthless.'
      : campaignSuccess
        ? 'Position finishes profitable or remains untested above the upper long'
        : 'Complete position finishes with positive modeled P/L'],
    ['Probability of failure', combined.prob_failure, 'negative', coveredCall
      ? 'Stock drops more than the premium collected, so the covered call has negative modeled P/L'
      : campaignSuccess
        ? 'Position finishes in the downside loss region'
        : 'Complete position finishes at or below $0 modeled P/L'],
    ['Probability OTM', combined.prob_otm, '', coveredCall
      ? 'Short call expires worthless; shares are not called away. This is not the same event as P/L success.'
      : 'Reference option expires out of the money'],
    ['Probability ITM', combined.prob_itm, '', coveredCall
      ? 'Short call finishes in the money; shares are assigned at the strike'
      : 'Reference option expires in the money'],
    ['Probability of touch', combined.prob_touch, '', probabilities?.prob_touch_estimated ? 'Estimated as approximately 2 × probability ITM' : 'Modeled chance the reference strike is touched'],
    ['Put-side touch', combined.prob_touch_put, '', 'Modeled chance the put-side boundary is touched'],
    ['Call-side touch', combined.prob_touch_call, '', 'Modeled chance the call-side boundary is touched'],
    ['Chance of max profit', combined.prob_max_profit, 'positive', coveredCall
      ? 'Stock finishes at or above the short strike (assignment, capped gain)'
      : 'Modeled chance of reaching the expiration maximum'],
    ['Chance of max loss', combined.prob_max_loss, 'negative', 'Modeled chance of reaching the expiration maximum loss'],
  ].filter(([, value]) => value != null && Number.isFinite(Number(value)))
  const schedule = Array.isArray(probabilities?.probability_schedule)
    ? probabilities.probability_schedule
    : []
  const scenarios = probabilities?.price_scenarios
  if (!metrics.length && !schedule.length && !scenarios) return null
  return <section className="opt-scanner-probability-panel" aria-label="Scanner probability analysis">
    <div className="opt-scanner-probability-heading">
      <div><span>Position probability analysis</span><h3>Success, failure, moneyness and touch risk</h3></div>
      <small>Current position and reference cards use the active risk model; scanner entry snapshots remain below</small>
    </div>
    {!!metrics.length && <div className="opt-scanner-probability-grid">
      {metrics.map(([label, value, tone, helper]) => <article key={label}>
        <span>{label}</span>
        <strong className={tone ? `opt-${tone}` : ''}>{fmt(value, 1)}%</strong>
        <small>{helper}</small>
      </article>)}
    </div>}
    <OptionProbabilityCards
      schedule={schedule}
      capture={probabilities?.profit_capture}
      scenarios={scenarios}
      successHeadline={coveredCall
        ? 'The stock finishes above the covered-call breakeven (spot minus premium)'
        : 'The complete scanner trade has positive modeled P/L'}
      failureHeadline={coveredCall
        ? 'The stock drops more than the premium, even if the short call expires worthless'
        : 'The complete scanner trade has negative modeled P/L'}
      scheduleTitle="At every modeled management checkpoint"
    />
    <p>These are option-implied risk gauges based on the scanner’s entry assumptions and the active analysis date and volatility—not guarantees.</p>
  </section>
}

function ChainButton({ value, side, onClick, title }) {
  if (value == null) return <span>—</span>
  return <button type="button" className={`opt-chain-price opt-chain-${side.toLowerCase()}`} onClick={onClick} title={title}>{fmt(value)}</button>
}

function emptyCells(count, className) {
  return Array.from({ length: count }, (_, index) => <td key={index} className={className}>—</td>)
}

function formatChainValue(contract, columnId) {
  const value = contract?.[columnId]
  if (columnId === 'iv' || columnId === 'prob_otm') return percent(value)
  if (columnId === 'volume' || columnId === 'open_interest') return fmt(value, 0)
  if (columnId === 'gamma') return fmt(value, 4)
  if (['delta', 'theta', 'vega', 'rho'].includes(columnId)) return fmt(value, 3)
  return fmt(value)
}

function ChainCells({ contract, itm, onAdd, optType, columns }) {
  const className = itm ? `opt-itm opt-itm-${optType.toLowerCase()}` : ''
  if (!contract) return <>{emptyCells(columns.length, className)}</>
  return (
    <>
      {columns.map(column => (
        <td key={column.id} className={className} title={column.tip}>
          {column.id === 'bid'
            ? <ChainButton value={contract.bid} side="SELL" onClick={() => onAdd(contract, optType, 'SELL')} title={`Sell this ${optType.toLowerCase()} at the bid`} />
            : column.id === 'ask'
              ? <ChainButton value={contract.ask} side="BUY" onClick={() => onAdd(contract, optType, 'BUY')} title={`Buy this ${optType.toLowerCase()} at the ask`} />
              : formatChainValue(contract, column.id)}
        </td>
      ))}
    </>
  )
}

function OptionChainPicker({
  sectionRef,
  ticker,
  expirations,
  expandedExpiration,
  onToggleExpiration,
  chainTargetLeg,
  onCancelTarget,
  strikeRange,
  onStrikeRangeChange,
  visibleColumns,
  mirroredPutColumns,
  onSetColumnIds,
  chainLoading,
  chainRows,
  spot,
  onAdd,
  expirationBrowserRef,
  expandedChainWrapRef,
  riskMode = false,
  onClose,
}) {
  return (
    <section ref={sectionRef} className={`card opt-chain-card opt-simulated-trades${riskMode ? ' opt-risk-chain-picker' : ''}`}>
      <div className="opt-section-heading">
        <div>
          <span>{riskMode ? 'Add to risk graph' : 'Add simulated trades'}</span>
          <h2>{riskMode ? 'Choose any listed expiration, strike, bid or ask' : 'Choose any listed expiration and strike'}</h2>
          <small className="opt-risk-chain-caption">Every listed DTE and strike is available, from near-term weeklies through LEAPS and deep out-of-the-money contracts.</small>
        </div>
        <div className="opt-chain-controls">
          <label className="opt-chain-expiration-jump"><span>Expiration / DTE</span><select aria-label="Expiration / DTE" value={expandedExpiration || ''} onChange={event => { if (event.target.value && event.target.value !== expandedExpiration) onToggleExpiration(event.target.value) }}><option value="">Choose any listed expiration</option>{expirations.map(expiration => <option key={expiration} value={expiration}>{formatExpiration(expiration)} · {daysBetween(TODAY(), expiration)} DTE · {expirationSeriesLabel(expiration)}</option>)}</select></label>
          <label><span>Strike view</span><select value={strikeRange} onChange={event => onStrikeRangeChange(event.target.value)}><option value="all">All listed strikes</option><option value="10">ATM ±10%</option><option value="20">ATM ±20%</option><option value="40">ATM ±40%</option></select></label>
          <details className="opt-chain-column-picker">
            <summary>Columns <span>{visibleColumns.length}</span></summary>
            <div className="opt-chain-column-panel">
              <div className="opt-chain-column-presets">
                {Object.entries(CHAIN_COLUMN_PRESETS).map(([name, ids]) => <button key={name} type="button" onClick={() => onSetColumnIds(ids)}>{name}</button>)}
              </div>
              <div className="opt-chain-column-options">
                {CHAIN_COLUMNS.map(column => (
                  <label key={column.id} title={column.tip}>
                    <input type="checkbox" checked={visibleColumns.some(item => item.id === column.id)} onChange={() => onSetColumnIds(previous => {
                      if (previous.includes(column.id)) {
                        const next = previous.filter(value => value !== column.id)
                        return next.length ? next : previous
                      }
                      return [...previous, column.id]
                    })} />
                    <span><strong>{column.label}</strong><small>{column.name}</small></span>
                  </label>
                ))}
              </div>
              <small className="opt-chain-columns-saved">Selections save automatically on this device.</small>
            </div>
          </details>
          {onClose && <button type="button" className="btn btn-secondary opt-risk-chain-done" onClick={onClose}>Done — View risk graph</button>}
        </div>
      </div>
      {chainTargetLeg && <div className="opt-chain-target"><span>Replacing <strong>{chainTargetLeg.side} {chainTargetLeg.qty} {ticker} {formatExpiration(chainTargetLeg.expiration)} {fmt(chainTargetLeg.strike)} {chainTargetLeg.opt_type}</strong>. Click a bid or ask in the opened chain.</span><button type="button" onClick={onCancelTarget}>Cancel</button></div>}
      <div className="opt-expiration-browser" ref={expirationBrowserRef}>
        {expirations.map(expiration => {
          const expanded = expandedExpiration === expiration
          const dte = daysBetween(TODAY(), expiration)
          return <div key={expiration} className={`opt-expiration-series${expanded ? ' expanded' : ''}`}>
            <button type="button" className="opt-expiration-row" onClick={() => onToggleExpiration(expiration)} aria-expanded={expanded}>
              <span aria-hidden="true">{expanded ? '▾' : '›'}</span>
              <strong>{formatExpiration(expiration)}</strong>
              <small>{dte} DTE</small>
              <em>{expirationSeriesLabel(expiration)}</em>
            </button>
            {expanded && <div className="opt-expiration-chain">
              <div className="opt-chain-help"><span className="opt-buy-dot" /> Click an ask to buy <span className="opt-sell-dot" /> Click a bid to sell{riskMode ? ' · open another expiration to add another timeframe' : ''}</div>
              {chainLoading ? <div className="opt-loading-line"><span /> Loading {formatExpiration(expiration)} chain…</div> : <div className="opt-chain-wrap" ref={expandedChainWrapRef}>
                <table className="opt-chain-table">
                  <thead><tr><th colSpan={visibleColumns.length} className="opt-call-head">Calls</th><th className="opt-strike-head">Strike</th><th colSpan={visibleColumns.length} className="opt-put-head">Puts</th></tr><tr>{visibleColumns.map(column => <th key={`call-${column.id}`} title={column.tip}>{column.label}</th>)}<th className="opt-strike-head">Price</th>{mirroredPutColumns.map(column => <th key={`put-${column.id}`} title={column.tip}>{column.label}</th>)}</tr></thead>
                  <tbody>
                    {chainRows.map(row => <tr key={row.strike} className={Math.abs(row.strike - spot) === Math.min(...chainRows.map(item => Math.abs(item.strike - spot))) ? 'opt-atm-row' : ''}><ChainCells contract={row.call} itm={row.strike < spot} onAdd={onAdd} optType="CALL" columns={visibleColumns} /><td className="opt-strike-cell">{fmt(row.strike, row.strike >= 100 ? 0 : 1)}</td><ChainCells contract={row.put} itm={row.strike > spot} onAdd={onAdd} optType="PUT" columns={mirroredPutColumns} /></tr>)}
                    {!chainRows.length && !chainLoading && <tr><td colSpan={visibleColumns.length * 2 + 1} className="opt-empty-row">No option contracts are available in this range.</td></tr>}
                  </tbody>
                </table>
              </div>}
            </div>}
          </div>
        })}
        {!expirations.length && <div className="opt-empty-row">No expirations are available for {ticker}.</div>}
      </div>
    </section>
  )
}

export default function OptionTradingTools() {
  const navigate = useNavigate()
  const [workspace, setWorkspace] = useState('trades')
  const [tickerInput, setTickerInput] = useState('SPY')
  const [ticker, setTicker] = useState('SPY')
  const [marketRefresh, setMarketRefresh] = useState(0)
  const [quote, setQuote] = useState(null)
  const [expirations, setExpirations] = useState([])
  const [selectedExpiration, setSelectedExpiration] = useState('')
  const [chain, setChain] = useState(null)
  const [monthChains, setMonthChains] = useState({})
  const [chainTargetLegId, setChainTargetLegId] = useState(null)
  const [expandedTradeExpiration, setExpandedTradeExpiration] = useState('')
  const [showRiskChainPicker, setShowRiskChainPicker] = useState(false)
  const [marketLoading, setMarketLoading] = useState(false)
  const [chainLoading, setChainLoading] = useState(false)
  const [marketError, setMarketError] = useState('')
  const [strikeRange, setStrikeRange] = useState('all')
  const [chainColumnIds, setChainColumnIds] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(OPTION_CHAIN_COLUMN_PREF_KEY) || 'null')
      const validIds = new Set(CHAIN_COLUMNS.map(column => column.id))
      const selected = Array.isArray(saved) ? saved.filter(id => validIds.has(id)) : []
      return selected.length ? selected : DEFAULT_CHAIN_COLUMNS
    } catch {
      return DEFAULT_CHAIN_COLUMNS
    }
  })

  const [legs, setLegs] = useState([])
  const [strategyId, setStrategyId] = useState(null)
  const [strategyName, setStrategyName] = useState('Untitled strategy')
  const [notes, setNotes] = useState('')
  const [savedStrategies, setSavedStrategies] = useState([])
  const [saveStatus, setSaveStatus] = useState('')

  const [model, setModel] = useState('black-scholes')
  const [ratePct, setRatePct] = useState(3.75)
  const [evaluationDate, setEvaluationDate] = useState(TODAY)
  const [volatilitySurfaceShock, setVolatilitySurfaceShock] = useState(0)
  const [volatilitySkewPoints, setVolatilitySkewPoints] = useState(0)
  const [volatilityDynamics, setVolatilityDynamics] = useState(VOLATILITY_DYNAMICS.STICKY_STRIKE)
  const [volatilityTermShocks, setVolatilityTermShocks] = useState({})
  const [showProbabilityRange, setShowProbabilityRange] = useState(true)
  const [probabilityAnchorId, setProbabilityAnchorId] = useState('')
  // thinkorswim's probability range (the 1σ expected move) is the default;
  // Moneyness stays available for a band set around the reference strike.
  const [probabilityRangeMode, setProbabilityRangeMode] = useState('probability')
  const [probabilityMode, setProbabilityMode] = useState('ITM')
  const syncedProbabilityModeKey = useRef('')
  const [probabilityMassPct, setProbabilityMassPct] = useState(68.27)
  const [itmRangePct, setItmRangePct] = useState(10)
  const [otmRangePct, setOtmRangePct] = useState(10)
  const [priceRangePct, setPriceRangePct] = useState(35)
  const [dayStep, setDayStep] = useState(0)
  const [sliceOffsets, setSliceOffsets] = useState([-15, 0, 15])
  // The last Set slices spacing, so the menu can say "±10% · moved" after a drag.
  const [sliceSpacing, setSliceSpacing] = useState(15)
  const [risk, setRisk] = useState(null)
  const [riskLoading, setRiskLoading] = useState(false)
  const [riskError, setRiskError] = useState('')
  const riskRequestId = useRef(0)
  const chainCardRef = useRef(null)
  const riskControlsRef = useRef(null)
  const expirationBrowserRef = useRef(null)
  const expandedChainWrapRef = useRef(null)

  const [brokerImportText, setBrokerImportText] = useState('')
  const [brokerImportMode, setBrokerImportMode] = useState('covered-call-protection')
  const [brokerImportBusy, setBrokerImportBusy] = useState(false)
  const [brokerImportError, setBrokerImportError] = useState('')
  const [brokerImportSummary, setBrokerImportSummary] = useState('')
  const [brokerImportPreview, setBrokerImportPreview] = useState([])
  const [brokerChartPeriod, setBrokerChartPeriod] = useState('6mo')
  const [brokerChartType, setBrokerChartType] = useState('candlestick')
  const [brokerChartRecords, setBrokerChartRecords] = useState([])
  const [brokerChartLoading, setBrokerChartLoading] = useState(false)
  const [brokerChartError, setBrokerChartError] = useState('')
  const [brokerChartRefresh, setBrokerChartRefresh] = useState(0)

  const [scannerTrade, setScannerTrade] = useState(null)
  const scannerTradeUsesEstimatedPrices = scannerTrade?.legs?.some(
    leg => leg.quote_source && !['live_bid_ask', 'actual_fill', 'account_holding'].includes(leg.quote_source),
  )
  const [showRiskPriceChart, setShowRiskPriceChart] = useState(() => {
    try { return localStorage.getItem(RISK_PRICE_CHART_PREF_KEY) === 'on' } catch { return false }
  })

  const loadSavedStrategies = useCallback(() => {
    return fetchJson('/api/options/strategies')
      .then(setSavedStrategies)
      .catch(error => setSaveStatus(error.message))
  }, [])

  useEffect(() => { loadSavedStrategies() }, [loadSavedStrategies])
  const stagedScannerStrategy = useMemo(() => {
    if (!scannerTrade?.kind) return null
    const key = scannerTradeKey(scannerTrade.kind, ticker)
    return savedStrategies.find(strategy => strategy.scanner_key === key) || null
  }, [savedStrategies, scannerTrade?.kind, ticker])
  useEffect(() => {
    try { localStorage.setItem(OPTION_CHAIN_COLUMN_PREF_KEY, JSON.stringify(chainColumnIds)) } catch { /* optional preference */ }
  }, [chainColumnIds])

  const visibleChainColumns = useMemo(
    () => CHAIN_COLUMNS.filter(column => chainColumnIds.includes(column.id)),
    [chainColumnIds],
  )
  const mirroredPutColumns = useMemo(() => [...visibleChainColumns].reverse(), [visibleChainColumns])
  useEffect(() => {
    if (!ticker) return undefined
    let cancelled = false
    setMarketLoading(true)
    setMarketError('')
    setQuote(null)
    setExpirations([])
    setSelectedExpiration('')
    setChain(null)
    setMonthChains({})
    setChainTargetLegId(null)
    setExpandedTradeExpiration('')
    Promise.all([
      fetchJson(`/api/options/quote?ticker=${encodeURIComponent(ticker)}`),
      fetchJson(`/api/options/expirations?ticker=${encodeURIComponent(ticker)}`),
    ])
      .then(([quoteData, expirationData]) => {
        if (cancelled) return
        setQuote(quoteData)
        const values = expirationData.expirations || []
        setExpirations(values)
        const learningExpiration = values.find(expiration => daysBetween(TODAY(), expiration) >= 21)
          || values.find(expiration => expiration > TODAY())
          || values[0]
        setSelectedExpiration(learningExpiration || '')
      })
      .catch(error => { if (!cancelled) setMarketError(error.message) })
      .finally(() => { if (!cancelled) setMarketLoading(false) })
    return () => { cancelled = true }
  }, [ticker, marketRefresh])

  useEffect(() => {
    if (!ticker || !selectedExpiration) return undefined
    let cancelled = false
    setChainLoading(true)
    setMarketError('')
    fetchJson(`/api/options/chain?ticker=${encodeURIComponent(ticker)}&expiration=${encodeURIComponent(selectedExpiration)}`)
      .then(data => {
        if (cancelled) return
        setChain(data)
        setMonthChains(previous => ({ ...previous, [selectedExpiration]: data }))
      })
      .catch(error => { if (!cancelled) setMarketError(error.message) })
      .finally(() => { if (!cancelled) setChainLoading(false) })
    return () => { cancelled = true }
  }, [ticker, selectedExpiration, marketRefresh])

  // A scanner staged its example trade before navigating here. Load it as the
  // active position so the risk profile and the strike lines on the price chart
  // describe the exact trade the user clicked.
  useEffect(() => {
    const staged = takeScannerTrade()
    if (!staged) return
    setScannerTrade(staged)
    setTicker(staged.ticker)
    setTickerInput(staged.ticker)
    setLegs(staged.legs.map(leg => ({
      local_id: uniqueId(),
      included: true,
      side: leg.side,
      qty: Math.max(1, Number(leg.qty) || 1),
      opt_type: leg.opt_type,
      strike: Number(leg.strike) || 0,
      expiration: leg.expiration || '',
      entry_price: Number(leg.entry_price) || 0,
      iv: leg.opt_type === 'STOCK' ? null : Number(leg.iv) || 0.2,
      iv_adjustment: 0,
      delta: leg.delta ?? (leg.opt_type === 'STOCK' ? 1 : null),
    })))
    setStrategyId(null)
    setStrategyName(staged.name || `${staged.ticker} scanner trade`)
    setNotes(staged.entry_source === 'actual_fills'
      ? `Loaded from tracked trade ${staged.tracked_trade_id ? `#${staged.tracked_trade_id}` : ''} using actual opening fills.`
      : staged.source ? `Suggested by the ${staged.source}.` : '')
    setChainTargetLegId(null)
    setEvaluationDate(TODAY())
    setVolatilitySurfaceShock(0)
    setVolatilitySkewPoints(0)
    setVolatilityDynamics(VOLATILITY_DYNAMICS.STICKY_STRIKE)
    setVolatilityTermShocks({})
    setShowRiskPriceChart(true)
    setWorkspace('risk')
  }, [])

  const loadMonthChain = useCallback(async expiration => {
    if (!ticker || !expiration) return null
    if (monthChains[expiration]) return monthChains[expiration]
    const data = await fetchJson(`/api/options/chain?ticker=${encodeURIComponent(ticker)}&expiration=${encodeURIComponent(expiration)}`)
    setMonthChains(previous => ({ ...previous, [expiration]: data }))
    return data
  }, [ticker, monthChains])

  const chainRows = useMemo(() => {
    if (!chain) return []
    const byStrike = new Map()
    ;(chain.calls || []).forEach(call => byStrike.set(call.strike, { strike: call.strike, call, put: null }))
    ;(chain.puts || []).forEach(put => {
      const row = byStrike.get(put.strike) || { strike: put.strike, call: null, put: null }
      row.put = put
      byStrike.set(put.strike, row)
    })
    const rows = Array.from(byStrike.values()).sort((a, b) => a.strike - b.strike)
    if (strikeRange === 'all' || !chain.spot) return rows
    const band = Number(strikeRange) / 100
    return rows.filter(row => row.strike >= chain.spot * (1 - band) && row.strike <= chain.spot * (1 + band))
  }, [chain, strikeRange])

  useEffect(() => {
    if (!expandedTradeExpiration || chainLoading || !chainRows.length) return undefined

    const frameId = window.requestAnimationFrame(() => {
      const browser = expirationBrowserRef.current
      const chainWrap = expandedChainWrapRef.current
      if (!browser || !chainWrap) return

      // Changing the strike filter can add many rows above the browser's
      // current scroll anchor. Keep the expanded expiration fully visible.
      const expirationRow = chainWrap.closest('.opt-expiration-series')?.querySelector('.opt-expiration-row')
      if (expirationRow) {
        const browserRect = browser.getBoundingClientRect()
        const rowRect = expirationRow.getBoundingClientRect()
        browser.scrollTop += rowRect.top - browserRect.top
      }

      // A broad range should still open around the actionable part of the
      // chain rather than jumping to the lowest listed strike.
      const atmRow = chainWrap.querySelector('.opt-atm-row')
      if (atmRow) {
        const chainRect = chainWrap.getBoundingClientRect()
        const atmRect = atmRow.getBoundingClientRect()
        chainWrap.scrollTop += atmRect.top - chainRect.top - ((chainWrap.clientHeight - atmRect.height) / 2)
      } else {
        chainWrap.scrollTop = 0
      }
    })

    return () => window.cancelAnimationFrame(frameId)
  }, [chainLoading, chainRows.length, expandedTradeExpiration, strikeRange])

  const spot = Number(quote?.last || chain?.spot || 0)
  const activeLegs = useMemo(() => legs.filter(leg => (
    leg.included
    && Number(leg.qty) > 0
    && (isStockLeg(leg) || (leg.expiration && Number(leg.strike) > 0))
  )).sort(compareRiskLegs), [legs])
  const activeOptionLegs = useMemo(() => activeLegs.filter(leg => !isStockLeg(leg)), [activeLegs])
  const greekPositionLegs = useMemo(() => activeLegs.map(leg => ({
    id: leg.local_id,
    side: leg.side,
    qty: Math.max(1, Number(leg.qty) || 1),
    opt_type: leg.opt_type,
    strike: isStockLeg(leg) ? 0 : Number(leg.strike),
    expiration: isStockLeg(leg) ? '' : leg.expiration,
    entry_price: Number(leg.entry_price) || 0,
    iv: isStockLeg(leg) ? 0 : buildVolatilityScenarioLeg(leg, {
      spot,
      surfaceShockPct: volatilitySurfaceShock,
      skewPoints: volatilitySkewPoints,
      termShocks: volatilityTermShocks,
    }).modeledIv,
  })), [activeLegs, spot, volatilitySurfaceShock, volatilitySkewPoints, volatilityTermShocks])
  const greekPositionStrikeChoices = useMemo(() => Object.fromEntries(activeOptionLegs.map(leg => {
    const legChain = monthChains[leg.expiration]
      || (chain?.expiration === leg.expiration ? chain : null)
    const source = String(leg.opt_type).toUpperCase() === 'PUT' ? legChain?.puts : legChain?.calls
    const strikes = [...new Set((source || []).map(contract => Number(contract.strike)).filter(value => value > 0))]
      .sort((a, b) => a - b)
    return [leg.local_id, strikes]
  })), [activeOptionLegs, monthChains, chain])
  const chainTargetLeg = useMemo(() => legs.find(leg => leg.local_id === chainTargetLegId) || null, [legs, chainTargetLegId])
  const wantsPriceChart = workspace === 'moneyness' || (workspace === 'risk' && showRiskPriceChart)
  useEffect(() => {
    if (!wantsPriceChart || !ticker || !activeOptionLegs.length) return undefined
    const controller = new AbortController()
    setBrokerChartLoading(true)
    setBrokerChartError('')
    fetchJson(`/api/etf-screen/data?ticker=${encodeURIComponent(ticker)}&period=${encodeURIComponent(brokerChartPeriod)}&mode=ohlcv&interval=1d`, { signal: controller.signal })
      .then(data => setBrokerChartRecords(data.records || []))
      .catch(error => {
        if (error.name !== 'AbortError') {
          setBrokerChartError(error.message)
          setBrokerChartRecords([])
        }
      })
      .finally(() => { if (!controller.signal.aborted) setBrokerChartLoading(false) })
    return () => controller.abort()
  }, [wantsPriceChart, ticker, activeOptionLegs.length, brokerChartPeriod, brokerChartRefresh])
  useEffect(() => {
    try { localStorage.setItem(RISK_PRICE_CHART_PREF_KEY, showRiskPriceChart ? 'on' : 'off') } catch { /* optional preference */ }
  }, [showRiskPriceChart])
  useEffect(() => {
    const missingExpirations = [...new Set(activeOptionLegs.map(leg => leg.expiration).filter(expiration => expiration && !monthChains[expiration]))]
    missingExpirations.forEach(expiration => {
      loadMonthChain(expiration).catch(error => setMarketError(error.message))
    })
  }, [activeOptionLegs, monthChains, loadMonthChain])
  useEffect(() => {
    if (scannerTrade?.entry_source !== 'actual_fills') return
    setLegs(previous => hydrateTrackedTradeLegs(previous, monthChains))
  }, [scannerTrade?.entry_source, monthChains])
  const probabilityAnchor = useMemo(() => {
    const selected = activeOptionLegs.find(leg => leg.local_id === probabilityAnchorId)
    if (selected) return selected
    return [...activeOptionLegs].sort((a, b) => (
      Math.abs(Number(a.strike) - spot) - Math.abs(Number(b.strike) - spot)
      || compareRiskLegs(a, b)
    ))[0] || null
  }, [activeOptionLegs, probabilityAnchorId, spot])
  useEffect(() => {
    const key = probabilityAnchor?.local_id
    if (!key || !(spot > 0)) return
    if (syncedProbabilityModeKey.current === key) return
    const moneyness = optionMoneyness(probabilityAnchor, spot)
    if (moneyness?.status === 'OTM' || moneyness?.status === 'ITM') {
      setProbabilityMode(moneyness.status)
      syncedProbabilityModeKey.current = key
    }
  }, [probabilityAnchor, spot])
  const positionStrikes = useMemo(
    () => [...new Set(activeOptionLegs.map(leg => Number(leg.strike)).filter(Number.isFinite))].sort((a, b) => a - b),
    [activeOptionLegs],
  )
  const probabilityRange = useMemo(() => {
    const itmPct = Math.max(1, Number(itmRangePct) || 1)
    const otmPct = Math.max(1, Number(otmRangePct) || 1)
    const range = optionMoneynessRange(probabilityAnchor, itmPct, otmPct)
    if (!range) return null
    return {
      ...range,
      iv: buildVolatilityScenarioLeg(probabilityAnchor, {
        spot,
        surfaceShockPct: volatilitySurfaceShock,
        skewPoints: volatilitySkewPoints,
        termShocks: volatilityTermShocks,
      }).modeledIv,
      range_mode: probabilityRangeMode,
      probability_mode: probabilityMode,
      range_pct: Math.min(99.9, Math.max(1, Number(probabilityMassPct) || 68.27)),
    }
  }, [probabilityAnchor, itmRangePct, otmRangePct, spot, volatilitySurfaceShock, volatilitySkewPoints, volatilityTermShocks, probabilityRangeMode, probabilityMode, probabilityMassPct])
  const strikeStructure = useMemo(() => {
    const strikes = [...new Set(activeLegs.filter(leg => !isStockLeg(leg)).map(leg => Number(leg.strike)).filter(Number.isFinite))].sort((a, b) => a - b)
    if (strikes.length < 2) return null
    const low = strikes[0]
    const high = strikes.at(-1)
    return { low, high, center: (low + high) / 2 }
  }, [activeLegs])
  const activeExpirations = useMemo(
    () => [...new Set(activeLegs.filter(leg => !isStockLeg(leg)).map(leg => leg.expiration).filter(Boolean))].sort(),
    [activeLegs],
  )
  const openRiskChainPicker = () => {
    const preferredExpiration = activeExpirations.find(expiration => expirations.includes(expiration))
      || selectedExpiration
      || expirations[0]
      || ''
    setChainTargetLegId(null)
    if (preferredExpiration) {
      setSelectedExpiration(preferredExpiration)
      setExpandedTradeExpiration(preferredExpiration)
    }
    setStrikeRange('all')
    setShowRiskChainPicker(true)
    setTimeout(() => chainCardRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 0)
  }
  const closeRiskChainPicker = () => {
    setChainTargetLegId(null)
    setShowRiskChainPicker(false)
    setTimeout(() => riskControlsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 0)
  }
  const analysisHorizon = useMemo(() => {
    const earliest = activeExpirations[0] || selectedExpiration || TODAY()
    return earliest < TODAY() ? TODAY() : earliest
  }, [activeExpirations, selectedExpiration])
  // The probability band is the underlying's expected move, priced on the
  // horizon expiration's at-the-money IV with the same vol scenario applied.
  // The legs' chains are already loaded, so this costs no extra request.
  const bandIv = useMemo(() => {
    const horizonChain = monthChains[analysisHorizon] || (chain?.expiration === analysisHorizon ? chain : null)
    const atmIv = atmImpliedVolatility(horizonChain, spot)
    if (atmIv == null) return null
    return buildVolatilityScenarioLeg({ iv: atmIv, strike: spot, expiration: analysisHorizon }, {
      spot,
      surfaceShockPct: volatilitySurfaceShock,
      skewPoints: volatilitySkewPoints,
      termShocks: volatilityTermShocks,
    }).modeledIv
  }, [monthChains, chain, analysisHorizon, spot, volatilitySurfaceShock, volatilitySkewPoints, volatilityTermShocks])
  const hasMixedExpirations = activeExpirations.length > 1
  const evolutionDays = daysBetween(TODAY(), analysisHorizon)
  const evaluationOffset = Math.min(evolutionDays, daysBetween(TODAY(), evaluationDate))
  const volatilitySurfaceShockValue = clampVolatilitySurfaceShock(volatilitySurfaceShock)
  const volatilitySurfaceShockLabel = `${volatilitySurfaceShockValue > 0 ? '+' : ''}${volatilitySurfaceShockValue}%`
  const volatilitySkewPointsValue = clampVolatilitySkewPoints(volatilitySkewPoints)
  const volatilitySkewPointsLabel = `${volatilitySkewPointsValue > 0 ? '+' : ''}${volatilitySkewPointsValue.toFixed(1)} pts / 10% down`
  const volatilityScenario = useMemo(() => ({
    spot,
    surfaceShockPct: volatilitySurfaceShockValue,
    skewPoints: volatilitySkewPointsValue,
    termShocks: volatilityTermShocks,
  }), [spot, volatilitySurfaceShockValue, volatilitySkewPointsValue, volatilityTermShocks])
  const legVolatilityScenarios = useMemo(() => Object.fromEntries(activeOptionLegs.map(leg => [
    leg.local_id,
    buildVolatilityScenarioLeg(leg, volatilityScenario),
  ])), [activeOptionLegs, volatilityScenario])
  const modeledSkewByExpiration = useMemo(
    () => estimateVolatilitySkewByExpiration(activeOptionLegs, legVolatilityScenarios, spot),
    [activeOptionLegs, legVolatilityScenarios, spot],
  )

  useEffect(() => {
    if (evaluationDate > analysisHorizon) setEvaluationDate(analysisHorizon)
    else if (evaluationDate < TODAY()) setEvaluationDate(TODAY())
  }, [analysisHorizon, evaluationDate])

  const setBoundedEvaluationDate = value => {
    if (!value) return
    setEvaluationDate(value > analysisHorizon ? analysisHorizon : value < TODAY() ? TODAY() : value)
  }

  useEffect(() => {
    const requestId = ++riskRequestId.current
    if (!activeLegs.length || !spot) {
      setRisk(null)
      setRiskError('')
      setRiskLoading(false)
      return undefined
    }
    const controller = new AbortController()
    setRiskLoading(true)
    setRiskError('')
    const timer = setTimeout(() => {
      const range = Math.max(5, Number(priceRangePct) || 35) / 100
      const rangeDollars = spot * range
      const optionStrikes = activeLegs.filter(leg => !isStockLeg(leg)).map(leg => Number(leg.strike)).filter(value => Number.isFinite(value) && value > 0)
      const lowestStrike = optionStrikes.length ? Math.min(...optionStrikes) : spot
      const highestStrike = optionStrikes.length ? Math.max(...optionStrikes) : spot
      const scenarioLow = Math.max(0.01, Math.min(spot - rangeDollars, lowestStrike - rangeDollars))
      const scenarioHigh = Math.max(spot + rangeDollars, highestStrike + rangeDollars)
      fetchJson('/api/options/risk-graph', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        signal: controller.signal,
        body: JSON.stringify({
          underlying: ticker,
          model,
          rate: (Number(ratePct) || 0) / 100,
          div_yield: Number(quote?.div_yield || 0),
          spot_override: spot,
          eval_date: evaluationDate,
          day_step: Number(dayStep) || 0,
          price_range: { low: scenarioLow, high: scenarioHigh, steps: 241 },
          price_slices: sliceOffsets.map(offset => ({ s: spot * (1 + Number(offset) / 100) })),
          probability_range: showProbabilityRange && probabilityRange
            ? { enabled: true, ...probabilityRange, ...(bandIv ? { band_iv: bandIv } : {}) }
            : { enabled: false },
          probability_success_mode: scannerProbabilitySuccessMode(
            scannerTrade?.kind || scannerTrade?.label || scannerTrade?.name,
          ),
          vol_surface: {
            dynamics: volatilityDynamics,
            parallel_shock_pct: volatilitySurfaceShockValue,
            downside_skew_change_points: volatilitySkewPointsValue,
            term_shocks: Object.fromEntries(activeExpirations.map(expiration => [
              expiration,
              clampVolatilityTermPoints(volatilityTermShocks[expiration]),
            ])),
          },
          legs: activeLegs.map(leg => ({
            side: leg.side,
            qty: Math.max(1, Number(leg.qty) || 1),
            opt_type: leg.opt_type,
            strike: isStockLeg(leg) ? 0 : Number(leg.strike),
            expiration: isStockLeg(leg) ? '' : leg.expiration,
            entry_price: Number(leg.entry_price) || 0,
            iv: isStockLeg(leg) ? 0 : legVolatilityScenarios[leg.local_id]?.modeledIv,
            market_iv: isStockLeg(leg) ? 0 : Number(leg.iv) || 0.2,
            adjusted_iv: isStockLeg(leg) ? 0 : legVolatilityScenarios[leg.local_id]?.adjustedIv,
            vol_dynamics: volatilityDynamics,
            iv_reference_spot: spot,
            vol_skew_points_per_10pct: isStockLeg(leg) ? 0 : modeledSkewByExpiration[leg.expiration] || 0,
            parallel_change_points: isStockLeg(leg) ? 0 : legVolatilityScenarios[leg.local_id]?.parallelChangePoints,
            skew_change_points: isStockLeg(leg) ? 0 : legVolatilityScenarios[leg.local_id]?.skewContributionPoints,
            term_change_points: isStockLeg(leg) ? 0 : legVolatilityScenarios[leg.local_id]?.termContributionPoints,
          })),
        }),
        })
        .then(data => {
          if (activeLegs.some(isStockLeg) && !data.supported_leg_types?.includes('stock')) {
            throw new Error('The running risk engine does not support stock legs yet. Restart the backend, then analyze the position again.')
          }
          if (requestId === riskRequestId.current) setRisk(data)
        })
        .catch(error => {
          if (error.name !== 'AbortError' && requestId === riskRequestId.current) setRiskError(error.message)
        })
        .finally(() => {
          if (requestId === riskRequestId.current) setRiskLoading(false)
        })
    }, 300)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [activeLegs, activeExpirations, spot, ticker, model, ratePct, quote?.div_yield, evaluationDate, priceRangePct, dayStep, sliceOffsets, volatilityDynamics, volatilitySurfaceShockValue, volatilitySkewPointsValue, volatilityTermShocks, legVolatilityScenarios, modeledSkewByExpiration, showProbabilityRange, probabilityRange, bandIv, scannerTrade?.kind])

  const submitTicker = event => {
    event.preventDefault()
    const next = tickerInput.trim().toUpperCase()
    if (!next) return
    if (next === ticker) setMarketRefresh(value => value + 1)
    else setTicker(next)
  }

  const makeLeg = useCallback((contract, optType, side, qty = 1) => ({
    local_id: uniqueId(),
    included: true,
    side,
    qty,
    opt_type: optType,
    strike: Number(contract?.strike || spot || 0),
    expiration: selectedExpiration,
    entry_price: contractEntryPrice(contract, side),
    iv: Number(contract?.iv || 0.2),
    iv_adjustment: 0,
    delta: contract?.delta ?? null,
  }), [selectedExpiration, spot])

  const addLeg = useCallback((contract, optType, side) => {
    const replacingTarget = Boolean(chainTargetLegId && legs.some(leg => leg.local_id === chainTargetLegId))
    setLegs(previous => {
      if (!chainTargetLegId || !previous.some(leg => leg.local_id === chainTargetLegId)) {
        return [...previous, makeLeg(contract, optType, side)]
      }
      return previous.map(leg => leg.local_id === chainTargetLegId ? {
        ...makeLeg(contract, optType, side, leg.qty),
        local_id: leg.local_id,
        included: leg.included,
        iv_adjustment: leg.iv_adjustment ?? 0,
      } : leg)
    })
    setChainTargetLegId(null)
    if (replacingTarget) setWorkspace('risk')
  }, [chainTargetLegId, legs, makeLeg])

  const makeStockLeg = useCallback((side = 'BUY', qty = 100, basis = spot) => ({
    local_id: uniqueId(),
    included: true,
    side,
    qty,
    opt_type: 'STOCK',
    strike: 0,
    expiration: '',
    entry_price: Number(basis) || 0,
    iv: null,
    iv_adjustment: 0,
    delta: 1,
  }), [spot])

  const addStockLeg = useCallback(() => {
    setLegs(previous => [...previous, makeStockLeg()])
  }, [makeStockLeg])

  const updateLeg = (id, field, value) => setLegs(previous => previous.map(leg => leg.local_id === id ? { ...leg, [field]: value } : leg))
  const setLegIncluded = (id, included) => updateLeg(id, 'included', included)
  const removeLeg = id => {
    setLegs(previous => previous.filter(leg => leg.local_id !== id))
    if (chainTargetLegId === id) setChainTargetLegId(null)
  }

  const toggleTradeExpiration = expiration => {
    if (expandedTradeExpiration === expiration) {
      setExpandedTradeExpiration('')
      return
    }
    setExpandedTradeExpiration(expiration)
    setSelectedExpiration(expiration)
  }
  const optionContracts = (expiration, optType, chainData = monthChains[expiration]) => (
    [...(String(optType).toUpperCase() === 'PUT' ? chainData?.puts || [] : chainData?.calls || [])]
      .sort((a, b) => Number(a.strike) - Number(b.strike))
  )
  const applyContractToLeg = (id, contract, patch = {}) => {
    if (!contract) return
    setLegs(previous => previous.map(leg => {
      if (leg.local_id !== id) return leg
      const side = patch.side || leg.side
      return {
        ...leg,
        ...patch,
        side,
        strike: Number(contract.strike),
        entry_price: contractEntryPrice(contract, side, leg.entry_price),
        iv: Number(contract.iv || leg.iv || 0.2),
        delta: contract.delta ?? leg.delta ?? null,
      }
    }))
  }
  const changeLegStrike = (leg, strikeValue) => {
    const contract = optionContracts(leg.expiration, leg.opt_type).find(item => Number(item.strike) === Number(strikeValue))
    if (contract) applyContractToLeg(leg.local_id, contract)
    else updateLeg(leg.local_id, 'strike', strikeValue)
  }
  const changeLegSide = (leg, side) => {
    const contract = optionContracts(leg.expiration, leg.opt_type).find(item => Number(item.strike) === Number(leg.strike))
    if (contract) applyContractToLeg(leg.local_id, contract, { side })
    else updateLeg(leg.local_id, 'side', side)
  }
  const changeLegExpiration = async (leg, expiration) => {
    updateLeg(leg.local_id, 'expiration', expiration)
    try {
      const monthChain = await loadMonthChain(expiration)
      const contracts = optionContracts(expiration, leg.opt_type, monthChain)
      if (!contracts.length) return
      const nearest = contracts.reduce((best, contract) => (
        Math.abs(Number(contract.strike) - Number(leg.strike)) < Math.abs(Number(best.strike) - Number(leg.strike)) ? contract : best
      ), contracts[0])
      applyContractToLeg(leg.local_id, nearest, { expiration })
    } catch (error) {
      setMarketError(error.message)
    }
  }
  const changeLegType = async (leg, optType) => {
    if (optType === 'STOCK') {
      setLegs(previous => previous.map(item => item.local_id === leg.local_id ? {
        ...item, opt_type: 'STOCK', strike: 0, expiration: '', entry_price: spot, iv: null, delta: 1,
      } : item))
      return
    }
    const expiration = leg.expiration || selectedExpiration
    updateLeg(leg.local_id, 'opt_type', optType)
    try {
      const monthChain = await loadMonthChain(expiration)
      const contracts = optionContracts(expiration, optType, monthChain)
      if (!contracts.length) return
      const target = Number(leg.strike) || spot
      const nearest = contracts.reduce((best, contract) => (
        Math.abs(Number(contract.strike) - target) < Math.abs(Number(best.strike) - target) ? contract : best
      ), contracts[0])
      applyContractToLeg(leg.local_id, nearest, { opt_type: optType, expiration })
    } catch (error) {
      setMarketError(error.message)
    }
  }
  const openLegChain = leg => {
    if (!leg.expiration) return
    setSelectedExpiration(leg.expiration)
    setExpandedTradeExpiration(leg.expiration)
    setStrikeRange('all')
    setChainTargetLegId(leg.local_id)
    if (workspace === 'risk') setShowRiskChainPicker(true)
    else setWorkspace('trades')
    setTimeout(() => chainCardRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 0)
  }
  const resizeLegStructure = useCallback((edge, proposedStrike) => {
    setLegs(previous => resizeOptionStructure(previous, { edge, proposedStrike, chain, selectedExpiration }))
  }, [chain, selectedExpiration])

  const adjustProbabilityBoundary = useCallback((edge, proposedPrice) => {
    const anchorStrike = Number(probabilityAnchor?.strike)
    if (!anchorStrike || !Number.isFinite(proposedPrice)) return
    if (probabilityRangeMode === 'probability') {
      const probability = risk?.probability_range
      // The backend's own band parameters: time from the analysis date (not
      // today) to expiration, and the band's at-the-money IV.
      const horizonYears = probability?.years != null
        ? Number(probability.years)
        : daysBetween(TODAY(), probability?.date) / 365
      const sigma = Number(probability?.iv)
      const rate = probability?.rate != null ? Number(probability.rate) : (Number(ratePct) || 0) / 100
      const dividendYield = probability?.dividend_yield != null ? Number(probability.dividend_yield) : Number(quote?.div_yield || 0)
      if (!spot || !horizonYears || !sigma || proposedPrice <= 0) return
      const drift = Math.log(spot) + (rate - dividendYield - 0.5 * sigma * sigma) * horizonYears
      const z = (Math.log(proposedPrice) - drift) / (sigma * Math.sqrt(horizonYears))
      const cumulative = standardNormalCdf(z)
      const nextRange = edge === 'low' ? 1 - 2 * cumulative : 2 * cumulative - 1
      setProbabilityMassPct(Math.round(Math.min(99.9, Math.max(1, nextRange * 100)) * 100) / 100)
      return
    }
    const isCall = String(probabilityAnchor.opt_type).toUpperCase() === 'CALL'
    const fromPrice = moneynessPercentFromPrice(probabilityAnchor, proposedPrice)
    if (!fromPrice) return
    const isOtmHandle = (edge === 'low' && isCall) || (edge === 'high' && !isCall)
    const expectedEdge = isOtmHandle ? 'otm' : 'itm'
    const nextPercent = fromPrice.edge === expectedEdge
      ? Math.max(1, Math.round(fromPrice.percent * 10) / 10)
      : 1
    if (isOtmHandle) setOtmRangePct(nextPercent)
    else setItmRangePct(nextPercent)
  }, [probabilityAnchor, probabilityRangeMode, risk, spot, ratePct, quote?.div_yield])

  // Slices stay % offsets from the underlying, so 0% is always the current price.
  const sliceLines = useMemo(() => (spot > 0 ? sliceOffsets
    .map((offset, index) => ({ index, offset: Number(offset), price: spot * (1 + Number(offset) / 100) }))
    .filter(slice => Number.isFinite(slice.price) && slice.price > 0) : []), [sliceOffsets, spot])

  const moveSlice = useCallback((index, price) => {
    const offset = priceSliceOffsetFromPrice(price, spot)
    if (offset == null) return
    setSliceOffsets(values => values.map((value, current) => current === index ? offset : value))
  }, [spot])

  const setSlicePreset = useCallback(percent => {
    const offsets = priceSlicePresetOffsets(percent)
    if (!offsets) return
    setSliceOffsets(offsets)
    setSliceSpacing(offsets[2])
  }, [])

  const changeSliceOffset = (index, value) => {
    const next = sliceOffsets.map((current, position) => position === index ? value : current)
    setSliceOffsets(next)
    const matched = matchingSlicePreset(next)
    if (matched) setSliceSpacing(matched)
  }
  const slicePreset = matchingSlicePreset(sliceOffsets)

  // thinkorswim's Prob range: 1σ/2σ/3σ expected-move bands. The menu shows
  // what is on the chart, including a custom % or the Moneyness band.
  const sigmaPreset = matchingSigmaPreset(probabilityMassPct)
  const probabilityMenuValue = !showProbabilityRange
    ? 'off'
    : probabilityRangeMode !== 'probability' ? 'moneyness' : sigmaPreset != null ? String(sigmaPreset) : 'custom'
  const chooseProbabilityRange = value => {
    if (value === 'off') {
      setShowProbabilityRange(false)
      return
    }
    const preset = PROBABILITY_SIGMA_PRESETS.find(item => String(item.sigma) === value)
    if (!preset) return
    setShowProbabilityRange(true)
    setProbabilityRangeMode('probability')
    setProbabilityMassPct(preset.pct)
  }
  const probabilityRangeMenu = activeOptionLegs.length ? (
    <label className="opt-risk-chart-slice-control" title="Shade the range the underlying is expected to finish inside by expiration: 1σ holds 68.27% of outcomes, 2σ 95.45%, 3σ 99.73%. It narrows as the analysis date moves toward expiration.">
      <span>Prob range</span>
      <select className="opt-risk-chart-slice-menu" value={probabilityMenuValue} onChange={event => chooseProbabilityRange(event.target.value)} aria-label="Probability range">
        {probabilityMenuValue === 'moneyness' && <option value="moneyness" disabled hidden>Moneyness</option>}
        {probabilityMenuValue === 'custom' && <option value="custom" disabled hidden>{fmt(probabilityMassPct, 2)}%</option>}
        {PROBABILITY_SIGMA_PRESETS.map(preset => <option key={preset.sigma} value={String(preset.sigma)}>{preset.sigma}σ · {preset.pct}%</option>)}
        <option value="off">Off</option>
      </select>
    </label>
  ) : null

  const resetVolatilityScenario = useCallback(() => {
    setVolatilitySurfaceShock(0)
    setVolatilitySkewPoints(0)
    setVolatilityDynamics(VOLATILITY_DYNAMICS.STICKY_STRIKE)
    setVolatilityTermShocks({})
  }, [])

  const applyCrashVolatilityPreset = useCallback(() => {
    setVolatilitySurfaceShock(CRASH_VOLATILITY_PRESET.surfaceShockPct)
    setVolatilitySkewPoints(CRASH_VOLATILITY_PRESET.skewPoints)
    setVolatilityDynamics(CRASH_VOLATILITY_PRESET.dynamics)
    setVolatilityTermShocks({})
  }, [])

  const setAnalysisIvPct = value => {
    if (!probabilityAnchor) return
    const desiredIvPct = Math.max(0.01, Number(value) || 0.01)
    const anchorAtFlatParallel = buildVolatilityScenarioLeg(probabilityAnchor, {
      ...volatilityScenario,
      surfaceShockPct: 0,
    })
    const nonParallelPoints = anchorAtFlatParallel.skewContributionPoints + anchorAtFlatParallel.termContributionPoints
    const parallelTargetPct = Math.max(0.01, desiredIvPct - nonParallelPoints)
    const surfaceShock = ((parallelTargetPct / (anchorAtFlatParallel.adjustedIv * 100)) - 1) * 100
    setVolatilitySurfaceShock(
      Math.round(clampVolatilitySurfaceShock(surfaceShock) * 100) / 100,
    )
  }

  const nearestContract = useCallback((type, target, offset = 0) => {
    const contracts = [...(type === 'CALL' ? chain?.calls || [] : chain?.puts || [])].sort((a, b) => a.strike - b.strike)
    if (!contracts.length) return null
    let index = contracts.reduce((best, contract, current) => Math.abs(contract.strike - target) < Math.abs(contracts[best].strike - target) ? current : best, 0)
    index = Math.max(0, Math.min(contracts.length - 1, index + offset))
    return contracts[index]
  }, [chain])

  const applyTemplate = type => {
    if (!chain || !spot) return
    const atmCall = nearestContract('CALL', spot)
    const atmPut = nearestContract('PUT', spot)
    let next = []
    let name = strategyName
    if (type === 'long-call' && atmCall) {
      next = [makeLeg(atmCall, 'CALL', 'BUY')]
      name = `${ticker} long call`
    } else if (type === 'bull-call' && atmCall) {
      const shortCall = nearestContract('CALL', atmCall.strike, 2)
      next = [makeLeg(atmCall, 'CALL', 'BUY'), makeLeg(shortCall, 'CALL', 'SELL')]
      name = `${ticker} bull call spread`
    } else if (type === 'bear-put' && atmPut) {
      const shortPut = nearestContract('PUT', atmPut.strike, -2)
      next = [makeLeg(atmPut, 'PUT', 'BUY'), makeLeg(shortPut, 'PUT', 'SELL')]
      name = `${ticker} bear put spread`
    } else if (type === 'straddle' && atmCall && atmPut) {
      next = [makeLeg(atmCall, 'CALL', 'BUY'), makeLeg(atmPut, 'PUT', 'BUY')]
      name = `${ticker} long straddle`
    } else if (type === 'bull-put-credit' && atmPut) {
      const shortPut = nearestContract('PUT', spot, -2)
      const longPut = nearestContract('PUT', spot, -4)
      next = [makeLeg(longPut, 'PUT', 'BUY'), makeLeg(shortPut, 'PUT', 'SELL')]
      name = `${ticker} bull put credit spread`
    } else if (type === 'bear-call-credit' && atmCall) {
      const shortCall = nearestContract('CALL', spot, 2)
      const longCall = nearestContract('CALL', spot, 4)
      next = [makeLeg(shortCall, 'CALL', 'SELL'), makeLeg(longCall, 'CALL', 'BUY')]
      name = `${ticker} bear call credit spread`
    } else if (type === 'iron-condor' && atmCall && atmPut) {
      const shortPut = nearestContract('PUT', spot, -2)
      const longPut = nearestContract('PUT', spot, -4)
      const shortCall = nearestContract('CALL', spot, 2)
      const longCall = nearestContract('CALL', spot, 4)
      next = [
        makeLeg(longPut, 'PUT', 'BUY'), makeLeg(shortPut, 'PUT', 'SELL'),
        makeLeg(shortCall, 'CALL', 'SELL'), makeLeg(longCall, 'CALL', 'BUY'),
      ]
      name = `${ticker} iron condor`
    } else if (type === 'covered-call' && atmCall) {
      const shortCall = nearestContract('CALL', spot, 2) || atmCall
      next = [makeStockLeg('BUY', 100), makeLeg(shortCall, 'CALL', 'SELL')]
      name = `${ticker} covered call`
    } else if (type === 'cash-secured-put' && atmPut) {
      const shortPut = nearestContract('PUT', spot, -2) || atmPut
      next = [makeLeg(shortPut, 'PUT', 'SELL')]
      name = `${ticker} cash-secured put`
    } else if (type === 'protective-put' && atmPut) {
      const longPut = nearestContract('PUT', spot, -2) || atmPut
      next = [makeStockLeg('BUY', 100), makeLeg(longPut, 'PUT', 'BUY')]
      name = `${ticker} protective put`
    } else if (type === 'collar' && atmPut && atmCall) {
      const longPut = nearestContract('PUT', spot, -2) || atmPut
      const shortCall = nearestContract('CALL', spot, 2) || atmCall
      next = [makeStockLeg('BUY', 100), makeLeg(longPut, 'PUT', 'BUY'), makeLeg(shortCall, 'CALL', 'SELL')]
      name = `${ticker} collar`
    } else if (type === 'iron-butterfly' && atmCall && atmPut) {
      const wingCall = nearestContract('CALL', spot, 4)
      const wingPut = nearestContract('PUT', spot, -4)
      next = [
        makeLeg(wingPut, 'PUT', 'BUY'), makeLeg(atmPut, 'PUT', 'SELL'),
        makeLeg(atmCall, 'CALL', 'SELL'), makeLeg(wingCall, 'CALL', 'BUY'),
      ]
      name = `${ticker} iron butterfly`
    } else if (type === 'long-strangle' && atmCall && atmPut) {
      const otmCall = nearestContract('CALL', spot, 3)
      const otmPut = nearestContract('PUT', spot, -3)
      next = [makeLeg(otmPut, 'PUT', 'BUY'), makeLeg(otmCall, 'CALL', 'BUY')]
      name = `${ticker} long strangle`
    } else if (type === 'short-straddle' && atmCall && atmPut) {
      next = [makeLeg(atmPut, 'PUT', 'SELL'), makeLeg(atmCall, 'CALL', 'SELL')]
      name = `${ticker} short straddle`
    } else if (type === 'short-strangle' && atmCall && atmPut) {
      const otmCall = nearestContract('CALL', spot, 3)
      const otmPut = nearestContract('PUT', spot, -3)
      next = [makeLeg(otmPut, 'PUT', 'SELL'), makeLeg(otmCall, 'CALL', 'SELL')]
      name = `${ticker} short strangle`
    }
    setLegs(next.filter(Boolean))
    setStrategyName(name)
    setStrategyId(null)
    setChainTargetLegId(null)
    setShowRiskChainPicker(false)
    resetVolatilityScenario()
    setWorkspace('risk')
  }

  const importBrokerTrades = useCallback(async (destination = 'risk') => {
    const targetWorkspace = destination === 'moneyness' ? 'moneyness' : 'risk'
    const lines = brokerImportText.split(/\r?\n/).map(line => line.trim()).filter(Boolean)
    if (!lines.length) {
      setBrokerImportError('Enter at least one broker option line.')
      return
    }
    const defaultSide = brokerImportMode === 'buy' ? 'BUY' : 'SELL'
    const parsedLines = lines.map(line => ({ line, parsed: parseBrokerOptionDescriptor(line, defaultSide) }))
    const unparsed = parsedLines.filter(item => !item.parsed)
    const parsed = assignBrokerImportSides(
      parsedLines.filter(item => item.parsed).map(item => item.parsed),
      brokerImportMode,
    )
    if (!parsed.length) {
      setBrokerImportError('Could not read any lines. Example: SPX US 08/21/26 C7645')
      setBrokerImportSummary('')
      setBrokerImportPreview([])
      return
    }
    const mapped = parsed.map(leg => {
      const proxy = mapBrokerOptionUnderlying(leg.underlying)
      return {
        leg,
        proxyTicker: proxy.ticker,
        divisor: proxy.divisor,
        scaledStrike: leg.strike / proxy.divisor,
        mappedFrom: proxy.divisor !== 1 || proxy.ticker !== leg.underlying ? leg.underlying : null,
      }
    })
    const proxyTicker = mapped[0].proxyTicker
    const usable = mapped.filter(item => item.proxyTicker === proxyTicker)
    const skipped = mapped.filter(item => item.proxyTicker !== proxyTicker)
    setBrokerImportBusy(true)
    setBrokerImportError('')
    try {
      const expirationData = await fetchJson(`/api/options/expirations?ticker=${encodeURIComponent(proxyTicker)}`)
      const available = expirationData.expirations || []
      if (!available.length) throw new Error(`No option expirations are available for ${proxyTicker}.`)
      const dayGap = (a, b) => Math.abs((new Date(`${a}T00:00:00`) - new Date(`${b}T00:00:00`)) / 86400000)
      const snapExpiration = target => available.reduce(
        (best, expiration) => (dayGap(target, expiration) < dayGap(target, best) ? expiration : best),
        available[0],
      )
      const neededExpirations = [...new Set(usable.map(item => snapExpiration(item.leg.expiration)))]
      const chains = {}
      for (const expiration of neededExpirations) {
        chains[expiration] = await fetchJson(`/api/options/chain?ticker=${encodeURIComponent(proxyTicker)}&expiration=${encodeURIComponent(expiration)}`)
      }
      const preview = []
      const builtOptionLegs = usable.map(item => {
        const expiration = snapExpiration(item.leg.expiration)
        const chainData = chains[expiration]
        const contracts = (item.leg.optType === 'PUT' ? chainData?.puts : chainData?.calls) || []
        const nearest = contracts.length
          ? contracts.reduce((best, contract) => (
              Math.abs(Number(contract.strike) - item.scaledStrike) < Math.abs(Number(best.strike) - item.scaledStrike) ? contract : best
            ), contracts[0])
          : null
        const strike = nearest ? Number(nearest.strike) : item.scaledStrike
        preview.push({
          source: `${item.mappedFrom ? `${item.leg.underlying}→${proxyTicker}` : proxyTicker} ${item.leg.optType === 'PUT' ? 'P' : 'C'}${fmt(item.leg.strike, item.leg.strike >= 100 ? 0 : 2)}`,
          proxy: `${item.leg.side} ${item.leg.qty} ${proxyTicker} ${formatExpiration(expiration)} ${fmt(strike)} ${item.leg.optType}`,
        })
        return {
          local_id: uniqueId(),
          included: true,
          side: item.leg.side,
          qty: item.leg.qty,
          opt_type: item.leg.optType,
          strike,
          expiration,
          entry_price: nearest ? contractEntryPrice(nearest, item.leg.side) : 0,
          iv: Number(nearest?.iv || 0.2),
          iv_adjustment: 0,
          delta: nearest?.delta ?? null,
        }
      })
      const coveringShares = ['covered-call', 'covered-call-protection'].includes(brokerImportMode)
        ? builtOptionLegs.reduce((total, leg) => (
            leg.side === 'SELL' && leg.opt_type === 'CALL'
              ? total + Math.max(1, Number(leg.qty) || 1) * 100
              : total
          ), 0)
        : 0
      const proxySpot = Object.values(chains).map(chainItem => Number(chainItem?.spot)).find(Number.isFinite) || 0
      const coveringStockLeg = coveringShares ? makeStockLeg('BUY', coveringShares, proxySpot) : null
      if (coveringStockLeg) {
        preview.push({
          source: 'COVERAGE',
          proxy: `BUY ${coveringShares} ${proxyTicker} shares · covers ${coveringShares / 100} short call contract(s)`,
        })
      }
      const builtLegs = coveringStockLeg ? [coveringStockLeg, ...builtOptionLegs] : builtOptionLegs
      setMonthChains(previous => ({ ...previous, ...chains }))
      setLegs(builtLegs)
      setTicker(proxyTicker)
      setTickerInput(proxyTicker)
      setStrategyId(null)
      setStrategyName(brokerImportMode === 'covered-call-protection'
        ? `${mapped[0].mappedFrom || proxyTicker} covered call + put protection`
        : `${mapped[0].mappedFrom || proxyTicker} broker import`)
      setChainTargetLegId(null)
      setShowRiskChainPicker(false)
      resetVolatilityScenario()
      setBrokerImportPreview(preview)
      const notes = []
      if (skipped.length) notes.push(`${skipped.length} leg(s) on other underlyings were skipped`)
      if (unparsed.length) notes.push(`${unparsed.length} line(s) could not be read`)
      const coverageSummary = coveringShares ? ` + ${coveringShares} covering shares` : ''
      setBrokerImportSummary(`Loaded ${builtOptionLegs.length} option leg(s)${coverageSummary} on ${proxyTicker}${notes.length ? ` · ${notes.join('; ')}` : ''}.`)
      setWorkspace(targetWorkspace)
    } catch (error) {
      setBrokerImportError(error.message)
      setBrokerImportSummary('')
      setBrokerImportPreview([])
    } finally {
      setBrokerImportBusy(false)
    }
  }, [brokerImportText, brokerImportMode, makeStockLeg, resetVolatilityScenario])

  const netDebit = useMemo(() => activeLegs.reduce((total, leg) => {
    const direction = leg.side === 'BUY' ? 1 : -1
    const unitMultiplier = isStockLeg(leg) ? 1 : 100
    return total + direction * Math.max(1, Number(leg.qty) || 1) * Number(leg.entry_price || 0) * unitMultiplier
  }, 0), [activeLegs])

  const saveStrategy = async () => {
    if (!strategyName.trim() || !legs.length) {
      setSaveStatus('Add at least one leg and name the strategy before saving.')
      return
    }
    setSaveStatus('Saving…')
    const payload = {
      name: strategyName.trim(), underlying: ticker, model, rate: (Number(ratePct) || 0) / 100, notes,
      legs: legs.map((leg, index) => ({
        group_id: 0, included: leg.included, side: leg.side, qty: Number(leg.qty) || 1,
        opt_type: leg.opt_type, strike: isStockLeg(leg) ? 0 : Number(leg.strike), expiration: isStockLeg(leg) ? '' : leg.expiration,
        entry_price: Number(leg.entry_price) || 0, iv_override: isStockLeg(leg) ? null : modeledLegIv(leg), sort_order: index,
      })),
    }
    if (scannerTrade?.kind) {
      payload.origin = 'scanner'
      payload.scanner_kind = scannerTrade.kind
      payload.scanner_source = scannerTrade.source || null
      payload.scanner_key = scannerTradeKey(scannerTrade.kind, ticker)
    }
    try {
      const savedId = strategyId || stagedScannerStrategy?.id
      if (savedId) {
        await fetchJson(`/api/options/strategies/${savedId}`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
        setStrategyId(savedId)
        setSaveStatus(`Updated ${payload.name}`)
      } else {
        const created = await fetchJson('/api/options/strategies', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) })
        setStrategyId(created.id)
        setSaveStatus(`Saved ${payload.name}`)
      }
      await loadSavedStrategies()
    } catch (error) {
      setSaveStatus(error.message)
    }
  }

  const loadStrategy = (strategy, targetWorkspace = 'risk') => {
    setStrategyId(strategy.id)
    setStrategyName(strategy.name)
    setTicker(strategy.underlying)
    setTickerInput(strategy.underlying)
    setModel(strategy.model || 'black-scholes')
    setRatePct(Number(strategy.rate ?? 0.0375) * 100)
    setNotes(strategy.notes || '')
    setLegs((strategy.legs || []).map(leg => ({
      local_id: uniqueId(), included: Boolean(leg.included), side: leg.side, qty: leg.qty,
      opt_type: leg.opt_type, strike: leg.strike, expiration: leg.expiration,
      entry_price: leg.entry_price ?? 0, iv: isStockLeg(leg) ? null : leg.iv_override ?? 0.2, iv_adjustment: 0, delta: isStockLeg(leg) ? 1 : null,
    })))
    setScannerTrade(strategy.origin === 'scanner' ? {
      kind: strategy.scanner_kind,
      source: strategy.scanner_source,
      scanner_key: strategy.scanner_key,
    } : null)
    setEvaluationDate(TODAY())
    resetVolatilityScenario()
    setChainTargetLegId(null)
    setShowRiskChainPicker(false)
    setWorkspace(targetWorkspace)
    setSaveStatus(`Loaded ${strategy.name}`)
  }

  const deleteStrategy = async strategy => {
    if (!window.confirm(`Delete “${strategy.name}”?`)) return
    try {
      await fetchJson(`/api/options/strategies/${strategy.id}`, { method: 'DELETE' })
      if (strategy.id === strategyId) setStrategyId(null)
      setSaveStatus(`Deleted ${strategy.name}`)
      await loadSavedStrategies()
    } catch (error) {
      setSaveStatus(error.message)
    }
  }

  const newStrategy = () => {
    setStrategyId(null)
    setStrategyName('Untitled strategy')
    setNotes('')
    setLegs([])
    setEvaluationDate(TODAY())
    resetVolatilityScenario()
    setChainTargetLegId(null)
    setShowRiskChainPicker(false)
    setScannerTrade(null)
    setSaveStatus('New strategy')
    setWorkspace('trades')
  }

  const changeTone = Number(quote?.change || 0) >= 0 ? 'positive' : 'negative'

  const riskControls = (
    <div className="opt-risk-controls" ref={riskControlsRef}>
      <label><span>Analysis date</span><input type="date" min={TODAY()} max={analysisHorizon} value={evaluationDate} onInput={event => setBoundedEvaluationDate(event.target.value)} onChange={event => setBoundedEvaluationDate(event.target.value)} /></label>
      <label className="opt-time-slider"><span>Move through time · day {evaluationOffset} of {evolutionDays}</span><input type="range" min="0" max={evolutionDays} value={evaluationOffset} onInput={event => setBoundedEvaluationDate(addDays(TODAY(), event.target.value))} onChange={event => setBoundedEvaluationDate(addDays(TODAY(), event.target.value))} /></label>
      <label className="opt-volatility-slider">
        <span>Vol surface · {volatilitySurfaceShockLabel}</span>
        <input
          type="range"
          min={MIN_VOLATILITY_SURFACE_SHOCK_PCT}
          max={MAX_VOLATILITY_SURFACE_SHOCK_PCT}
          step="1"
          value={volatilitySurfaceShockValue}
          onInput={event => setVolatilitySurfaceShock(Number(event.target.value))}
          onChange={event => setVolatilitySurfaceShock(Number(event.target.value))}
          aria-label="Volatility surface adjustment"
          aria-valuetext={volatilitySurfaceShockLabel}
          title="Proportionally raise or lower every option leg's own modeled IV while preserving the current skew"
        />
        <small className="opt-volatility-scale"><span>−50%</span><span>0</span><span>+50%</span></small>
      </label>
      <label><span>Price range</span><div className="opt-suffix-input"><input type="number" min="5" max="100" value={priceRangePct} onChange={event => setPriceRangePct(event.target.value)} /><b>±%</b></div></label>
      <label><span>Day-step lines</span><select value={dayStep} onChange={event => setDayStep(Number(event.target.value))}><option value="0">Off</option><option value="1">Every day</option><option value="3">Every 3 days</option><option value="5">Every 5 days</option><option value="7">Every 7 days</option><option value="14">Every 14 days</option></select></label>
    </div>
  )

  const priceSlices = (
    <div className="opt-risk-slices">
      <div className="opt-slice-heading">
        <div><span>Price slices</span><h3>Greeks and modeled P/L at selected prices</h3></div>
        <div className="opt-slice-inputs">{sliceOffsets.map((offset, index) => <label key={index}><input type="number" step="any" value={offset} onChange={event => changeSliceOffset(index, Number(event.target.value))} /><span>%</span></label>)}</div>
      </div>
      <div className="opt-table-wrap"><table className="opt-slices-table"><thead><tr><th>Underlying</th><th>Move</th><th>Delta</th><th>Gamma</th><th>Theta</th><th>Vega</th><th>P/L open</th><th>1-day theta</th></tr></thead><tbody>{(risk?.price_slices || []).map((slice, index) => <tr key={`${slice.s}-${index}`} className={Number(sliceOffsets[index]) === 0 ? 'opt-slice-current' : ''}><td>{money(slice.s)}</td><td>{Number(sliceOffsets[index]) > 0 ? '+' : ''}{sliceOffsets[index]}%</td><td>{fmt(slice.delta, 3)}</td><td>{fmt(slice.gamma, 4)}</td><td>{fmt(slice.theta, 2)}</td><td>{fmt(slice.vega, 2)}</td><td className={Number(slice.pnl_open) >= 0 ? 'opt-positive' : 'opt-negative'}>{signedMoney(slice.pnl_open)}</td><td className={Number(slice.pnl_day) >= 0 ? 'opt-positive' : 'opt-negative'}>{signedMoney(slice.pnl_day)}</td></tr>)}</tbody></table></div>
    </div>
  )

  return (
    <div className="page opt-page">
      <div className="opt-page-header">
        <div>
          <div className="opt-eyebrow">Strategy laboratory</div>
          <h1>Options</h1>
          <p>Build multi-leg simulated trades, study their risk profile, and move the analysis date forward to see how time and volatility reshape the position.</p>
        </div>
        <div className="opt-learning-badge"><strong>Learning mode</strong><span>Modeled results — no orders are placed</span></div>
      </div>

      <section className="opt-market-bar card">
        <form onSubmit={submitTicker} className="opt-symbol-form">
          <label><span>Underlying</span><input value={tickerInput} onChange={event => setTickerInput(event.target.value.toUpperCase())} aria-label="Options underlying symbol" /></label>
          <button type="submit" className="btn btn-primary">Load chain</button>
          <button type="button" className="btn btn-secondary" onClick={() => setMarketRefresh(value => value + 1)}>Refresh</button>
        </form>
        {quote && (
          <div className="opt-quote-strip">
            <div className="opt-symbol-name"><strong>{quote.ticker}</strong><span>{quote.name || 'Underlying'}</span></div>
            <QuoteMetric label="Last" value={money(quote.last)} />
            <QuoteMetric label="Change" value={`${Number(quote.change || 0) >= 0 ? '+' : ''}${fmt(quote.change)} (${Number(quote.change_pct || 0) >= 0 ? '+' : ''}${fmt(quote.change_pct)}%)`} tone={changeTone} />
            <QuoteMetric label="Bid / Ask" value={`${fmt(quote.bid)} / ${fmt(quote.ask)}`} />
            <QuoteMetric label="Open" value={money(quote.open)} />
            <QuoteMetric label="Day range" value={`${fmt(quote.low)} – ${fmt(quote.high)}`} />
            <QuoteMetric label="Volume" value={fmt(quote.volume, 0)} />
          </div>
        )}
        {(marketLoading || chainLoading) && <div className="opt-loading-line"><span /> Loading live market data…</div>}
        {ETRADE_DATA && !chainLoading && chain?.source === 'E*TRADE' && (
          <p role="status" style={{ color: 'var(--text-dim)', fontSize: '0.8rem', margin: '0.4rem 0' }}>
            Yahoo could not supply this option chain, so it comes from E*TRADE{chain.delayed ? ' (delayed prices)' : ''}.
          </p>
        )}
        {marketError && <div className="opt-error">{marketError}</div>}
      </section>

      <div className="opt-command-row">
        <div className="opt-workspace-tabs" role="tablist" aria-label="Options workspace">
          <button type="button" className={workspace === 'trades' ? 'active' : ''} onClick={() => setWorkspace('trades')}>Simulated Trade</button>
          <button type="button" className={workspace === 'risk' ? 'active' : ''} onClick={() => setWorkspace('risk')}>Risk Profile</button>
          <button type="button" className={workspace === 'moneyness' ? 'active' : ''} onClick={() => setWorkspace('moneyness')}>Price &amp; Moneyness</button>
          <button type="button" className={workspace === 'greeks' ? 'active' : ''} onClick={() => setWorkspace('greeks')}>Greek Surfaces</button>
          <button type="button" className={workspace === 'backtest' ? 'active' : ''} onClick={() => setWorkspace('backtest')}>Backtest</button>
        </div>
        {!['greeks', 'backtest'].includes(workspace) && <div className="opt-save-actions">
          <button type="button" className="btn btn-secondary" onClick={newStrategy}>New</button>
          <button type="button" className="btn btn-primary" onClick={saveStrategy} disabled={!legs.length}>
            {strategyId || stagedScannerStrategy ? (scannerTrade?.kind ? 'Update saved trade' : 'Update strategy') : (scannerTrade?.kind ? 'Save scanner trade' : 'Save strategy')}
          </button>
          {saveStatus && <span>{saveStatus}</span>}
        </div>}
      </div>

      {!['greeks', 'backtest'].includes(workspace) && <section className="opt-strategy-meta card">
        <label className="opt-name-field"><span>Strategy name</span><input value={strategyName} onChange={event => setStrategyName(event.target.value)} /></label>
        <label><span>Pricing model</span><select value={model} onChange={event => setModel(event.target.value)}><option value="black-scholes">Black–Scholes</option><option value="bjerksund-stensland">Bjerksund–Stensland</option></select></label>
        <label><span>Rate</span><div className="opt-suffix-input"><input type="number" step="0.05" value={ratePct} onChange={event => setRatePct(event.target.value)} /><b>%</b></div></label>
        <label className="opt-notes-field"><span>Learning notes</span><input value={notes} onChange={event => setNotes(event.target.value)} placeholder="What are you testing?" /></label>
        <label><span>Saved trades &amp; scenarios</span><select aria-label="Saved strategy" value={strategyId == null ? '' : String(strategyId)} onChange={event => { const saved = savedStrategies.find(item => String(item.id) === event.target.value); if (saved) loadStrategy(saved) }}><option value="" disabled>Select a saved trade or strategy…</option>{savedStrategies.map(item => <option key={item.id} value={item.id}>{item.origin === 'scanner' ? `Scanner trade · ${item.name} · expires ${formatExpiration(item.expires_on)}` : `${item.name} · ${item.underlying}`}</option>)}</select></label>
        {strategyId && <button type="button" className="opt-delete-saved" onClick={() => { const saved = savedStrategies.find(item => item.id === strategyId); if (saved) deleteStrategy(saved) }}>{scannerTrade?.kind ? 'Delete saved trade' : 'Delete strategy'}</button>}
      </section>}

      {!['greeks', 'backtest'].includes(workspace) && scannerTrade && <div className="opt-scanner-handoff">
        <div>
          <strong>{scannerTrade.name || `${ticker} scanner trade`}</strong>
          <span>
            {scannerTrade.entry_source === 'actual_fills'
              ? <>Loaded from the Option Trade Ledger using actual opening fills with allocated fees and the tracked leg quantities.
                {scannerTrade.stock_coverage?.shares > 0
                  ? ` The graph includes ${scannerTrade.stock_coverage.shares} linked shares from this account${scannerTrade.stock_coverage.covered ? '.' : `; ${scannerTrade.stock_coverage.shortfall_shares} more shares are required for full coverage.`}`
                  : scannerTrade.stock_coverage ? ` No matching shares were found in this account, so the graph currently shows only the option legs; ${scannerTrade.stock_coverage.required_shares} shares are required for full coverage.` : ''}</>
              : scannerTradeUsesEstimatedPrices
              ? <>Loaded from the {scannerTrade.source || 'scanner'}. At least one leg uses a recent-trade
                estimate because no live bid/ask was available. The active trade keeps your scanner legs while
                you add or replace contracts; verify every live quote before trading.</>
              : <>Loaded from the {scannerTrade.source || 'scanner'}. Legs are entered at the mid quotes the
                scan priced. You can add contracts from other strikes and expirations without losing the
                original scanner trade.</>}
          </span>
        </div>
        <div className="opt-scanner-handoff-actions">
          {scannerTrade.return_to && <button type="button" className="is-back" onClick={() => navigate(scannerTrade.return_to)}>
            ← Back to the {scannerTrade.source || 'scanner'}
          </button>}
          <button type="button" onClick={() => setScannerTrade(null)}>Dismiss</button>
        </div>
      </div>}

      {workspace === 'greeks' ? (
        <GreekSurfaceExplorer
          ticker={ticker}
          quote={quote}
          chain={chain}
          expirations={expirations}
          selectedExpiration={selectedExpiration}
          onSelectExpiration={setSelectedExpiration}
          chainLoading={chainLoading}
          marketLoading={marketLoading}
          model={model}
          onModelChange={setModel}
          ratePct={ratePct}
          onRateChange={setRatePct}
          positionLegs={greekPositionLegs}
          positionStrikeChoices={greekPositionStrikeChoices}
          positionName={strategyName}
          savedPositions={savedStrategies}
          selectedPositionId={strategyId}
          onLoadSavedPosition={strategy => loadStrategy(strategy, 'greeks')}
          onBuildPositionTemplate={template => { applyTemplate(template); setWorkspace('greeks') }}
          onPositionStrikeChange={(id, strikeValue) => {
            const leg = legs.find(item => item.local_id === id)
            if (leg) changeLegStrike(leg, strikeValue)
          }}
          onEditPosition={() => setWorkspace('trades')}
        />
      ) : workspace === 'backtest' ? (
        <OptionBacktest
          ticker={ticker}
          spot={spot}
          savedStrategies={savedStrategies}
          onTickerChange={nextTicker => {
            setTicker(nextTicker)
            setTickerInput(nextTicker)
          }}
        />
      ) : workspace === 'trades' ? (
        <>
          <section className="card opt-broker-import">
            <div className="opt-section-heading">
              <div><span>Broker trade import</span><h2>Paste calls and puts to build both charts</h2></div>
            </div>
            <p className="opt-broker-help">
              One trade per line, e.g. <code>NDX 260821C31250000</code>. In covered call + put protection mode, unsigned calls are sold and covered with 100 long proxy shares per contract; the highest put is bought and the lower put is sold as a debit spread. Cash-settled index options map to liquid ETF proxies — <strong>SPX→SPY</strong>, <strong>RUT→IWM</strong>, <strong>NDX→QQQ</strong>, <strong>CBTX→BTC</strong> — and strikes scale to the proxy. A signed quantity always overrides the inferred side: <code>+2</code> buys two and <code>-2</code> sells two.
            </p>
            <textarea
              className="opt-broker-input"
              value={brokerImportText}
              onChange={event => setBrokerImportText(event.target.value)}
              rows={4}
              spellCheck={false}
              placeholder="Paste broker option positions here — one position per line"
              aria-label="Broker option trades to import"
            />
            <div className="opt-broker-actions">
              <label className="opt-broker-mode">
                <span>Import unsigned lines as</span>
                <select value={brokerImportMode} onChange={event => setBrokerImportMode(event.target.value)} aria-label="Broker option position type">
                  <option value="covered-call-protection">Covered call + put protection</option>
                  <option value="covered-call">Sold covered calls</option>
                  <option value="sell">Sold options — no shares</option>
                  <option value="buy">Bought options</option>
                </select>
              </label>
              <button type="button" className="btn btn-secondary" onClick={() => { setBrokerImportText(BROKER_IMPORT_EXAMPLE); setBrokerImportMode('covered-call-protection'); setBrokerImportError('') }} disabled={brokerImportBusy}>Use covered + put example</button>
              <button type="button" className="btn btn-primary" onClick={() => brokerImportText.trim() ? importBrokerTrades('risk') : setWorkspace('risk')} disabled={brokerImportBusy || (!brokerImportText.trim() && !activeLegs.length)}>
                {brokerImportBusy ? 'Building…' : brokerImportText.trim() ? 'Build risk graph' : 'Open risk graph'}
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => brokerImportText.trim() ? importBrokerTrades('moneyness') : setWorkspace('moneyness')} disabled={brokerImportBusy || (!brokerImportText.trim() && !activeOptionLegs.length)}>
                {brokerImportText.trim() ? 'Build & open price chart' : 'Open Price & Moneyness'}
              </button>
              {brokerImportSummary && <span className="opt-broker-summary">{brokerImportSummary}</span>}
            </div>
            {brokerImportError && <div className="opt-error">{brokerImportError}</div>}
            {!!brokerImportPreview.length && (
              <ul className="opt-broker-preview">
                {brokerImportPreview.map((row, index) => (
                  <li key={index}><code>{row.source}</code><span aria-hidden="true">→</span><strong>{row.proxy}</strong></li>
                ))}
              </ul>
            )}
            {!!activeOptionLegs.length && (
              <div className="opt-selected-strikes" aria-live="polite">
                <strong>Selected strikes</strong>
                <div>{activeOptionLegs.map(leg => <span key={leg.local_id} className={leg.side === 'BUY' ? 'buy' : 'sell'}>{leg.side} {leg.qty} {formatExpiration(leg.expiration)} {fmt(leg.strike)} {leg.opt_type}</span>)}</div>
                <small>The active position below and the Risk Profile graph use these same legs.</small>
              </div>
            )}
          </section>

          <OptionChainPicker
            sectionRef={chainCardRef}
            ticker={ticker}
            expirations={expirations}
            expandedExpiration={expandedTradeExpiration}
            onToggleExpiration={toggleTradeExpiration}
            chainTargetLeg={chainTargetLeg}
            onCancelTarget={() => setChainTargetLegId(null)}
            strikeRange={strikeRange}
            onStrikeRangeChange={setStrikeRange}
            visibleColumns={visibleChainColumns}
            mirroredPutColumns={mirroredPutColumns}
            onSetColumnIds={setChainColumnIds}
            chainLoading={chainLoading}
            chainRows={chainRows}
            spot={spot}
            onAdd={addLeg}
            expirationBrowserRef={expirationBrowserRef}
            expandedChainWrapRef={expandedChainWrapRef}
          />

          <section className="card opt-templates">
            <div><span>Quick learning templates</span><small>Templates replace the simulated legs below using contracts near the current price.</small></div>
            <div>
              <button onClick={() => applyTemplate('covered-call')}>Covered call</button>
              <button onClick={() => applyTemplate('cash-secured-put')}>Cash-secured put</button>
              <button onClick={() => applyTemplate('protective-put')}>Protective put</button>
              <button onClick={() => applyTemplate('collar')}>Collar</button>
              <button onClick={() => applyTemplate('long-call')}>Long call</button>
              <button onClick={() => applyTemplate('bull-call')}>Bull call spread</button>
              <button onClick={() => applyTemplate('bear-put')}>Bear put spread</button>
              <button onClick={() => applyTemplate('bull-put-credit')}>Bull put credit spread</button>
              <button onClick={() => applyTemplate('bear-call-credit')}>Bear call credit spread</button>
              <button onClick={() => applyTemplate('iron-condor')}>Iron condor</button>
              <button onClick={() => applyTemplate('iron-butterfly')}>Iron butterfly</button>
              <button onClick={() => applyTemplate('straddle')}>Long straddle</button>
              <button onClick={() => applyTemplate('long-strangle')}>Long strangle</button>
              <button onClick={() => applyTemplate('short-straddle')}>Short straddle</button>
              <button onClick={() => applyTemplate('short-strangle')}>Short strangle</button>
            </div>
          </section>
        </>
      ) : workspace === 'moneyness' ? (
        <section className="card opt-broker-chart-workspace">
          <div className="opt-section-heading">
            <div><span>Broker position chart</span><h2>{ticker} price and option moneyness</h2></div>
            <div className="opt-broker-chart-controls">
              <div className="opt-period-buttons" role="group" aria-label="Price chart period">
                {[['1mo', '1M'], ['3mo', '3M'], ['6mo', '6M'], ['1y', '1Y']].map(([value, label]) => <button key={value} type="button" className={brokerChartPeriod === value ? 'active' : ''} onClick={() => setBrokerChartPeriod(value)}>{label}</button>)}
              </div>
              <div className="opt-period-buttons" role="group" aria-label="Price chart type">
                <button type="button" className={brokerChartType === 'line' ? 'active' : ''} onClick={() => setBrokerChartType('line')}>Line</button>
                <button type="button" className={brokerChartType === 'candlestick' ? 'active' : ''} onClick={() => setBrokerChartType('candlestick')}>Candle</button>
              </div>
              <button type="button" onClick={() => setBrokerChartRefresh(value => value + 1)} disabled={brokerChartLoading || !activeOptionLegs.length}>Refresh</button>
            </div>
          </div>
          {!activeOptionLegs.length ? (
            <div className="opt-risk-empty"><strong>Add or import an option position first.</strong><span>The chart will place every active call and put strike against the underlying price history.</span><button className="btn btn-primary" onClick={() => setWorkspace('trades')}>Open simulated trade</button></div>
          ) : (
            <>
              <div className="opt-moneyness-summary">
                <div className="opt-moneyness-current"><small>{ticker} current</small><strong>{money(spot)}</strong></div>
                {activeOptionLegs.map(leg => {
                  const value = optionMoneyness(leg, spot)
                  if (!value) return null
                  return <div key={leg.local_id} className={`opt-moneyness-position ${value.status.toLowerCase()}`}>
                    <span><strong>{leg.side} {leg.qty}</strong> {value.optType} {money(value.strike)}</span>
                    <b>{fmt(value.percentDistance, 1)}% {value.status}</b>
                    <small>{money(value.dollarDistance)} {value.relativePosition} current · {formatExpiration(leg.expiration)}</small>
                  </div>
                })}
              </div>
              {brokerChartLoading && <div className="opt-calculating">Loading {brokerChartPeriod.toUpperCase()} technical price history…</div>}
              {brokerChartError && <div className="opt-error">{brokerChartError}</div>}
              {!!brokerChartRecords.length && <BrokerMoneynessChart ticker={ticker} spot={spot} legs={activeOptionLegs} records={brokerChartRecords} chartType={brokerChartType} />}
            </>
          )}
        </section>
      ) : (
        <section className={`card opt-risk-workspace${riskLoading && risk ? ' is-repricing' : ''}`} aria-busy={riskLoading}>
          {!risk && riskControls}
          {hasMixedExpirations && <div className="opt-horizon-note"><strong>Mixed expirations:</strong> analysis ends at the first expiration, {formatExpiration(analysisHorizon)}. Later-dated legs retain their remaining modeled time value.</div>}
          {/* Once a graph is on screen the repricing cue lives inside the chart shell.
              A block-level notice here would insert and remove itself on every slider
              tick, shifting the whole page each time a parameter changes. */}
          {riskLoading && !risk && <div className="opt-calculating">Updating the risk graph…</div>}
          {riskError && <div className="opt-error">{riskError}</div>}
          {!activeLegs.length && <div className="opt-risk-empty"><strong>{legs.length ? 'No legs are included in the risk graph.' : 'Add positions to build a risk profile.'}</strong><span>{legs.length ? 'Check Use for each leg you want included in the graph and risk totals.' : 'Add stock, use the option chain, or choose a learning template, then return here.'}</span>{!legs.length && <button className="btn btn-primary" onClick={() => setWorkspace('trades')}>Open simulated trade</button>}</div>}
          {risk && <>
              {!!positionStrikes.length && <div className="opt-position-strikes"><strong>Position strikes</strong>{positionStrikes.map(strike => <span key={strike}>{money(strike)}</span>)}</div>}
              {strikeStructure && <div className="opt-structure-drag-hint"><span aria-hidden="true">↔</span><span>Drag either blue strike handle to widen or narrow the entire structure around <strong>{money(strikeStructure.center)}</strong>.</span></div>}
              <RiskChart result={risk} evaluationDate={evaluationDate} controls={riskControls} loading={riskLoading} strikeStructure={strikeStructure} positionStrikes={positionStrikes} priceSlices={sliceLines} onResizeStructure={resizeLegStructure} onAdjustProbabilityBoundary={adjustProbabilityBoundary} onMoveSlice={moveSlice} onSetSlices={setSlicePreset} slicePreset={slicePreset} sliceSpacing={sliceSpacing} probabilityControl={probabilityRangeMenu} />
              {priceSlices}
              <div className="opt-summary-grid">
                <SummaryMetric label="Entry" value={netDebit >= 0 ? `${money(netDebit)} debit` : `${money(Math.abs(netDebit))} credit`} />
                <SummaryMetric
                  label={risk.max_profit_unlimited || risk.theoretical_max_profit != null ? 'Max profit' : 'Range max profit'}
                  value={risk.max_profit_unlimited ? 'Unlimited' : money(risk.theoretical_max_profit ?? risk.max_profit)}
                  tone="positive"
                  helper={risk.max_profit_unlimited || risk.theoretical_max_profit != null ? 'At expiration' : 'Within displayed prices'}
                />
                <SummaryMetric
                  label={risk.max_loss_unlimited || risk.theoretical_max_loss != null ? 'Max loss' : 'Range max loss'}
                  value={risk.max_loss_unlimited ? 'Unlimited' : money(risk.theoretical_max_loss ?? risk.max_loss)}
                  tone="negative"
                  helper={risk.max_loss_unlimited || risk.theoretical_max_loss != null ? 'At expiration' : 'Within displayed prices'}
                />
                <SummaryMetric label="Breakeven" value={(risk.breakevens || []).length ? risk.breakevens.map(value => fmt(value)).join(' · ') : 'None in range'} />
                <SummaryMetric label="Delta" value={fmt(risk.portfolio_greeks?.delta, 2)} />
                <SummaryMetric label="Theta / day" value={fmt(risk.portfolio_greeks?.theta, 2)} tone={Number(risk.portfolio_greeks?.theta) >= 0 ? 'positive' : 'negative'} />
                <SummaryMetric label="Vega / point" value={fmt(risk.portfolio_greeks?.vega, 2)} />
              </div>
              {!!activeOptionLegs.length && <div className="opt-risk-price-panel">
                <div className="opt-slice-heading">
                  <div><span>Price vs strikes</span><h3>Where {ticker} sits against every strike in the position</h3></div>
                  <div className="opt-broker-chart-controls">
                    {showRiskPriceChart && <>
                      <div className="opt-period-buttons" role="group" aria-label="Price chart period">
                        {[['1mo', '1M'], ['3mo', '3M'], ['6mo', '6M'], ['1y', '1Y']].map(([value, label]) => <button key={value} type="button" className={brokerChartPeriod === value ? 'active' : ''} onClick={() => setBrokerChartPeriod(value)}>{label}</button>)}
                      </div>
                      <div className="opt-period-buttons" role="group" aria-label="Price chart type">
                        <button type="button" className={brokerChartType === 'line' ? 'active' : ''} onClick={() => setBrokerChartType('line')}>Line</button>
                        <button type="button" className={brokerChartType === 'candlestick' ? 'active' : ''} onClick={() => setBrokerChartType('candlestick')}>Candle</button>
                      </div>
                    </>}
                    <button type="button" onClick={() => setShowRiskPriceChart(value => !value)} aria-expanded={showRiskPriceChart}>
                      {showRiskPriceChart ? 'Hide price chart' : 'Show price chart'}
                    </button>
                  </div>
                </div>
                {showRiskPriceChart && <>
                  {brokerChartLoading && <div className="opt-calculating">Loading {brokerChartPeriod.toUpperCase()} price history…</div>}
                  {brokerChartError && <div className="opt-error">{brokerChartError}</div>}
                  {!!brokerChartRecords.length && <BrokerMoneynessChart ticker={ticker} spot={spot} legs={activeOptionLegs} records={brokerChartRecords} chartType={brokerChartType} />}
                </>}
              </div>}
            </>}
              {scannerTrade && <ScannerProbabilityPanel probabilities={scannerTrade.probabilities} risk={risk} tradeKind={scannerTrade.kind} tradeLabel={scannerTrade.label || scannerTrade.name} />}
              <div className="opt-risk-chain-entry">
                <div><strong>Build on this trade</strong><span>Add any listed strike and DTE, including deep out-of-the-money options and LEAPS. The graph reprices every active leg together.</span></div>
                <button type="button" className="btn btn-primary" onClick={showRiskChainPicker ? closeRiskChainPicker : openRiskChainPicker} disabled={!showRiskChainPicker && (!expirations.length || marketLoading)} aria-expanded={showRiskChainPicker}>
                  {showRiskChainPicker ? 'Hide option chain' : '+ Add from option chain'}
                </button>
              </div>
              {showRiskChainPicker && <OptionChainPicker
                sectionRef={chainCardRef}
                ticker={ticker}
                expirations={expirations}
                expandedExpiration={expandedTradeExpiration}
                onToggleExpiration={toggleTradeExpiration}
                chainTargetLeg={chainTargetLeg}
                onCancelTarget={() => setChainTargetLegId(null)}
                strikeRange={strikeRange}
                onStrikeRangeChange={setStrikeRange}
                visibleColumns={visibleChainColumns}
                mirroredPutColumns={mirroredPutColumns}
                onSetColumnIds={setChainColumnIds}
                chainLoading={chainLoading}
                chainRows={chainRows}
                spot={spot}
                onAdd={addLeg}
                expirationBrowserRef={expirationBrowserRef}
                expandedChainWrapRef={expandedChainWrapRef}
                riskMode
                onClose={closeRiskChainPicker}
              />}
              {!!activeOptionLegs.length && <div className="opt-volatility-scenario-panel">
                <div className="opt-volatility-scenario-heading">
                  <div><span>Volatility scenario</span><strong>Model the whole surface, skew and expiration curve</strong></div>
                  <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', justifyContent: 'flex-end' }}>
                    <button type="button" onClick={applyCrashVolatilityPreset} title="Apply a +50% parallel IV move plus 2 volatility points of additional downside skew per 10% lower strike">Apply crash-vol spike</button>
                    <button type="button" onClick={resetVolatilityScenario}>Reset to current surface</button>
                  </div>
                </div>
                <div className="opt-volatility-scenario-controls">
                  <label>
                    <span>Price-path behavior</span>
                    <select value={volatilityDynamics} onChange={event => setVolatilityDynamics(event.target.value)}>
                      <option value={VOLATILITY_DYNAMICS.STICKY_STRIKE}>Sticky strike</option>
                      <option value={VOLATILITY_DYNAMICS.STICKY_DELTA}>Sticky delta</option>
                    </select>
                  </label>
                  <label>
                    <span>Downside skew change</span>
                    <div className="opt-inline-scenario-input"><input type="number" min={MIN_VOLATILITY_SKEW_POINTS} max={MAX_VOLATILITY_SKEW_POINTS} step="0.5" value={volatilitySkewPointsValue} onChange={event => setVolatilitySkewPoints(event.target.value)} onBlur={event => setVolatilitySkewPoints(clampVolatilitySkewPoints(event.target.value))} /><b>pts / 10%</b></div>
                  </label>
                  <div className="opt-volatility-term-controls">
                    <span>Expiration-specific IV change</span>
                    <div>{activeExpirations.map(expiration => <label key={expiration} title="Add or subtract volatility points for this expiration after the parallel and skew changes"><small>{formatShortDate(expiration)}</small><div className="opt-inline-scenario-input"><input type="number" min={MIN_VOLATILITY_TERM_POINTS} max={MAX_VOLATILITY_TERM_POINTS} step="0.5" value={clampVolatilityTermPoints(volatilityTermShocks[expiration])} onChange={event => setVolatilityTermShocks(previous => ({ ...previous, [expiration]: event.target.value }))} onBlur={event => setVolatilityTermShocks(previous => ({ ...previous, [expiration]: clampVolatilityTermPoints(event.target.value) }))} /><b>pts</b></div></label>)}</div>
                  </div>
                </div>
                <div className="opt-volatility-bubbles" aria-label="Volatility scenario assumptions">
                  <span><small>Baseline</small><strong>{ticker} market IV by leg</strong></span>
                  <span><small>Parallel surface</small><strong>{volatilitySurfaceShockLabel}</strong></span>
                  <span><small>Downside skew</small><strong>{volatilitySkewPointsLabel}</strong></span>
                  <span><small>Curve behavior</small><strong>{volatilityDynamics === VOLATILITY_DYNAMICS.STICKY_DELTA ? 'Sticky delta' : 'Sticky strike'}</strong></span>
                  <span><small>Term changes</small><strong>{activeExpirations.some(expiration => Number(volatilityTermShocks[expiration])) ? `${activeExpirations.filter(expiration => Number(volatilityTermShocks[expiration])).length} active` : 'None'}</strong></span>
                </div>
                <p className="opt-volatility-assumption">
                  {volatilityDynamics === VOLATILITY_DYNAMICS.STICKY_DELTA
                    ? 'Sticky delta moves the modeled surface with the underlying. As each fixed strike moves through moneyness, its IV follows the modeled skew for that expiration. An expiration with fewer than two distinct strikes falls back to fixed strike IV.'
                    : 'Sticky strike keeps each contract\'s modeled IV fixed as the chart sweeps underlying prices.'}
                  {' '}The current chain supplies the underlying-specific baseline. Scenario changes are manual assumptions, not a historical IV calibration.
                  {Number(risk?.portfolio_greeks?.vega) < 0 && volatilitySurfaceShockValue > 0 && volatilitySkewPointsValue === 0
                    ? <><strong> This position is short vega near the live price, so a parallel IV increase alone is not expected to lift the purple curve there.</strong> Apply the crash-vol spike or enter a positive downside-skew change to model the combined level-and-skew move seen in a selloff.</>
                    : null}
                </p>
                <div className="opt-table-wrap opt-volatility-table-wrap"><table className="opt-volatility-table"><thead><tr><th>Leg</th><th>Expiration</th><th>Market IV</th><th>After leg adj</th><th>Parallel</th><th>Skew</th><th>Term</th><th>Modeled IV</th></tr></thead><tbody>{activeOptionLegs.map(leg => {
                  const scenario = legVolatilityScenarios[leg.local_id]
                  return <tr key={leg.local_id}><td>{leg.side} {leg.qty} {leg.opt_type} {fmt(leg.strike)}</td><td>{formatShortDate(leg.expiration)}</td><td>{percent(scenario?.marketIv, 2)}</td><td>{percent(scenario?.adjustedIv, 2)}</td><td>{scenario?.parallelChangePoints > 0 ? '+' : ''}{fmt(scenario?.parallelChangePoints, 2)} pts</td><td>{scenario?.skewContributionPoints > 0 ? '+' : ''}{fmt(scenario?.skewContributionPoints, 2)} pts</td><td>{scenario?.termContributionPoints > 0 ? '+' : ''}{fmt(scenario?.termContributionPoints, 2)} pts</td><td><strong>{percent(scenario?.modeledIv, 2)}</strong></td></tr>
                })}</tbody></table></div>
              </div>}
              <div className="opt-probability-controls">
                <label className="opt-probability-toggle"><span>Probability shading</span><strong><input type="checkbox" checked={showProbabilityRange} onChange={event => setShowProbabilityRange(event.target.checked)} disabled={!activeOptionLegs.length} /> Show range</strong></label>
                <label><span>Reference option</span><select value={probabilityAnchor?.local_id || ''} onChange={event => setProbabilityAnchorId(event.target.value)} disabled={!activeOptionLegs.length}>{activeOptionLegs.map(leg => <option key={leg.local_id} value={leg.local_id}>{leg.opt_type} {fmt(leg.strike)} · {formatExpiration(leg.expiration)}</option>)}</select></label>
                <label><span>Range type</span><select value={probabilityRangeMode} onChange={event => setProbabilityRangeMode(event.target.value)} disabled={!probabilityAnchor}><option value="moneyness">Moneyness</option><option value="probability">Probability</option></select></label>
                <label><span>Prob mode</span><select value={probabilityMode} onChange={event => setProbabilityMode(event.target.value)} disabled={!probabilityAnchor}><option value="ITM">ITM</option><option value="OTM">OTM</option><option value="TOUCH">Touch</option></select></label>
                {probabilityRangeMode === 'probability'
                  ? <label><span>Probability range</span><div className="opt-suffix-input"><input type="number" min="1" max="99.9" step="0.01" value={probabilityMassPct} onChange={event => setProbabilityMassPct(event.target.value)} onBlur={event => setProbabilityMassPct(Math.min(99.9, Math.max(1, Number(event.target.value) || 68.27)))} disabled={!probabilityAnchor} /><b>%</b></div></label>
                  : <>
                    <label><span>In the money</span><div className="opt-suffix-input"><input type="number" min="1" step="1" value={itmRangePct} onChange={event => setItmRangePct(event.target.value)} onBlur={event => setItmRangePct(Math.max(1, Number(event.target.value) || 1))} disabled={!probabilityAnchor} /><b>%</b></div></label>
                    <label><span>Out of the money</span><div className="opt-suffix-input"><input type="number" min="1" step="1" value={otmRangePct} onChange={event => setOtmRangePct(event.target.value)} onBlur={event => setOtmRangePct(Math.max(1, Number(event.target.value) || 1))} disabled={!probabilityAnchor} /><b>%</b></div></label>
                  </>}
                <label><span>Analysis volatility</span><div className="opt-suffix-input"><input type="number" min="0.01" step="0.5" value={probabilityAnchor ? (legVolatilityScenarios[probabilityAnchor.local_id]?.modeledIv * 100).toFixed(2) : ''} onChange={event => setAnalysisIvPct(event.target.value)} disabled={!probabilityAnchor} title="Sets the reference leg's final modeled IV by adjusting the parallel surface shock; skew and expiration changes remain in place" /><b>%</b></div></label>
                <div className="opt-probability-readout">
                  {risk?.probability_range ? <>
                    <span className={probabilityMode === 'ITM' ? 'selected itm' : ''}><small>Probability ITM</small><strong>{fmt(risk.probability_range.probability_itm_pct, 1)}%</strong></span>
                    <span className={probabilityMode === 'OTM' ? 'selected otm' : ''}><small>Probability OTM</small><strong>{fmt(risk.probability_range.probability_otm_pct, 1)}%</strong></span>
                    <span className={probabilityMode === 'TOUCH' ? 'selected touch' : ''}><small>Probability touch</small><strong>{fmt(risk.probability_range.probability_touch_pct, 1)}%</strong></span>
                    <span><small>Inside shaded range</small><strong>{fmt(risk.probability_range.inside_pct, 1)}%</strong></span>
                    {risk.probability_range.range_mode === 'probability' && <span><small>Expected range <span style={{ textTransform: 'none' }}>{String(risk.probability_range.upper_label || '').replace('+', '±')}</span></small><strong>{money(risk.probability_range.low)} – {money(risk.probability_range.high)}</strong></span>}
                    <span title="At-the-money IV of the expiration, with the volatility scenario applied, over the time from the analysis date to expiration"><small>Range IV · {Math.round(Number(risk.probability_range.years || 0) * 365)} days</small><strong>{percent(risk.probability_range.iv, 1)}</strong></span>
                    <em>{probabilityRangeMode === 'probability' ? 'The expected move to expiration; it narrows as the analysis date moves forward. Drag either edge or pick 1σ/2σ/3σ.' : 'Drag either boundary or type the ITM and OTM percentages.'}</em>
                  </> : <em>{activeOptionLegs.length ? 'Probability updates with date and volatility.' : 'Add an option leg to show a probability range.'}</em>}
                </div>
                {risk?.probability_range && <div className="opt-moneyness-key">
                  <span className={risk.probability_range.range_mode === 'probability' ? 'tail' : String(risk.probability_range.lower_label).endsWith('ITM') ? 'itm' : 'otm'}><strong>{risk.probability_range.lower_label}</strong>{money(risk.probability_range.low)}</span>
                  <span className="atm"><strong>Reference strike</strong>{money(risk.probability_range.anchor_strike)}</span>
                  <span className={risk.probability_range.range_mode === 'probability' ? 'tail' : String(risk.probability_range.upper_label).endsWith('ITM') ? 'itm' : 'otm'}><strong>{risk.probability_range.upper_label}</strong>{money(risk.probability_range.high)}</span>
                </div>}
              </div>
        </section>
      )}

      {!['greeks', 'backtest'].includes(workspace) && <section className="card opt-legs-card">
        <div className="opt-section-heading">
          <div><span>Positions and simulated trades</span><h2>{legs.length ? `${activeLegs.length} of ${legs.length} active · ${ticker}` : 'No simulated trades'}</h2></div>
          <div className="opt-leg-actions"><button type="button" onClick={addStockLeg} disabled={!spot}>+ Add stock</button><button type="button" onClick={() => { const contract = nearestContract('CALL', spot); if (contract) addLeg(contract, 'CALL', 'BUY') }}>+ Add ATM call</button><button type="button" onClick={() => { const contract = nearestContract('PUT', spot); if (contract) addLeg(contract, 'PUT', 'BUY') }}>+ Add ATM put</button><button type="button" onClick={() => setWorkspace('risk')} disabled={!legs.length}>Analyze risk</button></div>
        </div>
        <div className="opt-table-wrap">
          <table className="opt-legs-table"><thead><tr><th>Use</th><th>Side</th><th>Qty</th><th>Symbol</th><th>Expiration</th><th>Strike</th><th>Type</th><th>Entry / basis</th><th>Market IV</th><th>Vol Adj</th><th>Scenario Δ</th><th>Modeled IV</th><th>Delta</th><th /></tr></thead><tbody>
            {legs.map(leg => {
              const stockLeg = isStockLeg(leg)
              const legLabel = stockLeg ? `${ticker} stock` : `${ticker} ${leg.strike} ${leg.opt_type}`
              const contracts = stockLeg ? [] : optionContracts(leg.expiration, leg.opt_type)
              const strikeInChain = contracts.some(contract => Number(contract.strike) === Number(leg.strike))
              const scenario = stockLeg ? null : buildVolatilityScenarioLeg(leg, volatilityScenario)
              return <tr key={leg.local_id} className={`${leg.side === 'BUY' ? 'opt-buy-leg' : 'opt-sell-leg'}${leg.included ? '' : ' opt-leg-disabled'}`}>
                <td><input type="checkbox" checked={leg.included} onChange={event => setLegIncluded(leg.local_id, event.target.checked)} aria-label={`${leg.included ? 'Exclude' : 'Include'} ${legLabel} from risk graph`} title="Include this leg in the risk graph" /></td>
                <td><select value={leg.side} onChange={event => changeLegSide(leg, event.target.value)}><option>BUY</option><option>SELL</option></select></td>
                <td><input type="number" min="1" value={leg.qty} onChange={event => updateLeg(leg.local_id, 'qty', event.target.value)} title={stockLeg ? 'Number of shares' : 'Number of option contracts'} /></td>
                <td><strong>{ticker}</strong></td>
                <td>{stockLeg ? <span className="opt-not-applicable">—</span> : <select value={leg.expiration} onChange={event => changeLegExpiration(leg, event.target.value)}>{!expirations.includes(leg.expiration) && <option value={leg.expiration}>{formatExpiration(leg.expiration)}</option>}{expirations.map(expiration => <option key={expiration} value={expiration}>{formatExpiration(expiration)}</option>)}</select>}</td>
                <td>{stockLeg ? <span className="opt-not-applicable">—</span> : contracts.length ? <select className="opt-strike-select" value={String(leg.strike)} onChange={event => changeLegStrike(leg, event.target.value)} aria-label={`${legLabel} strike`}>{!strikeInChain && <option value={String(leg.strike)}>{fmt(leg.strike)} · custom</option>}{contracts.map(contract => <option key={contract.strike} value={String(contract.strike)}>{fmt(contract.strike)}</option>)}</select> : <input type="number" step="0.5" value={leg.strike} onChange={event => updateLeg(leg.local_id, 'strike', event.target.value)} title="Chain is loading; manual strike entry remains available" />}</td>
                <td><select value={leg.opt_type} onChange={event => changeLegType(leg, event.target.value)}><option>CALL</option><option>PUT</option><option>STOCK</option></select></td>
                <td><input type="number" min="0" step="0.01" value={leg.entry_price} onChange={event => updateLeg(leg.local_id, 'entry_price', event.target.value)} title={stockLeg ? 'Stock cost basis per share' : 'Option premium per share'} /></td>
                <td>{stockLeg ? <span className="opt-not-applicable">—</span> : percent(leg.iv)}</td>
                <td>{stockLeg ? <span className="opt-not-applicable">—</span> : <div className="opt-inline-suffix"><input type="number" step="0.5" value={leg.iv_adjustment ?? 0} onChange={event => updateLeg(leg.local_id, 'iv_adjustment', event.target.value)} aria-label={`${legLabel} volatility adjustment`} title="Manual volatility-point adjustment for this leg" /><span>pts</span></div>}</td>
                <td title={stockLeg ? undefined : 'Net change from the parallel, downside-skew and expiration-specific scenario after the manual leg adjustment'}>{stockLeg ? <span className="opt-not-applicable">—</span> : <span className={Number(scenario?.totalChangePoints) >= 0 ? 'opt-positive' : 'opt-negative'}>{scenario?.totalChangePoints > 0 ? '+' : ''}{fmt(scenario?.totalChangePoints, 2)} pts</span>}</td>
                <td title={stockLeg ? undefined : 'Final leg IV used by the risk graph at the current underlying price'}>{stockLeg ? <span className="opt-not-applicable">—</span> : percent(scenario?.modeledIv)}</td>
                <td>{fmt(leg.delta, 3)}</td>
                <td><div className="opt-row-actions">{!stockLeg && <button className="opt-open-chain" type="button" onClick={() => openLegChain(leg)} aria-label={`Open ${formatExpiration(leg.expiration)} option chain for ${legLabel}`} title="Open every listed strike for this expiration and replace the leg from the chain">Chain</button>}<button className="opt-remove-leg" type="button" onClick={() => removeLeg(leg.local_id)} aria-label="Remove leg">×</button></div></td>
              </tr>
            })}
            {!legs.length && <tr><td colSpan="14" className="opt-empty-row">Add stock, click a bid or ask in the chain, or start with a learning template.</td></tr>}
          </tbody><tfoot><tr><td colSpan="7">Net entry</td><td className={netDebit <= 0 ? 'opt-positive' : ''}>{netDebit >= 0 ? `${money(netDebit)} debit` : `${money(Math.abs(netDebit))} credit`}</td><td colSpan="6" /></tr></tfoot></table>
        </div>
      </section>}

      <div className="opt-disclaimer"><strong>Educational modeling only.</strong> Quotes can be delayed or incomplete. Greeks and theoretical values are estimates, exclude commissions and assignment effects, and are not investment advice.</div>
    </div>
  )
}

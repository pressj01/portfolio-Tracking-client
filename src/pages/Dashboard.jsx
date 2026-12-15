import React, { useState, useEffect, useMemo, useCallback, useRef } from 'react'
import { API_BASE } from '../config'
import { marketPolling } from '../utils/marketPolling'
import { NavLink } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useMarketRefresh } from '../context/MarketRefreshContext'
import { useTheme } from '../context/ThemeContext'
import { chartTheme } from '../utils/chartTheme'
import { prorateAnnualYield, returnVsYield } from '../utils/returnVsYield'
import { readDashboardCache, writeDashboardCache, dashboardCacheKey as buildDashboardCacheKey } from '../utils/dashboardCache'
import { convertMoneyText, formatMoney } from '../utils/money'
import { distributionsSinceImportLine, distributionsSinceImportTitle } from '../utils/distributionsSinceImport'
import { currentMonthCalendarTotals, forwardIncomeTotals } from '../utils/forwardIncome'
import {
  formatShare,
  indentedName,
  nextSort,
  normalizeSort,
  readStoredJson,
  rollUpCategoryTree,
  shareLines,
  sortRows,
  writeStoredJson,
} from '../utils/categoryHierarchy'
import {
  calendarPaymentIncome,
  isoDate,
  monthKeysForWeek,
  buildWeekCells,
  weekPaymentTotal,
} from '../utils/dividendCalendar'
import { DividendWeekGrid } from '../components/DividendMonthGrid'
import LotSortHeader from '../components/LotSortHeader'
import HomeWatchlist from '../components/HomeWatchlist'
import TickerTape from '../components/TickerTape'
import {
  MIN_PERFORMANCE_DATE,
  PERFORMANCE_PERIODS,
  PERFORMANCE_RANGE_NOTE,
  HOLDINGS_LIFETIME_MATCH_NOTE,
  GRADE_WINDOW_NOTE,
  GRADE_LIFETIME_CARD_NOTE,
  TRACKER_SCOPE_NOTE,
  OPEN_LOT_SCOPE_NOTE,
  COST_BASIS_SCOPE_NOTE,
  addCustomRangeParams,
  customRangeError,
  isLifetimePerformancePeriod,
  formatAccountingCoverage,
  formatCoverageShortfall,
  isCoverageMaterial,
  formatPerformanceDate,
  formatPerformanceRange,
  readSharedPerformanceRange,
  todayInputValue,
} from '../utils/performancePeriods'
import useSharedPerformanceRange from '../utils/useSharedPerformanceRange'
import usePerformancePeriodAvailability from '../utils/usePerformancePeriodAvailability'
import useSharedTrackerCharts from '../utils/useSharedTrackerCharts'
import { lifetimeTotalReturnPayload } from '../utils/lifetimePerformance'
import GradePeriodHelp from '../components/GradePeriodHelp'
import NavAssessmentPanel from '../components/NavAssessmentPanel'
import { invalidateNavAssessment } from '../utils/navAssessment'
import NotFinancialAdviceNotice from '../components/NotFinancialAdviceNotice'
import { portfolioGradeGuideRows, withSignalFormula } from '../utils/gradingPreferences'
import GradeBreakdownModal, { GradeButton } from '../components/GradeBreakdownModal'
import { CommonInfoPanel } from './CommonInfo'
import { useTickerResearch } from '../context/TickerResearchContext'
import {
  DEFAULT_NAV_CHART_RANGE,
  NAV_CHART_RANGES,
  NAV_HISTORY_INTERVALS,
  availableNavChartRanges,
  effectiveNavChartRange,
  isNavChartRange,
  isNavHistoryInterval,
  navChartRangeWindow,
  navHistoryCallouts,
  navHistoryForWindow,
  resampleNavHistory,
  totalReturnGapLines,
  withLiveNavPoint,
} from '../utils/navHistoryInterval'
import { gradingSettingsQuery } from '../utils/gradingPreferences'

const DASHBOARD_CACHE_TTL_MS = 60 * 60 * 1000
const SP500_CACHE_KEY = 'portfolio_dashboard_sp500'
const CLOSURE_DISMISS_KEY = 'dashboard_closure_warning_dismissed_v1'
// Mirrors grading.ABSOLUTE_MIN_RATIO_OBSERVATIONS — the shortest window the
// backend will annualize a risk ratio over. Only used to explain the 7D tab.
const SHORT_WINDOW_MIN_TRADING_DAYS = 15
const OVERVIEW_RETURN_MODE_KEY = 'dashboard_overview_return_mode_v1'
const NAV_RETURN_MODE_KEY = 'dashboard_nav_return_mode_v1'
const NAV_HISTORY_INTERVAL_KEY = 'dashboard_nav_history_interval_v1'
const NAV_CHART_RANGE_KEY = 'dashboard_nav_chart_range_v1'
const NAV_TOTAL_RETURN_WARNING_HIDDEN_KEY = 'dashboard_nav_total_return_warning_hidden_v1'
const IRR_EXCLUSIONS_KEY_PREFIX = 'dashboard_irr_exclusions_v1_'
const validSp500 = value => value?.price != null && Number.isFinite(Number(value.price))

const normalizeIrrExclusions = tickers => [...new Set((tickers || [])
  .map(ticker => String(ticker || '').trim().toUpperCase())
  .filter(Boolean))].sort()

const readIrrExclusions = selection => {
  if (typeof window === 'undefined' || !selection) return []
  try {
    const parsed = JSON.parse(window.localStorage.getItem(`${IRR_EXCLUSIONS_KEY_PREFIX}${selection}`) || '[]')
    return Array.isArray(parsed) ? normalizeIrrExclusions(parsed) : []
  } catch {
    return []
  }
}

const persistIrrExclusions = (selection, tickers) => {
  if (typeof window === 'undefined' || !selection) return
  try {
    window.localStorage.setItem(
      `${IRR_EXCLUSIONS_KEY_PREFIX}${selection}`,
      JSON.stringify(normalizeIrrExclusions(tickers)),
    )
  } catch {
    // best-effort
  }
}

const portfolioValuePath = (selection, tickers = readIrrExclusions(selection)) => {
  const exclusions = normalizeIrrExclusions(tickers)
  if (!exclusions.length) return '/api/portfolio-value'
  const params = new URLSearchParams({ irr_exclude: exclusions.join(',') })
  return `/api/portfolio-value?${params}`
}

const readOverviewReturnMode = () => {
  if (typeof window === 'undefined') return 'price'
  try {
    return window.localStorage.getItem(OVERVIEW_RETURN_MODE_KEY) === 'total' ? 'total' : 'price'
  } catch {
    return 'price'
  }
}

const persistOverviewReturnMode = (mode) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(OVERVIEW_RETURN_MODE_KEY, mode)
  } catch {}
}

const readNavReturnMode = () => {
  if (typeof window === 'undefined') return 'price'
  try {
    return window.localStorage.getItem(NAV_RETURN_MODE_KEY) === 'total' ? 'total' : 'price'
  } catch {
    return 'price'
  }
}

const persistNavReturnMode = (mode) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(NAV_RETURN_MODE_KEY, mode)
  } catch {}
}

const readTotalReturnWarningHidden = () => {
  if (typeof window === 'undefined') return false
  try {
    return window.localStorage.getItem(NAV_TOTAL_RETURN_WARNING_HIDDEN_KEY) === '1'
  } catch {
    return false
  }
}

const persistTotalReturnWarningHidden = (hidden) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(NAV_TOTAL_RETURN_WARNING_HIDDEN_KEY, hidden ? '1' : '0')
  } catch {}
}

const readNavChartRange = () => {
  if (typeof window === 'undefined') return DEFAULT_NAV_CHART_RANGE
  try {
    const range = window.localStorage.getItem(NAV_CHART_RANGE_KEY)
    return isNavChartRange(range) ? range : DEFAULT_NAV_CHART_RANGE
  } catch {
    return DEFAULT_NAV_CHART_RANGE
  }
}

const persistNavChartRange = (range) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(NAV_CHART_RANGE_KEY, range)
  } catch {}
}

const readNavHistoryInterval = () => {
  if (typeof window === 'undefined') return 'daily'
  try {
    const interval = window.localStorage.getItem(NAV_HISTORY_INTERVAL_KEY)
    return isNavHistoryInterval(interval) ? interval : 'daily'
  } catch {
    return 'daily'
  }
}

const persistNavHistoryInterval = (interval) => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(NAV_HISTORY_INTERVAL_KEY, interval)
  } catch {}
}


const fmt = (v, d = 2) => formatMoney(v, { digits: d, zeroIfInvalid: true })
// Risk ratios arrive rounded to two decimals. Show both, so a real zero reads
// "0.00" rather than a bare "0" that looks like missing data.
const fmtRatio = (v) => {
  const n = v == null || v === '' ? NaN : Number(v)
  return Number.isFinite(n) ? n.toFixed(2) : '—'
}
// Hover text for the chart's last point, which shows the Portfolio Value figure.
const navLiveNote = (point) => {
  if (point.source !== 'live') return ''
  if (point.recorded_close == null) return '<br><i>Live value, not yet recorded</i>'
  return `<br><i>Matches Portfolio Value. Recorded 4 PM close: ${fmt(point.recorded_close)}</i>`
}
const dripSharePrice = (h) => {
  const currentPrice = Number(h?.current_price || 0)
  if (currentPrice > 0) return currentPrice
  const currentValue = Number(h?.current_value || 0)
  const quantity = Number(h?.quantity || 0)
  return currentValue > 0 && quantity > 0 ? currentValue / quantity : 0
}
const sharesFromDrip = (income, h) => {
  const price = dripSharePrice(h)
  return price > 0 ? Number(income || 0) / price : 0
}
// Rows are shown as stored. A blank frequency means the holding pays nothing
// (a growth stock, a non-payer), so it renders as — rather than being defaulted
// to Monthly, which invented a cadence for securities that have no dividend.
const normalizeDashboardHoldings = (rows) => Array.isArray(rows) ? rows : []
const shortDate = (value) => {
  if (!value) return ''
  const d = new Date(`${value}T00:00:00`)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
}
// Date-only strings (YYYY-MM-DD) parse as UTC midnight, which can render a day
// early in negative-UTC timezones. Pin to local midnight so dates match the editor.
const exPaySortKey = (value) => {
  if (!value) return -1
  const m = String(value).match(/^(\d{1,2})\/(\d{1,2})\/(\d{2,4})$/)
  if (!m) {
    const d = new Date(value)
    return Number.isNaN(d.getTime()) ? -1 : d.getTime()
  }
  let year = parseInt(m[3], 10)
  if (year < 100) year += 2000
  return year * 10000 + parseInt(m[1], 10) * 100 + parseInt(m[2], 10)
}
const pct = (v) => (v == null || !Number.isFinite(Number(v)) ? '—' : (Number(v) * 100).toFixed(2) + '%')

// ── ETF closure risk (fund too small to be profitable for the issuer) ──────────
const CLOSURE_TIER = {
  high: { rank: 3, label: 'High', color: 'var(--neg)' },
  elevated: { rank: 2, label: 'Elevated', color: 'var(--warning-money)' },
  watch: { rank: 1, label: 'Watch', color: 'var(--warning-text)' },
  ok: { rank: 0, label: 'OK', color: 'var(--pos)' },
  new: { rank: -1, label: 'New', color: 'var(--text-dim)' },
  unknown: { rank: -1, label: '?', color: 'var(--text-dim)' },
}
const closureRank = (info) => CLOSURE_TIER[info?.tier]?.rank ?? -2
const isAtClosureRisk = (info) => ['watch', 'elevated', 'high'].includes(info?.tier)

// A warning banner the user can hide and re-open. `signature` identifies the
// current situation (e.g. the set of at-risk tickers or stale accounts). Most
// warnings open until dismissed; especially verbose warnings can opt into a
// compact initial state with `initiallyCollapsed`.
function DismissibleBanner({ storageKey, signature, collapsedContent, initiallyCollapsed = false, expandToken = 0, children }) {
  const [dismissedSig, setDismissedSig] = useState(() => {
    if (typeof window === 'undefined') return initiallyCollapsed ? signature : null
    try {
      const storedSignature = window.localStorage.getItem(storageKey)
      if (initiallyCollapsed && storedSignature !== signature) return signature
      return storedSignature
    } catch {
      return initiallyCollapsed ? signature : null
    }
  })
  const hide = () => {
    try { window.localStorage.setItem(storageKey, signature) } catch {}
    setDismissedSig(signature)
  }
  // A caller asking to see the details (Needs attention) opens the banner.
  const seenExpandToken = useRef(expandToken)
  useEffect(() => {
    if (!expandToken || expandToken === seenExpandToken.current) return
    seenExpandToken.current = expandToken
    try { window.localStorage.removeItem(storageKey) } catch {}
    setDismissedSig(null)
  }, [expandToken, storageKey])
  const show = () => {
    try { window.localStorage.removeItem(storageKey) } catch {}
    setDismissedSig(null)
  }
  if (signature && signature === dismissedSig) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '1rem', padding: '0.35rem 0.7rem', fontSize: '0.8rem', color: 'var(--text-dim)', border: '1px solid var(--border)', borderRadius: 6 }}>
        {collapsedContent}
        <button
          type="button"
          onClick={show}
          aria-label="Show warning details"
          style={{ background: 'transparent', border: 'none', cursor: 'pointer', color: 'var(--accent-bright)', fontWeight: 600, textDecoration: 'underline', padding: 0, fontSize: '0.8rem' }}
        >
          Show details
        </button>
      </div>
    )
  }
  return (
    <div className="alert alert-warning" style={{ marginBottom: '1rem', position: 'relative' }}>
      <button
        type="button"
        onClick={hide}
        title="Hide this warning (it returns on its own if the situation changes)"
        aria-label="Hide warning"
        style={{ position: 'absolute', top: '0.5rem', right: '0.6rem', background: 'transparent', border: 'none', cursor: 'pointer', color: 'var(--text-dim)', fontSize: '1.1rem', lineHeight: 1, padding: '0.15rem 0.35rem' }}
      >
        ✕
      </button>
      <div style={{ paddingRight: '1.5rem' }}>
        {children}
      </div>
    </div>
  )
}

const FORWARD_INCOME_TITLE = (
  'Every payment the Dividend Calendar expects over the next 12 months: each fund\'s latest declared '
  + 'distribution on its own pay dates (weekly funds 52 times, quarterly funds in their months), '
  + 'counting only shares held before each ex-date. A one-off special counts once, not every month.'
)

const CURRENT_MONTH_CALENDAR_TITLE = (
  'This month on the Dividend Calendar: payments already recorded plus every payment still scheduled, '
  + 'each at the fund\'s latest declared distribution for the shares held before its ex-date.'
)

function localMonthKey(date = new Date()) {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`
}

function SummaryCard({ label, value, sub, note, color, className, title, action }) {
  return (
    <div className={`summary-card ${className || ''}`} title={title} style={title ? { cursor: 'help' } : undefined}>
      <div className="summary-label">{label}{title && <span aria-hidden="true" style={{ marginLeft: 4, opacity: 0.8 }}>ⓘ</span>}</div>
      <div className="summary-value" style={{ ...(color ? { color } : {}), ...(typeof value === 'string' || typeof value === 'number' ? { '--value-chars': String(value).length } : {}) }}>{value}</div>
      {sub && <div className="summary-sub">{sub}</div>}
      {note && <div className="summary-sub">{note}</div>}
      {action && <div style={{ marginTop: '0.45rem' }}>{action}</div>}
    </div>
  )
}


function BenchmarkBetaCard({ benchmark, onBenchmarkChange, beta, exposure }) {
  const options = [
    { key: 'sp500', label: 'S&P 500' },
    { key: 'nasdaq', label: 'Nasdaq' },
  ]
  const benchmarkLabel = options.find(option => option.key === benchmark)?.label || 'benchmark'
  const betaNumber = beta == null ? null : Number(beta)
  const value = betaNumber == null || !Number.isFinite(betaNumber) ? '--' : `${betaNumber.toFixed(2)}x`
  const relativeMovePct = betaNumber == null || !Number.isFinite(betaNumber) ? null : betaNumber * 100
  const onePctMove = exposure == null || !Number.isFinite(Number(exposure)) ? null : exposure * 0.01
  const betaBucket = betaNumber == null || !Number.isFinite(betaNumber)
    ? null
    : betaNumber < 0.5
      ? 'Below conservative income'
      : betaNumber <= 0.7
        ? 'Conservative income'
        : betaNumber <= 0.9
          ? 'Balanced income'
          : betaNumber <= 1.15
            ? 'Aggressive income'
            : 'Very aggressive income'

  return (
    <div
      className="summary-card summary-card-beta"
      title="Portfolio beta compares the portfolio's return sensitivity to the selected benchmark."
    >
      <div className="summary-label-row">
        <div className="summary-label">Portfolio Beta</div>
        <div className="benchmark-toggle" aria-label="Beta benchmark">
          {options.map(option => (
            <button
              key={option.key}
              type="button"
              className={benchmark === option.key ? 'active' : ''}
              onClick={() => onBenchmarkChange(option.key)}
            >
              {option.label}
            </button>
          ))}
        </div>
      </div>
      <div className="summary-value" style={{ '--value-chars': String(value).length }}>{value}</div>
      {relativeMovePct == null ? (
        <div className="summary-sub">Relative move unavailable</div>
      ) : (
        <>
          <div className="summary-sub">{betaBucket}</div>
          <div className="summary-sub">~{relativeMovePct.toFixed(0)}% of {benchmarkLabel} moves</div>
          {onePctMove != null && <div className="summary-sub">~{fmt(onePctMove, 0)} per 1% benchmark move</div>}
        </>
      )}
    </div>
  )
}

const ACCOUNT_ALPHA_BENCHMARK_LABELS = { SPY: 'S&P 500', QQQ: 'Nasdaq-100' }

const signedPct = (fraction, digits = 2) => {
  const value = Number(fraction) * 100
  if (!Number.isFinite(value)) return '--'
  return `${value > 0 ? '+' : ''}${value.toFixed(digits)}%`
}

// Rendered only when the backend says the data supports the number: the
// account's alpha needs its deposits and withdrawals, so a portfolio without
// an imported activity history shows nothing rather than a misleading figure.
function AccountAlphaCard({ data }) {
  const alpha = Number(data.alpha)
  const benchmark = ACCOUNT_ALPHA_BENCHMARK_LABELS[data.benchmark] || data.benchmark
  return (
    <SummaryCard
      className="summary-card-account-alpha"
      label="Account Alpha"
      value={`${signedPct(alpha)}/yr`}
      color={alpha > 0 ? 'var(--pos)' : alpha < 0 ? 'var(--neg)' : undefined}
      sub={`Account ${signedPct(data.account_return)} vs ${data.benchmark} ${signedPct(data.benchmark_return)}`}
      note={`β ${Number(data.beta).toFixed(2)} vs ${benchmark} · ${formatPerformanceRange(data.start_date, data.end_date)}`}
      title={
        'Annualized return the whole account earned beyond what its market exposure (beta) explains, '
        + 'after removing deposits and withdrawals. See "Understanding Account Alpha" below.'
      }
    />
  )
}

function loadDashboardWeek(pf) {
  const localToday = isoDate(new Date())
  const firstMonth = localToday.slice(0, 7)
  return pf(`/api/div-calendar?month=${encodeURIComponent(firstMonth)}`)
    .then(safeJson)
    .then(first => {
      const today = first.today || localToday
      const extraMonths = monthKeysForWeek(today).filter(month => month !== firstMonth)
      if (!extraMonths.length) {
        return { today, payments: first.payments || [] }
      }
      return Promise.all(
        extraMonths.map(month => (
          pf(`/api/div-calendar?month=${encodeURIComponent(month)}`).then(safeJson)
        )),
      ).then(more => ({
        today,
        payments: (first.payments || []).concat(...more.map(data => data.payments || [])),
      }))
    })
}

function UpcomingDividends({ payments, today, loading }) {
  const cells = useMemo(
    () => buildWeekCells(today || isoDate(new Date()), payments),
    [today, payments],
  )
  const totalEst = weekPaymentTotal(cells)
  const weekStart = cells[0]?.date
  const weekEnd = cells[6]?.date
  const rangeLabel = weekStart && weekEnd
    ? `${weekStart.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })} – ${weekEnd.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}`
    : ''
  const paymentCount = cells.reduce((sum, cell) => sum + cell.payments.length, 0)

  return (
    <div className="upcoming-dividends card dash-week-calendar">
      <div className="dash-week-head">
        <div>
          <h3>Upcoming Dividends This Week</h3>
          {rangeLabel && <p>Expected pay dates for {rangeLabel}</p>}
        </div>
        <div className="dash-week-head-meta">
          {paymentCount > 0 && (
            <span className="dash-week-total">Est. Total: {fmt(totalEst)}</span>
          )}
          <NavLink to="/div-calendar" className="dash-week-link">Open Month calendar</NavLink>
        </div>
      </div>
      {loading && paymentCount === 0 ? (
        <p className="dc-month-empty">Loading this week&apos;s payment schedule...</p>
      ) : (
        <>
          <DividendWeekGrid
            cells={cells}
            today={today}
            ariaLabel={`Dividend payments for the week of ${rangeLabel}`}
          />
          {!loading && paymentCount === 0 && (
            <p className="dash-week-empty">No dividend payments scheduled this calendar week.</p>
          )}
        </>
      )}
    </div>
  )
}

// The first screen offers the ranges people check most as buttons; the rest
// (1D, 7D, the multi-year spans, Open G/L, Custom) sit in a "More" menu.
const PRIMARY_PERIOD_KEYS = ['1m', '3m', 'ytd', '1y', 'all']
const PRIMARY_PERIODS = PERFORMANCE_PERIODS.filter(option => PRIMARY_PERIOD_KEYS.includes(option.key))
const SECONDARY_PERIODS = PERFORMANCE_PERIODS.filter(option => !PRIMARY_PERIOD_KEYS.includes(option.key))

// Below-the-fold sections open and close from their header, which carries a
// one-line summary so a closed section still shows its key numbers. Each
// section remembers its state. Closed sections stay mounted (a <details> body
// is only hidden), so tables keep their sorting and filters; a chart drawn
// while hidden is resized when its section opens.
const SECTION_OPEN_KEY_PREFIX = 'dashboard_section_open_v1_'

const readSectionOpen = (id, fallback) => {
  if (typeof window === 'undefined') return fallback
  try {
    const saved = window.localStorage.getItem(`${SECTION_OPEN_KEY_PREFIX}${id}`)
    return saved == null ? fallback : saved === '1'
  } catch {
    return fallback
  }
}

function DashSection({ id, title, summary, defaultOpen = false, children }) {
  const [open, setOpen] = useState(() => readSectionOpen(id, defaultOpen))
  const onToggle = (event) => {
    const next = event.currentTarget.open
    if (next === open) return
    setOpen(next)
    try {
      window.localStorage.setItem(`${SECTION_OPEN_KEY_PREFIX}${id}`, next ? '1' : '0')
    } catch {
      // Keep the choice for this visit when storage is blocked.
    }
    if (next) window.requestAnimationFrame(() => window.dispatchEvent(new Event('resize')))
  }
  return (
    <details className="dash-section" id={`dash-${id}`} open={open} onToggle={onToggle}>
      <summary className="dash-section-summary">
        <span className="dash-section-chevron" aria-hidden="true">▸</span>
        <h2 className="dash-section-title">{title}</h2>
        {summary && <span className="dash-section-glance">{summary}</span>}
      </summary>
      <div className="dash-section-body">{children}</div>
    </details>
  )
}

const monthShort = key => new Date(`${key}-01T00:00:00`).toLocaleDateString(undefined, { month: 'short' })
const monthLong = key => new Date(`${key}-01T00:00:00`).toLocaleDateString(undefined, { month: 'short', year: 'numeric' })
const signedMoney = value => formatMoney(value, { signed: true, digits: 0 })

// Dividends received in the last 12 complete months beside the same months a
// year earlier (/api/income-trend). Only accounts imported back to the start
// of the earlier year are compared; the rest are named under the chart.
function IncomeTrendCard({ trend, isDark }) {
  const chartRef = useRef(null)
  const months = trend?.available ? trend.months : null
  useEffect(() => {
    const el = chartRef.current
    if (!el || !window.Plotly || !months?.length) return undefined
    const ct = chartTheme(isDark)
    const labels = months.map(m => monthShort(m.month))
    const prior = {
      x: labels,
      y: months.map(m => m.prior),
      type: 'bar',
      name: 'Year before',
      marker: { color: isDark ? '#5b6b84' : '#a3adbb' },
      customdata: months.map(m => monthLong(m.prior_month)),
      hovertemplate: '%{customdata}: $%{y:,.2f}<extra></extra>',
    }
    const current = {
      x: labels,
      y: months.map(m => m.current),
      type: 'bar',
      name: 'Last 12 months',
      marker: { color: isDark ? '#4dff91' : '#15803d' },
      customdata: months.map(m => [
        monthLong(m.month),
        m.current_estimated > 0.005 ? `<br><i>Includes ${fmt(m.current_estimated)} estimated</i>` : '',
      ]),
      hovertemplate: '%{customdata[0]}: $%{y:,.2f}%{customdata[1]}<extra></extra>',
    }
    const layout = {
      template: ct.template,
      paper_bgcolor: ct.paper,
      plot_bgcolor: ct.plot,
      barmode: 'group',
      bargap: 0.25,
      height: 240,
      margin: { l: 60, r: 10, t: 10, b: 30 },
      font: { color: ct.font },
      legend: { orientation: 'h', x: 0, y: 1.12, font: { color: ct.font } },
      xaxis: { color: ct.font, gridcolor: ct.grid, fixedrange: true },
      yaxis: { color: ct.font, gridcolor: ct.grid, tickprefix: '$', fixedrange: true },
      hovermode: 'x unified',
    }
    try {
      window.Plotly.newPlot(el, [prior, current], layout, { responsive: true, displayModeBar: false })
        .catch(err => console.warn('Unable to render the income trend chart', err))
    } catch (err) {
      console.warn('Unable to render the income trend chart', err)
    }
    return () => {
      try { window.Plotly.purge(el) } catch { /* cleanup only */ }
    }
  }, [months, isDark])

  const excluded = trend?.excluded_accounts || []
  return (
    <div
      className="card dash-income-trend"
      title="Dividends received, compared month by month with the same month a year earlier. Growth includes income from money added and from reinvested distributions, not only distribution raises."
    >
      <div className="dash-income-trend-head">
        <h3>Income vs last year</h3>
        {trend?.available && (
          <span className="dash-income-trend-range">
            {monthLong(trend.months[0].month)} – {monthLong(trend.months[trend.months.length - 1].month)}
            {' vs '}
            {monthLong(trend.months[0].prior_month)} – {monthLong(trend.months[trend.months.length - 1].prior_month)}
          </span>
        )}
      </div>
      {!trend ? (
        <p className="dash-side-empty">Loading dividend history…</p>
      ) : !trend.available ? (
        <p className="dash-side-empty">{trend.reason || 'Income history is not available.'}</p>
      ) : (
        <>
          <div className="dash-income-trend-totals">
            <span>
              <span className="dash-glance-label">Last 12 months</span>
              <strong style={{ color: 'var(--pos)' }}>{fmt(trend.current_total, 0)}</strong>
            </span>
            <span>
              <span className="dash-glance-label">Year before</span>
              <strong>{fmt(trend.prior_total, 0)}</strong>
            </span>
            <span>
              <span className="dash-glance-label">Change</span>
              <strong style={{ color: trend.change >= 0 ? 'var(--pos)' : 'var(--neg)' }}>
                {signedMoney(trend.change)} ({signedPct(trend.change_pct, 1)})
              </strong>
            </span>
          </div>
          <div ref={chartRef} />
        </>
      )}
      {trend?.available && (excluded.length > 0 || trend.estimated_total > 0.005) && (
        <p className="tr-note dash-income-trend-note">
          {excluded.length > 0 && (
            <>
              Leaves out {excluded.map(account => (
                account.history_starts
                  ? `${account.name} (history starts ${formatPerformanceDate(account.history_starts)})`
                  : account.name
              )).join(', ')}: {excluded.length === 1 ? 'its' : 'their'} imported dividends don&apos;t reach back a full two years.{' '}
            </>
          )}
          {trend.estimated_total > 0.005 && (
            <>Includes {fmt(trend.estimated_total)} of refresh estimates for payments after the last broker import.</>
          )}
        </p>
      )}
    </div>
  )
}

// One fact in a section header; tone colors the value.
function Glance({ label, value, tone }) {
  if (value == null || value === '') return null
  return (
    <span className="dash-glance-item">
      {label && <span className="dash-glance-label">{label}</span>}
      <span className={tone ? `dash-glance-value is-${tone}` : 'dash-glance-value'}>{value}</span>
    </span>
  )
}

// Top of the Action Center, beside the chart. Hovering an item shows its full
// detail; the link opens the page that fixes it.
// Action Center items whose details are on this page rather than another one.
const ATTENTION_IN_PAGE = {
  'etf-closure-risk': { target: 'closure', label: 'Show closure details' },
  'nav-erosion-high': { target: 'nav', label: 'Review NAV assessment' },
}

function AttentionPanel({ items, totalCount, loading, onShowInPage }) {
  const [openId, setOpenId] = useState(null)
  return (
    <div className="card dash-attention">
      <div className="dash-side-head">
        <h3>Needs attention</h3>
        {totalCount > 0 && (
          <NavLink to="/action-center">All {totalCount} →</NavLink>
        )}
      </div>
      {loading ? (
        <p className="dash-side-empty">Checking the Action Center…</p>
      ) : items.length === 0 ? (
        <p className="dash-side-empty">Nothing is flagged right now.</p>
      ) : (
        <ul className="dash-attention-list">
          {items.map(item => {
            const title = convertMoneyText(item.title || '')
            const detail = convertMoneyText(item.detail || '')
            const expanded = openId === item.id
            const inPage = ATTENTION_IN_PAGE[item.id]
            const route = item.route && item.route !== '/' ? item.route : null
            return (
              <li
                key={item.id}
                className={`dash-attention-item is-${item.priority || 'info'}${expanded ? ' is-open' : ''}`}
              >
                <button
                  type="button"
                  className="dash-attention-toggle"
                  aria-expanded={expanded}
                  onClick={() => setOpenId(expanded ? null : item.id)}
                >
                  <span className="dash-attention-dot" aria-hidden="true" />
                  <span className="dash-attention-title">{title}</span>
                  {detail && <span className="dash-attention-detail">{detail}</span>}
                </button>
                {expanded && (inPage || route) && (
                  <div className="dash-attention-actions">
                    {inPage ? (
                      <button type="button" className="btn btn-sm" onClick={() => onShowInPage(inPage.target)}>
                        {inPage.label} ↓
                      </button>
                    ) : (
                      <NavLink className="btn btn-sm" to={route}>
                        {item.cta || 'Open'} →
                      </NavLink>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

// This week's expected payments at a glance; the day-by-day grid is in the
// Income section below.
function WeekGlance({ payments, today, loading }) {
  const rows = useMemo(() => buildWeekCells(today || isoDate(new Date()), payments)
    .flatMap(cell => cell.payments.map(ev => ({
      date: cell.date,
      ticker: ev.ticker || '?',
      amount: calendarPaymentIncome(ev),
    }))), [today, payments])
  const total = rows.reduce((sum, row) => sum + row.amount, 0)
  const largest = [...rows].sort((a, b) => b.amount - a.amount).slice(0, 3)
  return (
    <div className="card dash-week-glance">
      <div className="dash-side-head">
        <h3>This week</h3>
        <NavLink to="/div-calendar">Calendar →</NavLink>
      </div>
      {loading && rows.length === 0 ? (
        <p className="dash-side-empty">Loading this week&apos;s payments…</p>
      ) : rows.length === 0 ? (
        <p className="dash-side-empty">No dividend payments expected this week.</p>
      ) : (
        <>
          <div className="dash-week-glance-total">
            {fmt(total)}
            <span>expected from {rows.length} payment{rows.length === 1 ? '' : 's'}</span>
          </div>
          <ul className="dash-week-glance-list" aria-label="Largest payments this week">
            {largest.map((row, index) => (
              <li key={`${row.ticker}-${index}`}>
                <span className="day">{row.date.toLocaleDateString(undefined, { weekday: 'short' })}</span>
                <strong>{row.ticker}</strong>
                <span className="amt">{fmt(row.amount)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}

const signedQuotePct = (value) => {
  const n = value == null ? NaN : Number(value)
  return Number.isFinite(n) ? `${n >= 0 ? '+' : ''}${n.toFixed(2)}%` : 'Unavailable'
}
const quotePctColor = (value) => {
  const n = value == null ? NaN : Number(value)
  if (!Number.isFinite(n)) return 'var(--text-dim)'
  return n >= 0 ? 'var(--pos)' : 'var(--neg)'
}

function MarketGlance({ sp500 }) {
  const price = sp500?.price != null && Number.isFinite(Number(sp500.price))
    ? Number(sp500.price).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : null
  return (
    <div className="card dash-market-glance">
      <div className="dash-side-head">
        <h3>Markets</h3>
      </div>
      {price && (
        <p className="dash-market-quote" title="S&P 500 index level. Day and YTD are price change only, without dividends.">
          <strong>S&amp;P 500</strong> {price}{' '}
          <span style={{ color: quotePctColor(sp500.day_pct) }}>Day {signedQuotePct(sp500.day_pct)}</span>
          {' · '}
          <span style={{ color: quotePctColor(sp500.ytd_pct) }}>YTD {signedQuotePct(sp500.ytd_pct)}</span>
        </p>
      )}
      <div className="dash-market-links">
        <NavLink to="/market-snapshot" className="btn" title="Today's indexes, VIX, rates, dollar, gold, silver, oil, Bitcoin and sectors at a glance">
          Market Snapshot
        </NavLink>
        <NavLink to="/financial-news" className="btn" title="Live headlines from major newswires, the Fed and the SEC, with stories about your holdings and watchlist flagged">
          News
        </NavLink>
        <NavLink to="/macro-dashboard?tab=consensus" className="btn" title="Risk-on, neutral, and risk-off votes from six market readings, combined into one consensus">
          Risk Consensus
        </NavLink>
        <NavLink to="/options-positioning" className="btn" title="Options Positioning for SPY, QQQ, IWM and DIA: gamma and open-interest walls, how many days each is good for, and the market outlook">
          Index Options Walls
        </NavLink>
      </div>
    </div>
  )
}

// Per-holding pieces behind the Portfolio overview's two return views. Price
// return is just value − invested; total return adds lifetime dividends and
// gains already realized on trimmed shares, over the same invested-cost floor
// the holdings table uses (see backend _apply_basis_mode_to_holdings).
// ttm is the /api/holdings/ttm-income payload (or null): trailing-12-month
// dividend income per held ticker, behind the overview's Income column.
const overviewReturnParts = (h, ttm = null) => {
  const ttmKey = String(h?.ticker || '').trim().toUpperCase()
  const value = Number(h?.current_value) || 0
  const invested = Number(h?.purchase_value) || 0
  // Use the backend's gain_or_loss (recomputed against the selected basis) so
  // these rows match the holdings table exactly; value − invested drifts by a
  // few cents because price_paid is stored rounded.
  const gain = invested > 0 && Number.isFinite(Number(h?.gain_or_loss))
    ? Number(h.gain_or_loss)
    : value - invested
  return {
    value,
    invested,
    gain,
    income: Number(h?.total_return_divs_component ?? h?.total_divs_received) || 0,
    realized: Number(h?.total_return_realized_component) || 0,
    trBasis: Number(h?.total_return_basis || h?.purchase_value) || 0,
    quantity: Number(h?.quantity) || 0,
    // Combined Owner/aggregate views name each account behind the summed share
    // count; single portfolios leave this empty and the rollover stays off.
    quantityAccounts: Array.isArray(h?.quantity_accounts) ? h.quantity_accounts : [],
    ttmIncome: Number(ttm?.by_ticker?.[ttmKey]) || 0,
    ttmEstimated: Number(ttm?.estimated_by_ticker?.[ttmKey]) || 0,
    // What the shares held now are projected to pay (the holding's own
    // estimate), next to the TTM income actually received.
    projectedMonthly: Number(h?.approx_monthly_income) || 0,
    projectedAnnual: Number(h?.estim_payment_per_year) || (Number(h?.approx_monthly_income) || 0) * 12,
  }
}

const addReturnParts = (bucket, parts) => {
  bucket.value += Number(parts.value) || 0
  bucket.invested += Number(parts.invested) || 0
  bucket.gain += Number(parts.gain ?? ((Number(parts.value) || 0) - (Number(parts.invested) || 0))) || 0
  bucket.income += Number(parts.income) || 0
  bucket.realized += Number(parts.realized) || 0
  bucket.trBasis += Number(parts.trBasis) || Number(parts.invested) || 0
  bucket.quantity += Number(parts.quantity) || 0
  bucket.ttmIncome += Number(parts.ttmIncome) || 0
  bucket.ttmEstimated += Number(parts.ttmEstimated) || 0
  bucket.projectedMonthly += Number(parts.projectedMonthly) || 0
  bucket.projectedAnnual += Number(parts.projectedAnnual) || 0
  bucket.count += 1
  return bucket
}

const emptyReturnBucket = (name, extras = {}) => ({
  name,
  value: 0,
  invested: 0,
  gain: 0,
  income: 0,
  realized: 0,
  trBasis: 0,
  quantity: 0,
  quantityAccounts: [],
  ttmIncome: 0,
  ttmEstimated: 0,
  projectedMonthly: 0,
  projectedAnnual: 0,
  count: 0,
  isTicker: false,
  ...extras,
})

const sumReturnParts = (name, items, extras = {}) => (
  items.reduce(addReturnParts, emptyReturnBucket(name, extras))
)

const formatOverviewShares = (value) => {
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return n.toLocaleString(undefined, { maximumFractionDigits: 3 })
}

// Native title rollover naming each portfolio behind a combined share total —
// same pattern as CommonInfo's realized_all_time_accounts hover.
const sharesBreakdownTitle = (g) => {
  const accounts = Array.isArray(g?.quantityAccounts) ? g.quantityAccounts : []
  if (accounts.length < 2) return undefined
  const lines = [`${formatOverviewShares(g.quantity)} shares total:`]
  accounts.forEach(account => {
    lines.push(`  ${account.account}: ${formatOverviewShares(account.quantity)}`)
  })
  return lines.join('\n')
}

// Gain shown for one row, in the selected mode. Groups cached before this
// feature existed have no income/basis fields, so both fall back to the
// price-return numbers rather than rendering blanks.
const groupGain = (g, mode) => {
  const priceGain = Number(g.gain ?? ((Number(g.value) || 0) - (Number(g.invested) || 0))) || 0
  if (mode !== 'total') {
    const basis = Number(g.invested) || 0
    return { gain: priceGain, income: 0, realized: 0, pct: basis ? (priceGain / basis) * 100 : 0 }
  }
  const income = Number(g.income) || 0
  const realized = Number(g.realized) || 0
  const basis = Number(g.trBasis) || Number(g.invested) || 0
  const gain = priceGain + income + realized
  return { gain, income, realized, pct: basis ? (gain / basis) * 100 : 0 }
}

const DONUT_COLORS = [
  '#4fc3f7', '#81c784', '#ffb74d', '#e57373', '#ba68c8',
  '#4dd0e1', '#aed581', '#fff176', '#f06292', '#7986cb',
  '#90a4ae', '#a1887f',
]

// Sub-category filter values beyond a real sub-category id: every holding in
// the category, or only the ones not in any sub-category.
// Sub-categories nest to any depth; "direct:<id>" is the holdings sitting
// directly in sub-category <id> rather than in one nested inside it.
const OVERVIEW_SUB_ALL = 'all'
const OVERVIEW_SUB_UNASSIGNED = 'unassigned'
const OVERVIEW_SUB_DIRECT = 'direct:'
const isOverviewSubSpecial = value => value === OVERVIEW_SUB_ALL
  || value === OVERVIEW_SUB_UNASSIGNED
  || (typeof value === 'string' && value.startsWith(OVERVIEW_SUB_DIRECT))

const OVERVIEW_SORT_STORAGE_KEY = 'dashboard.portfolioOverviewSort'
const OVERVIEW_SORT_KEYS = ['name', 'income', 'projected', 'value', 'gain', 'target', 'allocation', 'diff']
const DEFAULT_OVERVIEW_SORT = { key: 'value', direction: 'desc' }

function PortfolioOverview({ groups, categories, totalValue, income, categoryId, subcategoryId, onFilterChange, returnMode, onReturnModeChange }) {
  const chartRef = React.useRef(null)
  const { isDark } = useTheme()
  const catId = categoryId ?? null
  const subId = subcategoryId ?? null

  const selectedCat = useMemo(
    () => (categories && catId != null ? categories.find(c => String(c.id) === String(catId)) : null),
    [categories, catId]
  )

  // The selected category's sub-categories as a tree (any depth), with each
  // branch's value, TTM income and projected income rolled up.
  const tree = useMemo(() => {
    if (!selectedCat) return null
    const t = rollUpCategoryTree(selectedCat.subcategories, selectedCat.tickers, { valueKey: 'value', incomeKey: 'ttmIncome' })
    const sum = (rows, key) => rows.reduce((total, r) => total + (Number(r?.[key]) || 0), 0)
    t.byId.forEach(node => {
      node.projectedMonthly = sum(node.all, 'projectedMonthly')
      node.projectedAnnual = sum(node.all, 'projectedAnnual')
    })
    return t
  }, [selectedCat])
  const nodeFor = useCallback(
    id => (tree && id != null ? tree.byId.get(String(id)) || null : null),
    [tree],
  )
  const directNodeId = typeof subId === 'string' && subId.startsWith(OVERVIEW_SUB_DIRECT)
    ? subId.slice(OVERVIEW_SUB_DIRECT.length)
    : null
  const directNode = directNodeId != null ? nodeFor(directNodeId) : null
  const selectedNode = selectedCat && subId != null && !isOverviewSubSpecial(subId) ? nodeFor(subId) : null
  const pathLabel = (node) => [selectedCat?.name, ...(node.path || []).map(p => p.name), node.name].join(' › ')

  // Groups actually shown in the donut + table, derived from the active filter.
  // Top level → one slice per category. Drill into a category or a
  // sub-category → the sub-categories inside it (plus a bucket for holdings
  // sitting directly in it); a level with nothing nested → its holdings.
  // "All holdings" / "Not in a sub-category" list a category's holdings.
  // Each row's pathIds are the sub-categories whose share it also shows.
  const displayGroups = useMemo(() => {
    if (!selectedCat) {
      // Groups cached before rows carried their category id match by name.
      return (groups || []).map(g => (g.categoryId != null || !categories
        ? g
        : { ...g, categoryId: categories.find(c => c.name === g.name)?.id ?? null }))
    }
    const byValue = (a, b) => b.value - a.value
    const tickerNode = t => (t?.subcategory_id == null ? null : tree.byId.get(String(t.subcategory_id)) || null)
    const positions = (tickers) => tickers
      .map(t => {
        const node = tickerNode(t)
        return sumReturnParts(t.ticker, [t], {
          isTicker: true,
          quantityAccounts: Array.isArray(t.quantityAccounts) ? t.quantityAccounts : [],
          subId: node?.id ?? null,
          pathIds: node ? [...node.path.map(n => n.id), node.id] : [],
        })
      })
      .sort(byValue)
    const branches = (children, extra) => [
      ...children.map(child => sumReturnParts(child.name, child.all, {
        subId: child.id,
        pathIds: child.path.map(n => n.id),
      })),
      ...(extra ? [extra] : []),
    ].filter(g => g.count > 0).sort(byValue)

    if (subId === OVERVIEW_SUB_ALL) return positions(selectedCat.tickers)
    if (subId === OVERVIEW_SUB_UNASSIGNED) return positions(tree.unassigned)
    if (directNodeId != null) return directNode ? positions(directNode.direct) : []
    if (subId != null) {
      const node = nodeFor(subId)
      if (!node) return []
      if (!node.children.length) return positions(node.direct)
      const direct = node.direct.length
        ? sumReturnParts(`Directly in ${node.name}`, node.direct, {
          subId: `${OVERVIEW_SUB_DIRECT}${node.id}`,
          pathIds: [...node.path.map(n => n.id), node.id],
        })
        : null
      return branches(node.children, direct)
    }
    if (tree.roots.length) {
      const unassigned = tree.unassigned.length
        ? sumReturnParts('Unassigned', tree.unassigned, { subId: OVERVIEW_SUB_UNASSIGNED, pathIds: [] })
        : null
      return branches(tree.roots, unassigned)
    }
    return positions(selectedCat.tickers)
  }, [groups, categories, selectedCat, subId, tree, nodeFor, directNode, directNodeId])

  // Value and TTM income of the selected category: the denominators behind
  // "% of <category>" on every row below the top level.
  const catTotals = useMemo(() => {
    if (!selectedCat) return null
    const sum = key => selectedCat.tickers.reduce((total, t) => total + (Number(t[key]) || 0), 0)
    return { value: sum('value'), income: sum('ttmIncome') }
  }, [selectedCat])

  // Target ring only makes sense at the top level (sub-categories / holdings
  // have no allocation targets).
  const atTopLevel = !selectedCat
  const hasTargets = atTopLevel && displayGroups.some(g => g.target_pct != null)
  const totalTarget = atTopLevel ? displayGroups.reduce((s, g) => s + (Number(g.target_pct) || 0), 0) : 0
  const showTargetRing = hasTargets && totalTarget > 0

  // Income column: each row's share of trailing-12-month dividend income.
  // The denominator is the whole account's TTM income from the backend (every
  // held ticker, categorized or not), never the sum of the rows on screen, so
  // drilled-in rows add up to their parent's share rather than to 100%.
  const incomeTotal = Number(income?.total) || 0
  const hasIncome = income != null && incomeTotal > 0

  // Every row lists its share of each level above it, each one labeled:
  // the portfolio, the category, then every sub-category down to the row.
  // Allocation uses value; Income uses TTM income.
  const levelsFor = (pathIds, field) => {
    const levels = [{ label: 'portfolio', total: field === 'value' ? totalValue : incomeTotal }]
    if (!selectedCat || !catTotals) return levels
    levels.push({ label: selectedCat.name, total: catTotals[field] })
    ;(pathIds || []).forEach(id => {
      const node = nodeFor(id)
      if (node) levels.push({ label: node.name, total: field === 'value' ? node.value : node.income })
    })
    return levels
  }
  const rowLevels = (g, field) => levelsFor(g.pathIds, field)

  // The group the rows on screen make up, and its own labeled shares. The
  // displayed rows sum to it in every drill-down case.
  const parentValue = atTopLevel ? 0 : displayGroups.reduce((s, g) => s + (Number(g.value) || 0), 0)
  const parentName = !selectedCat
    ? null
    : selectedNode
      ? pathLabel(selectedNode)
      : directNode
        ? `${pathLabel(directNode)} (not in a sub-category inside it)`
        : subId === OVERVIEW_SUB_UNASSIGNED
          ? `${selectedCat.name} (not in a sub-category)`
          : selectedCat.name
  const parentPathIds = selectedNode
    ? selectedNode.path.map(n => n.id)
    : directNode
      ? [...directNode.path.map(n => n.id), directNode.id]
      : []
  const parentShares = atTopLevel ? [] : shareLines(parentValue, (() => {
    const levels = levelsFor(parentPathIds, 'value')
    // The category's own share of itself is always 100%; leave it out.
    return selectedNode || directNode || subId === OVERVIEW_SUB_UNASSIGNED ? levels : levels.slice(0, 1)
  })())
  const parentProjected = atTopLevel ? 0 : displayGroups.reduce((s, g) => s + (Number(g.projectedMonthly) || 0), 0)

  // One level up from where you are.
  const upTarget = !selectedCat || subId == null
    ? null
    : selectedNode
      ? { sub: selectedNode.parent_id ?? null, name: selectedNode.path.length ? selectedNode.path[selectedNode.path.length - 1].name : selectedCat.name }
      : directNode
        ? { sub: directNode.id, name: directNode.name }
        : { sub: null, name: selectedCat.name }

  // Clicking a category or sub-category row opens it (its sub-categories, or
  // its holdings when nothing is nested inside). Holdings are the bottom.
  const drillTarget = (g) => {
    if (!selectedCat) return g.categoryId != null ? { cat: g.categoryId, sub: null } : null
    if (!g.isTicker && g.subId != null) return { cat: selectedCat.id, sub: g.subId }
    return null
  }

  // Table sort. The donut keeps value order (and each row keeps its donut
  // color), so re-sorting the table never reshuffles the chart.
  const [sort, setSort] = useState(() => normalizeSort(
    readStoredJson(OVERVIEW_SORT_STORAGE_KEY, null),
    OVERVIEW_SORT_KEYS,
    DEFAULT_OVERVIEW_SORT,
  ))
  const onSort = (key) => setSort(prev => {
    const next = nextSort(prev, key, { textKeys: ['name'] })
    writeStoredJson(OVERVIEW_SORT_STORAGE_KEY, next)
    return next
  })
  const colorByRow = new Map(displayGroups.map((g, i) => [g, DONUT_COLORS[i % DONUT_COLORS.length]]))
  const allocOf = g => (totalValue ? (Number(g.value) || 0) / totalValue * 100 : 0)
  const tableRows = sortRows(displayGroups, sort, {
    name: g => g.name,
    income: g => Number(g.ttmIncome) || 0,
    projected: g => Number(g.projectedMonthly) || 0,
    value: g => Number(g.value) || 0,
    gain: g => groupGain(g, returnMode).gain,
    target: g => (g.target_pct == null ? null : Number(g.target_pct)),
    allocation: allocOf,
    diff: g => (g.target_pct == null || !(Number(g.target_pct) > 0) ? null : allocOf(g) - Number(g.target_pct)),
  })
  const incomeTitle = income
    ? `Share of trailing-12-month dividend income (${income.start_date} to ${income.end_date}) from the positions held now. `
      + 'Recorded broker payments, plus the estimated run-rate prorated over days an account\'s imports do not cover yet. '
      + `Account total: ${fmt(incomeTotal)}.`
    : 'Trailing-12-month dividend income is not available for this view.'

  useEffect(() => {
    if (!displayGroups.length || !window.Plotly || !chartRef.current) return
    const labels = displayGroups.map(g => g.name)
    const values = displayGroups.map(g => g.value)
    const colors = displayGroups.map((_, i) => DONUT_COLORS[i % DONUT_COLORS.length])

    const traces = []

    if (showTargetRing) {
      const sliceLabels = [], sliceValues = [], sliceColors = [], sliceHovers = []
      const toRgba = (hex, a) => {
        const r = parseInt(hex.slice(1,3),16), g2 = parseInt(hex.slice(3,5),16), b = parseInt(hex.slice(5,7),16)
        return `rgba(${r},${g2},${b},${a})`
      }
      displayGroups.forEach((g, i) => {
        const color = DONUT_COLORS[i % DONUT_COLORS.length]
        const actualPct = totalValue ? (g.value / totalValue) * 100 : 0
        const targetPct = Number(g.target_pct) || 0
        const gap = Math.max(0, targetPct - actualPct)
        sliceLabels.push(g.name)
        sliceValues.push(actualPct)
        sliceColors.push(color)
        sliceHovers.push(`${g.name}: ${actualPct.toFixed(1)}% actual` + (targetPct ? ` (${targetPct}% target)` : ''))
        if (gap > 0) {
          sliceLabels.push(g.name + ' (under)')
          sliceValues.push(gap)
          sliceColors.push(toRgba(color, 0.25))
          sliceHovers.push(`${g.name}: ${gap.toFixed(1)}% under target`)
        }
      })
      traces.push({
        labels: sliceLabels, values: sliceValues,
        type: 'pie', hole: 0.55,
        marker: { colors: sliceColors, line: { color: chartTheme(isDark).surface, width: 1.5 } },
        textinfo: 'none',
        hovertemplate: '%{customdata}<extra></extra>',
        customdata: sliceHovers,
        sort: false,
      })
    } else {
      traces.push({
        labels, values,
        type: 'pie', hole: 0.55,
        marker: { colors },
        textinfo: 'none',
        hovertemplate: '%{label}: $%{value:,.2f}<br>%{percent}<extra></extra>',
        sort: false,
      })
    }

    const ct = chartTheme(isDark)
    const layout = {
      template: ct.template,
      paper_bgcolor: ct.surface, plot_bgcolor: ct.surface,
      margin: { l: 10, r: 10, t: 10, b: 10 },
      showlegend: false,
      height: 280, width: 280,
      annotations: [],
    }
    window.Plotly.newPlot(chartRef.current, traces, layout, { responsive: true, displayModeBar: false })
    return () => { if (chartRef.current) window.Plotly.purge(chartRef.current) }
  }, [displayGroups, showTargetRing, totalTarget, isDark])

  if (!groups || !groups.length) return null

  const selectStyle = {
    background: 'var(--border)', color: 'var(--text-strong)', border: '1px solid var(--border)',
    borderRadius: 6, padding: '0.3rem 0.5rem', fontSize: '0.8rem',
  }
  const canFilter = categories && categories.length > 0
  const isTotalMode = returnMode === 'total'

  return (
    <div className="portfolio-overview card" style={{ marginBottom: '1rem', padding: '0.75rem 1rem' }}>
      <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.75rem', fontSize: '1rem' }}>Portfolio</h3>
      <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap' }}>
        {canFilter && (
          <>
          <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem' }}>Category:</span>
          <select
            value={catId ?? ''}
            onChange={e => { const v = e.target.value; onFilterChange?.(v === '' ? null : Number(v), null) }}
            style={selectStyle}
          >
            <option value="">All categories</option>
            {categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          {selectedCat && tree && tree.ordered.length > 0 && (
            <>
              <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem' }}>Sub-category:</span>
              <select
                value={subId ?? ''}
                onChange={e => {
                  const v = e.target.value
                  const next = v === '' ? null : (isOverviewSubSpecial(v) ? v : Number(v))
                  onFilterChange?.(catId, next)
                }}
                style={selectStyle}
              >
                <option value="">All sub-categories</option>
                {tree.ordered.map(n => <option key={n.id} value={n.id}>{indentedName(n)}</option>)}
                {directNode && (
                  <option value={subId}>{directNode.name}: not in a sub-category inside it</option>
                )}
                {tree.unassigned.length > 0 && (
                  <option value={OVERVIEW_SUB_UNASSIGNED}>Not in a sub-category</option>
                )}
                <option value={OVERVIEW_SUB_ALL}>All holdings in {selectedCat.name}</option>
              </select>
            </>
          )}
          {parentShares.length > 0 && (
            <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem', fontWeight: 600 }}>
              {parentName}: {parentShares.map((line, i) => formatShare(line, i === 0 ? 2 : 1)).join(' · ')}
              {parentProjected > 0 ? ` · ${fmt(parentProjected)}/mo projected` : ''}
            </span>
          )}
          {upTarget && (
            <button
              onClick={() => onFilterChange?.(catId, upTarget.sub)}
              style={{ ...selectStyle, cursor: 'pointer', color: 'var(--accent-2)' }}
              title={`Up one level, to ${upTarget.name}`}
            >
              ↑ {upTarget.name}
            </button>
          )}
          {catId != null && (
            <button
              onClick={() => onFilterChange?.(null, null)}
              style={{ ...selectStyle, cursor: 'pointer', color: 'var(--accent-2)' }}
            >
              Clear
            </button>
          )}
          </>
        )}
        <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem' }}>Gain:</span>
        <select
          value={isTotalMode ? 'total' : 'price'}
          onChange={e => onReturnModeChange?.(e.target.value === 'total' ? 'total' : 'price')}
          style={selectStyle}
          title="Price return counts share-price change only. Total return adds lifetime dividends received and gains already realized on shares that were sold."
        >
          <option value="price">Price return</option>
          <option value="total">Total return (with dividends)</option>
        </select>
      </div>
      <div style={{ display: 'flex', gap: '1.5rem', alignItems: 'flex-start' }}>
        <div ref={chartRef} style={{ width: 280, flexShrink: 0 }} />
        <div style={{ flex: 1, overflowX: 'auto', minWidth: 0 }}>
          <table style={{ width: '100%', fontSize: '0.85rem', borderCollapse: 'collapse' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--border)' }}>
                {[
                  { key: 'name', label: 'Name', align: 'left' },
                  { key: 'income', label: 'Income', tip: incomeTitle },
                  {
                    key: 'projected',
                    label: 'Projected',
                    tip: 'What the shares held now are projected to pay: per month on top, per year below (each holding’s own payout estimate).',
                  },
                  {
                    key: 'value',
                    label: 'Value/Invested',
                    tip: 'Top: current market value of the holdings. Bottom: invested amount (cost basis) for the shares currently held, using the selected basis mode.',
                  },
                  {
                    key: 'gain',
                    label: isTotalMode ? 'Gain (total return)' : 'Gain (price return)',
                    tip: isTotalMode
                      ? 'Price change + lifetime dividends received + gains realized on shares already sold.'
                      : 'Share-price change only — dividends received are excluded.',
                  },
                  ...(showTargetRing ? [{ key: 'target', label: 'Target' }] : []),
                  {
                    key: 'allocation',
                    label: 'Allocation',
                    tip: 'Share of the portfolio value; below the top level, also the share of each category and sub-category above it.',
                  },
                  ...(showTargetRing ? [{ key: 'diff', label: 'Diff' }] : []),
                ].map(column => (
                  <LotSortHeader
                    key={column.key}
                    column={column}
                    sort={sort}
                    onSort={onSort}
                    style={{ textAlign: column.align || 'right', padding: '0.4rem 0.5rem', color: 'var(--text-dim)' }}
                  />
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((g) => {
                const color = colorByRow.get(g) || DONUT_COLORS[0]
                const drill = canFilter ? drillTarget(g) : null
                const valueShares = shareLines(g.value, rowLevels(g, 'value'))
                const incomeShares = shareLines(g.ttmIncome, rowLevels(g, 'income'))
                const { gain, income, realized, pct: gainPct } = groupGain(g, returnMode)
                const alloc = totalValue ? ((g.value / totalValue) * 100) : 0
                const target = Number(g.target_pct) || 0
                const diff = showTargetRing && target > 0 ? alloc - target : null
                // Per-portfolio split only exists on Owner/aggregate holdings; a
                // regular portfolio never gets quantity_accounts, so ticker rows
                // there stay a plain share count with no ⓘ rollover.
                const accountSplit = g.isTicker ? sharesBreakdownTitle(g) : undefined
                const rowSubName = subId === OVERVIEW_SUB_ALL && g.pathIds?.length
                  ? g.pathIds.map(id => nodeFor(id)?.name).filter(Boolean).join(' › ')
                  : null
                const drillTitle = drill ? `Click to open ${g.name}` : undefined
                return (
                  <tr
                    key={`${g.isTicker ? 't' : 'g'}:${g.name}`}
                    className={drill ? 'po-drill-row' : undefined}
                    style={{ borderBottom: '1px solid var(--p-0a1628)' }}
                    onClick={drill ? () => onFilterChange?.(drill.cat, drill.sub) : undefined}
                    onKeyDown={drill ? (e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        onFilterChange?.(drill.cat, drill.sub)
                      }
                    } : undefined}
                    tabIndex={drill ? 0 : undefined}
                    title={drillTitle}
                  >
                    <td style={{ padding: '0.5rem' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <span style={{ display: 'inline-block', width: 12, height: 12, borderRadius: '50%', background: color, flexShrink: 0 }} />
                        <div>
                          <div style={{ color: 'var(--text-strong)', fontWeight: 600 }}>
                            {g.name}
                            {drill && <span aria-hidden="true" className="po-drill-chevron">›</span>}
                          </div>
                          {g.isTicker ? (
                            <div
                              style={{
                                color: 'var(--text-dim)',
                                fontSize: '0.75rem',
                                cursor: accountSplit ? 'help' : undefined,
                              }}
                              title={accountSplit}
                            >
                              {formatOverviewShares(g.quantity)} share{Number(g.quantity) === 1 ? '' : 's'}
                              {accountSplit && (
                                <span aria-hidden="true" style={{ marginLeft: 4, opacity: 0.8 }}>ⓘ</span>
                              )}
                              {rowSubName && <span> · {rowSubName}</span>}
                            </div>
                          ) : (
                            <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem' }}>
                              {g.count} item{g.count !== 1 ? 's' : ''}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      {hasIncome ? (
                        <>
                          {incomeShares.map((line, lineIndex) => (
                            <div
                              key={line.label + lineIndex}
                              style={lineIndex === 0
                                ? { color: 'var(--text-strong)' }
                                : { color: 'var(--text-dim)', fontSize: '0.75rem' }}
                            >
                              {formatShare(line, lineIndex === 0 ? 2 : 1)}
                            </div>
                          ))}
                          <div
                            style={{ color: 'var(--text-dim)', fontSize: '0.7rem', cursor: g.ttmEstimated >= 0.005 ? 'help' : undefined }}
                            title={g.ttmEstimated >= 0.005
                              ? `${fmt(g.ttmIncome - g.ttmEstimated)} recorded + ${fmt(g.ttmEstimated)} estimated for days not yet imported`
                              : undefined}
                          >
                            {fmt(g.ttmIncome)} TTM{g.ttmEstimated >= 0.005 ? ` · ~${fmt(g.ttmEstimated)} est.` : ''}
                          </div>
                        </>
                      ) : (
                        <span style={{ color: 'var(--text-dim)' }}>—</span>
                      )}
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      {Number(g.projectedMonthly) > 0 || Number(g.projectedAnnual) > 0 ? (
                        <>
                          <div style={{ color: 'var(--text-strong)' }}>{fmt(g.projectedMonthly)}/mo</div>
                          <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem' }}>{fmt(g.projectedAnnual)}/yr</div>
                        </>
                      ) : (
                        <span style={{ color: 'var(--text-dim)' }}>—</span>
                      )}
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      <div
                        style={{ color: 'var(--text-strong)', cursor: 'help' }}
                        title="Current market value of the holdings"
                        aria-label={`Current market value: ${fmt(g.value)}`}
                      >{fmt(g.value)}</div>
                      <div
                        style={{ color: 'var(--text-dim)', fontSize: '0.75rem', cursor: 'help' }}
                        title="Invested amount (cost basis) for the shares currently held, using the selected basis mode"
                        aria-label={`Invested amount (cost basis): ${fmt(g.invested)}`}
                      >{fmt(g.invested)}</div>
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      <div style={{ color: gain >= 0 ? 'var(--pos)' : 'var(--neg)' }}>{gain >= 0 ? '+' : ''}{fmt(gain)}</div>
                      <div style={{ color: gain >= 0 ? 'var(--pos)' : 'var(--neg)', fontSize: '0.75rem' }}>
                        {gain >= 0 ? '▲' : '▼'} {Math.abs(gainPct).toFixed(2)}%
                      </div>
                      {isTotalMode && (income > 0 || realized !== 0) && (
                        <div style={{ color: 'var(--text-dim)', fontSize: '0.7rem' }}>
                          incl. {fmt(income)} divs{realized !== 0 ? ` · ${fmt(realized)} realized` : ''}
                        </div>
                      )}
                    </td>
                    {showTargetRing && (
                      <td style={{ textAlign: 'right', padding: '0.5rem', color: 'var(--text-dim)' }}>
                        {target > 0 ? `${target.toFixed(0)}%` : '—'}
                      </td>
                    )}
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      {valueShares.length ? valueShares.map((line, lineIndex) => (
                        <div
                          key={line.label + lineIndex}
                          style={lineIndex === 0
                            ? { color: 'var(--text-strong)' }
                            : { color: 'var(--text-dim)', fontSize: '0.75rem' }}
                        >
                          {formatShare(line, lineIndex === 0 ? 2 : 1)}
                        </div>
                      )) : <span style={{ color: 'var(--text-dim)' }}>—</span>}
                    </td>
                    {showTargetRing && (
                      <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                        {diff != null ? (
                          <div style={{ color: diff >= 0 ? 'var(--pos)' : 'var(--neg)', fontWeight: 600 }}>
                            {diff >= 0 ? '+' : ''}{diff.toFixed(1)}%
                          </div>
                        ) : (
                          <span style={{ color: 'var(--text-dim)' }}>—</span>
                        )}
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}


/** Parse JSON from a fetch response, throwing on non-OK status. */
function safeJson(r) {
  if (!r.ok) throw new Error(`Request failed (${r.status})`)
  return r.json()
}

// Each account's whole price history is downloaded from Yahoo: about 20
// seconds per account, so a combined view of several accounts takes minutes.
const NAV_REPLAY_WAIT_NOTE = 'This can take several minutes, longer for a combined view of several accounts. Keep this page open until it finishes.'

// Backfill and repair explain a refusal ("No transactions found to backfill
// from."); surface that instead of a bare status code.
async function navActionJson(r) {
  const body = await r.json().catch(() => null)
  if (!r.ok) throw new Error(body?.error || `request failed (${r.status})`)
  return body
}

// The grade popups' calculation details are several times the size of the
// grades themselves. They are not needed for a first paint, and a cache write
// that overflows localStorage is dropped whole, so keep them out of the cache;
// the fresh grade request that follows every visit brings them back.
function withoutGradeBreakdowns(grades, single = false) {
  if (!grades) return grades
  if (single) {
    const { calculation: _calculation, ...rest } = grades
    return rest
  }
  return Object.fromEntries(Object.entries(grades).map(([ticker, entry]) => {
    if (!entry || typeof entry !== 'object') return [ticker, entry]
    const { breakdown: _breakdown, ...rest } = entry
    return [ticker, rest]
  }))
}

function gradeDataKey(cacheKey, period, customStart, customEnd) {
  const rangeKey = period === 'custom'
    ? `${period}:${customStart || ''}:${customEnd || ''}`
    : period
  return `${cacheKey}|${rangeKey}`
}

export default function Dashboard() {
  const pf = useProfileFetch()
  const { isDark } = useTheme()
  const { runMarketRefresh } = useMarketRefresh()
  const { isAggregate, selection, currentProfileName, basisMode, profileQueryString } = useProfile()
  const [holdings, setHoldings] = useState([])
  const [loading, setLoading] = useState(true)
  const [refreshStatus, setRefreshStatus] = useState(null)
  const [gradeStatus, setGradeStatus] = useState(null)
  // Yahoo throttling otherwise shows up only as data that quietly goes missing:
  // blank grades, '--' in NAV cells, a scanner reporting no candidates.
  const [feedThrottle, setFeedThrottle] = useState(null)
  // Tickers the last grade run could not price at all. Kept apart from the
  // grades themselves so an outage is never written into the long-lived
  // Dashboard cache as if 'N/A' were this window's verdict.
  const [gradeUnpriced, setGradeUnpriced] = useState([])
  const [tickerGrades, setTickerGrades] = useState({})
  const [tickerRisk, setTickerRisk] = useState({})
  const [tickerClosureRisk, setTickerClosureRisk] = useState({})
  const [tickerRiskLoading, setTickerRiskLoading] = useState(false)
  const [portfolioGrade, setPortfolioGrade] = useState({})
  const [accountAlpha, setAccountAlpha] = useState(null)
  const [gradeResultKey, setGradeResultKey] = useState(null)
  const [initialGradeCustomDates] = useState(() => readSharedPerformanceRange())
  const [gradePeriod, setGradePeriod] = useState(initialGradeCustomDates.period)
  const [gradeCustomStart, setGradeCustomStart] = useState(initialGradeCustomDates.start)
  const [gradeCustomEnd, setGradeCustomEnd] = useState(initialGradeCustomDates.end)
  const [gradeRefreshToken, setGradeRefreshToken] = useState(0)
  const [showPortfolioGradeBreakdown, setShowPortfolioGradeBreakdown] = useState(false)
  const closePortfolioGradeBreakdown = useCallback(() => setShowPortfolioGradeBreakdown(false), [])
  const [betaBenchmark, setBetaBenchmark] = useState('sp500')
  const [weekPayments, setWeekPayments] = useState([])
  const [weekToday, setWeekToday] = useState('')
  const [weekLoading, setWeekLoading] = useState(false)
  const [forwardIncome, setForwardIncome] = useState(null)
  const [incomeSummary, setIncomeSummary] = useState(null)
  const [portfolioValue, setPortfolioValue] = useState(null)
  const [irrExcludedTickers, setIrrExcludedTickers] = useState([])
  const [irrExclusionDraft, setIrrExclusionDraft] = useState([])
  const [irrExclusionOpen, setIrrExclusionOpen] = useState(false)
  const [irrExclusionLoading, setIrrExclusionLoading] = useState(false)
  // Average monthly expenses from Cash Flow & Sustainability, for the income
  // card's coverage line. Null (no plan, or the read failed) hides that line.
  const [cashFlowSummary, setCashFlowSummary] = useState(null)
  const [lastPricesAt, setLastPricesAt] = useState(null)
  // Last 12 complete months of dividends against the 12 before.
  const [incomeTrend, setIncomeTrend] = useState(null)
  // Bumped by Needs attention to open the closure-risk details below.
  const [closureExpandToken, setClosureExpandToken] = useState(0)
  const dashboardPageRef = useRef(null)
  // The toggle that flipped this was removed along with the old holdings table;
  // fixed at 'cur' is the behavior that toggle was already stuck at.
  const rvyMode = 'cur'
  const { openTickerResearch } = useTickerResearch()
  const [overviewGroups, setOverviewGroups] = useState(null)
  const [overviewCategories, setOverviewCategories] = useState(null)
  const [overviewIncome, setOverviewIncome] = useState(null)
  const [overviewCategoryId, setOverviewCategoryId] = useState(null)
  const [overviewSubcategoryId, setOverviewSubcategoryId] = useState(null)
  const [overviewReturnMode, setOverviewReturnMode] = useState(readOverviewReturnMode)
  const [sp500, setSp500] = useState(null)
  const [dailyChange, setDailyChange] = useState(null)
  const [navHistory, setNavHistory] = useState([])
  const [navReturnMode, setNavReturnMode] = useState(readNavReturnMode)
  const [totalReturnWarningHidden, setTotalReturnWarningHidden] = useState(readTotalReturnWarningHidden)
  const [navHistoryInterval, setNavHistoryInterval] = useState(readNavHistoryInterval)
  const [navChartRange, setNavChartRange] = useState(readNavChartRange)
  const [navSnapping, setNavSnapping] = useState(false)
  const [navBackfilling, setNavBackfilling] = useState(false)
  const [navRepairing, setNavRepairing] = useState(false)
  // Backfill and Repair report on their own line beside the chart buttons,
  // with their own timer: another action's pending clear cannot remove the
  // long-wait note, and a running price refresh keeps its own status.
  const [navActionStatus, setNavActionStatus] = useState(null)
  const navActionStatusTimer = useRef(null)
  const showNavActionStatus = useCallback((message, clearAfterMs = 0) => {
    clearTimeout(navActionStatusTimer.current)
    setNavActionStatus(message)
    if (clearAfterMs) navActionStatusTimer.current = setTimeout(() => setNavActionStatus(null), clearAfterMs)
  }, [])
  useEffect(() => () => clearTimeout(navActionStatusTimer.current), [])
  const [actionCenter, setActionCenter] = useState(null)
  const navChartRef = useRef(null)
  const gradeFetchInFlightRef = useRef(false)
  const gradeFetchGenRef = useRef(0)
  const gradeResultKeyRef = useRef(null)
  const selectedGradeDataKeyRef = useRef(null)
  const portfolioGradeRef = useRef({})
  const dashboardCacheKey = useMemo(() => buildDashboardCacheKey(selection, basisMode), [selection, basisMode])
  const selectedGradeDataKey = gradeDataKey(
    dashboardCacheKey,
    gradePeriod,
    gradeCustomStart,
    gradeCustomEnd,
  )
  const gradeResultsAreCurrent = gradeResultKey === selectedGradeDataKey
  gradeResultKeyRef.current = gradeResultKey
  selectedGradeDataKeyRef.current = selectedGradeDataKey
  portfolioGradeRef.current = portfolioGrade
  const activeTickerGrades = useMemo(
    () => gradeResultsAreCurrent ? tickerGrades : {},
    [gradeResultsAreCurrent, tickerGrades],
  )
  const activeTickerRisk = useMemo(
    () => gradeResultsAreCurrent ? tickerRisk : {},
    [gradeResultsAreCurrent, tickerRisk],
  )
  const activeTickerClosureRisk = useMemo(
    () => gradeResultsAreCurrent ? tickerClosureRisk : {},
    [gradeResultsAreCurrent, tickerClosureRisk],
  )
  const activePortfolioGrade = useMemo(
    () => gradeResultsAreCurrent ? portfolioGrade : {},
    [gradeResultsAreCurrent, portfolioGrade],
  )
  useSharedPerformanceRange(gradePeriod, gradeCustomStart, gradeCustomEnd, (next) => {
    setGradePeriod(next.period)
    setGradeCustomStart(next.start)
    setGradeCustomEnd(next.end)
  })

  const periodUnavailable = usePerformancePeriodAvailability()
  const gradeRangeError = customRangeError(gradePeriod, gradeCustomStart, gradeCustomEnd)
  const trackerChartsEnabled = (
    holdings.length > 0
    && !isLifetimePerformancePeriod(gradePeriod)
    && !gradeRangeError
  )
  const sharedTrackerCharts = useSharedTrackerCharts({
    pf,
    profileQueryString,
    period: gradePeriod,
    start: gradeCustomStart,
    end: gradeCustomEnd,
    enabled: trackerChartsEnabled,
  })
  const trackerPerformance = isLifetimePerformancePeriod(gradePeriod) && holdings.length
    ? lifetimeTotalReturnPayload(holdings)
    : sharedTrackerCharts.data
  const trackerPerformanceLoading = trackerChartsEnabled && sharedTrackerCharts.loading
  const trackerPerformanceError = trackerChartsEnabled ? sharedTrackerCharts.error : null

  useEffect(() => {
    const cached = readDashboardCache(SP500_CACHE_KEY)
    if (validSp500(cached)) setSp500(cached)
    const fetchSp500 = () =>
      fetch(`${API_BASE}/api/sp500-performance`)
        .then(safeJson)
        .then(d => {
          if (!validSp500(d)) throw new Error('S&P 500 quote was incomplete')
          setSp500(d)
          writeDashboardCache(SP500_CACHE_KEY, d)
        })
        .catch(() => {})
    fetchSp500()
    return marketPolling(fetchSp500, 60000)
  }, [])

  useEffect(() => {
    const checkFeed = () =>
      fetch(`${API_BASE}/api/market-feed/status`)
        .then(safeJson)
        .then(d => setFeedThrottle(d && d.cooling_down ? d : null))
        .catch(() => {})
    checkFeed()
    const interval = setInterval(checkFeed, 20000)
    return () => clearInterval(interval)
  }, [])

  // Reload the NAV chart when the automatic end-of-day capture records a point
  // while the dashboard is open, so the new close appears without a manual reload.
  useEffect(() => {
    const reload = () => {
      pf('/api/nav/history')
        .then(safeJson)
        .then(d => { if (Array.isArray(d)) setNavHistory(d) })
        .catch(() => {})
    }
    window.addEventListener('nav-auto-captured', reload)
    return () => window.removeEventListener('nav-auto-captured', reload)
  }, [pf])

  useEffect(() => {
    let stale = false
    const selectionExclusions = readIrrExclusions(selection)
    setIrrExcludedTickers(selectionExclusions)
    setIrrExclusionDraft(selectionExclusions)
    setIrrExclusionOpen(false)
    const cached = readDashboardCache(dashboardCacheKey)
    if (cached) {
      // Holding rows are editable and are also changed by imports/refreshes.
      // Never render them from the long-lived Dashboard cache: a fresh
      // /api/holdings read is the source of truth for every editable field.
      setHoldings([])
      setIncomeSummary(cached.incomeSummary || null)
      const cachedExclusions = normalizeIrrExclusions(cached.portfolioValue?.irr_details?.excluded_tickers)
      const savedExclusions = readIrrExclusions(selection)
      setPortfolioValue(
        JSON.stringify(cachedExclusions) === JSON.stringify(savedExclusions)
          ? (cached.portfolioValue || null)
          : null,
      )
      setWeekPayments(cached.weekPayments || [])
      setWeekToday(cached.weekToday || '')
      setWeekLoading(false)
      setForwardIncome(cached.forwardIncome || null)
      setTickerGrades(cached.tickerGrades || {})
      setTickerRisk(cached.tickerRisk || {})
      setTickerClosureRisk(cached.tickerClosureRisk || {})
      setTickerRiskLoading(false)
      const cachedGrade = cached.portfolioGrade || {}
      setPortfolioGrade(cachedGrade)
      // Only treat the cache as "current" when it actually has a grade. A
      // metadata-only payload (dates, no overall/ratios) would otherwise lock
      // the cards on dashes until a slow refetch finished.
      if (cachedGrade.overall) {
        setGradeResultKey(gradeDataKey(dashboardCacheKey, '1y', '', ''))
      }
      setOverviewGroups(cached.overviewGroups || null)
      setOverviewCategories(cached.overviewCategories || null)
      setOverviewIncome(cached.overviewIncome || null)
      setDailyChange(cached.dailyChange || null)
      setLoading(true)
    } else {
      setHoldings([])
      setIncomeSummary(null)
      setPortfolioValue(null)
      setWeekPayments([])
      setWeekToday('')
      setWeekLoading(false)
      setForwardIncome(null)
      setTickerGrades({})
      setTickerRisk({})
      setTickerClosureRisk({})
      setTickerRiskLoading(false)
      setPortfolioGrade({})
      setGradeResultKey(null)
      setOverviewGroups(null)
      setOverviewCategories(null)
      setOverviewIncome(null)
      setDailyChange(null)
      setLoading(true)
    }
    setRefreshStatus(null)
    setGradeStatus(null)
    setActionCenter(null)
    setCashFlowSummary(null)
    setLastPricesAt(null)
    setIncomeTrend(null)
    // The income cards read the Month calendar's next twelve months. A failed
    // read keeps whatever is showing; with nothing, the cards fall back to the
    // holdings' annual estimate / 12.
    const loadForwardIncome = () => pf('/api/div-calendar/forward-income')
      .then(safeJson)
      .then(d => {
        if (!stale && d && !d.error && Number.isFinite(Number(d.annual_income))) setForwardIncome(d)
      })
      .catch(() => {})
    pf('/api/holdings')
      .then(safeJson)
      .then(data => {
        if (stale) return
        const normalized = normalizeDashboardHoldings(data)
        setHoldings(normalized)
        setLoading(false)
        if (normalized.length > 0) {
          loadForwardIncome()
          // Fetch this week's Month-calendar payments immediately (no refresh needed)
          setWeekLoading(true)
          loadDashboardWeek(pf)
            .then(week => {
              if (stale) return
              setWeekToday(week.today)
              setWeekPayments(week.payments)
              setWeekLoading(false)
            })
            .catch(() => {
              if (stale) return
              setWeekPayments([])
              setWeekLoading(false)
            })
          pf('/api/income-summary')
            .then(safeJson)
            .then(d => { if (!stale) setIncomeSummary(d) })
            .catch(() => {})
          pf(portfolioValuePath(selection))
            .then(safeJson)
            .then(d => { if (!stale) setPortfolioValue(d) })
            .catch(() => {})
          // Stale broker imports are reported by the Action Center (Needs
          // attention), which also names each account and its age.
          pf('/api/income-trend')
            .then(safeJson)
            .then(d => {
              if (stale) return
              setIncomeTrend(d && !d.error && Array.isArray(d.months)
                ? d
                : { available: false, reason: d?.error || 'Income history could not be loaded.' })
            })
            .catch(() => { if (!stale) setIncomeTrend({ available: false, reason: 'Income history could not be loaded.' }) })
          pf('/api/cash-flow/summary')
            .then(safeJson)
            .then(d => { if (!stale) setCashFlowSummary(d && !d.error ? d : null) })
            .catch(() => { if (!stale) setCashFlowSummary(null) })
          pf('/api/nav/history')
            .then(safeJson)
            .then(d => { if (!stale && Array.isArray(d)) setNavHistory(d) })
            .catch(() => {})
          pf('/api/action-center?limit=4')
            .then(safeJson)
            .then(d => { if (!stale) setActionCenter(d && Array.isArray(d.items) ? d : { items: [], summary: null }) })
            .catch(() => { if (!stale) setActionCenter({ items: [], summary: null }) })
          // Build portfolio overview groups from categories or classification_type.
          // TTM income feeds the Income column; if it fails the column shows a
          // dash and the rest of the overview is unaffected.
          Promise.all([
            pf('/api/categories/data').then(safeJson),
            pf('/api/holdings/ttm-income').then(safeJson).catch(() => null),
          ])
            .then(([catData, ttm]) => {
              if (stale) return
              setOverviewIncome(ttm && Number.isFinite(Number(ttm.total))
                ? {
                    total: Number(ttm.total),
                    estimated_total: Number(ttm.estimated_total) || 0,
                    start_date: ttm.start_date,
                    end_date: ttm.end_date,
                  }
                : null)
              const cats = catData.categories || []
              if (cats.length > 0) {
                // Use category grouping — need purchase_value per ticker from holdings
                const holdingMap = {}
                data.forEach(h => { if (h.quantity > 0) holdingMap[h.ticker] = h })
                // Enriched per-category structure (keeps tickers + subcategories so
                // the overview can be drilled into by category / sub-category).
                const enrichedCats = cats.map(c => ({
                  id: c.id,
                  name: c.name,
                  target_pct: c.target_pct,
                  subcategories: c.subcategories || [],
                  tickers: (c.tickers || [])
                    .filter(t => holdingMap[t.ticker])
                    .map(t => ({
                      ticker: t.ticker,
                      description: t.description || holdingMap[t.ticker]?.description || '',
                      subcategory_id: t.subcategory_id ?? null,
                      ...overviewReturnParts(holdingMap[t.ticker], ttm),
                    })),
                }))
                const groups = enrichedCats
                  .map(c => ({
                    ...sumReturnParts(c.name, c.tickers, { categoryId: c.id }),
                    target_pct: c.target_pct,
                  }))
                  .filter(g => g.count > 0)
                  .sort((a, b) => b.value - a.value)
                setOverviewGroups(groups)
                setOverviewCategories(enrichedCats.filter(c => c.tickers.length > 0))
              } else {
                // Fallback: group by classification_type
                const byType = {}
                data.forEach(h => {
                  if (h.quantity <= 0) return
                  const ct = h.classification_type || 'Other'
                  if (!byType[ct]) byType[ct] = emptyReturnBucket(ct)
                  addReturnParts(byType[ct], overviewReturnParts(h, ttm))
                })
                setOverviewGroups(Object.values(byType).sort((a, b) => b.value - a.value))
                setOverviewCategories(null)
              }
            })
            .catch(() => {})
          // Grades are NOT fetched here. The grade-period effect below owns every
          // /api/portfolio-summary/data call so exactly one window is ever in
          // flight: this effect used to fire its own un-parameterised (1Y)
          // request alongside the period-scoped one, and because yfinance keys
          // its download cache on ticker alone, the two crossed — pick 6M while
          // the 1Y request was still running and both came back holding 1Y
          // prices, so the cards never recalculated for the period you clicked.
          setRefreshStatus('Updating prices & dividends...')
          runMarketRefresh({ source: 'dashboard', statusMessage: 'Updating prices & dividends...' })
            .then(r => {
              if (stale) return
              setRefreshStatus(r.message)
              setDailyChange(r.daily_change || null)
              setLastPricesAt(new Date())
              return Promise.all([
                pf('/api/holdings').then(safeJson),
                pf('/api/income-summary').then(safeJson).catch(() => null),
                pf(portfolioValuePath(selection)).then(safeJson).catch(() => null),
              ])
            })
            .then(result => {
              if (stale || !result) return
              const [updated, summary, valueSummary] = result
              if (!updated) return
              setHoldings(normalizeDashboardHoldings(updated))
              if (summary) setIncomeSummary(summary)
              if (valueSummary) setPortfolioValue(valueSummary)
              // The refresh may have changed declared amounts and dates.
              loadForwardIncome()
              // Grades and ratios come from daily history, not the last tick
              // this refresh just wrote. Restarting the in-flight request aborts
              // it in the browser while the backend keeps running, so the next
              // call waits behind leftover Yahoo work and the cards stay blank
              // far longer. Retry only when nothing is in flight and this
              // window still has no overall grade.
              const haveCurrentGrade = (
                gradeResultKeyRef.current === selectedGradeDataKeyRef.current
                && Boolean(portfolioGradeRef.current?.overall)
              )
              if (!gradeFetchInFlightRef.current && !haveCurrentGrade) {
                setGradeStatus('Loading risk grades...')
                setGradeRefreshToken(token => token + 1)
              }
            })
            .catch(() => {
              if (!stale) {
                setRefreshStatus('Refresh failed.')
                setGradeStatus(null)
              }
            })
        }
      })
      .catch(() => { if (!stale) setLoading(false) })
    return () => { stale = true }
  }, [pf, selection, dashboardCacheKey, runMarketRefresh])

  // Depend on the boolean, not the array: this tracks "is there anything to
  // grade", which flips once per account, where `holdings` is replaced again on
  // every market refresh and would re-fetch grades each time.
  const hasHoldings = holdings.length > 0

  useEffect(() => {
    // Sole owner of /api/portfolio-summary/data — the initial load as well as
    // every period, account, custom-range, and market-refresh change. Keeping
    // it in one effect means only one grade window is ever in flight, and the
    // AbortController below cancels the previous one the moment you switch
    // periods, so a slow response can never land on top of a newer selection.
    // It re-fetches without reloading any unrelated Dashboard data source.
    if (!hasHoldings) return undefined
    if (gradeRangeError) {
      gradeFetchInFlightRef.current = false
      setTickerRiskLoading(false)
      setGradeStatus(gradeRangeError)
      setGradeResultKey(null)
      return undefined
    }
    // Life is cost-basis G/L, not a market window. Skip the request and blank
    // the risk cards instead of showing one period's grade under the Life label.
    if (isLifetimePerformancePeriod(gradePeriod)) {
      gradeFetchInFlightRef.current = false
      setTickerRiskLoading(false)
      setGradeStatus(null)
      setGradeUnpriced([])
      setPortfolioGrade({})
      setTickerGrades({})
      setTickerRisk({})
      setTickerClosureRisk({})
      setGradeResultKey(null)
      return undefined
    }

    const fetchGen = ++gradeFetchGenRef.current
    gradeFetchInFlightRef.current = true
    const controller = new AbortController()
    let active = true
    const params = new URLSearchParams({ period: gradePeriod })
    addCustomRangeParams(params, gradePeriod, gradeCustomStart, gradeCustomEnd)
    params.set('grading_settings', gradingSettingsQuery())
    setGradeStatus('Loading risk grades...')
    setTickerRiskLoading(true)
    // Drop the displayed grade only when it belongs to a different window —
    // showing one period's ratios under another period's label is the bug this
    // screen had. A plain refresh of the same window keeps its cards up (and
    // the cached grade visible on first paint) instead of flashing to dashes.
    setPortfolioGrade(previous => {
      if (!previous || previous.period_key !== gradePeriod) return {}
      if (gradePeriod === 'custom' && (
        previous.requested_start_date !== gradeCustomStart
        || previous.requested_end_date !== gradeCustomEnd
      )) return {}
      return previous
    })
    pf(`/api/portfolio-summary/data?${params}`, { signal: controller.signal })
      .then(async (response) => {
        const payload = await response.json().catch(() => ({}))
        if (!response.ok) {
          throw new Error(payload.error || payload.detail || `Request failed (${response.status})`)
        }
        return payload
      })
      .then(g => {
        if (!active || !g) return
        setTickerGrades(g.ticker_grades || {})
        setTickerRisk(g.ticker_risk || {})
        setTickerClosureRisk(g.ticker_closure_risk || {})
        const unpriced = Array.isArray(g.unpriced_tickers) ? g.unpriced_tickers : []
        // Only a feed outage is worth retrying. A symbol Yahoo does not list
        // never resolves, so it must not block the cache or promise a refresh.
        const feedOutage = Boolean(g.price_feed_outage)
        setGradeUnpriced(feedOutage ? unpriced : [])
        if (g.portfolio_grade && Object.keys(g.portfolio_grade).length) {
          setPortfolioGrade(g.portfolio_grade)
        }
        setGradeResultKey(selectedGradeDataKey)
        if (unpriced.length) {
          // Say the quote feed came up empty for these. Left unsaid, a rate-limited
          // symbol looks exactly like a holding we judged ungradeable.
          const named = unpriced.slice(0, 6).join(', ')
            + (unpriced.length > 6 ? ` +${unpriced.length - 6} more` : '')
          setGradeStatus(
            feedOutage
              ? `No price data returned for ${named} - their grades will fill in on the next refresh.`
              // Naming the cause matters: these are broker symbols Yahoo does
              // not use (foreign listings need a suffix like .V or .TO, and
              // preferreds use -P<series>), so "refresh" is not the fix.
              : `Yahoo has no listing for ${named} - these look like broker symbols`
                + ' rather than Yahoo symbols, so they cannot be graded.'
          )
        } else {
          setGradeStatus('Grades loaded.')
          setTimeout(() => { if (active) setGradeStatus(null) }, 3000)
        }
      })
      .catch(error => {
        if (!active || error?.name === 'AbortError' || controller.signal.aborted) return
        const detail = error?.message ? ` ${error.message}` : ''
        setGradeStatus(`Grade loading failed.${detail}`)
      })
      .finally(() => {
        if (active) setTickerRiskLoading(false)
        if (gradeFetchGenRef.current === fetchGen) {
          gradeFetchInFlightRef.current = false
        }
      })

    return () => {
      active = false
      controller.abort()
    }
  }, [
    gradePeriod,
    gradeCustomStart,
    gradeCustomEnd,
    gradeRangeError,
    gradeRefreshToken,
    hasHoldings,
    selection,
    pf,
    selectedGradeDataKey,
  ])

  // Account alpha follows the same window as the grade cards but has its own
  // request: it reads recorded account values and imported deposits and
  // withdrawals rather than the holdings' price histories. A result is only
  // shown for the window it was computed for (windowKey), so switching periods
  // or portfolios hides the old number without clearing state here.
  const accountAlphaRequestKey = `${selectedGradeDataKey}|${gradeRefreshToken}`
  useEffect(() => {
    if (!hasHoldings || gradeRangeError || isLifetimePerformancePeriod(gradePeriod)) {
      return undefined
    }
    const controller = new AbortController()
    let active = true
    const requestKey = accountAlphaRequestKey
    const params = new URLSearchParams({ period: gradePeriod })
    addCustomRangeParams(params, gradePeriod, gradeCustomStart, gradeCustomEnd)
    pf(`/api/account-alpha?${params}`, { signal: controller.signal })
      .then(response => (response.ok ? response.json() : null))
      .then(payload => {
        if (!active || !payload) return
        setAccountAlpha({ ...payload, windowKey: selectedGradeDataKey, requestKey })
      })
      .catch(() => {
        // A failed request just leaves the card hidden; it is optional.
      })
    return () => {
      active = false
      controller.abort()
    }
  }, [
    accountAlphaRequestKey,
    gradePeriod,
    gradeCustomStart,
    gradeCustomEnd,
    gradeRangeError,
    hasHoldings,
    pf,
    selectedGradeDataKey,
  ])
  const accountAlphaShown = Boolean(
    accountAlpha?.available && accountAlpha.windowKey === selectedGradeDataKey,
  )

  useEffect(() => {
    if (loading || !holdings.length) return
    const previousCached = readDashboardCache(dashboardCacheKey) || {}
    // Keep the last good 1Y grade when the user is on another window, or when
    // this window's result has not landed yet. Writing {} here used to wipe a
    // finished grade the moment someone clicked 6M, so the next Dashboard
    // visit showed blank ratio cards until a slow refetch completed.
    // Never persist a run that failed to price part of the portfolio: those
    // rows carry "N/A" only because the quote feed was down, and caching them
    // makes the blank grades outlive the outage.
    const canStoreGrades = (
      gradePeriod === '1y'
      && gradeResultsAreCurrent
      && Boolean(activePortfolioGrade.overall)
      && gradeUnpriced.length === 0
    )
    writeDashboardCache(dashboardCacheKey, {
      incomeSummary,
      portfolioValue,
      weekPayments,
      weekToday,
      forwardIncome,
      tickerGrades: canStoreGrades ? withoutGradeBreakdowns(activeTickerGrades) : (previousCached.tickerGrades || {}),
      tickerRisk: canStoreGrades ? activeTickerRisk : (previousCached.tickerRisk || {}),
      tickerClosureRisk: canStoreGrades ? activeTickerClosureRisk : (previousCached.tickerClosureRisk || {}),
      portfolioGrade: canStoreGrades ? withoutGradeBreakdowns(activePortfolioGrade, true) : (previousCached.portfolioGrade || {}),
      overviewGroups,
      overviewCategories,
      overviewIncome,
      dailyChange,
    })
  }, [
    dashboardCacheKey,
    loading,
    holdings,
    incomeSummary,
    portfolioValue,
    weekPayments,
    weekToday,
    forwardIncome,
    activeTickerGrades,
    activeTickerRisk,
    activeTickerClosureRisk,
    activePortfolioGrade,
    gradeResultsAreCurrent,
    gradePeriod,
    gradeUnpriced,
    overviewGroups,
    overviewCategories,
    overviewIncome,
    dailyChange,
  ])

  useEffect(() => {
    setOverviewCategoryId(null)
    setOverviewSubcategoryId(null)
  }, [selection, basisMode])

  useEffect(() => {
    if (overviewCategoryId == null || !overviewCategories) return
    const category = overviewCategories.find(item => String(item.id) === String(overviewCategoryId))
    if (!category) {
      setOverviewCategoryId(null)
      setOverviewSubcategoryId(null)
      return
    }
    // A sub-category id (at any depth) or "direct:<id>" must still exist in
    // this category; "all" / "unassigned" always do.
    const subExists = id => (category.subcategories || []).some(item => String(item.id) === String(id))
    const sub = overviewSubcategoryId
    const stillValid = sub == null
      || sub === OVERVIEW_SUB_ALL
      || sub === OVERVIEW_SUB_UNASSIGNED
      || (typeof sub === 'string' && sub.startsWith(OVERVIEW_SUB_DIRECT)
        ? subExists(sub.slice(OVERVIEW_SUB_DIRECT.length))
        : subExists(sub))
    if (!stillValid) setOverviewSubcategoryId(null)
  }, [overviewCategories, overviewCategoryId, overviewSubcategoryId])

  // Derived totals
  const totals = useMemo(() => {
    if (!holdings.length) return {}
    const sum = (key) => holdings.reduce((s, h) => s + (h[key] || 0), 0)
    const purchaseValue = sum('purchase_value')
    const currentValue = sum('current_value')
    const gainLoss = sum('gain_or_loss')
    const totalDivs = sum('total_divs_received')
    const rawYtd = sum('ytd_divs')
    const ytdDivs = incomeSummary?.ytd_income ?? rawYtd ?? 0
    // Forward income comes from the Month calendar's next twelve months when it
    // has loaded; until then (or if it fails) the holdings' annual estimate.
    const calendarIncome = forwardIncomeTotals(forwardIncome, holdings)
    const incomeFromCalendar = Boolean(calendarIncome)
    const monthlyIncome = calendarIncome ? calendarIncome.monthlyIncome : sum('approx_monthly_income')
    const monthlyReinvested = calendarIncome ? calendarIncome.monthlyReinvested : sum('monthly_income_reinvested')
    const monthlyNotReinvested = calendarIncome ? calendarIncome.monthlyNotReinvested : sum('monthly_income_not_reinvested')
    const annualIncome = calendarIncome ? calendarIncome.annualIncome : sum('estim_payment_per_year')
    const dividendPaid = sum('dividend_paid')
    const withdraw8Annual = sum('withdraw_8pct_cost_annually')
    const withdraw8Monthly = sum('withdraw_8pct_per_month')
    const cashNotReinvested = sum('cash_not_reinvested')
    const totalCashReinvested = sum('total_cash_reinvested')
    const sharesBoughtFromDividend = sum('shares_bought_from_dividend')
    const sharesBoughtInYear = sum('shares_bought_in_year')
    const sharesInMonth = sum('shares_in_month')
    const dripSharesMonthly = holdings.reduce((s, h) => s + sharesFromDrip(h.approx_monthly_income, h), 0)
    const dripSharesYearly = holdings.reduce((s, h) => s + sharesFromDrip(h.estim_payment_per_year, h), 0)
    // This month's cards read the Dividend Calendar's month: recorded cash plus
    // the payments still scheduled. Recorded payments keep the reinvested share
    // matched to their [DRIP] purchases. Without the calendar (still loading,
    // failed, or a cached answer from last month) they fall back to the income
    // summary's month-to-date figures.
    const summaryMonthIncome = Number(incomeSummary?.current_month_income)
    const summaryMonthReinvested = incomeSummary?.current_month_income_reinvested
    const recordedReinvestFraction = (
      incomeSummary?.current_month_income_source === 'dividend_payments'
      && summaryMonthIncome > 0
      && summaryMonthReinvested != null
    ) ? Number(summaryMonthReinvested) / summaryMonthIncome : null
    const calendarMonthTotals = currentMonthCalendarTotals(forwardIncome, holdings, { recordedReinvestFraction })
    const calendarMonth = calendarMonthTotals?.month === localMonthKey() ? calendarMonthTotals : null
    const rawMonthIncome = sum('current_month_income')
    const currentMonthIncome = calendarMonth
      ? calendarMonth.income
      : (incomeSummary?.current_month_income ?? rawMonthIncome ?? 0)
    const currentMonthIncomeDelta = currentMonthIncome - monthlyIncome
    const currentMonthReinvested = calendarMonth
      ? calendarMonth.reinvested
      : (incomeSummary?.current_month_income_reinvested ?? null)
    const currentMonthNotReinvested = calendarMonth
      ? calendarMonth.notReinvested
      : (incomeSummary?.current_month_income_not_reinvested ?? null)
    const currentMonthReinvestPct = calendarMonth
      ? calendarMonth.reinvestPct
      : ((currentMonthReinvested != null && currentMonthIncome)
        ? (currentMonthReinvested / currentMonthIncome) : null)
    const currentMonthFromCalendar = Boolean(calendarMonth)
    const currentMonthRecorded = calendarMonth ? calendarMonth.recorded : null
    const currentMonthScheduled = calendarMonth ? calendarMonth.scheduled : null

    let avgYoc = 0
    const valid = holdings.filter(h => h.purchase_value > 0 && h.annual_yield_on_cost != null)
    if (valid.length) {
      const wSum = valid.reduce((s, h) => s + h.purchase_value, 0)
      avgYoc = valid.reduce((s, h) => s + h.annual_yield_on_cost * h.purchase_value, 0) / wSum
    }

    const currentYield = currentValue ? (annualIncome / currentValue) : 0
    const priceReturn = purchaseValue ? (gainLoss / purchaseValue) : 0
    const totalReturn = purchaseValue ? ((gainLoss + totalDivs) / purchaseValue) : 0
    const reinvestPct = monthlyIncome ? (monthlyReinvested / monthlyIncome) : 0

    const cashValue = Number(portfolioValue?.cash_value || 0)
    const distributionsSinceImport = portfolioValue?.distributions_since_import || null
    const accountValue = portfolioValue?.account_value == null
      ? currentValue
      : Number(portfolioValue.account_value)

    const lifetimeIncome = incomeSummary?.lifetime_income ?? totalDivs
    return { totalDivs, lifetimeIncome, ytdDivs, incomeFromCalendar, monthlyIncome,monthlyReinvested, monthlyNotReinvested, reinvestPct, annualIncome, dividendPaid, withdraw8Annual, withdraw8Monthly, cashNotReinvested, totalCashReinvested, sharesBoughtFromDividend, sharesBoughtInYear, sharesInMonth, dripSharesMonthly, dripSharesYearly, currentValue, cashValue, distributionsSinceImport, accountValue, avgYoc, currentYield, priceReturn, totalReturn, purchaseValue, gainLoss, currentMonthIncome, currentMonthIncomeDelta, currentMonthReinvested, currentMonthNotReinvested, currentMonthReinvestPct, currentMonthFromCalendar, currentMonthRecorded, currentMonthScheduled }
  }, [holdings, incomeSummary, portfolioValue, forwardIncome])

  const marketExposure = useMemo(() => {
    const betas = activePortfolioGrade?.benchmark_betas || {}
    const selectedBeta = betaBenchmark === 'nasdaq'
      ? (betas.nasdaq ?? activePortfolioGrade?.beta_nasdaq)
      : (betas.sp500 ?? activePortfolioGrade?.beta_sp500 ?? activePortfolioGrade?.beta)
    const betaNumber = selectedBeta == null ? null : Number(selectedBeta)
    const currentValue = Number(totals.currentValue || 0)
    const betaAdjustedExposure = Number.isFinite(betaNumber) ? currentValue * betaNumber : null
    return { beta: betaNumber, betaAdjustedExposure }
  }, [activePortfolioGrade, betaBenchmark, totals.currentValue])

  const trackerPortfolioMetrics = trackerPerformance?.portfolio_metrics || {}
  const trackerOpenPositionMetrics = trackerPerformance?.open_position_metrics || trackerPortfolioMetrics
  const trackerPerformanceRange = formatPerformanceRange(
    trackerPerformance?.actual_start_date || trackerPerformance?.requested_start_date,
    trackerPerformance?.actual_end_date || trackerPerformance?.requested_end_date,
  )
  const trackerAccountingCoverage = formatAccountingCoverage(trackerPortfolioMetrics)
  const trackerCoverageIsPartial = isCoverageMaterial(trackerPortfolioMetrics)
  const trackerCoverageWarning = formatCoverageShortfall(trackerPortfolioMetrics)
  const trackerPerformanceByTicker = useMemo(() => new Map(
    (trackerPerformance?.performance_rows || []).map(row => [
      String(row.ticker || '').trim().toUpperCase(),
      row,
    ]),
  ), [trackerPerformance])

  // Enrich holdings with computed fields
  const enrichedHoldings = useMemo(() => {
    return holdings
      .filter(h => h.quantity > 0)
      .map(h => {
        const trackerRow = trackerPerformanceByTicker.get(String(h.ticker || '').trim().toUpperCase())
        const pv = h.purchase_value || 0
        const gl = h.gain_or_loss || 0
        const td = h.total_divs_received || 0
        const cv = h.current_value || 0
        const totalCv = totals.currentValue || 1
        const priceReturn = pv ? (gl / pv) : 0
        // Total return divides by the same invested-cost floor used for
        // paid-for-itself (see backend _apply_basis_mode_to_holdings), not just
        // the residual purchase_value — otherwise a trimmed position's lifetime
        // dividends (earned on far more shares than remain) blow the % up.
        const totalReturnBasis = h.total_return_basis || pv
        const totalReturnDivs = h.total_return_divs_component != null ? h.total_return_divs_component : td
        // Gains/losses already realized on shares that were trimmed off (not
        // just the unrealized gl on what's left) — without this, a trimmed
        // position with zero dividends can show a total return that doesn't
        // match its price return even though nothing else changed.
        const totalReturnRealized = h.total_return_realized_component || 0
        const totalReturn = totalReturnBasis ? ((gl + totalReturnDivs + totalReturnRealized) / totalReturnBasis) : 0
        const periodPriceReturn = trackerRow?.price_return_pct
        const periodTotalReturn = trackerRow?.total_return_pct
        const rvyYield = rvyMode === 'yoc' ? h.annual_yield_on_cost : h.current_annual_yield
        const rvyAnnualYieldPct = (rvyYield || 0) * 100
        // The tracker return covers the selected range, so the yield compared
        // against it is scaled to that same window — an annual yield would mark
        // every payer "Poor" on a 1D or 7D range by construction.
        const rvyWindowYieldPct = prorateAnnualYield(
          rvyAnnualYieldPct,
          trackerRow?.actual_start_date,
          trackerRow?.actual_end_date,
        )
        const rvy = periodTotalReturn != null && rvyWindowYieldPct != null
          ? returnVsYield(periodTotalReturn, rvyWindowYieldPct)
          : null
        return {
          ...h,
          lifetime_price_return_pct: priceReturn,
          lifetime_total_return_pct: totalReturn,
          price_return_pct: periodPriceReturn != null ? periodPriceReturn / 100 : null,
          total_return_pct: periodTotalReturn != null ? periodTotalReturn / 100 : null,
          tracker_start_value: trackerRow?.start_value,
          tracker_actual_start_date: trackerRow?.actual_start_date,
          tracker_actual_end_date: trackerRow?.actual_end_date,
          pct_of_account: totalCv ? (cv / totalCv) : 0,
          drip_shares_monthly: sharesFromDrip(h.approx_monthly_income, h),
          drip_shares_yearly: sharesFromDrip(h.estim_payment_per_year, h),
          current_month_income_delta: (h.current_month_income || 0) - (h.approx_monthly_income || 0),
          rvy_annual_yield_pct: rvyAnnualYieldPct,
          ret_vs_yld: rvy,
          ret_vs_yld_sort: rvy ? rvy.spread : -999,
          _risk: activeTickerRisk[h.ticker] || null,
          _closure: activeTickerClosureRisk[h.ticker] || null,
          _closure_sort: closureRank(activeTickerClosureRisk[h.ticker]),
          _beta_sort: activeTickerRisk[h.ticker]?.beta ?? -999,
          _delta_up_sort: activeTickerRisk[h.ticker]?.delta_up ?? -999,
          _delta_down_sort: activeTickerRisk[h.ticker]?.delta_down ?? -999,
          _ex_div_sort: exPaySortKey(h.ex_div_date),
          _pay_date_sort: exPaySortKey(h.div_pay_date),
          _grade_sort: ({ 'A+': 13, 'A': 12, 'A-': 11, 'B+': 10, 'B': 9, 'B-': 8, 'C+': 7, 'C': 6, 'C-': 5, 'D+': 4, 'D': 3, 'D-': 2, 'F': 1 })[activeTickerGrades[h.ticker]?.grade] || 0,
        }
      })
  }, [holdings, totals, trackerPerformanceByTicker, activeTickerGrades, activeTickerRisk, activeTickerClosureRisk, rvyMode])
  // A withheld change arrives as amount: null, and Number(null) is 0 — which
  // would print "+$0.00" instead of saying the closes are missing.
  const dailyChangeAmount = dailyChange?.amount == null ? NaN : Number(dailyChange.amount)
  const dailyChangePercent = dailyChange?.percent == null ? NaN : Number(dailyChange.percent)
  const hasDailyChange = Number.isFinite(dailyChangeAmount) && Number.isFinite(dailyChangePercent)
  const dailyChangeColor = !hasDailyChange
    ? 'var(--text-dim)'
    : dailyChangeAmount > 0
      ? 'var(--pos)'
      : dailyChangeAmount < 0
        ? 'var(--neg)'
        : 'var(--text)'
  const dailyChangeValue = hasDailyChange
    ? `${formatMoney(dailyChangeAmount, { signed: true })} (${dailyChangePercent >= 0 ? '+' : ''}${dailyChangePercent.toFixed(2)}%)`
    : refreshStatus?.startsWith('Updating')
      ? 'Updating...'
      : 'Unavailable'
  const dailyChangeSub = dailyChange?.previous_date && dailyChange?.as_of_date
    ? `${shortDate(dailyChange.previous_date)} to ${shortDate(dailyChange.as_of_date)}`
    : null
  const dailyChangeMissingTickers = Array.isArray(dailyChange?.missing_tickers) ? dailyChange.missing_tickers : []
  const dailyChangeMissingDays = Object.keys(dailyChange?.missing_by_session || {})
    .map(shortDate)
    .filter(Boolean)
    .join(' or ')
  const dailyChangeNote = dailyChangeMissingTickers.length === 0
    ? undefined
    : hasDailyChange
      ? `Leaves out ${dailyChangeMissingTickers.length} holding${dailyChangeMissingTickers.length === 1 ? '' : 's'} with no ${dailyChangeMissingDays} close`
      : `Yahoo has no ${dailyChangeMissingDays} close for ${dailyChangeMissingTickers.length} of ${dailyChange?.tickers_total || dailyChangeMissingTickers.length} holdings`
  const dailyChangeTitle = dailyChangeMissingTickers.length > 0
    ? 'Price move between the last two market closes, based on current share counts. '
      + 'Holdings without a close on both days are left out rather than compared across other dates'
      + `${hasDailyChange ? '' : ', and too few have both closes for an account figure'}. `
      + `Missing: ${dailyChangeMissingTickers.slice(0, 12).join(', ')}`
      + `${dailyChangeMissingTickers.length > 12 ? `, +${dailyChangeMissingTickers.length - 12} more` : ''}.`
    : 'Price move between the last two market closes, based on current share counts.'
  const irrDetails = portfolioValue?.irr_details || null
  const portfolioIrr = portfolioValue?.irr == null ? null : Number(portfolioValue.irr)
  const hasPortfolioIrr = Number.isFinite(portfolioIrr)
  const unreconciledIrrValuePct = Number(irrDetails?.unreconciled_current_value_pct)
  const excludedIrrValuePct = Number(irrDetails?.excluded_current_value_pct)
  const appliedIrrExclusions = useMemo(
    () => normalizeIrrExclusions(irrDetails?.excluded_tickers || irrExcludedTickers),
    [irrDetails?.excluded_tickers, irrExcludedTickers],
  )
  const irrSub = hasPortfolioIrr && irrDetails?.start_date
    ? `Money-weighted${Number.isFinite(excludedIrrValuePct) && excludedIrrValuePct > 0 ? ` · ${excludedIrrValuePct.toFixed(1)}% excluded` : ''} · since ${shortDate(irrDetails.start_date)}`
    : irrDetails?.coverage_complete === false && Number.isFinite(unreconciledIrrValuePct) && unreconciledIrrValuePct > 0
      ? `${unreconciledIrrValuePct.toFixed(1)}% of value lacks reconciled history`
      : irrDetails?.coverage_complete === false
        ? 'Cash-flow history is incomplete'
      : null
  const irrTitle = hasPortfolioIrr
    ? `Annualized money-weighted return from dated buys, sells, fees, recorded dividends, and current holdings value. Idle account cash is excluded.${appliedIrrExclusions.length ? ` Filtered result excludes: ${appliedIrrExclusions.join(', ')}.` : ''}`
    : irrDetails?.reason || 'Complete dated investment cash flows are required to calculate IRR.'
  const irrExclusionOptions = useMemo(() => {
    const reasonsByTicker = new Map()
    const addReason = (ticker, reason) => {
      const key = String(ticker || '').trim().toUpperCase()
      if (!key) return
      const reasons = reasonsByTicker.get(key) || []
      if (reason && !reasons.includes(reason)) reasons.push(reason)
      reasonsByTicker.set(key, reasons)
    }
    ;(irrDetails?.missing_transaction_tickers || []).forEach(ticker => addReason(ticker, 'No complete trade history'))
    ;(irrDetails?.invalid_transaction_tickers || []).forEach(ticker => addReason(ticker, 'Missing or future trade date'))
    ;(irrDetails?.zero_value_transaction_tickers || []).forEach(ticker => addReason(ticker, 'Trade has no cash value'))
    ;(irrDetails?.unpaired_transfer_tickers || []).forEach(ticker => addReason(ticker, 'Transfer history is incomplete'))
    ;(irrDetails?.share_mismatches || []).forEach(item => addReason(item.ticker, 'Trade shares do not match current shares'))
    ;(irrDetails?.missing_dividend_tickers || []).forEach(item => addReason(item.ticker, `Missing ${fmt(item.missing_amount)} of dated dividends`))
    appliedIrrExclusions.forEach(ticker => addReason(ticker, 'Currently excluded'))

    const holdingByTicker = new Map(holdings.map(holding => [
      String(holding.ticker || '').toUpperCase(),
      holding,
    ]))
    return [...reasonsByTicker.entries()]
      .map(([ticker, reasons]) => ({
        ticker,
        reasons,
        description: holdingByTicker.get(ticker)?.description || '',
        currentValue: Number(holdingByTicker.get(ticker)?.current_value || 0),
      }))
      .sort((a, b) => b.currentValue - a.currentValue || a.ticker.localeCompare(b.ticker))
  }, [appliedIrrExclusions, holdings, irrDetails])

  const applyIrrExclusions = useCallback(() => {
    const next = normalizeIrrExclusions(irrExclusionDraft)
    persistIrrExclusions(selection, next)
    setIrrExcludedTickers(next)
    setIrrExclusionOpen(false)
    setIrrExclusionLoading(true)
    pf(portfolioValuePath(selection, next))
      .then(safeJson)
      .then(setPortfolioValue)
      .catch(() => {})
      .finally(() => setIrrExclusionLoading(false))
  }, [irrExclusionDraft, pf, selection])

  const fullTrackerPriceReturn = trackerPortfolioMetrics.price_return_pct == null
    ? null
    : Number(trackerPortfolioMetrics.price_return_pct) / 100
  const fullTrackerPriceReturnDollar = trackerPortfolioMetrics.price_return_dollar == null
    ? null
    : Number(trackerPortfolioMetrics.price_return_dollar)
  const trackerPriceReturnValue = fullTrackerPriceReturnDollar == null
    ? pct(fullTrackerPriceReturn)
    : `${fmt(fullTrackerPriceReturnDollar)} (${pct(fullTrackerPriceReturn)})`
  const fullOpenLotPriceReturn = trackerOpenPositionMetrics.price_return_pct == null
    ? null
    : Number(trackerOpenPositionMetrics.price_return_pct) / 100
  const fullOpenLotTotalReturn = trackerOpenPositionMetrics.total_return_pct == null
    ? null
    : Number(trackerOpenPositionMetrics.total_return_pct) / 100
  const fullTrackerTotalReturn = trackerPortfolioMetrics.total_return_pct == null
    ? null
    : Number(trackerPortfolioMetrics.total_return_pct) / 100
  const fullTrackerTotalReturnDollar = trackerPortfolioMetrics.total_return_dollar == null
    ? null
    : Number(trackerPortfolioMetrics.total_return_dollar)
  const trackerTotalReturnValue = (
    isLifetimePerformancePeriod(gradePeriod) && fullTrackerTotalReturnDollar != null
      ? `${fmt(fullTrackerTotalReturnDollar)} (${pct(fullTrackerTotalReturn)})`
      : pct(fullTrackerTotalReturn)
  )
  const refreshPortfolioCoverage = useCallback(() => invalidateNavAssessment(), [])

  const gradeColor = (v) => v >= 0 ? 'var(--pos)' : 'var(--neg)'
  const currentMonth = new Date().toLocaleString('default', { month: 'long' })
  const forwardIncomeSub = totals.incomeFromCalendar ? 'Calendar, next 12 months' : 'Forward run-rate'

  const currentMonthSub = useMemo(() => {
    if (totals.currentMonthFromCalendar) {
      return totals.currentMonthRecorded > 0.005
        ? `${fmt(totals.currentMonthRecorded)} received + ${fmt(totals.currentMonthScheduled)} scheduled`
        : 'Dividend calendar, all scheduled'
    }
    if (!incomeSummary) return null
    if (incomeSummary.current_month_income_source === 'dividend_payments') {
      const rows = Number(incomeSummary.current_month_payment_rows || 0)
      const through = shortDate(incomeSummary.current_month_payment_through)
      return `${rows} recorded payment${rows === 1 ? '' : 's'}${through ? ` through ${through}` : ''}`
    }
    if (incomeSummary.current_month_income_source === 'monthly_payouts') {
      return 'Monthly payout history'
    }
    return 'Holding estimates'
  }, [incomeSummary, totals.currentMonthFromCalendar, totals.currentMonthRecorded, totals.currentMonthScheduled])

  // The same live account value as the Portfolio Value card, which the chart's
  // last point always shows; an earlier recorded close only appears in its hover.
  const liveNavDate = portfolioValue?.live_nav_date || null
  const liveAccountValue = portfolioValue?.account_value ?? null
  const totalReturnGaps = useMemo(() => totalReturnGapLines(navHistory), [navHistory])
  // The chart has its own range buttons (YTD through 5Y, and Max up to 20
  // years), separate from the Shared Performance Date Range. Only ranges the
  // recorded history reaches back to are offered; a remembered pick the
  // history does not cover (another account, say) shows Max instead.
  const navHistoryWithLive = useMemo(
    () => withLiveNavPoint(navHistory, { date: liveNavDate, value: liveAccountValue }),
    [navHistory, liveNavDate, liveAccountValue],
  )
  const navChartToday = todayInputValue()
  const navChartRanges = useMemo(
    () => availableNavChartRanges(navHistoryWithLive, navChartToday),
    [navHistoryWithLive, navChartToday],
  )
  const activeNavChartRange = effectiveNavChartRange(navChartRange, navChartRanges)
  const navChartRangeLabel = NAV_CHART_RANGES.find(range => range.value === activeNavChartRange)?.label || ''
  const navChartWindow = useMemo(
    () => navChartRangeWindow(activeNavChartRange, navChartToday),
    [activeNavChartRange, navChartToday],
  )
  const navChartPoints = useMemo(() => {
    const isTotalReturn = navReturnMode === 'total'
    const history = navHistoryForWindow(
      navHistoryWithLive,
      navChartWindow && { ...navChartWindow, anchored: false },
    )
    return resampleNavHistory(history
      .map(r => ({
        date: r.date,
        value: Number(isTotalReturn ? (r.total_return_value ?? r.value) : r.value),
        portfolioValue: Number(r.value),
        withdrawnAfter: Number(r.net_withdrawn_after) || 0,
        liveNote: navLiveNote(r),
      }))
      .filter(r => r.date && Number.isFinite(r.value)), navHistoryInterval)
  }, [navHistoryWithLive, navReturnMode, navHistoryInterval, navChartWindow])
  const sharedPeriodLabel = PERFORMANCE_PERIODS.find(option => option.key === gradePeriod)?.label || ''

  useEffect(() => {
    const el = navChartRef.current
    const points = navChartPoints
    if (!el || !window.Plotly || points.length < 1) return
    const isTotalReturn = navReturnMode === 'total'

    const dates = points.map(r => r.date)
    const values = points.map(r => r.value)
    const dateTimes = points
      .map(r => new Date(`${r.date}T00:00:00`).getTime())
      .filter(Number.isFinite)
    const minDate = Math.min(...dateTimes)
    const maxDate = Math.max(...dateTimes)
    // Just enough room at each end for the first and last markers, so the
    // recorded values fill the width.
    const datePadding = dateTimes.length > 1
      ? Math.max(24 * 60 * 60 * 1000, (maxDate - minDate) * 0.02)
      : 24 * 60 * 60 * 1000
    const xRange = Number.isFinite(minDate) && Number.isFinite(maxDate)
      ? [
          new Date(minDate - datePadding).toISOString().slice(0, 10),
          new Date(maxDate + datePadding).toISOString().slice(0, 10),
        ]
      : undefined
    const minValue = Math.min(...values)
    const maxValue = Math.max(...values)
    const valuePadding = minValue === maxValue
      ? Math.max(Math.abs(maxValue) * 0.02, 1)
      : Math.max((maxValue - minValue) * 0.25, Math.abs(maxValue) * 0.01, 1)
    const yRange = [
      Math.max(0, minValue - valuePadding),
      maxValue + valuePadding,
    ]
    const singlePoint = points.length === 1
    const denseHistory = points.length > 80
    const chartWidth = el.clientWidth || 900
    const xTickCount = Math.max(3, Math.min(8, Math.floor(chartWidth / 180)))
    const markerSize = denseHistory ? 4 : 8
    const valueTrace = {
      x: dates, y: values,
      mode: singlePoint ? 'markers' : denseHistory ? 'lines' : 'lines+markers',
      name: isTotalReturn ? 'Total Return' : 'Price Return',
      line: { color: isTotalReturn ? (isDark ? '#4dff91' : '#15803d') : '#7ecfff', width: 2 },
      marker: { color: isTotalReturn ? (isDark ? '#4dff91' : '#15803d') : '#7ecfff', size: markerSize },
      textposition: 'top center',
      customdata: points.map(point => [point.portfolioValue, point.withdrawnAfter, point.liveNote]),
      hovertemplate: isTotalReturn
        ? '%{x|%b %d, %Y}<br>Total return value: $%{y:,.2f}<br>Portfolio value: $%{customdata[0]:,.2f}<br>Net withdrawn since: $%{customdata[1]:,.2f}%{customdata[2]}<extra></extra>'
        : '%{x|%b %d, %Y}<br>Portfolio value: $%{y:,.2f}%{customdata[2]}<extra></extra>',
    }
    const traces = [valueTrace]
    const oneDayMs = 24 * 60 * 60 * 1000
    const spanMs = (maxDate - minDate) + 2 * datePadding
    const isLongRange = spanMs > 370 * oneDayMs
    const ct = chartTheme(isDark)
    const dateTime = value => typeof value === 'number' ? value : new Date(
      String(value).replace(' ', 'T').replace(/^(\d{4}-\d{2}-\d{2})$/, '$1T00:00:00'),
    ).getTime()
    const calloutColor = (callout) => {
      if (callout.role === 'high') return isDark ? '#4dff91' : '#15803d'
      if (callout.role === 'low') return isDark ? '#ff8a8a' : '#b91c1c'
      if (callout.role === 'current') return isDark ? '#7ecfff' : '#0369a1'
      return ct.title
    }
    const latestName = 'Current'
    const extremaAnnotations = (range = xRange, plotWidth = Math.max(160, chartWidth - 110)) => {
      const start = range ? dateTime(range[0]) : -Infinity
      const end = range ? dateTime(range[1]) : Infinity
      return navHistoryCallouts(points, { start, end, dateTime, plotWidth, latestName }).map((callout) => {
        const color = calloutColor(callout)
        return {
          x: callout.point.date, y: callout.point.value, xref: 'x', yref: 'y',
          text: `<b>${callout.label}: ${fmt(callout.point.value)}</b>`,
          showarrow: true, arrowhead: 2, arrowcolor: color,
          ax: 0, ay: callout.offset,
          xanchor: dateTime(callout.point.date) <= (start + end) / 2 ? 'left' : 'right',
          font: { size: 12, color },
          bgcolor: ct.paper, bordercolor: color, borderpad: 4,
        }
      })
    }
    const xaxis = {
      gridcolor: ct.grid,
      color: ct.font,
      type: 'date',
      tickformat: isLongRange ? '%b %Y' : '%b %d',
      tickangle: 0,
      automargin: true,
    }
    if (isLongRange) {
      xaxis.nticks = xTickCount
    } else {
      const spanDays = Math.max(1, Math.ceil(spanMs / oneDayMs))
      const tickStepDays = Math.max(1, Math.round(spanDays / xTickCount))
      xaxis.dtick = tickStepDays * oneDayMs
    }
    if (xRange) xaxis.range = xRange
    // Name the range. Only covered ranges are offered, so a 1Y view always
    // spans a year; Max says it is everything recorded.
    const recordedRange = `${formatPerformanceDate(dates[0])} to ${formatPerformanceDate(dates[dates.length - 1])}`
    const chartRange = activeNavChartRange === 'max'
      ? `All recorded values · ${recordedRange}`
      : `${navChartRangeLabel} · ${recordedRange}`
    const layout = {
      template: ct.template,
      paper_bgcolor: ct.paper, plot_bgcolor: ct.plot,
      title: {
        text: `${isTotalReturn ? 'Portfolio Total Return Value History' : 'Portfolio Value History'}${chartRange ? `<br><sup>${chartRange}</sup>` : ''}`,
        font: { size: 15, color: ct.title },
      },
      xaxis,
      yaxis: { title: { text: isTotalReturn ? 'Value, Adjusted for Withdrawals ($)' : 'Portfolio Value ($)', font: { size: 12, color: ct.font } }, gridcolor: ct.grid, color: ct.font, tickprefix: '$', range: yRange },
      margin: { l: 90, r: 20, t: 70, b: 52 },
      height: 340,
      hovermode: 'x unified',
      annotations: extremaAnnotations(),
    }
    let disposed = false
    let resizeTimer = 0
    let lastPlotWidth = Math.max(160, chartWidth - 110)
    const updateExtrema = event => {
      if (disposed || !Object.keys(event).some(key => key.startsWith('xaxis.range') || key === 'xaxis.autorange')) return
      // Read the settled axis range so zoom, pan, and reset use only visible points.
      const plotWidth = Math.max(160, (el.clientWidth || chartWidth) - 110)
      lastPlotWidth = plotWidth
      window.Plotly.relayout(el, { annotations: extremaAnnotations(el.layout.xaxis.range, plotWidth) })
        .catch(err => console.warn('Unable to update NAV history high, low, and current labels', err))
    }
    const onResize = () => {
      if (disposed) return
      window.clearTimeout(resizeTimer)
      resizeTimer = window.setTimeout(() => {
        if (disposed || !el.layout?.xaxis) return
        const plotWidth = Math.max(160, (el.clientWidth || chartWidth) - 110)
        if (plotWidth === lastPlotWidth) return
        lastPlotWidth = plotWidth
        window.Plotly.relayout(el, { annotations: extremaAnnotations(el.layout.xaxis.range, plotWidth) })
          .catch(err => console.warn('Unable to update NAV history high, low, and current labels', err))
      }, 120)
    }
    const resizeObserver = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(onResize)
    try {
      window.Plotly.newPlot(el, traces, layout, { responsive: true, displayModeBar: false })
        .then(() => {
          if (disposed) return
          el.on('plotly_relayout', updateExtrema)
          resizeObserver?.observe(el)
        })
        .catch(err => console.warn('Unable to render NAV history chart', err))
    } catch (err) {
      console.warn('Unable to render NAV history chart', err)
    }
    return () => {
      disposed = true
      window.clearTimeout(resizeTimer)
      resizeObserver?.disconnect()
      try {
        if (el) {
          el.removeListener?.('plotly_relayout', updateExtrema)
          window.Plotly.purge(el)
        }
      } catch {
        // Plot cleanup should not affect dashboard rendering.
      }
    }
  }, [navChartPoints, activeNavChartRange, navChartRangeLabel, navReturnMode, isDark])

  // Needs attention items whose details live in the Risk and grade section:
  // open that section, expand the detail, and scroll to it.
  // Looked up inside this page: Split View can mount the Dashboard twice.
  const showInPage = useCallback((target) => {
    const page = dashboardPageRef.current
    const section = page?.querySelector('#dash-risk')
    if (section && !section.open) section.open = true
    if (target === 'closure') setClosureExpandToken(token => token + 1)
    const id = target === 'closure' ? '#dash-closure-risk' : '#dash-nav-assessment'
    window.requestAnimationFrame(() => window.requestAnimationFrame(() => {
      const el = page?.querySelector(id) || section
      el?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }))
  }, [])

  const secondaryPeriodActive = !PRIMARY_PERIOD_KEYS.includes(gradePeriod)
  const pricesUpdatedLabel = lastPricesAt
    ? `Prices updated ${lastPricesAt.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' })}`
    : null

  // Income against spending, when a Cash Flow plan has expenses. Both sides are
  // monthly and before tax, so the line reads the same as the card above it.
  const averageMonthlyExpenses = Number(cashFlowSummary?.normalized_monthly_expenses)
  const expenseCoverage = Number.isFinite(averageMonthlyExpenses) && averageMonthlyExpenses > 0 && totals.monthlyIncome > 0
    ? { expenses: averageMonthlyExpenses, pct: (totals.monthlyIncome / averageMonthlyExpenses) * 100 }
    : null

  const concentration = useMemo(() => {
    const total = enrichedHoldings.reduce((sum, h) => sum + (Number(h.current_value) || 0), 0)
    if (!(total > 0) || enrichedHoldings.length < 6) return null
    const top5 = [...enrichedHoldings]
      .sort((a, b) => (Number(b.current_value) || 0) - (Number(a.current_value) || 0))
      .slice(0, 5)
      .map(h => ({ ticker: h.ticker, share: (Number(h.current_value) || 0) / total }))
    return { top5, top5Share: top5.reduce((sum, row) => sum + row.share, 0) }
  }, [enrichedHoldings])

  // Needs attention: the Action Center's highest-priority items, plus a note
  // when open positions sit well below what was paid for them. The all-clear
  // item only shows when nothing else does.
  const attentionItems = useMemo(() => {
    const items = (actionCenter?.items || []).filter(item => !item.completed)
    const flagged = items.filter(item => item.priority !== 'success')
    const purchaseValue = Number(totals.purchaseValue) || 0
    const gainLoss = Number(totals.gainLoss) || 0
    const belowCost = purchaseValue > 0 ? gainLoss / purchaseValue : 0
    const belowCostItem = belowCost <= -0.05 ? {
      id: 'dashboard-below-cost',
      priority: 'info',
      title: `Open positions are ${pct(-belowCost)} below cost`,
      detail: `Unrealized ${fmt(gainLoss)} on ${fmt(purchaseValue)} invested, at the selected cost basis. `
        + `Distributions received to date: ${fmt(totals.totalDivs)}.`,
      route: '/gains-losses',
    } : null
    if (!flagged.length && !belowCostItem) return items.slice(0, 4)
    return [...flagged.slice(0, belowCostItem ? 3 : 4), belowCostItem].filter(Boolean)
  }, [actionCenter, totals.purchaseValue, totals.gainLoss, totals.totalDivs])

  // Header summaries for the collapsible sections: the few numbers that say
  // whether a section is worth opening today.
  const signTone = value => (value == null || !Number.isFinite(Number(value)) ? undefined : Number(value) >= 0 ? 'pos' : 'neg')
  const gradeLetter = activePortfolioGrade.overall || null
  const gradeTone = !gradeLetter ? undefined : /^[AB]/.test(gradeLetter) ? 'pos' : /^C/.test(gradeLetter) ? undefined : 'neg'
  const closureFlagCount = enrichedHoldings.filter(h => isAtClosureRisk(h._closure)).length
  const largestGroup = (overviewGroups || []).reduce((best, group) => (!best || group.value > best.value ? group : best), null)
  const incomeGlance = (
    <>
      <Glance label="Lifetime" value={fmt(totals.lifetimeIncome, 0)} tone="pos" />
      <Glance label="YTD" value={fmt(totals.ytdDivs, 0)} tone="pos" />
      {incomeTrend?.available && (
        <Glance label="vs last year" value={signedPct(incomeTrend.change_pct, 1)} tone={signTone(incomeTrend.change_pct)} />
      )}
      <Glance label="Reinvested" value={pct(totals.reinvestPct)} />
      <Glance label="Yield on cost" value={pct(totals.avgYoc)} />
    </>
  )
  const performanceGlance = isLifetimePerformancePeriod(gradePeriod) ? (
    <Glance label="Lifetime price" value={trackerPerformanceLoading ? 'Loading…' : trackerPriceReturnValue} tone={signTone(fullTrackerPriceReturn)} />
  ) : (
    <>
      <Glance label="Open lots total" value={trackerPerformanceLoading ? 'Loading…' : pct(fullOpenLotTotalReturn)} tone={signTone(fullOpenLotTotalReturn)} />
      <Glance label="Open lots price" value={trackerPerformanceLoading ? 'Loading…' : pct(fullOpenLotPriceReturn)} tone={signTone(fullOpenLotPriceReturn)} />
      <Glance
        label={appliedIrrExclusions.length ? 'Filtered IRR' : 'IRR'}
        value={hasPortfolioIrr ? pct(portfolioIrr) : 'Unavailable'}
        tone={hasPortfolioIrr ? signTone(portfolioIrr) : undefined}
      />
    </>
  )
  const riskGlance = (
    <>
      <Glance
        label="Grade"
        value={gradeLetter || (isLifetimePerformancePeriod(gradePeriod) ? 'n/a for Open G/L' : tickerRiskLoading ? 'Loading…' : '—')}
        tone={gradeTone}
      />
      <Glance label="Beta" value={Number.isFinite(marketExposure.beta) ? `${marketExposure.beta.toFixed(2)}x` : null} />
      <Glance label="Sharpe" value={activePortfolioGrade.sharpe != null ? fmtRatio(activePortfolioGrade.sharpe) : null} />
      <Glance label="Top 5" value={concentration ? pct(concentration.top5Share) : null} />
      {closureFlagCount > 0 && (
        <Glance value={`${closureFlagCount} closure risk`} tone="warn" />
      )}
    </>
  )
  const holdingsGlance = (
    <>
      <Glance value={`${enrichedHoldings.length} holding${enrichedHoldings.length === 1 ? '' : 's'}`} />
      {overviewGroups?.length > 0 && (
        <Glance value={`${overviewGroups.length} ${overviewCategories ? 'categories' : 'types'}`} />
      )}
      {largestGroup && totals.currentValue > 0 && (
        <Glance label="Largest" value={`${largestGroup.name} ${pct(largestGroup.value / totals.currentValue)}`} />
      )}
    </>
  )

  if (loading) {
    return <div className="page" style={{ textAlign: 'center', padding: '3rem' }}><span className="spinner" /></div>
  }

  if (!holdings.length) {
    return (
      <div className="page">
        <h1>Portfolio Dashboard</h1>
        <div className="card">
          <p>
            No holdings yet. Open <NavLink to="/import">Broker Import</NavLink> and import a current
            Positions file for this account first, then transaction history if you want dividends,
            DRIP, and lots. Or <NavLink to="/holdings">add holdings manually</NavLink>.
          </p>
        </div>
      </div>
    )
  }

  return (
    <div className="page dashboard" ref={dashboardPageRef}>
      <TickerTape />
      <div className="dash-header">
        <div className="dash-header-title">
          <h1>Portfolio Dashboard</h1>
          <p className="dash-header-meta">
            {currentProfileName} — {enrichedHoldings.length} holding{enrichedHoldings.length !== 1 ? 's' : ''}
            {pricesUpdatedLabel ? ` · ${pricesUpdatedLabel}` : ''}
          </p>
        </div>
        <div className="dash-header-controls">
          <div className="dash-period-picker" role="group" aria-label="Shared performance date range">
            {PRIMARY_PERIODS.map(option => (
              <button
                key={option.key}
                type="button"
                className={`tab${gradePeriod === option.key ? ' active' : ''}`}
                onClick={() => setGradePeriod(option.key)}
                disabled={Boolean(periodUnavailable(option.key))}
                title={periodUnavailable(option.key) || option.hint}
                aria-pressed={gradePeriod === option.key}
              >
                {option.label}
              </button>
            ))}
            <select
              className={`dash-period-more${secondaryPeriodActive ? ' active' : ''}`}
              aria-label="More date ranges"
              value={secondaryPeriodActive ? gradePeriod : ''}
              onChange={event => { if (event.target.value) setGradePeriod(event.target.value) }}
            >
              <option value="">More…</option>
              {SECONDARY_PERIODS.map(option => (
                <option
                  key={option.key}
                  value={option.key}
                  disabled={Boolean(periodUnavailable(option.key))}
                  title={periodUnavailable(option.key) || option.hint}
                >
                  {option.label}
                </option>
              ))}
            </select>
            <span
              className="dash-period-help"
              tabIndex={0}
              role="img"
              aria-label={`About date ranges. ${PERFORMANCE_RANGE_NOTE} ${GRADE_WINDOW_NOTE}`}
              title={`${PERFORMANCE_RANGE_NOTE}\n\n${GRADE_WINDOW_NOTE}`}
            >
              ⓘ
            </span>
          </div>
        {refreshStatus && (
          <span className="alert alert-info" style={{ margin: 0, padding: '0.3rem 0.7rem', fontSize: '0.8rem' }}>
            {refreshStatus}
          </span>
        )}
        {gradeStatus && (
          <span
            className={`alert ${gradeStatus === 'Loading risk grades...' || gradeStatus === 'Grades loaded.' ? 'alert-info' : 'alert-error'}`}
            style={{ margin: 0, padding: '0.3rem 0.7rem', fontSize: '0.8rem' }}
          >
            {gradeStatus === 'Loading risk grades...' && <span className="spinner" style={{ width: 14, height: 14, marginRight: 6 }} />}
            {gradeStatus}
          </span>
        )}
        </div>
      </div>
      {(gradePeriod === 'custom' || isLifetimePerformancePeriod(gradePeriod)) && (
        <div className="dash-period-extra">
          {gradePeriod === 'custom' && (
            <div className="g2-custom-range" role="group" aria-label="Custom grade date range">
              <label>
                <span>Start date</span>
                <input
                  type="date"
                  value={gradeCustomStart}
                  min={MIN_PERFORMANCE_DATE}
                  max={gradeCustomEnd || todayInputValue()}
                  onChange={event => setGradeCustomStart(event.target.value)}
                />
              </label>
              <label>
                <span>End date</span>
                <input
                  type="date"
                  value={gradeCustomEnd}
                  min={gradeCustomStart || MIN_PERFORMANCE_DATE}
                  max={todayInputValue()}
                  onChange={event => setGradeCustomEnd(event.target.value)}
                />
              </label>
            </div>
          )}
        {isLifetimePerformancePeriod(gradePeriod) && (
          <div className="alert alert-info" style={{ marginTop: '0.65rem' }}>
            <strong>Open G/L reconciliation:</strong> {HOLDINGS_LIFETIME_MATCH_NOTE}
          </div>
        )}
        </div>
      )}
      {gradeRangeError && <div className="alert alert-error">{gradeRangeError}</div>}
      {trackerPerformanceError && (
        <div className="alert alert-error">
          Shared-period Total Return could not be loaded: {trackerPerformanceError}
        </div>
      )}

      {feedThrottle && (
        <div className="alert alert-warning" style={{ marginBottom: '1rem' }} role="alert">
          <strong>Market data is rate-limited right now — close the app for 10 minutes.</strong>
          <div style={{ fontSize: '0.82rem', marginTop: '0.35rem' }}>
            Yahoo is refusing requests from this computer, so prices, grades, NAV and the
            option scanners will read blank or return nothing. This is the data feed, not your
            data and not your filters.
          </div>
          <div style={{ fontSize: '0.82rem', marginTop: '0.35rem' }}>
            <strong>Shut the app down and wait about 10 minutes before reopening it.</strong>{' '}
            Every launch and every retry sends a fresh burst of requests, which extends the
            block instead of clearing it{feedThrottle.retry_after_sec
              ? ` (the app is holding requests for another ${Math.ceil(feedThrottle.retry_after_sec)}s)`
              : ''}.
          </div>
        </div>
      )}
      <div className="dashboard-headline-grid" aria-label="Portfolio headline metrics">
        <SummaryCard
          className="dashboard-headline-card"
          label="Portfolio Value"
          value={fmt(totals.accountValue)}
          color="var(--accent-bright)"
          sub={<span style={{ color: dailyChangeColor }}>Day: {dailyChangeValue}</span>}
          note={[
            totals.cashValue > 0 ? `Includes ${fmt(totals.cashValue)} cash` : 'No cash balance',
            distributionsSinceImportLine(totals.distributionsSinceImport, fmt),
          ].filter(Boolean).join(' · ')}
          title={[
            'Full account value: open holdings plus idle cash. The Holdings overview Value card is holdings only and excludes cash.',
            distributionsSinceImportTitle(totals.distributionsSinceImport, fmt),
            `Day: ${dailyChangeTitle}`,
            dailyChangeSub ? `Compares ${dailyChangeSub}.` : null,
            dailyChangeNote ? `${dailyChangeNote}.` : null,
          ].filter(Boolean).join(' ')}
        />
        <SummaryCard
          className="dashboard-headline-card"
          label="Est. Annual Income"
          value={fmt(totals.annualIncome)}
          color="var(--pos)"
          sub={`${fmt(totals.monthlyIncome)}/mo · ${pct(totals.currentYield)} current yield`}
          note={(
            <>
              {incomeTrend?.available ? (
                <div>
                  Last 12 mo {fmt(incomeTrend.current_total, 0)}{' '}
                  <span style={{ color: incomeTrend.change >= 0 ? 'var(--pos)' : 'var(--neg)' }}>
                    {signedPct(incomeTrend.change_pct, 1)} vs year before
                  </span>
                </div>
              ) : !expenseCoverage ? (
                <div>Yield on cost {pct(totals.avgYoc)}</div>
              ) : null}
              {expenseCoverage && (
                <div>Covers {expenseCoverage.pct.toFixed(0)}% of {fmt(expenseCoverage.expenses, 0)}/mo expenses</div>
              )}
            </>
          )}
          title={[
            totals.incomeFromCalendar ? FORWARD_INCOME_TITLE : 'Annual estimate from each holding.',
            incomeTrend?.available
              ? 'Last 12 mo is dividends received in the last 12 complete months, against the same months a year earlier (see Income vs last year below).'
              : null,
            expenseCoverage
              ? 'Expense coverage compares estimated monthly income, before tax, with average monthly expenses from Cash Flow & Sustainability.'
              : null,
          ].filter(Boolean).join(' ')}
        />
        <SummaryCard
          className="dashboard-headline-card"
          label={isLifetimePerformancePeriod(gradePeriod) ? 'Lifetime Total G/L' : `Total Return · ${sharedPeriodLabel}`}
          value={trackerPerformanceLoading ? 'Loading...' : trackerTotalReturnValue}
          color={gradeColor(fullTrackerTotalReturn)}
          sub={trackerPerformanceLoading
            ? null
            : `Price only: ${isLifetimePerformancePeriod(gradePeriod) ? trackerPriceReturnValue : pct(fullTrackerPriceReturn)}`}
          note={trackerPerformanceRange || null}
          title={isLifetimePerformancePeriod(gradePeriod)
            ? 'Cost-basis total return in dollars and percent, including lifetime distributions paid. Price only leaves distributions out.'
            : 'The transaction-aware Total Return (price change plus distributions) shown on the Total Return, Growth, and Gains & Losses pages. Includes positions fully closed during this range. Price only leaves distributions out. Open-lot versions are under Performance details.'}
        />
        <SummaryCard
          className="dashboard-headline-card"
          label={`${currentMonth} Income`}
          value={fmt(totals.currentMonthIncome)}
          color="var(--pos)"
          sub={currentMonthSub}
          note={totals.currentMonthReinvestPct != null ? `${pct(totals.currentMonthReinvestPct)} reinvested` : null}
          title={totals.currentMonthFromCalendar ? CURRENT_MONTH_CALENDAR_TITLE : undefined}
        />
      </div>
      {/* Ahead of the accounting note: the ticker list explains which positions
          were dropped, but only the weight says whether the portfolio and
          account-change boxes below are still describing this account. */}
      {trackerCoverageIsPartial && !trackerPerformanceLoading && (
        <div className="alert alert-warning">
          <strong>⚠ Partial reading — the performance figures below are not your
          account&apos;s return.</strong>
          {' '}{trackerCoverageWarning}
          {' '}This usually means the price download was throttled or came back incomplete
          for the selected range, not that those positions moved. Reload the range before
          comparing anything here with your broker.
        </div>
      )}
      <div className="dash-main-grid">
        <div className="dash-main-chart">
        {/* Portfolio Equity Curve */}
        <div className="card" style={{ padding: '0.75rem 1rem', marginBottom: '1rem' }}>
          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', alignItems: 'center', marginBottom: '0.5rem' }}>
            <h3 style={{ color: 'var(--accent-2)', margin: 0, fontSize: '1rem' }}>Portfolio Value Over Time</h3>
            <div
              role="group"
              aria-label="Portfolio value chart range"
              className="dash-chart-ranges"
              style={{ display: 'flex', marginLeft: 'auto' }}
            >
              {NAV_CHART_RANGES.filter(option => navChartRanges.includes(option.value)).map((option, index, options) => (
                <button
                  key={option.value}
                  type="button"
                  className={`btn btn-sm${activeNavChartRange === option.value ? ' btn-active' : ''}`}
                  style={{
                    borderRadius: options.length === 1
                      ? 4
                      : index === 0 ? '4px 0 0 4px' : index === options.length - 1 ? '0 4px 4px 0' : 0,
                  }}
                  aria-pressed={activeNavChartRange === option.value}
                  title={option.title}
                  onClick={() => {
                    setNavChartRange(option.value)
                    persistNavChartRange(option.value)
                  }}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <div
              role="group"
              aria-label="Portfolio value chart interval"
              style={{ display: 'flex' }}
            >
              {NAV_HISTORY_INTERVALS.map((option, index, options) => (
                <button
                  key={option.value}
                  type="button"
                  className={`btn btn-sm${navHistoryInterval === option.value ? ' btn-active' : ''}`}
                  style={{
                    borderRadius: index === 0 ? '4px 0 0 4px' : index === options.length - 1 ? '0 4px 4px 0' : 0,
                  }}
                  aria-pressed={navHistoryInterval === option.value}
                  title={option.title}
                  onClick={() => {
                    setNavHistoryInterval(option.value)
                    persistNavHistoryInterval(option.value)
                  }}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <div
              role="group"
              aria-label="Portfolio value chart return type"
              style={{ display: 'flex' }}
            >
              {[
                { value: 'price', label: 'Price Return', title: 'Show recorded portfolio value without adding dividend payments' },
                { value: 'total', label: 'Total Return', title: 'Ends at today\'s value; earlier points are shifted by money withdrawn or deposited after them, so the rise to today is investment gain including dividends' },
              ].map((option, index, options) => (
                <button
                  key={option.value}
                  type="button"
                  className={`btn btn-sm${navReturnMode === option.value ? ' btn-active' : ''}`}
                  style={{
                    borderRadius: index === 0 ? '4px 0 0 4px' : index === options.length - 1 ? '0 4px 4px 0' : 0,
                  }}
                  aria-pressed={navReturnMode === option.value}
                  title={option.title}
                  onClick={() => {
                    setNavReturnMode(option.value)
                    persistNavReturnMode(option.value)
                  }}
                >
                  {option.label}
                </button>
              ))}
            </div>
            {navReturnMode === 'total' && totalReturnGaps.length > 0 && (
              <button
                type="button"
                className={`btn btn-sm${totalReturnWarningHidden ? '' : ' btn-active'}`}
                aria-pressed={!totalReturnWarningHidden}
                title={totalReturnWarningHidden
                  ? 'Show the note about missing deposit and withdrawal history'
                  : 'Hide the note about missing deposit and withdrawal history'}
                onClick={() => {
                  const hidden = !totalReturnWarningHidden
                  setTotalReturnWarningHidden(hidden)
                  persistTotalReturnWarningHidden(hidden)
                }}
              >
                Data warning: {totalReturnWarningHidden ? 'Off' : 'On'}
              </button>
            )}
          </div>
          {navReturnMode === 'total' && totalReturnGaps.length > 0 && !totalReturnWarningHidden && navHistory.length >= 1 && (
            <div
              role="note"
              style={{
                margin: '0 0 0.5rem', padding: '0.5rem 0.75rem', fontSize: '0.82rem', lineHeight: 1.45,
                color: 'var(--warning-text)', background: 'rgba(249, 168, 37, 0.08)',
                border: '1px solid var(--warning)', borderRadius: 4,
              }}
            >
              <strong>Total Return may be overstated.</strong> Where deposit and withdrawal history is
              missing, money you added shows up as investment gain, so this line can look the same as
              Price Return.
              <ul style={{ margin: '0.25rem 0', paddingLeft: '1.25rem' }}>
                {totalReturnGaps.map(line => <li key={line}>{line}</li>)}
              </ul>
              Import the broker's full transaction history, including deposits and withdrawals, to fix it.
              <div style={{ marginTop: '0.35rem' }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => {
                    setTotalReturnWarningHidden(true)
                    persistTotalReturnWarningHidden(true)
                  }}
                >
                  Hide this note
                </button>
                <span style={{ marginLeft: '0.5rem', color: 'var(--text-dim)' }}>
                  Turn "Data warning" back on above the chart to see it again.
                </span>
              </div>
            </div>
          )}
          {navHistory.length >= 1 && navChartPoints.length >= 1 ? <div ref={navChartRef} /> : navHistory.length >= 1 ? (
            <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem', margin: '1rem 0' }}>
              No values were recorded in the {navChartRangeLabel} range
              {navChartWindow ? ` (${formatPerformanceRange(navChartWindow.start, navChartWindow.end)})` : ''}.
              Pick a longer range above the chart.
            </p>
          ) : (
            <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem', margin: '1rem 0' }}>
              No NAV snapshots yet. Click "Record NAV" or import data to start tracking.
            </p>
          )}
          <div className="dash-chart-tools">
            <details>
              <summary>Chart data tools</summary>
              <div className="dash-chart-tools-body">
                <button
                  className="btn btn-secondary"
                  style={{ fontSize: '0.8rem', padding: '0.25rem 0.6rem' }}
                  disabled={navSnapping}
                  onClick={() => {
                    setNavSnapping(true)
                    setRefreshStatus('Updating prices & dividends before recording NAV...')
                    runMarketRefresh({ statusMessage: 'Updating prices & dividends before recording NAV...' })
                      .then(r => {
                        setDailyChange(r.daily_change || null)
                        return pf('/api/nav/snapshot', { method: 'POST' })
                      })
                      .then(safeJson)
                      .then(d => {
                        if (d?.skipped) {
                          setRefreshStatus(d.reason || 'NAV snapshot skipped because the market is closed.')
                          setTimeout(() => setRefreshStatus(null), 4500)
                        } else {
                          setRefreshStatus('NAV snapshot recorded.')
                          setTimeout(() => setRefreshStatus(null), 3000)
                        }
                        return pf('/api/nav/history').then(safeJson).then(history => { if (Array.isArray(history)) setNavHistory(history) })
                      })
                      .catch(() => {
                        setRefreshStatus('Could not record NAV snapshot.')
                        setTimeout(() => setRefreshStatus(null), 3000)
                      })
                      .finally(() => setNavSnapping(false))
                  }}
                >
                  {navSnapping ? 'Recording...' : 'Record NAV'}
                </button>
                <button
                  className="btn btn-secondary"
                  style={{ fontSize: '0.8rem', padding: '0.25rem 0.6rem' }}
                  disabled={navBackfilling}
                  title={
                    (isAggregate
                      ? "Fill any missing days in each member account's chart by replaying its transactions against actual closing prices (recorded days are never changed)."
                      : 'Fill any missing days in the chart by replaying transactions against actual closing prices (recorded days are never changed).')
                    + ' ' + NAV_REPLAY_WAIT_NOTE
                  }
                  onClick={() => {
                    setNavBackfilling(true)
                    showNavActionStatus(`Backfilling history. ${NAV_REPLAY_WAIT_NOTE}`)
                    pf('/api/nav/backfill', { method: 'POST' })
                      .then(navActionJson)
                      .then(d => {
                        showNavActionStatus(d?.message || `Backfilled ${d?.rows_added || 0} snapshots.`, 12000)
                        return pf('/api/nav/history').then(safeJson).then(history => { if (Array.isArray(history)) setNavHistory(history) })
                      })
                      .catch((e) => {
                        showNavActionStatus(`NAV backfill failed: ${e.message}`, 12000)
                      })
                      .finally(() => setNavBackfilling(false))
                  }}
                >
                  {navBackfilling ? 'Backfilling...' : 'Backfill History'}
                </button>
                {navHistory.length > 0 && (
                  <button
                    className="btn btn-secondary"
                    style={{ fontSize: '0.8rem', padding: '0.25rem 0.6rem' }}
                    disabled={navRepairing || navBackfilling}
                    title={`Rebuild a distorted chart: regenerate previously backfilled points from actual prices. Your recorded snapshots and today's value are kept, and a database backup is made first. ${NAV_REPLAY_WAIT_NOTE}`}
                    onClick={() => {
                      if (!window.confirm(
                        'Repair the NAV chart?\n\n' +
                        'This rebuilds previously backfilled points using actual closing prices to remove distortion. ' +
                        "Your recorded snapshots and today's value are preserved, and a database backup is taken first.\n\n" +
                        NAV_REPLAY_WAIT_NOTE
                      )) {
                        return
                      }
                      setNavRepairing(true)
                      showNavActionStatus(`Repairing the chart. ${NAV_REPLAY_WAIT_NOTE}`)
                      pf('/api/nav/repair', { method: 'POST' })
                        .then(navActionJson)
                        .then(d => {
                          showNavActionStatus(d?.message || `Repaired chart (${d?.rows_added || 0} points regenerated).`, 12000)
                          return pf('/api/nav/history').then(safeJson).then(history => { if (Array.isArray(history)) setNavHistory(history) })
                        })
                        .catch((e) => {
                          showNavActionStatus(`NAV repair failed: ${e.message}`, 12000)
                        })
                        .finally(() => setNavRepairing(false))
                    }}
                  >
                    {navRepairing ? 'Repairing...' : 'Repair Chart'}
                  </button>
                )}
              </div>
            </details>
            {navActionStatus && (
              <span role="status" style={{ color: 'var(--text-dim-2)', fontSize: '0.75rem', flexBasis: '100%', textAlign: 'right' }}>
                {navActionStatus}
              </span>
            )}
          </div>
        </div>
        </div>
        <aside className="dash-side" aria-label="Needs attention, this week, and markets">
          <AttentionPanel
            onShowInPage={showInPage}
            items={attentionItems}
            totalCount={actionCenter?.summary?.item_count || 0}
            loading={actionCenter == null}
          />
          <WeekGlance payments={weekPayments} today={weekToday} loading={weekLoading} />
          <MarketGlance sp500={sp500} />
        </aside>
      </div>

      {irrExclusionOpen && (
        <div className="modal-overlay" onClick={() => setIrrExclusionOpen(false)}>
          <div
            className="modal-content"
            role="dialog"
            aria-modal="true"
            aria-labelledby="irr-exclusion-title"
            onClick={event => event.stopPropagation()}
            style={{ maxWidth: 760, maxHeight: '85vh', overflow: 'auto' }}
          >
            <h3 id="irr-exclusion-title" style={{ marginTop: 0, color: 'var(--accent-2)' }}>
              Filter incomplete tickers from IRR
            </h3>
            <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
              A filtered IRR measures only the included, fully documented holdings. It is not the
              IRR of the entire account. The Dashboard will label it <strong>Filtered IRR</strong> and
              disclose the percentage of portfolio value excluded.
            </div>
            <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setIrrExclusionDraft(irrExclusionOptions.map(option => option.ticker))}
              >
                Select all incomplete
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setIrrExclusionDraft([])}
              >
                Clear exclusions
              </button>
            </div>
            <div style={{ display: 'grid', gap: '0.45rem' }}>
              {irrExclusionOptions.map(option => {
                const checked = irrExclusionDraft.includes(option.ticker)
                return (
                  <label
                    key={option.ticker}
                    style={{
                      display: 'grid',
                      gridTemplateColumns: 'auto minmax(0, 1fr) auto',
                      gap: '0.65rem',
                      alignItems: 'start',
                      padding: '0.6rem 0.7rem',
                      border: '1px solid var(--border)',
                      borderRadius: 6,
                      background: checked ? 'var(--surface-inset)' : 'transparent',
                      cursor: 'pointer',
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => setIrrExclusionDraft(previous => checked
                        ? previous.filter(ticker => ticker !== option.ticker)
                        : normalizeIrrExclusions([...previous, option.ticker]))}
                    />
                    <span>
                      <strong>{option.ticker}</strong>
                      {option.description ? <span style={{ color: 'var(--text-dim)' }}> — {option.description}</span> : null}
                      <span style={{ display: 'block', color: 'var(--text-dim)', fontSize: '0.76rem', marginTop: 2 }}>
                        {option.reasons.join(' · ')}
                      </span>
                    </span>
                    <span style={{ whiteSpace: 'nowrap', color: 'var(--text-dim)', fontSize: '0.8rem' }}>
                      {option.currentValue > 0 ? fmt(option.currentValue) : 'No current value'}
                    </span>
                  </label>
                )
              })}
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.6rem', marginTop: '1rem' }}>
              <button type="button" className="btn btn-secondary" onClick={() => setIrrExclusionOpen(false)}>
                Cancel
              </button>
              <button type="button" className="btn btn-primary" onClick={applyIrrExclusions}>
                Apply {irrExclusionDraft.length} exclusion{irrExclusionDraft.length === 1 ? '' : 's'}
              </button>
            </div>
          </div>
        </div>
      )}

      <NotFinancialAdviceNotice />
      <DashSection id="income" title="Income and reinvestment" summary={incomeGlance} defaultOpen>
        <IncomeTrendCard trend={incomeTrend} isDark={isDark} />
        <div className="summary-strip">
          <SummaryCard
            label="Lifetime Income"
            value={fmt(totals.lifetimeIncome)}
            color="var(--pos)"
            title="Recorded dividend payments, plus [DRIP] share purchases that have no matching payment row. Those purchases are real distributions from before an account's payment history was imported."
          />
          <SummaryCard label="YTD Dividends" value={fmt(totals.ytdDivs)} color="var(--pos)" />
          <SummaryCard
            label="Est. Monthly Income"
            value={fmt(totals.monthlyIncome)}
            color="var(--pos)"
            sub={totals.incomeFromCalendar ? 'Next 12 months on the calendar / 12' : 'Annual estimate / 12'}
            title={totals.incomeFromCalendar ? FORWARD_INCOME_TITLE : undefined}
          />
          <SummaryCard label="Avg Yield on Cost" value={pct(totals.avgYoc)} />
          <SummaryCard label="Current Yield" value={pct(totals.currentYield)} />
          <SummaryCard label="Est. Mo$ Reinvested" value={fmt(totals.monthlyReinvested)} color="var(--accent-bright)" sub={forwardIncomeSub} />
          <SummaryCard label="Est. Mo$ Not Reinvested" value={fmt(totals.monthlyNotReinvested)} color="var(--warning-money)" sub={forwardIncomeSub} />
          <SummaryCard label="Est. % Reinvested" value={pct(totals.reinvestPct)} color="var(--pos-muted)" sub={forwardIncomeSub} />
          <SummaryCard
            label={`${currentMonth} Reinvested`}
            value={fmt(totals.currentMonthReinvested)}
            color="var(--accent-bright)"
            sub={currentMonthSub}
            title={totals.currentMonthFromCalendar
              ? 'Payments already received this month that were matched to [DRIP] share purchases, plus scheduled payments from holdings set to DRIP. Changing a DRIP checkbox today does not reclassify payments already received.'
              : 'Payments this month matched to the [DRIP] share purchases that reinvested them. Changing a DRIP checkbox today does not reclassify payments already received.'}
          />
          <SummaryCard
            label={`${currentMonth} Not Reinvested`}
            value={fmt(totals.currentMonthNotReinvested)}
            color="var(--warning-money)"
            sub={currentMonthSub}
            title={totals.currentMonthFromCalendar
              ? 'Payments already received this month with no matching [DRIP] purchase, plus scheduled payments from holdings not set to DRIP. These are taken as cash.'
              : 'Payments this month with no matching [DRIP] purchase. These were taken as cash.'}
          />
          <SummaryCard
            label={`${currentMonth} % Reinvested`}
            value={totals.currentMonthReinvestPct != null ? pct(totals.currentMonthReinvestPct) : '—'}
            color="var(--pos-muted)"
            sub={currentMonthSub}
            title={totals.currentMonthFromCalendar
              ? 'Share of this month\'s calendar income that is reinvested: received payments by their actual [DRIP] purchases, scheduled payments by each holding\'s DRIP setting.'
              : 'Share of this month\'s recorded payments that were actually reinvested, from the DRIP purchases, not from the current DRIP checkboxes.'}
          />
        </div>
        {/* Upcoming Dividends This Week */}
        <UpcomingDividends payments={weekPayments} today={weekToday} loading={weekLoading} />
      </DashSection>

      <DashSection id="performance" title="Performance details" summary={performanceGlance}>
        <div className="summary-strip">
          <SummaryCard
            className="price-gl-card"
            label={isLifetimePerformancePeriod(gradePeriod) ? 'Life Price and Percent' : 'Tracker Price Return %'}
            value={trackerPerformanceLoading ? 'Loading...' : trackerPriceReturnValue}
            color={gradeColor(fullTrackerPriceReturn)}
            sub={[trackerPerformance?.period_label || 'Selected Period', trackerPerformanceRange].filter(Boolean).join(' · ')}
            note={isLifetimePerformancePeriod(gradePeriod) ? undefined : 'Includes positions fully closed during this range'}
            title={isLifetimePerformancePeriod(gradePeriod) ? COST_BASIS_SCOPE_NOTE : TRACKER_SCOPE_NOTE}
          />
          {!isLifetimePerformancePeriod(gradePeriod) && (
            <SummaryCard
              label="Open Lots Price Return %"
              value={trackerPerformanceLoading ? 'Loading...' : pct(fullOpenLotPriceReturn)}
              color={gradeColor(fullOpenLotPriceReturn)}
              sub={[trackerPerformance?.period_label || 'Selected Period', trackerPerformanceRange].filter(Boolean).join(' · ')}
              note="Fully closed positions excluded"
              title={OPEN_LOT_SCOPE_NOTE}
            />
          )}
          {!isLifetimePerformancePeriod(gradePeriod) && (
            <SummaryCard
              label="Open Lots Total Return %"
              value={trackerPerformanceLoading ? 'Loading...' : pct(fullOpenLotTotalReturn)}
              color={gradeColor(fullOpenLotTotalReturn)}
              sub={[trackerPerformance?.period_label || 'Selected Period', trackerPerformanceRange].filter(Boolean).join(' · ')}
              note="Fully closed positions excluded · Matches the open-holdings table footer"
              title={OPEN_LOT_SCOPE_NOTE}
            />
          )}
          <SummaryCard
            label={appliedIrrExclusions.length ? 'Filtered IRR' : 'Portfolio IRR'}
            value={irrExclusionLoading ? 'Updating…' : hasPortfolioIrr ? pct(portfolioIrr) : 'Unavailable'}
            color={hasPortfolioIrr ? gradeColor(portfolioIrr) : undefined}
            sub={irrSub}
            title={irrTitle}
            action={(irrExclusionOptions.length > 0 || appliedIrrExclusions.length > 0) ? (
              <button
                type="button"
                className="btn btn-secondary"
                style={{ padding: '0.2rem 0.45rem', fontSize: '0.7rem' }}
                disabled={irrExclusionLoading}
                onClick={() => {
                  setIrrExclusionDraft(appliedIrrExclusions)
                  setIrrExclusionOpen(true)
                }}
              >
                Manage exclusions
              </button>
            ) : null}
          />
        </div>
        {trackerAccountingCoverage && !trackerPerformanceLoading && (
          <p className="tr-note" style={{ marginTop: 0 }}>
            <strong>Tracker accounting:</strong> {trackerAccountingCoverage}
          </p>
        )}
      </DashSection>

      <DashSection id="risk" title="Risk and grade" summary={riskGlance}>
        {isLifetimePerformancePeriod(gradePeriod) ? (
          <div className="alert alert-info" style={{ marginTop: 0 }}>
            <strong>Grade cannot be computed for the Lifetime setting.</strong>{' '}
            Open G/L is cost-basis G/L, not a daily price series, so Portfolio Grade, beta, Sharpe,
            Sortino, Calmar, Omega, Ulcer, Diversification Ratio, and Capture Ratio stay blank. Pick YTD, 1M, 1Y, 5Y, All, or Custom
            to grade that market window.
          </div>
        ) : (
        <p className="tr-note" style={{ marginTop: 0 }}>
          <strong>{activePortfolioGrade.period_label || 'Grade period'}:</strong>{' '}
          {formatPerformanceRange(
            activePortfolioGrade.actual_start_date,
            activePortfolioGrade.actual_end_date,
          ) || (tickerRiskLoading ? 'Loading dates...' : 'Dates unavailable')}
          {activePortfolioGrade.requested_start_date
            && activePortfolioGrade.actual_start_date !== activePortfolioGrade.requested_start_date
            ? ` (requested from ${formatPerformanceRange(
              activePortfolioGrade.requested_start_date,
              activePortfolioGrade.requested_end_date,
            )})`
            : ''}
          . These dates apply to the Portfolio Grade, beta, and risk-ratio cards below.
          {/* A window this short can't carry the ratios — say so, rather than
              leaving a strip of dashes that reads like a failed load. */}
          {activePortfolioGrade.window_too_short && (
            <>
              {' '}
              <strong style={{ color: 'var(--warning-money)' }}>
                Only {activePortfolioGrade.window_observations ?? 0} trading{' '}
                {activePortfolioGrade.window_observations === 1 ? 'day' : 'days'} in this window.
              </strong>{' '}
              The risk ratios annualize daily returns, so they need at least{' '}
              {SHORT_WINDOW_MIN_TRADING_DAYS} trading days before they mean anything — pick a
              longer period to grade this portfolio.
            </>
          )}
        </p>
        )}
        <div className="summary-strip">
          <SummaryCard
            className="summary-card-grade"
            label="Portfolio Grade"
            value={activePortfolioGrade.overall
              ? (
                <GradeButton
                  grade={activePortfolioGrade.overall}
                  large
                  onClick={() => setShowPortfolioGradeBreakdown(true)}
                  title="Show how the Portfolio Grade is calculated"
                />
              )
              : '—'}
            sub={
              isLifetimePerformancePeriod(gradePeriod)
                ? GRADE_LIFETIME_CARD_NOTE
                : (activePortfolioGrade.score != null ? `Score: ${activePortfolioGrade.score}` : null)
            }
          />
          <BenchmarkBetaCard
            benchmark={betaBenchmark}
            onBenchmarkChange={setBetaBenchmark}
            beta={marketExposure.beta}
            exposure={marketExposure.betaAdjustedExposure}
          />
          {accountAlphaShown && <AccountAlphaCard data={accountAlpha} />}
          <SummaryCard label="Ulcer Index" value={fmtRatio(activePortfolioGrade.ulcer_index)} />
          <SummaryCard label="Calmar Ratio" value={fmtRatio(activePortfolioGrade.calmar)} />
          <SummaryCard label="Omega Ratio" value={fmtRatio(activePortfolioGrade.omega)} />
          <SummaryCard label="Sortino Ratio" value={fmtRatio(activePortfolioGrade.sortino)} />
          <SummaryCard label="Sharpe Ratio" value={fmtRatio(activePortfolioGrade.sharpe)} />
          <SummaryCard
            label="Diversification Ratio"
            value={fmtRatio(activePortfolioGrade.diversification_ratio)}
            sub={activePortfolioGrade.effective_n != null ? `Effective holdings: ${activePortfolioGrade.effective_n}` : null}
            title="Weighted average holding volatility ÷ portfolio volatility. 1.00 means the holdings move together and spreading money across them removed no risk; higher means they offset one another."
          />
          <SummaryCard
            label="Capture Ratio"
            value={fmtRatio(activePortfolioGrade.capture_ratio)}
            sub={activePortfolioGrade.up_capture != null && activePortfolioGrade.down_capture != null
              ? `Up ${activePortfolioGrade.up_capture}% · Down ${activePortfolioGrade.down_capture}%`
              : null}
            title="Upside capture ÷ downside capture versus the S&P 500 (SPY). Above 1.00 the portfolio kept more of the market's gains than of its losses."
          />
          {concentration && (
            <SummaryCard
              label="Top 5 Holdings"
              value={pct(concentration.top5Share)}
              sub={concentration.top5.map(row => row.ticker).join(', ')}
              note={`Largest: ${concentration.top5[0].ticker} ${pct(concentration.top5[0].share)}`}
              title="Share of holdings value (excluding cash) in the five largest positions. A high share means a cut or a price drop in a few funds moves the whole portfolio."
            />
          )}
        </div>
        {(() => {
          const atRisk = enrichedHoldings
            .filter(h => isAtClosureRisk(h._closure))
            .sort((a, b) => (b._closure_sort || 0) - (a._closure_sort || 0) || (a._closure.aum || 0) - (b._closure.aum || 0))
          if (!atRisk.length) return null
          const sig = atRisk.map(h => h.ticker).sort().join(',')
          const highCount = atRisk.filter(h => h._closure.tier === 'high').length
          // Serious cases get full detail. Watch is a fund at least a year old that
          // is under the asset or fee line, collapsed to a ticker list.
          const serious = atRisk.filter(h => h._closure.tier === 'high' || h._closure.tier === 'elevated')
          const watch = atRisk.filter(h => h._closure.tier === 'watch')
          return (
            <div id="dash-closure-risk">
            <DismissibleBanner
              key={sig}
              storageKey={CLOSURE_DISMISS_KEY}
              expandToken={closureExpandToken}
              signature={sig}
              initiallyCollapsed
              collapsedContent={
                <>
                  <span style={{ color: highCount ? 'var(--neg)' : 'var(--warning-money)' }}>⚠</span>
                  <span>
                    {atRisk.length} ETF{atRisk.length !== 1 ? 's' : ''} flagged for possible closure
                    {highCount ? ` (${highCount} high risk)` : ''}.
                  </span>
                </>
              }
            >
              <strong style={{ display: 'block' }}>
                {atRisk.length} ETF{atRisk.length !== 1 ? 's' : ''} in this portfolio {atRisk.length !== 1 ? 'are' : 'is'} small
                enough to carry closure risk{highCount ? ` — ${highCount} at high risk` : ''}.
              </strong>
              <p style={{ margin: '0.4rem 0 0.35rem' }}>
                ETF issuers earn roughly <em>assets × expense ratio</em> per year, so a fund that stays too
                small to cover its running costs is a candidate for liquidation — which would force a sale
                (a possible taxable event) and reinvestment.
              </p>
              {serious.length > 0 && (
                <ul style={{ margin: '0 0 0.35rem', paddingLeft: '1.4rem' }}>
                  {serious.map(h => {
                    const tier = CLOSURE_TIER[h._closure.tier] || CLOSURE_TIER.unknown
                    return (
                      <li key={h.ticker} style={{ marginBottom: '0.2rem' }}>
                        <strong>{h.ticker}</strong>{' '}
                        <span style={{ color: tier.color, fontWeight: 700 }}>{tier.label}</span>
                        {' — '}
                        <span style={{ color: 'var(--text-dim)' }}>{h._closure.reason}</span>
                      </li>
                    )
                  })}
                </ul>
              )}
              {watch.length > 0 && (
                <p style={{ margin: '0 0 0.15rem' }}>
                  <span style={{ color: CLOSURE_TIER.watch.color, fontWeight: 700 }}>Watch</span>{' '}
                  <span style={{ color: 'var(--text-dim)' }}>
                    (small — under $50M, or under about $500k a year in fees):{' '}
                    {watch.map(h => h.ticker).join(', ')}
                  </span>
                </p>
              )}
              <p style={{ margin: '0.45rem 0 0', color: 'var(--text-dim)', fontSize: '0.8rem' }}>
                Estimated from fund size and fees, not a closure announcement — confirm on the issuer's
                site. See the <strong>Close?</strong> column for a per-holding rating. Informational only,
                not investment advice.
              </p>
            </DismissibleBanner>
            </div>
          )
        })()}
        <div id="dash-nav-assessment">
          <NavAssessmentPanel period={gradePeriod} start={gradeCustomStart} end={gradeCustomEnd} />
        </div>
        {/* Grade Thresholds (collapsible) */}
        <details className="card" style={{ marginBottom: '1rem', padding: '0.75rem 1rem' }}>
          <summary style={{ cursor: 'pointer', color: 'var(--accent-2)', fontWeight: 500 }}>Grade & Exposure Guide</summary>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.82rem', lineHeight: 1.45, margin: '0.75rem 0 0' }}>
            When Open G/L is selected, Portfolio Grade and the risk indexes stay blank. Expand this guide
            for how long Lifetime is, which filters grade, and why 5Y and All work but Life does not.
          </p>
          <GradePeriodHelp variant="dashboard" />
          <p style={{ color: 'var(--text-dim)', fontSize: '0.82rem', lineHeight: 1.45, margin: '0.75rem 0 0' }}>
            Portfolio beta is an exposure readout, not an input to the composite grade. It estimates how sensitive the portfolio is to the selected benchmark: 1.00x moves roughly with the benchmark, 0.80x moves about 80% as much, and 1.20x moves about 120% as much. The dollar estimate below beta translates a 1% benchmark move into an approximate portfolio-value move.
          </p>
          <div style={{ color: 'var(--text-dim)', fontSize: '0.82rem', lineHeight: 1.45, marginTop: '0.5rem' }}>
            <div>Conservative income: 0.50-0.70 beta</div>
            <div>Balanced income: 0.70-0.90 beta</div>
            <div>Aggressive income: 0.90-1.15 beta</div>
            <div>Very aggressive: &gt;1.15 beta</div>
          </div>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.82rem', lineHeight: 1.45, margin: '0.75rem 0 0' }}>
            <strong style={{ color: 'var(--text-strong)' }}>Diversification Ratio</strong> is the weighted average
            volatility of your holdings divided by the volatility of the whole portfolio. At 1.00 the holdings move
            together, so owning many of them removed no risk; higher means they offset one another. It complements
            <strong> Diversification</strong> (effective holdings), which only counts how evenly money is spread: ten
            funds writing calls on the same index count as ten holdings but diversify like one. Cash adds nothing
            to either side, so it earns no credit.
          </p>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.82rem', lineHeight: 1.45, margin: '0.5rem 0 0' }}>
            <strong style={{ color: 'var(--text-strong)' }}>Capture Ratio</strong> is upside capture divided by
            downside capture against the S&amp;P 500 (SPY). Above 1.00 the portfolio kept more of the market&apos;s
            gains than of its losses; a fund that simply tracks the market at any beta scores about 1.00. Downside
            Capture alone rewards funds that cap their upside, as covered-call funds do, so this asks whether that
            protection was worth what it gave up. It is blank when the portfolio rose on the market&apos;s down days.
          </p>
          <div style={{ marginTop: '0.75rem', overflowX: 'auto' }}>
            <table style={{ fontSize: '0.8rem' }}>
              <thead>
                <tr><th>Metric</th><th>What It Measures</th><th>A</th><th>B</th><th>C</th><th>D</th><th>F</th><th>Weight</th></tr>
              </thead>
              <tbody>
                {portfolioGradeGuideRows().map(row => (
                  <tr key={row.metric}>
                    <td>{row.metric}</td>
                    <td>{row.measures}</td>
                    <td>{row.a}</td>
                    <td>{row.b}</td>
                    <td>{row.c}</td>
                    <td>{row.d}</td>
                    <td>{row.f}</td>
                    <td>{row.portfolioShare}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.78rem', lineHeight: 1.45, margin: '0.4rem 0 0' }}>
            Weight is each metric&apos;s share of the grade when every metric can be measured. One that cannot
            (NAV Health without NAV-erosion data, or Capture Ratio when downside capture is not positive) drops out and
            the rest scale up to fill its share. Change weights and bands in Settings.
          </p>
        </details>
        {/* Account Alpha guide (collapsible) */}
        <details className="card" style={{ marginBottom: '1rem', padding: '0.75rem 1rem' }}>
          <summary style={{ cursor: 'pointer', color: 'var(--accent-2)', fontWeight: 500 }}>Understanding Account Alpha</summary>
          <div style={{ color: 'var(--text-dim)', fontSize: '0.82rem', lineHeight: 1.5, marginTop: '0.75rem' }}>
            <p style={{ margin: '0 0 0.65rem' }}>
              <strong style={{ color: 'var(--text-strong)' }}>What it is.</strong> Account Alpha is the yearly
              return your whole account earned beyond what its market exposure explains. The app rebuilds the
              account&apos;s day-by-day return from its recorded daily values, takes out your deposits,
              withdrawals, and transfers (so adding money never counts as a gain), and compares that return with
              the S&amp;P 500 (SPY) or the Nasdaq-100 (QQQ), whichever the account tracks more closely. Both sides
              include distributions. It is annualized and measured against a 5% risk-free rate, the same definition
              as the Alpha column on individual holdings.
            </p>
            <p style={{ margin: '0 0 0.35rem' }}>
              <strong style={{ color: 'var(--text-strong)' }}>How to read it.</strong>
            </p>
            <ul style={{ margin: '0 0 0.65rem', paddingLeft: '1.2rem' }}>
              <li>
                <strong style={{ color: 'var(--pos)' }}>Positive</strong> — the account did better than its
                beta alone predicts. +3%/yr means roughly three percentage points a year that market exposure does
                not explain, coming from what you hold, the income it pays, and when you bought or sold.
              </li>
              <li>
                <strong style={{ color: 'var(--text-strong)' }}>Near zero</strong> — the return is about what the
                account&apos;s exposure to the market would have produced on its own.
              </li>
              <li>
                <strong style={{ color: 'var(--neg)' }}>Negative</strong> — the account lagged what its exposure
                predicts. Common causes are capped upside in covered-call funds during rallies, fund expenses,
                margin interest, cash sitting idle, and poorly timed trades.
              </li>
            </ul>
            <p style={{ margin: '0 0 0.65rem' }}>
              <strong style={{ color: 'var(--text-strong)' }}>Read it with the beta beside it.</strong> Alpha is
              measured against that beta. &ldquo;β 0.75 vs Nasdaq-100&rdquo; with +4%/yr alpha means the account
              moved about 75% as much as the Nasdaq-100 and still earned roughly 4% a year more than that exposure
              implies. A low-beta income account can show positive alpha in a falling market just by losing less
              than its beta predicts, so compare the account and benchmark returns on the card as well.
            </p>
            <ul style={{ margin: '0 0 0.65rem', paddingLeft: '1.2rem' }}>
              <li>
                <strong style={{ color: 'var(--text-strong)' }}>Short windows swing hard.</strong> A daily average
                is scaled up to a full year, so a few weeks can read ±20%. Trust 6M or longer over 1M or 3M.
              </li>
              <li>
                <strong style={{ color: 'var(--text-strong)' }}>The card shows its own dates.</strong> They can be
                shorter than the selected period: the measurement starts no earlier than your first imported
                transaction history and ends at the last one, because a deposit outside an imported history would
                otherwise be counted as return.
              </li>
              <li>
                <strong style={{ color: 'var(--text-strong)' }}>It is not the holdings&apos; Alpha column.</strong>{' '}
                That column measures each fund&apos;s own price history. Account Alpha measures what your account
                actually earned, including your trades, cash, fees, and interest. It is not part of the Portfolio
                Grade.
              </li>
            </ul>
            <p style={{ margin: '0 0 0.35rem' }}>
              <strong style={{ color: 'var(--text-strong)' }}>When the card is hidden.</strong> It appears only
              when there is enough data to calculate it honestly:
            </p>
            <ul style={{ margin: 0, paddingLeft: '1.2rem' }}>
              <li>
                A broker transaction history that includes deposits and withdrawals has been imported for this
                account (for Owner or an aggregate, for every member account) and covers the period. Files filtered
                to only trades or only dividends do not count.
              </li>
              <li>At least 16 recorded daily account values fall inside that history.</li>
              <li>
                Every transfer of shares in or out can be priced, and no day&apos;s value jumps more than 25%
                without a recorded deposit or withdrawal to explain it.
              </li>
              <li>A market window is selected; Life has no daily series to measure.</li>
            </ul>
            {accountAlpha && !accountAlpha.available && accountAlpha.windowKey === selectedGradeDataKey && accountAlpha.message && (
              <p style={{ margin: '0.65rem 0 0' }}>
                <strong style={{ color: 'var(--text-strong)' }}>For this portfolio right now:</strong>{' '}
                {accountAlpha.message}
              </p>
            )}
          </div>
        </details>
      </DashSection>

      <DashSection id="holdings" title="Allocation and holdings" summary={holdingsGlance}>
        {/* Portfolio Overview — Donut + Category Table */}
        {overviewGroups && (
          <PortfolioOverview
            groups={overviewGroups}
            categories={overviewCategories}
            totalValue={totals.currentValue}
            income={overviewIncome}
            categoryId={overviewCategoryId}
            subcategoryId={overviewSubcategoryId}
            onFilterChange={(categoryId, subcategoryId) => {
              setOverviewCategoryId(categoryId)
              setOverviewSubcategoryId(subcategoryId)
            }}
            returnMode={overviewReturnMode}
            onReturnModeChange={mode => {
              setOverviewReturnMode(mode)
              persistOverviewReturnMode(mode)
            }}
          />
        )}
        <HomeWatchlist />
        <CommonInfoPanel
          embedded
          navRange={{ period: gradePeriod, start: gradeCustomStart, end: gradeCustomEnd }}
          navEnabled={!isLifetimePerformancePeriod(gradePeriod) && !gradeRangeError}
          onTickerClick={ticker => openTickerResearch(ticker)}
          onNavChange={refreshPortfolioCoverage}
          tickerGrades={activeTickerGrades}
          tickerRisk={activeTickerRisk}
        />
      </DashSection>
      <GradeBreakdownModal
        open={showPortfolioGradeBreakdown && Boolean(activePortfolioGrade.overall)}
        onClose={closePortfolioGradeBreakdown}
        title="Portfolio Grade"
        subtitle={[
          activePortfolioGrade.period_label ? `${activePortfolioGrade.period_label} window` : null,
          activePortfolioGrade.actual_start_date && activePortfolioGrade.actual_end_date
            ? `${activePortfolioGrade.actual_start_date} → ${activePortfolioGrade.actual_end_date}`
            : null,
        ].filter(Boolean).join(' · ') || null}
        grade={activePortfolioGrade.overall}
        breakdown={activePortfolioGrade.calculation}
      />


    </div>
  )
}

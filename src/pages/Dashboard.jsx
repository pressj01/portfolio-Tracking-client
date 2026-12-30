import { startVisit } from '../utils/portfolioVisit'
import VisitSummary from './dashboard/VisitSummary'
import { useState, useEffect, useMemo, useCallback, useRef } from 'react'
import { API_BASE } from '../config'
import { marketPolling } from '../utils/marketPolling'
import { dependencyHelp } from '../utils/thesisHelp'
import { incomeDependency } from '../utils/incomeConcentration'
import { withPlanningIncome } from '../utils/planningIncome'
import { NavLink } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useMarketRefresh } from '../context/MarketRefreshContext'
import { useTheme } from '../context/ThemeContext'
import { chartTheme } from '../utils/chartTheme'
import { prorateAnnualYield, returnVsYield } from '../utils/returnVsYield'
import { readDashboardCache, writeDashboardCache, dashboardCacheKey as buildDashboardCacheKey } from '../utils/dashboardCache'
import { formatMoney } from '../utils/money'
import { distributionsSinceImportLine, distributionsSinceImportTitle } from '../utils/distributionsSinceImport'
import { currentMonthCalendarTotals, forwardIncomeTotals } from '../utils/forwardIncome'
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
  NAV_CHART_RANGES,
  NAV_HISTORY_INTERVALS,
  availableNavChartRanges,
  effectiveNavChartRange,
  navChartRangeWindow,
  navHistoryCallouts,
  navHistoryForWindow,
  resampleNavHistory,
  totalReturnGapLines,
  withLiveNavPoint,
} from '../utils/navHistoryInterval'
import { gradingSettingsQuery } from '../utils/gradingPreferences'
import { fmt, fmtRatio, pct, safeJson, shortDate, signedPct } from './dashboard/format'
import {
  normalizeIrrExclusions,
  persistIrrExclusions,
  persistNavChartRange,
  persistNavHistoryInterval,
  persistNavReturnMode,
  persistOverviewReturnMode,
  persistTotalReturnWarningHidden,
  portfolioValuePath,
  readIrrExclusions,
  readNavChartRange,
  readNavHistoryInterval,
  readNavReturnMode,
  readOverviewReturnMode,
  readTotalReturnWarningHidden,
} from './dashboard/preferences'
import { CLOSURE_TIER, closureRank, isAtClosureRisk } from './dashboard/closureRisk'
import DismissibleBanner from './dashboard/DismissibleBanner'
import { AccountAlphaCard, BenchmarkBetaCard, SummaryCard } from './dashboard/SummaryCards'
import UpcomingDividends, { loadDashboardWeek } from './dashboard/UpcomingDividends'
import { DashSection, Glance } from './dashboard/DashSection'
import IncomeTrendCard from './dashboard/IncomeTrendCard'
import { expenseCoverage as expenseCoverageFor } from './dashboard/expenseCoverage'
import { AttentionPanel, MarketGlance, WeekGlance } from './dashboard/SidePanels'
import PortfolioOverview, {
  OVERVIEW_SUB_ALL,
  OVERVIEW_SUB_DIRECT,
  OVERVIEW_SUB_UNASSIGNED,
  addReturnParts,
  emptyReturnBucket,
  overviewReturnParts,
  sumReturnParts,
} from './dashboard/PortfolioOverview'

const DASHBOARD_CACHE_TTL_MS = 60 * 60 * 1000
const SP500_CACHE_KEY = 'portfolio_dashboard_sp500'
const CLOSURE_DISMISS_KEY = 'dashboard_closure_warning_dismissed_v1'
// Mirrors grading.ABSOLUTE_MIN_RATIO_OBSERVATIONS — the shortest window the
// backend will annualize a risk ratio over. Only used to explain the 7D tab.
const SHORT_WINDOW_MIN_TRADING_DAYS = 15
const validSp500 = value => value?.price != null && Number.isFinite(Number(value.price))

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
// The first screen offers the ranges people check most as buttons; the rest
// (1D, 7D, the multi-year spans, Open G/L, Custom) sit in a "More" menu.
const PRIMARY_PERIOD_KEYS = ['1m', '3m', 'ytd', '1y', 'all']
const PRIMARY_PERIODS = PERFORMANCE_PERIODS.filter(option => PRIMARY_PERIOD_KEYS.includes(option.key))
const SECONDARY_PERIODS = PERFORMANCE_PERIODS.filter(option => !PRIMARY_PERIOD_KEYS.includes(option.key))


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
  const { isAggregate, aggregateId, profileId, selection, currentProfileName, basisMode, profileQueryString } = useProfile()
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
  // The raw /api/categories/data payload, shared with the Holdings overview
  // panel so it does not read categories again. Null until the read settles.
  const [categoryData, setCategoryData] = useState(null)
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
  const visitScope = isAggregate ? 'aggregate_id=' + aggregateId : 'profile_id=' + profileId
  const [visit, setVisit] = useState(null)
  const visitSession = useRef(null)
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
    setCategoryData(null)
    setActionCenter(null)
    setCashFlowSummary(null)
    setLastPricesAt(null)
    setIncomeTrend(null)
    // The income cards read the Month calendar's next twelve months. A failed
    // read keeps whatever is showing; with nothing, the cards fall back to the
    // holdings' annual estimate / 12.
    // Record only fresh responses for this portfolio, never cached cards or
    // the fallback income estimate while the calendar is still loading.
    if (visitSession.current?.scope !== visitScope) {
      visitSession.current = { scope: visitScope, record: startVisit(visitScope) }
    }
    const recordVisit = readings => {
      if (!stale) setVisit(visitSession.current.record(readings))
    }
    let incomeRequest = 0
    const loadForwardIncome = () => {
      const request = ++incomeRequest
      return pf('/api/div-calendar/forward-income')
        .then(safeJson)
        .then(d => {
          if (stale || request !== incomeRequest) return
          if (d?.annual_income == null || d.error || !Number.isFinite(Number(d.annual_income))) {
            recordVisit({ income: null })
            return
          }
          setForwardIncome(d)
          recordVisit({ income: Number(d.annual_income) })
        })
        .catch(() => { if (request === incomeRequest) recordVisit({ income: null }) })
    }
    let valueRequest = 0
    const loadValue = () => {
      const request = ++valueRequest
      return pf(portfolioValuePath(selection)).then(safeJson).catch(() => null).then(data => {
        if (stale || request !== valueRequest) return
        if (data) setPortfolioValue(data)
        recordVisit({ value: data?.account_value == null ? null : Number(data.account_value) })
      })
    }
    // The one /api/holdings read on this page: the first paint and the re-read
    // after the market refresh both go through it, and the Holdings overview
    // below takes these rows as a prop instead of asking again.
    const loadHoldings = () => pf('/api/holdings').then(safeJson).then(normalizeDashboardHoldings)
    loadHoldings()
      .then(normalized => {
        if (stale) return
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
          loadValue()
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
          pf('/api/action-center?limit=4&visit=1')
            .then(safeJson)
            .catch(() => null)
            .then(d => {
              if (stale) return
              setActionCenter(Array.isArray(d?.items) ? d : { items: [], summary: null })
              recordVisit(d?.visit || { payouts: null, health: null, limits: null, options: null, legacy: !!d })
            })
          // Build portfolio overview groups from categories or classification_type.
          // TTM income feeds the Income column; if it fails the column shows a
          // dash and the rest of the overview is unaffected.
          const categoriesRead = pf('/api/categories/data').then(safeJson)
          // A failed read gives the panel no categories rather than leaving
          // its category filter waiting on a read that will not come.
          categoriesRead
            .then(d => { if (!stale) setCategoryData(d || { categories: [], unallocated: [] }) })
            .catch(() => { if (!stale) setCategoryData({ categories: [], unallocated: [] }) })
          Promise.all([
            categoriesRead,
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
                normalized.forEach(h => { if (h.quantity > 0) holdingMap[h.ticker] = h })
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
                normalized.forEach(h => {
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
                loadHoldings(),
                pf('/api/income-summary').then(safeJson).catch(() => null),
                loadValue(),
              ])
            })
            .then(result => {
              if (stale || !result) return
              const [updated, summary] = result
              setHoldings(updated)
              if (summary) setIncomeSummary(summary)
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
  }, [pf, selection, dashboardCacheKey, runMarketRefresh, visitScope])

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
  const expenseCoverage = expenseCoverageFor(cashFlowSummary, totals.monthlyIncome)

  // The same planning income as the income card above (utils/planningIncome.js).
  const dependency = useMemo(
    () => incomeDependency(withPlanningIncome(enrichedHoldings, forwardIncome)),
    [enrichedHoldings, forwardIncome],
  )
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
      route: '/performance?tab=lots',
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
      {dependency.map(d => <Glance key={d.n} label={`Top ${d.n} income`} title={dependencyHelp(d.n)} value={pct(d.share)} />)}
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
      <VisitSummary visit={visit?.scope === visitScope ? visit : null} />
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
          {dependency.map(d => <SummaryCard key={d.n} label={`Top ${d.n} Income Dependency`}
            value={pct(d.share)}
            title={dependencyHelp(d.n)}
            sub={d.count ? `${fmt(d.annual)} per year from ${d.count} ticker${d.count === 1 ? '' : 's'}` : 'No positive income estimates'}
            action={<NavLink to="/income-health?tab=concentration">Income Concentration</NavLink>} />)}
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

      <DashSection id="holdings" title="Allocation and holdings" summary={holdingsGlance} defaultOpen>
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
          holdings={holdings}
          categoryData={categoryData}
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

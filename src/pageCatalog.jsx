/**
 * One list of every screen in the app, used for three things:
 *
 *   - `AppRoutes` renders the route table.
 *   - `PAGE_GROUPS` defines the screens that may render inside Split View. Its
 *     picker projects the saved Menu Control navigation order onto these pages.
 *   - `pageElement` hands a Split View pane the screen to render.
 *
 * A pane renders the page component directly rather than through its own
 * `<Routes location=…>`: Split View is itself a route, and React Router rejects
 * an overridden location that does not sit under the parent route's path. The
 * cost is that a pane's `useLocation`/`useParams` see the Split View URL, so a
 * hub receives its own pane query and navigation callback below.
 *
 * The nav bar has a separate data model because it nests sub-groups. Split
 * View flattens that model to optgroups after Menu Control ordering and
 * visibility have been applied, without changing routes.
 */
import React, { lazy, Suspense } from 'react'
import { Navigate, Routes, Route, useLocation } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import { generalScannerRoute } from './utils/optionScannerCatalog'
import { incomeHealthRedirect } from './utils/incomeHealthTabs'
import { performanceRedirect } from './utils/performanceWorkspace'

// Every screen but the Dashboard loads when first opened, so the app starts
// without parsing all of them up front. `screen` remembers each loader so the
// code can also be fetched ahead of time: on hovering a menu item, and for
// every screen once the app is idle (preloadPages, started from App).
const LOADERS = new Map()
function screen(load) {
  let loaded = null
  let pending = null
  const fetchCode = () => (pending ??= load().then(
    module => (loaded = module),
    error => { pending = null; throw error }, // let a later attempt retry
  ))
  // React shows a lazy screen's fallback for at least 300 ms once it suspends.
  // When the code is already here, hand React a thenable that resolves at once,
  // so the screen renders in the same pass instead of flashing "Loading…".
  const Component = lazy(() => (loaded ? { then: resolve => resolve(loaded) } : fetchCode()))
  LOADERS.set(Component, fetchCode)
  return Component
}
const Import = screen(() => import('./pages/Import'))
const ManageHoldings = screen(() => import('./pages/ManageHoldings'))
const Settings = screen(() => import('./pages/Settings'))
const HealthOfData = screen(() => import('./pages/HealthOfData'))
const Categories = screen(() => import('./pages/Categories'))
const Performance = screen(() => import('./pages/Performance'))
const DividendAnalysis = screen(() => import('./pages/DividendAnalysis'))
const Distributions = screen(() => import('./pages/Distributions'))
const ETFScreen = screen(() => import('./pages/ETFScreen'))
const DividendCalendar = screen(() => import('./pages/DividendCalendar'))
const EarningsCalendar = screen(() => import('./pages/EarningsCalendar'))
const Watchlist = screen(() => import('./pages/Watchlist'))
const BuySellSignals = screen(() => import('./pages/BuySellSignals'))
const NavErosion = screen(() => import('./pages/NavErosion'))
const NavErosionPortfolio = screen(() => import('./pages/NavErosionPortfolio'))
const DripScore = screen(() => import('./pages/DripScore'))
const PortfolioIncomeSim = screen(() => import('./pages/PortfolioIncomeSim'))
const Correlation = screen(() => import('./pages/Correlation'))
const Analytics = screen(() => import('./pages/Analytics'))
const PortfolioBuilder = screen(() => import('./pages/PortfolioBuilder'))
const ReplacementAnalyzer = screen(() => import('./pages/ReplacementAnalyzer'))
const WhatIf = screen(() => import('./pages/WhatIf'))
const TradePreview = screen(() => import('./pages/TradePreview'))
const AskPortfolio = screen(() => import('./pages/AskPortfolio'))
const AssignmentCalendar = screen(() => import('./pages/AssignmentCalendar'))
const DistributionCompare = screen(() => import('./pages/DistributionCompare'))
const ManagePortfolios = screen(() => import('./pages/ManagePortfolios'))
const Export = screen(() => import('./pages/Export'))
const DividendCompare = screen(() => import('./pages/DividendCompare'))
const ConsolidationAnalysis = screen(() => import('./pages/ConsolidationAnalysis'))
const Diversification = screen(() => import('./pages/Diversification'))
const FundDefinitions = screen(() => import('./pages/FundDefinitions'))
const EtfOverlap = screen(() => import('./pages/EtfOverlap'))
const MacroRegimeDashboard = screen(() => import('./pages/MacroRegimeDashboard'))
const OptionsPositioningPage = screen(() => import('./pages/OptionsPositioningTab').then(m => ({ default: m.OptionsPositioningPage })))
const MarketSnapshot = screen(() => import('./pages/MarketSnapshot'))
const MacroHistory = screen(() => import('./pages/MacroHistory'))
const CommodityHistory = screen(() => import('./pages/CommodityHistory'))
const FinancialNews = screen(() => import('./pages/FinancialNews'))
const IncomeGrowthSim = screen(() => import('./pages/IncomeGrowthSim'))
const GrowthIncomeFreedom = screen(() => import('./pages/GrowthIncomeFreedom'))
const RetirementReadiness = screen(() => import('./pages/RetirementReadiness'))
const CashFlowSustainability = screen(() => import('./pages/CashFlowSustainability'))
const CashFlowCalendar = screen(() => import('./pages/CashFlowCalendar'))
const MonthlyReport = screen(() => import('./pages/MonthlyReport'))
const DecisionJournal = screen(() => import('./pages/DecisionJournal'))
const DividendHistory = screen(() => import('./pages/DividendHistory'))
const DividendLedger = screen(() => import('./pages/DividendLedger'))
const ReinvestmentImpact = screen(() => import('./pages/ReinvestmentImpact'))
const TaxLossHarvest = screen(() => import('./pages/TaxLossHarvest'))
const BlendedYield = screen(() => import('./pages/BlendedYield'))
const SafeWithdrawal = screen(() => import('./pages/SafeWithdrawal'))
const Help = screen(() => import('./pages/Help'))
const TechnicalScanner = screen(() => import('./pages/TechnicalScanner'))
const GeneralScanner = screen(() => import('./pages/GeneralScanner'))
const PortfolioTester = screen(() => import('./pages/PortfolioTester'))
const SecurityResearch = screen(() => import('./pages/SecurityResearch'))
const DividendCalculator = screen(() => import('./pages/DividendCalculator'))
const AnnualTaxReport = screen(() => import('./pages/AnnualTaxReport'))
const ETFProviderUpdate = screen(() => import('./pages/ETFProviderUpdate'))
const ETFComparer = screen(() => import('./pages/ETFComparer'))
const StockComparer = screen(() => import('./pages/StockComparer'))
const StockValuation = screen(() => import('./pages/StockValuation'))
const RebalanceWizard = screen(() => import('./pages/RebalanceWizard'))
const HoldingTargets = screen(() => import('./pages/HoldingTargets'))
const ActionCenter = screen(() => import('./pages/ActionCenter'))
const ClosedCEFInformation = screen(() => import('./pages/ClosedCEFInformation'))
const CEFBuyingGuide = screen(() => import('./pages/CEFBuyingGuide'))
const CEFBuyingChecklistEvaluator = screen(() => import('./pages/CEFBuyingChecklistEvaluator'))
const CEFvsIncomeETF = screen(() => import('./pages/CEFvsIncomeETF'))
const ETFBuyingChecklistEvaluator = screen(() => import('./pages/ETFBuyingChecklistEvaluator'))
const OptionIncomeETFEvaluator = screen(() => import('./pages/OptionIncomeETFEvaluator'))
const StockBuyingChecklist = screen(() => import('./pages/StockBuyingChecklist'))
const OptionTradingTools = screen(() => import('./pages/OptionTradingTools'))
const OptionDashboard = screen(() => import('./pages/OptionDashboard'))
const OptionProbabilityCalculator = screen(() => import('./pages/OptionProbabilityCalculator'))
const OptionTrades = screen(() => import('./pages/OptionTrades'))
const OptionTradeImport = screen(() => import('./pages/OptionTradeImport'))
const OptionEducation = screen(() => import('./pages/OptionEducation'))
const GeneralOptionScanner = screen(() => import('./pages/GeneralOptionScanner'))
const GeneralOptionScannerHelp = screen(() => import('./pages/GeneralOptionScannerHelp'))
const GeneralOptionScannerStrategyGuide = screen(() => import('./pages/GeneralOptionScannerStrategyGuide'))
const GreeksGuide = screen(() => import('./pages/GreeksGuide'))
const SplitScreen = screen(() => import('./pages/SplitScreen'))
const MenuControl = screen(() => import('./pages/MenuControl'))

export const PAGE_GROUPS = [
  {
    group: 'Main',
    pages: [
      { path: '/', label: 'Dashboard', element: <Dashboard /> },
      { path: '/action-center', label: 'Action Center', element: <ActionCenter /> },
    ],
  },
  {
    group: 'Markets',
    pages: [
      { path: '/financial-news', label: 'Your Financial News', element: <FinancialNews /> },
      { path: '/market-snapshot', label: 'Market Snapshot', element: <MarketSnapshot /> },
      { path: '/macro-history', label: 'Macro History', element: <MacroHistory /> },
      { path: '/commodities', label: 'Commodities', element: <CommodityHistory /> },
    ],
  },
  {
    group: 'Options',
    pages: [
      { path: '/option-dashboard', label: 'Options Dashboard', element: <OptionDashboard /> },
      { path: '/options-positioning', label: 'Options Positioning', element: <OptionsPositioningPage /> },
      { path: '/option-probability-calculator', label: 'Probability Calculator', element: <OptionProbabilityCalculator /> },
      { path: '/option-trades', label: 'Option Trades', element: <OptionTrades /> },
      { path: '/option-trades/import', label: 'Import Option Trades', element: <OptionTradeImport /> },
      { path: '/option-assignment-calendar', label: 'Assignment Calendar', element: <AssignmentCalendar /> },
      { path: '/options', label: 'Strategy Lab', element: <OptionTradingTools /> },
      { path: '/general-option-scanner', label: 'General Option Scanner', element: <GeneralOptionScanner /> },
      { path: '/general-option-scanner/help', label: 'General Option Scanner Help', element: <GeneralOptionScannerHelp /> },
      { path: '/general-option-scanner/strategies', label: 'Strategy Field Reference', element: <GeneralOptionScannerStrategyGuide /> },
      { path: '/option-education', label: 'Option Strategy Education', element: <OptionEducation /> },
      { path: '/option-greeks', label: 'Understanding the Greeks', element: <GreeksGuide /> },
    ],
  },
  {
    group: 'Portfolio',
    pages: [
      { path: '/holdings', label: 'Holdings', element: <ManageHoldings /> },
      { path: '/monthly-report', label: 'Monthly Portfolio Report', element: <MonthlyReport /> },
      { path: '/ask-portfolio', label: 'Ask Your Portfolio', element: <AskPortfolio /> },
      { path: '/decision-journal', label: 'Investment Decision Journal', element: <DecisionJournal /> },
      { path: '/categories', label: 'Categories', element: <Categories /> },
      { path: '/holding-targets', label: 'Holding Targets', element: <HoldingTargets /> },
      { path: '/performance', label: 'Performance', element: <Performance /> },
      { path: '/retirement-readiness', label: 'Retirement Readiness', element: <RetirementReadiness /> },
      { path: '/cash-flow', label: 'Cash Flow & Sustainability', element: <CashFlowSustainability /> },
      { path: '/cash-flow-calendar', label: 'Cash Flow Calendar', element: <CashFlowCalendar /> },
      { path: '/income-stress', label: 'Income Stress Test & Cash Runway', element: <CashFlowCalendar stress /> },
      { path: '/dividends', label: 'Dividends', element: <DividendAnalysis /> },
      { path: '/distributions', label: 'Distributions', element: <Distributions key="records" /> },
      { path: '/income-health', label: 'Income health', element: <Distributions key="health" hub="health" /> },
      { path: '/dividend-ledger', label: 'Daily, Weekly & Monthly Payments', element: <DividendLedger /> },
      { path: '/div-calendar', label: 'Dividend Calendar', element: <DividendCalendar /> },
      { path: '/earnings-calendar', label: 'Earnings Calendar', element: <EarningsCalendar /> },
      { path: '/div-compare', label: 'Dividend Compare', element: <DividendCompare /> },
      { path: '/dividend-history', label: 'Dividend History', element: <DividendHistory /> },
      { path: '/reinvestment-impact', label: 'Reinvestment Impact', element: <ReinvestmentImpact /> },
      { path: '/safe-withdrawal', label: 'Safe Withdrawal', element: <SafeWithdrawal /> },
      { path: '/dividend-calculator', label: 'Dividend Calculator', element: <DividendCalculator /> },
      { path: '/watchlist', label: 'Watchlist', element: <Watchlist /> },
    ],
  },
  {
    group: 'Checklists',
    pages: [
      { path: '/stock-buying-checklist', label: 'Stock Checklist', element: <StockBuyingChecklist /> },
      { path: '/etf-buying-checklist-evaluator', label: 'Non Income ETF Checklist Evaluator', element: <ETFBuyingChecklistEvaluator /> },
      { path: '/option-income-etf-evaluator', label: 'Option-Income ETF Evaluator', element: <OptionIncomeETFEvaluator /> },
    ],
  },
  {
    group: 'Analysis',
    pages: [
      { path: '/security-research', label: 'Security Research', element: <SecurityResearch /> },
      { path: '/etf-screen', label: 'Stock and ETF Analysis', element: <ETFScreen /> },
      { path: '/etf-comparer', label: 'ETF Comparer', element: <ETFComparer /> },
      { path: '/etf-overlap', label: 'ETF Overlap', element: <EtfOverlap /> },
      { path: '/stock-comparer', label: 'Stock Comparer', element: <StockComparer /> },
      { path: '/stock-valuation', label: 'Stock Valuation (DCF)', element: <StockValuation /> },
      { path: '/dist-compare', label: 'Distribution Compare', element: <DistributionCompare /> },
      { path: '/general-scanner', label: 'General Scanner', element: <GeneralScanner /> },
      { path: '/scanner', label: 'Single Strategy Scanner', element: <TechnicalScanner /> },
      { path: '/buy-sell-signals', label: 'Technical Readings', element: <BuySellSignals /> },
      { path: '/nav-erosion', label: 'NAV Erosion', element: <NavErosion /> },
      { path: '/nav-erosion-portfolio', label: 'NAV Erosion Screener', element: <NavErosionPortfolio /> },
      { path: '/drip-score', label: 'DRIP vs. Cash Analyzer', element: <DripScore /> },
      { path: '/income-sim', label: 'Income Simulator', element: <PortfolioIncomeSim /> },
      { path: '/income-growth', label: 'Income Growth', element: <IncomeGrowthSim /> },
      { path: '/analytics', label: 'Portfolio Analytics', element: <Analytics /> },
      { path: '/diversification', label: 'Diversification', element: <Diversification key="holdings" /> },
      { path: '/diversification/sectors', label: 'Sector Exposure', element: <Diversification key="sectors" initialTab="sectors" /> },
      // No menu entry of its own: the Income Floor stress test links here.
      { path: '/diversification/stress', label: 'Stress Test', element: <Diversification key="stress" initialTab="stress" /> },
      { path: '/fund-definitions', label: 'Fund Definitions', element: <FundDefinitions /> },
      { path: '/correlation', label: 'Correlation Matrix', element: <Correlation /> },
      { path: '/consolidation', label: 'Consolidation Analysis', element: <ConsolidationAnalysis /> },
      { path: '/macro-dashboard', label: 'Macro Regime Dashboard', element: <MacroRegimeDashboard /> },
      { path: '/growth-income-freedom', label: 'Growth & Income Freedom', element: <GrowthIncomeFreedom /> },
      { path: '/portfolio-builder', label: 'Portfolio Builder', element: <PortfolioBuilder /> },
      { path: '/replacement-analyzer', label: 'Portfolio Replacement Analyzer', element: <ReplacementAnalyzer /> },
      { path: '/what-if', label: 'Portfolio What-If Sandbox', element: <WhatIf /> },
      { path: '/trade-preview', label: 'How does my account change if I buy this?', element: <TradePreview /> },
      { path: '/portfolio-tester', label: 'Portfolio Tester', element: <PortfolioTester /> },
      { path: '/rebalance-wizard', label: 'Rebalance Wizard', element: <RebalanceWizard /> },
    ],
  },
  {
    group: "CEF's",
    pages: [
      { path: '/closed-cef-info', label: 'Closed CEF Information', element: <ClosedCEFInformation /> },
      { path: '/cef-buying-guide', label: 'What to Look For When Buying CEFs', element: <CEFBuyingGuide /> },
      { path: '/cef-buying-checklist-evaluator', label: 'CEF Checklist Evaluator', element: <CEFBuyingChecklistEvaluator /> },
      { path: '/cef-vs-income-etf', label: 'CEFs & Income ETFs: A Guide', element: <CEFvsIncomeETF /> },
    ],
  },
  {
    group: 'Taxes',
    pages: [
      { path: '/tax-report', label: 'Annual Tax Report', element: <AnnualTaxReport /> },
      { path: '/tax-loss', label: 'Tax-Loss Harvest', element: <TaxLossHarvest /> },
      { path: '/blended-yield', label: 'Blended Yield', element: <BlendedYield /> },
    ],
  },
  {
    group: 'Admin',
    pages: [
      { path: '/import', label: 'Import', element: <Import /> },
      { path: '/export', label: 'Export', element: <Export /> },
      { path: '/etf-provider-update', label: 'ETF Provider Update', element: <ETFProviderUpdate /> },
      { path: '/portfolios', label: 'Portfolios', element: <ManagePortfolios /> },
      { path: '/health-of-data', label: 'Health of Data', element: <HealthOfData /> },
      { path: '/menu-control', label: 'Menu Control', element: <MenuControl /> },
      { path: '/settings', label: 'Settings', element: <Settings /> },
      { path: '/help', label: 'Help', element: <Help /> },
    ],
  },
]

// Routes that are reachable but are not their own entry in the picker: a detail
// route that needs a ticker to mean anything, and the older path kept working
// for links that were saved before the menu label changed.
const EXTRA_ROUTES = [
  { path: '/closed-cef-info/:ticker', element: <ClosedCEFInformation /> },
  ...[
    ['/option-scanners', ''],
    ['/put-selling-scanner', 'cash-secured-put'],
    ['/bull-put-spread-scanner', 'bull-put-spread'],
    ['/covered-call-scanner', 'covered-call'],
    ['/bear-put-spread-scanner', 'bear-put-spread'],
    ['/bear-call-spread-scanner', 'bear-call-spread'],
    ['/iron-condor-scanner', 'iron-condor'],
    ['/put-call-condor-scanner', 'put-call-condor'],
    ['/put-condor-scanner', 'put-call-condor'],
    ['/unbalanced-put-condor-scanner', 'unbalanced-put-condor'],
    ['/unbalanced-butterfly-scanner', 'unbalanced-butterfly'],
    ['/double-hedge-put-butterfly-scanner', 'double-hedge-put-butterfly'],
    ['/road-trip-butterfly-scanner', 'road-trip-butterfly'],
    ['/sixty-forty-twenty-fly-scanner', 'sixty-forty-twenty-fly'],
    ['/fourteen-day-aic-scanner', 'fourteen-day-aic'],
    ['/monthly-aic-scanner', 'monthly-aic'],
    ['/iron-butterfly-scanner', 'iron-butterfly'],
  ].map(([path, strategy]) => ({ path, element: <Navigate to={strategy ? generalScannerRoute(strategy) : '/general-option-scanner'} replace /> })),
  // Split view is reachable from the menu but deliberately not offered inside a
  // pane: a pane showing the split page would nest panes inside panes.
  { path: '/split-screen', element: <SplitScreen /> },
  { path: '/common-info', element: <Navigate to="/" replace /> },
]

// Pages that became tabs of the Performance and Income health hubs. The old
// address still works: it redirects to the tab, and a Split View pane saved
// with it opens the hub (see canonicalPagePath).
const LEGACY_PAGES = new Set([
  '/growth', '/growth-2', '/total-return', '/gains-losses', '/time-machine', '/diversification/income',
])

function LegacyRedirect() {
  const { pathname, search } = useLocation()
  return <Navigate to={canonicalPagePath(pathname + search)} replace />
}

const ALL_PAGES = PAGE_GROUPS.flatMap(section => section.pages)

const PAGE_BY_PATH = new Map(ALL_PAGES.map(page => [page.path, page]))

export const pathnameOf = (path) => String(path || '/').split('?')[0].split('#')[0]

/** The page an old address now lives on: /total-return → /performance?tab=total-return. */
export const canonicalPagePath = (path) => {
  const pathname = pathnameOf(path)
  if (pathname === '/common-info') return '/'
  const search = path.slice(pathname.length)
  if (pathname === '/diversification/income') return '/income-health?tab=concentration'
  if (pathname === '/distributions') {
    const params = new URLSearchParams(search)
    return incomeHealthRedirect(params.get('tab'), params.get('ticker')) || path
  }
  return performanceRedirect(pathname, search) || path
}

export const pageLabel = (path) => PAGE_BY_PATH.get(pathnameOf(canonicalPagePath(path)))?.label || ''

/**
 * A pane path is only usable if it still resolves to a screen. Stored paths
 * outlive renames, and a path that matches nothing renders an empty pane with
 * no way to tell that from a page that is merely still loading.
 */
export const isKnownPagePath = (path) => {
  // Not just tidiness: `pathnameOf` reports a missing path as "/", so without
  // this a stored pane with no page at all would validate as the Dashboard and
  // then render as `undefined`, which falls back to the address bar's page.
  if (typeof path !== 'string' || !path.startsWith('/')) return false
  const pathname = pathnameOf(path)
  if (pathname === '/common-info' || LEGACY_PAGES.has(pathname)) return true
  if (PAGE_BY_PATH.has(pathname)) return true
  // Detail routes (/closed-cef-info/AGD) are known by their parent.
  return ALL_PAGES.some(page => page.path !== '/' && pathname.startsWith(`${page.path}/`))
}

/** The screen a Split View pane should render, or null if the path is stale. */
export const pageElement = (path, navigate) => {
  const target = canonicalPagePath(path)
  const pathname = pathnameOf(target)
  const page = PAGE_BY_PATH.get(pathname)
  if (!page) return null
  const hub = ['/performance', '/income-health', '/distributions'].includes(pathname)
  const element = hub ? React.cloneElement(page.element, {
    pane: { search: target.slice(pathname.length), navigate },
  }) : page.element
  return <Suspense fallback={<PageLoading />}>{element}</Suspense>
}

/** Shown while a screen's code loads, usually a fraction of a second. */
export function PageLoading() {
  return <div className="page" role="status" aria-live="polite" style={{ color: 'var(--text-dim)', padding: '2rem' }}>Loading…</div>
}

/** Start fetching a screen's code, e.g. when its menu item is hovered. */
export function preloadPage(path) {
  const page = PAGE_BY_PATH.get(pathnameOf(path))
  const load = page && LOADERS.get(page.element?.type)
  if (load) load().catch(() => {}) // a failed fetch is retried when the screen opens
}

/**
 * Fetch every screen's code in the background, one at a time while the
 * browser is idle, so later clicks open screens at once. Returns a cancel
 * function. Starts after `delayMs` so the first screen's own requests go first.
 */
export function preloadPages({ delayMs = 4000 } = {}) {
  let cancelled = false
  const idle = window.requestIdleCallback
    ? cb => window.requestIdleCallback(cb, { timeout: 2000 })
    : cb => setTimeout(cb, 200)
  const queue = [...new Set(LOADERS.values())]
  const next = () => {
    if (cancelled || !queue.length) return
    idle(() => {
      if (cancelled) return
      queue.shift()().catch(() => {}).finally(next)
    })
  }
  const timer = setTimeout(next, delayMs)
  return () => { cancelled = true; clearTimeout(timer) }
}

export default function AppRoutes() {
  return (
    <Suspense fallback={<PageLoading />}>
      <Routes>
        {[...LEGACY_PAGES].map(path => (
          <Route key={path} path={path} element={<LegacyRedirect />} />
        ))}
        {[...ALL_PAGES, ...EXTRA_ROUTES].map(page => (
          <Route key={page.path} path={page.path} element={
            // Keyed so each screen mounts a new boundary, which shows
            // "Loading…" at once. A reused boundary inside the router's
            // transition would keep the previous screen up, looking stuck,
            // until the new screen's code had arrived.
            <Suspense key={page.path} fallback={<PageLoading />}>{page.element}</Suspense>
          } />
        ))}
      </Routes>
    </Suspense>
  )
}

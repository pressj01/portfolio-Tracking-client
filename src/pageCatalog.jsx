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
 * pane opens a screen in its default state rather than a deep-linked one —
 * which is what a pane is for.
 *
 * The nav bar has a separate data model because it nests sub-groups. Split
 * View flattens that model to optgroups after Menu Control ordering and
 * visibility have been applied, without changing routes.
 */
import React from 'react'
import { Navigate, Routes, Route } from 'react-router-dom'
import Dashboard from './pages/Dashboard'
import Import from './pages/Import'
import ManageHoldings from './pages/ManageHoldings'
import Settings from './pages/Settings'
import HealthOfData from './pages/HealthOfData'
import Categories from './pages/Categories'
import GrowthWorkspace from './pages/GrowthWorkspace'
import DividendAnalysis from './pages/DividendAnalysis'
import Distributions from './pages/Distributions'
import TotalReturn from './pages/TotalReturn'
import ETFScreen from './pages/ETFScreen'
import DividendCalendar from './pages/DividendCalendar'
import EarningsCalendar from './pages/EarningsCalendar'
import Watchlist from './pages/Watchlist'
import BuySellSignals from './pages/BuySellSignals'
import NavErosion from './pages/NavErosion'
import NavErosionPortfolio from './pages/NavErosionPortfolio'
import DripScore from './pages/DripScore'
import PortfolioIncomeSim from './pages/PortfolioIncomeSim'
import Correlation from './pages/Correlation'
import Analytics from './pages/Analytics'
import PortfolioBuilder from './pages/PortfolioBuilder'
import ReplacementAnalyzer from './pages/ReplacementAnalyzer'
import DistributionCompare from './pages/DistributionCompare'
import ManagePortfolios from './pages/ManagePortfolios'
import Export from './pages/Export'
import DividendCompare from './pages/DividendCompare'
import ConsolidationAnalysis from './pages/ConsolidationAnalysis'
import Diversification from './pages/Diversification'
import FundDefinitions from './pages/FundDefinitions'
import EtfOverlap from './pages/EtfOverlap'
import MacroRegimeDashboard from './pages/MacroRegimeDashboard'
import { OptionsPositioningPage } from './pages/OptionsPositioningTab'
import MarketSnapshot from './pages/MarketSnapshot'
import MacroHistory from './pages/MacroHistory'
import CommodityHistory from './pages/CommodityHistory'
import FinancialNews from './pages/FinancialNews'
import IncomeGrowthSim from './pages/IncomeGrowthSim'
import GrowthIncomeFreedom from './pages/GrowthIncomeFreedom'
import RetirementReadiness from './pages/RetirementReadiness'
import CashFlowSustainability from './pages/CashFlowSustainability'
import CashFlowCalendar from './pages/CashFlowCalendar'
import MonthlyReport from './pages/MonthlyReport'
import DecisionJournal from './pages/DecisionJournal'
import DividendHistory from './pages/DividendHistory'
import DividendLedger from './pages/DividendLedger'
import ReinvestmentImpact from './pages/ReinvestmentImpact'
import GainsLosses from './pages/GainsLosses'
import TaxLossHarvest from './pages/TaxLossHarvest'
import BlendedYield from './pages/BlendedYield'
import SafeWithdrawal from './pages/SafeWithdrawal'
import Help from './pages/Help'
import TechnicalScanner from './pages/TechnicalScanner'
import GeneralScanner from './pages/GeneralScanner'
import PortfolioTester from './pages/PortfolioTester'
import SecurityResearch from './pages/SecurityResearch'
import DividendCalculator from './pages/DividendCalculator'
import AnnualTaxReport from './pages/AnnualTaxReport'
import ETFProviderUpdate from './pages/ETFProviderUpdate'
import ETFComparer from './pages/ETFComparer'
import StockComparer from './pages/StockComparer'
import StockValuation from './pages/StockValuation'
import RebalanceWizard from './pages/RebalanceWizard'
import HoldingTargets from './pages/HoldingTargets'
import ActionCenter from './pages/ActionCenter'
import ClosedCEFInformation from './pages/ClosedCEFInformation'
import CEFBuyingGuide from './pages/CEFBuyingGuide'
import CEFBuyingChecklistEvaluator from './pages/CEFBuyingChecklistEvaluator'
import CEFvsIncomeETF from './pages/CEFvsIncomeETF'
import ETFBuyingChecklistEvaluator from './pages/ETFBuyingChecklistEvaluator'
import OptionIncomeETFEvaluator from './pages/OptionIncomeETFEvaluator'
import StockBuyingChecklist from './pages/StockBuyingChecklist'
import OptionTradingTools from './pages/OptionTradingTools'
import OptionDashboard from './pages/OptionDashboard'
import OptionProbabilityCalculator from './pages/OptionProbabilityCalculator'
import OptionTrades from './pages/OptionTrades'
import OptionTradeImport from './pages/OptionTradeImport'
import AssignmentCalendar from './pages/AssignmentCalendar'
import OptionEducation from './pages/OptionEducation'
import GeneralOptionScanner from './pages/GeneralOptionScanner'
import GeneralOptionScannerHelp from './pages/GeneralOptionScannerHelp'
import GeneralOptionScannerStrategyGuide from './pages/GeneralOptionScannerStrategyGuide'
import GreeksGuide from './pages/GreeksGuide'
import SplitScreen from './pages/SplitScreen'
import MenuControl from './pages/MenuControl'
import { generalScannerRoute } from './utils/optionScannerCatalog'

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
      { path: '/decision-journal', label: 'Investment Decision Journal', element: <DecisionJournal /> },
      { path: '/categories', label: 'Categories', element: <Categories /> },
      { path: '/holding-targets', label: 'Holding Targets', element: <HoldingTargets /> },
      { path: '/growth', label: 'Growth', element: <GrowthWorkspace /> },
      { path: '/retirement-readiness', label: 'Retirement Readiness', element: <RetirementReadiness /> },
      { path: '/cash-flow', label: 'Cash Flow & Sustainability', element: <CashFlowSustainability /> },
      { path: '/cash-flow-calendar', label: 'Cash Flow Calendar', element: <CashFlowCalendar /> },
      { path: '/income-stress', label: 'Income Stress Test & Cash Runway', element: <CashFlowCalendar stress /> },
      { path: '/dividends', label: 'Dividends', element: <DividendAnalysis /> },
      { path: '/distributions', label: 'Distributions', element: <Distributions /> },
      { path: '/dividend-ledger', label: 'Daily, Weekly & Monthly Payments', element: <DividendLedger /> },
      { path: '/div-calendar', label: 'Dividend Calendar', element: <DividendCalendar /> },
      { path: '/earnings-calendar', label: 'Earnings Calendar', element: <EarningsCalendar /> },
      { path: '/div-compare', label: 'Dividend Compare', element: <DividendCompare /> },
      { path: '/dividend-history', label: 'Dividend History', element: <DividendHistory /> },
      { path: '/reinvestment-impact', label: 'Reinvestment Impact', element: <ReinvestmentImpact /> },
      { path: '/total-return', label: 'Total Return', element: <TotalReturn /> },
      { path: '/gains-losses', label: 'Gains & Losses', element: <GainsLosses /> },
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
  { path: '/growth-2', element: <Navigate to="/growth?tab=dollars" replace /> },
  { path: '/common-info', element: <Navigate to="/" replace /> },
]

const ALL_PAGES = PAGE_GROUPS.flatMap(section => section.pages)

const PAGE_BY_PATH = new Map(ALL_PAGES.map(page => [page.path, page]))

export const pathnameOf = (path) => String(path || '/').split('?')[0].split('#')[0]

export const pageLabel = (path) => PAGE_BY_PATH.get(pathnameOf(path))?.label || ''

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
  if (pathname === '/growth-2' || pathname === '/common-info') return true
  if (PAGE_BY_PATH.has(pathname)) return true
  // Detail routes (/closed-cef-info/AGD) are known by their parent.
  return ALL_PAGES.some(page => page.path !== '/' && pathname.startsWith(`${page.path}/`))
}

/** The screen a Split View pane should render, or null if the path is stale. */
export const pageElement = (path) => {
  const pathname = pathnameOf(path)
  if (pathname === '/growth-2') return PAGE_BY_PATH.get('/growth')?.element || null
  if (pathname === '/common-info') return PAGE_BY_PATH.get('/')?.element || null
  return PAGE_BY_PATH.get(pathname)?.element || null
}

export default function AppRoutes() {
  return (
    <Routes>
      {ALL_PAGES.map(page => (
        <Route key={page.path} path={page.path} element={page.element} />
      ))}
      {EXTRA_ROUTES.map(route => (
        <Route key={route.path} path={route.path} element={route.element} />
      ))}
    </Routes>
  )
}

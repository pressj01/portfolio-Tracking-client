import { useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'
import OrcaHelp from './OrcaHelp'
import OptionsPositioningHelp from './OptionsPositioningHelp'
import { NOT_FINANCIAL_ADVICE, PRIVACY_NOTE } from '../content/notFinancialAdvice'
import appPackage from '../../package.json'
import { ImportHelp, HealthOfDataHelp, ExportHelp, PortfoliosHelp, MenuControlHelp, CommandPaletteHelp, SettingsHelp, ETFProviderUpdateHelp, RealizedGainRepairHelp } from './help/AdminTopics'
import { StockBuyingChecklistHelp, ETFBuyingChecklistHelp, OptionIncomeETFHelp, CEFBuyingChecklistHelp } from './help/ChecklistsTopics'
import { DiversificationHelp, FundDefinitionsHelp, CorrelationHelp, AnalyticsHelp, ConsolidationHelp, MacroDashboardHelp, FearGreedHelp, RiskConsensusHelp, MacroPulseHelp, TrendOverlayHelp } from './help/DiagnosticsTopics'
import { DividendsHelp, DivCalendarHelp, EarningsCalendarHelp, DivCompareHelp, DistributionsHelp, DividendHistoryHelp, DividendLedgerHelp, DividendCalculatorHelp } from './help/DividendTopics'
import { Overview, PrivacyModeHelp, ActionCenterHelp, DashboardHelp } from './help/GeneralTopics'
import { NavErosionHelp, NavScreenerHelp, DripScoreHelp, IncomeSimHelp, IncomeGrowthHelp } from './help/IncomeRiskTopics'
import { FinancialNewsHelp, MacroHistoryHelp, CommoditiesHelp, MarketSnapshotHelp } from './help/MarketsTopics'
import { OptionsHelp, OptionDashboardHelp, OptionTradesHelp, OptionAssignmentCalendarHelp, GeneralOptionScannerHelpEntry, OptionProbabilityCalculatorHelp } from './help/OptionsTopics'
import { PortfolioBuilderHelp, PortfolioTesterHelp, GrowthIncomeFreedomHelp, RebalanceWizardHelp, ReplacementAnalyzerHelp, TradePreviewHelp } from './help/PlanningTopics'
import { HoldingsHelp, MonthlyReportHelp, TimeMachineHelp, AskPortfolioHelp, AskPortfolioKeysHelp, ReinvestmentImpactHelp, CategoriesHelp, GrowthHelp, TotalReturnHelp, GainsLossesHelp, SafeWithdrawalHelp, WatchlistHelp, RetirementReadinessHelp, CashFlowCalendarHelp, CashFlowHelp, HoldingTargetsHelp } from './help/PortfolioTopics'
import { DecisionJournalHelp } from './help/PortfolioTopics'
import { SecurityResearchHelp, ETFScreenHelp, DistCompareHelp, ETFComparerHelp, EtfOverlapHelp, StockComparerHelp, StockValuationHelp } from './help/ResearchTopics'
import { GeneralScannerHelp, BuySellHelp, SingleStrategyHelp } from './help/ScreenerTopics'
import { AnnualTaxReportHelp, TaxLossHarvestHelp, BlendedYieldHelp } from './help/TaxesTopics'


// Keep the in-app label tied to the same package metadata electron-builder
// uses for the installer and executable. A release can no longer ship a
// correctly versioned installer while the Help page shows an older version.
const APP_VERSION = appPackage.version

const GROUPS = [
  {
    id: 'overview',
    label: 'Overview',
    sections: [
      { id: 'overview', label: 'Overview' },
      { id: 'privacy-mode', label: 'Privacy Mode' },
    ],
  },
  {
    id: 'action-center-group',
    label: 'Action Center',
    sections: [
      { id: 'action-center', label: 'Action Center' },
    ],
  },
  {
    id: 'dashboard',
    label: 'Dashboard',
    sections: [
      { id: 'dashboard', label: 'Dashboard' },
    ],
  },
  {
    id: 'markets',
    label: 'Markets',
    sections: [
      { id: 'financial-news', label: 'Your Financial News' },
      { id: 'market-snapshot', label: 'Market Snapshot' },
      { id: 'macro-history', label: 'Macro History' },
      { id: 'commodities', label: 'Commodities' },
    ],
  },
  {
    id: 'options-group',
    label: 'Options',
    sections: [
      { id: 'option-dashboard', label: 'Options Dashboard' },
      { id: 'options-positioning', label: 'Options Positioning' },
      { id: 'options', label: 'Options' },
      { id: 'option-trades', label: 'Option Trades' },
      { id: 'option-assignment-calendar', label: 'Assignment Calendar' },
      { id: 'general-option-scanner', label: 'Option Scanner' },
      { id: 'option-probability-calculator', label: 'Probability Calculator' },
    ],
  },
  {
    id: 'admin',
    label: 'Admin',
    sections: [
      { id: 'import', label: 'Import' },
      { id: 'realized-gain-repair', label: 'Realized Gain Repair' },
      { id: 'export', label: 'Export' },
      { id: 'etf-provider-update', label: 'ETF Provider Update' },
      { id: 'portfolios', label: 'Portfolios' },
      { id: 'health-of-data', label: 'Health of Data' },
      { id: 'menu-control', label: 'Menu Control' },
      { id: 'command-palette', label: 'Command Palette' },
      { id: 'settings', label: 'Settings' },
    ],
  },
  {
    id: 'portfolio',
    label: 'Portfolio',
    sections: [
      { id: 'holdings', label: 'Holdings' },
      { id: 'monthly-report', label: 'Monthly Portfolio Report' },
      { id: 'time-machine', label: 'Portfolio Time Machine' },
      { id: 'ask-portfolio', label: 'Ask Your Portfolio' },
      { id: 'ask-portfolio-keys', label: 'Ask Your Portfolio: API Keys' },
      { id: 'decision-journal', label: 'Investment Decision Journal' },
      { id: 'reinvestment-impact', label: 'Reinvestment Impact' },
      { id: 'categories', label: 'Categories' },
      { id: 'holding-targets', label: 'Holding Targets' },
      { id: 'growth', label: 'Growth' },
      { id: 'retirement-readiness', label: 'Retirement Readiness' },
      { id: 'cash-flow', label: 'Cash Flow & Sustainability' },
      { id: 'cash-flow-calendar', label: 'Cash Flow Calendar' },
      { id: 'income-stress', label: 'Income Stress Test & Cash Runway' },
      { id: 'dividends', label: 'Dividends' },
      { id: 'div-calendar', label: 'Div Calendar' },
      { id: 'earnings-calendar', label: 'Earnings Calendar' },
      { id: 'div-compare', label: 'Div Compare' },
      { id: 'distributions', label: 'Distributions' },
      { id: 'dividend-history', label: 'Dividend History' },
      { id: 'dividend-ledger', label: 'Daily, Weekly & Monthly Payments' },
      { id: 'total-return', label: 'Total Return' },
      { id: 'gains-losses', label: 'Gains & Losses' },
      { id: 'safe-withdrawal', label: 'Safe Withdrawal' },
      { id: 'dividend-calculator', label: 'Dividend Calculator' },
      { id: 'watchlist', label: 'Watchlist' },
    ],
  },
  {
    id: 'etfs',
    label: 'Checklists',
    sections: [
      { id: 'stock-buying-checklist', label: 'Stock Checklist' },
      { id: 'etf-buying-checklist-evaluator', label: 'Non Income ETF Checklist Evaluator' },
      { id: 'option-income-etf-evaluator', label: 'Option-Income ETF Evaluator' },
    ],
  },
  {
    id: 'cefs',
    label: "CEF's",
    sections: [
      { id: 'cef-buying-checklist-evaluator', label: 'CEF Checklist Evaluator' },
    ],
  },
  {
    id: 'analysis',
    label: 'Analysis',
    sections: [
      { type: 'heading', label: 'Research & Compare' },
      { id: 'security-research', label: 'Security Research' },
      { id: 'etf-screen', label: 'Stock & ETF Analysis' },
      { id: 'etf-comparer', label: 'ETF Comparer' },
      { id: 'etf-overlap', label: 'ETF Overlap' },
      { id: 'stock-comparer', label: 'Stock Comparer' },
      { id: 'stock-valuation', label: 'Stock Valuation (DCF)' },
      { id: 'dist-compare', label: 'Distribution Compare' },
      { type: 'heading', label: 'Screeners & Signals' },
      { id: 'general-scanner', label: 'General Scanner' },
      { id: 'single-strategy', label: 'Single Strategy Scanner' },
      { id: 'buy-sell', label: 'Technical Readings' },
      { type: 'heading', label: 'Income & NAV Risk' },
      { id: 'nav-erosion', label: 'NAV Erosion' },
      { id: 'nav-screener', label: 'NAV Erosion Screener' },
      { id: 'drip-score', label: 'DRIP vs. Cash Analyzer' },
      { id: 'income-sim', label: 'Income Simulator' },
      { id: 'income-growth', label: 'Income Growth' },
      { type: 'heading', label: 'Portfolio Diagnostics' },
      { id: 'analytics', label: 'Portfolio Analytics' },
      { id: 'diversification', label: 'Diversification' },
      { id: 'fund-definitions', label: 'Fund Definitions' },
      { id: 'correlation', label: 'Correlation Matrix' },
      { id: 'consolidation', label: 'Consolidation Analysis' },
      { id: 'macro-dashboard', label: 'Macro Regime Dashboard' },
      { id: 'risk-consensus', label: 'Risk Consensus' },
      { id: 'macro-pulse', label: 'Macro Pulse' },
      { id: 'trend-overlay', label: 'Trend Overlay' },
      { id: 'orca', label: 'Orca' },
      { id: 'fear-greed', label: 'Fear & Greed' },
      { type: 'heading', label: 'Planning & Optimization' },
      { id: 'growth-income-freedom', label: 'Growth & Income Freedom' },
      { id: 'portfolio-builder', label: 'Portfolio Builder' },
      { id: 'replacement-analyzer', label: 'Portfolio Replacement Analyzer' },
      { id: 'trade-preview', label: 'How does my account change if I buy this?' },
      { id: 'portfolio-tester', label: 'Portfolio Tester' },
      { id: 'rebalance-wizard', label: 'Rebalance Wizard' },
    ],
  },
  {
    id: 'taxes',
    label: 'Taxes',
    sections: [
      { id: 'tax-report', label: 'Annual Tax Report' },
      { id: 'tax-loss', label: 'Tax-Loss Harvest' },
      { id: 'blended-yield', label: 'Blended Yield Calculator' },
    ],
  },
]

const CONTENT_MAP = {
  overview: Overview,
  'privacy-mode': PrivacyModeHelp,
  'action-center': ActionCenterHelp,
  options: OptionsHelp,
  'option-dashboard': OptionDashboardHelp,
  'option-trades': OptionTradesHelp,
  'option-assignment-calendar': OptionAssignmentCalendarHelp,
  'general-option-scanner': GeneralOptionScannerHelpEntry,
  'option-probability-calculator': OptionProbabilityCalculatorHelp,
  import: ImportHelp,
  'realized-gain-repair': RealizedGainRepairHelp,
  export: ExportHelp,
  'etf-provider-update': ETFProviderUpdateHelp,
  portfolios: PortfoliosHelp,
  'menu-control': MenuControlHelp,
  'command-palette': CommandPaletteHelp,
  settings: SettingsHelp,
  'tax-report': AnnualTaxReportHelp,
  'tax-loss': TaxLossHarvestHelp,
  'blended-yield': BlendedYieldHelp,
  dashboard: DashboardHelp,
  holdings: HoldingsHelp,
  'monthly-report': MonthlyReportHelp,
  'time-machine': TimeMachineHelp,
  'ask-portfolio': AskPortfolioHelp,
  'ask-portfolio-keys': AskPortfolioKeysHelp,
  'decision-journal': DecisionJournalHelp,
  'reinvestment-impact': ReinvestmentImpactHelp,
  categories: CategoriesHelp,
  'holding-targets': HoldingTargetsHelp,
  growth: GrowthHelp,
  dividends: DividendsHelp,
  'div-calendar': DivCalendarHelp,
  'earnings-calendar': EarningsCalendarHelp,
  'div-compare': DivCompareHelp,
  'distributions': DistributionsHelp,
  'dividend-history': DividendHistoryHelp,
  'dividend-ledger': DividendLedgerHelp,
  'total-return': TotalReturnHelp,
  'gains-losses': GainsLossesHelp,
  'safe-withdrawal': SafeWithdrawalHelp,
  'dividend-calculator': DividendCalculatorHelp,
  'general-scanner': GeneralScannerHelp,
  'security-research': SecurityResearchHelp,
  'etf-screen': ETFScreenHelp,
  'etf-comparer': ETFComparerHelp,
  'etf-overlap': EtfOverlapHelp,
  'stock-comparer': StockComparerHelp,
  'stock-valuation': StockValuationHelp,
  'stock-buying-checklist': StockBuyingChecklistHelp,
  'etf-buying-checklist-evaluator': ETFBuyingChecklistHelp,
  'option-income-etf-evaluator': OptionIncomeETFHelp,
  'cef-buying-checklist-evaluator': CEFBuyingChecklistHelp,
  watchlist: WatchlistHelp,
  'buy-sell': BuySellHelp,
  'nav-erosion': NavErosionHelp,
  'nav-screener': NavScreenerHelp,
  'drip-score': DripScoreHelp,
  'single-strategy': SingleStrategyHelp,
  'income-sim': IncomeSimHelp,
  correlation: CorrelationHelp,
  diversification: DiversificationHelp,
  'fund-definitions': FundDefinitionsHelp,
  analytics: AnalyticsHelp,
  'portfolio-builder': PortfolioBuilderHelp,
  'replacement-analyzer': ReplacementAnalyzerHelp,
  'trade-preview': TradePreviewHelp,
  'portfolio-tester': PortfolioTesterHelp,
  'cash-flow': CashFlowHelp,
  'cash-flow-calendar': CashFlowCalendarHelp,
  'income-stress': CashFlowCalendarHelp,
  'dist-compare': DistCompareHelp,
  consolidation: ConsolidationHelp,
  'macro-dashboard': MacroDashboardHelp,
  'options-positioning': OptionsPositioningHelp,
  'fear-greed': FearGreedHelp,
  'macro-pulse': MacroPulseHelp,
  'trend-overlay': TrendOverlayHelp,
  'risk-consensus': RiskConsensusHelp,
  'market-snapshot': MarketSnapshotHelp,
  'financial-news': FinancialNewsHelp,
  'macro-history': MacroHistoryHelp,
  commodities: CommoditiesHelp,
  'health-of-data': HealthOfDataHelp,
  orca: OrcaHelp,
  'income-growth': IncomeGrowthHelp,
  'growth-income-freedom': GrowthIncomeFreedomHelp,
  'retirement-readiness': RetirementReadinessHelp,
  'rebalance-wizard': RebalanceWizardHelp,
}

// Retired topic ids, kept so an older /help?topic= link still opens the page
// that replaced it instead of falling back to the Overview.
const TOPIC_ALIASES = {
  // Growth 2 was folded into Growth as its Dollars tab.
  'growth-2': 'growth',
  // The standalone option scanners were merged into the General Option Scanner.
  ...Object.fromEntries([
    'put-selling-scanner', 'bull-put-spread-scanner', 'covered-call-scanner', 'bear-put-spread-scanner',
    'bear-call-spread-scanner', 'iron-condor-scanner', 'unbalanced-put-condor-scanner',
    'unbalanced-butterfly-scanner', 'double-hedge-put-butterfly-scanner', 'road-trip-butterfly-scanner',
    'sixty-forty-twenty-fly-scanner', 'fourteen-day-aic-scanner', 'monthly-aic-scanner',
  ].map(id => [id, 'general-option-scanner'])),
}

export default function Help() {
  const [params] = useSearchParams()
  const requested = params.get('topic')
  const topic = TOPIC_ALIASES[requested] ?? requested
  // Selecting another help tab leaves the address alone. Following a link
  // back to that same address must still open the linked topic.
  const location = useLocation()
  return <HelpContents key={topic ? location.key : null} topic={topic} />
}

function HelpContents({ topic }) {
  const linkedGroup = GROUPS.find(group => group.sections.some(section => section.id === topic))
  const [activeGroup, setActiveGroup] = useState(linkedGroup?.id ?? 'overview')
  const [activeSection, setActiveSection] = useState(linkedGroup ? topic : 'overview')

  const firstContentSection = (group) => group.sections.find(section => section.type !== 'heading')

  const handleGroupClick = (group) => {
    setActiveGroup(group.id)
    setActiveSection(firstContentSection(group)?.id)
  }

  const currentGroup = GROUPS.find(g => g.id === activeGroup)
  const ContentComponent = CONTENT_MAP[activeSection] || null

  return (
    <div className="page">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.25rem' }}>
        <h1>Help</h1>
        <span style={{ color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>Version {APP_VERSION}</span>
      </div>
      <div className="nfa-page" role="note">
        <p style={{ margin: '0 0 0.45rem' }}>{NOT_FINANCIAL_ADVICE}</p>
        <p style={{ margin: 0 }}>{PRIVACY_NOTE}</p>
      </div>

      {/* Group selector */}
      <div style={{ display: 'flex', gap: '0.5rem', marginBottom: '0.75rem', borderBottom: '2px solid var(--border)', paddingBottom: '0.75rem' }}>
        {GROUPS.map(g => (
          <button
            key={g.id}
            onClick={() => handleGroupClick(g)}
            style={{
              padding: '0.45rem 1.1rem',
              borderRadius: '4px',
              border: 'none',
              cursor: 'pointer',
              fontWeight: 600,
              fontSize: '0.9rem',
              background: activeGroup === g.id ? 'var(--primary)' : 'var(--border)',
              color: activeGroup === g.id ? 'var(--white)' : 'var(--text-dim-2)',
              transition: 'background 0.15s',
            }}
          >
            {g.label}
          </button>
        ))}
      </div>

      {/* Sub-tabs (hidden when group has only one section) */}
      {currentGroup && currentGroup.sections.length > 1 && (
        <div className="tabs help-tabs" style={{ marginBottom: '1.5rem' }}>
          {currentGroup.sections.map((s, index) => (
            s.type === 'heading' ? (
              <div key={`${s.label}-${index}`} className="tab-heading">{s.label}</div>
            ) : (
              <button
                key={s.id}
                className={`tab ${activeSection === s.id ? 'active' : ''}`}
                onClick={() => setActiveSection(s.id)}
              >
                {s.label}
              </button>
            )
          ))}
        </div>
      )}

      <div className="card" style={{ lineHeight: '1.7' }}>
        {ContentComponent && <ContentComponent />}
      </div>
    </div>
  )
}

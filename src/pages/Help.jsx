import { useMemo, useState } from 'react'
import { MemoryRouter, useLocation, useSearchParams } from 'react-router-dom'
import { renderToStaticMarkup } from 'react-dom/server'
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
import { PortfolioBuilderHelp, PortfolioTesterHelp, GrowthIncomeFreedomHelp, RebalanceWizardHelp, ReplacementAnalyzerHelp, TradePreviewHelp, WhatIfHelp } from './help/PlanningTopics'
import { HoldingsHelp, MonthlyReportHelp, TimeMachineHelp, AskPortfolioHelp, ReinvestmentImpactHelp, CategoriesHelp, GrowthHelp, TotalReturnHelp, GainsLossesHelp, SafeWithdrawalHelp, WatchlistHelp, RetirementReadinessHelp, CashFlowCalendarHelp, CashFlowHelp, HoldingTargetsHelp } from './help/PortfolioTopics'
import { DecisionJournalHelp } from './help/PortfolioTopics'
import { SecurityResearchHelp, ETFScreenHelp, DistCompareHelp, ETFComparerHelp, EtfOverlapHelp, StockComparerHelp, StockValuationHelp } from './help/ResearchTopics'
import { GeneralScannerHelp, BuySellHelp, SingleStrategyHelp } from './help/ScreenerTopics'
import { AnnualTaxReportHelp, TaxLossHarvestHelp, BlendedYieldHelp } from './help/TaxesTopics'
import { HELP_GROUPS, TOPIC_ALIASES, listHelpTopics } from './help/helpCatalog'
import { plainTextFromHtml, searchHelpTopics } from '../utils/helpSearch'


// Keep the in-app label tied to the same package metadata electron-builder
// uses for the installer and executable. A release can no longer ship a
// correctly versioned installer while the Help page shows an older version.
const APP_VERSION = appPackage.version

const GROUPS = HELP_GROUPS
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
  'what-if': WhatIfHelp,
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

function topicBody(Component) {
  if (!Component) return ''
  try {
    return plainTextFromHtml(renderToStaticMarkup(
      <MemoryRouter>
        <Component />
      </MemoryRouter>,
    ))
  } catch {
    return ''
  }
}

let cachedHelpIndex = null
function helpSearchIndex() {
  if (cachedHelpIndex) return cachedHelpIndex
  cachedHelpIndex = listHelpTopics().map(topic => ({
    ...topic,
    text: topicBody(CONTENT_MAP[topic.id]),
  }))
  return cachedHelpIndex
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
  const [, setParams] = useSearchParams()
  const linkedGroup = GROUPS.find(group => group.sections.some(section => section.id === topic))
  const [activeGroup, setActiveGroup] = useState(linkedGroup?.id ?? 'overview')
  const [activeSection, setActiveSection] = useState(linkedGroup ? topic : 'overview')
  const [query, setQuery] = useState('')
  const searching = query.trim().length > 0
  const results = useMemo(
    () => searching ? searchHelpTopics(query, helpSearchIndex()) : [],
    [query, searching],
  )

  const firstContentSection = (group) => group.sections.find(section => section.type !== 'heading')

  const openTopic = (id) => {
    const group = GROUPS.find(item => item.sections.some(section => section.id === id))
    if (!group) return
    setActiveGroup(group.id)
    setActiveSection(id)
    setQuery('')
    setParams({ topic: id })
  }

  const handleGroupClick = (group) => {
    setQuery('')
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

      <div className="help-search">
        <input
          type="search"
          value={query}
          onChange={event => setQuery(event.target.value)}
          placeholder="Search all help topics"
          aria-label="Search all help topics"
        />
        {searching && (
          <div className="help-search-results" role="listbox" aria-label="Help search results">
            {results.length === 0 && <p>No help topics match that search.</p>}
            {results.map(result => (
              <button
                key={result.id}
                type="button"
                role="option"
                onClick={() => openTopic(result.id)}
              >
                <strong>{result.label}</strong>
                <span>{result.group}</span>
                {result.snippet && <small>{result.snippet}</small>}
              </button>
            ))}
          </div>
        )}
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

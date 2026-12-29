export const HELP_GROUPS = [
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
      { id: 'decision-journal', label: 'Investment Decision Journal' },
      { id: 'reinvestment-impact', label: 'Reinvestment Impact' },
      { id: 'categories', label: 'Categories' },
      { id: 'holding-targets', label: 'Holding Targets' },
      { id: 'growth', label: 'Performance' },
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
      { id: 'what-if', label: 'Portfolio What-If Sandbox' },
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

// Retired topic ids, kept so an older /help?topic= link still opens the page
// that replaced it instead of falling back to the Overview.
export const TOPIC_ALIASES = {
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

export function listHelpTopics() {
  const topics = []
  for (const group of HELP_GROUPS) {
    for (const section of group.sections) {
      if (section.type === 'heading' || !section.id) continue
      topics.push({
        id: section.id,
        label: section.label,
        group: group.label,
        groupId: group.id,
      })
    }
  }
  return topics
}

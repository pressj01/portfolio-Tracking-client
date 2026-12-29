// The Performance page's tabs. Each answers one question about how the
// account has done; they used to be separate pages (Growth, Total Return,
// Gains & Losses, Portfolio Time Machine, and the Attribution and Opportunity
// Cost cards at the foot of Total Return).
export const PERFORMANCE_TABS = [
  {
    id: 'dollars',
    label: 'Dollars',
    title: 'What is the account worth, and does it match the broker?',
  },
  {
    id: 'vs-market',
    label: 'Vs market',
    title: 'Did these holdings beat the benchmark?',
  },
  {
    id: 'total-return',
    label: 'Total return',
    title: 'What did each holding return once price and income are counted together?',
  },
  {
    id: 'attribution',
    label: 'Attribution',
    title: 'Why did the account’s value change over the range: deposits, income, fees or the market?',
  },
  {
    id: 'opportunity-cost',
    label: 'Opportunity cost',
    title: 'How would the same deposits and withdrawals have done in a single fund or a simple blend?',
  },
  {
    id: 'lots',
    label: 'Gains & losses',
    title: 'Where did the dollars come from after buys, sells, and a full sale plus rebuy?',
  },
  {
    id: 'time-machine',
    label: 'Time machine',
    title: 'What did the portfolio hold, earn and look like on a past date, and what changed since?',
  },
]

export const DEFAULT_PERFORMANCE_TAB = 'dollars'

// Kept from when this page was Growth, so the last tab opened is remembered.
export const PERFORMANCE_TAB_STORAGE_KEY = 'growth_workspace_tab_v1'

const PERFORMANCE_TAB_IDS = new Set(PERFORMANCE_TABS.map(tab => tab.id))

const PERFORMANCE_TAB_ALIASES = {
  'growth-2': 'dollars',
  dollar: 'dollars',
  value: 'dollars',
  market: 'vs-market',
  'vs market': 'vs-market',
  vs_market: 'vs-market',
  growth: 'vs-market',
  performance: 'vs-market',
  'total return': 'total-return',
  total_return: 'total-return',
  return: 'total-return',
  tr: 'total-return',
  'performance-attribution': 'attribution',
  opportunity: 'opportunity-cost',
  opportunity_cost: 'opportunity-cost',
  gains: 'lots',
  'gains-losses': 'lots',
  gl: 'lots',
  'time machine': 'time-machine',
  timemachine: 'time-machine',
}

export function parsePerformanceTab(value) {
  const raw = String(value || '').trim().toLowerCase()
  if (!raw) return null
  if (PERFORMANCE_TAB_IDS.has(raw)) return raw
  return Object.hasOwn(PERFORMANCE_TAB_ALIASES, raw) ? PERFORMANCE_TAB_ALIASES[raw] : null
}

export function readStoredPerformanceTab() {
  if (typeof window === 'undefined') return null
  try {
    return parsePerformanceTab(window.localStorage.getItem(PERFORMANCE_TAB_STORAGE_KEY))
  } catch {
    return null
  }
}

export function persistPerformanceTab(tab) {
  const id = parsePerformanceTab(tab)
  if (!id || typeof window === 'undefined') return id
  try {
    window.localStorage.setItem(PERFORMANCE_TAB_STORAGE_KEY, id)
  } catch {
    // best-effort
  }
  return id
}

export function resolvePerformanceTab({ searchTab, storedTab } = {}) {
  return parsePerformanceTab(searchTab) || parsePerformanceTab(storedTab) || DEFAULT_PERFORMANCE_TAB
}

/**
 * Where an address from before the Performance page now opens. `search` is the
 * old address's query string: /growth?tab=lots keeps its tab, and any other
 * parameter is carried along.
 */
export function performanceRedirect(pathname, search = '') {
  const fixedTab = {
    '/growth-2': 'dollars',
    '/total-return': 'total-return',
    '/gains-losses': 'lots',
    '/time-machine': 'time-machine',
  }[pathname]
  if (!fixedTab && pathname !== '/growth') return null
  const params = new URLSearchParams(search)
  const tab = fixedTab || parsePerformanceTab(params.get('tab'))
  if (tab) params.set('tab', tab)
  else params.delete('tab')
  const query = params.toString()
  return `/performance${query ? `?${query}` : ''}`
}

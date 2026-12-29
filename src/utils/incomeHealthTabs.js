// The Income health page's tabs. Each answers one question about whether the
// portfolio's income is safe; they used to be tabs of Distributions plus the
// Income tab of Diversification. Distributions keeps the payment records.
export const INCOME_HEALTH_TABS = [
  { id: 'quality', label: 'Income Quality', title: 'How sound is the income, weighted by what each holding pays?' },
  { id: 'sustainability', label: 'Sustainability Timeline', title: 'Month by month, did each fund’s price hold up after its payouts?' },
  { id: 'at-risk', label: 'Income at Risk', title: 'How much income would a cut scenario take away, and would it still cover spending?' },
  { id: 'concentration', label: 'Income Concentration', title: 'Where does the income come from: which holdings, issuers, strategies and sectors?' },
  { id: 'health', label: 'Distribution Health', title: 'Is each payout covered by the fund’s return, or paid out of capital?' },
  { id: 'reliability', label: 'Dividend Reliability', title: 'Has each holding paid on schedule, without cuts, over the last three years?' },
  { id: 'forecast-accuracy', label: 'Forecast Accuracy', title: 'How close did past income forecasts come to what was actually paid?' },
]

const INCOME_HEALTH_TAB_IDS = new Set(INCOME_HEALTH_TABS.map(tab => tab.id))

/** The Income health address for a tab, optionally opened on one ticker. */
export function incomeHealthPath(tab, ticker = '') {
  const params = new URLSearchParams({ tab })
  if (ticker) params.set('ticker', ticker)
  return `/income-health?${params}`
}

/**
 * Where an old /distributions?tab= link for an income-health question now
 * opens, or null when the tab is still a Distributions tab.
 */
export function incomeHealthRedirect(tab, ticker) {
  if (!INCOME_HEALTH_TAB_IDS.has(tab)) return null
  // A ticker on the old Income Quality tab opened its sustainability timeline.
  return incomeHealthPath(tab === 'quality' && ticker ? 'sustainability' : tab, ticker || '')
}

export const ruleHelp = {
  yield_min: 'Estimated yearly income divided by current market value. The minimum is a fixed floor. A 10% starting yield with a 10% buffer gives a 9% floor. A price increase alone can lower the yield.',
  cut_max: 'The drop between the last two regular payouts, adjusted for payment frequency. Special payouts are excluded. A drop from $1 to $0.90 at the same frequency is 10%. Zero means no cut.',
  coverage_min: 'Annualized total return divided by annualized distribution yield over the stated period. At the default target, 100% or more is Healthy, 80% to under 100% is Watch, 60% to under 80% Needs review, and below 60% High concern. Bands scale with a custom target. A Healthy three-year reading sets the status even after a weak year. Otherwise, and for a fund under three years old, the one-year reading counts one level lighter.',
  lag_max: 'Benchmark total return minus the holding’s total return since the journal reference date, with payouts reinvested. If the benchmark gained 12% and the holding gained 5%, the lag is 7 percentage points (pp). A negative lag means the holding led.',
  erosion: 'The one-year net asset value (NAV) assessment looks for capital erosion. It can use a market price estimate when published NAV is unavailable. A decline can warrant review even when erosion is unconfirmed. A T-bill, bond or autocallable fund is flagged only if it also fell behind its reference after the same payouts.',
}

const labels = [
  ['Estimated annual yield', 'yield_min'],
  ['Latest regular payout cut', 'cut_max'],
  ['1Y payout coverage', 'coverage_min'],
  ['3Y payout coverage', 'coverage_min'],
  ['Return lag vs', 'lag_max'],
  ['No 1Y NAV erosion', 'erosion'],
]

export function thesisHelp(text) {
  const key = labels.find(([label]) => text.startsWith(label))?.[1]
  const comparison = text.includes('≥') ? 'The reading must be at least the stated minimum. '
    : text.includes('≤') ? 'The reading must be at or below the stated maximum. ' : ''
  return comparison + (ruleHelp[key] || '')
}

export const statusHelp = {
  Healthy: 'Coverage meets the target and the other active conditions are satisfied.',
  Watch: 'Coverage is at least 80% of the target but below it.',
  'Needs review': 'Coverage is between 60% and 80% of the target, or a severe one-year shortfall, counted one level lighter because three-year coverage is below target or the fund is under three years old.',
  'High concern': 'Coverage is below 60% of the target. Review the individual periods.',
  Warning: 'There is too little history to score a coverage period.',
  Met: 'All active conditions are satisfied.',
  Broken: 'At least one condition failed. Review the individual readings to see why.',
  Review: 'The NAV assessment suggests a closer look. No condition has failed.',
  Unavailable: 'At least one check lacks enough reliable data. It cannot be counted as passing.',
  'Not held': 'The selected account has no positive share balance for this ticker.',
}

export function dependencyHelp(n) {
  return `The ${n} largest income sources are ranked by estimated annual payouts. Their combined payouts divided by all positive yearly income estimates gives this percentage. A 40% share means $40 of every $100 comes from these tickers. Duplicate tickers are combined across accounts. Calendar projections can differ.`
}

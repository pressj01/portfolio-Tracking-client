export const QUADS = ['Goldilocks', 'Inflationary boom', 'Stagflation', 'Disinflationary bust']
export const RULES = [
  { id: 'fixed', title: 'Fixed market rule', input: 'Moody’s Baa–10Y spread', unit: 'bp',
    explanation: 'A widening Baa spread signals weaker credit. The spread measures the extra yield over Treasuries.' },
  { id: 'orca', title: 'Orca market rule', input: 'HYG price return', unit: '%',
    explanation: 'Local calculation using HYG closing prices and the change in the 10-year Treasury yield.' },
  { id: 'hedged', title: 'Hedged HYG', input: 'HYG return less 0.45 × IEF', unit: '%',
    explanation: 'Cross-check using dividend-adjusted returns and an IEF hedge to reduce Treasury-rate exposure.' },
]

const dateFormat = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' })
export const formatDate = date => dateFormat.format(new Date(date))
export const quadName = quad => quad ? `Q${quad} · ${QUADS[quad - 1]}` : 'Awaiting confirmation'

export function signed(value, unit) {
  if (unit === '%' && value !== 0 && Math.abs(value) < 0.005) return value > 0 ? '+<0.01%' : '−<0.01%'
  return `${value > 0 ? '+' : ''}${value.toFixed(unit === '%' ? 2 : 0)}${unit === '%' ? '%' : ' bp'}`
}

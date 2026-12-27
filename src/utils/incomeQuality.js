import { dividendReliability, forecastEvidence, windowStart } from './dividendReliability.js'
import { fundUnderlyingReturn, thresholdForYears, rangeYears, paymentsPerYear, marketMargin, keptUpTolerance } from './fundUnderlyingReturn.js'

export const bands = ['Strong', 'Monitor', 'Elevated risk', 'High risk', 'Unscored']
export const scenarios = { Mild: [0, 5, 10, 15, 5], Moderate: [5, 10, 20, 30, 10], Severe: [10, 20, 35, 50, 20] }
const coverage = { covered: 100, watch: 55, uncovered: 0 }
const erosion = { ok: 100, warn: 50, neg: 0 }

export function grade(reliability, status, finding, flag, drip) {
  const factors = [
    ['Reliability', reliability, 45], ['Health', coverage[status], 30],
    ['NAV', erosion[finding?.tone], 15], ['DRIP opportunity', drip?.score, 10],
  ].filter(([, value]) => Number.isFinite(value))
  if (reliability == null && coverage[status] == null) return { score: null, band: 4, factors: [] }
  const weight = factors.reduce((sum, f) => sum + f[2], 0)
  const penalty = flag?.counted ? 15 : 0
  const score = Math.max(0, Math.round(factors.reduce((sum, [, v, w]) => sum + v * w, 0) / weight) - penalty)
  return { score, band: score >= 85 ? 0 : score >= 70 ? 1 : score >= 50 ? 2 : 3, factors, penalty }
}

export function qualityRows(holdings, market, health, nav, months, date, thresholdPerYear, historical = false) {
  const start = windowStart(date, 3)
  const evidence = forecastEvidence(months, start, date)
  const assessments = new Map(nav?.results?.map(r => [r.ticker, r]))
  const funds = new Map(health?.funds?.map(r => [r.ticker, r]))
  const grouped = new Map()
  for (const h of holdings) {
    if (!(h.quantity > 0) || h.one_time_distribution || !(h.estim_payment_per_year > 0)) continue
    const ticker = h.ticker.toUpperCase()
    const prior = grouped.get(ticker)
    grouped.set(ticker, { ticker, frequency: h.div_frequency,
      income: (prior?.income || 0) + Number(h.estim_payment_per_year) })
  }
  return [...grouped.values()].map(row => {
    const { ticker, frequency } = row
    const source = market.get(ticker)
    const reliability = source && dividendReliability(source, start, date, evidence.get(ticker))
    const meta = assessments.get(ticker)
    const capture = meta && fundUnderlyingReturn(meta, { divFrequency: frequency, thresholdPerYear,
      requestedStart: nav.requested_start, periodLabel: nav.period_label, rangeEnd: nav.as_of })
    const history = health?.history?.[ticker] || {}
    const status = historical ? history[date.slice(0, 7)]?.status : funds.get(ticker)?.status
    const drip = historical ? null : health?.drip?.[ticker]
    return { ...row, reliability, history, meta, capture, status, drip,
      ...grade(reliability?.score, status, meta?.finding, capture?.overDistribution, drip) }
  })
}

export function summarize(rows) {
  const amounts = bands.map(() => 0)
  let total = 0, weighted = 0, scored = 0, lost = 0
  for (const row of rows) {
    amounts[row.band] += row.income
    total += row.income
    lost += row.lost || 0
    if (row.score != null) {
      scored += row.income
      weighted += row.income * row.score
    }
  }
  return { total, amounts, scored, score: scored ? Math.round(weighted / scored) : null, lost }
}

export function stress(rows, cuts, overrides) {
  return rows.map(row => {
    const override = overrides[row.ticker]
    const cut = Math.max(0, Math.min(100, Number(override === '' || override == null ? cuts[row.band] : override)))
    return { ...row, cut, lost: row.income * cut / 100 }
  }).sort((a, b) => b.lost - a.lost || b.income - a.income)
}

export function monthlySignal(row, month, annualMargin) {
  const observed = row.history[month]
  const screen = row.meta?.price_screen
  const w = screen?.persistence?.windows?.find(x => x.end.startsWith(month))
  if (!w) return { label: observed?.status || '—', observed }
  const years = rangeYears(w.start, w.end)
  const payments = Math.max(1, Math.round((paymentsPerYear(row.frequency) || 12) * years))
  const threshold = Math.max(thresholdForYears(years, annualMargin), w.distribution_rate / payments)
  const ref = w.reference_return
  const manual = row.meta?.reference?.manual || row.meta?.underlying?.source === 'manual'
  const market = !manual && ref != null && ref < -marketMargin(years) &&
    w.cash_total_return >= ref - keptUpTolerance(years, ref)
  let label = 'No payout'
  if (w.distribution_rate > 0) {
    label = w.price_change_rate < -threshold ? (market ? 'Market' : 'Over') :
      w.qualifies ? 'Decline' : w.payouts_exceed_fund_return ? 'Watch' : 'Held'
  }
  return { label, w, threshold, observed }
}

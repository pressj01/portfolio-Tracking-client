// Distribution raises and cuts over a chosen period, built from the payout
// events the Distribution Analyzer already loads for each fund
// (`/api/portfolio-distributions/analyzer` rows: { date, amount, close,
// annualized_yield, special }, oldest first, dated by ex-date).
//
// Each regular payout is compared with the regular payout before it. Specials
// (year-end capital gains, extra payments) are skipped, so a December special
// does not make January look like a cut. A change smaller than the chosen
// threshold is treated as unchanged, because funds with variable payouts move
// a little almost every month.

export const PERIODS = [
  ['30d', '30 days'], ['90d', '90 days'], ['6m', '6 months'], ['ytd', 'Year to date'],
  ['1y', '1 year'], ['3y', '3 years'], ['custom', 'Custom'],
]

// Payments per year the backend can annualize at (daily ... annual).
const CADENCES = [252, 52, 26, 12, 4, 2, 1]
const DAY = 86400000

const iso = d => d.toISOString().slice(0, 10)
const parse = value => new Date(`${value}T00:00:00Z`)
const daysBetween = (a, b) => Math.round((parse(b) - parse(a)) / DAY)
const finite = value => value != null && value !== '' && Number.isFinite(Number(value))

/** The { start, end } ISO dates (both inclusive) a period covers, ending today. */
export function periodRange(period, today, custom = {}) {
  const end = parse(today)
  const start = new Date(end)
  switch (period) {
    case '30d': start.setUTCDate(start.getUTCDate() - 30); break
    case '90d': start.setUTCDate(start.getUTCDate() - 90); break
    case '6m': start.setUTCMonth(start.getUTCMonth() - 6); break
    case 'ytd': start.setUTCMonth(0, 1); break
    case '1y': start.setUTCFullYear(start.getUTCFullYear() - 1); break
    case '3y': start.setUTCFullYear(start.getUTCFullYear() - 3); break
    case 'custom': {
      const from = custom.start || iso(start)
      const to = custom.end || today
      return from <= to ? { start: from, end: to } : { start: to, end: from }
    }
    default: start.setUTCDate(start.getUTCDate() - 90)
  }
  return { start: iso(start), end: today }
}

/**
 * Payments per year the backend used to annualize this payout, recovered from
 * annualized_yield = amount / close × payments per year × 100. The backend
 * reads the cadence from the median of recent payout gaps, so an ex-date that
 * moves a few days (a weekly fund paying on a Friday, then a Monday) does not
 * look like a change in frequency. Null when the payout was not priced.
 */
export function paymentsPerYearOf(event) {
  if (!finite(event?.annualized_yield) || !finite(event?.close) || !finite(event?.amount)) return null
  const amount = Number(event.amount), close = Number(event.close)
  if (!(amount > 0) || !(close > 0)) return null
  const implied = Number(event.annualized_yield) * close / amount / 100
  const nearest = CADENCES.reduce((best, n) => Math.abs(Math.log(implied / n)) < Math.abs(Math.log(implied / best)) ? n : best)
  return Math.abs(implied / nearest - 1) < 0.15 ? nearest : null
}

/** Regular payouts with a usable amount, oldest first. */
export function regularPayouts(events) {
  return (events || [])
    .filter(e => e && !e.special && e.date && finite(e.amount) && Number(e.amount) > 0)
    .map(e => ({ date: String(e.date).slice(0, 10), amount: Number(e.amount), perYear: paymentsPerYearOf(e) }))
    .sort((a, b) => a.date.localeCompare(b.date))
}

/**
 * Every regular payout compared with the one before it. `cadenceChange` marks
 * a comparison across a change in payment frequency, which is neither a raise
 * nor a cut.
 */
export function payoutComparisons(events) {
  const payouts = regularPayouts(events)
  const out = []
  for (let i = 1; i < payouts.length; i += 1) {
    const current = payouts[i], previous = payouts[i - 1]
    const cadenceChange = current.perYear != null && previous.perYear != null && current.perYear !== previous.perYear
    out.push({
      date: current.date, amount: current.amount,
      previousDate: previous.date, previousAmount: previous.amount,
      change: current.amount - previous.amount,
      pct: (current.amount / previous.amount - 1) * 100,
      cadenceChange,
    })
  }
  return out
}

/** 'raised', 'cut' or 'unchanged' for a percentage change and a noise threshold. */
export function direction(pct, threshold = 0) {
  if (pct == null || !Number.isFinite(pct)) return 'unchanged'
  const floor = Math.max(0, Number(threshold) || 0)
  // A tiny epsilon keeps a float like 0.9999999 from counting as a 1% change.
  if (Math.abs(pct) < floor - 1e-9 || pct === 0) return 'unchanged'
  return pct > 0 ? 'raised' : 'cut'
}

/** Specials paid within the period, newest first. */
function specialsIn(events, start, end) {
  return (events || [])
    .filter(e => e?.special && e.date && finite(e.amount))
    .map(e => ({ date: String(e.date).slice(0, 10), amount: Number(e.amount) }))
    .filter(e => e.date >= start && e.date <= end)
    .sort((a, b) => b.date.localeCompare(a.date))
}

/**
 * How one fund's distribution changed over [start, end].
 *
 * - current: the latest regular payout on or before `end`.
 * - baseline: the payout in effect when the period began (the latest regular
 *   payout before `start`), or the first one in the period for a fund that
 *   started paying during it.
 * - net: current versus baseline, unless the fund changed how often it pays
 *   in between (then null, with `cadenceChanged`).
 * - changes: each raise or cut in the period at or above the threshold,
 *   newest first. latestChange is the first of them.
 * - incomeImpact: the net change per payment × shares × payments per year,
 *   for funds held (shares > 0) with a known payment frequency.
 */
export function summarizeFund({ ticker, events, paymentsPerYear = null, shares = null }, { start, end, threshold = 0 }) {
  const payouts = regularPayouts(events).filter(p => p.date <= end)
  const specials = specialsIn(events, start, end)
  if (!payouts.length) return { ticker, status: 'no_payouts', changes: [], specials, direction: 'unchanged', latestDirection: 'unchanged' }
  const current = payouts.at(-1)
  const before = payouts.filter(p => p.date < start)
  const baseline = before.length ? before.at(-1) : payouts.find(p => p.date >= start) || null
  const comparisons = payoutComparisons(events).filter(c => c.date >= start && c.date <= end)
  const cadenceChanged = comparisons.some(c => c.cadenceChange && baseline && c.date > baseline.date)
  const changes = comparisons
    .filter(c => !c.cadenceChange && direction(c.pct, threshold) !== 'unchanged')
    .map(c => ({ ...c, direction: direction(c.pct, threshold) }))
    .reverse()
  const hasNet = baseline && baseline.date !== current.date && !cadenceChanged
  const netChange = hasNet ? current.amount - baseline.amount : null
  const netPct = hasNet ? (current.amount / baseline.amount - 1) * 100 : null
  const held = finite(shares) && Number(shares) > 0
  const perYear = finite(paymentsPerYear) && Number(paymentsPerYear) > 0 ? Number(paymentsPerYear) : null
  return {
    ticker, status: 'ok',
    current: current.amount, currentDate: current.date,
    baseline: hasNet ? baseline.amount : null, baselineDate: hasNet ? baseline.date : null,
    netChange, netPct, cadenceChanged,
    direction: direction(netPct, threshold),
    changes, latestChange: changes[0] || null,
    latestDirection: changes[0]?.direction || 'unchanged',
    raises: changes.filter(c => c.direction === 'raised').length,
    cuts: changes.filter(c => c.direction === 'cut').length,
    specials,
    stale: daysBetween(current.date, end) > 400,
    incomeImpact: held && perYear && netChange != null ? netChange * Number(shares) * perYear : null,
  }
}

/**
 * Which way a fund moved, judged by its latest change in the period
 * ('latest') or by the net change across the period ('net'). A fund can be
 * cut 40% over the period and then raised 5% last week: 'cut' on net,
 * 'raised' on its latest change.
 */
export function fundDirection(fund, basis = 'latest') {
  return (basis === 'net' ? fund?.direction : fund?.latestDirection) || 'unchanged'
}

/** How many funds were raised, cut or unchanged on the chosen basis, and the summed annual income impact of held funds. */
export function summarizeChanges(funds, basis = 'latest') {
  const ok = funds.filter(f => f.status === 'ok')
  const impacts = ok.map(f => f.incomeImpact).filter(v => v != null)
  return {
    raised: ok.filter(f => fundDirection(f, basis) === 'raised').length,
    cut: ok.filter(f => fundDirection(f, basis) === 'cut').length,
    unchanged: ok.filter(f => fundDirection(f, basis) === 'unchanged').length,
    withData: ok.length,
    incomeImpact: impacts.length ? impacts.reduce((s, v) => s + v, 0) : null,
    impactCount: impacts.length,
  }
}

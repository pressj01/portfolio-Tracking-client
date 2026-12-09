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
    .map(e => ({ date: String(e.date).slice(0, 10), amount: Number(e.amount), perYear: paymentsPerYearOf(e), close: finite(e.close) && Number(e.close) > 0 ? Number(e.close) : null }))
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

// Annual cash per share at a payout's own frequency, when that is known.
const annualRate = p => p?.perYear != null ? p.amount * p.perYear : null

/**
 * One payout against an earlier one. Payments at the same frequency compare
 * per payment (change in $/share per payment). Across a change in frequency
 * (quarterly a year ago, monthly now) the amounts per payment mean nothing,
 * so the annual rates compare instead (change in $/share per year,
 * `annualized`). Null when the frequency changed but is not known for both.
 */
function comparePayouts(from, to, frequencyChanged) {
  if (!from || !to) return null
  if (!frequencyChanged) return { pct: (to.amount / from.amount - 1) * 100, change: to.amount - from.amount, annualized: false }
  const before = annualRate(from), after = annualRate(to)
  if (!(before > 0) || after == null) return null
  return { pct: (after / before - 1) * 100, change: after - before, annualized: true }
}

/**
 * How one fund's distribution changed over [start, end].
 *
 * - current: the latest regular payout on or before `end`.
 * - baseline: the payout in effect when the period began (the latest regular
 *   payout before `start`), or the first one in the period for a fund that
 *   started paying during it.
 * - net: current versus baseline; across a change in payment frequency it
 *   compares annual rates (`netAnnualized`, `cadenceChanged`).
 * - changes: each raise or cut in the period at or above the threshold,
 *   newest first. latestChange is the first of them.
 * - incomeImpact: the change in annual income on today's shares (the net
 *   change per payment × shares × payments per year, or the change in annual
 *   rate × shares), for held funds; incomeBefore is the annual income at the
 *   baseline payout, so incomeImpact / incomeBefore is the percent change.
 * - yearAgo / yearChange / yearPct: the current payout against the one in
 *   effect a year before it, whatever the period, annualized like net when
 *   the frequency changed; null for a fund with under a year of payouts.
 * - distRate: the current payout × its payments per year ($/share/yr).
 *   distPct: distRate ÷ price, using the latest close (`price`, dated
 *   `priceDate`) when the period runs to it, else the close before the
 *   current payout's ex-date, so a past period is not priced at today's close.
 */
export function summarizeFund({ ticker, events, paymentsPerYear = null, shares = null, price = null, priceDate = null }, { start, end, threshold = 0 }) {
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
  const net = baseline && baseline.date !== current.date ? comparePayouts(baseline, current, cadenceChanged) : null
  const held = finite(shares) && Number(shares) > 0
  const perYear = finite(paymentsPerYear) && Number(paymentsPerYear) > 0 ? Number(paymentsPerYear) : null
  const yearBack = new Date(parse(current.date))
  yearBack.setUTCFullYear(yearBack.getUTCFullYear() - 1)
  const yearAgo = payouts.filter(p => p.date <= iso(yearBack)).at(-1) || null
  const yearFrequencyChanged = yearAgo != null && yearAgo.perYear != null && current.perYear != null && yearAgo.perYear !== current.perYear
  const year = comparePayouts(yearAgo, current, yearFrequencyChanged)
  const ratePerYear = current.perYear ?? perYear
  const distRate = ratePerYear ? current.amount * ratePerYear : null
  const latestPrice = finite(price) && Number(price) > 0 && (!priceDate || end >= priceDate) ? Number(price) : null
  const distPrice = latestPrice ?? current.close
  let incomeImpact = null, incomeBefore = null
  if (held && net) {
    if (net.annualized) {
      incomeImpact = net.change * Number(shares)
      incomeBefore = annualRate(baseline) * Number(shares)
    } else if (perYear) {
      incomeImpact = net.change * Number(shares) * perYear
      incomeBefore = baseline.amount * Number(shares) * perYear
    }
  }
  return {
    ticker, status: 'ok',
    current: current.amount, currentDate: current.date,
    baseline: net ? baseline.amount : null, baselineDate: net ? baseline.date : null,
    netChange: net && !net.annualized ? net.change : null, netPct: net?.pct ?? null,
    netAnnualized: Boolean(net?.annualized), cadenceChanged,
    direction: direction(net?.pct ?? null, threshold),
    changes, latestChange: changes[0] || null,
    latestDirection: changes[0]?.direction || 'unchanged',
    raises: changes.filter(c => c.direction === 'raised').length,
    cuts: changes.filter(c => c.direction === 'cut').length,
    specials,
    stale: daysBetween(current.date, end) > 400,
    incomeImpact, incomeBefore,
    yearAgo: year ? yearAgo.amount : null, yearAgoDate: year ? yearAgo.date : null,
    yearChange: year?.change ?? null, yearPct: year?.pct ?? null,
    yearAnnualized: Boolean(year?.annualized),
    distRate, distPrice, distPriceIsLatest: latestPrice != null,
    distPct: distRate != null && distPrice > 0 ? distRate / distPrice * 100 : null,
  }
}

/**
 * Annual income your shares would earn at the payouts in effect on each date
 * in [start, end]: for every held fund, its latest regular payout on or
 * before the date × its payments per year × shares. A fund that started
 * paying during the period counts at its first payout from the start, the
 * same baseline summarizeFund uses, so the line's start-to-end change matches
 * the summed income impact instead of counting a new fund as a raise from
 * zero. A fund adds nothing more than 400 days after its last payout.
 * Returns one point at `start`, one at each payout date in the period and
 * one at `end`.
 */
export function incomeRunRate(funds, { start, end }) {
  const series = funds
    .filter(f => finite(f.shares) && Number(f.shares) > 0)
    .map(f => {
      const fallback = finite(f.paymentsPerYear) && Number(f.paymentsPerYear) > 0 ? Number(f.paymentsPerYear) : null
      const payouts = regularPayouts(f.events).filter(p => p.date <= end)
        .map(p => ({ date: p.date, rate: p.amount * (p.perYear ?? fallback ?? 0) * Number(f.shares) }))
      return { ticker: f.ticker, payouts }
    })
    .filter(f => f.payouts.length)
  const dates = [...new Set([start, ...series.flatMap(f => f.payouts.map(p => p.date)).filter(d => d > start && d <= end), end])].sort()
  return dates.map(date => {
    let income = 0
    for (const f of series) {
      const inEffect = f.payouts.filter(p => p.date <= date).at(-1) || (f.payouts[0].date >= start ? f.payouts[0] : null)
      if (inEffect && daysBetween(inEffect.date, date) <= 400) income += inEffect.rate
    }
    return { date, income }
  })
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

/** How many funds were raised, cut or unchanged on the chosen basis, and the summed annual income impact of held funds in dollars and percent. */
export function summarizeChanges(funds, basis = 'latest') {
  const ok = funds.filter(f => f.status === 'ok')
  const withImpact = ok.filter(f => f.incomeImpact != null)
  const impacts = withImpact.map(f => f.incomeImpact)
  const before = withImpact.reduce((s, f) => s + (f.incomeBefore || 0), 0)
  return {
    raised: ok.filter(f => fundDirection(f, basis) === 'raised').length,
    cut: ok.filter(f => fundDirection(f, basis) === 'cut').length,
    unchanged: ok.filter(f => fundDirection(f, basis) === 'unchanged').length,
    withData: ok.length,
    incomeImpact: impacts.length ? impacts.reduce((s, v) => s + v, 0) : null,
    impactCount: impacts.length,
    // The change as a share of what those funds paid a year at the start of the period.
    incomeImpactPct: impacts.length && before > 0 ? impacts.reduce((s, v) => s + v, 0) / before * 100 : null,
  }
}

/**
 * How a fund's payout has moved with its price: for each regular payout in
 * the `lookbackDays` before `end`, the % change in payout against the % change
 * in price (the close before each ex-date) since the payout about
 * `windowDays` earlier. A window of a few months rather than payout-to-payout
 * lets a fund that resets its rate a month or two after NAV moves show the
 * link, and smooths weekly noise. A window across a change in payment
 * frequency is left out: that is a policy change, not a price response.
 *
 * Price falls and rises are measured separately, as the average payout move
 * per unit of price move (payout % ÷ price %) over spans where the price
 * moved at least `minMove`. Each span's ratio is capped at ±`cap`, so one
 * uneven payout (a fund that pays $0.12, then $0.55, then $0.14) cannot
 * swamp the rest, while occasional real cuts still count; trimming the
 * extremes instead would throw those away. `down` 0.8
 * means a 5% price drop has come with about a 4% lower payout; `up` 0.2
 * means a 5% rise with only about 1% more. Null on a side with fewer than
 * `minPairs` spans. Specials are left out.
 */
export function payoutSensitivity(events, { end, lookbackDays = 730, windowDays = 90, minPairs = 4, minMove = 0.02, cap = 2 } = {}) {
  const from = iso(new Date(parse(end).getTime() - lookbackDays * DAY))
  const earliest = iso(new Date(parse(from).getTime() - 2 * windowDays * DAY))
  const payouts = regularPayouts(events).filter(p => p.close != null && p.date <= end && p.date >= earliest)
  const sides = { down: [], up: [] }
  for (let i = 0; i < payouts.length; i += 1) {
    const now = payouts[i]
    if (now.date < from) continue
    const cutoff = iso(new Date(parse(now.date).getTime() - windowDays * DAY))
    let j = -1
    for (let k = i - 1; k >= 0; k -= 1) if (payouts[k].date <= cutoff) { j = k; break }
    if (j < 0) continue
    const then = payouts[j]
    // A long gap (a fund that paused) is not a like-for-like window.
    if (daysBetween(then.date, now.date) > 2 * windowDays) continue
    // A switch in how often the fund pays (quarterly to monthly, say) is a
    // policy change, not a response to price: leave that window out.
    if (then.perYear !== now.perYear) continue
    const a = then.amount, b = now.amount
    const x = now.close / then.close - 1
    const y = b / a - 1
    if (!Number.isFinite(x) || !Number.isFinite(y) || Math.abs(x) < minMove) continue
    sides[x < 0 ? 'down' : 'up'].push(Math.max(-cap, Math.min(cap, y / x)))
  }
  const average = values => values.length >= minPairs ? values.reduce((s, v) => s + v, 0) / values.length : null
  return { down: average(sides.down), up: average(sides.up), downCount: sides.down.length, upCount: sides.up.length, from }
}

/**
 * Portfolio payout sensitivity: each held fund's down/up sensitivity weighted
 * by its annual income on your shares (distRate × shares). `coverage` is the
 * share of that income from funds with enough history on that side.
 */
export function portfolioSensitivity(funds) {
  const held = funds.filter(f => f.status === 'ok' && f.distRate > 0 && f.shares > 0)
  const total = held.reduce((s, f) => s + f.distRate * f.shares, 0)
  const side = key => {
    const known = held.filter(f => f.sensitivity?.[key] != null)
    const weight = known.reduce((s, f) => s + f.distRate * f.shares, 0)
    return {
      beta: weight > 0 ? known.reduce((s, f) => s + f.sensitivity[key] * f.distRate * f.shares, 0) / weight : null,
      income: weight, funds: known.length, coverage: total > 0 ? weight / total : null,
    }
  }
  return { down: side('down'), up: side('up'), totalIncome: total }
}

// TR/Und: a fund's total return ÷ its underlying's total return for the
// selected market window. The backend NAV assessment measures both on the same
// dates with distributions reinvested (`row.underlying`), using the fund's own
// documented exposure: never the NAV screen's Include (manual) benchmark, which
// can be a legacy default unrelated to the fund (QQQ for CHPY). When the
// underlying fell or rose less than 2%, a ratio flips sign or explodes, so only
// the gap in points is given. Stocks, BDCs, skipped funds, and funds younger
// than the window leave the cell blank or N/A rather than inventing a number.

function finite(value) {
  if (value == null || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) ? n : null
}

function formatDate(value) {
  const iso = String(value || '').slice(0, 10)
  const match = iso.match(/^(\d{4})-(\d{2})-(\d{2})$/)
  if (!match) return iso || null
  return `${Number(match[2])}/${Number(match[3])}/${match[1]}`
}

function signedPct(value) {
  const n = finite(value)
  if (n == null) return null
  const pctValue = n * 100
  const sign = pctValue > 0 ? '+' : ''
  return `${sign}${pctValue.toFixed(2)}%`
}

export function formatGapPoints(gap) {
  const n = finite(gap)
  if (n == null) return null
  const points = n * 100
  return `${points > 0 ? '+' : ''}${points.toFixed(1)} pts`
}

function blank(extra = {}) {
  return {
    ratio: null,
    gap: null,
    fundReturn: null,
    underlyingReturn: null,
    reference: null,
    insufficientHistory: false,
    lifetimeRange: false,
    historyStart: null,
    historyEnd: null,
    requestedStart: null,
    periodLabel: null,
    note: 'Fund total return vs its underlying is unavailable for this ticker or range.',
    ...extra,
  }
}

function windowLabel(periodLabel) {
  return periodLabel ? `the ${periodLabel} window` : 'the selected range'
}

function insufficientNote({ periodLabel, historyStart, requestedStart }) {
  const window = windowLabel(periodLabel)
  const start = formatDate(historyStart)
  const requested = formatDate(requestedStart)
  if (start && requested) {
    return `N/A — this ETF has not been around long enough for ${window}. Its history starts ${start}, after the range start ${requested}.`
  }
  if (start) {
    return `N/A — this ETF has not been around long enough for ${window}. Its history starts ${start}.`
  }
  return `N/A — this ETF has not been around long enough for ${window}.`
}

// Why this underlying, in the hover: how close a match it is, and where it came from.
function underlyingNote(und, reference) {
  const fit = String(und.fit || '').trim()
  if (und.source === 'manual') {
    return `${reference} is your Include (manual) benchmark, used because this fund has no documented underlying.`
  }
  if (und.source === 'saved') return `${reference} is the reference you saved for this fund.`
  const why = String(und.why || '').trim()
  const lead = fit ? `${reference}: ${fit.charAt(0).toLowerCase()}${fit.slice(1)}` : reference
  return why ? `${lead}. ${why}` : `${lead}.`
}

// Over-distributing: over the same window the fund paid out more than it
// earned, so its NAV (or, unverified, its market price) ended lower. Total
// return = capital change + payouts, so payouts beat total return exactly when
// capital fell. A small dip is break-even noise: the margin is a rate per year
// scaled by the range length (3 pts/yr is 1.5 points over 6M, 15 over 5Y),
// never below 1 point, so one ex-dividend drop or a price-vs-NAV gap on a short
// range does not trip it. Users can change the rate per year.
export const DEFAULT_THRESHOLD_PER_YEAR = 0.03
export const SHORT_RANGE_FLOOR = 0.01
// Inputs outside these are refused. 1 to 5 pts/yr is the accurate band: below
// it, noise gets flagged; above it, real erosion goes unflagged.
export const THRESHOLD_LIMITS = Object.freeze({ min: 0.005, max: 0.10, accurateLow: 0.01, accurateHigh: 0.05 })
const YEAR_MS = 365.25 * 24 * 3600 * 1000

export function cleanThresholdPerYear(value) {
  const n = finite(value)
  if (n == null) return DEFAULT_THRESHOLD_PER_YEAR
  return Math.min(THRESHOLD_LIMITS.max, Math.max(THRESHOLD_LIMITS.min, n))
}

// The margin, in NAV points (as a fraction), for a range of this many years.
export function thresholdForYears(years, perYear = DEFAULT_THRESHOLD_PER_YEAR) {
  const y = finite(years)
  return Math.max(SHORT_RANGE_FLOOR, cleanThresholdPerYear(perYear) * (y != null && y > 0 ? y : 1))
}

// Years between two ISO dates, or null.
export function rangeYears(start, end) {
  const ms = Date.parse(String(end || '').slice(0, 10)) - Date.parse(String(start || '').slice(0, 10))
  return Number.isFinite(ms) && ms > 0 ? ms / YEAR_MS : null
}

// The range this fund was measured over: its own dates, else the selected range.
function windowYears(meta, options) {
  const price = meta?.price_screen
  const und = meta?.underlying
  return rangeYears(price?.start || und?.start || options.requestedStart, price?.end || und?.end || options.rangeEnd)
}

function points(value) {
  return `${(value * 100).toFixed(1).replace(/\.0$/, '')}`
}

export function pointsLabel(value) {
  const n = points(value)
  return `${n} point${n === '1' ? '' : 's'}`
}
// The market test's margins grow with the square root of the range length, as
// random swings do: 1 point over a year, 0.5 over 3M, 2.2 over 5Y, never below
// a quarter point. The underlying "fell" when it lost more than this.
export const MARKET_MARGIN_PER_SQRT_YEAR = 0.01
export const MARKET_MARGIN_FLOOR = 0.0025
// A fund tracking a market that fell hard drifts further from it, so "kept up"
// also allows 5% of the market's fall (2.3 points when it fell 46%).
export const KEPT_UP_SHARE = 0.05

export function marketMargin(years) {
  const y = finite(years)
  return Math.max(MARKET_MARGIN_FLOOR, MARKET_MARGIN_PER_SQRT_YEAR * Math.sqrt(y != null && y > 0 ? y : 1))
}

export function keptUpTolerance(years, marketReturn) {
  return Math.max(marketMargin(years), KEPT_UP_SHARE * Math.abs(finite(marketReturn) ?? 0))
}

const PAYMENTS_PER_YEAR = { W: 52, 52: 52, M: 12, Q: 4, SA: 2, S: 2, A: 1 }

// Payments a year from a holding's frequency code, or null when unknown.
export function paymentsPerYear(freq) {
  return PAYMENTS_PER_YEAR[String(freq ?? '').trim().toUpperCase()] ?? null
}

// One distribution as a fraction of price: the range's payouts split over the
// payments it held. A range that starts or ends on the wrong side of an
// ex-dividend date can show a price drop this size with nothing wrong.
export function onePayment(paidOut, years, freq) {
  const perYear = paymentsPerYear(freq)
  const y = finite(years)
  const paid = finite(paidOut)
  if (!perYear || y == null || y <= 0 || paid == null || paid <= 0) return null
  return paid / Math.max(1, Math.round(y * perYear))
}

// Every Overlay Shares fund sells S&P 500 put spreads over its core holdings,
// even before its disclosed holdings show the written puts.
const PUT_WRITER_FAMILIES = [/^overlay shares\b/i]

function putSignals(meta) {
  const guidance = meta?.guidance || {}
  const label = `${guidance.screen_strategy?.label || ''} ${guidance.family || ''}`
  if (/\bputs?\b/i.test(label) && !/protective/i.test(label)) return true
  const name = String(meta?.description || '').trim()
  return PUT_WRITER_FAMILIES.some(pattern => pattern.test(name))
}

// The app marks a fund eligible for its covered-call check when it sells calls
// (TSPY, TDAQ, KYLD and others with no holdings strategy recorded).
function callSignals(meta) {
  return meta?.price_screen?.covered_call_eligible === true
}

// Which options the fund sells: 'puts', 'calls', 'both', or null for none.
// Your own answer wins, then the fund's disclosed holdings; only when neither
// says do the app's strategy label and the fund family decide.
export function optionStrategy(meta) {
  const guidance = meta?.guidance || {}
  const stated = guidance.strategy_answer || guidance.holdings_strategy
  if (stated) return ['puts', 'calls', 'both'].includes(stated) ? stated : null
  const puts = putSignals(meta)
  const calls = callSignals(meta)
  if (puts && calls) return 'both'
  return puts ? 'puts' : calls ? 'calls' : null
}

export function writesPuts(meta) {
  const strategy = optionStrategy(meta)
  return strategy === 'puts' || strategy === 'both'
}

export function writesCalls(meta) {
  const strategy = optionStrategy(meta)
  return strategy === 'calls' || strategy === 'both'
}

// Why a falling market drags a fund's NAV down, by what it sells.
const MARKET_LOSS = {
  puts: 'a put writer loses on its puts when the market falls',
  calls: 'a covered-call fund owns what it writes calls on, so its NAV falls with it; the call premium only cushions part of the drop',
  both: 'a fund that sells calls and puts loses on its holdings and its puts when the market falls',
  none: 'the fund owns what its underlying tracks, so its NAV falls with it',
}

// The same months the NAV column judges: complete calendar months in the
// range, on market prices, where the fund paid out and its price still fell.
function monthEvidence(meta) {
  const windows = meta?.price_screen?.persistence?.windows
  if (!Array.isArray(windows) || !windows.length) return null
  const fell = windows.filter(w => w?.payouts_exceed_fund_return === true).length
  return { fell, months: windows.length }
}

// What the NAV column found, and why the two can differ: it asks whether the
// fund kept less capital than its reference after both paid the same cash, in
// repeated months while the reference was flat or up; the badge asks whether
// the fund paid out more than it earned over the whole range.
function navColumnNote(meta) {
  const finding = meta?.finding
  const label = String(finding?.label || '').trim()
  if (!label) return ''
  const ref = String(meta?.reference?.selected || '').trim() || 'its reference'
  if (['neg', 'warn'].includes(finding.tone)) return ` The NAV column agrees: "${label}".`
  // NAV lag: a covered-call fund's price trailing its underlying's, which the
  // NAV column treats as capped upside, not erosion.
  if (finding.code === 'nav_lag' || /^NAV lag\b/i.test(label)) {
    return ` The NAV column says "${label}": the fund's price trailed ${ref}'s because it sells calls and pays the premium out, which that column treats as capped upside, not erosion. The badge counts any NAV fall after payouts, so it can still be red.`
  }
  return ` The NAV column says "${label}". It asks a different question, whether the fund kept less capital than ${ref} after both paid the same cash, in repeated months while ${ref} was flat or up, so the two can disagree.`
}

export function overDistribution(meta, options = {}) {
  const metrics = meta?.metrics
  const price = meta?.price_screen?.status === 'available' ? meta.price_screen : null
  // A fund younger than the window would be judged on a few weeks labelled as the full window.
  if (meta?.underlying?.shorter_history || price?.shorter_history) return null
  const navChange = finite(metrics?.capital_change_rate)
  const source = navChange != null ? metrics : price
  const capitalChange = navChange ?? finite(price?.price_change_rate)
  const totalReturn = finite(source?.cash_total_return)
  if (capitalChange == null || totalReturn == null) return null
  const paidOut = totalReturn - capitalChange
  const perYear = cleanThresholdPerYear(options.thresholdPerYear)
  const years = windowYears(meta, options)
  const scaled = thresholdForYears(years, perYear)
  // Never below one payment: an ex-dividend date at either end of the range
  // can move the price that much on its own.
  const payment = onePayment(paidOut, years, options.divFrequency)
  const threshold = payment != null && payment > scaled ? payment : scaled
  // With a single payment in the range (a quarterly payer on 3M, a monthly
  // payer on 1M) the margin is the whole payout: an ex-dividend date at one end
  // cannot be told apart from over-distributing, so only a negative total
  // return is flagged and the hover points to a longer range.
  const singlePayment = payment != null && payment === threshold && Math.abs(payment - paidOut) < 1e-12
  if (paidOut <= 0 || capitalChange >= -threshold) return null
  const basis = navChange != null ? 'NAV' : 'price'
  const estimate = navChange != null ? 'published NAV' : 'market price estimate; NAV not verified'
  const raisedToPayment = threshold !== scaled
  const atFloor = !raisedToPayment && scaled === SHORT_RANGE_FLOOR && perYear * (years || 1) < SHORT_RANGE_FLOOR
  const how = raisedToPayment
    ? `raised from ${pointsLabel(scaled)} to one payment, ${pointsLabel(threshold)}${singlePayment ? '; this range holds only that one payment, so a longer range tells you more' : ''}`
    : `${points(perYear)} pts/yr${atFloor ? ', at least 1' : ''}`
  const margin = `the margin for this range is ${pointsLabel(threshold)} (${how})`
  const facts = `paid out ${signedPct(paidOut).replace('+', '')} but total return was ${signedPct(totalReturn)}, so ${basis} fell ${signedPct(capitalChange)} over ${windowLabel(options.periodLabel)} (${estimate}); ${margin}`
  // A fund's NAV drops with a falling market whatever it pays out, so a falling
  // NAV in a falling market is market loss, not proof the payout is too high,
  // but only if the fund's own total return kept up with the market's. A fund
  // that did worse than its market lost more than the market explains.
  const und = meta?.underlying?.status === 'available' ? meta.underlying : null
  const marketReturn = finite(und?.underlying_return)
  const fundReturn = finite(und?.fund_return)
  const strategy = optionStrategy(meta)
  const fellBy = marketMargin(years)
  const slack = keptUpTolerance(years, marketReturn)
  const marketFell = marketReturn != null && marketReturn < -fellBy
  const keptUp = marketFell && fundReturn != null && fundReturn >= marketReturn - slack
  // The Include (manual) benchmark stands in only when a fund has no documented
  // underlying and can be unrelated to it, so it never excuses a fall.
  const manualRef = und?.source === 'manual'
  const marketDriven = marketFell && keptUp && !manualRef
  const market = String(und?.selected || '').trim() || 'its underlying'
  const fundTr = fundReturn == null ? null : signedPct(fundReturn)
  let why = ''
  if (marketFell && manualRef) {
    why = ` ${market} fell ${signedPct(marketReturn)}, but it is your Include (manual) benchmark, used because the fund has no documented underlying, so a falling market is not used to excuse it.`
  } else if (marketDriven) {
    why = ` ${market} fell ${signedPct(marketReturn)} too, the fund's total return of ${fundTr} kept up with it (within ${pointsLabel(slack)}), and ${MARKET_LOSS[strategy || 'none']}, so this is not counted as over-distributing.`
  } else if (marketFell && fundReturn != null) {
    why = ` ${market} fell ${signedPct(marketReturn)}, but the fund's total return was ${fundTr}, more than ${pointsLabel(slack)} worse, so the market does not explain it all.`
  } else if (marketFell) {
    why = ` ${market} fell ${signedPct(marketReturn)}, but the fund's own total return is not known, so it cannot be checked against the market.`
  } else if (marketReturn != null) {
    why = ` ${market} was ${signedPct(marketReturn)}, so the market does not explain it.`
  }
  const months = monthEvidence(meta)
  // Shown for context only. Tested as a rule (red only when the shortfall
  // shows in most months, or survives dropping the worst month), it relabelled
  // steady over-distributors: monthly price swings dwarf a few points a year of
  // over-distribution. Telling a steady shortfall from a one-off needs each
  // month compared with the reference, which is what the NAV column does.
  const monthly = months
    ? ` Month by month (market price), it paid out and its price still fell in ${months.fell} of ${months.months} complete months.`
    : ''
  const counted = !marketDriven
  const kind = marketDriven ? 'market' : 'over'
  const lead = marketDriven ? 'Fell with market' : 'Over-distributing'
  return {
    paidOut,
    totalReturn,
    capitalChange,
    basis,
    years,
    threshold,
    scaledThreshold: scaled,
    onePayment: payment,
    singlePayment,
    optionStrategy: strategy,
    putWriter: strategy === 'puts' || strategy === 'both',
    callWriter: strategy === 'calls' || strategy === 'both',
    marketFell,
    marketMargin: fellBy,
    keptUpTolerance: slack,
    keptUp,
    marketDriven,
    manualRef,
    monthsFell: months?.fell ?? null,
    months: months?.months ?? null,
    counted,
    kind,
    note: `${lead}: ${facts}.${why}${monthly}${navColumnNote(meta)}`,
  }
}

export function fundUnderlyingReturn(meta, options = {}) {
  const result = underlyingCapture(meta, options)
  const over = result.lifetimeRange || result.insufficientHistory ? null : overDistribution(meta, options)
  return { ...result, overDistribution: over, note: over ? `${over.note}\n${result.note}` : result.note }
}

function underlyingCapture(meta, options = {}) {
  if (options.lifetimeRange) {
    return blank({
      lifetimeRange: true,
      note: 'N/A — TR/Und follows market windows such as YTD, 1Y, or 5Y, not Open G/L.',
    })
  }

  const requestedStart = options.requestedStart || null
  const periodLabel = options.periodLabel || null
  const und = meta?.underlying
  if (!und) {
    return blank({ requestedStart, periodLabel })
  }

  const reference = String(und.selected || '').trim() || null
  const historyStart = und.start || null
  const historyEnd = und.end || null
  const context = { reference, historyStart, historyEnd, requestedStart, periodLabel }

  if (und.status !== 'available') {
    return blank({ ...context, note: und.reason || blank().note })
  }
  if (und.shorter_history) {
    return blank({
      ...context,
      insufficientHistory: true,
      note: insufficientNote({ periodLabel, historyStart, requestedStart }),
    })
  }

  const fundReturn = finite(und.fund_return)
  const underlyingReturn = finite(und.underlying_return)
  if (fundReturn == null || underlyingReturn == null) {
    return blank(context)
  }
  const ratio = finite(und.ratio)
  const gap = fundReturn - underlyingReturn
  const start = formatDate(historyStart)
  const end = formatDate(historyEnd)
  const dates = start && end ? ` (${start} to ${end})` : ''
  const name = reference || 'underlying'
  const measured = `Fund total return ${signedPct(fundReturn)} / ${name} ${signedPct(underlyingReturn)} over ${windowLabel(periodLabel)}${dates}, distributions reinvested.`
  const floor = (finite(und.ratio_floor) ?? 0.02) * 100
  const gapOnly = ratio == null
    ? ` ${name} ${underlyingReturn < 0 ? 'fell' : `rose less than ${floor.toFixed(0)}%`}, so a ratio would mislead; the cell shows the gap instead (${formatGapPoints(gap)}).`
    : ''

  return {
    ratio,
    gap,
    fundReturn,
    underlyingReturn,
    reference,
    insufficientHistory: false,
    lifetimeRange: false,
    historyStart,
    historyEnd,
    requestedStart,
    periodLabel,
    note: `${measured}${gapOnly} ${underlyingNote(und, name)}`,
  }
}

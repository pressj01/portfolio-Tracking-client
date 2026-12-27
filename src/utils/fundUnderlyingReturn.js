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
// The market counts as flat within 1 point; below that it fell.
const MARKET_FELL = -0.01
// An option writer is excused in a falling market only if its total return
// (distributions reinvested) was no more than 1 point worse than the market's.
export const KEPT_UP_TOLERANCE = 0.01

// Every Overlay Shares fund sells S&P 500 put spreads over its core holdings,
// even before its disclosed holdings show the written puts.
const PUT_WRITER_FAMILIES = [/^overlay shares\b/i]
// Put writers whose holdings and name do not show it yet.
const KNOWN_PUT_WRITERS = new Set(['ISEM'])

function putSignals(meta) {
  const guidance = meta?.guidance || {}
  const label = `${guidance.screen_strategy?.label || ''} ${guidance.family || ''}`
  if (/\bputs?\b/i.test(label) && !/protective/i.test(label)) return true
  const name = String(meta?.description || '').trim()
  if (PUT_WRITER_FAMILIES.some(pattern => pattern.test(name))) return true
  return KNOWN_PUT_WRITERS.has(String(meta?.ticker || '').toUpperCase())
}

// The app marks a fund eligible for its covered-call check when it sells calls
// (TSPY, TDAQ, KYLD and others with no holdings strategy recorded).
function callSignals(meta) {
  return meta?.price_screen?.covered_call_eligible === true
}

// Which options the fund sells: 'puts', 'calls', 'both', or null for none.
// Your own answer wins, then the fund's disclosed holdings; only when neither
// says do the app's strategy label, the fund family and known tickers decide.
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

// Why a falling market drags an option writer's NAV down, by what it sells.
const MARKET_LOSS = {
  puts: 'a put writer loses on its puts when the market falls',
  calls: 'a covered-call fund owns what it writes calls on, so its NAV falls with it; the call premium only cushions part of the drop',
  both: 'a fund that sells calls and puts loses on its holdings and its puts when the market falls',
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
  const threshold = thresholdForYears(years, perYear)
  if (paidOut <= 0 || capitalChange >= -threshold) return null
  const basis = navChange != null ? 'NAV' : 'price'
  const estimate = navChange != null ? 'published NAV' : 'market price estimate; NAV not verified'
  const margin = `the margin for this range is ${pointsLabel(threshold)} (${points(perYear)} pts/yr${threshold === SHORT_RANGE_FLOOR && perYear * (years || 1) < SHORT_RANGE_FLOOR ? ', at least 1' : ''})`
  const facts = `paid out ${signedPct(paidOut).replace('+', '')} but total return was ${signedPct(totalReturn)}, so ${basis} fell ${signedPct(capitalChange)} over ${windowLabel(options.periodLabel)} (${estimate}); ${margin}`
  // An option writer's NAV drops with a falling market whatever it pays out, so
  // a falling NAV in a falling market is market loss, not proof the payout is
  // too high, but only if the fund's own total return kept up with the market's.
  // A fund that did worse than its market lost more than the market explains.
  const und = meta?.underlying?.status === 'available' ? meta.underlying : null
  const marketReturn = finite(und?.underlying_return)
  const fundReturn = finite(und?.fund_return)
  const strategy = optionStrategy(meta)
  const marketFell = strategy != null && marketReturn != null && marketReturn < MARKET_FELL
  const keptUp = marketFell && fundReturn != null && fundReturn >= marketReturn - KEPT_UP_TOLERANCE
  const marketDriven = marketFell && keptUp
  const market = String(und?.selected || '').trim() || 'its underlying'
  const fundTr = fundReturn == null ? null : signedPct(fundReturn)
  let why = ''
  if (marketDriven) {
    why = ` ${market} fell ${signedPct(marketReturn)} too, the fund's total return of ${fundTr} kept up with it, and ${MARKET_LOSS[strategy]}, so this is not counted as over-distributing.`
  } else if (marketFell && fundReturn != null) {
    why = ` ${market} fell ${signedPct(marketReturn)}, but the fund's total return was ${fundTr}, more than ${pointsLabel(KEPT_UP_TOLERANCE)} worse, so the market does not explain it all.`
  } else if (marketFell) {
    why = ` ${market} fell ${signedPct(marketReturn)}, but the fund's own total return is not known, so it cannot be checked against the market.`
  } else if (strategy && marketReturn != null) {
    why = ` ${market} was ${signedPct(marketReturn)}, so the market does not explain it.`
  }
  return {
    paidOut,
    totalReturn,
    capitalChange,
    basis,
    years,
    threshold,
    optionStrategy: strategy,
    putWriter: strategy === 'puts' || strategy === 'both',
    callWriter: strategy === 'calls' || strategy === 'both',
    marketFell,
    keptUp,
    marketDriven,
    note: marketDriven ? `Fell with market: ${facts}.${why}` : `Over-distributing: ${facts}.${why}`,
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

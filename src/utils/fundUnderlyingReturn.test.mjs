import assert from 'node:assert/strict'
import test from 'node:test'
import {
  cleanThresholdPerYear, formatGapPoints, fundUnderlyingReturn, optionStrategy, rangeYears, thresholdForYears,
  writesCalls, writesPuts,
} from './fundUnderlyingReturn.js'

function row(underlying, extra = {}) {
  return {
    reference: { selected: 'QQQ' },
    underlying: {
      status: 'available',
      selected: 'SOXX',
      source: 'documented',
      fit: 'Sector / style proxy',
      why: 'Semiconductor-sector context.',
      start: '2025-10-27',
      end: '2026-10-27',
      shorter_history: false,
      ratio_floor: 0.02,
      ...underlying,
    },
    ...extra,
  }
}

test('reads the backend underlying, not the NAV screen reference', () => {
  // CHPY with an Include (manual) QQQ benchmark: the NAV screen uses QQQ, TR/Und must not.
  const result = fundUnderlyingReturn(row({ fund_return: 0.486, underlying_return: 0.686, ratio: 0.486 / 0.686 }),
    { periodLabel: '1Y', requestedStart: '2025-10-27' })

  assert.equal(result.reference, 'SOXX')
  assert.equal(result.ratio, 0.486 / 0.686)
  assert.ok(Math.abs(result.gap - (0.486 - 0.686)) < 1e-12)
  assert.match(result.note, /SOXX \+68\.60%/)
  assert.match(result.note, /1Y/)
  assert.match(result.note, /reinvested/)
  assert.match(result.note, /sector \/ style proxy/)
})

test('a falling or flat underlying gives the gap, not a backwards ratio', () => {
  const result = fundUnderlyingReturn(row({
    selected: 'BIZD', fund_return: 0.005, underlying_return: -0.063, ratio: null,
  }))
  assert.equal(result.ratio, null)
  assert.ok(Math.abs(result.gap - 0.068) < 1e-12)
  assert.match(result.note, /BIZD fell/)
  assert.match(result.note, /\+6\.8 pts/)

  const flat = fundUnderlyingReturn(row({ selected: 'HYG', fund_return: -0.115, underlying_return: 0.013, ratio: null }))
  assert.equal(flat.ratio, null)
  assert.match(flat.note, /HYG rose less than 2%/)
  assert.match(flat.note, /-12\.8 pts/)
})

test('formats the gap in points', () => {
  assert.equal(formatGapPoints(0.068), '+6.8 pts')
  assert.equal(formatGapPoints(-0.2), '-20.0 pts')
  assert.equal(formatGapPoints(null), null)
})

test('a manual benchmark used as a last resort says so', () => {
  const result = fundUnderlyingReturn(row({
    selected: 'XLE', source: 'manual', fit: 'Your Include (manual) benchmark', why: null,
    fund_return: 0.1, underlying_return: 0.2, ratio: 0.5,
  }))
  assert.match(result.note, /XLE is your Include \(manual\) benchmark/)
})

test('a stock, company, or unavailable underlying stays blank with its reason', () => {
  assert.equal(fundUnderlyingReturn(null).ratio, null)
  const company = fundUnderlyingReturn({
    underlying: { status: 'not_applicable', selected: null, legs: [], reason: 'No underlying: this is a company, not a fund that tracks one.' },
  })
  assert.equal(company.ratio, null)
  assert.equal(company.gap, null)
  assert.match(company.note, /company/)

  const crypto = fundUnderlyingReturn(row({ status: 'unavailable', reason: 'Crypto trades around the clock.' }))
  assert.equal(crypto.ratio, null)
  assert.equal(crypto.gap, null)
  assert.match(crypto.note, /Crypto/)
})

test('a fund younger than the selected window is N/A with a rollover note', () => {
  const result = fundUnderlyingReturn(row({
    fund_return: 0.22, underlying_return: 0.30, ratio: 0.22 / 0.30,
    shorter_history: true, start: '2025-03-15', end: '2026-10-27',
  }), { periodLabel: '5Y', requestedStart: '2021-10-27' })

  assert.equal(result.ratio, null)
  assert.equal(result.gap, null)
  assert.equal(result.insufficientHistory, true)
  assert.match(result.note, /N\/A/)
  assert.match(result.note, /5Y/)
  assert.match(result.note, /3\/15\/2025/)
  assert.match(result.note, /10\/27\/2021/)
})

test('Open G/L is N/A because it is not a market window', () => {
  const result = fundUnderlyingReturn(row({ fund_return: 0.12, underlying_return: 0.16, ratio: 0.75 }),
    { lifetimeRange: true })

  assert.equal(result.ratio, null)
  assert.equal(result.lifetimeRange, true)
  assert.match(result.note, /Open G\/L/)
})

test('flags over-distribution when payouts beat total return and NAV fell', () => {
  const result = fundUnderlyingReturn(row(
    { fund_return: 0.3, underlying_return: 0.4, ratio: 0.75 },
    { metrics: { capital_change_rate: -0.12, cash_total_return: 0.18 } },
  ), { periodLabel: '1Y' })
  assert.ok(result.overDistribution)
  assert.equal(result.overDistribution.basis, 'NAV')
  assert.ok(Math.abs(result.overDistribution.paidOut - 0.30) < 1e-12)
  assert.match(result.note, /Over-distributing: paid out 30\.00% but total return was \+18\.00%, so NAV fell -12\.00% over the 1Y window/)
})

test('falls back to the market price screen when NAV is not verified', () => {
  const result = fundUnderlyingReturn(row(
    { fund_return: 0.1, underlying_return: 0.2, ratio: 0.5 },
    { price_screen: { status: 'available', price_change_rate: -0.05, cash_total_return: 0.08 } },
  ))
  assert.equal(result.overDistribution.basis, 'price')
  assert.match(result.note, /market price estimate/)
})

test('no flag when NAV held up, dipped within a point, or nothing was paid', () => {
  const held = fundUnderlyingReturn(row({ fund_return: 0.2, underlying_return: 0.2, ratio: 1 },
    { metrics: { capital_change_rate: 0.03, cash_total_return: 0.15 } }))
  assert.equal(held.overDistribution, null)
  const noise = fundUnderlyingReturn(row({ fund_return: 0.2, underlying_return: 0.2, ratio: 1 },
    { metrics: { capital_change_rate: -0.005, cash_total_return: 0.10 } }))
  assert.equal(noise.overDistribution, null)
  const noPayout = fundUnderlyingReturn(row({ fund_return: -0.1, underlying_return: 0.2, ratio: null },
    { metrics: { capital_change_rate: -0.1, cash_total_return: -0.1 } }))
  assert.equal(noPayout.overDistribution, null)
  const lifetime = fundUnderlyingReturn(row({}, { metrics: { capital_change_rate: -0.2, cash_total_return: 0.05 } }),
    { lifetimeRange: true })
  assert.equal(lifetime.overDistribution, null)
})

test('no flag for a fund younger than the window (OVQ: two months shown as 1Y)', () => {
  const young = fundUnderlyingReturn(row(
    { fund_return: -0.04, underlying_return: -0.03, ratio: null, shorter_history: true, start: '2026-10-23' },
    { price_screen: { status: 'available', price_change_rate: -0.0519, cash_total_return: -0.0428 } },
  ), { periodLabel: '1 Year', requestedStart: '2025-12-24' })
  assert.equal(young.insufficientHistory, true)
  assert.equal(young.overDistribution, null)
  assert.doesNotMatch(young.note, /Over-distributing/)
})

test('a dip within 3 points is break-even, not over-distributing', () => {
  const result = fundUnderlyingReturn(row({ fund_return: 0.08, underlying_return: 0.08, ratio: 1 },
    { metrics: { capital_change_rate: -0.025, cash_total_return: 0.08 } }))
  assert.equal(result.overDistribution, null)
})

test('recognises put writers from your answer, holdings, strategy label, family, or ticker', () => {
  assert.equal(writesPuts({ guidance: { holdings_strategy: 'puts' } }), true)
  assert.equal(writesPuts({ guidance: { holdings_strategy: 'both' } }), true)
  assert.equal(writesPuts({ guidance: { holdings_strategy: 'calls' } }), false)
  assert.equal(writesPuts({ guidance: { screen_strategy: { label: 'Treasury bills + SPX put-spread overlay' } } }), true)
  assert.equal(writesPuts({ guidance: { family: 'Equity with put-spread overlay' } }), true)
  assert.equal(writesPuts({ guidance: { screen_strategy: { label: 'Protective puts' } } }), false)
  assert.equal(writesPuts({ description: 'OVERLAY SHARES NASDAQ 100 INCOME ETF', guidance: { screen_strategy: { label: 'Equity fund (inferred)' } } }), true)
  assert.equal(writesPuts({ ticker: 'ISEM', guidance: { screen_strategy: { label: 'Option-income strategy (inferred)' } } }), true)
  // Your answer beats the family rule.
  assert.equal(writesPuts({ description: 'OVERLAY SHARES X ETF', guidance: { strategy_answer: 'none' } }), false)
  assert.equal(writesPuts({ description: 'SOME EQUITY ETF', guidance: {} }), false)
})

const fellNav = { metrics: { capital_change_rate: -0.09, cash_total_return: -0.01 } }

test('a put writer whose NAV fell with a falling market is marked market-driven', () => {
  const result = fundUnderlyingReturn(row(
    { selected: 'SPY', fund_return: -0.01, underlying_return: -0.12, ratio: null },
    { ...fellNav, description: 'OVERLAY SHARES LARGE CAPEQUITY ETF' },
  ), { periodLabel: '3 Month' })
  assert.equal(result.overDistribution.putWriter, true)
  assert.equal(result.overDistribution.marketDriven, true)
  assert.match(result.note, /^Fell with market: .*SPY fell -12\.00% too/)
})

test('a put writer whose NAV fell while the market rose stays over-distributing', () => {
  const result = fundUnderlyingReturn(row(
    { selected: 'SPY', fund_return: 0.06, underlying_return: 0.084, ratio: 0.7 },
    { metrics: { capital_change_rate: -0.04, cash_total_return: 0.06 }, guidance: { holdings_strategy: 'puts' } },
  ))
  assert.equal(result.overDistribution.marketDriven, false)
  assert.match(result.note, /^Over-distributing: .*SPY was \+8\.40%, so the market does not explain it/)
})

test('a fund that sells no options is not excused by a falling market', () => {
  for (const guidance of [{ strategy_answer: 'none' }, { screen_strategy: { label: 'Dividend/growth equity' } }]) {
    const result = fundUnderlyingReturn(row(
      { selected: 'SPY', fund_return: -0.01, underlying_return: -0.12, ratio: null },
      { ...fellNav, guidance, price_screen: { status: 'available', covered_call_eligible: false } },
    ))
    assert.equal(result.overDistribution.optionStrategy, null)
    assert.equal(result.overDistribution.marketDriven, false)
    assert.match(result.note, /^Over-distributing/)
  }
})

test('a covered-call fund whose NAV fell with a falling market is marked market-driven', () => {
  const fromHoldings = fundUnderlyingReturn(row(
    { selected: 'QQQ', fund_return: -0.01, underlying_return: -0.12, ratio: null },
    { ...fellNav, guidance: { holdings_strategy: 'calls' } },
  ))
  assert.equal(fromHoldings.overDistribution.callWriter, true)
  assert.equal(fromHoldings.overDistribution.marketDriven, true)
  assert.match(fromHoldings.note, /^Fell with market: .*QQQ fell -12\.00% too, the fund's total return of -1\.00% kept up with it, and a covered-call fund owns what it writes calls on/)

  // TSPY-style: no holdings strategy, but the app's covered-call check applies.
  const fromCheck = fundUnderlyingReturn(row(
    { selected: 'SPY', fund_return: -0.01, underlying_return: -0.08, ratio: null },
    { ...fellNav, guidance: { screen_strategy: { label: 'S&P 500 exposure + daily option income' } }, price_screen: { status: 'available', covered_call_eligible: true } },
  ))
  assert.equal(fromCheck.overDistribution.optionStrategy, 'calls')
  assert.equal(fromCheck.overDistribution.marketDriven, true)
})

test('a covered-call fund that lost NAV while the market rose stays over-distributing', () => {
  const result = fundUnderlyingReturn(row(
    { selected: 'SPY', fund_return: 0.05, underlying_return: 0.084, ratio: 0.6 },
    { metrics: { capital_change_rate: -0.05, cash_total_return: 0.05 }, guidance: { holdings_strategy: 'calls' } },
  ))
  assert.equal(result.overDistribution.marketDriven, false)
  assert.match(result.note, /^Over-distributing: .*SPY was \+8\.40%, so the market does not explain it/)
})

test('sells calls and puts: holdings say both, or a put label plus the covered-call check', () => {
  assert.equal(optionStrategy({ guidance: { holdings_strategy: 'both' } }), 'both')
  assert.equal(optionStrategy({
    guidance: { screen_strategy: { label: 'Nasdaq Composite equity + blended call/put strategies' } },
    price_screen: { covered_call_eligible: true },
  }), 'both')
  assert.equal(writesCalls({ guidance: { holdings_strategy: 'puts' } }), false)
  // Your answer beats the covered-call check.
  assert.equal(optionStrategy({ guidance: { strategy_answer: 'none' }, price_screen: { covered_call_eligible: true } }), null)
  const both = fundUnderlyingReturn(row(
    { selected: 'SLV', fund_return: -0.01, underlying_return: -0.2, ratio: null },
    { ...fellNav, guidance: { holdings_strategy: 'both' } },
  ))
  assert.match(both.note, /loses on its holdings and its puts/)
})

const dip = (capital, dates) => row(
  { fund_return: 0.05, underlying_return: 0.05, ratio: 1, ...dates },
  { metrics: { capital_change_rate: capital, cash_total_return: 0.05 } },
)

test('the margin scales with the range length, never below 1 point', () => {
  assert.ok(Math.abs(thresholdForYears(1) - 0.03) < 1e-12)
  assert.ok(Math.abs(thresholdForYears(0.5) - 0.015) < 1e-12)
  assert.ok(Math.abs(thresholdForYears(5) - 0.15) < 1e-12)
  assert.equal(thresholdForYears(1 / 12), 0.01)
  assert.ok(Math.abs(thresholdForYears(2, 0.02) - 0.04) < 1e-12)

  const sixMonths = { start: '2026-04-27', end: '2026-10-27' }
  const oneYear = { start: '2025-10-27', end: '2026-10-27' }
  const oneMonth = { start: '2026-09-27', end: '2026-10-27' }
  assert.ok(fundUnderlyingReturn(dip(-0.02, sixMonths)).overDistribution, '-2% beats 1.5 points on 6M')
  assert.equal(fundUnderlyingReturn(dip(-0.02, oneYear)).overDistribution, null, '-2% is within 3 points on 1Y')
  assert.equal(fundUnderlyingReturn(dip(-0.008, oneMonth)).overDistribution, null, '1M keeps the 1-point floor')
  assert.ok(fundUnderlyingReturn(dip(-0.012, oneMonth)).overDistribution)
  assert.match(fundUnderlyingReturn(dip(-0.02, sixMonths)).note, /margin for this range is 1\.5 points \(3 pts\/yr\)/)
  assert.match(fundUnderlyingReturn(dip(-0.012, oneMonth)).note, /margin for this range is 1 point \(3 pts\/yr, at least 1\)/)
})

test('a custom rate per year moves the margin', () => {
  const oneYear = { start: '2025-10-27', end: '2026-10-27' }
  assert.ok(fundUnderlyingReturn(dip(-0.02, oneYear), { thresholdPerYear: 0.015 }).overDistribution)
  assert.equal(fundUnderlyingReturn(dip(-0.04, oneYear), { thresholdPerYear: 0.05 }).overDistribution, null)
})

test('rate per year is clamped to its limits and defaults to 3', () => {
  assert.equal(cleanThresholdPerYear(undefined), 0.03)
  assert.equal(cleanThresholdPerYear('abc'), 0.03)
  assert.equal(cleanThresholdPerYear(0.5), 0.10)
  assert.equal(cleanThresholdPerYear(0), 0.005)
  assert.equal(cleanThresholdPerYear('0.02'), 0.02)
})

test('falls back to the selected range dates when the fund has none', () => {
  assert.ok(Math.abs(rangeYears('2025-12-24', '2026-12-24') - 1) < 0.01)
  assert.equal(rangeYears(null, '2026-12-24'), null)
  const result = fundUnderlyingReturn(row(
    { fund_return: 0.05, underlying_return: 0.05, ratio: 1, start: null, end: null },
    { metrics: { capital_change_rate: -0.02, cash_total_return: 0.05 } },
  ), { requestedStart: '2026-06-27', rangeEnd: '2026-12-27' })
  assert.ok(result.overDistribution, 'six months from the range dates: 1.5-point margin')
})

test('an option writer that did worse than its falling market stays over-distributing', () => {
  const lagged = fundUnderlyingReturn(row(
    { selected: 'SPY', fund_return: -0.18, underlying_return: -0.12, ratio: null },
    { metrics: { capital_change_rate: -0.28, cash_total_return: -0.18 }, guidance: { holdings_strategy: 'calls' } },
  ))
  assert.equal(lagged.overDistribution.marketFell, true)
  assert.equal(lagged.overDistribution.keptUp, false)
  assert.equal(lagged.overDistribution.marketDriven, false)
  assert.match(lagged.note, /^Over-distributing: .*SPY fell -12\.00%, but the fund's total return was -18\.00%, more than 1 point worse, so the market does not explain it all/)
})

test('keeping up allows 1 point of slack below the market', () => {
  const close = fundUnderlyingReturn(row(
    { selected: 'SPY', fund_return: -0.125, underlying_return: -0.12, ratio: null },
    { metrics: { capital_change_rate: -0.2, cash_total_return: -0.125 }, guidance: { holdings_strategy: 'puts' } },
  ))
  assert.equal(close.overDistribution.marketDriven, true)
  const behind = fundUnderlyingReturn(row(
    { selected: 'SPY', fund_return: -0.135, underlying_return: -0.12, ratio: null },
    { metrics: { capital_change_rate: -0.2, cash_total_return: -0.135 }, guidance: { holdings_strategy: 'puts' } },
  ))
  assert.equal(behind.overDistribution.marketDriven, false)
})

test('with no fund total return to compare, a falling market does not excuse it', () => {
  const result = fundUnderlyingReturn(row(
    { selected: 'SPY', fund_return: null, underlying_return: -0.12, ratio: null },
    { ...fellNav, guidance: { holdings_strategy: 'calls' } },
  ))
  assert.equal(result.overDistribution.marketDriven, false)
  assert.match(result.note, /fund's own total return is not known/)
})

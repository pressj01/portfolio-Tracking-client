// The Dashboard's income estimate from the Month calendar's next twelve months
// (/api/div-calendar/forward-income), split by each holding's DRIP setting.
//
// The calendar prices each payment off the latest declared distribution on its
// own pay dates, so its total follows a payout cut the trailing-year rate / 12
// still carries. The reinvested split reuses the per-holding share the
// holdings rows already apply to their own run-rate, so the three Mo$ cards
// keep adding up to the monthly figure.

import { planningAnnualIncome, planningIncomeByTicker } from './planningIncome.js'

function reinvestedShares(holdings) {
  const byTicker = {}
  for (const holding of holdings || []) {
    const ticker = String(holding?.ticker || '').trim().toUpperCase()
    if (!ticker) continue
    const entry = byTicker[ticker] || (byTicker[ticker] = { reinvested: 0, notReinvested: 0, drip: false })
    entry.reinvested += Number(holding.monthly_income_reinvested) || 0
    entry.notReinvested += Number(holding.monthly_income_not_reinvested) || 0
    if (String(holding.reinvest || '').toUpperCase() === 'Y') entry.drip = true
  }
  const shares = {}
  for (const [ticker, entry] of Object.entries(byTicker)) {
    const total = entry.reinvested + entry.notReinvested
    shares[ticker] = total > 0 ? entry.reinvested / total : (entry.drip ? 1 : 0)
  }
  return shares
}

export function forwardIncomeTotals(forward, holdings) {
  // Planning income (utils/planningIncome.js): the calendar's figures plus the
  // stored estimate for any fund it can't project, as every income screen uses.
  const annual = planningAnnualIncome(forward)
  if (!forward || annual == null) return null
  const shares = reinvestedShares(holdings)
  let reinvestedAnnual = 0
  for (const [ticker, amount] of Object.entries(planningIncomeByTicker(forward) || {})) {
    reinvestedAnnual += (Number(amount) || 0) * (shares[String(ticker).toUpperCase()] || 0)
  }
  const monthlyIncome = annual / 12
  const monthlyReinvested = reinvestedAnnual / 12
  return {
    annualIncome: annual,
    monthlyIncome,
    monthlyReinvested,
    monthlyNotReinvested: monthlyIncome - monthlyReinvested,
    reinvestPct: monthlyIncome ? monthlyReinvested / monthlyIncome : 0,
    startDate: forward.start_date || null,
    endDate: forward.end_date || null,
  }
}

// The Dashboard's "<Month> Income" cards: the Dividend Calendar's whole current
// month, cash already recorded plus every payment still scheduled. Recorded
// cash keeps the reinvested share actually matched to [DRIP] purchases when
// the caller has one (`recordedReinvestFraction`); everything else is split by
// each holding's own DRIP share, like the Mo$ cards.
export function currentMonthCalendarTotals(forward, holdings, { recordedReinvestFraction = null } = {}) {
  const month = forward?.current_month
  const income = Number(month?.income)
  if (!month || !Number.isFinite(income)) return null
  const shares = reinvestedShares(holdings)
  const tickerRecorded = month.ticker_recorded_income || {}
  const recorded = Math.min(income, Math.max(0, Number(month.recorded_income) || 0))
  const actualFraction = Number(recordedReinvestFraction)
  const useActual = recordedReinvestFraction != null && Number.isFinite(actualFraction)

  let reinvested = useActual ? recorded * Math.min(1, Math.max(0, actualFraction)) : 0
  for (const [ticker, amount] of Object.entries(month.ticker_income || {})) {
    const share = shares[String(ticker).toUpperCase()] || 0
    const tickerIncome = Number(amount) || 0
    const tickerRecordedIncome = Math.min(tickerIncome, Math.max(0, Number(tickerRecorded[ticker]) || 0))
    const counted = useActual ? tickerIncome - tickerRecordedIncome : tickerIncome
    reinvested += counted * share
  }
  reinvested = Math.min(income, Math.max(0, reinvested))
  return {
    month: month.month || null,
    income,
    recorded,
    scheduled: income - recorded,
    reinvested,
    notReinvested: income - reinvested,
    reinvestPct: income ? reinvested / income : null,
    paymentCount: Number(month.payment_count) || 0,
  }
}

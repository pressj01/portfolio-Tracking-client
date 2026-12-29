// Planning income: the annual income every income screen uses.
//
// It is the Dividend Calendar's next twelve months per fund (each fund's latest
// declared payout on its own pay dates), from /api/div-calendar/forward-income
// (planning_ticker_income). A fund the calendar projects no payment for keeps
// its stored estimate. Backtested on the owner's funds over 2026, the calendar
// rule missed what was paid by 8.8% on average against 10.3% for the stored
// estimate, closer for 39 of 58 funds (80% of the income). The stored estimate
// (a trailing-year rate that follows a large payout change) stays on each row as
// trailing_estim_payment_per_year, which the Holdings screen shows.

export function planningIncomeByTicker(forward) {
  return forward?.planning_ticker_income || forward?.ticker_income || null
}

export function planningAnnualIncome(forward) {
  const value = Number(forward?.planning_annual_income ?? forward?.annual_income)
  return Number.isFinite(value) ? value : null
}

// Holdings rows with estim_payment_per_year (and approx_monthly_income) set to
// planning income, split across a fund's account rows by shares held. Returns
// the rows unchanged when the calendar's figures are not available.
export function withPlanningIncome(holdings, forward) {
  const byTicker = planningIncomeByTicker(forward)
  if (!byTicker || !Array.isArray(holdings)) return holdings
  const key = row => String(row?.ticker || '').trim().toUpperCase()
  const shares = row => Math.max(0, Number(row?.quantity) || 0)
  const totals = new Map()
  for (const row of holdings) totals.set(key(row), (totals.get(key(row)) || 0) + shares(row))
  return holdings.map(row => {
    const ticker = key(row)
    if (!Object.prototype.hasOwnProperty.call(byTicker, ticker)) return row
    const total = totals.get(ticker)
    const annual = total ? Number(byTicker[ticker]) * shares(row) / total : 0
    return {
      ...row,
      trailing_estim_payment_per_year: row.estim_payment_per_year,
      estim_payment_per_year: annual,
      approx_monthly_income: annual / 12,
    }
  })
}

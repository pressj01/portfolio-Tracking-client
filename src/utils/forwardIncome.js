// The Dashboard's income estimate from the Month calendar's next twelve months
// (/api/div-calendar/forward-income), split by each holding's DRIP setting.
//
// The calendar prices each payment off the latest declared distribution on its
// own pay dates, so its total follows a payout cut the trailing-year rate / 12
// still carries. The reinvested split reuses the per-holding share the
// holdings rows already apply to their own run-rate, so the three Mo$ cards
// keep adding up to the monthly figure.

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
  const annual = Number(forward?.annual_income)
  if (!forward || !Number.isFinite(annual)) return null
  const shares = reinvestedShares(holdings)
  let reinvestedAnnual = 0
  for (const [ticker, amount] of Object.entries(forward.ticker_income || {})) {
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

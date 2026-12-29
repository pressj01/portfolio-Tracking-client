export function shiftMonth(key, offset) {
  const day = new Date(key + '-01T00:00:00Z')
  day.setUTCMonth(day.getUTCMonth() + offset)
  return day.toISOString().slice(0, 7)
}

export function calendarMonth(date) {
  return date.getFullYear() + '-' + String(date.getMonth() + 1).padStart(2, '0')
}

export function incomeCoverage(row) {
  if (!(row.expenses > 0) || row.income.received == null) return null
  return 100 * row.income.received / row.expenses
}

// Sum of the monthly impact of every payout rate change, in cents so the
// total matches the rows it adds up.
export function payoutImpactTotal(payouts) {
  const cents = (payouts || []).reduce((sum, event) => sum + Math.round((Number(event.impact) || 0) * 100), 0)
  return cents / 100
}

export function changes(rows, receipts) {
  const movers = []
  const payouts = []
  let projected = 0
  let opening = 0
  let tracked = 0
  for (const row of rows) {
    if (Number.isFinite(row.price_gain)) {
      const income = receipts[row.ticker] || 0
      movers.push({ ticker: row.ticker, gain: row.price_gain + income, price: row.price_gain, income })
    }
    if (row.status !== 'ok') continue
    tracked++
    projected += row.end_income
    opening += row.start_income
    for (const event of row.events || []) {
      if (event.kind === 'cuts' || event.kind === 'raises') {
        // A rate move that rounds to $0.00 is noise, and signed money would
        // otherwise print it as -$0.00.
        if (Math.round((Number(event.impact) || 0) * 100) === 0) continue
        payouts.push({ ticker: row.ticker, day: event.date, kind: event.kind, impact: event.impact,
          percent: event.before > 0 ? (event.after / event.before - 1) * 100 : null })
      }
    }
  }
  movers.sort((a, b) => b.gain - a.gain)
  payouts.sort((a, b) => Math.abs(b.impact) - Math.abs(a.impact))
  return {
    winners: movers.filter(r => r.gain > 0).slice(0, 5),
    losers: movers.filter(r => r.gain < 0).reverse().slice(0, 5),
    priced: movers.length, total: rows.length, payouts, tracked,
    projected: tracked ? projected : null, opening: tracked ? opening : null,
  }
}

export function priorities({ current: row, previous }, research) {
  const items = []
  const { income, performance } = row
  if (!income.covered) items.push('Check dividend imports against the monthly statement before relying on the total.')
  if (income.missing?.length) items.push('Verify missing payouts against issuer notices and sale dates.')
  if (performance.gaps) items.push('Import missing account activity to separate deposits and withdrawals from returns.')
  else if (performance.gain == null) items.push('Check NAV history for missing opening or closing values.')
  const cuts = (research?.payouts || []).filter(r => r.kind === 'cuts')
  if (cuts.length) items.push('Review the largest payout reduction at ' + cuts[0].ticker + ' and update the income plan if it persists.')
  if (incomeCoverage(row) != null && incomeCoverage(row) < 100) items.push('Compare planned expenses with spendable income and reserves in Cash Flow Calendar.')
  const prior = previous.performance.drawdown
  if (prior != null && performance.drawdown != null && performance.drawdown < prior) items.push('Review the larger drawdown in Portfolio Analytics.')
  if (row.options.net < 0) items.push('Reconcile realized option losses with the Option Trades ledger.')
  if (!income.captured) items.push('Open Income Forecast Accuracy to capture the next available forecast.')
  if (!items.length) items.push('Reconcile month-end balances and check next month’s dividend calendar.')
  return items
}

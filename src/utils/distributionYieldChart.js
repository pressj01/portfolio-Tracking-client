// Splits a fund's payout events into the two series the Analyzer's
// payout-yield-over-time chart draws.
//
// Regular payouts are annualized by the backend (payout ÷ prior close ×
// payments per year), so they form the yield line. A special is a one-off:
// annualizing it would multiply a single payment as if it repeated, so it
// has no annualized yield. It is plotted on its own as payout ÷ prior close,
// the one-time share of the price it returned.
const finite = value => value != null && Number.isFinite(Number(value))

export function payoutYieldSeries(events) {
  const regular = []
  const specials = []
  let unpricedSpecials = 0
  for (const event of events || []) {
    if (event?.special) {
      const amount = Number(event.amount)
      const close = Number(event.close)
      if (finite(event.amount) && finite(event.close) && close > 0) {
        specials.push({ date: event.date, amount, close, pctOfPrice: amount / close * 100 })
      } else {
        unpricedSpecials += 1
      }
    } else if (finite(event?.annualized_yield)) {
      regular.push({
        date: event.date,
        annualizedYield: Number(event.annualized_yield),
        amount: finite(event.amount) ? Number(event.amount) : null,
        close: finite(event.close) ? Number(event.close) : null,
      })
    }
  }
  return { regular, specials, unpricedSpecials }
}

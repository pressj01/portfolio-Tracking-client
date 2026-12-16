// Retrospective estimates only. Never read today's holdings or use the
// target month's trades to reconstruct what was known at its start.
const dayNumber = iso => Date.parse(iso) / 86400000
const monthNumber = iso => Number(iso.slice(0, 4)) * 12 + Number(iso.slice(5, 7))
const median = values => {
  const a = [...values].sort((x, y) => x - y)
  const middle = Math.floor(a.length / 2)
  return a.length % 2 ? a[middle] : (a[middle - 1] + a[middle]) / 2
}

export function tradeHistory(events, ownerWithMembers) {
  const trades = new Map()
  for (const event of events) {
    if (ownerWithMembers && Number(event.profile_id) === 1) continue
    const { transaction_type: kind, transaction_date: date } = event
    const ticker = event.ticker?.trim().toUpperCase()
    if (!ticker || !date || !(event.shares > 0) || !['BUY', 'SELL'].includes(kind)) continue
    if (!trades.has(ticker)) trades.set(ticker, [])
    trades.get(ticker).push([date.slice(0, 10), kind === 'BUY' ? Number(event.shares) : -Number(event.shares)])
  }
  for (const entries of trades.values()) entries.sort(([a], [b]) => a.localeCompare(b))
  return trades
}

function sharesBefore(trades, date) {
  let shares = 0
  for (const [day, change] of trades || []) {
    if (day >= date) break
    shares += change
  }
  return Math.abs(shares) < 0.00001 ? 0 : shares
}

function weeklyCount(recent, start) {
  const weekdays = Array(7).fill(0)
  for (const p of recent) weekdays[new Date(p.date).getUTCDay()]++
  const weekday = weekdays.indexOf(Math.max(...weekdays))
  const first = new Date(start)
  const days = new Date(Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0)).getUTCDate()
  return 28 + (weekday - first.getUTCDay() + 7) % 7 < days ? 5 : 4
}

function pattern(history, start) {
  const recent = history.filter(p => dayNumber(start) - p.day <= 60)
  const gaps = history.slice(-4).map((p, i, last) => i ? p.day - last[i - 1].day : 0).slice(1)
  if (recent.length >= 5 && dayNumber(start) - recent.at(-1).day <= 10 &&
      median(gaps) >= 5 && median(gaps) <= 9) {
    return { type: 'Weekly', count: weeklyCount(recent, start) }
  }
  const lag = monthNumber(start) - history.at(-1).month
  if (lag <= 4 && gaps.length >= 2 && gaps.slice(-2).every(d => d >= 65 && d <= 125)) {
    // Use the same quarter last year if it has exactly one payment, so a
    // December payment after an August payment need not land in November.
    const quarter = Math.floor((monthNumber(start) - 1) / 3)
    const season = history.filter(p => Math.floor((p.month - 1) / 3) === quarter - 4)
    const due = season.length === 1
      ? lag >= 2 && monthNumber(start) - season[0].month === 12 : lag === 3
    return { type: 'Quarterly', count: due ? 1 : 0 }
  }
  if (dayNumber(start) - history.at(-1).day <= 35 && gaps.at(-1) >= 21 && gaps.at(-1) <= 40) {
    return { type: 'Monthly', count: 1 }
  }
  return { type: 'Average', count: null }
}

function project(series, length) {
  const { history, type, count, opening, month, provider } = series
  let payments = history.filter(p => month - p.month <= length)
  if (!payments.length && type === 'Quarterly' && count) payments = history.slice(-1)
  if (!payments.length) return null
  if (type === 'Weekly') payments = payments.slice(-8)
  let scaled = 0
  const values = payments.map(p => {
    // Missing opening lots, negative balances or extreme ratios can indicate
    // an incomplete ledger or split. Keep the observed amount in those cases.
    if (!(p.shares > 0) || opening < 0 || opening > p.shares * 3) return p.cents
    if (p.shares !== opening) scaled++
    return p.cents * opening / p.shares
  })
  const rate = count == null ? values.reduce((n, v) => n + v, 0) / length : median(values)
  const estimate = Math.round(rate * (count ?? 1))
  return { estimate, provider, type, count, rate, scaled, opening, dates: payments.map(p => p.date) }
}

export function scheduleEstimator(records, trades) {
  const funds = new Map()
  for (const period of records) {
    if (period.partial || period.status === 'incomplete') continue
    for (const row of period.rows) {
      if (!row.received.length) continue
      if (!funds.has(row.ticker)) funds.set(row.ticker, { provider: row.provider, cash: new Map() })
      const { cash } = funds.get(row.ticker)
      for (const [date, cents] of row.received) cash.set(date, (cash.get(date) || 0) + cents)
    }
  }
  for (const [ticker, fund] of funds) {
    fund.events = [...fund.cash].sort(([a], [b]) => a.localeCompare(b)).map(([date, cents]) => ({
      date, cents, month: monthNumber(date), day: dayNumber(date), shares: sharesBefore(trades.get(ticker), date),
    }))
  }
  const cache = new Map()
  return (start, length) => {
    if (!cache.has(start)) {
      const series = new Map()
      const month = monthNumber(start)
      for (const [ticker, fund] of funds) {
        const history = fund.events.filter(p => p.date < start && month - p.month <= 17)
        if (!history.length) continue
        series.set(ticker, { month, history, provider: fund.provider, opening: sharesBefore(trades.get(ticker), start),
          ...pattern(history, start) })
      }
      cache.set(start, series)
    }
    const estimates = new Map()
    for (const [ticker, series] of cache.get(start)) {
      const item = project(series, length)
      if (item) estimates.set(ticker, item)
    }
    return estimates
  }
}

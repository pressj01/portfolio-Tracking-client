// Journal fills are in execution order. Allocate buy fees only to shares sold.
export function groupTradeResult(fills) {
  const lots = []
  let index = 0
  let cost = 0
  let proceeds = 0
  let fees = 0
  let sold = false
  for (const fill of fills) {
    const { action, shares, price } = fill
    if (!(shares > 0) || !(price > 0)) return { verdict: 'Incomplete', reason: 'Missing trade quantity or price' }
    const fee = Math.abs(fill.fees ?? 0)
    if (action === 'BUY') {
      lots.push({ remaining: shares, price, feePerShare: fee / shares })
      continue
    }
    if (action !== 'SELL') continue
    sold = true
    proceeds += shares * price
    fees += fee
    let remaining = shares
    while (remaining > 1e-9) {
      const lot = lots[index]
      if (!lot) return { verdict: 'Incomplete', reason: 'Include the earlier purchases to calculate cost' }
      const matched = Math.min(remaining, lot.remaining)
      cost += matched * lot.price
      fees += matched * lot.feePerShare
      remaining -= matched
      lot.remaining -= matched
      if (lot.remaining <= 1e-9) index++
    }
  }
  if (!sold) return lots.length ? { verdict: 'Still open', reason: 'No shares sold' }
    : { verdict: 'No trades selected', reason: 'Choose trades to calculate the result' }
  const cents = n => Math.round(n * 100)
  const net = cents(proceeds) - cents(cost) - cents(fees)
  const partial = index < lots.length
  const verdict = partial ? 'Still open' : net > 0 ? 'Successful' : net < 0 ? 'Unsuccessful' : 'Break-even'
  return { proceeds, cost, fees, net: net / 100, partial, verdict,
    purchaseMinusSale: (cents(cost) - cents(proceeds) - cents(fees)) / 100 }
}

// Group before filtering or paging so even a date search finds the full history.
export function decisionGroups(records, query = '') {
  const groups = new Map()
  const term = query.trim().toUpperCase()
  for (const row of records) {
    if (row.position) continue
    const ticker = row.ticker.trim().toUpperCase()
    const key = row.profile_id + ':' + ticker
    if (!groups.has(key)) groups.set(key, {
      key, ticker, account: row.account, rows: [], buys: 0, sells: 0, shorts: 0, covers: 0,
    })
    const group = groups.get(key)
    group.rows.push(row)
    if (row.action === 'BUY') group.buys++
    if (row.action === 'SELL') group.sells++
    if (row.action === 'SHORT') group.shorts++
    if (row.action === 'COVER') group.covers++
  }
  const rank = g => g.ticker === term ? 0 : g.ticker.startsWith(term) ? 1 : g.ticker.includes(term) ? 2 : 3
  return [...groups.values()]
    .filter(g => g.ticker.includes(term) || g.account.toUpperCase().includes(term) || g.rows.some(r => r.day.includes(term)))
    .sort((a, b) => rank(a) - rank(b) || a.ticker.localeCompare(b.ticker) || a.account.localeCompare(b.account))
}

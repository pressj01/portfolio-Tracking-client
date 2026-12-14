import { periodRange } from './distributionChanges.js'

export const DRIVERS = {
  buys: 'Purchases',
  drip: 'DRIP reinvestments',
  raises: 'Payout increases',
  adjustments: 'Share adjustments',
  cuts: 'Payout cuts',
  sales: 'Sales',
}

// Each endpoint represents the end of the chosen day. Include Jan 1 activity in YTD.
export function incomeDates(range, today) {
  if (range.period === 'custom') return { start: range.start, end: range.end }
  if (range.period === 'ytd') return { start: `${Number(today.slice(0, 4)) - 1}-12-31`, end: today }
  return periodRange(range.period, today)
}

export function amountOf(row, key) {
  if (key === 'net_shares') return Number((row.end_shares - row.start_shares).toFixed(6))
  return row.impacts[key] ?? row[key] ?? 0
}

export function tradeShares(row, key) {
  if (!['buys', 'drip', 'sales', 'adjustments'].includes(key)) return 0
  return row.events.reduce((sum, event) => event.kind === key ? sum + event.shares : sum, 0)
}

export function shareBalances(row) {
  let balance = row.start_shares
  return row.events.map(event => {
    const before = balance
    if (event.kind !== 'raises' && event.kind !== 'cuts') balance += event.shares
    if (Math.abs(balance) < 1e-7) balance = 0
    return { ...event, sharesBefore: before, sharesAfter: balance }
  })
}

export function incomeSteps(rows, model) {
  const total = key => rows.reduce((sum, row) => sum + amountOf(row, key), 0)
  const keys = model ? ['raises', 'cuts'] : Object.keys(DRIVERS)
  const start = total('start_income')
  const end = total('end_income')
  const steps = [{ key: 'start_income', label: 'Starting income', from: 0, to: start, amount: start }]
  let running = start
  for (const key of keys) {
    const count = rows.filter(row => amountOf(row, key) !== 0).length
    if (key === 'adjustments' && !count && !rows.some(row => row.events && tradeShares(row, key))) continue
    const amount = total(key)
    steps.push({ key, label: DRIVERS[key], from: running, to: running + amount, amount, count })
    running += amount
  }
  steps.push({ key: 'end_income', label: 'Ending income', from: 0, to: end, amount: end })
  return { steps, start, end, net: end - start }
}

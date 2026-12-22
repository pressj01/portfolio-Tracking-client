// The holdings book contains securities only. The Dashboard's account value
// also includes cash and estimated distributions since the last import.
import { totals } from './replacement.js'

export const MAX_PURCHASES = 5
const TICKER = /^[A-Z0-9][A-Z0-9.^=-]{0,19}$/

export const blankPurchase = () => ({ ticker: '', amount: '', distributions: '', override: '' })

export function purchaseFunding(rows) {
  let newMoney = 0
  let distributions = 0
  for (const row of rows) {
    const deposit = Number(row.amount ?? 0)
    const cash = Number(row.distributions ?? 0)
    if (deposit < 0 || cash < 0 || !Number.isFinite(deposit + cash)) return null
    newMoney += deposit
    distributions += cash
  }
  return { newMoney, distributions, value: newMoney + distributions }
}

// Reinvesting replaces cash with shares. Only deposits change the account total.
export function accountImpact(accountValue, { newMoney }) {
  const before = Number.isFinite(accountValue) ? accountValue : null
  return { before, after: before == null ? null : before + newMoney, change: newMoney }
}

export function validatePurchases(rows) {
  if (!rows.length) return 'Add a purchase.'
  if (rows.length > MAX_PURCHASES) return `Preview up to ${MAX_PURCHASES} purchases at a time.`
  const seen = new Set()
  for (const row of rows) {
    if (!TICKER.test(row.ticker)) return 'Enter a valid ticker in each row.'
    if (seen.has(row.ticker)) return row.ticker + ' is listed more than once.'
    seen.add(row.ticker)
    const funding = purchaseFunding([row])
    if (!funding) return 'Enter valid amounts of zero or more for ' + row.ticker + '.'
    if (!funding.value) return 'Enter new money or distributions above zero for ' + row.ticker + '.'
    if (row.override !== '' && !(Number(row.override) >= 0)) return 'A yield override cannot be negative.'
  }
  return ''
}

// book: positions() rows. buys: resolved rows with both funding amounts in USD.
export function purchasePlan(book, buys) {
  const error = validatePurchases(buys)
  if (error) throw new Error(error)
  const next = new Map(book.map(row => [row.ticker, { ...row }]))
  const rows = buys.map(buy => {
    const { value } = purchaseFunding([buy])
    const price = Number(buy.price)
    const yieldPct = buy.yieldPct === '' || buy.yieldPct == null ? NaN : Number(buy.yieldPct)
    if (!(price > 0) || !(yieldPct >= 0)) throw new Error('Check price and yield for ' + buy.ticker + '.')
    const income = value * yieldPct / 100
    const existing = next.get(buy.ticker)
    next.set(buy.ticker, {
      ticker: buy.ticker, value: value + (existing?.value || 0),
      income: existing && existing.income == null ? null : income + (existing?.income || 0),
    })
    return { ...buy, value, price, yieldPct, shares: value / price, income, held: Boolean(existing) }
  })
  const after = [...next.values()]
  const total = after.reduce((s, r) => s + r.value, 0)
  const incomeTotal = after.some(r => r.income == null) ? null : after.reduce((s, r) => s + r.income, 0)
  for (const row of rows) {
    const position = next.get(row.ticker)
    row.weightPct = position.value / total * 100
    row.incomeSharePct = incomeTotal > 0 && position.income != null ? position.income / incomeTotal * 100 : null
  }
  return {
    buys: rows,
    before: book.length ? totals(book) : null,
    after: totals(after),
    added: { ...purchaseFunding(rows), income: rows.reduce((s, r) => s + r.income, 0) },
  }
}

export const RULE_CHANGE = {
  breaks: { label: 'Would break', tone: 'neg' },
  still: { label: 'Already broken', tone: 'warn' },
  clears: { label: 'Would clear', tone: 'pos' },
  ok: { label: 'Stays within', tone: 'pos' },
  unavailable: { label: 'No data', tone: 'dim' },
  not_previewed: { label: 'Not previewed', tone: 'dim' },
  paused: { label: 'Paused', tone: 'dim' },
}

// Sector rows worth showing: those that move at least `minimum` points, largest first.
export function sectorMoves(rows, minimum = 0.1, limit = 8) {
  return (rows || []).filter(r => Math.abs(r.change_pp) >= minimum).slice(0, limit)
}

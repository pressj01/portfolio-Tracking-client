import { qualityRows, summarize } from './incomeQuality.js'

export const blankChange = () => ({ ticker: '', side: 'sell', size: '100', drip: '', override: '', category: '' })
const sum = (rows, fn) => rows.reduce((v, row) => v + fn(row), 0)

export function portfolioBook(snapshot) {
  const grouped = new Map()
  for (const h of snapshot.positions) {
    const income = Math.max(0, h.estim_payment_per_year || 0)
    const row = grouped.get(h.ticker) || { ticker: h.ticker, shares: 0, value: 0, income: 0, reinvested: 0,
      category: h.category || 'Unallocated', frequency: h.div_frequency, cashLike: h.cash_like, missing: false }
    row.shares += h.quantity
    row.value += h.current_value || 0
    row.income += income
    row.missing ||= h.estim_payment_per_year == null || !(h.current_value > 0)
    if (h.reinvest === 'Y') row.reinvested += income
    if (row.category !== (h.category || 'Unallocated')) row.category = 'Multiple categories'
    grouped.set(h.ticker, row)
  }
  return [...grouped.values()].map(row => ({ ...row, price: row.value / row.shares,
    drip: row.income > 0 ? row.reinvested / row.income : 0 }))
}

export function funding(book, cash, changes, reserve) {
  const held = new Map(book.map(p => [p.ticker, p]))
  const seen = new Set()
  let sold = 0, bought = 0, error = ''
  if (!Number.isFinite(reserve) || reserve < 0) error = 'Enter a nonnegative cash reserve.'
  for (const c of changes) {
    const h = held.get(c.ticker)
    if (!/^[A-Z0-9][A-Z0-9.^=-]{0,19}$/.test(c.ticker)) error ||= 'Choose a ticker for each change.'
    if (seen.has(c.ticker)) error ||= 'Use one row per ticker. Set reinvestment in the same row.'
    seen.add(c.ticker)
    if (c.side !== 'buy' && !h) error ||= 'Choose an existing holding to sell or change reinvestment.'
    if (c.side === 'sell') {
      if (!(c.size > 0 && c.size <= 100) || !(h?.value > 0)) error ||= 'Sell between 0 and 100% of a priced holding.'
      else sold += h.value * Number(c.size) / 100
    } else if (c.side === 'buy') {
      if (!(c.size > 0) || !Number.isFinite(Number(c.size))) error ||= 'Enter a positive purchase amount.'
      else bought += Number(c.size)
      if (c.override !== '' && !(c.override >= 0 && c.override <= 100)) error ||= 'Enter a yield from 0 to 100%.'
    } else if (c.side !== 'drip' || !c.drip) error ||= 'Choose cash or reinvest for this holding.'
  }
  const remaining = cash + sold - bought
  if (remaining < reserve - 0.000001) error ||= 'Insufficient cash after the reserve. Reduce purchases or sell more.'
  return { sold, bought, remaining, error }
}

export function simulate(book, cash, changes, reserve) {
  const budget = funding(book, cash, changes, reserve)
  if (budget.error) throw new Error(budget.error)
  const after = new Map(book.map(h => [h.ticker, { ...h }]))
  const trades = []
  for (const c of changes) {
    const row = after.get(c.ticker) || { ticker: c.ticker, shares: 0, value: 0, income: 0, price: c.price,
      category: c.category.trim() || 'Unallocated', drip: 0, cashLike: false }
    const from = row.value
    if (c.side === 'sell') {
      const keep = 1 - Number(c.size) / 100
      row.value *= keep
      row.income *= keep
      row.shares *= keep
    } else if (c.side === 'buy') {
      if (!(row.price > 0) || c.yieldPct == null || !Number.isFinite(Number(c.yieldPct))) {
        throw new Error('Check the price and specify a yield for ' + c.ticker + '.')
      }
      row.value += Number(c.size)
      row.income += Number(c.size) * Number(c.yieldPct) / 100
      row.shares += Number(c.size) / row.price
    }
    if (c.drip) row.drip = c.drip === 'reinvest' ? 1 : 0
    trades.push({ ...c, from, to: row.value, shares: row.shares, dripRate: row.drip, unitPrice: row.price })
    if (row.shares > 0) after.set(c.ticker, row)
    else after.delete(c.ticker)
  }
  return { after: [...after.values()], cash: budget.remaining, trades }
}

export function metrics(rows, cash, shock, focus, extra, evidence) {
  const total = cash + sum(rows, p => p.value)
  const income = sum(rows, p => p.income)
  const exposed = sum(rows, p => p.cashLike ? 0 : p.value)
  const focused = sum(rows, p => p.category === focus && !p.cashLike ? p.value : 0)
  const loss = (exposed * shock + focused * extra) / 100
  const percent = value => total > 0 ? value / total * 100 : null
  const quality = evidence && summarize(qualityRows(rows.map(p => ({
    ticker: p.ticker, quantity: p.shares, estim_payment_per_year: p.income, div_frequency: p.frequency,
  })), evidence.market, evidence.health, evidence.nav, evidence.months, evidence.date, evidence.margin))
  return { total, income, monthly: income / 12, yieldPct: percent(income), cash, cashPct: percent(cash),
    spendable: sum(rows, p => p.income * (1 - p.drip)) / 12, loss: -loss, lossPct: percent(-loss),
    focused: percent(focused), largest: percent(Math.max(0, ...rows.map(p => p.value))),
    quality: quality?.score, highRisk: quality?.amounts[3], unscored: quality && income - quality.scored,
    covered: quality && income > 0 ? quality.scored / income * 100 : null }
}

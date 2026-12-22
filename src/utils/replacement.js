const number = value => value == null || value === '' || !Number.isFinite(Number(value)) ? null : Number(value)
const sum = (rows, fn) => rows.reduce((total, row) => total + fn(row), 0)

export function positions(rows) {
  return rows.filter(h => h.quantity > 0 && h.current_value > 0 && h.ticker).map(h => ({
    ticker: h.ticker.trim().toUpperCase(), name: h.description,
    value: Number(h.current_value), shares: Number(h.quantity),
    price: Number(h.current_value) / Number(h.quantity),
    basis: number(h.purchase_value), income: number(h.estim_payment_per_year),
  })).sort((a, b) => a.ticker.localeCompare(b.ticker))
}

export function validatePlan(source, portion, rows) {
  if (!source) return 'Choose a holding to replace.'
  if (!(portion > 0 && portion <= 100)) return 'Choose a sale percentage above 0 and up to 100.'
  const seen = new Set([source.ticker])
  for (const row of rows) {
    if (!/^[A-Z0-9][A-Z0-9.^=-]{0,19}$/.test(row.ticker)) return 'Enter a valid replacement ticker in each row.'
    if (seen.has(row.ticker)) return 'Each replacement must be unique and different from the holding sold.'
    seen.add(row.ticker)
    if (!(row.weight > 0 && row.weight <= 100)) return 'Each allocation must be above 0% and at most 100%.'
  }
  if (Math.abs(sum(rows, r => Number(r.weight)) - 100) > 0.000001) return 'Allocate exactly 100% of the proceeds.'
  return ''
}

export function equalWeights(rows) {
  const share = Math.floor(10000 / rows.length)
  return rows.map((row, i) => ({ ...row, weight: (share + (i < 10000 % rows.length ? 1 : 0)) / 100 }))
}

export function totals(rows) {
  const value = sum(rows, r => r.value)
  const income = rows.some(r => r.income == null) ? null : sum(rows, r => r.income)
  const ranked = [...rows].sort((a, b) => b.value - a.value)
  return {
    income, value, yieldPct: income == null ? null : income / value * 100,
    largest: ranked[0].ticker, largestPct: ranked[0].value / value * 100,
    topFive: sum(ranked.slice(0, 5), r => r.value) / value * 100,
    concentration: sum(rows, r => (r.value / value) ** 2) * 10000,
  }
}

export function replacementPlan(book, source, portion, rows) {
  const error = validatePlan(source, portion, rows)
  if (error) throw new Error(error)
  const fraction = portion / 100
  const proceeds = source.value * fraction
  const next = new Map(book.map(row => [row.ticker, { ...row }]))
  if (fraction === 1) next.delete(source.ticker)
  else {
    const remaining = next.get(source.ticker)
    remaining.value *= 1 - fraction
    if (remaining.income != null) remaining.income *= 1 - fraction
  }
  const buys = rows.map(row => {
    const value = proceeds * row.weight / 100
    const price = number(row.price)
    const yieldPct = number(row.yieldPct)
    if (!(price > 0) || yieldPct == null || yieldPct < 0) throw new Error('Check price and yield for ' + row.ticker + '.')
    const income = value * yieldPct / 100
    const existing = next.get(row.ticker)
    next.set(row.ticker, {
      ticker: row.ticker, value: value + (existing?.value || 0),
      income: existing && existing.income == null ? null : income + (existing?.income || 0),
    })
    return { ...row, price, yieldPct, value, shares: value / price, income }
  })
  const sold = { ...source, value: proceeds, shares: source.shares * fraction,
    income: source.income == null ? null : source.income * fraction }
  return { sold, buys, before: totals(book), after: totals([...next.values()]),
    removed: totals([sold]), added: totals(buys),
    gain: source.basis == null ? null : proceeds - source.basis * fraction }
}

// Compare the same dates, normalizing each series at the first common close.
// Treat payouts as cash, including when a security has less than a year of data.
export function compareHistory(plan, histories) {
  const series = [plan.sold, ...plan.buys].map(({ ticker }) => {
    const data = histories[ticker]
    return new Map((data?.dates || []).flatMap((date, i) => {
      const price = number(data.price_return?.[i])
      const total = number(data.total_return?.[i])
      return price == null || total == null || price <= -100 ? [] : [[date, { price, total }]]
    }))
  })
  const dates = [...series[0].keys()].filter(date => series.every(s => s.has(date))).sort()
  if (dates.length < 2) return null
  function path(s, date) {
    const start = s.get(dates[0])
    return 100 * (s.get(date).total - start.total) / (100 + start.price)
  }
  function summarize(values) {
    let peak = 100
    let drawdown = 0
    for (const n of values) {
      peak = Math.max(peak, 100 + n)
      drawdown = Math.min(drawdown, 100 * ((100 + n) / peak - 1))
    }
    return { values, drawdown, total: values.at(-1) }
  }
  return { dates, before: summarize(dates.map(d => path(series[0], d))),
    after: summarize(dates.map(d => plan.buys.reduce((v, b, i) => v + path(series[i + 1], d) * b.weight / 100, 0))) }
}

// All comparisons have the retained fund on side A. Combine the buyers'
// constituent weights before capping each at the reference fund's weight.
export function basketOverlap(buys, pairs) {
  if (!buys.length || pairs.length !== buys.length || pairs.some(p => !p?.holdings?.length)) return null
  const exposure = new Map()
  for (const [i, pair] of pairs.entries()) {
    for (const { key, weight_a, weight_b } of pair.holdings) {
      if (!key || !Number.isFinite(weight_a) || !Number.isFinite(weight_b)) return null
      const item = exposure.get(key) || { reference: weight_a, basket: 0 }
      item.basket += weight_b * buys[i].weight / 100
      exposure.set(key, item)
    }
  }
  return sum([...exposure.values()], row => Math.min(row.reference, row.basket))
}

export function navSummary(positions, results) {
  const observations = positions.map(p => results.find(r => r.ticker === p.ticker))
  if (observations.some(r => !Number.isFinite(r?.published_nav_change_rate))) return {}
  const weighted = key => observations.reduce((v, r, i) => v + r[key] * positions[i].value, 0)
  const change = weighted('published_nav_change_rate')
  const payout = weighted('nav_distribution_rate')
  return { trend: 100 * change / sum(positions, p => p.value),
    coverage: observations.every(r => Number.isFinite(r.nav_distribution_rate)) && payout > 0
      ? 100 * (change + payout) / payout : null }
}

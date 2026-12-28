// Income Concentration: where the portfolio's expected annual income comes
// from, grouped seven ways. Positions come from /api/income-concentration
// (income, value, issuer, frequency, sector split); the NAV assessment adds
// each fund's underlying index, strategy and option selling.
import { optionStrategy } from './fundUnderlyingReturn.js'

export const DIMENSIONS = [
  ['holding', 'Holding'],
  ['issuer', 'Issuer'],
  ['underlying', 'Underlying index'],
  ['strategy', 'Strategy'],
  ['sector', 'Sector'],
  ['options', 'Covered-call exposure'],
  ['frequency', 'Payment frequency'],
]

// The groupings that need the NAV assessment, which loads more slowly.
export const NEEDS_NAV = new Set(['underlying', 'strategy', 'options'])

const FREQUENCY = {
  W: 'Weekly', 52: 'Weekly', M: 'Monthly', Q: 'Quarterly', SA: 'Semi-annual', S: 'Semi-annual',
  A: 'Annual', MIXED: 'Mixed across accounts',
}
const OPTIONS = { calls: 'Sells covered calls', puts: 'Sells puts', both: 'Sells calls and puts' }

const isCompany = p => p.issuer_source === 'company'

// Each position's share of one grouping, as [{ key, weight }] summing to 1.
function partsFor(dimension, p, meta) {
  switch (dimension) {
    case 'holding':
      return [{ key: p.ticker, weight: 1 }]
    case 'issuer':
      return [{ key: p.issuer || 'Issuer unknown', weight: 1 }]
    case 'underlying': {
      // A stock is its own exposure; a fund is grouped by what it tracks.
      if (isCompany(p)) return [{ key: `${p.ticker} (the company itself)`, weight: 1 }]
      const und = meta?.underlying
      const selected = String(und?.selected || '').trim()
      return [{ key: selected || 'Underlying not recorded', weight: 1 }]
    }
    case 'strategy': {
      const g = meta?.guidance || {}
      return [{ key: g.family || g.screen_strategy?.label || (isCompany(p) ? 'Operating-company stock' : 'Strategy not recorded'), weight: 1 }]
    }
    case 'sector': {
      const entries = Object.entries(p.sectors || {}).filter(([, w]) => w)
      if (!entries.length) return [{ key: 'Unclassified', weight: 1 }]
      const total = entries.reduce((sum, [, w]) => sum + w, 0) || 1
      return entries.map(([key, w]) => ({ key, weight: w / total }))
    }
    case 'options': {
      if (!meta) return [{ key: isCompany(p) ? 'No option selling' : 'Not known yet', weight: 1 }]
      const strategy = optionStrategy(meta)
      return [{ key: OPTIONS[strategy] || 'No option selling', weight: 1 }]
    }
    case 'frequency':
      return [{ key: FREQUENCY[String(p.frequency || '').toUpperCase()] || 'Frequency not set', weight: 1 }]
    default:
      return [{ key: 'Other', weight: 1 }]
  }
}

// How spread out a set of shares is: 1 / sum of squared shares. Ten equal
// sources give 10; one source giving everything gives 1.
export function effectiveCount(shares) {
  const hhi = shares.reduce((sum, s) => sum + s * s, 0)
  return hhi > 0 ? 1 / hhi : 0
}

// Income grouped one way, largest first, with each group's holdings.
export function groupIncome(positions, metaByTicker, dimension) {
  const paying = (positions || []).filter(p => p.income > 0)
  const total = paying.reduce((sum, p) => sum + p.income, 0)
  const groups = new Map()
  for (const p of paying) {
    for (const { key, weight } of partsFor(dimension, p, metaByTicker?.[p.ticker])) {
      const g = groups.get(key) || { key, income: 0, value: 0, holdings: [] }
      g.income += p.income * weight
      g.value += (p.value || 0) * weight
      g.holdings.push({ ticker: p.ticker, income: p.income * weight, weight })
      groups.set(key, g)
    }
  }
  const rows = [...groups.values()]
    .map(g => ({ ...g, share: total > 0 ? g.income / total : 0,
      holdings: g.holdings.sort((a, b) => b.income - a.income) }))
    .sort((a, b) => b.income - a.income || a.key.localeCompare(b.key))
  const shares = rows.map(r => r.share)
  const cumulative = n => shares.slice(0, n).reduce((sum, s) => sum + s, 0)
  return {
    total,
    groups: rows,
    count: rows.length,
    largest: rows[0] || null,
    top3: cumulative(3),
    effective: effectiveCount(shares),
  }
}

// The fewest holdings that together pay at least this share of income.
export function holdingsForShare(positions, share = 0.5) {
  const incomes = (positions || []).map(p => p.income).filter(v => v > 0).sort((a, b) => b - a)
  const total = incomes.reduce((sum, v) => sum + v, 0)
  if (!total) return null
  let running = 0
  for (let i = 0; i < incomes.length; i += 1) {
    running += incomes[i]
    if (running / total >= share - 1e-9) return i + 1
  }
  return incomes.length
}

// The headline: how few holdings carry most of the income, and how much of
// it shares one strategy.
// Match Income Concentration by combining a ticker across accounts first.
export function incomeDependency(holdings) {
  const income = new Map()
  for (const row of holdings) {
    const ticker = String(row.ticker || '').trim().toUpperCase()
    const annual = Number(row.estim_payment_per_year)
    if (ticker && row.quantity > 1e-9 && Number.isFinite(annual)) {
      income.set(ticker, (income.get(ticker) || 0) + annual)
    }
  }
  const ranked = [...income.values()].map(v => Math.round(v * 100)).filter(v => v > 0).sort((a, b) => b - a)
  const sum = values => values.reduce((a, b) => a + b, 0)
  const total = sum(ranked)
  return [5, 10].map(n => {
    const top = sum(ranked.slice(0, n))
    return { n, count: Math.min(ranked.length, n), annual: top / 100, share: total ? top / total : null }
  })
}

export function headline(positions, metaByTicker) {
  const held = (positions || []).length
  const paying = (positions || []).filter(p => p.income > 0)
  const total = paying.reduce((sum, p) => sum + p.income, 0)
  const sorted = [...paying].sort((a, b) => b.income - a.income)
  const topN = Math.min(10, sorted.length)
  const topShare = total > 0 ? sorted.slice(0, topN).reduce((sum, p) => sum + p.income, 0) / total : 0
  const strategy = metaByTicker ? groupIncome(positions, metaByTicker, 'strategy').largest : null
  return {
    held,
    paying: paying.length,
    total,
    half: holdingsForShare(positions, 0.5),
    eighty: holdingsForShare(positions, 0.8),
    topN,
    topShare,
    strategy: strategy && { label: strategy.key, share: strategy.share, funds: strategy.holdings.length },
  }
}

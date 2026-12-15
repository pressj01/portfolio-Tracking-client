// The Portfolio overview: allocation donut and category table, with the
// per-holding return pieces the Dashboard also uses to build its groups.
import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { useTheme } from '../../context/ThemeContext'
import { chartTheme } from '../../utils/chartTheme'
import LotSortHeader from '../../components/LotSortHeader'
import {
  formatShare,
  indentedName,
  nextSort,
  normalizeSort,
  readStoredJson,
  rollUpCategoryTree,
  shareLines,
  sortRows,
  writeStoredJson,
} from '../../utils/categoryHierarchy'
import { fmt } from './format'

// Per-holding pieces behind the Portfolio overview's two return views. Price
// return is just value − invested; total return adds lifetime dividends and
// gains already realized on trimmed shares, over the same invested-cost floor
// the holdings table uses (see backend _apply_basis_mode_to_holdings).
// ttm is the /api/holdings/ttm-income payload (or null): trailing-12-month
// dividend income per held ticker, behind the overview's Income column.
export const overviewReturnParts = (h, ttm = null) => {
  const ttmKey = String(h?.ticker || '').trim().toUpperCase()
  const value = Number(h?.current_value) || 0
  const invested = Number(h?.purchase_value) || 0
  // Use the backend's gain_or_loss (recomputed against the selected basis) so
  // these rows match the holdings table exactly; value − invested drifts by a
  // few cents because price_paid is stored rounded.
  const gain = invested > 0 && Number.isFinite(Number(h?.gain_or_loss))
    ? Number(h.gain_or_loss)
    : value - invested
  return {
    value,
    invested,
    gain,
    income: Number(h?.total_return_divs_component ?? h?.total_divs_received) || 0,
    realized: Number(h?.total_return_realized_component) || 0,
    trBasis: Number(h?.total_return_basis || h?.purchase_value) || 0,
    quantity: Number(h?.quantity) || 0,
    // Combined Owner/aggregate views name each account behind the summed share
    // count; single portfolios leave this empty and the rollover stays off.
    quantityAccounts: Array.isArray(h?.quantity_accounts) ? h.quantity_accounts : [],
    ttmIncome: Number(ttm?.by_ticker?.[ttmKey]) || 0,
    ttmEstimated: Number(ttm?.estimated_by_ticker?.[ttmKey]) || 0,
    // What the shares held now are projected to pay (the holding's own
    // estimate), next to the TTM income actually received.
    projectedMonthly: Number(h?.approx_monthly_income) || 0,
    projectedAnnual: Number(h?.estim_payment_per_year) || (Number(h?.approx_monthly_income) || 0) * 12,
  }
}

export const addReturnParts = (bucket, parts) => {
  bucket.value += Number(parts.value) || 0
  bucket.invested += Number(parts.invested) || 0
  bucket.gain += Number(parts.gain ?? ((Number(parts.value) || 0) - (Number(parts.invested) || 0))) || 0
  bucket.income += Number(parts.income) || 0
  bucket.realized += Number(parts.realized) || 0
  bucket.trBasis += Number(parts.trBasis) || Number(parts.invested) || 0
  bucket.quantity += Number(parts.quantity) || 0
  bucket.ttmIncome += Number(parts.ttmIncome) || 0
  bucket.ttmEstimated += Number(parts.ttmEstimated) || 0
  bucket.projectedMonthly += Number(parts.projectedMonthly) || 0
  bucket.projectedAnnual += Number(parts.projectedAnnual) || 0
  bucket.count += 1
  return bucket
}

export const emptyReturnBucket = (name, extras = {}) => ({
  name,
  value: 0,
  invested: 0,
  gain: 0,
  income: 0,
  realized: 0,
  trBasis: 0,
  quantity: 0,
  quantityAccounts: [],
  ttmIncome: 0,
  ttmEstimated: 0,
  projectedMonthly: 0,
  projectedAnnual: 0,
  count: 0,
  isTicker: false,
  ...extras,
})

export const sumReturnParts = (name, items, extras = {}) => (
  items.reduce(addReturnParts, emptyReturnBucket(name, extras))
)

const formatOverviewShares = (value) => {
  const n = Number(value)
  if (!Number.isFinite(n)) return '—'
  return n.toLocaleString(undefined, { maximumFractionDigits: 3 })
}

// Native title rollover naming each portfolio behind a combined share total —
// same pattern as CommonInfo's realized_all_time_accounts hover.
const sharesBreakdownTitle = (g) => {
  const accounts = Array.isArray(g?.quantityAccounts) ? g.quantityAccounts : []
  if (accounts.length < 2) return undefined
  const lines = [`${formatOverviewShares(g.quantity)} shares total:`]
  accounts.forEach(account => {
    lines.push(`  ${account.account}: ${formatOverviewShares(account.quantity)}`)
  })
  return lines.join('\n')
}

// Gain shown for one row, in the selected mode. Groups cached before this
// feature existed have no income/basis fields, so both fall back to the
// price-return numbers rather than rendering blanks.
const groupGain = (g, mode) => {
  const priceGain = Number(g.gain ?? ((Number(g.value) || 0) - (Number(g.invested) || 0))) || 0
  if (mode !== 'total') {
    const basis = Number(g.invested) || 0
    return { gain: priceGain, income: 0, realized: 0, pct: basis ? (priceGain / basis) * 100 : 0 }
  }
  const income = Number(g.income) || 0
  const realized = Number(g.realized) || 0
  const basis = Number(g.trBasis) || Number(g.invested) || 0
  const gain = priceGain + income + realized
  return { gain, income, realized, pct: basis ? (gain / basis) * 100 : 0 }
}

const DONUT_COLORS = [
  '#4fc3f7', '#81c784', '#ffb74d', '#e57373', '#ba68c8',
  '#4dd0e1', '#aed581', '#fff176', '#f06292', '#7986cb',
  '#90a4ae', '#a1887f',
]

// Sub-category filter values beyond a real sub-category id: every holding in
// the category, or only the ones not in any sub-category.
// Sub-categories nest to any depth; "direct:<id>" is the holdings sitting
// directly in sub-category <id> rather than in one nested inside it.
export const OVERVIEW_SUB_ALL = 'all'
export const OVERVIEW_SUB_UNASSIGNED = 'unassigned'
export const OVERVIEW_SUB_DIRECT = 'direct:'
const isOverviewSubSpecial = value => value === OVERVIEW_SUB_ALL
  || value === OVERVIEW_SUB_UNASSIGNED
  || (typeof value === 'string' && value.startsWith(OVERVIEW_SUB_DIRECT))

const OVERVIEW_SORT_STORAGE_KEY = 'dashboard.portfolioOverviewSort'
const OVERVIEW_SORT_KEYS = ['name', 'income', 'projected', 'value', 'gain', 'target', 'allocation', 'diff']
const DEFAULT_OVERVIEW_SORT = { key: 'value', direction: 'desc' }

export default function PortfolioOverview({ groups, categories, totalValue, income, categoryId, subcategoryId, onFilterChange, returnMode, onReturnModeChange }) {
  const chartRef = React.useRef(null)
  const { isDark } = useTheme()
  const catId = categoryId ?? null
  const subId = subcategoryId ?? null

  const selectedCat = useMemo(
    () => (categories && catId != null ? categories.find(c => String(c.id) === String(catId)) : null),
    [categories, catId]
  )

  // The selected category's sub-categories as a tree (any depth), with each
  // branch's value, TTM income and projected income rolled up.
  const tree = useMemo(() => {
    if (!selectedCat) return null
    const t = rollUpCategoryTree(selectedCat.subcategories, selectedCat.tickers, { valueKey: 'value', incomeKey: 'ttmIncome' })
    const sum = (rows, key) => rows.reduce((total, r) => total + (Number(r?.[key]) || 0), 0)
    t.byId.forEach(node => {
      node.projectedMonthly = sum(node.all, 'projectedMonthly')
      node.projectedAnnual = sum(node.all, 'projectedAnnual')
    })
    return t
  }, [selectedCat])
  const nodeFor = useCallback(
    id => (tree && id != null ? tree.byId.get(String(id)) || null : null),
    [tree],
  )
  const directNodeId = typeof subId === 'string' && subId.startsWith(OVERVIEW_SUB_DIRECT)
    ? subId.slice(OVERVIEW_SUB_DIRECT.length)
    : null
  const directNode = directNodeId != null ? nodeFor(directNodeId) : null
  const selectedNode = selectedCat && subId != null && !isOverviewSubSpecial(subId) ? nodeFor(subId) : null
  const pathLabel = (node) => [selectedCat?.name, ...(node.path || []).map(p => p.name), node.name].join(' › ')

  // Groups actually shown in the donut + table, derived from the active filter.
  // Top level → one slice per category. Drill into a category or a
  // sub-category → the sub-categories inside it (plus a bucket for holdings
  // sitting directly in it); a level with nothing nested → its holdings.
  // "All holdings" / "Not in a sub-category" list a category's holdings.
  // Each row's pathIds are the sub-categories whose share it also shows.
  const displayGroups = useMemo(() => {
    if (!selectedCat) {
      // Groups cached before rows carried their category id match by name.
      return (groups || []).map(g => (g.categoryId != null || !categories
        ? g
        : { ...g, categoryId: categories.find(c => c.name === g.name)?.id ?? null }))
    }
    const byValue = (a, b) => b.value - a.value
    const tickerNode = t => (t?.subcategory_id == null ? null : tree.byId.get(String(t.subcategory_id)) || null)
    const positions = (tickers) => tickers
      .map(t => {
        const node = tickerNode(t)
        return sumReturnParts(t.ticker, [t], {
          isTicker: true,
          quantityAccounts: Array.isArray(t.quantityAccounts) ? t.quantityAccounts : [],
          subId: node?.id ?? null,
          pathIds: node ? [...node.path.map(n => n.id), node.id] : [],
        })
      })
      .sort(byValue)
    const branches = (children, extra) => [
      ...children.map(child => sumReturnParts(child.name, child.all, {
        subId: child.id,
        pathIds: child.path.map(n => n.id),
      })),
      ...(extra ? [extra] : []),
    ].filter(g => g.count > 0).sort(byValue)

    if (subId === OVERVIEW_SUB_ALL) return positions(selectedCat.tickers)
    if (subId === OVERVIEW_SUB_UNASSIGNED) return positions(tree.unassigned)
    if (directNodeId != null) return directNode ? positions(directNode.direct) : []
    if (subId != null) {
      const node = nodeFor(subId)
      if (!node) return []
      if (!node.children.length) return positions(node.direct)
      const direct = node.direct.length
        ? sumReturnParts(`Directly in ${node.name}`, node.direct, {
          subId: `${OVERVIEW_SUB_DIRECT}${node.id}`,
          pathIds: [...node.path.map(n => n.id), node.id],
        })
        : null
      return branches(node.children, direct)
    }
    if (tree.roots.length) {
      const unassigned = tree.unassigned.length
        ? sumReturnParts('Unassigned', tree.unassigned, { subId: OVERVIEW_SUB_UNASSIGNED, pathIds: [] })
        : null
      return branches(tree.roots, unassigned)
    }
    return positions(selectedCat.tickers)
  }, [groups, categories, selectedCat, subId, tree, nodeFor, directNode, directNodeId])

  // Value and TTM income of the selected category: the denominators behind
  // "% of <category>" on every row below the top level.
  const catTotals = useMemo(() => {
    if (!selectedCat) return null
    const sum = key => selectedCat.tickers.reduce((total, t) => total + (Number(t[key]) || 0), 0)
    return { value: sum('value'), income: sum('ttmIncome') }
  }, [selectedCat])

  // Target ring only makes sense at the top level (sub-categories / holdings
  // have no allocation targets).
  const atTopLevel = !selectedCat
  const hasTargets = atTopLevel && displayGroups.some(g => g.target_pct != null)
  const totalTarget = atTopLevel ? displayGroups.reduce((s, g) => s + (Number(g.target_pct) || 0), 0) : 0
  const showTargetRing = hasTargets && totalTarget > 0

  // Income column: each row's share of trailing-12-month dividend income.
  // The denominator is the whole account's TTM income from the backend (every
  // held ticker, categorized or not), never the sum of the rows on screen, so
  // drilled-in rows add up to their parent's share rather than to 100%.
  const incomeTotal = Number(income?.total) || 0
  const hasIncome = income != null && incomeTotal > 0

  // Every row lists its share of each level above it, each one labeled:
  // the portfolio, the category, then every sub-category down to the row.
  // Allocation uses value; Income uses TTM income.
  const levelsFor = (pathIds, field) => {
    const levels = [{ label: 'portfolio', total: field === 'value' ? totalValue : incomeTotal }]
    if (!selectedCat || !catTotals) return levels
    levels.push({ label: selectedCat.name, total: catTotals[field] })
    ;(pathIds || []).forEach(id => {
      const node = nodeFor(id)
      if (node) levels.push({ label: node.name, total: field === 'value' ? node.value : node.income })
    })
    return levels
  }
  const rowLevels = (g, field) => levelsFor(g.pathIds, field)

  // The group the rows on screen make up, and its own labeled shares. The
  // displayed rows sum to it in every drill-down case.
  const parentValue = atTopLevel ? 0 : displayGroups.reduce((s, g) => s + (Number(g.value) || 0), 0)
  const parentName = !selectedCat
    ? null
    : selectedNode
      ? pathLabel(selectedNode)
      : directNode
        ? `${pathLabel(directNode)} (not in a sub-category inside it)`
        : subId === OVERVIEW_SUB_UNASSIGNED
          ? `${selectedCat.name} (not in a sub-category)`
          : selectedCat.name
  const parentPathIds = selectedNode
    ? selectedNode.path.map(n => n.id)
    : directNode
      ? [...directNode.path.map(n => n.id), directNode.id]
      : []
  const parentShares = atTopLevel ? [] : shareLines(parentValue, (() => {
    const levels = levelsFor(parentPathIds, 'value')
    // The category's own share of itself is always 100%; leave it out.
    return selectedNode || directNode || subId === OVERVIEW_SUB_UNASSIGNED ? levels : levels.slice(0, 1)
  })())
  const parentProjected = atTopLevel ? 0 : displayGroups.reduce((s, g) => s + (Number(g.projectedMonthly) || 0), 0)

  // One level up from where you are.
  const upTarget = !selectedCat || subId == null
    ? null
    : selectedNode
      ? { sub: selectedNode.parent_id ?? null, name: selectedNode.path.length ? selectedNode.path[selectedNode.path.length - 1].name : selectedCat.name }
      : directNode
        ? { sub: directNode.id, name: directNode.name }
        : { sub: null, name: selectedCat.name }

  // Clicking a category or sub-category row opens it (its sub-categories, or
  // its holdings when nothing is nested inside). Holdings are the bottom.
  const drillTarget = (g) => {
    if (!selectedCat) return g.categoryId != null ? { cat: g.categoryId, sub: null } : null
    if (!g.isTicker && g.subId != null) return { cat: selectedCat.id, sub: g.subId }
    return null
  }

  // Table sort. The donut keeps value order (and each row keeps its donut
  // color), so re-sorting the table never reshuffles the chart.
  const [sort, setSort] = useState(() => normalizeSort(
    readStoredJson(OVERVIEW_SORT_STORAGE_KEY, null),
    OVERVIEW_SORT_KEYS,
    DEFAULT_OVERVIEW_SORT,
  ))
  const onSort = (key) => setSort(prev => {
    const next = nextSort(prev, key, { textKeys: ['name'] })
    writeStoredJson(OVERVIEW_SORT_STORAGE_KEY, next)
    return next
  })
  const colorByRow = new Map(displayGroups.map((g, i) => [g, DONUT_COLORS[i % DONUT_COLORS.length]]))
  const allocOf = g => (totalValue ? (Number(g.value) || 0) / totalValue * 100 : 0)
  const tableRows = sortRows(displayGroups, sort, {
    name: g => g.name,
    income: g => Number(g.ttmIncome) || 0,
    projected: g => Number(g.projectedMonthly) || 0,
    value: g => Number(g.value) || 0,
    gain: g => groupGain(g, returnMode).gain,
    target: g => (g.target_pct == null ? null : Number(g.target_pct)),
    allocation: allocOf,
    diff: g => (g.target_pct == null || !(Number(g.target_pct) > 0) ? null : allocOf(g) - Number(g.target_pct)),
  })
  const incomeTitle = income
    ? `Share of trailing-12-month dividend income (${income.start_date} to ${income.end_date}) from the positions held now. `
      + 'Recorded broker payments, plus the estimated run-rate prorated over days an account\'s imports do not cover yet. '
      + `Account total: ${fmt(incomeTotal)}.`
    : 'Trailing-12-month dividend income is not available for this view.'

  useEffect(() => {
    if (!displayGroups.length || !window.Plotly || !chartRef.current) return
    const labels = displayGroups.map(g => g.name)
    const values = displayGroups.map(g => g.value)
    const colors = displayGroups.map((_, i) => DONUT_COLORS[i % DONUT_COLORS.length])

    const traces = []

    if (showTargetRing) {
      const sliceLabels = [], sliceValues = [], sliceColors = [], sliceHovers = []
      const toRgba = (hex, a) => {
        const r = parseInt(hex.slice(1,3),16), g2 = parseInt(hex.slice(3,5),16), b = parseInt(hex.slice(5,7),16)
        return `rgba(${r},${g2},${b},${a})`
      }
      displayGroups.forEach((g, i) => {
        const color = DONUT_COLORS[i % DONUT_COLORS.length]
        const actualPct = totalValue ? (g.value / totalValue) * 100 : 0
        const targetPct = Number(g.target_pct) || 0
        const gap = Math.max(0, targetPct - actualPct)
        sliceLabels.push(g.name)
        sliceValues.push(actualPct)
        sliceColors.push(color)
        sliceHovers.push(`${g.name}: ${actualPct.toFixed(1)}% actual` + (targetPct ? ` (${targetPct}% target)` : ''))
        if (gap > 0) {
          sliceLabels.push(g.name + ' (under)')
          sliceValues.push(gap)
          sliceColors.push(toRgba(color, 0.25))
          sliceHovers.push(`${g.name}: ${gap.toFixed(1)}% under target`)
        }
      })
      traces.push({
        labels: sliceLabels, values: sliceValues,
        type: 'pie', hole: 0.55,
        marker: { colors: sliceColors, line: { color: chartTheme(isDark).surface, width: 1.5 } },
        textinfo: 'none',
        hovertemplate: '%{customdata}<extra></extra>',
        customdata: sliceHovers,
        sort: false,
      })
    } else {
      traces.push({
        labels, values,
        type: 'pie', hole: 0.55,
        marker: { colors },
        textinfo: 'none',
        hovertemplate: '%{label}: $%{value:,.2f}<br>%{percent}<extra></extra>',
        sort: false,
      })
    }

    const ct = chartTheme(isDark)
    const layout = {
      template: ct.template,
      paper_bgcolor: ct.surface, plot_bgcolor: ct.surface,
      margin: { l: 10, r: 10, t: 10, b: 10 },
      showlegend: false,
      height: 280, width: 280,
      annotations: [],
    }
    window.Plotly.newPlot(chartRef.current, traces, layout, { responsive: true, displayModeBar: false })
    return () => { if (chartRef.current) window.Plotly.purge(chartRef.current) }
  }, [displayGroups, showTargetRing, totalTarget, isDark])

  if (!groups || !groups.length) return null

  const selectStyle = {
    background: 'var(--border)', color: 'var(--text-strong)', border: '1px solid var(--border)',
    borderRadius: 6, padding: '0.3rem 0.5rem', fontSize: '0.8rem',
  }
  const canFilter = categories && categories.length > 0
  const isTotalMode = returnMode === 'total'

  return (
    <div className="portfolio-overview card" style={{ marginBottom: '1rem', padding: '0.75rem 1rem' }}>
      <h3 style={{ color: 'var(--accent-2)', margin: '0 0 0.75rem', fontSize: '1rem' }}>Portfolio</h3>
      <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', marginBottom: '0.75rem', flexWrap: 'wrap' }}>
        {canFilter && (
          <>
          <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem' }}>Category:</span>
          <select
            value={catId ?? ''}
            onChange={e => { const v = e.target.value; onFilterChange?.(v === '' ? null : Number(v), null) }}
            style={selectStyle}
          >
            <option value="">All categories</option>
            {categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          {selectedCat && tree && tree.ordered.length > 0 && (
            <>
              <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem' }}>Sub-category:</span>
              <select
                value={subId ?? ''}
                onChange={e => {
                  const v = e.target.value
                  const next = v === '' ? null : (isOverviewSubSpecial(v) ? v : Number(v))
                  onFilterChange?.(catId, next)
                }}
                style={selectStyle}
              >
                <option value="">All sub-categories</option>
                {tree.ordered.map(n => <option key={n.id} value={n.id}>{indentedName(n)}</option>)}
                {directNode && (
                  <option value={subId}>{directNode.name}: not in a sub-category inside it</option>
                )}
                {tree.unassigned.length > 0 && (
                  <option value={OVERVIEW_SUB_UNASSIGNED}>Not in a sub-category</option>
                )}
                <option value={OVERVIEW_SUB_ALL}>All holdings in {selectedCat.name}</option>
              </select>
            </>
          )}
          {parentShares.length > 0 && (
            <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem', fontWeight: 600 }}>
              {parentName}: {parentShares.map((line, i) => formatShare(line, i === 0 ? 2 : 1)).join(' · ')}
              {parentProjected > 0 ? ` · ${fmt(parentProjected)}/mo projected` : ''}
            </span>
          )}
          {upTarget && (
            <button
              onClick={() => onFilterChange?.(catId, upTarget.sub)}
              style={{ ...selectStyle, cursor: 'pointer', color: 'var(--accent-2)' }}
              title={`Up one level, to ${upTarget.name}`}
            >
              ↑ {upTarget.name}
            </button>
          )}
          {catId != null && (
            <button
              onClick={() => onFilterChange?.(null, null)}
              style={{ ...selectStyle, cursor: 'pointer', color: 'var(--accent-2)' }}
            >
              Clear
            </button>
          )}
          </>
        )}
        <span style={{ color: 'var(--text-dim)', fontSize: '0.8rem' }}>Gain:</span>
        <select
          value={isTotalMode ? 'total' : 'price'}
          onChange={e => onReturnModeChange?.(e.target.value === 'total' ? 'total' : 'price')}
          style={selectStyle}
          title="Price return counts share-price change only. Total return adds lifetime dividends received and gains already realized on shares that were sold."
        >
          <option value="price">Price return</option>
          <option value="total">Total return (with dividends)</option>
        </select>
      </div>
      <div style={{ display: 'flex', gap: '1.5rem', alignItems: 'flex-start' }}>
        <div ref={chartRef} style={{ width: 280, flexShrink: 0 }} />
        <div style={{ flex: 1, overflowX: 'auto', minWidth: 0 }}>
          <table style={{ width: '100%', fontSize: '0.85rem', borderCollapse: 'collapse' }}>
            <thead>
              <tr style={{ borderBottom: '1px solid var(--border)' }}>
                {[
                  { key: 'name', label: 'Name', align: 'left' },
                  { key: 'income', label: 'Income', tip: incomeTitle },
                  {
                    key: 'projected',
                    label: 'Projected',
                    tip: 'What the shares held now are projected to pay: per month on top, per year below (each holding’s own payout estimate).',
                  },
                  {
                    key: 'value',
                    label: 'Value/Invested',
                    tip: 'Top: current market value of the holdings. Bottom: invested amount (cost basis) for the shares currently held, using the selected basis mode.',
                  },
                  {
                    key: 'gain',
                    label: isTotalMode ? 'Gain (total return)' : 'Gain (price return)',
                    tip: isTotalMode
                      ? 'Price change + lifetime dividends received + gains realized on shares already sold.'
                      : 'Share-price change only — dividends received are excluded.',
                  },
                  ...(showTargetRing ? [{ key: 'target', label: 'Target' }] : []),
                  {
                    key: 'allocation',
                    label: 'Allocation',
                    tip: 'Share of the portfolio value; below the top level, also the share of each category and sub-category above it.',
                  },
                  ...(showTargetRing ? [{ key: 'diff', label: 'Diff' }] : []),
                ].map(column => (
                  <LotSortHeader
                    key={column.key}
                    column={column}
                    sort={sort}
                    onSort={onSort}
                    style={{ textAlign: column.align || 'right', padding: '0.4rem 0.5rem', color: 'var(--text-dim)' }}
                  />
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((g) => {
                const color = colorByRow.get(g) || DONUT_COLORS[0]
                const drill = canFilter ? drillTarget(g) : null
                const valueShares = shareLines(g.value, rowLevels(g, 'value'))
                const incomeShares = shareLines(g.ttmIncome, rowLevels(g, 'income'))
                const { gain, income, realized, pct: gainPct } = groupGain(g, returnMode)
                const alloc = totalValue ? ((g.value / totalValue) * 100) : 0
                const target = Number(g.target_pct) || 0
                const diff = showTargetRing && target > 0 ? alloc - target : null
                // Per-portfolio split only exists on Owner/aggregate holdings; a
                // regular portfolio never gets quantity_accounts, so ticker rows
                // there stay a plain share count with no ⓘ rollover.
                const accountSplit = g.isTicker ? sharesBreakdownTitle(g) : undefined
                const rowSubName = subId === OVERVIEW_SUB_ALL && g.pathIds?.length
                  ? g.pathIds.map(id => nodeFor(id)?.name).filter(Boolean).join(' › ')
                  : null
                const drillTitle = drill ? `Click to open ${g.name}` : undefined
                return (
                  <tr
                    key={`${g.isTicker ? 't' : 'g'}:${g.name}`}
                    className={drill ? 'po-drill-row' : undefined}
                    style={{ borderBottom: '1px solid var(--p-0a1628)' }}
                    onClick={drill ? () => onFilterChange?.(drill.cat, drill.sub) : undefined}
                    onKeyDown={drill ? (e) => {
                      if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault()
                        onFilterChange?.(drill.cat, drill.sub)
                      }
                    } : undefined}
                    tabIndex={drill ? 0 : undefined}
                    title={drillTitle}
                  >
                    <td style={{ padding: '0.5rem' }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
                        <span style={{ display: 'inline-block', width: 12, height: 12, borderRadius: '50%', background: color, flexShrink: 0 }} />
                        <div>
                          <div style={{ color: 'var(--text-strong)', fontWeight: 600 }}>
                            {g.name}
                            {drill && <span aria-hidden="true" className="po-drill-chevron">›</span>}
                          </div>
                          {g.isTicker ? (
                            <div
                              style={{
                                color: 'var(--text-dim)',
                                fontSize: '0.75rem',
                                cursor: accountSplit ? 'help' : undefined,
                              }}
                              title={accountSplit}
                            >
                              {formatOverviewShares(g.quantity)} share{Number(g.quantity) === 1 ? '' : 's'}
                              {accountSplit && (
                                <span aria-hidden="true" style={{ marginLeft: 4, opacity: 0.8 }}>ⓘ</span>
                              )}
                              {rowSubName && <span> · {rowSubName}</span>}
                            </div>
                          ) : (
                            <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem' }}>
                              {g.count} item{g.count !== 1 ? 's' : ''}
                            </div>
                          )}
                        </div>
                      </div>
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      {hasIncome ? (
                        <>
                          {incomeShares.map((line, lineIndex) => (
                            <div
                              key={line.label + lineIndex}
                              style={lineIndex === 0
                                ? { color: 'var(--text-strong)' }
                                : { color: 'var(--text-dim)', fontSize: '0.75rem' }}
                            >
                              {formatShare(line, lineIndex === 0 ? 2 : 1)}
                            </div>
                          ))}
                          <div
                            style={{ color: 'var(--text-dim)', fontSize: '0.7rem', cursor: g.ttmEstimated >= 0.005 ? 'help' : undefined }}
                            title={g.ttmEstimated >= 0.005
                              ? `${fmt(g.ttmIncome - g.ttmEstimated)} recorded + ${fmt(g.ttmEstimated)} estimated for days not yet imported`
                              : undefined}
                          >
                            {fmt(g.ttmIncome)} TTM{g.ttmEstimated >= 0.005 ? ` · ~${fmt(g.ttmEstimated)} est.` : ''}
                          </div>
                        </>
                      ) : (
                        <span style={{ color: 'var(--text-dim)' }}>—</span>
                      )}
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      {Number(g.projectedMonthly) > 0 || Number(g.projectedAnnual) > 0 ? (
                        <>
                          <div style={{ color: 'var(--text-strong)' }}>{fmt(g.projectedMonthly)}/mo</div>
                          <div style={{ color: 'var(--text-dim)', fontSize: '0.75rem' }}>{fmt(g.projectedAnnual)}/yr</div>
                        </>
                      ) : (
                        <span style={{ color: 'var(--text-dim)' }}>—</span>
                      )}
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      <div
                        style={{ color: 'var(--text-strong)', cursor: 'help' }}
                        title="Current market value of the holdings"
                        aria-label={`Current market value: ${fmt(g.value)}`}
                      >{fmt(g.value)}</div>
                      <div
                        style={{ color: 'var(--text-dim)', fontSize: '0.75rem', cursor: 'help' }}
                        title="Invested amount (cost basis) for the shares currently held, using the selected basis mode"
                        aria-label={`Invested amount (cost basis): ${fmt(g.invested)}`}
                      >{fmt(g.invested)}</div>
                    </td>
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      <div style={{ color: gain >= 0 ? 'var(--pos)' : 'var(--neg)' }}>{gain >= 0 ? '+' : ''}{fmt(gain)}</div>
                      <div style={{ color: gain >= 0 ? 'var(--pos)' : 'var(--neg)', fontSize: '0.75rem' }}>
                        {gain >= 0 ? '▲' : '▼'} {Math.abs(gainPct).toFixed(2)}%
                      </div>
                      {isTotalMode && (income > 0 || realized !== 0) && (
                        <div style={{ color: 'var(--text-dim)', fontSize: '0.7rem' }}>
                          incl. {fmt(income)} divs{realized !== 0 ? ` · ${fmt(realized)} realized` : ''}
                        </div>
                      )}
                    </td>
                    {showTargetRing && (
                      <td style={{ textAlign: 'right', padding: '0.5rem', color: 'var(--text-dim)' }}>
                        {target > 0 ? `${target.toFixed(0)}%` : '—'}
                      </td>
                    )}
                    <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                      {valueShares.length ? valueShares.map((line, lineIndex) => (
                        <div
                          key={line.label + lineIndex}
                          style={lineIndex === 0
                            ? { color: 'var(--text-strong)' }
                            : { color: 'var(--text-dim)', fontSize: '0.75rem' }}
                        >
                          {formatShare(line, lineIndex === 0 ? 2 : 1)}
                        </div>
                      )) : <span style={{ color: 'var(--text-dim)' }}>—</span>}
                    </td>
                    {showTargetRing && (
                      <td style={{ textAlign: 'right', padding: '0.5rem' }}>
                        {diff != null ? (
                          <div style={{ color: diff >= 0 ? 'var(--pos)' : 'var(--neg)', fontWeight: 600 }}>
                            {diff >= 0 ? '+' : ''}{diff.toFixed(1)}%
                          </div>
                        ) : (
                          <span style={{ color: 'var(--text-dim)' }}>—</span>
                        )}
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

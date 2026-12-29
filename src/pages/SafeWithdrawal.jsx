import React, { useState, useEffect, useMemo, useRef } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'
import usePlanningIncome from '../utils/usePlanningIncome'
import { buildSubcategoryTree, holdingInSubcategories } from '../utils/categoryHierarchy'

const fmt = v => formatMoney(v)
const fmtDate = v => v || '\u2014'
const clamp = (v, min = 0, max = 1) => Math.min(max, Math.max(min, v))

function MetricCard({ label, value, valueColor }) {
  return (
    <div className="summary-card">
      <div className="summary-label">{label}</div>
      <div className="summary-value" style={valueColor ? { color: valueColor } : undefined}>{value ?? '\u2014'}</div>
    </div>
  )
}

export default function SafeWithdrawal() {
  const pf = useProfileFetch()
  const { selection, basisMode } = useProfile()
  const [storedRows, setRows] = useState([])
  // Income from the Dividend Calendar's next twelve months, as on the Dashboard.
  const rows = usePlanningIncome(storedRows)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [sortCol, setSortCol] = useState(null)
  const [sortAsc, setSortAsc] = useState(false)
  const [selCats, setSelCats] = useState([])
  const [selSubs, setSelSubs] = useState([])
  const [catOpen, setCatOpen] = useState(false)
  const [pct, setPct] = useState(8)
  const catRef = useRef(null)

  // Close dropdown on outside click
  useEffect(() => {
    const handler = e => { if (catRef.current && !catRef.current.contains(e.target)) setCatOpen(false) }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [])

  useEffect(() => {
    setLoading(true)
    setError(null)
    pf('/api/holdings')
      .then(r => r.json())
      .then(data => {
        if (data.error) throw new Error(data.error)
        setRows(data)
      })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [selection, basisMode])

  const allComputed = useMemo(() => rows.map(r => {
    const cost = r.purchase_value || 0
    const monthlyDiv = r.approx_monthly_income || 0
    const monthlyNotReinvested = r.monthly_income_not_reinvested || 0
    const hasDividend = monthlyDiv > 0
    const cashIncomeRatio = hasDividend ? clamp(monthlyNotReinvested / monthlyDiv) : 0
    const cashCost = cost * cashIncomeRatio
    const yieldOnCost = cost > 0 ? ((r.estim_payment_per_year || 0) / cost) * 100 : 0
    const sustainable = hasDividend && yieldOnCost >= pct
    const rate = pct / 100
    return {
      ticker: r.ticker,
      category: r.category || r.classification_type || '',
      subcategory_id: r.subcategory_id ?? null,
      subcategory: r.subcategory || '',
      // The holding's chain of sub-categories, top first (they nest to any depth).
      subcategory_path_ids: Array.isArray(r.subcategory_path_ids) ? r.subcategory_path_ids : [],
      subcategory_path: Array.isArray(r.subcategory_path) ? r.subcategory_path : [],
      frequency: r.div_frequency || '',
      purchase_date: r.purchase_date || '',
      price_paid: r.price_paid || 0,
      current_price: r.current_price || 0,
      quantity: r.quantity || 0,
      est_monthly_div: monthlyDiv,
      monthly_not_reinvested: monthlyNotReinvested,
      monthly_reinvested: Math.max(0, monthlyDiv - monthlyNotReinvested),
      cost,
      cash_cost_after_drip: cashCost,
      annual_div: r.estim_payment_per_year || 0,
      yield_on_cost: yieldOnCost,
      current_yield: (r.current_annual_yield || 0) * 100,
      w8_weekly: hasDividend ? cost * rate / 52 : 0,
      w8_monthly: hasDividend ? cost * rate / 12 : 0,
      w8_annually: hasDividend ? cost * rate : 0,
      status: !hasDividend ? 'No Distribution' : sustainable ? 'Sustainable' : 'Distribution rate too low',
    }
  }), [rows, pct])

  const categoryList = useMemo(() => {
    // Category names with the sub-categories actually present in the holdings,
    // including every level above a holding's own sub-category, listed as a
    // tree (each with its depth for indenting).
    const byName = new Map()
    allComputed.forEach(r => {
      if (!r.category) return
      let entry = byName.get(r.category)
      if (!entry) { entry = { name: r.category, subs: new Map() }; byName.set(r.category, entry) }
      const ids = r.subcategory_path_ids.length ? r.subcategory_path_ids : (r.subcategory_id != null ? [r.subcategory_id] : [])
      const names = r.subcategory_path.length ? r.subcategory_path : (r.subcategory ? [r.subcategory] : [])
      ids.forEach((id, i) => {
        if (names[i]) entry.subs.set(id, { id, name: names[i], parent_id: i > 0 ? ids[i - 1] : null })
      })
    })
    return [...byName.values()]
      .map(e => ({ name: e.name, subs: buildSubcategoryTree([...e.subs.values()]).ordered }))
      .sort((a, b) => a.name.localeCompare(b.name))
  }, [allComputed])

  const computed = useMemo(() => {
    if (selCats.length === 0 && selSubs.length === 0) return allComputed
    // A selected sub-category also brings in the ones nested inside it.
    return allComputed.filter(r => selCats.includes(r.category) || holdingInSubcategories(r, selSubs))
  }, [allComputed, selCats, selSubs])

  const totals = useMemo(() => {
    const totalCost = computed.reduce((s, r) => s + r.cost, 0)
    const totalAnnualDiv = computed.reduce((s, r) => s + r.annual_div, 0)
    const totalMonthlyDiv = computed.reduce((s, r) => s + r.est_monthly_div, 0)
    const totalMonthlyDrip = computed.reduce((s, r) => s + r.monthly_reinvested, 0)
    const totalCashCostAfterDrip = computed.reduce((s, r) => s + r.cash_cost_after_drip, 0)
    const hasDrip = totalMonthlyDrip > 0.005
    const freeCashMonthly = hasDrip
      ? Math.max(0, totalMonthlyDiv - totalMonthlyDrip)
      : totalMonthlyDiv
    const freeCashWeekly = freeCashMonthly * 12 / 52
    const freeCashAnnually = freeCashMonthly * 12
    const rate = pct / 100
    const withdrawalCost = hasDrip ? totalCashCostAfterDrip : totalCost
    const withdrawalAnnually = withdrawalCost * rate
    const withdrawalMonthly = withdrawalAnnually / 12
    const withdrawalWeekly = withdrawalAnnually / 52
    const cashRemainingWeekly = Math.max(0, freeCashWeekly - withdrawalWeekly)
    const cashRemainingMonthly = Math.max(0, freeCashMonthly - withdrawalMonthly)
    const cashRemainingAnnually = Math.max(0, freeCashAnnually - withdrawalAnnually)
    return {
      has_drip: hasDrip,
      est_monthly_div: totalMonthlyDiv,
      drip_monthly: totalMonthlyDrip,
      w8_weekly: computed.reduce((s, r) => s + r.w8_weekly, 0),
      w8_monthly: computed.reduce((s, r) => s + r.w8_monthly, 0),
      w8_annually: computed.reduce((s, r) => s + r.w8_annually, 0),
      free_cash_weekly: freeCashWeekly,
      free_cash_monthly: freeCashMonthly,
      free_cash_annually: freeCashAnnually,
      withdrawal_weekly: withdrawalWeekly,
      withdrawal_monthly: withdrawalMonthly,
      withdrawal_annually: withdrawalAnnually,
      cash_remaining_weekly: cashRemainingWeekly,
      cash_remaining_monthly: cashRemainingMonthly,
      cash_remaining_annually: cashRemainingAnnually,
      no_cash_left_weekly: freeCashWeekly > 0 && freeCashWeekly - withdrawalWeekly <= 0,
      no_cash_left_monthly: freeCashMonthly > 0 && freeCashMonthly - withdrawalMonthly <= 0,
      no_cash_left_annually: freeCashAnnually > 0 && freeCashAnnually - withdrawalAnnually <= 0,
      no_cash_left: freeCashMonthly > 0 && freeCashMonthly - withdrawalMonthly <= 0,
      break_even_pct: totalCost > 0 ? (totalAnnualDiv / totalCost) * 100 : 0,
    }
  }, [computed, pct])

  const handleSort = key => {
    if (sortCol === key) setSortAsc(a => !a)
    else { setSortCol(key); setSortAsc(true) }
  }

  const sorted = useMemo(() => {
    if (!sortCol) return computed
    return [...computed].sort((a, b) => {
      let va = a[sortCol], vb = b[sortCol]
      if (typeof va === 'string') va = va.toLowerCase()
      if (typeof vb === 'string') vb = vb.toLowerCase()
      if (va < vb) return sortAsc ? -1 : 1
      if (va > vb) return sortAsc ? 1 : -1
      return 0
    })
  }, [computed, sortCol, sortAsc])

  const columns = [
    { key: 'ticker',         label: 'Ticker' },
    { key: 'category',       label: 'Category' },
    { key: 'frequency',      label: 'Frequency' },
    { key: 'purchase_date',  label: 'Purchase Date', fmt: fmtDate },
    { key: 'price_paid',     label: 'Purchase Price', fmt, align: 'right' },
    { key: 'current_price',  label: 'Current Price',  fmt, align: 'right' },
    { key: 'quantity',       label: 'Quantity',      fmt: v => Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 4 }), align: 'right' },
    { key: 'est_monthly_div',label: 'Est Monthly Div', fmt, align: 'right' },
    { key: 'yield_on_cost',  label: 'Yield on Cost',  fmt: v => `${Number(v).toFixed(2)}%`, align: 'right' },
    { key: 'current_yield',  label: 'Current Yield',  fmt: v => `${Number(v).toFixed(2)}%`, align: 'right' },
    { key: 'w8_weekly',      label: `${pct}% Cost / Week`,  fmt, align: 'right' },
    { key: 'w8_monthly',     label: `${pct}% Cost / Month`, fmt, align: 'right' },
    { key: 'w8_annually',    label: `${pct}% Cost / Year`,  fmt, align: 'right' },
    { key: 'status',         label: 'Status', fmt: v => v || '', color: v => v === 'Sustainable' ? '#4ade80' : v ? '#ff6b6b' : undefined },
  ]

  const arrow = key => sortCol === key ? (sortAsc ? ' \u25B4' : ' \u25BE') : ''

  return (
    <div className="page">
      <h1>Safe Withdrawal Amount</h1>
      <p style={{ color: 'var(--text-dim)', marginTop: '-1rem', marginBottom: '1.25rem', fontSize: '0.85rem' }}>
        Estimates dividend cash left after DRIP and a {pct}% withdrawal target based on purchase cost.
      </p>

      {loading && <p>Loading...</p>}
      {error && <p style={{ color: 'var(--neg)' }}>{error}</p>}

      {!loading && !error && (
        <>
          {categoryList.length > 0 && (
            <div className="growth-filters" style={{ marginBottom: '1rem' }}>
              <div className="growth-filter-group" style={{ position: 'relative' }} ref={catRef}>
                <label>Categories</label>
                <button className="btn btn-secondary" style={{ padding: '0.4rem 0.75rem', fontSize: '0.85rem', minWidth: '140px', textAlign: 'left' }}
                  onClick={() => setCatOpen(o => !o)}>
                  {selCats.length === 0 && selSubs.length === 0
                    ? 'All Holdings'
                    : `${selCats.length + selSubs.length} selected`}
                  <span style={{ float: 'right', marginLeft: '0.5rem' }}>{catOpen ? '\u25B4' : '\u25BE'}</span>
                </button>
                {catOpen && (
                  <div className="growth-cat-dropdown">
                    <label className="growth-cat-option" style={{ borderBottom: '1px solid var(--border)', paddingBottom: '0.4rem', marginBottom: '0.2rem' }}>
                      <input type="checkbox" checked={selCats.length === 0 && selSubs.length === 0}
                        onChange={() => { setSelCats([]); setSelSubs([]) }} />
                      <span>All Holdings</span>
                    </label>
                    {categoryList.map(c => {
                      const catChecked = selCats.includes(c.name)
                      return (
                        <React.Fragment key={c.name}>
                          <label className="growth-cat-option">
                            <input type="checkbox" checked={catChecked}
                              onChange={e => {
                                if (e.target.checked) {
                                  // Selecting the whole category supersedes any of its
                                  // sub-category selections, so clear those.
                                  const subIds = c.subs.map(s => String(s.id))
                                  setSelCats(prev => [...prev, c.name])
                                  setSelSubs(prev => prev.filter(id => !subIds.includes(id)))
                                } else {
                                  setSelCats(prev => prev.filter(n => n !== c.name))
                                }
                              }} />
                            <span>{c.name}</span>
                          </label>
                          {c.subs.map(s => (
                            <label key={`sub-${s.id}`} className="growth-cat-option"
                              style={{ paddingLeft: `${1.4 + (Number(s.depth) || 0) * 1.1}rem`, opacity: catChecked ? 0.5 : 1 }}>
                              <input type="checkbox" disabled={catChecked}
                                checked={catChecked || selSubs.includes(String(s.id))}
                                onChange={e => {
                                  if (e.target.checked) setSelSubs(prev => [...prev, String(s.id)])
                                  else setSelSubs(prev => prev.filter(id => id !== String(s.id)))
                                }} />
                              <span>{s.name}</span>
                            </label>
                          ))}
                        </React.Fragment>
                      )
                    })}
                  </div>
                )}
              </div>
              <div className="growth-filter-group">
                <label>Percent of Cost</label>
                <select className="btn btn-secondary" style={{ padding: '0.4rem 0.75rem', fontSize: '0.85rem' }}
                  value={pct} onChange={e => setPct(Number(e.target.value))}>
                  {Array.from({ length: 30 }, (_, i) => i + 1).map(n => (
                    <option key={n} value={n}>{n}%</option>
                  ))}
                </select>
              </div>
            </div>
          )}

          <div className="summary-strip">
            <MetricCard label={totals.has_drip ? 'Monthly Dividend Estimate Before DRIP' : 'Monthly Dividend Estimate'} value={fmt(totals.est_monthly_div)} />
            {totals.has_drip && (
              <MetricCard label="Monthly Dividends Reinvested by DRIP" value={fmt(totals.drip_monthly)} />
            )}
            <MetricCard label={totals.has_drip ? 'Yearly Cash Available After DRIP Before Withdrawal' : 'Yearly Cash Available Before Withdrawal'} value={fmt(totals.free_cash_annually)} />
            <MetricCard label={totals.has_drip ? 'Monthly Cash Available After DRIP Before Withdrawal' : 'Monthly Cash Available Before Withdrawal'} value={fmt(totals.free_cash_monthly)} />
            <MetricCard label={totals.has_drip ? 'Weekly Cash Available After DRIP Before Withdrawal' : 'Weekly Cash Available Before Withdrawal'} value={fmt(totals.free_cash_weekly)} />
            <MetricCard label={`${pct}% of Cost Withdrawn Yearly`} value={fmt(totals.withdrawal_annually)} />
            <MetricCard label={`${pct}% of Cost Withdrawn Monthly`} value={fmt(totals.withdrawal_monthly)} />
            <MetricCard label={`${pct}% of Cost Withdrawn Weekly`} value={fmt(totals.withdrawal_weekly)} />
            <MetricCard label={totals.has_drip ? 'Yearly Cash Left After DRIP and Withdrawal' : 'Yearly Cash Left After Withdrawal'} value={fmt(totals.cash_remaining_annually)} valueColor={totals.no_cash_left_annually ? '#ff6b6b' : undefined} />
            <MetricCard label={totals.has_drip ? 'Monthly Cash Left After DRIP and Withdrawal' : 'Monthly Cash Left After Withdrawal'} value={fmt(totals.cash_remaining_monthly)} valueColor={totals.no_cash_left_monthly ? '#ff6b6b' : undefined} />
            <MetricCard label={totals.has_drip ? 'Weekly Cash Left After DRIP and Withdrawal' : 'Weekly Cash Left After Withdrawal'} value={fmt(totals.cash_remaining_weekly)} valueColor={totals.no_cash_left_weekly ? '#ff6b6b' : undefined} />
            {totals.no_cash_left && (
              <MetricCard label="Cash Status" value="No more cash left to withdraw" valueColor="#ff6b6b" />
            )}
            <MetricCard label="Break-even % (Portfolio YoC)"
              value={`${totals.break_even_pct.toFixed(2)}%`}
              valueColor={pct > totals.break_even_pct ? '#ff6b6b' : '#4ade80'} />
          </div>

          <div className="sticky-table-wrap" style={{ marginTop: '1rem' }}>
            <table>
              <thead>
                <tr>
                  {columns.map(col => (
                    <th key={col.key}
                        style={col.align ? { textAlign: col.align } : undefined}
                        onClick={() => handleSort(col.key)}>
                      {col.label}{arrow(col.key)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sorted.map((row, i) => (
                  <tr key={row.ticker + i}>
                    {columns.map(col => {
                      const val = row[col.key]
                      const style = {}
                      if (col.align) style.textAlign = col.align
                      if (col.color) { const c = col.color(val); if (c) style.color = c }
                      return (
                        <td key={col.key} style={Object.keys(style).length ? style : undefined}>
                          {col.fmt ? col.fmt(val) : val}
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr style={{ fontWeight: 700, background: 'var(--border)' }}>
                  <td colSpan={7} style={{ textAlign: 'right' }}>Totals</td>
                  <td style={{ textAlign: 'right' }}>{fmt(totals.est_monthly_div)}</td>
                  <td></td>
                  <td></td>
                  <td style={{ textAlign: 'right' }}>{fmt(totals.w8_weekly)}</td>
                  <td style={{ textAlign: 'right' }}>{fmt(totals.w8_monthly)}</td>
                  <td style={{ textAlign: 'right' }}>{fmt(totals.w8_annually)}</td>
                  <td></td>
                </tr>
              </tfoot>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

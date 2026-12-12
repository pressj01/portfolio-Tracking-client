import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'
import { sortByValue } from '../utils/lotTableSort'
import NotFinancialAdviceNotice from '../components/NotFinancialAdviceNotice'

// Distribution Health: for every held option-income fund and closed-end fund,
// is the distribution being earned or paid out of capital? Backed by
// GET /api/distribution-health (backend/distribution_health.py).

const STATUS = {
  uncovered: { label: 'Uncovered', color: 'var(--neg-2)', note: 'Earned under half the payout, or the payout was cut 20%+' },
  watch: { label: 'Watch', color: 'var(--p-ff9800)', note: 'Earned most but not all of it, cut lately, or negative UNII' },
  covered: { label: 'Covered', color: 'var(--p-4caf50)', note: 'Total return at least matched the payout' },
  unknown: { label: 'Not enough data', color: 'var(--text-muted)', note: 'Too little history to judge' },
}
const KIND_LABEL = { cef: 'CEF', option_income: 'Option income' }

const STATUS_RANK = { uncovered: 0, watch: 1, covered: 2, unknown: 3 }
const windowOf = (f, long) => {
  const ws = f.windows || []
  if (long) return ws.length > 1 ? ws[ws.length - 1] : null
  return ws.find(w => w.label === '1Y') || null
}

// Sortable columns. Numbers open highest first; text and status open A–Z /
// worst first. Blank values stay at the bottom either way (sortByValue).
const COLUMNS = [
  { key: 'fund', label: 'Fund', type: 'string', value: f => f.ticker },
  { key: 'status', label: 'Status', type: 'number', first: 'asc', value: f => STATUS_RANK[f.status] ?? 4 },
  { key: 'yield', label: 'Yield', type: 'number', value: f => f.ttm_yield, title: 'Trailing-12-month distributions over the current price' },
  { key: 'payout', label: 'Payout change', type: 'number', value: f => f.ttm_change, title: 'Payout per share, last 12 months vs the 12 before, and the cut record' },
  { key: 'cov1', label: '1Y coverage', type: 'number', value: f => windowOf(f, false)?.coverage, title: "Last year's total return as a share of last year's distributions" },
  { key: 'covLong', label: 'Long-run coverage', type: 'number', value: f => windowOf(f, true)?.coverage, title: 'The same over the longest window available (3 or 5 years, annualized)' },
  { key: 'cef', label: 'CEF details', type: 'number', value: f => f.cef?.premium_discount, title: 'Sorts by premium / discount to NAV' },
  { key: 'income', label: 'Income', type: 'number', value: f => f.annual_income, title: 'Estimated yearly income from this holding' },
  { key: 'why', label: 'Why', sortable: false },
]

const pct = (v, digits = 1) => (v == null ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(digits)}%`)
const plainPct = (v, digits = 1) => (v == null ? '—' : `${Number(v).toFixed(digits)}%`)

function CoverageCell({ w }) {
  if (!w || w.coverage == null) return <span style={{ color: 'var(--text-muted)' }}>—</span>
  const color = w.coverage >= 1 ? 'var(--p-4caf50)' : w.coverage >= 0.5 ? 'var(--p-ff9800)' : 'var(--neg-2)'
  const title = [
    `${w.label} on ${w.source === 'nav' ? 'NAV (CEF Connect)' : 'price, distributions reinvested'}`,
    `Total return ${pct(w.total_return)} a year vs distributions ${plainPct(w.distribution_yield)} a year`,
    w.price_change != null ? `Price change ${pct(w.price_change)} a year` : null,
    `Paid from capital (est.): ${plainPct(w.paid_from_capital)} a year`,
  ].filter(Boolean).join('\n')
  return (
    <span title={title}>
      <strong style={{ color }}>{(Math.max(w.coverage, 0) * 100).toFixed(0)}%</strong>
      {w.paid_from_capital > 0 && (
        <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>{plainPct(w.paid_from_capital)} from capital</div>
      )}
    </span>
  )
}

function PayoutCell({ f }) {
  const c = f.cuts || {}
  let record = '—'
  if (c.variable) record = `Variable (±${c.variation_pct}%)`
  else if (c.variable === false) record = c.cuts ? `${c.cuts} cut${c.cuts > 1 ? 's' : ''}, largest ${c.largest_cut_pct}%` : 'No cuts'
  return (
    <span>
      <span style={{ color: f.ttm_change == null ? 'var(--text-muted)' : f.ttm_change <= -5 ? 'var(--neg-2)' : f.ttm_change >= 5 ? 'var(--p-4caf50)' : 'var(--text)' }}
        title="Payout per share over the last 12 months vs the 12 months before">
        {pct(f.ttm_change, 0)}
      </span>
      <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }} title="Cuts among regular payouts in the last 24 months; variable payers change every payment, so cuts aren't counted">
        {record}
      </div>
    </span>
  )
}

export default function DistributionHealth() {
  const pf = useProfileFetch()
  const { selection } = useProfile()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [filter, setFilter] = useState('all')
  const [sort, setSort] = useState(null) // null = the server's order (worst status, then income)

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    pf('/api/distribution-health')
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load() }, [load, selection?.id])

  const funds = useMemo(() => {
    const rows = (data?.funds || []).filter(f => filter === 'all' || f.kind === filter)
    const col = sort && COLUMNS.find(c => c.key === sort.key)
    return col ? sortByValue(rows, { valueOf: col.value, type: col.type, direction: sort.direction }) : rows
  }, [data, filter, sort])
  const clickSort = col => {
    if (col.sortable === false) return
    setSort(cur => (cur?.key === col.key
      ? { key: col.key, direction: cur.direction === 'asc' ? 'desc' : 'asc' }
      : { key: col.key, direction: col.first || (col.type === 'number' ? 'desc' : 'asc') }))
  }
  const s = data?.summary
  // Header cells stick to the top of the table's own scroll area (the shared
  // .sticky-table-wrap), with a solid fill so rows don't show through.
  const th = {
    textAlign: 'left', padding: '6px 8px', color: 'var(--text-dim-2)', fontWeight: 600, fontSize: '0.75rem',
    whiteSpace: 'nowrap', position: 'sticky', top: 0, zIndex: 2, background: 'var(--surface-sunken, var(--surface))',
    borderBottom: '1px solid var(--grid-line)', userSelect: 'none',
  }
  const td = { padding: '6px 8px', fontSize: '0.8rem', verticalAlign: 'top' }

  return (
    <div className="page" style={{ padding: '1rem' }}>
      <h1 style={{ color: 'var(--accent)', margin: '0 0 0.25rem' }}>Distribution Health</h1>
      <p style={{ color: 'var(--text-dim)', margin: '0 0 0.75rem', fontSize: '0.85rem', maxWidth: 980 }}>
        For each option-income fund and closed-end fund you hold: is the distribution being earned, or paid out of the
        fund&rsquo;s capital? Coverage compares total return with the distributions over the same years: at 100% or
        more the fund earned its payout; below that, the gap came out of capital and shows up as a falling price or NAV.
      </p>
      <NotFinancialAdviceNotice />

      {loading && <p style={{ color: 'var(--accent-2)' }}>Loading price and distribution history for your funds…</p>}
      {error && <p style={{ color: 'var(--neg-2)' }}>{error}</p>}

      {data && !loading && (
        <>
          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', margin: '0.75rem 0' }}>
            {['uncovered', 'watch', 'covered', 'unknown'].map(k => (
              <div key={k} className="card" style={{ flex: 1, minWidth: 170, padding: '0.6rem 0.8rem', borderLeft: `3px solid ${STATUS[k].color}` }} title={STATUS[k].note}>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)' }}>{STATUS[k].label}</div>
                <div style={{ fontSize: '1.4rem', fontWeight: 700, color: STATUS[k].color }}>{s?.[k] ?? 0}</div>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                  {formatMoney(s?.income?.[k] || 0)} a year of income
                </div>
              </div>
            ))}
          </div>

          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', marginBottom: '0.5rem', fontSize: '0.8rem', color: 'var(--text-muted)' }}>
            Show
            {[['all', 'All'], ['option_income', 'Option income'], ['cef', 'CEFs']].map(([k, label]) => (
              <button key={k} type="button" className={`btn ${filter === k ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setFilter(k)}>
                {label}
              </button>
            ))}
            <button type="button" className="btn btn-secondary" onClick={load} style={{ marginLeft: 'auto' }}>Refresh</button>
          </div>

          {funds.length === 0 ? (
            <div className="card" style={{ padding: '1rem', color: 'var(--text-muted)' }}>
              No option-income funds or closed-end funds in this portfolio.
            </div>
          ) : (
            <div className="sticky-table-wrap" style={{ maxHeight: 'calc(100vh - 220px)' }}>
              <table style={{ width: '100%', borderCollapse: 'separate', borderSpacing: 0 }}>
                <thead>
                  <tr>
                    {COLUMNS.map(col => {
                      const active = sort?.key === col.key
                      const sortable = col.sortable !== false
                      return (
                        <th key={col.key} style={{ ...th, cursor: sortable ? 'pointer' : 'default', color: active ? 'var(--accent-2)' : th.color }}
                          title={sortable ? `${col.title ? col.title + '. ' : ''}Click to sort` : col.title}
                          aria-sort={active ? (sort.direction === 'asc' ? 'ascending' : 'descending') : undefined}
                          onClick={() => clickSort(col)}>
                          {col.label}{active ? (sort.direction === 'asc' ? ' ▲' : ' ▼') : ''}
                        </th>
                      )
                    })}
                  </tr>
                </thead>
                <tbody>
                  {funds.map(f => {
                    const st = STATUS[f.status] || STATUS.unknown
                    const w1 = (f.windows || []).find(w => w.label === '1Y')
                    const wl = (f.windows || []).length > 1 ? f.windows[f.windows.length - 1] : null
                    const c = f.cef
                    return (
                      <tr key={f.ticker} style={{ borderBottom: '1px solid var(--grid-line)' }}>
                        <td style={td}>
                          <strong>{f.ticker}</strong> <span style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>{KIND_LABEL[f.kind]}</span>
                          <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)', maxWidth: 220 }}>{f.name}</div>
                        </td>
                        <td style={{ ...td, color: st.color, fontWeight: 700, whiteSpace: 'nowrap' }} title={st.note}>{st.label}</td>
                        <td style={td}>
                          {plainPct(f.ttm_yield)}
                          {f.frequency && <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>{f.frequency}</div>}
                        </td>
                        <td style={td}><PayoutCell f={f} /></td>
                        <td style={td}><CoverageCell w={w1} /></td>
                        <td style={td}>
                          <CoverageCell w={wl} />
                          {wl && <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>{wl.label}</div>}
                        </td>
                        <td style={{ ...td, fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                          {c ? (
                            <>
                              <div title="Market price vs NAV">{c.premium_discount == null ? '—' : `${c.premium_discount > 0 ? 'Premium' : 'Discount'} ${Math.abs(c.premium_discount).toFixed(1)}%`}</div>
                              {c.unii_per_share != null && (
                                <div title="Undistributed net investment income per share; negative means it has paid out more than it earned" style={{ color: c.unii_per_share < 0 ? 'var(--p-ff9800)' : undefined }}>
                                  UNII {formatMoney(c.unii_per_share, { digits: 4 })}
                                </div>
                              )}
                              {c.managed_distribution && <div title="Pays a set rate regardless of earnings; return of capital is common">Managed distribution</div>}
                            </>
                          ) : '—'}
                        </td>
                        <td style={{ ...td, whiteSpace: 'nowrap' }}>{formatMoney(f.annual_income || 0)}</td>
                        <td style={{ ...td, fontSize: '0.72rem', color: 'var(--text-dim)', maxWidth: 320 }}>
                          {(f.reasons || []).join(' · ')}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
          <p style={{ fontSize: '0.72rem', color: 'var(--text-muted)', marginTop: '0.6rem', maxWidth: 980, lineHeight: 1.5 }}>
            CEFs are measured on NAV from CEF Connect; option-income ETFs on price with distributions reinvested (an ETF&rsquo;s
            price tracks its NAV closely). &ldquo;From capital&rdquo; is an estimate: the part of the payout that total return didn&rsquo;t
            cover. Issuers&rsquo; return-of-capital notices aren&rsquo;t loaded, and ROC from a tax point of view can differ. A bad
            year for markets makes most funds look uncovered over 1 year, so weigh the long-run column more.
          </p>
        </>
      )}
    </div>
  )
}

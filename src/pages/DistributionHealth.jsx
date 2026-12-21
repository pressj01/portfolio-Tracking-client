import DistributionRating, { DistributionTerm } from '../components/DistributionRating'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'
import DistributionSortHeader from '../components/DistributionSortHeader'
import useTableSort from '../utils/useTableSort'
// Distribution Health tab of the Distributions page: for every held
// option-income fund and closed-end fund, is the distribution being earned or
// paid out of capital? Backed by GET /api/distribution-health
// (backend/distribution_health.py). It reads the selected portfolio's
// holdings; a Portfolio Builder model on the Distributions page doesn't apply.

const STATUS = {
  uncovered: { label: 'Uncovered', color: 'var(--neg-2)' },
  watch: { label: 'Watch', color: 'var(--p-ff9800)' },
  covered: { label: 'Covered', color: 'var(--p-4caf50)' },
  unknown: { label: 'Not enough data', color: 'var(--text-muted)' },
}
const KIND_LABEL = { cef: 'CEF', option_income: 'Option income' }

const NAV = 'Net asset value (NAV) is the value of fund assets minus liabilities per share. A discount means shares trade below NAV. A premium means they trade above it.'
const UNII = 'Undistributed net investment income per share. A negative balance means the fund has distributed more net investment income than it earned after expenses.'
const MANAGED = 'The fund follows a payout policy that can keep distributions steady even when earnings vary.'
const STATUS_RANK = { uncovered: 0, watch: 1, covered: 2, unknown: 3 }
const windowOf = (f, long) => {
  const ws = f.windows || []
  if (long) return ws.find(w => w.label === '5Y' || w.label === '3Y')
  return ws.find(w => w.days != null) || ws.find(w => w.label === '1Y')
}

// Columns for the shared Distributions table sorting (useTableSort +
// DistributionSortHeader): first click ascending, again to reverse, blanks
// stay at the bottom. Why isn't sortable.
const COLUMNS = [
  { tip: 'The ticker, type and name of the fund you hold. A dash in this table means the measure is unavailable or does not apply.', key: 'fund', label: 'Fund', type: 'string', text: true, value: f => f.ticker },
  { key: 'status', label: 'Status', type: 'number', text: true, value: f => STATUS_RANK[f.status] ?? 4, tip: 'The payout rating combines total return, changes in payouts and available fund income data. Sort ascending to see Uncovered first.' },
  { key: 'yield', label: 'Yield', type: 'number', value: f => f.ttm_yield, tip: 'Distributions per share over the last 12 months divided by the current share price. The label below shows how often the fund pays.' },
  { key: 'payout', label: 'Payout change', type: 'number', value: f => f.ttm_change, tip: 'Payout per share, last 12 months vs the 12 before, and the cut record.' },
  { key: 'cov1', label: 'Recent coverage', type: 'number', value: f => windowOf(f, false)?.coverage, tip: 'Total return divided by distribution yield over the past year or the available shorter period. At 100% the return matched the payout. Zero can also mean a negative return.' },
  { key: 'covLong', label: 'Long-run coverage', type: 'number', value: f => windowOf(f, true)?.coverage, tip: 'Annualized total return divided by annualized distribution yield over three or five years. A dash means there is no qualifying long-term history.' },
  // Its sort value comes from the field picked in the header (CEF_SORT_FIELDS).
  { key: 'cef', label: 'CEF details', type: 'number', text: true, value: f => f.cef?.premium_discount },
  { key: 'income', label: 'Income', type: 'number', value: f => f.annual_income, tip: 'Estimated yearly income from this holding.' },
]

// What the CEF details column sorts by. Funds that aren't CEFs have no value
// and stay at the bottom either way.
const CEF_SORT_FIELDS = {
  discount: { label: 'Discount', tip: 'premium / discount to NAV (most negative = deepest discount)', value: f => f.cef?.premium_discount },
  unii: { label: 'UNII', tip: 'UNII per share (negative = paying out more income than earned)', value: f => f.cef?.unii_per_share },
  managed: { label: 'Managed', tip: 'managed distribution (ascending puts funds without one first)', value: f => (f.cef ? (f.cef.managed_distribution ? 1 : 0) : null) },
  roc: { label: 'Return of capital', tip: 'reported return of capital as a share of the last 12 months of payouts', value: f => f.reported_sources?.roc_pct },
}

const pct = (v, digits = 1) => (v == null ? '—' : `${v > 0 ? '+' : ''}${Number(v).toFixed(digits)}%`)
const plainPct = (v, digits = 1) => (v == null ? '—' : `${Number(v).toFixed(digits)}%`)

// Issuer-reported sources (Section 19 notices via CEF Connect), in the CEF
// details column.
const SOURCE_LABEL = [
  ['income', 'Net investment income'],
  ['st_gain', 'Short-term gains'],
  ['lt_gain', 'Long-term gains'],
  ['roc', 'Return of capital'],
  ['unspecified', 'Not broken out'],
]

function ReportedSources({ r }) {
  if (!r) return null
  const title = [
    `Sources the fund reported for ${r.payments} payment${r.payments === 1 ? '' : 's'} paid ${r.first_paid} to ${r.last_paid} (Section 19 notices, via CEF Connect):`,
    ...SOURCE_LABEL.filter(([k]) => r.pct[k] > 0).map(([k, label]) => `${label} ${plainPct(r.pct[k])}`),
    'These are the fund\'s estimates when it paid; the year-end tax form can differ.',
  ].join('\n')
  return (
    <div style={{ color: r.roc_pct >= 50 ? 'var(--p-ff9800)' : undefined }}>
      <DistributionTerm definition={'The fund estimates this share of its payouts came from investor capital. Year-end tax reporting can differ.\n' + title}>
        {plainPct(r.roc_pct, 0)} return of capital <span style={{ color: 'var(--text-muted)' }}>(reported)</span>
      </DistributionTerm>
    </div>
  )
}

function CoverageCell({ w, reported = false }) {
  if (!w || w.coverage == null) return <span style={{ color: 'var(--text-muted)' }}>—</span>
  const color = w.coverage >= 1 ? 'var(--p-4caf50)' : w.coverage >= 0.5 ? 'var(--p-ff9800)' : 'var(--neg-2)'
  const short = w.days != null
  const cents = Math.round(Math.max(w.coverage, 0) * 100)
  const explanation = w.coverage < 0
    ? 'Total return was negative, so the table shows 0% coverage.'
    : `For each dollar paid out, the fund generated about ${cents} ${cents === 1 ? 'cent' : 'cents'} in total return, including distributions.`
  const period = short ? ' over this window' : ' a year'
  const title = [
    `${short ? `${w.start} to ${w.end}` : w.label} on ${w.source === 'nav' ? 'NAV (CEF Connect)' : 'price, distributions reinvested'}`,
    `Total return ${pct(w.total_return)} vs distributions ${plainPct(w.distribution_yield)}${period}`,
    w.price_change != null ? `Price change ${pct(w.price_change)}${period}` : null,
    `Estimated capital shortfall ${plainPct(w.paid_from_capital)}${period}`,
    reported ? 'The fund\'s reported return of capital is under CEF details.' : null,
  ].filter(Boolean).join('\n')
  return (
    <span>
      <strong style={{ color }}>
        <DistributionTerm definition={explanation + '\n' + title}>{cents}%</DistributionTerm>
      </strong>
      {short && <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}><DistributionTerm definition="This fund has less than a full year of usable history. The day count starts with the earliest available closing price. The figures cover that period without annualizing.">{w.label} · {w.days} {w.days === 1 ? 'day' : 'days'}</DistributionTerm></div>}
      {w.paid_from_capital > 0 && !reported && (
        <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}><DistributionTerm definition="The estimated gap between distribution yield and total return, in percentage points. For example, a 10% yield and 6% return leave a 4-point gap. This estimate can differ from the return of capital reported by the fund.">{plainPct(w.paid_from_capital)} from capital</DistributionTerm></div>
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
      <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>
        <DistributionTerm definition={c.variable == null ? 'Too little history to check for payout cuts.' : c.variable
          ? 'Regular payouts vary, so individual decreases are not counted as cuts. The percentage is the standard deviation of up to 12 recent payouts divided by their average.'
          : 'A cut is a drop of more than 2% between consecutive regular payouts in the last 24 months. Largest shows the biggest single drop. No cuts means none met that threshold.'}>
          {record}
        </DistributionTerm>
      </div>
    </span>
  )
}

export default function DistributionHealth({ refreshKey = 0, model = null }) {
  const pf = useProfileFetch()
  const { selection } = useProfile()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [filter, setFilter] = useState('all')

  const load = useCallback(() => {
    setLoading(true)
    setError(null)
    pf('/api/distribution-health')
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load() }, [load, selection?.id, refreshKey])

  // Until a heading is clicked, rows keep the server's order: worst status, then income.
  const filtered = useMemo(() => (data?.funds || []).filter(f => filter === 'all' || f.kind === filter), [data, filter])
  const [cefField, setCefField] = useState('discount')
  const columns = useMemo(() => COLUMNS.map(c => (c.key === 'cef'
    ? { ...c, value: CEF_SORT_FIELDS[cefField].value, tip: `Closed-end fund (CEF) data. Use the menu to choose how to sort. The selected measure is ${CEF_SORT_FIELDS[cefField].tip}.` }
    : c)), [cefField])
  const { sorted: funds, sort, onSort } = useTableSort(filtered, columns)
  const s = data?.summary
  const td = { verticalAlign: 'top' }

  return (
    <div className="dist-health">
      {model && (
        <div className="alert" role="note" style={{ marginBottom: '0.5rem' }}>
          Distribution Health always covers the funds held in the selected portfolio, not the Portfolio Builder model.
        </div>
      )}
      <p className="dist-note" style={{ margin: '0 0 0.75rem', maxWidth: 980 }}>
        For each option-income fund and closed-end fund you hold: is the distribution being earned, or paid out of the
        fund&rsquo;s capital? Coverage compares total return with the distributions over the same period. At 100% or
        more the fund earned its payout; below that, the gap came out of capital and shows up as a falling price or NAV.
      </p>

      {loading && <p style={{ color: 'var(--accent-2)' }}>Loading price and distribution history for your funds…</p>}
      {error && <p style={{ color: 'var(--neg-2)' }}>{error}</p>}

      {data && !loading && (
        <>
          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', margin: '0.75rem 0' }}>
            {['uncovered', 'watch', 'covered', 'unknown'].map(k => (
              <div key={k} className="card" style={{ flex: 1, minWidth: 170, padding: '0.6rem 0.8rem', borderLeft: `3px solid ${STATUS[k].color}` }}>
                <div style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)' }}><DistributionRating status={k} label={STATUS[k].label} /></div>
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
          </div>

          {funds.length === 0 ? (
            <div className="card" style={{ padding: '1rem', color: 'var(--text-muted)' }}>
              No option-income funds or closed-end funds in this portfolio.
            </div>
          ) : (
            <div className="holdings-table-wrap dist-table-wrap">
              <table className="holdings-table dist-table">
                <thead>
                  <tr>
                    {columns.map(col => (col.key === 'cef' ? (
                      <th key={col.key} scope="col" className="dist-left"
                        aria-sort={sort?.key === 'cef' ? (sort.direction === 'asc' ? 'ascending' : 'descending') : 'none'}>
                        <DistributionTerm heading={col.label} definition={col.tip}>
                        <button type="button" className="dist-sort" onClick={() => onSort('cef')}>
                          <span>{col.label}</span>
                          <span className={`dist-sort-indicator${sort?.key === 'cef' ? ' is-active' : ''}`} aria-hidden="true">
                            {sort?.key === 'cef' ? (sort.direction === 'asc' ? '▲' : '▼') : '↕'}
                          </span>
                        </button>
                        </DistributionTerm>
                        <label style={{ display: 'flex', alignItems: 'center', gap: 4, fontWeight: 400, fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: 2 }}>
                          by
                          <select aria-label="Sort CEF details by" value={cefField}
                            onChange={e => { setCefField(e.target.value); if (sort?.key !== 'cef') onSort('cef') }}
                            style={{ fontSize: '0.7rem', padding: '0 2px', background: 'var(--surface)', color: 'var(--text)', border: '1px solid var(--border)', borderRadius: 3 }}>
                            {Object.entries(CEF_SORT_FIELDS).map(([k, f]) => <option key={k} value={k}>{f.label}</option>)}
                          </select>
                        </label>
                      </th>
                    ) : <DistributionSortHeader key={col.key} column={col} sort={sort} onSort={onSort}
                      wrapLabel={button => <DistributionTerm heading={col.label} definition={col.tip}>{button}</DistributionTerm>} />))}
                    <th scope="col" className="dist-left"><DistributionTerm definition="The readings that explain this rating. Total return combines changes in fund value with distributions. 1Y, 3Y and 5Y mean one, three and five years.">Why</DistributionTerm></th>
                  </tr>
                </thead>
                <tbody>
                  {funds.map(f => {
                    const st = STATUS[f.status] || STATUS.unknown
                    const recent = windowOf(f, false)
                    const long = windowOf(f, true)
                    const c = f.cef
                    return (
                      <tr key={f.ticker}>
                        <td style={td}>
                          <strong>{f.ticker}</strong> <span style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}><DistributionTerm definition={f.kind === 'cef' ? 'A closed-end fund trades on an exchange and can sell above or below its net asset value.' : 'The fund uses options strategies, such as selling calls, to generate income.'}>{KIND_LABEL[f.kind]}</DistributionTerm></span>
                          <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)', maxWidth: 220 }}>{f.name}</div>
                        </td>
                        <td className="dist-left" style={{ ...td, color: st.color, fontWeight: 700, whiteSpace: 'nowrap' }}><DistributionRating status={f.status} label={st.label} /></td>
                        <td style={td}>
                          {plainPct(f.ttm_yield)}
                          {f.frequency && <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>{f.frequency}</div>}
                        </td>
                        <td style={td}><PayoutCell f={f} /></td>
                        <td style={td}><CoverageCell w={recent} reported={!!f.reported_sources} /></td>
                        <td style={td}>
                          <CoverageCell w={long} reported={!!f.reported_sources} />
                          {long && <div style={{ fontSize: '0.68rem', color: 'var(--text-muted)' }}>{long.label}</div>}
                        </td>
                        <td className="dist-left" style={{ ...td, fontSize: '0.72rem', color: 'var(--text-muted)', whiteSpace: 'nowrap' }}>
                          {c ? (
                            <>
                              <div><DistributionTerm definition={NAV}>{c.premium_discount == null ? '—' : `${c.premium_discount > 0 ? 'Premium' : 'Discount'} ${Math.abs(c.premium_discount).toFixed(1)}%`}</DistributionTerm></div>
                              {c.unii_per_share != null && (
                                <div style={{ color: c.unii_per_share < 0 ? 'var(--p-ff9800)' : undefined }}>
                                  <DistributionTerm definition={UNII}>UNII {formatMoney(c.unii_per_share, { digits: 4 })}</DistributionTerm>
                                </div>
                              )}
                              {c.managed_distribution && <div><DistributionTerm definition={MANAGED}>Managed distribution</DistributionTerm></div>}
                              <ReportedSources r={f.reported_sources} />
                            </>
                          ) : '—'}
                        </td>
                        <td style={{ ...td, whiteSpace: 'nowrap' }}>{formatMoney(f.annual_income || 0)}</td>
                        <td className="dist-left" style={{ ...td, fontSize: '0.72rem', color: 'var(--text-dim)', minWidth: 260, maxWidth: 360 }}>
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
            CEFs use NAV from CEF Connect when available. Option-income ETFs and funds assessed since their first close use market
            prices with distributions reinvested. Short windows show the return and payouts for the days shown, without annualizing.
            &ldquo;From capital&rdquo; estimates the gap between payouts and total return. For CEFs, CEF details shows the
            return of capital the fund itself reported for the last 12 months of payouts (Section 19 notices, via CEF Connect)
            in its place; hover it for every source. Both can differ from the year-end tax treatment.
          </p>
        </>
      )}
    </div>
  )
}

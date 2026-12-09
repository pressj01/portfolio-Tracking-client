import { Fragment, useMemo, useState } from 'react'
import ThemedPlot from '../components/ThemedPlot'
import DistributionSortHeader from '../components/DistributionSortHeader'
import useTableSort from '../utils/useTableSort'
import { PERIODS, fundDirection, periodRange, regularPayouts, summarizeChanges, summarizeFund } from '../utils/distributionChanges'
import { formatMoney, formatMoneyDelta } from '../utils/money'

const DASH = '—'
const PERIOD_KEY = 'distributions.changes.period'
const THRESHOLD_KEY = 'distributions.changes.threshold'
const VIEW_KEY = 'distributions.changes.view'
const BASIS_KEY = 'distributions.changes.basis'
const THRESHOLDS = [0, 0.5, 1, 2, 5, 10]
// Plotly cannot read CSS variables; these match --pos-strong / --neg and COLORS.reference in Distributions.jsx.
const RAISE = '#32b979', CUT = '#ff6b6b', LINE = '#55b9ea'
const plotConfig = { displaylogo: false, responsive: true, modeBarButtonsToRemove: ['lasso2d', 'select2d'] }

const money4 = v => v == null ? DASH : formatMoney(v, { digits: 4 })
const impactMoney = v => v == null ? DASH : formatMoneyDelta(v)
const signedPct = v => v == null ? DASH : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(1)}%`
const tone = v => v == null || v === 0 ? '' : v > 0 ? 'dist-positive' : 'dist-negative'
const shortDate = iso => iso ? new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : DASH
const localToday = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const stored = (key, fallback, valid) => {
  try {
    const value = localStorage.getItem(key)
    return value != null && valid(value) ? value : fallback
  } catch { return fallback }
}
const remember = (key, value) => { try { localStorage.setItem(key, String(value)) } catch { /* storage unavailable */ } }

function changeLabel(change) {
  if (!change) return null
  return <span className={change.direction === 'raised' ? 'dist-positive' : 'dist-negative'}>
    {change.direction === 'raised' ? 'Raised' : 'Cut'} {signedPct(change.pct)} · {money4(change.amount)} on {shortDate(change.date)}
  </span>
}

function Metric({ label, value, sub, color }) {
  return <div className="summary-card dist-metric">
    <div className="summary-label">{label}</div>
    <div className={`summary-value ${color || ''}`}>{value}</div>
    {sub && <div className="summary-sub">{sub}</div>}
  </div>
}

const FUND_COLUMNS = [
  { key: 'ticker', label: 'Fund', type: 'string', text: true },
  { key: 'frequency', label: 'Frequency', type: 'string', text: true },
  { key: 'current', label: 'Current payout', type: 'number', tip: 'The latest regular distribution per share on or before the end of the period (specials excluded).' },
  { key: 'currentDate', label: 'Current ex-date', type: 'date' },
  { key: 'latest', label: 'Latest change', type: 'number', text: true, value: r => r.latestChange?.pct ?? null, tip: 'The most recent raise or cut in the period, compared with the regular payout before it.' },
  { key: 'previous', label: 'Previous payout', type: 'number', value: r => r.latestChange?.previousAmount ?? null, tip: 'The regular payout before the latest change.' },
  { key: 'latestDate', label: 'Changed on', type: 'date', value: r => r.latestChange?.date ?? null },
  { key: 'netPct', label: 'Net over period', type: 'number', tip: 'Current payout versus the payout in effect when the period began.' },
  { key: 'moves', label: 'Raises / cuts', type: 'number', value: r => r.status === 'ok' ? r.raises + r.cuts : null },
  { key: 'incomeImpact', label: 'Income impact / yr', type: 'number', tip: 'Net change per payment × your shares × payments per year. Held funds only.' },
]

const EVENT_COLUMNS = [
  { key: 'ticker', label: 'Fund', type: 'string', text: true },
  { key: 'pct', label: 'Change', type: 'number', text: true },
  { key: 'amount', label: 'New payout', type: 'number' },
  { key: 'previousAmount', label: 'Previous payout', type: 'number' },
  { key: 'date', label: 'Ex-date', type: 'date' },
  { key: 'impact', label: 'Income impact / yr', type: 'number', tip: 'This change per payment × your shares × payments per year. Held funds only.' },
]

function FundDetail({ fund, events, range, span }) {
  const payouts = regularPayouts(events).filter(p => p.date <= range.end && p.date >= (fund.baselineDate && fund.baselineDate < range.start ? fund.baselineDate : range.start))
  const changes = new Map(fund.changes.map(c => [c.date, c]))
  const colors = payouts.map(p => changes.get(p.date)?.direction === 'raised' ? RAISE : changes.get(p.date)?.direction === 'cut' ? CUT : LINE)
  return <tr className="dist-drip-detail"><td colSpan={span}>
    <div className="dist-change-detail">
      <div>
        {fund.changes.length ? <table className="dist-drip-payments">
          <thead><tr><th>Ex-date</th><th>Change</th><th>New payout</th><th>Previous</th></tr></thead>
          <tbody>{fund.changes.map(c => <tr key={c.date}><td>{shortDate(c.date)}</td><td className={tone(c.pct)}>{c.direction === 'raised' ? 'Raised' : 'Cut'} {signedPct(c.pct)}</td><td>{money4(c.amount)}</td><td>{money4(c.previousAmount)}</td></tr>)}</tbody>
        </table> : <p className="dist-note">No raise or cut above the threshold in this period.</p>}
        {fund.specials.length > 0 && <p className="dist-note">Specials in this period (not compared): {fund.specials.map(s => `${money4(s.amount)} on ${shortDate(s.date)}`).join(', ')}.</p>}
        {fund.cadenceChanged && <p className="dist-note">The fund changed how often it pays during this period, so the amount per payment before and after is not comparable and no net change is shown.</p>}
        {fund.stale && <p className="dist-note">No regular payout in over a year: the fund may have stopped paying.</p>}
      </div>
      {payouts.length > 1 && <ThemedPlot themeSurface
        data={[{ type: 'scatter', mode: 'lines+markers', line: { shape: 'hv', color: LINE, width: 2 }, marker: { color: colors, size: 8 },
          x: payouts.map(p => p.date), y: payouts.map(p => p.amount), hovertemplate: '%{x}<br>Payout $%{y:.4f}<extra></extra>' }]}
        layout={{ autosize: true, height: 220, margin: { t: 10, r: 15, b: 40, l: 65 }, showlegend: false, xaxis: { type: 'date' }, yaxis: { tickprefix: '$', tickformat: '.4f' } }}
        config={plotConfig} useResizeHandler style={{ width: '100%', minWidth: 0 }} />}
    </div>
  </td></tr>
}

export default function DistributionChanges({ rows, loading, holdings, heldTickers, custom, setCustom, allHoldings, setAllHoldings, refresh, scope = 'this portfolio' }) {
  const today = localToday()
  const [period, setPeriodState] = useState(() => stored(PERIOD_KEY, '90d', v => PERIODS.some(([id]) => id === v)))
  const [threshold, setThresholdState] = useState(() => Number(stored(THRESHOLD_KEY, '1', v => THRESHOLDS.includes(Number(v)))))
  const [view, setViewState] = useState(() => stored(VIEW_KEY, 'funds', v => v === 'funds' || v === 'events'))
  const [basis, setBasisState] = useState(() => stored(BASIS_KEY, 'latest', v => v === 'latest' || v === 'net'))
  const [customRange, setCustomRange] = useState(() => periodRange('1y', today))
  const [show, setShow] = useState('all')
  const [query, setQuery] = useState('')
  const [input, setInput] = useState('')
  const [expanded, setExpanded] = useState(() => new Set())
  const setPeriod = v => { setPeriodState(v); remember(PERIOD_KEY, v) }
  const setThreshold = v => { setThresholdState(v); remember(THRESHOLD_KEY, v) }
  const setView = v => { setViewState(v); remember(VIEW_KEY, v) }
  const setBasis = v => { setBasisState(v); remember(BASIS_KEY, v) }
  const range = periodRange(period, today, customRange)
  const compare = useMemo(() => new Set(custom.filter(t => !heldTickers.has(t))), [custom, heldTickers])

  const shares = useMemo(() => {
    const out = new Map()
    for (const h of holdings) {
      const qty = Number(h.quantity)
      if (qty > 0) out.set(String(h.ticker).toUpperCase(), (out.get(String(h.ticker).toUpperCase()) || 0) + qty)
    }
    return out
  }, [holdings])

  const funds = useMemo(() => rows.map(row => {
    if (row.status !== 'ok') return { ticker: row.ticker, status: row.status || 'loading', message: row.message, changes: [], specials: [], direction: 'unchanged', compare: compare.has(row.ticker) }
    const fund = summarizeFund({ ticker: row.ticker, events: row.events, paymentsPerYear: row.payments_per_year, shares: shares.get(row.ticker) },
      { start: range.start, end: range.end, threshold })
    return { ...fund, frequency: row.frequency, events: row.events, compare: compare.has(row.ticker) }
  }), [rows, shares, range.start, range.end, threshold, compare])

  const summary = summarizeChanges(funds, basis)
  const needle = query.trim().toUpperCase()
  const matching = funds.filter(f => !needle || f.ticker.includes(needle))
  const visible = matching.filter(f => show === 'all' || (f.status === 'ok' && fundDirection(f, basis) === show))
  // Every change lists each raise or cut on its own, so Show filters the changes themselves.
  const events = matching.filter(f => f.status === 'ok').flatMap(f => f.changes.map(c => {
    const held = shares.get(f.ticker)
    const perYear = rows.find(r => r.ticker === f.ticker)?.payments_per_year
    return { ...c, ticker: f.ticker, compare: f.compare, impact: held > 0 && perYear > 0 ? c.change * held * perYear : null }
  })).filter(e => show === 'all' || e.direction === show)
  const fundSort = useTableSort(visible, FUND_COLUMNS, { key: 'latestDate', direction: 'desc' })
  const eventSort = useTableSort(events, EVENT_COLUMNS, { key: 'date', direction: 'desc' })
  const unavailable = funds.filter(f => f.status === 'unavailable')
  const toggle = ticker => setExpanded(current => {
    const next = new Set(current)
    if (next.has(ticker)) next.delete(ticker)
    else next.add(ticker)
    return next
  })
  const add = e => {
    e.preventDefault()
    const values = input.toUpperCase().split(/[\s,]+/).filter(t => /^[A-Z0-9.^=\-/]{1,20}$/.test(t))
    if (values.length) { setCustom([...new Set([...custom, ...values])]); setInput('') }
  }
  const tickerCell = r => <>
    <strong>{r.ticker}</strong>
    {r.compare && <span className="dist-compare-tag" title={`Added to compare; not held in ${scope}`}>compare</span>}
  </>
  const basisLabel = basis === 'net' ? 'Net change' : 'Latest change'
  const periodLabel = period === 'custom' ? `${shortDate(range.start)} – ${shortDate(range.end)}` : `${PERIODS.find(([id]) => id === period)[1].toLowerCase()} (since ${shortDate(range.start)})`

  const fundCell = (column, r) => {
    if (r.status !== 'ok') {
      if (column.key === 'ticker') return tickerCell(r)
      if (column.key === 'frequency') return <span className="dist-change-status">{r.status === 'no_payouts' ? 'No cash payouts' : r.message || (loading ? 'Loading…' : 'Not available')}</span>
      return DASH
    }
    switch (column.key) {
      case 'ticker': return tickerCell(r)
      case 'frequency': return r.frequency || DASH
      case 'current': return <strong>{money4(r.current)}</strong>
      case 'currentDate': return shortDate(r.currentDate)
      case 'latest': return changeLabel(r.latestChange) || <span className="dist-change-status">No change</span>
      case 'previous': return money4(r.latestChange?.previousAmount)
      case 'latestDate': return r.latestChange ? shortDate(r.latestChange.date) : DASH
      case 'netPct': return r.cadenceChanged ? <span className="dist-change-status" title="The fund changed how often it pays in this period">Frequency changed</span>
        : <span className={tone(r.netPct)} title={r.baselineDate ? `${money4(r.baseline)} on ${shortDate(r.baselineDate)} → ${money4(r.current)}` : undefined}>{signedPct(r.netPct)}</span>
      case 'moves': return r.raises + r.cuts ? <span><span className="dist-positive">↑{r.raises}</span> <span className="dist-negative">↓{r.cuts}</span></span> : DASH
      case 'incomeImpact': return <span className={tone(r.incomeImpact)}>{impactMoney(r.incomeImpact)}</span>
      default: return r[column.key] ?? DASH
    }
  }

  return <>
    <div className="dist-controls">
      <label>Period <select value={period} onChange={e => setPeriod(e.target.value)}>{PERIODS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
      {period === 'custom' && <>
        <label>From <input type="date" value={customRange.start} max={today} onChange={e => setCustomRange(r => ({ ...r, start: e.target.value }))} /></label>
        <label>To <input type="date" value={customRange.end} max={today} onChange={e => setCustomRange(r => ({ ...r, end: e.target.value }))} /></label>
      </>}
      <label>Show <select value={show} onChange={e => setShow(e.target.value)}>
        <option value="all">All funds</option><option value="raised">Raised</option><option value="cut">Cut</option><option value="unchanged">Unchanged</option>
      </select></label>
      {view === 'funds' && <label title="Latest change: the fund's most recent raise or cut in the period. Net over period: its current payout against the payout when the period began.">Based on <select value={basis} onChange={e => setBasis(e.target.value)}>
        <option value="latest">Latest change</option><option value="net">Net over period</option>
      </select></label>}
      <label title="Changes smaller than this are treated as unchanged; funds with variable payouts move a little almost every month.">Ignore changes under <select value={threshold} onChange={e => setThreshold(Number(e.target.value))}>
        {THRESHOLDS.map(t => <option key={t} value={t}>{t === 0 ? 'Show every change' : `${t}%`}</option>)}
      </select></label>
      <label>Filter <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Ticker" /></label>
      <div className="tabs dist-change-view" role="group" aria-label="Table layout">
        <button type="button" className={`tab${view === 'funds' ? ' active' : ''}`} aria-pressed={view === 'funds'} onClick={() => setView('funds')}>By fund</button>
        <button type="button" className={`tab${view === 'events' ? ' active' : ''}`} aria-pressed={view === 'events'} onClick={() => setView('events')}>Every change</button>
      </div>
    </div>
    <div className="dist-controls">
      <form className="dist-add" onSubmit={add}><label>Compare other funds <input value={input} onChange={e => setInput(e.target.value)} placeholder="e.g. SPYI, QQQI" /></label><button type="submit" className="btn btn-primary" disabled={!input.trim()}>Add</button></form>
      <label className="dist-checkbox"><input type="checkbox" checked={allHoldings} onChange={e => setAllHoldings(e.target.checked)} /> Include non-income holdings</label>
      <button type="button" className="btn" onClick={refresh} disabled={loading}>Reload market data</button>
    </div>
    {custom.length > 0 && <div className="dist-chips">{custom.map(t => <button key={t} className="dist-chip" type="button" title={`Remove ${t} from comparison`} onClick={() => setCustom(custom.filter(v => v !== t))}>{t} ×</button>)}</div>}
    {loading && <div className="dist-loading" role="status"><span className="spinner" /> Loading distribution history…</div>}

    <div className="summary-strip">
      <Metric label="Raised" value={summary.raised} sub={`${basisLabel} in the ${periodLabel}`} color="dist-positive" />
      <Metric label="Cut" value={summary.cut} sub={`${basisLabel} in the ${periodLabel}`} color={summary.cut ? 'dist-negative' : ''} />
      <Metric label="Unchanged" value={summary.unchanged} sub={`of ${summary.withData} funds with payout history`} />
      <Metric label="Annual income impact" value={impactMoney(summary.incomeImpact)} color={tone(summary.incomeImpact)}
        sub={summary.impactCount ? `Net payout changes × your shares, ${summary.impactCount} held ${summary.impactCount === 1 ? 'fund' : 'funds'}` : 'No held fund changed in this period'} />
    </div>

    <h2>{view === 'funds' ? 'Distribution changes by fund' : 'Every raise and cut'}</h2>
    {view === 'funds' ? <div className="holdings-table-wrap dist-table-wrap"><table className="holdings-table dist-table dist-changes-table">
      <thead><tr>{FUND_COLUMNS.map(column => <DistributionSortHeader key={column.key} column={column} sort={fundSort.sort} onSort={fundSort.onSort} />)}</tr></thead>
      <tbody>{fundSort.sorted.map(r => {
        const open = expanded.has(r.ticker)
        const clickable = r.status === 'ok'
        return <Fragment key={r.ticker}>
          <tr className={[clickable && 'dist-drip-row', open && 'dist-selected-row', r.compare && 'dist-compare-row', r.status === 'ok' && fundDirection(r, basis) !== 'unchanged' && `dist-change-${fundDirection(r, basis)}`].filter(Boolean).join(' ')}
            onClick={clickable ? () => toggle(r.ticker) : undefined} title={clickable ? 'Click to see each change and a payout chart' : r.message}>
            {FUND_COLUMNS.map(column => <td key={column.key} className={`${column.text ? 'dist-left' : ''} ${column.key === 'current' ? 'dist-highlight' : ''}`}>{fundCell(column, r)}</td>)}
          </tr>
          {open && <FundDetail fund={r} events={r.events} range={range} span={FUND_COLUMNS.length} />}
        </Fragment>
      })}</tbody>
    </table>{!visible.length && !loading && <div className="dist-empty">{funds.length ? 'No funds match this selection.' : 'No income-paying holdings. Add a fund ticker above to check its distribution changes.'}</div>}</div>
      : <div className="holdings-table-wrap dist-table-wrap"><table className="holdings-table dist-table dist-changes-table">
        <thead><tr>{EVENT_COLUMNS.map(column => <DistributionSortHeader key={column.key} column={column} sort={eventSort.sort} onSort={eventSort.onSort} />)}</tr></thead>
        <tbody>{eventSort.sorted.map(e => <tr key={`${e.ticker}:${e.date}`} className={[e.compare && 'dist-compare-row', `dist-change-${e.direction}`].filter(Boolean).join(' ')}>
          <td className="dist-left">{tickerCell(e)}</td>
          <td className={`dist-left ${tone(e.pct)}`}>{e.direction === 'raised' ? 'Raised' : 'Cut'} {signedPct(e.pct)}</td>
          <td className="dist-highlight"><strong>{money4(e.amount)}</strong></td>
          <td>{money4(e.previousAmount)}</td>
          <td>{shortDate(e.date)}</td>
          <td className={tone(e.impact)}>{impactMoney(e.impact)}</td>
        </tr>)}</tbody>
      </table>{!events.length && !loading && <div className="dist-empty">No raises or cuts {threshold ? `of ${threshold}% or more ` : ''}in the {periodLabel}.</div>}</div>}

    {!loading && unavailable.length > 0 && <p className="dist-note">Market history unavailable for {unavailable.map(f => f.ticker).join(', ')}; try Reload market data.</p>}
    <p className="dist-note">Each regular payout is compared with the regular payout before it, dated by ex-date (cash usually arrives a few days later). Specials, such as year-end capital-gains distributions or an extra payment, are not compared, so they never show as a raise or the next payout as a cut. Current payout is the latest regular payout on or before the end of the period. Net over period compares it with the payout in effect when the period began (or the first payout, for a fund that started paying during it). Changes smaller than the threshold count as unchanged. When a fund changes how often it pays, the amounts before and after are not compared. Income impact uses today&apos;s shares and payment frequency. Amounts are per share and adjusted for splits.</p>
  </>
}

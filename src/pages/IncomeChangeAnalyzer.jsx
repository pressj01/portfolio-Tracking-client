import { Fragment, useEffect, useRef, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import DistributionSortHeader from '../components/DistributionSortHeader'
import { PERIODS } from '../utils/distributionChanges'
import { amountOf, DRIVERS, incomeDates, incomeSteps, shareBalances, tradeShares } from '../utils/incomeChanges'
import { formatMoney, formatMoneyDelta } from '../utils/money'
import useTableSort from '../utils/useTableSort'

const shortDate = iso => new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
const units = value => value.toLocaleString(undefined, { maximumFractionDigits: 6 })
const signedUnits = value => value.toLocaleString(undefined, { maximumFractionDigits: 6, signDisplay: 'exceptZero' })
const rate = value => formatMoney(value, { digits: 4, maximumFractionDigits: 8 })
// A fractional DRIP purchase can add less than a cent of monthly income.
const product = value => formatMoney(value, { maximumFractionDigits: Math.abs(value) < 0.000001 ? 10 : 6 })
const tone = value => value > 1e-8 ? 'dist-positive' : value < -1e-8 ? 'dist-negative' : ''
const delta = value => tone(value) ? formatMoneyDelta(value) : formatMoney(0)

function Waterfall({ steps, selected, onSelect }) {
  const peak = Math.max(...steps.map(step => step.to), 0.000001)
  const position = value => `${Math.max(0, value / peak * 100)}%`
  return <section className="dist-chart income-waterfall" aria-label="Monthly income waterfall">
    <h3>What changed your estimated monthly income?</h3>
    <p className="dist-note">Select a row to see the tickers behind it. Counts show how many holdings contributed.</p>
    <div className="income-step income-step-head" aria-hidden="true">
      <span>Source</span><span></span><span>Change</span><span>Monthly income</span>
    </div>
    {steps.map(step => {
      const total = step.count == null
      const color = total ? 'var(--accent)' : step.amount > 0 ? 'var(--pos)' : 'var(--neg)'
      const end = step.key === 'end_income'
      return <button type="button" key={step.key} className="income-step" aria-pressed={selected === step.key}
        disabled={total ? !step.amount : !step.count} onClick={() => onSelect(selected === step.key ? null : step.key)}>
        <span>{step.label}{!total && <small> ({step.count})</small>}</span>
        <span className="income-track" aria-hidden="true">
          {!end && <span className="income-connector" style={{ left: position(step.to) }} />}
          {step.amount !== 0 && <span className="income-bar" style={{ left: position(Math.min(step.from, step.to)), width: position(Math.abs(step.amount)), background: color }} />}
        </span>
        <strong className={total ? '' : tone(step.amount)}>{total ? '—' : delta(step.amount)}</strong>
        <span>{formatMoney(step.to)}</span>
      </button>
    })}
  </section>
}

function TickerDetails({ row }) {
  return <div className="income-detail">
    <strong>{row.ticker}</strong> · {units(row.start_shares)} shares × {rate(row.start_rate)} = <strong>{product(row.start_income)}</strong>
    {' → '}{units(row.end_shares)} shares × {rate(row.end_rate)} = <strong>{product(row.end_income)}</strong> per month
    {row.inferred && <p>Some opening shares were inferred from the saved quantity and available trade history.</p>}
    {!row.events.length && <p>No income changes during this period.</p>}
    {shareBalances(row).map((event, index) => {
      const payout = event.kind === 'raises' || event.kind === 'cuts'
      return <div key={index} className="income-event">
        <span>{shortDate(event.date)}</span>
        <span>{DRIVERS[event.kind]}{event.estimated && ' (estimated)'}</span>
        <span>{units(event.shares)} shares × {payout ? `(${rate(event.after)} − ${rate(event.before)})` : rate(event.after)}
          {' = '}<strong className={tone(event.impact)}>{product(event.impact)}</strong>
          {!payout && <span className="income-balance">
            Total shares · <b>{units(event.sharesBefore)}</b> before {event.shares < 0 ? '−' : '+'}{' '}
            <b className={tone(event.shares)}>{units(Math.abs(event.shares))}</b>{' '}
            {event.kind === 'adjustments' ? 'adjustment' : event.shares < 0 ? 'sold' : 'purchased'}
            {' = '}<b>{units(event.sharesAfter)}</b> after
          </span>}
        </span>
      </div>
    })}
  </div>
}

function TickerTable({ rows, steps, selected, onSelect }) {
  const [expanded, setExpanded] = useState(null)
  const [query, setQuery] = useState('')
  const heading = useRef(null)
  useEffect(() => {
    if (selected) heading.current?.scrollIntoView({ block: 'nearest' })
  }, [selected])
  const columns = [
    { key: 'ticker', label: 'Ticker', type: 'string', text: true },
    { key: 'start_shares', label: 'Starting shares', type: 'number', shares: true },
    { key: 'end_shares', label: 'Ending shares', type: 'number', shares: true },
    { key: 'net_shares', label: 'Net shares', type: 'number', shares: true, value: row => amountOf(row, 'net_shares') },
    ...steps.map(({ key, label }) => ({ key, label, type: 'number', value: row => amountOf(row, key) })),
    { key: 'net', label: 'Net income change', type: 'number' },
  ]
  const visible = rows.filter(row => (!selected || amountOf(row, selected) !== 0) && row.ticker.includes(query.trim().toUpperCase()))
  const magnitude = row => Math.abs(amountOf(row, selected || 'net'))
  const { sorted, sort, onSort } = useTableSort(visible.sort((a, b) => magnitude(b) - magnitude(a)), columns)
  const selectedStep = steps.find(step => step.key === selected)
  function amountCell(key, amount, shares = 0) {
    const total = key === 'start_income' || key === 'end_income'
    return <td key={key} className={`${key === selected ? 'dist-highlight' : ''} ${total ? '' : tone(amount)}`}>
      {total ? formatMoney(amount) : !amount && key !== 'net' ? '—' : delta(amount)}
      {shares !== 0 && <small className={`income-trade-shares ${tone(shares)}`}>{signedUnits(shares)} shares</small>}
    </td>
  }
  return <>
    <div ref={heading} className="dist-controls income-table-controls">
      <h2>{selectedStep?.label || 'Monthly income by ticker'} ({sorted.length})</h2>
      {selected && <button type="button" className="btn" onClick={() => onSelect(null)}>Show all holdings</button>}
      <label>Filter tickers <input value={query} onChange={e => setQuery(e.target.value)} placeholder="Ticker" type="search" /></label>
    </div>
    <p className="dist-note">Share counts are split-adjusted. Select a ticker for dated calculations. Totals cover income only.</p>
    <div className="holdings-table-wrap dist-table-wrap">
      <table className="holdings-table dist-table dist-drip-table">
        <thead><tr>{columns.map(col => <DistributionSortHeader key={col.key} column={col} sort={sort} onSort={onSort} className={col.key === selected ? 'dist-current' : ''} />)}</tr></thead>
        <tbody>{sorted.map(row => <Fragment key={row.ticker}>
          <tr><td><button className="dist-ticker" type="button" aria-expanded={expanded === row.ticker}
            onClick={() => setExpanded(expanded === row.ticker ? null : row.ticker)}>{expanded === row.ticker ? '▾' : '▸'} {row.ticker}</button></td>
            {columns.slice(1).map(({ key, shares }) => {
              const value = amountOf(row, key)
              if (!shares) return amountCell(key, value, tradeShares(row, key))
              return key === 'net_shares'
                ? <td key={key} className={tone(value)}><strong>{signedUnits(value)}</strong></td>
                : <td key={key}>{units(value)}</td>
            })}
          </tr>
          {expanded === row.ticker && <tr className="dist-drip-detail"><td colSpan={columns.length}><TickerDetails row={row} /></td></tr>}
        </Fragment>)}</tbody>
        {sorted.length > 0 && <tfoot><tr><td>{selected || query ? 'Subtotal' : 'Total'}</td>
          {columns.slice(1).map(({ key, shares }) => shares ? <td key={key} /> : amountCell(key, sorted.reduce((sum, row) => sum + amountOf(row, key), 0)))}
        </tr></tfoot>}
      </table>
      {!sorted.length && <div className="dist-empty">No matching tickers.</div>}
    </div>
  </>
}

function IncomeReport({ data, model }) {
  const [selected, setSelected] = useState(null)
  const rows = data.rows.filter(r => r.status === 'ok')
  const missing = data.rows.filter(r => r.status === 'unavailable')
  const unpaid = data.rows.filter(r => r.status === 'no_payouts')
  const inferred = rows.filter(r => r.inferred)
  const { steps, start, end, net } = incomeSteps(rows, model)
  const pct = start > 0 ? ` (${net > 0 ? '+' : ''}${(net / start * 100).toFixed(1)}%)` : ''
  return <>
    {(missing.length > 0 || unpaid.length > 0 || inferred.length > 0) && <details className="income-coverage">
      <summary>{missing.length > 0 && <strong>Partial comparison · </strong>}
        {rows.length} included · {missing.length} unavailable · {unpaid.length} without payouts · {inferred.length} with estimated shares</summary>
      {missing.map(r => <p key={r.ticker}><strong>{r.ticker}</strong> excluded. {r.message}</p>)}
      {unpaid.length > 0 && <p>No regular payouts through the end date for {unpaid.map(r => r.ticker).join(', ')}.</p>}
      {inferred.length > 0 && <p>Trades do not cover all opening shares for {inferred.map(r => r.ticker).join(', ')}. Missing shares use the recorded purchase date when available and consistent with the trades. Otherwise they are assumed held at the start.</p>}
    </details>}
    {!rows.length ? <div className="dist-empty">No holdings with usable regular payout and share history for these dates.</div> : <>
      <div className="summary-strip">
        <div className="summary-card dist-metric"><div className="summary-label">Starting monthly income</div><div className="summary-value">{formatMoney(start)}</div><div className="summary-sub">{shortDate(data.start)}</div></div>
        <div className="summary-card dist-metric"><div className="summary-label">Monthly change{pct}</div><div className={`summary-value ${tone(net)}`}>{delta(net)}</div><div className="summary-sub">{delta(net * 12)} per year at these rates</div></div>
        <div className="summary-card dist-metric"><div className="summary-label">Ending monthly income</div><div className="summary-value">{formatMoney(end)}</div><div className="summary-sub">{shortDate(data.end)}</div></div>
      </div>
      <Waterfall steps={steps} selected={selected} onSelect={setSelected} />
      <TickerTable rows={rows} steps={steps} selected={selected} onSelect={setSelected} />
    </>}
  </>
}

export default function IncomeChangeAnalyzer({ today, model, range, setRange }) {
  const pf = useProfileFetch()
  const { start, end } = incomeDates(range, today)
  const valid = start >= '1900-01-01' && start < end && end <= today
  const [result, setResult] = useState(null)
  const params = new URLSearchParams({ start, end })
  if (model) params.set('builder_id', model.id)
  const url = `/api/portfolio-distributions/income-changes?${params}`
  const current = result?.url === url ? result : null
  useEffect(() => {
    if (!valid) return
    const controller = new AbortController()
    const timer = setTimeout(async () => {
      try {
        const response = await pf(url, { signal: controller.signal })
        const data = await response.json()
        if (!response.ok || data.error) throw new Error(data.error || 'Unable to load income changes.')
        if (!controller.signal.aborted) setResult({ url, data })
      } catch (err) {
        if (!controller.signal.aborted) setResult({ url, error: err.message })
      }
    }, 250)
    return () => { clearTimeout(timer); controller.abort() }
  }, [pf, url, valid])

  return <>
    <div className="dist-controls">
      <label>Period <select value={range.period} onChange={e => setRange({ period: e.target.value, start, end })}>
        {PERIODS.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
      </select></label>
      <label>From <input type="date" min="1900-01-01" max={today} value={start} onChange={e => setRange({ period: 'custom', start: e.target.value, end })} /></label>
      <label>To <input type="date" min="1900-01-01" max={today} value={end} onChange={e => setRange({ period: 'custom', start, end: e.target.value })} /></label>
      <details className="income-method">
        <summary>How estimates work</summary>
        <p>Each date uses the shares held at day end and the latest regular payout per share, multiplied by payments per year and divided by 12. This estimates monthly income before taxes. Actual deposits can differ. Special payouts are excluded.</p>
        <p>Changes in payout or payment frequency apply on the ex-date, before that day’s trades. A first regular payout counts as an increase from zero. Each purchase, reinvestment or sale uses the rate in effect on its trade date. Amounts are rounded for display.</p>
        <p>{model ? 'The model holds the same number of shares throughout.' : 'The full portfolio includes sales and closed holdings, regardless of filters on other tabs. Shares are reconstructed from current balances and split-adjusted trades. DRIP uses recorded reinvestment buys. Opening balances and corrections appear as share adjustments.'}</p>
      </details>
    </div>
    {!valid ? <div role="alert" className="alert alert-error">Choose two dates in order, ending today or earlier.</div>
      : !current ? <div role="status" className="dist-loading"><span className="spinner" /> Comparing shares and payout history…</div>
        : current.error ? <div role="alert" className="alert alert-error">{current.error} Use Refresh data to try again.</div>
          : <IncomeReport key={url} data={current.data} model={model} />}
  </>
}

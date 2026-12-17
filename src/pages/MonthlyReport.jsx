import { useEffect, useRef, useState } from 'react'
import { useCurrency } from '../context/CurrencyContext'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'
import { calendarMonth, changes, incomeCoverage, payoutImpactTotal, priorities, shiftMonth } from '../utils/monthlyReport'
import './MonthlyReport.css'

const monthName = key => new Date(key + '-01T12:00:00Z').toLocaleDateString('en-US', { month: 'long', year: 'numeric', timeZone: 'UTC' })
const pct = value => value == null ? '—' : value.toFixed(2) + '%'
const money = n => formatMoney(n)
const signed = n => formatMoney(n, { signed: true })
const tone = n => n > 0 ? 'positive' : n < 0 ? 'negative' : ''
const delta = (a, b) => a == null || b == null ? null : a - b

// The copy made for the last print, kept here rather than looked up in the
// document: Split View can show this page twice.
let printCopy = null

// Print only the displayed report, including any active privacy masks.
function printReport(article) {
  printCopy?.remove()
  const copy = article.cloneNode(true)
  copy.classList.add('monthly-print')
  document.body.append(copy)
  printCopy = copy
  const cleanup = () => {
    copy.remove()
    if (printCopy === copy) printCopy = null
    window.removeEventListener('afterprint', cleanup)
  }
  window.addEventListener('afterprint', cleanup)
  try { window.print() } finally { window.setTimeout(cleanup, 120000) }
}

function Rankings({ title, rows }) {
  return <section><h3>{title}</h3>
    {rows.length ? <div className="month-scroll"><table>
      <thead><tr><th>Ticker</th><th>Price gain</th><th>Income</th><th>Total</th></tr></thead>
      <tbody>{rows.map(r => <tr key={r.ticker}><th data-security="tickers">{r.ticker}</th>
        <td>{signed(r.price)}</td><td>{money(r.income)}</td><td className={tone(r.gain)}>{signed(r.gain)}</td></tr>)}</tbody>
    </table></div> : <p>None among positions with price history.</p>}
  </section>
}

function Drivers({ research }) {
  if (!research) return <section><h3>Holdings and payout changes</h3>
    <p role="status">{research === null ? 'Market history omitted or unavailable. Refresh to retry.' : 'Loading price and distribution history…'}</p>
  </section>
  return <>
    <div className="month-columns">
      <Rankings title="Top contributors" rows={research.winners} />
      <Rankings title="Top detractors" rows={research.losers} />
    </div>
    <p>Estimated for {research.priced} of {research.total} symbols using historical prices, reconstructed shares and recorded distributions. Missing prices are excluded. Trade timing, fees, cash and options can cause differences from portfolio results.</p>
    <section>
      <h3>Projected monthly income and payout changes</h3>
      <p>Estimated monthly income from {research.tracked} securities with a regular payout history changed from <b>{money(research.opening)}</b> to <b>{money(research.projected)}</b> ({signed(delta(research.projected, research.opening))}). This estimate uses the latest regular rate and shares at each date. Trades also affect it.</p>
      {research.payouts.length ? <div className="month-scroll"><table>
        <thead><tr><th>Ticker</th><th>Ex-date</th><th>Rate change</th><th>Monthly impact</th></tr></thead>
        <tbody>{research.payouts.map((event, i) => <tr key={i}>
          <th data-security="tickers">{event.ticker}</th><td>{event.day}</td>
          <td>{event.percent == null ? 'New rate' : pct(event.percent)}</td>
          <td className={tone(event.impact)}>{signed(event.impact)}</td>
        </tr>)}</tbody>
        <tfoot><tr>
          <th>Total</th>
          <td colSpan={2}>{research.payouts.length} rate {research.payouts.length === 1 ? 'change' : 'changes'}</td>
          <td className={tone(payoutImpactTotal(research.payouts))}>{signed(payoutImpactTotal(research.payouts))}</td>
        </tr></tfoot>
      </table></div> : <p>No rate changes found in available regular payouts.</p>}
      <p>Changes use monthly equivalents and exclude specials. A missing payment alone cannot confirm a suspension.</p>
    </section>
  </>
}

function ReportBody({ report, article }) {
  const { current: row, previous: prior, research } = report
  const { performance: perf, income } = row
  const full = income.captured && income.forecast_start.endsWith('-01')
  const forecast = value => value.income.forecast_start.endsWith('-01') ? value.income.expected : null
  const comparison = [
    ['Opening value', r => r.performance.opening, money],
    ['Ending value', r => r.performance.closing, money],
    ['Investment gain / loss', r => r.performance.gain, signed],
    ['Flow-adjusted return', r => r.performance.return_pct, pct],
    ['Worst drawdown', r => r.performance.drawdown, pct],
    ['Recorded distributions', r => r.income.received, money],
    ['Full-month forecast', forecast, money],
    ['Realized options P/L', r => r.options.net, signed],
    ['Planned expenses', r => r.expenses, money],
    ['Gross distribution coverage', incomeCoverage, pct],
  ]
  const { displayCurrency } = useCurrency()
  return <article className="month-sheet" ref={article}>
    <header>
      <small>MONTHLY PORTFOLIO REPORT · {displayCurrency}</small>
      <h2>{monthName(row.month)} · <span data-private="">{report.account}</span></h2>
      <p>Through {row.end} · Generated {report.as_of}{row.month === report.as_of.slice(0, 7) && ' · Month to date, compared with the full prior month'}</p>
      <div className="month-facts">
        <div>Ending value<strong>{money(perf.closing)}</strong></div>
        <div>Investment gain / loss<strong className={tone(perf.gain)}>{signed(perf.gain)}</strong></div>
        <div>Recorded distributions<strong>{money(income.received)}</strong></div>
        <div>Expense coverage<strong>{pct(incomeCoverage(row))}</strong></div>
      </div>
    </header>
    <section>
      <h3>Month in review</h3>
      <div className="month-scroll"><table>
        <thead><tr><th>Measure</th><th>{monthName(prior.month)}</th><th>{monthName(row.month)}</th><th>Change</th></tr></thead>
        <tbody>{comparison.map(([label, get, format]) => {
          const diff = delta(get(row), get(prior))
          return <tr key={label}><th>{label}</th><td>{format(get(prior))}</td><td>{format(get(row))}</td>
            <td>{diff == null ? '—' : format === pct ? (diff > 0 ? '+' : '') + diff.toFixed(2) + ' pp' : signed(diff)}</td></tr>
        })}</tbody>
      </table></div>
      <p>Value dates {perf.start} to {perf.end} · {perf.observations} recorded valuations. Return links changes between valuations after removing recorded external flows. Drawdown measures the largest drop from a previous peak. Rate changes are in percentage points (pp).</p>
      {perf.gaps && <p>Account activity has gaps. Investment performance is unavailable for this month.</p>}
      {(perf.opening == null || perf.closing == null) && <p>A boundary valuation is missing. The report leaves affected figures blank.</p>}
      <p>A dash indicates missing or inapplicable data. Gross coverage divides recorded distributions, including reinvestments, by scheduled expenses in the current <span data-private="">{report.plan}</span> plan. This excludes taxes, other income and options.</p>
    </section>
    <div className="month-columns">
      <section><h3>Forecast vs. receipts</h3>
        {income.captured ? <>
          <p>Saved {income.captured} · {full ? 'Full month' : 'Partial month from ' + income.forecast_start}</p>
          <p>Forecast <b>{money(income.expected)}</b> · Received <b>{money(income.comparable)}</b></p>
          {income.covered && row.month < report.as_of.slice(0, 7) && <p>Difference <b>{signed(delta(income.comparable, income.expected))}</b></p>}
        </> : <p>No forecast was saved for this month.</p>}
        {!income.covered && <p>Imports do not confirm the entire period. Recorded receipts may be incomplete.</p>}
        {income.missing?.length > 0 && <p>Expected by now with no recorded receipt in the forecast window · <span data-security="tickers">{income.missing.join(', ')}</span>. Check dates and imports before assuming a suspension.</p>}
      </section>
      <section><h3>Options results</h3>
        <p>Realized P/L <b className={tone(row.options.net)}>{signed(row.options.net)}</b></p>
        <p>{row.options.count} realization events across all strategies. Includes closed legs of open trades and excludes unrealized changes.</p>
      </section>
    </div>
    <Drivers research={research} />
    <section><h3>Priorities for {monthName(shiftMonth(row.month, 1))}</h3>
      <ul>{priorities(report, research).map(item => <li key={item}>{item}</li>)}</ul>
    </section>
  </article>
}

async function read(pf, url, signal) {
  const response = await pf(url, { signal })
  const data = await response.json()
  if (!response.ok || data.error) throw new Error(data.error || 'Report data unavailable.')
  return data
}

function storageKey(scope, month) {
  return 'portfolio.monthlyReport.v1.' + scope + '.' + month
}

function savedReport(scope, month) {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey(scope, month)))
    return saved?.current?.month === month && saved.previous && saved.savedAt ? saved : null
  } catch { return null }
}

function Review({ scope, month }) {
  const pf = useProfileFetch()
  const { currentProfileName } = useProfile()
  const [saved, setSaved] = useState(() => savedReport(scope, month))
  const [snapshot, setSnapshot] = useState(false)
  const [live, setLive] = useState(null)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [revision, setRevision] = useState(0)
  const article = useRef(null)
  const pending = useRef(null)
  useEffect(() => {
    const controller = new AbortController()
    pending.current = controller
    const { signal } = controller
    async function load() {
      const data = await read(pf, '/api/monthly-report?month=' + month, signal)
      if (signal.aborted) return
      const report = { ...data, account: currentProfileName }
      setLive(report)
      const params = new URLSearchParams({ start: data.previous.end, end: data.current.end, report: '1' })
      const research = await read(pf, '/api/portfolio-distributions/income-changes?' + params, signal)
        .then(result => changes(result.rows, data.current.income.tickers)).catch(() => null)
      if (!signal.aborted) setLive({ ...report, research })
    }
    load().catch(e => { if (!signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [pf, currentProfileName, month, revision])

  const report = snapshot ? saved : live
  function save() {
    const copy = { ...live, savedAt: new Date().toISOString() }
    try {
      localStorage.setItem(storageKey(scope, month), JSON.stringify(copy))
      setSaved(copy)
      setMessage('Saved on this device.')
    } catch { setMessage('Could not save on this device. Use Print / PDF to keep a copy.') }
  }
  const ready = report && report.research !== undefined
  return <>
    <div className="monthly-toolbar">
      <button type="button" className="btn" onClick={() => {
        setLive(null); setSnapshot(false); setError(''); setMessage(''); setRevision(n => n + 1)
      }}>Refresh</button>
      {!snapshot && live && !ready && <button className="btn" onClick={() => {
        pending.current?.abort()
        setLive({ ...live, research: null })
      }}>Skip market history</button>}
      {saved && <button className="btn" onClick={() => { setMessage(''); setSnapshot(!snapshot) }}>
        {snapshot ? 'View live report' : 'View saved copy'}</button>}
      {!snapshot && <button className="btn" disabled={!ready} onClick={save}>{saved ? 'Replace saved copy' : 'Save report'}</button>}
      <button className="btn btn-primary" disabled={!ready} onClick={() => printReport(article.current)}>Print / PDF</button>
    </div>
    <p>Save keeps one copy per portfolio and month on this device, including unmasked figures. For a PDF, select Save as PDF or Microsoft Print to PDF in the print dialog.</p>
    {message && <p role="status">{message}</p>}
    {snapshot && <p role="status">Viewing the copy saved {new Date(saved.savedAt).toLocaleString()}.</p>}
    {report ? <ReportBody article={article} report={report} /> : error
      ? <p role="alert">{error}</p> : <p role="status">Loading monthly records…</p>}
  </>
}

export default function MonthlyReport() {
  const { profileId, aggregateId, isAggregate } = useProfile()
  const scope = isAggregate ? 'group-' + aggregateId : 'account-' + profileId
  const latest = calendarMonth(new Date())
  const [month, setMonth] = useState(() => shiftMonth(latest, -1))
  return <div className="page monthly-report">
    <h1>Monthly Portfolio Report</h1>
    <div className="monthly-toolbar">
      <button className="btn" aria-label="Previous month" disabled={month <= '1900-01'} onClick={() => setMonth(shiftMonth(month, -1))}>‹</button>
      <input aria-label="Report month" type="month" min="1900-01" max={latest} value={month}
        onChange={e => { if (e.target.value && e.target.validity.valid) setMonth(e.target.value) }} />
      <button className="btn" aria-label="Next month" disabled={month >= latest} onClick={() => setMonth(shiftMonth(month, 1))}>›</button>
      <button className="btn" disabled={month === latest} onClick={() => setMonth(latest)}>This month</button>
    </div>
    <Review key={scope + month} scope={scope} month={month} />
  </div>
}

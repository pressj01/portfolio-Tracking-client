import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import DistributionSortHeader from '../components/DistributionSortHeader'
import useTableSort from '../utils/useTableSort'
import { formatMoney, formatMoneyDelta } from '../utils/money'
import { scheduleEstimator, tradeHistory } from '../utils/incomeSchedule'
import { breakdown, calendarMonths, compareLookbacks, trackRecord, methodComparison, paymentComparison, DEFAULT_LOOKBACK, MAX_LOOKBACK, lookbackMonths } from '../utils/forecastAccuracy'

const status = { upcoming: 'Upcoming', open: 'In progress', incomplete: 'Check imports', complete: 'Scored', untracked: 'No forecast', historical: 'Historical estimate' }
const percent = n => n == null ? '—' : n.toFixed(1) + '%'
const cash = n => formatMoney(n / 100)
const day = iso => new Date(iso + 'T00:00:00').toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
const monthName = m => new Date(m.start + 'T00:00:00').toLocaleDateString(undefined, { month: 'short', year: 'numeric' })
const duration = n => n === 1 ? '1 month' : n + ' months'

function Amounts({ item, upcoming, trailing = false }) {
  const diff = item.difference
  const noReceipt = !item.rows.some(row => row.received.length)
  return <>
    <td>{item.forecast == null ? '—' : cash(item.forecast)}</td>
    {trailing && <td>{item.trailing == null ? '—' : cash(item.trailing)}</td>}
    <td>{upcoming || !item.rows.length ? '—' : noReceipt
      ? <span className="forecast-none" title="No payment recorded for this period. The comparison uses zero received.">None recorded</span>
      : cash(item.actual)}</td>
    <td className={diff > 0 ? 'dist-positive' : diff < 0 ? 'dist-negative' : ''}>
      {diff == null ? '—' : diff === 0 ? cash(0) : formatMoneyDelta(diff / 100)}
    </td>
    <td>{percent(item.accuracy)}</td>
    {trailing && <td>{percent(item.trailingAccuracy)}</td>}
  </>
}

function ScheduleDetail({ plan }) {
  if (!plan.dates) return <span>No prior payment to estimate from in this period.</span>
  if (plan.opening === 0 && plan.scaled === plan.dates.length) return <span>No shares remained at the start of this month according to the trade history.</span>
  if (plan.count === 0) return <span>Quarterly pattern · no payment expected this month.</span>
  return <span>
    {plan.type === 'Average' ? 'Monthly average' :
      plan.type + ' pattern · ' + plan.count + (plan.count === 1 ? ' payment' : ' payments') + ' × ' + cash(plan.rate)}
    {' · '}{cash(plan.estimate)} estimated using {plan.dates.length} past {plan.dates.length === 1 ? 'payment' : 'payments'}
    {' '}({plan.dates[0]}{plan.dates.length > 1 && ' to ' + plan.dates.at(-1)}).
    {plan.scaled > 0 && ' Adjusted ' + plan.scaled + ' for changes in shares held.'}
  </span>
}

function Payments({ row, complete }) {
  const comparison = complete && paymentComparison(row)
  const dates = entries => entries.map(([date, cents]) => day(date) + ' · ' + cash(cents)).join(', ') || '—'
  return <div className="forecast-payments">
    <strong><span data-security="tickers">{row.ticker}</span>{row.provider && <span data-security="companies"> · {row.provider}</span>}</strong>
    {comparison && <span>{comparison}</span>}
    {row.inputs ? <span>Prior receipts &nbsp; {row.inputs.map(([month, cents]) =>
      month + ' · ' + cash(cents)).join(', ')}{!row.scheduled && ' · Average ' + cash(Math.round(row.estimate))}</span>
      : <span>Forecast &nbsp; {dates(row.expected)}</span>}
    {row.trailing != null && <span>Trailing-rate &nbsp; {cash(row.trailing)} for the month</span>}
    {row.scheduled && <ScheduleDetail plan={row.scheduled} />}
    <span>Received &nbsp; {row.received.length ? dates(row.received) : 'No payment recorded in this period.'}</span>
    {!row.received.length && row.inputs && !row.scheduled && <span>The estimate spreads earlier receipts across all months in the lookback.
      A quarterly fund can have an estimate in a month when no payment is due. Check the payment schedule and import dates before treating this as a missed payment.</span>}
    {row.trades.length > 0 && <span>Trades since forecast &nbsp; {row.trades.map(([date, kind, shares]) =>
      day(date) + ' · ' + (kind === 'BUY' ? 'Bought ' : 'Sold ') + shares + ' shares').join(', ')}</span>}
  </div>
}

function Breakdown({ months, selected, providers }) {
  const [expanded, setExpanded] = useState(null)
  const trailing = Boolean(selected.trailing_captured) && !selected.basis
  const columns = [
    { key: 'name', label: providers ? 'Provider' : 'Ticker', type: 'string', text: true },
    { key: 'forecast', label: selected.basis ? 'Historical estimate' : 'Calendar', type: 'number' },
    ...(trailing ? [{ key: 'trailing', label: 'Trailing-rate', type: 'number' }] : []),
    { key: 'actual', label: 'Received', type: 'number' },
    { key: 'difference', label: 'Difference', type: 'number' },
    { key: 'accuracy', label: trailing ? 'Calendar accuracy' : 'Accuracy', type: 'number' },
    ...(trailing ? [{ key: 'trailingAccuracy', label: 'Trailing accuracy', type: 'number' }] : []),
    { key: 'over', label: selected.basis ? 'Estimate too high' : 'Forecast too high', type: 'number', tip: 'Count over full months using the same comparison method.' },
  ]
  const { sorted, sort, onSort } = useTableSort(breakdown(months, selected, providers), columns)
  return <div className="holdings-table-wrap dist-table-wrap">
    <table className="holdings-table dist-table dist-drip-table forecast-breakdown">
      <thead><tr>{columns.map(col => <DistributionSortHeader key={col.key} column={col} sort={sort} onSort={onSort} />)}</tr></thead>
      <tbody>{sorted.map(item => <Fragment key={item.name}>
        <tr>
          <td><button type="button" className="dist-ticker" aria-expanded={expanded === item.name}
            onClick={() => setExpanded(expanded === item.name ? null : item.name)}>
            {expanded === item.name ? '▾ ' : '▸ '}<span data-security={providers ? 'companies' : 'tickers'}>{item.name}</span>
          </button></td>
          <Amounts item={item} upcoming={selected.status === 'upcoming'} trailing={trailing} />
          <td>{item.count ? item.over + ' of ' + item.count : '—'}</td>
        </tr>
        {expanded === item.name && <tr className="dist-drip-detail"><td colSpan={columns.length}>
          {item.rows.map(row => <Payments key={row.ticker} row={row} complete={selected.status === 'complete'} />)}
        </td></tr>}
      </Fragment>)}</tbody>
      <tfoot><tr>
        <th scope="row">All tickers ({selected.rows.length}){selected.partial && ' · partial period'}</th>
        <Amounts item={selected} upcoming={selected.status === 'upcoming'} trailing={trailing} />
        <td>—</td>
      </tr></tfoot>
    </table>
  </div>
}

function LookbackComparison({ months, lookback, choose, estimator }) {
  const comparison = useMemo(() => compareLookbacks(months, estimator), [months, estimator])
  if (!comparison) return <p className="dist-note">Compare lookbacks once you have at least five consecutive months of recorded income.
    This gives the 1 and 2 month estimates three common months to test.</p>
  const { scores, sample } = comparison
  const best = scores[0]
  const current = scores.find(s => s.length === lookback)
  const lowest = scores.reduce((a, b) => a.meanError <= b.meanError ? a : b)
  const tied = scores.filter(s => s.accuracy === best.accuracy)
  return <>
    {current?.plain && <p className="dist-note">Average monthly error with a {lookback}-month lookback
      {' '}over {sample.length} test months · Simple average <strong>{cash(current.plain.meanError)}</strong>
      {' '}· Schedule &amp; shares <strong>{cash(current.meanError)}</strong></p>}
    <details className="forecast-comparison">
    <summary>
      <strong>{tied.length > 1 ? 'Tied for highest accuracy' : 'Most accurate lookback'} · {tied.length > 1
        ? tied.map(s => s.length).sort((a,b) => a - b).join(', ') + ' months' : duration(best.length)}</strong>
      {' · '}{percent(best.accuracy)} across {sample.length} test months · Compare lookbacks
    </summary>
    <p className="dist-note">Each estimate uses only receipts before the month being tested. All {scores.length} lookbacks use the same {sample.length} months
      {' '}({sample.map(monthName).reverse().join(', ')}). The lowest average dollar error was {cash(lowest.meanError)} with {duration(lowest.length)}.</p>
    <div className="holdings-table-wrap dist-table-wrap">
      <table className="holdings-table dist-table" aria-label="Historical lookback comparison">
        <thead><tr><th>Lookback</th><th>Weighted accuracy</th><th>Average absolute error</th>{estimator && <th>Simple average error</th>}<th>Historical estimate</th></tr></thead>
        <tbody>{scores.map(s => <tr key={s.length} className={s.length === lookback ? 'dist-selected-row' : ''}>
          <td>{duration(s.length)}</td>
          <td>{s.accuracy.toFixed(2)}%</td>
          <td>{cash(s.meanError)}</td>
          {estimator && <td>{cash(s.plain.meanError)}</td>}
          <td>{s.length === lookback ? 'Selected' : <button type="button" className="dist-ticker" onClick={() => choose(s.length)}>Use {duration(s.length)}</button>}</td>
        </tr>)}</tbody>
      </table>
    </div>
    <p className="dist-note">This comparison uses the latest 12 eligible months or fewer if history is limited. Each lookback needs its full window and at least three test months.
      The overall score below includes all available history and can use shorter windows. Missing imports can affect both scores.</p>
    </details>
  </>
}

const range = g => g.start_month === g.end_month ? g.start_month : g.start_month + ' to ' + g.end_month

// Missing dividend records make a month look like a forecast miss. Months
// listed here are left out of scores and are not used to estimate later ones.
function IncomeGaps({ pf, version, changed }) {
  const [state, setState] = useState(null)
  const [form, setForm] = useState({ profile_id: '', start_month: '', end_month: '', note: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let stale = false
    pf('/api/portfolio-distributions/income-gaps').then(async response => {
      if (!response.ok) throw new Error()
      const body = await response.json()
      if (!stale) setState(body)
    }).catch(() => { if (!stale) setState({ error: true }) })
    return () => { stale = true }
  }, [pf, version])
  async function send(path, options) {
    setBusy(true)
    setError(null)
    try {
      const response = await pf(path, options)
      if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || 'Could not save. Try again.')
      changed()
      return true
    } catch (e) {
      setError(e.message)
      return false
    } finally {
      setBusy(false)
    }
  }
  async function add(event) {
    event.preventDefault()
    const account = form.profile_id || state.accounts[0]?.id
    const saved = await send('/api/portfolio-distributions/income-gaps', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...form, profile_id: account, end_month: form.end_month || form.start_month }),
    })
    if (saved) setForm({ ...form, start_month: '', end_month: '', note: '' })
  }
  if (!state) return null
  if (state.error) return <p className="dist-note">Missing income records could not load. Try Refresh data.</p>
  const count = state.marked.length + state.detected.length
  return <details className="dist-note forecast-gaps">
    <summary>Missing income records{count ? ' · ' + count + (count === 1 ? ' range' : ' ranges') + ' left out of scores' : ''}</summary>
    <p>A month where an account’s dividends were not imported looks like a large forecast miss. These months are left out of
      accuracy scores and the error range, and are not used to estimate later months.</p>
    {count > 0 && <div className="holdings-table-wrap dist-table-wrap">
      <table className="holdings-table dist-table" aria-label="Missing income records">
        <thead><tr><th>Account</th><th>Months</th><th>Reason</th><th></th></tr></thead>
        <tbody>
          {state.marked.map(g => <tr key={'m' + g.id}>
            <td>{g.account}</td><td>{range(g)}</td><td>Marked by you{g.note && ' · ' + g.note}</td>
            <td><button type="button" className="dist-ticker" disabled={busy}
              onClick={() => send('/api/portfolio-distributions/income-gaps/' + g.id, { method: 'DELETE' })}>Remove</button></td>
          </tr>)}
          {state.detected.map(g => <tr key={'d' + g.profile_id + g.start_month + g.reason}>
            <td>{g.account}</td><td>{range(g)}</td><td>Found: {g.reason}</td><td></td>
          </tr>)}
        </tbody>
      </table>
    </div>}
    <p>Found gaps clear once the missing dividends are recorded. Mark a range yourself when an account’s records are only partial.</p>
    <form className="dist-controls" onSubmit={add}>
      <label>Account <select value={form.profile_id || state.accounts[0]?.id || ''} onChange={e => setForm({ ...form, profile_id: e.target.value })}>
        {state.accounts.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}
      </select></label>
      <label>From <input type="month" required value={form.start_month} onChange={e => setForm({ ...form, start_month: e.target.value })} /></label>
      <label>To <input type="month" value={form.end_month} min={form.start_month} onChange={e => setForm({ ...form, end_month: e.target.value })} /></label>
      <label>Note <input type="text" maxLength={200} value={form.note} placeholder="Optional" onChange={e => setForm({ ...form, note: e.target.value })} /></label>
      <button className="btn" type="submit" disabled={busy || !form.start_month}>Mark missing</button>
    </form>
    {error && <p role="alert" className="alert alert-error">{error}</p>}
  </details>
}

function MonthPicker({ months, selected, choose }) {
  const index = months.indexOf(selected)
  const year = selected.month.slice(0, 4)
  const years = [...new Set(months.map(m => m.month.slice(0, 4)))]
  return <div className="forecast-picker" role="group" aria-label="Comparison period">
    <button className="btn" type="button" aria-label="Previous month" title="Previous month"
      disabled={index === months.length - 1} onClick={() => choose(months[index + 1].month)}>‹</button>
    <label>Month <select value={selected.month} onChange={e => choose(e.target.value)}>
      {months.filter(m => m.month.startsWith(year)).reverse().map(m =>
        <option key={m.month} value={m.month}>{new Date(m.start + 'T00:00:00').toLocaleDateString(undefined, { month: 'long' })}</option>)}
    </select></label>
    <label>Year <select value={year} onChange={e => choose(e.target.value + selected.month.slice(4))}>
      {years.map(y => <option key={y}>{y}</option>)}
    </select></label>
    <button className="btn" type="button" aria-label="Next month" title="Next month"
      disabled={index === 0} onClick={() => choose(months[index - 1].month)}>›</button>
  </div>
}

export default function ForecastAccuracy({ refreshKey }) {
  const pf = useProfileFetch()
  const { profileQueryString, profileId, profiles } = useProfile()
  const ownerWithMembers = profileId === 1 && profiles.some(p => p.id !== 1 && p.include_in_owner)
  const preference = 'distributions.forecastLookback.' + profileQueryString
  const methodKey = 'distributions.forecastMethod.' + profileQueryString
  const [adjust, setAdjust] = useState(() => {
    try { return localStorage.getItem(methodKey) !== 'average' } catch { return true }
  })
  function changeMethod(value) {
    setAdjust(value === 'schedule')
    try { localStorage.setItem(methodKey, value) } catch { /* Session only. */ }
  }
  const [lookback, setLookback] = useState(() => {
    try { return lookbackMonths(localStorage.getItem(preference)) } catch { return DEFAULT_LOOKBACK }
  })
  function changeLookback(value) {
    const count = lookbackMonths(value)
    setLookback(count)
    try { localStorage.setItem(preference, String(count)) } catch { /* Session only. */ }
  }
  const [result, setResult] = useState(null)
  const [version, setVersion] = useState(0)
  // Keep showing the last result while a marked gap reloads the scores.
  const data = result?.key === refreshKey ? result?.data : null
  const [choice, setChoice] = useState(null)
  const [group, setGroup] = useState('ticker')
  const [ledger, setLedger] = useState(null)
  useEffect(() => {
    if (!adjust || ledger?.key === refreshKey) return
    const controller = new AbortController()
    pf('/api/transactions/history', { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error()
      const { events } = await response.json()
      const trades = tradeHistory(events, ownerWithMembers)
      if (!controller.signal.aborted) setLedger({ key: refreshKey, trades, ownerWithMembers })
    }).catch(() => {
      if (!controller.signal.aborted) setLedger({ key: refreshKey, error: true, ownerWithMembers })
    })
    return () => controller.abort()
  }, [pf, refreshKey, adjust, ownerWithMembers, ledger])
  useEffect(() => {
    let stale = false
    pf('/api/portfolio-distributions/forecast-accuracy').then(async response => {
      if (!response.ok) throw new Error('Unable to load forecasts (' + response.status + '). Try Refresh data.')
      const body = await response.json()
      if (!stale) setResult({ key: refreshKey, version, data: body })
    }).catch(error => { if (!stale) setResult({ key: refreshKey, version, data: { error: error.message } }) })
    return () => { stale = true }
  }, [pf, refreshKey, version])

  const table = useRef(null)
  useEffect(() => {
    const wrap = table.current
    const row = wrap?.querySelector('.dist-selected-row')
    if (!row) return
    const top = row.getBoundingClientRect().top - wrap.getBoundingClientRect().top
    if (top < wrap.querySelector('thead').offsetHeight || top + row.offsetHeight > wrap.clientHeight) {
      wrap.scrollTop += top - wrap.clientHeight / 2
    }
  }, [choice, data])

  const trades = adjust && ledger?.key === refreshKey ? ledger.trades : null
  const estimator = useMemo(() => data?.months && trades ? scheduleEstimator(data.months, trades) : null, [data, trades])
  const months = useMemo(() => data?.months ? calendarMonths(data.months, data.as_of, lookback, estimator) : [], [data, lookback, estimator])
  if (!data || (adjust && ledger?.key !== refreshKey)) return <div role="status" className="dist-loading"><span className="spinner" /> Checking calendar forecasts and payment records…</div>
  if (data.error) return <div role="alert" className="alert alert-error">{data.error}</div>
  const selected = months.find(m => m.month === choice) || months.find(m => m.captured && ['complete', 'incomplete'].includes(m.status))
    || months.find(m => m.status === 'historical')
    || months.find(m => m.month === data.as_of.slice(0, 7))
  // A month without a saved forecast belongs with the historical estimates.
  const historical = Boolean(selected.basis) || !selected.captured
  const history = trackRecord(months, historical)
  const trailingHistory = historical ? null : trackRecord(months, false, 'trailing')
  const methods = historical ? null : methodComparison(months)
  const visible = months.filter(m => m === selected || m.rows.length)
  const showTrailing = visible.some(m => m.trailing_captured)
  return <>
    <div className="dist-controls">
      <h2>Income Forecast Accuracy</h2>
      <label>Historical method
        <select value={adjust ? 'schedule' : 'average'} onChange={e => changeMethod(e.target.value)}>
          <option value="schedule">Schedule &amp; shares</option>
          <option value="average">Simple average</option>
        </select>
      </label>
      <label>Historical lookback
        <select value={lookback} onChange={e => changeLookback(e.target.value)}>
          {Array.from({ length: MAX_LOOKBACK }, (_, i) => <option key={i + 1} value={i + 1}>{duration(i + 1)}</option>)}
        </select>
      </label>
      <MonthPicker months={months} selected={selected} choose={setChoice} />
    </div>
    {adjust && ledger?.error && <p role="alert" className="alert alert-error">Trade history could not load. Showing simple averages. Try Refresh data.</p>}
    <p className="dist-note">{estimator
      ? 'Historical estimates use past payment dates and amounts, adjusted for trades recorded before the month began.'
      : 'Historical estimates average payments over the selected lookback.'}
      {' '}The Dashboard and this tab save next month’s calendar forecast and the trailing-year monthly rate. Changing the historical method leaves saved forecasts unchanged.</p>
    {data.warning && <p className="alert alert-error" role="alert">{data.warning}</p>}
      <LookbackComparison months={months} lookback={lookback} choose={changeLookback} estimator={estimator} />
      {(history || trailingHistory) && <div className="summary-strip">
        {history && <div className="summary-card dist-metric"><div className="summary-label">{historical ? 'Historical estimates' : 'Calendar forecasts'} · all-time weighted accuracy</div>
          <div className="summary-value">{percent(history.accuracy)}</div>
          <div className="summary-sub">{history.count} full {history.count === 1 ? 'month' : 'months'} scored</div></div>}
        {trailingHistory && <div className="summary-card dist-metric"><div className="summary-label">Trailing-rate · all-time weighted accuracy</div>
          <div className="summary-value">{percent(trailingHistory.accuracy)}</div>
          <div className="summary-sub">{trailingHistory.count} full {trailingHistory.count === 1 ? 'month' : 'months'} scored</div></div>}
        {history && <div className="summary-card dist-metric"><div className="summary-label">{historical ? 'Monthly error range' : 'Calendar error range'}</div>
          <div className="summary-value">{percent(history.low)}{percent(history.low) !== percent(history.high) && ' to ' + percent(history.high)}</div>
          <div className="summary-sub">Negative means receipts fell short</div></div>}
        {methods && <div className="summary-card dist-metric"><div className="summary-label">Closer method</div>
          <div className="summary-value">{methods.calendarCloser === methods.trailingCloser ? 'Tied'
            : methods.calendarCloser > methods.trailingCloser ? 'Calendar' : 'Trailing-rate'}</div>
          <div className="summary-sub">{methods.calendarCloser} calendar · {methods.trailingCloser} trailing-rate
            {methods.ties ? ' · ' + methods.ties + ' tied' : ''} across {methods.count} {methods.count === 1 ? 'month' : 'months'}</div></div>}
      </div>}
      {!historical && !trailingHistory && <p className="dist-note">Trailing-rate scores appear after the first full month that saved both methods. Partial months keep the calendar score only, because the trailing-year rate is a full-month estimate.</p>}
      <IncomeGaps pf={pf} version={version} changed={() => setVersion(v => v + 1)} />
      <div ref={table} className="holdings-table-wrap dist-table-wrap forecast-months">
        <table className="holdings-table dist-table">
          <thead><tr><th>Month</th><th>Saved on</th><th>{showTrailing ? 'Calendar' : 'Forecast or estimate'}</th>
            {showTrailing && <th>Trailing-rate</th>}<th>Received</th><th>Difference</th>
            <th>{showTrailing ? 'Calendar accuracy' : 'Accuracy'}</th>
            {showTrailing && <th>Trailing accuracy</th>}<th>Status</th></tr></thead>
          <tbody>{visible.map(m => <tr key={m.month} className={selected === m ? 'dist-selected-row' : ''}>
            <td><button type="button" className="dist-ticker" aria-pressed={m === selected} onClick={() => setChoice(m.month)}>
              {monthName(m)}{m.partial && ' · partial'}</button></td>
            <td>{m.captured || '—'}{m.trailing_captured && m.trailing_captured !== m.captured ? ' · trailing ' + m.trailing_captured : ''}</td>
            <Amounts item={m} upcoming={m.status === 'upcoming'} trailing={showTrailing} />
            <td>{status[m.status]}</td>
          </tr>)}</tbody>
        </table>
      </div>
      <details className="dist-note">
        <summary>How scoring works</summary>
        <p>Simple average divides each ticker’s earlier receipts by the number of months used. A gap or partial month shortens the window. A ticker with no positive forecast has no individual score.</p>
        <p>Schedule &amp; shares uses the median payment for recurring funds. Weekly estimates use up to eight recent payments and count the usual weekday in the target month. Quarterly estimates consider the same quarter last year and may use the last payment outside a short lookback. Other irregular payments use an average.</p>
        <p>Past amounts are scaled to the estimated opening shares using the trade ledger before each payment as a proxy for shares entitled. Incomplete trades, splits and payment date shifts can distort this estimate. Neither method can anticipate unexpected payout changes or new trades during the month.</p>
        <p>Difference is received minus forecast. Accuracy is 100% minus the absolute difference as a percentage of the forecast, with a minimum of 0%. A zero forecast has no score. For weighted accuracy, subtract the sum of absolute monthly differences as a percentage of total forecast income from 100%. Partial months are excluded from historical statistics.</p>
        <p>Receipts include reinvested and manually recorded payments. Projected payments are excluded. Each payment counts on its recorded date, even if it moves into another month. Changes in shares or timing can affect the result. All holdings in the selected accounts count, including those later sold.</p>
        <p>The trailing-rate forecast is each holding’s annual income estimate divided by 12, frozen on the same day as the calendar forecast. It is the previous Dashboard method: a typical month, so a quarterly fund contributes every month. Both methods are scored against the same receipts on full months. Partial months keep the calendar score only. The closer-method card counts months, not dollars.</p>
      </details>
      <div className="dist-controls">
        <h2>{day(selected.start)} – {day(selected.end)}, {selected.month.slice(0, 4)}</h2>
        <label>Group by <select value={group} onChange={e => setGroup(e.target.value)}>
          <option value="ticker">Ticker</option><option value="provider">Fund provider</option>
        </select></label>
      </div>
      {selected.rows.length > 0 && <div className="forecast-totals" role="group" aria-label="All ticker totals">
        <strong>All {selected.rows.length} {selected.rows.length === 1 ? 'ticker' : 'tickers'}{selected.partial && ' · partial period'}</strong>
        <span>{selected.basis ? 'Historical estimate' : 'Calendar'} <strong>{selected.forecast == null ? '—' : cash(selected.forecast)}</strong></span>
        {selected.trailing != null && <span>Trailing-rate <strong>{cash(selected.trailing)}</strong></span>}
        <span>{selected.status === 'open' ? 'Received so far' : 'Received'} <strong>{selected.status === 'upcoming' ? '—' : cash(selected.actual)}</strong></span>
        {selected.difference != null && <span>Difference <strong className={selected.difference < 0 ? 'dist-negative' : selected.difference > 0 ? 'dist-positive' : ''}>
          {selected.difference === 0 ? cash(0) : formatMoneyDelta(selected.difference / 100)}</strong></span>}
        {selected.accuracy != null && <span>Calendar accuracy <strong>{percent(selected.accuracy)}</strong></span>}
        {selected.trailingAccuracy != null && <span>Trailing accuracy <strong>{percent(selected.trailingAccuracy)}</strong></span>}
      </div>}
      {selected.status === 'incomplete' && (selected.income_gaps?.length
        ? <p className="dist-note"><strong>Dividend records look incomplete: {selected.income_gaps.map(g => g.account + ' (' + g.reason + ')').join(', ')}.</strong> This month is left out of scores and the error range. See Missing income records above.</p>
        : <p className="dist-note"><strong>Incomplete payment history for {selected.gaps.join(', ')}.</strong> Import activity covering {selected.start} through {selected.end}, then refresh to score this period.</p>)}
      {selected.basis && <p className="dist-note">This estimate uses {duration(selected.basis.length)}
        {selected.basis.length < lookback && ' of the requested ' + duration(lookback) + ' due to limited consecutive history'}
        {' '}({selected.basis.map(key => monthName({ start: key + '-01' })).reverse().join(', ')}). Expand a row for the calculation. Missing imports, trades and irregular payouts can affect this comparison.
        “Estimate too high” counts historical estimates that exceeded receipts.</p>}
      {['open', 'upcoming'].includes(selected.status) && <p className="dist-note">Scores appear after month-end when imports cover this period for every account.</p>}
      {selected.trailing_captured && selected.partial && <p className="dist-note">Trailing-rate is a full-month estimate, so this partial period keeps the calendar score only.</p>}
      {selected.captured && !selected.trailing_captured && selected.status !== 'historical' && <p className="dist-note">This month saved a calendar forecast before trailing-rate tracking began. Later months keep both methods.</p>}
      {selected.status === 'untracked' && <p className="dist-note">No forecast was saved for {monthName(selected)}. Accuracy is unavailable.
        {selected.rows.length > 0 && ' Expand a row to see recorded payments.'}</p>}
      {selected.rows.length ? <>
        {selected.captured && <p className="dist-note">Expand a row to check payment dates, amounts and trades. “Forecast too high” counts all scored full months when receipts fell short, out of those with a forecast for that row.</p>}
        {group === 'provider' && <p className="dist-note">Unmapped includes investments without a unique ETF provider.</p>}
        <Breakdown key={selected.month + group} months={months} selected={selected} providers={group === 'provider'} />
      </> : <div className="dist-empty">{selected.start > data.as_of ? 'This month is still ahead.' : 'No payments recorded for this month.'}</div>}
  </>
}

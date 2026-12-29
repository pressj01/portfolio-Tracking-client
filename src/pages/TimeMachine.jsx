import { useEffect, useState } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'
import './TimeMachine.css'

const money = value => formatMoney(value)
const signed = value => formatMoney(value, { signed: true })
const shares = value => value == null ? '—' : Number(value).toLocaleString('en-US', { maximumFractionDigits: 4 })
const pct = value => value == null ? '—' : value.toFixed(2) + '%'
const tone = value => value > 0 ? 'positive' : value < 0 ? 'negative' : ''
const todayIso = () => {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

async function read(pf, url, signal) {
  const response = await pf(url, { signal })
  const data = await response.json()
  if (!response.ok || data.error) throw new Error(data.error || 'Time Machine data unavailable.')
  return data
}

function Facts({ snap }) {
  const nav = snap.recorded_nav
  return <div className="tm-facts">
    <div>Holdings<strong>{money(snap.holdings_value)}</strong></div>
    <div>Cash<strong>{money(snap.cash)}</strong></div>
    <div>Total<strong>{money(snap.total_value)}</strong></div>
    <div>Recorded NAV<strong>{nav ? money(nav.value) : '—'}</strong><small>{nav ? nav.date : 'None on or before this date'}</small></div>
    <div>Cost basis<strong>{money(snap.cost)}</strong></div>
    <div>Income year to date<strong>{money(snap.income.ytd)}</strong></div>
    <div>Trailing 12-month income<strong>{money(snap.income.trailing_12m)}</strong></div>
    <div>Reconstructed annual income<strong>{money(snap.forecast.annual)}</strong></div>
  </div>
}

function HoldingsTable({ rows }) {
  if (!rows.length) return <p>No holdings reconstruct for this date.</p>
  return <div className="tm-scroll"><table>
    <thead><tr>
      <th>Ticker</th><th>Shares</th><th>Price</th><th>Value</th><th>Weight</th>
      <th>Cost</th><th>Gain</th><th>Category</th><th>Notes</th>
    </tr></thead>
    <tbody>{rows.map(row => <tr key={row.profile_id + row.ticker}>
      <th data-security="tickers">{row.ticker}</th>
      <td>{shares(row.shares)}</td>
      <td>{row.price == null ? '—' : money(row.price)}</td>
      <td>{money(row.value)}</td>
      <td>{pct(row.weight)}</td>
      <td>{money(row.cost)}</td>
      <td className={tone(row.gain)}>{signed(row.gain)}</td>
      <td>{row.category || 'Unassigned'}</td>
      <td>{row.flags.length ? row.flags.join(', ') : '—'}</td>
    </tr>)}</tbody>
  </table></div>
}

function SnapshotBody({ snap, title }) {
  const risk = snap.risk
  return <article className="tm-sheet">
    <header>
      <small>{title}</small>
      <h2>{snap.as_of}</h2>
      <p>Prices use the close on {snap.session}, or the prior session. Share counts start from today and undo later buys and sells.</p>
      <Facts snap={snap} />
    </header>
    {snap.saved_forecast && <section>
      <h3>Saved forecast</h3>
      <p>A calendar forecast for {snap.saved_forecast.month} was saved on {snap.saved_forecast.captured_on}, totaling {money(snap.saved_forecast.monthly)} for that month. Later saves are left out.</p>
    </section>}
    <section>
      <h3>Income forecast from payments known on this date</h3>
      <p>Each holding uses its last recorded payment on or before this date, the shares then held, and the payment spacing through this date. Today’s payout rate is not used.</p>
      {snap.forecast.holdings.length ? <div className="tm-scroll"><table>
        <thead><tr><th>Ticker</th><th>Last payment</th><th>Per share</th><th>Frequency</th><th>Annual</th></tr></thead>
        <tbody>{snap.forecast.holdings.map(row => <tr key={row.profile_id + row.ticker}>
          <th data-security="tickers">{row.ticker}</th>
          <td>{row.last_payment}</td>
          <td>{money(row.per_share)}</td>
          <td>{row.frequency}</td>
          <td>{money(row.annual)}</td>
        </tr>)}</tbody>
      </table></div> : <p>No payment on or before this date supports a forecast.</p>}
    </section>
    <div className="tm-columns">
      <section>
        <h3>Allocation</h3>
        {snap.allocation.length ? <table>
          <thead><tr><th>Category</th><th>Value</th><th>Weight</th></tr></thead>
          <tbody>{snap.allocation.map(row => <tr key={row.category}>
            <th>{row.category}</th><td>{money(row.value)}</td><td>{pct(row.weight)}</td>
          </tr>)}</tbody>
        </table> : <p>No priced holdings to allocate.</p>}
      </section>
      <section>
        <h3>Risk</h3>
        <p>Largest holding {risk.largest ? <span data-security="tickers">{risk.largest}</span> : '—'} at {pct(risk.largest_pct)}. Top five {pct(risk.top_five_pct)}. Concentration index {risk.hhi == null ? '—' : risk.hhi}.</p>
      </section>
    </div>
    <section>
      <h3>Holdings</h3>
      <HoldingsTable rows={snap.holdings} />
    </section>
    <section>
      <h3>Missing or reconstructed records</h3>
      {snap.issues.length ? <ul>{snap.issues.map(issue => <li key={issue}>{issue}</li>)}</ul> : <p>No reconstruction gaps were flagged for this date.</p>}
    </section>
  </article>
}

function Changes({ changes }) {
  if (!changes) return null
  return <section className="tm-sheet">
    <h3>Change from {changes.from} to {changes.to}</h3>
    <div className="tm-facts">
      <div>Total value<strong className={tone(changes.value)}>{signed(changes.value)}</strong></div>
      <div>Holdings value<strong className={tone(changes.holdings_value)}>{signed(changes.holdings_value)}</strong></div>
      <div>Annual income forecast<strong className={tone(changes.forecast_annual)}>{signed(changes.forecast_annual)}</strong></div>
      <div>Income year to date<strong className={tone(changes.income_ytd)}>{signed(changes.income_ytd)}</strong></div>
    </div>
    {changes.added.length > 0 && <p>Added: {changes.added.map(row => row.ticker).join(', ')}</p>}
    {changes.removed.length > 0 && <p>Removed: {changes.removed.map(row => row.ticker).join(', ')}</p>}
    {changes.changed.length ? <div className="tm-scroll"><table>
      <thead><tr><th>Ticker</th><th>Shares then</th><th>Shares later</th><th>Value then</th><th>Value later</th></tr></thead>
      <tbody>{changes.changed.map(row => <tr key={row.ticker}>
        <th data-security="tickers">{row.ticker}</th>
        <td>{shares(row.shares_from)}</td>
        <td>{shares(row.shares_to)}</td>
        <td>{money(row.value_from)}</td>
        <td>{money(row.value_to)}</td>
      </tr>)}</tbody>
    </table></div> : <p>No share-count changes between these dates.</p>}
  </section>
}

export default function TimeMachine({ embedded = false }) {
  const pf = useProfileFetch()
  const { profileId, aggregateId, isAggregate } = useProfile()
  const scope = isAggregate ? 'group-' + aggregateId : 'account-' + profileId
  const today = todayIso()
  const [asOf, setAsOf] = useState(today)
  const [compare, setCompare] = useState('')
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError('')
    const params = new URLSearchParams({ as_of: asOf })
    if (compare) params.set('compare', compare)
    read(pf, '/api/time-machine?' + params, controller.signal)
      .then(result => { if (!controller.signal.aborted) setData(result) })
      .catch(err => { if (!controller.signal.aborted) { setData(null); setError(err.message) } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [pf, scope, asOf, compare])

  return <div className="page time-machine">
    {!embedded && <h1>Portfolio Time Machine</h1>}
    <p>Rebuild holdings, value, allocation, income, cost basis and concentration as of a chosen date. Compare a second date to see what changed. Forecasts use only payments and saved calendars that existed then.</p>
    <div className="tm-toolbar">
      <label>As of <input aria-label="As of date" type="date" max={today} value={asOf}
        onChange={e => { if (e.target.value) setAsOf(e.target.value) }} /></label>
      <label>Compare with <input aria-label="Compare date" type="date" max={today} value={compare}
        onChange={e => setCompare(e.target.value)} /></label>
      {compare && <button type="button" className="btn" onClick={() => setCompare('')}>Clear comparison</button>}
      <button type="button" className="btn" disabled={asOf === today} onClick={() => setAsOf(today)}>Today</button>
    </div>
    {loading && <p role="status">Reconstructing the portfolio…</p>}
    {error && <p role="alert">{error}</p>}
    {data && !loading && <>
      <SnapshotBody snap={data.snapshot} title="Selected date" />
      {data.compare && <SnapshotBody snap={data.compare} title="Comparison date" />}
      <Changes changes={data.changes} />
    </>}
  </div>
}

import DividendReliabilityGuide from '../components/DividendReliabilityGuide'
import { Fragment, useEffect, useMemo, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import DistributionSortHeader from '../components/DistributionSortHeader'
import useTableSort from '../utils/useTableSort'
import { dividendReliability, forecastEvidence, reliabilityWeights, windowStart } from '../utils/dividendReliability'

const columns = [
  { key: 'ticker', label: 'Ticker', type: 'string', text: true },
  { key: 'score', label: 'Score / 100', type: 'number' },
  { key: 'frequency', label: 'Frequency', type: 'string' },
  { key: 'count', label: 'Payouts', type: 'number' },
  { key: 'variation', label: 'Variability', type: 'number' },
  { key: 'missing', label: 'Possible skips', type: 'number' },
  { key: 'cuts', label: 'Cuts ≥5%', type: 'number' },
  { key: 'schedule', label: 'On schedule', type: 'number' },
  { key: 'forecast', label: 'Forecast accuracy', type: 'number' },
  { key: 'last', label: 'Latest ex-date', type: 'date' },
]
const labels = { stability: 'Amount stability', consistency: 'Payment consistency',
  reductions: 'Resistance to cuts', schedule: 'Timing', forecast: 'Forecast accuracy' }
const percent = value => value == null ? '—' : value.toFixed(1) + '%'
const bands = ['High', 'Moderate', 'Low', 'Unscored']

const lockedTitle = 'You chose this frequency by hand on the Manage Holdings screen, so the score uses it ' +
  'instead of the schedule worked out from market data. Clear it there to let the app work it out again.'

function LockNote({ row }) {
  if (!row.locked) return null
  const what = 'Locked means you chose ' + row.frequency.toLowerCase() + ' by hand on the Manage Holdings screen, ' +
    'so the score uses it instead of the schedule worked out from market data.'
  return <p>{row.lockMismatch
    ? <><strong>Locked {row.frequency}, market data looks {row.detected}.</strong> {what} If the fund has changed its schedule, pick the new frequency there, or clear it to let the app work it out again.</>
    : <><strong>Frequency locked to {row.frequency}.</strong> {what}{row.detected ? ' Market data agrees.' : ''}</>}</p>
}

function Explanation({ row }) {
  if (row.reason) return <><LockNote row={row} /><p>{row.reason}</p></>
  return <>
    <LockNote row={row} />
    <p>{row.count} regular payouts from {row.first} to {row.last}. {row.onTime} of {row.gaps + row.overdue} intervals were on schedule, including any overdue intervals in the total.
      {' '}Largest qualifying cut {percent(100 * row.largestCut)}. {row.recorded > 0 && 'History includes broker-derived payouts.'}</p>
    {row.cap < 100 && <p><strong>Score capped at {row.cap}.</strong> {row.overdue
      ? 'The latest ex-date suggests ' + row.overdue + ' overdue ' + (row.overdue === 1 ? 'payout.' : 'payouts.') + ' Check for a schedule change or a reporting delay.'
      : 'Fewer than six payouts or less than 180 days of history.'}</p>}
    <div className="reliability-factors">{Object.entries(labels).map(([key, name]) => <div key={key}>
      {name} · {reliabilityWeights[key]}%
      <strong>{row[key] == null ? 'Omitted' : row[key].toFixed(1) + ' / 100'}</strong>
      {row[key] != null && <meter aria-label={name} value={row[key]} min="0" max="100" />}
    </div>)}</div>
    <p>{row.forecastMonths} eligible forecast months. {row.forecast == null && 'At least three are needed. The other factors share the weight.'}</p>
  </>
}

export default function DividendReliability({ rows, total, asOf, model, loading }) {
  const pf = useProfileFetch()
  const [years, setYears] = useState(3)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('All')
  const [expanded, setExpanded] = useState(null)
  const [months, setMonths] = useState(null)
  const [failed, setFailed] = useState(false)
  const start = windowStart(asOf, years)
  useEffect(() => {
    if (model) return
    const controller = new AbortController()
    const { signal } = controller
    pf('/api/portfolio-distributions/forecast-accuracy?saved_only=1', { signal })
      .then(async response => {
        const data = await response.json()
        if (!response.ok || !Array.isArray(data.months)) throw new Error()
        if (!signal.aborted) setMonths(data.months)
      }).catch(() => { if (!signal.aborted) setFailed(true) })
    return () => controller.abort()
  }, [pf, model])
  const evidence = useMemo(() => forecastEvidence(months || [], start, asOf), [months, start, asOf])
  const scores = useMemo(() => rows.map(row =>
    dividendReliability(row, start, asOf, evidence.get(row.ticker))), [rows, start, asOf, evidence])
  const filtered = scores.filter(row => row.ticker.includes(query.trim().toUpperCase()) &&
    (filter === 'All' || (row.band || 'Unscored') === filter))
  const { sorted, sort, onSort } = useTableSort(filtered, columns, { key: 'score', direction: 'asc' })
  const waiting = !model && !failed && !months
  return <section>
    <div className="dist-controls">
      <h2>Dividend Reliability Score</h2>
      <label>History<select value={years} onChange={e => setYears(Number(e.target.value))}>
        {[1, 3, 5].map(n => <option key={n} value={n}>{n} year{n > 1 ? 's' : ''}</option>)}
      </select></label>
      <label>Ticker<input type="search" placeholder="Find a ticker" value={query} onChange={e => setQuery(e.target.value)} /></label>
      <label>Reliability<select value={filter} onChange={e => setFilter(e.target.value)}>
        {['All', ...bands].map(band => <option key={band}>{band}</option>)}
      </select></label>
    </div>
    <p className="dist-note">How predictable were regular payouts per share from {start} through {asOf}? Distribution Health separately checks whether earnings cover payouts. Expand a ticker to see its score.</p>
    <DividendReliabilityGuide />
    {model && <p className="dist-note">Portfolio Builder models use payout history only. Saved account forecasts are excluded.</p>}
    {failed && <p role="alert">Saved forecasts are unavailable. Scores use payout history only. Refresh data to retry.</p>}
    {(loading || waiting) && <p role="status" className="dist-loading"><span className="spinner" />
      {loading ? 'Analyzed ' + scores.length + ' of ' + total + ' holdings…' : 'Checking saved forecasts…'}</p>}
    {!waiting && scores.length > 0 && <div className="forecast-totals">
      {bands.map(band => <span key={band}>{band}<strong>{scores.filter(r => (r.band || 'Unscored') === band).length}</strong></span>)}
      <span>With forecast history<strong>{scores.filter(r => r.forecast != null).length}</strong></span>
    </div>}
    {!waiting && sorted.length > 0 && <div className="holdings-table-wrap dist-table-wrap">
      <table className="holdings-table dist-table">
        <thead><tr>{columns.map(column => <DistributionSortHeader key={column.key} column={column} sort={sort} onSort={onSort} />)}</tr></thead>
        <tbody>{sorted.map(r => <Fragment key={r.ticker}>
          <tr>
            <td><button className="reliability-toggle" aria-expanded={expanded === r.ticker}
              onClick={() => setExpanded(expanded === r.ticker ? null : r.ticker)}>
              <span aria-hidden="true">{expanded === r.ticker ? '▾ ' : '▸ '}</span><span data-security="tickers">{r.ticker}</span>
            </button></td>
            <td className="dist-highlight"><strong className={r.band === 'Low' ? 'dist-negative' : r.band === 'High' ? 'dist-positive' : ''}>
              {r.score == null ? 'Unscored' : r.score + ' · ' + r.band}</strong>
              {r.overdue > 0 ? <small className="reliability-note">Check timing</small> : r.limited && <small className="reliability-note">Short history</small>}
              {r.lockMismatch && <small className="reliability-note" title={'Locked ' + r.frequency + ', market data looks ' + r.detected}>Check locked frequency</small>}</td>
            <td>{r.frequency || '—'}{r.locked && <> · <abbr title={lockedTitle}>locked</abbr></>}
              {r.lockMismatch && <small className="reliability-note">Market data: {r.detected}</small>}</td><td>{r.count}</td><td>{r.variation == null ? '—' : percent(100 * r.variation)}</td>
            <td>{r.missing ?? '—'}</td><td>{r.cuts ?? '—'}</td><td>{percent(r.schedule)}</td>
            <td>{percent(r.forecast)}</td><td>{r.last || '—'}</td>
          </tr>
          {expanded === r.ticker && <tr><td colSpan={columns.length} className="reliability-detail"><Explanation row={r} /></td></tr>}
        </Fragment>)}</tbody>
      </table>
    </div>}
    {!loading && !waiting && !sorted.length && <p>{total ? 'No holdings match these filters.' : 'No positions with positive shares in this portfolio.'}</p>}
  </section>
}

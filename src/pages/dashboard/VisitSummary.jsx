import DistributionRating from '../../components/DistributionRating'
import { Link } from 'react-router-dom'
import { changesFor, sections, validReading } from '../../utils/portfolioVisit'
import { fmt } from './format'
import './VisitSummary.css'

function Change({ kind, first, change: { old, row } }) {
  const item = row || old
  let text
  if (kind === 'payouts') {
    text = (old ? fmt(old.amount, 4) + ' → ' : first ? '' : 'New ') + fmt(row.amount, 4) + ' per share · ex '
  } else if (kind === 'health') {
    text = <>{old && <><DistributionRating status={old.status} /> &rarr; </>}
      <DistributionRating status={row.status} /> &middot; </>
  } else if (kind === 'options') {
    text = (row ? (old ? old.day + ' → ' : 'Due ') : 'Left window · ')
  } else {
    const limit = item.category != null ? item.direction + ' target' :
      (item.metric === 'weight' ? 'holding weight' : 'income share')
    text = row ? (item.category != null ? item.actual + '% · ' : 'Above ') + limit + ' ' + item.target + '%'
      : 'No longer flagged · ' + limit + ' ' + item.target + '%'
  }
  return <li><strong data-security="tickers">{item.ticker || item.category}</strong> {text}{item.day && <time dateTime={item.day}>{item.day}</time>}</li>
}

function Reading({ kind, current, previous }) {
  if (current === undefined) return 'Checking…'
  if (!validReading(kind, current)) return 'Unavailable'
  const first = !validReading(kind, previous?.data)
  if (typeof current === 'number') {
    if (first) return <strong>{fmt(current)}</strong>
    const delta = Math.round((current - previous.data) * 100) / 100
    return <>
      <strong style={{ color: delta > 0 ? 'var(--pos)' : delta < 0 ? 'var(--neg)' : undefined }}>
        {delta === 0 ? 'No change' : (delta > 0 ? '+' : '') + fmt(delta)}
      </strong>
      <small>{fmt(previous.data)} → {fmt(current)}</small>
    </>
  }
  const changes = changesFor(kind, first ? {} : previous.data, current)
  if (first && !changes.length) return '0 on record'
  if (!changes.length) return 'No changes'
  return <details>
    <summary>{changes.length} {first ? 'on record' : changes.length === 1 ? 'change' : 'changes'}</summary>
    <ul>{changes.map((change, i) => <Change key={i} kind={kind} change={change} first={first} />)}</ul>
  </details>
}

export default function VisitSummary({ visit }) {
  if (!visit) return null
  const { previous, current, failed } = visit
  const last = Math.max(0, ...Object.values(previous).map(v => Number(v?.at) || 0))
  return <section className="visit-summary" aria-label="Since your last visit">
    <header>
      <h2>Since your last visit</h2>
      <span>{failed && !last ? 'No saved comparison' : last ? 'Compared with ' + new Date(last).toLocaleString() : 'First visit · Starting point for this portfolio on this device'}</span>
    </header>
    <div className="visit-readings">
      {Object.entries(sections).map(([key, [label, path]]) => <div key={key}>
        <Link to={path}>{label} ↗</Link>
        <Reading kind={key} current={current[key]} previous={previous[key]} />
        {previous[key]?.at && previous[key].at !== last && <small>Last available {new Date(previous[key].at).toLocaleString()}</small>}
        {last > 0 && !previous[key] && validReading(key, current[key]) && <small>First reading</small>}
      </div>)}
    </div>
    {failed && <p role="alert">Could not save this visit in local storage.</p>}
    {current.legacy && <p>Restart the backend to enable event comparisons.</p>}
    <details>
      <summary>What counts as a change?</summary>
      <p>Each portfolio has its own history on this device. Opening the Dashboard starts a visit. Refreshing prices updates the latest figures while keeping the previous visit fixed. Unavailable readings keep their last successful comparison.</p>
      <p>Value includes cash and transfers, so a change is different from investment return. Income compares the next 12 months of calendar estimates. Payouts show newly seen or revised confirmed amounts by ex-date. Health uses the most recent recorded ratings. Open Distribution Health to refresh them.</p>
      <p>Limits include triggered holding weight and income share rules, plus <Link to="/categories">categories</Link> at least five percentage points from target. Options track the first open expiration per trade within 21 days. Leaving a list can also mean a rule changed or a trade closed.</p>
    </details>
  </section>
}

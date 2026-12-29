import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMarketRefresh } from '../context/MarketRefreshContext'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import appPackage from '../../package.json'
import { diagnostics, diagnosticsCsv } from '../utils/diagnostics'
import { saveBlob } from '../utils/fileDownload'
import './HealthOfData.css'

const statusNames = { green: 'Current', amber: 'Needs attention', grey: 'Not loaded' }
const marketPages = {
  'Market Snapshot': '/market-snapshot',
  'Your Financial News': '/financial-news',
  'Commodities': '/commodities',
  'Options Positioning': '/options-positioning',
  'Macro Regime Dashboard': '/macro-dashboard',
}

// A development window can pick up the page before its server restarts.
// Older servers know when a refresh ran, but not whether all quotes arrived.
async function accountTimestamps(pf, signal) {
  const response = await pf('/api/holdings/accrual-summary', { signal })
  if (!response.ok) return []
  const { accounts } = await response.json()
  return accounts.map(account => ({
    name: account.name,
    status: 'amber',
    used_on: 'Dashboard, Holdings, Dividends',
    came_from: 'Refresh log',
    updated: account.last_refresh?.slice(0, 10),
    updated_time: account.last_refresh?.slice(11, 16),
    notes: !account.last_refresh ? 'No refresh recorded.'
      : account.days_since_last_refresh >= 3 ? 'Last refresh was at least 3 days ago.'
        : 'Refresh recorded. Individual prices and dividends could not be verified.',
  }))
}

function Status({ status, children }) {
  return <span className={`health-status health-${status}`}>{children || statusNames[status]}</span>
}

function FeedTable({ rows, portfolio = false, macro = false }) {
  return (
    <div className="health-table">
      <table>
        <thead><tr>
          <th>{portfolio ? 'Account' : 'Feed'}</th><th>Status</th><th>Used on</th>
          <th>Source</th><th>{portfolio ? 'Last check' : 'Last update'}</th><th>Notes</th>
        </tr></thead>
        <tbody>
          {rows.map((r, i) => {
            const destination = r.path || (macro ? '/macro-dashboard' : marketPages[r.used_on])
            return (
              <tr key={r.name + i}>
                <th scope="row">{r.name}</th>
                <td><Status status={r.status} /></td>
                <td>{destination ? <Link to={destination}>{r.used_on}</Link> : r.used_on}</td>
                <td>{r.came_from || '—'}</td>
                <td>
                  {r.updated ? <>{r.updated} {r.updated_time}<small>{r.updated_age}</small></> : '—'}
                </td>
                <td>
                  {r.notes || '—'}
                  {Object.values(r.issues || {}).some(tickers => tickers.length > 6) &&
                    <details>
                      <summary>All affected tickers</summary>
                      {Object.entries(r.issues).map(([reason, tickers]) => (
                        <div key={reason}><strong>{reason}</strong> · {tickers.join(', ')}</div>
                      ))}
                    </details>}
                  {r.data_through && (portfolio || r.data_through !== r.updated) &&
                    <small>{portfolio ? 'Oldest price' : 'Data date'} · {r.data_through}</small>}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function YahooActivity({ activity }) {
  if (!activity) return (
    <section>
      <h2>Yahoo requests by feature</h2>
      <p>Restart the backend to start counting Yahoo requests.</p>
    </section>
  )
  const total = activity.rows.reduce((sum, row) => sum + row.attempts, 0)
  return (
    <section>
      <h2>Yahoo requests by feature · {total.toLocaleString()} attempts</h2>
      <p>Since the backend started on {new Date(activity.since * 1000).toLocaleString()}.
        Counts cover calls through the Yahoo gateway and Yahoo news feeds. Each batch counts once and retries count separately.
        Cache hits and calls held during cooldown are excluded from attempts.</p>
      {activity.rows.length > 0 && <div className="health-table yahoo-activity">
        <table>
          <thead><tr>
            <th>Feature</th><th>Attempts</th><th>Rate limited</th><th>Held back</th><th>Last attempt</th>
          </tr></thead>
          <tbody>
            {activity.rows.map(row => (
              <tr key={row.feature}>
                <th scope="row">{row.feature}</th>
                <td>{row.attempts.toLocaleString()}</td>
                <td className={row.throttled ? 'health-amber' : ''}>{row.throttled.toLocaleString()}</td>
                <td>{row.blocked.toLocaleString()}</td>
                <td>{row.last_attempt ? new Date(row.last_attempt * 1000).toLocaleString() : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>}
    </section>
  )
}

function HealthReport({ data, refresh, refreshing }) {
  const { currentProfileName } = useProfile()
  const [issuesOnly, setIssuesOnly] = useState(false)
  const { portfolio = data.timestamps || [], markets = [], sources, connections, records, backup } = data
  const hasPortfolioCheck = Array.isArray(data.portfolio)
  const checks = [...portfolio, ...markets, ...sources, ...connections, ...records]
  const issues = checks.filter(row => row.status === 'amber').length
  const current = checks.filter(row => row.status === 'green').length
  const shown = rows => rows.filter(r => !issuesOnly || r.status === 'amber')
  const portfolioProblems = portfolio.some(r => r.status === 'amber')
  const portfolioMessage = !hasPortfolioCheck ? 'Portfolio data unverified' : !portfolio.length ? 'No open holdings'
    : portfolioProblems ? 'Portfolio data needs attention' : 'Prices and dividends are current'
  return (
    <>
      <div className="health-summary">
        <strong role="status">
          <Status status={!portfolio.length ? 'grey' : portfolioProblems ? 'amber' : 'green'}>{portfolioMessage}</Status>
        </strong>
        <span>{issues} {issues === 1 ? 'issue' : 'issues'} across {checks.length} checks · {current} passed · {checks.length - current - issues} inactive or not loaded</span>
        <label>
          <input type="checkbox" checked={issuesOnly} onChange={e => setIssuesOnly(e.target.checked)} />
          Show issues only
        </label>
      </div>

      {(!issuesOnly || portfolioProblems) && (
        <section>
          <div className="health-heading">
            <h2>Prices &amp; dividends · {currentProfileName}</h2>
            {portfolio.length > 0 && <button className="btn btn-primary" disabled={refreshing} onClick={refresh}>
              {refreshing ? 'Refreshing…' : 'Refresh Prices & Divs'}
            </button>}
          </div>
          {!hasPortfolioCheck ? <p>Only refresh times are available until the server restarts.</p>
            : portfolio.length ? <p>Prices are checked against the latest trading session. If a quote fails, the app keeps the saved price. Check provider status below before retrying.</p>
              : <p>There are no open holdings to check for this selection.</p>}
          {portfolio.length > 0 && <FeedTable rows={shown(portfolio)} portfolio />}
        </section>
      )}

      {shown(connections).length > 0 && <section>
        <div className="health-heading"><h2>Provider status</h2><Link to="/settings">Settings</Link></div>
        <div className="health-list">
          {shown(connections).map(c => (
            <div key={c.name}>
              <strong>{c.name}</strong>
              <Status status={c.status}>{c.status === 'green' ? 'Ready' : c.status === 'grey' ? 'Inactive' : null}</Status>
              <span>{c.text}</span>
            </div>
          ))}
        </div>
      </section>}

      {!issuesOnly && <YahooActivity activity={data.yahoo_activity} />}

      {shown(markets).length > 0 && <section>
        <h2>Markets &amp; news</h2>
        <p>These checks use the last results from each page. Open a page to load or refresh its data.</p>
        <FeedTable rows={shown(markets)} />
      </section>}

      {shown(sources).length > 0 && <section>
        <h2>Macro Regime Dashboard and Macro History</h2>
        <p>Open a linked page to load its data. Freshness checks account for each feed&apos;s publication schedule.</p>
        <FeedTable rows={shown(sources)} macro />
      </section>}

      {shown(records).length > 0 && <section>
        <h2>Saved history</h2>
        <div className="health-list">
          {shown(records).map(r => (
            <div key={r.name}>
              <strong>{r.name}</strong>
              <Status status={r.status}>{r.status === 'green' ? 'Saved' : null}</Status>
              <span>{r.latest ? `${r.entries.toLocaleString()} ${r.unit} · Latest ${r.latest}` : 'No entries yet'}
                {r.status === 'amber' && ' · Behind the last completed session'}
                {r.note && <small>{r.note}</small>}
              </span>
            </div>
          ))}
        </div>
      </section>}
      {issuesOnly && !issues && <p>No issues found in the available data.</p>}
      {!issuesOnly && <p><Link to="/settings">Database backups</Link> · {backup.text}</p>}
    </>
  )
}

// Holdings a broker exported by CUSIP instead of their ticker. A fund filed
// under its ticker joins the rest of its history; bonds stay as they are.
function CusipHoldings() {
  const pf = useProfileFetch()
  const [rows, setRows] = useState([])
  const [tickers, setTickers] = useState({})
  const [status, setStatus] = useState({})
  const [version, setVersion] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    pf('/api/cusip-holdings', { signal: controller.signal, cache: 'no-store' })
      .then(response => response.ok ? response.json() : { holdings: [] })
      .then(body => { if (!controller.signal.aborted) setRows(body.holdings || []) })
      .catch(() => {})
    return () => controller.abort()
  }, [pf, version])

  if (!rows.length) return null

  // What the box shows: what was typed, else the symbol the CUSIP is priced as.
  const tickerFor = row => tickers[row.cusip] ?? row.priced_as ?? ''

  async function file(row) {
    const { cusip } = row
    const ticker = tickerFor(row).trim().toUpperCase()
    if (!ticker) return
    setStatus(s => ({ ...s, [cusip]: { busy: true } }))
    try {
      const response = await pf('/api/cusip-holdings', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ cusip, ticker }),
      })
      const body = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`)
      setStatus(s => ({
        ...s,
        [cusip]: body.filed
          ? { done: `Filed under ${ticker}. Imports will store ${ticker} from now on.` }
          : { error: body.skipped?.[0] || `Saved. Imports will store ${ticker}; nothing stored under ${cusip} could be moved.` },
      }))
      setVersion(v => v + 1)
    } catch (err) {
      setStatus(s => ({ ...s, [cusip]: { error: err.message } }))
    }
  }

  return (
    <section>
      <h2>Holdings stored under a CUSIP</h2>
      <p>These positions are stored by CUSIP, the 9-character security ID. That is right for a bond. When a broker exports a
        fund or stock by CUSIP instead of its ticker, the position is kept apart from that ticker&apos;s trades and payments,
        and can appear twice. Enter its ticker to file it under that ticker; later imports will store the ticker too.
        Leave bonds as they are.</p>
      <div className="health-list">
        {rows.map(row => (
          <div key={row.cusip}>
            <strong>{row.cusip}</strong>
            <Status status={row.filed_under ? 'green' : 'amber'}>{row.filed_under ? `Filed under ${row.filed_under}` : 'Stored by CUSIP'}</Status>
            <span>
              {row.description || 'No description'} · {row.accounts.join(', ')} · {row.shares.toLocaleString()} shares
              {row.priced_as && <> · priced as {row.priced_as}</>}
              {!row.filed_under && (
                <span className="health-cusip-form">
                  <input aria-label={`Ticker for ${row.cusip}`} placeholder="Fund's ticker" value={tickerFor(row)}
                    onChange={e => setTickers(t => ({ ...t, [row.cusip]: e.target.value }))} />
                  <button className="btn btn-secondary" disabled={status[row.cusip]?.busy || !tickerFor(row).trim()}
                    onClick={() => file(row)}>
                    {status[row.cusip]?.busy ? 'Filing…' : 'File under ticker'}
                  </button>
                </span>
              )}
              {status[row.cusip]?.done && <small>{status[row.cusip].done}</small>}
              {status[row.cusip]?.error && <small role="alert">{status[row.cusip].error}</small>}
            </span>
          </div>
        ))}
      </div>
    </section>
  )
}

function SaveDiagnostics({ data, busy }) {
  const [format, setFormat] = useState('csv')
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)

  async function save() {
    setSaving(true)
    setFailed(false)
    try {
      // A browser or an older desktop shell can still export request history.
      const desktop = await window.portfolioDesktop?.diagnosticEvents?.().catch(() => null)
      const report = diagnostics(appPackage.version, data, desktop)
      const stamp = report.generated_at.slice(0, 19).replaceAll(':', '-')
      const file = format === 'csv'
        ? new Blob([diagnosticsCsv(report)], { type: 'text/csv;charset=utf-8' })
        : new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
      saveBlob(file, `portfolio-diagnostics-${stamp}.${format}`)
    } catch {
      setFailed(true)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="diagnostics-actions">
      <select aria-label="Diagnostics format" value={format} disabled={saving}
        onChange={event => setFormat(event.target.value)}>
        <option value="csv">CSV (Excel)</option>
        <option value="json">JSON</option>
      </select>
      <button className="btn btn-secondary" disabled={busy || saving} onClick={save}
        aria-describedby="diagnostics-privacy">
        {saving ? 'Preparing...' : 'Save diagnostics'}
      </button>
      {failed && <span role="alert">Could not prepare diagnostics. Please try again.</span>}
    </div>
  )
}

function HealthCheck() {
  const pf = useProfileFetch()
  const { profileQueryString } = useProfile()
  const { runMarketRefresh, isRefreshing } = useMarketRefresh()
  const [version, setVersion] = useState(0)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [refreshError, setRefreshError] = useState('')
  const [busy, setBusy] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    setBusy(true)
    setError('')
    pf('/api/data-health?scope=all', { signal: controller.signal, cache: 'no-store' })
      .then(async response => {
        if (!response.ok) throw new Error(`Health check failed (HTTP ${response.status}).`)
        const result = await response.json()
        if (!result.sources || !result.connections || !result.records) throw new Error('Incomplete health report.')
        if (!result.portfolio) {
          const timestamps = await accountTimestamps(pf, controller.signal).catch(() => [])
          if (!controller.signal.aborted) setData({ ...result, timestamps })
        } else if (!controller.signal.aborted) setData(result)
      })
      .catch(err => {
        if (!controller.signal.aborted) {
          setData(null)
          setError(err.message)
        }
      })
      .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [pf, version, isRefreshing])

  // Re-evaluate time-sensitive checks without fetching new market data.
  useEffect(() => {
    const timer = setInterval(() => {
      if (!document.hidden) setVersion(v => v + 1)
    }, 60000)
    return () => clearInterval(timer)
  }, [])

  async function refresh() {
    setRefreshError('')
    try {
      await runMarketRefresh({ profileFetch: pf, profileQueryString })
    } catch (err) {
      setRefreshError(err.message)
    }
  }

  return (
    <div className="page health-page">
      <div className="health-heading">
        <h1>Health of Data</h1>
        <div>
          {data && <span>Checked {data.checked_at}</span>}
          <button className="btn btn-secondary" disabled={busy} onClick={() => setVersion(v => v + 1)}>
            {busy ? 'Checking…' : 'Check again'}
          </button>
          <SaveDiagnostics data={data} busy={busy} />
        </div>
      </div>
      <p id="diagnostics-privacy">
        Save a CSV or JSON file with the app version, recent event logs and anonymized health checks.
        It excludes balances, account names, tickers and API keys. Nothing is sent automatically.
      </p>
      {error && <p role="alert">Could not check data health. {error}</p>}
      {refreshError && <p role="alert">Refresh failed. {refreshError}</p>}
      <CusipHoldings />
      {data && <HealthReport data={data} refresh={refresh} refreshing={isRefreshing} />}
    </div>
  )
}

export default function HealthOfData() {
  const { profileQueryString } = useProfile()
  return <HealthCheck key={profileQueryString} />
}

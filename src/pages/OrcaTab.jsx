import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { API_BASE } from '../config'
import OrcaBacktest from './OrcaBacktest'
import { OrcaReadingsHelp } from './OrcaHelp'
import { QUADS, RULES, formatDate, quadName, signed } from './orcaDisplay'
import './OrcaTab.css'

const PMI_KEY = 'portfolio_orcaManufacturingPmi'
const WEEK_MS = 7 * 24 * 60 * 60 * 1000
const HISTORY_WEEKS = 156
const REFRESH_MS = 30 * 60 * 1000
const monthFormat = new Intl.DateTimeFormat(undefined, { month: 'short', year: 'numeric', timeZone: 'UTC' })
const formatMonth = month => monthFormat.format(new Date(`${month}-01`))

function MarketRule({ rule, reading, mode, confirmationDays }) {
  const display = reading?.[mode]
  return (
    <article className="orca-panel orca-rule" data-primary={rule.id === 'fixed'}>
      <header className="orca-line">
        <h3>{rule.title}</h3>
        {reading && <time dateTime={reading.as_of}>Data through {formatDate(reading.as_of)}</time>}
      </header>
      <p>{rule.explanation}</p>
      {reading ? (
        <>
          <strong className="orca-quad" data-quad={display.quad}>{quadName(display.quad)}</strong>
          <dl className="orca-metrics">
            <dt>{rule.input}</dt><dd>{signed(reading.credit_change, rule.unit)}</dd>
            <dt>10-year Treasury yield change</dt><dd>{signed(reading.yield_change, 'bp')}</dd>
            <dt>In this quad since</dt><dd>{display.since ? formatDate(display.since) : '—'}</dd>
            <dt>Changes in the past year</dt><dd>{display.changes_last_year}</dd>
          </dl>
          {reading.pending_sessions > 0 && (
            <div className="orca-pending">
              {mode === 'confirmed' ? <>Raw <b>{quadName(reading.raw.quad)}</b></> : 'Pending confirmation'}
              <span>{reading.pending_sessions} of {confirmationDays} sessions</span>
            </div>
          )}
        </>
      ) : <p className="orca-unavailable">Daily inputs are unavailable. Try refreshing the data.</p>}
    </article>
  )
}

function WeeklyHistory({ rules, mode }) {
  const available = RULES.filter(rule => rules[rule.id])
  const dates = available.flatMap(rule => Object.keys(rules[rule.id].weekly)).sort()
  if (!dates.length) return null
  const last = Date.parse(dates.at(-1))
  const first = Math.max(Date.parse(dates[0]), last - (HISTORY_WEEKS - 1) * WEEK_MS)
  const weeks = Array.from({ length: (last - first) / WEEK_MS + 1 }, (_, i) => (
    new Date(first + i * WEEK_MS).toISOString().slice(0, 10)
  ))
  return <HistoryChart available={available} rules={rules} mode={mode} weeks={weeks} />
}

function HistoryChart({ available, rules, mode, weeks }) {
  const [inspectedWeek, setInspectedWeek] = useState(null)
  const selected = weeks.includes(inspectedWeek) ? inspectedWeek : weeks.at(-1)
  return (
    <section className="orca-panel">
      <header className="orca-line orca-history-header">
        <h3>Weekly regime history</h3>
        <span>Last available reading each week · {mode === 'raw' ? 'Raw' : 'Confirmed'}</span>
      </header>
      <div className="orca-history-scroll" aria-hidden="true">
        <div className="orca-history-grid" style={{ '--orca-weeks': weeks.length }}>
          {available.map(rule => (
            <div className="orca-history-row" key={rule.id}>
              <span>{rule.title}</span>
              <div className="orca-history-strip">
                {weeks.map(week => {
                  const reading = rules[rule.id].weekly[week]
                  const quad = reading?.[mode]
                  return <span key={week} data-quad={quad} data-inspected={week === selected}
                    title={`${formatDate(reading?.date || week)} · ${reading ? quadName(quad) : 'No reading'}`}
                    onClick={() => setInspectedWeek(week)} />
                })}
              </div>
            </div>
          ))}
        </div>
      </div>
      <div className="orca-line orca-legend">
        {QUADS.map((name, i) => <span key={name} data-quad={i + 1}>Q{i + 1} {name}</span>)}
      </div>
      <label className="orca-week-control">
        <span>Inspect week ending {formatDate(selected)}</span>
        <input type="range" min="0" max={weeks.length - 1} value={weeks.indexOf(selected)}
          aria-valuetext={formatDate(selected)} disabled={weeks.length === 1}
          onChange={e => setInspectedWeek(weeks[Number(e.target.value)])} />
      </label>
      <div className="orca-line orca-week-results" aria-live="polite">
        {available.map(rule => {
          const reading = rules[rule.id].weekly[selected]
          return <span key={rule.id}>{rule.title} <b data-quad={reading?.[mode]}>{reading ? quadName(reading[mode]) : 'No reading'}</b></span>
        })}
      </div>
    </section>
  )
}

function storedPmi() {
  try {
    return JSON.parse(localStorage.getItem(PMI_KEY)) || {}
  } catch {
    return {}
  }
}

function MonthlyCheck({ coreCpi }) {
  const [entries, setEntries] = useState(storedPmi)
  const [selectedMonth, setSelectedMonth] = useState(null)
  const [draft, setDraft] = useState(null)
  const [status, setStatus] = useState('')
  const months = Object.keys(coreCpi).sort().reverse()
  const month = months.includes(selectedMonth) ? selectedMonth : months[0]
  const latest = months.find(value => Number.isFinite(entries[value]))
  const inflation = coreCpi[latest]
  const expanding = entries[latest] > 50
  const rising = inflation?.yoy > inflation?.three_months_prior
  const quad = expanding ? (rising ? 2 : 1) : (rising ? 3 : 4)

  function save(event) {
    event.preventDefault()
    const pmi = event.currentTarget.elements.pmi.valueAsNumber
    if (!month || !Number.isFinite(pmi) || pmi < 0 || pmi > 100) return
    const updated = { ...storedPmi(), [month]: pmi }
    try {
      localStorage.setItem(PMI_KEY, JSON.stringify(updated))
      setEntries(updated)
      setDraft(null)
      setStatus(`Saved PMI for ${formatMonth(month)}.`)
    } catch {
      setStatus('Could not save PMI on this device.')
    }
  }

  return (
    <section className="orca-panel orca-monthly">
      <header className="orca-line">
        <h3>Monthly PMI / core CPI check</h3>
        {latest && <span>{formatMonth(latest)} data</span>}
      </header>
      <p>This estimate uses manufacturing PMI above 50 for expansion and compares the annual core CPI rate with three months earlier.</p>
      {latest && (
        <div className="orca-line orca-monthly-reading">
          <strong className="orca-quad" data-quad={quad}>{quadName(quad)}</strong>
          <span>PMI <b>{entries[latest].toFixed(1)}</b></span>
          <span>Core CPI <b>{inflation.yoy.toFixed(2)}%</b> vs. {inflation.three_months_prior.toFixed(2)}%</span>
          {latest !== months[0] && <span>{formatMonth(months[0])} PMI due for entry</span>}
        </div>
      )}
      {month ? (
        <form onSubmit={save} className="orca-pmi-form">
          <label>Data month
            <select value={month} onChange={e => { setSelectedMonth(e.target.value); setDraft(null); setStatus('') }}>
              {months.map(value => <option key={value} value={value}>{formatMonth(value)}</option>)}
            </select>
          </label>
          <label>Manufacturing PMI
            <input name="pmi" required type="number" min="0" max="100" step="0.1"
              value={draft ?? entries[month] ?? ''} onChange={e => { setDraft(e.target.value); setStatus('') }} />
          </label>
          <button type="submit" className="btn btn-sm">Save PMI</button>
          <a href="https://www.ismworld.org/supply-management-news-and-reports/reports/ism-pmi-reports/"
            target="_blank" rel="noreferrer">Find the ISM release ↗</a>
          {status && <span role="status">{status}</span>}
        </form>
      ) : <p>Core CPI history is unavailable. Try refreshing the data.</p>}
    </section>
  )
}

export default function OrcaTab() {
  const [mode, setMode] = useState('confirmed')
  const [data, setData] = useState(null)
  const [error, setError] = useState(false)
  const [loading, setLoading] = useState(true)
  const inFlight = useRef(null)

  const load = useCallback(async (force = false) => {
    if (inFlight.current) return
    const controller = new AbortController()
    inFlight.current = controller
    setLoading(true)
    setError(false)
    try {
      const response = await fetch(`${API_BASE}/api/macro/orca`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force }), signal: controller.signal,
      })
      if (!response.ok) throw new Error('Orca data request failed')
      const next = await response.json()
      if (!controller.signal.aborted) setData(next)
    } catch {
      if (!controller.signal.aborted) setError(true)
    } finally {
      if (!controller.signal.aborted) {
        inFlight.current = null
        setLoading(false)
      }
    }
  }, [])

  useEffect(() => {
    const initialLoad = window.setTimeout(load, 0)
    const timer = window.setInterval(load, REFRESH_MS)
    return () => {
      window.clearTimeout(initialLoad)
      window.clearInterval(timer)
      inFlight.current?.abort()
      inFlight.current = null
    }
  }, [load])

  const confirmDays = data?.confirmation_days || 10
  return (
    <section className="orca-tab" aria-label="Orca">
      <div className="orca-panel orca-overview">
        <div>
          <h2>Orca market regime</h2>
          <p>Track credit and Treasury yields over {data?.lookback || 126} shared daily observations.</p>
        </div>
        <div className="orca-source">
          <a href="https://app.oraclumcapital.com/macro" target="_blank" rel="noreferrer">Open Oraclum’s dashboard ↗</a>
          <p>Published regime, confidence and transition watch · sign-in required</p>
        </div>
      </div>

      <div className="orca-line orca-controls">
        <div className="orca-line" role="group" aria-label="Market rule filter">
          <button type="button" className="btn btn-sm" aria-pressed={mode === 'confirmed'}
            onClick={() => setMode('confirmed')}>{confirmDays}-session confirmation</button>
          <button type="button" className="btn btn-sm" aria-pressed={mode === 'raw'}
            onClick={() => setMode('raw')}>Raw daily</button>
        </div>
        <button type="button" className="btn btn-sm" disabled={loading} onClick={() => load(true)}>
          {loading ? 'Refreshing…' : 'Refresh data'}
        </button>
      </div>
      <p className="orca-filter-note">
        A new quad must hold for {confirmDays} consecutive available sessions to replace the confirmed reading.
      </p>
      <details className="orca-panel orca-help-disclosure">
        <summary>How this works</summary>
        <OrcaReadingsHelp lookback={data?.lookback} confirmationDays={confirmDays} />
        <Link to="/help?topic=orca">Full Orca help</Link>
      </details>

      {loading && !data && <div className="orca-panel" role="status">Loading Orca market data…</div>}
      {error && <div className="orca-panel orca-error" role="alert">Could not refresh Orca data. {data ? 'Showing the previous readings.' : 'Try Refresh data again.'}</div>}
      {data?.fred_key_required && (
        <div className="orca-panel" role="status">Add and validate a FRED API key in <Link to="/settings">Settings</Link> to calculate Orca readings.</div>
      )}
      {data && !data.fred_key_required && (
        <>
          <div className="orca-rule-grid">
            {RULES.map(rule => <MarketRule key={rule.id} rule={rule} reading={data.rules[rule.id]}
              mode={mode} confirmationDays={confirmDays} />)}
          </div>
          <WeeklyHistory rules={data.rules} mode={mode} />
          <MonthlyCheck coreCpi={data.core_cpi} />
          <OrcaBacktest mode={mode} onModeChange={setMode} confirmationDays={confirmDays} />
          <p className="orca-footnote">ETF prices use the app’s market-data provider. Rates and inflation use FRED.
            {' '}<a href="https://oraclum.substack.com/p/uh-oh-dashboard-changed-regimes-now"
              target="_blank" rel="noreferrer">Orca market-rule write-up ↗</a>
          </p>
        </>
      )}
    </section>
  )
}

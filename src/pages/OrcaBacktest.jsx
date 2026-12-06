import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { API_BASE } from '../config'
import { OrcaBacktestHelp } from './OrcaHelp'
import { RULES, formatDate, quadName, signed } from './orcaDisplay'

const DASH = '—'
const MODES = [['raw', 'Raw daily'], ['confirmed', 'Confirmed']]
const percent = (value, digits = 1) => value == null ? DASH : `${value.toFixed(digits)}%`
const change = (value, unit = '%') => value == null ? DASH : signed(value, unit)
const ratio = (count, total) => total ? `${count} of ${total}` : DASH
const range = sample => `${formatDate(sample.start)} – ${formatDate(sample.end)}`
const METRICS = [
  ['Drawdowns flagged', s => ratio(s.flagged, s.drawdowns)],
  ['Flagged before the 10% breach', s => ratio(s.early, s.drawdowns)],
  ['False alarms', s => ratio(s.false_alarms, s.scored_alarms)],
  ['Median lead time before low (weeks)', s => s.lead_weeks],
  ['Stress runs shorter than 10 sessions', s => s.whipsaws],
  ['Quad changes per year', s => s.flips_per_year],
  ['Median weeks in a quad', s => s.median_weeks],
  ['Time in Q3 or Q4', s => percent(s.stress_pct)],
  ['F1 score', s => s.f1?.toFixed(2)],
]

function Table({ label, columns, rows }) {
  return (
    <div className="orca-table-scroll" tabIndex={0} role="region" aria-label={label}>
      <table className="orca-table" aria-label={label}>
        <thead><tr>{columns.map(col => <th scope="col" key={col}>{col}</th>)}</tr></thead>
        <tbody>{rows.map(({ key, cells }) => (
          <tr key={key}>
            <th scope="row">{cells[0]}</th>
            {cells.slice(1).map((cell, i) => <td key={i}>{cell ?? DASH}</td>)}
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

function Scorecard({ test, earlier }) {
  const rules = RULES.filter(({ id }) => test.summary[id])
  const columns = ['Measure', ...rules.flatMap(rule => MODES.map(([, label]) => `${rule.title} · ${label}`))]
  const rows = METRICS.map(([label, measure]) => ({ key: label,
    cells: [label, ...rules.flatMap(({ id }) => MODES.map(([mode]) => measure(test.summary[id][mode])))],
  }))
  const earlierRows = RULES.flatMap(rule => {
    const sample = earlier[rule.id]
    if (!sample) return []
    return MODES.map(([mode, label]) => {
      const result = sample.summary[rule.id][mode]
      return { key: `${rule.id}-${mode}`, cells: [rule.title, label, range(sample),
        ratio(result.flagged, result.drawdowns), ratio(result.early, result.drawdowns),
        ratio(result.false_alarms, result.scored_alarms), result.flips_per_year, result.f1?.toFixed(2)] }
    })
  })

  return (
    <>
      <div className="orca-line orca-backtest-heading"><h3>Raw versus confirmed</h3><span>{range(test)}</span></div>
      <Table label="Orca historical scorecard" columns={columns} rows={rows} />
      {earlierRows.length > 0 && (
        <details className="orca-backtest-detail">
          <summary>Earlier history through 2012</summary>
          <p>Coverage varies by rule. Each row uses the history available after its inputs have enough observations.</p>
          <Table label="Earlier Orca scorecard" columns={['Market rule', 'Filter', 'Coverage', 'Flagged', 'Early',
            'False alarms', 'Changes / year', 'F1']} rows={earlierRows} />
        </details>
      )}
    </>
  )
}

function DrawdownDetail({ test, mode }) {
  const rules = RULES.filter(({ id }) => test.summary[id])
  const rows = test.drawdowns.map(event => ({
    key: event.peak, cells: [formatDate(event.peak), `${formatDate(event.low)}${event.open ? ' (open)' : ''}`,
      percent(event.fall), formatDate(event.breach), ...rules.map(({ id }) => {
        const flag = event.warnings[id]?.[mode]
        return flag ? `${formatDate(flag.date)} · ${flag.weeks} wk` : 'Missed'
      })],
  }))

  return (
    <details className="orca-backtest-detail">
      <summary>S&amp;P 500 drawdowns of 10% or more</summary>
      <p>Each rule shows the first flag and the weeks from that flag to the low.</p>
      {rows.length > 0 ? <Table label="S&P 500 drawdown warnings"
        columns={['Peak', 'Low', 'Fall', '10% breach', ...rules.map(rule => rule.title)]} rows={rows} />
        : <p>There were no qualifying drawdowns in the available window.</p>}
    </details>
  )
}

function OutcomesDetail({ outcomes, mode }) {
  const rows = RULES.flatMap(rule => (outcomes[rule.id]?.[mode] || []).map(row => ({
    key: `${rule.id}-${row.quad}`, cells: [rule.title, <b data-quad={row.quad}>{quadName(row.quad)}</b>,
      percent(row.time_pct), change(row.one_month), change(row.three_months), percent(row.up_pct),
      percent(row.volatility), row.count],
  })))
  return (
    <details className="orca-backtest-detail">
      <summary>S&amp;P 500 outcomes by quad</summary>
      <p>Price returns use the next 21 or 63 market sessions. Volatility is annualized over the next 21 sessions. Daily samples overlap.</p>
      <Table label="Forward S&P 500 outcomes" columns={['Market rule', 'Quad', 'Time in quad', 'Avg. 1 mo.', 'Avg. 3 mo.',
        '3 mo. positive', 'Next mo. volatility', '3 mo. samples']} rows={rows} />
    </details>
  )
}

function PublishedCalls({ published }) {
  const rows = published.rows.map(row => ({ key: row.date, cells: [formatDate(row.date),
    <b data-quad={row.quad}>{quadName(row.quad)}</b>, change(row.hyg), change(row.yield_change, 'bp'),
    change(row.readings.orca?.yield_change, 'bp'), ...RULES.map(rule => {
      const reading = row.readings[rule.id]
      return reading && <span>{change(reading.credit, rule.unit)} · <b data-quad={reading.quad}>Q{reading.quad}</b></span>
    }), <a href={row.source} target="_blank" rel="noreferrer" aria-label={`Source for ${formatDate(row.date)}`}>Source ↗</a>,
  ] }))
  const variants = published.variants.map(v => ({ key: v.label,
    cells: [v.label, v.error == null ? DASH : `${v.error.toFixed(2)} pp`, v.quotes, ratio(v.hits, v.compared)],
  }))

  return (
    <details className="orca-backtest-detail">
      <summary>Check against Orca’s published calls</summary>
      <p>These six dated examples compare the published call with each local rule’s raw reading on the same observation date.</p>
      <div className="orca-line orca-published-matches">
        {RULES.map(rule => {
          const match = published.matches[rule.id]
          return match?.compared > 0 && <span key={rule.id}>{rule.title} <b>{ratio(match.hits, match.compared)} matched</b></span>
        })}
      </div>
      <Table label="Published Orca calls" columns={['Data date', 'Published quad', 'Reported HYG', 'Reported 10Y', 'Local 10Y',
        ...RULES.map(rule => rule.title), 'Source']} rows={rows} />
      {variants.length > 0 && (
        <details className="orca-backtest-detail">
          <summary>Alternative HYG definitions</summary>
          <p>Each variation changes only the credit input. Average error uses the calls with reported HYG values. The live rule uses the 126-session price return.</p>
          <Table label="Alternative HYG definitions" columns={['Credit definition', 'Average error', 'HYG quotes', 'Calls matched']} rows={variants} />
        </details>
      )}
    </details>
  )
}

export default function OrcaBacktest({ mode, onModeChange, confirmationDays }) {
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(false)
  const pending = useRef(null)

  async function load(force = false) {
    if (pending.current) return
    const controller = new AbortController()
    pending.current = controller
    setLoading(true)
    setError(false)
    try {
      const response = await fetch(`${API_BASE}/api/macro/orca/backtest`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ force }), signal: controller.signal,
      })
      if (!response.ok) throw new Error('Historical Orca request failed')
      const next = await response.json()
      if (!controller.signal.aborted) setReport(next)
    } catch {
      if (!controller.signal.aborted) setError(true)
    } finally {
      if (!controller.signal.aborted) {
        pending.current = null
        setLoading(false)
      }
    }
  }

  useEffect(() => () => pending.current?.abort(), [])

  return (
    <details className="orca-panel orca-backtest" onToggle={e => {
      if (e.currentTarget.open && !report && !error) void load()
    }}>
      <summary><strong>Historical backtest</strong> <span>Drawdown warnings, forward returns and published calls</span></summary>
      <div className="orca-backtest-body">
        <div className="orca-line orca-controls">
          <div className="orca-line" role="group" aria-label="Historical details filter">
            {MODES.map(([value, label]) => <button key={value} type="button" className="btn btn-sm"
              aria-pressed={mode === value} onClick={() => onModeChange(value)}>
              {value === 'confirmed' ? `${confirmationDays}-session confirmation` : label}
            </button>)}
          </div>
          <button className="btn btn-sm" type="button" disabled={loading} onClick={() => load(true)}>
            {loading ? 'Loading backtest…' : 'Refresh backtest'}
          </button>
        </div>
        <details className="orca-backtest-detail orca-help-disclosure">
          <summary>How to read the backtest</summary>
          <OrcaBacktestHelp confirmationDays={confirmationDays} warningSessions={report?.warning_sessions} />
          <Link to="/help?topic=orca">Full Orca help</Link>
        </details>
        {loading && !report && <p role="status">Loading historical market data…</p>}
        {error && <p role="alert">Could not refresh the backtest. {report ? 'Showing previous results.' : 'Try Refresh backtest again.'}</p>}
        {report?.fred_key_required && <p role="status">The backtest requires a validated FRED API key in Settings.</p>}
        {report?.test && <Scorecard test={report.test} earlier={report.earlier} />}
        {report && !report.fred_key_required && !report.test && <p role="status">S&amp;P 500 or market-rule history is insufficient for a backtest.</p>}
        {report?.test && <DrawdownDetail test={report.test} mode={mode} />}
        {report?.test && <OutcomesDetail outcomes={report.test.outcomes} mode={mode} />}
        {report?.published && <PublishedCalls published={report.published} />}
      </div>
    </details>
  )
}

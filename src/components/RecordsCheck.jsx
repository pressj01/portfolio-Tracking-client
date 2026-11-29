import React, { useCallback, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'

// Lists what the imported records are missing: months with nothing on file,
// dividend payments that never arrived, and estimates no broker import has
// replaced yet. The backend does the checking (backend/records_check.py).

const FREQUENCY_LABELS = {
  W: 'weekly', 52: 'weekly', BW: 'every two weeks', SM: 'twice a month', M: 'monthly', Q: 'quarterly',
  SA: 'semi-annual', A: 'annual',
}
const MONTH_NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function monthLabel(ym) {
  const [year, month] = String(ym || '').split('-')
  return `${MONTH_NAMES[Number(month) - 1] || month} ${year}`
}

function monthRange(run) {
  return run.from === run.to ? monthLabel(run.from) : `${monthLabel(run.from)} – ${monthLabel(run.to)}`
}

const listStyle = { margin: '0.25rem 0 0.6rem', paddingLeft: '1.25rem', lineHeight: 1.6 }
const sectionTitle = { fontWeight: 600, marginTop: '0.5rem' }

function PortfolioReport({ report }) {
  const quietRuns = report.empty_months.filter((run) => !run.likely_missing)
  const missingRuns = report.empty_months.filter((run) => run.likely_missing)
  const clean = report.issues === 0

  return (
    <div style={{ borderTop: '1px solid var(--border)', padding: '0.75rem 0' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.75rem', flexWrap: 'wrap' }}>
        <strong>{report.name}</strong>
        <span style={{ color: clean ? 'var(--pos)' : 'var(--warning-money)', fontSize: '0.85rem' }}>
          {report.no_history
            ? 'No transaction history imported'
            : clean ? 'No gaps found' : `${report.issues} item${report.issues === 1 ? '' : 's'} to review`}
        </span>
      </div>
      {!report.no_history && (
        <div style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem' }}>
          Records from {report.first_record} to {report.last_record}: {report.transactions} trades and {report.dividends} broker dividends.
        </div>
      )}
      {report.no_history && (
        <div style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem' }}>
          Only a positions file has been imported here, so there is no history to check. Import this
          account&apos;s transactions to record its dividends and sales.
        </div>
      )}

      {missingRuns.length > 0 && (
        <>
          <div style={sectionTitle}>Periods with nothing on file</div>
          <ul style={listStyle}>
            {missingRuns.map((run) => (
              <li key={run.from}>
                <strong>{monthRange(run)}</strong> ({run.months} month{run.months === 1 ? '' : 's'}): no trades or
                dividends, while {run.tickers_with_gaps.join(', ')} should have paid. Export this period from the
                broker and import it as transactions.
              </li>
            ))}
          </ul>
        </>
      )}

      {report.dividend_gaps.length > 0 && (
        <>
          <div style={sectionTitle}>Dividend payments missing</div>
          <table className="data-table" style={{ fontSize: '0.8rem', margin: '0.25rem 0 0.6rem' }}>
            <thead>
              <tr>
                <th>Ticker</th>
                <th>Pays</th>
                <th>Last payment before</th>
                <th>Next payment on file</th>
                <th style={{ textAlign: 'right' }}>Missing</th>
              </tr>
            </thead>
            <tbody>
              {report.dividend_gaps.map((gap) => (
                <tr key={`${gap.ticker}-${gap.last_before}`}>
                  <td>{gap.ticker}</td>
                  <td>{FREQUENCY_LABELS[gap.frequency] || gap.frequency}</td>
                  <td>{gap.last_before}</td>
                  <td>{gap.next_after}</td>
                  <td style={{ textAlign: 'right' }}>~{gap.missed}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {report.overdue.length > 0 && (
        <>
          <div style={sectionTitle}>Overdue since the last payment</div>
          <ul style={listStyle}>
            {report.overdue.map((item) => (
              <li key={item.ticker}>
                <strong>{item.ticker}</strong> ({FREQUENCY_LABELS[item.frequency] || item.frequency}): last broker
                payment {item.last_payment}, next was due about {item.expected_by}.
              </li>
            ))}
          </ul>
        </>
      )}

      {report.never_paid.length > 0 && (
        <>
          <div style={sectionTitle}>No broker dividends on file</div>
          <ul style={listStyle}>
            {report.never_paid.map((item) => (
              <li key={item.ticker}>
                <strong>{item.ticker}</strong> ({FREQUENCY_LABELS[item.frequency] || item.frequency})
                {item.held_since ? <>, held since {item.held_since}</> : null}
              </li>
            ))}
          </ul>
        </>
      )}

      {report.estimates.length > 0 && (
        <>
          <div style={sectionTitle}>Estimated, waiting for the broker</div>
          <ul style={listStyle}>
            {report.estimates.map((item) => (
              <li key={`${item.ticker}-${item.payment_date}`}>
                <strong>{item.ticker}</strong> {item.payment_date}: {formatMoney(item.amount)} estimated by a price
                refresh. The next transactions import replaces it with the actual payment.
              </li>
            ))}
          </ul>
        </>
      )}

      {report.other_distributions.length > 0 && (
        <>
          <div style={sectionTitle}>Paid, but missing from dividend history</div>
          <ul style={listStyle}>
            {report.other_distributions.map((item) => (
              <li key={item.ticker}>
                <strong>{item.ticker}</strong>: {item.payments} payment{item.payments === 1 ? '' : 's'},{' '}
                {formatMoney(item.total)} ({item.kinds.join(', ')}, {item.first} to {item.last}). The broker import
                kept these as account activity instead of dividends, so dividend history and income totals leave them out.
              </li>
            ))}
          </ul>
        </>
      )}

      {quietRuns.length > 0 && (
        <div style={{ color: 'var(--text-dim-2)', fontSize: '0.8rem' }}>
          Quiet months (nothing on file, no payment expected): {quietRuns.map(monthRange).join(', ')}.
        </div>
      )}
    </div>
  )
}

export default function RecordsCheck() {
  const pf = useProfileFetch()
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const run = useCallback((scope) => {
    setLoading(true)
    setError(null)
    pf(`/api/records-check${scope === 'all' ? '?scope=all' : ''}`)
      .then(async (res) => {
        const body = await res.json()
        if (!res.ok) throw new Error(body.error || 'The records check failed.')
        setData(body)
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  const issues = data ? data.portfolios.reduce((sum, report) => sum + report.issues, 0) : 0

  return (
    <div className="card" style={{ marginTop: '1.5rem' }}>
      <h3>Records Check</h3>
      <p style={{ color: 'var(--text-dim-2)', marginBottom: '0.75rem', fontSize: '0.9rem' }}>
        Finds gaps in imported history: months with no trades or dividends on file, dividend payments
        that never arrived (a payer that went more than {data?.gap_periods ?? 1.6}× its usual interval without one,
        counting only while the position was held), payments overdue since the last one, and estimated payments
        still waiting for the broker. To fill a gap, export that date range from the broker and import it as
        transactions; rows already on file are skipped.
      </p>
      <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
        <button className="btn btn-primary" onClick={() => run('selected')} disabled={loading}>
          {loading ? 'Checking...' : 'Check this portfolio'}
        </button>
        <button className="btn btn-secondary" onClick={() => run('all')} disabled={loading}>
          Check all portfolios
        </button>
      </div>
      {error && <div className="alert alert-error" style={{ marginTop: '0.75rem' }}>{error}</div>}
      {data && (
        <div style={{ marginTop: '0.75rem' }}>
          <div style={{ fontSize: '0.85rem', marginBottom: '0.25rem' }}>
            Checked {data.portfolios.length} portfolio{data.portfolios.length === 1 ? '' : 's'} on {data.checked_on}:{' '}
            {issues === 0 ? 'nothing missing.' : `${issues} item${issues === 1 ? '' : 's'} to review.`}
          </div>
          {data.portfolios.map((report) => <PortfolioReport key={report.profile_id} report={report} />)}
        </div>
      )}
    </div>
  )
}

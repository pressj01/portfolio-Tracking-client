// Performance → Attribution: why the whole account's value
// changed over the selected range, as a waterfall from the beginning value to
// the ending value. Measured sources come from recorded activity; market
// appreciation is the remainder, so the bars always add up.
import { useEffect, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import ThemedPlot from '../components/ThemedPlot'
import { addCustomRangeParams } from '../utils/performancePeriods'
import { formatMoney } from '../utils/money'
import './PerformanceAttribution.css'

const signed = value => (value > 0 ? '+' : value < 0 ? '−' : '') + formatMoney(Math.abs(value))
const share = (value, base) => (base ? `${value / base * 100 >= 0 ? '+' : '−'}${Math.abs(value / base * 100).toFixed(2)}%` : '—')

function Help() {
  return (
    <details className="tracker-help pa-help">
      <summary>How this is worked out</summary>
      <div className="tracker-help-grid">
        <section className="tracker-help-wide">
          <h3>How to use it</h3>
          <ol>
            <li>Choose a range with the Shared Performance Date Range above, such as YTD or 1Y.</li>
            <li>Open this card. The waterfall starts at the account&apos;s value on the first day and ends at its value on the last day.</li>
            <li>Each bar in between is one reason the value moved: green adds, red subtracts. Hover a bar for its amount.</li>
            <li>The table lists every source, including ones that were zero, with each as a share of the beginning value.</li>
          </ol>
        </section>
        <section>
          <h3>The sources</h3>
          <ul>
            <li><strong>Deposits</strong> and <strong>Withdrawals</strong>: money you moved in or out, from imported broker activity marked as external flows, including shares transferred in or out at their value that day.</li>
            <li><strong>Taxes withheld</strong>: tax your broker withheld, kept apart from withdrawals.</li>
            <li><strong>Distributions received</strong>: dividends and distributions actually paid, from the dividend ledger. Estimates are left out.</li>
            <li><strong>Interest earned</strong>: bank, bond and credit interest from imported activity.</li>
            <li><strong>Realized option profits</strong>: profit or loss on option trades closed in the range, from the option trade tracker, including completed legs of trades still open.</li>
            <li><strong>Fees and charges</strong>: broker fees, service fees and margin interest.</li>
          </ul>
        </section>
        <section>
          <h3>Market appreciation</h3>
          <ul>
            <li>What is left once every measured source is accounted for: mostly the price change of your holdings, so the bars always add up to the ending value.</li>
            <li>It also carries anything not measured on its own line, such as gains or losses on stocks you sold, the change in value of option positions still open, and any activity not yet imported.</li>
            <li>Distributions lower a fund&apos;s price when they go ex-dividend, so a high-yield fund&apos;s income shows up as a distribution and its matching price drop as market appreciation.</li>
          </ul>
        </section>
        <section className="tracker-help-wide">
          <h3>When it is unavailable or provisional</h3>
          <ul>
            <li>It needs recorded daily account values and the accounts&apos; full imported broker history for the range, so deposits and withdrawals are known. If the history is shorter, the range is trimmed to what is covered and the dates are shown.</li>
            <li>It always covers the whole account: the Categories filter does not apply.</li>
            <li>Activities still waiting to be classified make it provisional. Classify them with <strong>Review Unclassified Activities</strong> in Opportunity Cost below.</li>
            <li><strong>Investment result</strong> is the change in value excluding your deposits and withdrawals: what the account earned or lost on its own.</li>
          </ul>
        </section>
      </div>
    </details>
  )
}

export default function PerformanceAttribution({ period, start, end, lifetime, defaultOpen = false }) {
  const pf = useProfileFetch()
  const [open, setOpen] = useState(defaultOpen)
  const [result, setResult] = useState(null)

  useEffect(() => {
    if (!open || lifetime) return undefined
    let active = true
    const params = new URLSearchParams({ period })
    addCustomRangeParams(params, period, start, end)
    pf('/api/total-return/attribution?' + params)
      .then(async response => {
        const data = await response.json()
        if (!response.ok) throw new Error(data.error || 'Could not load the attribution.')
        return data
      })
      .then(data => { if (active) setResult(data) })
      .catch(e => { if (active) setResult({ available: false, message: e.message }) })
    return () => { active = false }
  }, [open, lifetime, pf, period, start, end])

  const lines = result?.available ? result.lines : []
  const shown = lines.filter(line => line.residual || Math.abs(line.amount) >= 0.005)
  const chart = result?.available && [{
    type: 'waterfall',
    orientation: 'v',
    x: ['Beginning value', ...shown.map(line => line.label), 'Ending value'],
    y: [result.beginning, ...shown.map(line => line.amount), result.ending],
    measure: ['absolute', ...shown.map(() => 'relative'), 'total'],
    text: [formatMoney(result.beginning), ...shown.map(line => signed(line.amount)), formatMoney(result.ending)],
    textposition: 'outside',
    cliponaxis: false,
    hovertemplate: '%{x}<br>%{text}<extra></extra>',
    connector: { line: { width: 1, dash: 'dot' } },
    increasing: { marker: { color: '#22c55e' } },
    decreasing: { marker: { color: '#ef4444' } },
    totals: { marker: { color: '#3b82f6' } },
  }]

  return (
    <details className="card pa" open={open} onToggle={event => setOpen(event.currentTarget.open)}>
      <summary><strong>Performance Attribution</strong> · why your account value changed over this range</summary>
      {lifetime ? (
        <p className="pa-note">Open G/L is cost-basis gain or loss, not a change in value over a range. Pick a market range such as YTD or 1Y.</p>
      ) : !result ? (
        <p role="status"><span className="spinner" /> Adding up the sources…</p>
      ) : !result.available ? (
        <p className="pa-note" role="status">{result.message || 'Attribution is not available for this range.'}</p>
      ) : (
        <>
          <Help />
          <p className="pa-note">
            {result.period_label ? `${result.period_label} · ` : ''}{result.start} to {result.end}, the whole account, from {result.observations} recorded daily values.
            {result.requested_start && result.requested_start < result.start && (
              <strong className="pa-warn"> Shortened: the range asked for starts {result.requested_start}, but recorded account values and imported broker history for these accounts only cover it from {result.start}.</strong>
            )}
            {result.review > 0 && <strong className="pa-warn"> {result.review} activit{result.review === 1 ? 'y is' : 'ies are'} waiting to be classified, so this is provisional.</strong>}
          </p>
          <div className="pa-cards">
            <div><span>Beginning value</span><strong>{formatMoney(result.beginning)}</strong></div>
            <div><span>Change</span><strong className={result.change >= 0 ? 'positive' : 'negative'}>{signed(result.change)}</strong><small>{share(result.change, result.beginning)}</small></div>
            <div><span>Investment result</span><strong className={result.investment_result >= 0 ? 'positive' : 'negative'}>{signed(result.investment_result)}</strong><small>excluding your deposits and withdrawals</small></div>
            <div><span>Ending value</span><strong>{formatMoney(result.ending)}</strong></div>
          </div>
          <ThemedPlot
            data={chart}
            layout={{ height: 380, margin: { l: 70, r: 20, t: 30, b: 90 }, showlegend: false,
              yaxis: { tickprefix: '$', separatethousands: true, automargin: true }, xaxis: { tickangle: -25 } }}
            config={{ displayModeBar: false, responsive: true }}
            style={{ width: '100%' }}
          />
          <div className="holdings-table-wrap">
            <table className="holdings-table pa-table" aria-label="Performance attribution">
              <thead><tr><th>Source</th><th>Contribution</th><th>Of beginning value</th></tr></thead>
              <tbody>
                <tr className="pa-total"><th scope="row">Beginning value</th><td>{formatMoney(result.beginning)}</td><td /></tr>
                {lines.map(line => (
                  <tr key={line.key}>
                    <th scope="row">{line.label}{line.residual && <small> (the remainder)</small>}</th>
                    <td className={line.amount > 0 ? 'positive' : line.amount < 0 ? 'negative' : ''}>{signed(line.amount)}</td>
                    <td>{share(line.amount, result.beginning)}</td>
                  </tr>
                ))}
                <tr className="pa-total"><th scope="row">Ending value</th><td>{formatMoney(result.ending)}</td><td>{share(result.change, result.beginning)}</td></tr>
              </tbody>
            </table>
          </div>
        </>
      )}
    </details>
  )
}

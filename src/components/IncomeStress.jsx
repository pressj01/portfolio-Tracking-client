import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'
import { marketImpact, runway } from '../utils/incomeStress'

const money = (cents, signed = false) => formatMoney(cents / 100, { signed, convert: false })
const date = iso => new Date(iso).toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric' })

function MarketMove({ market, apply }) {
  const request = useProfileFetch()
  const [fall, setFall] = useState('20')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const pending = useRef(null)
  useEffect(() => () => pending.current?.abort(), [])

  async function run() {
    const controller = new AbortController()
    pending.current = controller
    setLoading(true)
    setError('')
    try {
      const response = await request('/api/stress-test', {
        method: 'POST', signal: controller.signal, headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ scenario: 'custom', assumptions: { market_move: -Number(fall), option_premium_change: 0 } }),
      })
      const result = await response.json()
      if (!response.ok || !result.totals) throw new Error(result.error || result.message || 'Market scenario unavailable.')
      if (!controller.signal.aborted) apply(marketImpact(result))
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message)
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }
  return <div className="cfc-market">
    {market ? <>
      <div className="cfc-row">
        <b>{market.label} · S&amp;P 500 {market.move}%</b>
        <span>Portfolio change {formatMoney(market.valueChange, { signed: true })}</span>
        <button className="btn btn-sm" onClick={() => apply(null)}>Remove market scenario</button>
      </div>
      <p>Dividend change {market.assumptions.dividend_change}% · CEF distributions {market.assumptions.cef_distribution_change}% · Option premiums {market.assumptions.option_premium_change}%.
        Each modeled income change applies to that ticker’s scheduled payments before any additional cut. Unmatched payouts stay unchanged.</p>
    </> : <>
      <div className="cfc-row">
        <label>S&amp;P 500 decline (%)<input type="number" min="0" max="100" disabled={loading}
          value={fall} onChange={e => setFall(e.target.value)} /></label>
        <button className="btn btn-sm" disabled={loading || !(fall > 0 && fall <= 100)} onClick={run}>
          {loading ? 'Loading market history…' : 'Apply decline'}
        </button>
        <Link to="/diversification/stress">Explore historical market scenarios →</Link>
      </div>
      <p>Price declines affect portfolio value. Only changes in payouts affect cash. This model holds premiums flat and adjusts option-income payments with price. Use a payout cut to test other distributions.</p>
      {error && <p role="alert">{error}</p>}
    </>}
  </div>
}

export function StressControls({ scenario, setScenario, tickers, dripCount, start, end, currency }) {
  function update(patch) {
    setScenario(previous => ({ ...previous, ...patch }))
  }
  return <section className="card cfc-stress">
    <h2>Test a change</h2>
    <p>Combine changes below. They affect this forecast only. Payout changes apply across the full 90 days.</p>
    <div className="cfc-row">
      <label>Apply cut to
        <select value={scenario.ticker} onChange={e => update({ ticker: e.target.value })}>
          <option value="">All distributions</option>
          {tickers.map(t => <option key={t} value={t}>{t}</option>)}
        </select>
      </label>
      <label>Payout cut (%)
        <input type="number" min="0" max="100" step="any" value={scenario.cut}
          onChange={e => update({ cut: e.target.value === '' ? '' : Math.max(0, Math.min(100, Number(e.target.value))) })} />
      </label>
      <button className="btn btn-sm" onClick={() => update({ cut: scenario.cut === 100 ? 0 : 100 })}>
        {scenario.cut === 100 ? 'Restore payouts' : 'Suspend payouts'}
      </button>
      <label className="cfc-check"><input type="checkbox" checked={scenario.pause} disabled={!dripCount}
        onChange={e => update({ pause: e.target.checked })} />Pause reinvestment</label>
    </div>
    <p>{dripCount ? 'Pausing reinvestment makes projected DRIP payments available as cash after tax.' : 'No projected reinvested payments in this window.'}</p>
    <div className="cfc-row">
      <label>Extra expense ({currency})<input type="number" min="0" step="0.01" placeholder="0.00"
        value={scenario.amount} onChange={e => update({ amount: e.target.value })} /></label>
      <label>Pay on<input type="date" min={start} max={end} value={scenario.date}
        onChange={e => update({ date: e.target.value })} /></label>
      <label className="cfc-check"><input type="checkbox" checked={scenario.recurring}
        onChange={e => update({ recurring: e.target.checked })} />Repeat monthly</label>
    </div>
    {scenario.amount < 0 && <p role="alert">Enter a positive expense to include it.</p>}
    {scenario.amount > 0 && (scenario.date < start || scenario.date > end) &&
      <p role="alert">Choose a date inside the forecast to include this expense.</p>}
    <MarketMove market={scenario.market} apply={market => update({ market })} />
  </section>
}

export function RunwaySummary({ base, stressed, opening, minimum, select }) {
  const { months, safeDays, negative, breach, buffer } = runway(base, stressed, opening, minimum)
  const start = stressed.days[0].date
  const label = day => day < start ? 'Today' : date(day)
  return <section aria-label="Cash runway">
    <div className="cfc-stats" aria-live="polite">
      <button disabled={!negative || negative < start} onClick={() => select(negative)}>Cash runway
        <strong className={negative ? 'out' : 'in'}>{negative ? safeDays : '90+'} {safeDays === 1 ? 'day' : 'days'}</strong>
        {negative ? 'First negative balance · ' + label(negative) : 'No negative balance in this forecast'}</button>
      <button disabled={!breach || breach < start} onClick={() => select(breach)}>First below minimum
        <strong className={breach ? 'out' : 'in'}>{breach ? label(breach) : 'None'}</strong>
        Minimum {money(minimum)}</button>
      <div>Extra cash needed<strong>{money(buffer)}</strong>To stay at or above the minimum</div>
      <div>Change in closing cash<strong>{money(stressed.closing - base.closing, true)}</strong>
        Compared with {money(base.closing)} without changes</div>
    </div>
    <h2>Monthly surplus or deficit</h2>
    <p>Both forecasts use the same opening cash and dividend estimate setting. The scenario includes delays and added expenses. Partial months include only the dates shown.</p>
    <div className="cfc-scroll">
      <table className="cfc-months">
        <thead><tr><th>Dates</th><th>Baseline net</th><th>Money in</th><th>Money out</th><th>Scenario net</th><th>Closing cash</th></tr></thead>
        <tbody>{months.map(row => <tr key={row.start}>
          <th><button className="cfc-link" onClick={() => select(row.start)}>{date(row.start)} – {date(row.end)}</button></th>
          <td>{money(row.baseline, true)}</td><td>{money(row.incoming)}</td><td>{money(row.outgoing)}</td>
          <td className={row.net < 0 ? 'out' : 'in'}>{money(row.net, true)}</td><td>{money(row.closing)}</td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>
}

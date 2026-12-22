import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useCurrency } from '../context/CurrencyContext'
import { formatMoney } from '../utils/money'
import './AssignmentCalendar.css'

const PATH = '/api/option-trades/assignment-calendar'
const DASH = '—'
const money = (value, options) => formatMoney(value, options)
const usd = value => formatMoney(value, { currency: 'USD', convert: false })
const shares = value => value == null ? DASH : Number(value).toLocaleString('en-US', { maximumFractionDigits: 4 })
const pct = value => value == null ? DASH : `${Number(value).toFixed(1)}%`
const dateText = iso => new Date(`${iso}T00:00:00Z`).toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' })
const dayCount = days => days === 0 ? 'today' : days === 1 ? 'tomorrow' : `in ${days} days`

async function readJSON(response) {
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(body.error || `Request failed (${response.status})`)
  return body
}

function legLabel(leg) {
  return `${leg.side === 'SHORT' ? 'Short' : 'Long'} ${leg.contracts} × ${leg.underlying} ${leg.strike.toLocaleString('en-US')} ${leg.option_type === 'PUT' ? 'put' : 'call'}`
}

function Moneyness({ leg }) {
  if (!leg.moneyness) return <span className="oac-dim">No price</span>
  const tone = leg.moneyness === 'ITM' ? 'oac-itm' : leg.moneyness === 'ATM' ? 'oac-atm' : 'oac-otm'
  const name = { ITM: 'In the money', ATM: 'At the money', OTM: 'Out of the money' }[leg.moneyness]
  return <span className={`oac-badge ${tone}`} title={`${leg.underlying} at ${usd(leg.price)} is ${Math.abs(leg.distance_pct).toFixed(1)}% ${leg.distance_pct >= 0 ? 'above' : 'below'} the strike`}>
    {name}
  </span>
}

function LegRow({ leg, onToggle }) {
  const effect = leg.settlement === 'cash'
    ? `${leg.cash_effect >= 0 ? 'Receives' : 'Pays'} ${usd(Math.abs(leg.cash_effect))} in cash`
    : leg.share_effect > 0
      ? `Buys ${shares(leg.share_effect)} shares for ${usd(-leg.cash_effect)}`
      : `Sells ${shares(-leg.share_effect)} shares for ${usd(leg.cash_effect)}`
  return <tr className={leg.assigned ? 'oac-settles' : ''}>
    <td>
      <strong>{legLabel(leg)}</strong>
      <small>{leg.strategy_type}{leg.settlement === 'cash' ? ' · settles in cash' : ''}</small>
      {leg.protected_by.length > 0 && <small>Offset by the long {leg.option_type === 'PUT' ? 'put' : 'call'} at {leg.protected_by.map(p => p.strike.toLocaleString('en-US')).join(', ')}</small>}
    </td>
    <td><Moneyness leg={leg} /></td>
    <td>
      {leg.put_commitment > 0 && <>{usd(leg.put_commitment)}{leg.gross_put_commitment > leg.put_commitment && <small title="If only the short put were assigned before the long one is exercised">{usd(leg.gross_put_commitment)} before the offset</small>}</>}
      {leg.shares_pledged > 0 && <>{shares(leg.shares_pledged)} shares</>}
      {!leg.put_commitment && !leg.shares_pledged && <span className="oac-dim">{DASH}</span>}
    </td>
    <td>
      {leg.ex_dividend
        ? <span className={leg.ex_dividend.early_risk ? 'oac-badge oac-itm' : 'oac-badge'} title={leg.ex_dividend.early_risk ? 'An in-the-money short call is often assigned the trading day before the ex-date, so the buyer collects the dividend' : 'The ex-date falls before this option expires'}>
          Ex-div {dateText(leg.ex_dividend.date)}{leg.ex_dividend.projected ? ' (est.)' : ''}{leg.ex_dividend.amount ? ` · ${usd(leg.ex_dividend.amount)}` : ''}
        </span>
        : <span className="oac-dim">{DASH}</span>}
    </td>
    <td>
      <label className="oac-check" title={leg.assumed_by_default ? 'In the money at the assumed price, so assumed to settle' : 'Out of the money at the assumed price, so assumed to expire'}>
        <input type="checkbox" checked={leg.assigned} onChange={e => onToggle(leg.leg_id, e.target.checked)} />
        {leg.side === 'SHORT' ? 'Assigned' : 'Exercised'}
      </label>
      {leg.assigned && <small>{effect}</small>}
    </td>
  </tr>
}

function Expiration({ expiration, available, onToggle }) {
  const used = available > 0 ? Math.min(100, expiration.cumulative_put_commitment / available * 100) : expiration.cumulative_put_commitment > 0 ? 100 : 0
  return <section className="oac-expiration">
    <header className="oac-row">
      <div>
        <h3>{dateText(expiration.date)} <span className="oac-dim">· {dayCount(expiration.days)}</span></h3>
        <small>{expiration.legs.length} {expiration.legs.length === 1 ? 'leg' : 'legs'} · {expiration.underlyings.join(', ')}
          {expiration.overlapping_positions > 1 && <b className="oac-warn"> · {expiration.overlapping_positions} positions expire together</b>}</small>
      </div>
      {expiration.cumulative_put_commitment > 0 && <div className="oac-meter" title="Cash every short put through this date could take, against the account's cash">
        <span>Puts through this date {usd(expiration.cumulative_put_commitment)} of {money(available)} cash</span>
        <i><b className={expiration.shortfall > 0 ? 'oac-over' : ''} style={{ width: `${used}%` }} /></i>
        {expiration.shortfall > 0 && <span className="oac-warn">Short {usd(expiration.shortfall)}</span>}
      </div>}
    </header>
    <div className="oac-scroll"><table className="oac-table">
      <thead><tr><th>Position</th><th>At the assumed price</th><th>If assigned, needs</th><th>Ex-dividend</th><th>What-if</th></tr></thead>
      <tbody>{expiration.legs.map(leg => <LegRow key={leg.leg_id} leg={leg} onToggle={onToggle} />)}</tbody>
    </table></div>
  </section>
}

function Preview({ account }) {
  const p = account.preview
  if (!p.assigned_legs.length) {
    return <p className="oac-dim">No leg settles at the assumed prices. Tick a leg&apos;s box, or lower or raise a price above, to see what an assignment would change.</p>
  }
  const incomeChange = p.income_after - p.income_before
  return <>
    <div className="oac-stats oac-stats-small">
      <div><span>Cash</span><strong>{money(p.cash_after)}</strong><em>was {money(p.cash_before)}{p.cash_weight_after != null && <> · {pct(p.cash_weight_after)} of the account</>}</em></div>
      <div><span>Account value</span><strong>{money(p.value_after)}</strong><em>was {money(p.value_before)} at the assumed prices</em></div>
      <div><span>Estimated yearly income</span><strong>{money(p.income_after)}</strong>
        <em className={incomeChange > 0 ? 'oac-up' : incomeChange < 0 ? 'oac-down' : ''}>{money(incomeChange, { signed: true })}{p.income_unknown.length > 0 && <> · not counted: {p.income_unknown.join(', ')}</>}</em></div>
    </div>
    {p.cash_after < 0 && <p className="oac-warn" role="alert">Cash would go below zero by {money(-p.cash_after)}: the broker would need margin, or you would need to add cash or sell something first.</p>}
    {p.short_stock.length > 0 && <p className="oac-warn" role="alert">Assignment would leave you short {p.short_stock.join(', ')}: the calls pledge more shares than the account holds.</p>}
    {p.changes.length > 0 && <div className="oac-scroll"><table className="oac-table oac-preview">
      <thead><tr><th>Holding</th><th>Shares</th><th>Value</th><th>Share of account</th><th>Yearly income</th></tr></thead>
      <tbody>{p.changes.map(row => <tr key={row.ticker}>
        <td><strong>{row.ticker}</strong></td>
        <td>{shares(row.shares_before)} → <b>{shares(row.shares_after)}</b></td>
        <td>{money(row.value_before)} → <b>{money(row.value_after)}</b></td>
        <td>{pct(row.weight_before)} → <b>{pct(row.weight_after)}</b></td>
        <td>{row.income_before == null ? DASH : money(row.income_before)} → <b>{row.income_after == null ? 'unknown' : money(row.income_after)}</b></td>
      </tr>)}</tbody>
    </table></div>}
  </>
}

function Account({ account, onToggle }) {
  return <section className="card oac-account">
    <header className="oac-row">
      <div>
        <h2>{account.name}</h2>
        <small>Cash {money(account.cash)}{account.money_market > 0 && <> + money market {money(account.money_market)}</>} = <b>{money(account.available_cash)}</b> available
          {account.cash_as_of && <> · cash recorded {dateText(account.cash_as_of.slice(0, 10))}</>}</small>
      </div>
      <div className="oac-account-totals">
        <span>Put commitments <b>{usd(account.put_commitment)}</b></span>
        {account.put_shortfall > 0 && <span className="oac-warn">Short {usd(account.put_shortfall)}</span>}
      </div>
    </header>

    {account.warnings.length > 0 && <ul className="oac-warnings">{account.warnings.map((w, i) => <li key={i} className={`oac-w-${w.kind}`}>{w.text}</li>)}</ul>}

    {account.calls.length > 0 && <>
      <h3>Shares pledged to calls</h3>
      <div className="oac-scroll"><table className="oac-table oac-compact">
        <thead><tr><th>Stock</th><th>Pledged</th><th>Held</th><th>Free</th><th>Uncovered</th></tr></thead>
        <tbody>{account.calls.map(c => <tr key={c.ticker}><td><strong>{c.ticker}</strong></td><td>{shares(c.pledged)}</td><td>{shares(c.held)}</td><td>{shares(c.free)}</td>
          <td className={c.shortfall > 0 ? 'oac-warn' : ''}>{c.shortfall > 0 ? shares(c.shortfall) : 'None'}</td></tr>)}</tbody>
      </table></div>
    </>}

    {account.expirations.length > 0 && <h3>By expiration</h3>}
    {account.expirations.map(e => <Expiration key={e.date} expiration={e} available={account.available_cash} onToggle={onToggle} />)}

    {account.open_leg_count > 0 && <>
      <h3>After the assumed assignments</h3>
      <Preview account={account} />
    </>}

    {account.expired.length > 0 && <div className="oac-expired">
      <h3>Past expiration, still open in the ledger</h3>
      <p>These legs expired but no expiration, assignment or exercise has been recorded, so they are left out of the totals above.
        Settle them on <NavLink to="/option-trades">Option Trades</NavLink>, or import the broker&apos;s assignment records.</p>
      <ul>{account.expired.map(leg => <li key={leg.leg_id}>{legLabel(leg)} · expired {dateText(leg.expiration)}{leg.moneyness && <> · now {leg.moneyness === 'ITM' ? 'in' : leg.moneyness === 'ATM' ? 'at' : 'out of'} the money</>}</li>)}</ul>
    </div>}
  </section>
}

function PriceInputs({ prices, assumed, setAssumed }) {
  const tickers = Object.keys(prices)
  if (!tickers.length) return null
  return <section className="card oac-prices">
    <div className="oac-row">
      <div><h2>Assumed prices</h2>
        <small>Each starts at the latest price. Change one to see which options would be in the money and what assignment would do.</small></div>
      <button className="btn" disabled={!Object.keys(assumed).length} onClick={() => setAssumed({})}>Reset prices</button>
    </div>
    <div className="oac-price-grid">{tickers.map(ticker => {
      const row = prices[ticker]
      return <label key={ticker}>
        <span>{ticker}{row.cash_settled && <small> index</small>}</span>
        <input type="number" min="0" step="any" inputMode="decimal"
          value={assumed[ticker] ?? (row.market ?? '')}
          placeholder={row.market == null ? 'No price' : ''}
          onChange={e => {
            const value = e.target.value
            setAssumed(current => {
              const next = { ...current }
              if (value === '' || Number(value) === row.market) delete next[ticker]
              else next[ticker] = value
              return next
            })
          }} />
        <small>{row.market == null ? 'No market price' : assumed[ticker] != null ? `Market ${usd(row.market)}` : 'Market price'}</small>
      </label>
    })}</div>
  </section>
}

// Keyed on the portfolio: another portfolio starts from market prices and the
// default assignments.
export default function AssignmentCalendar() {
  const { profileQueryString } = useProfile()
  return <Calendar key={profileQueryString} />
}

function Calendar() {
  useCurrency()
  const request = useProfileFetch()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [assumed, setAssumed] = useState({})
  const [assigned, setAssigned] = useState({})
  const first = useRef(true)

  useEffect(() => {
    let stale = false
    const delay = first.current ? 0 : 350
    first.current = false
    const timer = setTimeout(async () => {
      setLoading(true)
      try {
        const body = Object.keys(assumed).length || Object.keys(assigned).length
          ? await readJSON(await request(PATH, {
            method: 'POST', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prices: assumed, assigned }),
          }))
          : await readJSON(await request(PATH))
        if (!stale) { setData(body); setError('') }
      } catch (e) {
        if (!stale) setError(e.message)
      } finally {
        if (!stale) setLoading(false)
      }
    }, delay)
    return () => { stale = true; clearTimeout(timer) }
  }, [request, assumed, assigned])

  const toggle = (legId, value) => setAssigned(current => ({ ...current, [legId]: value }))
  const accounts = useMemo(() => data?.accounts || [], [data])
  const totals = data?.totals

  return <div className="page oac">
    <header className="oac-row">
      <div>
        <h1>Options Assignment Calendar</h1>
        <p className="oac-lede">What would change if my open options were assigned?</p>
        <p>Open options by account and expiration: the cash short puts could take, the shares short calls pledge, ex-dividend dates
          that can bring an early assignment, and the account after the assignments you assume. Everything here is hypothetical:
          nothing changes your recorded trades.</p>
      </div>
      <Link className="btn" to="/help?topic=option-assignment-calendar">? How this works</Link>
    </header>

    {error && <p className="oac-warn" role="alert">{error}</p>}
    {!data && loading && <p className="oac-dim">Loading open options…</p>}

    {data && totals && <div className="oac-stats">
      <div><span>Open option legs</span><strong>{totals.open_legs}</strong><em>in {accounts.filter(a => a.open_leg_count).length} {accounts.filter(a => a.open_leg_count).length === 1 ? 'account' : 'accounts'}{loading ? ' · updating…' : ''}</em></div>
      <div><span>Short put commitments</span><strong>{usd(totals.put_commitment)}</strong><em>against {money(totals.available_cash)} cash and money market</em></div>
      <div><span>Accounts short of cash</span><strong className={totals.shortfall_accounts ? 'oac-warn' : ''}>{totals.shortfall_accounts}</strong><em>if every short put were assigned</em></div>
      <div><span>Accounts with uncovered calls</span><strong className={totals.uncovered_call_accounts ? 'oac-warn' : ''}>{totals.uncovered_call_accounts}</strong><em>calls pledging more shares than held</em></div>
    </div>}

    {data && <PriceInputs prices={data.prices} assumed={assumed} setAssumed={setAssumed} />}

    {data && !accounts.length && <section className="card oac-empty">
      <h2>No open options</h2>
      <p>This portfolio has no open option trades. Record them on <NavLink to="/option-trades">Option Trades</NavLink> or
        bring them in with <NavLink to="/option-trades/import">Import Option Trades</NavLink>.</p>
    </section>}

    {data && totals?.expired_legs > 0 && !totals.open_legs && <p className="oac-dim">Only expired legs are still open; they are listed under their account below.</p>}

    {accounts.map(account => <Account key={account.profile_id} account={account} onToggle={toggle} />)}
  </div>
}

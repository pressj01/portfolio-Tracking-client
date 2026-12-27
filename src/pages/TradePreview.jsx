import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useCurrency } from '../context/CurrencyContext'
import { formatMoney } from '../utils/money'
import { positions } from '../utils/replacement'
import { request, resolveBuy } from '../utils/securityQuote'
import { accountImpact, blankPurchase, MAX_PURCHASES, purchaseFunding, purchasePlan, RULE_CHANGE, sectorMoves, validatePurchases } from '../utils/tradePreview'
import './ReplacementAnalyzer.css'
import './TradePreview.css'

const money = n => n == null ? '—' : formatMoney(n)
const signed = n => n == null ? '—' : formatMoney(n, { signed: true })
const pct = n => n == null ? '—' : n.toFixed(2) + '%'
const points = n => (n > 0 ? '+' : '') + n.toFixed(2) + ' pp'
const num = n => n == null ? '—' : n.toLocaleString('en-US', { maximumFractionDigits: 4 })
const month = annual => annual == null ? null : annual / 12
const TIER = { high: 'High closure risk', elevated: 'Elevated closure risk', watch: 'Closure watch' }

function Impact({ plan, accountValue }) {
  const { before: a, after: b } = plan
  const account = accountImpact(accountValue, plan.added)
  const rows = [
    ['Annual income', a?.income, b.income, money, signed],
    ['Average monthly income', month(a?.income), month(b.income), money, signed],
    ['Income yield on holdings', a?.yieldPct, b.yieldPct, pct, points],
    ['Largest position', a?.largest, b.largest, v => v ?? '—'],
    ['Largest weight', a?.largestPct, b.largestPct, pct, points],
    ['Top five weight', a?.topFive, b.topFive, pct, points],
    ['Concentration index (HHI)', a?.concentration, b.concentration, n => n == null ? '—' : n.toFixed(1), n => (n > 0 ? '+' : '') + n.toFixed(1)],
  ]
  return <div className="ra-scroll"><table>
    <caption>Portfolio impact</caption>
    <thead><tr><th>Measure</th><th>Now</th><th>After purchase</th><th>Change</th></tr></thead>
    <tbody>
      <tr>
        <th scope="row">Account value (including cash)</th>
        <td>{money(account.before)}</td><td>{money(account.after)}</td>
        <td>{account.change === 0 ? money(0) : signed(account.change)}</td>
      </tr>
      {rows.map(([name, x, y, format, delta]) => <tr key={name}>
        <th scope="row">{name}</th><td>{format(x)}</td><td>{format(y)}</td>
        <td>{x == null || y == null || !delta ? '—' : delta(y - x)}</td>
      </tr>)}
    </tbody>
  </table></div>
}

function Purchases({ plan, facts }) {
  return <div className="ra-scroll"><table>
    <caption>Proposed purchases</caption>
    <thead><tr>{['Ticker', 'Amount', 'Price', 'Shares', 'Yield', 'Annual income', 'Position weight', 'Share of income', 'Yield source', 'Notes'].map(s =>
      <th key={s} className={s === 'Yield source' || s === 'Notes' ? 'tp-text' : undefined}>{s}</th>)}</tr></thead>
    <tbody>{plan.buys.map(buy => {
      const f = facts?.[buy.ticker] || {}
      const notes = [
        buy.held && 'Adds to a held position',
        f.closure_tier && TIER[f.closure_tier] + (f.assets ? ` (${money(f.assets)} assets)` : ''),
        f.discount != null && `CEF ${f.discount >= 0 ? 'discount' : 'premium'} ${Math.abs(f.discount).toFixed(2)}%`,
        !buy.yieldPct && 'Zero yield: check the symbol or enter an override',
      ].filter(Boolean)
      return <tr key={buy.ticker}>
        <th scope="row" data-security="tickers">{buy.ticker}</th>
        <td>{money(buy.value)}</td><td>{money(buy.price)}</td><td>{num(buy.shares)}</td>
        <td>{pct(buy.yieldPct)}</td><td>{money(buy.income)}</td><td>{pct(buy.weightPct)}</td>
        <td>{pct(buy.incomeSharePct)}</td><td className="tp-text">{buy.source}</td>
        <td className="tp-notes">{notes.join(' · ') || '—'}</td>
      </tr>
    })}</tbody>
  </table></div>
}

function Rules({ check }) {
  if (check === undefined) return <p role="status">Checking My Rules and sector exposure…</p>
  if (check === null) return <p role="alert">My Rules could not be checked. The income and concentration figures above are unaffected.</p>
  if (!check.rules.length) {
    return <p>No rules saved for this portfolio. Add limits such as a maximum holding weight under <Link to="/action-center">Action Center → My Rules</Link> and this preview will check them.</p>
  }
  const broken = check.rules.filter(r => r.change === 'breaks').length
  return <div className="ra-scroll"><table className="tp-rules">
    <caption>My Rules {broken ? `· ${broken} would break` : '· none would break'}</caption>
    <thead><tr><th>Rule</th><th>Now</th><th>After purchase</th><th>Result</th></tr></thead>
    <tbody>{check.rules.map(rule => {
      const change = RULE_CHANGE[rule.change]
      return <tr key={rule.id}>
        <th scope="row"><Link to={rule.route}>{rule.title}</Link></th>
        <td>{rule.before ?? '—'}</td><td>{rule.after ?? '—'}</td>
        <td><span className={'tp-badge tp-' + change.tone}>{change.label}</span></td>
      </tr>
    })}</tbody>
  </table>
  <p>Snoozed rules are checked as if active. Portfolio NAV erosion is not previewed because it needs a full NAV assessment of the new mix.</p>
  </div>
}

function Sectors({ sectors }) {
  if (!sectors) return null
  const rows = sectorMoves(sectors.rows)
  return <div className="ra-scroll">
    <table>
      <caption>Sector and asset-class shift</caption>
      <thead><tr><th>Exposure</th><th>Now</th><th>After purchase</th><th>Change</th></tr></thead>
      <tbody>{rows.length ? rows.map(row => <tr key={row.name}>
        <th scope="row">{row.name}</th><td>{pct(row.before_pct)}</td><td>{pct(row.after_pct)}</td><td>{points(row.change_pp)}</td>
      </tr>) : <tr><td colSpan="4">No sector moves by 0.1 point or more.</td></tr>}</tbody>
    </table>
    <p>Shares of the whole portfolio, looking through funds to what they hold, as on <Link to="/diversification/sectors">Sector Exposure</Link>.
      {sectors.unresolved.length > 0 && ` No sector data yet for ${sectors.unresolved.join(', ')}; it counts as Unclassified.`}</p>
  </div>
}

function Preview() {
  const { currentProfileName } = useProfile()
  const { displayCurrency, usdToCadRate } = useCurrency()
  const rate = displayCurrency === 'CAD' ? usdToCadRate : 1
  const pf = useProfileFetch()
  const [book, setBook] = useState(null)
  const [accountValue, setAccountValue] = useState(undefined)
  const [rows, setRows] = useState([blankPurchase()])
  const [plan, setPlan] = useState(null)
  const [check, setCheck] = useState(undefined)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const pending = useRef(null)

  useEffect(() => {
    const controller = new AbortController()
    request(pf, '/api/holdings', controller.signal)
      .then(data => { if (!controller.signal.aborted) setBook(positions(data)) })
      .catch(e => { if (!controller.signal.aborted) setError(e.message) })
    request(pf, '/api/portfolio-value', controller.signal)
      .then(data => { if (!controller.signal.aborted) setAccountValue(data.account_value ?? null) })
      .catch(() => { if (!controller.signal.aborted) setAccountValue(null) })
    return () => { controller.abort(); pending.current?.abort() }
  }, [pf])

  if (!book) return <p role={error ? 'alert' : 'status'}>{error || 'Loading holdings…'}</p>
  const problem = validatePurchases(rows)
  const funding = purchaseFunding(rows)

  function invalidate() {
    pending.current?.abort()
    setBusy(false)
    setError('')
    setPlan(null)
    setCheck(undefined)
  }
  function update(next) {
    invalidate()
    setRows(next)
  }
  function change(i, patch) {
    update(rows.map((row, j) => i === j ? { ...row, ...patch } : row))
  }
  async function preview(event) {
    event.preventDefault()
    if (problem || busy) return
    invalidate()
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    try {
      const resolved = await Promise.all(rows.map(async row => ({
        ...await resolveBuy(row, book, pf, controller.signal),
        amount: Number(row.amount) / rate,
        distributions: Number(row.distributions) / rate,
      })))
      if (controller.signal.aborted) return
      const next = purchasePlan(book, resolved)
      setPlan(next)
      setBusy(false)
      request(pf, '/api/trade-preview', controller.signal, {
        purchases: next.buys.map(b => ({ ticker: b.ticker, amount: b.value, annual_income: b.income })),
      }).then(data => { if (!controller.signal.aborted) setCheck(data) })
        .catch(() => { if (!controller.signal.aborted) setCheck(null) })
    } catch (e) {
      if (!controller.signal.aborted) {
        setError(e.message)
        setBusy(false)
      }
    }
  }

  const breaks = check?.rules?.filter(r => r.change === 'breaks').length
  return <>
    <p>{currentProfileName} · {book.length} valued long positions · {displayCurrency}. Use new money, cash distributions already in your account, or both. No trades are placed.</p>
    <form onSubmit={preview}>
      {rows.map((row, i) => <div key={i} className="ra-leg">
        <label>Ticker {i + 1}<input required type="text" data-security="tickers" autoComplete="off" placeholder="Enter symbol"
          value={row.ticker} onChange={e => change(i, { ticker: e.target.value.trim().toUpperCase() })} /></label>
        <label>New money ({displayCurrency})<input type="number" min="0" step="any" placeholder="0.00"
          value={row.amount} onChange={e => change(i, { amount: e.target.value })} /></label>
        <label>Distributions ({displayCurrency})<input type="number" min="0" step="any" placeholder="0.00"
          value={row.distributions} onChange={e => change(i, { distributions: e.target.value })} /></label>
        <label>Yield override (%)<input type="number" min="0" step="any" placeholder="Automatic"
          value={row.override} onChange={e => change(i, { override: e.target.value })} /></label>
        <button type="button" className="btn btn-sm" disabled={rows.length === 1}
          onClick={() => update(rows.filter((_, j) => j !== i))}>Remove</button>
      </div>)}
      <div className="ra-actions">
        <button type="button" className="btn btn-sm" disabled={rows.length >= MAX_PURCHASES}
          onClick={() => update([...rows, blankPurchase()])}>+ Add purchase</button>
        {funding && <span aria-live="polite">Total <strong>{money(funding.value / rate)}</strong>
          {funding.distributions > 0 && <small> · {money(funding.newMoney / rate)} new money + {money(funding.distributions / rate)} distributions</small>}
        </span>}
        <button className="btn btn-primary" type="submit" disabled={Boolean(problem) || busy}>{busy ? 'Checking prices…' : 'Preview purchase'}</button>
      </div>
      {problem && rows.some(r => r.ticker || r.amount || r.distributions) && <p role="status">{problem}</p>}
      <small>Up to {MAX_PURCHASES} USD-listed securities. Automatic yields use your holding estimates or the Dividend Calculator for new symbols.</small>
    </form>
    {error && <p role="alert">{error}</p>}
    {plan && <>
      <div className="ra-stats" aria-live="polite">
        <div>Monthly income change<strong>{signed(month(plan.added.income))}</strong></div>
        <div>Income yield on holdings<strong>{pct(plan.before?.yieldPct)} → {pct(plan.after.yieldPct)}</strong></div>
        <div>My Rules that would break<strong className={breaks ? 'tp-neg-text' : undefined}>{check === undefined ? '…' : check ? breaks : '—'}</strong></div>
      </div>
      <Rules check={check} />
      <Impact plan={plan} accountValue={accountValue} />
      {accountValue === null && <p role="status">The current account balance is unavailable. The change shows only the new money added.</p>}
      {plan.added.distributions > 0 && <p>
        Reinvesting {money(plan.added.distributions)} moves cash already in the account into shares.{' '}
        {plan.added.newMoney > 0
          ? <>Only the <strong>{money(plan.added.newMoney)}</strong> deposit increases account value.</>
          : <strong>Account value stays the same.</strong>}
      </p>}
      <Purchases plan={plan} facts={check?.facts} />
      <Sectors sectors={check?.sectors} />
      <p>Monthly income averages annual estimates over 12 months. Weights use current market values and assume fractional shares at the shown prices. Changes in rates use percentage points (pp).</p>
    </>}
  </>
}

export default function TradePreview() {
  const { profileQueryString } = useProfile()
  return <div className="page ra tp">
    <h1>How does my account change if I buy this?</h1>
    <p>To model sales, cash reserves or reinvestment, open the <Link to="/what-if">What-If Sandbox</Link>.</p>
    <Preview key={profileQueryString} />
  </div>
}

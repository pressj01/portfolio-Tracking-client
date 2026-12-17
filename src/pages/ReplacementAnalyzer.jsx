import { useEffect, useRef, useState } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useCurrency } from '../context/CurrencyContext'
import { formatMoney } from '../utils/money'
import { basketOverlap, compareHistory, equalWeights, navSummary, positions, replacementPlan, validatePlan } from '../utils/replacement'
import './ReplacementAnalyzer.css'

const money = n => formatMoney(n)
const signed = n => formatMoney(n, { signed: true })
const pct = n => n == null ? '—' : n.toFixed(2) + '%'
const num = n => n == null ? '—' : n.toLocaleString('en-US', { maximumFractionDigits: 4 })
const blank = () => ({ ticker: '', weight: 100, override: '' })
const month = annual => annual == null ? null : annual / 12

async function request(pf, path, signal, body) {
  const response = await pf(path, { signal, ...(body && {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }) })
  const data = await response.json()
  if (!response.ok || data.error) throw new Error(data.error || 'Could not load data.')
  return data
}

function Comparison({ title, headings = ['Before', 'After'], rows }) {
  return <div className="ra-scroll"><table>
    <caption>{title}</caption>
    <thead><tr><th>Measure</th><th>{headings[0]}</th><th>{headings[1]}</th><th>Change</th></tr></thead>
    <tbody>{rows.map(([name, a, b, format, delta]) => <tr key={name}>
      <th scope="row">{name}</th><td>{format(a)}</td><td>{format(b)}</td>
      <td>{a == null || b == null || !delta ? '—' : delta(b - a)}</td>
    </tr>)}</tbody>
  </table></div>
}
const points = n => (n > 0 ? '+' : '') + n.toFixed(2) + ' pp'

function PortfolioResults({ plan, expenses, basisMode }) {
  const { before: a, after: b, sold, gain, buys } = plan
  const coverage = income => expenses > 0 && income != null ? month(income) / expenses * 100 : null
  const surplus = income => expenses > 0 && income != null ? month(income) - expenses : null
  const delta = plan.removed.income == null ? null : plan.added.income - plan.removed.income
  return <>
    <div className="ra-stats" aria-live="polite">
      <div>Monthly income change<strong>{signed(month(delta))}</strong></div>
      <div>Annual income change<strong>{signed(delta)}</strong></div>
      <div>Estimated realized gain / loss<strong>{signed(gain)}</strong></div>
    </div>
    <p>Sell {num(sold.shares)} shares of {sold.ticker} for {money(sold.value)}. Estimated gain uses proportional {basisMode === 'original' ? 'original' : 'broker-adjusted'} cost. Individual tax lots, fees and taxes are excluded.</p>
    <Comparison title="Portfolio impact" rows={[
      ['Invested value', a.value, b.value, money, signed],
      ['Annual income', a.income, b.income, money, signed],
      ['Average monthly income', month(a.income), month(b.income), money, signed],
      ['Income yield', a.yieldPct, b.yieldPct, pct, points],
      ['Monthly expense coverage', coverage(a.income), coverage(b.income), pct, points],
      ['Monthly surplus / shortfall', surplus(a.income), surplus(b.income), money, signed],
      ['Largest position', a.largest, b.largest, String],
      ['Largest weight', a.largestPct, b.largestPct, pct, points],
      ['Top five weight', a.topFive, b.topFive, pct, points],
      ['Concentration index (HHI)', a.concentration, b.concentration, n => n.toFixed(1), n => n.toFixed(1)],
    ]} />
    <p>Monthly income averages annual estimates over 12 months. Coverage assumes all distributions are available for spending. A higher concentration index means more weight in fewer positions. Changes in rates use percentage points (pp).</p>
    <div className="ra-scroll"><table><caption>Proposed purchases</caption>
      <thead><tr>{['Ticker', 'Allocation', 'Amount', 'Price', 'Shares', 'Yield', 'Annual income', 'Yield source'].map(s => <th key={s}>{s}</th>)}</tr></thead>
      <tbody>{buys.map(buy => <tr key={buy.ticker}>
        <th scope="row" data-security="tickers">{buy.ticker}</th>
        <td>{pct(Number(buy.weight))}</td><td>{money(buy.value)}</td><td>{money(buy.price)}</td>
        <td>{num(buy.shares)}</td><td>{pct(buy.yieldPct)}</td><td>{money(buy.income)}</td><td>{buy.source}</td>
      </tr>)}</tbody>
    </table></div>
    {buys.some(buy => !buy.yieldPct) && <p>Check any zero yield. It may reflect a nonpayer or missing distribution data. Enter a yield override to test another assumption.</p>}
  </>
}

function ReturnChart({ history }) {
  const values = [...history.before.values, ...history.after.values]
  const low = Math.min(...values, -1)
  const high = Math.max(...values, 1)
  const y = n => 150 * (high - n) / (high - low) + 5
  const line = path => path.map((v, i) => [i * 740 / (path.length - 1), y(v)].join(',')).join(' ')
  return <figure>
    <figcaption>Cash total return · {history.dates[0]} to {history.dates.at(-1)}</figcaption>
    <svg role="img" aria-label="Cumulative returns of the sold position and replacements" viewBox="0 0 820 166">
      <line x2="740" y1={y(0)} y2={y(0)} stroke="var(--text-dim)" />
      <polyline points={line(history.before.values)} stroke="var(--accent)" strokeDasharray="6 3" fill="none" strokeWidth="2" />
      <polyline points={line(history.after.values)} stroke="var(--pos)" fill="none" strokeWidth="2" />
      <text x="746" y="15">{pct(high)}</text><text x="746" y="155">{pct(low)}</text>
    </svg>
    <span style={{ color: 'var(--accent)', marginRight: '1rem' }}>┄ Sold position</span><span style={{ color: 'var(--pos)' }}>━ Replacements</span>
  </figure>
}

function RetainedOverlap({ plan, pf, holdings }) {
  const [reference, setReference] = useState('')
  const [result, setResult] = useState(null)
  const candidates = holdings.filter(p => p.ticker !== plan.sold.ticker && !plan.buys.some(b => b.ticker === p.ticker))
  useEffect(() => {
    if (!reference) return
    const controller = new AbortController()
    const pair = b => request(pf, '/api/etf-overlap?' + new URLSearchParams({ a: reference, b: b.ticker }), controller.signal).catch(() => null)
    Promise.all([plan.sold, ...plan.buys].map(pair)).then(([before, ...pairs]) => {
      if (!controller.signal.aborted) setResult({ before: before?.overlap_pct, after: basketOverlap(plan.buys, pairs) })
    })
    return () => controller.abort()
  }, [reference, pf, plan])
  if (!candidates.length) return null
  return <div>
    <label>Compare underlying overlap against an unchanged holding
      <select value={reference} onChange={e => { setResult(null); setReference(e.target.value) }}>
        <option value="">Choose a retained fund</option>
        {candidates.map(p => <option key={p.ticker} value={p.ticker}>{p.ticker}</option>)}
      </select>
    </label>
    {reference && !result && <p role="status">Checking shared holdings…</p>}
    {result && <Comparison title={'Overlap with ' + reference} headings={['Sold portion', 'Replacements']}
      rows={[[ 'Weight in common', result.before, result.after, pct, points ]]} />}
    {result && (result.before == null || result.after == null) && <p>Constituent data is unavailable for one or more funds.</p>}
  </div>
}

function Research({ plan, pf }) {
  const [data, setData] = useState({})
  const { sold, buys, removed, added } = plan
  useEffect(() => {
    const controller = new AbortController()
    const all = [sold, ...buys]
    const get = (path, body) => request(pf, path, controller.signal, body).catch(() => null)
    function publish(key, value) {
      if (!controller.signal.aborted) setData(previous => ({ ...previous, [key]: value }))
    }
    const today = new Date()
    const start = new Date(today)
    start.setFullYear(start.getFullYear() - 1)
    const iso = d => d.toLocaleDateString('sv-SE')
    get('/api/nav-erosion-portfolio/data', {
      start: iso(start), end: iso(today), rows: all.map(p => ({ ticker: p.ticker, amount: p.value })),
    }).then(result => publish('nav', result?.results || []))
    Promise.all(all.map(async p => [p.ticker, await get('/api/ticker-return-1y/' + encodeURIComponent(p.ticker))]))
      .then(entries => publish('history', compareHistory(plan, Object.fromEntries(entries))))
    Promise.all(buys.map(b => get('/api/etf-overlap?' + new URLSearchParams({ a: sold.ticker, b: b.ticker }))))
      .then(results => publish('overlap', results))
    return () => controller.abort()
  }, [pf, plan, sold, buys])
  const oldNav = navSummary([sold], data.nav || [])
  const newNav = navSummary(buys, data.nav || [])
  const { history, overlap } = data
  return <>
    <Comparison title="Position being replaced" headings={['Sold portion', 'Replacements']} rows={[
      ['Annual income', removed.income, added.income, money, signed],
      ['Yield', removed.yieldPct, added.yieldPct, pct, points],
      ['Published NAV change', oldNav.trend, newNav.trend, pct, points],
      ['NAV payout coverage', oldNav.coverage, newNav.coverage, pct, points],
      ['Historical total return', history?.before.total, history?.after.total, pct, points],
      ['Worst drawdown', history?.before.drawdown, history?.after.drawdown, pct, points],
    ]} />
    {(history === undefined || !data.nav || !overlap) && <p role="status">Loading historical returns, NAV and overlap…</p>}
    <p>One-year NAV payout coverage compares NAV change plus distributions with distributions paid, weighted by starting allocation. A dash indicates missing published NAV, no payout or unavailable research.</p>
    {history && <ReturnChart history={history} />}
    <p>{history === null && 'No common return history was available. '}Returns use shared trading dates in the past year, with distributions held as cash. Drawdown is the worst drop from a previous peak. This comparison covers only the amount exchanged.</p>
    {overlap && <div className="ra-scroll"><table>
      <caption>Underlying overlap with {sold.ticker}</caption>
      <thead><tr><th>Replacement</th><th>Shared holdings</th><th>Weight in common</th></tr></thead>
      <tbody>{buys.map((buy, i) => <tr key={buy.ticker}><th data-security="tickers">{buy.ticker}</th>
        <td>{overlap[i]?.shared_count ?? '—'}</td><td>{pct(overlap[i]?.overlap_pct)}</td></tr>)}</tbody>
    </table><p>Each pair uses the smaller reported weight in each shared constituent. Incomplete fund disclosures can understate overlap. A dash means no comparison was available.</p></div>}
  </>
}

async function resolveBuy(row, book, pf, signal) {
  const held = book.find(p => p.ticker === row.ticker)
  const manual = row.override !== ''
  if (held && (manual || held.income != null)) {
    return { ...row, price: held.price, yieldPct: manual ? row.override : held.income / held.value * 100,
      source: manual ? 'Override' : 'Holdings' }
  }
  const quote = await request(pf, '/api/dividend-calc/lookup/' + encodeURIComponent(row.ticker), signal)
  if (quote.currency && quote.currency !== 'USD') throw new Error(row.ticker + ' is quoted in ' + quote.currency + '. Choose a USD listing.')
  if (quote.ticker !== row.ticker || !(quote.price > 0)) throw new Error('No matching price for ' + row.ticker + '. Check the symbol.')
  return { ...row, price: held?.price ?? quote.price, yieldPct: manual ? row.override : quote.yield_pct,
    source: manual ? 'Override' : 'Dividend Calculator' }
}

function Scenario() {
  const { basisMode, currentProfileName } = useProfile()
  const { displayCurrency, usdToCadRate } = useCurrency()
  const rate = displayCurrency === 'CAD' ? usdToCadRate : 1
  const pf = useProfileFetch()
  const [book, setBook] = useState(null)
  const [ticker, setTicker] = useState('')
  const [portion, setPortion] = useState('100')
  const [expense, setExpense] = useState(null)
  const [legs, setLegs] = useState([blank()])
  const [plan, setPlan] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const pending = useRef(null)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    request(pf, '/api/holdings', signal).then(data => {
      if (signal.aborted) return
      const holdings = positions(data)
      setBook({ holdings, excluded: data.filter(h => h.quantity > 0 && !(h.current_value > 0)).length })
      setTicker(holdings[0]?.ticker || '')
    }).catch(e => { if (!signal.aborted) setError(e.message) })
    request(pf, '/api/cash-flow/summary', signal).then(data => {
      const monthly = data.summary?.normalized_monthly_expenses
      if (!signal.aborted && monthly > 0) setExpense(prev => prev ?? (monthly * rate).toFixed(2))
    }).catch(() => {})
    return () => { controller.abort(); pending.current?.abort() }
  }, [pf, rate])

  if (!book) return <p role={error ? 'alert' : 'status'}>{error || 'Loading holdings…'}</p>
  const { holdings, excluded } = book
  if (!holdings.length) return <p>No positive positions with a market value in this account. Import holdings or choose another account.</p>
  const source = holdings.find(h => h.ticker === ticker)
  const allocation = legs.reduce((total, leg) => total + Number(leg.weight), 0)
  const problem = validatePlan(source, portion, legs)
  function invalidate() {
    pending.current?.abort()
    setBusy(false)
    setError('')
    setPlan(null)
  }
  function update(rows) {
    invalidate()
    setLegs(rows)
  }
  function change(i, patch) {
    update(legs.map((leg, j) => i === j ? { ...leg, ...patch } : leg))
  }
  async function analyze(event) {
    event.preventDefault()
    if (problem || busy) return
    invalidate()
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    try {
      const rows = await Promise.all(legs.map(row => resolveBuy(row, holdings, pf, controller.signal)))
      if (!controller.signal.aborted) setPlan(replacementPlan(holdings, source, portion, rows))
    } catch (e) {
      if (!controller.signal.aborted) setError(e.message)
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return <>
    <p>{currentProfileName} · {holdings.length} valued long positions · {displayCurrency}. Cash and short positions are excluded. This simulation assumes fractional shares and makes no trades.</p>
    {excluded > 0 && <p role="alert">{excluded} positions excluded because market value is missing or nonpositive.</p>}
    {holdings.some(p => p.income == null) && <p role="alert">Some income estimates are missing. Portfolio totals requiring them are unavailable.</p>}
    <form onSubmit={analyze}>
      <div className="ra-grid">
        <label>Holding to replace
          <select value={ticker} onChange={e => { invalidate(); setTicker(e.target.value) }}>
            {holdings.map(h => <option key={h.ticker} value={h.ticker}>{h.ticker} · {money(h.value)}</option>)}
          </select>
        </label>
        <label>Sell (%)<input type="number" min="0.01" max="100" step="any" required value={portion}
          onChange={e => { invalidate(); setPortion(e.target.value) }} /></label>
        <label>Monthly expenses ({displayCurrency})<input type="number" min="0" step="any" placeholder="Optional"
          value={expense ?? ''} onChange={e => setExpense(e.target.value)} /></label>
      </div>
      <p>Available to invest <strong>{portion > 0 && portion <= 100 ? money(source.value * portion / 100) : '—'}</strong> · Expenses start from your Cash Flow plan when available. Changes here apply only to this scenario.</p>
      {legs.map((leg, i) => <div key={i} className="ra-leg">
        <label>Replacement ticker {i + 1}<input required type="text" data-security="tickers" autoComplete="off" placeholder="Enter symbol"
          value={leg.ticker} onChange={e => change(i, { ticker: e.target.value.trim().toUpperCase() })} /></label>
        <label>Allocation (%)<input type="number" min="0.01" max="100" required step="any"
          value={leg.weight} onChange={e => change(i, { weight: e.target.value })} /></label>
        <label>Yield override (%)<input type="number" min="0" step="any" placeholder="Automatic"
          value={leg.override} onChange={e => change(i, { override: e.target.value })} /></label>
        <button type="button" className="btn btn-sm" disabled={legs.length === 1}
          onClick={() => update(equalWeights(legs.filter((_, j) => j !== i)))}>Remove</button>
      </div>)}
      <div className="ra-actions">
        <button type="button" className="btn btn-sm" disabled={legs.length >= 5} onClick={() => update(equalWeights([...legs, blank()]))}>+ Add replacement</button>
        <button type="button" className="btn btn-sm" disabled={legs.length === 1} onClick={() => update(equalWeights(legs))}>Split equally</button>
        <span>{pct(allocation)} allocated</span>
        <button className="btn btn-primary" type="submit" disabled={Boolean(problem) || busy}>{busy ? 'Checking prices…' : 'Compare replacement'}</button>
      </div>
      {problem && <p role="status">{problem}</p>}
      <small>Adding or removing a ticker splits the proceeds equally. Use up to five USD-listed securities. Automatic yields use your holding estimates or the Dividend Calculator for new symbols.</small>
    </form>
    {error && <p role="alert">{error}</p>}
    {plan && <>
      <PortfolioResults plan={plan} expenses={Number(expense) / rate} basisMode={basisMode} />
      <Research plan={plan} pf={pf} />
      <RetainedOverlap plan={plan} pf={pf} holdings={holdings} />
    </>}
  </>
}

export default function ReplacementAnalyzer() {
  const { profileQueryString } = useProfile()
  return <div className="page ra">
    <h1>Portfolio Replacement Analyzer</h1>
    <Scenario key={profileQueryString} />
  </div>
}

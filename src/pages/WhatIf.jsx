import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useDialog } from '../components/DialogProvider'
import { formatMoney, getDisplayCurrency } from '../utils/money'
import { request, resolveBuy } from '../utils/securityQuote'
import { useThresholdPerYear } from '../utils/overDistributionPreference'
import { blankChange, portfolioBook, funding, simulate, metrics } from '../utils/whatIf'
import './WhatIf.css'

const money = value => value == null ? '—' : formatMoney(value)
const show = (value, unit, delta = false) => {
  if (value == null) return '—'
  // A change too small to show (−0.004 pp) reads as zero, not "−0.00".
  if (delta && Math.abs(value) < (unit === '%' ? 0.005 : unit === 'score' ? 0.5 : 0.005)) value = 0
  const sign = delta && value > 0 ? '+' : ''
  if (unit === '%') return sign + value.toFixed(2) + (delta ? ' pp' : '%')
  if (unit === 'score') return sign + value.toFixed(0)
  return sign + money(value)
}

async function qualityEvidence(pf, rows, signal) {
  const symbols = [...new Set(rows.filter(p => p.income > 0).map(p => p.ticker))]
  const get = url => request(pf, url, signal).catch(() => null)
  const history = async () => {
    const market = new Map()
    for (let i = 0; i < symbols.length && !signal.aborted; i += 30) {
      const page = await get('/api/portfolio-distributions/analyzer?tickers=' + encodeURIComponent(symbols.slice(i, i + 30).join(',')))
      for (const row of page?.rows || []) market.set(row.ticker, row)
    }
    return market
  }
  const [market, health, nav, forecast] = await Promise.all([history(),
    get('/api/distribution-health?quality=1&preview=1'), get('/api/nav-assessment?window=1Y'),
    get('/api/portfolio-distributions/forecast-accuracy?saved_only=1')])
  return { market, health, nav, months: forecast?.months || [],
    partial: !health || !nav || !forecast || symbols.some(t => market.get(t)?.status !== 'ok') }
}

function Comparison({ book, snapshot, plan, shock, extra, focus, evidence }) {
  const [margin] = useThresholdPerYear()
  const sources = evidence && { ...evidence, date: snapshot.as_of, margin }
  const before = metrics(book, snapshot.cash, shock, focus, extra, sources)
  const after = metrics(plan.after, plan.cash, shock, focus, extra, sources)
  const rows = [
    ['total', 'Account value'], ['cash', 'Cash balance'], ['cashPct', 'Cash weight', '%'],
    ['income', 'Annual income'], ['monthly', 'Monthly average'], ['spendable', 'Monthly cash after reinvestment'],
    ['yieldPct', 'Yield including cash', '%'], ['quality', 'Income quality / 100', 'score'],
    ['covered', 'Income scored', '%'], ['highRisk', 'High-risk annual income'], ['unscored', 'Unscored annual income'],
    ['largest', 'Largest position', '%'], ...(focus ? [['focused', focus + ' exposure excluding cash equivalents', '%']] : []),
    ['loss', 'Stress loss'], ['lossPct', 'Stress return', '%'],
  ]
  return <section className="card">
    <h2>Current vs. proposed</h2>
    <div className="wi-cards">
      {['income', 'spendable', 'cash', 'loss'].map(key => <div key={key}>
        <span>{rows.find(r => r[0] === key)[1]} change</span>
        <strong>{show(after[key] - before[key], '', true)}</strong>
      </div>)}
    </div>
    <div className="holdings-table-wrap"><table className="holdings-table" aria-label="Portfolio comparison">
      <thead><tr><th>Measure</th><th>Current</th><th>Proposed</th><th>Change</th></tr></thead>
      <tbody>{rows.map(([key, label, unit]) => <tr key={key}><th>{label}</th>
        <td>{show(before[key], unit)}</td><td>{show(after[key], unit)}</td>
        <td>{before[key] == null || after[key] == null ? '—' : show(after[key] - before[key], unit, true)}</td></tr>)}</tbody>
    </table></div>
    {!evidence ? <p role="status">Checking income quality and payout history…</p> :
      <p>{evidence.partial && 'Some sources were unavailable. '}<Link to="/distributions?tab=quality">Income Quality</Link> uses available evidence only.
        New funds rely on payment history. Compare coverage alongside the score. High risk means below 50.</p>}
    <h3>Proposed changes</h3>
    <div className="holdings-table-wrap"><table className="holdings-table">
      <thead><tr>{['Ticker', 'Before', 'After', 'Price', 'Shares after', 'Reinvested', 'Yield source'].map(t => <th key={t}>{t}</th>)}</tr></thead>
      <tbody>{plan.trades.map(t => <tr key={t.ticker}><th>{t.ticker}</th><td>{money(t.from)}</td><td>{money(t.to)}</td>
        <td>{money(t.unitPrice)}</td><td>{t.shares.toFixed(4)}</td><td>{t.shares ? show(t.dripRate * 100, '%') : '—'}</td><td>{t.source || 'Holdings'}</td></tr>)}</tbody>
    </table></div>
    <p>Results in {getDisplayCurrency()}. Fractional shares at current prices, with no fees, taxes or new borrowing. Reinvestment changes spendable cash, with no compounding assumed.</p>
  </section>
}

function Scenario({ storageKey }) {
  const pf = useProfileFetch()
  const { confirm } = useDialog()
  const [snapshot, setSnapshot] = useState(null)
  const [changes, setChanges] = useState([blankChange()])
  const [name, setName] = useState('')
  const [reserve, setReserve] = useState('0')
  const [shock, setShock] = useState('20')
  const [focus, setFocus] = useState('')
  const [extra, setExtra] = useState('10')
  const [plan, setPlan] = useState(null)
  const [evidence, setEvidence] = useState(null)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(() => {
    try { return JSON.parse(localStorage.getItem(storageKey) || '[]') } catch { return null }
  })
  const pending = useRef(null)
  useEffect(() => {
    const controller = new AbortController()
    request(pf, '/api/what-if', controller.signal).then(setSnapshot)
      .catch(e => { if (!controller.signal.aborted) setError(e.message) })
    return () => { controller.abort(); pending.current?.abort() }
  }, [pf])
  if (!snapshot) return <p role="status">{error || 'Loading holdings and cash…'}</p>
  const book = portfolioBook(snapshot)
  const budget = funding(book, snapshot.cash, changes, Number(reserve))
  const categories = [...new Set([...book.map(h => h.category), ...changes.map(c => c.category.trim()), focus])].filter(Boolean).sort()
  const stressError = shock === '' || shock < 0 || shock > 100 || (focus && (extra === '' || extra < 0 || Number(shock) + Number(extra) > 100))
  const problem = stressError ? 'Choose a total stress decline between 0% and 100%.' : budget.error
  const existing = saved?.find(item => item.name.toLowerCase() === name.trim().toLowerCase())
  function update(rows) {
    pending.current?.abort()
    setChanges(rows)
    setPlan(null)
    setBusy(false)
    setEvidence(null)
    setMessage('')
    setError('')
  }
  function patch(i, fields) {
    update(changes.map((c, j) => i === j ? { ...c, ...fields } : c))
  }
  function load(item) {
    update(item?.changes || [blankChange()])
    setName(item?.name || '')
    setReserve(item?.reserve ?? '0')
    setShock(item?.shock ?? '20')
    setFocus(item?.focus || '')
    setExtra(item?.extra ?? '10')
  }
  async function save(remove) {
    if (existing && !await confirm((remove ? 'Delete' : 'Replace') + ' saved scenario “' + existing.name + '”?')) return
    try {
      const next = saved.filter(s => s !== existing)
      if (!remove) next.push({ name: name.trim(), changes, reserve, shock, focus, extra })
      localStorage.setItem(storageKey, JSON.stringify(next))
      setSaved(next)
      if (remove) setName('')
      setMessage(remove ? 'Deleted saved scenario.' : 'Scenario saved on this computer.')
    } catch { setError('Unable to save scenarios on this computer.') }
  }
  async function run() {
    update(changes)
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    try {
      const resolved = await Promise.all(changes.map(c => c.side === 'buy'
        ? resolveBuy(c, book, pf, controller.signal) : c))
      if (controller.signal.aborted) return
      const next = simulate(book, snapshot.cash, resolved, Number(reserve))
      setPlan(next)
      setBusy(false)
      const evidence = await qualityEvidence(pf, [...book, ...next.after], controller.signal)
      if (!controller.signal.aborted) setEvidence(evidence)
    } catch (e) {
      if (!controller.signal.aborted) { setError(e.message); setBusy(false) }
    }
  }

  return <>
    <section className="card">
      <div className="wi-line">
        <label>Saved scenarios<select value="" onChange={e => load(saved.find(s => s.name === e.target.value))}>
          <option value="" disabled>Load a scenario…</option>
          {saved?.map(s => <option key={s.name}>{s.name}</option>)}
        </select></label>
        <label>Scenario name<input value={name} maxLength={70} onChange={e => { setName(e.target.value); setMessage('') }} placeholder="e.g. Raise cash" /></label>
        <button className="btn" disabled={!saved || !name.trim() || !!problem} onClick={() => save(false)}>{existing ? 'Update scenario' : 'Save scenario'}</button>
        {existing && <button className="btn btn-secondary" onClick={() => save(true)}>Delete saved</button>}
        <button className="btn btn-secondary" onClick={() => load(null)}>New scenario</button>
        <span role="status">{message}</span>
      </div>
      <p>Saved scenarios store instructions for this portfolio on this computer. Loading a scenario uses this page’s latest snapshot. Enter purchases and cash reserves in USD.</p>
      {book.some(p => p.missing) && <p role="alert">Some holdings have missing prices or income. Missing amounts count as zero. Check results before relying on totals.</p>}
      <datalist id="wi-symbols">{book.map(p => <option key={p.ticker} value={p.ticker}>{money(p.value)}</option>)}</datalist>
      <datalist id="wi-categories">{categories.map(t => <option key={t}>{t}</option>)}</datalist>
      {changes.map((c, i) => {
        const held = book.find(p => p.ticker === c.ticker)
        return <div className="wi-change" key={i}>
          <label>Change {i + 1}<select value={c.side} onChange={e => patch(i, { side: e.target.value, size: e.target.value === 'sell' ? '100' : '', override: '', category: '' })}>
            <option value="sell">Sell %</option><option value="buy">Buy USD</option><option value="drip">Reinvestment only</option>
          </select></label>
          <label>Ticker {i + 1}<input list="wi-symbols" placeholder="Ticker" value={c.ticker} onChange={e => patch(i, { ticker: e.target.value.trim().toUpperCase(), override: '', category: '' })} /></label>
          {c.side !== 'drip' && <label>{c.side === 'sell' ? 'Sell %' : 'Purchase USD'}<input type="number" min="0" step="any" value={c.size} onChange={e => patch(i, { size: e.target.value })} /></label>}
          {c.side === 'buy' && <label>Yield %<input type="number" min="0" step="any" value={c.override} placeholder="Look up" onChange={e => patch(i, { override: e.target.value })} /></label>}
          {c.side === 'buy' && !held && <label>Category<input list="wi-categories" value={c.category} placeholder="Unallocated" onChange={e => patch(i, { category: e.target.value })} /></label>}
          <label>Distributions<select value={c.drip} onChange={e => patch(i, { drip: e.target.value })}>
            <option value="">{held ? 'Keep current' : 'Cash by default'}</option><option value="cash">Take cash</option><option value="reinvest">Reinvest</option>
          </select></label>
          <button className="btn btn-secondary" disabled={changes.length === 1} onClick={() => update(changes.filter((_, j) => j !== i))}>Remove</button>
          {held && <small>Held · {money(held.value)} · {held.category} · {show(held.drip * 100, '%')} reinvested</small>}
        </div>
      })}
      <div className="wi-line">
        <button className="btn" onClick={() => update([...changes, blankChange()])}>+ Add change</button>
        <label>Minimum cash USD<input value={reserve} min="0" type="number" onChange={e => { setReserve(e.target.value); update(changes) }} /></label>
      </div>
      <div className="wi-cards">{[['Starting cash', snapshot.cash], ['Sale proceeds', budget.sold], ['Purchases', budget.bought], ['Proposed cash', budget.remaining]].map(([label, value]) =>
        <div key={label}><span>{label}</span><strong>{money(value)}</strong></div>)}</div>
      <h3>Stress assumptions</h3>
      <div className="wi-line">
        <label>Market decline %<input type="number" min="0" max="100" value={shock} onChange={e => setShock(e.target.value)} /></label>
        <label>Category under additional stress<select value={focus} onChange={e => setFocus(e.target.value)}>
          <option value="">None</option>{categories.map(t => <option key={t}>{t}</option>)}
        </select></label>
        {focus && <label>Additional decline (points)<input type="number" value={extra} min="0" max="100" onChange={e => setExtra(e.target.value)} /></label>}
        <button className="btn btn-primary" disabled={busy || !!problem} onClick={run}>{busy ? 'Checking prices…' : 'Compare portfolios'}</button>
      </div>
      <p>This hypothetical price drop excludes cash and recognized money-market holdings. Choose a category to see how changing exposure affects the loss.</p>
      {problem && <p role="status">{problem}</p>}
      {error && <p role="alert">{error}</p>}
    </section>
    {plan && !problem && <Comparison book={book} plan={plan} snapshot={snapshot} shock={Number(shock)} focus={focus} extra={Number(extra)} evidence={evidence} />}
  </>
}

// Collapsed by default, like the app's other in-page help.
function SandboxHelp() {
  return <details className="tracker-help">
    <summary>How the sandbox works</summary>
    <p className="tracker-help-footer">
      The sandbox works on a temporary copy of the selected portfolio&apos;s holdings and cash. Nothing you enter here
      changes your holdings, transactions or reinvestment settings, and no trades are placed or recorded.
    </p>
    <div className="tracker-help-grid">
      <section className="tracker-help-wide">
        <h3>How to use it</h3>
        <ol>
          <li>Pick the portfolio at the top of the app. The sandbox loads its holdings and cash.</li>
          <li>In <strong>Change 1</strong>, choose what to do: <strong>Sell %</strong>, <strong>Buy USD</strong> or <strong>Reinvestment only</strong>. Type the ticker; holdings you own appear as suggestions.</li>
          <li>Enter the amount: the percentage to sell, or the dollars to buy. For a purchase, leave Yield % blank to look it up, or type your own.</li>
          <li>Click <strong>+ Add change</strong> for each further sale, purchase or reinvestment change. For example: sell two funds at 100%, then buy three replacements.</li>
          <li>Set <strong>Minimum cash USD</strong> if you want to keep a reserve. The cash cards show what the trades leave you, and warn if you&apos;ve spent more than you have.</li>
          <li>Under <strong>Stress assumptions</strong>, choose a market decline and, if you like, one category to stress harder.</li>
          <li>Click <strong>Compare portfolios</strong>. The table shows Current, Proposed and Change for each measure. Income quality appears a moment later, once its evidence loads.</li>
          <li>To keep the plan, type a <strong>Scenario name</strong> and click <strong>Save scenario</strong>. Load it later from <strong>Saved scenarios</strong>, or start over with <strong>New scenario</strong>.</li>
        </ol>
      </section>
      <section>
        <h3>Building a scenario</h3>
        <ul>
          <li><strong>Sell %</strong> sells that share of a holding at its current price; 100 sells it all.</li>
          <li><strong>Buy USD</strong> spends that many dollars on a fund, new or already held. Leave <strong>Yield %</strong> blank to use your own income estimate for a fund you hold, or the Dividend Calculator&apos;s yield for a new one. Typing a yield overrides it for this purchase only.</li>
          <li><strong>Category</strong> places a new fund in one of your categories, so the stress test and exposure figures can see it.</li>
          <li><strong>Reinvestment only</strong> changes nothing but the Distributions setting of a holding you keep.</li>
          <li><strong>Distributions</strong> sets the whole remaining position to take cash or reinvest. Keep current leaves your setting as it is; a new fund takes cash unless you choose Reinvest.</li>
          <li>Use one row per ticker. <strong>+ Add change</strong> adds another, and Remove drops one.</li>
        </ul>
      </section>
      <section>
        <h3>Cash and the reserve</h3>
        <ul>
          <li><strong>Starting cash</strong> is the portfolio&apos;s cash today. Sale proceeds add to it and purchases spend it, giving <strong>Proposed cash</strong>.</li>
          <li><strong>Minimum cash USD</strong> is the reserve to keep. If purchases would take cash below it, Compare portfolios stays disabled until you buy less or sell more.</li>
          <li>Money left over after purchases stays in cash, so raising the reserve or selling without buying increases cash.</li>
        </ul>
      </section>
      <section>
        <h3>Stress assumptions</h3>
        <ul>
          <li><strong>Market decline %</strong> drops the price of every holding except cash and recognized money-market funds, before and after your changes.</li>
          <li><strong>Category under additional stress</strong> adds extra points to one category: a 20% decline plus 10 points means that category falls 30%. Use it to see what reducing exposure to a strategy does to the loss.</li>
          <li>The total decline for any holding can&apos;t exceed 100%.</li>
        </ul>
      </section>
      <section className="tracker-help-wide">
        <h3>Reading the comparison</h3>
        <ul>
          <li><strong>Account value</strong> stays the same: trades swap holdings for cash at current prices, with no fees or taxes.</li>
          <li><strong>Annual income</strong> and <strong>Monthly average</strong> are the expected distributions. <strong>Monthly cash after reinvestment</strong> is what you would receive in cash once reinvested distributions are taken out.</li>
          <li><strong>Yield including cash</strong> is annual income divided by the whole account value, cash included.</li>
          <li><strong>Income quality / 100</strong> is the <Link to="/distributions?tab=quality">Income Quality</Link> score, weighted by each fund&apos;s income. Funds score Strong at 85 or more, Monitor at 70, Elevated risk at 50, and High risk below 50. <strong>High-risk annual income</strong> is the income from funds scoring below 50.</li>
          <li><strong>Income scored</strong> is the share of income with enough evidence to score; the rest is <strong>Unscored annual income</strong>. A new fund with a short payment history may be unscored, so compare coverage alongside the score.</li>
          <li><strong>Largest position</strong> and the stressed category&apos;s <strong>exposure</strong> show concentration. <strong>Stress loss</strong> and <strong>Stress return</strong> apply your stress assumptions to the account.</li>
          <li><strong>Proposed changes</strong> lists each trade with its price, shares after, reinvestment rate and where its yield came from.</li>
        </ul>
      </section>
      <section className="tracker-help-wide">
        <h3>Saving scenarios, and what the sandbox leaves out</h3>
        <ul>
          <li><strong>Save scenario</strong> keeps the instructions, not the results, for this portfolio on this computer. Loading one recalculates with this page&apos;s latest holdings; <strong>Refresh holdings</strong> reloads them.</li>
          <li>Enter purchases and the reserve in USD. Results show in your display currency.</li>
          <li>Fractional shares at current prices, with no fees, taxes, borrowing or compounding of reinvested income. Treat it as a comparison of two portfolios today, not a forecast.</li>
        </ul>
      </section>
    </div>
  </details>
}

export default function WhatIf() {
  const { selection, currentProfileName } = useProfile()
  const [revision, refresh] = useState(0)
  const { confirm } = useDialog()
  return <div className="page wi">
    <div className="wi-line"><h1>Portfolio What-If Sandbox</h1>
      <button className="btn btn-secondary" onClick={async () => {
        if (await confirm('Refresh holdings and clear unsaved scenario edits?')) refresh(n => n + 1)
      }}>Refresh holdings</button>
    </div>
    <p>{currentProfileName} · Preview several changes together. Your holdings, transactions and reinvestment settings stay unchanged.</p>
    <SandboxHelp />
    <Scenario key={selection + ':' + revision} storageKey={'what-if-v1:' + selection} />
  </div>
}

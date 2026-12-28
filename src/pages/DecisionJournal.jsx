import { useEffect, useState } from 'react'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useCurrency } from '../context/CurrencyContext'
import { formatMoney } from '../utils/money'
import DecisionTradeFields from './DecisionTradeFields'
import DecisionSources from './DecisionSources'
import { GroupEditor, GroupGain, GroupSummary } from './DecisionGroup'
import { useSearchParams } from 'react-router-dom'
import { ThesisFields, thesisFromForm, ThesisReport } from './InvestmentThesis'
import './DecisionJournal.css'

const api = '/api/decisions'
const today = () => new Date().toLocaleDateString('sv-SE')
function plusDays(day, days) {
  const date = new Date(day + 'T00:00:00Z')
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}

async function request(pf, path, options) {
  const response = await pf(api + path, options)
  const data = await response.json()
  if (!response.ok) throw new Error(data.error || 'Could not load the journal.')
  return data
}

function CashExplanation({ kind, entry }) {
  if (kind === 'Replacement' && entry.mode === 'shares') {
    const delta = entry.sell_cents - entry.buy_cents
    return <p>Sale proceeds {formatMoney(entry.sell_cents / 100)} · Purchase cost {formatMoney(entry.buy_cents / 100)}.
      {delta > 0 ? ' The new position includes the leftover cash.' : delta < 0 ? ' The original position includes the same extra cash used for the purchase.' : ''}</p>
  }
  if (kind === 'Replacement') return <p>The comparison assumes all sale proceeds went into the new security.</p>
  return <p>{kind === 'Sale' ? 'Uninvested cash means holding the sale proceeds instead of keeping the shares.' :
    'Uninvested cash means keeping the purchase amount instead of buying shares.'} It earns no interest and is separate from your account balance.</p>
}

function Editor({ entry, accounts, onCancel, onSave, busy }) {
  const grouped = entry.kind === 'Trade group'
  const [selection, setSelection] = useState(grouped && !entry.id ? entry.fills : null)
  const [account, setAccount] = useState(entry.account_id ?? entry.scope_id ?? 1)
  const [kind, setKind] = useState(entry.kind || 'Purchase')
  const [day, setDay] = useState(entry.decided ?? today())
  const [review, setReview] = useState(entry.review || (day ? plusDays(day, 90) : ''))
  function submit(event) {
    event.preventDefault()
    const values = Object.fromEntries(new FormData(event.currentTarget))
    onSave({ ...values, thesis: thesisFromForm(values), kind, decided: day, review, reviewed: Boolean(values.reviewed),
      account_id: accounts.length > 1 ? account : undefined,
      transaction_ids: selection?.map(r => r.id),
      cents: values.amount ? Math.round(Number(values.amount) * 100) : undefined })
  }
  return <form className="dj-card" onSubmit={submit}>
    <h2>{entry.id ? 'Edit decision and review' : 'New decision'}</h2>
    {entry.source && <p>{entry.source} · <span data-private="">{entry.account}</span>. {entry.source === 'Position estimate' && 'Current shares and average cost may differ from an individual fill. '}Confirm dates, quantities and prices before saving.</p>}
    <div className="dj-fields">
      {accounts.length > 1 && <label>Save in account<select value={account} disabled={grouped || !!entry.account_id}
        onChange={e => setAccount(Number(e.target.value))}>
        {accounts.map(a => <option key={a.id} value={a.id} data-private="">{a.name}</option>)}
      </select></label>}
      <label>Decision<select disabled={grouped} value={kind} onChange={e => setKind(e.target.value)}>
        {grouped && <option>Trade group</option>}
        {['Purchase', 'Sale', 'Replacement', 'Short sale', 'Option'].map(k => <option key={k}>{k}</option>)}
      </select></label>
      <label>Decision date<input type="date" readOnly={grouped} required min="1900-01-01" max={today()} value={day}
        onChange={e => {
          const next = e.target.value
          setDay(next)
          if (next && !entry.id && e.target.validity.valid) setReview(plusDays(next, 90))
        }} /></label>
      <label>Review date<input type="date" required min={day} value={review} onChange={e => setReview(e.target.value)} /></label>
    </div>
    {grouped ? <GroupEditor entry={entry} onSelect={fills => {
      setSelection(fills)
      if (fills.length) {
        const next = fills[0].day
        setDay(next)
        if (review < next || (!entry.id && review === plusDays(day, 90))) setReview(plusDays(next, 90))
      }
    }} /> : <DecisionTradeFields key={kind} entry={entry.kind === kind ? entry : {}} kind={kind} day={day} now={today()}
      setDay={next => { setDay(next); setReview(plusDays(next, 90)) }} onAccount={setAccount} />}
    {accounts.length > 1 && <p>Account decisions appear in both that account and Owner. Changes and deletions apply in both views.</p>}
    <p>Saving a journal entry leaves holdings and trades unchanged.</p>
    <div className="dj-fields">
      <label>Why did you make this decision?<textarea name="rationale" required maxLength={4000} defaultValue={entry.rationale} /></label>
      <label>What do you expect to happen?<textarea name="expectations" required maxLength={4000} defaultValue={entry.expectations} /></label>
    </div>
    {['Purchase', 'Replacement'].includes(kind) && <ThesisFields rules={entry.thesis} />}
    {entry.id && <>
      <label>Review notes<textarea name="notes" maxLength={4000} defaultValue={entry.notes} /></label>
      <label><input type="checkbox" name="reviewed" defaultChecked={!!entry.reviewed} /> Review complete</label>
    </>}
    <div className="dj-bar">
      <button className="btn btn-primary" disabled={busy || selection?.length === 0}>Save decision</button>
      <button className="btn" type="button" disabled={busy} onClick={onCancel}>Cancel</button>
    </div>
  </form>
}

function SymbolName({ value }) {
  return value ? <span data-security="tickers">{value}</span> : 'Uninvested cash'
}

function TradeSummary({ entry }) {
  if (entry.fills) return <GroupSummary fills={entry.fills} />
  const price = value => formatMoney(value, { currency: 'USD', maximumFractionDigits: 6 })
  if (entry.kind === 'Option') return <p>
    {entry.trade_id ? <>{entry.strategy} · Ledger #{entry.trade_id}</> : <>
      {entry.side === 'Short' ? 'Sell to open' : 'Buy to open'} · {entry.contracts} × {entry.option_type} · {price(entry.strike)} strike · {entry.expiration}<br />
      Option {price(entry.premium)} × {entry.multiplier} per contract
    </>}
    {entry.underlying_price && <><br />Underlying at open {price(entry.underlying_price)} USD</>}
  </p>
  if (entry.kind === 'Short sale') return <p>{entry.sell_shares} shares short at {price(entry.sell_price)} USD<br />
    {entry.covered ? 'Covered ' + entry.covered + ' at ' + price(entry.cover_price) : 'Open short'}</p>
  return <p>{['original', 'chosen'].filter(side => entry[side]).map(side => {
    const sale = side === 'original'
    const price = sale ? entry.sell_price : entry.buy_price
    return <span key={side} style={{ display: 'block' }}>
      {sale ? 'Sold' : 'Bought'} <SymbolName value={entry[side]} /> · {price
        ? <>{((sale ? entry.sell_shares : entry.buy_shares) ?? entry.cents / 100 / price).toLocaleString('en-US', { maximumFractionDigits: 6 })} shares at {formatMoney(price, { currency: 'USD', maximumFractionDigits: 6 })} USD per share</>
        : 'Using historical closing price'}
    </span>
  })}</p>
}

function PositionResults({ entry, result }) {
  const option = entry.kind === 'Option'
  const grouped = entry.kind === 'Trade group'
  return <>
    {option ? <>
      {result.legs.map((leg, i) => <p key={i}>{leg.position_side === 'SHORT' ? 'Sold' : 'Bought'} {leg.contracts} × {leg.option_type} · Strike {formatMoney(leg.strike, { currency: 'USD' })} · {leg.expiration} · Opening prices {leg.premiums.map(p => formatMoney(p, { currency: 'USD', maximumFractionDigits: 6 })).join(', ') || '—'}</p>)}
      <p>Realized P/L {formatMoney(result.realized, { signed: true })} · Fees {formatMoney(result.fees)} · {result.closed ? 'Closed ' + result.closed.slice(0, 10) : 'Open'}</p>
      <p>Only completed legs count toward realized results. Open option values and any resulting stock positions are excluded.</p>
    </> : grouped ? <p>Results include sale proceeds, remaining shares at the closing price and estimated distributions, less purchases and recorded fees. Include any reinvestment purchases. A sale without enough opening shares requires earlier trades.</p>
      : <p>Short sale proceeds less the cost to cover and distributions owed since opening. Open shares use the indicated close. Borrow fees, interest and taxes are excluded.</p>}
    <div className="dj-table"><table>
      <thead><tr><th>Checkpoint</th><th>Status</th>{grouped ? <><th>Shares value</th><th>Distributions</th></> : !option && <><th>Cover cost</th><th>Distributions owed</th></>}<th>{option ? 'Realized P/L' : grouped ? 'Total P/L' : 'Short P/L'}</th></tr></thead>
      <tbody>{result.rows.map(r => <tr key={r.days}>
        <th>{r.days ? r.days + ' days' : 'Today'}<small>{r.due}</small></th>
        <td>{r.status}<small>{r.close}</small></td>
        {grouped ? <><td>{formatMoney(r.value)}</td><td>{formatMoney(r.income)}</td></> : !option && <><td>{formatMoney(r.cost)}</td><td>{formatMoney(r.owed)}</td></>}
        <td className={r.pnl < 0 ? 'dj-down' : r.pnl > 0 ? 'dj-up' : ''}>{formatMoney(r.pnl, { signed: true })}</td>
      </tr>)}</tbody>
    </table></div>
  </>
}

function Outcomes({ entry }) {
  const position = ['Option', 'Short sale', 'Trade group'].includes(entry.kind)
  const pf = useProfileFetch()
  const [reinvest, setReinvest] = useState(true)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    request(pf, '/' + entry.id + '/outcomes?reinvest=' + Number(reinvest), { signal })
      .then(data => { if (!signal.aborted) setResult(data) })
      .catch(e => { if (!signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [pf, entry.id, reinvest])
  return <div className="dj-outcomes">
    {!position && <label><input type="checkbox" checked={reinvest} onChange={e => {
      setResult(null); setError(''); setReinvest(e.target.checked)
    }} /> Reinvest distributions at the ex-date close</label>}
    {error ? <p role="alert">{error}</p> : !result ? <p role="status">Loading comparison…</p> : position ? <PositionResults entry={entry} result={result} /> : <>
      <CashExplanation kind={entry.kind} entry={entry} />
      <p>Both paths start with {formatMoney(entry.cents / 100)}. {((entry.chosen && !entry.buy_price) || (entry.original && !entry.sell_price)) && <>Missing trade prices use the {result.start} close. </>}Totals include distributions, shown separately below each value.</p>
      <div className="dj-table"><table>
        <thead><tr><th>Checkpoint</th><th>Decision · <SymbolName value={entry.chosen} /></th>
          <th>Kept · <SymbolName value={entry.original} /></th><th>Decision minus kept</th></tr></thead>
        <tbody>{result.rows.map(row => <tr key={row.days}>
          <th>{row.days} days<small>{row.due}</small></th>
          {['chosen', 'original'].map(key => <td key={key}>{row[key] ? <>
            {formatMoney(row[key].value)}<small>{formatMoney(row[key].distributions)} distributions</small>
          </> : '—'}</td>)}
          <td>{row.status === 'Ready' ? <>
            <b className={row.difference < 0 ? 'dj-down' : row.difference > 0 ? 'dj-up' : ''}>{formatMoney(row.difference, { signed: true })}</b>
            <small>{(row.difference * 10000 / entry.cents).toFixed(2)}% of capital</small>
          </> : row.status}<small>Close {row.close}</small></td>
        </tr>)}</tbody>
      </table></div>
      <p>Each checkpoint uses the US market close and allows fractional shares. Taxes and fees are excluded. Missing prices can include a close still pending today.</p>
    </>}
  </div>
}

function Journal() {
  const pf = useProfileFetch()
  const { currentProfileName } = useProfile()
  const { displayCurrency } = useCurrency()
  const [params] = useSearchParams()
  const focus = Number(params.get('entry'))
  const [reports, setReports] = useState(null)
  const [check, setCheck] = useState(0)
  const [entries, setEntries] = useState(null)
  const [accounts, setAccounts] = useState([])
  const [editor, setEditor] = useState(null)
  const [picking, setPicking] = useState(false)
  const [open, setOpen] = useState(null)
  const [filter, setFilter] = useState('All decisions')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [reload, setReload] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    request(pf, '', { signal }).then(data => {
      if (!signal.aborted) { setEntries(data.entries); setAccounts(data.accounts || []) }
    })
      .catch(e => { if (!signal.aborted) setError(e.message) })
    return () => controller.abort()
  }, [pf, reload])

  useEffect(() => {
    setReports(null)
    if (!entries?.some(item => item.thesis)) return
    const controller = new AbortController()
    const { signal } = controller
    request(pf, '/theses', { signal }).then(data => {
      if (!signal.aborted) setReports(Object.fromEntries(data.reports.map(r => [r.id, r])))
    }).catch(() => { if (!signal.aborted) setReports(false) })
    return () => controller.abort()
  }, [pf, entries, check])

  async function change(id, values) {
    if (!values && !window.confirm('Delete this decision and its review notes?')) return
    setBusy(true)
    setError('')
    try {
      await request(pf, id ? '/' + id : '', values ? {
        method: id ? 'PUT' : 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(values),
      } : { method: 'DELETE' })
      setEditor(null)
      setOpen(null)
      setFilter('All decisions')
      setEntries(null)
      setReload(n => n + 1)
    } catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const now = today()
  const due = item => !item.reviewed && item.review <= now
  const list = entries || []
  const visible = filter === 'All decisions' ? [...list] : list.filter(item =>
    filter === 'Monitored' ? item.thesis :
    filter === 'Due for review' ? due(item) : filter === 'Reviewed' ? item.reviewed : !item.reviewed && !due(item))
  if (focus) visible.sort((a, b) => Number(b.id === focus) - Number(a.id === focus))
  return <div className="page decision-journal">
    <h1>Investment Decision Journal</h1>
    <p><span data-private="">{currentProfileName}</span> · {displayCurrency} · Review purchases, sales, replacements, short sales and options.</p>
    {error && <p role="alert">{error} {!entries && <button className="btn" onClick={() => { setError(''); setReload(n => n + 1) }}>Retry</button>}</p>}
    {picking ? <DecisionSources cancel={() => setPicking(false)} onPick={draft => { setPicking(false); setEditor(draft) }} />
      : editor ? <Editor entry={editor} accounts={accounts} busy={busy} onCancel={() => { setEditor(null); setError('') }}
      onSave={values => change(editor.id, values)} /> : !entries ? (!error && <p role="status">Loading decisions…</p>) : <>
      <div className="dj-bar">
        <button className="btn btn-primary" disabled={busy} onClick={() => setEditor({})}>+ New decision</button>
        <button className="btn" disabled={busy} onClick={() => setPicking(true)}>From portfolio records</button>
        <select aria-label="Filter decisions" value={filter} onChange={e => setFilter(e.target.value)}>
          {['All decisions', 'Due for review', 'Upcoming', 'Reviewed', 'Monitored'].map(v => <option key={v}>{v}</option>)}
        </select>
        {list.some(item => item.thesis) && <button className="btn" onClick={() => setCheck(n => n + 1)}>Check theses now</button>}
        <span>{list.length} total · {list.filter(due).length} due for review</span>
      </div>
      {!visible.length && <section className="dj-card">{list.length ? 'No matching decisions.' :
        'Record your first decision to compare outcomes after 30, 90, 180 and 365 days.'}</section>}
      {visible.map(item => <section className="dj-card" key={item.id}>
        <div className="dj-bar">
          <h2>{item.kind} · {!['Option', 'Short sale', 'Trade group'].includes(item.kind) && <><SymbolName value={item.original} /> → </>}<SymbolName value={item.chosen} /></h2>
          {item.fills && <GroupGain fills={item.fills} />}
          {accounts.length > 1 && <span data-private="">{accounts.find(a => a.id === item.scope_id)?.name}</span>}
          <span>{item.decided} · {item.fills ? item.fills.length + ' trades' : <>{item.kind === 'Option' ? 'Opening cash flow ' : item.kind === 'Short sale' ? 'Proceeds ' : ''}{formatMoney(item.cents / 100, { signed: item.kind === 'Option' })}</>}</span>
          <strong className={due(item) ? 'dj-due' : ''}>{item.reviewed ? 'Reviewed' : due(item) ? 'Review due' : 'Review on'} · {item.review}</strong>
        </div>
        <div className="dj-fields">
          <div><b>Trade details</b><TradeSummary entry={item} /></div>
          <div><b>Rationale</b><p data-private="">{item.rationale}</p></div>
          <div><b>Expectations</b><p data-private="">{item.expectations}</p></div>
        </div>
        {item.thesis && <ThesisReport report={reports?.[item.id]} failed={reports === false} />}
        {item.notes && <><b>Review notes</b><p data-private="">{item.notes}</p></>}
        <div className="dj-bar">
          <button className="btn" aria-expanded={open === item.id} onClick={() => setOpen(open === item.id ? null : item.id)}>
            {open === item.id ? 'Hide outcomes' : 'Compare outcomes'}</button>
          <button className="btn" disabled={busy} onClick={() => setEditor(item)}>Edit / review</button>
          <button className="btn dj-delete" disabled={busy} onClick={() => change(item.id)}>Delete</button>
        </div>
        {open === item.id && <Outcomes entry={item} />}
      </section>)}
    </>}
  </div>
}

export default function DecisionJournal() {
  const { profileQueryString } = useProfile()
  return <Journal key={profileQueryString} />
}

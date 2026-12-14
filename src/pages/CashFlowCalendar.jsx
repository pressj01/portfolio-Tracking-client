import { useEffect, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useCurrency } from '../context/CurrencyContext'
import { convertMoneyValue, formatMoney } from '../utils/money'
import { forecast, shiftDay } from '../utils/cashCalendar'
import './CashFlowCalendar.css'

const money = (cents, signed = false) => formatMoney(cents / 100, { convert: false, signed })
const cents = value => Math.round(Number(value) * 100)
const dateText = (iso, options = { month: 'short', day: 'numeric' }) =>
  new Date(iso).toLocaleDateString('en-US', { timeZone: 'UTC', ...options })
const fullDate = iso => dateText(iso, { dateStyle: 'long' })
const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

function Calendar({ data, currency, storageKey }) {
  const { start, end } = data
  const [cash, setCash] = useState(() => convertMoneyValue(data.cash).toFixed(2))
  const [minimum, setMinimum] = useState(() => localStorage.getItem(storageKey) || '0')
  const [estimates, setEstimates] = useState(true)
  const [delays, setDelays] = useState({})
  const [expenses, setExpenses] = useState([])
  const events = data.events.map((event, id) => ({
    ...event, id, cents: Math.round(convertMoneyValue(event.cents)),
  }))
  const { days, lowest, closing, below } = forecast({
    start, end, events, opening: cents(cash), minimum: cents(minimum), estimates, delays, expenses,
  })
  const [selected, select] = useState(() => below[0]?.date || days.find(day => day.items.length)?.date || start)
  const current = days.find(day => day.date === selected)
  const visible = days.filter(day => day.date.slice(0, 7) === selected.slice(0, 7))
  const first = visible[0].date
  const last = visible.at(-1).date
  const changed = events.filter(event => delays[event.id])
  const previous = days.findLast(day => day.date < selected && day.items.length)
  const next = days.find(day => day.date > selected && day.items.length)

  function addExpense(event) {
    event.preventDefault()
    const form = event.currentTarget
    const amount = cents(form.elements.amount.value)
    if (amount <= 0) return
    setExpenses([...expenses, { id: crypto.randomUUID(), date: selected, kind: 'scenario',
      name: form.elements.label.value.trim() || 'Unexpected expense', cents: -amount }])
    form.reset()
  }

  return <>
    <div className="cfc-row cfc-controls card">
      <label>Closing cash today ({currency})
        <input type="number" step="0.01" value={cash} onChange={e => setCash(e.target.value)} />
      </label>
      <label>Minimum balance ({currency})
        <input type="number" step="0.01" value={minimum} onChange={e => {
          setMinimum(e.target.value)
          localStorage.setItem(storageKey, e.target.value)
        }} />
      </label>
      <label className="cfc-check"><input type="checkbox" checked={estimates}
        onChange={e => setEstimates(e.target.checked)} /> Include estimated dividends</label>
      <button className="btn" onClick={() => {
        setCash(convertMoneyValue(data.cash).toFixed(2))
        setDelays({})
        setExpenses([])
        setEstimates(true)
      }}>Reset scenario</button>
    </div>
    <p>Recorded cash {formatMoney(data.cash)}{data.cash_as_of ? ` as of ${fullDate(data.cash_as_of.slice(0, 10))}` : ' (undated)'}
      {data.cash_since > 0 && <> · at least {formatMoney(data.cash_since)} in cash distributions paid since</>}
      {' '}· Adjust for activity through today. Only the minimum is saved on this device.</p>
    {data.warnings.map((warning, i) => <p role="alert" key={i}>{warning}</p>)}
    {!events.length && <p>No scheduled cash flows in these 90 days. <NavLink to="/cash-flow">Set up bills and income</NavLink></p>}
    <div className="cfc-stats" aria-live="polite">
      <div>Closing balance<strong>{money(closing)}</strong>{fullDate(end)}</div>
      <div>Net cash flow<strong className={closing < cents(cash) ? 'out' : 'in'}>{money(closing - cents(cash), true)}</strong>Over 90 days</div>
      <button onClick={() => select(lowest.date)}>Lowest balance<strong className={lowest.below ? 'out' : ''}>{money(lowest.balance)}</strong>
        View {dateText(lowest.date)} →</button>
      <button disabled={!below.length} onClick={() => select(below[0].date)}>Days below minimum
        <strong className={below.length ? 'out' : 'in'}>{below.length}</strong>
        {below.length ? 'First on ' + dateText(below[0].date) + ' →' : 'Within target'}</button>
    </div>
    {changed.map(item => <p key={item.id}>{item.name} moved from {dateText(item.date)} to {fullDate(delays[item.id])}
      {delays[item.id] > end && ' (outside forecast)'}{' '}
      <button className="btn" onClick={() => setDelays({ ...delays, [item.id]: '' })}>Undo delay</button></p>)}
    <div className="cfc-layout">
      <section className="card">
        <div className="cfc-row">
          <button className="btn" disabled={first === start} onClick={() => select(shiftDay(first, -1))}>‹ Previous</button>
          <h2>{dateText(selected, { month: 'long', year: 'numeric' })}</h2>
          <button className="btn" disabled={last === end} onClick={() => select(shiftDay(last, 1))}>Next ›</button>
        </div>
        <p>Each day adds up like a receipt: prior day&apos;s close <span className="in">+ deposits</span>{' '}
          <span className="out">− bills</span> = closing cash · ~ Includes estimates · ! Below minimum</p>
        <div className="cfc-scroll"><div className="cfc-grid">
          {weekdays.map(day => <span key={day}>{day}</span>)}
          {visible.map((day, i) => <button key={day.date} type="button"
            style={i ? undefined : { gridColumnStart: new Date(first).getUTCDay() + 1 }}
            className={day.below ? 'cfc-low' : ''} aria-pressed={day === current}
            title={`${fullDate(day.date)} · opening ${money(day.opening)} · closing ${money(day.balance)}`}
            onClick={() => select(day.date)}>
            <span>{Number(day.date.slice(-2))}{day.below && ' !'}{day.items.some(item => item.estimated) && ' ~'}</span>
            {day.items.length ? <span className="cfc-sum">
              <i /><small>{money(day.opening)}</small>
              {!!day.incoming && <><i className="in">+</i><small className="in">{money(day.incoming)}</small></>}
              {!!day.outgoing && <><i className="out">−</i><small className="out">{money(day.outgoing)}</small></>}
              <i className="cfc-total">=</i><b className="cfc-total">{money(day.balance)}</b>
            </span> : <span className="cfc-sum">
              <i /><small>No change</small>
              <i /><b>{money(day.balance)}</b>
            </span>}
          </button>)}
        </div></div>
      </section>
      <aside className="card">
        <h2>{fullDate(selected)}</h2>
        <div className="cfc-row">
          <button className="btn" disabled={!previous} onClick={() => select(previous.date)}>‹ Prior activity</button>
          <button className="btn" disabled={!next} onClick={() => select(next.date)}>Next activity ›</button>
        </div>
        <div className="cfc-row">Opening cash <b>{money(current.opening)}</b></div>
        {!current.items.length && <p>No cash movements scheduled.</p>}
        {current.items.map(item => <div className="cfc-item" key={item.id}>
          <div className="cfc-row"><b>{item.name}</b>
            <b className={item.cents < 0 ? 'out' : 'in'}>{money(item.cents, true)}</b></div>
          <small>{item.kind === 'dividend' ? (item.estimated ? 'Estimated dividend' : 'Confirmed dividend')
            : item.kind === 'scenario' ? 'What-if expense'
              : item.kind === 'expense' ? `Bill payment · due ${fullDate(item.due_date || item.date)}` : 'Scheduled income'}</small>
          {item.cents > 0 && <label className="cfc-row">Delay until
            <input type="date" min={shiftDay(item.date, 1)} value={delays[item.id] || ''}
              onChange={e => {
                const value = e.target.value
                if (value && e.target.validity.valid) setDelays({ ...delays, [item.id]: value })
              }} /></label>}
          {item.kind === 'scenario' && <button className="btn"
            onClick={() => setExpenses(expenses.filter(entry => entry !== item))}>Remove</button>}
        </div>)}
        <div className="cfc-row"><b>Closing cash</b><strong>{money(current.balance)}</strong></div>
        {current.below && <p className="out">{money(cents(minimum) - current.balance)} below minimum</p>}
        <form onSubmit={addExpense} key={selected}>
          <h3>Try an unexpected expense</h3>
          <label>Description<input name="label" placeholder="Car repair" maxLength={80} /></label>
          <label>Amount ({currency})<input type="number" name="amount" step="0.01" min="0.01" required /></label>
          <button className="btn btn-primary">Add to {dateText(selected)}</button>
        </form>
      </aside>
    </div>
    <p>{data.plan} · Unpaid bills leave cash on their Pay by date. Other income uses scheduled net amounts.
      Dividends use pay dates, exclude reinvestments and deduct {data.tax}% for taxes. A projected date or amount counts as estimated.</p>
  </>
}

function LoadCalendar({ scope }) {
  const request = useProfileFetch()
  const { displayCurrency, usdToCadRate } = useCurrency()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    request('/api/cash-flow/calendar', { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Could not load cash flows. Check that the backend is up to date.')
      const result = await response.json()
      if (!controller.signal.aborted) setData(result)
    }).catch(err => { if (!controller.signal.aborted) setError(err.message) })
    return () => controller.abort()
  }, [request, revision])
  return <div className="page cfc">
    <header className="cfc-row">
      <div><h1>Cash Flow Calendar</h1>
        {data && <p>{fullDate(data.start)} – {fullDate(data.end)} · 90-day forecast</p>}</div>
      <NavLink to="/cash-flow">Bills &amp; income</NavLink>
      <NavLink to="/div-calendar">Dividend Calendar</NavLink>
      <button className="btn" disabled={!data && !error} onClick={() => {
        setData(null)
        setError('')
        setRevision(revision + 1)
      }}>Refresh</button>
    </header>
    {error ? <p role="alert">{error}</p> : data ?
      <Calendar data={data} currency={displayCurrency} key={displayCurrency + usdToCadRate}
        storageKey={['cashCalendar.minimum', scope, displayCurrency].join('.')} />
      : <p role="status">Loading bills, income and dividend schedules…</p>}
  </div>
}

export default function CashFlowCalendar() {
  const { profileQueryString } = useProfile()
  return <LoadCalendar scope={profileQueryString} key={profileQueryString} />
}

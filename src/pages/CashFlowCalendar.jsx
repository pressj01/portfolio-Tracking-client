import { useEffect, useState } from 'react'
import { Link, NavLink, useLocation } from 'react-router-dom'
import { useProfile, useProfileFetch } from '../context/ProfileContext'
import { useCurrency } from '../context/CurrencyContext'
import { convertMoneyValue, formatMoney } from '../utils/money'
import { forecast, shiftDay } from '../utils/cashCalendar'
import { extraBills, stressEvents } from '../utils/incomeStress'
import { RunwaySummary, StressControls } from '../components/IncomeStress'
import './CashFlowCalendar.css'

const money = (cents, signed = false) => formatMoney(cents / 100, { convert: false, signed })
const cents = value => Math.round(Number(value) * 100)
const dateText = (iso, options = { month: 'short', day: 'numeric' }) =>
  new Date(iso).toLocaleDateString('en-US', { timeZone: 'UTC', ...options })
const fullDate = iso => dateText(iso, { dateStyle: 'long' })
const weekdays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const HELP_KEY = 'cashCalendar.helpOpen'

// Hidden help: explains every number on the page using the live forecast,
// so the worked examples always match what the user is looking at.
function CalendarHelp({ data, start, opening, minimum, days, closing, lowest, below, current, onClose }) {
  const moneyIn = days.reduce((sum, day) => sum + day.incoming, 0)
  const moneyOut = days.reduce((sum, day) => sum + day.outgoing, 0)
  const items = days.flatMap(day => day.items)
  const estimated = items.filter(item => item.estimated).length
  const previousDay = shiftDay(current.date, -1)
  return <section className="card cfc-help" aria-labelledby="cfc-help-title">
    <div className="cfc-row">
      <h2 id="cfc-help-title">How this page works</h2>
      <button className="btn" onClick={onClose}>Hide help</button>
    </div>

    <div className="cfc-help-grid">
      <div>
        <h3>What it answers</h3>
        <p><strong>Will I have enough cash on hand when each bill is due?</strong> The page starts from today&apos;s
          cash and plays the next 90 days forward one day at a time, adding every deposit and subtracting every
          bill on the day it happens. A month can finish with money left over and still run short in the middle,
          because a big bill can land before the income that covers it. This page shows those dips.</p>
      </div>

      <div>
        <h3>Where the forecast starts</h3>
        <p><strong>Closing cash today</strong> is your starting point: {money(opening)}. It is filled in from the
          cash recorded for this portfolio
          {data.cash_as_of ? <> on {fullDate(data.cash_as_of.slice(0, 10))}</> : null}. If money has come in or gone
          out since then, type your real balance; the change lasts until you leave or press Reset scenario.</p>
        <p><strong>Minimum balance</strong> ({money(minimum)}) is the cushion you never want to drop under, such as
          an overdraft buffer. It only decides which days are flagged; it does not change any amounts.</p>
      </div>
    </div>

    <h3>The four summary numbers</h3>
    <dl className="cfc-help-defs">
      <div><dt>Closing balance</dt><dd>Cash left at the end of the last forecast day ({fullDate(data.end)}).
        <span className="cfc-math">{money(opening)} starting cash <span className="in">+ {money(moneyIn)} money in</span>{' '}
          <span className="out">− {money(moneyOut)} money out</span> = <b>{money(closing)}</b></span></dd></div>
      <div><dt>Net cash flow</dt><dd>How much the balance grows or shrinks over the 90 days. Positive means more comes
        in than goes out.
        <span className="cfc-math">{money(closing)} closing − {money(opening)} starting = <b>{money(closing - opening, true)}</b></span></dd></div>
      <div><dt>Lowest balance</dt><dd>The smallest end-of-day balance anywhere in the forecast, and the day it happens
        ({fullDate(lowest.date)}). This is the number to watch: it is the most cash you would be short at any one time.
        {lowest.balance < 0
          ? <span className="cfc-math out">Below zero: you would need about {money(-lowest.balance)} more cash
            by {fullDate(lowest.date)} to avoid going negative{minimum > 0 && <>, or {money(minimum - lowest.balance)} to stay at your minimum</>}.</span>
          : lowest.balance < minimum
            ? <span className="cfc-math out">{money(minimum - lowest.balance)} under your minimum balance.</span>
            : <span className="cfc-math in">Stays at or above your minimum balance the whole time.</span>}</dd></div>
      <div><dt>Days below minimum</dt><dd>How many days end with less than your minimum balance
        ({money(minimum)}). Every day counts separately, so a dip that lasts a week counts as 7.
        <span className="cfc-math">{below.length
          ? <>{below.length} day{below.length === 1 ? '' : 's'}, starting {fullDate(below[0].date)}. They are tinted red on the calendar and marked <b>!</b>.</>
          : 'None: every day stays at or above the minimum.'}</span></dd></div>
    </dl>

    <h3>Reading a day on the calendar</h3>
    <p>Each square works like a receipt. Days with no scheduled money show <em>No change</em> and just carry the
      balance forward. Using the day you have selected ({fullDate(current.date)}):</p>
    <table className="cfc-help-receipt"><tbody>
      <tr><td /><td>{money(current.opening)}</td><td>Opening cash: the closing cash of {dateText(previousDay)}{current.date === start ? ' (your starting cash)' : ''}</td></tr>
      <tr className="in"><td>+</td><td>{money(current.incoming)}</td><td>Money in: income and dividends paid that day</td></tr>
      <tr className="out"><td>−</td><td>{money(current.outgoing)}</td><td>Money out: bills and what-if expenses that day</td></tr>
      <tr className="cfc-total"><td>=</td><td>{money(current.balance)}</td><td>Closing cash, which becomes the next day&apos;s opening cash</td></tr>
    </tbody></table>
    <p><b>~</b> next to a date means the day includes an estimate (a projected dividend date or amount).{' '}
      <b>!</b> and a red tint mean the day closes below your minimum. Click any day to see each item in the panel on the right.</p>

    <div className="cfc-help-grid">
      <div>
        <h3>Where the money in and out comes from</h3>
        <ul>
          <li><strong>Bills</strong>: unpaid bills from <NavLink to="/cash-flow">Bills &amp; income</NavLink> (plan
            &ldquo;{data.plan}&rdquo;). Each one leaves on its <strong>Pay by</strong> date, not its due date. An unpaid
            bill whose Pay by date has passed lands on the first forecast day. Bills marked paid are left out.</li>
          <li><strong>Scheduled income</strong>: other income from the same plan, after its tax and deductions.</li>
          <li><strong>Dividends</strong>: cash payments from the <NavLink to="/div-calendar">Dividend Calendar</NavLink>,
            placed on their pay date, with {data.tax}% taken off for taxes. Reinvested payments are excluded unless you pause reinvestment in the stress test.</li>
          <li><strong>Estimates</strong>: {estimated} of the {items.length} items in this forecast use a projected date or
            amount. Untick <em>Include estimated dividends</em> to plan on confirmed payments only.</li>
        </ul>
      </div>
      <div>
        <h3>Trying &ldquo;what if&rdquo;</h3>
        <ul>
          <li><strong>Delay until</strong>: pick a later date for a deposit or dividend to see what a late payment does.</li>
          <li><strong>Try an unexpected expense</strong>: add a one-off cost to the selected day.</li>
          <li><strong>Reset scenario</strong>: puts back the recorded cash and removes every delay and what-if expense.</li>
          <li>Nothing here changes your saved bills, income or dividends. Only the minimum balance is remembered, on this device.</li>
        </ul>
      </div>
    </div>
    <p>Amounts are shown in your display currency. The forecast does not add interest, inflation or any
      bills or income that are not set up in your plan. <Link to="/help?topic=cash-flow-calendar">Open the full help page</Link></p>
  </section>
}

function Calendar({ data, currency, storageKey, helpOpen, setHelpOpen, stress, market }) {
  const { start, end } = data
  const defaults = { cut: 0, ticker: '', pause: false, date: start, amount: '', recurring: false, market: null }
  const [scenario, setScenario] = useState({ ...defaults, market })
  const [resetKey, setResetKey] = useState(0)
  const [cash, setCash] = useState(() => convertMoneyValue(data.cash).toFixed(2))
  const [minimum, setMinimum] = useState(() => localStorage.getItem(storageKey) || '0')
  const [estimates, setEstimates] = useState(true)
  const [delays, setDelays] = useState({})
  const [expenses, setExpenses] = useState([])
  const original = data.events.map((event, id) => ({
    ...event, id, cents: Math.round(convertMoneyValue(event.cents)),
  }))
  const drip = (data.drip_events || []).map((event, i) => ({
    ...event, id: 'drip-' + i, drip: true, cents: Math.round(convertMoneyValue(event.cents)),
  }))
  const tickers = [...new Set([...original, ...drip].filter(e => e.kind === 'dividend').map(e => e.name))].sort()
  const events = stress ? stressEvents(original, drip, scenario) : original
  const extra = extraBills(start, end, scenario.date, cents(scenario.amount), scenario.recurring)
  const opening = cents(cash)
  const floor = cents(minimum)
  const base = stress && forecast({
    start, end, events: original, opening, minimum: floor, estimates, delays: {}, expenses: [],
  })
  const stressed = forecast({
    start, end, events, opening, minimum: floor, estimates, delays, expenses: [...expenses, ...extra],
  })
  const { days, lowest, closing, below } = stressed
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
    {helpOpen && <CalendarHelp data={data} start={start} opening={opening} minimum={floor} days={days}
      closing={closing} lowest={lowest} below={below} current={current} onClose={() => setHelpOpen(false)} />}
    <div className="cfc-row cfc-controls card">
      <label>Closing cash today ({currency})
        <input type="number" step="0.01" value={cash} onChange={e => setCash(e.target.value)} />
        <small>Where the forecast starts. Edit to match your account.</small>
      </label>
      <label>Minimum balance ({currency})
        <input type="number" step="0.01" value={minimum} onChange={e => {
          setMinimum(e.target.value)
          localStorage.setItem(storageKey, e.target.value)
        }} />
        <small>Your safety cushion. Days ending below it are flagged.</small>
      </label>
      <div className="cfc-check-wrap">
        <label className="cfc-check"><input type="checkbox" checked={estimates}
          onChange={e => setEstimates(e.target.checked)} /> Include estimated dividends</label>
        <small>Untick to count only confirmed dividend payments.</small>
      </div>
      <button className="btn" title="Put back the recorded cash and remove every delay and what-if expense" onClick={() => {
        setCash(convertMoneyValue(data.cash).toFixed(2))
        setDelays({})
        setExpenses([])
        setEstimates(true)
        setScenario(defaults)
        setResetKey(k => k + 1)
      }}>Reset scenario</button>
    </div>
    <p>Starting cash comes from your recorded cash of {formatMoney(data.cash)}
      {data.cash_as_of ? ` (as of ${fullDate(data.cash_as_of.slice(0, 10))})` : ' (no date recorded)'}.
      {data.cash_since > 0 && <> At least {formatMoney(data.cash_since)} in cash distributions has been paid since then
        and may not be included yet.</>}
      {' '}If your account shows a different balance today, type it in <em>Closing cash today</em>. Only the minimum
      balance is saved, on this device; other changes here are temporary.</p>
    {data.warnings.map((warning, i) => <p role="alert" key={i}>{warning}</p>)}
    {!events.length && <p>No scheduled cash flows in these 90 days. <NavLink to="/cash-flow">Set up bills and income</NavLink></p>}
    {stress && <>
      <StressControls key={resetKey} {...{ scenario, setScenario, tickers, start, end, currency }} dripCount={drip.length} />
      <RunwaySummary base={base} stressed={stressed} opening={opening} minimum={floor} select={select} />
    </>}
    <div className="cfc-stats" aria-live="polite">
      <div>Closing balance<strong>{money(closing)}</strong>On {fullDate(end)}
        <em>Cash left after every bill and deposit in the forecast</em></div>
      <div>Net cash flow<strong className={closing < opening ? 'out' : 'in'}>{money(closing - opening, true)}</strong>Over 90 days
        <em>Money in minus money out ({money(closing)} − {money(opening)} starting)</em></div>
      <button onClick={() => select(lowest.date)}>Lowest balance<strong className={lowest.below ? 'out' : ''}>{money(lowest.balance)}</strong>
        View {dateText(lowest.date)} →
        <em>{lowest.balance < 0 ? `Your tightest day: about ${money(-lowest.balance)} short of zero`
          : lowest.below ? `Your tightest day: ${money(floor - lowest.balance)} under your minimum`
            : 'Your tightest day, still above your minimum'}</em></button>
      <button disabled={!below.length} onClick={() => select(below[0].date)}>Days below minimum
        <strong className={below.length ? 'out' : 'in'}>{below.length}</strong>
        {below.length ? 'First on ' + dateText(below[0].date) + ' →' : 'Within target'}
        <em>Days ending under your {money(floor)} minimum</em></button>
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
        <div className="cfc-legend" aria-label="How to read a day">
          <span className="cfc-legend-title">Each day reads top to bottom:</span>
          <span>Opening cash</span>
          <span className="in">+ Money in</span>
          <span className="out">− Bills</span>
          <span className="cfc-legend-total">= Closing cash</span>
          <span className="cfc-legend-sep" />
          <span><b>~</b> includes an estimate</span>
          <span><i className="cfc-legend-low" /><b className="out">!</b> below minimum</span>
          <span>Click a day for details</span>
        </div>
        <div className="cfc-scroll"><div className="cfc-grid">
          {weekdays.map(day => <span key={day}>{day}</span>)}
          {visible.map((day, i) => <button key={day.date} type="button"
            style={i ? undefined : { gridColumnStart: new Date(first).getUTCDay() + 1 }}
            className={day.below ? 'cfc-low' : ''} aria-pressed={day === current}
            title={`${fullDate(day.date)} · opening ${money(day.opening)}`
              + (day.incoming ? ` + in ${money(day.incoming)}` : '')
              + (day.outgoing ? ` − out ${money(day.outgoing)}` : '')
              + ` = closing ${money(day.balance)}${day.below ? ' (below minimum)' : ''}`}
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
        <div>
          <small className="cfc-eyebrow">Selected day</small>
          <h2>{fullDate(selected)}</h2>
        </div>
        <div className="cfc-row">
          <button className="btn" disabled={!previous} title="Jump to the previous day with money in or out"
            onClick={() => select(previous.date)}>‹ Prior activity</button>
          <button className="btn" disabled={!next} title="Jump to the next day with money in or out"
            onClick={() => select(next.date)}>Next activity ›</button>
        </div>
        <div>
          <div className="cfc-row">Opening cash <b>{money(current.opening)}</b></div>
          <small>{selected === start ? 'Your starting cash' : `Closing cash from ${dateText(shiftDay(selected, -1))}`}</small>
        </div>
        {!current.items.length && <p>No cash movements scheduled. The balance carries over unchanged.</p>}
        {current.items.map(item => <div className="cfc-item" key={item.id}>
          <div className="cfc-row"><b>{item.name}</b>
            <b className={item.cents < 0 ? 'out' : 'in'}>{money(item.cents, true)}</b></div>
          <small>{item.kind === 'dividend' ? (item.estimated
            ? `Estimated dividend, after ${data.tax}% tax · date or amount is projected`
            : `Confirmed dividend, after ${data.tax}% tax`)
            : item.kind === 'scenario' || item.kind === 'stress' ? 'What-if expense (not saved)'
              : item.kind === 'expense' ? `Bill · paid on its Pay by date · due ${fullDate(item.due_date || item.date)}`
                : 'Scheduled income, after tax and deductions'}</small>
          {item.drip && <small>Reinvestment paused</small>}
          {item.original != null && item.original !== item.cents && <small>Before payout changes {money(item.original)}</small>}
          {item.cents > 0 && <label className="cfc-row" title="What-if: move this payment to a later date to see what a late payment does">
            Delay until (what-if)
            <input type="date" min={shiftDay(item.date, 1)} value={delays[item.id] || ''}
              onChange={e => {
                const value = e.target.value
                if (value && e.target.validity.valid) setDelays({ ...delays, [item.id]: value })
              }} /></label>}
          {item.kind === 'scenario' && <button className="btn"
            onClick={() => setExpenses(expenses.filter(entry => entry !== item))}>Remove</button>}
        </div>)}
        <div>
          <div className="cfc-row"><b>Closing cash</b><strong>{money(current.balance)}</strong></div>
          <small>{money(current.opening)}
            {current.incoming ? ` + ${money(current.incoming)}` : ''}
            {current.outgoing ? ` − ${money(current.outgoing)}` : ''} = {money(current.balance)}</small>
        </div>
        {current.below && <p className="out">{money(floor - current.balance)} below your minimum balance</p>}
        <form onSubmit={addExpense} key={selected}>
          <h3>Try an unexpected expense</h3>
          <small>See what a one-off cost on {dateText(selected)} would do to every day after it.
            This is a what-if only and is not saved.</small>
          <label>Description<input name="label" placeholder="Car repair" maxLength={80} /></label>
          <label>Amount ({currency})<input type="number" name="amount" step="0.01" min="0.01" required /></label>
          <button className="btn btn-primary">Add to {dateText(selected)}</button>
        </form>
      </aside>
    </div>
    <p>Bills and income come from your &ldquo;{data.plan}&rdquo; plan. Unpaid bills leave cash on their Pay by date;
      other income uses its scheduled amount after tax. Dividends use pay dates, {scenario.pause ? 'include paused DRIP payments' : 'exclude reinvested payments'}
      and deduct {data.tax}% for taxes. <b>~</b> marks a projected date or amount.{' '}
      {!helpOpen && <button className="cfc-link" onClick={() => setHelpOpen(true)}>How are these numbers calculated?</button>}</p>
  </>
}

function LoadCalendar({ scope, stress, market }) {
  const request = useProfileFetch()
  const { displayCurrency, usdToCadRate } = useCurrency()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [helpOpen, setHelpState] = useState(() => localStorage.getItem(HELP_KEY) === '1')
  const setHelpOpen = open => {
    setHelpState(open)
    localStorage.setItem(HELP_KEY, open ? '1' : '0')
    if (open) window.scrollTo({ top: 0, behavior: 'smooth' })
  }
  useEffect(() => {
    const controller = new AbortController()
    request('/api/cash-flow/calendar' + (stress ? '?stress=1' : ''), { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error('Could not load cash flows. Check that the backend is up to date.')
      const result = await response.json()
      if (!controller.signal.aborted) setData(result)
    }).catch(err => { if (!controller.signal.aborted) setError(err.message) })
    return () => controller.abort()
  }, [request, revision, stress])
  return <div className="page cfc">
    <header className="cfc-row">
      <div><h1>{stress ? 'Income Stress Test & Cash Runway' : 'Cash Flow Calendar'}</h1>
        <p className="cfc-lede">See your cash balance day by day, so you know whether there is enough on hand when each bill is due.</p>
        {data && <p>{fullDate(data.start)} – {fullDate(data.end)} · 90-day forecast</p>}</div>
      <button className="btn" aria-expanded={helpOpen} disabled={!data}
        onClick={() => setHelpOpen(!helpOpen)}>{helpOpen ? 'Hide help' : '? How this works'}</button>
      <NavLink to="/cash-flow">Bills &amp; income</NavLink>
      {stress ? <Link to="/cash-flow-calendar">Regular calendar</Link> : <Link to="/income-stress">Test cash runway</Link>}
      <NavLink to="/div-calendar">Dividend Calendar</NavLink>
      <button className="btn" disabled={!data && !error} onClick={() => {
        setData(null)
        setError('')
        setRevision(revision + 1)
      }}>Refresh</button>
    </header>
    {error ? <p role="alert">{error}</p> : data ?
      <Calendar data={data} currency={displayCurrency} key={displayCurrency + usdToCadRate}
        stress={stress} market={revision === 0 ? market : null}
        storageKey={['cashCalendar.minimum', scope, displayCurrency].join('.')}
        helpOpen={helpOpen} setHelpOpen={setHelpOpen} />
      : <p role="status">Loading bills, income and dividend schedules…</p>}
  </div>
}

export default function CashFlowCalendar({ stress = false }) {
  const { profileQueryString } = useProfile()
  const location = useLocation()
  const transfer = location.pathname === '/cash-flow-calendar' && location.state?.incomeStress
  const market = transfer?.scope === profileQueryString ? transfer.market : null
  return <LoadCalendar scope={profileQueryString} key={profileQueryString + location.key}
    stress={stress || Boolean(market)} market={market} />
}

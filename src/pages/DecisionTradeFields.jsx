import { useEffect, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'

const usd = n => formatMoney(n, { currency: 'USD', convert: false })
const total = (qty, price) => Math.round((Number(qty) * Number(price) + Number.EPSILON) * 100) / 100

function NumberField({ name, label, value, optional, zero, whole, placeholder }) {
  return <label>{label}<input type="number" name={name} min={zero ? 0 : whole ? 1 : '0.000001'}
    step={whole ? 1 : 'any'} required={!optional} defaultValue={value ?? ''} placeholder={placeholder} /></label>
}

function Ticker({ name, entry, label }) {
  return <label>{label}<input name={name} data-security="tickers" required maxLength={20} defaultValue={entry[name]} /></label>
}

function TradeFields({ entry, side, shares, values }) {
  const sale = side === 'original'
  const prefix = sale ? 'sell' : 'buy'
  const price = prefix + '_price'
  const qty = prefix + '_shares'
  const amount = total(values[qty], values[price])
  return <div>
    <Ticker name={side} entry={entry} label={sale ? 'Sold ticker' : 'Purchased ticker'} />
    {shares && <NumberField name={qty} label={sale ? 'Shares sold' : 'Shares bought'} value={entry[qty]} />}
    <NumberField name={price} label={(sale ? 'Sale' : 'Purchase') + ' price per share (USD)'} value={entry[price]}
      optional={!shares} placeholder={!shares ? 'Use closing price' : ''} />
    {shares && <b>{sale ? 'Sale proceeds' : 'Purchase cost'} · {amount > 0 ? usd(amount) : '—'}</b>}
  </div>
}

function OptionFields({ entry, values, day, now, setDay, onAccount }) {
  const pf = useProfileFetch()
  const [linked, setLinked] = useState(!!entry.trade_id || !!entry.link)
  const [trades, setTrades] = useState(null)
  const [error, setError] = useState(false)
  useEffect(() => {
    if (!linked) return
    const controller = new AbortController()
    pf('/api/option-trades', { signal: controller.signal }).then(async res => {
      if (!res.ok) throw new Error()
      const data = await res.json()
      if (!controller.signal.aborted) setTrades(data.trades)
    }).catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => controller.abort()
  }, [linked, pf])
  const short = values.side === 'Short'
  const selected = linked && trades?.find(t => String(t.id) === String(values.trade_id))
  const units = Number(values.contracts ?? 1) * Number(values.multiplier ?? 100)
  const premium = total(units, values.premium)
  return <>
    <label><input type="checkbox" checked={linked} onChange={e => setLinked(e.target.checked)} /> Link an existing trade from Option Trades</label>
    <div className="dj-fields">
      {linked ? <label>Option trade<select name="trade_id" required key={trades?.length} defaultValue={entry.trade_id || ''}
        onChange={e => {
          const trade = trades?.find(t => String(t.id) === e.target.value)
          if (trade) { setDay(trade.opened_at.slice(0, 10)); onAccount(trade.profile_id) }
        }}>
        <option value="">{error ? 'Could not load trades' : !trades ? 'Loading…' : trades.length ? 'Select a trade' : 'No trades available'}</option>
        {trades?.map(t => <option key={t.id} value={t.id} data-security="tickers">{t.opened_at.slice(0, 10)} · {t.underlying} · {t.strategy_type} · #{t.id}</option>)}
      </select></label> : <>
        <Ticker name="chosen" entry={entry} label="Underlying ticker" />
        <label>Opening transaction<select name="side" defaultValue={entry.side || 'Long'}>
          <option value="Long">Buy to open (long)</option><option value="Short">Sell to open (short)</option>
        </select></label>
        <label>Option type<select name="option_type" defaultValue={entry.option_type}><option>Call</option><option>Put</option></select></label>
        <NumberField name="strike" label="Strike (USD)" value={entry.strike} />
        <label>Expiration<input type="date" required name="expiration" min={day} defaultValue={entry.expiration} /></label>
        <NumberField name="contracts" label="Contracts" whole value={entry.contracts ?? 1} />
        <NumberField name="multiplier" label="Shares per contract" whole value={entry.multiplier ?? 100} />
        <NumberField name="premium" label="Option price per share (USD)" value={entry.premium} />
      </>}
      <NumberField key={selected?.id || 'manual'} name="underlying_price" label={'Underlying price at open (USD)' + (linked ? ' · optional' : '')} optional={linked}
        value={selected?.id === entry.trade_id ? entry.underlying_price : ''} />
    </div>
    {linked ? selected ? <div>
      <p><span data-private="">{selected.profile_name}</span> · {selected.status} · Opening cash flow {usd(selected.entry_net_amount)} · Fees {usd(selected.total_fees)}</p>
      {selected.legs.map(leg => <p key={leg.id}>
        {leg.position_side === 'SHORT' ? 'Sell to open' : 'Buy to open'} · {leg.contracts} × {leg.option_type} · Strike {usd(leg.strike)} · {leg.expiration}
        {leg.executions.filter(e => ['STO', 'BTO'].includes(e.action)).map(e =>
          <span key={e.id}> · {e.contracts} at {formatMoney(e.price, { currency: 'USD', maximumFractionDigits: 6 })}</span>)}
      </p>)}
    </div> : <p>Opening date, legs, premiums and realized results come from the selected ledger trade.</p> : <>
      <p aria-live="polite">Gross premium {short ? 'received' : 'paid'} · {premium > 0 ? usd(premium) : '—'}</p>
      <div className="dj-fields">
        <label>Close date (optional)<input type="date" name="closed" min={day} max={values.expiration && values.expiration < now ? values.expiration : now} defaultValue={entry.closed} /></label>
        <NumberField name="exit_price" label={(short ? 'Buy' : 'Sell') + ' to close per share (USD)'} optional zero value={entry.exit_price} />
        <NumberField name="fees" label="Total fees (USD)" zero value={entry.fees ?? 0} />
      </div>
      <p>Leave both closing fields blank for an open trade. For a worthless expiration, enter the expiration date and zero as the closing price.</p>
    </>}
  </>
}

export default function DecisionTradeFields({ entry, kind, day, setDay, now, onAccount }) {
  const [values, setValues] = useState(entry)
  const [shares, setShares] = useState(entry.mode === 'shares')
  const proceeds = total(values.sell_shares, values.sell_price)
  const cost = total(values.buy_shares, values.buy_price)
  const difference = proceeds - cost
  return <div onChange={e => {
    const { name, value } = e.target
    if (name) setValues(previous => ({ ...previous, [name]: value }))
  }}>
    {kind === 'Option' ? <OptionFields {...{ entry, values, day, setDay, now, onAccount }} /> : kind === 'Short sale' ? <>
      <div className="dj-fields">
        <Ticker name="chosen" entry={entry} label="Shorted ticker" />
        <NumberField name="sell_shares" label="Shares sold short" value={entry.sell_shares} />
        <NumberField name="sell_price" label="Short sale price per share (USD)" value={entry.sell_price} />
        <label>Cover date (optional)<input type="date" name="covered" min={day} max={now} defaultValue={entry.covered} /></label>
        <NumberField name="cover_price" label="Buy-to-cover price per share (USD)" optional value={entry.cover_price} />
      </div>
      <p aria-live="polite">Short sale proceeds · {proceeds > 0 ? usd(proceeds) : '—'}. Leave both cover fields blank while open.</p>
    </> : <>
      <div className="dj-bar">
        <label><input name="mode" type="radio" value="total" checked={!shares} onChange={() => setShares(false)} /> Enter total</label>
        <label><input name="mode" type="radio" value="shares" checked={shares} onChange={() => setShares(true)} /> Calculate from shares</label>
      </div>
      <div className="dj-fields">
        {!shares && <NumberField name="amount" label={kind === 'Purchase' ? 'Amount invested (USD)' : 'Sale proceeds (USD)'}
          value={entry.cents ? (entry.sell_cents || entry.cents) / 100 : ''} />}
        {kind !== 'Purchase' && <TradeFields entry={values} side="original" shares={shares} values={values} />}
        {kind !== 'Sale' && <TradeFields entry={values} side="chosen" shares={shares} values={values} />}
      </div>
      {shares && kind === 'Replacement' && proceeds > 0 && cost > 0 && <p aria-live="polite">
        {difference < 0 ? 'Extra cash needed' : 'Cash remaining'} · {usd(Math.abs(difference))}</p>}
      <p>{shares ? 'Each total is the number of shares multiplied by the price per share.' :
        'Trade prices are optional. Blank prices use the closing price on or before the decision date.'}</p>
    </>}
  </div>
}

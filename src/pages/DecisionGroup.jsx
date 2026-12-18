import { useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'
import { groupTradeResult } from '../utils/decisionGroups'

function summary(fills, action) {
  const rows = fills.filter(r => r.action === action)
  const shares = rows.reduce((sum, r) => sum + r.shares, 0)
  const amount = rows.some(r => r.price == null) ? null : rows.reduce((sum, r) => sum + r.price * r.shares, 0)
  return { shares: +shares.toFixed(8), amount, count: rows.length }
}

export function GroupGain({ fills }) {
  const { net, reason, partial, verdict } = groupTradeResult(fills)
  const tone = net > 0 ? 'dj-up' : net < 0 ? 'dj-down' : ''
  return <span className="dj-result" role="status">
    <span className={'dj-verdict ' + (partial ? '' : tone)}>{verdict}</span>
    {reason ? <span>{reason}</span> : <span className={'dj-gain ' + tone}>
      {net > 0 ? 'Realized gain' : net < 0 ? 'Realized loss' : 'Realized P/L'} · {formatMoney(net, { signed: net !== 0 })}
      {partial && ' (FIFO estimate)'}
    </span>}
  </span>
}

export function GroupSummary({ fills, showGain = false }) {
  const buy = summary(fills, 'BUY')
  const sell = summary(fills, 'SELL')
  const result = groupTradeResult(fills)
  const { net, proceeds, cost, fees } = result
  return <div className="dj-summary">
    <p>
      Bought {buy.shares} shares · {formatMoney(buy.amount)} ({buy.count} {buy.count === 1 ? 'buy' : 'buys'})<br />
      Sold {sell.shares} shares · {formatMoney(sell.amount)} ({sell.count} {sell.count === 1 ? 'sell' : 'sells'})<br />
      Fees {formatMoney(fills.reduce((sum, r) => sum + Math.abs(r.fees ?? 0), 0))}
    </p>
    {showGain && <GroupGain fills={fills} />}
    {!result.reason &&
      <details>
        <summary>Calculation</summary>
        <p>A closed trade is successful if proceeds exceed purchase cost and fees. A loss is unsuccessful. Zero profit means break-even.</p>
        <p>Sale proceeds − purchase cost − fees<br />
          {formatMoney(proceeds)} − {formatMoney(cost)} − {formatMoney(fees)} = {formatMoney(net)}
        </p>
        <p>Purchase cost − sale proceeds − fees<br />
          {formatMoney(cost)} − {formatMoney(proceeds)} − {formatMoney(fees)} = {formatMoney(result.purchaseMinusSale)}
        </p>
        <p>These figures exclude distributions. Compare outcomes includes estimated distributions.</p>
      </details>
    }
  </div>
}

export function GroupEditor({ entry, onSelect }) {
  const pf = useProfileFetch()
  const [rows, setRows] = useState(entry.fills)
  const [selected, setSelected] = useState(new Set(rows.map(r => r.id)))
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)
  const chosen = rows.filter(r => selected.has(r.id))
  function select(next, ids) {
    setRows(next)
    setSelected(ids)
    onSelect(next.filter(r => ids.has(r.id)))
  }
  async function refresh() {
    setBusy(true)
    try {
      const response = await pf('/api/decisions/sources')
      if (!response.ok) throw new Error()
      const { records } = await response.json()
      const next = records.filter(r => r.profile_id === entry.fills[0].profile_id && r.ticker === entry.chosen &&
        !r.position && ['BUY', 'SELL'].includes(r.action)).reverse()
      if (!next.length) throw new Error()
      select(next, new Set(next.map(r => r.id)))
      setMessage('All current trades selected. Check the list before replacing the saved selection.')
    } catch { setMessage('Could not find current trades. Your selection is unchanged.') }
    finally { setBusy(false) }
  }
  return <section>
    <div className="dj-bar">
      <h2 data-security="tickers">{entry.chosen}</h2>
      <strong>{chosen.length} of {rows.length} selected</strong>
      <button className="btn" type="button" onClick={() => select(rows, new Set(rows.map(r => r.id)))}>Select all</button>
      <button className="btn" type="button" onClick={() => select(rows, new Set())}>Clear selection</button>
      {entry.id && <button className="btn" type="button" disabled={busy} onClick={refresh}>Reload all trades</button>}
    </div>
    {message && <p role="status">{message}</p>}
    <GroupSummary fills={chosen} showGain />
    <div className="dj-table" style={{ maxHeight: '18rem' }}><table>
      <thead><tr><th>Include</th><th>Date</th><th>Side</th><th>Shares</th><th>Price</th><th>Gross amount</th></tr></thead>
      <tbody>{rows.map(r => <tr key={r.id}>
        <td><input type="checkbox" aria-label={'Include trade ' + r.id} checked={selected.has(r.id)}
          onChange={e => {
            const ids = new Set(selected)
            if (e.target.checked) ids.add(r.id)
            else ids.delete(r.id)
            select(rows, ids)
          }} /></td>
        <td>{r.day}</td><td>{r.action}</td><td>{r.shares}</td>
        <td>{formatMoney(r.price, { maximumFractionDigits: 6 })}</td>
        <td>{formatMoney(r.price == null ? null : r.price * r.shares)}</td>
      </tr>)}</tbody>
    </table></div>
    {!chosen.length && <p role="alert">Choose at least one transaction.</p>}
    {chosen.some(r => !r.price) && <p>Some prices are missing. Affected results will be unavailable.</p>}
  </section>
}

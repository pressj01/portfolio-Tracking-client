import { Fragment, useEffect, useMemo, useState } from 'react'
import { decisionGroups } from '../utils/decisionGroups'
import { useProfileFetch } from '../context/ProfileContext'
import { formatMoney } from '../utils/money'

function draft(row, second) {
  const sold = row.action !== 'BUY'
  const short = row.action === 'SHORT'
  const entry = {
    kind: short ? 'Short sale' : second ? 'Replacement' : sold ? 'Sale' : 'Purchase',
    decided: row.day || '', mode: 'shares',
    source: row.position ? 'Position estimate' : second ? 'Paired transactions' : 'Transaction',
    account: row.account, account_id: row.profile_id,
  }
  for (const r of [row, second].filter(Boolean)) {
    if (r.action === 'COVER') {
      entry.covered = r.day
      entry.cover_price = r.price
      continue
    }
    const buy = r.action === 'BUY'
    entry[buy || short ? 'chosen' : 'original'] = r.ticker
    entry[buy ? 'buy_price' : 'sell_price'] = r.price
    entry[buy ? 'buy_shares' : 'sell_shares'] = r.shares
  }
  return entry
}

function matches(a, b) {
  if (a.position || b.position || a.profile_id !== b.profile_id) return false
  if (a.action === 'SHORT') return ['COVER', 'BUY'].includes(b.action) && a.ticker === b.ticker && b.day >= a.day && b.shares === a.shares
  return a.day === b.day && a.ticker !== b.ticker && b.action === (a.action === 'SELL' ? 'BUY' : 'SELL')
}

export default function DecisionSources({ onPick, cancel }) {
  const pf = useProfileFetch()
  const [records, setRecords] = useState(null)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [positions, setPositions] = useState(false)
  const [selected, setSelected] = useState(null)
  const [limit, setLimit] = useState(25)
  const [expanded, setExpanded] = useState(null)
  const grouped = !positions && !selected
  const groups = useMemo(() => grouped ? decisionGroups(records || [], query) : [], [records, query, grouped])
  function group(g) {
    const fills = g.rows.filter(r => ['BUY', 'SELL'].includes(r.action)).reverse()
    const row = fills[0]
    onPick({ kind: 'Trade group', decided: fills[0].day, source: 'Grouped transactions',
      account_id: row.profile_id, account: row.account, chosen: row.ticker, fills })
  }
  useEffect(() => {
    const controller = new AbortController()
    pf('/api/decisions/sources', { signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error()
      const data = await response.json()
      if (!controller.signal.aborted) setRecords(data.records)
    }).catch(() => { if (!controller.signal.aborted) setError('Could not load records. Close and retry.') })
    return () => controller.abort()
  }, [pf])
  const rows = grouped ? groups : (records || []).filter(r => selected ? matches(selected, r) :
    !!r.position === positions && r.action !== 'COVER' &&
    [r.ticker, r.account, r.day].some(v => v?.toLowerCase().includes(query.trim().toLowerCase())))
  function tradeTable(trades) {
    return <div className="dj-table"><table>
      <thead><tr><th>Account</th><th>Date</th><th>Ticker</th><th>Side</th><th>Shares</th><th>{positions ? 'Average cost' : 'Price'}</th><th>Action</th></tr></thead>
      <tbody>{trades.map(r => <tr key={r.id ?? r.profile_id + ':' + r.ticker}>
        <th data-private="">{r.account}</th><td>{r.day || '—'}</td><td data-security="tickers">{r.ticker}</td>
        <td>{r.action}</td><td>{r.shares}</td><td>{formatMoney(r.price, { currency: 'USD', maximumFractionDigits: 6 })}</td>
        <td>{!selected && r.action === 'COVER' ? 'Pair from short sale' : <button className="btn" onClick={() => onPick(selected ? draft(selected, selected.action === 'SHORT' ? { ...r, action: 'COVER' } : r) : draft(r))}>{selected ? 'Use pair' : 'Use'}</button>}
          {!selected && r.action === 'SELL' && <button className="btn" onClick={() => setSelected({ ...r, action: 'SHORT' })}>Use as short</button>}
          {!selected && !positions && r.action !== 'COVER' && <button className="btn" onClick={() => setSelected(r)}>Pair…</button>}</td>
      </tr>)}</tbody>
    </table></div>
  }
  return <section className="dj-card">
    <div className="dj-bar">
      <h2>{selected ? selected.action === 'SHORT' ? 'Choose a matching cover' : 'Choose the other side of the replacement' : 'Start from portfolio records'}</h2>
      <button className="btn" onClick={cancel}>Cancel</button>
    </div>
    {selected ? <div className="dj-bar">
      <span data-security="tickers">{selected.ticker}</span> · {selected.day} · {selected.shares} shares
      <button className="btn" onClick={() => setSelected(null)}>Back</button>
      <button className="btn" onClick={() => onPick(draft(selected))}>Use this trade alone</button>
    </div> : <div className="dj-bar">
      <select aria-label="Record source" value={positions ? 'Positions' : 'Transactions'} onChange={e => { setPositions(e.target.value === 'Positions'); setLimit(25) }}>
        <option>Transactions</option><option>Positions</option>
      </select>
      <input aria-label="Search records" placeholder="Ticker, account or date" value={query} onChange={e => { setQuery(e.target.value); setLimit(25) }} />
      <button className="btn" onClick={() => onPick({ kind: 'Option', link: true })}>Choose an option trade</button>
    </div>}
    <p>{positions ? 'Positions use current shares and average cost. Confirm the original date and price before saving.' :
      selected ? 'Choose a matching trade or use the first trade alone.' :
      'Expand a ticker to see its transactions. Group trades selects all buys and sells for that account across dates.'}</p>
    {error ? <p role="alert">{error}</p> : !records ? <p>Loading records…</p> : !rows.length ? <p>No matching records.</p> :
      !grouped ? tradeTable(rows.slice(0, limit)) : <div className="dj-table"><table>
        <thead><tr><th>Ticker</th><th>Account</th><th>Transactions</th><th>Buys</th><th>Sells</th><th>Latest trade</th><th>Action</th></tr></thead>
        <tbody>{groups.slice(0, limit).map(g => <Fragment key={g.key}>
          <tr>
            <th><button className="btn" aria-expanded={expanded === g.key} onClick={() => setExpanded(expanded === g.key ? null : g.key)}>
              <span aria-hidden="true">{expanded === g.key ? '▾' : '▸'} </span><span data-security="tickers">{g.ticker}</span>
            </button></th>
            <td data-private="">{g.account}</td><td>{g.rows.length}{g.shorts + g.covers > 0 && <small>{g.shorts} short · {g.covers} cover</small>}</td>
            <td>{g.buys}</td><td>{g.sells}</td><td>{g.rows[0].day}</td>
            <td><button className="btn" disabled={!g.buys && !g.sells} onClick={() => group(g)}>Group trades</button></td>
          </tr>
          {expanded === g.key && <tr><td colSpan={7}>{tradeTable(g.rows)}</td></tr>}
        </Fragment>)}</tbody>
      </table></div>}
    {rows.length > limit && <button className="btn" onClick={() => setLimit(limit + 25)}>Show more</button>}
  </section>
}

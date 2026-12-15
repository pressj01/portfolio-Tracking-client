import { useEffect, useId, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { useDialog } from './DialogProvider'
import {
  DEFAULT_TAPE_GROUP,
  TICKER_TAPE_EVENT,
  addTapeItem,
  cleanTicker,
  moveTapeItem,
  readTapeItems,
  removeTapeItem,
  resetTapeItems,
  updateTapeItem,
  writeTapeItems,
} from '../utils/tickerTapePreference'
import './TickerTape.css'

const SPELLING_HINT = 'Check the spelling: indexes start with ^ (^GSPC, ^VIX), futures end with =F (GC=F), crypto ends with -USD (BTC-USD).'

// Asks the backend whether a ticker has a price. ``null`` means it couldn't
// tell (rate-limited, offline), in which case the ticker is accepted.
async function tickerHasPrice(pf, ticker) {
  try {
    const res = await pf(`/api/ticker-tape?tickers=${encodeURIComponent(ticker)}`)
    if (!res.ok) return null
    const body = await res.json()
    if (body.quotes?.[ticker]) return true
    return body.missing?.includes(ticker) ? false : null
  } catch {
    return null
  }
}

// One editable row. Fields commit on blur or Enter; Escape puts them back.
function EditorRow({ item, index, count, groupsId, onCommit, onMove, onRemove }) {
  const [draft, setDraft] = useState(item)
  const [prev, setPrev] = useState(item)
  if (prev !== item) {
    setPrev(item)
    setDraft(item)
  }

  const commit = field => {
    if (draft[field] === item[field]) return
    if (!onCommit(index, { [field]: draft[field] })) setDraft(item)
  }
  const onKeyDown = event => {
    if (event.key === 'Enter') event.currentTarget.blur()
    if (event.key === 'Escape') {
      setDraft(item)
      requestAnimationFrame(() => event.target.blur())
    }
  }
  const field = (name, props) => (
    <input
      value={draft[name]}
      onChange={event => setDraft({ ...draft, [name]: event.target.value })}
      onBlur={() => commit(name)}
      onKeyDown={onKeyDown}
      {...props}
    />
  )

  return (
    <tr>
      <td>{field('ticker', { 'aria-label': `Ticker for ${item.label}`, className: 'ticker-editor-ticker', spellCheck: false })}</td>
      <td>{field('label', { 'aria-label': `Label for ${item.ticker}` })}</td>
      <td>{field('group', { 'aria-label': `Group for ${item.ticker}`, list: groupsId })}</td>
      <td>{field('unit', { 'aria-label': `Unit for ${item.ticker}`, placeholder: 'none', className: 'ticker-editor-unit' })}</td>
      <td className="ticker-editor-actions">
        <button type="button" className="btn btn-secondary" onClick={() => onMove(index, -1)} disabled={index === 0} aria-label={`Move ${item.ticker} left`} title="Move earlier on the banner">↑</button>
        <button type="button" className="btn btn-secondary" onClick={() => onMove(index, 1)} disabled={index === count - 1} aria-label={`Move ${item.ticker} right`} title="Move later on the banner">↓</button>
        <button type="button" className="btn btn-danger" onClick={() => onRemove(index)} aria-label={`Remove ${item.ticker}`} title="Remove from the banner">×</button>
      </td>
    </tr>
  )
}

export default function TickerTapeEditor({ onClose }) {
  const pf = useProfileFetch()
  const { showConfirm } = useDialog()
  const groupsId = useId()
  const [items, setItems] = useState(readTapeItems)
  const [error, setError] = useState(null)
  const [adding, setAdding] = useState(false)
  const [draft, setDraft] = useState({ ticker: '', label: '', group: '', unit: '' })

  // Another open editor (banner or Settings) changed the list.
  useEffect(() => {
    const onChange = () => setItems(readTapeItems())
    window.addEventListener(TICKER_TAPE_EVENT, onChange)
    return () => window.removeEventListener(TICKER_TAPE_EVENT, onChange)
  }, [])

  const save = next => {
    setItems(next)
    writeTapeItems(next)
  }

  const groups = [...new Set([...items.map(item => item.group), DEFAULT_TAPE_GROUP])]

  const commitRow = (index, patch) => {
    const result = updateTapeItem(items, index, patch)
    setError(result.error)
    if (result.error) return false
    save(result.items)
    return true
  }

  const add = async event => {
    event.preventDefault()
    const ticker = cleanTicker(draft.ticker)
    const check = addTapeItem(items, { ...draft, ticker: ticker || draft.ticker })
    if (check.error) {
      setError(check.error)
      return
    }
    setAdding(true)
    const found = await tickerHasPrice(pf, ticker)
    setAdding(false)
    if (found === false) {
      setError(`No price found for ${ticker}. ${SPELLING_HINT}`)
      return
    }
    // Re-read in case the list changed while the price check ran.
    const result = addTapeItem(readTapeItems(), { ...draft, ticker })
    setError(result.error)
    if (result.error) return
    save(result.items)
    setDraft({ ticker: '', label: '', group: draft.group, unit: '' })
  }

  const reset = async () => {
    if (!(await showConfirm('Put the banner back to the default list (S&P 500, QQQ, Russell 2000 and commodities)? Your own tickers will be removed.'))) return
    resetTapeItems()
    setItems(readTapeItems())
    setError(null)
  }

  return (
    <div className="ticker-editor">
      <datalist id={groupsId}>
        {groups.map(group => <option key={group} value={group} />)}
      </datalist>

      <p className="ticker-editor-help">
        Edit any field and press Enter. <b>Group</b> puts a heading on the banner wherever it changes.
        <b> Unit</b> is optional: <code>$/oz</code> shows <code>$3,692/oz</code>; leave it blank for stocks and indexes.
      </p>

      {items.length === 0
        ? <p className="ticker-editor-empty">The banner is empty. Add a ticker below or reset to the default list.</p>
        : (
          <div className="ticker-editor-table-wrap">
            <table className="ticker-editor-table">
              <thead>
                <tr><th>Ticker</th><th>Label</th><th>Group</th><th>Unit</th><th aria-label="Order and remove" /></tr>
              </thead>
              <tbody>
                {items.map((item, index) => (
                  <EditorRow
                    key={`${item.ticker}-${index}`}
                    item={item}
                    index={index}
                    count={items.length}
                    groupsId={groupsId}
                    onCommit={commitRow}
                    onMove={(i, delta) => save(moveTapeItem(items, i, delta))}
                    onRemove={i => { setError(null); save(removeTapeItem(items, i)) }}
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}

      <form className="ticker-editor-add" onSubmit={add}>
        <input
          value={draft.ticker}
          onChange={event => setDraft({ ...draft, ticker: event.target.value })}
          placeholder="Ticker (AAPL, ^VIX, GC=F)"
          aria-label="New ticker"
          className="ticker-editor-ticker"
          spellCheck={false}
        />
        <input value={draft.label} onChange={event => setDraft({ ...draft, label: event.target.value })} placeholder="Label (optional)" aria-label="New ticker label" />
        <input value={draft.group} onChange={event => setDraft({ ...draft, group: event.target.value })} placeholder={DEFAULT_TAPE_GROUP} aria-label="New ticker group" list={groupsId} />
        <input value={draft.unit} onChange={event => setDraft({ ...draft, unit: event.target.value })} placeholder="Unit (optional)" aria-label="New ticker unit" className="ticker-editor-unit" />
        <button type="submit" className="btn btn-primary" disabled={adding || !draft.ticker.trim()}>
          {adding ? 'Checking…' : 'Add'}
        </button>
      </form>

      {error && <div className="alert alert-error ticker-editor-error" role="alert">{error}</div>}

      <div className="ticker-editor-footer">
        <button type="button" className="btn btn-secondary" onClick={reset}>Reset to default list</button>
        {onClose && <button type="button" className="btn" onClick={onClose}>Done</button>}
      </div>
    </div>
  )
}

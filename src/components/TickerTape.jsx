import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import TickerTapeEditor from './TickerTapeEditor'
import {
  TICKER_TAPE_EVENT,
  formatTapePrice,
  readTapeItems,
  readTickerTapeShown,
} from '../utils/tickerTapePreference'
import './TickerTape.css'
import { marketPolling } from '../utils/marketPolling'

// Prices refresh every two minutes while the window is visible. The scroll
// keeps running: only the numbers inside it change.
const REFRESH_MS = 2 * 60 * 1000
// Pixels per second the tape moves.
const SCROLL_SPEED = 60

function Change({ value, suffix }) {
  if (value == null) return <span className="ticker-tape-chg flat">—</span>
  const dir = value > 0.005 ? 'up' : value < -0.005 ? 'down' : 'flat'
  const arrow = dir === 'up' ? '↑' : dir === 'down' ? '↓' : '→'
  const sign = value > 0 ? '+' : value < 0 ? '−' : ''
  return (
    <span className={`ticker-tape-chg ${dir}`}>
      {arrow} {sign}{Math.abs(value).toFixed(2)}%{suffix ? <span className="ticker-tape-suffix"> {suffix}</span> : null}
    </span>
  )
}

function TapeRun({ entries, ariaHidden }) {
  return (
    <div className="ticker-tape-run" aria-hidden={ariaHidden || undefined}>
      {entries.map(({ item, quote, heading }) => (
        <span key={item.ticker} className="ticker-tape-entry">
          {heading && <span className="ticker-tape-group">{heading}</span>}
          <span className="ticker-tape-item" title={`${item.label} (${item.ticker}): today's change, then the change over the past year`}>
            <b>{item.label}</b>
            <span className="ticker-tape-price">{formatTapePrice(item, quote.price)}</span>
            <Change value={quote.change_pct} />
            <Change value={quote.change_1y_pct} suffix="1 yr" />
          </span>
        </span>
      ))}
    </div>
  )
}

function TickerTapeBanner() {
  const pf = useProfileFetch()
  const [items, setItems] = useState(readTapeItems)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [editing, setEditing] = useState(false)
  const [duration, setDuration] = useState(60)
  const trackRef = useRef(null)

  // Edits made here or in Settings.
  useEffect(() => {
    const onChange = () => setItems(readTapeItems())
    window.addEventListener(TICKER_TAPE_EVENT, onChange)
    return () => window.removeEventListener(TICKER_TAPE_EVENT, onChange)
  }, [])

  // Prices are fetched again only when the tickers change, not their labels.
  const tickers = items.map(item => item.ticker).join(',')

  const load = useCallback(async () => {
    if (!tickers) return
    try {
      const res = await pf(`/api/ticker-tape?tickers=${encodeURIComponent(tickers)}`)
      const body = await res.json()
      if (!res.ok || body.error) throw new Error(body.error || `Prices unavailable (${res.status})`)
      setData(body)
      setError(null)
    } catch (e) {
      setError(e.message)
    }
  }, [pf, tickers])

  useEffect(() => {
    const first = setTimeout(load, 0)
    const stop = marketPolling(load, REFRESH_MS)
    return () => { clearTimeout(first); stop() }
  }, [load])

  // Group headings go wherever the group changes; tickers without a price are left off.
  const entries = useMemo(() => {
    const out = []
    let lastGroup = null
    for (const item of items) {
      const quote = data?.quotes?.[item.ticker]
      if (!quote) continue
      out.push({ item, quote, heading: item.group !== lastGroup ? item.group : null })
      lastGroup = item.group
    }
    return out
  }, [items, data])

  const missing = items.filter(item => data?.missing?.includes(item.ticker)).map(item => item.ticker)

  // Same speed however long the tape is: the duration follows the width.
  useEffect(() => {
    const width = trackRef.current?.querySelector('.ticker-tape-run')?.scrollWidth
    if (!width) return
    const frame = requestAnimationFrame(() => setDuration(Math.max(30, width / SCROLL_SPEED)))
    return () => cancelAnimationFrame(frame)
  }, [entries])

  let body
  if (!items.length) body = <div className="ticker-tape-message">No tickers on the banner. Click ✎ to add some.</div>
  else if (entries.length) {
    body = (
      <div className="ticker-tape-viewport" role="region" aria-label="Market ticker">
        <div className="ticker-tape-track" ref={trackRef} style={{ animationDuration: `${duration}s` }}>
          <TapeRun entries={entries} />
          <TapeRun entries={entries} ariaHidden />
        </div>
      </div>
    )
  } else if (error) body = <div className="ticker-tape-message">Ticker unavailable: {error}</div>
  else if (data) body = <div className="ticker-tape-message">No prices found for these tickers. Click ✎ to check them.</div>
  else body = <div className="ticker-tape-message" aria-busy="true">Loading market prices…</div>

  return (
    <div className="ticker-tape-wrap">
      <div className="ticker-tape">
        {body}
        <button
          type="button"
          className={`ticker-tape-edit${editing ? ' active' : ''}`}
          onClick={() => setEditing(open => !open)}
          aria-expanded={editing}
          title={missing.length ? `Edit tickers — no price for ${missing.join(', ')}` : 'Add, remove or edit tickers'}
          aria-label="Edit banner tickers"
        >
          ✎{missing.length ? <span className="ticker-tape-edit-flag" aria-hidden="true">!</span> : null}
        </button>
      </div>
      {editing && (
        <div className="card ticker-tape-editor-panel">
          <h3>Banner tickers</h3>
          {missing.length > 0 && (
            <p className="ticker-tape-missing">No price right now for {missing.join(', ')}; {missing.length === 1 ? 'it is' : 'they are'} left off the banner.</p>
          )}
          <TickerTapeEditor onClose={() => setEditing(false)} />
        </div>
      )}
    </div>
  )
}

// Rendered only when turned on in Settings, so a hidden tape costs no requests.
export default function TickerTape() {
  const [shown, setShown] = useState(readTickerTapeShown)

  useEffect(() => {
    const onChange = () => setShown(readTickerTapeShown())
    window.addEventListener(TICKER_TAPE_EVENT, onChange)
    window.addEventListener('storage', onChange)
    return () => {
      window.removeEventListener(TICKER_TAPE_EVENT, onChange)
      window.removeEventListener('storage', onChange)
    }
  }, [])

  return shown ? <TickerTapeBanner /> : null
}

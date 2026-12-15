// The Dashboard's scrolling ticker tape: whether it shows, and which tickers
// it carries. Both are per-computer, like the Dashboard's other display
// choices. It starts off: a hidden tape is not rendered and makes no price
// requests until someone turns it on in Settings.
const TICKER_TAPE_SHOWN_KEY = 'dashboard_ticker_tape_shown_v1'
const TICKER_TAPE_ITEMS_KEY = 'dashboard_ticker_tape_items_v1'
export const TICKER_TAPE_EVENT = 'ticker-tape-preference'

export const MAX_TAPE_ITEMS = 50
export const DEFAULT_TAPE_GROUP = 'My tickers'

// Letters, digits and the punctuation Yahoo symbols use: ^GSPC, GC=F, BRK.B, BTC-USD.
// Mirrors backend/ticker_tape.py.
const TICKER_RE = /^[A-Z0-9^=.\-/]{1,20}$/

// ``scale`` turns the quoted price into the shown one: grain futures quote in
// cents a bushel, shown in dollars.
export const DEFAULT_TAPE_ITEMS = Object.freeze([
  { ticker: '^GSPC', label: 'S&P 500', group: 'Indexes', unit: '', scale: 1 },
  { ticker: 'QQQ', label: 'QQQ', group: 'Indexes', unit: '', scale: 1 },
  { ticker: '^RUT', label: 'Russell 2000', group: 'Indexes', unit: '', scale: 1 },
  { ticker: 'CL=F', label: 'Crude oil', group: 'Commodities', unit: '$/bbl', scale: 1 },
  { ticker: 'NG=F', label: 'Natural gas', group: 'Commodities', unit: '$/MMBtu', scale: 1 },
  { ticker: 'GC=F', label: 'Gold', group: 'Commodities', unit: '$/oz', scale: 1 },
  { ticker: 'SI=F', label: 'Silver', group: 'Commodities', unit: '$/oz', scale: 1 },
  { ticker: 'PL=F', label: 'Platinum', group: 'Commodities', unit: '$/oz', scale: 1 },
  { ticker: 'HG=F', label: 'Copper', group: 'Commodities', unit: '$/lb', scale: 1 },
  { ticker: 'ALI=F', label: 'Aluminum', group: 'Commodities', unit: '$/t', scale: 1 },
  { ticker: 'ZC=F', label: 'Corn', group: 'Commodities', unit: '$/bu', scale: 0.01 },
  { ticker: 'ZW=F', label: 'Wheat', group: 'Commodities', unit: '$/bu', scale: 0.01 },
  { ticker: 'ZS=F', label: 'Soybeans', group: 'Commodities', unit: '$/bu', scale: 0.01 },
  { ticker: 'SB=F', label: 'Sugar', group: 'Commodities', unit: '¢/lb', scale: 1 },
].map(Object.freeze))

export function cleanTicker(value) {
  const ticker = String(value ?? '').trim().toUpperCase()
  return TICKER_RE.test(ticker) ? ticker : ''
}

// A complete item from whatever was stored or typed, or null if the ticker is unusable.
export function normalizeTapeItem(raw) {
  const ticker = cleanTicker(raw?.ticker)
  if (!ticker) return null
  const scale = Number(raw?.scale)
  return {
    ticker,
    label: String(raw?.label ?? '').trim().slice(0, 40) || ticker,
    group: String(raw?.group ?? '').trim().slice(0, 30) || DEFAULT_TAPE_GROUP,
    unit: String(raw?.unit ?? '').trim().slice(0, 12),
    scale: Number.isFinite(scale) && scale > 0 ? scale : 1,
  }
}

export function normalizeTapeItems(list) {
  const out = []
  const seen = new Set()
  for (const raw of Array.isArray(list) ? list : []) {
    const item = normalizeTapeItem(raw)
    if (!item || seen.has(item.ticker)) continue
    seen.add(item.ticker)
    out.push(item)
    if (out.length >= MAX_TAPE_ITEMS) break
  }
  return out
}

export function defaultTapeItems() {
  return DEFAULT_TAPE_ITEMS.map(item => ({ ...item }))
}

// The scale a ticker gets when typed in: the default list's, if it is one of
// those (corn stays in dollars), otherwise none.
function scaleFor(ticker) {
  return DEFAULT_TAPE_ITEMS.find(item => item.ticker === ticker)?.scale ?? 1
}

// ``{ items, error }``: the list with ``raw`` appended, or the reason it can't be.
export function addTapeItem(items, raw) {
  const ticker = cleanTicker(raw?.ticker)
  if (!ticker) return { items, error: 'Enter a ticker such as AAPL, ^GSPC or GC=F.' }
  if (items.some(item => item.ticker === ticker)) return { items, error: `${ticker} is already on the banner.` }
  if (items.length >= MAX_TAPE_ITEMS) return { items, error: `The banner holds up to ${MAX_TAPE_ITEMS} tickers.` }
  const item = normalizeTapeItem({ scale: scaleFor(ticker), ...raw, ticker })
  return { items: [...items, item], error: null }
}

// ``{ items, error }`` with the item at ``index`` changed by ``patch``.
export function updateTapeItem(items, index, patch) {
  const current = items[index]
  if (!current) return { items, error: null }
  const next = { ...current, ...patch }
  if ('ticker' in patch) {
    const ticker = cleanTicker(patch.ticker)
    if (!ticker) return { items, error: 'Enter a ticker such as AAPL, ^GSPC or GC=F.' }
    if (items.some((item, i) => i !== index && item.ticker === ticker)) {
      return { items, error: `${ticker} is already on the banner.` }
    }
    if (ticker !== current.ticker) {
      next.ticker = ticker
      next.scale = scaleFor(ticker)
      // A label that was just the old ticker follows the new one.
      if (current.label === current.ticker && !('label' in patch)) next.label = ticker
    }
  }
  const item = normalizeTapeItem(next)
  return { items: items.map((old, i) => (i === index ? item : old)), error: null }
}

export function removeTapeItem(items, index) {
  return items.filter((_, i) => i !== index)
}

export function moveTapeItem(items, index, delta) {
  const to = index + delta
  if (index < 0 || index >= items.length || to < 0 || to >= items.length) return items
  const next = [...items]
  const [item] = next.splice(index, 1)
  next.splice(to, 0, item)
  return next
}

// "$3,692/oz", "17.76¢/lb", "6,984.58".
export function formatTapePrice(item, price) {
  const value = price == null ? NaN : Number(price) * (item.scale || 1)
  if (!Number.isFinite(value)) return '—'
  const digits = item.unit && value >= 1000 ? 0 : 2
  const n = value.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })
  if (!item.unit) return n
  if (item.unit.startsWith('$')) return `$${n}${item.unit.slice(1)}`
  return `${n}${item.unit}`
}

function notify() {
  // Tell an open Dashboard or Settings page (split screen) to update right away.
  window.dispatchEvent(new CustomEvent(TICKER_TAPE_EVENT))
}

export function readTickerTapeShown() {
  try {
    return window.localStorage.getItem(TICKER_TAPE_SHOWN_KEY) === '1'
  } catch {
    return false
  }
}

export function writeTickerTapeShown(shown) {
  try {
    if (shown) window.localStorage.setItem(TICKER_TAPE_SHOWN_KEY, '1')
    else window.localStorage.removeItem(TICKER_TAPE_SHOWN_KEY)
  } catch {
    // Storage unavailable: the choice simply lasts until the page reloads.
  }
  notify()
}

export function readTapeItems() {
  try {
    const stored = window.localStorage.getItem(TICKER_TAPE_ITEMS_KEY)
    if (stored == null) return defaultTapeItems()
    return normalizeTapeItems(JSON.parse(stored))
  } catch {
    return defaultTapeItems()
  }
}

export function writeTapeItems(items) {
  try {
    window.localStorage.setItem(TICKER_TAPE_ITEMS_KEY, JSON.stringify(normalizeTapeItems(items)))
  } catch {
    // Storage unavailable: the list simply lasts until the page reloads.
  }
  notify()
}

export function resetTapeItems() {
  try {
    window.localStorage.removeItem(TICKER_TAPE_ITEMS_KEY)
  } catch {
    // Nothing stored to clear.
  }
  notify()
}

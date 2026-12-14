import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'
import FullChartModal from '../components/FullChartModal'
import './FinancialNews.css'

// Your Financial News: a dense, keyboard-driven headline terminal.
// Headlines come from /api/financial-news (backend/financial_news.py), which
// merges free RSS newswires with Yahoo's per-ticker feeds for the user's
// holdings and watchlist. The price strip reuses /api/market-snapshot.

const NEWS_REFRESH_MS = 2 * 60 * 1000
const TAPE_REFRESH_MS = 60 * 1000
const TAPE_GROUPS = ['indexes', 'volatility_rates', 'commodities']

const TABS = [
  { id: 'all', key: '1', label: 'ALL NEWS' },
  { id: 'mine', key: '2', label: 'MY HOLDINGS' },
  { id: 'watch', key: '3', label: 'WATCHLIST' },
  { id: 'markets', key: '4', label: 'MARKETS' },
  { id: 'economy', key: '5', label: 'ECONOMY' },
  { id: 'policy', key: '6', label: 'FED & SEC' },
]

const TAB_COMMANDS = {
  ALL: 'all', TOP: 'all', MY: 'mine', HOLD: 'mine', WL: 'watch', WATCH: 'watch',
  MKT: 'markets', MARKETS: 'markets', ECON: 'economy', ECO: 'economy', POL: 'policy', POLICY: 'policy',
}

const isTickerish = s => /^[A-Z^][A-Z0-9.\-=]{0,9}$/.test(s)

function inTab(item, tab, holdings, watch) {
  switch (tab) {
    case 'mine': return item.tickers.some(t => holdings.has(t))
    case 'watch': return item.tickers.some(t => watch.has(t))
    case 'markets': return item.topic === 'markets' || item.topic === 'company'
    case 'economy': return item.topic === 'economy'
    case 'policy': return item.topic === 'policy'
    default: return true
  }
}

function sameDay(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate()
}

function stamp(ts, now) {
  const d = new Date(ts * 1000)
  if (sameDay(d, now)) return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: false })
  return d.toLocaleDateString([], { month: 'short', day: '2-digit' }).toUpperCase()
}

function ago(ts, now) {
  const mins = Math.max(0, Math.round((now.getTime() / 1000 - ts) / 60))
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hrs = Math.round(mins / 60)
  if (hrs < 24) return `${hrs} hr ago`
  return `${Math.round(hrs / 24)} d ago`
}

const tone = v => (v == null || v === 0 ? 'fn-flat' : v > 0 ? 'fn-up' : 'fn-down')

function fmtTapePrice(item) {
  if (item.price == null) return '--'
  if (item.kind === 'yield') return `${item.price.toFixed(3)}%`
  return item.price.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function fmtTapeChange(item) {
  if (item.kind === 'yield') {
    if (item.change_bp == null) return '--'
    return `${item.change_bp > 0 ? '+' : ''}${item.change_bp.toFixed(1)}bp`
  }
  if (item.change_pct == null) return '--'
  return `${item.change_pct > 0 ? '+' : ''}${item.change_pct.toFixed(2)}%`
}

function Clock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000)
    return () => clearInterval(t)
  }, [])
  const et = now.toLocaleTimeString('en-US', { timeZone: 'America/New_York', hour12: false })
  const local = now.toLocaleTimeString([], { hour12: false })
  return (
    <span className="fn-clock" title="Your local time, and New York time (when the US market opens and closes)">
      {local} <span className="fn-dim">LOCAL</span> · {et} <span className="fn-dim">NY</span>
    </span>
  )
}

function Tape({ snapshot, onChart }) {
  const items = (snapshot?.groups || [])
    .filter(g => TAPE_GROUPS.includes(g.key))
    .flatMap(g => g.items)
  if (!items.length) return <div className="fn-tape fn-dim">Loading market prices…</div>
  return (
    <div className="fn-tape" role="list" aria-label="Market prices">
      {items.map(item => (
        <button key={item.symbol} type="button" role="listitem" className="fn-tape-item" onClick={() => onChart(item.symbol)}
          title={`${item.name} (${item.symbol}): open its chart`}>
          <span className="fn-tape-name">{item.name.replace(/\s*\(.*\)$/, '')}</span>
          <span className="fn-tape-price">{fmtTapePrice(item)}</span>
          <span className={tone(item.kind === 'yield' ? item.change_bp : item.change_pct)}>{fmtTapeChange(item)}</span>
        </button>
      ))}
    </div>
  )
}

function TickerChip({ sym, holdings, watch, onPick }) {
  const cls = holdings.has(sym) ? 'fn-chip fn-chip-own' : watch.has(sym) ? 'fn-chip fn-chip-watch' : 'fn-chip'
  const what = holdings.has(sym) ? 'You hold this' : watch.has(sym) ? 'On your watchlist' : 'Ticker'
  return (
    <button type="button" className={cls} title={`${what}: show only ${sym} news`}
      onClick={e => { e.stopPropagation(); onPick(sym) }}>{sym}</button>
  )
}

function Help({ onClose }) {
  return (
    <section className="fn-panel fn-help" aria-label="Commands and keys">
      <header className="fn-panel-head"><span>COMMANDS &amp; KEYS</span><button type="button" className="fn-link" onClick={onClose}>CLOSE</button></header>
      <div className="fn-help-grid">
        <div>
          <div className="fn-help-title">Type in the command line, then press Enter</div>
          <dl>
            <dt>SCHD</dt><dd>News for one ticker (same as <b>SCHD N</b>)</dd>
            <dt>SCHD GP</dt><dd>Open the ticker&apos;s price chart</dd>
            <dt>MY · WL</dt><dd>Your holdings · your watchlist</dd>
            <dt>MKT · ECON · POL</dt><dd>Markets · economy · Fed &amp; SEC</dd>
            <dt>ALL</dt><dd>Every headline, and clear the ticker</dd>
            <dt>R</dt><dd>Refresh now</dd>
            <dt>HELP</dt><dd>Show or hide this panel</dd>
          </dl>
        </div>
        <div>
          <div className="fn-help-title">Keys, when you are not typing</div>
          <dl>
            <dt>J / ↓ · K / ↑</dt><dd>Next · previous headline</dd>
            <dt>Enter · O</dt><dd>Open the article in your browser</dd>
            <dt>G</dt><dd>Chart the story&apos;s first ticker</dd>
            <dt>1 – 6</dt><dd>Switch tabs</dd>
            <dt>/</dt><dd>Filter headlines by words</dd>
            <dt>:</dt><dd>Go to the command line</dd>
            <dt>Esc</dt><dd>Clear the ticker and the filter</dd>
          </dl>
        </div>
      </div>
      <p className="fn-dim">A command word such as MY wins over a ticker with the same letters; type <b>MY N</b> for that ticker&apos;s news.</p>
    </section>
  )
}

export default function FinancialNews() {
  const pf = useProfileFetch()
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [snapshot, setSnapshot] = useState(null)
  const [tab, setTab] = useState('all')
  const [ticker, setTicker] = useState(null)
  const [query, setQuery] = useState('')
  const [command, setCommand] = useState('')
  const [message, setMessage] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [chart, setChart] = useState(null)
  const [help, setHelp] = useState(false)
  const [now, setNow] = useState(() => new Date())
  const [freshIds, setFreshIds] = useState(() => new Set())
  const knownIds = useRef(null)
  const rowRefs = useRef(new Map())
  const commandRef = useRef(null)
  const filterRef = useRef(null)
  const rootRef = useRef(null)

  const load = useCallback(async (force = false) => {
    setLoading(true)
    try {
      const params = new URLSearchParams()
      if (ticker) params.set('ticker', ticker)
      if (force) params.set('force', '1')
      const qs = params.toString()
      const res = await pf(`/api/financial-news${qs ? `?${qs}` : ''}`)
      const body = await res.json()
      if (!res.ok || body.error) throw new Error(body.error || `Unable to load news (${res.status})`)
      const ids = body.items.map(i => i.id)
      if (knownIds.current) {
        const seen = knownIds.current
        setFreshIds(new Set(ids.filter(id => !seen.has(id))))
      }
      knownIds.current = new Set([...(knownIds.current || []), ...ids])
      setData(body)
      setError(null)
      setNow(new Date())
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [pf, ticker])

  const loadTape = useCallback(async () => {
    try {
      const res = await pf('/api/market-snapshot')
      const body = await res.json()
      if (res.ok && !body.error) setSnapshot(body)
    } catch {
      // The tape is a convenience; the headlines still work without it.
    }
  }, [pf])

  useEffect(() => { load() }, [load])
  useEffect(() => { loadTape() }, [loadTape])

  useEffect(() => {
    const t = setInterval(() => { if (!document.hidden) load() }, NEWS_REFRESH_MS)
    return () => clearInterval(t)
  }, [load])
  useEffect(() => {
    const t = setInterval(() => { if (!document.hidden) loadTape() }, TAPE_REFRESH_MS)
    return () => clearInterval(t)
  }, [loadTape])
  // Keeps "12 min ago" and today/yesterday stamps current between refreshes.
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30 * 1000)
    return () => clearInterval(t)
  }, [])

  const holdings = useMemo(() => new Set(data?.holdings || []), [data])
  const watch = useMemo(() => new Set(data?.watchlist || []), [data])
  const items = useMemo(() => data?.items || [], [data])

  const counts = useMemo(() => Object.fromEntries(TABS.map(t => [t.id, items.filter(i => inTab(i, t.id, holdings, watch)).length])), [items, holdings, watch])

  const visible = useMemo(() => {
    const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
    return items.filter(item => {
      if (ticker ? !item.tickers.includes(ticker) : !inTab(item, tab, holdings, watch)) return false
      if (!words.length) return true
      const hay = `${item.title} ${item.summary} ${item.source_name} ${item.tickers.join(' ')}`.toLowerCase()
      return words.every(w => hay.includes(w))
    })
  }, [items, ticker, tab, holdings, watch, query])

  const selected = visible.find(i => i.id === selectedId) || visible[0] || null
  const selectedIndex = selected ? visible.indexOf(selected) : -1

  const mentioned = useMemo(() => {
    const tally = new Map()
    items.forEach(item => item.tickers.forEach(sym => {
      if (holdings.has(sym) || watch.has(sym)) tally.set(sym, (tally.get(sym) || 0) + 1)
    }))
    return [...tally.entries()].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 12)
  }, [items, holdings, watch])

  const select = useCallback((item, scroll = false) => {
    if (!item) return
    setSelectedId(item.id)
    if (scroll) rowRefs.current.get(item.id)?.scrollIntoView({ block: 'nearest' })
  }, [])

  const pickTicker = useCallback(sym => {
    setTicker(sym)
    setQuery('')
    setMessage(null)
  }, [])

  const clearTicker = useCallback(() => {
    setTicker(null)
    setQuery('')
  }, [])

  const runCommand = useCallback(raw => {
    const parts = raw.trim().toUpperCase().split(/\s+/).filter(Boolean)
    if (!parts.length) return
    setMessage(null)
    if (parts[0] === 'HELP' || parts[0] === '?') { setHelp(h => !h); return }
    if (parts.length === 1 && (parts[0] === 'R' || parts[0] === 'REFRESH')) { load(true); loadTape(); return }
    if (parts.length === 1 && TAB_COMMANDS[parts[0]]) { setTab(TAB_COMMANDS[parts[0]]); clearTicker(); return }
    const [sym, fn = 'N'] = parts
    if (parts.length > 2 || !isTickerish(sym)) { setMessage(`Unknown command “${raw.trim()}”. Type HELP for the list.`); return }
    if (fn === 'GP' || fn === 'CHART') { setChart(sym); return }
    if (fn === 'N' || fn === 'NEWS') { pickTicker(sym); return }
    setMessage(`Unknown function “${fn}”. Use N for news or GP for a chart.`)
  }, [load, loadTape, clearTicker, pickTicker])

  // Keyboard shortcuts while the page has focus and no field is being typed in.
  useEffect(() => {
    const onKey = e => {
      if (chart || e.ctrlKey || e.metaKey || e.altKey) return
      const el = e.target
      const typing = el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable)
      if (typing) {
        if (e.key === 'Escape') el.blur()
        return
      }
      // Only when this page has focus (or nothing does), so a Split View neighbour keeps its keys.
      if (!rootRef.current || (el !== document.body && !rootRef.current.contains(el))) return
      const k = e.key
      if (k === 'Enter' && (el.tagName === 'BUTTON' || el.tagName === 'A')) return
      if (k === 'j' || k === 'ArrowDown') { e.preventDefault(); select(visible[Math.min(visible.length - 1, selectedIndex + 1)], true) }
      else if (k === 'k' || k === 'ArrowUp') { e.preventDefault(); select(visible[Math.max(0, selectedIndex - 1)], true) }
      else if ((k === 'Enter' || k === 'o') && selected) { window.open(selected.link, '_blank', 'noopener,noreferrer') }
      else if (k === 'g' && selected?.tickers.length) { setChart(selected.tickers[0]) }
      else if (k === '/') { e.preventDefault(); filterRef.current?.focus() }
      else if (k === ':') { e.preventDefault(); commandRef.current?.focus() }
      else if (k === 'Escape') { clearTicker(); setMessage(null) }
      else {
        const t = TABS.find(x => x.key === k)
        if (t) { setTab(t.id); setTicker(null) }
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [chart, visible, selectedIndex, selected, select, clearTicker])

  const okSources = (data?.sources || []).filter(s => s.ok).length
  const totalSources = (data?.sources || []).length

  return (
    <div className="page fn-page" ref={rootRef}>
      <div className="fn-terminal">
        <div className="fn-topbar">
          <span className="fn-brand">YOUR FINANCIAL NEWS</span>
          <span className="fn-dim fn-topbar-links">
            <NavLink to="/" className="fn-link">← DASHBOARD</NavLink>
            <NavLink to="/market-snapshot" className="fn-link">MARKET SNAPSHOT →</NavLink>
          </span>
          <span className="fn-grow" />
          {snapshot?.market_state && (
            <span className={snapshot.market_open ? 'fn-state fn-state-open' : 'fn-state'}>
              {snapshot.market_open ? '● MARKET OPEN' : `○ ${String(snapshot.market_state).replace('POSTPOST', 'POST').replace('PREPRE', 'PRE')}`}
            </span>
          )}
          <Clock />
          <button type="button" className="fn-btn" onClick={() => { load(true); loadTape() }} disabled={loading} title="Fetch the latest headlines now (R)">
            {loading ? 'UPDATING…' : 'REFRESH'}
          </button>
        </div>

        <Tape snapshot={snapshot} onChart={setChart} />

        <form className="fn-command" onSubmit={e => { e.preventDefault(); runCommand(command); setCommand('') }}>
          <label htmlFor="fn-command-input" className="fn-prompt">&gt;</label>
          <input id="fn-command-input" ref={commandRef} value={command} onChange={e => setCommand(e.target.value)}
            placeholder="Type a ticker for its news (SCHD), SCHD GP for a chart, MY, WL, ECON, or HELP"
            autoComplete="off" spellCheck={false} aria-label="Command line" />
          <button type="submit" className="fn-btn fn-btn-go">GO</button>
        </form>
        {message && <div className="fn-message" role="status">{message}</div>}

        <div className="fn-tabs" role="tablist" aria-label="Headline groups">
          {TABS.map(t => (
            <button key={t.id} type="button" role="tab" aria-selected={!ticker && tab === t.id}
              className={!ticker && tab === t.id ? 'fn-tab fn-tab-on' : 'fn-tab'}
              onClick={() => { setTab(t.id); setTicker(null) }} title={`Press ${t.key}`}>
              <span className="fn-tab-key">{t.key}</span>{t.label}<span className="fn-tab-count">{counts[t.id] ?? 0}</span>
            </button>
          ))}
          {ticker && (
            <span className="fn-tab fn-tab-on fn-tab-ticker">
              {ticker} NEWS <button type="button" className="fn-link" onClick={clearTicker} title="Show all headlines again (Esc)">✕</button>
            </span>
          )}
          <span className="fn-grow" />
          <button type="button" className="fn-link" onClick={() => setHelp(h => !h)}>{help ? 'HIDE HELP' : 'HELP'}</button>
        </div>

        {help && <Help onClose={() => setHelp(false)} />}
        {error && <div className="fn-error" role="alert">{error}</div>}

        <div className="fn-body">
          <section className="fn-panel fn-headlines" aria-label="Headlines">
            <header className="fn-panel-head">
              <span>{ticker ? `${ticker} HEADLINES` : TABS.find(t => t.id === tab)?.label}</span>
              <input ref={filterRef} className="fn-filter" value={query} onChange={e => setQuery(e.target.value)}
                placeholder="Filter (/)" aria-label="Filter headlines by words" spellCheck={false} />
              <span className="fn-dim">{visible.length}</span>
            </header>
            {!data && !error && <div className="fn-empty">Loading headlines…</div>}
            {data && !visible.length && (
              <div className="fn-empty">
                {ticker
                  ? `No recent headlines name ${ticker}. Yahoo has no feed for some funds; try the fund's sponsor or check the ticker.`
                  : query ? 'No headlines match the filter.' : 'No headlines in this group right now.'}
              </div>
            )}
            <ol className="fn-rows">
              {visible.map(item => {
                const own = item.tickers.some(t => holdings.has(t))
                const cls = ['fn-row', item.id === selected?.id && 'fn-row-on', own && 'fn-row-own', freshIds.has(item.id) && 'fn-row-new'].filter(Boolean).join(' ')
                return (
                  <li key={item.id} ref={el => { if (el) rowRefs.current.set(item.id, el); else rowRefs.current.delete(item.id) }}
                    className={cls} onClick={() => select(item)} onDoubleClick={() => window.open(item.link, '_blank', 'noopener,noreferrer')}
                    title="Click to preview · double-click to open the article">
                    <span className="fn-time">{stamp(item.ts, now)}</span>
                    <span className={`fn-src fn-src-${item.source.toLowerCase()}`}>{item.source}</span>
                    <span className="fn-mark" aria-label={own ? 'Names one of your holdings' : undefined}>{own ? '★' : ''}</span>
                    <span className="fn-title">{item.title}</span>
                    <span className="fn-tickers">
                      {item.tickers.slice(0, 3).map(sym => <TickerChip key={sym} sym={sym} holdings={holdings} watch={watch} onPick={pickTicker} />)}
                    </span>
                  </li>
                )
              })}
            </ol>
          </section>

          <div className="fn-side">
            <section className="fn-panel fn-story" aria-label="Selected story">
              <header className="fn-panel-head"><span>STORY</span>{selected && <span className="fn-dim">{selectedIndex + 1} / {visible.length}</span>}</header>
              {selected ? (
                <div className="fn-story-body">
                  <div className="fn-story-meta">
                    <span className={`fn-src fn-src-${selected.source.toLowerCase()}`}>{selected.source}</span> {selected.source_name}
                    <span className="fn-dim"> · {new Date(selected.ts * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })} · {ago(selected.ts, now)}</span>
                  </div>
                  <h2 className="fn-story-title">{selected.title}</h2>
                  {selected.summary ? <p className="fn-story-summary">{selected.summary}</p> : <p className="fn-dim">This feed sends no summary; open the article to read it.</p>}
                  {selected.tickers.length > 0 && (
                    <div className="fn-story-tickers">
                      {selected.tickers.map(sym => <TickerChip key={sym} sym={sym} holdings={holdings} watch={watch} onPick={pickTicker} />)}
                    </div>
                  )}
                  <div className="fn-story-actions">
                    <a className="fn-btn" href={selected.link} target="_blank" rel="noopener noreferrer">OPEN ARTICLE ↗</a>
                    {selected.tickers[0] && <button type="button" className="fn-btn" onClick={() => setChart(selected.tickers[0])}>CHART {selected.tickers[0]}</button>}
                  </div>
                </div>
              ) : <div className="fn-empty">Pick a headline to preview it here.</div>}
            </section>

            <section className="fn-panel" aria-label="Your tickers in the news">
              <header className="fn-panel-head"><span>YOUR TICKERS IN THE NEWS</span></header>
              {mentioned.length ? (
                <ol className="fn-mentions">
                  {mentioned.map(([sym, n]) => (
                    <li key={sym}>
                      <TickerChip sym={sym} holdings={holdings} watch={watch} onPick={pickTicker} />
                      <span className="fn-bar"><span style={{ width: `${(n / mentioned[0][1]) * 100}%` }} /></span>
                      <span className="fn-dim">{n}</span>
                    </li>
                  ))}
                </ol>
              ) : <div className="fn-empty">{data ? 'None of your holdings or watchlist tickers are in the headlines right now.' : '…'}</div>}
              <div className="fn-legend"><span className="fn-chip fn-chip-own">HELD</span> you own it · <span className="fn-chip fn-chip-watch">WATCH</span> on your watchlist</div>
            </section>

            <section className="fn-panel" aria-label="News sources">
              <header className="fn-panel-head"><span>SOURCES</span><span className="fn-dim">{okSources}/{totalSources} OK</span></header>
              <ul className="fn-sources">
                {(data?.sources || []).map(s => (
                  <li key={s.id} title={s.error || s.detail || ''}>
                    <span className={s.ok ? 'fn-up' : s.stale ? 'fn-warn' : 'fn-down'}>{s.ok ? '●' : s.stale ? '◐' : '○'}</span>
                    <span className={`fn-src fn-src-${s.code.toLowerCase()}`}>{s.code}</span>
                    <span className="fn-grow">{s.name}</span>
                    <span className="fn-dim">{s.ok || s.stale ? s.count : 'no answer'}</span>
                  </li>
                ))}
              </ul>
              <p className="fn-footnote">
                Headlines link to each publisher&apos;s own site; summaries are the feed&apos;s own. Your 25 largest holdings and first 15
                watchlist tickers each get a Yahoo Finance feed. New headlines flash when they arrive; the page checks every 2 minutes.
                {data?.generated_at && ` Updated ${ago(Date.parse(data.generated_at) / 1000, now)}.`} Not financial advice.
              </p>
            </section>
          </div>
        </div>
      </div>
      {chart && <FullChartModal ticker={chart} onClose={() => setChart(null)} />}
    </div>
  )
}

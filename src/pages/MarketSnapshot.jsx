import { useCallback, useEffect, useState } from 'react'
import { marketPolling } from '../utils/marketPolling'
import { NavLink } from 'react-router-dom'
import { useProfileFetch } from '../context/ProfileContext'
import FullChartModal from '../components/FullChartModal'

// Market Snapshot: today's market at a glance, opened from the Dashboard.
// Everything comes from /api/market-snapshot (backend/market_snapshot.py).

const OPEN_REFRESH_MS = 60 * 1000
// Index futures, metals, oil and crypto keep trading after the stock market
// closes, so keep a short refresh then too.
const CLOSED_REFRESH_MS = 2 * 60 * 1000
const STATE_LABEL = {
  REGULAR: 'Market open', PRE: 'Pre-market', PREPRE: 'Pre-market', POST: 'After hours', POSTPOST: 'After hours', CLOSED: 'Market closed',
}

const card = { background: 'var(--p-0e1525, #0e1525)', border: '1px solid var(--grid-line)', borderRadius: 8, padding: '0.85rem 1rem', marginBottom: '1rem' }
const label = { fontSize: '0.72rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)' }
const toneOf = v => (v == null || v === 0 ? 'var(--text-dim)' : v > 0 ? 'var(--pos)' : 'var(--neg)')
const signed = (v, text) => (v == null ? '--' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${text(Math.abs(v))}`)

// Prices: big index levels without decimals clutter, small prices with more.
function fmtPrice(v, kind) {
  if (v == null) return '--'
  if (kind === 'yield') return `${v.toFixed(3)}%`
  const digits = v >= 1000 ? 2 : v >= 10 ? 2 : 3
  return v.toLocaleString(undefined, { minimumFractionDigits: digits, maximumFractionDigits: digits })
}
const fmtPct = v => signed(v, a => `${a.toFixed(2)}%`)

function changeText(item) {
  if (item.kind === 'yield') return `${signed(item.change_bp, a => `${a.toFixed(1)} bp`)} · from ${fmtPrice(item.previous_close, 'yield')}`
  return `${signed(item.change, a => fmtPrice(a, item.kind))} (${fmtPct(item.change_pct)})`
}

// Today's line with the previous close dashed across it; hover for a point.
function Sparkline({ item }) {
  const [hover, setHover] = useState(null)
  const pts = item.spark || []
  if (pts.length < 2) return <div style={{ height: 46, fontSize: '0.7rem', color: 'var(--text-dim-2)', display: 'flex', alignItems: 'center' }}>No intraday prices yet</div>
  const vals = pts.map(p => p[1]).concat(item.previous_close != null ? [item.previous_close] : [])
  const lo = Math.min(...vals), hi = Math.max(...vals)
  const span = hi - lo || 1
  const W = 200, H = 46
  const x = i => (i / (pts.length - 1)) * W
  const y = v => H - 3 - ((v - lo) / span) * (H - 6)
  const line = pts.map((p, i) => `${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join(' ')
  const color = toneOf(item.change)
  const onMove = e => {
    const box = e.currentTarget.getBoundingClientRect()
    const i = Math.round(((e.clientX - box.left) / box.width) * (pts.length - 1))
    setHover(Math.max(0, Math.min(pts.length - 1, i)))
  }
  return (
    <div style={{ position: 'relative' }}>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" width="100%" height={H} onMouseMove={onMove} onMouseLeave={() => setHover(null)}
        role="img" aria-label={`${item.name} price through today, with the previous close dashed`} style={{ display: 'block' }}>
        {item.previous_close != null && <line x1={0} x2={W} y1={y(item.previous_close)} y2={y(item.previous_close)} stroke="var(--text-dim-2)" strokeDasharray="3 3" strokeWidth={1} vectorEffect="non-scaling-stroke" />}
        <polyline points={line} fill="none" stroke={color} strokeWidth={1.8} vectorEffect="non-scaling-stroke" />
        {hover != null && <line x1={x(hover)} x2={x(hover)} y1={0} y2={H} stroke="rgba(255,255,255,0.45)" strokeWidth={1} vectorEffect="non-scaling-stroke" />}
      </svg>
      {hover != null && (
        <div style={{ position: 'absolute', top: -2, right: 0, fontSize: '0.68rem', background: 'rgba(14,21,37,0.9)', padding: '0 4px', borderRadius: 3, color: 'var(--text)' }}>
          {pts[hover][0]} ET · {fmtPrice(pts[hover][1], item.kind)}
        </div>
      )}
    </div>
  )
}

// Where the price sits in today's low-to-high range.
function DayRange({ item }) {
  const { low, high, price } = item
  if (low == null || high == null || price == null || high <= low) return null
  const pos = Math.max(0, Math.min(1, (price - low) / (high - low)))
  return (
    <div title="Today's range: low on the left, high on the right; the dot is the current price" style={{ marginTop: 4 }}>
      <div style={{ position: 'relative', height: 4, background: 'var(--grid-line)', borderRadius: 2 }}>
        <span style={{ position: 'absolute', left: `calc(${pos * 100}% - 4px)`, top: -2, width: 8, height: 8, borderRadius: '50%', background: toneOf(item.change) }} />
      </div>
      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.64rem', color: 'var(--text-dim-2)', marginTop: 3 }}>
        <span>Low {fmtPrice(low, item.kind)}</span><span>Day range</span><span>High {fmtPrice(high, item.kind)}</span>
      </div>
    </div>
  )
}

function Tile({ item, onOpen }) {
  const tone = toneOf(item.change)
  return (
    <button type="button" onClick={() => onOpen(item.symbol)} title={`${item.name} (${item.symbol}): open its full chart`}
      style={{ textAlign: 'left', background: 'var(--surface)', border: '1px solid var(--grid-line)', borderLeft: `3px solid ${tone}`,
        borderRadius: 6, padding: '0.6rem 0.7rem', cursor: 'pointer', color: 'var(--text)', font: 'inherit', minWidth: 0 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 6, alignItems: 'baseline' }}>
        <strong style={{ fontSize: '0.85rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{item.name}</strong>
        <span style={{ fontSize: '0.68rem', color: 'var(--text-dim-2)' }}>{item.symbol}</span>
      </div>
      <div style={{ fontSize: '1.2rem', fontWeight: 800, marginTop: 2 }}>{fmtPrice(item.price, item.kind)}</div>
      <div style={{ fontSize: '0.8rem', fontWeight: 700, color: tone, marginBottom: 4 }}>{changeText(item)}</div>
      <Sparkline item={item} />
      <DayRange item={item} />
    </button>
  )
}

function Group({ group, onOpen, min = 210 }) {
  return (
    <section style={card}>
      <div style={{ ...label, marginBottom: 8 }}>{group.label}</div>
      <div style={{ display: 'grid', gridTemplateColumns: `repeat(auto-fill, minmax(${min}px, 1fr))`, gap: 8 }}>
        {group.items.map(item => <Tile key={item.symbol} item={item} onOpen={onOpen} />)}
      </div>
    </section>
  )
}

// Sectors ranked by today's change, as bars either side of zero.
function SectorRanking({ ranking, onOpen }) {
  if (!ranking?.length) return null
  const max = Math.max(...ranking.map(r => Math.abs(r.change_pct)), 0.5)
  return (
    <section style={card}>
      <div style={{ ...label, marginBottom: 2 }}>Sectors ranked by today&apos;s change</div>
      <div style={{ fontSize: '0.72rem', color: 'var(--text-dim-2)', marginBottom: 8 }}>Bars run right for gains and left for losses, from the center line at 0%.</div>
      {ranking.map(r => (
        <div key={r.symbol} style={{ display: 'grid', gridTemplateColumns: '170px 1fr 70px', alignItems: 'center', gap: 8, marginBottom: 4 }}>
          <button type="button" className="chart-link" onClick={() => onOpen(r.symbol)} title={`Open the ${r.symbol} chart`} style={{ textAlign: 'left', fontSize: '0.8rem' }}>
            {r.name} <span style={{ color: 'var(--text-dim-2)' }}>{r.symbol}</span>
          </button>
          <div style={{ position: 'relative', height: 12 }}>
            <div style={{ position: 'absolute', left: '50%', top: -2, bottom: -2, borderLeft: '1px solid var(--text-dim-2)' }} />
            <div style={{ position: 'absolute', top: 1, height: 10, borderRadius: 2, background: toneOf(r.change_pct),
              left: r.change_pct >= 0 ? '50%' : `${50 - (Math.abs(r.change_pct) / max) * 50}%`, width: `${(Math.abs(r.change_pct) / max) * 50}%` }} />
          </div>
          <span style={{ textAlign: 'right', fontSize: '0.8rem', fontWeight: 700, color: toneOf(r.change_pct) }}>{fmtPct(r.change_pct)}</span>
        </div>
      ))}
    </section>
  )
}

function Headline({ data }) {
  const s = data.summary || {}
  const bits = []
  if (s.sp500_pct != null) bits.push(<span key="sp">S&amp;P 500 <strong style={{ color: toneOf(s.sp500_pct) }}>{fmtPct(s.sp500_pct)}</strong></span>)
  if (s.sectors_total) bits.push(<span key="sec"><strong>{s.sectors_up} of {s.sectors_total}</strong> sectors up</span>)
  if (s.best) bits.push(<span key="best">best {s.best.name} <strong style={{ color: toneOf(s.best.change_pct) }}>{fmtPct(s.best.change_pct)}</strong></span>)
  if (s.worst) bits.push(<span key="worst">worst {s.worst.name} <strong style={{ color: toneOf(s.worst.change_pct) }}>{fmtPct(s.worst.change_pct)}</strong></span>)
  if (s.vix != null) bits.push(<span key="vix">VIX <strong>{s.vix.toFixed(2)}</strong> (<span style={{ color: toneOf(s.vix_pct) }}>{fmtPct(s.vix_pct)}</span>)</span>)
  return (
    <div style={{ ...card, display: 'flex', flexWrap: 'wrap', gap: '6px 18px', fontSize: '0.95rem' }}>
      <span style={label}>Today</span>
      {bits.map((b, i) => <span key={i}>{b}</span>)}
    </div>
  )
}

export default function MarketSnapshot() {
  const pf = useProfileFetch()
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const [updated, setUpdated] = useState(null)
  const [chart, setChart] = useState(null)

  const load = useCallback(async (force = false) => {
    setLoading(true)
    try {
      const res = await pf(`/api/market-snapshot${force ? '?force=1' : ''}`)
      const body = await res.json()
      if (!res.ok || body.error) throw new Error(body.error || `Unable to load market prices (${res.status})`)
      setData(body)
      setError(null)
      setUpdated(new Date())
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [pf])

  useEffect(() => { load() }, [load])

  // Respect the provider's holiday and early-close state as well as the local clock.
  useEffect(() => {
    const every = data?.market_open ? OPEN_REFRESH_MS : CLOSED_REFRESH_MS
    // No longer wait outside regular hours: load on every tick (paused while the tab is hidden).
    return marketPolling(load, every, 0)
  }, [data?.market_open, load])

  const groups = data?.groups || []
  const byKey = Object.fromEntries(groups.map(g => [g.key, g]))
  const state = STATE_LABEL[data?.market_state] || (data?.market_state ? data.market_state : null)

  return (
    <div className="page">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, marginBottom: '0.75rem', flexWrap: 'wrap' }}>
        <div>
          <div style={{ fontSize: '0.8rem', display: 'flex', gap: 14 }}><NavLink to="/">← Dashboard</NavLink><NavLink to="/financial-news">Today&apos;s headlines →</NavLink><NavLink to="/macro-history">Macro History →</NavLink><NavLink to="/commodities">Commodities →</NavLink></div>
          <h1 style={{ margin: '0.2rem 0 0' }}>Market Snapshot</h1>
          <p style={{ color: 'var(--text-dim)', fontSize: '0.85rem', margin: '0.25rem 0 0' }}>
            Today&apos;s market at a glance: each tile shows the latest price, the change since yesterday&apos;s close, today&apos;s price line and the day&apos;s range. Click a tile for its full chart.
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          {state && <span style={{ fontSize: '0.78rem', fontWeight: 700, padding: '3px 9px', borderRadius: 12,
            background: data?.market_open ? 'rgba(76,175,80,0.18)' : 'rgba(128,128,128,0.2)', color: data?.market_open ? 'var(--pos)' : 'var(--text-dim)' }}>{state}</span>}
          {data?.as_of && <span style={{ fontSize: '0.78rem', color: 'var(--text-dim)' }}>S&amp;P 500 price as of {data.as_of.slice(11)} ET</span>}
          <button type="button" className="btn" onClick={() => load(true)} disabled={loading}>{loading ? 'Refreshing…' : 'Refresh'}</button>
        </div>
      </div>

      {error && <div className="alert alert-error" role="alert">{error}</div>}
      {data?.stale && <div className="alert alert-warning">Yahoo is rate-limiting requests, so some prices are from the last successful update.</div>}
      {!data && !error && <div style={{ padding: '2rem', textAlign: 'center' }}><span className="spinner" /> Loading today&apos;s market…</div>}

      {data && <>
        <Headline data={data} />
        {byKey.indexes && <Group group={byKey.indexes} onOpen={setChart} />}
        {byKey.index_futures && <Group group={byKey.index_futures} onOpen={setChart} />}
        {byKey.global && <Group group={byKey.global} onOpen={setChart} min={190} />}
        {byKey.volatility_rates && <Group group={byKey.volatility_rates} onOpen={setChart} min={190} />}
        {byKey.bonds_credit && <Group group={byKey.bonds_credit} onOpen={setChart} min={190} />}
        {byKey.commodities && <Group group={byKey.commodities} onOpen={setChart} min={190} />}
        {byKey.sectors && <Group group={byKey.sectors} onOpen={setChart} min={190} />}
        <SectorRanking ranking={data.sector_ranking} onOpen={setChart} />
        <p style={{ fontSize: '0.75rem', color: 'var(--text-dim-2)', lineHeight: 1.5 }}>
          <strong>Reading the tiles:</strong> the change compares the latest price with yesterday&apos;s close; green is up, red is down. The dashed line on
          each chart is yesterday&apos;s close, so the line above it means higher than yesterday. The day range bar runs from today&apos;s low to its high, and the dot
          is the latest price. The index futures are the front-month E-mini contracts for the S&amp;P 500, Nasdaq 100 and Russell 2000; they trade nearly
          around the clock, so before 9:30 ET and after 4:00 ET they show where the market is leaning. A futures price sits a little above or below its
          index because of interest and dividends until expiry, so compare the change, not the level. The global markets are each country&apos;s main
          index in its own currency, with times shown in ET: Tokyo and Hong Kong trade overnight and close before New York opens, and Europe
          overlaps the US morning, so they show how the rest of the world set the tone. The VIX measures expected volatility and usually rises when
          stocks fall. The 13-week, 5-year, 10-year and 30-year Treasury yields are rates in percent, so their changes are shown in basis points
          (0.01 percentage point each); reading them short to long shows the shape of the yield curve. The bond funds move opposite to yields: TLT
          holds long Treasuries, LQD investment-grade corporate bonds and HYG high-yield bonds, and HYG falling while stocks fall is a sign of
          investors pulling back from risk. Gold, silver, copper, WTI and Brent crude oil and natural gas are front-month futures; they, the dollar
          index, Bitcoin and Ethereum trade almost around the clock, so their lines start before the stock market&apos;s 9:30 ET open (the crypto day starts at 7 pm ET). Prices come from Yahoo Finance and some may be delayed up to 15 minutes. The page
          refreshes every minute while the stock market is open and every 2 minutes outside its hours{updated ? ` (last at ${updated.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })})` : ''}.
          {data.missing?.length > 0 && ` No price was returned for ${data.missing.join(', ')}.`}
        </p>
      </>}
      {chart && <FullChartModal ticker={chart} onClose={() => setChart(null)} />}
    </div>
  )
}

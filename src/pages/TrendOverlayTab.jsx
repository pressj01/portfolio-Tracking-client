import React, { useCallback, useEffect, useMemo, useState } from 'react'
import Plot from '../components/ThemedPlot'
import { Link } from 'react-router-dom'
import FullChartModal, { ChartLink } from '../components/FullChartModal'

// Trend Overlay tab: a market-confirmed growth/inflation regime plus a
// volatility-adjusted trend state per ETF, combined into a position guide, and
// accuracy statistics that compare it with the Regime Quadrants maps and with
// simpler rules. Computed by /api/macro/trend-overlay[/accuracy|/ticker]
// (backend/trend_overlay.py); this file only draws.

const QUAD = {
  1: { name: 'Goldilocks', color: '#4caf50', g: 'up', i: 'down' },
  2: { name: 'Reflation', color: '#ff9800', g: 'up', i: 'up' },
  3: { name: 'Stagflation', color: '#ef5350', g: 'down', i: 'up' },
  4: { name: 'Deflation', color: '#42a5f5', g: 'down', i: 'down' },
}
const STATE_COLOR = { Bullish: '#4caf50', Neutral: '#9e9e9e', Bearish: '#ef5350' }
const TRADE_STYLE = {
  LONG_MAX: { bg: '#2e7d32', fg: '#fff' },
  LONG_HALF: { bg: '#a5d6a7', fg: '#1b3d1f' },
  NONE: { bg: 'rgba(128,128,128,0.18)', fg: 'var(--text-dim)' },
  SHORT_HALF: { bg: '#ffcc80', fg: '#4a2a00' },
  SHORT_MAX: { bg: '#e65100', fg: '#fff' },
}
const REGIME_ORDER = ['overlay', 'market', 'econ']
const POSITION_ORDER = ['overlay', 'trend_only', 'regime_only', 'buy_hold']
const ordered = (obj, order) => order.filter(k => obj && obj[k])

const METHOD_COLOR = {
  overlay: '#ffd54f', market: '#f48fb1', econ: '#4dd0e1', trend_only: '#81c784',
  regime_only: '#9575cd', buy_hold: '#90a4ae', equal_weight: '#90a4ae',
}
const POS = '#81c784'
const NEG = '#ef9a9a'

const panel = { background: 'var(--p-0e1525)', border: '1px solid var(--grid-line)', borderRadius: 8, padding: '0.75rem 1rem' }
const label = { fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)' }
const th = { textAlign: 'right', padding: '4px 6px', fontSize: '0.62rem', color: 'var(--text-dim-2)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.4, whiteSpace: 'nowrap' }
const thl = { ...th, textAlign: 'left' }
const td = { padding: '3px 6px', fontSize: '0.78rem', textAlign: 'right', fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }
const tdl = { ...td, textAlign: 'left' }
const dim = { color: 'var(--text-dim-2)' }
const note = { fontSize: '0.72rem', color: 'var(--text-dim)', margin: '4px 0 0' }

function n(v, d = 1, suffix = '') {
  if (v == null || Number.isNaN(Number(v))) return '--'
  return `${Number(v).toFixed(d)}${suffix}`
}
function signed(v, d = 1, suffix = '') {
  if (v == null) return '--'
  return `${v > 0 ? '+' : ''}${Number(v).toFixed(d)}${suffix}`
}
const pnColor = v => (v == null ? undefined : v >= 0 ? POS : NEG)
const arrow = d => (d === 'up' ? '▲' : '▼')

function Toggle({ options, value, onChange }) {
  return (
    <div style={{ display: 'inline-flex', gap: 4 }}>
      {options.map(o => (
        <button key={String(o.v)} onClick={() => onChange(o.v)} style={{
          background: value === o.v ? 'var(--accent)' : 'transparent', color: value === o.v ? '#fff' : 'var(--text-dim)',
          border: '1px solid var(--grid-line)', borderRadius: 4, fontSize: '0.72rem', padding: '2px 9px', cursor: 'pointer',
        }}>{o.label}</button>
      ))}
    </div>
  )
}

// ─── Regime ─────────────────────────────────────────────────────────────────

function RegimePanel({ r, counts }) {
  const cell = q => {
    const s = QUAD[q]
    const on = r.quad === q
    return (
      <div key={q} style={{
        padding: '8px 10px', borderRadius: 6,
        border: on ? `2px solid ${s.color}` : '1px solid transparent',
        background: on ? `${s.color}1f` : 'rgba(128,128,128,0.06)', opacity: on ? 1 : 0.65,
      }}>
        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <span style={{ fontWeight: 700, color: s.color }}>{s.name}</span>
          <span style={{ fontSize: '0.74rem', fontWeight: 700 }}>{n(r.shares?.[q], 0, '%')}</span>
        </div>
        <div style={{ fontSize: '0.66rem', ...dim }}>growth {arrow(s.g)} · inflation {arrow(s.i)}</div>
      </div>
    )
  }
  const longs = (counts.LONG_MAX || 0) + (counts.LONG_HALF || 0)
  const shorts = (counts.SHORT_MAX || 0) + (counts.SHORT_HALF || 0)
  return (
    <div style={panel}>
      <div style={label}>Market regime (confirmed by markets)</div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 6, marginTop: 8 }}>
        {cell(1)}{cell(2)}{cell(4)}{cell(3)}
      </div>
      <div style={{ fontSize: '0.66rem', ...dim, marginTop: 3 }}>% = share of the 11 regime indicators confirming each quadrant</div>
      <div style={{ fontSize: '0.84rem', marginTop: 8 }}>
        <strong style={{ color: QUAD[r.quad].color }}>{r.name}</strong> since {r.since || '--'}
        {r.previous_name && <span style={dim}> · before that {r.previous_name}</span>}
      </div>
      <div style={{ fontSize: '0.74rem', color: 'var(--text-dim)', marginTop: 2 }}>
        Growth vote {signed(r.growth_vote, 2, '')} · Inflation vote {signed(r.inflation_vote, 2, '')} · {r.changes_last_year} regime change{r.changes_last_year === 1 ? '' : 's'} in the last year
      </div>
      {r.pending && (
        <div style={{ fontSize: '0.76rem', marginTop: 4, color: QUAD[r.pending.quad].color }}>
          Pending: {r.pending.name} has led for {r.pending.days} of the {r.pending.needed} sessions needed to confirm.
        </div>
      )}
      <div style={{ fontSize: '0.78rem', marginTop: 6 }}>
        Positions: <span style={{ color: POS }}>{longs} long</span> · <span style={{ color: NEG }}>{shorts} short</span> · {counts.NONE || 0} no position
      </div>
      {r.history?.length > 0 && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: `repeat(${r.history.length}, 1fr)`, gap: 1, marginTop: 8, height: 12 }}>
            {r.history.map(h => <div key={h.date} title={`${h.date}: ${QUAD[h.quad]?.name}`} style={{ background: QUAD[h.quad]?.color }} />)}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.62rem', ...dim, marginTop: 2 }}>
            <span>{r.history[0].date}</span><span>weekly, last 2 years</span><span>{r.history[r.history.length - 1].date}</span>
          </div>
        </>
      )}
    </div>
  )
}

function IndicatorPanel({ indicators }) {
  const rows = axis => indicators.filter(x => x.axis === axis)
  return (
    <div style={panel}>
      <div style={label}>Regime indicators</div>
      {['growth', 'inflation'].map(axis => (
        <table key={axis} style={{ width: '100%', borderCollapse: 'collapse', marginTop: 6 }}>
          <thead>
            <tr><th style={thl}>{axis === 'growth' ? 'Growth rising if…' : 'Inflation rising if…'}</th><th style={th}>Score</th><th style={th}>Trend</th></tr>
          </thead>
          <tbody>
            {rows(axis).map(x => (
              <tr key={x.label}>
                <td style={tdl}>{x.label} <span style={{ ...dim, fontSize: '0.68rem' }}>{x.tickers}</span></td>
                <td style={td}>{signed(x.score, 2, '')}</td>
                <td style={{ ...td, color: STATE_COLOR[x.state], fontWeight: 600 }}>{x.state === 'Bullish' ? 'Rising' : x.state === 'Bearish' ? 'Falling' : x.state || '--'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
      <p style={note}>Each indicator's trend is read with the same volatility-adjusted momentum score as the ETFs. An axis rises when more of its indicators rise than fall; a new quadrant must hold for 5 sessions.</p>
    </div>
  )
}

function ChangesPanel({ changes }) {
  return (
    <div style={panel}>
      <div style={label}>Position changes, last 10 sessions</div>
      {changes.length === 0
        ? <p style={{ ...note, marginTop: 8 }}>No changes.</p>
        : (
          <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 6 }}>
            <tbody>
              {changes.slice(0, 18).map(c => (
                <tr key={`${c.ticker}-${c.date}`}>
                  <td style={{ ...tdl, ...dim }}>{c.date.slice(5)}</td>
                  <td style={tdl}><strong>{c.ticker}</strong></td>
                  <td style={{ ...tdl, ...dim }}>{c.from} →</td>
                  <td style={tdl}>{c.to}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
    </div>
  )
}

// ─── Signal tables ──────────────────────────────────────────────────────────

function TradeBadge({ row }) {
  const s = TRADE_STYLE[row.trade] || TRADE_STYLE.NONE
  return (
    <span style={{ display: 'inline-block', minWidth: 80, boxSizing: 'border-box', textAlign: 'center', padding: '1px 4px', borderRadius: 4, fontSize: '0.72rem', fontWeight: 700, background: s.bg, color: s.fg, whiteSpace: 'nowrap' }}>
      {row.trade_label || '--'}
    </span>
  )
}

// Fixed widths for every column but the ETF one, which takes what is left and
// shortens the fund name with an ellipsis, so the table never runs past its card.
const GROUP_COLS = [null, 50, 46, 32, 56, 92, 60]
const ellipsis = { display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }

function GroupTable({ group, onChart }) {
  return (
    <div style={{ ...panel, padding: '0.5rem 0.6rem', minWidth: 0 }}>
      <div style={{ ...label, marginBottom: 4 }}>{group.name}</div>
      <table style={{ width: '100%', borderCollapse: 'collapse', tableLayout: 'fixed' }}>
        <colgroup>{GROUP_COLS.map((w, i) => <col key={i} style={w ? { width: w } : undefined} />)}</colgroup>
        <thead>
          <tr>
            <th style={thl}>ETF</th><th style={th}>3 mo</th><th style={th} title="Volatility-adjusted momentum score">Trend</th>
            <th style={th}>RSI</th><th style={th} title="Direction this ETF is expected to trade in the current regime">Regime</th>
            <th style={{ ...th, textAlign: 'center' }}>Position</th><th style={th}>Since</th>
          </tr>
        </thead>
        <tbody>
          {group.rows.map(r => (
            <tr key={r.ticker} style={{ borderTop: '1px solid var(--grid-line)' }}>
              <td style={tdl} title={`${r.name} · ${r.bucket}`}>
                <span style={ellipsis}>
                  <ChartLink ticker={r.ticker} label={r.ticker.replace('-USD', '')} onOpen={onChart} />
                  <span style={{ ...dim, fontSize: '0.68rem', marginLeft: 6 }}>{r.name}</span>
                </span>
              </td>
              <td style={{ ...td, color: pnColor(r.chg_3m) }}>{signed(r.chg_3m, 1, '%')}</td>
              <td style={{ ...td, color: STATE_COLOR[r.state] }} title={r.state}>{signed(r.score, 2, '')}</td>
              <td style={{ ...td, color: r.rsi >= 70 ? NEG : r.rsi <= 30 ? POS : undefined }}>{n(r.rsi, 0)}</td>
              <td style={{ ...td, color: r.expect === 'Long' ? POS : r.expect === 'Short' ? NEG : 'var(--text-dim-2)' }}>{r.expect || '--'}</td>
              <td style={{ ...td, textAlign: 'center', padding: '3px 2px' }}><TradeBadge row={r} /></td>
              <td style={{ ...td, ...dim, fontSize: '0.7rem' }}>{r.since ? r.since.slice(2) : '--'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ─── Hidden help ────────────────────────────────────────────────────────────

const guideText = { fontSize: '0.8rem', lineHeight: 1.55 }
const guideH = { fontSize: '0.78rem', fontWeight: 700, color: 'var(--accent)', margin: '12px 0 4px' }
const guideUl = { margin: '0 0 6px', paddingLeft: '1.2rem' }

// A collapsed "?" panel: closed by default so the tab stays compact.
function HelpDisclosure({ title, children }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="card" style={{ padding: '0.6rem 1rem', marginBottom: '0.75rem' }}>
      <button onClick={() => setOpen(o => !o)} aria-expanded={open}
        style={{ background: 'none', border: 'none', color: 'var(--accent)', cursor: 'pointer', fontSize: '0.82rem', padding: 0 }}>
        {open ? '▾' : '▸'} {title}
      </button>
      {open && <div style={{ ...guideText, marginTop: 6 }}>{children}</div>}
    </div>
  )
}

function TabGuide({ data }) {
  const s = data.settings || {}
  return (
    <HelpDisclosure title="How to read this tab">
      <p style={{ margin: '0 0 6px' }}>
        For about 50 ETFs across stocks, bonds, currencies, commodities and crypto, this tab combines two readings into one
        position guide: <strong>which growth/inflation regime markets are confirming</strong>, and <strong>each ETF&apos;s own trend</strong>.
        Everything comes from daily closing prices and is rebuilt at most once an hour.
      </p>

      <div style={guideH}>Market regime panel</div>
      <ul style={guideUl}>
        <li>The four quadrants describe whether <em>growth</em> and <em>inflation</em> are speeding up or slowing down:
          Goldilocks (growth ▲ inflation ▼), Reflation (both ▲), Stagflation (growth ▼ inflation ▲), Deflation (both ▼).</li>
        <li>The <strong>%</strong> in each box is the share of the 11 regime indicators whose trend agrees with that quadrant.</li>
        <li><strong>Growth vote / Inflation vote</strong> run from −1 (every indicator falling) to +1 (every indicator rising).
          An axis counts as rising when more of its indicators rise than fall.</li>
        <li>A new quadrant must lead for <strong>{s.confirm_days} sessions in a row</strong> before it replaces the current one.
          While it waits, a <em>Pending</em> line shows its progress. The colored strip is the regime each week for the last two years.</li>
      </ul>

      <div style={guideH}>Regime indicators</div>
      <p style={{ margin: '0 0 6px' }}>
        Six growth gauges (the S&amp;P 500, consumer discretionary vs. staples, industrials vs. utilities, copper vs. gold,
        high yield vs. Treasurys, small vs. large caps) and five inflation gauges (TIPS vs. Treasurys, commodities, energy
        vs. the S&amp;P 500, Treasury yields, copper). Each is scored with the same trend score as the ETFs and shown as
        Rising, Neutral or Falling.
      </p>

      <div style={guideH}>The position tables</div>
      <ul style={guideUl}>
        <li><strong>3 mo</strong>: price change over the last three months.</li>
        <li><strong>Trend</strong>: a volatility-adjusted momentum score. It averages the {s.lookbacks?.join(', ')}-session returns, each
          divided by the move that the fund&apos;s recent volatility ({s.vol_window} sessions) would make normal over that span.
          At +{s.enter} or above the trend is bullish (green), at −{s.enter} or below bearish (red), in between neutral (grey).
          A trend only turns neutral again once the score crosses back through ±{s.exit}, so it does not flicker around the line.</li>
        <li><strong>RSI</strong>: 14-day Relative Strength Index, for context only. 70+ (red) is stretched up, 30 or less (green) stretched down.
          It does not affect the position.</li>
        <li><strong>Regime</strong>: the direction this kind of asset is expected to trade in the current regime: Long, Short or No view.</li>
        <li><strong>Position</strong>: the result of the rules below. <strong>Since</strong>: the date (YY-MM-DD) the position last changed.</li>
        <li>Click a ticker to open its chart. Hover a row for the full fund name and its bucket.</li>
      </ul>

      <div style={guideH}>How the position is set</div>
      <ul style={guideUl}>
        <li><strong>Max position</strong>: the trend agrees with the regime&apos;s direction (bullish and expected Long, or bearish and expected Short).</li>
        <li><strong>Half position</strong>: the trend is neutral but the regime has a direction. Equities and crypto never take half shorts.</li>
        <li><strong>No position</strong>: the trend disagrees with the regime, or the regime has no view on that kind of asset.</li>
        <li>&quot;Max&quot; is whatever full size means in your own portfolio; &quot;half&quot; is half of it.</li>
      </ul>
      <p style={{ margin: '0 0 4px' }}>Expected direction for each kind of asset in each regime:</p>
      <table style={{ borderCollapse: 'collapse', marginTop: 4 }}>
        <thead>
          <tr><th style={thl}>Bucket</th>{Object.values(QUAD).map(q => <th key={q.name} style={{ ...th, color: q.color }}>{q.name}</th>)}</tr>
        </thead>
        <tbody>
          {data.buckets.map(b => (
            <tr key={b.key}>
              <td style={tdl}>{b.label}{b.no_half_short && <span style={{ ...dim, fontSize: '0.66rem' }}> · no half shorts</span>}</td>
              {Object.values(QUAD).map(q => {
                const v = b.expect[q.name]
                return <td key={q.name} style={{ ...td, color: v === 'Long' ? POS : v === 'Short' ? NEG : 'var(--text-dim-2)' }}>{v}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p style={note}>
        This map is a starting assumption from the usual growth/inflation playbook, not a proven rule. The <em>Accuracy over time</em>{' '}
        section below shows how well it has held up. Nothing here is advice to buy, sell or short anything.
      </p>
      <p style={{ margin: '8px 0 0' }}><Link to="/help?topic=trend-overlay">Full Trend Overlay help</Link></p>
    </HelpDisclosure>
  )
}

function MethodsGuide({ econAvailable }) {
  return (
    <HelpDisclosure title="What these methods are, and how they are scored">
      <p style={{ margin: '0 0 6px' }}>
        Three different ways of naming the growth/inflation quadrant are compared on exactly the same weeks.
        They often disagree, because each looks at a different kind of evidence at a different speed.
      </p>
      <div style={guideH}>Trend Overlay regime (this tab)</div>
      <p style={{ margin: '0 0 6px' }}>
        Read <strong>daily</strong> from 11 market indicators (the panel at the top of this tab). Each indicator&apos;s trend votes,
        and a new quadrant must hold for 5 sessions before it counts. Markets react within days, so this is the fastest of the three.
      </p>
      <div style={guideH}>Market Price Map (Regime Quadrants tab)</div>
      <p style={{ margin: '0 0 6px' }}>
        Read <strong>weekly</strong> from just two market gauges. Growth is the average 13-week change of the S&amp;P 500 (SPY) and
        industrials (XLI). Inflation is the 13-week change of TIPS against regular Treasurys (TIP / IEF), which moves with the inflation
        markets expect. There is no confirmation step, so it changes quadrant more often.
      </p>
      <div style={guideH}>Economic Data Map (Regime Quadrants tab)</div>
      <p style={{ margin: '0 0 6px' }}>
        Read <strong>monthly</strong> from government economic data on FRED. Growth combines industrial production, housing starts,
        payrolls, jobless claims and the unemployment rate. Inflation combines CPI and core CPI. Each series is scored by whether it is
        speeding up or slowing down. Because the data is published about a month late, a month&apos;s reading is only used from the end
        of the following month, as it would have been in real time. This is the slowest method, and it needs a FRED key
        (Settings){econAvailable ? '' : ', which is why it is missing below'}.
      </p>
      <div style={guideH}>How the regime calls are scored</div>
      <ul style={guideUl}>
        <li>Each quadrant has a favored asset: Goldilocks QQQ, Reflation DBC (commodities), Stagflation GLD (gold), Deflation TLT (long Treasurys).</li>
        <li>A week is a <strong>hit</strong> when the method&apos;s favored asset beats the other three over the chosen horizon (1, 4 or 13 weeks).
          Picking at random would hit <strong>25%</strong> of the time.</li>
        <li><strong>z</strong> measures how far a hit rate is above chance after allowing for overlapping windows. Below 2 it could easily be luck.</li>
        <li>The <strong>baseline</strong> row shows how often simply always picking the most frequent winner would have been right. A method that
          cannot beat it adds little.</li>
        <li><strong>Years best</strong> counts the calendar years in which each method had the highest hit rate. The trailing 52-week chart shows
          the same thing over time, against the 25% chance line.</li>
      </ul>
      <div style={guideH}>How the position rules are scored</div>
      <ul style={guideUl}>
        <li>Every ETF in the tables is held at equal weight and sized by each rule: the full overlay (regime + trend), trend only, regime only,
          and buy and hold. A position set at one close earns the next session&apos;s return, so nothing uses information it would not have had.</li>
        <li><strong>Long only</strong> turns every short into no position, which is how most people would use it.</li>
        <li><strong>Direction right</strong> is the share of positions whose direction matched the next month&apos;s move. The last table shows
          what each position went on to do. If the positions carried information, returns would fall steadily from Long · Max to Short · Max.</li>
        <li>Backtests ignore trading costs, taxes and borrowing fees, and past results do not predict future ones.</li>
      </ul>
      <p style={{ margin: '8px 0 0' }}><Link to="/help?topic=trend-overlay">Full Trend Overlay help</Link></p>
    </HelpDisclosure>
  )
}

// ─── Accuracy ───────────────────────────────────────────────────────────────

function regimeVerdict(reg) {
  const rows = Object.entries(reg.methods).map(([k, m]) => ({ k, ...m }))
  if (!rows.length) return null
  rows.sort((a, b) => (b.hit_pct ?? -1) - (a.hit_pct ?? -1))
  const top = rows[0]
  const sig = rows.filter(m => (m.z ?? 0) >= 2).map(m => m.label)
  const baseBeats = reg.baseline && top.hit_pct != null && reg.baseline.hit_pct > top.hit_pct
  return (
    <>
      <strong>{top.label}</strong> picked the best of the four assets most often ({n(top.hit_pct)}% vs 25% by chance).{' '}
      {sig.length
        ? <>{sig.join(' and ')} beat chance by more than random noise would explain (z ≥ 2).</>
        : <>None of the methods beat chance by more than random noise would explain (z &lt; 2 for all).</>}
      {baseBeats && <> Always picking <strong>{reg.baseline.asset}</strong> would have been right {n(reg.baseline.hit_pct)}% of the time, more than any regime call.</>}
    </>
  )
}

function positionVerdict(pos) {
  const m = pos.methods
  const ov = m.overlay?.stats
  const bh = m.buy_hold?.stats
  if (!ov || !bh) return null
  const others = ['trend_only', 'regime_only'].filter(k => m[k]?.stats)
  const bestSharpe = Object.entries(m).filter(([, v]) => v.stats).sort((a, b) => (b[1].stats.sharpe ?? -9) - (a[1].stats.sharpe ?? -9))[0]
  return (
    <>
      The overlay returned {n(ov.cagr_pct, 1)}% a year with a {n(ov.max_drawdown_pct, 0)}% worst drawdown, against {n(bh.cagr_pct, 1)}% and {n(bh.max_drawdown_pct, 0)}% for buy and hold.{' '}
      Best risk-adjusted (Sharpe): <strong>{bestSharpe[1].label}</strong> ({n(bestSharpe[1].stats.sharpe, 2)}).{' '}
      {others.map(k => {
        const d = (ov.sharpe ?? 0) - (m[k].stats.sharpe ?? 0)
        return <span key={k}>{d >= 0 ? 'Combining beat ' : 'Combining trailed '}{m[k].label.toLowerCase()} by {n(Math.abs(d), 2)} Sharpe. </span>
      })}
    </>
  )
}

function RegimeAccuracy({ reg }) {
  const keys = ordered(reg.methods, REGIME_ORDER)
  const rollTraces = keys.map(k => ({
    x: reg.dates, y: reg.rolling_hit_pct[k], type: 'scatter', mode: 'lines', name: reg.methods[k].label,
    line: { color: METHOD_COLOR[k], width: k === 'overlay' ? 2.2 : 1.4 }, hovertemplate: '%{y:.1f}%',
  }))
  const curveTraces = [...keys, 'equal_weight'].filter(k => reg.curves[k]).map(k => ({
    x: reg.dates, y: reg.curves[k], type: 'scatter', mode: 'lines',
    name: k === 'equal_weight' ? 'Equal weight of the four' : `Hold ${reg.methods[k].label}'s favored asset`,
    line: { color: METHOD_COLOR[k], width: k === 'overlay' ? 2.2 : 1.3, dash: k === 'equal_weight' ? 'dot' : undefined },
    hovertemplate: '%{y:.2f}x',
  }))
  return (
    <div style={{ ...panel, marginBottom: '0.75rem' }}>
      <div style={label}>1 · Which regime call is most accurate?</div>
      <p style={note}>
        Each week, each method names a quadrant; the quadrant's favored asset (Goldilocks {reg.favored[1]}, Reflation {reg.favored[2]},
        Stagflation {reg.favored[3]}, Deflation {reg.favored[4]}) is a hit when it beats the other three over the next {reg.horizon_weeks} week{reg.horizon_weeks === 1 ? '' : 's'}.
        All methods are scored on the same {reg.range.weeks} weeks ({reg.range.start} to {reg.range.end}).
      </p>
      <div style={{ fontSize: '0.82rem', margin: '8px 0', padding: '6px 10px', borderLeft: '3px solid var(--accent)', background: 'rgba(128,128,128,0.06)' }}>{regimeVerdict(reg)}</div>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            <th style={thl}>Method</th><th style={th}>Hit rate</th><th style={th}>vs chance</th>
            <th style={th} title="Approximate z-score; overlapping windows are counted once per horizon. 2 or more is unlikely to be luck.">z</th>
            <th style={th}>Regime changes / yr</th><th style={th}>Years best</th>
            <th style={th}>Favored-asset CAGR</th><th style={th}>Max DD</th>
          </tr>
        </thead>
        <tbody>
          {keys.map(k => {
            const m = reg.methods[k]
            return (
              <tr key={k} style={{ borderTop: '1px solid var(--grid-line)' }}>
                <td style={tdl}><span style={{ color: METHOD_COLOR[k] }}>●</span> {m.label}</td>
                <td style={{ ...td, fontWeight: 700 }}>{n(m.hit_pct, 1, '%')}</td>
                <td style={{ ...td, color: pnColor(m.edge_pts) }}>{signed(m.edge_pts, 1, ' pts')}</td>
                <td style={{ ...td, color: (m.z ?? 0) >= 2 ? POS : undefined }}>{n(m.z, 2)}</td>
                <td style={td}>{n(m.switches_per_year, 1)}</td>
                <td style={td}>{reg.year_wins[k] ?? 0} of {reg.years.length}</td>
                <td style={td}>{n(m.strategy?.cagr_pct, 1, '%')}</td>
                <td style={{ ...td, color: NEG }}>{n(m.strategy?.max_drawdown_pct, 0, '%')}</td>
              </tr>
            )
          })}
          <tr style={{ borderTop: '1px solid var(--grid-line)', ...dim }}>
            <td style={tdl}>Always pick {reg.baseline.asset} (baseline)</td>
            <td style={td}>{n(reg.baseline.hit_pct, 1, '%')}</td><td style={td} colSpan={4} />
            <td style={td}>{n(reg.equal_weight_stats?.cagr_pct, 1, '%')} <span style={{ fontSize: '0.66rem' }}>eq. wt</span></td>
            <td style={td}>{n(reg.equal_weight_stats?.max_drawdown_pct, 0, '%')}</td>
          </tr>
        </tbody>
      </table>
      {Object.keys(reg.agreement).length > 0 && (
        <p style={note}>
          Agreement: {Object.entries(reg.agreement).map(([pair, v]) => {
            const [a, b] = pair.split('|')
            return `${reg.methods[a].label} vs ${reg.methods[b].label} ${n(v, 0)}% of weeks`
          }).join(' · ')}
        </p>
      )}
      <div style={{ ...label, marginTop: 12 }}>Hit rate over time (trailing 52 weeks)</div>
      <Plot
        data={rollTraces}
        layout={{
          height: 280, margin: { t: 10, b: 50, l: 50, r: 15 }, hovermode: 'x unified',
          yaxis: { ticksuffix: '%', rangemode: 'tozero' }, legend: { orientation: 'h', y: -0.2 },
          shapes: [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 25, y1: 25, line: { color: '#ef5350', dash: 'dash', width: 1 } }],
          annotations: [{ xref: 'paper', x: 1, y: 25, yanchor: 'bottom', xanchor: 'right', text: 'chance (25%)', showarrow: false, font: { size: 10, color: '#ef9a9a' } }],
        }}
        config={{ responsive: true, displayModeBar: false }} style={{ width: '100%', height: 280 }} useResizeHandler
      />
      <div style={{ ...label, marginTop: 8 }}>Hit rate by year</div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ borderCollapse: 'collapse', marginTop: 4 }}>
          <thead><tr><th style={thl}>Method</th>{reg.years.map(y => <th key={y} style={th}>{y.slice(2)}</th>)}</tr></thead>
          <tbody>
            {keys.map(k => (
              <tr key={k}>
                <td style={tdl}><span style={{ color: METHOD_COLOR[k] }}>●</span> {reg.methods[k].label}</td>
                {reg.years.map(y => {
                  const v = reg.yearly_hit_pct[k]?.[y]
                  const best = v != null && keys.every(o => (reg.yearly_hit_pct[o]?.[y] ?? -1) <= v)
                  return <td key={y} style={{ ...td, fontWeight: best ? 700 : 400, color: v == null ? undefined : v >= 25 ? POS : NEG, background: best ? 'rgba(255,213,79,0.12)' : undefined }}>{n(v, 0)}</td>
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p style={note}>Bold = best method that year. Green = above chance.</p>
      <div style={{ ...label, marginTop: 12 }}>Holding each method's favored asset (growth of 1, rebalanced weekly)</div>
      <Plot
        data={curveTraces}
        layout={{ height: 280, margin: { t: 10, b: 50, l: 50, r: 15 }, hovermode: 'x unified', yaxis: { type: 'log' }, legend: { orientation: 'h', y: -0.2 } }}
        config={{ responsive: true, displayModeBar: false }} style={{ width: '100%', height: 280 }} useResizeHandler
      />
    </div>
  )
}

function PositionAccuracy({ pos }) {
  const keys = ordered(pos.methods, POSITION_ORDER)
  const years = Object.keys(pos.yearly_return_pct.buy_hold || {})
  return (
    <div style={{ ...panel, marginBottom: '0.75rem' }}>
      <div style={label}>2 · Does combining regime and trend help?</div>
      <p style={note}>
        Every ETF in the table ({pos.tickers}) held at equal weight, sized by each rule's position ({pos.long_only ? 'long-only: shorts become no position' : 'long and short'}).
        A position set at a close earns the next session's return. Idle capital earns nothing, which understates the rules that sit out more. {pos.range.start} to {pos.range.end}.
      </p>
      <div style={{ fontSize: '0.82rem', margin: '8px 0', padding: '6px 10px', borderLeft: '3px solid var(--accent)', background: 'rgba(128,128,128,0.06)' }}>{positionVerdict(pos)}</div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>
              <th style={thl}>Rule</th><th style={th}>CAGR</th><th style={th}>Volatility</th><th style={th}>Sharpe</th>
              <th style={th}>Max DD</th><th style={th}>Calmar</th>
              <th style={th} title={`Share of active positions whose sign matched the next ${pos.forward_days} sessions' return`}>Direction right</th>
              <th style={th}>Avg invested</th><th style={th}>Changes / ETF / yr</th>
            </tr>
          </thead>
          <tbody>
            {keys.map(k => {
              const m = pos.methods[k]
              const s = m.stats || {}
              return (
                <tr key={k} style={{ borderTop: '1px solid var(--grid-line)' }}>
                  <td style={tdl}><span style={{ color: METHOD_COLOR[k] }}>●</span> {m.label}</td>
                  <td style={{ ...td, fontWeight: 700, color: pnColor(s.cagr_pct) }}>{n(s.cagr_pct, 1, '%')}</td>
                  <td style={td}>{n(s.volatility_pct, 1, '%')}</td>
                  <td style={{ ...td, fontWeight: 700 }}>{n(s.sharpe, 2)}</td>
                  <td style={{ ...td, color: NEG }}>{n(s.max_drawdown_pct, 0, '%')}</td>
                  <td style={td}>{n(s.calmar, 2)}</td>
                  <td style={td}>{n(m.hit_pct, 1, '%')}</td>
                  <td style={td}>{n(m.avg_gross_pct, 0, '%')}</td>
                  <td style={td}>{n(m.changes_per_ticker_year, 1)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <Plot
        data={keys.map(k => ({
          x: pos.curves[k].dates, y: pos.curves[k].values, type: 'scatter', mode: 'lines', name: pos.methods[k].label,
          line: { color: METHOD_COLOR[k], width: k === 'overlay' ? 2.2 : 1.3 }, hovertemplate: '%{y:.2f}x',
        }))}
        layout={{ height: 300, margin: { t: 15, b: 50, l: 50, r: 15 }, hovermode: 'x unified', yaxis: { type: 'log', title: { text: 'Growth of 1 (log)', font: { size: 11 } } }, legend: { orientation: 'h', y: -0.2 } }}
        config={{ responsive: true, displayModeBar: false }} style={{ width: '100%', height: 300 }} useResizeHandler
      />
      <div style={{ ...label, marginTop: 8 }}>Return by year</div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ borderCollapse: 'collapse', marginTop: 4 }}>
          <thead><tr><th style={thl}>Rule</th>{years.map(y => <th key={y} style={th}>{y.slice(2)}</th>)}</tr></thead>
          <tbody>
            {keys.map(k => (
              <tr key={k}>
                <td style={tdl}><span style={{ color: METHOD_COLOR[k] }}>●</span> {pos.methods[k].label}</td>
                {years.map(y => {
                  const v = pos.yearly_return_pct[k]?.[y]
                  const best = v != null && keys.every(o => (pos.yearly_return_pct[o]?.[y] ?? -999) <= v)
                  return <td key={y} style={{ ...td, color: pnColor(v), fontWeight: best ? 700 : 400, background: best ? 'rgba(255,213,79,0.12)' : undefined }}>{n(v, 0)}</td>
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div style={{ ...label, marginTop: 12 }}>What each position went on to do (next {pos.forward_days} sessions, all ETFs)</div>
      <table style={{ borderCollapse: 'collapse', marginTop: 4 }}>
        <thead><tr><th style={thl}>Position</th><th style={th}>Observations</th><th style={th}>Avg return</th><th style={th}>% positive</th></tr></thead>
        <tbody>
          {pos.calibration.map(c => (
            <tr key={c.trade}>
              <td style={tdl}><TradeBadge row={{ trade: c.trade, trade_label: c.label }} /></td>
              <td style={td}>{c.observations.toLocaleString()}</td>
              <td style={{ ...td, color: pnColor(c.avg_fwd_pct) }}>{signed(c.avg_fwd_pct, 2, '%')}</td>
              <td style={td}>{n(c.pct_positive, 1, '%')}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p style={note}>If the positions carry information, average returns should fall from Long · Max down to Short · Max, and shorts should have negative averages.</p>
    </div>
  )
}

function TickerBacktest({ pf, universe, longOnly }) {
  const [ticker, setTicker] = useState('SPY')
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  useEffect(() => {
    setLoading(true)
    setError(null)
    pf('/api/macro/trend-overlay/ticker', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ticker, long_only: longOnly }),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf, ticker, longOnly])
  const keys = data ? ordered(data.methods, POSITION_ORDER) : []
  return (
    <div style={{ ...panel, marginBottom: '0.75rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
        <div style={label}>3 · One ETF at a time</div>
        <select value={ticker} onChange={e => setTicker(e.target.value)} style={{ fontSize: '0.78rem' }}>
          {universe.map(u => <option key={u.ticker} value={u.ticker}>{u.ticker} · {u.name}</option>)}
        </select>
      </div>
      {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem' }}>{error}</div>}
      {loading && !data && <div style={{ ...note, marginTop: 8 }}>Loading…</div>}
      {data && (
        <>
          <p style={note}>{data.name}, {data.range.start} to {data.range.end}{data.long_only ? ', long-only' : ''}.</p>
          <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 4 }}>
            <thead>
              <tr><th style={thl}>Rule</th><th style={th}>CAGR</th><th style={th}>Volatility</th><th style={th}>Sharpe</th><th style={th}>Max DD</th><th style={th}>Time long</th><th style={th}>Time short</th><th style={th}>Changes</th></tr>
            </thead>
            <tbody>
              {keys.map(k => {
                const m = data.methods[k]
                const s = m.stats || {}
                return (
                  <tr key={k} style={{ borderTop: '1px solid var(--grid-line)' }}>
                    <td style={tdl}><span style={{ color: METHOD_COLOR[k] }}>●</span> {m.label}</td>
                    <td style={{ ...td, color: pnColor(s.cagr_pct), fontWeight: 700 }}>{n(s.cagr_pct, 1, '%')}</td>
                    <td style={td}>{n(s.volatility_pct, 1, '%')}</td>
                    <td style={{ ...td, fontWeight: 700 }}>{n(s.sharpe, 2)}</td>
                    <td style={{ ...td, color: NEG }}>{n(s.max_drawdown_pct, 0, '%')}</td>
                    <td style={td}>{n(m.time_long_pct, 0, '%')}</td>
                    <td style={td}>{n(m.time_short_pct, 0, '%')}</td>
                    <td style={td}>{m.trades}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
          <Plot
            data={keys.map(k => ({
              x: data.curves[k].dates, y: data.curves[k].values, type: 'scatter', mode: 'lines', name: data.methods[k].label,
              line: { color: METHOD_COLOR[k], width: k === 'overlay' ? 2.2 : 1.3 }, hovertemplate: '%{y:.2f}x',
            }))}
            layout={{ height: 280, margin: { t: 15, b: 50, l: 50, r: 15 }, hovermode: 'x unified', yaxis: { type: 'log' }, legend: { orientation: 'h', y: -0.2 } }}
            config={{ responsive: true, displayModeBar: false }} style={{ width: '100%', height: 280 }} useResizeHandler
          />
        </>
      )}
    </div>
  )
}

function AccuracySection({ pf }) {
  const [horizon, setHorizon] = useState(4)
  const [longOnly, setLongOnly] = useState(true)
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  useEffect(() => {
    setLoading(true)
    setError(null)
    pf('/api/macro/trend-overlay/accuracy', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ horizon_weeks: horizon, long_only: longOnly }),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf, horizon, longOnly])

  return (
    <div style={{ marginTop: '1rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8, marginBottom: 6 }}>
        <h3 style={{ margin: 0 }}>Accuracy over time</h3>
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', fontSize: '0.74rem', color: 'var(--text-dim)' }}>
          Regime horizon <Toggle value={horizon} onChange={setHorizon} options={[{ v: 1, label: '1 wk' }, { v: 4, label: '4 wk' }, { v: 13, label: '13 wk' }]} />
          Positions <Toggle value={longOnly} onChange={setLongOnly} options={[{ v: true, label: 'Long only' }, { v: false, label: 'Long / short' }]} />
          {loading && <span>Updating…</span>}
        </div>
      </div>
      {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem', marginBottom: 6 }}>Could not build the accuracy statistics: {error}</div>}
      {!data && !error && <div className="card" style={{ padding: '1.2rem', color: 'var(--text-dim)', fontSize: '0.82rem' }}>Scoring 20 years of signals…</div>}
      {data && (
        <>
          {!data.econ_available && (
            <p style={{ ...note, marginBottom: 6 }}>
              {data.fred_key_required ? 'Add a FRED API key in Settings to include the Economic Data Map in the comparison.' : 'The Economic Data Map is unavailable right now, so it is left out of the comparison.'}
            </p>
          )}
          <MethodsGuide econAvailable={data.econ_available} />
          <RegimeAccuracy reg={data.regimes} />
          <PositionAccuracy pos={data.positions} />
          <TickerBacktest pf={pf} universe={data.universe} longOnly={longOnly} />
        </>
      )}
    </div>
  )
}

// ─── Main tab ───────────────────────────────────────────────────────────────

export default function TrendOverlayTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)
  const [chartTicker, setChartTicker] = useState(null)

  const load = useCallback((force = false) => {
    setLoading(true)
    setError(null)
    pf('/api/macro/trend-overlay', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ force }),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load(false) }, [load])

  const groups = useMemo(() => data?.groups || [], [data])

  if (!data) {
    return (
      <div className="card" style={{ padding: '2.5rem 1.25rem', textAlign: 'center', color: 'var(--text-dim)' }}>
        {error ? (
          <>
            <span style={{ color: 'var(--neg-2)' }}>Could not build the trend overlay: {error}</span>
            <div style={{ marginTop: 8 }}><button className="btn btn-primary" onClick={() => load(false)}>Retry</button></div>
          </>
        ) : (
          <div role="status" aria-live="polite" data-busy-label-off style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.9rem' }}>
            <span className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} aria-hidden="true" />
            <div style={{ fontSize: '0.95rem', color: 'var(--text)' }}>Building the trend overlay...</div>
            <div style={{ fontSize: '0.78rem' }}>Fetches about 55 price histories since 2005; then cached for an hour.</div>
          </div>
        )}
      </div>
    )
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, fontSize: '0.72rem', ...dim, marginBottom: 6 }}>
        <span>Closing prices as of {data.as_of}</span>
        <span>
          Built {data.generated_at}{' '}
          <button className="btn btn-secondary" style={{ fontSize: '0.72rem', padding: '2px 10px' }} disabled={loading} onClick={() => load(true)}>
            {loading ? 'Refreshing...' : 'Refresh'}
          </button>
        </span>
      </div>
      {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem', marginBottom: 6 }}>{error}</div>}
      <TabGuide data={data} />
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '0.75rem', alignItems: 'stretch' }}>
        <div style={{ flex: '1.2 1 320px' }}><RegimePanel r={data.regime} counts={data.counts} /></div>
        <div style={{ flex: '1.2 1 320px' }}><IndicatorPanel indicators={data.regime.indicators} /></div>
        <div style={{ flex: '1 1 260px' }}><ChangesPanel changes={data.changes} /></div>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 440px), 1fr))', gap: '0.75rem' }}>
        {groups.map(g => <GroupTable key={g.name} group={g} onChart={setChartTicker} />)}
      </div>
      <AccuracySection pf={pf} />
      <p style={{ fontSize: '0.72rem', ...dim }}>
        Built from Yahoo Finance prices. Backtests are hypothetical, ignore costs, taxes and borrow fees, and use rules chosen with hindsight of the usual playbook. Describes market conditions and history only, not advice to buy, sell or change anything.
      </p>
      {chartTicker && <FullChartModal ticker={chartTicker} onClose={() => setChartTicker(null)} />}
    </div>
  )
}

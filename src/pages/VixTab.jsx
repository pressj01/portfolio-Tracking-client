import React, { useCallback, useEffect, useMemo, useState } from 'react'
import Plot from '../components/ThemedPlot'

// VIX tab: the volatility term structure, its ratios, the volatility premium
// and skew / tail pricing. Computed by /api/macro/vix (backend/macro_vix.py);
// this file only draws.

const STATE_COLOR = { Calm: '#4caf50', Normal: '#90caf9', Flattening: '#ffb74d', Inverted: '#ef5350' }
const POS = '#81c784'
const NEG = '#ef5350'
const LINE = '#5c8fd6'

const panel = { background: 'var(--p-0e1525)', border: '1px solid var(--grid-line)', borderRadius: 8, padding: '0.75rem 1rem' }
const label = { fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)' }
const th = { textAlign: 'right', padding: '4px 8px', fontSize: '0.64rem', color: 'var(--text-dim-2)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5 }
const thl = { ...th, textAlign: 'left' }
const td = { padding: '4px 8px', fontSize: '0.8rem', textAlign: 'right', fontVariantNumeric: 'tabular-nums' }
const tdl = { ...td, textAlign: 'left' }
const dim = { color: 'var(--text-dim-2)' }
const sub = { ...dim, fontSize: '0.72rem', marginLeft: 6 }

function n(v, d = 2) {
  if (v == null || Number.isNaN(Number(v))) return '--'
  return Number(v).toFixed(d)
}
function signed(v, d = 2) {
  if (v == null) return '--'
  return `${v > 0 ? '+' : ''}${Number(v).toFixed(d)}`
}
function ordinal(v) {
  if (v == null) return '--'
  const k = Math.round(v)
  const t = k % 100 >= 10 && k % 100 <= 20 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[k % 10] || 'th')
  return `${k}${t}`
}

const RANGES = [{ k: '1y', y: 1 }, { k: '5y', y: 5 }, { k: '10y', y: 10 }]

function sliceYears(h, years) {
  if (!h?.dates?.length) return { x: [], y: [] }
  const end = new Date(h.dates[h.dates.length - 1])
  const start = new Date(end)
  start.setFullYear(start.getFullYear() - years)
  const i0 = Math.max(0, h.dates.findIndex(d => new Date(d) >= start))
  return { x: h.dates.slice(i0), y: h.values.slice(i0) }
}

function RangeButtons({ value, onChange }) {
  return (
    <div style={{ display: 'flex', gap: 4 }}>
      {RANGES.map(r => (
        <button key={r.k} onClick={() => onChange(r.k)} style={{
          background: value === r.k ? 'var(--accent)' : 'transparent', color: value === r.k ? '#fff' : 'var(--text-dim)',
          border: '1px solid var(--grid-line)', borderRadius: 4, fontSize: '0.7rem', padding: '1px 7px', cursor: 'pointer',
        }}>{r.k}</button>
      ))}
    </div>
  )
}

function HelpButton({ onClick, title }) {
  return (
    <button onClick={onClick} title={title} aria-label={title} style={{
      background: 'none', border: '1px solid var(--grid-line)', borderRadius: '50%', width: 18, height: 18, padding: 0,
      fontSize: '0.66rem', lineHeight: '16px', color: 'var(--text-dim)', cursor: 'pointer', marginLeft: 6,
    }}>?</button>
  )
}

// Hidden help: a closed-by-default explainer under a card.
function Reveal({ title, children }) {
  const [open, setOpen] = useState(false)
  return (
    <div style={{ marginTop: 6 }}>
      <button onClick={() => setOpen(v => !v)} aria-expanded={open}
        style={{ background: 'none', border: 'none', color: 'var(--accent)', cursor: 'pointer', padding: 0, fontSize: '0.78rem', textAlign: 'left' }}>
        {open ? '▾' : '▸'} {title}
      </button>
      {open && (
        <div style={{ fontSize: '0.8rem', lineHeight: 1.55, color: 'var(--text)', background: 'rgba(128,128,128,0.08)', border: '1px solid var(--grid-line)', borderRadius: 6, padding: '0.5rem 0.9rem', marginTop: 6 }}>
          {children}
        </div>
      )}
    </div>
  )
}
const hp = { margin: '0.35rem 0' }
const hul = { paddingLeft: '1.2rem', margin: '0.35rem 0' }

const RATIO_HELP = {
  'VIX / VIX3M': (
    <>
      <p style={hp}><strong>What it is:</strong> 30-day expected volatility divided by 3-month expected volatility, each trading day. It is the single best summary of the curve&apos;s shape.</p>
      <ul style={hul}>
        <li><strong>Below 0.85</strong> - calm, steep contango: the market sees little near-term risk.</li>
        <li><strong>0.85-0.95</strong> - normal. Most days sit here.</li>
        <li><strong>0.95-1.00</strong> - flattening: near-term worry is catching up with longer-term worry.</li>
        <li><strong>Above the red 1.00 line</strong> - inverted: traders pay more for protection over the next month than over three. This happens in selloffs and usually does not last long; spikes above 1.0 have often come near short-term lows, and a drop back under 1.0 often marks the stress easing.</li>
      </ul>
      <p style={hp}>The white dot is today. Use 1y / 5y / 10y to compare today with past episodes (for example 2020 and 2022).</p>
    </>
  ),
  'VIX9D / VIX': (
    <>
      <p style={hp}><strong>What it is:</strong> 9-day expected volatility divided by 30-day expected volatility - the very front of the curve.</p>
      <ul style={hul}>
        <li>Usually below 1: the next week is expected to be calmer than the next month.</li>
        <li><strong>Above the red 1.00 line</strong> the market is pricing a bumpy next week or two - often around an event (Fed meeting, CPI, earnings from the largest companies) or during a sharp drop.</li>
        <li>About <strong>1.05 or higher</strong> the summary flags stress building in the next week or two.</li>
      </ul>
      <p style={hp}>It is noisier than VIX / VIX3M and reacts first: it often turns before the longer ratio does, and it falls back quickly once an event passes.</p>
    </>
  ),
}

// A history line with a dashed reference level and the latest point marked.
function useHistoryChart({ history, refLine, refText, height = 260, digits = 2 }) {
  const [range, setRange] = useState('1y')
  const s = useMemo(() => sliceYears(history, RANGES.find(r => r.k === range).y), [history, range])
  const lastX = s.x[s.x.length - 1]
  const lastY = s.y[s.y.length - 1]
  return { range, setRange, plot: (
    <Plot
      data={[
        { x: s.x, y: s.y, type: 'scatter', mode: 'lines', line: { color: LINE, width: 1.4 }, hovertemplate: `%{y:.${digits}f}<extra></extra>`, showlegend: false },
        { x: [lastX], y: [lastY], type: 'scatter', mode: 'markers', marker: { color: '#fff', size: 8 }, hovertemplate: `Now %{y:.${digits}f}<extra></extra>`, showlegend: false },
      ]}
      layout={{
        height, margin: { t: 10, b: 30, l: 50, r: 15 }, hovermode: 'x unified',
        yaxis: { zeroline: false },
        shapes: [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: refLine, y1: refLine, line: { color: NEG, dash: 'dash', width: 1 } }],
        annotations: [{ xref: 'paper', x: 1, y: refLine, yanchor: 'bottom', xanchor: 'right', text: refText, showarrow: false, font: { size: 10, color: '#90a4ae' } }],
      }}
      config={{ responsive: true, displayModeBar: false }}
      style={{ width: '100%', height }}
      useResizeHandler
    />
  ) }
}

function RatioCard({ title, ratio, refText }) {
  const chart = useHistoryChart({ history: ratio?.history, refLine: 1, refText })
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={label}>{title}</div>
        <RangeButtons value={chart.range} onChange={chart.setRange} />
      </div>
      {ratio ? chart.plot : <p style={{ ...dim, fontSize: '0.8rem' }}>No history available.</p>}
      {RATIO_HELP[title] && <Reveal title="What this chart shows">{RATIO_HELP[title]}</Reveal>}
    </div>
  )
}

// ─── Summary ────────────────────────────────────────────────────────────────

function Summary({ s }) {
  const color = STATE_COLOR[s.state] || 'var(--grid-line)'
  return (
    <div style={{ ...panel, borderLeft: `3px solid ${color}`, marginBottom: '0.75rem' }}>
      <div style={{ fontSize: '1rem', fontWeight: 800 }}>
        <span style={{ color }}>{s.title}</span>
        {s.state_text && <span style={{ fontWeight: 400, fontSize: '0.8rem', ...dim }}> · {s.state_text}</span>}
      </div>
      {s.line1 && <div style={{ fontSize: '0.8rem', color: 'var(--text-dim)', marginTop: 4 }}>{s.line1}</div>}
      {s.line2 && <div style={{ fontSize: '0.8rem', color: 'var(--text-dim)', marginTop: 2 }}>{s.line2}</div>}
      {(s.flags || []).map(f => <div key={f} style={{ fontSize: '0.78rem', color: '#ffd54f', marginTop: 4 }}>{f}</div>)}
      <Reveal title="What VIX is, where this data comes from, and how to read this page">
        <p style={hp}><strong>VIX</strong> is the CBOE&apos;s measure of how much the S&amp;P 500 is expected to move over the next 30 days, worked out from S&amp;P 500 option prices and quoted in annualized percentage points. A VIX of 20 implies a typical move of about 20 ÷ √12 ≈ 5.8% over the month. It rises when investors pay up for protection, so it usually jumps when stocks fall.</p>
        <p style={hp}><strong>The family:</strong> the CBOE publishes the same calculation over other horizons - <strong>VIX9D</strong> (9 days), <strong>VIX3M</strong> (3 months) and <strong>VIX6M</strong> (6 months). Lining them up gives the <em>term structure</em>, or curve.</p>
        <ul style={hul}>
          <li><strong>Upward-sloping (contango)</strong> is normal: more time means more can go wrong, so longer horizons price higher.</li>
          <li><strong>Flat or inverted (backwardation)</strong> means fear is concentrated in the near term - typical of selloffs.</li>
        </ul>
        <p style={hp}><strong>The headline</strong> combines the curve state (from VIX ÷ VIX3M) with the VIX level: under 15 low, 15-20 normal, 20-30 elevated, 30+ high. Yellow lines below it flag near-term stress or realized volatility running above implied.</p>
        <p style={hp}><strong>Data:</strong> daily index closes from Yahoo Finance, back to 2011 so 10-year percentiles are possible. During market hours the latest value is the live index level. The SPX skew comes from the S&amp;P 500 option chain on Yahoo. The page is cached for 10 minutes; Refresh fetches again.</p>
        <p style={hp}><strong>Percentiles</strong> (&quot;84th&quot;) mean today&apos;s value is higher than 84% of the trading days in that window - 1 year or 10 years.</p>
        <p style={{ ...hp, ...dim }}>Describes conditions only - not a recommendation to buy, sell or reposition anything.</p>
      </Reveal>
    </div>
  )
}

// ─── Term structure + levels ────────────────────────────────────────────────

// Shape of one curve [VIX9D, VIX, VIX3M, VIX6M]. The main call is VIX vs VIX3M
// (the 30-day vs 3-month comparison the VIX futures market trades on);
// the 9-day and 6-month ends add a note when they disagree.
function curveShape(pts) {
  const [v9, v, v3, v6] = pts || []
  if (v == null || v3 == null) return null
  const slope = v3 - v
  if (slope > 0) {
    const frontInverted = v9 != null && v9 > v
    return frontInverted
      ? { name: 'Contango', slope, color: '#ffb74d', text: 'longer horizons priced higher, but the front end is in backwardation - VIX9D is above VIX, so the next week or two is priced as the riskiest stretch' }
      : { name: 'Contango', slope, color: POS, text: v6 != null && v6 < v3 ? 'upward slope out to 3 months, flattening beyond - the normal, calm shape' : 'each longer horizon is priced higher - the normal, calm shape' }
  }
  return {
    name: 'Backwardation', slope, color: NEG,
    text: v6 != null && v6 > v3
      ? '30-day fear is priced above 3-month fear (typical of selloffs); the 6-month end still slopes up'
      : 'near-term fear is priced above longer-term fear across the curve - typical of selloffs',
  }
}

function TermStructure({ curve }) {
  const all = [...curve.now, ...curve.prior, ...curve.week, ...curve.month].filter(v => v != null)
  const lo = Math.min(...all)
  const hi = Math.max(...all)
  const pad = Math.max(1, (hi - lo) * 0.15)
  const dash = (name, y, color, d) => ({ x: curve.labels, y, type: 'scatter', mode: 'lines', name, line: { color, dash: d, width: 1.5 }, hovertemplate: `%{y:.2f}<extra>${name}</extra>` })
  const shape = curveShape(curve.now)
  const before = curveShape(curve.prior)
  return (
    <div style={panel}>
      <div style={label}>Term structure</div>
      {shape && (
        <div style={{ marginTop: 6 }}>
          <span style={{ display: 'inline-block', padding: '2px 10px', borderRadius: 4, fontWeight: 800, fontSize: '0.9rem', color: shape.color, background: `${shape.color}22`, border: `1px solid ${shape.color}` }}>
            {shape.name}
          </span>
          <span style={{ fontSize: '0.78rem', marginLeft: 8 }}>{shape.text}</span>
          <div style={{ fontSize: '0.72rem', ...dim, marginTop: 3 }}>
            Now line · VIX3M − VIX {signed(shape.slope)} pts
            {before && <> · prior close: {before.name.toLowerCase()} ({signed(before.slope)} pts)</>}
          </div>
        </div>
      )}
      <Plot
        data={[
          dash('1 month ago', curve.month, '#9575cd', 'dot'),
          dash('1 week ago', curve.week, LINE, 'dash'),
          dash('Prior close', curve.prior, '#90a4ae', 'dashdot'),
          { x: curve.labels, y: curve.now, type: 'scatter', mode: 'lines+markers+text', name: 'Now', line: { color: '#ffffff', width: 2.5 }, marker: { size: 8 },
            text: curve.now.map(v => (v == null ? '' : v.toFixed(2))), textposition: 'top center', textfont: { size: 13 }, cliponaxis: false,
            hovertemplate: '%{y:.2f}<extra>Now</extra>' },
        ]}
        layout={{
          height: 330, margin: { t: 25, b: 70, l: 45, r: 25 }, hovermode: 'x unified',
          yaxis: { range: [lo - pad, hi + pad * 1.5], zeroline: false },
          legend: { orientation: 'h', y: -0.2 },
        }}
        config={{ responsive: true, displayModeBar: false }}
        style={{ width: '100%', height: 330 }}
        useResizeHandler
      />
      <Reveal title="How to read the curve">
        <p style={hp}>Each point is one volatility index, ordered by horizon: 9 days, 30 days, 3 months, 6 months. The height is the annualized move the options market expects over that horizon.</p>
        <ul style={hul}>
          <li><strong>White line, labelled</strong> - now. The dashed lines show the same curve at the prior close, 1 week ago and 1 month ago, so you can see how it has shifted.</li>
          <li><strong>Rising left to right</strong> (contango) is the normal, calm shape.</li>
          <li><strong>Flat, or the left end above the right</strong> (backwardation) means near-term fear dominates. A left end that sticks up - VIX9D above VIX - points to stress in the next week or two.</li>
          <li><strong>Whole curve higher</strong> than a week ago means fear rose across all horizons; <strong>only the front rising</strong> means the worry is short-term.</li>
          <li>When a selloff ends the front usually falls fastest and the curve steepens back into contango.</li>
        </ul>
      </Reveal>
    </div>
  )
}

function Levels({ levels, ratios }) {
  const rows = [ratios.vix_vix3m, ratios.vix9d_vix].filter(Boolean)
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Levels</div>
        <div style={{ fontSize: '0.68rem', ...dim }}>percentile vs 1 year / 10 years</div>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 6 }}>
        <thead><tr><th style={thl}>Index</th><th style={th}>Now</th><th style={th}>vs close</th><th style={th}>1y</th><th style={th}>10y</th><th style={th}>Src</th></tr></thead>
        <tbody>
          {levels.map(r => (
            <tr key={r.key}>
              <td style={tdl}><strong>{r.key}</strong><span style={sub}>{r.horizon}</span></td>
              <td style={{ ...td, fontWeight: 700 }}>{n(r.now)}</td>
              <td style={{ ...td, color: r.chg == null ? undefined : r.chg > 0 ? NEG : POS }}>{signed(r.chg)}</td>
              <td style={td}>{ordinal(r.pct_1y)}</td>
              <td style={td}>{ordinal(r.pct_10y)}</td>
              <td style={{ ...td, ...dim }}>{r.source}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 14 }}>
        <thead><tr><th style={thl}>Ratio</th><th style={th}>Now</th><th style={th}>1y pct</th><th style={th}>10y pct</th></tr></thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.label}>
              <td style={tdl}><strong>{r.label}</strong><span style={sub}>{r.note}</span></td>
              <td style={{ ...td, fontWeight: 700 }}>{n(r.now)}</td>
              <td style={td}>{ordinal(r.pct_1y)}</td>
              <td style={td}>{ordinal(r.pct_10y)}</td>
            </tr>
          ))}
          {ratios.slope && (
            <tr>
              <td style={tdl}><strong>{ratios.slope.label}</strong><span style={sub}>{ratios.slope.note}</span></td>
              <td style={{ ...td, fontWeight: 700 }}>{signed(ratios.slope.now)}</td>
              <td style={td} /><td style={td} />
            </tr>
          )}
        </tbody>
      </table>
      <p style={{ fontSize: '0.72rem', ...dim, margin: '10px 0 0' }}>
        VIX / VIX3M was 1.00 or higher (inverted) on {ratios.days_inverted} of the last {ratios.days_counted} trading days.
      </p>
      <Reveal title="What these numbers mean">
        <ul style={hul}>
          <li><strong>Now</strong> - the latest value (live in market hours, otherwise the last close).</li>
          <li><strong>vs close</strong> - change from the previous close, in volatility points. Red means up: rising volatility usually goes with falling stocks.</li>
          <li><strong>1y / 10y</strong> - percentile of today&apos;s level within the last 1 or 10 years. The 1-year view shows how unusual today is lately; the 10-year view includes crises like 2020 and 2022, so it reads lower.</li>
          <li><strong>VIX / VIX3M</strong> - curve shape; 1.00 or more is inverted.</li>
          <li><strong>VIX9D / VIX</strong> - the front end; above 1 means the next week or two is priced as the riskiest stretch.</li>
          <li><strong>VIX6M − VIX</strong> - curve slope in points. Positive is the normal upward slope; negative means the curve is inverted across six months.</li>
          <li><strong>Days inverted</strong> - how often the curve was inverted in the last year; a handful is normal, dozens points to a stressed year.</li>
        </ul>
      </Reveal>
    </div>
  )
}

// ─── Volatility premium ─────────────────────────────────────────────────────

function Premium({ p, onHelp }) {
  const chart = useHistoryChart({ history: p?.history, refLine: 0, refText: 'below 0 = realized above implied', digits: 1 })
  if (!p) return <div style={panel}><div style={label}>Volatility premium</div><p style={{ ...dim, fontSize: '0.8rem' }}>Unavailable.</p></div>
  const rows = [
    ['VIX', 'implied, next 30 days', n(p.vix), null, null],
    ['S&P 500 realized', `last 21 trading days`, n(p.realized), null, null],
    ['Premium', 'implied − realized, vol points', <span style={{ color: p.premium < 0 ? NEG : undefined }}>{signed(p.premium, 1)}</span>, ordinal(p.pct_1y), ordinal(p.pct_10y)],
    ['10-year average premium', '', signed(p.avg_10y, 1), null, null],
    ['Days below zero, last year', '', p.days_below_zero, null, null],
  ]
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center' }}><div style={label}>Volatility premium</div><HelpButton onClick={onHelp} title="About these readings" /></div>
        <div style={{ fontSize: '0.68rem', ...dim }}>what option sellers are paid over what the index has delivered</div>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 6 }}>
        <thead><tr><th style={thl}>Reading</th><th style={th}>Now</th><th style={th}>1y pct</th><th style={th}>10y pct</th></tr></thead>
        <tbody>
          {rows.map(([a, b, v, p1, p10]) => (
            <tr key={a}>
              <td style={tdl}><strong>{a}</strong>{b && <span style={sub}>{b}</span>}</td>
              <td style={{ ...td, fontWeight: 700 }}>{v}</td>
              <td style={td}>{p1}</td>
              <td style={td}>{p10}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 12 }}>
        <div style={label}>Premium history</div>
        <RangeButtons value={chart.range} onChange={chart.setRange} />
      </div>
      {chart.plot}
      <Reveal title="What the premium and its chart show">
        <p style={hp}><strong>Implied vs realized:</strong> VIX is what options price the S&amp;P 500 to move over the next 30 days. <strong>Realized</strong> volatility is how much it actually moved over the last 21 trading days (the standard deviation of daily returns, annualized). The <strong>premium</strong> is the gap between them, in volatility points.</p>
        <ul style={hul}>
          <li><strong>Positive</strong> (most of the time, about +3 to +4 on average) - option buyers pay more than recent movement justifies. That is the insurance premium option sellers collect.</li>
          <li><strong>High percentile</strong> - options look expensive against recent calm.</li>
          <li><strong>Near or below zero</strong> (the red dashed line) - the index is already moving as much as, or more than, options imply. This is typical during and just after selloffs; the chart&apos;s deep dips mark those episodes.</li>
          <li><strong>Days below zero</strong> counts how often that happened over the last year.</li>
        </ul>
        <p style={hp}>Because realized volatility looks back 21 days, the premium lags turns: after a crash it can stay negative for a while even as conditions calm, and it turns positive again as the big moves roll out of the window.</p>
      </Reveal>
    </div>
  )
}

// ─── Skew and tail pricing ──────────────────────────────────────────────────

function SkewTail({ skew, log, tail, marketOpen, onHelp }) {
  const logged = log?.observations || 0
  const skewPct = log?.rank != null ? ordinal(log.rank) : `${logged} day${logged === 1 ? '' : 's'} logged`
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center' }}><div style={label}>Skew and tail pricing</div><HelpButton onClick={onHelp} title="About these readings" /></div>
        <div style={{ fontSize: '0.68rem', ...dim }}>how much extra is charged for downside protection</div>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 6 }}>
        <thead><tr><th style={thl}>Reading</th><th style={th}>Now</th><th style={th}>1y pct</th><th style={th}>10y pct</th></tr></thead>
        <tbody>
          <tr>
            <td style={tdl}><strong>SPX put skew</strong><span style={sub}>25Δ put − 25Δ call, vol points</span></td>
            <td style={{ ...td, fontWeight: 700 }}>{skew ? signed(skew.skew, 1) : '--'}</td>
            <td style={td}>{skew ? skewPct : ''}</td>
            <td style={{ ...td, ...dim }}>{skew ? 'not available' : ''}</td>
          </tr>
          {skew && (
            <>
              <tr>
                <td style={tdl}><strong>25Δ put · at the money · 25Δ call</strong><span style={sub}>implied vol</span></td>
                <td style={td} colSpan={3}>{n(skew.put_25_iv)} · {n(skew.atm_iv)} · {n(skew.call_25_iv)}</td>
              </tr>
              <tr>
                <td style={tdl}><strong>25Δ put ÷ at the money</strong></td>
                <td style={{ ...td, fontWeight: 700 }}>{n(skew.put_atm_ratio)}</td>
                <td style={{ ...td, ...dim }} colSpan={2}>strikes {skew.put_strike?.toLocaleString() ?? '--'} / {skew.call_strike?.toLocaleString() ?? '--'}</td>
              </tr>
              <tr>
                <td style={tdl}><strong>Measured on</strong></td>
                <td style={td} colSpan={3}>
                  {skew.expiration} · {skew.dte} days · {skew.source}
                  <span style={sub}>{skew.live ? 'live quotes' : 'market closed, last quotes'}</span>
                </td>
              </tr>
            </>
          )}
          {tail.skew_index && (
            <tr>
              <td style={tdl}><strong>CBOE SKEW index</strong><span style={sub}>tail-risk pricing, ~100-170</span></td>
              <td style={{ ...td, fontWeight: 700 }}>{n(tail.skew_index.now)}</td>
              <td style={td}>{ordinal(tail.skew_index.pct_1y)}</td>
              <td style={td}>{ordinal(tail.skew_index.pct_10y)}</td>
            </tr>
          )}
          {tail.vvix && (
            <tr>
              <td style={tdl}><strong>VVIX</strong><span style={sub}>volatility of VIX</span></td>
              <td style={{ ...td, fontWeight: 700 }}>{n(tail.vvix.now)}</td>
              <td style={td}>{ordinal(tail.vvix.pct_1y)}</td>
              <td style={td}>{ordinal(tail.vvix.pct_10y)}</td>
            </tr>
          )}
          {tail.vvix_vix != null && (
            <tr>
              <td style={tdl}><strong>VVIX ÷ VIX</strong></td>
              <td style={{ ...td, fontWeight: 700 }}>{n(tail.vvix_vix)}</td>
              <td style={td} /><td style={td} />
            </tr>
          )}
        </tbody>
      </table>
      {!skew && <p style={{ fontSize: '0.76rem', color: '#ffd54f', margin: '8px 0 0' }}>The S&amp;P 500 option chain could not be read just now, so the put skew is missing. Try Refresh.</p>}
      <p style={{ fontSize: '0.74rem', margin: '10px 0 0' }}>
        The SPX skew reading has no free history, so the app logs it itself once a day in market hours; its percentile appears after {log?.needed || 20} logged days.
        {!marketOpen && <span style={dim}> The market is closed now, so this reading is not being logged.</span>}
      </p>
      <Reveal title="What each reading means">
        <ul style={hul}>
          <li><strong>SPX put skew</strong> - implied volatility of the 25-delta put minus the 25-delta call, on the S&amp;P 500 expiration nearest 30 days. A 25-delta option is roughly one with a 1-in-4 chance of finishing in the money - a common &quot;moderately out of the money&quot; reference. Puts almost always cost more (skew is positive); a larger number means heavier demand for downside protection.</li>
          <li><strong>25Δ put · at the money · 25Δ call</strong> - the three implied volatilities the skew is built from, with the strikes they correspond to. <strong>Put ÷ at the money</strong> above about 1.1 is a steep smile.</li>
          <li><strong>Measured on</strong> - which expiration was used. Outside market hours the last trades are used and can be stale, so they are not saved to the log.</li>
          <li><strong>CBOE SKEW index</strong> - the exchange&apos;s gauge of how expensive far-out-of-the-money puts are (tail risk). About 100-125 is low, above about 145 elevated. It often runs high in calm, rising markets as investors hedge against a crash, so it is not a timing signal on its own.</li>
          <li><strong>VVIX</strong> - the volatility of VIX itself (around 80-100 is typical). A rising VVIX while VIX is still quiet means demand for VIX calls is building.</li>
          <li><strong>VVIX ÷ VIX</strong> - high values (about 5-6) mean VIX is low but hedging demand for it is not; low values mean VIX has already spiked.</li>
        </ul>
      </Reveal>
    </div>
  )
}

// ─── Help ───────────────────────────────────────────────────────────────────

function HelpModal({ onClose }) {
  useEffect(() => {
    const onKey = e => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  const h = { ...label, marginTop: 14, marginBottom: 4 }
  const li = { marginBottom: 6 }
  return (
    <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.55)', zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <div role="dialog" aria-modal="true" aria-labelledby="vix-help-title" onClick={e => e.stopPropagation()}
        style={{ ...panel, background: 'var(--card-bg, #121a2b)', maxWidth: 640, maxHeight: '85vh', overflowY: 'auto', padding: '1.1rem 1.4rem', fontSize: '0.84rem', lineHeight: 1.5 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'start' }}>
          <div>
            <div id="vix-help-title" style={{ fontSize: '1.05rem', fontWeight: 700 }}>Volatility premium, skew and tail pricing</div>
            <div style={{ fontSize: '0.74rem', ...dim }}>VIX tab, lower cards</div>
          </div>
          <button onClick={onClose} aria-label="Close" style={{ background: 'none', border: 'none', color: 'var(--text-dim)', fontSize: '1.1rem', cursor: 'pointer' }}>×</button>
        </div>
        <div style={h}>What it is</div>
        <p style={{ margin: 0 }}>Three readings the VIX curve does not show: how far implied volatility sits above what the index has actually delivered, how much more downside options cost than upside ones, and how the market prices extreme moves.</p>
        <div style={h}>How to read it</div>
        <ul style={{ paddingLeft: '1.2rem', margin: 0 }}>
          <li style={li}><strong>Volatility premium</strong> = VIX minus the S&amp;P 500&apos;s realized volatility over the last 21 trading days. It is positive most of the time. A high percentile means options are priced richly against recent movement; near or below zero means the index is already moving as much as options imply, which is typical during selloffs.</li>
          <li style={li}><strong>SPX put skew</strong> = implied volatility of the 25-delta put minus the 25-delta call, on the expiration nearest 30 days. A larger number means downside protection is in heavier demand than upside.</li>
          <li style={li}><strong>CBOE SKEW index</strong>: the exchange&apos;s measure of how far-out-of-the-money puts are priced. Around 100-125 is low, above about 145 is elevated. It often runs high in calm, rising markets.</li>
          <li style={li}><strong>VVIX</strong> is the volatility of VIX itself. A rising VVIX with a quiet VIX means demand for VIX options is building.</li>
        </ul>
        <div style={h}>The curve</div>
        <p style={{ margin: 0 }}>VIX / VIX3M under 0.85 is calm (steep contango), 0.85-0.95 normal, 0.95-1.00 flattening, and 1.00 or more inverted - near-term fear priced above 3-month fear, typical of selloffs. VIX9D 5% or more above VIX flags stress building in the next week or two.</p>
        <div style={h}>Keep in mind</div>
        <ul style={{ paddingLeft: '1.2rem', margin: 0 }}>
          <li style={li}>The premium compares a forward-looking number (VIX) with a backward-looking one (realized), so it lags turns.</li>
          <li style={li}>The SPX skew reading has no free history. The app logs one reading per trading day while the market is open, and shows a percentile after 20 logged days.</li>
          <li style={li}>Outside market hours the skew uses the last trades in the chain, which can be stale; the log only saves readings taken in market hours.</li>
          <li style={li}>Context only: none of these readings votes in the Risk Consensus.</li>
        </ul>
        <p style={{ fontSize: '0.74rem', ...dim, margin: '12px 0 0' }}>Describes conditions only - not a recommendation to buy, sell or reposition anything.</p>
      </div>
    </div>
  )
}

// ─── Main tab ───────────────────────────────────────────────────────────────

export default function VixTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)
  const [help, setHelp] = useState(false)

  const load = useCallback((force = false) => {
    setLoading(true)
    setError(null)
    pf('/api/macro/vix', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ force }),
    })
      .then(r => r.json())
      .then(d => { if (d.error) setError(d.error); else setData(d) })
      .catch(e => setError(e.message))
      .finally(() => setLoading(false))
  }, [pf])

  useEffect(() => { load(false) }, [load])

  if (!data) {
    return (
      <div className="card" style={{ padding: '2.5rem 1.25rem', textAlign: 'center', color: 'var(--text-dim)' }}>
        {error ? (
          <>
            <span style={{ color: 'var(--neg-2)' }}>Could not build the VIX view: {error}</span>
            <div style={{ marginTop: 8 }}><button className="btn btn-primary" onClick={() => load(false)}>Retry</button></div>
          </>
        ) : (
          <div role="status" aria-live="polite" data-busy-label-off style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.9rem' }}>
            <span className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} aria-hidden="true" />
            <div style={{ fontSize: '0.95rem', color: 'var(--text)' }}>Loading the VIX curve...</div>
            <div style={{ fontSize: '0.78rem' }}>Fetches volatility indexes and one S&amp;P 500 option chain; cached for 10 minutes.</div>
          </div>
        )}
      </div>
    )
  }

  const grid = { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(440px, 1fr))', gap: '0.75rem', marginBottom: '0.75rem' }
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 8, fontSize: '0.72rem', ...dim, marginBottom: 6 }}>
        Data through {data.as_of} · built {data.generated_at}
        <button className="btn btn-secondary" style={{ fontSize: '0.72rem', padding: '2px 10px' }} disabled={loading} onClick={() => load(true)}>
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>
      {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem', marginBottom: 6 }}>{error}</div>}
      <Summary s={data.summary} />
      <div style={grid}>
        <TermStructure curve={data.curve} />
        <Levels levels={data.levels} ratios={data.ratios} />
      </div>
      <div style={grid}>
        <RatioCard title="VIX / VIX3M" ratio={data.ratios.vix_vix3m} refText="1.00 = inverted" />
        <RatioCard title="VIX9D / VIX" ratio={data.ratios.vix9d_vix} refText="1.00 = near-term stress" />
      </div>
      <div style={grid}>
        <Premium p={data.premium} onHelp={() => setHelp(true)} />
        <SkewTail skew={data.spx_skew} log={data.skew_log} tail={data.tail} marketOpen={data.market_open} onHelp={() => setHelp(true)} />
      </div>
      <p style={{ fontSize: '0.72rem', ...dim }}>
        States from VIX ÷ VIX3M: under 0.85 calm (steep contango), 0.85-0.95 normal, 0.95-1.00 flattening, 1.00 or more inverted - near-term fear
        priced above 3-month fear, typical of selloffs. VIX9D above VIX by 5%+ flags stress building in the next week or two. Index history from
        Yahoo Finance; SPX skew solved from the Yahoo option chain. Describes conditions only - not advice to buy, sell or change anything.
      </p>
      {help && <HelpModal onClose={() => setHelp(false)} />}
    </div>
  )
}

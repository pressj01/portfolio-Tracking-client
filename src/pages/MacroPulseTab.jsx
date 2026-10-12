import React, { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import Plot from '../components/ThemedPlot'
import FullChartModal, { ChartLink } from '../components/FullChartModal'
import YieldCurveExplainer from '../components/YieldCurveExplainer'
import RecessionSignals, { CreditStress } from '../components/MacroLongView'
import { formatMacroDate } from '../utils/macroHistory'
import { signedValue } from '../utils/signedPercent'

// Macro Pulse tab: monthly growth/inflation regime, asset trend cards, a weekly
// market-priced cross-check and the Treasury curve. Computed by
// /api/macro/pulse (backend/macro_pulse.py); this file only draws.

const QUAD = {
  1: { name: 'Goldilocks', color: '#4caf50', g: 'up', i: 'down' },
  2: { name: 'Reflation', color: '#ff9800', g: 'up', i: 'up' },
  3: { name: 'Stagflation', color: '#ef5350', g: 'down', i: 'up' },
  4: { name: 'Deflation', color: '#42a5f5', g: 'down', i: 'down' },
}
const TREND_COLOR = { Bullish: '#4caf50', Neutral: '#9575cd', Bearish: '#ef5350' }
const POS = '#81c784'
const NEG = '#ef9a9a'

const panel = { background: 'var(--p-0e1525)', border: '1px solid var(--grid-line)', borderRadius: 8, padding: '0.75rem 1rem' }
const label = { fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)' }
const th = { textAlign: 'right', padding: '4px 8px', fontSize: '0.64rem', color: 'var(--text-dim-2)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5 }
const td = { padding: '4px 8px', fontSize: '0.8rem', textAlign: 'right', fontVariantNumeric: 'tabular-nums' }
const tdl = { ...td, textAlign: 'left' }
const dim = { color: 'var(--text-dim-2)' }

function n(v, d = 2, suffix = '') {
  if (v == null || Number.isNaN(Number(v))) return '--'
  return `${Number(v).toFixed(d)}${suffix}`
}
function signed(v, d = 0, suffix = '') {
  if (v == null) return '--'
  return `${v > 0 ? '+' : ''}${Number(v).toFixed(d)}${suffix}`
}
function ordinal(v) {
  if (v == null) return '--'
  const k = Math.round(v)
  const t = k % 100 >= 10 && k % 100 <= 20 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[k % 10] || 'th')
  return `${k}${t}`
}
const arrow = d => (d === 'up' ? '▲' : '▼')

// ─── Monthly regime ─────────────────────────────────────────────────────────

function RegimePanel({ regime }) {
  if (!regime) {
    return <div style={panel}><div style={label}>Growth / inflation regime</div><p style={{ ...dim, fontSize: '0.8rem' }}>Needs a FRED key (Settings) for the economic data.</p></div>
  }
  const cell = q => {
    const s = QUAD[q]
    const on = regime.quadrant === q
    return (
      <div key={q} style={{
        padding: '10px 12px', borderRadius: 6, minHeight: 54,
        border: on ? `2px solid ${s.color}` : '1px solid transparent',
        background: on ? `${s.color}1f` : 'rgba(128,128,128,0.06)', opacity: on ? 1 : 0.6,
      }}>
        <div style={{ fontWeight: 700, color: s.color }}>{s.name}</div>
        <div style={{ fontSize: '0.68rem', ...dim }}>growth {arrow(s.g)} · inflation {arrow(s.i)}</div>
      </div>
    )
  }
  const hist = regime.history || []
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Growth / inflation regime</div>
        <div style={{ fontSize: '0.7rem', ...dim }}>{regime.data_month ? `${regime.data_month} data` : ''}</div>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: '14px 1fr 1fr', gap: 6, marginTop: 8, alignItems: 'stretch' }}>
        <div style={{ gridRow: '1 / span 2', writingMode: 'vertical-rl', transform: 'rotate(180deg)', fontSize: '0.62rem', ...dim, textAlign: 'center' }}>Growth →</div>
        {cell(1)}{cell(2)}{cell(4)}{cell(3)}
      </div>
      <div style={{ textAlign: 'center', fontSize: '0.62rem', ...dim, marginTop: 2 }}>Inflation →</div>
      <div style={{ fontSize: '0.82rem', marginTop: 8 }}>
        <strong style={{ color: QUAD[regime.quadrant].color }}>{regime.name}</strong> {regime.text}
        {regime.changed && regime.previous_name && <> · <strong>changed from {regime.previous_name}</strong> last month</>}
        {!regime.changed && regime.previous_name && <span style={dim}> · same as last month</span>}
      </div>
      <div style={{ fontSize: '0.74rem', color: 'var(--text-dim)', marginTop: 2 }}>
        Growth: {regime.growth_up} of {regime.growth_n} indicators accelerating (score {signed(regime.growth_score, 2)}) · Inflation: {regime.inflation_up} of {regime.inflation_n} accelerating (score {signed(regime.inflation_score, 2)})
      </div>
      {hist.length > 0 && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: `repeat(${hist.length}, 1fr)`, gap: 2, marginTop: 8, height: 14 }}>
            {hist.map(h => <div key={h.month} title={`${h.month}: ${QUAD[h.quadrant]?.name}`} style={{ background: QUAD[h.quadrant]?.color, borderRadius: 2 }} />)}
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.62rem', ...dim, marginTop: 2 }}>
            <span>{hist[0].month}</span><span>last {hist.length} months</span><span>{hist[hist.length - 1].month}</span>
          </div>
        </>
      )}
      <div style={{ fontSize: '0.66rem', ...dim, marginTop: 4 }}>Same economic data as the Regime Quadrants tab.</div>
    </div>
  )
}

// ─── Asset trend cards ──────────────────────────────────────────────────────

function AssetCard({ a, onChart }) {
  const big = a.price >= 10000 ? a.price.toLocaleString(undefined, { maximumFractionDigits: 0 }) : n(a.price, 2)
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>{a.name} · <ChartLink ticker={a.ticker} label={a.ticker === 'BTC-USD' ? 'BTC' : a.ticker} onOpen={onChart} /></div>
        <div style={{ fontSize: '0.7rem', ...dim }}>{a.as_of}</div>
      </div>
      <div style={{ fontSize: '1.3rem', fontWeight: 800, color: TREND_COLOR[a.trend], marginTop: 4 }}>{a.trend}</div>
      <div style={{ display: 'flex', alignItems: 'baseline', gap: 10, flexWrap: 'wrap' }}>
        <span style={{ fontSize: '1.25rem', fontWeight: 700 }}>{big}</span>
        <span style={{ fontSize: '0.74rem', ...dim }}>
          1 mo <span style={{ color: a.chg_1m >= 0 ? POS : NEG }}>{signed(a.chg_1m, 1, '%')}</span> · 3 mo <span style={{ color: a.chg_3m >= 0 ? POS : NEG }}>{signed(a.chg_3m, 1, '%')}</span>
        </span>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 6 }}>
        <tbody>
          <tr>
            <td style={tdl}>50-day average</td>
            <td style={td}>{a.ma50 >= 10000 ? a.ma50.toLocaleString(undefined, { maximumFractionDigits: 0 }) : n(a.ma50, 2)} <span style={{ color: a.above_50 ? POS : NEG, fontSize: '0.72rem' }}>{a.above_50 ? 'above' : 'below'}</span></td>
          </tr>
          <tr>
            <td style={tdl}>200-day average</td>
            <td style={td}>{a.ma200 >= 10000 ? a.ma200.toLocaleString(undefined, { maximumFractionDigits: 0 }) : n(a.ma200, 2)} <span style={{ color: a.ma50_above_200 ? POS : NEG, fontSize: '0.72rem' }}>50d {a.ma50_above_200 ? 'above' : 'below'}</span></td>
          </tr>
          <tr>
            <td style={tdl}>Volatility (21-day)</td>
            <td style={td}>{n(a.vol21, 0, '%')} <span style={{ ...dim, fontSize: '0.72rem' }}>· {ordinal(a.vol_pct_1y)} pct of 1 yr</span></td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}

// ─── Weekly cross-check ─────────────────────────────────────────────────────

function TrailMap({ trail, quadrant }) {
  const W = 230
  const H = 200
  const pts = trail || []
  const ext = Math.max(1, ...pts.map(p => Math.abs(p.growth)), ...pts.map(p => Math.abs(p.inflation))) * 1.15
  const x = v => W / 2 + (v / ext) * (W / 2)
  const y = v => H / 2 - (v / ext) * (H / 2)
  const corner = { fontSize: 9, fill: 'var(--text-dim-2)' }
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ maxWidth: 260, background: 'rgba(128,128,128,0.06)', borderRadius: 6 }} role="img"
      aria-label="Market-priced growth and inflation over the last 26 weeks">
      <rect x={0} y={0} width={W / 2} height={H / 2} fill={`${QUAD[1].color}10`} />
      <rect x={W / 2} y={0} width={W / 2} height={H / 2} fill={`${QUAD[2].color}10`} />
      <rect x={0} y={H / 2} width={W / 2} height={H / 2} fill={`${QUAD[4].color}10`} />
      <rect x={W / 2} y={H / 2} width={W / 2} height={H / 2} fill={`${QUAD[3].color}10`} />
      <line x1={W / 2} y1={0} x2={W / 2} y2={H} stroke="var(--grid-line)" />
      <line x1={0} y1={H / 2} x2={W} y2={H / 2} stroke="var(--grid-line)" />
      <text x={4} y={11} style={corner}>Goldilocks</text>
      <text x={W - 4} y={11} textAnchor="end" style={corner}>Reflation</text>
      <text x={4} y={H - 4} style={corner}>Deflation</text>
      <text x={W - 4} y={H - 4} textAnchor="end" style={corner}>Stagflation</text>
      {pts.length > 1 && (
        <polyline fill="none" stroke="#cfd8dc" strokeWidth={1} opacity={0.7}
          points={pts.map(p => `${x(p.inflation)},${y(p.growth)}`).join(' ')} />
      )}
      {pts.map((p, i) => (
        <circle key={p.week} cx={x(p.inflation)} cy={y(p.growth)} r={i === pts.length - 1 ? 4.5 : 2}
          fill={i === pts.length - 1 ? '#42a5f5' : '#cfd8dc'} opacity={i === pts.length - 1 ? 1 : 0.4 + 0.6 * (i / pts.length)}>
          <title>{`${p.week}: growth ${p.growth}, inflation ${p.inflation}`}</title>
        </circle>
      ))}
      {quadrant && <title>{QUAD[quadrant].name}</title>}
    </svg>
  )
}

function CrossCheck({ cc }) {
  if (!cc) return null
  const q = QUAD[cc.quadrant]
  return (
    <div className="card" style={{ padding: '0.8rem 1rem', marginBottom: '0.75rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Market-priced cross-check · weekly</div>
        <div style={{ fontSize: '0.7rem', ...dim }}>week ending {cc.week}</div>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'minmax(180px, 260px) 1fr', gap: '1rem', marginTop: 8, alignItems: 'start' }}>
        <TrailMap trail={cc.trail} quadrant={cc.quadrant} />
        <div>
          <div style={{ fontSize: '0.9rem' }}>
            <strong style={{ color: q.color, fontSize: '1rem' }}>{q.name}</strong> {cc.text} · {cc.weeks_in_quadrant} week{cc.weeks_in_quadrant === 1 ? '' : 's'} in this quadrant
          </div>
          {cc.monthly_name && (
            <div style={{ fontSize: '0.78rem', marginTop: 4 }}>
              {cc.agrees_with_monthly
                ? <><strong style={{ color: POS }}>Agrees</strong> with the monthly data quadrant ({cc.monthly_name}).</>
                : <><strong style={{ color: '#ffb74d' }}>Disagrees</strong> <span style={{ color: 'var(--text-dim)' }}>with the monthly data quadrant ({cc.monthly_name}). Markets usually move before the monthly data confirms - or reverse if it doesn't.</span></>}
            </div>
          )}
          {cc.weak_axes?.length > 0 && (
            <div style={{ fontSize: '0.76rem', color: '#ffd54f', marginTop: 6 }}>
              {cc.weak_axes.map(a => a[0].toUpperCase() + a.slice(1)).join(' and ')} near zero - the quadrant call on that axis is weak.
            </div>
          )}
          <table style={{ borderCollapse: 'collapse', marginTop: 8, width: 'auto', minWidth: 420 }}>
            <thead><tr><th style={{ ...th, textAlign: 'left' }} /><th style={th}>Growth</th><th style={th}>Inflation</th><th style={{ ...th, textAlign: 'left' }}>Quadrant</th></tr></thead>
            <tbody>
              {(cc.table || []).map(r => (
                <tr key={r.label}>
                  <td style={tdl}>{r.label} <span style={{ ...dim, fontSize: '0.7rem' }}>{r.week}</span></td>
                  <td style={td}>{signed(r.growth, 2)}</td>
                  <td style={td}>{signed(r.inflation, 2)}</td>
                  <td style={{ ...tdl, color: QUAD[r.quadrant]?.color }}>{r.name}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 10 }}>
        <thead><tr><th style={{ ...th, textAlign: 'left' }}>Input</th><th style={{ ...th, textAlign: 'left' }}>Axis</th><th style={th}>13-week change</th><th style={th}>vs 10 yrs</th><th style={th}>Data</th></tr></thead>
        <tbody>
          {(cc.inputs || []).map(r => (
            <tr key={r.key} style={{ borderTop: '1px solid var(--grid-line)' }}>
              <td style={tdl}>{r.key === 'claims' ? <Link to="/macro-history?section=economy#macro-labor">{r.label}</Link> : r.label}{r.inverted && <span style={{ ...dim, fontSize: '0.7rem' }}> (inverted)</span>}</td>
              <td style={{ ...tdl, ...dim }}>{r.axis[0].toUpperCase() + r.axis.slice(1)}</td>
              <td style={td}>{r.kind === 'bp' ? signed(r.change, 0, 'bp') : signed(r.change, 1, '%')}</td>
              <td style={{ ...td, color: r.z == null ? undefined : r.z >= 0 ? POS : NEG }}>{signed(r.z, 2, 'σ')}</td>
              <td style={{ ...td, ...dim }}>{r.as_of}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p style={{ fontSize: '0.7rem', ...dim, margin: '6px 0 0' }}>
        All Weather framing: growth and inflation rising or falling relative to what was expected. These are what markets price each week, a stand-in for
        economic "surprise" indexes (which are paid data). Each input's 13-week change is scored against its own last 10 years; each axis averages its three.
        Breakevens and DBC are oil-heavy, and breakevens drop in a liquidity scramble, so check the inputs, not just the dot. Trail: last 26 weeks, newest in blue.
        Backdrop only - it does not vote in the Risk Consensus.
      </p>
    </div>
  )
}

// ─── Rates and the curve ────────────────────────────────────────────────────

const SLOPE_RANGES = [{ k: '1y', y: 1 }, { k: '5y', y: 5 }, { k: '10y', y: 10 }, { k: '20y', y: 20 }]

function Rates({ r }) {
  const [range, setRange] = useState('5y')
  const [showHelp, setShowHelp] = useState(false)
  const slopeTraces = useMemo(() => {
    const hist = r?.slope_history || {}
    const years = SLOPE_RANGES.find(x => x.k === range)?.y || 5
    const out = []
    const style = {
      '2s10s': { name: '10-year minus 2-year yield (2s10s)', color: '#b39ddb' },
      '3m10y': { name: '10-year minus 3-month yield (3m10y)', color: '#42a5f5' },
    }
    for (const [k, h] of Object.entries(hist)) {
      if (!h.weeks?.length) continue
      const end = new Date(h.weeks[h.weeks.length - 1])
      const start = new Date(end)
      start.setFullYear(start.getFullYear() - years)
      const i0 = h.weeks.findIndex(w => new Date(w) >= start)
      // Signed basis points as text: a "%{y:+.0f}" hover format prints the raw
      // float in Plotly 3 (see utils/signedPercent.js).
      out.push({ x: h.weeks.slice(i0), y: h.bp.slice(i0), customdata: h.bp.slice(i0).map(v => signedValue(v, 0, ' bp')), type: 'scatter', mode: 'lines', name: style[k]?.name || k, line: { color: style[k]?.color, width: 1.6 }, hovertemplate: '%{customdata}<extra>%{fullData.name}</extra>' })
    }
    return out
  }, [r, range])
  if (!r) return null
  const c = r.curve || {}
  const cd = c.dates || {}
  // Room above the highest yield for its value label, and a little below the lowest.
  const curveVals = [...(c.now || []), ...(c.weeks13 || []), ...(c.year1 || [])].filter(v => v != null)
  const curveRange = curveVals.length
    ? [Math.min(...curveVals) - 0.15, Math.max(...curveVals) + Math.max(0.25, (Math.max(...curveVals) - Math.min(...curveVals)) * 0.18)]
    : undefined
  return (
    <div className="card" style={{ padding: '0.8rem 1rem', marginBottom: '0.75rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Rates and the yield curve</div>
        <div style={{ fontSize: '0.7rem', ...dim }}>what the bond market is pricing · context, no vote</div>
      </div>
      {r.summary && <p style={{ fontSize: '0.85rem', margin: '6px 0 4px' }}>{r.summary}</p>}
      <button onClick={() => setShowHelp(v => !v)} aria-expanded={showHelp}
        style={{ background: 'none', border: 'none', color: 'var(--accent)', cursor: 'pointer', padding: 0, fontSize: '0.8rem', marginBottom: 8 }}>
        {showHelp ? '▾' : '▸'} What these curves mean, and why an inverted curve matters
      </button>
      {showHelp && (
        <div style={{ fontSize: '0.8rem', color: 'var(--text)', background: 'rgba(128,128,128,0.08)', border: '1px solid var(--grid-line)', borderRadius: 6, padding: '0.4rem 0.9rem 0.7rem', marginBottom: 10 }}>
          <YieldCurveExplainer />
          <p style={{ margin: '0.5rem 0 0', fontSize: '0.75rem', color: 'var(--text-dim)' }}>More in Help → Analysis → Macro Pulse.</p>
        </div>
      )}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(420px, 1fr))', gap: '1rem' }}>
        <div>
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead><tr><th style={{ ...th, textAlign: 'left' }}>Treasury yield</th><th style={th}>Now</th><th style={th}>1 week</th><th style={th}>13 weeks</th><th style={th}>10y pct</th></tr></thead>
            <tbody>
              {(r.yields || []).map(y => (
                <tr key={y.label}>
                  <td style={tdl}>{y.label}</td>
                  <td style={{ ...td, fontWeight: 700 }}>{n(y.now, 2, '%')}</td>
                  <td style={td}>{signed(y.chg_1w_bp, 0, ' bp')}</td>
                  <td style={td}>{signed(y.chg_13w_bp, 0, ' bp')}</td>
                  <td style={td}>{ordinal(y.pct_10y)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 10 }}>
            <thead><tr><th style={{ ...th, textAlign: 'left' }}>Curve slope</th><th style={th}>Now</th><th style={th}>State</th><th style={th}>13 weeks</th><th style={th}>Pct since 2006</th></tr></thead>
            <tbody>
              {(r.slopes || []).map(sl => (
                <tr key={sl.key}>
                  <td style={tdl}>{sl.label}</td>
                  <td style={{ ...td, fontWeight: 700 }}>{signed(sl.now_bp, 0, ' bp')}</td>
                  <td style={{ ...td, color: sl.state === 'Inverted' ? NEG : sl.state === 'Flat' ? '#ffd54f' : 'var(--text)' }}>{sl.state}</td>
                  <td style={td}>{signed(sl.chg_13w_bp, 0, ' bp')}</td>
                  <td style={td}>{ordinal(sl.pct_since_2006)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {r.move?.line && <p style={{ fontSize: '0.8rem', fontWeight: 600, margin: '6px 0 10px' }}>{r.move.line}</p>}
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead><tr><th style={{ ...th, textAlign: 'left' }}>Under the surface</th><th style={th}>Now</th><th style={th}>13 weeks</th><th style={th}>10y pct</th><th style={th}>Data</th></tr></thead>
            <tbody>
              {(r.under || []).map(u => (
                <tr key={u.key}>
                  <td style={tdl}><strong>{u.label}</strong> <span style={{ ...dim, fontSize: '0.7rem' }}>{u.sub}</span></td>
                  <td style={{ ...td, fontWeight: 700 }}>{u.unit === '%' ? n(u.now, 2, '%') : n(u.now, 0)}</td>
                  <td style={td}>{signed(u.chg_13w, 0, u.chg_unit ? ` ${u.chg_unit}` : '')}</td>
                  <td style={td}>{ordinal(u.pct_10y)}</td>
                  <td style={{ ...td, ...dim }}>{u.as_of}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <div style={label}>The curve</div>
          <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>US Treasury yield at each maturity - now vs 13 weeks ago vs 1 year ago</div>
          <Plot
            data={[
              { x: c.tenors, y: c.year1, type: 'scatter', mode: 'lines', name: `1 year ago – all maturities${cd.year1 ? ` (${cd.year1})` : ''}`, line: { color: '#90a4ae', dash: 'dot', width: 1.5 }, hovertemplate: '%{y:.2f}%<extra>1 year ago</extra>' },
              { x: c.tenors, y: c.weeks13, type: 'scatter', mode: 'lines', name: `13 weeks ago – all maturities${cd.weeks13 ? ` (${cd.weeks13})` : ''}`, line: { color: '#5c8fd6', dash: 'dash', width: 1.5 }, hovertemplate: '%{y:.2f}%<extra>13 weeks ago</extra>' },
              { x: c.tenors, y: c.now, type: 'scatter', mode: 'lines+markers+text', name: `Now – all maturities${cd.now ? ` (${cd.now})` : ''}`, line: { color: '#ffffff', width: 2.5 }, hovertemplate: '%{y:.2f}%<extra>Now</extra>',
                text: (c.now || []).map(v => (v == null ? '' : v.toFixed(2))), textposition: 'top center', textfont: { size: 12 }, cliponaxis: false },
            ]}
            layout={{
              height: 300, margin: { t: 30, b: 80, l: 60, r: 25 },
              xaxis: { title: { text: 'Maturity (time until the bond is repaid)', font: { size: 11 } } },
              yaxis: { ticksuffix: '%', range: curveRange, title: { text: 'Yield (% per year)', font: { size: 11 } } },
              legend: { orientation: 'h', y: -0.32 }, hovermode: 'x unified',
            }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%', height: 300 }}
            useResizeHandler
          />
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 6 }}>
            <div>
              <div style={label}>Curve slope</div>
              <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>How far the 10-year yield sits above shorter yields, weekly - below the red line the curve is inverted</div>
            </div>
            <div style={{ display: 'flex', gap: 4 }}>
              {SLOPE_RANGES.map(x => (
                <button key={x.k} onClick={() => setRange(x.k)} style={{
                  background: range === x.k ? 'var(--accent)' : 'transparent', color: range === x.k ? '#fff' : 'var(--text-dim)',
                  border: '1px solid var(--grid-line)', borderRadius: 4, fontSize: '0.7rem', padding: '1px 7px', cursor: 'pointer',
                }}>{x.k}</button>
              ))}
            </div>
          </div>
          <Plot
            data={slopeTraces}
            layout={{
              height: 260, margin: { t: 10, b: 60, l: 60, r: 15 },
              yaxis: { ticksuffix: ' bp', zeroline: false, title: { text: 'Spread (basis points; 100 bp = 1%)', font: { size: 11 } } },
              shapes: [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: 0, y1: 0, line: { color: '#ef5350', dash: 'dash', width: 1 } }],
              annotations: [{ xref: 'paper', x: 1, y: 0, yanchor: 'top', xanchor: 'right', text: 'below 0 = inverted', showarrow: false, font: { size: 10, color: '#90a4ae' } }],
              legend: { orientation: 'h', y: -0.18 }, hovermode: 'x unified',
            }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%', height: 260 }}
            useResizeHandler
          />
        </div>
      </div>
    </div>
  )
}

// ─── Main tab ───────────────────────────────────────────────────────────────

function EconomicReadings({ gdpNow, claims }) {
  const quarter = gdpNow?.as_of
  return (
    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.65rem' }}>
      <div style={{ ...panel, flex: '1 1 220px' }}>
        <Link to="/macro-history?section=economy#macro-gdp">GDPNow</Link>
        <div style={{ fontSize: '0.8rem', ...dim }}>
          {quarter ? <><strong>{n(gdpNow.value, 2, '%')}</strong> annualized estimate · Q{Math.ceil(Number(quarter.slice(5, 7)) / 3)} {quarter.slice(0, 4)}</> : 'Estimate unavailable'}
        </div>
      </div>
      <div style={{ ...panel, flex: '1 1 220px' }}>
        <Link to="/macro-history?section=economy#macro-labor">Jobless claims</Link>
        <div style={{ fontSize: '0.8rem', ...dim }}>
          {claims?.value != null ? <><strong>{Math.round(claims.value).toLocaleString('en-US')}</strong> four-week average · week ending {formatMacroDate(claims.as_of)}</> : 'Four-week average unavailable'}
        </div>
      </div>
    </div>
  )
}

export default function MacroPulseTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [chartTicker, setChartTicker] = useState(null)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)

  const load = useCallback((force = false) => {
    setLoading(true)
    setError(null)
    pf('/api/macro/pulse', {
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
            <span style={{ color: 'var(--neg-2)' }}>Could not build the macro pulse: {error}</span>
            <div style={{ marginTop: 8 }}><button className="btn btn-primary" onClick={() => load(false)}>Retry</button></div>
          </>
        ) : (
          <div role="status" aria-live="polite" data-busy-label-off style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.9rem' }}>
            <span className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} aria-hidden="true" />
            <div style={{ fontSize: '0.95rem', color: 'var(--text)' }}>Building the macro pulse...</div>
            <div style={{ fontSize: '0.78rem' }}>Fetches market prices and FRED data; takes about 15 seconds, then it is cached for an hour.</div>
          </div>
        )}
      </div>
    )
  }

  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 8, fontSize: '0.72rem', ...dim, marginBottom: 6 }}>
        Built {data.generated_at}
        <button className="btn btn-secondary" style={{ fontSize: '0.72rem', padding: '2px 10px' }} disabled={loading} onClick={() => load(true)}>
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>
      {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem', marginBottom: 6 }}>{error}</div>}
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '0.75rem', alignItems: 'stretch' }}>
        <div style={{ flex: '1.5 1 360px', display: 'flex' }}><div style={{ flex: 1 }}><RegimePanel regime={data.regime} /></div></div>
        {(data.assets || []).map(a => <div key={a.ticker} style={{ flex: '1 1 230px' }}><AssetCard a={a} onChart={setChartTicker} /></div>)}
      </div>
      <EconomicReadings gdpNow={data.gdp_now} claims={data.jobless_claims} />
      <CrossCheck cc={data.cross_check} />
      {data.rates
        ? <Rates r={data.rates} />
        : <div className="card" style={{ padding: '0.8rem 1rem', fontSize: '0.8rem', color: 'var(--text-dim)' }}>Add a FRED API key in Settings to see Treasury yields and the curve.</div>}
      <RecessionSignals pf={pf} />
      <CreditStress pf={pf} />
      <p style={{ fontSize: '0.72rem', ...dim }}>Built from public FRED, World Bank and Yahoo Finance data. Describes market conditions only - not advice to buy, sell or change anything.</p>
      {chartTicker && <FullChartModal ticker={chartTicker} onClose={() => setChartTicker(null)} />}
    </div>
  )
}

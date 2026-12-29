import React, { useCallback, useEffect, useMemo, useState } from 'react'
import Plot from '../components/ThemedPlot'
import { signedPercent } from '../utils/signedPercent'

// Liquidity tab: stablecoin supply (Tether's 60-day change) against bitcoin,
// what bitcoin did next in each state, and the Fed's plumbing. Computed by
// /api/macro/liquidity (backend/macro_liquidity.py); this file only draws.

const POS = '#4caf50'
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
const hp = { margin: '0.35rem 0' }
const hul = { paddingLeft: '1.2rem', margin: '0.35rem 0' }

function signed(v, d = 1, prefix = '', suffix = '') {
  if (v == null) return '--'
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${prefix}${Math.abs(Number(v)).toFixed(d)}${suffix}`
}
const tone = v => (v == null ? undefined : v >= 0 ? POS : NEG)
function fmtDate(iso) {
  if (!iso) return '--'
  return new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' })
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

const RANGES = [{ k: '1y', y: 1 }, { k: '2y', y: 2 }, { k: '3y', y: 3 }, { k: '10y', y: 10 }]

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

function sinceYears(h, years) {
  if (!h?.dates?.length) return { x: [], y: [] }
  const end = new Date(h.dates[h.dates.length - 1])
  end.setFullYear(end.getFullYear() - years)
  const cut = end.toISOString().slice(0, 10)
  const i0 = Math.max(0, h.dates.findIndex(d => d >= cut))
  return { x: h.dates.slice(i0), y: h.values.slice(i0) }
}

// ─── Headline ───────────────────────────────────────────────────────────────

function Headline({ t }) {
  if (!t) return null
  const c = t.expanding ? POS : NEG
  return (
    <div style={{ ...panel, borderLeft: `3px solid ${c}`, marginBottom: '0.75rem' }}>
      <div style={{ fontSize: '1rem', fontWeight: 800 }}>
        Tether supply: <span style={{ color: c }}>{t.state}</span> · {signed(t.chg_60, 1, '$', 'B')} ({signed(t.pct_60, 1, '', '%')}) over 60 days
      </div>
      <div style={{ fontSize: '0.8rem', color: 'var(--text-dim)', marginTop: 4 }}>
        {t.state} since {fmtDate(t.since)} ({t.days} days) · USDT ${t.supply}B, {signed(t.from_high, 1, '', '%')} from its {fmtDate(t.high_date)} high of ${t.high}B
        {' '}· data through {fmtDate(t.as_of)}. Watch for the 60-day change to cross back {t.expanding ? 'below' : 'above'} zero.
      </div>
      <Reveal title="What this tab measures and where the data comes from">
        <p style={hp}><strong>Stablecoins</strong> are crypto tokens pegged to the dollar (Tether/USDT, USD Coin/USDC). They are the cash that sits on crypto exchanges, waiting to buy. When people send dollars in, new tokens are minted and supply grows; when they cash out, tokens are redeemed and supply shrinks.</p>
        <ul style={hul}>
          <li><strong>Expanding</strong> - USDT supply is higher than 60 days ago: new money is arriving and there is more cash available to absorb selling.</li>
          <li><strong>Contracting</strong> - supply is lower than 60 days ago: holders are redeeming dollars and leaving. Contractions have tended to come during or after crypto drawdowns.</li>
        </ul>
        <p style={hp}>The headline is the same reading as TradingView&apos;s CRYPTOCAP:USDT with a 60-period Rate of Change. &quot;Since&quot; is the day the 60-day change last crossed zero.</p>
        <p style={hp}><strong>Fed plumbing</strong> (lower right) tracks the dollars the Federal Reserve leaves in the banking system - the broader liquidity backdrop for stocks and crypto alike.</p>
        <p style={hp}><strong>Data:</strong> DefiLlama (daily stablecoin supply since 2017), FRED (Fed balance sheet, Treasury account, reverse repo, bank reserves, SOFR, IORB - needs a FRED key in Settings) and Yahoo Finance (bitcoin). Cached 30 minutes; Refresh fetches again. All sources keep their full history, so these readings can be backtested from the sources directly.</p>
        <p style={{ ...hp, ...dim }}>Not included: spot bitcoin ETF flows and futures funding / open interest - no free feed. Describes conditions only - not a recommendation to buy, sell or reposition anything.</p>
      </Reveal>
    </div>
  )
}

// ─── USDT 60-day change vs bitcoin ──────────────────────────────────────────

function SupplyChart({ chart }) {
  const [range, setRange] = useState('3y')
  const years = RANGES.find(r => r.k === range).y
  const u = useMemo(() => sinceYears(chart?.usdt_roc, years), [chart, years])
  const b = useMemo(() => sinceYears(chart?.btc, years), [chart, years])
  if (!chart) return null
  return (
    <div style={{ ...panel, marginBottom: '0.75rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={label}>USDT supply, 60-day change vs bitcoin</div>
        <RangeButtons value={range} onChange={setRange} />
      </div>
      <Plot
        data={[
          { x: u.x, y: u.y, type: 'bar', name: 'USDT supply, 60-day % change', marker: { color: u.y.map(v => (v >= 0 ? POS : NEG)), line: { width: 0 } },
            // Signed text: a "%{y:+.1f}" hover format prints the raw float in Plotly 3.
            customdata: u.y.map(v => signedPercent(v, 1)), hovertemplate: '%{x}: %{customdata}<extra>USDT 60-day</extra>' },
          { x: b.x, y: b.y, type: 'scatter', mode: 'lines', name: 'Bitcoin (right axis, log)', yaxis: 'y2', line: { color: '#ffffff', width: 1.5 },
            hovertemplate: '%{x}: $%{y:,.0f}<extra>Bitcoin</extra>' },
        ]}
        layout={{
          height: 420, margin: { t: 10, b: 40, l: 55, r: 70 }, bargap: 0, hovermode: 'x unified',
          yaxis: { ticksuffix: '%', zeroline: true, zerolinecolor: '#90a4ae' },
          yaxis2: { type: 'log', overlaying: 'y', side: 'right', tickprefix: '$', showgrid: false },
          legend: { orientation: 'h', y: -0.12 },
        }}
        config={{ responsive: true, displayModeBar: false }}
        style={{ width: '100%', height: 420 }}
        useResizeHandler
      />
      <Reveal title="How to read this chart">
        <ul style={hul}>
          <li><strong>Bars (left axis)</strong> - Tether&apos;s supply now vs 60 days earlier, in percent, one bar per day. <span style={{ color: POS }}>Green</span> = supply growing, <span style={{ color: NEG }}>red</span> = shrinking.</li>
          <li><strong>White line (right axis)</strong> - bitcoin&apos;s price on a log scale, so equal percentage moves look the same size at any price.</li>
          <li>Big green humps have tended to line up with strong bitcoin advances - new dollars arriving to buy. Red stretches have usually come during or just after drawdowns, as money leaves.</li>
          <li>The useful moments are the <strong>crossings of zero</strong>: a move from red back to green has often marked money returning; a move into red, money leaving.</li>
          <li>It is coincident-to-lagging, not a forecast: supply often grows <em>because</em> prices rose. Use it as confirmation of what price is doing.</li>
        </ul>
      </Reveal>
    </div>
  )
}

// ─── Supply table and bitcoin study ─────────────────────────────────────────

function SupplyTable({ rows, study }) {
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Stablecoin supply</div>
        <div style={{ fontSize: '0.68rem', ...dim }}>change in $ and %</div>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 4 }}>
        <thead><tr><th style={thl}>Coin</th><th style={th}>Supply</th><th style={th}>7 days</th><th style={th}>30 days</th><th style={th}>60 days</th><th style={th}>From high</th></tr></thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.key}>
              <td style={tdl}>{r.name}</td>
              <td style={{ ...td, fontWeight: 700 }}>${r.supply}B</td>
              {[7, 30, 60].map(d => (
                <td key={d} style={td}>
                  <span style={{ color: tone(r[`chg_${d}`]) }}>{signed(r[`chg_${d}`], 1, '$', 'B')}</span>
                  <span style={sub}>{signed(r[`pct_${d}`], 1, '', '%')}</span>
                </td>
              ))}
              <td style={td}>{signed(r.from_high, 1, '', '%')}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {study?.rows?.length > 0 && (
        <>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginTop: 14 }}>
            <div style={label}>Bitcoin&apos;s next 60 days</div>
            <div style={{ fontSize: '0.68rem', ...dim }}>since {study.since}, by USDT 60-day change on the start day</div>
          </div>
          <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 4 }}>
            <thead><tr><th style={thl}>USDT supply</th><th style={th}>Average</th><th style={th}>Median</th><th style={th}>Up</th><th style={th}>Days</th></tr></thead>
            <tbody>
              {study.rows.map(r => (
                <tr key={r.state}>
                  <td style={{ ...tdl, color: r.state === 'Expanding' ? POS : NEG }}>{r.state}</td>
                  <td style={{ ...td, color: tone(r.average) }}>{signed(r.average, 1, '', '%')}</td>
                  <td style={td}>{signed(r.median, 1, '', '%')}</td>
                  <td style={td}>{r.up}%</td>
                  <td style={{ ...td, ...dim }}>{r.days.toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p style={{ fontSize: '0.74rem', margin: '6px 0 0' }}>Overlapping 60-day windows, so the day counts overstate how many independent periods there are.</p>
        </>
      )}
      <Reveal title="What these numbers mean">
        <ul style={hul}>
          <li><strong>Supply</strong> - dollars&apos; worth of each stablecoin in circulation, from DefiLlama.</li>
          <li><strong>7 / 30 / 60 days</strong> - the change in dollars and percent over each window. The 60-day column drives the headline.</li>
          <li><strong>From high</strong> - how far supply sits below its all-time peak.</li>
          <li><strong>All stablecoins</strong> adds USDC and the smaller coins; when USDT and the total move the same way the signal is stronger.</li>
          <li><strong>Bitcoin&apos;s next 60 days</strong> - every day since 2018 is put in one of two groups by whether USDT supply was growing or shrinking that day, then bitcoin&apos;s return over the following 60 days is averaged. <strong>Up</strong> is the share of those days that ended higher.</li>
          <li>Read the study with care: the windows overlap, so 2,500 &quot;days&quot; are really a few dozen separate episodes, and a few huge rallies pull the averages up. The median is the steadier number. It is a description of the past, not a rule.</li>
        </ul>
      </Reveal>
    </div>
  )
}

// ─── Fed plumbing ───────────────────────────────────────────────────────────

function MiniChart({ title, h, refLine, suffix = '', digits = 2 }) {
  if (!h?.dates?.length) return null
  return (
    <div>
      <div style={label}>{title}</div>
      <Plot
        data={[
          { x: h.dates, y: h.values, type: 'scatter', mode: 'lines', line: { color: LINE, width: 1.4 }, hovertemplate: `%{x}: %{y:.${digits}f}${suffix}<extra></extra>`, showlegend: false },
          { x: h.dates.slice(-1), y: h.values.slice(-1), type: 'scatter', mode: 'markers', marker: { color: '#fff', size: 7 }, hoverinfo: 'skip', showlegend: false },
        ]}
        layout={{
          height: 160, margin: { t: 6, b: 28, l: 45, r: 10 }, yaxis: { ticksuffix: suffix, zeroline: false },
          shapes: refLine == null ? [] : [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: refLine, y1: refLine, line: { color: NEG, dash: 'dash', width: 1 } }],
        }}
        config={{ responsive: true, displayModeBar: false }}
        style={{ width: '100%', height: 160 }}
        useResizeHandler
      />
    </div>
  )
}

function FedPlumbing({ fed, fredMissing }) {
  if (!fed) {
    return (
      <div style={panel}>
        <div style={label}>Fed plumbing</div>
        <p style={{ fontSize: '0.8rem', ...dim }}>{fredMissing ? 'Add a FRED API key in Settings to see Fed net liquidity, bank reserves and repo rates.' : 'FRED data could not be loaded just now - try Refresh.'}</p>
      </div>
    )
  }
  const s = fed.sofr_iorb
  return (
    <div style={panel}>
      <div style={{ display: 'flex', justifyContent: 'space-between' }}>
        <div style={label}>Fed plumbing</div>
        <div style={{ fontSize: '0.68rem', ...dim }}>weekly H.4.1 and daily repo rates</div>
      </div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 4 }}>
        <thead><tr><th style={thl}>Measure</th><th style={th}>Now</th><th style={th}>4 weeks</th><th style={th}>13 weeks</th><th style={th}>1 year</th></tr></thead>
        <tbody>
          {fed.rows.map(r => (
            <tr key={r.key}>
              <td style={tdl}><strong>{r.label}</strong><span style={sub}>{r.sub}</span></td>
              <td style={{ ...td, fontWeight: 700 }}>${r.now.toFixed(2)}T</td>
              <td style={{ ...td, color: tone(r.chg_4w) }}>{signed(r.chg_4w, 1, '$', 'B')}</td>
              <td style={{ ...td, color: tone(r.chg_13w) }}>{signed(r.chg_13w, 1, '$', 'B')}</td>
              <td style={{ ...td, color: tone(r.chg_1y) }}>{signed(r.chg_1y, 1, '$', 'B')}</td>
            </tr>
          ))}
          {s && (
            <tr>
              <td style={tdl}><strong>SOFR − IORB</strong><span style={sub}>&gt;0 = repo tight</span></td>
              <td style={{ ...td, fontWeight: 700, color: s.now > 0 ? NEG : undefined }}>{signed(s.now, 0, '', ' bp')}</td>
              <td style={{ ...td, ...dim }} colSpan={3}>above zero on {s.above} of the last {s.of} days</td>
            </tr>
          )}
        </tbody>
      </table>
      <div style={{ fontSize: '0.74rem', margin: '6px 0' }}>Net liquidity as of {fmtDate(fed.net_as_of)}{s ? ` · SOFR as of ${fmtDate(s.as_of)}` : ''}</div>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.75rem' }}>
        <MiniChart title="Net liquidity ($T)" h={fed.net_history} suffix="T" digits={2} />
        {s && <MiniChart title="SOFR − IORB (bp)" h={s.history} refLine={0} suffix="" digits={0} />}
      </div>
      <Reveal title="What Fed plumbing means">
        <ul style={hul}>
          <li><strong>Fed net liquidity</strong> = the Fed&apos;s total assets minus the Treasury General Account (the government&apos;s cash at the Fed) minus overnight reverse repo (cash money funds park at the Fed). What is left is roughly the money circulating in the financial system. Rising tends to support risk assets; falling drains them. It has tracked the S&amp;P 500 loosely since 2020.</li>
          <li><strong>Bank reserves</strong> - cash banks keep at the Fed. When reserves get scarce, banks lend less freely to each other and funding markets strain (September 2019 is the classic case).</li>
          <li><strong>SOFR − IORB</strong> - the overnight repo rate minus the rate the Fed pays banks on reserves, in basis points. Normally SOFR sits a little below IORB. When it rises above (red dashed line), overnight cash is getting scarce - an early sign the Fed is draining too much. Brief jumps at month- and quarter-end are normal; a run of days above zero is what matters.</li>
          <li><strong>Timing:</strong> the balance sheet and reserves come from the Fed&apos;s weekly H.4.1 report (Wednesday values, published Thursday); repo rates are daily with a one-day lag.</li>
        </ul>
      </Reveal>
    </div>
  )
}

// ─── Main tab ───────────────────────────────────────────────────────────────

export default function LiquidityTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)

  const load = useCallback((force = false) => {
    setLoading(true)
    setError(null)
    pf('/api/macro/liquidity', {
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
            <span style={{ color: 'var(--neg-2)' }}>Could not build the liquidity view: {error}</span>
            <div style={{ marginTop: 8 }}><button className="btn btn-primary" onClick={() => load(false)}>Retry</button></div>
          </>
        ) : (
          <div role="status" aria-live="polite" data-busy-label-off style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.9rem' }}>
            <span className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} aria-hidden="true" />
            <div style={{ fontSize: '0.95rem', color: 'var(--text)' }}>Measuring liquidity...</div>
            <div style={{ fontSize: '0.78rem' }}>Fetches stablecoin supply, bitcoin and FRED data; cached for 30 minutes.</div>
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
      <Headline t={data.tether} />
      <SupplyChart chart={data.chart} />
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(460px, 1fr))', gap: '0.75rem', marginBottom: '0.75rem' }}>
        <SupplyTable rows={data.supply} study={data.study} />
        <FedPlumbing fed={data.fed} fredMissing={data.fred_key_required} />
      </div>
      <p style={{ fontSize: '0.72rem', ...dim }}>
        Stablecoins are the cash that sits on crypto exchanges; when Tether&apos;s supply shrinks, holders are redeeming dollars and leaving, so there is less money to
        absorb selling. Fed net liquidity tracks dollars the Fed has put into the banking system; SOFR above IORB means overnight cash is getting scarce.
        Sources: DefiLlama (stablecoins), FRED (WALCL, WTREGEN, RRPONTSYD, WRESBAL, SOFR, IORB), Yahoo (bitcoin). Describes conditions only.
      </p>
    </div>
  )
}

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import Plot from '../components/ThemedPlot'
import { useSearchParams } from 'react-router-dom'
import ETFScreen from './ETFScreen'
import FullChartModal, { ChartLink } from '../components/FullChartModal'
import { SmallVsLarge } from '../components/MacroLongView'

// Breadth tab: S&P 500 participation stock by stock, futures positioning and
// put/call sentiment, global markets and the dollar, sectors, ratio gauges and
// cross-asset trends. Computed by /api/macro/breadth (backend/macro_breadth.py),
// which also keeps a daily log for backtesting; this file only draws.

const POS = '#4caf50'
const NEG = '#ef5350'
const WARN = '#ffd54f'
const LINE = '#5c8fd6'
const STATE_COLOR = { Broad: POS, Mixed: '#ffb74d', Narrow: NEG }

const panel = { background: 'var(--p-0e1525)', border: '1px solid var(--grid-line)', borderRadius: 8, padding: '0.75rem 1rem' }
const card = { ...panel, marginBottom: '0.75rem' }
const label = { fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)' }
const th = { textAlign: 'right', padding: '4px 8px', fontSize: '0.64rem', color: 'var(--text-dim-2)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5 }
const thl = { ...th, textAlign: 'left' }
const td = { padding: '4px 8px', fontSize: '0.8rem', textAlign: 'right', fontVariantNumeric: 'tabular-nums' }
const tdl = { ...td, textAlign: 'left' }
const dim = { color: 'var(--text-dim-2)' }
const sub = { ...dim, fontSize: '0.72rem', marginLeft: 6 }
const note = { fontSize: '0.72rem', ...dim, margin: '8px 0 0' }

function n(v, d = 1, suffix = '') {
  if (v == null || Number.isNaN(Number(v))) return '--'
  return `${Number(v).toFixed(d)}${suffix}`
}
function signed(v, d = 1, suffix = '') {
  if (v == null) return '--'
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(Number(v)).toFixed(d)}${suffix}`
}
function ordinal(v) {
  if (v == null) return '--'
  const k = Math.round(v)
  const t = k % 100 >= 10 && k % 100 <= 20 ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[k % 10] || 'th')
  return `${k}${t}`
}
const tone = v => (v == null ? undefined : v >= 0 ? POS : NEG)
function compact(v) {
  if (v == null) return '--'
  const a = Math.abs(v)
  const s = a >= 1e6 ? `${(a / 1e6).toFixed(2)}M` : a >= 1e3 ? `${Math.round(a / 1e3)}k` : String(Math.round(a))
  return `${v >= 0 ? '+' : '−'}${s}`
}

function Header({ title, right, onHelp }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
      <div style={{ display: 'flex', alignItems: 'center' }}>
        <div style={label}>{title}</div>
        {onHelp && (
          <button onClick={onHelp} aria-label={`About ${title}`} title="About this section" style={{
            background: 'none', border: '1px solid var(--grid-line)', borderRadius: '50%', width: 18, height: 18, padding: 0,
            fontSize: '0.66rem', lineHeight: '16px', color: 'var(--text-dim)', cursor: 'pointer', marginLeft: 6,
          }}>?</button>
        )}
      </div>
      {right && <div style={{ fontSize: '0.68rem', ...dim, textAlign: 'right' }}>{right}</div>}
    </div>
  )
}

function Stat({ title, value, color, foot }) {
  return (
    <div style={{ ...panel, flex: '1 1 200px' }}>
      <div style={{ fontSize: '0.72rem', ...dim }}>{title}</div>
      <div style={{ fontSize: '1.4rem', fontWeight: 800, color }}>{value}</div>
      {foot && <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>{foot}</div>}
    </div>
  )
}

function Spark({ x, y, ref2, refLine, height = 70, color = POS, yRange }) {
  return (
    <Plot
      data={[
        ...(ref2 ? [{ x, y: ref2, type: 'scatter', mode: 'lines', line: { color: '#90a4ae', dash: 'dash', width: 1 }, hoverinfo: 'skip', showlegend: false }] : []),
        { x, y, type: 'scatter', mode: 'lines', line: { color, width: 1.6 }, hovertemplate: '%{x}: %{y:.3f}<extra></extra>', showlegend: false },
      ]}
      layout={{
        height, margin: { t: 4, b: 4, l: 4, r: 4 }, xaxis: { visible: false }, yaxis: { visible: false, range: yRange },
        shapes: refLine == null ? [] : [{ type: 'line', xref: 'paper', x0: 0, x1: 1, y0: refLine, y1: refLine, line: { color: '#90a4ae', dash: 'dash', width: 1 } }],
      }}
      config={{ responsive: true, displayModeBar: false, staticPlot: false }}
      style={{ width: '100%', height }}
      useResizeHandler
    />
  )
}

// ─── Headline ───────────────────────────────────────────────────────────────

function Headline({ h, onHelp }) {
  const c = STATE_COLOR[h.state] || 'var(--grid-line)'
  return (
    <div style={{ ...card, borderLeft: `3px solid ${c}` }}>
      <div style={{ display: 'flex', alignItems: 'center', fontSize: '1rem', fontWeight: 800 }}>
        <span>{h.title}</span>
        <button onClick={onHelp} aria-label="About breadth" style={{ background: 'none', border: '1px solid var(--grid-line)', borderRadius: '50%', width: 18, height: 18, padding: 0, fontSize: '0.66rem', color: 'var(--text-dim)', cursor: 'pointer', marginLeft: 8 }}>?</button>
      </div>
      <div style={{ fontSize: '0.8rem', color: 'var(--text-dim)', marginTop: 4 }}>{h.line}</div>
    </div>
  )
}

// ─── S&P 500 members ────────────────────────────────────────────────────────

function SectorBars({ bars }) {
  const max = Math.max(1, ...bars.map(b => Math.abs(b.median_vs_200)))
  return (
    <div>
      <div style={{ fontSize: '0.76rem', marginBottom: 6 }}>Median member vs its 200-day, by sector <span style={dim}>(members above / total)</span></div>
      {bars.map(b => {
        const w = (Math.abs(b.median_vs_200) / max) * 50
        const pos = b.median_vs_200 >= 0
        return (
          <div key={b.sector} style={{ display: 'grid', gridTemplateColumns: '170px 1fr 54px 46px', alignItems: 'center', gap: 6, fontSize: '0.76rem', marginBottom: 3 }}>
            <span>{b.sector}</span>
            <div style={{ position: 'relative', height: 9, background: 'rgba(128,128,128,0.10)', borderRadius: 2 }}>
              <div style={{ position: 'absolute', top: 0, bottom: 0, left: pos ? '50%' : `${50 - w}%`, width: `${w}%`, background: pos ? POS : NEG, borderRadius: 2 }} />
            </div>
            <span style={{ textAlign: 'right', color: pos ? POS : NEG, fontVariantNumeric: 'tabular-nums' }}>{signed(b.median_vs_200, 1, '%')}</span>
            <span style={{ textAlign: 'right', ...dim, fontSize: '0.7rem' }}>{b.above}/{b.total}</span>
          </div>
        )
      })}
    </div>
  )
}

function Members({ m, spx, flags, log, onHelp }) {
  if (!m) {
    return <div style={card}><Header title="S&P 500 members · stock by stock" /><p style={{ ...dim, fontSize: '0.8rem' }}>Member prices are unavailable right now - try Refresh.</p></div>
  }
  const pctColor = v => (v == null ? undefined : v >= 60 ? POS : v >= 40 ? '#ffb74d' : NEG)
  const w = m.weekly_pct200
  return (
    <div style={card}>
      <Header title="S&P 500 members · stock by stock" right={`as of ${m.as_of} · ${m.counted} of ${m.members} members`} onHelp={onHelp} />
      <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', margin: '8px 0' }}>
        <Stat title="Above 200-day average" value={n(m.pct200, 1, '%')} color={pctColor(m.pct200)} foot={`${ordinal(m.pct200_rank)} pct since ${m.rank_since}`} />
        <Stat title="Above 50-day average" value={n(m.pct50, 1, '%')} color={pctColor(m.pct50)} foot={`4 weeks ago ${n(m.pct50_4w, 1, '%')}`} />
        <Stat title="New 52-week highs − lows" value={signed(m.net_hl, 1, '%')} color={tone(m.net_hl)} foot={`${m.highs} highs · ${m.lows} lows`} />
        <Stat title="Sectors above 200-day" value={n(m.sectors_pct, 0, '%')} color={pctColor(m.sectors_pct)} foot="median member per GICS sector" />
      </div>
      <div style={{ fontSize: '0.8rem', margin: '4px 0 8px', color: flags.length ? WARN : 'var(--text)' }}>
        {flags.length ? flags.map(f => <div key={f}>⚠ {f}</div>) : 'No divergence flags: index, participation and credit are telling the same story.'}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(440px, 1fr))', gap: '1rem' }}>
        <div>
          <table style={{ width: '100%', borderCollapse: 'collapse' }}>
            <thead><tr><th style={thl} /><th style={th}>&gt;200d</th><th style={th}>&gt;50d</th><th style={th}>Hi − Lo</th><th style={th}>Sectors</th></tr></thead>
            <tbody>
              {m.table.map(r => (
                <tr key={r.label}>
                  <td style={tdl}>{r.label}<span style={sub}>{r.date}</span></td>
                  <td style={td}>{n(r.pct200, 1, '%')}</td>
                  <td style={td}>{n(r.pct50, 1, '%')}</td>
                  <td style={td}>{signed(r.net_hl, 1, '%')}</td>
                  <td style={td}>{n(r.sectors, 0, '%')}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div style={{ fontSize: '0.74rem', marginTop: 10 }}>% above 200-day, last 26 weeks <span style={dim}>(dashed line = 50%)</span></div>
          <Spark x={w.dates} y={w.values} refLine={50} height={80} yRange={[Math.min(40, ...w.values) - 3, Math.max(60, ...w.values) + 3]} />
          {spx && (
            <div style={{ fontSize: '0.76rem', marginTop: 4 }}>
              S&amp;P {signed(spx.from_high, 1, '%')} from its 52-week high · 13 weeks {signed(spx.chg_13w, 1, '%')}
              {spx.hy_spread != null && <> · HY spread {n(spx.hy_spread, 2, '%')} ({signed(spx.hy_chg_13w_bp, 0, 'bp')} in 13 weeks)</>}
            </div>
          )}
        </div>
        <SectorBars bars={m.sector_bars} />
      </div>
      <p style={note}>
        Prices: Yahoo · member list: Wikipedia. History uses today&apos;s members only, so earlier readings and the percentile look healthier than they were
        (stocks dropped from the index are missing). The app also logs each day&apos;s reading as it happens - that record has no such bias:
        {' '}{log?.live_days ?? 0} day{log?.live_days === 1 ? '' : 's'}{log?.live_since ? ` since ${log.live_since}` : ''}.
      </p>
    </div>
  )
}

// ─── Positioning and sentiment ──────────────────────────────────────────────

function Positioning({ pos, pc, onHelp }) {
  const am = pos?.rows?.find(r => r.key === 'am')
  const eq = pc?.rows?.find(r => r.key === 'equity')
  const sentence = [
    am && `Asset managers' net long in S&P futures is at the ${ordinal(am.pct_3y)} percentile of the last 3 years`,
    eq && `the equity put/call 10-day average is ${n(eq.avg10, 2)}${eq.pct_1y != null ? ` (${ordinal(eq.pct_1y)} percentile of the last year)` : ''}`,
  ].filter(Boolean).join('; ')
  const pctStyle = (v, stretched) => ({ ...td, color: stretched ? WARN : undefined })
  return (
    <div style={card}>
      <Header title="Positioning and sentiment" right="who is already leaning which way · context, no vote" onHelp={onHelp} />
      {sentence && <div style={{ fontSize: '0.82rem', margin: '4px 0 8px' }}>{sentence}.</div>}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(460px, 1fr))', gap: '1rem' }}>
        <div>
          {pos ? (
            <>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead><tr><th style={thl}>E-mini S&amp;P 500 futures</th><th style={th}>Net, % of OI</th><th style={th}>Contracts</th><th style={th}>4-wk change</th><th style={th}>3y pct</th><th style={th}>All ({pos.years}y) pct</th></tr></thead>
                <tbody>
                  {pos.rows.map(r => (
                    <tr key={r.key}>
                      <td style={tdl}><strong>{r.label}</strong><span style={sub}>{r.sub}</span></td>
                      <td style={{ ...td, fontWeight: 700 }}>{signed(r.net_pct, 1, '%')}</td>
                      <td style={td}>{compact(r.contracts)}</td>
                      <td style={td}>{signed(r.chg_4w, 1, ' pts')}</td>
                      <td style={pctStyle(r.pct_3y, r.stretched)}>{ordinal(r.pct_3y)}</td>
                      <td style={td}>{ordinal(r.pct_all)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div style={{ fontSize: '0.74rem', marginTop: 8 }}>Positions as of {pos.as_of} (each Tuesday, published Friday). Asset managers, net % of open interest, last 3 years:</div>
              <Plot
                data={[
                  { x: pos.history.dates, y: pos.history.values, type: 'scatter', mode: 'lines', line: { color: LINE, width: 1.5 }, hovertemplate: '%{x}: %{y:.1f}%<extra></extra>', showlegend: false },
                  { x: pos.history.dates.slice(-1), y: pos.history.values.slice(-1), type: 'scatter', mode: 'markers', marker: { color: '#fff', size: 8 }, hoverinfo: 'skip', showlegend: false },
                ]}
                layout={{ height: 200, margin: { t: 8, b: 28, l: 40, r: 10 }, yaxis: { ticksuffix: '%', zeroline: false } }}
                config={{ responsive: true, displayModeBar: false }}
                style={{ width: '100%', height: 200 }}
                useResizeHandler
              />
            </>
          ) : <p style={{ ...dim, fontSize: '0.8rem' }}>CFTC positioning could not be loaded just now.</p>}
        </div>
        <div>
          {pc?.rows?.length ? (
            <>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead><tr><th style={thl}>Put/call volume ratio</th><th style={th}>Latest day</th><th style={th}>10-day avg</th><th style={th}>1y pct</th></tr></thead>
                <tbody>
                  {pc.rows.map(r => (
                    <tr key={r.key}>
                      <td style={tdl}><strong>{r.label}</strong><span style={sub}>{r.sub}</span></td>
                      <td style={td}>{n(r.latest, 2)}</td>
                      <td style={{ ...td, fontWeight: 700 }}>{n(r.avg10, 2)}</td>
                      <td style={{ ...td, color: r.stretched ? WARN : r.filling ? 'var(--text-dim-2)' : undefined }}>{r.filling ? 'filling' : ordinal(r.pct_1y)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p style={{ fontSize: '0.76rem', margin: '8px 0 0' }}>
                Latest day {pc.as_of} · {pc.days} trading days saved. A high ratio means more puts than usual are being bought (fear); a low one means calls dominate (complacency).
              </p>
            </>
          ) : (
            <p style={{ fontSize: '0.8rem', ...dim }}>CBOE put/call history is being downloaded in the background (about a year of daily files). It appears here on the next Refresh.</p>
          )}
          <p style={{ fontSize: '0.76rem', margin: '8px 0 0' }}>
            Percentiles at 80th or above, or 20th or below, are marked as stretched. Sources: CFTC Traders in Financial Futures report; CBOE daily market statistics.
          </p>
        </div>
      </div>
    </div>
  )
}

// ─── Global and the dollar ──────────────────────────────────────────────────

function heat(v, scale = 15) {
  if (v == null) return 'rgba(128,128,128,0.12)'
  const a = Math.min(1, Math.abs(v) / scale) * 0.75 + 0.15
  return v >= 0 ? `rgba(46,160,67,${a})` : `rgba(218,54,51,${a})`
}

function Tile({ t, value, showTrend = true, onClick, selected = false, hint = 'click for its chart and top holdings' }) {
  const clickable = !!onClick
  return (
    <div
      style={{
        background: heat(value, t.scale), borderRadius: 4, padding: '8px 10px', minHeight: 70,
        cursor: clickable ? 'pointer' : undefined,
        outline: selected ? '2px solid var(--accent)' : undefined, outlineOffset: selected ? -2 : undefined,
      }}
      title={clickable ? `${t.ticker} ${t.name} · ${hint}` : `${t.ticker} ${t.name}`}
      {...(clickable ? {
        role: 'button', tabIndex: 0, 'aria-pressed': selected, onClick,
        onKeyDown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onClick() } },
      } : {})}
    >
      <div style={{ fontWeight: 800, fontSize: '0.86rem' }}>{t.ticker}</div>
      <div style={{ fontSize: '0.7rem', opacity: 0.85 }}>{t.name}</div>
      <div style={{ fontWeight: 800, fontSize: '1rem' }}>{signed(value, 1, '%')}</div>
      {showTrend && <div style={{ fontSize: '0.66rem', opacity: 0.85 }}>{t.above_50 ? '▲' : '▼'} 50d</div>}
    </div>
  )
}

function TrendTable({ title, rows, onChart }) {
  const ab = v => (v == null ? '--' : <span style={{ color: v ? POS : NEG }}>{v ? 'above' : 'below'}</span>)
  return (
    <table style={{ width: '100%', borderCollapse: 'collapse' }}>
      <thead><tr><th style={thl}>{title}</th><th style={th}>Today</th><th style={th}>1 month</th><th style={th}>3 months</th><th style={th}>50-day</th><th style={th}>200-day</th></tr></thead>
      <tbody>
        {rows.map(r => (
          <tr key={r.ticker}>
            <td style={tdl}><ChartLink ticker={r.ticker} onOpen={onChart} /><span style={sub}>{r.name}</span></td>
            <td style={{ ...td, color: tone(r.chg_1d) }}>{signed(r.chg_1d, 1, '%')}</td>
            <td style={td}>{signed(r.chg_1m, 1, '%')}</td>
            <td style={td}>{signed(r.chg_3m, 1, '%')}</td>
            <td style={td}>{ab(r.above_50)}</td>
            <td style={td}>{ab(r.above_200)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Gauge({ g, compactMode = false }) {
  if (!g) return null
  const color = g.positive ? POS : NEG
  return (
    <div style={compactMode ? {} : { ...panel, flex: '1 1 300px' }}>
      <div style={label}>{g.title}</div>
      <div style={{ fontWeight: 700, color, fontSize: '0.9rem', marginTop: 2 }}>{g.headline}</div>
      <div style={{ fontSize: '0.72rem', color: 'var(--text-dim)' }}>{g.note} ({signed(g.vs_50, 1, '%')}) · 3-month change {signed(g.chg_3m, 1, '%')}</div>
      <Spark x={g.history.dates} y={g.history.values} ref2={g.ma50.values} color={color} height={64} />
    </div>
  )
}

function Global({ gl, onHelp, onChart }) {
  const c = gl.counts
  const cColor = (a, t) => (a / t >= 0.6 ? POS : a / t <= 0.35 ? NEG : '#ffb74d')
  return (
    <div style={card}>
      <Header title="Global and the dollar" right="is the rest of the world confirming · context, no vote" onHelp={onHelp} />
      <div style={{ fontSize: '0.82rem', margin: '4px 0 8px' }}>{gl.summary}</div>
      <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap', marginBottom: 8 }}>
        <Stat title="Markets above 200-day" value={`${c.above200} of ${c.total}`} color={cColor(c.above200, c.total)} />
        <Stat title="Markets above 50-day" value={`${c.above50} of ${c.total}`} color={cColor(c.above50, c.total)} />
        <Stat title="Developed above 200-day" value={`${c.dev200} of ${c.dev_total}`} color={cColor(c.dev200, c.dev_total)} />
        <Stat title="Emerging above 200-day" value={`${c.em200} of ${c.em_total}`} color={cColor(c.em200, c.em_total)} />
      </div>
      <div style={{ fontSize: '0.74rem', marginBottom: 6 }}>Each country fund against its own 200-day average (green above, red below; deeper = further away)</div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(118px, 1fr))', gap: 4, marginBottom: 10 }}>
        {gl.countries.map(t => <Tile key={t.ticker} t={{ ...t, scale: 15 }} value={t.vs_200} hint="click for its chart" onClick={() => onChart(t.ticker)} />)}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(460px, 1fr))', gap: '1rem' }}>
        <div>
          <TrendTable title="Region" rows={gl.regions} onChart={onChart} />
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '1rem', marginTop: 10 }}>
            {gl.gauges.map(g => <Gauge key={g.key} g={g} compactMode />)}
          </div>
        </div>
        <div>
          <TrendTable title="Dollar and commodities" rows={gl.dollar} onChart={onChart} />
          <p style={{ fontSize: '0.76rem', margin: '10px 0 0' }}>
            A rising dollar tightens conditions for the rest of the world and usually weighs on emerging markets and commodities. Copper tracks global
            industrial demand; oil feeds inflation. Country funds are priced in US dollars, so a strong dollar pulls them down too.
          </p>
        </div>
      </div>
    </div>
  )
}

// ─── Sectors, gauges, cross-asset ───────────────────────────────────────────

const PERIODS = [{ k: 'chg_1d', l: '1D', s: 3 }, { k: 'chg_1w', l: '1W', s: 6 }, { k: 'chg_1m', l: '1M', s: 10 }, { k: 'chg_3m', l: '3M', s: 18 }, { k: 'chg_6m', l: '6M', s: 25 }, { k: 'chg_1y', l: '1Y', s: 35 }]

function Sectors({ sectors, bench, p, setP, selected, onPick }) {
  const per = PERIODS.find(x => x.k === p)
  return (
    <div style={card}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={label}>Sectors <span style={{ textTransform: 'none', letterSpacing: 0, fontWeight: 400 }}>· click a tile for its chart and top holdings</span></div>
        <div style={{ display: 'flex', gap: 4 }}>
          {PERIODS.map(x => (
            <button key={x.k} onClick={() => setP(x.k)} style={{
              background: p === x.k ? 'var(--accent)' : 'transparent', color: p === x.k ? '#fff' : 'var(--text-dim)',
              border: '1px solid var(--grid-line)', borderRadius: 4, fontSize: '0.7rem', padding: '1px 7px', cursor: 'pointer',
            }}>{x.l}</button>
          ))}
        </div>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(6, 1fr)', gap: 4, marginTop: 8 }}>
        {sectors.map(t => <Tile key={t.ticker} t={{ ...t, scale: per.s }} value={t[p]} selected={selected === t.ticker} onClick={() => onPick(t)} />)}
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 4, marginTop: 4 }}>
        {bench.map(t => <Tile key={t.ticker} t={{ ...t, scale: per.s }} value={t[p]} showTrend={false} selected={selected === t.ticker} onClick={() => onPick(t)} />)}
      </div>
    </div>
  )
}

// ─── Sector drill-down: full analysis chart + top holdings ──────────────────

// The Sectors timeframe opens the chart at the matching window, always on
// daily bars. 1D, 1W and 1M open three months so there are enough candles to
// read; intraday bars are still one click away on the chart's own menus.
const CHART_WINDOW = {
  chg_1d: { period: '3mo', interval: '' },
  chg_1w: { period: '3mo', interval: '' },
  chg_1m: { period: '3mo', interval: '' },
  chg_3m: { period: '3mo', interval: '' },
  chg_6m: { period: '6mo', interval: '' },
  chg_1y: { period: '1y', interval: '' },
}
const SOURCE_LABEL = { ssga: 'State Street daily holdings file', ishares: 'iShares holdings file', invesco: 'Invesco holdings file', vanguard: 'Vanguard', stockanalysis: 'stockanalysis.com (top holdings only)', yahoo: 'Yahoo (top holdings only)' }

function money(v) {
  if (v == null) return '--'
  return Number(v).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
}

function capText(v) {
  if (v == null) return '--'
  const a = Math.abs(v)
  if (a >= 1e12) return `$${(v / 1e12).toFixed(2)}T`
  if (a >= 1e9) return `$${(v / 1e9).toFixed(1)}B`
  if (a >= 1e6) return `$${Math.round(v / 1e6)}M`
  return `$${Math.round(v).toLocaleString()}`
}

function RangeBar({ pos }) {
  if (pos == null) return <span style={dim}>--</span>
  const x = Math.max(0, Math.min(1, pos)) * 100
  const c = pos >= 0.8 ? POS : pos <= 0.2 ? NEG : '#ffb74d'
  return (
    <div title={`${Math.round(x)}% of the way from the 52-week low to the high`} style={{ position: 'relative', height: 6, minWidth: 70, background: 'rgba(128,128,128,0.22)', borderRadius: 3 }}>
      <div style={{ position: 'absolute', top: -2, left: `calc(${x}% - 2px)`, width: 4, height: 10, borderRadius: 2, background: c }} />
    </div>
  )
}

function HoldingsTable({ rows, p, charted, owned, onPick, watch, onWatch }) {
  const per = PERIODS.find(x => x.k === p)
  const [sort, setSort] = useState({ key: 'weight', dir: -1 })
  const sorted = useMemo(() => {
    const out = [...rows]
    const { key, dir } = sort
    out.sort((a, b) => {
      const av = a[key], bv = b[key]
      if (av == null && bv == null) return 0
      if (av == null) return 1
      if (bv == null) return -1
      if (typeof av === 'string') return av.localeCompare(bv) * dir
      return (av - bv) * dir
    })
    return out
  }, [rows, sort])
  const cols = [
    { key: 'ticker', l: 'Ticker', left: true },
    { key: 'name', l: 'Description', left: true },
    { key: 'weight', l: 'Weight' },
    { key: 'market_cap', l: 'Mkt cap', title: 'Market capitalization' },
    { key: 'price', l: 'Price' },
    { key: 'chg_1d', l: 'Day' },
    ...(p !== 'chg_1d' ? [{ key: p, l: per.l }] : []),
    { key: 'low_52w', l: '52-wk low' },
    { key: 'range_pos', l: '52-wk range', title: "Where today's price sits between the 52-week low and high" },
    { key: 'high_52w', l: '52-wk high' },
    { key: 'off_high', l: 'From high', title: 'Percent below the 52-week high' },
    { key: 'pe', l: 'P/E', title: 'Trailing 12-month price / earnings; blank when earnings are negative' },
    { key: 'div_yield', l: 'Yield', title: 'Forward dividend yield' },
    { key: 'above_50', l: '50d', title: 'Price above or below its 50-day average' },
    { key: 'above_200', l: '200d', title: 'Price above or below its 200-day average' },
  ]
  const clickSort = key => setSort(prev => (prev.key === key ? { key, dir: -prev.dir } : { key, dir: key === 'ticker' || key === 'name' ? 1 : -1 }))
  const ab = v => (v == null ? <span style={dim}>--</span> : <span style={{ color: v ? POS : NEG }}>{v ? '▲' : '▼'}</span>)
  return (
    <div style={{ overflowX: 'auto' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            {cols.map(c => (
              <th key={c.key} style={{ ...(c.left ? thl : th), cursor: 'pointer', whiteSpace: 'nowrap', ...(c.key === 'range_pos' ? { textAlign: 'center' } : {}) }}
                title={c.title || 'Sort'} onClick={() => clickSort(c.key)} aria-sort={sort.key === c.key ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}>
                {c.l}{sort.key === c.key ? (sort.dir > 0 ? ' ▲' : ' ▼') : ''}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map(r => {
            const on = charted === r.ticker
            return (
              <tr key={r.ticker} style={{ background: on ? 'rgba(92,143,214,0.16)' : undefined, borderTop: '1px solid var(--grid-line)' }}>
                <td style={tdl}>
                  <button onClick={() => onPick(r.ticker)} title={`Chart ${r.ticker}`} style={{
                    background: 'none', border: 'none', padding: 0, cursor: 'pointer', color: 'var(--accent)', fontWeight: 700, fontSize: '0.8rem',
                    textDecoration: on ? 'underline' : 'none',
                  }}>{r.ticker}</button>
                  {owned.has(r.ticker) && <span title="You hold this" style={{ color: WARN, marginLeft: 5, fontSize: '0.62rem' }}>●</span>}
                  {watch && (watch.symbols.includes(r.ticker) ? (
                    <span title="On the Fundamentals watchlist" style={{ ...dim, marginLeft: 6, fontSize: '0.66rem' }}>✓ watch</span>
                  ) : (
                    <button type="button" onClick={() => onWatch(r.ticker)} disabled={watch.busy || watch.symbols.length >= watch.max}
                      title={watch.symbols.length >= watch.max ? `The Fundamentals watchlist is full (${watch.max})` : `Add ${r.ticker} to the Fundamentals watchlist`}
                      style={{ marginLeft: 6, fontSize: '0.62rem', padding: '0 5px', borderRadius: 3, cursor: 'pointer',
                        background: 'transparent', color: 'var(--text-dim)', border: '1px solid var(--grid-line)' }}>+ watch</button>
                  ))}
                </td>
                <td style={{ ...tdl, maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={r.name}>{r.name}</td>
                <td style={td}>{n(r.weight, 2, '%')}</td>
                <td style={td}>{capText(r.market_cap)}</td>
                <td style={{ ...td, fontWeight: 600 }}>{money(r.price)}</td>
                <td style={{ ...td, color: tone(r.chg_1d) }}>{signed(r.chg_1d, 2, '%')}</td>
                {p !== 'chg_1d' && <td style={{ ...td, color: tone(r[p]) }}>{signed(r[p], 1, '%')}</td>}
                <td style={td}>{money(r.low_52w)}</td>
                <td style={{ ...td, padding: '4px 10px' }}><RangeBar pos={r.range_pos} /></td>
                <td style={td}>{money(r.high_52w)}</td>
                <td style={{ ...td, color: r.off_high != null && r.off_high <= -20 ? NEG : undefined }}>{signed(r.off_high, 1, '%')}</td>
                <td style={td}>{n(r.pe, 1)}</td>
                <td style={td}>{n(r.div_yield, 2, '%')}</td>
                <td style={td}>{ab(r.above_50)}</td>
                <td style={td}>{ab(r.above_200)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function SectorDetail({ fund, p, pf, onClose }) {
  const boxRef = useRef(null)
  const nonceRef = useRef(0)
  const nextNonce = () => { nonceRef.current += 1; return nonceRef.current }
  const [request, setRequest] = useState(() => ({ ticker: fund.ticker, ...CHART_WINDOW[p], nonce: nextNonce() }))
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [owned, setOwned] = useState(() => new Set())
  // The Fundamentals watchlist ({ symbols, max, busy, error }), for the "+ watch" buttons.
  const [watch, setWatch] = useState(null)
  useEffect(() => {
    pf('/api/fundamentals/watchlist')
      .then(r => r.json())
      .then(d => { if (Array.isArray(d.symbols)) setWatch({ symbols: d.symbols, max: d.max, busy: false, error: null }) })
      .catch(() => {})
  }, [pf])
  const addWatch = ticker => {
    setWatch(w => ({ ...w, busy: true, error: null }))
    pf('/api/fundamentals/watchlist', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ add: ticker }) })
      .then(r => r.json())
      .then(d => setWatch(w => (Array.isArray(d.symbols)
        ? { symbols: d.symbols, max: d.max, busy: false, error: null }
        : { ...w, busy: false, error: d.error || 'Could not add it' })))
      .catch(e => setWatch(w => ({ ...w, busy: false, error: e.message })))
  }

  // A different tile opens the chart for that fund at the current timeframe.
  // (`p` is read when the fund changes; the chart has its own timeframe buttons.)
  const openedRef = useRef(fund.ticker)
  useEffect(() => {
    if (openedRef.current === fund.ticker) return
    openedRef.current = fund.ticker
    setRequest({ ticker: fund.ticker, ...CHART_WINDOW[p], nonce: nextNonce() })
  }, [fund.ticker]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    let live = true
    setData(null)
    setError(null)
    pf(`/api/macro/breadth/holdings/${encodeURIComponent(fund.ticker)}?limit=20`)
      .then(r => r.json())
      .then(d => { if (live) { if (d.error) setError(d.error); else setData(d) } })
      .catch(e => { if (live) setError(e.message) })
    return () => { live = false }
  }, [pf, fund.ticker])

  useEffect(() => {
    pf('/api/etf-screen/tickers')
      .then(r => r.json())
      .then(d => setOwned(new Set((d.tickers || []).map(t => String(t.ticker || '').toUpperCase()))))
      .catch(() => {})
  }, [pf])

  useEffect(() => { boxRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [fund.ticker])

  // A holding keeps whatever timeframe the chart is on now.
  const chart = ticker => {
    setRequest({ ticker, nonce: nextNonce() })
    boxRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  const src = data?.source ? (SOURCE_LABEL[data.source] || data.source) : null
  return (
    <div ref={boxRef} style={{ ...card, scrollMarginTop: 8 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
          <span style={{ fontWeight: 800, fontSize: '1rem' }}>{fund.ticker}</span>
          <span style={{ color: 'var(--text-dim)', fontSize: '0.85rem' }}>{fund.name}</span>
          {request.ticker !== fund.ticker && (
            <button className="btn btn-secondary" style={{ fontSize: '0.7rem', padding: '1px 8px' }} onClick={() => chart(fund.ticker)}>
              Back to {fund.ticker} chart
            </button>
          )}
        </div>
        <button onClick={onClose} aria-label="Close sector detail" title="Close" style={{ background: 'none', border: 'none', color: 'var(--text-dim)', fontSize: '1.2rem', cursor: 'pointer' }}>×</button>
      </div>
      <ETFScreen embedded request={request} />
      <div style={{ ...label, marginTop: 10 }}>Top holdings {data ? `· ${data.holdings.length} largest, ${n(data.top_weight, 1, '%')} of the fund` : ''}</div>
      {error ? (
        <p style={{ color: 'var(--neg-2)', fontSize: '0.8rem' }}>Could not load the holdings: {error}</p>
      ) : !data ? (
        <div role="status" style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: '0.8rem', ...dim, padding: '10px 0' }}>
          <span className="spinner" style={{ width: 16, height: 16, borderWidth: 2 }} aria-hidden="true" /> Loading {fund.ticker} holdings and prices...
        </div>
      ) : (
        <>
          <HoldingsTable rows={data.holdings} p={p} charted={request.ticker} owned={owned} onPick={chart} watch={watch} onWatch={addWatch} />
          {watch?.error && <p style={{ color: 'var(--neg-2)', fontSize: '0.78rem', margin: '6px 0 0' }}>{watch.error}</p>}
          <p style={note}>
            Click a ticker to chart it above; click a column to sort. Prices through {data.as_of || '--'} (Yahoo, not adjusted for dividends); the 52-week range uses
            intraday highs and lows. P/E is trailing (blank when earnings are negative); yield is the forward dividend yield. {owned.size ? <><span style={{ color: WARN }}>●</span> = you hold it. </> : null}
            &quot;+ watch&quot; adds a stock to the Fundamentals tab&apos;s watchlist{watch ? ` (${watch.symbols.length} of ${watch.max})` : ''}.
            Holdings{src ? `: ${src}` : ''}{data.holdings_as_of ? `, as of ${data.holdings_as_of}` : ''}{data.coverage_pct != null && data.coverage_pct < 95 ? ` (only ${n(data.coverage_pct, 0, '%')} of the fund is disclosed there)` : ''}.
          </p>
        </>
      )}
    </div>
  )
}

function CrossAsset({ rows, onChart }) {
  return (
    <div style={card}>
      <div style={label}>Cross-asset</div>
      <table style={{ width: '100%', borderCollapse: 'collapse', marginTop: 4 }}>
        <thead><tr><th style={thl}>Asset</th><th style={th}>Price</th><th style={th}>Today</th><th style={th}>1 month</th><th style={th}>Trend</th></tr></thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.ticker}>
              <td style={tdl}><ChartLink ticker={r.ticker} label={r.ticker === 'BTC-USD' ? 'BTC' : r.ticker} onOpen={onChart} /><span style={sub}>{r.name}</span></td>
              <td style={td}>{r.price >= 10000 ? r.price.toLocaleString(undefined, { maximumFractionDigits: 0 }) : n(r.price, 2)}</td>
              <td style={{ ...td, color: tone(r.chg_1d) }}>{signed(r.chg_1d, 1, '%')}</td>
              <td style={td}>{signed(r.chg_1m, 1, '%')}</td>
              <td style={{ ...td, color: r.above_50 ? POS : NEG }}>{r.above_50 ? 'above' : 'below'} 50d</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ─── Backtest log ───────────────────────────────────────────────────────────

function BacktestLog({ log, pf }) {
  const [busy, setBusy] = useState(false)
  if (!log) return null
  const download = () => {
    setBusy(true)
    pf('/api/macro/breadth/log')
      .then(r => r.blob())
      .then(b => {
        const url = URL.createObjectURL(b)
        const a = document.createElement('a')
        a.href = url
        a.download = 'breadth_daily_log.csv'
        a.click()
        URL.revokeObjectURL(url)
      })
      .finally(() => setBusy(false))
  }
  return (
    <div style={{ ...card, fontSize: '0.8rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <div>
          <strong>Backtest data log</strong> · live record: {log.live_days} trading day{log.live_days === 1 ? '' : 's'}{log.live_since ? ` since ${log.live_since}` : ''}
          {' '}({log.live_final} final) · rebuilt history: {log.backfill_days} days{log.backfill_since ? ` from ${log.backfill_since}` : ''} (survivorship-biased)
          {' '}· CBOE put/call: {log.put_call_days} days{log.put_call_since ? ` from ${log.put_call_since}` : ''}
        </div>
        <button className="btn btn-secondary" style={{ fontSize: '0.72rem', padding: '2px 10px' }} disabled={busy} onClick={download}>
          {busy ? 'Preparing...' : 'Download log (CSV)'}
        </button>
      </div>
      <p style={note}>
        One row per trading day: % of members above their 50/200-day, net new highs, sector and country counts, ratio gauges, S&amp;P level and drawdown,
        HY spread, futures positioning (shifted to its Friday release) and put/call. The app records the final row after each close, even if this tab is not opened.
        Use the live rows to test a rule honestly; the rebuilt rows are only a first look.
      </p>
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
      <div role="dialog" aria-modal="true" aria-labelledby="breadth-help-title" onClick={e => e.stopPropagation()}
        style={{ ...panel, background: 'var(--card-bg, #121a2b)', maxWidth: 660, maxHeight: '85vh', overflowY: 'auto', padding: '1.1rem 1.4rem', fontSize: '0.84rem', lineHeight: 1.5 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between' }}>
          <div id="breadth-help-title" style={{ fontSize: '1.05rem', fontWeight: 700 }}>Market breadth</div>
          <button onClick={onClose} aria-label="Close" style={{ background: 'none', border: 'none', color: 'var(--text-dim)', fontSize: '1.1rem', cursor: 'pointer' }}>×</button>
        </div>
        <div style={h}>What it is</div>
        <p style={{ margin: 0 }}>Whether a market move is carried by many stocks or a few. A rally where most members, sectors and countries are above their averages is broad; one led by a handful of large stocks is narrow and has less behind it.</p>
        <div style={h}>How to read it</div>
        <ul style={{ paddingLeft: '1.2rem', margin: 0 }}>
          <li style={li}><strong>Headline</strong>: Broad when 60%+ of S&amp;P 500 members are above their 200-day average, Mixed at 40-60%, Narrow below 40%.</li>
          <li style={li}><strong>Divergence flags</strong>: the index near its high while participation or credit is weakening - the classic warning that leadership is thinning.</li>
          <li style={li}><strong>Positioning</strong>: CFTC futures data. Asset managers move slowly; leveraged funds turn quickly. Extremes show who is already committed.</li>
          <li style={li}><strong>Put/call</strong>: high = fear (more puts), low = complacency. Extremes tend to be contrarian.</li>
          <li style={li}><strong>Ratio gauges</strong>: each ratio against its own 50-day average. RSP/SPY rising means the average stock keeps up with the giants.</li>
          <li style={li}><strong>Small caps vs. large caps - the long view</strong>: IWM ÷ SPY since 2000 with its 10 and 20-year averages. Rising = investors confident enough to buy smaller, riskier companies; a long slide = money hiding in the biggest names.</li>
        </ul>
        <div style={h}>Backtesting</div>
        <p style={{ margin: 0 }}>Every trading day the app saves the readings to its database. Rows rebuilt from today&apos;s member list are kept separately and marked: they miss stocks that left the index, so they flatter the past. Download the log as CSV from the bottom of the tab.</p>
        <p style={{ fontSize: '0.74rem', ...dim, margin: '12px 0 0' }}>Context only: none of these readings votes in the Risk Consensus. Describes conditions only - not a recommendation to buy, sell or reposition anything.</p>
      </div>
    </div>
  )
}

// ─── Main tab ───────────────────────────────────────────────────────────────

export default function BreadthTab({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)
  const [help, setHelp] = useState(false)
  const [sectorPeriod, setSectorPeriod] = useState('chg_1d')
  const [chartTicker, setChartTicker] = useState(null) // a country / cross-asset fund in the pop-up chart
  // The clicked sector / index tile, kept in the address (&fund=XLK) so it is
  // still open after visiting another tab or reloading.
  const [searchParams, setSearchParams] = useSearchParams()
  const fundParam = (searchParams.get('fund') || '').toUpperCase()
  const setFundParam = useCallback((ticker) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev)
      if (ticker) next.set('fund', ticker)
      else next.delete('fund')
      return next
    }, { replace: true })
  }, [setSearchParams])

  const load = useCallback((force = false) => {
    setLoading(true)
    setError(null)
    pf('/api/macro/breadth', {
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
            <span style={{ color: 'var(--neg-2)' }}>Could not build the breadth view: {error}</span>
            <div style={{ marginTop: 8 }}><button className="btn btn-primary" onClick={() => load(false)}>Retry</button></div>
          </>
        ) : (
          <div role="status" aria-live="polite" data-busy-label-off style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.9rem' }}>
            <span className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} aria-hidden="true" />
            <div style={{ fontSize: '0.95rem', color: 'var(--text)' }}>Measuring market breadth...</div>
            <div style={{ fontSize: '0.78rem' }}>Prices every S&amp;P 500 member plus sector and country funds; the first load takes about a minute, then it is cached.</div>
          </div>
        )}
      </div>
    )
  }

  const openHelp = () => setHelp(true)
  const fundTile = fundParam ? [...data.sectors, ...data.benchmarks].find(t => t.ticker === fundParam) : null
  const fund = fundTile ? { ticker: fundTile.ticker, name: fundTile.name } : null
  return (
    <div>
      <div style={{ display: 'flex', justifyContent: 'flex-end', alignItems: 'center', gap: 8, fontSize: '0.72rem', ...dim, marginBottom: 6 }}>
        Data through {data.as_of} · built {data.generated_at}
        <button className="btn btn-secondary" style={{ fontSize: '0.72rem', padding: '2px 10px' }} disabled={loading} onClick={() => load(true)}>
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>
      {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem', marginBottom: 6 }}>{error}</div>}
      <Headline h={data.headline} onHelp={openHelp} />
      <Members m={data.members} spx={data.spx} flags={data.divergences || []} log={data.log} onHelp={openHelp} />
      <Positioning pos={data.positioning} pc={data.put_call} onHelp={openHelp} />
      <Global gl={data.global_} onHelp={openHelp} onChart={setChartTicker} />
      <Sectors sectors={data.sectors} bench={data.benchmarks} p={sectorPeriod} setP={setSectorPeriod}
        selected={fund?.ticker} onPick={t => setFundParam(fund?.ticker === t.ticker ? null : t.ticker)} />
      {fund && <SectorDetail fund={fund} p={sectorPeriod} pf={pf} onClose={() => setFundParam(null)} />}
      <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', marginBottom: '0.75rem' }}>
        {data.gauges.map(g => <Gauge key={g.key} g={g} />)}
      </div>
      <SmallVsLarge pf={pf} />
      <CrossAsset rows={data.cross_asset} onChart={setChartTicker} />
      <BacktestLog log={data.log} pf={pf} />
      <p style={{ fontSize: '0.72rem', ...dim }}>
        Sector ETFs (SPDR) stand in for the 11 S&amp;P sectors. &quot;50d&quot; compares today&apos;s price with its 50-day average. Ratio gauges compare each ratio with
        its own 50-day average. Prices from Yahoo Finance; positioning from the CFTC; put/call from CBOE; HY spread from FRED{data.fred_key_required ? ' (add a FRED key in Settings to see it)' : ''}.
        Describes conditions only.
      </p>
      {help && <HelpModal onClose={() => setHelp(false)} />}
      {chartTicker && <FullChartModal ticker={chartTicker} onClose={() => setChartTicker(null)} />}
    </div>
  )
}

import React, { useCallback, useEffect, useMemo, useState } from 'react'
import Plot from '../components/ThemedPlot'
import FullChartModal from '../components/FullChartModal'

// Fundamentals tab: a watchlist of up to 30 US-listed stocks with valuation,
// growth, quality and dividend figures, and a detail card per stock. Data and
// math come from /api/fundamentals (backend/fundamentals.py): Yahoo always,
// Tiingo's statements on top when Tiingo is enabled. Refreshed once a day.

const POS = '#4caf50'
const NEG = '#ef5350'

const panel = { background: 'var(--p-0e1525)', border: '1px solid var(--grid-line)', borderRadius: 8, padding: '0.75rem 1rem' }
const label = { fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)' }
const th = { textAlign: 'right', padding: '4px 8px', fontSize: '0.62rem', color: 'var(--text-dim-2)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.5, cursor: 'pointer', whiteSpace: 'nowrap', userSelect: 'none' }
const td = { padding: '5px 8px', fontSize: '0.8rem', textAlign: 'right', fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }
const tdl = { ...td, textAlign: 'left' }
const dim = { color: 'var(--text-dim-2)' }
const sub = { ...dim, fontSize: '0.72rem', marginLeft: 6 }
const hp = { margin: '0.35rem 0' }
const hul = { paddingLeft: '1.2rem', margin: '0.35rem 0' }

const n = (v, d = 1, suffix = '') => (v == null || Number.isNaN(Number(v)) ? '--' : `${Number(v).toFixed(d)}${suffix}`)
const signed = (v, d = 1, suffix = '%') => (v == null ? '--' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(d)}${suffix}`)
const money = v => (v == null ? '--' : `$${Number(v).toFixed(2)}`)
function big(v) {
  if (v == null) return '--'
  const a = Math.abs(v)
  return a >= 1e12 ? `$${(v / 1e12).toFixed(2)}T` : a >= 1e9 ? `$${(v / 1e9).toFixed(1)}B` : a >= 1e6 ? `$${(v / 1e6).toFixed(0)}M` : `$${v.toFixed(0)}`
}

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

// key, header, render, sort value
const COLUMNS = [
  { k: 'price', h: 'Price', r: x => money(x.price) },
  { k: 'market_cap', h: 'Mkt cap', r: x => big(x.market_cap) },
  { k: 'pe', h: 'P/E', r: x => n(x.pe) },
  { k: 'fwd_pe', h: 'Fwd P/E', r: x => n(x.fwd_pe) },
  { k: 'eps_growth_est', h: 'EPS growth est.', r: x => signed(x.eps_growth_est, 0) },
  { k: 'peg', h: 'PEG', r: x => n(x.peg, 2) },
  { k: 'rev_growth', h: 'Rev growth / yr', r: x => signed(x.rev_growth) },
  { k: 'net_margin', h: 'Net margin', r: x => n(x.net_margin, 1, '%') },
  { k: 'fcf_yield', h: 'FCF yield', r: x => n(x.fcf_yield, 1, '%') },
  { k: 'net_debt_ebitda', h: 'Net debt / EBITDA', r: x => (x.net_debt_ebitda != null && x.net_debt_ebitda < 0 ? 'net cash' : n(x.net_debt_ebitda)) },
  { k: 'div_yield', h: 'Div yield', r: x => n(x.div_yield, 2, '%') },
  { k: 'payout', h: 'Payout', r: x => n(x.payout, 0, '%') },
  { k: 'payout_fcf', h: 'Payout of FCF', r: x => n(x.payout_fcf, 0, '%') },
  { k: 'div_growth', h: 'Div growth / yr', r: x => signed(x.div_growth) },
]

function RangeBar({ pos }) {
  if (pos == null) return <span style={dim}>--</span>
  return (
    <div title={`${pos}% of the way from the 52-week low to the high`} style={{ position: 'relative', width: 70, height: 6, background: 'rgba(128,128,128,0.25)', borderRadius: 3, display: 'inline-block' }}>
      <div style={{ position: 'absolute', left: `calc(${Math.min(100, Math.max(0, pos))}% - 2px)`, top: -3, width: 4, height: 12, background: '#fff', borderRadius: 1 }} />
    </div>
  )
}

// ─── Watchlist table ────────────────────────────────────────────────────────

function Watchlist({ rows, selected, onSelect, onRemove }) {
  const [sort, setSort] = useState({ k: null, dir: -1 })
  const sorted = useMemo(() => {
    if (!sort.k) return rows
    const val = x => (sort.k === 'symbol' ? x.symbol : x[sort.k])
    return [...rows].sort((a, b) => {
      const va = val(a)
      const vb = val(b)
      if (va == null) return 1
      if (vb == null) return -1
      return (va > vb ? 1 : va < vb ? -1 : 0) * sort.dir
    })
  }, [rows, sort])
  const click = k => setSort(s => ({ k, dir: s.k === k ? -s.dir : (k === 'symbol' ? 1 : -1) }))
  const arrow = k => (sort.k === k ? (sort.dir > 0 ? ' ▲' : ' ▼') : '')
  return (
    <div style={{ ...panel, overflowX: 'auto', marginBottom: '0.75rem' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            <th style={{ ...th, textAlign: 'left' }} onClick={() => click('symbol')}>Stock{arrow('symbol')}</th>
            {COLUMNS.map(c => <th key={c.k} style={th} onClick={() => click(c.k)}>{c.h}{arrow(c.k)}</th>)}
            <th style={th} onClick={() => click('range_pos')}>52-wk range{arrow('range_pos')}</th>
            <th style={th} />
          </tr>
        </thead>
        <tbody>
          {sorted.map(x => (
            <tr key={x.symbol} onClick={() => !x.missing && onSelect(x.symbol)}
              style={{ cursor: 'pointer', background: selected === x.symbol ? 'rgba(92,143,214,0.14)' : undefined, borderTop: '1px solid var(--grid-line)' }}>
              <td style={tdl}><strong>{x.symbol}</strong><span style={sub}>{x.missing ? 'no data' : (x.name || '').slice(0, 26)}</span></td>
              {COLUMNS.map(c => (
                <td key={c.k} style={{ ...td, color: ['eps_growth_est', 'rev_growth', 'div_growth'].includes(c.k) && x[c.k] != null ? (x[c.k] >= 0 ? POS : NEG) : undefined }}>
                  {x.missing || (x.is_fund && !['price', 'market_cap'].includes(c.k)) ? '' : c.r(x)}
                </td>
              ))}
              <td style={td}>{!x.missing && <RangeBar pos={x.range_pos} />}</td>
              <td style={td}>
                <button onClick={e => { e.stopPropagation(); onRemove(x.symbol) }} aria-label={`Remove ${x.symbol}`} title={`Remove ${x.symbol}`}
                  style={{ background: 'none', border: 'none', color: 'var(--text-dim)', cursor: 'pointer', fontSize: '0.9rem' }}>×</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Reveal title="What each column means">
        <ul style={hul}>
          <li><strong>P/E</strong> - price ÷ earnings per share over the last 12 months. <strong>Fwd P/E</strong> uses analysts&apos; average EPS estimate for the fiscal year in progress.</li>
          <li><strong>EPS growth est.</strong> - how much higher that estimate is than the last 12 months&apos; EPS. <strong>PEG</strong> = forward P/E ÷ that growth; under 1 means the price looks low for the expected growth, but a one-year jump (a rebound from a bad year) can make it look cheaper than it is.</li>
          <li><strong>Rev growth / yr</strong> - average yearly revenue growth across the statements available (4-5 years).</li>
          <li><strong>Net margin</strong> - profit ÷ revenue in the last full fiscal year. <strong>FCF yield</strong> - free cash flow (operating cash minus capital spending) ÷ market value: the cash return if the whole company were bought today.</li>
          <li><strong>Net debt / EBITDA</strong> - debt minus cash, in years of operating earnings. Under about 2 is comfortable; &quot;net cash&quot; means more cash than debt.</li>
          <li><strong>Div yield</strong> - latest payment × payments a year ÷ price. <strong>Payout</strong> - dividends paid ÷ profit; <strong>payout of FCF</strong> - ÷ free cash flow. Above 100% means the dividend cost more than the company earned or generated that year.</li>
          <li><strong>Div growth / yr</strong> - average yearly growth of dividends per share over the complete years shown. <strong>52-wk range</strong> - where the price sits between the year&apos;s low (left) and high (right).</li>
          <li>Click a column to sort; click a row for the detail card below. Funds (ETFs) show price only.</li>
        </ul>
      </Reveal>
    </div>
  )
}

// ─── Detail card ────────────────────────────────────────────────────────────

function KV({ k, hint, v, color }) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', padding: '3px 0' }}>
      <span>{k}{hint && <span style={sub}>{hint}</span>}</span>
      <span style={{ fontWeight: 600, fontVariantNumeric: 'tabular-nums', color }}>{v}</span>
    </div>
  )
}

function Bars({ title, years, values, color, digits, axis = 'Fiscal year' }) {
  if (!years?.length) return <div><div style={label}>{title}</div><p style={{ ...dim, fontSize: '0.8rem' }}>No history.</p></div>
  return (
    <div>
      <div style={label}>{title}</div>
      <Plot
        data={[{
          x: years.map(String), y: values, type: 'bar', marker: { color },
          text: values.map(v => (v == null ? '' : v.toFixed(digits))), textposition: 'outside', cliponaxis: false,
          hovertemplate: `${axis} %{x}: %{y}<extra></extra>`,
        }]}
        layout={{
          height: 240, margin: { t: 10, b: 48, l: 10, r: 10 }, bargap: 0.15, showlegend: false,
          // Years are labels, not numbers: a category axis shows each year once and nothing in between.
          xaxis: { type: 'category', title: { text: axis, font: { size: 11 } }, tickfont: { size: 12 } },
          // Headroom so the value printed above the tallest bar is not cut off.
          yaxis: { visible: false, range: [Math.min(0, ...values.filter(v => v != null)) * 1.2, Math.max(0, ...values.filter(v => v != null)) * 1.2] },
        }}
        config={{ responsive: true, displayModeBar: false }}
        style={{ width: '100%', height: 240 }}
        useResizeHandler
      />
    </div>
  )
}

function Detail({ x, onChart }) {
  if (!x) return null
  const est = x.estimates || []
  const b = x.bars || {}
  return (
    <div style={{ ...panel, marginBottom: '0.75rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: 8 }}>
        <div style={{ fontSize: '1rem', fontWeight: 800 }}>
          {x.symbol} · {x.name}
          <button type="button" className="btn btn-secondary" style={{ fontSize: '0.7rem', padding: '1px 8px', marginLeft: 10 }}
            onClick={() => onChart(x.symbol)}>Chart</button>
        </div>
        <div style={{ fontSize: '0.72rem', ...dim }}>{[x.sector, x.industry].filter(Boolean).join(' · ')} · {x.source} · data saved {x.fetched_on}</div>
      </div>
      {x.is_fund ? (
        <p style={{ fontSize: '0.8rem', ...dim }}>This is a fund: it has a price ({money(x.price)}) but no company statements.</p>
      ) : (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '1.5rem', marginTop: 8 }}>
            <div>
              <div style={label}>Valuation</div>
              <KV k="Price" v={money(x.price)} />
              <KV k="Market value" v={big(x.market_cap)} />
              <KV k="P/E" hint="last 12 months" v={n(x.pe)} />
              <KV k="Forward P/E" hint={x.fwd_year ? `FY ${x.fwd_year} estimate` : ''} v={n(x.fwd_pe)} />
              <KV k="PEG" hint="forward P/E ÷ growth" v={n(x.peg, 2)} />
              <KV k="EV / EBITDA" v={n(x.ev_ebitda)} />
              <KV k="EV / free cash flow" v={n(x.ev_fcf)} />
              <KV k="Free cash flow yield" v={n(x.fcf_yield, 1, '%')} />
              <KV k="Beta" v={n(x.beta, 2)} />
            </div>
            <div>
              <div style={label}>Growth and quality</div>
              <KV k="Revenue, last year" v={signed(x.rev_last_year)} color={x.rev_last_year != null ? (x.rev_last_year >= 0 ? POS : NEG) : undefined} />
              <KV k="Revenue per year" hint={`${x.growth_years} years`} v={signed(x.rev_growth)} />
              <KV k="EPS per year" hint={`${x.growth_years} years`} v={signed(x.eps_growth)} />
              <KV k="EPS estimate" hint={x.fwd_year ? `FY ${x.fwd_year}` : ''} v={x.eps_est != null ? `${money(x.eps_est)} (${signed(x.eps_growth_est, 0)})` : '--'} />
              <KV k="Net margin" v={n(x.net_margin, 1, '%')} />
              <KV k="Free cash flow margin" v={n(x.fcf_margin, 1, '%')} />
              <KV k="Net debt / EBITDA" v={x.net_debt_ebitda != null && x.net_debt_ebitda < 0 ? 'net cash' : n(x.net_debt_ebitda)} />
            </div>
            <div>
              <div style={label}>Dividend</div>
              {x.div_rate ? (
                <>
                  <KV k="Yield" v={n(x.div_yield, 2, '%')} />
                  <KV k="Annual rate" hint={`${x.div_frequency} payments a year`} v={money(x.div_rate)} />
                  <KV k="Last payment" hint={x.div_last_date} v={money(x.div_last_amount)} />
                  <KV k="Payout of earnings" v={n(x.payout, 0, '%')} color={x.payout > 100 ? NEG : undefined} />
                  <KV k="Payout of free cash flow" v={n(x.payout_fcf, 0, '%')} color={x.payout_fcf > 100 ? NEG : undefined} />
                  <KV k="Growth per year" hint={`${x.div_years} years`} v={signed(x.div_growth)} />
                </>
              ) : <p style={{ fontSize: '0.8rem', ...dim }}>No dividend in the last year.</p>}
              {est.length > 0 && (
                <>
                  <div style={{ ...label, marginTop: 12 }}>Analyst estimates{x.estimates_source === 'Alpha Vantage' ? ' (Alpha Vantage)' : ''}</div>
                  <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                    <thead><tr><th style={{ ...th, textAlign: 'left', cursor: 'default' }} /><th style={{ ...th, cursor: 'default' }}>EPS</th><th style={{ ...th, cursor: 'default' }}>Revenue</th><th style={{ ...th, cursor: 'default' }}>Analysts</th></tr></thead>
                    <tbody>
                      {est.map(e => (
                        <tr key={e.year}>
                          <td style={tdl}>FY {e.year}</td>
                          <td style={td}>{money(e.eps)}</td>
                          <td style={td}>{e.revenue != null ? `$${e.revenue}B` : '--'}</td>
                          <td style={{ ...td, ...dim }}>{e.analysts ?? '--'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </>
              )}
            </div>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))', gap: '1.5rem', marginTop: 12 }}>
            <Bars title="Revenue ($B)" years={b.years} values={b.revenue} color="#4a7fd6" digits={0} />
            <Bars title="Earnings per share ($)" years={b.years} values={b.eps} color="#2ea043" digits={2} />
            <Bars title="Dividends paid per share ($)" years={b.dividends?.years} values={b.dividends?.values} color="#a371f7" digits={2} axis="Calendar year" />
          </div>
          <Reveal title="How to read this card">
            <ul style={hul}>
              <li><strong>Valuation</strong> - what you pay. EV (enterprise value) = market value + debt − cash: the price of the whole business. EV / EBITDA and EV / free cash flow compare that with what the business earns, ignoring how it is financed, so companies with different debt loads compare fairly. <strong>Beta</strong> - how much the stock has moved relative to the S&amp;P 500 (1 = the same, below 1 = steadier).</li>
              <li><strong>Growth and quality</strong> - &quot;per year&quot; figures are average yearly growth across the statements shown. Margins show how much of each dollar of sales is kept as profit or cash. Cyclical companies (energy, materials) swing widely, so one year&apos;s margin or growth says little on its own - look at the bars.</li>
              <li><strong>Dividend</strong> - payout under about 60-70% of earnings and under 100% of free cash flow leaves room to keep paying and raising it. A payout above 100% for one year can be a bad year; several in a row is a warning.</li>
              <li><strong>Analyst estimates</strong> - the average forecast for upcoming fiscal years and how many analysts contributed. Fewer analysts further out means a less reliable number.</li>
              <li><strong>Bars</strong> - one bar per year, labelled underneath. Revenue (billions of dollars) and earnings per share are by <strong>fiscal year</strong> from the annual statements - for most companies that is the calendar year, but some (for example NVIDIA, whose year ends in January) are a year ahead of the calendar. Dividends per share are totals of the payments in each complete <strong>calendar year</strong>.</li>
            </ul>
          </Reveal>
        </>
      )}
    </div>
  )
}

// ─── Main tab ───────────────────────────────────────────────────────────────

export default function FundamentalsTab({ pf }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [ticker, setTicker] = useState('')
  const [selected, setSelected] = useState(null)
  const [chartTicker, setChartTicker] = useState(null)

  const call = useCallback((body) => {
    setBusy(true)
    setError(null)
    const opts = body
      ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }
      : {}
    return pf('/api/fundamentals', opts)
      .then(r => r.json())
      .then(d => {
        if (d.error) { setError(d.error); return false }
        setData(d)
        return true
      })
      .catch(e => { setError(e.message); return false })
      .finally(() => setBusy(false))
  }, [pf])

  useEffect(() => { call(null) }, [call])

  const rows = data?.rows || []
  const current = rows.find(r => r.symbol === selected) || rows.find(r => !r.missing)

  const add = e => {
    e.preventDefault()
    const t = ticker.trim().toUpperCase()
    if (!t) return
    call({ add: t }).then(ok => { if (ok) { setTicker(''); setSelected(t) } })
  }

  if (!data) {
    return (
      <div className="card" style={{ padding: '2.5rem 1.25rem', textAlign: 'center', color: 'var(--text-dim)' }}>
        {error ? (
          <>
            <span style={{ color: 'var(--neg-2)' }}>Could not load fundamentals: {error}</span>
            <div style={{ marginTop: 8 }}><button className="btn btn-primary" onClick={() => call(null)}>Retry</button></div>
          </>
        ) : (
          <div role="status" aria-live="polite" data-busy-label-off style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.9rem' }}>
            <span className="spinner" style={{ width: 40, height: 40, borderWidth: 3 }} aria-hidden="true" />
            <div style={{ fontSize: '0.95rem', color: 'var(--text)' }}>Loading company fundamentals...</div>
            <div style={{ fontSize: '0.78rem' }}>The first load of the day fetches each stock&apos;s statements; after that it opens instantly.</div>
          </div>
        )}
      </div>
    )
  }

  const sourceLine = data.tiingo_enabled ? 'Tiingo statements when available, Yahoo for the rest' : 'Yahoo Finance'
  return (
    <div>
      <div style={{ ...panel, borderLeft: `3px solid ${POS}`, marginBottom: '0.75rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <div>
            <div style={{ fontSize: '1rem', fontWeight: 800 }}>Fundamentals</div>
            <div style={{ fontSize: '0.8rem', color: 'var(--text-dim)' }}>
              {rows.length} stock{rows.length === 1 ? '' : 's'} on the watchlist · numbers refresh once a day · {sourceLine} · describes the companies, does not rate them
            </div>
          </div>
          <button className="btn btn-secondary" style={{ fontSize: '0.72rem', padding: '2px 10px' }} disabled={busy} onClick={() => call({ refresh: true })}>
            {busy ? 'Working...' : 'Refresh'}
          </button>
        </div>
        <Reveal title="Where these numbers come from">
          <p style={hp}><strong>Sources:</strong> Yahoo Finance supplies prices, company facts, the 52-week range, dividends, analyst estimates and four years of annual statements. When Tiingo is enabled in Settings, Tiingo&apos;s annual statements (up to five years) and market / enterprise value are used instead of Yahoo&apos;s; if Tiingo has no fundamentals for a stock, or its hourly limit is reached, Yahoo fills in. If Yahoo has no analyst estimates for a stock and you saved an Alpha Vantage key in Settings, Alpha Vantage&apos;s estimates are used and labelled. When Yahoo leaves out earnings per share, the app divides profit by year-end shares, which can differ from the company&apos;s reported figure by a few percent.</p>
          <p style={hp}><strong>Timing:</strong> P/E uses the last 12 months; forward P/E, growth estimates and PEG use analysts&apos; average estimate for the fiscal year in progress; margins, payout and free cash flow use the last full fiscal year. Each stock is fetched once a day and saved, so reopening the tab is instant; Refresh fetches everything again.</p>
          <p style={hp}>US-listed stocks work best. Funds (ETFs) show a price but no statements. Describes the companies only - not a recommendation to buy or sell anything.</p>
        </Reveal>
      </div>

      <form onSubmit={add} style={{ display: 'flex', gap: 8, alignItems: 'center', marginBottom: 8, flexWrap: 'wrap' }}>
        <input value={ticker} onChange={e => setTicker(e.target.value)} placeholder="Add a ticker, e.g. JNJ" aria-label="Ticker to add"
          style={{ width: 200, padding: '4px 8px', textTransform: 'uppercase' }} maxLength={10} />
        <button type="submit" className="btn btn-primary" style={{ fontSize: '0.8rem', padding: '3px 12px' }} disabled={busy || rows.length >= data.max}>Add</button>
        <span style={{ fontSize: '0.78rem', color: 'var(--text-dim)' }}>{rows.length} of {data.max} · click a row for detail, a column to sort</span>
      </form>
      {error && <div style={{ color: 'var(--neg-2)', fontSize: '0.8rem', marginBottom: 6 }}>{error}</div>}
      {(data.notes || []).length > 0 && (
        <div style={{ fontSize: '0.72rem', ...dim, marginBottom: 6 }}>{data.notes.join(' · ')}</div>
      )}

      <Watchlist rows={rows} selected={current?.symbol} onSelect={setSelected} onRemove={sym => call({ remove: sym })} />
      <Detail x={current} onChart={setChartTicker} />
      <p style={{ fontSize: '0.72rem', ...dim }}>
        Sources: Yahoo Finance{data.tiingo_enabled ? ', with Tiingo annual statements and market value where Tiingo has them (each detail card names its source)' : ''}. Updated {data.generated_at}. Describes conditions only.
      </p>
      {chartTicker && <FullChartModal ticker={chartTicker} onClose={() => setChartTicker(null)} />}
    </div>
  )
}

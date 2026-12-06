import React, { useCallback, useEffect, useMemo, useState } from 'react'
import Plot from '../components/ThemedPlot'

// "Which rules have worked": each Risk Consensus rule replayed through history
// with only the data known at the time, scored against what the S&P 500 did
// next. Computed by /api/macro/risk-accuracy (backend/risk_accuracy.py).

const RULE_COLORS = {
  hmm: '#ab47bc', jump: '#42a5f5', market_rule: '#ffb74d', hedged_credit: '#26a69a',
  scorecard: '#66bb6a', app_regime: '#ec407a', app_econ: '#f48fb1', blend4: '#90a4ae', consensus: '#fff176',
}
const STATUS = {
  early: { color: '#4caf50', label: 'Early', title: 'Risk-off before the index was down 10%' },
  late: { color: '#ff9800', label: 'Late', title: 'Risk-off only after the index was down 10%' },
  cautious: { color: '#9575cd', label: 'Cautious', title: 'Neutral before -10%, never risk-off' },
  missed: { color: '#ef5350', label: 'Missed', title: 'Risk-on through the whole decline' },
}
const YOURS = new Set(['scorecard', 'app_regime', 'app_econ', 'consensus'])

const label = { fontSize: '0.68rem', fontWeight: 700, letterSpacing: 0.8, textTransform: 'uppercase', color: 'var(--text-dim-2)' }
const th = { textAlign: 'right', padding: '4px 6px', fontSize: '0.64rem', color: 'var(--text-dim-2)', fontWeight: 600, textTransform: 'uppercase', letterSpacing: 0.4, verticalAlign: 'bottom' }
const td = { padding: '5px 6px', fontSize: '0.78rem', borderTop: '1px solid var(--grid-line)', textAlign: 'right', fontVariantNumeric: 'tabular-nums', verticalAlign: 'top' }

function n(v, d = 1, suffix = '') {
  if (v == null || Number.isNaN(Number(v))) return '--'
  return `${Number(v).toFixed(d)}${suffix}`
}
function signed(v, d = 1, suffix = '%') {
  if (v == null) return '--'
  return `${v > 0 ? '+' : ''}${Number(v).toFixed(d)}${suffix}`
}
function retColor(v) {
  if (v == null) return 'var(--text-dim-2)'
  return v >= 0 ? '#81c784' : '#ef9a9a'
}

function Tag({ children, color, title }) {
  return (
    <span title={title} style={{ fontSize: '0.6rem', fontWeight: 700, color, border: `1px solid ${color}66`, borderRadius: 4, padding: '0 5px', marginLeft: 5, whiteSpace: 'nowrap' }}>{children}</span>
  )
}

export default function RiskAccuracySection({ pf }) {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)
  const [showMethod, setShowMethod] = useState(false)

  const load = useCallback((force = false) => {
    setLoading(true)
    setError(null)
    pf('/api/macro/risk-accuracy', {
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

  const ranked = useMemo(() => {
    if (!data) return []
    const byKey = Object.fromEntries((data.rules || []).map(r => [r.key, r]))
    const order = (data.ranking || []).filter(k => byKey[k])
    const rest = (data.rules || []).filter(r => !order.includes(r.key)).map(r => r.key)
    return [...order, ...rest].map(k => byKey[k])
  }, [data])

  const chart = useMemo(() => {
    if (!data?.curves) return null
    const { weeks, series } = data.curves
    const traces = Object.entries(series).map(([k, ys]) => ({
      x: weeks, y: ys, type: 'scatter', mode: 'lines',
      name: k === 'buy_hold' ? 'Buy & hold S&P 500' : (ranked.find(r => r.key === k)?.name || k),
      line: { color: k === 'buy_hold' ? '#e0e0e0' : (RULE_COLORS[k] || '#888'), width: k === 'consensus' || k === 'buy_hold' ? 2.4 : 1.4, dash: k === 'buy_hold' ? 'dot' : 'solid' },
      hovertemplate: '%{y:.2f}x<extra>%{fullData.name}</extra>',
    }))
    return traces
  }, [data, ranked])

  if (!data) {
    return (
      <div className="card" style={{ padding: '1.5rem 1rem', marginBottom: '0.75rem', textAlign: 'center', color: 'var(--text-dim)' }}>
        {error ? (
          <>
            <span style={{ color: 'var(--neg-2)' }}>Could not run the accuracy check: {error}</span>
            <div style={{ marginTop: 8 }}><button className="btn btn-primary" onClick={() => load(false)}>Retry</button></div>
          </>
        ) : (
          <div role="status" aria-live="polite" data-busy-label-off style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '0.7rem' }}>
            <span className="spinner" style={{ width: 32, height: 32, borderWidth: 3 }} aria-hidden="true" />
            <div style={{ color: 'var(--text)' }}>Checking which rules have worked...</div>
            <div style={{ fontSize: '0.75rem' }}>Replays every rule through history with only the data known at the time. Runs once a week (about 10 seconds), then it is instant.</div>
          </div>
        )}
      </div>
    )
  }

  const bh = data.buy_hold || {}
  const best = ranked[0]
  const clearSpread = ranked.filter(r => r.spread13?.clear)
  const live = data.live || {}

  return (
    <div className="card" style={{ padding: '0.8rem 1rem', marginBottom: '0.75rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: 8 }}>
        <div style={label}>Which rules have worked</div>
        <div style={{ fontSize: '0.7rem', color: 'var(--text-dim-2)' }}>
          Replayed with data known at the time · through {data.fit_week} · built {data.generated_at}{' '}
          <button className="btn btn-secondary" style={{ fontSize: '0.7rem', padding: '2px 8px', marginLeft: 6 }} disabled={loading} onClick={() => load(true)}>
            {loading ? 'Recalculating...' : 'Recalculate'}
          </button>
        </div>
      </div>

      {/* Plain-language summary */}
      <div style={{ fontSize: '0.82rem', margin: '0.5rem 0 0.75rem', lineHeight: 1.55 }}>
        {best && (
          <p style={{ margin: '0 0 0.3rem' }}>
            Since {data.common_start} (the span every rule covers, {data.common_weeks} weeks), the best risk-adjusted timing came from{' '}
            <strong>{best.name}</strong> (Sharpe {n(best.timing_common?.sharpe, 2)} vs {n(bh.sharpe, 2)} for buy-and-hold).
            {' '}Rules marked <em>not clearly different</em> could have ranked first with a different slice of history; <em>clearly behind</em> ones trailed in at least 95% of resamples.
          </p>
        )}
        <p style={{ margin: 0, color: 'var(--text-dim)' }}>
          {clearSpread.length
            ? <>A risk-on vote was clearly followed by better 13-week returns than a risk-off vote for: {clearSpread.map(r => r.name).join(', ')}.</>
            : <>No rule shows a statistically clear gap between returns after its risk-on and risk-off votes. With only {(data.selloff_events || []).length} sell-offs of 10%+ since 1990, the main value shown here is cutting drawdowns, not lifting returns.</>}
        </p>
      </div>

      {/* Ranking table */}
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 1050 }}>
          <thead>
            <tr>
              <th style={{ ...th, textAlign: 'left' }} rowSpan={2}>Rule</th>
              <th style={th} rowSpan={2}>Time off / neutral</th>
              <th style={{ ...th, textAlign: 'center', borderBottom: '1px solid var(--grid-line)' }} colSpan={3}>Avg S&P return over next 13 wks after</th>
              <th style={th} rowSpan={2} title="Average 13-week return after risk-on minus after risk-off, with a 90% bootstrap range">On minus off (90% range)</th>
              <th style={{ ...th, textAlign: 'center', borderBottom: '1px solid var(--grid-line)' }} colSpan={2}>Sell-offs of 10%+</th>
              <th style={th} rowSpan={2} title="Risk-off stretches after which the S&P 500 never fell 5% within 13 weeks">False alarms</th>
              <th style={th} rowSpan={2}>Switches / yr</th>
              <th style={{ ...th, textAlign: 'center', borderBottom: '1px solid var(--grid-line)' }} colSpan={4}>Timing test since {data.common_start?.slice(0, 4)}</th>
            </tr>
            <tr>
              <th style={th}>On</th><th style={th}>Neutral</th><th style={th}>Off</th>
              <th style={th} title="Risk-off before -10% / late / cautious only / missed">Early · late · caut · miss</th>
              <th style={th}>Median lead</th>
              <th style={th}>CAGR</th><th style={th}>Sharpe</th><th style={th}>Worst DD</th><th style={th} title="Share of block-bootstrap resamples where the rule's Sharpe beat buy-and-hold">Beats B&H</th>
            </tr>
          </thead>
          <tbody>
            {ranked.map(r => {
              const bv = r.by_vote || {}
              const t = r.timing_common
              return (
                <tr key={r.key} style={r.key === 'consensus' ? { background: 'rgba(255,241,118,0.06)' } : undefined}>
                  <td style={{ ...td, textAlign: 'left', whiteSpace: 'nowrap' }}>
                    <span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: 2, background: RULE_COLORS[r.key], marginRight: 6 }} />
                    <span style={{ fontWeight: r.key === 'consensus' || r.key === 'blend4' ? 700 : 500 }}>{r.name}</span>
                    {YOURS.has(r.key) && <Tag color="var(--accent)" title="Your model">yours</Tag>}
                    {r.tuned_on && <Tag color="#ffb74d" title={`Cut-offs chosen on ${r.tuned_on} while looking at this history, so these results are in-sample`}>tuned on this data</Tag>}
                    {r.key === 'app_econ' && <Tag color="#90a4ae" title="Scored for comparison; not one of the six votes">scored only</Tag>}
                    <div style={{ fontSize: '0.64rem', color: 'var(--text-dim-2)', marginLeft: 14 }}>
                      since {r.since}
                      {r.vs_best && r.vs_best !== 'best' && <> · <span style={{ color: r.vs_best === 'clearly behind' ? '#ef9a9a' : 'var(--text-dim)' }}>{r.vs_best}</span></>}
                      {r.vs_best === 'best' && <> · <span style={{ color: '#81c784' }}>best Sharpe</span></>}
                    </div>
                  </td>
                  <td style={td}>{n(r.pct_off, 0, '%')} / {n(r.pct_neutral, 0, '%')}</td>
                  {['on', 'neutral', 'off'].map(k => (
                    <td key={k} style={{ ...td, color: retColor(bv[k]?.fwd13) }} title={bv[k]?.weeks ? `${bv[k].weeks} weeks · down after ${bv[k].share_down13}% of them` : 'never voted this'}>
                      {bv[k]?.weeks ? signed(bv[k].fwd13) : '--'}
                    </td>
                  ))}
                  <td style={{ ...td, color: r.spread13?.clear ? '#81c784' : 'var(--text)' }}>
                    {r.spread13?.value == null ? '--' : <>{signed(r.spread13.value)} <span style={{ color: 'var(--text-dim-2)', fontSize: '0.68rem' }}>({signed(r.spread13.lo)} to {signed(r.spread13.hi)})</span></>}
                  </td>
                  <td style={td}>
                    <span style={{ color: STATUS.early.color }}>{r.early}</span> · <span style={{ color: STATUS.late.color }}>{r.late}</span> · <span style={{ color: STATUS.cautious.color }}>{r.cautious}</span> · <span style={{ color: STATUS.missed.color }}>{r.missed}</span>
                    <span style={{ color: 'var(--text-dim-2)', fontSize: '0.68rem' }}> of {r.selloffs_seen}</span>
                  </td>
                  <td style={td}>{r.median_lead_weeks == null ? '--' : `${r.median_lead_weeks} wks`}</td>
                  <td style={td}>{r.false_alarm_pct == null ? '--' : `${r.false_alarm_pct}%`}<span style={{ color: 'var(--text-dim-2)', fontSize: '0.68rem' }}> {r.alarms ? `of ${r.alarms}` : ''}</span></td>
                  <td style={td}>{n(r.switches_per_year, 1)}</td>
                  <td style={td}>{t ? n(t.cagr, 1, '%') : '--'}</td>
                  <td style={{ ...td, fontWeight: 700 }}>{t ? n(t.sharpe, 2) : '--'}</td>
                  <td style={td}>{t ? n(t.max_dd, 0, '%') : '--'}</td>
                  <td style={td}>{r.beats_bh_pct == null ? '--' : `${r.beats_bh_pct}%`}</td>
                </tr>
              )
            })}
            <tr>
              <td style={{ ...td, textAlign: 'left', color: 'var(--text-dim)' }}>Buy & hold S&P 500 <div style={{ fontSize: '0.64rem', color: 'var(--text-dim-2)' }}>the yardstick</div></td>
              <td style={td} colSpan={10} />
              <td style={td}>{n(bh.cagr, 1, '%')}</td>
              <td style={{ ...td, fontWeight: 700 }}>{n(bh.sharpe, 2)}</td>
              <td style={td}>{n(bh.max_dd, 0, '%')}</td>
              <td style={td} />
            </tr>
          </tbody>
        </table>
      </div>

      {/* Growth chart */}
      {chart && (
        <div style={{ marginTop: '0.9rem' }}>
          <div style={label}>Growth of 1 since {data.common_start} - fully invested when on, half when neutral, T-bills when off</div>
          <Plot
            data={chart}
            layout={{
              height: 400, margin: { t: 10, b: 90, l: 45, r: 10 },
              yaxis: { type: 'log', tickformat: '.1f', ticksuffix: 'x' },
              legend: { orientation: 'h', y: -0.12, yanchor: 'top', font: { size: 10 } },
              hovermode: 'x unified',
            }}
            config={{ responsive: true, displayModeBar: false }}
            style={{ width: '100%', height: 400 }}
            useResizeHandler
            rankUnifiedHover
          />
        </div>
      )}

      {/* Sell-off matrix */}
      <div style={{ ...label, margin: '0.9rem 0 0.3rem' }}>Each sell-off of 10% or more</div>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ borderCollapse: 'collapse', fontSize: '0.72rem' }}>
          <thead>
            <tr>
              <th style={{ ...th, textAlign: 'left' }}>Peak</th>
              <th style={th}>Depth</th>
              {ranked.map(r => <th key={r.key} style={{ ...th, textAlign: 'center', maxWidth: 80, whiteSpace: 'normal' }} title={r.name}>{r.name.replace(/ \(.*\)/, '')}</th>)}
            </tr>
          </thead>
          <tbody>
            {(data.selloff_events || []).slice().reverse().map(ev => (
              <tr key={ev.peak}>
                <td style={{ ...td, textAlign: 'left', whiteSpace: 'nowrap' }}>{ev.peak}{ev.ongoing && <span style={{ color: '#ffb74d' }}> (ongoing)</span>}</td>
                <td style={{ ...td, color: '#ef9a9a' }}>{n(ev.depth, 1, '%')}</td>
                {ranked.map(r => {
                  const hit = (r.selloffs || []).find(x => x.peak === ev.peak)
                  const st = hit && STATUS[hit.status]
                  return (
                    <td key={r.key} style={{ ...td, textAlign: 'center' }} title={st ? `${r.name}: ${st.title}${hit.lead_weeks != null ? ` (${hit.lead_weeks} wks before -10%)` : ''}` : `${r.name}: no data yet`}>
                      {st ? <span style={{ display: 'inline-block', minWidth: 52, borderRadius: 4, padding: '1px 4px', background: `${st.color}26`, color: st.color, fontWeight: 600 }}>{st.label}{hit.lead_weeks ? ` ${hit.lead_weeks}w` : ''}</span> : <span style={{ color: 'var(--text-dim-2)' }}>-</span>}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Live record */}
      <div style={{ fontSize: '0.76rem', color: 'var(--text-dim)', marginTop: '0.75rem', padding: '6px 10px', background: 'rgba(128,128,128,0.08)', borderRadius: 6 }}>
        <strong style={{ color: 'var(--text-strong)' }}>Live record:</strong>{' '}
        {live.weeks
          ? <>the tab has saved {live.weeks} week{live.weeks === 1 ? '' : 's'} of votes since {live.since}; {live.scored ? `${live.scored} can be scored so far` : 'each week can be scored 4 weeks after it closes'}. This is the only truly out-of-sample record - everything above uses history the rules were designed on.</>
          : <>votes are saved each week from the first time the tab is used, building a record no rule was designed on.</>}
      </div>

      <button onClick={() => setShowMethod(s => !s)} style={{ background: 'none', border: 'none', color: 'var(--accent)', cursor: 'pointer', padding: 0, fontSize: '0.78rem', marginTop: '0.6rem' }}>
        {showMethod ? '▾' : '▸'} How this is measured
      </button>
      {showMethod && (
        <ul style={{ fontSize: '0.75rem', color: 'var(--text-dim)', lineHeight: 1.55, margin: '0.4rem 0 0', paddingLeft: '1.2rem' }}>
          <li><strong>No hindsight:</strong> the HMM and jump model are refit every quarter on the data up to that date; the Scorecard is read a week late because its FRED inputs publish after the week they cover; economic-data quadrants are used two months after the month they describe. The HMM's state count and the jump model's penalty are this week's choices, a small piece of hindsight.</li>
          <li><strong>Returns after a vote:</strong> the S&P 500's average return over the next 13 weeks after each vote, over each rule's own history. The 90% range comes from resampling whole 13-week blocks {data.method?.n_boot} times, because neighbouring weeks overlap and are not independent.</li>
          <li><strong>Sell-offs:</strong> every peak-to-trough fall of 10% or more in weekly S&P 500 closes. <em>Early</em> = a risk-off vote between the peak and the week the index was first down 10%; <em>late</em> = risk-off only after that; <em>cautious</em> = neutral but never risk-off; <em>missed</em> = risk-on throughout.</li>
          <li><strong>False alarms:</strong> a new risk-off stretch after which the S&P 500 never fell 5% below that week's close within 13 weeks.</li>
          <li><strong>Timing test:</strong> this week's vote sets next week's exposure - 100% S&P 500 when on, 50% when neutral, 3-month T-bills when off - with no trading costs or taxes. Measured over the span every rule covers so the numbers line up. <em>Beats B&H</em> is the share of resamples in which the rule's Sharpe ratio beat buy-and-hold; <em>clearly behind</em> means the best rule's Sharpe was higher in at least 95% of resamples.</li>
          <li><strong>Tuned on this data:</strong> the Hedged HYG -2% cut-off, the Scorecard 60/40 bands and the consensus ±0.33 bands were chosen in this app while looking at this history, so their results flatter them. The live record is the fair test.</li>
        </ul>
      )}
    </div>
  )
}

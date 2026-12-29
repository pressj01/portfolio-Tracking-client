import { useEffect, useMemo, useState } from 'react'
import { useProfileFetch } from '../context/ProfileContext'
import { useNavAssessment } from '../utils/navAssessment'
import { useThresholdPerYear } from '../utils/overDistributionPreference'
import { formatMoney as money, convertMoneyValue, getDisplayCurrency } from '../utils/money'
import { bands, scenarios, qualityRows, summarize, stress, monthlySignal } from '../utils/incomeQuality'
import usePlanningIncome from '../utils/usePlanningIncome'

const pct = n => n == null ? '—' : (100 * n).toFixed(1) + '%'
const colors = ['var(--pos)', 'var(--accent)', 'var(--p-ff9800)', 'var(--neg-2)', 'var(--text-muted)']
const tones = { Held: 0, covered: 0, Watch: 2, watch: 2, Decline: 2, Over: 3, uncovered: 3 }
const clamp = value => value === '' ? '' : Math.min(100, Math.max(0, Number(value)))
function Metric({ label, value, note }) {
  return <div className="summary-card dist-metric"><div className="summary-label">{label}</div>
    <div className="summary-value">{value}</div><div className="summary-sub">{note}</div></div>
}

function Timeline({ rows, dates, margin, focus, historyControl }) {
  const [ticker, setTicker] = useState(focus || '')
  const [selected, select] = useState(null)
  const visible = rows.filter(r => r.ticker.includes(ticker.toUpperCase().trim()))
  const active = visible.find(r => r.ticker === selected?.ticker)
  const signal = active && monthlySignal(active, selected.month, margin)
  const w = signal?.w
  const monthly = useNavAssessment(w ? { period: 'custom', start: w.start, end: w.end } : '1Y', { enabled: Boolean(w) })
  const metrics = monthly.data?.results?.find(r => r.ticker === active?.ticker)?.metrics
  return <section>
    <div className="dist-controls"><h2>Distribution Sustainability Timeline</h2>
      {historyControl}
      <label>Find a ticker<input type="search" value={ticker} onChange={e => setTicker(e.target.value)} /></label></div>
    <p className="dist-note">Select a month for details. Held means price held up after payouts. Watch indicates a price decline, Decline a material shortfall against a supportive reference, and Over a decline beyond the payout margin. Market means the fund kept pace with a falling reference. Lowercase ratings come from recorded Distribution Health when price data is unavailable. A dash means no observation.</p>
    {signal && <div className="card" aria-live="polite"><strong>{active.ticker} · {selected.month} · {signal.label}</strong>
      {w && <p>{w.start} to {w.end} · Payout {pct(w.distribution_rate)} of opening price · Price change {pct(w.price_change_rate)} · Cash total return {pct(w.cash_total_return)} · Reference {active.meta?.reference?.selected} {pct(w.reference_return)} · Margin {pct(signal.threshold)}</p>}
      {w && <p>{monthly.loading ? 'Checking published NAV…' : 'Published NAV change · ' + (metrics?.capital_change_rate == null ? 'Unavailable' : pct(metrics.capital_change_rate))}</p>}
      {signal.observed && <p>Recorded {signal.observed.day} · {signal.observed.status} · {signal.observed.reasons.join(' ')}</p>}
      <p className="dist-note">Current one-year assessment · {active.meta?.finding?.label || 'NAV unavailable'} · {active.capture?.note || 'Return comparison unavailable'}</p>
    </div>}
    {!visible.length ? <p>No matching recurring income holding.</p> :
      <div className="holdings-table-wrap dist-table-wrap"><table className="holdings-table dist-table iq-history">
        <thead><tr><th>Holding</th>{dates.map(d => <th key={d}>{d.slice(2, 7)}</th>)}</tr></thead>
        <tbody>{visible.map(row => <tr key={row.ticker}><th>{row.ticker}</th>{dates.map(date => {
          const month = date.slice(0, 7)
          const { label } = monthlySignal(row, month, margin)
          return <td key={month}>{label === '—' ? label : <button type="button"
            aria-label={row.ticker + ' ' + month + ' ' + label}
            aria-pressed={active === row && selected.month === month} style={{ color: colors[tones[label] ?? 4] }}
            onClick={() => select({ ticker: row.ticker, month })}>{label}</button>}</td>
        })}</tr>)}</tbody>
      </table></div>}
  </section>
}

// `view` picks the section to show: the score ('score'), the month-by-month
// sustainability timeline ('timeline') or the cut scenarios ('risk'). They are
// tabs of Income health but share one calculation, so they live together here.
export default function IncomeQuality({ view = 'score', holdings: storedHoldings, asOf, marketRows, loading, focus, planning = true }) {
  // Weighted by the same planning income as every other income screen.
  const holdings = usePlanningIncome(storedHoldings, { enabled: planning })
  const pf = useProfileFetch()
  const nav = useNavAssessment('1Y')
  const [margin] = useThresholdPerYear()
  const [sources, setSources] = useState(null)
  const [scenario, setScenario] = useState('Moderate')
  const [cuts, setCuts] = useState(scenarios.Moderate)
  const [overrides, setOverrides] = useState({})
  const [budget, setBudget] = useState('')
  const [length, setLength] = useState(12)
  useEffect(() => {
    const controller = new AbortController()
    const get = async url => {
      const r = await pf(url, { signal: controller.signal })
      if (!r.ok) throw new Error()
      return r.json()
    }
    Promise.all([get('/api/distribution-health?quality=1').catch(() => null),
      get('/api/portfolio-distributions/forecast-accuracy?saved_only=1').catch(() => null)])
      .then(([health, forecasts]) => {
        if (!controller.signal.aborted) setSources({ health, forecasts })
      })
    return () => controller.abort()
  }, [pf])
  const report = useMemo(() => {
    if (loading || !sources || nav.loading) return null
    const market = new Map(marketRows.map(row => [row.ticker, row]))
    const { health, forecasts } = sources
    const today = health?.as_of || asOf
    const rows = qualityRows(holdings, market, health, nav.data, forecasts?.months || [], today, margin)
    const date = new Date(today + 'T00:00:00Z')
    const trend = Array.from({ length: 12 }, (_, i) => {
      const end = new Date(Date.UTC(date.getUTCFullYear(), date.getUTCMonth() - 11 + i, 0)).toISOString().slice(0, 10)
      return { end, ...summarize(qualityRows(holdings, market, health, null, forecasts?.months || [], end, margin, true)) }
    })
    return { rows, trend }
  }, [loading, sources, nav.loading, nav.data, marketRows, holdings, asOf, margin])
  if (!report) return <p role="status">Checking payout records, fund coverage and one-year returns…</p>
  if (!report.rows.length) return <p>No held positions with positive recurring annual income estimates.</p>
  const rows = stress(report.rows, cuts, overrides)
  const { total, scored, score, lost, amounts } = summarize(rows)
  const remaining = total - lost
  const trend = report.trend.slice(-length)
  const missing = [!sources.health && 'Distribution Health and DRIP', !sources.forecasts && 'forecast accuracy', nav.error && 'NAV and TR/Und'].filter(Boolean)
  const historyControl = <label>History<select value={length} onChange={e => setLength(Number(e.target.value))}><option value={6}>6 months</option><option value={12}>12 months</option></select></label>
  const partial = missing.length > 0 && <p role="alert">Partial score. Unavailable sources include {missing.join(', ')}.</p>
  if (view === 'timeline') return <section className="iq">{partial}
    <Timeline key={focus || ''} rows={rows} dates={trend.map(t => t.end)} margin={margin} focus={focus} historyControl={historyControl} /></section>
  if (view === 'risk') return <section className="iq">{partial}
    <div className="dist-controls"><h2>Income at Risk</h2>
      <label>Scenario<select value={scenario} onChange={e => { setScenario(e.target.value); setCuts(scenarios[e.target.value]); setOverrides({}) }}>
        {Object.keys(scenarios).map(name => <option key={name}>{name}</option>)}</select></label>
      <label>Monthly spending ({getDisplayCurrency()})<input type="number" min="0" value={budget} placeholder="Optional" onChange={e => setBudget(e.target.value)} /></label>
      <button className="btn" onClick={() => { setCuts(scenarios[scenario]); setOverrides({}) }}>Reset assumptions</button>
    </div>
    <p className="dist-note">Each holding falls in a quality band from the Income Quality tab. A scenario cuts each band by the percentage shown.</p>
    <div className="iq-grid">{bands.map((name, i) => <label key={name} className="summary-card" style={{ borderTop: '3px solid ' + colors[i] }}>
      <strong>{name}</strong><p>{money(amounts[i])} · {pct(amounts[i] / total)}</p>Cut % <input type="number" min="0" max="100" value={cuts[i]}
        onChange={e => setCuts(cuts.map((v, j) => i === j ? clamp(e.target.value) : v))} /></label>)}</div>
    <div className="iq-grid">
      <Metric label="Annual income at risk" value={money(lost)} note={pct(lost / total) + ' scenario cut'} />
      <Metric label="After cuts" value={money(remaining)} note="Annual income" />
      <Metric label="Monthly average" value={money(remaining / 12)} note={money(lost / 12) + ' less per month'} />
      <Metric label="Monthly shortfall" value={budget > 0 ? money(Math.max(0, budget / convertMoneyValue(1) - remaining / 12)) : '—'} note="Against monthly spending" />
    </div>
    <p className="dist-note">Edit any cut below to override its band. Clear the override to reuse the band. Switching scenarios resets edits. Select a ticker for the score breakdown.</p>
    <div className="holdings-table-wrap dist-table-wrap"><table className="holdings-table dist-table">
      <thead><tr>{['Holding', 'Quality', 'Score', 'Annual income', 'Cut %', 'At risk', 'After cuts'].map(h => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map(r => <tr key={r.ticker}><td><details><summary>{r.ticker}</summary>
        <div className="iq-detail">{r.factors.map(([name, value]) => <div key={name}>{name} · {Math.round(value)} / 100</div>)}
          {r.reliability?.reason && <p>{r.reliability.reason}</p>}
          {r.status && <p>Health · {r.status}</p>}{r.drip && <p>DRIP study through {r.drip.end}</p>}
          {r.meta?.finding?.label} {r.penalty > 0 && <strong>−15 points</strong>}<p>{r.capture?.note}</p></div></details></td>
        <td>{bands[r.band]}</td><td>{r.score ?? '—'}</td><td>{money(r.income)}</td>
        <td><input type="number" aria-label={r.ticker + ' cut percent'} min="0" max="100" placeholder={String(r.cut)}
          value={overrides[r.ticker] ?? ''} onChange={e => setOverrides({ ...overrides, [r.ticker]: clamp(e.target.value) })} /></td>
        <td>{money(r.lost)}</td><td>{money(r.income - r.lost)}</td></tr>)}</tbody>
    </table></div>
  </section>
  return <section className="iq">
    <div className="dist-controls"><h2>Income Quality</h2>
      {historyControl}</div>
    {partial}
    <div className="iq-grid">
      <Metric label="Income quality" value={score == null ? '—' : score + ' / 100'} note={pct(scored / total) + ' of annual income scored'} />
      <Metric label="Annual income" value={money(total)} note={rows.length + ' recurring income holdings'} />
      <Metric label="Elevated + high risk" value={money(amounts[2] + amounts[3])} note={pct((amounts[2] + amounts[3]) / total) + ' of income'} />
      <Metric label="Unscored" value={money(total - scored)} note="Excluded from the weighted score" />
    </div>
    <div className="iq-bar">{bands.map((name, i) => <span key={name} title={name + ' ' + pct(amounts[i] / total)} style={{ background: colors[i], width: pct(amounts[i] / total) }} />)}</div>
    <details><summary>How the score works</summary><p>Each holding contributes in proportion to estimated annual income. One-time payouts are excluded. The score uses three-year Dividend Reliability (45%), Distribution Health (30%, Covered 100, Watch 55, Uncovered 0), NAV finding (15%, positive 100, warning 50, negative 0) and the latest saved DRIP opportunity score run and ending within 90 days (10%). Available factors share missing weights. Reliability or Health is required. A one-year over-distribution flag deducts 15 points unless explained by the market.</p>
      <p>Strong starts at 85, Monitor at 70, Elevated risk at 50 and High risk below 50. These are screening rules. They do not predict the probability of a cut.</p></details>
    <h3>Historical quality estimate</h3>
    <div className="iq-trend">{trend.map(t => <div key={t.end} title={pct(t.scored / total) + ' scored'}>
      <strong>{t.score ?? '—'}</strong><meter min="0" max="100" value={t.score ?? 0} aria-label={t.end} />
      {t.end.slice(2, 7)}<small>{pct(t.scored / total)}</small></div>)}</div>
    <p className="dist-note">Month-end estimates use today’s holdings and income weights, payout reliability and available health records. Percentages show coverage. Historical estimates omit NAV, TR/Und and DRIP adjustments.</p>
  </section>
}

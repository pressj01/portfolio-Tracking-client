import React from 'react'
import ThemedPlot from './ThemedPlot'
import { formatMoney } from '../utils/money'

// The Stock Valuation screen's fair value block: 12-month target, scenario
// intrinsic value, margin-of-safety price and the one-year price cone. The
// numbers come from backend/fair_value.py; this only lays them out.

const money = v => formatMoney(v, { fallback: 'n/a' })
const pct = (v, digits = 0) => (v === null || v === undefined ? 'n/a' : `${(v * 100).toFixed(digits)}%`)
const signedPct = v => (v === null || v === undefined ? 'n/a' : `${v >= 0 ? '+' : ''}${(v * 100).toFixed(0)}%`)
const range = (lo, hi) => (lo == null || hi == null ? '' : `${money(lo)} – ${money(hi)}`)

const COLORS = { price: '#e8edf5', cone90: 'rgba(76,139,245,0.18)', cone50: 'rgba(76,139,245,0.38)', mid: '#c9d6ea',
  target: '#e0b84c', wall: '#b48ef0', intrinsic: '#5aa0f0', floor: '#3ecf8e' }

const METHOD_NAMES = {
  dcf: 'Scenario DCF (bear / base / bull)',
  own_history: "Own-history P/E (the stock's usual multiple)",
  sector_multiples: 'Sector multiples and dividend model',
}

const FCF_BASIS = {
  latest: 'the latest year',
  average: 'the average of the last few years',
  latest_grown: "the latest year, grown by analysts' expected earnings growth",
  average_grown: "the average of the last few years (the latest looked like a one-off), grown by analysts' expected earnings growth",
}

const LABEL_TONE = { Stable: 'pass', 'Moderately cyclical': 'info', 'Growth with cyclical risk': 'warn', 'Deep cyclical': 'warn' }

function aboveBelow(v) {
  if (v === null || v === undefined) return null
  return <strong className={v >= 0 ? 'fv-pos' : 'fv-neg'}>{Math.abs(v * 100).toFixed(0)}% {v >= 0 ? 'above' : 'below'}</strong>
}

function Stat({ label, value, tone, sub, small }) {
  return (
    <div className="fv-stat">
      <span className="fv-stat-label">{label}</span>
      <strong className={`fv-stat-value${tone ? ` fv-${tone}` : ''}${small ? ' fv-stat-value-small' : ''}`}>{value}</strong>
      {sub && <span className="fv-stat-sub">{sub}</span>}
    </div>
  )
}

function addMonths(iso, months) {
  const d = new Date(`${iso}T00:00:00`)
  d.setMonth(d.getMonth() + months)
  return d.toISOString().slice(0, 10)
}

function ConeChart({ fair, ticker }) {
  const history = fair.history || []
  const cone = fair.cone
  if (!history.length) return null
  const last = history[history.length - 1].date
  const points = cone?.points || []
  const future = points.map(p => addMonths(last, p.month))
  const end = future[future.length - 1] || last
  const span = [history[0].date, end]
  const hline = (name, y, color, dash) => (y ? [{
    type: 'scatter', mode: 'lines', name: `${name} ${money(y)}`, x: span, y: [y, y],
    line: { color, width: 1.5, dash }, hovertemplate: `${name}: $%{y:,.2f}<extra></extra>`,
  }] : [])
  const band = (lo, hi, color, name) => [
    { type: 'scatter', mode: 'lines', x: future, y: points.map(p => p[hi]), line: { width: 0 }, showlegend: false, hoverinfo: 'skip' },
    { type: 'scatter', mode: 'lines', x: future, y: points.map(p => p[lo]), line: { width: 0 }, fill: 'tonexty', fillcolor: color,
      name, hoverinfo: 'skip' },
  ]
  const data = [
    ...(points.length ? [...band('p5', 'p95', COLORS.cone90, '90% of likely paths'), ...band('p25', 'p75', COLORS.cone50, 'Middle half')] : []),
    ...(points.length ? [{ type: 'scatter', mode: 'lines', name: `Middle ${money(points[points.length - 1].p50)}`, x: future,
      y: points.map(p => p.p50), line: { color: COLORS.mid, width: 1.5, dash: 'dash' }, hovertemplate: 'Middle: $%{y:,.2f}<extra></extra>' }] : []),
    { type: 'scatter', mode: 'lines', name: 'Price', x: history.map(h => h.date), y: history.map(h => h.close),
      line: { color: COLORS.price, width: 1.6 }, hovertemplate: '%{x|%b %d, %Y}: $%{y:,.2f}<extra></extra>' },
    ...hline('Wall St.', fair.wall_street?.mean, COLORS.wall, 'dot'),
    ...hline('12-month target', fair.target?.base, COLORS.target, 'dash'),
    ...hline('Intrinsic', fair.intrinsic?.base, COLORS.intrinsic, 'solid'),
    ...hline('Margin-of-safety price', fair.buy_below?.price, COLORS.floor, 'solid'),
  ]
  const layout = {
    height: 420, margin: { l: 60, r: 20, t: 36, b: 40 },
    title: { text: `${ticker} · price and one-year range`, x: 0.01, font: { size: 14 } },
    yaxis: { type: 'log', tickprefix: '$', title: { text: '' } }, xaxis: { type: 'date' },
    legend: { orientation: 'h', y: -0.12 }, hovermode: 'closest',
    shapes: [{ type: 'line', xref: 'x', yref: 'paper', x0: last, x1: last, y0: 0, y1: 1, line: { color: '#8899aa', width: 1, dash: 'dot' } }],
  }
  return <ThemedPlot data={data} layout={layout} style={{ width: '100%' }} config={{ displayModeBar: false, responsive: true }} themeSurface />
}

function TargetTable({ fair }) {
  const t = fair.target
  if (!t) return null
  const e = fair.estimates || {}
  const notes = t.notes || []
  return (
    <section className="stock-check-card fv-card">
      <h4 className="fv-heading">How the 12-month target is built</h4>
      <div className="stock-check-table-wrap fv-table-wrap">
        <table className="stock-check-table fv-table">
          <thead><tr><th className="stock-check-align-left">Step</th><th className="stock-check-align-right">Low</th><th className="stock-check-align-right">Base</th><th className="stock-check-align-right">High</th></tr></thead>
          <tbody>
            <tr><td>Next-12-month earnings × P/E, value today</td><td /><td className="stock-check-num">{money(t.value_today)}</td><td /></tr>
            <tr><td><strong>12-month target</strong> rolled forward a year at the {pct(t.cost_of_equity, 1)} cost of equity, less dividends</td>
              <td className="stock-check-num">{money(t.low)}</td><td className="stock-check-num fv-target">{money(t.base)}</td><td className="stock-check-num">{money(t.high)}</td></tr>
          </tbody>
        </table>
      </div>
      <p className="fv-note">
        Earnings for the next 12 months: <strong>{money(t.ntm_eps)}</strong> a share, blended from this fiscal year
        ({money(e.fy0)}) and next ({money(e.fy1)}){e.analysts ? `, average of ${e.analysts} analysts` : ''}
        {e.source && e.source !== 'Yahoo' ? ` (from ${e.source})` : ''}.
        {notes.includes('fast_growth') && <> Because growth is so fast ({signedPct(t.growth)}), the target uses {money(t.eps_used)}, midway between this fiscal year and the next 12 months.</>}
        {notes.includes('mid_cycle') && <> Because the business is deeply cyclical, the target uses {money(t.eps_used)}, halfway to mid-cycle earnings of {money(fair.mid_cycle_eps)}.</>}
        {' '}P/E used: <strong>{t.pe_used}</strong>
        {t.pe_own_median
          ? <>: three-quarters today&apos;s ({t.pe_today}) and one-quarter its typical forward P/E over ten years ({t.pe_own_median}).</>
          : <>, today&apos;s. There isn&apos;t enough history for its typical P/E.</>}
        {' '}The range uses analysts&apos; lowest and highest estimates with the lower and higher of those P/Es.
        {fair.wall_street?.mean && <> Wall Street&apos;s own targets: average {money(fair.wall_street.mean)}, low {money(fair.wall_street.low)}, high {money(fair.wall_street.high)}{fair.wall_street.analysts ? ` (${fair.wall_street.analysts} analysts)` : ''}.</>}
      </p>
    </section>
  )
}

function IntrinsicTable({ fair }) {
  const iv = fair.intrinsic
  if (!iv) return null
  const s = fair.scenarios
  return (
    <section className="stock-check-card fv-card">
      <h4 className="fv-heading">Intrinsic value: the conservative check</h4>
      <div className="stock-check-table-wrap fv-table-wrap">
        <table className="stock-check-table fv-table">
          <thead><tr><th className="stock-check-align-left">Method</th><th className="stock-check-align-right">Weight</th><th className="stock-check-align-right">Low</th><th className="stock-check-align-right">Base</th><th className="stock-check-align-right">High</th></tr></thead>
          <tbody>
            {iv.methods.map(m => (
              <tr key={m.id}><td>{METHOD_NAMES[m.id] || m.id}</td><td className="stock-check-num stock-check-muted">{pct(m.weight)}</td>
                <td className="stock-check-num">{money(m.low)}</td><td className="stock-check-num">{money(m.base)}</td><td className="stock-check-num">{money(m.high)}</td></tr>
            ))}
            <tr><td><strong>Blended intrinsic value</strong></td><td />
              <td className="stock-check-num">{money(iv.low)}</td><td className="stock-check-num fv-intrinsic">{money(iv.base)}</td><td className="stock-check-num">{money(iv.high)}</td></tr>
          </tbody>
        </table>
      </div>
      {s && (
        <div className="stock-check-table-wrap fv-table-wrap">
          <table className="stock-check-table fv-table">
            <thead><tr><th className="stock-check-align-left">Scenario</th><th className="stock-check-align-right">First-year growth</th><th className="stock-check-align-right">Value a share</th></tr></thead>
            <tbody>
              {['bear', 'base', 'bull'].map(k => (
                <tr key={k}><td style={{ textTransform: 'capitalize' }}>{k}</td><td className="stock-check-num">{pct(s.growth[k], 1)}</td><td className="stock-check-num">{money(s.values[k])}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="fv-note">
        {s && <>The DCF starts from {FCF_BASIS[s.fcf_basis] || 'the latest year'} of free cash flow, grows it at the scenario rate fading to {pct(s.terminal, 1)} over {s.years} years, and discounts at {pct(s.discount, 1)}. The base case counts half, bear and bull a quarter each. </>}
        {fair.own_history && <>Own-history P/E applies the stock&apos;s 25th, middle and 75th percentile forward P/E over ten years to the same earnings the target uses. </>}
        {!s && iv.methods.some(m => m.id === 'own_history') && <>A cash-flow model doesn&apos;t suit this kind of company, so it is left out. </>}
        {iv.methods.some(m => m.id === 'sector_multiples') && <>Neither method suits this company, so this uses the sector multiples and dividend model further down. </>}
        Edit the DCF assumptions below to see how far these move.
      </p>
    </section>
  )
}

function ConeNote({ cone }) {
  if (!cone) return null
  const r = cone.record
  return (
    <p className="fv-note">
      The range uses this stock&apos;s own volatility ({pct(cone.volatility)} a year, half the last year and half its whole history) with fat
      tails, centred on the {pct(cone.expected_return, 1)} a year investors usually expect for this much risk, after dividends. The target
      and intrinsic value don&apos;t move it.
      {r && <> Over the past {Math.round(r.years)} years, <strong>{pct(r.inside)}</strong> of this stock&apos;s one-year moves ended inside
        its 90% range, {pct(r.below)} below it and {pct(r.above)} above. Those years overlap, so treat it as a rough check: a stock that
        has done well since it listed will tend to show more misses above.</>}
    </p>
  )
}

function GrowthNeeded({ o }) {
  const g = o.implied_growth
  if (!g) return null
  if (g.bound === 'above') return <>to grow <strong>more than 80%</strong> next year</>
  if (g.bound === 'below') return <>to <strong>shrink more than 20%</strong> a year</>
  return g.value < 0
    ? <>to <strong>shrink about {pct(-g.value, 1)}</strong> a year, levelling off over ten years</>
    : <>to grow about <strong>{pct(g.value, 1)}</strong> next year, fading over ten years</>
}

function OtherView({ fair, name }) {
  const o = fair.other_view
  if (!o) return null
  const above = o.direction === 'above'
  const q = o.quality
  const ivBase = fair.intrinsic?.base
  const r = o.implied_return
  const wall = o.wall_street_gap
  return (
    <section className="stock-check-card fv-card fv-other">
      <h4 className="fv-heading">{above ? 'The other view: the case for today’s price' : 'The other view: why the price might be right'}</h4>
      <p className="fv-other-lead">
        The price is {pct(Math.abs(o.gap))} {above ? 'above' : 'below'} the conservative intrinsic value. Investors may reasonably see it
        differently. Here is what today&apos;s price assumes and what could justify it.
      </p>
      <ul className="fv-other-list">
        {o.implied_growth && (
          <li>
            <strong>On cash flow,</strong> today&apos;s price needs free cash flow <GrowthNeeded o={o} />, against the{' '}
            {pct(o.growth, 1)} the model assumes{o.analyst_growth != null && Math.abs(o.analyst_growth - o.growth) > 0.005 ? ` (analysts expect ${pct(o.analyst_growth, 0)} earnings growth next year)` : ''}.
            {r && r.bound === 'ok' && Math.abs(r.value - o.discount) >= 0.005 && <> Put another way, at {pct(o.growth, 1)} growth the price means accepting about <strong>{pct(r.value, 1)}</strong> a year, against the model&apos;s {pct(o.discount, 1)}.</>}
          </li>
        )}
        {above && q?.eligible && q.value && (
          <li>
            <strong>Quality-company view:</strong> {name} looks like the kind of steady, high-return business investors often accept
            lower returns from ({q.reasons.join(', ')}). At {pct(q.rate, 1)}, the 10-year Treasury yield plus 1.5 points, intrinsic value
            would be <strong className="fv-intrinsic">{money(q.value)}</strong> instead of {money(ivBase)}
            {q.gap > 0.15 ? `, and the price is still ${pct(q.gap)} above that.` : q.gap < -0.15 ? `, and the price is ${pct(-q.gap)} below that.` : ', close to the price.'}
          </li>
        )}
        {above && q && !q.eligible && !o.cyclical && (
          <li>A lower required return isn&apos;t applied here: {q.reasons.join(', ')}.</li>
        )}
        {above && o.cyclical && (
          <li>
            <strong>Cycle view:</strong> the market may be pricing today&apos;s high earnings to last. The model values a deeply cyclical
            business on mid-cycle earnings, because peaks rarely last.
          </li>
        )}
        {!above && o.dcf_value && o.own_history_value && Math.abs(o.dcf_value / fair.price - 1) < 0.15 && (
          <li>
            <strong>Where the gap comes from:</strong> the cash-flow scenarios alone give {money(o.dcf_value)}, close to the price. The gap
            comes from the stock&apos;s usual P/E ({money(o.own_history_value)}), which may not come back if growth slows.
          </li>
        )}
        {!above && o.cyclical && (
          <li><strong>Cycle view:</strong> for a cyclical business the market often looks past strong current earnings to the next downturn.</li>
        )}
        {!above && o.stale_estimates && (
          <li><strong>Stale estimates:</strong> analysts haven&apos;t followed the recent price move, so their estimates may still be too high.</li>
        )}
        {!above && (
          <li>Markets also price in risks a model can&apos;t see, such as debt, lawsuits, regulation or new competition.</li>
        )}
        {wall != null && (
          <li>
            Wall Street&apos;s average target is {pct(Math.abs(wall))} {wall >= 0 ? 'above' : 'below'} the price
            {Math.abs(wall) <= 0.15 ? ', so analysts broadly side with the market.' : wall > 0 ? ', so analysts see more upside than the market prices in.' : ', so analysts are even more cautious than the market.'}
          </li>
        )}
      </ul>
      <p className="fv-note">Both views are models. Neither says what the price will do; the one-year range below shows how wide the outcomes are.</p>
    </section>
  )
}

const NOT_AVAILABLE = {
  reit: "P/E-based targets don't suit REITs, so there's no 12-month target. Intrinsic value uses the sector multiples and dividend model below.",
  no_estimates: 'No analyst earnings estimates were found for this stock, so there is no 12-month target.',
  no_positive_eps: 'Analysts expect a loss over the next 12 months, so there is no P/E-based target.',
}

export default function FairValuePanel({ data }) {
  const fair = data.fair_value
  if (!fair) return null
  const { target, intrinsic, cone, cyclicality: cyc } = fair
  const end = cone?.points?.[cone.points.length - 1]
  const floor = fair.buy_below
  return (
    <>
      <section className="stock-check-card fv-summary">
        <div className="fv-summary-head">
          <span className={`stock-check-badge tone-${LABEL_TONE[cyc.label] || 'info'}`}>{cyc.label}</span>
          {fair.estimates?.fiscal_year_end && <span className="stock-check-muted">fiscal year ends {fair.estimates.fiscal_year_end}</span>}
        </div>
        <div className="fv-stats">
          <Stat label="Price" value={money(fair.price)} />
          <Stat label="12-month target" tone="target" value={target ? money(target.base) : 'n/a'}
            sub={target ? `range ${range(target.low, target.high)}${fair.wall_street?.mean ? ` · Wall St. ${money(fair.wall_street.mean)}` : ''}` : null} />
          <Stat label="Intrinsic value" tone="intrinsic" value={intrinsic ? money(intrinsic.base) : 'n/a'}
            sub={intrinsic ? `range ${range(intrinsic.low, intrinsic.high)}` : null} />
          <Stat label="Margin-of-safety price" tone="floor" value={floor ? money(floor.price) : 'n/a'}
            sub={floor ? `intrinsic less ${pct(floor.margin)}` : null} />
          <Stat label="1-year range" small value={end ? range(end.p5, end.p95) : 'n/a'} sub={end ? `90% of paths · middle ${money(end.p50)}` : null} />
        </div>
        <p className="fv-sentence">
          {target && <>The 12-month target is {aboveBelow(fair.vs_price.target)} today&apos;s price. </>}
          {intrinsic && <>Intrinsic value is {aboveBelow(fair.vs_price.intrinsic)} the price, and the price is{' '}
            <strong className={fair.under_buy_below ? 'fv-pos' : ''}>{fair.under_buy_below ? 'under' : 'above'} the margin-of-safety price</strong>. </>}
          {cone && <>Odds of ending the year above today&apos;s price: <strong>{pct(cone.prob_above)}</strong>.</>}
        </p>
        {(fair.not_available || []).map(k => NOT_AVAILABLE[k] && <p key={k} className="fv-note">{NOT_AVAILABLE[k]}</p>)}
        {fair.stale_estimates && (
          <div className="stock-check-callout tone-warn fv-warning">
            The price is {fair.stale_estimates.price_change < 0 ? 'down' : 'up'} {pct(Math.abs(fair.stale_estimates.price_change))} in three
            months but analysts&apos; estimates have barely moved ({signedPct(fair.stale_estimates.estimate_change)}). The estimates behind the
            target may be stale.
          </div>
        )}
        <p className="fv-note">
          Cyclicality score <strong>{cyc.score}</strong>/100: {cyc.reasons.join('; ')}.
          {floor && <> The margin-of-safety price is intrinsic value less {pct(floor.margin)}, a wider cushion for more cyclical businesses.</>}
        </p>
      </section>

      <OtherView fair={fair} name={data.name || data.ticker} />

      <section className="stock-check-card fv-card">
        <ConeChart fair={fair} ticker={data.ticker} />
        <ConeNote cone={cone} />
      </section>

      <TargetTable fair={fair} />
      <IntrinsicTable fair={fair} />
    </>
  )
}

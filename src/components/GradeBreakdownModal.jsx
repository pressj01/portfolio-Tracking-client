import React, { useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'

// Shows every input and step behind a risk grade, with the numbers substituted
// into each formula, so the grade can be re-done by hand with a calculator.
// The backend (grading.py) owns the calculation; this only lays out what it
// returned. Each band formula is re-evaluated here from the shown numbers and
// must land on the backend's sub-score, which is the point: what you see adds up.

const LETTERS = [
  ['A+', 'aPlus'], ['A', 'a'], ['A-', 'aMinus'],
  ['B+', 'bPlus'], ['B', 'b'], ['B-', 'bMinus'],
  ['C+', 'cPlus'], ['C', 'c'], ['C-', 'cMinus'],
  ['D+', 'dPlus'], ['D', 'd'], ['D-', 'dMinus'],
]

const isNum = value => typeof value === 'number' && Number.isFinite(value)

// Up to `digits` decimals, trailing zeros trimmed: 1.5 not 1.500000.
function n(value, digits = 4) {
  if (!isNum(value)) return '—'
  const fixed = value.toFixed(digits)
  return fixed.includes('.') ? fixed.replace(/\.?0+$/, '') || '0' : fixed
}

// Small daily figures need significant digits, not decimals: 0.000412.
function sig(value, digits = 6) {
  if (!isNum(value)) return '—'
  if (value === 0) return '0'
  if (Math.abs(value) >= 1) return n(value, digits)
  return Number(value.toPrecision(digits)).toString()
}

// A negative number inside a formula reads as subtraction without brackets.
const p = text => (String(text).startsWith('-') ? `(${text})` : text)
const ps = value => p(sig(value))

function bandStep(value, bands, direction) {
  const { excellent: e, good: g, fair: f, poor: po } = bands
  const v = n(value, 4)
  if (direction === 'higher') {
    if (value >= e) return { band: 'Excellent', expr: `${v} ≥ ${n(e)} → 100`, result: 100 }
    if (value >= g) return { band: 'Good', expr: `80 + 20 × (${v} − ${p(n(g))}) ÷ (${n(e)} − ${p(n(g))})`, result: 80 + 20 * (value - g) / (e - g) }
    if (value >= f) return { band: 'Fair', expr: `60 + 20 × (${v} − ${p(n(f))}) ÷ (${n(g)} − ${p(n(f))})`, result: 60 + 20 * (value - f) / (g - f) }
    if (value >= po) return { band: 'Poor', expr: `40 + 20 × (${v} − ${p(n(po))}) ÷ (${n(f)} − ${p(n(po))})`, result: 40 + 20 * (value - po) / (f - po) }
    if (po === 0) return { band: 'Below Poor', expr: `${v} < Poor (0) → 0`, result: 0 }
    return {
      band: 'Below Poor',
      expr: `max(0, 40 × (1 − (${n(po)} − ${p(v)}) ÷ |${n(po)}|))`,
      result: Math.max(0, 40 * (1 - (po - value) / Math.abs(po))),
    }
  }
  if (value <= e) return { band: 'Excellent', expr: `${v} ≤ ${n(e)} → 100`, result: 100 }
  if (value <= g) return { band: 'Good', expr: `80 + 20 × (${n(g)} − ${p(v)}) ÷ (${n(g)} − ${p(n(e))})`, result: 80 + 20 * (g - value) / (g - e) }
  if (value <= f) return { band: 'Fair', expr: `60 + 20 × (${n(f)} − ${p(v)}) ÷ (${n(f)} − ${p(n(g))})`, result: 60 + 20 * (f - value) / (f - g) }
  if (value <= po) return { band: 'Poor', expr: `40 + 20 × (${n(po)} − ${p(v)}) ÷ (${n(po)} − ${p(n(f))})`, result: 40 + 20 * (po - value) / (po - f) }
  if (po === 0) return { band: 'Above Poor', expr: `${v} > Poor (0) → 0`, result: 0 }
  return {
    band: 'Above Poor',
    expr: `max(0, 40 × (1 − (${v} − ${p(n(po))}) ÷ |${n(po)}|))`,
    result: Math.max(0, 40 * (1 - (value - po) / Math.abs(po))),
  }
}

function navStep(row, nav) {
  if (!nav || !isNum(row.value)) return null
  const decline = Math.max(0, -row.value)
  return {
    band: 'NAV',
    expr: `max(0, ${n(nav.full_score)} − ${n(decline, 2)} × ${n(nav.penalty_per_decline_pct)})`,
    result: Math.max(0, nav.full_score - decline * nav.penalty_per_decline_pct),
  }
}

function gradeClass(grade) {
  const letter = String(grade || '')[0]
  return letter === 'A' ? 'grade-a' : letter === 'B' ? 'grade-b' : letter === 'C' ? 'grade-c'
    : letter === 'D' ? 'grade-d' : letter === 'F' ? 'grade-f' : 'grade-na'
}

// How each ratio is built from the inputs, with this grade's numbers filled in.
function ratioDerivations(inputs, metrics, portfolio) {
  if (!inputs) return []
  const value = key => metrics.find(row => row.key === key)?.value
  const rf = inputs.daily_risk_free
  const root = Math.sqrt(inputs.trading_days || 252)
  const out = []
  if (isNum(inputs.mean_daily_return) && isNum(inputs.std_daily_return)) {
    out.push({
      label: 'Sharpe Ratio',
      skeleton: '(mean daily return − daily risk-free) ÷ std dev of daily returns × √252',
      filled: `(${ps(inputs.mean_daily_return)} − ${ps(rf)}) ÷ ${ps(inputs.std_daily_return)} × ${n(root, 4)}`,
      result: value('sharpe'),
    })
  }
  if (isNum(inputs.mean_daily_return) && isNum(inputs.downside_deviation)) {
    out.push({
      label: 'Sortino Ratio',
      skeleton: '(mean daily return − daily risk-free) ÷ downside deviation × √252',
      filled: `(${ps(inputs.mean_daily_return)} − ${ps(rf)}) ÷ ${ps(inputs.downside_deviation)} × ${n(root, 4)}`,
      note: 'Downside deviation = √( average over all days of min(daily return − daily risk-free, 0)² )',
      result: value('sortino'),
    })
  }
  if (isNum(inputs.drawdown_peak_value) && isNum(inputs.drawdown_trough_value)) {
    const when = inputs.drawdown_peak_date && inputs.drawdown_trough_date
      ? ` (peak ${inputs.drawdown_peak_date}, trough ${inputs.drawdown_trough_date})` : ''
    out.push({
      label: 'Max Drawdown (%)',
      skeleton: '(1 − trough ÷ prior peak) × 100, the deepest fall from a running high',
      filled: `(1 − ${ps(inputs.drawdown_trough_value)} ÷ ${ps(inputs.drawdown_peak_value)}) × 100${when}`,
      result: value('max_drawdown'),
    })
  }
  if (isNum(inputs.annualized_return) && isNum(inputs.first_value) && isNum(inputs.max_drawdown_pct)) {
    out.push({
      label: 'Calmar Ratio',
      skeleton: 'annualized return ÷ |max drawdown|; annualized return = (last ÷ first)^(252 ÷ return periods) − 1',
      filled: `((${ps(inputs.last_value)} ÷ ${ps(inputs.first_value)})^(252 ÷ ${inputs.return_periods}) − 1) ÷ ${n(Math.abs(inputs.max_drawdown_pct) / 100, 6)}`
        + `  =  ${n(inputs.annualized_return, 6)} ÷ ${n(Math.abs(inputs.max_drawdown_pct) / 100, 6)}`,
      result: value('calmar'),
    })
  }
  if (isNum(inputs.omega_gains) && isNum(inputs.omega_losses)) {
    out.push({
      label: 'Omega Ratio',
      skeleton: 'sum of positive daily returns ÷ |sum of zero-or-negative daily returns|',
      filled: `${ps(inputs.omega_gains)} ÷ ${ps(inputs.omega_losses)}`,
      result: value('omega'),
    })
  }
  if (isNum(inputs.mean_squared_drawdown_pct)) {
    out.push({
      label: 'Ulcer Index',
      skeleton: '√( average of (drawdown % from running high)² over every day )',
      filled: `√${ps(inputs.mean_squared_drawdown_pct)}`,
      result: value('ulcer_index'),
    })
  }
  const cap = inputs.capture
  if (cap && isNum(cap.asset_down_mean) && isNum(cap.bench_down_mean)) {
    out.push({
      label: 'Downside Capture (%)',
      skeleton: 'average return on SPY down days ÷ SPY\'s average return on those days × 100',
      filled: `${ps(cap.asset_down_mean)} ÷ ${ps(cap.bench_down_mean)} × 100  (${cap.down_days} down days of ${cap.overlap_days})`,
      result: value('down_capture'),
    })
  }
  if (portfolio) {
    if (isNum(portfolio.up_capture) && isNum(portfolio.down_capture) && cap && isNum(cap.asset_up_mean)) {
      out.push({
        label: 'Capture Ratio',
        skeleton: 'upside capture ÷ downside capture; upside capture = average return on SPY up days ÷ SPY\'s average on those days × 100',
        filled: `(${ps(cap.asset_up_mean)} ÷ ${ps(cap.bench_up_mean)} × 100) ÷ ${n(portfolio.down_capture, 1)}  =  ${n(portfolio.up_capture, 1)} ÷ ${n(portfolio.down_capture, 1)}`,
        result: value('capture_ratio'),
      })
    }
    if (isNum(portfolio.hhi)) {
      out.push({
        label: 'Diversification (effective holdings)',
        skeleton: '1 ÷ Σ (weight²), with weights as fractions of the graded value',
        filled: `1 ÷ ${ps(portfolio.hhi)}  (weights listed below)`,
        result: value('diversification'),
      })
    }
    if (isNum(portfolio.weighted_avg_daily_vol) && isNum(portfolio.portfolio_daily_vol)) {
      out.push({
        label: 'Diversification Ratio',
        skeleton: 'Σ (weight × holding daily volatility) ÷ portfolio daily volatility',
        filled: `${ps(portfolio.weighted_avg_daily_vol)} ÷ ${ps(portfolio.portfolio_daily_vol)}`,
        result: value('diversification_ratio'),
      })
    }
  }
  return out
}

function stepForRow(row, nav) {
  if (!row.included && !isNum(row.value)) return null
  if (row.direction === 'nav') return navStep(row, nav)
  if (!row.bands || !isNum(row.value)) return null
  return bandStep(row.value, row.bands, row.direction)
}

function calculationText(title, bd, derivations) {
  const lines = [title, '']
  lines.push('Ratio inputs')
  derivations.forEach(item => lines.push(`${item.label}\t${item.filled}\t= ${n(item.result, 4)}`))
  lines.push('', 'Metric\tValue\tBand\tCalculation\tSub-score\tWeight\tSub × Weight')
  bd.metrics.forEach(row => {
    const step = stepForRow(row, bd.portfolio?.nav_health)
    lines.push([
      row.label, n(row.value, 4), row.included ? step?.band || '' : 'excluded',
      row.included ? step?.expr || '' : row.excluded_reason || '',
      row.included ? n(row.sub_score, 2) : '', row.included ? n(row.weight, 2) : '',
      row.included ? n(row.weighted, 2) : '',
    ].join('\t'))
  })
  lines.push('', `Score = ${n(bd.weighted_sum, 2)} ÷ ${n(bd.total_weight, 2)} = ${n(bd.score_raw, 4)} → ${n(bd.score, 1)}`)
  lines.push(`Grade = ${bd.letter}`)
  return lines.join('\n')
}

function Unavailable({ title, message, onClose }) {
  return (
    <div className="gbd-body">
      <h3 className="gbd-title">{title}</h3>
      <p className="gbd-note">{message}</p>
      <div className="gbd-actions"><button type="button" className="btn btn-sm" onClick={onClose}>Close</button></div>
    </div>
  )
}

export default function GradeBreakdownModal({ open, onClose, title, subtitle, grade, breakdown }) {
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!open) return undefined
    const onKey = event => { if (event.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  const metrics = useMemo(() => breakdown?.metrics || [], [breakdown])
  const derivations = useMemo(
    () => ratioDerivations(breakdown?.inputs, metrics, breakdown?.portfolio),
    [breakdown, metrics],
  )

  if (!open) return null

  let content
  if (!breakdown) {
    content = (
      <Unavailable
        title={title}
        onClose={onClose}
        message={grade && grade !== 'N/A'
          ? 'This grade came from a saved copy made before calculation details were recorded. They will appear after the grades next refresh (change the period or reload the page).'
          : 'No grade has been calculated for this window yet.'}
      />
    )
  } else if (breakdown.status === 'insufficient_history') {
    content = (
      <Unavailable
        title={title}
        onClose={onClose}
        message={`Not graded (N/A). ${breakdown.reason || ''} An N/A is never counted as a failing grade.`}
      />
    )
  } else {
    const cutoffs = breakdown.letter_cutoffs || {}
    const score = breakdown.score
    const letter = breakdown.letter
    const letterIndex = LETTERS.findIndex(([l]) => l === letter)
    const nextUp = letterIndex > 0 ? LETTERS[letterIndex - 1] : letterIndex === -1 ? LETTERS[LETTERS.length - 1] : null
    const inputs = breakdown.inputs || {}
    const isPortfolio = breakdown.kind === 'portfolio'
    const included = metrics.filter(row => row.included)
    const stale = breakdown.status === 'stale_or_dead'

    content = (
      <div className="gbd-body">
        <div className="gbd-head">
          <span className={`grade-badge grade-lg ${gradeClass(letter)}`}>{letter}</span>
          <div>
            <h3 className="gbd-title">{title}</h3>
            <div className="gbd-sub">
              Score {n(score, 1)} of 100
              {subtitle ? ` · ${subtitle}` : ''}
              {inputs.start_date && inputs.end_date ? ` · ${inputs.start_date} → ${inputs.end_date}` : ''}
              {isNum(inputs.closes) ? ` · ${inputs.closes} daily ${isPortfolio ? 'values' : 'closes'}` : ''}
            </div>
          </div>
        </div>

        <section className="gbd-section">
          <h4>The formula</h4>
          <pre className="gbd-skeleton">{[
            'Grade      = highest letter whose cutoff ≤ Score',
            'Score      = Σ (sub-score × weight) ÷ Σ weight      (only metrics that could be measured)',
            'sub-score  = where the metric value v falls in its four bands, scaled 0–100',
            '',
            'Higher is better (Sharpe, Sortino, Calmar, Omega, Capture Ratio, Diversification):',
            '  v ≥ Excellent           → 100',
            '  Good ≤ v < Excellent    → 80 + 20 × (v − Good) ÷ (Excellent − Good)',
            '  Fair ≤ v < Good         → 60 + 20 × (v − Fair) ÷ (Good − Fair)',
            '  Poor ≤ v < Fair         → 40 + 20 × (v − Poor) ÷ (Fair − Poor)',
            '  v < Poor                → max(0, 40 × (1 − (Poor − v) ÷ |Poor|))',
            '',
            'Lower is better (Ulcer Index, Max Drawdown, Downside Capture):',
            '  v ≤ Excellent           → 100',
            '  Excellent < v ≤ Good    → 80 + 20 × (Good − v) ÷ (Good − Excellent)',
            '  Good < v ≤ Fair         → 60 + 20 × (Fair − v) ÷ (Fair − Good)',
            '  Fair < v ≤ Poor         → 40 + 20 × (Poor − v) ÷ (Poor − Fair)',
            '  v > Poor                → max(0, 40 × (1 − (v − Poor) ÷ |Poor|))',
          ].join('\n')}</pre>
          <p className="gbd-note">
            Risk-free rate {n((inputs.risk_free_annual ?? 0.05) * 100, 2)}% a year
            ({sig(inputs.daily_risk_free)} a day over {inputs.trading_days || 252} trading days).
            {isPortfolio
              ? ' The portfolio is graded as one fund: $1 invested in the holdings at their current value weights, compounded daily.'
              : ' Daily return = today\'s close ÷ yesterday\'s close − 1.'}
            {' '}Bands, weights and cutoffs come from Settings.
          </p>
        </section>

        {stale ? (
          <section className="gbd-section">
            <h4>Step 1 — Data check</h4>
            <p className="gbd-alert">
              Automatic score of 0 ({letter}). {breakdown.reason} Price series like this would otherwise
              score well only because they barely move, so they are not graded on the ratios.
            </p>
          </section>
        ) : (
          <>
            <section className="gbd-section">
              <h4>Step 1 — Compute each ratio from daily {isPortfolio ? 'portfolio values' : 'prices'}</h4>
              <div className="gbd-table-wrap">
                <table className="gbd-table">
                  <thead><tr><th>Ratio</th><th>Formula</th><th>With this window&apos;s numbers</th><th className="num">Result</th></tr></thead>
                  <tbody>
                    {derivations.map(item => (
                      <tr key={item.label}>
                        <td className="gbd-strong">{item.label}</td>
                        <td className="gbd-dim">{item.skeleton}{item.note ? <div className="gbd-mini">{item.note}</div> : null}</td>
                        <td className="gbd-mono">{item.filled}</td>
                        <td className="num gbd-mono">{n(item.result, 4)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {isPortfolio && breakdown.portfolio?.holdings?.length > 0 && (
                <details className="gbd-details">
                  <summary>Holding weights and daily volatility ({breakdown.portfolio.holdings.length})</summary>
                  <div className="gbd-table-wrap">
                    <table className="gbd-table">
                      <thead><tr><th>Holding</th><th className="num">Weight %</th><th className="num">Weight²</th><th className="num">Daily vol</th><th className="num">Weight × vol</th></tr></thead>
                      <tbody>
                        {breakdown.portfolio.holdings.map(h => {
                          const w = isNum(h.weight_pct) ? h.weight_pct / 100 : null
                          return (
                            <tr key={h.ticker}>
                              <td>{h.ticker}</td>
                              <td className="num gbd-mono">{n(h.weight_pct, 4)}</td>
                              <td className="num gbd-mono">{w == null ? '—' : sig(w * w)}</td>
                              <td className="num gbd-mono">{sig(h.daily_vol)}</td>
                              <td className="num gbd-mono">{w == null || !isNum(h.daily_vol) ? '—' : sig(w * h.daily_vol)}</td>
                            </tr>
                          )
                        })}
                      </tbody>
                      <tfoot>
                        <tr>
                          <td>Total</td><td className="num gbd-mono">100</td>
                          <td className="num gbd-mono">{sig(breakdown.portfolio.hhi)}</td><td />
                          <td className="num gbd-mono">{sig(breakdown.portfolio.weighted_avg_daily_vol)}</td>
                        </tr>
                      </tfoot>
                    </table>
                  </div>
                </details>
              )}
            </section>

            <section className="gbd-section">
              <h4>Step 2 — Score each ratio against its bands</h4>
              <div className="gbd-table-wrap">
                <table className="gbd-table">
                  <thead>
                    <tr>
                      <th>Metric</th><th className="num">Value</th>
                      <th className="num">Excellent</th><th className="num">Good</th><th className="num">Fair</th><th className="num">Poor</th>
                      <th>Band</th><th>Calculation</th>
                      <th className="num">Sub-score</th><th className="num">Weight</th><th className="num">Sub × Weight</th>
                    </tr>
                  </thead>
                  <tbody>
                    {metrics.map(row => {
                      const step = stepForRow(row, breakdown.portfolio?.nav_health)
                      const better = row.direction === 'higher' ? '↑ higher is better' : row.direction === 'lower' ? '↓ lower is better' : ''
                      return (
                        <tr key={row.key} className={row.included ? '' : 'gbd-excluded'}>
                          <td className="gbd-strong">{row.label}{better && <div className="gbd-mini">{better}</div>}</td>
                          <td className="num gbd-mono">{n(row.value, 4)}</td>
                          {row.bands ? (
                            ['excellent', 'good', 'fair', 'poor'].map(k => <td key={k} className="num gbd-mono">{n(row.bands[k])}</td>)
                          ) : (
                            <td colSpan={4} className="gbd-dim">
                              {breakdown.portfolio?.nav_health
                                ? `${n(breakdown.portfolio.nav_health.full_score)} − decline % × ${n(breakdown.portfolio.nav_health.penalty_per_decline_pct)}`
                                : 'full score − NAV decline % × penalty'}
                            </td>
                          )}
                          {row.included ? (
                            <>
                              <td>{step?.band || '—'}</td>
                              <td className="gbd-mono">{step ? `${step.expr} = ${n(step.result, 2)}` : '—'}</td>
                              <td className="num gbd-mono">{n(row.sub_score, 2)}</td>
                              <td className="num gbd-mono">{n(row.weight, 2)}</td>
                              <td className="num gbd-mono">{n(row.weighted, 2)}</td>
                            </>
                          ) : (
                            <td colSpan={5} className="gbd-dim">Not in this grade — {row.excluded_reason}</td>
                          )}
                        </tr>
                      )
                    })}
                  </tbody>
                  <tfoot>
                    <tr>
                      <td colSpan={9} className="num">Totals over the {included.length} measured metrics</td>
                      <td className="num gbd-mono">{n(breakdown.total_weight, 2)}</td>
                      <td className="num gbd-mono">{n(breakdown.weighted_sum, 2)}</td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </section>

            <section className="gbd-section">
              <h4>Step 3 — Combine into one score</h4>
              <pre className="gbd-skeleton">{[
                `Score = Σ (sub-score × weight) ÷ Σ weight`,
                `      = (${included.map(row => `${n(row.sub_score, 2)} × ${n(row.weight, 2)}`).join(' + ')}) ÷ (${included.map(row => n(row.weight, 2)).join(' + ')})`,
                `      = ${n(breakdown.weighted_sum, 2)} ÷ ${n(breakdown.total_weight, 2)}`,
                `      = ${n(breakdown.score_raw, 4)}  → rounded to ${n(score, 1)}`,
              ].join('\n')}</pre>
              {included.length < metrics.length && (
                <p className="gbd-note">
                  Metrics that could not be measured drop out, and the rest share the full weight
                  — that is why the divisor is {n(breakdown.total_weight, 2)}, not the sum of every weight.
                </p>
              )}
            </section>
          </>
        )}

        <section className="gbd-section">
          <h4>{stale ? 'Step 2' : 'Step 4'} — Convert the score to a letter</h4>
          <div className="gbd-ladder">
            {LETTERS.map(([l, key]) => (
              <div key={l} className={`gbd-rung ${l === letter ? 'hit' : ''}`}>
                <span className={`grade-badge ${gradeClass(l)}`}>{l}</span>
                <span className="gbd-mono">≥ {n(cutoffs[key])}</span>
              </div>
            ))}
            <div className={`gbd-rung ${letter === 'F' ? 'hit' : ''}`}>
              <span className="grade-badge grade-f">F</span>
              <span className="gbd-mono">&lt; {n(cutoffs.dMinus)}</span>
            </div>
          </div>
          <p className="gbd-note">
            {letter === 'F'
              ? `${n(score, 1)} is below the D- cutoff of ${n(cutoffs.dMinus)}, so the grade is F.`
              : `${n(score, 1)} ≥ ${n(cutoffs[LETTERS[letterIndex][1]])} (${letter} cutoff)`
                + (nextUp ? ` and < ${n(cutoffs[nextUp[1]])} (${nextUp[0]} cutoff)` : '')
                + `, so the grade is ${letter}.`}
            {nextUp && isNum(score) && !stale && ` ${n(cutoffs[nextUp[1]] - score, 1)} more points would reach ${nextUp[0]}.`}
          </p>
        </section>

        <div className="gbd-actions">
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              navigator.clipboard?.writeText(calculationText(title, breakdown, derivations))
                .then(() => {
                  setCopied(true)
                  setTimeout(() => setCopied(false), 2000)
                })
                .catch(() => setCopied(false))
            }}
          >
            {copied ? 'Copied' : 'Copy calculation (paste into a spreadsheet)'}
          </button>
          <button type="button" className="btn btn-sm" onClick={onClose}>Close</button>
        </div>
      </div>
    )
  }

  return createPortal(
    <div className="modal-overlay" onClick={onClose}>
      <div
        className="modal-content gbd-dialog"
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={event => event.stopPropagation()}
      >
        <button type="button" className="modal-close" aria-label="Close" onClick={onClose}>×</button>
        {content}
      </div>
    </div>,
    document.body,
  )
}

// The grade badge as a button that opens the breakdown.
export function GradeButton({ grade, large = false, onClick, title }) {
  const label = grade || 'N/A'
  return (
    <button
      type="button"
      className="gbd-grade-button"
      onClick={event => { event.stopPropagation(); onClick?.() }}
      title={title || 'Show how this grade is calculated'}
    >
      <span className={`grade-badge ${gradeClass(label)} ${large ? 'grade-lg' : ''}`}>{label}</span>
    </button>
  )
}

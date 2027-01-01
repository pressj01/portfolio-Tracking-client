import { useState } from 'react'
import { ruleHelp, statusHelp, thesisHelp } from '../utils/thesisHelp'

const limits = [
  ['yield_min', 'Minimum annual yield (%)', 8, 1000],
  ['cut_max', 'Maximum payout cut (%)', 10, 100],
  ['coverage_min', 'Payout coverage target (%)', 100, 1000],
  ['lag_max', 'Maximum benchmark lag (percentage points)', 5, 10000],
]

export function thesisFromForm(values) {
  if (!values.monitor) return null
  const thesis = {}
  for (const [key] of limits) {
    if (values[key]) thesis[key] = Number(values[key])
  }
  if (values.lag_max) thesis.benchmark = values.benchmark
  if (values.erosion) thesis.erosion = true
  return thesis
}

export function ThesisFields({ rules }) {
  const [enabled, setEnabled] = useState(!!rules)
  return <fieldset className="dj-thesis">
    <legend>Investment Thesis Monitor</legend>
    <label><input name="monitor" type="checkbox" checked={enabled} onChange={e => setEnabled(e.target.checked)} /> Monitor the purchased ticker while held</label>
    {enabled && <>
      <p>Set at least one condition. Blank limits are ignored. The journal and Action Center check these conditions whenever they refresh, even after your review is complete.</p>
      <div className="dj-fields">
        {limits.map(([key, label, example, max]) => <label key={key} title={ruleHelp[key]}>{label} ⓘ
          <input name={key} type="number" min="0" max={max} step="0.01" placeholder={'e.g. ' + example} defaultValue={rules?.[key]} />
        </label>)}
        <label title={ruleHelp.lag_max}>Benchmark ticker for lag<input name="benchmark" data-security="" maxLength={15} defaultValue={rules?.benchmark || 'SPY'} /></label>
      </div>
      <label title={ruleHelp.erosion}><input name="erosion" type="checkbox" defaultChecked={rules?.erosion} /> Flag erosion from the 1Y NAV assessment, including price-based estimates</label>
      <details><summary>How the checks work</summary>
        <p>Yield uses estimated yearly income divided by current market value. Cuts compare the latest two regular payments at annual rates. Coverage divides annualized market total return by annualized distribution yield over one and three years. At 100%, returns matched payouts. A short history produces a warning.</p>
        <p>Lag compares total returns with payouts reinvested from the decision date’s close (previous session on market holidays) through the latest common close. A negative lag means the holding outperformed.</p>
      </details>
    </>}
  </fieldset>
}

const tones = {
  Healthy: 'dj-up', Met: 'dj-up', Broken: 'dj-down', 'High concern': 'dj-down',
  Warning: 'dj-watch', Watch: 'dj-watch', Review: 'dj-review', 'Needs review': 'dj-review',
}

export function ThesisReport({ report, failed }) {
  return <div className="dj-thesis">
    <b title={statusHelp[report?.status]}>Investment thesis · <span className={tones[report?.status]}>
      {report?.status || (failed ? 'Check failed' : 'Checking…')}</span></b>
    {report?.status === 'Not held' && <p>Monitoring pauses until this account holds shares again.</p>}
    {report?.checks.some(c => c.years === 1 && ['Watch', 'Needs review', 'High concern'].includes(c.status))
      && report.checks.some(c => c.status === 'Healthy' && c.years === 3)
      && <p>Healthy three-year coverage sets the status. The weaker one-year reading is shown for reference.</p>}
    {report?.checks.some(c => c.years === 1 && ['Needs review', 'High concern'].includes(c.status))
      && report.checks.some(c => c.years === 3 && c.status !== 'Healthy')
      && <p>{report.checks.some(c => c.years === 3 && c.status === 'Warning')
        ? 'This fund is under three years old, so its one-year reading counts one level lighter.'
        : 'Three-year coverage is below target, so the one-year reading counts one level lighter.'}</p>}
    {report?.checks.map(check => <div className="dj-bar dj-reading" key={check.label} tabIndex={0}
      aria-label={`${check.label}, ${check.reading}, ${check.status}. ${thesisHelp(check.label)}`}>
      <span>{check.label} <span aria-hidden="true">ⓘ</span></span><strong>{check.reading}</strong>
      <span role="tooltip" className="dj-tip">{thesisHelp(check.label)}
        {check.status === 'Warning' && ' This period is too short to score. It does not count as failed coverage.'}
        {check.status === 'Unavailable' && ' There is insufficient reliable data to evaluate this condition.'}
      </span>
      <span className={tones[check.status]}>{check.status}</span>
    </div>)}
  </div>
}

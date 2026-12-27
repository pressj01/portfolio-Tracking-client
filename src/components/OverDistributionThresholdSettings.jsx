// Settings card for the TR/Und over-distribution margin. Same saved value as
// the Dashboard's Over-distribution threshold panel; that panel also previews
// which holdings would change, which needs the Dashboard's range and holdings.
import React, { useState } from 'react'
import {
  DEFAULT_THRESHOLD_PER_YEAR, SHORT_RANGE_FLOOR, THRESHOLD_LIMITS, pointsLabel, thresholdForYears,
} from '../utils/fundUnderlyingReturn'
import {
  THRESHOLD_RANGES, fiveYearLoss, pts, thresholdAdvice, useThresholdPerYear,
} from '../utils/overDistributionPreference'

export default function OverDistributionThresholdSettings() {
  const [perYear, setPerYear] = useThresholdPerYear()
  const [draft, setDraft] = useState(null)
  const [saved, setSaved] = useState('')
  const shown = draft ?? pts(perYear)
  const typed = Number(shown)
  const valid = shown !== '' && Number.isFinite(typed)
    && typed >= THRESHOLD_LIMITS.min * 100 && typed <= THRESHOLD_LIMITS.max * 100
  const proposed = valid ? typed / 100 : perYear
  const changed = valid && Math.abs(proposed - perYear) > 1e-9
  const advice = thresholdAdvice(proposed)
  const save = value => {
    const clean = setPerYear(value)
    setDraft(null)
    setSaved(`Saved: ${pts(clean)} pts/yr.`)
  }

  return (
    <div className="card od-settings">
      <h2>Over-distribution Threshold</h2>
      <p className="od-settings-lead">
        The red ▼ Over-distributing badge in the TR/Und column appears when a fund paid out more than its total return,
        so its NAV fell by more than a margin. The margin is this rate per year × the length of the range you are viewing,
        never below {pts(SHORT_RANGE_FLOOR)} point or one of the fund&apos;s payments, so it follows you as you switch between 1M, YTD, 1Y, 5Y or a custom range.
      </p>

      <div className="od-settings-controls">
        <label>
          Margin per year
          <input
            type="number"
            inputMode="decimal"
            min={THRESHOLD_LIMITS.min * 100}
            max={THRESHOLD_LIMITS.max * 100}
            step="0.5"
            value={shown}
            aria-invalid={!valid}
            onChange={event => { setDraft(event.target.value); setSaved('') }}
            onKeyDown={event => { if (event.key === 'Enter' && changed) save(proposed) }}
          />
          pts/yr
        </label>
        <button type="button" className="btn btn-primary" disabled={!changed} onClick={() => save(proposed)}>Save</button>
        <button
          type="button"
          className="btn"
          disabled={perYear === DEFAULT_THRESHOLD_PER_YEAR && draft == null}
          onClick={() => save(DEFAULT_THRESHOLD_PER_YEAR)}
        >
          Reset to {pts(DEFAULT_THRESHOLD_PER_YEAR)}
        </button>
        {saved && <span className="od-settings-saved" role="status">{saved}</span>}
      </div>
      {!valid && <p className="od-settings-warn">Enter {pts(THRESHOLD_LIMITS.min)} to {pts(THRESHOLD_LIMITS.max)} pts/yr.</p>}

      <table className="od-settings-table">
        <caption>What the badge needs on each range</caption>
        <thead>
          <tr>
            <th scope="col">Range</th>
            <th scope="col">Now ({pts(perYear)} pts/yr)</th>
            {changed && <th scope="col">At {pts(proposed)} pts/yr</th>}
          </tr>
        </thead>
        <tbody>
          {THRESHOLD_RANGES.map(([label, years]) => (
            <tr key={label}>
              <th scope="row">{label}</th>
              <td>NAV down more than {pointsLabel(thresholdForYears(years, perYear))}</td>
              {changed && <td>NAV down more than {pointsLabel(thresholdForYears(years, proposed))}</td>}
            </tr>
          ))}
        </tbody>
      </table>

      <p className={advice.tone === 'warn' ? 'od-settings-warn' : 'od-settings-ok'}>{advice.text}</p>
      <p className="od-settings-note">
        What {pts(proposed)} pts/yr lets through: a fund whose NAV shrinks just under {pts(proposed)}% a year is never flagged.
        After 5 years that is about {pts(fiveYearLoss(proposed))}% of its NAV gone, and its payouts shrink with it.
        The accurate range is {pts(THRESHOLD_LIMITS.accurateLow)}–{pts(THRESHOLD_LIMITS.accurateHigh)} pts/yr; 2–3 suits most income funds.
      </p>
      <p className="od-settings-note">
        To see which of your holdings would gain or lose the badge before changing it, use <strong>Over-distribution threshold</strong> above
        the holdings table on the Dashboard. Saved on this computer; the Dashboard and Manage Holdings both use it.
        A fund whose total return kept up with its falling market gets the grey Fell with market note instead, whatever the margin.
      </p>
    </div>
  )
}

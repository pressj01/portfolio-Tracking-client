// The Attribution and Opportunity Cost tabs of Performance. Both explain the
// whole account over a dated range, so each gets the Shared Performance Date
// Range buttons (the same range the other Performance tabs use) and nothing
// else: neither can be narrowed to categories or a few holdings.
import { useState } from 'react'
import { useProfile } from '../context/ProfileContext'
import OpportunityCost from './OpportunityCost'
import PerformanceAttribution from './PerformanceAttribution'
import useSharedPerformanceRange from '../utils/useSharedPerformanceRange'
import usePerformancePeriodAvailability from '../utils/usePerformancePeriodAvailability'
import {
  MIN_PERFORMANCE_DATE,
  PERFORMANCE_PERIODS,
  PERFORMANCE_RANGE_NOTE,
  customRangeError,
  isLifetimePerformancePeriod,
  readSharedPerformanceRange,
  todayInputValue,
} from '../utils/performancePeriods'

export default function WholeAccountPerformance({ view }) {
  const { profileQueryString } = useProfile()
  const periodUnavailable = usePerformancePeriodAvailability()
  const [initial] = useState(() => readSharedPerformanceRange())
  const [period, setPeriod] = useState(initial.period)
  const [start, setStart] = useState(initial.start)
  const [end, setEnd] = useState(initial.end)
  useSharedPerformanceRange(period, start, end, next => {
    setPeriod(next.period)
    setStart(next.start)
    setEnd(next.end)
  })
  const rangeError = customRangeError(period, start, end)
  const lifetime = isLifetimePerformancePeriod(period)
  const key = JSON.stringify([view, profileQueryString, period, start, end])

  return (
    <div className="whole-account-performance">
      <div className="growth-filters" style={{ marginBottom: '1rem' }}>
        <div className="growth-filter-group">
          <label>Shared Performance Date Range</label>
          <div style={{ display: 'flex', gap: '0.25rem', flexWrap: 'wrap' }}>
            {PERFORMANCE_PERIODS.map(option => (
              <button
                type="button"
                key={option.key}
                className={`tr-pbtn${period === option.key ? ' tr-pbtn-active' : ''}`}
                style={{ padding: '0.25rem 0.5rem', fontSize: '0.8rem' }}
                disabled={Boolean(periodUnavailable(option.key))}
                title={periodUnavailable(option.key) || option.hint}
                onClick={() => setPeriod(option.key)}
              >
                {option.label}
              </button>
            ))}
          </div>
          <p className="tr-note perf-range-note">{PERFORMANCE_RANGE_NOTE}</p>
        </div>
        {period === 'custom' && (
          <div className="g2-custom-range" role="group" aria-label="Custom date range">
            <label>
              <span>Start date</span>
              <input type="date" value={start} min={MIN_PERFORMANCE_DATE} max={end || todayInputValue()}
                onChange={e => setStart(e.target.value)} />
            </label>
            <label>
              <span>End date</span>
              <input type="date" value={end} min={start || MIN_PERFORMANCE_DATE} max={todayInputValue()}
                onChange={e => setEnd(e.target.value)} />
            </label>
          </div>
        )}
      </div>
      {rangeError && <div className="alert alert-error">{rangeError}</div>}
      {!rangeError && view === 'attribution' && (
        <PerformanceAttribution key={key} period={period} start={start} end={end} lifetime={lifetime} defaultOpen />
      )}
      {!rangeError && view === 'opportunity-cost' && (
        <OpportunityCost key={key} period={period} start={start} end={end} lifetime={lifetime} filtered={false} defaultOpen />
      )}
    </div>
  )
}

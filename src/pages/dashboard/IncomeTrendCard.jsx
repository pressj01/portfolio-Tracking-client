import { useEffect, useRef } from 'react'
import { chartTheme } from '../../utils/chartTheme'
import { formatPerformanceDate } from '../../utils/performancePeriods'
import { fmt, monthLong, monthShort, signedMoney, signedPct } from './format'

// Dividends received in the last 12 complete months beside the same months a
// year earlier (/api/income-trend). Only accounts imported back to the start
// of the earlier year are compared; the rest are named under the chart.
export default function IncomeTrendCard({ trend, isDark }) {
  const chartRef = useRef(null)
  const months = trend?.available ? trend.months : null
  useEffect(() => {
    const el = chartRef.current
    if (!el || !window.Plotly || !months?.length) return undefined
    const ct = chartTheme(isDark)
    const labels = months.map(m => monthShort(m.month))
    const prior = {
      x: labels,
      y: months.map(m => m.prior),
      type: 'bar',
      name: 'Year before',
      marker: { color: isDark ? '#5b6b84' : '#a3adbb' },
      customdata: months.map(m => monthLong(m.prior_month)),
      hovertemplate: '%{customdata}: $%{y:,.2f}<extra></extra>',
    }
    const current = {
      x: labels,
      y: months.map(m => m.current),
      type: 'bar',
      name: 'Last 12 months',
      marker: { color: isDark ? '#4dff91' : '#15803d' },
      customdata: months.map(m => [
        monthLong(m.month),
        m.current_estimated > 0.005 ? `<br><i>Includes ${fmt(m.current_estimated)} estimated</i>` : '',
      ]),
      hovertemplate: '%{customdata[0]}: $%{y:,.2f}%{customdata[1]}<extra></extra>',
    }
    const layout = {
      template: ct.template,
      paper_bgcolor: ct.paper,
      plot_bgcolor: ct.plot,
      barmode: 'group',
      bargap: 0.25,
      height: 240,
      margin: { l: 60, r: 10, t: 10, b: 30 },
      font: { color: ct.font },
      legend: { orientation: 'h', x: 0, y: 1.12, font: { color: ct.font } },
      xaxis: { color: ct.font, gridcolor: ct.grid, fixedrange: true },
      yaxis: { color: ct.font, gridcolor: ct.grid, tickprefix: '$', fixedrange: true },
      hovermode: 'x unified',
    }
    try {
      window.Plotly.newPlot(el, [prior, current], layout, { responsive: true, displayModeBar: false })
        .catch(err => console.warn('Unable to render the income trend chart', err))
    } catch (err) {
      console.warn('Unable to render the income trend chart', err)
    }
    return () => {
      try { window.Plotly.purge(el) } catch { /* cleanup only */ }
    }
  }, [months, isDark])

  const excluded = trend?.excluded_accounts || []
  return (
    <div
      className="card dash-income-trend"
      title="Dividends received, compared month by month with the same month a year earlier. Growth includes income from money added and from reinvested distributions, not only distribution raises."
    >
      <div className="dash-income-trend-head">
        <h3>Income vs last year</h3>
        {trend?.available && (
          <span className="dash-income-trend-range">
            {monthLong(trend.months[0].month)} – {monthLong(trend.months[trend.months.length - 1].month)}
            {' vs '}
            {monthLong(trend.months[0].prior_month)} – {monthLong(trend.months[trend.months.length - 1].prior_month)}
          </span>
        )}
      </div>
      {!trend ? (
        <p className="dash-side-empty">Loading dividend history…</p>
      ) : !trend.available ? (
        <p className="dash-side-empty">{trend.reason || 'Income history is not available.'}</p>
      ) : (
        <>
          <div className="dash-income-trend-totals">
            <span>
              <span className="dash-glance-label">Last 12 months</span>
              <strong style={{ color: 'var(--pos)' }}>{fmt(trend.current_total, 0)}</strong>
            </span>
            <span>
              <span className="dash-glance-label">Year before</span>
              <strong>{fmt(trend.prior_total, 0)}</strong>
            </span>
            <span>
              <span className="dash-glance-label">Change</span>
              <strong style={{ color: trend.change >= 0 ? 'var(--pos)' : 'var(--neg)' }}>
                {signedMoney(trend.change)} ({signedPct(trend.change_pct, 1)})
              </strong>
            </span>
          </div>
          <div ref={chartRef} />
        </>
      )}
      {trend?.available && (excluded.length > 0 || trend.estimated_total > 0.005) && (
        <p className="tr-note dash-income-trend-note">
          {excluded.length > 0 && (
            <>
              Leaves out {excluded.map(account => (
                account.history_starts
                  ? `${account.name} (history starts ${formatPerformanceDate(account.history_starts)})`
                  : account.name
              )).join(', ')}: {excluded.length === 1 ? 'its' : 'their'} imported dividends don&apos;t reach back a full two years.{' '}
            </>
          )}
          {trend.estimated_total > 0.005 && (
            <>Includes {fmt(trend.estimated_total)} of refresh estimates for payments after the last broker import.</>
          )}
        </p>
      )}
    </div>
  )
}

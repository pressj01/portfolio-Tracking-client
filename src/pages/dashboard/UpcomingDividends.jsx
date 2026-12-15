import { useMemo } from 'react'
import { NavLink } from 'react-router-dom'
import { isoDate, monthKeysForWeek, buildWeekCells, weekPaymentTotal } from '../../utils/dividendCalendar'
import { DividendWeekGrid } from '../../components/DividendMonthGrid'
import { fmt, safeJson } from './format'

export function loadDashboardWeek(pf) {
  const localToday = isoDate(new Date())
  const firstMonth = localToday.slice(0, 7)
  return pf(`/api/div-calendar?month=${encodeURIComponent(firstMonth)}`)
    .then(safeJson)
    .then(first => {
      const today = first.today || localToday
      const extraMonths = monthKeysForWeek(today).filter(month => month !== firstMonth)
      if (!extraMonths.length) {
        return { today, payments: first.payments || [] }
      }
      return Promise.all(
        extraMonths.map(month => (
          pf(`/api/div-calendar?month=${encodeURIComponent(month)}`).then(safeJson)
        )),
      ).then(more => ({
        today,
        payments: (first.payments || []).concat(...more.map(data => data.payments || [])),
      }))
    })
}

export default function UpcomingDividends({ payments, today, loading }) {
  const cells = useMemo(
    () => buildWeekCells(today || isoDate(new Date()), payments),
    [today, payments],
  )
  const totalEst = weekPaymentTotal(cells)
  const weekStart = cells[0]?.date
  const weekEnd = cells[6]?.date
  const rangeLabel = weekStart && weekEnd
    ? `${weekStart.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })} – ${weekEnd.toLocaleDateString(undefined, { weekday: 'short', month: 'short', day: 'numeric' })}`
    : ''
  const paymentCount = cells.reduce((sum, cell) => sum + cell.payments.length, 0)

  return (
    <div className="upcoming-dividends card dash-week-calendar">
      <div className="dash-week-head">
        <div>
          <h3>Upcoming Dividends This Week</h3>
          {rangeLabel && <p>Expected pay dates for {rangeLabel}</p>}
        </div>
        <div className="dash-week-head-meta">
          {paymentCount > 0 && (
            <span className="dash-week-total">Est. Total: {fmt(totalEst)}</span>
          )}
          <NavLink to="/div-calendar" className="dash-week-link">Open Month calendar</NavLink>
        </div>
      </div>
      {loading && paymentCount === 0 ? (
        <p className="dc-month-empty">Loading this week&apos;s payment schedule...</p>
      ) : (
        <>
          <DividendWeekGrid
            cells={cells}
            today={today}
            ariaLabel={`Dividend payments for the week of ${rangeLabel}`}
          />
          {!loading && paymentCount === 0 && (
            <p className="dash-week-empty">No dividend payments scheduled this calendar week.</p>
          )}
        </>
      )}
    </div>
  )
}

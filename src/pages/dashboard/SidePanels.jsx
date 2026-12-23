// The column beside the value chart: Needs attention, This week, Markets.
import { useMemo, useState } from 'react'
import { NavLink } from 'react-router-dom'
import { convertMoneyText } from '../../utils/money'
import { buildWeekCells, calendarPaymentIncome, isoDate } from '../../utils/dividendCalendar'
import { fmt, quotePctColor, signedQuotePct } from './format'

// Top of the Action Center. Clicking an item shows its full detail and a
// button for the next step.
// Action Center items whose details are on this page rather than another one.
const ATTENTION_IN_PAGE = {
  'etf-closure-risk': { target: 'closure', label: 'Show closure details' },
  'nav-erosion-high': { target: 'nav', label: 'Review NAV assessment' },
}

export function AttentionPanel({ items, totalCount, loading, onShowInPage }) {
  const [openId, setOpenId] = useState(null)
  return (
    <div className="card dash-attention">
      <div className="dash-side-head">
        <h3>Needs attention</h3>
        {totalCount > 0 && (
          <NavLink to="/action-center">All {totalCount} →</NavLink>
        )}
      </div>
      {loading ? (
        <p className="dash-side-empty">Checking the Action Center…</p>
      ) : items.length === 0 ? (
        <p className="dash-side-empty">Nothing is flagged right now.</p>
      ) : (
        <ul className="dash-attention-list">
          {items.map(item => {
            const title = convertMoneyText(item.title || '')
            const detail = convertMoneyText(item.detail || '')
            const expanded = openId === item.id
            // A My Rules check whose review page is the Dashboard is the
            // portfolio NAV-erosion rule; its detail is the NAV assessment.
            const inPage = ATTENTION_IN_PAGE[item.id]
              || (item.kind === 'guardrail' && item.route === '/' ? ATTENTION_IN_PAGE['nav-erosion-high'] : null)
            const route = item.route && item.route !== '/' ? item.route : null
            return (
              <li
                key={item.id}
                className={`dash-attention-item is-${item.priority || 'info'}${expanded ? ' is-open' : ''}`}
              >
                <button
                  type="button"
                  className="dash-attention-toggle"
                  aria-expanded={expanded}
                  onClick={() => setOpenId(expanded ? null : item.id)}
                >
                  <span className="dash-attention-dot" aria-hidden="true" />
                  <span className="dash-attention-title">{title}</span>
                  {detail && <span className="dash-attention-detail">{detail}</span>}
                </button>
                {expanded && (inPage || route) && (
                  <div className="dash-attention-actions">
                    {inPage ? (
                      <button type="button" className="btn btn-sm" onClick={() => onShowInPage(inPage.target)}>
                        {inPage.label} ↓
                      </button>
                    ) : (
                      <NavLink className="btn btn-sm" to={route}>
                        {item.cta || 'Open'} →
                      </NavLink>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}

// This week's expected payments at a glance; the day-by-day grid is in the
// Income section below.
export function WeekGlance({ payments, today, loading }) {
  const rows = useMemo(() => buildWeekCells(today || isoDate(new Date()), payments)
    .flatMap(cell => cell.payments.map(ev => ({
      date: cell.date,
      ticker: ev.ticker || '?',
      amount: calendarPaymentIncome(ev),
    }))), [today, payments])
  const total = rows.reduce((sum, row) => sum + row.amount, 0)
  const largest = [...rows].sort((a, b) => b.amount - a.amount).slice(0, 3)
  return (
    <div className="card dash-week-glance">
      <div className="dash-side-head">
        <h3>This week</h3>
        <NavLink to="/div-calendar">Calendar →</NavLink>
      </div>
      {loading && rows.length === 0 ? (
        <p className="dash-side-empty">Loading this week&apos;s payments…</p>
      ) : rows.length === 0 ? (
        <p className="dash-side-empty">No dividend payments expected this week.</p>
      ) : (
        <>
          <div className="dash-week-glance-total">
            {fmt(total)}
            <span>expected from {rows.length} payment{rows.length === 1 ? '' : 's'}</span>
          </div>
          <ul className="dash-week-glance-list" aria-label="Largest payments this week">
            {largest.map((row, index) => (
              <li key={`${row.ticker}-${index}`}>
                <span className="day">{row.date.toLocaleDateString(undefined, { weekday: 'short' })}</span>
                <strong>{row.ticker}</strong>
                <span className="amt">{fmt(row.amount)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}

export function MarketGlance({ sp500 }) {
  const price = sp500?.price != null && Number.isFinite(Number(sp500.price))
    ? Number(sp500.price).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })
    : null
  return (
    <div className="card dash-market-glance">
      <div className="dash-side-head">
        <h3>Markets</h3>
      </div>
      {price && (
        <p className="dash-market-quote" title="S&P 500 index level. Day and YTD are price change only, without dividends.">
          <strong>S&amp;P 500</strong> {price}{' '}
          <span style={{ color: quotePctColor(sp500.day_pct) }}>Day {signedQuotePct(sp500.day_pct)}</span>
          {' · '}
          <span style={{ color: quotePctColor(sp500.ytd_pct) }}>YTD {signedQuotePct(sp500.ytd_pct)}</span>
        </p>
      )}
      <div className="dash-market-links">
        <NavLink to="/market-snapshot" className="btn" title="Today's indexes, overseas markets, VIX, yields, dollar, credit, metals, oil, gas, Bitcoin and sectors at a glance">
          Market Snapshot
        </NavLink>
        <NavLink to="/financial-news" className="btn" title="Live headlines from major newswires, the Fed and the SEC, with stories about your holdings and watchlist flagged">
          News
        </NavLink>
        <NavLink to="/macro-dashboard?tab=consensus" className="btn" title="Risk-on, neutral, and risk-off votes from six market readings, combined into one consensus">
          Risk Consensus
        </NavLink>
        <NavLink to="/options-positioning" className="btn" title="Options Positioning for SPY, QQQ, IWM and DIA: gamma and open-interest walls, how many days each is good for, and the market outlook">
          Index Options Walls
        </NavLink>
      </div>
    </div>
  )
}

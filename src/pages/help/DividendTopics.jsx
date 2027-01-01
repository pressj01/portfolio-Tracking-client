import DividendReliabilityGuide from '../../components/DividendReliabilityGuide'
import { HelpScreenshot } from './shared'


export function DividendsHelp() {
  return (
    <div>
      <h2>Dividend Analysis</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Dividend Analysis page gives you a comprehensive view of your portfolio's income generation.
        It shows how much dividend income you're earning, projects future income, tracks which holdings
        have "paid for themselves" through dividends, and breaks down your portfolio by investment type.
        Use this page to understand your income stream and identify your strongest dividend performers.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/dividends/Screenshot 2026-05-09 095253.jpg" alt="Dividend Analysis page" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      {/* ── Filters ────────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Category Filter</h3>
      <p style={{ marginBottom: '1rem' }}>
        A category dropdown at the top lets you filter the analysis to specific categories (same behavior
        as the Growth page). Select one or more categories to see dividend metrics for just those groups,
        or leave it on "All Holdings" for the full portfolio view. Changing the filter refreshes all
        charts, metrics, and the data table.
      </p>

      {/* ── Metrics Strip ──────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Metrics Strip</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A row of summary cards across the top provides key income metrics at a glance:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Portfolio Grade</strong> — A letter grade (A+ through F) with a numeric score,
          assessing overall dividend quality. Factors in yield, consistency, and risk-adjusted returns.
        </li>
        <li>
          <strong>Sharpe Ratio</strong> — Risk-adjusted return metric (same as on the Growth page).
        </li>
        <li>
          <strong>Sortino Ratio</strong> — Downside-risk-adjusted return metric.
        </li>
        <li>
          <strong>Total Divs YTD</strong> — Total dividend income received so far this year.
        </li>
        <li>
          <strong>Total Divs Received</strong> — Lifetime total of all dividends received across all holdings.
        </li>
        <li>
          <strong>Est. Monthly Income</strong> — Projected monthly dividend income based on current holdings
          and their dividend rates.
        </li>
        <li>
          <strong>Actual Income</strong> — The actual dividend income received in the current month,
          labeled with the month name (e.g., "Actual Income (Mar)").
        </li>
        <li>
          <strong>Est. Annual Income</strong> — yearly income at the trailing-year rate (the past year of regular distributions per share, or the recent rate after a large payout change). The Dashboard, Cash Flow and the other planning screens use the Dividend Calendar&apos;s next twelve months instead.
        </li>
      </ul>

      {/* ── Dividend Safety ────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Dividend Safety Score</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The app works out each holding&apos;s 0–100 safety score itself, from Yahoo Finance data, and picks the
        measures by the kind of holding shown in the <strong>Type</strong> column. A stock is scored on its payout ratio,
        how well its earnings cover the dividend, its dividend streak and its debt to equity. Funds, option-income
        funds and BDCs have measures of their own.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        A <strong>Preferred</strong> share, such as BAC-PRO or JPM-PRL, is scored on the company that issued it,
        because its dividend ranks ahead of that company&apos;s common dividend: the common payout ratio, how many times
        the company&apos;s earnings cover its common dividend, and the common dividend streak. The preferred&apos;s own
        payment record counts too. Debt to equity is left out, because for a bank it measures deposits, not strain.
        If the company pays no common dividend, its profits and the preferred&apos;s record decide the score. The
        score does not cover call risk, or whether missed payments are owed later (cumulative) or not.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        A <strong>Bond-like</strong> fund is held in place of bonds: CSHI (Treasury bills with a far out-of-the-money
        S&amp;P 500 put spread) and autocallable note funds such as CAIE, recognized by &quot;autocallable&quot; in the
        name. Their income is a T-bill yield or a note&apos;s fixed coupon, so the score rests on the record of regular
        payments, not on earnings or on NAV against stocks. An autocallable&apos;s coupons stop if the index closes below
        the notes&apos; barrier, which the score notes but cannot predict.
      </p>

      {/* ── Charts ─────────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Charts</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Six interactive Plotly charts are displayed in a responsive grid:
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Annual Income</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A bar chart showing total dividend income received per year. Use this to see whether your
        income is growing year-over-year as you add positions and benefit from dividend increases.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Projected Monthly Income</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows expected dividend income for each month going forward, based on each holding's dividend
        amount, frequency, and pay schedule. Helps you anticipate cash flow and plan reinvestments.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Monthly Received</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A bar chart of actual dividends received by month (historical). Compare this against the
        projected chart to see if your actual income matches expectations.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Total Dividends by Ticker</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A bar chart ranking each holding by total lifetime dividends received. Your biggest income
        generators appear at the top. Useful for understanding which positions contribute most to
        your income stream.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Paid For Itself (%)</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Shows what percentage of each holding's original cost has been recovered through dividends.
        A holding at 100% has returned its entire purchase price in dividends alone — anything above
        that is pure profit from income. This is a powerful metric for long-term dividend investors.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>By Type</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        A distribution chart breaking down your portfolio by investment type (e.g., ETF, stock, REIT, CEF).
        Helps you understand the composition of your income sources.
      </p>

      {/* ── Data Table ─────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>Data Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the charts is a sortable data table with one row per holding and a totals row at the bottom.
        Click any column header to sort — click again to reverse the direction. Sort arrows indicate
        the active column and direction. Drag a header to move that column anywhere in the table,
        or use the Columns picker to hide columns and change their order. The layout is saved on
        this computer. Ticker always stays visible. Footer totals stay under the columns they belong to.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Columns</h4>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Ticker</strong> — The stock/ETF symbol.</li>
        <li><strong>Description</strong> — The holding's name.</li>
        <li><strong>Category</strong> — The assigned category.</li>
        <li><strong>YTD Divs</strong> — Year-to-date dividends received for this holding.</li>
        <li><strong>Total Divs</strong> — Lifetime total dividends received (shown in bold).</li>
        <li><strong>Paid For Itself</strong> — Percentage of cost recovered through dividends.
          Colored <span style={{ color: 'var(--pos)' }}>green</span> at 100%+ and <span style={{ color: 'var(--p-ffd700)' }}>gold</span> at 50%+.</li>
        <li><strong>Div Paid</strong> — Estimated cash amount of one dividend payment for your current share count.</li>
        <li><strong>Est. Annual</strong> — Estimated annual dividend income from this holding.</li>
        <li><strong>Est. Monthly</strong> — Estimated monthly dividend income.</li>
        <li><strong>Yield on Cost</strong> — Annual dividend yield based on your purchase price (what you're earning on your original investment).</li>
        <li><strong>Current Yield</strong> — Annual dividend yield based on today's market price.</li>
        <li><strong>Gain / Loss</strong> — Unrealized capital gain or loss. Colored
          <span style={{ color: 'var(--pos)' }}> green</span> if positive,
          <span style={{ color: 'var(--neg)' }}> red</span> if negative.</li>
      </ul>

      <h4 style={{ marginBottom: '0.4rem' }}>Row Highlighting</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        Holdings that have reached 100% "Paid For Itself" are highlighted with a subtle green background
        tint, making them easy to spot in the table.
      </p>

      <h4 style={{ marginBottom: '0.4rem' }}>Footer Totals</h4>
      <p style={{ marginBottom: '1rem' }}>
        The last row shows portfolio-wide totals for all numeric columns — total YTD dividends,
        total lifetime dividends, total estimated annual and monthly income, and total gain/loss.
      </p>

      {/* ── How to Use ─────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Check the metrics strip</strong> for a quick snapshot — your estimated monthly and
          annual income, plus how much you've earned year-to-date.
        </li>
        <li>
          <strong>Review the Annual Income chart</strong> to confirm your dividend income is growing
          over time.
        </li>
        <li>
          <strong>Use the Projected Monthly chart</strong> to plan — some months may have higher
          payouts than others depending on your holdings' pay schedules.
        </li>
        <li>
          <strong>Sort the table by "Paid For Itself"</strong> to find your most successful long-term
          holdings — those that have returned their cost in dividends.
        </li>
        <li>
          <strong>Sort by "Yield on Cost"</strong> to find your best income-per-dollar investments.
          A high YOC means the holding is generating strong income relative to what you paid.
        </li>
        <li>
          <strong>Use category filters</strong> to compare income generation across different parts
          of your portfolio.
        </li>
      </ol>
    </div>
  )
}

export function DivCalendarHelp() {
  return (
    <div>
      <h2>Dividend Calendar</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Dividend Calendar has three views. <strong>Month</strong>, the default view, places expected
        pay dates on a Monday–Sunday calendar; the <strong>Week</strong> column at the end of each row
        totals that week&apos;s payments within the month, so the weeks add up to the month total.
        <strong> Agenda</strong> groups the same payments by the
        date cash is expected to arrive and shows ex-dividend dates as supporting information.
        The Dashboard reuses the Month layout for the current week.
        <strong>Optimization</strong> projects those payments across the next 12 months so you can
        see whether income is evenly distributed or concentrated in certain months. Use this page
        for dividend timing and income-smoothing research; it does not recommend a trade.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        US bank holidays (the Federal Reserve schedule) are highlighted on the Month and Dashboard
        week calendars. Banks and the payment system are closed on those days, so a distribution
        payable then is paid on the next business day, and your broker records it on that date.
        The stock market can be open on a bank holiday: Columbus Day and Veterans Day close the
        banks but not the NYSE, which is why a fund that normally pays on Monday can show its
        payment on Tuesday that week.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/div-calendar/Screenshot 2026-05-09 100041.jpg" alt="Dividend Calendar" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      {/* ── What the Page Shows ─────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Agenda View</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Agenda tab shows a chronological payment schedule, including money-market
        funds such as FZDXX that have no issuer ex-dividend date, and holdings whose frequency you
        set by hand (for example a semi-annual fund pinned to March and September) when Yahoo has
        no dates yet. Money-market funds use the last business day of the month; a pinned
        semi-annual schedule uses the last business day of March and September. Payments are grouped
        by expected pay date so the primary date always means when cash is scheduled to arrive. Each row contains:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Pay-date group</strong> — The full expected payment date, number of payments, and
          combined portfolio income scheduled for that date.
        </li>
        <li>
          <strong>Ticker &amp; Description</strong> — The symbol and name of the paying holding.
        </li>
        <li>
          <strong>Ex-dividend date</strong> — The eligibility date shown as secondary information.
          To receive the dividend, you must own shares before this date.
        </li>
        <li>
          <strong>Portfolio income</strong> — The estimated cash payment based on the selected account's
          share quantity, followed by the amount per share and payment frequency when available.
        </li>
        <li>
          <strong>Date status</strong> — A Confirmed or Estimated badge for future payments; recent
          dates can show paid-this-week or paid-this-month status.
        </li>
      </ul>

      {/* ── Paid Status ─────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Paid Status Indicators</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Agenda rows identify recent payment dates:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Paid this week</strong> — The pay date fell within the current calendar week
          (Monday through today). A green <span style={{ color: 'var(--pos-bright)' }}>✓ paid this week</span> badge appears.
        </li>
        <li>
          <strong>Paid this month</strong> — The pay date was earlier in the current month but
          before this week. The badge shows "paid this month".
        </li>
        <li>
          <strong>Confirmed / Estimated</strong> — Future dates show whether the source has confirmed
          the date or the app inferred it from the current schedule.
        </li>
      </ul>

      {/* ── Filters ─────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Filters</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Three filter buttons appear above the agenda. Click one to narrow the payment dates:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>All Dates</strong> — Shows every scheduled payment, including past and future dates.
        </li>
        <li>
          <strong>Upcoming</strong> — Shows only payments dated today or later. This is the default
          Agenda filter and gives you a clean forward-looking view.
        </li>
        <li>
          <strong>Next 30 Days</strong> — Shows only holdings with a pay date within the next
          30 days. Useful for short-term income planning.
        </li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        A count next to the filter buttons shows how many payments match the current filter
        (e.g., "12 payments"). If no events match the active filter, a "No payments match this date filter"
        message is shown.
      </p>

      {/* ── Estimated vs Confirmed ──────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Estimated vs. Confirmed Pay Dates</h3>
      <p style={{ marginBottom: '1rem' }}>
        A note in the filter bar explains the status convention:
        <em> "~ estimated date | ✓ confirmed date"</em>.
        Estimated pay dates are calculated by the app based on the holding's typical payment schedule.
        Confirmed dates come directly from the data source (Yahoo Finance or your import).
        Always check your broker for the official payment date on high-value holdings.
      </p>

      {/* ── How to Use ──────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Open Agenda</strong> to see the forward dividend schedule grouped by the date cash
          should arrive. Upcoming is selected automatically.
        </li>
        <li>
          <strong>Use "Next 30 Days"</strong> when you want to plan short-term cash flow or know
          exactly what income to expect this month.
        </li>
        <li>
          <strong>Check the date status</strong> for each payment. Treat dates marked with ~ Estimated
          as approximate until the source confirms them.
        </li>
        <li>
          <strong>Watch for the ex-dividend date</strong> if you're considering adding to a position —
          buying before the ex-div date captures the upcoming dividend; buying on or after it means
          waiting until the next cycle.
        </li>
        <li>
          <strong>Switch to "All Dates"</strong> to review past payments and confirm which holdings paid
          this week or this month using the green badge indicators.
        </li>
        <li>
          <strong>Open "Optimization"</strong> to see whether the next 12 months are smooth or uneven.
          Start with the Shortfall Months table, then use Schedule-Fit Candidates only as a research
          list for pay-date timing.
        </li>
        <li>
          <strong>If no events appear</strong>, ensure your holdings have ex-dividend dates populated.
          Run "Refresh Prices &amp; Divs" on the Holdings page or re-import your data to pull the
          latest dates from Yahoo Finance.
        </li>
      </ol>
    </div>
  )
}

export function EarningsCalendarHelp() {
  return (
    <div>
      <h2>Earnings Calendar</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Earnings Calendar surfaces upcoming and recent quarterly earnings dates for the
        individual stocks you hold. Earnings surprises &mdash; especially misses on EPS &mdash; are one
        of the strongest near-term threats to dividend safety, so keeping an eye on this schedule
        complements the Dividend Calendar.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/earnings-calendar/Screenshot 2026-05-09 100408.jpg" alt="Earnings Calendar" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>What the Page Shows</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each holding with an earnings date appears as a card. Cards are sorted chronologically from
        earlier to later dates, left to right. Each card contains:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Date column</strong> &mdash; The day, month, and weekday of the next (or most recent)
          earnings announcement.
        </li>
        <li>
          <strong>Days-until label</strong> &mdash; Upcoming cards show "today", "tomorrow", or
          "in N days" so you can spot what's imminent at a glance.
        </li>
        <li>
          <strong>EPS Est</strong> &mdash; Wall Street's consensus EPS estimate for the upcoming report.
        </li>
        <li>
          <strong>Last Actual / Last Est</strong> &mdash; The reported EPS from the most recent quarter
          and the consensus estimate it was measured against.
        </li>
        <li>
          <strong>Surprise %</strong> &mdash; How far the reported EPS came in above (▲ green) or below
          (▼ red) the prior estimate. A pattern of misses is a yellow flag for dividend coverage.
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Filters</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Upcoming</strong> (default) &mdash; Future earnings only.</li>
        <li><strong>Next 30 Days</strong> &mdash; Reports landing in the next month.</li>
        <li><strong>Past 30 Days</strong> &mdash; Recent reports, useful for reviewing surprises.</li>
        <li><strong>All</strong> &mdash; Everything on file for your holdings.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Data Sources</h3>
      <p style={{ marginBottom: '1rem' }}>
        The app layers several sources to maximize coverage. For each ticker it starts with Yahoo
        Finance (via yfinance), then fills any missing fields from three Nasdaq endpoints in turn:
        the quote/info feed for the next announcement date, the quote/eps feed for the upcoming
        consensus estimate, and the company earnings-surprise feed for the last quarter's actual,
        estimate, and surprise %. Each source is cached per-ticker for several hours, so first
        load may be slow but repeat visits are fast. ETFs and funds typically don't report
        earnings, so they are silently omitted from the calendar &mdash; an empty page usually
        means the active portfolio holds no individual stocks.
      </p>
      <p style={{ marginBottom: '1rem', color: 'var(--text-dim-2)', fontSize: '0.85rem' }}>
        Note: Zacks's per-symbol earnings pages are gated by Imperva bot detection, so they can't
        be scraped from the backend. If Zacks ever publishes an open feed, it would be a natural
        addition here.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>Start in <strong>Upcoming</strong> to see what earnings dates are on the horizon.</li>
        <li>Switch to <strong>Past 30 Days</strong> after a busy week to scan for misses on income holdings.</li>
        <li>If a holding shows a string of misses, cross-check the Dividend Calendar and Technical Readings.</li>
      </ol>
    </div>
  )
}

export function DivCompareHelp() {
  return (
    <div>
      <h2>Dividend Compare — Forward vs TTM</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Dividend Compare page lets you analyze and compare dividend metrics across your portfolio
        holdings and any external tickers you want to research. It shows two key dividend figures
        side by side: <strong>Forward</strong> (projected future dividends) and <strong>TTM</strong>
        (Trailing 12-Month — what was actually paid over the past year). This distinction is important
        because a company may have recently changed its dividend rate, making the forward figure more
        relevant for income planning while the TTM reflects historical reality.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/div-compare/Screenshot 2026-05-09 100606.jpg" alt="Dividend Compare" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      {/* ── Forward vs TTM ─────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Forward vs. TTM — What's the Difference?</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li>
          <strong>Forward Annual Dividend (Fwd Ann. Div/Sh)</strong> — The projected annual dividend
          per share based on the most recent declared dividend, annualized. This is what you expect
          to receive going forward if the current rate holds. Shown in <span style={{ color: 'var(--pos)' }}>green</span>.
        </li>
        <li>
          <strong>Forward Annual Yield (Fwd Ann. Yield)</strong> — Forward dividend divided by the
          current price. This is the yield you're buying at today's price.
        </li>
        <li>
          <strong>Forward Annual Income (Fwd Ann. Income)</strong> — For your holdings only: Forward
          dividend × shares held. Your projected annual income from this position.
        </li>
        <li>
          <strong>TTM Dividend/Share (TTM Div/Sh)</strong> — The sum of all dividends actually paid
          per share over the trailing 12 months. This is historical fact, not projection.
          Shown in <span style={{ color: 'var(--accent-bright)' }}>blue</span>.
        </li>
        <li>
          <strong>TTM Annual Yield (TTM Ann. Yield)</strong> — TTM dividend divided by current price.
        </li>
        <li>
          <strong>TTM Annual Income (TTM Ann. Income)</strong> — For your holdings only: TTM dividend
          × shares held. What you actually received over the past year.
        </li>
      </ul>
      <p style={{ marginBottom: '1rem' }}>
        If Forward yield is significantly higher than TTM, the company recently raised its dividend.
        If Forward is lower, it may have cut. A large gap between the two is worth investigating.
      </p>

      {/* ── Portfolio Holdings Table ────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Portfolio Holdings Table</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The top table shows all holdings in your currently selected portfolio. It includes a
        <strong> Qty</strong> column (shares held) and the income columns (Fwd Ann. Income, TTM Ann. Income)
        since those are position-specific. A <strong>Totals row</strong> at the bottom sums the
        forward and TTM income across all holdings.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        <strong>Sorting:</strong> Click any column header to sort ascending or descending.
        An arrow indicator shows the active sort column and direction. Clicking the same column again
        reverses the direction.
      </p>

      {/* ── Ticker Lookup ───────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Look Up Tickers</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the holdings table is a lookup tool that lets you research any ticker — whether you own
        it or not. This is useful for comparing your holdings against similar ETFs or stocks you're
        considering buying.
      </p>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Type one or more ticker symbols</strong> in the text box, separated by commas or
          spaces (e.g., <em>SCHD, VIG, JEPI</em>).
        </li>
        <li>
          <strong>Press Enter or click "Look Up"</strong>. The app fetches live dividend data from
          Yahoo Finance for each ticker.
        </li>
        <li>
          The <strong>Lookup Results table</strong> appears below showing the same columns as the
          holdings table, but without Qty or income columns (since you don't hold these positions).
        </li>
        <li>
          You can <strong>add more tickers</strong> to the results without clearing existing ones —
          results accumulate until you click "Clear".
        </li>
        <li>
          Click <strong>"Clear"</strong> to wipe the lookup results and start fresh.
        </li>
      </ol>

      {/* ── How to Use ──────────────────────────────────────────── */}
      <h3 style={{ color: 'var(--accent)', marginTop: '2rem', marginBottom: '0.5rem' }}>How to Use</h3>
      <ol style={{ paddingLeft: '1.5rem', lineHeight: '2' }}>
        <li>
          <strong>Sort by Fwd Ann. Yield</strong> to rank your holdings by their projected income
          yield — quickly see which positions are your highest income generators.
        </li>
        <li>
          <strong>Compare Fwd vs TTM columns</strong> to spot dividend changes. A holding where
          Forward is much higher than TTM recently raised its dividend — a positive sign.
          One where Forward is lower may have cut.
        </li>
        <li>
          <strong>Look up comparison tickers</strong> before adding a new position. Type in
          alternative ETFs (e.g., SCHD vs DGRO vs VIG) to compare their dividend yields and
          decide which offers better income at today's price.
        </li>
        <li>
          <strong>Check TTM Income totals</strong> to verify your actual received income matches
          your records.
        </li>
      </ol>
    </div>
  )
}

export function DistributionsHelp() {
  const h3 = { color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }
  const ul = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }
  const shot = (file, alt, caption) => (
    <div style={{ marginTop: '0.75rem', marginBottom: '1.25rem' }}>
      <img src={`./help-screenshots/distributions/${file}`} alt={alt} style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      <p style={{ fontSize: '0.9rem', color: 'var(--text-dim-2)', marginTop: '0.5rem' }}>{caption}</p>
    </div>
  )
  return (
    <div>
      <h2>Distributions</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Distributions page (Portfolio → Distributions) keeps the payment records: what your holdings paid, how their payouts have changed, and
        whether that income covers your spending. Its seven tabs are <strong>Monthly Income</strong>, <strong>Distribution Analyzer</strong>,
        <strong> Distribution Changes</strong>, <strong>Income Change Analyzer</strong>, <strong>Portfolio Income</strong>,
        <strong> Income Floor</strong> and <strong>DRIP Ledger</strong>. Tabs use the portfolio selected in the navbar.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Whether that income is safe is on <strong>Income health</strong> (Portfolio → Income health), one page whose tabs each answer one
        question: <strong>Income Quality</strong>, <strong>Sustainability Timeline</strong>, <strong>Income at Risk</strong>,
        <strong> Income Concentration</strong>, <strong>Distribution Health</strong>, <strong>Dividend Reliability</strong> and
        <strong> Forecast Accuracy</strong>. These used to be tabs of Distributions (and Diversification, for Income Concentration);
        old links open the matching Income health tab. They are described below under their own headings.
        Most Distributions tabs, and Distribution Health and Dividend Reliability, can also test a Portfolio Builder model.
        On both pages <strong>Refresh data</strong> at
        the top right reloads the page&apos;s data.
      </p>

      <h3 style={h3}>Choosing which holdings count</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A bar at the top of <strong>Monthly Income</strong>, <strong>Distribution Analyzer</strong>, <strong>Portfolio Income</strong> and
        <strong> Income Floor</strong> sets which holdings those four tabs count. Distribution Changes, Income Change Analyzer, the DRIP Ledger and the Income health tabs don&apos;t have it
        and aren&apos;t affected by it.
      </p>
      <ul style={ul}>
        <li><strong>Include / exclude holdings</strong> opens a grid with a checkbox for every income ticker. Untick a ticker to leave its
          distributions out of the four tabs: their tables, charts, cards and totals, including the yearly, lifetime and past-30-day figures.
          <strong> Find ticker</strong> narrows the grid; <strong>Exclude all</strong> and <strong>Include all</strong> act on every ticker shown.
          Choose <strong>Done</strong> to close the grid.</li>
        <li>Tickers you have switched off are listed on the bar, struck through. Click one to bring it back, or choose <strong>Include all</strong>.</li>
        <li>Funds you add with <strong>Compare other funds</strong> on the Analyzer are always shown, even if you switched them off as holdings.</li>
        <li>Your choices are saved separately for each portfolio and each Portfolio Builder model.</li>
      </ul>
      {shot('distributions-exclusions.png', 'The include and exclude bar with the ticker grid open: CHPY and GPTY are unticked and listed on the bar as struck-through chips, and the year-to-date card below has dropped to match', 'Include / exclude holdings: CHPY and GPTY are switched off, so Monthly Income’s totals leave them out.')}
      <ul style={ul}>
        <li><strong>Include holdings I no longer own</strong>, at the right of the bar, is off by default. While it is off, holdings that no
          account in the selected portfolio holds any more are left out of the four tabs: their payments, their share of the yearly and
          lifetime income, and their realized gains. A note names the ones that paid in the selected year.</li>
        <li>Tick it to count them again. They then appear in the grid marked <em>sold</em>, so you can still switch them off one at a time.</li>
        <li>The choice is remembered and shared with the DRIP Ledger&apos;s <strong>Show holdings I no longer own</strong>. A Portfolio Builder
          model has no sold holdings, so the box isn&apos;t shown while you test one.</li>
      </ul>
      {shot('distributions-sold.png', 'The ticker grid with Include holdings I no longer own ticked: sold holdings such as ABBV, AIPI and ULTY are listed with a sold tag beside the holdings still owned', 'With Include holdings I no longer own ticked, sold holdings are counted again and marked sold in the grid.')}

      <h3 style={h3}>Monthly Income</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        What your holdings paid in each month of the selected year, by payment date, from your payment records.
      </p>
      <ul style={ul}>
        <li><strong>Year</strong> picks the calendar year. <strong>Filter holdings</strong> narrows the table to a ticker or fund name.</li>
        <li><strong>Include payments not yet imported</strong> adds estimated payments whose pay date has passed but that no import has confirmed yet, usually because the account has not been imported since. Cells that include one are marked <em>est</em>, and they show as orange <em>Not yet imported</em> bars on the chart. The next transactions import for that account replaces them with the broker&apos;s figures.</li>
        <li><strong>Cards</strong> — the year&apos;s total (YTD while the year is in progress), the average and best completed month, and the current month so far.</li>
        <li><strong>Monthly distributions</strong> — a bar for each month&apos;s confirmed payments (green), plus payments not yet imported (orange) when that box is ticked, with a line for the monthly total.</li>
        <li><strong>Income by holding</strong> — one row per holding with each month&apos;s payments and the year&apos;s total. Click a column heading to sort. The current month is marked with *.</li>
        <li>Holdings you no longer own, and tickers you switched off, are left out of the cards, chart and table; see <em>Choosing which holdings count</em> above.</li>
      </ul>
      {shot('distributions-monthly.png', 'Monthly Income tab with the include and exclude bar, a note naming the sold holdings left out, the year, filter and Include payments not yet imported controls, the year-to-date, average month, best month and current month cards, the Monthly distributions bar chart, and the Income by holding table', 'Monthly Income: payments by month for the selected year, with a row per holding below the chart. Holdings no longer owned are left out by default.')}

      <h3 style={h3}>Distribution Analyzer</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        How each fund&apos;s payout yield has ranged over its history, so you can see whether today&apos;s yield is high or low for that fund.
        Annualized payout yield = cash per share ÷ the closing price before the ex-date × payments per year.
      </p>
      <ul style={ul}>
        <li><strong>Compare other funds</strong> — type tickers you don&apos;t own (for example SPYI, QQQI) and choose <strong>Add</strong>. They appear in the chart and table with a <em>compare</em> tag; click a chip to remove one.</li>
        <li><strong>Filter</strong> narrows the table to a ticker. <strong>Include non-income holdings</strong> adds holdings that pay little or nothing. <strong>Reload market data</strong> fetches the price and payout history again.</li>
        <li><strong>Annualized payout yield range</strong> — for each fund, a line from its lowest to its highest yield, with its historical average (blue) and latest yield (orange). Up to 30 funds with the highest average yield are shown, plus any you added.</li>
        <li><strong>All fund distributions</strong> — Frequency; Low, Average, Median, High and Latest yield; Trailing 12M yield; the average yield when the price fell and when it rose before a payout, and the difference between them; Price change; Payout trend (the latest three payments against the three before); the latest payout and ex-date; how many payouts could be priced; and the data source. Scroll the table sideways for every column.</li>
        <li>Click a fund&apos;s ticker to chart its payout yield over time, one point per payment. Special distributions (a payout over twice the usual, or an extra one) are shown as their own points and left out of the yield range.</li>
        <li>Tickers you switched off on the include / exclude bar are left out of the chart and table, unless you also added them to compare.</li>
      </ul>
      {shot('distributions-analyzer.png', 'Distribution Analyzer tab with the include and exclude bar, the Compare other funds box, the Annualized payout yield range chart showing each fund’s range with average and latest yield, and the All fund distributions table', 'Distribution Analyzer: each fund’s historical payout yield range, with the latest yield marked in orange.')}

      <h3 style={h3}>Distribution Changes</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Which funds raised or cut their payout over a period, what that did to your income, and how closely payouts have followed price.
      </p>
      <ul style={ul}>
        <li><strong>Period</strong> — 30 days, 90 days, 6 months, year to date, 1 year, 3 years, or a custom range. <strong>Show</strong> all funds, or only those raised, cut or unchanged.</li>
        <li><strong>Based on</strong> — judge each fund by its <em>latest change</em> or by its <em>net change over the period</em>. A fund cut 40% over the period and then raised 5% last week is raised on its latest change and cut on net. The filter, counts and red or green row markers all follow this choice.</li>
        <li><strong>Ignore changes under</strong> treats small moves as unchanged (1% by default), since variable payers move a little almost every month.</li>
        <li><strong>By fund</strong> lists one row per fund; <strong>Every change</strong> lists each raise and cut on its own, newest first. <strong>Compare other funds</strong> adds tickers you don&apos;t own, as on the Distribution Analyzer.</li>
        <li><strong>Cards</strong> — how many funds were raised, cut and unchanged; the <em>Annual income impact</em> of the period&apos;s changes on your current shares; and <em>Payout vs price</em>: type a price move (5% by default) to see how much your distribution income has historically come down when prices fell that much, and gone up when they rose. It is measured from the last 2 years of each fund&apos;s payout changes, weighted by your income from each fund. These are historical patterns, not forecasts.</li>
        <li><strong>The table</strong> — the current payout and ex-date, distribution rate (payout × payments per year) and current distribution %, the latest change with the payout before it, the net change over the period, the change over one year, the number of raises and cuts, and the income impact per year.</li>
        <li>Each regular payout is compared with the regular payout before it; special distributions are left out, and a fund that changed how often it pays is compared at its annual rate. Tickers are links: in <em>By fund</em>, clicking one charts its payouts against its daily closing price under the row; in <em>Every change</em>, it switches the chart below the table to that fund. Below the table, a chart also shows your annual distribution income at the payouts in effect on each date. Your choices on this tab are remembered.</li>
      </ul>
      {shot('distributions-changes.png', 'Distribution Changes tab with the period, show, based on and threshold controls, the Raised, Cut, Unchanged, Annual income impact and Payout vs price cards, and the Distribution changes by fund table', 'Distribution Changes: raises and cuts over the last 90 days, their effect on annual income, and a row per fund.')}

      <h3 style={h3}>Income Change Analyzer</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Choose two dates to see why estimated monthly income changed. Each estimate uses the shares held at the end of that day
        multiplied by the latest regular payout per share and payments per year, divided by 12. For cash received, see Monthly Income.
      </p>
      <ul style={ul}>
        <li>Select a waterfall row to see which tickers contributed. Select a ticker to check the dates, shares, rates and amounts. The table subtotal follows the filter. The chart always shows the full comparison.</li>
        <li>Starting shares, ending shares and net shares show how your position changed. The share counts below purchases, DRIP, sales and adjustments explain that change. Expand a ticker to see total shares immediately before and after each reinvestment or trade. Payout changes alone leave share counts unchanged.</li>
        <li>The replay includes positions sold since the starting date. Each regular payout change applies to the shares held before trading on the ex-date. For example, if a monthly payout rises from $1 to $1.10 on 100 shares and you then buy 10 more, the increase adds $10 per month and the purchase adds $11.</li>
        <li>Reinvestments use recorded DRIP purchases. The app adjusts share counts for splits and shows balance corrections separately. Expand the coverage summary to check estimated opening shares and unavailable holdings.</li>
        <li>Portfolio Builder models hold shares constant, so only payout changes affect their estimated income.</li>
      </ul>
      {shot('distributions-income-changes.png', 'Income Change Analyzer waterfall with DRIP reinvestments selected and ALFA expanded to show its purchases and rate changes', 'In this sample portfolio, reinvestments added $82.80 to estimated monthly income across three holdings. The expanded ticker shows how much each trade contributed.')}

      <h3 style={h3}>Income Quality</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The first Income health tab asks how sound the income is, with each holding weighted by what it pays.
      </p>
      <ul style={ul}>
        <li><strong>Cards</strong> — the income-weighted quality score and its band, annual income and how much of it could be scored, the income in Elevated or High risk holdings, and the income left unscored. The coloured bar below splits the income by band.</li>
        <li><strong>Score</strong> — each holding counts in proportion to its estimated annual income; one-time payouts are left out. It blends three-year Dividend Reliability (45%), Distribution Health (30%: Covered 100, Watch 55, Uncovered 0), the NAV finding (15%: positive 100, warning 50, negative 0) and a DRIP opportunity score saved within the last 90 days (10%). Missing factors hand their weight to the ones available, but a holding needs Reliability or Health to be scored. A one-year over-distribution flag takes off 15 points unless the market explains it.</li>
        <li><strong>Bands</strong> — Strong from 85, Monitor from 70, Elevated risk from 50 and High risk below 50. These are screening rules, not the chance of a cut. <strong>How the score works</strong> on the tab repeats them.</li>
        <li><strong>Historical quality estimate</strong> — month-end scores for the History you choose, using today&apos;s holdings and income weights with the payout and health records of each month. They leave out the NAV, TR/Und and DRIP adjustments.</li>
      </ul>
      {shot('income-quality.png', 'Income Quality tab with the score, annual income, elevated and high risk income and unscored income cards, the band bar and twelve month-end historical estimates', 'Privacy Mode hides the amounts, scores and percentages here.')}

      <h3 style={h3}>Sustainability Timeline</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Month by month, did each fund&apos;s price hold up after its payouts? Each row is a holding with recurring income and each column a month of the History you choose.
        Type in <strong>Find a ticker</strong> to narrow the rows.
      </p>
      <ul style={ul}>
        <li><strong>Held</strong> — the price held up after the payouts. <strong>Watch</strong> — the price declined. <strong>Decline</strong> — a material shortfall against a reference that was rising or flat. <strong>Over</strong> — a decline beyond the payout margin. <strong>Market</strong> — the fund kept pace with a falling reference.</li>
        <li>A lowercase rating comes from the recorded Distribution Health status when price data is missing for that month. A dash means no observation; <em>No payout</em> means the fund paid nothing that month.</li>
        <li>Select a month for its details: the dates, the payout as a share of the opening price, the price change, the cash total return, the reference used, the published NAV change and the current one-year assessment.</li>
      </ul>
      {shot('sustainability-timeline.png', 'Distribution Sustainability Timeline with a History picker, a Find a ticker box and a grid of Held, Watch, Decline, Over and Market ratings by month for each holding', 'Ticker names and month labels are hidden by Privacy Mode.')}

      <h3 style={h3}>Income at Risk</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        How much income would a cut scenario take away, and would what is left still cover your spending? Every holding sits in its Income Quality band, and the scenario cuts each band&apos;s income by a percentage.
      </p>
      <ul style={ul}>
        <li><strong>Scenario</strong> — Mild, Moderate or Severe. Moderate, for example, cuts Strong income by 5%, Monitor by 10%, Elevated risk by 20%, High risk by 30% and Unscored by 10%; Mild and Severe use smaller and larger cuts. Edit any band&apos;s <strong>Cut %</strong> to try your own.</li>
        <li><strong>Monthly spending (USD)</strong> — what the income has to cover. The cards show the annual income at risk, the income after the cuts, the monthly average after the cuts and any monthly shortfall against your spending.</li>
        <li>The table lists each holding with its band, score, annual income, cut, income at risk and income after the cut. Edit a holding&apos;s cut to override its band; clear it to go back to the band&apos;s cut. Switching scenarios resets your edits, and <strong>Reset assumptions</strong> clears them all. Select a ticker for the breakdown of its score.</li>
      </ul>
      {shot('income-at-risk.png', 'Income at Risk tab with the scenario picker, monthly spending box, a cut percentage for each quality band, the income at risk, after cuts, monthly average and monthly shortfall cards, and the holdings table', 'Dollar amounts and percentages are shown; Privacy Mode hides the tickers.')}

      <h3 style={h3}>Forecast Accuracy</h3>
      <p>Compare the original Dividend Calendar forecast and the trailing-year monthly rate with the distributions recorded for the selected accounts.</p>
      {shot('forecast-accuracy.png', 'Income Forecast Accuracy tab with the historical method, lookback and month controls, the accuracy and error range cards, the month table and the selected month broken down by ticker', 'Amounts and accuracy are shown; Privacy Mode hides the tickers.')}
      <ul style={ul}>
        <li>Open the Dashboard or Forecast Accuracy each month to save the first available forecast for next month. If this month has no forecast yet, the app also saves upcoming payments from tomorrow through month-end. Empty forecasts are skipped. The same save also freezes the trailing-year monthly rate (each holding’s annual estimate ÷ 12), so both income methods can be scored against the same receipts.</li>
        <li>Each combination of accounts has its own history. Changing aggregate membership changes the history shown. Models and the holdings filters do not apply.</li>
        <li>Click a month in the table, pick any month and year, or use the arrows to step one month at a time. All twelve months are available for each year from the earliest payment or forecast through the latest forecast or current year.</li>
        <li><strong>Historical method</strong> chooses how months with no saved forecast are estimated. <strong>Schedule &amp; shares</strong> (the default) reads each fund&apos;s payment pattern: a weekly payer is counted on its usual weekday in the target month, a quarterly payer only in the month its payment is due, and a monthly payer once. It uses the median past payment and scales it to the shares held when the month began, from the trades recorded before then. <strong>Simple average</strong> spreads each ticker&apos;s earlier receipts evenly across the lookback, so a quarterly payment shows up as a smaller estimate in every month. Expand a ticker to see the pattern, the payments used and any share adjustment. Saved forecasts are never changed by this setting.</li>
        <li><strong>Historical lookback</strong> sets how many earlier months to average for each ticker when there is no saved forecast. Choose 1 to 12 months. The default is 3. The app remembers the setting for this portfolio on this device. Changes recalculate historical estimates immediately and leave saved forecasts unchanged.</li>
        <li><strong>Compare lookbacks</strong> ranks historical averages by weighted accuracy and shows the average absolute dollar error. Each lookback uses the same latest 12 eligible months, or fewer with limited history. Each test uses only earlier payments, with a full window for every candidate and at least three test months. With Schedule &amp; shares selected, the table also shows the Simple average error for the same months, and the line above it compares the two at your current lookback. Select <strong>Use</strong> on a row to apply it. The all-time score can differ because it includes earlier months and shorter windows.</li>
        <li><strong>None recorded</strong> means the ledger has no receipt for that period. The comparison counts zero received. A quarterly payment averaged across several months can produce an estimate in a month when nothing is due. Check the schedule, any sales and the dates covered by your imports.</li>
        <li><strong>All tickers</strong> compares total forecast income with total payments for the dates shown. The same totals stay at the bottom of the table when grouping by provider or scrolling. Accuracy uses the difference between the two totals. Historical estimates are rounded after adding all tickers, so displayed rows can differ from the total by a few cents.</li>
        <li>The average stops at the first month with no recorded payments or a partial month. The selected period shows how many months were used. Without prior data there is no score. Expand a row to see the inputs. Missing records, trades and quarterly payments can skew this comparison.</li>
        <li>Expand a ticker or provider to compare dates, amounts and trades since the forecast. Receipts include recorded cash and reinvestments, including payments from positions sold since then. A payment that moves into another month counts in the month received.</li>
        <li>After month-end, import activity covering the entire comparison period for each account and select <strong>Refresh data</strong>. Estimates never count as receipts. A gap leaves the difference and accuracy blank.</li>
        <li>A forecast of $8,500 and receipts of $8,420 give a difference of −$80 and accuracy of 99.1%. Accuracy subtracts the absolute percentage error from 100%, down to zero. Full months contribute to the weighted score in proportion to forecast dollars. Partial months are scored separately. “Forecast too high” counts full scored months with a shortfall out of all full scored months with a forecast for that row.</li>
        <li>Calendar and trailing-rate each have an all-time weighted score. Trailing-rate is a typical-month estimate, so it is scored only on full months. The closer-method card counts how many of those months each forecast came nearer to receipts. A month saved before trailing-rate tracking began keeps its calendar score only, unless the month had not yet ended when tracking started.</li>
      </ul>

      <h3 style={h3}>Dividend Reliability Score</h3>
      <p>Open Dividend Reliability to compare how predictable each holding’s regular payouts have been. Choose one, three or five years, filter by ticker or rating, and expand a ticker for the calculation. The lowest scores appear first. This tab includes all positive positions, even tickers excluded from other distribution views.</p>
      <figure style={{ margin: '1rem 0' }}>
        <img src="./help-screenshots/distributions/dividend-reliability.png" alt="Dividend Reliability filters and ratings with a ticker expanded to show its five scoring factors" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <figcaption>Sample holdings. Select a ticker to see the points for each factor and any limit on its score. A dash under Forecast accuracy means the app left that factor out.</figcaption>
      </figure>
      <DividendReliabilityGuide />
      <p>A steady payment can still be poorly covered. Check Distribution Health for coverage and review apparent gaps against issuer announcements.</p>
      <h3 style={h3}>Distribution Health</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        For every option-income fund and closed-end fund you hold: is the distribution being <strong>earned</strong>, or paid out of
        the fund&apos;s capital? A fund that pays out more than its total return has to shrink to do it, which shows up as a falling
        price or NAV. The cards at the top count the funds in each status and add up the yearly income they pay; <strong>Show</strong> narrows
        the table to option-income funds or CEFs.
      </p>
      {shot('distribution-health.png', 'Distribution Health tab with the Uncovered, Watch, Covered and Not enough data cards, the All, Option income and CEFs filter, and the fund table with status, yield, payout change, coverage, CEF details, income and the reasons', 'Privacy Mode hides the tickers, amounts and percentages here.')}
      <ul style={ul}>
        <li><strong>Status</strong> — <em>Covered</em>: total return at least matched the payout. <em>Watch</em>: it covered most but not all of it, the payout was cut lately, or a CEF has negative UNII. <em>Uncovered</em>: it covered less than half, or the payout per share fell 20% or more on the year before. The reasons are listed in the <strong>Why</strong> column.</li>
        <li><strong>Yield</strong> — the last 12 months of distributions over today&apos;s price, and the payment schedule.</li>
        <li><strong>Payout change</strong> — payout per share over the last 12 months against the 12 months before, with the cut record for the last 24 months below it. Funds whose payment changes every time (most weekly option-income ETFs) show <em>Variable</em> instead: for them a lower payment is normal, not a cut.</li>
        <li><strong>Recent coverage</strong> shows total return as a share of distributions over one year, or since the first trading close for newer funds with a payout. The shorter window shows the day count and uses actual returns and payouts over those days; a fund needs at least 90 days of prices before it is judged this way, and shows <em>Not enough data</em> until then. <strong>Long-run coverage</strong> uses annualized figures over 3 years, or 5 for CEFs that report it. A reading of 100% or more means the payout was earned. Hover a cell for the underlying figures.</li>
        <li><strong>CEF details</strong> — discount or premium to NAV, UNII per share (undistributed net investment income; negative means it has paid out more income than it earned), whether the fund runs a managed distribution (a set rate regardless of earnings, where return of capital is common), and the <strong>reported return of capital</strong>: the share of the last 12 months of payouts the fund itself said came from capital in its Section 19(a) notices, read from CEF Connect. Hover it for the full split (net investment income, short- and long-term gains, return of capital). Sort the column by it with the <em>by</em> picker.</li>
        <li><strong>Income</strong> — the holding&apos;s estimated yearly income. Click a column heading to sort, and again to reverse; until you do, the worst statuses and largest incomes come first.</li>
        <li>CEFs use <strong>NAV</strong> from CEF Connect when available, since a CEF&apos;s market price can sit far from NAV. Option-income ETFs and young funds assessed since their first close use <strong>market price</strong> with distributions reinvested.</li>
        <li>&ldquo;From capital&rdquo; under coverage is an <strong>estimate</strong> of the gap between payouts and total return. For a CEF with reported figures it is replaced by the reported return of capital (the estimate stays in the coverage tooltip). Reported figures are the fund&apos;s estimates at the time of each payment: the year-end 1099-DIV can classify them differently, and a payment whose sources aren&apos;t reported yet can show as all income. Option-income ETFs have no reported figures here, so they keep the estimate. A bad year for markets makes almost every fund look uncovered over one year, so weigh the long-run column more, and use <strong>NAV Erosion</strong> for a fund-by-fund comparison against its own benchmark.</li>
        <li>This tab always reads the funds held in the selected portfolio, even while a Portfolio Builder model is chosen, and the include / exclude bar doesn&apos;t apply to it.</li>
        <li><strong>Alerts</strong> — each fund&apos;s status is saved once a day, whether or not you open this tab, and every time you do. When a held fund gets worse (for example from <em>Watch</em> to <em>Uncovered</em>), the <strong>Action Center</strong> shows it for two weeks, with the first reason; a move to Uncovered is Needs Review, a move to Watch is Watch. Improvements aren&apos;t flagged. The first reading of a fund has nothing to compare with, so alerts start from the second day it is saved.</li>
        <li>Which funds appear: CEFs by their listing in CEF Connect; option-income funds by the fund scanners&apos; rules, by a name that says so (for example &ldquo;Options Income&rdquo;, &ldquo;Premium Income&rdquo; or &ldquo;Enhanced Income&rdquo;), or by a covered-call strategy recorded in the NAV reference list.</li>
      </ul>

      <h3 style={h3}>Portfolio Income</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Where your income comes from today, measured against what you paid for each holding.
      </p>
      <ul style={ul}>
        <li><strong>Cards</strong> — original cost basis and current value of your income holdings; <em>Trailing 12M annual income</em> (what the last year&apos;s payouts would pay on today&apos;s shares) and <em>Latest payout run rate</em> (the latest payout annualized), each with the monthly amount and yield on cost; and the income actually received in the past 30 days.</li>
        <li><strong>Income contribution by holding</strong> — the 12 largest contributors, comparing trailing-12-month income with the latest run rate. A green bar shorter than the blue one means the payout has fallen.</li>
        <li><strong>Income positions</strong> — cost, cost weight, shares, average price, current value, value vs cost, 12-month income and yield on cost, the latest payout, run-rate income and yields, and <em>Run rate − 12M</em>. Tick <strong>Group by portfolio category</strong> to group rows with subtotals.</li>
        <li><strong>Recorded portfolio income &amp; realized gains</strong> — lifetime recorded income and realized gains or losses, with a row and bar for each year.</li>
        <li>Tickers you switched off are left out of every figure here, including the past 30 days and the lifetime and yearly totals. Holdings you no longer own are left out of those too, with their realized gains, unless <strong>Include holdings I no longer own</strong> is ticked.</li>
      </ul>
      {shot('distributions-portfolio.png', 'Portfolio Income tab with the include and exclude bar, the cost basis, current value, trailing 12-month income, latest payout run rate and past 30 days cards, the Income contribution by holding chart, and the Income positions table', 'Portfolio Income: trailing and run-rate income on today’s shares, with the largest contributors charted.')}

      <h3 style={h3}>Income Floor</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Whether your distributions cover the monthly spending need in your <strong>Cash Flow &amp; Sustainability</strong> plan.
        The floor comes from the saved plan; change the budget or tax assumptions there.
      </p>
      <ul style={ul}>
        <li><strong>Year</strong> and <strong>From month</strong> set the months compared. <strong>Cash Flow plan</strong> picks the plan.</li>
        <li><strong>Floor calculation</strong> — <em>Normalized monthly need</em> uses the plan&apos;s 12-month average need in today&apos;s dollars; <em>Scheduled monthly need</em> uses each month&apos;s scheduled expenses and other income.</li>
        <li><strong>Portfolio must fund</strong> — <em>Expenses after other income</em> or <em>All expenses</em>. The floor is grossed up for the plan&apos;s portfolio tax rate.</li>
        <li><strong>Include payments not yet imported</strong> (off by default) adds estimated payments whose pay date has passed but that no import has confirmed yet. They are hatched orange on the chart, have their own <em>Not yet imported</em> column in the coverage table, and count toward total coverage but never core coverage.</li>
        <li><strong>Cards</strong> — core coverage and total coverage (income ÷ floor) for the latest completed month, how many completed months were covered, and the current or latest month against the floor.</li>
        <li><strong>Assign core &amp; satellite holdings</strong> — mark which holdings you rely on for the floor (<em>Core</em>) and which are extra (<em>Satellite</em>). Category names containing “Core” or “Satellite” are recognized automatically; your choices are saved for this portfolio.</li>
        <li><strong>Monthly distributions vs. income floor</strong> — each month&apos;s income by group, with the floor as a dashed line. The <strong>Monthly floor coverage</strong> table lists the same figures.</li>
        <li><strong>Income floor stress test</strong> — pick a month and a payer to see the month&apos;s income with a 50% or 100% cut to that payer, or with core holdings only. For a market crash instead, and its effect on both value and income, its note links to <strong>Diversification → Stress Test</strong>.</li>
        <li>Tickers you switched off, and holdings you no longer own (unless included), are left out of the income, the core and satellite lists and the stress test.</li>
      </ul>
      {shot('distributions-floor.png', 'Income Floor tab with the include and exclude bar, the year, plan, floor calculation and funding controls, the My income floor panel, the coverage cards, and the Monthly distributions vs. income floor chart', 'Income Floor: the monthly floor from the Cash Flow plan, coverage of it, and each month’s income against it.')}

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Testing a Portfolio Builder model</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        By default every tab reads the portfolio selected in the navbar. Tick <strong>Test a Portfolio Builder model</strong> under
        the page title and choose a Portfolio Builder model to try it on supported tabs. Forecast Accuracy and Distribution Health always use your actual portfolio. The list holds the models
        saved in every account, grouped under the account each one is saved in, so any model can be tested whichever portfolio is
        selected; the page names the account the chosen model is saved in. A banner names the model while it is being tested;
        untick the box to go back. The box resets when the app restarts; the model you chose is remembered.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>The income is modeled, not received.</strong> A model has no payment records, so each fund&apos;s actual past
          distributions are applied to the shares the model buys at the latest close (its dollars ÷ price, the Builder&apos;s own share
          counts), held unchanged back through history. A fund pays nothing in the years before it started trading; the page lists those funds.</li>
        <li><strong>Payment dates</strong> — market history dates each distribution by its ex-date. When your own payment records show how many
          days after the ex-date a fund pays, the modeled payment moves by that many days, so months line up with your real Monthly Income.
          Otherwise it is dated on the ex-date. A distribution past its ex-date but not yet paid counts as <em>declared, not yet paid</em>.</li>
        <li><strong>Portfolio Income</strong> uses the dollars the model puts in each holding as its cost, and your portfolio&apos;s own
          categories where it has filed the ticker. A model has no realized gains.</li>
        <li><strong>Income Floor</strong> compares the model&apos;s modeled income with your Cash Flow plan&apos;s floor. Core and satellite
          assignments are kept separately for each model.</li>
        <li><strong>DRIP Ledger</strong> always runs as if reinvested: the model starts the range with today&apos;s shares, every modeled
          payment buys shares at that day&apos;s close, and those shares earn the payments after them.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>DRIP Ledger</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        A spreadsheet of what each holding&apos;s distributions bought, month by month. By default it lists every holding
        that actually reinvested in the selected range, using your broker&apos;s records: each payment is matched to the
        <code> [DRIP]</code> reinvestment buy that followed it. Months a holding took cash show as <em>Cash</em>.
        For combined accounts, every account holding a listed ticker contributes its shares and payments, even if it takes cash.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Base shares</strong> — shares held at the start of the month, including shares earlier reinvestments bought. They are counted back from each account&apos;s current share count through its buys and sells, so a position opened before your transaction history still starts from the right number.</li>
        <li><strong>Share price</strong> — the ticker&apos;s closing price at month end (the latest close for the current month), the price Total value and Value of DRIP shares use.</li>
        <li><strong>Distribution</strong> — cash the holding paid that month. <strong>DRIP amount</strong> is the part that bought more shares; <strong>Shares repurchased</strong> and <strong>Reinvest price</strong> are what it bought.</li>
        <li><strong>Other buys/sells</strong> — shares bought or sold that month other than by reinvesting. Ending shares reflect actual trade dates; a reinvestment linked to a payment may post in a different month.</li>
        <li><strong>DRIP shares to date</strong> — shares bought by reinvesting since the start of the range. A sale reduces them in proportion.</li>
        <li><strong>Income from DRIP shares</strong> — the part of the month&apos;s distribution paid on shares bought through reinvestment before its ex-dividend date (using the payment date when the ex-date is unavailable).</li>
        <li><strong>Total value</strong> — ending shares at the month-end closing price: the whole holding, so you can watch it grow as reinvested shares are added.</li>
        <li><strong>Value of DRIP shares</strong> — DRIP shares to date at the month-end closing price.</li>
        <li><strong>Reinvested?</strong> — what happened to the month&apos;s payments: <em>Reinvested</em> (they all bought more shares, from your broker&apos;s reinvestment records), <em>Part reinvested</em> (some bought shares and some were taken as cash, for example one account reinvests and another does not, DRIP was switched during the month, or the broker reinvests only whole shares), <em>Taken as cash</em> (none were reinvested), or <em>Modeled</em> (the &quot;as if reinvested&quot; view). Hover a cell for the dollars and each account&apos;s share.</li>
      </ul>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Show all holdings as if reinvested</strong> — reinvests every payment that was taken as cash at that day&apos;s closing price. Those shares then earn the payments after them, so the effect compounds from the start of the range. Holdings with no payment records are modeled from the fund&apos;s distribution history and your share count. The <em>Modeled extra income</em> card totals what the modeled shares would have paid.</li>
        <li><strong>Is DRIP worth it?</strong> compares reinvesting distributions with taking cash for every holding currently in the account.
          <p>Current Market uses observed closes. Bull, Bear, and Flat preserve daily swings and historical payouts and adjust each holding against its documented exposure proxy, with SPY as the broad-market default. Bull adds the editable annual boost to the benchmark&apos;s observed growth or flat, whichever is higher. Bear keeps a selloff of at least 15% annualized or sets the benchmark trend to −15%. Flat sets the benchmark trend to zero.</p>
          <p>Choose one, three, five, or ten years of history, the ledger range, or custom dates for a specific market period. The annual cash return starts at 4% and can be changed. Use 0% to count the payouts at face value when you would spend them on bills.</p>
          <ul style={{ paddingLeft: '1.25rem' }}>
            <li><em>You now</em> — whether you reinvest it today, from the DRIP boxes on Holdings (on Owner, in how many accounts).</li>
            <li><em>Verdict</em> — <strong>Good DRIP candidate</strong>, <strong>Not a good DRIP candidate</strong>, <strong>Borderline</strong> (within 2% either way), <strong>Not enough history</strong> (under 120 days of prices) or <strong>No distributions</strong> (pays nothing, so nothing to reinvest).</li>
            <li><em>Shares Held</em> — the number of shares you currently own in the selected account or combined accounts.</li>
            <li><em>% of Account</em> — the current holding value as a percentage of the entire selected account or combined accounts, regardless of the selected range or holding filter.</li>
            <li><em>DRIP vs cash</em> shows how much reinvesting gained or lost against the selected cash return over the evaluation window.</li>
            <li><em>Share price change</em> shows the first and last share price used for the evaluation. Modeled results identify the reference benchmark.</li>
            <li><em>Extra payouts from DRIP</em> — how much more the holding was paid in distributions when reinvested than when taken as cash, because the shares DRIP buys earn payouts too. <em>DRIP vs cash</em> already counts these payouts; the hover weighs them against what the reinvested shares are worth now.</li>
            <li><em>What it means</em> compares the verdict with your current setting when one scenario is selected. Check several scenarios to see a separate column for each market.</li>
            <li><em>Your reinvesting in this range</em> — what you reinvested and what those shares are worth now.</li>
          </ul>
          Hover a row or scenario result to see the calculation, including the payout totals, end values, and annualized share-price change.</li>
        <li><strong>Range</strong> — the last 12 months, a calendar year, or all history since your first reinvestment or payment record. Running totals start at the beginning of the range.</li>
        <li><strong>Group by</strong> — holding (each fund&apos;s months in order, with a subtotal), month (every holding paid that month), or no grouping. Click a column heading to sort.</li>
        <li><strong>Click a row</strong> to see each payment in it: the account, the amount, the per-share rate, what it bought and at what price. Weekly payers show four or five payments in a month.</li>
        <li><strong>Export CSV</strong> — downloads the rows as shown, in your display currency.</li>
        <li><strong>Show holdings I no longer own</strong> — off by default. Holdings that no account in the selected portfolio holds any more are hidden, and a note says how many and what they paid; the cards and totals cover the holdings shown. The choice is remembered and shared with <strong>Include holdings I no longer own</strong> on the other tabs.</li>
        <li>Owner and combined portfolios add up their accounts. Share counts are in today&apos;s units after any stock split. The current month is marked with *.</li>
      </ul>
      {shot('distributions-drip.png', 'DRIP Ledger tab with the range, group by and filter controls, the Distributions, Reinvested, Holdings buying shares, Income from DRIP shares and Value of DRIP shares cards, and the monthly ledger grouped by holding', 'DRIP Ledger: what each holding’s distributions bought over the last 12 months, grouped by holding with subtotals.')}
    </div>
  )
}

export function DividendHistoryHelp() {
  return (
    <div>
      <h2>Dividend History</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Dividend History page plots dividends received over time from recorded broker payments and refresh-tracked
        same-day estimates. It is designed for looking backward at what you were paid or what the app detected as
        payable on a refresh date, not projecting future income.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/dividend-history/Screenshot 2026-05-09 100726.jpg" alt="Dividend History" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Views and Ranges</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Yearly</strong> — shows annual totals as a bar chart.</li>
        <li><strong>Monthly</strong> — shows monthly dividends as an area chart with an optional 3-month moving average.</li>
        <li><strong>Weekly</strong> — sums payment days into Monday-start calendar weeks for shorter lookbacks. A quiet single day does not become its own week.</li>
        <li><strong>Range buttons</strong> — Monthly and Weekly views include preset lookback ranges so you can quickly zoom in or out.</li>
        <li><strong>Partial current period</strong> - The current month is labeled like <em>Nov '26 MTD</em>, the current year is labeled like <em>2026 YTD</em>, and the current week is labeled like <em>Nov 24 '26 WTD</em>. These labels mean the period is still incomplete.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Data Sources</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Broker payments</strong> - Imported dividend transactions from Schwab, E*TRADE, Fidelity, Snowball, or generic sources are treated as actual payment history.</li>
        <li><strong>Owner roll-up</strong> - When Owner is selected, totals sum the linked accounts that actually received the payments. Owner itself does not store payment rows, so the chart does not fall back to incomplete Owner monthly/weekly payout estimates.</li>
        <li><strong>Refresh estimates</strong> - Refresh Prices &amp; Divs can add source <code>refresh_estimate</code> rows when a holding's expected pay date matches the refresh date. These rows let the history chart begin tracking same-day distributions even before a broker transaction file is imported. Dividend repair excludes them from actual payment totals so they do not replace or inflate imported broker actuals.</li>
        <li><strong>Actuals replace estimates</strong> - If a later broker import brings in the actual payment for the same ticker, account, and date, the actual amount replaces the refresh estimate.</li>
        <li><strong>Legacy payout tables</strong> - If older monthly or weekly payout tables exist for an account, Dividend History keeps using that history and only fills missing periods with refresh-estimated rows. A new refresh estimate will not hide the older history. Linked-account broker payments still take priority over Owner's legacy payout tables.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Filters and Overlay</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Category filter</strong> — limit the history to selected portfolio categories.</li>
        <li><strong>Show Cumulative</strong> — overlays a cumulative dividends line on a second axis.</li>
        <li><strong>Weekly category note</strong> — when filtering weekly history by category, values are estimated proportionally for the selected slice.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Summary Strip</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The cards above the chart show total dividends, average period amount, min, max, and the change from
        the first period in the selected range.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>TOTAL</strong> - Sum of every period in the selected range, including the current incomplete MTD/YTD/WTD period.</li>
        <li><strong>AVERAGE / MIN / MAX</strong> - Always use complete periods only: full calendar months, full Monday–Sunday weeks, or finished years. In-progress MTD/YTD/WTD amounts and lookback-truncated edge weeks are shown on the chart but never used for these three cards.</li>
        <li><strong>CHANGE VS FIRST MONTH</strong> - Monthly view compares the last completed month to the first month in the selected range.</li>
        <li><strong>CHANGE VS FIRST YEAR</strong> - Yearly view compares the latest completed year to the first year when enough completed yearly data exists.</li>
        <li><strong>CHANGE VS FIRST PERIOD</strong> - Weekly view compares the latest completed week to the first week in the selected range.</li>
        <li><strong>Partial periods are excluded when possible</strong> - The current incomplete month, year, or week is not used for AVERAGE, MIN, MAX, or the change calculation when completed periods exist. This prevents a partial current period from looking like a dividend-income collapse.</li>
      </ul>
    </div>
  )
}

export function DividendLedgerHelp() {
  return (
    <div>
      <h2>Daily, Weekly &amp; Monthly Payments</h2>
      <p style={{ marginBottom: '1rem' }}>
        This page answers three questions off the same payment records: what was I paid today, what
        has this week paid out so far, and what has this month paid out so far. Every dividend lands
        on exactly one day, so the weekly and monthly figures are running totals over the daily ones
        — a day with payments pushes both totals up by that day&apos;s amount, and a day with nothing
        paid leaves both where they were. Where <strong>Dividend History</strong> looks at long-run
        trends, this page is the day-by-day record.
      </p>
      <HelpScreenshot
        src="./help-screenshots/dividend-ledger/dividend-ledger.png"
        alt="Daily, Weekly and Monthly Payments page with the paid today, week to date, month to date and year to date cards, today's payments, the month picker, the month summary, the per-account cards and the daily payments chart"
        caption="Account names are replaced by Privacy Mode; the amounts are shown."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>The four cards</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The cards at the top are always <em>as of today</em>, no matter which month you are browsing
        below. Each one compares itself to the same point in the period before it, so a period still
        in progress is never judged against a finished one.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Paid today</strong> — today&apos;s total and how many holdings paid. When nothing has been paid yet, it shows what the same weekday paid last week, and the Today panel names the last day money actually arrived.</li>
        <li><strong>Week to date</strong> — the running total for the current week, with the day number out of 7 and the change against the same point last week.</li>
        <li><strong>Month to date</strong> — the running total for the current month, compared with the prior month over the same number of days.</li>
        <li><strong>Year to date</strong> — the calendar-year total, compared with the same date last year.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>The ledger</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Paid that day</strong> — the day&apos;s own total. Click any day with payments to expand the per-holding breakdown; when the view covers more than one account, each holding also shows the split across them.</li>
        <li><strong>Week to date / Month to date</strong> — the running balances. A day that added money shows its new total in full colour; a quiet day shows the carried-forward value dimmed, so you can see at a glance that nothing changed.</li>
        <li><strong>Week subtotal rows</strong> — after each week&apos;s last day, with the number of paying days in that week.</li>
        <li><strong>Month total</strong> — the footer row, split into confirmed and projected amounts.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Owner and aggregate selections</h3>
      <p style={{ marginBottom: '1rem' }}>
        A dividend is recorded against the account that received it, so a selection covering several
        accounts — <strong>Owner</strong>, which reads the accounts linked to it, or any aggregate —
        reports the sum of its members. The intro line names the accounts being added together, and
        a <strong>by account</strong> strip under the month summary breaks the month&apos;s total
        back out per account with each one&apos;s share, so you can see which account the money came
        from. An account that paid nothing that month is left out of the strip.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Weeks that cross a month boundary</h3>
      <p style={{ marginBottom: '1rem' }}>
        A week total always covers a full seven days, so the ledger includes the few adjacent-month
        days a straddling week needs to add up. Those rows are marked <em>other month</em> and their
        Month to date cell is blank — they count toward the week but not the month. The week chips
        above the table spell out how much of a straddling week actually fell inside the month you
        are viewing.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Confirmed vs projected</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Confirmed</strong> — payments imported from a broker (Schwab, E*TRADE, Fidelity, Robinhood, Snowball, generic files). These are money that actually landed.</li>
        <li><strong>Projected</strong> — rows Refresh Prices &amp; Divs wrote with source <code>refresh_estimate</code> because a holding&apos;s expected pay date had arrived but no broker file has confirmed it yet. They are marked <code>est</code> and reported separately in every total, so a projected week is never mistaken for a paid one.</li>
        <li><strong>Include projected payments</strong> — turn this off for a confirmed-only view. Recent days will read low until the next broker import lands.</li>
        <li>When a broker import later brings in the actual payment for the same ticker, account, and date, it replaces the estimate rather than adding to it.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Controls</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Month navigation</strong> — step back and forward, or jump straight to any month that has payments. <em>This month</em> returns to the current one.</li>
        <li><strong>Week starts</strong> — Monday or Sunday. This changes where every week boundary falls, and therefore the weekly totals. The choice is remembered.</li>
        <li><strong>Show every payment</strong> — expands the per-holding detail for every paying day at once.</li>
        <li><strong>Chart</strong> — daily bars stacked as confirmed plus projected, with the month-to-date running line on the right axis.</li>
      </ul>
    </div>
  )
}

export function DividendCalculatorHelp() {
  return (
    <div>
      <h2>Dividend Calculator</h2>
      <p style={{ marginBottom: '1rem' }}>
        Project income and portfolio growth over time across one or more ETFs and stocks, with or without
        dividend reinvestment (DRIP). Unlike the Income Growth Simulator (which uses your actual portfolio),
        the Dividend Calculator works from any tickers you enter, from your holdings, or from a Portfolio Builder
        model — useful for evaluating new positions, comparing funds side-by-side, or modeling what-if scenarios
        before you buy.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        After at least one ticker loads, the <strong>Current payout</strong> bubble at the top of the page shows
        the selected tickers' present gross monthly and annual distribution run-rate. It updates with current
        value, shares, price, and yield edits, and does not include taxes, DRIP, growth, or future contributions.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        The page is laid out side by side. The ticker bar runs across the top, the controls sit in a column on
        the left, and every chart and table is on the right. The left column stays pinned and scrolls on its
        own, so the controls remain in reach while you look at any chart. Results are live: the projection
        appears as soon as a ticker loads and redraws every time an input changes.
      </p>
      <p style={{ marginBottom: '1rem' }}>
        Four result bubbles sit under the goal chart: <strong>Total Income</strong> is cumulative gross dividend
        income over the full projection, while <strong>Monthly Income</strong> and <strong>Annual Income</strong>
        are the combined income run-rates at the final projection year. <strong>Portfolio Value</strong> is the
        combined value of invested holdings at the final year and excludes cash dividends that are included
        separately in Ending Wealth.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/dividend-calculator/dividend-calculator-overview.png" alt="Dividend Calculator with the ticker bar across the top, the Portfolio Target and calculation controls in the left column, and on the right the Growth chart toggle, reached-goal banner, ending values, Portfolio Growth chart, and result bubbles" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Portfolio Growth and Income Growth</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Use the <strong>Growth chart</strong> toggle above the visualization to swap between the two projections.
        The target card in the left column changes with the selected view, and the calculator remembers a separate
        target for each chart. You can move back and forth without re-entering either number:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Portfolio Growth</strong> — The card shows <strong>Target Portfolio Value</strong>, and the chart plots the combined value of the holdings each year.</li>
        <li><strong>Income Growth</strong> — The card shows <strong>Target Annual Income</strong>, and the chart plots the gross annual dividend income run-rate each year. The note under the field also shows the monthly equivalent.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The goal chart draws the target as a dotted line across the plot, the projection as a solid line
        (<strong>Nominal value</strong> or <strong>Nominal income</strong>), and, when inflation is above 0, a dashed
        <strong> Today&apos;s dollars</strong> line showing the same projection in today&apos;s purchasing power. Both
        views use the same line-drawing animation. Switching charts, changing a target, or changing another input
        animates the projection to its new position so you can see it move toward or away from the goal.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>Year N Ending</strong> boxes above the plot keep the final nominal and Today&apos;s dollars values
        visible without hovering and keep the labels clear of the target line. Hover the plot (or focus it and use
        the arrow keys) when you want the values and target progress for an earlier year.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        The banner above the chart states the outcome: the year the goal is first reached and how much the final
        year exceeds it, or how far short the projection ends, with a progress bar showing the final year as a
        percentage of the target. A ring on the line marks the year the goal is reached. If the projection
        crosses the target and then falls back under it — a fund paying return of capital can do this as its
        price erodes — the banner says the goal was reached but not held. With inflation above 0 the goal is
        judged against the Today&apos;s dollars line, and the banner is labelled inflation-adjusted.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/dividend-calculator/growth-chart-portfolio.jpg" alt="Portfolio Growth selected, showing its saved portfolio target, reached-goal banner, Year 10 ending nominal and today's-dollar values above the chart, animated projection lines, target line, goal marker, and final result bubbles" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>
          Portfolio Growth: the ending-value boxes remain above the plot, while the ring marks the first year the inflation-adjusted projection reaches the target.
        </p>
      </div>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/dividend-calculator/growth-chart-income.jpg" alt="Income Growth selected, showing its saved annual-income target, reached-goal banner, Year 10 ending nominal and today's-dollar income above the chart, animated projection lines, target line, goal marker, and final result bubbles" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
        <p style={{ fontSize: '0.9rem', color: 'var(--p-aaa)', marginTop: '0.5rem' }}>
          Income Growth: the toggle swaps in annual dividend income and its own target while preserving the Portfolio Growth target for the next switch back.
        </p>
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Calculation Settings</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Set your global assumptions in the left column. These apply to every ticker you add and can be
        adjusted at any time — the charts and tables update as you type.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Years to Invest</strong> — Length of the projection (1–50 years).</li>
        <li><strong>Initial Investment Per Ticker</strong> — Starting dollar amount applied to each ticker you type in. Updating this value re-derives the share count for those tickers. Tickers loaded with <strong>From Portfolio</strong> or <strong>From Builder</strong> keep their own amounts; when every ticker came from one of them, this field shows the <strong>Portfolio Value</strong> or <strong>Model Value</strong> instead.</li>
        <li><strong>Contribution Schedule</strong> — Choose Annual or Monthly. The choices are mutually exclusive, so the calculator never applies both contribution schedules at once. Annual totals are divided across each ticker's payout periods, while monthly contributions are deposited at each month-end. Switching schedules converts the current total to its equivalent annual or monthly amount.</li>
        <li><strong>Contribution Total</strong> — Total new dollars added per selected period. This is also the dollar base used for every ticker's allocation percentage.</li>
        <li><strong>Contribution Window</strong> — Choose Full period to contribute throughout the projection, or Limited to stop new contributions after the first X years or months. For example, $300 monthly for 2 years in a 10-year projection contributes $7,200 during the first 24 months, then projects the remaining 8 years using DRIP and growth without additional cash deposits.</li>
        <li><strong>Contribution Allocation</strong> — Allocates the selected contribution total by an even percentage split, by each ticker's current or starting value, or by custom per-ticker percentages. It does not change the initial investment.</li>
        <li><strong>Dividend Tax Rate</strong> — Applied to taxable dividends each period. The Return of Capital % on each ticker reduces the taxable portion.</li>
        <li><strong>Stock Price Growth (All Tickers)</strong> — Default annual price appreciation applied to every ticker. You can override this per ticker after it loads.</li>
        <li><strong>Dividends Reinvested (DRIP)</strong> — Percentage of net dividends reinvested each period (0–100%). Anything not reinvested is tracked as cash dividends.</li>
        <li><strong>Annual Inflation Rate</strong> — Under Adjustments. Drives the Today&apos;s dollars line and the goal check only; the result tiles, the other charts, and the tables stay in future (nominal) dollars. Set it to 0 to judge the goal in nominal dollars. Contributions are held constant and are not raised with inflation.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        In custom allocation mode, every ticker can have a different percentage. The percentages refer to the
        selected annual or monthly contribution total, not to the starting portfolio value. The dollar contribution
        and percentage fields stay synchronized, and an even split assigns <strong>100% ÷ ticker count</strong> to
        each ticker automatically. In <strong>Custom percentages</strong> mode, use <strong>Split percentages
        evenly</strong> to create an editable equal-percentage starting point. When the contribution total is $0,
        every Contribution Allocation % displays 0% and percentage editing is disabled. This does not change the
        separate DRIP percentage, which controls dividend reinvestment. Changing one ticker's custom percentage
        automatically redistributes the remaining percentage proportionally across the other tickers so the total
        allocation remains 100%. Removing a ticker also renormalizes the remaining allocations to 100%. After an
        edit, the Allocation Adjustment Summary shows the edited ticker, confirms Total allocation: 100.00%, and
        provides an expandable list of every ticker's before-and-after percentage.
      </p>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/dividend-calculator/dividend-calculator-contributions.png" alt="Dividend Calculator left column scrolled to the monthly contribution schedule, limited contribution window, custom 60 percent allocation summary and adjustments, beside the Income Goal banner and Annual Income Growth chart" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Adding Tickers</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Type a symbol (e.g. <code>SCHD</code>, <code>JEPI</code>, <code>AAPL</code>) into the ticker bar and click
        <strong> Add Ticker</strong>. The app fetches current price, dividend yield, dividend growth rate, and
        payout frequency from Yahoo Finance, then auto-fills the row. Add as many tickers as you like — the
        selected contribution allocation is applied across them and final results are aggregated.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>From Portfolio</strong> lists the holdings of the account selected in the navbar. Tick the ones
        you want (or <strong>Select All</strong>) and add them; each starts at its current value and share count.
      </p>
      <h4 style={{ marginBottom: '0.5rem' }}>From a Portfolio Builder model</h4>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>From Builder</strong> loads a model portfolio you made in Portfolio Builder, so you can project its
        income and growth over the years. The model list holds the models saved in <em>every</em> account, grouped
        under the account each one is saved in, so you can use any of them whichever account is selected. Choose a
        model and its holdings appear with each one&apos;s dollar amount and weight; every holding is ticked to
        start, so untick any you want to leave out, then click <strong>Load</strong>.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>Each ticker starts at the model&apos;s dollar amount, bought at today&apos;s price; its card shows that amount as <strong>Model Amount</strong>. Holdings the model has not given a dollar amount yet are left out.</li>
        <li>Loading a model <strong>replaces</strong> the tickers already in the calculator. Tick <strong>Keep the tickers already here</strong> to add the model&apos;s tickers instead; a ticker that is already loaded keeps its current amount. Your settings and targets are not changed.</li>
        <li>Yields come from each fund&apos;s own lookup, the same as a ticker you type in. Portfolio Builder estimates income with its own yield sources, so the <strong>Current payout</strong> here can differ a little from the model&apos;s est. income in the Builder. Pick another yield basis on any ticker&apos;s card to compare.</li>
        <li>The calculator remembers the last model you chose. Nothing is saved back to the model: change the model itself in Portfolio Builder.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Each ticker becomes its own card with editable fields, listed under the settings in the left column.
        With one or two tickers the cards are open; with three or more they start collapsed to a one-line
        summary (value, yield, payout frequency, DRIP %) — click a ticker&apos;s name to open or close its card.
        Click the <strong>x</strong> on a chip or the <strong> Remove</strong> button on the card to drop a
        ticker. <strong>Reset</strong> clears everything back to defaults, including both saved chart targets.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Per-Ticker Inputs</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Initial Investment / Stock Price / Number of Shares</strong> — These three fields stay in sync. Editing any one of them recomputes the others. Override the share count or price if you want to model a position different from the live market. The first field reads <strong>Current Value</strong> for a ticker from your portfolio and <strong>Model Amount</strong> for one from a Portfolio Builder model.</li>
        <li><strong>Initial Dividend Yield</strong> — Annual yield based on the trailing distribution. Drives the first-year income.</li>
        <li><strong>Dividend Growth</strong> — Annual percentage increase applied to the dividend per share each year. Auto-filled from Yahoo's historical growth rate; override based on your own expectations.</li>
        <li><strong>Return of Capital</strong> — Percentage of distributions that aren't taxable income (common for covered-call ETFs and some MLPs). Reduces the dividend tax drag without affecting cash flow.</li>
        <li><strong>Stock Price Growth</strong> — Per-ticker price appreciation. Defaults to the global setting but can be tuned individually.</li>
        <li><strong>Payout Frequency</strong> — 0, Weekly, Monthly, Quarterly, Semi-Annually, or Annually. AOTS defaults to 0 payouts because it currently has no dividend, but its frequency remains editable. Other tickers retain their detected/default frequency. Selecting another AOTS frequency does not create dividend income while its yield is still 0%. Annual or monthly cash contributions continue buying shares independently of dividend payouts.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Running the Calculation</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        There is nothing to recalculate: the results follow the inputs. <strong>Calculate</strong> replays the
        goal line drawing in from Year 0, and if a symbol is still typed in the ticker box it loads that ticker
        first. Projections run from 1 to 50 years. Inputs are stored locally in the page; nothing is saved to
        the database.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Results</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li><strong>Goal Chart</strong> — Toggle between Portfolio Growth and Annual Income Growth at the top of the right column. Each view has its own saved target, animated nominal and Today&apos;s dollars lines, always-visible final values, a goal banner above, and result bubbles below.</li>
        <li><strong>Summary Stats</strong> — Ending Wealth (final portfolio value plus uncollected cash dividends), Annual / Monthly Dividend Income at the final year, Yield on Cost, and total Estimated Dividend Taxes after Return of Capital adjustments.</li>
        <li><strong>Portfolio &amp; Income Chart</strong> — Combined view of portfolio value (filled area), cumulative dividends, and annual income on a secondary axis.</li>
        <li><strong>Shares Over Time</strong> — One line per ticker when multiple are loaded, or a single line for one ticker. Shows how DRIP grows your share count year by year.</li>
        <li><strong>Year-by-Year Breakdown</strong> — Detailed table with shares, portfolio value, gross/net dividends, taxes, reinvested vs. cash dividends, and cumulative contributions per year. With a limited contribution window, cumulative contributions stop increasing after the selected final contribution month.</li>
        <li><strong>Per-Ticker Final Values</strong> — When two or more tickers are loaded, an additional table places Initial Shares immediately before Final Shares and shows Share Delta as Final Shares minus Initial Shares. It then compares portfolio value, income, taxes, and dividends. Useful for seeing share growth and picking between candidates.</li>
      </ul>

      <div style={{ marginBottom: '1.5rem' }}>
        <img src="./help-screenshots/dividend-calculator/dividend-calculator-results.png" alt="Dividend Calculator results in the right column — ending wealth, final income, yield on cost, the portfolio and income chart, and shares over time — with the controls still pinned on the left" style={{ maxWidth: '100%', height: 'auto', borderRadius: '4px', border: '1px solid var(--p-333)' }} />
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>How DRIP Compounds</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each period the model: (1) pays the gross dividend on current shares, (2) subtracts taxes on the taxable
        portion (gross x (1 - ROC%) x tax rate), (3) splits the net dividend between reinvested and cash based
        on the DRIP %, (4) adds that period's annual-contribution slice, (5) buys new shares with the combined
        cash at the current price, and (6) grows the price and dividend per share to the next period. Higher
        payout frequencies, higher dividend growth, and lower taxes all amplify long-run compounding.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Tips</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }}>
        <li>Use the per-ticker comparison table to evaluate two or more funds with similar yields but different growth or ROC profiles.</li>
        <li>Set DRIP to 0% to model income-now scenarios (retirement) and 100% to model accumulation phases.</li>
        <li>Bump the Dividend Tax Rate to 0% to preview tax-advantaged accounts (IRA, Roth, HSA) and back to your marginal rate for taxable accounts.</li>
        <li>For high-yield covered-call ETFs (JEPI, JEPQ, QQQI, SPYI, etc.), check the fund's distribution classification — many report a meaningful ROC %, which substantially lowers the projected tax drag.</li>
      </ul>
    </div>
  )
}

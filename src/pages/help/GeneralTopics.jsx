import { Link } from 'react-router-dom'
import GradePeriodHelp from '../../components/GradePeriodHelp'
import { HelpScreenshot } from './shared'

export function Overview() {
  return (
    <div>
      <h2>Overview</h2>
      <p style={{ marginBottom: '1rem' }}>
        Portfolio Tracking Client is a desktop application for managing dividend-focused investment portfolios.
        It lets you import holdings from spreadsheets, track positions and transactions, monitor dividend income,
        analyze portfolio performance, and run screening tools — all from a single interface.
        Robinhood is also supported for both positions (PDF) and transaction history (CSV) imports.
      </p>
      <h3 style={{ marginBottom: '0.5rem' }}>Key Capabilities</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8' }}>
        <li><strong>Import</strong> — Starts on Broker Import: positions first, then transactions, followed by an optional market-data refresh. Supports Schwab (Positions, optional All Accounts Positions, and Transactions), E*TRADE, Fidelity, Robinhood, Interactive Brokers (Activity Statement positions and Transaction History), RBC Direct Investing, Wells Fargo, and Shear Group (including All Accounts Positions and Activity). Generic Positions/Transactions and Snowball (migration only) have their own tabs. Automatic database backups before every import and dividend repair with verified restore previews.</li>
        <li><strong>Holdings</strong> — Add, edit, and delete positions manually or through transaction lots (BUY/SELL). Tracks cost basis, gain/loss, dividend yields, DRIP reinvestment, and more.</li>
        <li><strong>Dashboard</strong> — At-a-glance summary of portfolio value, income, and allocation. Includes an Action Center preview panel showing the top follow-up items.</li>
        <li><strong>Action Center</strong> — Daily inbox of follow-up items drawn from your portfolio data, categorized by priority (Needs Review, Watch, Clear) and kind (Allocation, Data, Dividend, Options, NAV / CEF, Risk, Rebalance, Tax, etc.). Refresh Data runs a market refresh in place.</li>
        <li><strong>Options</strong> — Build simulated multi-leg trades, graph risk and moneyness, explore first- and higher-order Greeks, and run modeled historical strategy backtests.</li>
        <li><strong>Dividends</strong> — Dividend analysis, calendar view, dividend history, dividend compare, and dividend calculator.</li>
        <li><strong>Growth</strong> — Portfolio growth charts, total return tracking, gains &amp; losses breakdown, and safe withdrawal rate analysis.</li>
        <li><strong>Watchlist</strong> — Keep more than one named list of tickers you are researching. The list marked Home can also be shown on the Dashboard: click Show watchlist on the Dashboard, or tick Show the watchlist on the Dashboard at the top of the Watchlists page. It is off by default, and while it is off the Dashboard does not load it. With more than one list, the card has a picker to choose which list it shows; choosing a list there makes it the Home list. Price, yield, dividend growth, and NAV readings fill in after the list is on screen.</li>
        <li><strong>Split View</strong> — Two pages side by side. Each pane has its own account picker, so you can compare two portfolios; the date range and basis mode stay shared.</li>
        <li><strong>Checklists</strong> — Stock, ETF, and option-income ETF evaluators for structured pre-buy reviews.</li>
        <li><strong>Analysis</strong> — Organized into Research &amp; Compare, Screeners &amp; Signals, Income &amp; NAV Risk, Portfolio Diagnostics, and Planning &amp; Optimization. These groups cover security research, comparison tools, scanners, NAV erosion checks, income simulations, portfolio analytics, consolidation, macro regime context, portfolio testing, and rebalancing.</li>
        <li><strong>Taxes</strong> — Annual Tax Report with realized gains/losses and dividend income summaries.</li>
        <li><strong>Privacy</strong> — Click the gear next to Privacy in the header, check what to hide and click Save. Use the eye button to switch Privacy Mode on or off. Your choices stay on this device. Select both Ticker symbols and Company and fund names to hide both identifiers. Include plain numbers to cover amounts without a currency symbol. Check free-form notes before sharing. Exports, native dialogs and saved files can still contain private data.</li>
        <li><strong>Command palette</strong> — Press Ctrl+K (⌘K on a Mac) or use Search in the top bar to jump to a page, help topic, ticker, or action, including pages you hid from the menu.</li>
        <li><strong>Multi-Portfolio</strong> — Create multiple portfolios and view them individually or as an aggregate.</li>
        <li><strong>Market Data</strong> — Yahoo Finance is the default. You can optionally use your own Tiingo key for supported non-option prices, history, dividends, and splits, with Yahoo filling any gaps.</li>
      </ul>
    </div>
  )
}

export function PrivacyModeHelp() {
  const list = { paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '0.75rem' }
  return (
    <div>
      <h2>Privacy Mode</h2>
      <p style={{ marginBottom: '1rem' }}>
        Privacy Mode hides private figures on screen so you can share your screen or take a screenshot. Select the
        eye button (<strong>Privacy on</strong> / <strong>Privacy off</strong>) in the header to switch it on or off.
        Hidden values show as <strong>••••</strong>. Nothing is changed or deleted: the app keeps working with your
        real data, and switching Privacy Mode off shows everything again.
      </p>

      <HelpScreenshot
        src="./help-screenshots/settings/privacy-settings.png"
        alt="Privacy settings dialog listing what to hide: account names, ticker symbols, company and fund names, balances, share quantities, percentages, text and number fields, chart tooltips and desktop notifications"
        caption="Privacy settings, opened with the gear next to the Privacy button. Here input fields are left visible."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Choosing what to hide</h3>
      <p style={{ marginBottom: '0.5rem' }}>
        Select the gear next to Privacy, tick what to hide and select <strong>Save</strong>. Your choices are kept on
        this device. <strong>Reset defaults</strong> goes back to the standard set.
      </p>
      <ul style={list}>
        <li><strong>Account names and identifiers</strong> &mdash; portfolio names become Portfolio 1, Portfolio 2 and so on, and account numbers are hidden.</li>
        <li><strong>Ticker symbols</strong> and <strong>Company and fund names</strong> &mdash; tick both to hide which securities you hold.</li>
        <li><strong>Balances and currency amounts</strong> &mdash; any figure with a currency symbol.</li>
        <li><strong>Share quantities and other plain numbers</strong> &mdash; share counts and amounts written without a currency symbol.</li>
        <li><strong>Percentages and yields</strong> &mdash; off by default, so returns and yields stay readable.</li>
        <li><strong>Text and number fields</strong> &mdash; hatches over input boxes, which can show balances you typed.</li>
        <li><strong>Plotly chart tooltips and toolbar</strong> and <strong>Desktop notifications</strong> &mdash; the values charts show on hover, and alert text outside the app.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.25rem', marginBottom: '0.5rem' }}>Before you share</h3>
      <ul style={list}>
        <li>Text you typed yourself, such as bill names in Cash Flow or notes in the Decision Journal, is not recognized as private. Check it, or keep it off screen.</li>
        <li>Exports, printed reports, saved files and the operating system&apos;s own dialogs still contain your real figures.</li>
      </ul>
    </div>
  )
}

export function ActionCenterHelp() {
  return (
    <div>
      <h2>Action Center</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Action Center aggregates follow-up items generated automatically from your portfolio data —
        things that may need attention, things to keep an eye on, and confirmations that something looks healthy.
        It is accessible from the top navigation bar and also shows a preview panel on the Dashboard.
      </p>

      <HelpScreenshot
        src="./help-screenshots/action-center/action-center-top.jpg"
        alt="Action Center page showing the Items, Needs Review, Watch, Portfolio Value, and Monthly Income summary cards, the priority filter row, and a list of action item cards covering NAV/CEF, dividend, tax, allocation, risk, and options follow-ups"
        caption="The default All view: summary cards up top, priority filters below them, then every open item as its own card with a Kind tag, priority badge, and an Open / Refresh / Mark complete action."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Summary Cards</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        At the top of the page, five cards give a quick status snapshot:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Items</strong> — total number of action items as of the last calculation.</li>
        <li><strong>Needs Review</strong> — items flagged as requiring attention (shown in amber when non-zero).</li>
        <li><strong>Watch</strong> — items worth monitoring but not immediately urgent.</li>
        <li><strong>Portfolio Value</strong> — current total value across the active portfolio's holdings.</li>
        <li><strong>Monthly Income</strong> — estimated monthly dividend income for the portfolio.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Priority Filters</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Use the filter buttons to focus the list:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>All</strong> — shows every item regardless of priority.</li>
        <li><strong>Needs Review</strong> — shows only warning-priority items that need action.</li>
        <li><strong>Watch</strong> — shows info-priority items to monitor.</li>
        <li><strong>Clear</strong> — shows success-priority items that are in good shape.</li>
        <li><strong>New or changed</strong> — items that are new, or whose priority, dollar amount, title or detail changed since your last <strong>Mark reviewed</strong>. Open <strong>Previous review</strong> on a card to see what it said then.</li>
        <li><strong>Cleared</strong> — items from your last review that no longer appear because the condition no longer applies. Nothing to do: they resolved themselves.</li>
        <li><strong>Investigate later</strong> — items you snoozed or set aside, with the date each one returns.</li>
        <li><strong>Completed</strong> — shows reviewable items you marked complete; use Restore to return one to the active list.</li>
        <li><strong>My Rules</strong> lets you set personal guardrails for the selected portfolio or aggregate. Built-in checks continue to run independently.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Ranking, snoozing and reviews</h3>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Search</strong> finds cards by ticker, title, detail or kind. Every word you type must appear, in any order and ignoring case, so <em>cshi thesis</em> finds CSHI&apos;s investment thesis card. The search narrows every view, and each view button counts the matches; Esc clears it.</li>
        <li><strong>Financial impact.</strong> Most cards show the dollars involved, such as the annual income of the affected holdings, a cash shortfall, a gap to an allocation target or the combined difference between distribution forecasts and receipts. This is the amount at stake, not a predicted loss. <strong>Sort by</strong> ranks by severity first and dollars second (the default), or by dollars alone.</li>
        <li><strong>Open the holding.</strong> The ticker buttons on a card open that holding&apos;s research panel directly. With more than five, pick one from the list.</li>
        <li><strong>Remind me…</strong> snoozes a card for 7, 14 or 30 days, or sets it aside under Investigate later until you return it. A snooze is saved for the selected portfolio or aggregate and ends on its own; <strong>Return to inbox</strong> ends it early.</li>
        <li><strong>Mark reviewed</strong> saves the current list on this computer. The next visit compares against it, which is what fills New or changed and Cleared.</li>
        <li><strong>Forecasts vs receipts.</strong> The Action Center compares the latest complete month in Forecast Accuracy with what was actually paid. A fund counts when the two differ by at least $10 and at least 10%; funds bought or sold after the forecast was saved are left out.</li>
        <li>Conditions are rechecked every time the page loads, so a card disappears by itself once its condition no longer applies.</li>
      </ul>

      <h3>My Rules</h3>
      <p>Choose a check, set a threshold and select <strong>Save rule</strong>. For example, choose Holding weight, All eligible holdings and Above 8% to find every ticker exceeding 8% of holdings value. A ticker held in several member accounts is combined.</p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>Check holding weight, income concentration, estimated monthly portfolio income, a distribution cut, ETF assets, CEF discount or the one-year portfolio NAV erosion level. Enter dollar thresholds in USD and discounts as positive percentages.</li>
        <li>The latest cut compares two regular payouts at annual rates. Weak NAV erosion also catches Strong. These checks can take longer because they load market history.</li>
        <li>Choose Needs Review or Watch for priority. Action Center alerts appear while the condition is met. My Rules only keeps the result on this tab. Checks run when Action Center or its Dashboard preview loads. There are no background messages.</li>
        <li>Check rules rechecks the saved conditions. Refresh Data also updates market data. Unavailable means there is no usable reading. The checked count includes only holdings with data for the selected metric.</li>
        <li>Snooze for 1, 7 or 30 days or pause until you select Resume. Use Edit to change the condition or Delete to remove it.</li>
      </ul>
      <HelpScreenshot
        src="./help-screenshots/action-center/my-rules.png"
        alt="My Rules showing the monthly income editor, a triggered concentration alert and a clear holding weight check"
        caption="This sample portfolio has two saved rules. A third rule is being set up to check monthly income."
      />

      <HelpScreenshot
        src="./help-screenshots/action-center/action-center-completed.jpg"
        alt="Action Center Completed filter showing one completed item with a green Completed label and a Restore button next to its Review holdings button"
        caption="The Completed filter. A completed item keeps its original Kind and priority tags but adds a green Completed label and swaps in a Restore button."
      />

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Action Items</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Each item card shows:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Kind</strong> — the category of the item: Allocation, Data, Dividend, Income, NAV / CEF, Options, Portfolio, Rebalance, Risk, or Tax.</li>
        <li><strong>Priority badge</strong> — Needs Review (warning), Watch (info), or Clear (success).</li>
        <li><strong>Title &amp; Detail</strong> — a plain-English description of the issue or observation.</li>
        <li><strong>Open / Refresh button</strong> — most items navigate to the relevant page. Stale market-data items run a price and dividend refresh from Action Center instead of sending you to Holdings.</li>
        <li><strong>Distribution Health changes</strong> — an Income item appears when a held CEF or option-income fund&apos;s Distribution Health status got worse in the last two weeks, for example &ldquo;moved from Watch to Uncovered&rdquo;. Its button opens the Distribution Health tab.</li>
        <li><strong>Option assignment warnings</strong> — Options items appear when open options could cause trouble if assigned: short puts that would need more cash than an account holds, short calls pledging more shares than the account owns, or an in-the-money short call ahead of an ex-dividend date, which is often assigned the trading day before. They use the saved holding prices, and each opens the <strong>Assignment Calendar</strong>. Options past expiration with no close recorded appear as <strong>Settle expired option trades</strong>.</li>
        <li><strong>Mark complete</strong> — available only for items that can be manually reviewed or finished. It removes the item from the active list while keeping it available in Completed. Data holes such as unallocated holdings, stale broker imports, and unconfirmed dividend estimates stay until the underlying data changes.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Dashboard Preview</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Dashboard shows a compact preview of up to four Action Center items at the top of the page.
        Each preview card links directly to the relevant page. Click <strong>Open Action Center</strong> to
        see the full list with filters and details.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>When Action Items Are Generated</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Items are computed from the data already in the app — holdings, dividend history, category weights,
        option trades, broker imports, and income estimates. They are recalculated each time you open the
        Action Center or Dashboard; completed reviewable items stay hidden until you restore them.
        Click <strong>Refresh Data</strong> to run a market-data refresh in place (prices and dividends),
        then the inbox reloads. Follow-ups also include option expirations and rolls, option assignment
        warnings, NAV erosion / CEF discounts, estimated dividend deposits that still lack a broker actual, stale broker re-imports,
        and ETF closure risk.
      </p>
    </div>
  )
}

export function DashboardHelp() {
  return (
    <div>
      <h2>Dashboard</h2>
      <p style={{ marginBottom: '1rem' }}>
        The Dashboard opens with portfolio value, estimated income, and performance for the selected account.
        The right column shows <strong>Needs attention</strong>, this week&apos;s dividends, and links to market tools.
        Open the sections below the chart to explore income, performance, risk, and holdings.
      </p>
      <HelpScreenshot src="./help-screenshots/dashboard/dashboard-overview.png" alt="Top of the Dashboard with the headline cards, Since your last visit, Portfolio Value Over Time, Needs attention, This week and Markets" caption="The top of the Dashboard. Privacy Mode hides the amounts and tickers." />

      <HelpScreenshot src="./help-screenshots/dashboard/overview-cards.png" alt="Dashboard headline cards for value, estimated annual income, and performance" caption="Headline metrics for a sample portfolio." />
      <h3>Since your last visit</h3>
      <p>Open the Dashboard to save a starting point for this portfolio on this device. Return after an import or a market update to compare portfolio value and estimated annual income. Transfers and deposits also change portfolio value.</p>
      <p>Select a change count to see the affected holdings, then follow the heading to review the underlying records. The summary tracks confirmed payout amounts, recorded Distribution Health ratings, allocation alerts and option trades with an expiration in the next 21 days. Open Distribution Health to refresh its ratings. Unavailable readings retain their previous comparison.</p>
      <HelpScreenshot src="./help-screenshots/dashboard/visit-summary.png" alt="Changes in value and income with expanded payout, health, allocation and expiration details" caption="Since your last visit for a sample portfolio." />
      <h3>Needs attention</h3>
      <p>Click an item to expand its details, then use the link to open the relevant page or jump to a Dashboard section. Use <strong>All</strong> in the card header for the full Action Center list.</p>
      <HelpScreenshot src="./help-screenshots/dashboard/needs-attention.png" alt="Dashboard sidebar displaying Needs attention, This week, and Markets" caption="The Dashboard sidebar pairs alerts with the week’s payments and market links." />
      <h3>Income vs last year</h3>
      <p>Open <strong>Income and reinvestment</strong> for the last 12 complete months of dividends compared month by month with the same months one year earlier. The totals show the dollar and percentage change. Notes identify estimates or accounts with insufficient history. The comparison includes changes from new investments and reinvestment as well as changes in payouts.</p>
      <HelpScreenshot src="./help-screenshots/dashboard/income-vs-last-year.png" alt="Income vs last year chart with paired monthly bars and totals" caption="Monthly income comparison using sample payments." />
      <h3>Chart range and ticker banner</h3>
      <p>The range buttons on <strong>Portfolio Value Over Time</strong> set the chart&apos;s visible window independently of the shared performance date range. Use <strong>Daily</strong>, <strong>Weekly</strong>, or <strong>Monthly</strong> to choose how often a value is shown, and <strong>Price Return</strong> or <strong>Total Return</strong> to switch chart views.</p>
      <HelpScreenshot src="./help-screenshots/dashboard/value-chart-controls.png" alt="Portfolio Value Over Time with separate range, interval, and return controls" caption="Portfolio Value Over Time with its own range buttons." />
      <p>Turn on <strong>Show market ticker banner on the Dashboard</strong> in <Link to="/settings">Settings</Link>. Hover to pause the scroll. Use the pencil on the banner or <strong>Edit banner tickers</strong> in Settings to change the symbols, labels, groups, and order. Quote updates slow outside regular market hours.</p>
      <HelpScreenshot src="./help-screenshots/dashboard/ticker-banner.png" alt="Dashboard ticker banner with grouped quotes and a pencil edit button" caption="The optional market ticker banner appears above the Dashboard title." />
      <HelpScreenshot src="./help-screenshots/dashboard/holdings-overview.png" alt="Allocation and holdings section with the category allocation chart, then the Holdings overview with its summary cards, filters, Common, General, Dividends and Returns views, and the holdings table with grades" />
      <p style={{ marginBottom: '0.75rem', color: 'var(--text-dim-2)', fontSize: '0.9rem' }}>
        <strong>Holdings overview</strong> (above): summary cards, category filters, Common / General / Dividends / Returns
        tabs, and the searchable holdings table. The Common view keeps each ticker&apos;s selected-period
        <strong> Grade</strong> beside its name; scroll horizontally for the remaining income, return, allocation, and NAV
        fields. The picture starts with the category allocation chart, which sits immediately above this section on the Dashboard.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Summary Cards</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The top section displays key metrics as cards:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li>
          <strong>Grade &amp; Risk Period</strong> — the Shared Performance Date Range. Grade, beta,
          Sharpe, Sortino, Calmar, Omega, Ulcer, Diversification Ratio, and Capture Ratio follow market windows such as
          <strong> YTD, 1M, 1Y, 2Y, 3Y, 5Y through 10Y, All, and Custom</strong>. A month or year preset that starts before the portfolio&apos;s first recorded trade is grayed out until the portfolio is that old; hover it to see both dates. See
          <strong> Portfolio Grade and the date range</strong> below for which filters produce a grade.
          All begins with the portfolio&apos;s earliest recorded trade
          (or saved purchase/import date when trade history is incomplete). The exact market-data
          start and end dates are printed below the selector; a requested date can move to the next
          trading day for weekends or market holidays.
        </li>
        <li>
          <strong>Portfolio Grade</strong> — a composite risk-adjusted performance grade for the
          selected market window. Dashboard and Growth use the same calculation, holdings,
          and current-value weights, so their grades match when the same period and holdings are selected.
          Blank on <strong>Life</strong> — that filter is cost-basis G/L, not a daily price series.
        </li>
        <li><strong>Ulcer / Calmar / Omega / Sortino / Sharpe</strong> — risk-adjusted performance ratios for the selected market window. Blank on Life, same as Portfolio Grade.</li>
        <li>
          <strong>Diversification Ratio</strong> — the weighted average volatility of your holdings divided by the
          volatility of the whole portfolio. At 1.00 the holdings move together, so owning many of them removed no
          risk; higher means they offset one another (about 1.25 is fair, 1.5 good, 1.8 excellent by default). The
          subtitle shows effective holdings, the older Diversification measure, which only counts how evenly money is
          spread: ten funds writing calls on the same index count as ten holdings but diversify like one. Cash adds
          nothing to either side, so it earns no credit. Blank on Life.
        </li>
        <li>
          <strong>Capture Ratio</strong> — upside capture divided by downside capture against the S&amp;P 500 (SPY),
          with both shown in the subtitle. Above 1.00 the portfolio kept more of the market&apos;s gains than of its
          losses; a portfolio that only tracks the market at any beta scores about 1.00. Downside capture alone
          rewards funds that cap their upside, as covered-call funds do, so this checks whether that protection was
          worth what it gave up. Blank on Life, and blank when the portfolio rose on the market&apos;s down days.
        </li>
        <li><strong>Lifetime Income</strong> — total dividend income received by the selected account across all years.</li>
        <li><strong>YTD Dividends</strong> — total dividends received year-to-date.</li>
        <li><strong>[Month] Income</strong> (e.g. "May Income") — dividends actually received this calendar month from recorded payments, with a subtitle showing the number of recorded payments through today. Estimated only when no payment history exists.</li>
        <li>
          <strong>Est. Monthly Income</strong> — every payment the Dividend Calendar expects over the next 12 months,
          ÷ 12. Each fund is priced off its latest declared distribution on its own pay dates (weekly funds pay 52
          times, quarterly funds in their months), for the shares held before each ex-date, so a payout cut shows up
          as soon as it is declared. A one-off special counts once, in the month it pays. <strong>Est. Annual
          Income</strong> is the same 12-month total, and <strong>Current Yield</strong> divides it by the holdings&apos;
          value. Until the calendar loads (or if it cannot), these cards fall back to each holding&apos;s annual
          estimate (subtitle &quot;Annual estimate / 12&quot;).
        </li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Portfolio Grade and the date range</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Shared Performance Date Range controls Price Return and Tracker Total Return on the Dashboard,
        and it also controls whether a Portfolio Grade and the risk indexes are computed.
        <strong> Life</strong> is Holdings cost-basis G/L; <strong>All</strong> is the time-weighted
        replay from the first recorded trade — they are not the same history. The same
        explanation is in the Dashboard&apos;s collapsible <strong>Grade &amp; Exposure Guide</strong>.
      </p>
      <GradePeriodHelp />

      <h4 style={{ color: 'var(--accent-2)', marginTop: '1.25rem', marginBottom: '0.4rem' }}>Reinvestment cards: Estimated vs. Actual</h4>
      <p style={{ marginBottom: '0.6rem' }}>
        The reinvestment split is shown two ways. The <strong>Estimated</strong> cards are a steady forward run-rate — your
        reinvest settings applied to estimated income — so they read the same on the 1st of the month as on the 30th, which
        makes them right for planning. The <strong>Actual</strong> cards are sourced from recorded dividend payments and
        grow through the month as distributions land, showing what you are <em>really</em> reinvesting vs. taking as cash.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Est. Mo$ Reinvested</strong> (blue) — of Est. Monthly Income, the part from holdings set to reinvest (DRIP).</li>
        <li><strong>Est. Mo$ Not Reinvested</strong> (amber) — of Est. Monthly Income, the part taken as cash.</li>
        <li><strong>Est. % Reinvested</strong> (green) — Est. Mo$ Reinvested ÷ Est. Monthly Income.</li>
        <li><strong>[Month] Reinvested</strong> (blue, e.g. "May Reinvested") — of the income <em>actually</em> received this month, the portion in DRIP-enabled accounts. Starts low early in the month and grows as payments arrive.</li>
        <li><strong>[Month] Not Reinvested</strong> (amber) — actual income this month taken as cash.</li>
        <li><strong>[Month] % Reinvested</strong> (green) — actual reinvested ÷ actual month income.</li>
      </ul>
      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Why the two percentages can differ:</strong> the estimate weights each holding by its <em>projected</em>
        income; the actual weights each holding by what it <em>actually paid this month</em>. A month where DRIP-enabled
        funds happen to pay more will read higher than the estimate, and vice-versa. Both are correct — the gap is the
        signal. The actual split is attributed <strong>per account</strong>, so a fund reinvested only in your Roth IRA but
        taken as cash elsewhere is bucketed correctly.
      </div>

      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Shared refresh behavior:</strong> Dashboard, Holdings, and NAV Snapshot now use the same in-app refresh
        coordinator. If a price/dividend refresh is already running, a second refresh request waits for the first one
        instead of starting a competing update. When the refresh finishes, cached Dashboard snapshots are cleared so
        stale summary cards and charts are not reused after prices, dividends, or imports change.
      </div>

      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Est. Annual Income</strong> — every payment the Dividend Calendar expects over the next twelve months: each fund&apos;s latest declared distribution on its own pay dates. Cash Flow, Retirement Readiness, Safe Withdrawal, Income Quality, Income Concentration, Reinvestment Impact and the What-If Sandbox use the same figure; a fund the calendar can&apos;t project keeps its stored estimate. The Holdings screen&apos;s Yr$ column is the trailing-year rate.</li>
        <li><strong>Portfolio Value</strong> — full account value: open holdings plus idle cash. The subtitle shows how much of that total is cash. This is larger than Holdings overview <strong>Value</strong>, which is holdings only.</li>
        <li><strong>Portfolio IRR / Filtered IRR</strong> — annualized money-weighted return from dated buys, sells, fees, recorded dividends, and current holdings value; idle account cash is excluded. The card shows <strong>Unavailable</strong> instead of estimating when transaction shares, transfers, or dividend payment history do not fully reconcile. <strong>Manage exclusions</strong> lists the blocking tickers and lets you omit selected ones. Any resulting number is labeled <strong>Filtered IRR</strong> and discloses the percentage of current portfolio value excluded, because it measures only the documented subset—not the whole account.</li>
        <li><strong>Avg Yield on Cost / Current Yield</strong> — dividend yield based on cost basis vs current price.</li>
        <li><strong>Price Return / Tracker Total Return</strong> — transaction-aware selected-period returns excluding and including dividends. The Shared Performance Date Range above the cards controls both; 1D measures from the previous trading close.</li>
        <li><strong>Portfolio NAV Erosion</strong> — one card for the selected account: Strong NAV Erosion, Weak NAV Erosion, or No NAV Erosion, plus an evidence probability from 0–100%. Strong means verified persistent NAV shortfalls, or estimated covered-call eroders of at least 10% of current account value. Incomplete month or NAV evidence is shown as Insufficient evidence with no probability, not as No NAV Erosion. Use <strong>See holdings and how to get under 50%</strong> on the card for the implicated tickers and the trim path; 50% is the Strong-band floor of this evidence score, not a forecast. The details under the card separate price-based estimates from verified NAV.</li>
        <li><strong>S&amp;P 500</strong> — the current S&amp;P 500 index level with its day's change, as a market reference alongside your portfolio's returns.</li>
      </ul>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>DRIP$ and Cash$ Columns</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The holdings table includes two columns that split estimated monthly income by reinvestment status:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>DRIP$</strong> (blue) — the portion of monthly income being reinvested. This reflects shares held in accounts where DRIP is enabled for that ticker.</li>
        <li><strong>Cash$</strong> (amber) — the portion of monthly income <em>not</em> being reinvested. This reflects shares held in accounts where DRIP is off.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The split is calculated per-account, so if you hold a ticker in multiple accounts with different DRIP settings,
        only the shares in DRIP-enabled accounts contribute to the DRIP$ column. The amounts are proportional
        to the actual share count in each account.
      </p>
      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>How it works by view:</strong>
        <ul style={{ paddingLeft: '1.5rem', marginTop: '0.5rem', lineHeight: '1.8' }}>
          <li><strong>Individual accounts</strong> (e.g. IRA, Roth IRA) — uses that account's own DRIP flag. If DRIP is on, all income goes to DRIP$; if off, all goes to Cash$.</li>
          <li><strong>Owner</strong> — uses the DRIP flags from sub-accounts marked under the "Owner" column in Manage Portfolios. The income is split proportionally based on sub-account ratios.</li>
          <li><strong>Combined Portfolios</strong> — aggregates per-account income directly, splitting by each account's DRIP flag.</li>
        </ul>
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        To change a ticker's DRIP setting, go to the Holdings page and toggle the DRIP checkbox, or use
        the DRIP Matrix to manage DRIP across all accounts at once.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>How the DRIP checkbox is set.</strong> Each account&apos;s box follows the newest evidence: the Reinvest
        column of a broker positions file (Schwab), whether the account&apos;s latest payment was reinvested (a payment
        followed by a <code>[DRIP]</code> buy means on; a payment with no buy, from a broker file at least a few days
        older than the account&apos;s newest record, means off), or your own click. A box you tick by hand holds until a
        newer payment shows otherwise. Hover a box to see which evidence set it. Typed-in payments never change it.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        <strong>Owner.</strong> Owner&apos;s box is checked when <em>any</em> of its accounts reinvests, however many
        accounts it has. When only some do, a badge such as <strong>2/5</strong> sits next to the box, and hovering it lists
        every account with its shares and whether it reinvests. Clicking Owner&apos;s box (after you confirm) turns DRIP on
        or off in every account that holds the ticker. Owner&apos;s DRIP share count (the shares in the accounts that
        reinvest) is now kept in step automatically whenever Owner is reconciled.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Automatic DRIP Share Growth on Refresh</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        When prices &amp; dividends are refreshed, a holding with DRIP enabled can have its <strong>share count grow
        automatically</strong> — but whether that happens depends on the account type. This refresh runs <strong>every time
        you open the Dashboard</strong> (whenever you hold at least one position), so the update can happen on its own without
        pressing the Refresh button.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Self-tracked accounts</strong> — the refresh simulates reinvestment of every dividend paid since the
          holding's import/purchase date, buying fractional shares at each dividend's price, and <em>writes the grown share
          count back</em>. The total is always recomputed from the original base share count forward, so refreshing
          repeatedly never double-counts. Turning DRIP off rolls the quantity back down to the base share count.</li>
        <li><strong>Broker-managed accounts</strong> (portfolios flagged as broker / position-managed) — the refresh{' '}
          <em>deliberately does not grow the share count</em>. Your broker's imported position feed owns the share count, and
          reinvested shares/cash are rebuilt from the imported <code>[DRIP]</code> buy transactions instead. Prices,
          dividend-per-share, ex-div/pay dates, and income estimates still update from the market; only the share count is
          left to the broker feed (so it is never double-counted against your import).</li>
      </ul>
      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>How an account becomes broker-managed:</strong> importing a broker <em>positions / holdings</em> file — a
        current share-count snapshot such as a Schwab, Fidelity, or E*Trade positions export (or a Snowball holdings export)
        — flags the account as broker-managed automatically. Importing a <em>transactions</em> file (a buy/sell/dividend
        history) or the Owner Excel does <strong>not</strong>. Once set, the flag stays on — there is intentionally no toggle
        to switch an account back to self-tracked, because the broker's imported share count already includes every
        reinvested share, so re-simulating DRIP on top of it would double-count.
      </div>
      <div className="alert alert-warning" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Keep broker-managed accounts imported.</strong> Because refresh will not grow shares for a broker-managed
        account, if you stop importing from your broker for a while the share count <strong>freezes</strong> at the last
        import. Real DRIP purchases happening at your broker won't appear until you import again, so those holdings will
        progressively <em>understate</em> your true shares and value. Import on a regular cadence (e.g. weekly or monthly) to
        stay accurate. On these accounts the reinvested shares / cash figures are only a breakdown of the already-known
        share count — they never add to it.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Holdings overview</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Dashboard no longer duplicates the Holdings editor. After the equity curve, donut, and this week&apos;s
        pay, it shows the Snowball-style <strong>Holdings overview</strong> that used to live on CommonInfo.
        Edit lots, DRIP, and purchase details on <strong>Holdings</strong>. The overview is for reading the
        book and assigning a NAV benchmark per ticker.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9' }}>
        <li><strong>Value</strong> — current market value of the open holdings in the table after filters. Cash is excluded; that lives on the Dashboard <strong>Portfolio Value</strong> card. The lower line is cost basis.</li>
        <li><strong>Total profit</strong> — remaining-lot price G/L plus dividends received since the oldest remaining lot was bought plus realized G/L on trimmed shares of still-open tickers. The percent is versus invested/profit basis, not current value. Cash and fully sold tickers are excluded. This is not the Gains &amp; Losses <strong>Total Profit</strong> card: that one also counts tickers you have fully sold and every dividend ever recorded, so the two differ.</li>
        <li><strong>Passive income</strong> — estimated next-12-month dividends as a yield on open holdings value. It is a forward estimate, not income already received, and cash is not in the denominator. The lower line is the dollar estimate.</li>
        <li><strong>Common</strong> — ticker grade for the Shared Performance Date Range, shares, cost, value, forward dividends, yields, paid for itself, total profit, TR/Und, and NAV. A dash or N/A appears when the selected period cannot produce a grade.</li>
        <li><strong>General</strong> — open/sold status, category, prices, and NAV. TR/Und can be added from Columns.</li>
        <li><strong>Dividends</strong> — next pay date, ex-div, frequency, estimated income, and paid for itself. TR/Und can be added from Columns.</li>
        <li><strong>Returns</strong> — dividends received, paid for itself, capital gain, realized P&amp;L (ours), realized P&amp;L (all-time), and total profit. TR/Und can be added from Columns.</li>
        <li><strong>TR/Und</strong> — fund total return divided by its underlying&apos;s total return over the Shared Performance Date Range, both with distributions reinvested and on the same dates. Changing YTD, 1Y, 5Y, or another market window recomputes it. 100% means the fund matched its underlying (QQQI vs QQQ, for example). The subtitle names the underlying: the fund&apos;s documented exposure, such as SOXX for the semiconductor fund CHPY, not the NAV benchmark box, which is used only for a fund with no known underlying. The hover says how close a match it is (exact exposure, sector proxy, or broad context). When the underlying fell or rose less than 2%, a ratio would flip sign or explode, so the cell shows the gap in points instead: <strong>+6.8 pts</strong> means the fund returned 6.8 points more. If the ETF has not been around long enough for that window, the cell is <strong>N/A</strong> and the hover explains when its history starts. Blank for stocks, BDCs and mortgage REITs (companies, not funds tracking an underlying), skipped funds, and Open G/L. On by default in Common; use Columns to add it to General, Dividends, or Returns. This is not Capture Ratio, which is upside vs downside against SPY. A red <strong>&#9660; Over-distributing</strong> badge under the ratio means the fund paid out more than its total return over the range. Payouts = total return &minus; NAV change (published NAV when verified, otherwise market price), so paying out more than it earned is the same as its NAV ending lower. A small drop counts as break-even: the margin is a rate per year scaled to the range you are viewing (default 3 pts/yr, so 1.5 points on 6M, 3 on 1Y, 15 on 5Y, never below 1 point or one of the fund&apos;s payments, so an ex-dividend drop at either end of a short range does not count). Change it under <strong>Over-distribution threshold</strong> on the Dashboard or in Settings; the Dashboard panel previews which holdings would gain or lose the badge; 1&ndash;5 pts/yr is the accurate range, and 2&ndash;3 suits most income funds. A fund&apos;s NAV falls with its market whatever it pays out, so when the underlying fell and the fund&apos;s own total return kept up with it, a grey <strong>Fell with market</strong> note appears instead; a fund that did worse than its falling market stays red. These margins grow with the square root of the range (1 point over a year, 0.5 over 3M, 2.2 over 5Y), and keeping up also allows 5% of a big market fall. The hover gives the month-by-month count of months the fund paid out and its price still fell, (shown for context; it does not change the badge) and says what the NAV column found: it can disagree, because it asks whether the fund kept less capital than its reference after the same payouts, month after month, not whether it paid out more than it earned.</li>
        <li><strong>Realized P&amp;L: ours vs all-time</strong> — both use first-in-first-out lots and the same sales, and differ only in which sales count for a ticker you still own. <em>Ours</em> counts sales since your oldest remaining lot was bought, so lots you have already sold off, or an earlier position you sold out of before re-buying, are left out. <em>All-time</em> counts every sale of the ticker whichever lots are still open, which is how Snowball reports it, and its footer total covers tickers you still own only. Example: buy in January, sell everything in March at a loss, re-buy in June and still hold. Ours shows the June position only; all-time also carries the March loss. In Owner or an aggregate, each row adds up the accounts that hold the ticker, so it matches those accounts&apos; own pages; sales made in an account that has since sold out of the ticker are left out and listed in the hover. Hover a cell to see both numbers and the difference. Commissions sit inside our cost and are tracked separately by Snowball, so expect a few cents per sale. A sale whose cost cannot be established is counted in neither.</li>
        <li><strong>Paid for itself</strong> — distributions received on the position you hold now, counted from when its oldest remaining lot was bought, as a percent of original cost. 100% means dividends have paid back what you invested. Dividends from an earlier position you sold out of before buying back are not counted.</li>
        <li><strong>NAV</strong> — on every view. Auto / Test / Skip plus an optional benchmark box (QQQ, SPY, GLD, BTC-USD, or a composite). This is the Dashboard control that decides whether a ticker is NAV-tested and against what.</li>
        <li><strong>Ticker</strong> — click to open the holding modal. Edit the position on Holdings.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        Old bookmarks to CommonInfo now open the Dashboard holdings overview.
      </p>

      <p style={{ marginBottom: '0.75rem' }}>
        Per-holding grades, beta, Return vs Yield, DRIP dollars, and the rest of the old 40-column Dashboard
        spreadsheet now live on <strong>Holdings</strong>, which remains the editor.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Return vs. Yield (RvY)</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The <strong>RvY</strong> column answers a single question: is the total return on this holding exceeding what the yield alone would suggest, or is price erosion eating into the dividend income?
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>Good</strong> (green) — all-time total return % is greater than the yield. Price appreciation is adding value on top of the dividend income.</li>
        <li><strong>Poor</strong> (red) — yield is greater than total return. The position is paying income, but price decline is reducing the net result below what the yield implies.</li>
      </ul>
      <p style={{ marginBottom: '0.75rem' }}>
        The column header has a small toggle that switches the yield reference:
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.8', marginBottom: '1rem' }}>
        <li><strong>CYld (default)</strong> — uses the current annual yield based on today's market price. This is the stricter measure. When a stock's price drops, current yield rises (same dollar dividend, lower price denominator), making Good harder to achieve. It reflects what a buyer today would receive and does not allow an old cost basis to inflate the result.</li>
        <li><strong>YOC</strong> — uses yield on cost, based on your original purchase price. YOC is often higher than current yield for long-held positions and can show Good even when the current yield exceeds total return. This is useful for seeing whether dividends collected over the life of the position justify the original investment, but it can mask current-price erosion in high-income holdings.</li>
      </ul>
      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Why CYld is the default:</strong> For income-focused funds (covered call ETFs, high-yield payers), YOC can appear very high when the price has drifted lower, producing a Good reading even as NAV erodes. Current yield keeps the comparison anchored to today's reality and is consistent with what a new investor would experience.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>NAV Testing Controls</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The NAV column is designed for income funds where the distribution may be funded partly by option premium,
        leverage, return of capital, or other strategies that can pressure share price over time. It is not meant
        to penalize every normal stock or growth ETF for ordinary price movement.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '1rem' }}>
        <li><strong>Auto</strong> — the default. The app decides whether to test the holding using ticker lists and description/category keywords such as covered call, option income, enhanced income, YieldMax, leveraged, commodities, crypto, and similar income wrappers.</li>
        <li><strong>Test</strong> — forces the holding into the NAV erosion calculation even if Auto would skip it. Use this for newer or unusual income funds the app may not recognize yet.</li>
        <li><strong>Skip</strong> — excludes the holding from NAV erosion testing. Use this for ordinary stocks, growth ETFs, broad-market ETFs, or funds where NAV erosion is not the right lens.</li>
        <li><strong>Benchmark field</strong> — optional. Leave blank to use the app's automatic benchmark, or type a priceable ticker such as <code>SPY</code>, <code>QQQ</code>, <code>IWM</code>, <code>ITA</code>, <code>GLD</code>, <code>BTC-USD</code>, or a composite such as <code>BTC-USD+GLD</code>.</li>
      </ul>
      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>Benchmark rule of thumb:</strong> compare the income wrapper to the asset or sector it is trying to harvest.
        For example, a Nasdaq option-income fund often belongs against <code>QQQ</code>, an S&amp;P 500 option-income fund against
        <code>SPY</code>, a Russell 2000 fund against <code>IWM</code>, a defense income fund against <code>ITA</code>, a gold income fund
        against <code>GLD</code>, and a bitcoin income fund against <code>BTC-USD</code>. If the benchmark text is not a priceable
        ticker, the app marks it invalid instead of treating the NAV result as reliable.
      </div>
      <p style={{ marginBottom: '0.75rem' }}>
        When the NAV value is blank, the holding was either skipped by Auto/Skip, lacked enough market or distribution
        data, or has an invalid benchmark override. Hover the NAV cell for more context.
      </p>
      <p style={{ marginBottom: '0.75rem' }}>
        These controls live on the Dashboard holdings overview NAV column and update benchmark-gated Yield-Funding Coverage. They do not change raw e, d, or r.
        The NAV Erosion backtest and NAV Erosion Screener use the Dashboard&apos;s NAV assessment, including these Include and
        benchmark settings, so a fund shows the same NAV result on all three screens.
      </p>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Portfolio Value Over Time</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        Below the summary cards, an equity curve chart tracks your portfolio's total market value over time.
        Each data point is a NAV (Net Asset Value) snapshot — the sum of <code>shares × current price</code>
        across all holdings on that date. Once you have two or more snapshots, the chart draws a line; a single
        snapshot appears as a dot.
      </p>
      <ul style={{ paddingLeft: '1.5rem', lineHeight: '1.9', marginBottom: '1rem' }}>
        <li><strong>Record NAV button</strong> — click at any time to save today's portfolio value using the prices already refreshed on page load. No import required. The button records a snapshot for the active portfolio and, if it is a sub-portfolio, also records one for Owner automatically.</li>
        <li><strong>Import trigger</strong> — any holdings import (generic upload, broker positions, or broker transactions) automatically records a snapshot for the imported portfolio and Owner.</li>
        <li><strong>One snapshot per day</strong> — clicking the button or importing multiple times on the same day simply updates that day's value rather than creating duplicates.</li>
        <li><strong>Last point matches Portfolio Value</strong> — the latest session&apos;s point always shows the same figure as the Portfolio Value card, so the chart&apos;s Current label matches it, including overnight and on weekends. Hovering it says <em>Live value, not yet recorded</em> until the close is captured. After that, the card can still differ from the 4:00 PM close if Extended-Hours Prices is on, so the hover also shows the recorded close. Once the next session opens, that day&apos;s point goes back to its recorded close.</li>
        <li><strong>Automatic close</strong> — after 4:00 PM ET the app records the official close by itself. If the app was shut at the close, it is still recorded when you next open the app, as long as that is before the next market open, so Friday&apos;s close is picked up any time over the weekend. A close missed past that point stays missing, because the prices have moved on.</li>
        <li><strong>Date range</strong> — the chart follows the <strong>Shared Performance Date Range</strong> at the top of the Dashboard, so picking 1Y, 5Y, YTD, or a Custom range there also sets the chart. Each preset starts at the last value recorded on or before its start date, the same baseline the returns use. All Market and Open G/L show every recorded value. When the recorded values begin after the selected start (for example, a 1Y range on five months of snapshots), the chart subtitle says where the range starts and where the recorded values begin. Daily, Weekly, and Monthly still thin the points within that range.</li>
        <li><strong>Price Return / Total Return</strong> — Price Return plots each recorded value as-is. Total Return ends at the same current value, and shifts each earlier point by the money withdrawn from (or deposited to) the account after it, like an adjusted close. The rise from any point to today is then investment gain, dividends included. Broker-synced accounts already hold their dividends (reinvested as shares or sitting in cash), so only imported deposits, withdrawals, transfers, and IRA tax withholding adjust the line. Import the broker transaction history to capture them. For manually kept portfolios, paid dividends count as money that left, because the value there is just shares × price.</li>
        <li><strong>Accuracy</strong> — snapshots from the button and from imports use identical logic. Both reflect the prices currently stored in the database, which are refreshed from yfinance on each page load or import.</li>
      </ul>
      <div className="alert alert-info" style={{ marginTop: '0.5rem', marginBottom: '1rem' }}>
        <strong>How often should I snapshot?</strong> Monthly snapshots give a smooth long-term trend.
        Weekly or daily snapshots reveal drawdowns and recovery patterns. The <strong>Record NAV</strong> button
        makes it easy to capture a value on any day without running a full import.
      </div>

      <h3 style={{ color: 'var(--accent)', marginTop: '1.5rem', marginBottom: '0.5rem' }}>Upcoming Dividends</h3>
      <p style={{ marginBottom: '0.75rem' }}>
        The Dashboard&apos;s <strong>This week</strong> sidebar summarizes expected payments. Under
        <strong> Income and reinvestment</strong>, a one-week slice of the Dividend Calendar <strong>Month</strong> view
        shows expected pay dates for the current Monday–Sunday. Each day uses the same ticker chips
        as the full month calendar: estimated payment, yield, and a confirmed or estimated pay-date
        marker. The week total is the sum of those expected payments. Open the Month calendar from
        the link in the header to see the rest of the month. Bank holidays are labeled on the day,
        because a payment due then arrives on the next business day.
      </p>
    </div>
  )
}

# Portfolio Tracking Client v1.37.24

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac, including everything merged since v1.37.23. The **Dashboard** has been rebuilt around what matters most for an income portfolio: four headline cards, your income against last year, the value chart with its own time frames, a **Needs attention** list beside it, and this week's expected dividends, with everything else in sections you can open and close. The Windows app now **updates itself**, and Windows shows a **desktop notification** when a new Action Center alert appears. New pages: **Macro History**, **Commodities**, **Cash Flow Calendar** and **Health of Data**. New tabs: **Distribution Health**, **Income Change Analyzer**, **Stress Test**, **Options Positioning** and **Fear & Greed**. The Action Center gains **My Rules**, your own alert thresholds. The Macro Regime Dashboard adds confidence ranges to its forecasts and long-history recession and credit charts.

## Before you update

- **Install this version by hand once.** Automatic updates are new in this release, so a copy on v1.37.23 or earlier cannot fetch it on its own. Download the installer below and run it over your current copy. From v1.37.24 on, the Windows app updates itself.
- **Your data is kept.** The installer leaves your database where it is, normally `%APPDATA%\Portfolio Tracking Client\portfolio.db`. On first launch the app brings the database up to date in numbered steps that each run once and are undone if they fail. To be extra careful, close the app and copy that file somewhere safe before installing.
- **Macs** keep installing by hand: download the installer for your Mac below.

## New: Automatic updates (Windows)

The installed Windows app checks GitHub for a newer release 15 seconds after it starts and every 6 hours while it runs. A new version downloads in the background, and when it's ready the app offers **Restart now** or **Later**. Later installs it the next time you quit. The app stops its backend before installing, so nothing is mid-write. Only the parts of the installer that changed are downloaded once you have a previous installer cached.

Every installer is now built only from code whose tests pass: the test suite, lint, unit tests and a build run on every change, and the release stops if any of them fail. The installer also starts itself on a fresh database before it is published.

## New: The Dashboard, rebuilt

The Dashboard used to open on six headline cards, four of them return percentages, and a long date-range panel, with your income about two screens down. The first screen now shows:

**Header.** Your account and holdings count, when prices were last updated, and a compact date range: **1M, 3M, YTD, 1Y, All Market**, with a **More…** menu for 1D, 7D, 6M, 2Y–10Y, Open G/L and Custom. The ⓘ beside it explains how ranges are measured.

**Four headline cards**

- **Portfolio Value**, with today's change underneath and your cash balance.
- **Est. Annual Income**: the next 12 months on the Dividend Calendar, the monthly figure and current yield, plus **what you received in the last 12 months and how it compares with the year before**. If you have entered expenses on Cash Flow & Sustainability, it also says what share of your monthly expenses your income covers.
- **Total Return** for the selected range, with the price-only return underneath for comparison. The open-lot versions are under Performance details.
- **This month's income**: received so far plus what is still scheduled, and the share reinvested.

**Portfolio Value Over Time** now has its own time frames: **YTD, 6M, 1Y, 2Y, 3Y, 4Y, 5Y and Max** (up to 20 years). Only time frames your recorded history covers are shown, so a portfolio with seven months of values sees 6M and Max but not 1Y. The chart opens on **1Y**, or on Max until a year is recorded, and remembers your choice. The recorded values now fill the chart's width instead of leaving empty space at each end. It no longer follows the date range at the top of the page; the headline cards still do. **Record NAV**, **Backfill History** and **Repair Chart** have moved into a **Chart data tools** fold-out under the chart. Backfill History is how to extend the chart back before your first recorded value.

**Beside the chart**

- **Needs attention** lists the top Action Center items, plus a note when your open positions are well below what you paid for them. Click an item to read its full detail and get a button for the next step. **ETF closure risk** opens the closure details further down the page, and NAV items take you to the NAV assessment; other items open the page that deals with them. **All →** opens the full Action Center.
- **This week**: the dividends expected this week, from how many payments, and the three largest.
- **Markets**: the S&P 500 with its day and year-to-date change, and buttons for Market Snapshot, News, Risk Consensus and Index Options Walls, which used to sit in the header.

**Sections below.** Everything else is in four sections you open and close by clicking their header. A closed section still shows its key numbers in the header, so you can tell whether it is worth opening, and each section remembers whether you left it open.

- **Income and reinvestment** (open to start): a new **Income vs last year** card, lifetime and year-to-date income, yields, what is and isn't reinvested, and the week's dividend calendar.
- **Performance details**: open-lot and tracker returns, IRR and the accounting notes.
- **Risk and grade**: Portfolio Grade, beta, account alpha, the risk ratios, a new **Top 5 Holdings** card showing how concentrated the portfolio is, ETF closure risk, the NAV assessment and the guides.
- **Allocation and holdings**: the allocation donut and category table, your watchlist and the holdings table.

**Income vs last year** compares dividends received in the last 12 complete months with the same months a year earlier, month by month in a bar chart, with the totals and the change. Only accounts whose imported dividend history reaches back two full years are compared, so a recently imported account never looks like income growth; any account left out is named under the chart with the date its history starts. Payments after an account's last broker import are filled from the app's own estimates and labeled as such. Growth includes income from money you added and from reinvested distributions, not only payout raises.

The banner about out-of-date broker imports no longer sits at the top of the page: the Action Center reports stale imports, and they appear in Needs attention.

## New: Desktop notifications

When a new alert appears in the Action Center for the selected portfolio, such as a payout cut, a fund turning Uncovered or a My Rules threshold being crossed, Windows shows a notification, even while the app is minimized. It is a plain message that fades on its own; clicking it opens the Action Center. The app checks a minute after launch and every 15 minutes. Each alert is announced once (again only if it has been gone for 3 days), a portfolio's existing alerts are recorded silently the first time, more than 3 at once become one summary, and nothing is announced while the Action Center is open. **Settings** offers Warnings only (the default), Warnings and Information, or Off, and a test notification.

## New: My Rules in the Action Center

The Action Center's **My Rules** tab lets you set your own alerts for a portfolio or a combined view, each with its own priority:

- **Holding weight** above a percentage of the portfolio
- **Share of monthly income** from one holding above a percentage
- **Portfolio monthly income** below an amount
- **Latest distribution cut** larger than a percentage
- **ETF assets** below an amount (closure risk)
- **CEF discount to NAV** wider than a percentage
- **Portfolio NAV erosion** (1 year) at or above a level

Rules can be paused or snoozed. A triggered rule appears in the Action Center, on the Dashboard's Needs attention list and as a desktop notification.

## New: Market ticker banner

An optional scrolling strip across the top of the Dashboard shows the S&P 500, QQQ and Russell 2000, then oil, natural gas, metals, grains and sugar, each with today's change and the change over the past year. It is off by default: turn it on in **Settings → Appearance**. Add, remove, rename, regroup and reorder tickers from the banner's edit button or from Settings; a new ticker is checked for a price before it is added.

## New: Macro History

**Markets → Macro History** gives the long view from FRED in six sections: rates, credit, inflation, the economy, liquidity and financial conditions (21 series). Each card shows the latest reading, its full range, the 1-year change, and the 10, 20 and 50-year averages with today's distance from each, over a chart of monthly averages. Time-frame buttons (1Y to All) apply to every chart in a section and are remembered, and charts zoom by dragging. One section is open at a time. It uses your FRED key, keeps each series for 12 hours and falls back to the last good copy if FRED can't be reached.

## New: Commodities

**Markets → Commodities** covers seventeen commodities in six sections: energy, precious metals, industrial metals, grains, softs and livestock. A row of names at the top jumps straight to a card. Each card lists today's futures prices by market with 6-month to 10-year changes, the 10, 20 and 50-year averages, and a chart. History comes from the World Bank's monthly "Pink Sheet" back to 1960, refreshed at most every three days; today's prices come from Yahoo futures.

## New: Health of Data

**Admin → Health of Data** checks whether your numbers can be trusted today: prices and dividends for the selected portfolio against the latest trading session, the status of each data provider, the market and news feeds, the Macro Regime Dashboard sources (allowing for weekends and weekly reports), and your saved history. It also counts **Yahoo requests by feature**, so you can see what is using your Yahoo allowance. Prices and other market data are now checked less often after the market closes.

## New: Cash Flow Calendar

**Portfolio → Cash Flow Calendar** plays today's cash forward day by day for 90 days, through unpaid bills, scheduled income and dividends paid in cash, and flags days that fall below a minimum you choose. Each day reads like a receipt: the previous day's close, plus deposits, minus bills, equals the closing cash. Try a delayed deposit or an unexpected expense without changing your saved plan. Bills leave cash on their **Pay by** date rather than their due date.

## New in Distributions

**Distribution Health tab.** For every option-income fund and closed-end fund you hold, whether the distribution is being earned or paid out of capital: the trailing-year payout change, its record of cuts (funds that change their payout every time are marked variable), how well total return covers the payout over 1 year and the longest window available, the estimated share paid from capital, and a **Covered / Watch / Uncovered** call with reasons. For CEFs it adds the discount, UNII and managed-distribution details, and the **return of capital the fund itself reported** in its Section 19(a) notices over the last 12 months. Every column sorts, the CEF details column sorts by discount, UNII or managed distribution, and the headers stay in view while you scroll. Funds younger than 90 days say how many days of prices they have. A fund whose status gets worse appears in the Action Center ("moved from Watch to Uncovered").

**Income Change Analyzer tab.** What changed your estimated monthly income: an interactive waterfall from starting to ending income, broken into its causes, with each ticker's payout and share history and the trades and reinvestments behind it.

## New: Stress Test (Diversification)

**Diversification → Stress Test** shows what your holdings' value and income would do if the 2007–09, 2020 or 2022 S&P 500 fall happened again, or a market move you choose. Each holding uses its own price change in that fall when it traded then; otherwise its beta to the S&P 500 over 3 years of weekly returns; younger funds use their registered NAV reference, and holdings with no price data are left unchanged. Option-income funds' income moves with their price and with option premiums, which rise when volatility spikes; distribution and dividend changes for other holdings are editable, and every default is labeled as an assumption. Every column sorts, and Source sorts by how solid each estimate is. The Income Floor stress test links here for a market-crash scenario.

## New: Options Positioning

**Options → Options Positioning** (also the **Index Options Walls** button on the Dashboard) reads the option market for SPY, QQQ, IWM and DIA:

- The **put wall** and **call wall**: the strikes with the largest concentration of put gamma below the price and call gamma above it, likely areas of support and resistance, with how much they moved since the previous session.
- A gamma-by-strike chart with net gamma exposure, the gamma flip and a five-session expected range from implied volatility.
- Two wall charts, **gamma walls** and **open-interest walls**, each shown as floor, price and ceiling with a suggested action and how long each wall is good for (the expiration by which half its weight expires).
- An **outlook** vote from trend, breadth, liquidity, the VIX and the walls, with a daily history saved after each US close and a scorecard of how the bullish and bearish calls did one and five sessions later. A second scorecard shows which kind of wall has held better.

It is also under **Macro Regime Dashboard → Market internals**, and has an illustrated guide.

## Macro Regime Dashboard

- **Fear & Greed tab** (Market internals): CNN's Fear & Greed Index with a gauge comparing today with the previous close, a week, a month and a year ago, a one-year timeline, and the seven indicators behind the score, with an illustrated guide.
- **Regime forecasts show their uncertainty.** Each projected probability on Regime Quadrants has a 95% range, and the most-likely line says how often each regime comes out on top.
- **Band check.** Each logged prediction now stores its range, and a panel checks how often the regime that actually followed fell inside it. Past weeks are replayed so the check has results straight away instead of after two months.
- **Long-run regime mix**: each regime's long-run share and typical length of stay, with ranges.
- **Asset Class Performance** is now measured from history (QQQ, DBC, GLD, TLT, XLP, with SPY for reference) instead of fixed ratings: the annualized next-week return in each regime with its range, volatility and share of weeks up.
- **Regime backtest on first-published data**: choose "As first published" to rebuild the economic map from each month's original FRED release rather than revised data.
- **Macro Pulse** adds long-history **recession signals** (the 10-year minus 3-month and 10-year minus 2-year yield curves, and copper versus gold since 1960) and **credit and financial stress** (high-yield spread, St. Louis Fed stress index and Chicago Fed NFCI), each with 10, 20 and 50-year averages, a state badge and a plain-language reading.
- **Breadth** adds a long view of small versus large caps (IWM against SPY since 2000).

## Improvements and fixes

- **ETF closure risk** now uses saved fund quotes, so established ETFs missing from the fund catalog are rated too.
- **Annual payers** such as SILJ project one payment a year on the Dividend Calendar, at the issuer's amount and pay date, even when an older weekly holding of a similar fund is on record.
- **Stock and ETF Analysis**: the popup is wider, and the Off High guide and its label line up beyond the last candle.
- **Dashboard shortcuts** to News and Risk Consensus, and both pages link back. The Options Positioning button now reads **Index Options Walls**.
- **Help** is updated, with new illustrated sections for the rebuilt Dashboard, desktop notifications, Fear & Greed, Options Positioning and more.

## Behind the scenes

- The backend is reorganized into about 90 smaller modules, one per feature, with no change in behavior. The Dashboard's code is split into smaller pieces the same way.
- Database changes are now numbered steps that run once at startup, in order, each undone if it fails. This release adds six.

---

*Educational information only. Not financial, investment, or trading advice.*

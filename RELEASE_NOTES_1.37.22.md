# Portfolio Tracking Client v1.37.22

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac, including the updates merged since v1.37.21. The headline is the **Macro Regime Dashboard**, which grows from six tabs to thirteen: Risk Consensus, Macro Pulse, Orca, VIX, Breadth, Liquidity and Fundamentals are new, with a verdict strip across the top. Risk grades on the Dashboard now show their work, the Dashboard's income cards follow the dividend calendar, and Cash Flow & Sustainability gains take-home pay, an essentials-only view and bill tracking. Thanks to Sean Scott for six contributions in this release: Dividend Analysis on aggregates, pay-month projections, the weekly dividend summary and payout yield specials.

## Before you update

- **Bonds now import.** E\*TRADE, Schwab, Fidelity, Shear Group and template files used to drop bond rows. They now come in under each bond's CUSIP, so your next import may add bonds that were missing before.
- **Performance periods count back from the last market day.** On weekends and holidays, 7D, 1M, YTD, 1Y and the other preset periods used to start a day or two later than the comparers do. They now match, so weekend figures may differ slightly from what you saw before. Weekday results are unchanged.
- **The app records market data in the background while it is open.** After each market close it saves daily breadth readings and each Macro dashboard tab's verdict, to build a history for backtesting.
- One-time database updates add tables for one-time distributions, Macro dashboard verdicts and Risk Consensus votes, and a Medicare column for cash-flow income.

## New: see how a grade is calculated

Click a holding's grade in the Dashboard holdings table, or the **Portfolio Grade** card, to open its breakdown. It follows the calculation from start to finish:

- **The formula.** How the letter comes from a 0–100 score, how the score is a weighted average of the risk ratios, and the band rules that turn each ratio into a 0–100 sub-score, for ratios where higher is better and where lower is better.
- **Step 1: each ratio from daily prices.** Sharpe, Sortino, Calmar, Omega, Ulcer Index, Max Drawdown and Downside Capture, each shown as its formula and then with this window's numbers filled in:
  - the average and standard deviation of daily returns, and the daily risk-free rate;
  - the drawdown's peak and trough prices, with their dates;
  - the average return on SPY's up and down days, and how many of each.
- **Step 2: score each ratio.** A table with each ratio's value, its Excellent / Good / Fair / Poor bands from Settings, the band it fell in, the sub-score calculation, its weight, and sub-score × weight.
- **Step 3: combine.** The weighted sum written out term by term and divided by the total weight, then rounded to the score.
- **Step 4: the letter.** The A+ to F cutoff ladder with the grade highlighted, why the score lands there, and how many points would reach the next letter.

The **Portfolio Grade** breakdown also covers Capture Ratio, Diversification (effective holdings) and Diversification Ratio. A table lists each holding's weight and daily volatility, so the diversification figures can be checked too. The portfolio is graded as one fund: $1 invested in your holdings at their current value weights, compounded daily.

Grades that are not a normal score explain themselves:

- **N/A** says why the holding was not graded, such as too few daily closes in the selected window. An N/A is never counted as a failing grade.
- **An automatic F** names the rule that set it, such as a last price below $1.00 or a price that never moved.
- A ratio that could not be measured, or whose weight is 0 in Settings, is listed but greyed out with the reason. The remaining weights share its part of the score, and the breakdown says so. NAV Health shows as not part of the Dashboard grade.

**Copy calculation** copies all of the steps as tab-separated text, ready to paste into a spreadsheet and redo the math there.

The breakdown is built by the same code that assigns the grade, so the two always agree. It follows the period selected for the grades, and your bands, weights and cutoffs from Settings.

## Macro Regime Dashboard

**Finding your way around:**

- The 13 tabs are grouped under **Market read** (Conditions, Quadrants, Risk Consensus, Macro Pulse, Orca), **Market internals** (VIX, Breadth, Liquidity) and **Your portfolio** (Exposure, Tilts, Income Benchmark, Classifications, Fundamentals).
- A **verdict strip** above the tabs shows each market tab's latest reading, how long it has held, and what it replaced if it changed in the last five sessions. Click a badge to open that tab.
- Verdict changes from the past week appear in the **Action Center**, flagged for review when the new reading is a negative one.
- The page remembers the open tab, and the fund open on Breadth, so a reload or bookmark returns you there.
- A **Data health** button shows whether each data source is current, stale or failed, the Tiingo, Yahoo and FRED connections, and the records saved for backtesting.
- More tickers open the full Stock and ETF Analysis chart in a window: Breadth's country, region and cross-asset rows, Macro Pulse's asset cards, the Fundamentals detail card, and holdings on Exposure and Classifications.

**New tabs:**

- **Risk Consensus:**
  - Combines six weekly readings into Risk-On, Neutral or Risk-Off: a 16-indicator scorecard, two statistical regime models, a market quadrant rule, hedged high-yield credit and the app's own Regime Quadrants.
  - **Which rules have worked** replays each rule using only data known at the time and scores it against later S&P 500 returns: sell-offs caught early, late or missed, false alarms, and a timing test against buy-and-hold.
  - The first load takes about 20 seconds. Later loads reuse the week's results.
- **Macro Pulse:**
  - Growth and inflation regime by month, with a 24-month history.
  - Trend cards for SPY, GLD and Bitcoin.
  - A weekly market-priced cross-check of growth and inflation.
  - Rates and the yield curve: yields and slopes with their history, real yield, term premium and MOVE. A built-in guide explains how to read the curve and why inversion matters.
- **Orca:** market regime readings from credit spreads, high-yield bonds and Treasury yields, as raw daily readings or confirmed over 10 sessions. A backtest scores each rule against S&P 500 drawdowns of 10% or more. A monthly PMI and core CPI check is included.
- **VIX:** the volatility term structure now and a day, week and month ago, levels and ratios against their history, volatility premium, S&P 500 option skew, CBOE SKEW and VVIX.
- **Breadth:**
  - S&P 500 participation, sector medians and divergences, futures positioning, put/call ratios, global markets and the dollar.
  - Sector tiles show 6-month and 1-year changes too. Click a sector or index tile to open its chart and its 20 largest holdings, with market cap, P/E, yield, 52-week range and trend. Holdings you own are marked.
- **Liquidity:** stablecoin supply against Bitcoin, Bitcoin's returns by supply trend since 2018, and Fed liquidity measures.
- **Fundamentals:** a watchlist of up to 30 stocks with valuation, growth, margin, leverage and dividend measures, plus analyst estimates and yearly revenue, EPS and dividend charts. Add stocks straight from Breadth's holdings table with **+ watch**.

**Regime Quadrants:**

- Growth and inflation are scored by direction (accelerating or slowing) instead of level, so low unemployment no longer reads as growth-up while growth is slowing. A score is positive only while the measure is actually accelerating.
- Headline inflation uses CPI and core CPI. Breakevens, oil and gasoline are now leading signals that tilt the forecast instead of moving the headline.
- A new **Economic Data Map** plots the economic readings monthly since 2001. The market map is renamed **Market Price Map**, and every card is tagged as economic data or market prices.
- **Signal Strength** rates each map Strong, Moderate or Weak, with a when-to-act verdict. A **backtest** shows how holding each quadrant's favored asset would have done against equal weight and SPY. Its drawdowns now count losses from the first week.
- A "How to read this page" panel, and Help rewritten to match.
- Fixed the page failing with "Insufficient data" when Tiingo is enabled.

## Dashboard

- **Est. Monthly Income** now totals every payment the dividend calendar expects over the next 12 months and divides by 12. It uses declared amounts and real pay dates, so a cut payout shows at once, and weekly and quarterly payers count correctly. Est. Annual Income, Current Yield and the reinvested cards use the same total.
- The current month's **Income**, **Reinvested** and **% Reinvested** cards follow the calendar's whole month: cash received plus payments still to come. They no longer show $0.00 early in a month, and cash from a fund sold this month still counts.
- Risk ratio cards show two decimals, so a real zero reads 0.00 instead of looking like missing data.

## Dividends and income

- **One-time distributions:** tick **One-time distribution** in a holding's edit dialog for a fund whose payment won't repeat. The app suggests it when Div/Share is 15% or more of the price. Forward income, the calendar, the Action Center and every projection stop counting the fund, and income already received is kept. Flagged holdings show a 1x badge.
- The dividend calendar counts a declared special distribution once, instead of repeating it in every month of the following year.
- A fund that pays a small special a few days before each regular distribution, such as OTF, no longer shows on the dividend calendar every week. The short gap between the two payments was read as a weekly schedule, so the quarterly payment was repeated every week. These funds now show once per cycle, on their regular pay date, and the Dashboard's income cards count them correctly.
- A fund that pays on the same day of the month is projected on that day. A chance pattern no longer moves it: two of OTF's payments on the 15th fell on a third Wednesday, which moved April's payment to the 21st.
- **Dividend Analysis** works on aggregates, combining each ticker across the member accounts. Category picks clear when you switch accounts. A non-payer shows no dividends instead of $0. *(Sean Scott)*
- Holdings without an imported pay schedule are projected into the months they actually pay, taken from their latest payment, instead of spread evenly over the year. *(Sean Scott)*
- Dividend History's weekly summary treats the current week as partial on Sundays too. *(Sean Scott)*
- **Distributions analyzer:** a year-end special or a payout listed twice no longer inflates the annualized yield range. *(Sean Scott)* Specials appear on the payout yield chart as separate points, at their share of the price.
- Dividend Growth starts at a fund's first full year of payments. Young funds such as COWS and HCOW no longer show growth measured from their first two payments.

## Cash Flow & Sustainability

- Income entries take an estimated tax rate and a Medicare deduction per payment. The Medicare field is on by default for Social Security, Railroad Retirement and pensions, where premiums are withheld, and can be switched on for others. The tables show after-tax and take-home amounts, and tax is figured after Medicare is taken out.
- **All expenses / Essentials only** switches the summary, the coverage answer, the look-ahead and the sustainability test.
- A **Next 12 months** panel shows essential and non-essential spending against after-tax income, months that fall short, and average spending by category. A note explains where the chart's numbers come from.
- A **Runway** tile: portfolio plus cash reserve, measured against the typical monthly gap.
- **Missed bills:** once a bill has a recorded payment, later unpaid due dates in the last 90 days are listed, and can be marked paid from History.
- Tables sort by any column or by rows you drag into order, remembered per plan. Each table has per-month amounts and a totals row.
- When copying an expense to other portfolios, the portfolio list folds away and you can remove portfolios you never use from it.
- Edit scrolls to the right editor, for income as well as expenses. Social Security entries without a yearly increase get a reminder.

## Performance and comparers

- Distributions in Total Return and Gains & Losses are counted by ex-date, using broker amounts where recorded and market data for payments still on the way.
- A holding owned continuously keeps its full history after a partial sale, so From First Trade starts at the right date.
- 1D and 5D returns end at the official close, including early-close days and thinly traded funds.
- Compare ETFs averages (YTD, 1Y and others) start from the close before each window, matching the charts.
- Price + Divs lines leave out a dividend that belongs to the day before the window, and start cleanly at the first date shown.
- Percentages and returns keep more precision before display, so labels no longer read 0.01% low.
- The comparer ticker list is sorted alphabetically.
- The Stock and ETF Analysis chart grows to fill tall windows when few panes are shown.

## Consolidation Analysis and Correlation

- **Overlap Map:**
  - Clusters are named for what the funds track (Gold, Bitcoin, S&P 500, Semiconductors…) and sorted largest first.
  - Each fund shows shares held and its 1-year total return. **BEST** marks the cluster's top performer.
  - The Simulate button names the fund to buy, and a menu offers the rest ranked by 1-year return. Results survive a trip to the simulator.
- The simulator compares both funds over the same trading dates, with total return including reinvested distributions.
- **Correlation Matrix** can compare the current portfolio's holdings in one click, and names any ticker it could not price.

## Holdings, imports and options

- Bonds import under their CUSIP, priced from your broker's trades and positions, and matured or called bonds close as sales (see Before you update).
- **Transaction History flags a missing sale.** Shares that were bought but never sold, in an account that no longer holds them, used to be labelled "Closed position". They showed up neither in Holdings nor in realized gains. This happens when a closed position's history is deleted, which also deletes the broker's sale, and only the older buys are imported again. These rows now read **No sale on file**, and a banner lists each one with an **Add sale** button. Transaction imports report them too. To fix one, re-import the broker transactions file that has the sale, or add the sale.
- **Specific Lots** has an **All** checkbox to sell a whole lot without typing its share count.
- The **General Option Scanner** shows each result's expected move to expiration and where each strike sits against it, shaded on the P/L chart.
- Fixed the scanner's Strategy dropdown sliding under the Run Scan button.
- The four NAV assessment boxes explain in a hover popup what put a fund in each one.

## Help and desktop packaging

- New Help pages for Risk Consensus, Macro Pulse and Orca. Help is updated for Regime Quadrants and Cash Flow & Sustainability.

## Installers

- Windows PC: signed x64 `.exe` installer.
- macOS Intel: x64 `.dmg` installer.
- macOS Apple Silicon: arm64 `.dmg` installer.

Mac installers are not notarized by Apple; first launch may require Open Anyway in System Settings > Privacy & Security.

**Changes since the last release:** https://github.com/pressj01/portfolio-Tracking-client/compare/v1.37.21...v1.37.22

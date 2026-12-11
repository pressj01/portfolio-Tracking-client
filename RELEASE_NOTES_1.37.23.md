# Portfolio Tracking Client v1.37.23

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac, including the updates merged since v1.37.22. A new Market Snapshot page, opened from the Dashboard, shows how the whole market is doing today at a glance, and a new **Your Financial News** page gathers today's headlines from major newswires, the Fed and the SEC, with stories about your holdings and watchlist flagged. Both are in a new **Markets** menu. Distributions has a new Distribution Changes tab that shows which of your funds raised or cut their payout over any period, and how closely payouts have followed price. Four Distributions tabs can now leave out tickers you choose and holdings you no longer own, the Risk Consensus tab charts the stock market above its weekly votes, and a new **Trend Overlay** tab on the Macro Regime Dashboard turns the growth/inflation regime and each ETF's trend into a position guide, with 20 years of statistics on how well each regime method has worked. The Dashboard holdings table can now show how much each holding has moved today, and share-class tickers written with a dot, such as BRK.B, now get a price.

## New: Market Snapshot

A **Market Snapshot** button at the top right of the Dashboard (also **Markets → Market Snapshot**) opens today's market at a glance:

- **Major indexes:** S&P 500, Nasdaq 100 (QQQ), Dow Jones, Russell 2000 and the equal-weight S&P 500 (RSP).
- **Volatility, rates & dollar:** the VIX, the 10-year Treasury yield (its change shown in basis points) and the US dollar index.
- **Metals, energy & crypto:** gold, silver, copper and crude oil (front-month futures) and Bitcoin.
- **S&P 500 sectors:** all 11 sector funds, plus a chart ranking them by today's change.

A **Today** line sums it up: the S&P 500's change, how many sectors are up, the best and worst sector, and the VIX. Each tile shows the latest price and its change since yesterday's close, a line of today's prices every 5 minutes with yesterday's close dashed across it (point at it for the price at that time), and a bar showing where the price sits in today's range. Click any tile or sector name to open its full Stock and ETF Analysis chart.

The page shows whether the market is open and refreshes itself every minute while it is, and every five minutes otherwise. All 24 prices come from Yahoo Finance in one request, so the change is always today's even when Tiingo is your price source.

## New: Your Financial News

**Markets → Your Financial News** is a news page in the style of a trading terminal: black background, amber text, and dense rows of headlines you can work through from the keyboard.

**Where the headlines come from**

- **Newswires:** CNBC (top news and economy), MarketWatch, Seeking Alpha and Investing.com.
- **Policy:** Federal Reserve and SEC press releases.
- **Your tickers:** a Yahoo Finance news feed for each of your 25 largest holdings and your first 15 watchlist tickers, for the portfolio selected at the top of the app.

The same story from two sources is shown once. A headline that names one of your tickers is tagged with it: amber for a holding, blue for a watchlist ticker, and a ★ marks stories about something you own. All sources are free and need no API key. Many smaller funds have no Yahoo news, so their feeds are often empty.

**The screen**

- **Price strip:** the indexes, VIX, 10-year yield, dollar, metals, oil and Bitcoin from Market Snapshot. Click one for its chart.
- **Command line:** type a ticker, such as **SCHD**, for its news (it works for tickers you don't own too), **SCHD GP** for its chart, **MY**, **WL**, **MKT**, **ECON** or **POL** to switch groups, **R** to refresh, or **HELP** for the full list.
- **Tabs:** All News, My Holdings, Watchlist, Markets, Economy, and Fed & SEC, each with its number of headlines. A **Filter** box narrows the list by words.
- **Story:** the selected headline with its source, time and the feed's short summary, an **Open article** button that opens the publisher's page in your browser, and a **Chart** button for its first ticker.
- **Your tickers in the news:** your holdings and watchlist tickers ranked by how many headlines name them. Click one to see only its news.
- **Sources:** whether each source answered and how many headlines it sent.

**Keys:** J / ↓ and K / ↑ move through the headlines, Enter opens the article, G charts the story's ticker, 1–6 switch tabs, / jumps to the filter, : to the command line, and Esc clears the ticker and filter.

The page checks for new headlines every 2 minutes, and new ones flash when they arrive. In a narrow window or a Split View pane the panels stack into one column. **Market Snapshot** has moved from Analysis into the same Markets menu, and each page links to the other.

If you have arranged your menus in Menu Control, the new Markets menu is added at the end of the top bar; drag it where you want it in **Admin → Menu Control**.

## New: Distribution Changes tab

Distributions has a new tab, **Distribution Changes**, between Distribution Analyzer and Portfolio Income. It shows each fund's current payout and how it has changed, for the selected portfolio or a Portfolio Builder model.

**Choosing what to see**

- **Period:** 30 days, 90 days, 6 months, year to date, 1 year, 3 years, or a custom range.
- **Show:** all funds, or only those raised, cut or unchanged.
- **Based on:** judge each fund by its **latest change** or by its **net change over the period**. A fund can be cut 40% over the period and then raised 5% last week: raised on its latest change, cut on net. The filter, the counts and the red or green row markers all follow this choice.
- **Ignore changes under:** treat small moves as unchanged (1% by default), since funds with variable payouts move a little almost every month.
- **By fund** lists one row per fund. **Every change** lists each raise and cut on its own, newest first.
- **Compare other funds:** add tickers you do not own, as on the Distribution Analyzer.

Your choices of period, threshold, basis, layout and price move are remembered.

**The table**

- **Current payout**, its ex-date, its **distribution rate** (the payout × payments per year, per share) and the **current distribution %** (that rate ÷ the latest closing price).
- **Latest change**, for example "Cut -7.7% · $0.4561 on Nov 25", with the payout before it.
- **Net over period:** the current payout against the one in effect when the period began.
- **1-yr change:** the current payout against the one a year earlier, in percent and dollars per share, whatever period is selected.
- **Raises / cuts:** how many of each in the period.
- **Income impact / yr:** what the net change means for your income on your current shares, in dollars and as a percent.

Each regular payout is compared with the regular payout before it. Special distributions, such as year-end capital gains, are left out, so a December special no longer makes January look like a cut. When a fund changes how often it pays, for example from quarterly to monthly, it is compared at its annual rate (payout × payments per year) instead of per payment. Funds that have never paid a distribution are named in a note below the table instead of getting a row of dashes.

**Cards**

- **Raised, Cut and Unchanged** counts for the period.
- **Annual income impact:** the change in your annual distribution income from payout changes in the period, in dollars and as a percent.
- **Payout vs price:** how much your distribution income has moved when prices moved. Type a price move (5% by default) to see how much your income has come down when prices fell that much, and how much it has gone up when they rose. Falls and rises are shown separately, because many funds cut quickly when their price falls but raise slowly when it recovers. It is measured from the last 2 years of each fund's payout changes against its price changes over roughly 3-month spans, weighted by your income from each fund. A fund that sets its payout as a percent of NAV comes out near one for one; a fund with a fixed payout comes out near zero. It uses market price, which for an ETF tracks NAV closely; for a closed-end fund it also reflects the discount or premium. These are historical patterns, not forecasts.

**Charts**

- **Annual distribution income:** below the table, what your current shares would earn in a year at the payouts in effect on each date of the period, so raises and cuts show as steps.
- **Payout vs price:** each fund's payouts against its daily closing price, with specials marked, so you can see whether a cut followed price or NAV erosion. Each chart also states how the fund's payout has historically moved with its price. Tickers in the table are links: in By fund, clicking one opens its chart under the row; in Every change, it switches the chart below the table to that fund. You can also pick any fund from the chart's Fund list.

## New: Choose which holdings count on Distributions

Monthly Income, Distribution Analyzer, Portfolio Income and Income Floor have a new bar at the top that sets which holdings they count. Distribution Changes and the DRIP Ledger are not affected.

- **Include / exclude holdings** opens a grid with a checkbox for every income ticker. Untick a ticker to leave its distributions out of the four tabs: their tables, charts, cards and totals, including the yearly, lifetime and past-30-day figures. **Find ticker** narrows the grid, and **Exclude all** / **Include all** act on every ticker shown.
- Tickers you have switched off are listed on the bar. Click one to bring it back, or choose **Include all**.
- Funds you add with **Compare other funds** on the Analyzer are always shown.
- Your choices are saved separately for each portfolio and each Portfolio Builder model, and switching a ticker on or off is instant: the page does not reload its data.

**Holdings you no longer own** are now left out of all four tabs by default: their payments, their share of the yearly and lifetime income, and their realized gains. A note names the ones that paid in the selected year. Tick **Include holdings I no longer own**, at the right of the bar, to count them again; they then appear in the grid marked *sold*, so you can still switch them off one at a time. This replaces the "Show holdings I no longer own" box that was on Monthly Income only, and it is the same remembered setting as the DRIP Ledger's box.

## New: Market chart on Risk Consensus

On **Analysis → Macro Regime Dashboard → Risk Consensus**, the **Last 3 years, week by week** strip now has a chart of the stock market above the model votes, drawn on exactly the same week columns. Look straight down from any week to see what every model said then, and which ones turned before a sell-off or back near the low.

- **Solid white line: S&P 500.** **Dashed blue line: equal-weight S&P 500 (RSP),** which shows how the average stock did. Both are shown as the % change since the first week on the strip, so they start together at 0%.
- **Shaded bands: S&P 500 sell-offs of 10% or more,** from the peak to the lowest weekly close, labeled with their depth ("so far" while one is still under way). These are the same sell-offs that **Which rules have worked** scores the models against.
- **Orange dashed line, "down 10%":** the first week the S&P 500 closed 10% below its peak. **Grey dotted line, "low":** the week of the lowest close. Both run down through every row of votes, and a tag says when they fall in the same week.
- A **How to read it** note explains the idea: a model that turned red before the orange line got you out before the S&P 500 was down 10%, and one that turned green soon after the grey line got you back in near the low.
- **Hover any week** on the chart or the strip to outline its column and see the date, both index levels, whether it was inside a sell-off, and every model's vote.

**Every row is now explained.** Point at a row's name (marked ⓘ) for what it measures and what its colors mean. The rows have clearer names and three labeled groups:

- **His 4 models, then the 2 this app adds:** Hidden Markov model and Jump model (marked *hindsight*), Market quadrant rule (ORCA-based) and Hedged HYG credit, then Scorecard and App regime (marked *in your 6 only*).
- **Combined votes:** **His Blend (his 4 models, layered)** and **Your Consensus (all 6 models, averaged)**. Their descriptions explain how each is worked out: the Blend in layers (risk-off if Hedged HYG credit or the Jump model says so, caution if the Market quadrant rule or the Hidden Markov model does), the Consensus as an equal average with ±0.33 bands.
- **Context, not votes, and the real-time readings the votes use:** S&P 500 stocks above their 200-day average, the weekly market quadrant, SPX dealer gamma (not collected), and the real-time Hidden Markov and Jump model readings.

## New: Trend Overlay tab

**Analysis → Macro Regime Dashboard → Trend Overlay** is a position guide for about 50 ETFs: US sectors, equity factors, countries, bonds, commodities, currencies, bitcoin and ether. It combines two readings.

**The market regime.** Eleven market indicators vote on whether growth and inflation are speeding up or slowing down, which places the market in one of four quadrants: Goldilocks, Reflation, Stagflation or Deflation.

- **Growth indicators:** the S&P 500, discretionary vs. staples, industrials vs. utilities, copper vs. gold, high yield vs. Treasurys, and small vs. large caps.
- **Inflation indicators:** TIPS vs. Treasurys, commodities, energy vs. the S&P 500, Treasury yields and copper.

Each box shows the share of indicators confirming that quadrant. A new quadrant has to lead for 5 sessions in a row before it takes over, and a **Pending** line shows its progress. A strip shows the regime each week for the last two years.

**Each ETF's trend.** A volatility-adjusted momentum score averages the 1-, 3- and 6-month moves, each measured against the fund's own volatility, so a bond fund and bitcoin are judged on the same scale. At +0.5 or above the trend is bullish, at −0.5 or below bearish, and in between neutral.

**The position.**

- **Long or Short · Max** when the trend agrees with the direction the regime expects for that kind of asset.
- **Half** when the trend is neutral. Equities and crypto never take half shorts.
- **No position** when the trend and the regime disagree, or the regime has no view.

Each row also shows the 3-month change, the trend score, the 14-day RSI and the date the position started. A panel lists every position that changed in the last 10 sessions. The regime also appears in the dashboard's verdict strip, so you can see how long it has held.

**Accuracy over time.** The lower half of the tab tests 20 years of history:

- **Which regime call is most accurate:** the tab's own regime, the Regime Quadrants **Market Price Map** and its **Economic Data Map**, all scored on the same weeks. Each shows how often its quadrant's favored asset beat the other three, compared with the 25% chance would give and with always picking the most frequent winner. A z score shows whether the edge is more than luck, and there are hit rates by year and over the trailing 52 weeks.
- **Does combining regime and trend help:** the full overlay against trend only, regime only and buy and hold, long-only or long/short. Shows return, volatility, Sharpe, worst drawdown, how often each is right, returns by year, and what each kind of position went on to do the next month.
- **One ETF at a time:** the same four rules on any single fund.

Choose a 1-, 4- or 13-week horizon for the regime scores. The Economic Data Map needs your FRED key. Everything is built from Yahoo Finance daily closes and rebuilt at most once an hour. The backtests ignore trading costs and taxes, and they describe the past only.

Two collapsed panels on the tab, **How to read this tab** and **What these methods are, and how they are scored**, explain each part in place.

## New: Day change columns

The Dashboard holdings table has two new columns. They are off by default: open **Columns** in any view (Common, General, Dividends or Returns), tick them, and they appear beside Current value.

- **Day change $:** how far the share price has moved today, live price minus yesterday's close, per share. The line below shows what that move means for your position (the change × shares held).
- **Day change %:** today's move as a percent of yesterday's close.

Both are shown in green or red, and either column can be sorted to put today's biggest movers at the top. Hover a cell to see the live price, the previous close and the time of the last trade. The totals row shows the dollar move of all visible holdings today, and that move as a percent of their value at yesterday's close. Sold rows show a dash.

Prices refresh every 30 seconds while the market is open and every 5 minutes outside market hours. The app fetches them only while one of the columns is turned on, and pauses while its window is hidden. All your tickers are fetched together, one Yahoo request per 50 tickers, so a large portfolio does not trip Yahoo's rate limits.

## Fixes

- **Dashboard card values stay inside their cards.** On a wide window up to 13 cards share a row and shrink to their narrowest, and large values such as a six-figure **Lifetime Income** or **Account Alpha** ran past the card's edge and were cut off. Each card's number is now sized to fit its card: short values like the risk ratios stay full size, and only long ones shrink, just enough to fit.
- **Rebalancing Tilts no longer suggests penny stocks.** On the Macro Regime Dashboard's Rebalancing Tilts tab, a holding priced at a fraction of a cent could be listed among the tickers to add to or trim. Holdings priced under $1 are now left out of every suggestion, the same line the comparison tool uses for penny stocks. They still count in your exposure percentages.
- **"Today" now means today when Tiingo is your price source.** Tiingo's daily prices only arrive after the close, so with Tiingo turned on, price history stopped at yesterday all through the trading day. Anything comparing the latest close with the one before showed yesterday's move: on the Macro Regime Dashboard's Breadth tab, the sector and index tiles showed small gains on a day the market fell about 2%. During the session the app now adds today's live bar from Yahoo for those tickers, in one request, while the rest of the history still comes from Tiingo. Before the open, on weekends and holidays, and once Tiingo has the day's close, nothing changes. Daily changes include dividends, so on a fund's ex-dividend day the 1D figure can differ a little from the price change a quote screen shows.
- **IQQI's weekly distributions update on their own.** When Quantify Funds has not yet posted an IQQI payout, the app now fills it in from the distributions declared on Nasdaq, IQQI's listing exchange, so the next ex-date, pay date and amount appear without waiting. A manual amount you entered for the previous week's payment no longer blocks a newly declared one: it gives way once a later payout is declared, unless you also pinned the dates.
- **Payments whose date has passed are no longer called "projected".** Monthly Income could show orange *Projected* income in a finished month, such as November. These are estimated payments whose pay date has passed but that no import has confirmed yet, usually because that account has not been imported since; they were most likely paid. They are now labeled **Not yet imported** on Monthly Income and Income Floor, the checkbox is **Include payments not yet imported**, and a note explains them. The account's next transactions import replaces them with the broker's figures.
- **Two special distributions a few months apart are both recognized as specials.** A fund that paid capital-gains specials close together, such as BST in September and December, had each special hide the other, so one could be treated as a regular payout. That inflated the fund's yield range on the Distribution Analyzer and showed a large raise on the new Distribution Changes tab. Both are now treated as specials.
- **Price tags no longer overlap on a log-scale chart.** On a Stock and ETF Analysis chart set to **Log** with **% Levels** or support and resistance turned on, the tags at the right edge for the price and the moving averages could sit on top of each other, for example the SMA 50 tag hidden behind the price tag. The axis was stretched to fit the level lines, but the tags were spaced as if it showed only the candles. A log chart now uses the same price range as a linear one, so the tags, the % level labels and the pattern labels are spaced for the axis as drawn. As on a linear chart, the **Y↑ / Y↓** padding settings now apply on a log chart too.
- **Share classes written with a dot or a space now get a price.** Tickers such as BRK.B, BF.B, HEI.A or BRK B used to find no price on Yahoo, which writes them with a hyphen (BRK-B). The app now asks Yahoo for the hyphen form wherever it fetches prices. Your stored tickers are not renamed. Exchange suffixes keep their dot, so PGDC.V (TSX Venture), VOD.L and SHOP.TO price as before.

## Help

- **Settings help now explains the FRED API key.** A new **FRED Economic Data (API Key)** section in Help → Settings explains:
  - how to get a free key from FRED;
  - how to test it and save it in **Settings → FRED Economic Data**. Testing doesn't save the key, and a key FRED rejects is never stored;
  - what the masked saved key means, how to replace or remove it, and what to check if FRED rejects a key;
  - which Macro Regime Dashboard features need the key: the Regime tab's FRED indicators, Risk Consensus, Macro Pulse and Liquidity. Everything else keeps working without one.

  The section includes a screenshot of the FRED Economic Data card.
- The opening of the Settings help now lists all of the page's cards, including the Tiingo and FRED key cards, price freshness and display currency.
- **Distributions help covers every tab, with a screenshot of each.** Help → Distributions used to describe only model testing and the DRIP Ledger. It now has a section for each of the six tabs, explaining their controls, cards, charts and tables:
  - Monthly Income
  - Distribution Analyzer
  - Distribution Changes (new in this release)
  - Portfolio Income
  - Income Floor
  - DRIP Ledger

  A new **Choosing which holdings count** section, with two screenshots, explains the include / exclude bar and **Include holdings I no longer own**. Each tab's section says how they affect it, and the Monthly Income, Distribution Analyzer, Portfolio Income and Income Floor screenshots show the bar and the new labels.

- **Risk Consensus help shows the whole screen.** Help → Risk Consensus now has a picture of each part of the tab: the consensus headline with His 4-model Blend, All models together, the Scorecard, Hidden Markov model and Jump model cards, Context, the weekly strip with its market chart, and Which rules have worked. It explains each line, band and tag on the new chart, how to read it against the votes, the three groups of rows, and what His Blend and Your Consensus mean.

- **New Market Snapshot help.** Help → Dashboard → Market Snapshot explains each part of the page and how to read a tile, with screenshots.

- **New Trend Overlay help.** Help → Portfolio Diagnostics → Trend Overlay explains the regime panel and its 11 indicators, the trend score, every table column, how positions are set, and the bucket map for each regime. It compares the Trend Overlay regime, the Market Price Map and the Economic Data Map side by side, and explains how each accuracy statistic is worked out, with screenshots of every part of the tab. The Macro Regime Dashboard help lists Trend Overlay as Tab 9.

## Installers

- Windows PC: signed x64 `.exe` installer.
- macOS Intel: x64 `.dmg` installer.
- macOS Apple Silicon: arm64 `.dmg` installer.

Mac installers are not notarized by Apple; first launch may require Open Anyway in System Settings > Privacy & Security.

**Changes since the last release:** https://github.com/pressj01/portfolio-Tracking-client/compare/v1.37.22...v1.37.23

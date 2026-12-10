# Portfolio Tracking Client v1.37.23

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac, including the updates merged since v1.37.22. Distributions has a new Distribution Changes tab that shows which of your funds raised or cut their payout over any period, and how closely payouts have followed price. Four Distributions tabs can now leave out tickers you choose and holdings you no longer own. The Dashboard holdings table can now show how much each holding has moved today, and share-class tickers written with a dot, such as BRK.B, now get a price.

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

## New: Day change columns

The Dashboard holdings table has two new columns. They are off by default: open **Columns** in any view (Common, General, Dividends or Returns), tick them, and they appear beside Current value.

- **Day change $:** how far the share price has moved today, live price minus yesterday's close, per share. The line below shows what that move means for your position (the change × shares held).
- **Day change %:** today's move as a percent of yesterday's close.

Both are shown in green or red, and either column can be sorted to put today's biggest movers at the top. Hover a cell to see the live price, the previous close and the time of the last trade. The totals row shows the dollar move of all visible holdings today, and that move as a percent of their value at yesterday's close. Sold rows show a dash.

Prices refresh every 30 seconds while the market is open and every 5 minutes outside market hours. The app fetches them only while one of the columns is turned on, and pauses while its window is hidden. All your tickers are fetched together, one Yahoo request per 50 tickers, so a large portfolio does not trip Yahoo's rate limits.

## Fixes

- **Payments whose date has passed are no longer called "projected".** Monthly Income could show orange *Projected* income in a finished month, such as November. These are estimated payments whose pay date has passed but that no import has confirmed yet, usually because that account has not been imported since; they were most likely paid. They are now labeled **Not yet imported** on Monthly Income and Income Floor, the checkbox is **Include payments not yet imported**, and a note explains them. The account's next transactions import replaces them with the broker's figures.
- **Two special distributions a few months apart are both recognized as specials.** A fund that paid capital-gains specials close together, such as BST in September and December, had each special hide the other, so one could be treated as a regular payout. That inflated the fund's yield range on the Distribution Analyzer and showed a large raise on the new Distribution Changes tab. Both are now treated as specials.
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

## Installers

- Windows PC: signed x64 `.exe` installer.
- macOS Intel: x64 `.dmg` installer.
- macOS Apple Silicon: arm64 `.dmg` installer.

Mac installers are not notarized by Apple; first launch may require Open Anyway in System Settings > Privacy & Security.

**Changes since the last release:** https://github.com/pressj01/portfolio-Tracking-client/compare/v1.37.22...v1.37.23

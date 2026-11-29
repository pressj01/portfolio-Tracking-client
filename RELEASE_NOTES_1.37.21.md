# Portfolio Tracking Client v1.37.21

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac, including the updates merged since v1.37.20. The headline is the new **Distributions** screen: payment history, payout yields, where your income comes from, your income floor and DRIP results, all in one place. Thanks to Sean Scott for eleven contributions in this release: the API lock, new Fidelity 401(k) and RBC imports, Records Check, and fixes for aggregates, price refreshes and Schwab dividends.

## Before you update

- **The app's local API now answers only the app.** Each launch makes a private token that the app adds to its own requests, so other web pages open in your browser can no longer read or change your portfolio. Scripts that called the API directly need the `X-Portfolio-Token` header. A copy run from source writes the token to `.backend-token` beside its database.
- **Two one-time repairs run on the first launch** and back up the database first:
  - Tickers stored with a slash are renamed so their pages open again (Schwab's BRK/B becomes BRKB, BF/B becomes BF-B).
  - Schwab cash return of capital, special dividends and short-term capital gains move from account activity into dividend history, so they count in income totals.
- Web links now open in your browser instead of an app window.

## New: Distributions screen

Open it from **Portfolio → Distributions**. It works on any account, on Owner, and on aggregates. Five tabs:

- **Monthly Income:**
  - Cards for year-to-date income, the average and best completed month, and the current month so far.
  - A month-by-month chart of the year's payments, with confirmed payments and projections awaiting broker confirmation shown apart.
  - An **Income by holding** table with each holding's payments per month and its year total.
  - Pick the year, filter by ticker or fund name, and choose whether to count projections. Holdings you no longer own are hidden unless you ask for them, and the page says what they paid.
- **Distribution Analyzer:**
  - Each fund's historical payout yield range: low, average, median, high, latest and trailing 12 months.
  - The average yield when the price fell vs when it rose, the price change and the payout trend.
  - A chart of the yield range, and each payment's yield over time.
  - Add any fund to compare. Funds you don't hold are always charted and marked.
- **Portfolio Income:**
  - Each holding's contribution to income, from trailing 12-month payments and the latest payout annualized on today's shares.
  - Run-rate yield on cost.
  - Holdings grouped by category.
  - Recorded income and realized gains by year.
- **Income Floor:**
  - Monthly distributions against the income your Cash Flow & Sustainability plan needs, with tax-aware targets.
  - Mark holdings as core or satellite (category names containing "Core" or "Satellite" are picked up for you).
  - See how much of the floor core income covers each month.
  - Stress-test what happens if a major payer cuts its distribution by 50% or 100%.
- **DRIP Ledger:**
  - Shares bought by reinvesting, the income those shares pay, their value and the share price, from your broker's records.
  - **Is DRIP worth it?** gives a verdict for every holding: reinvesting vs taking the cash. It compares current, bull, bear and flat markets, with a cash return and date range you can set.
  - Hover any result for the payouts and values behind it.

Tick **Test a Portfolio Builder model** to run every tab on a model portfolio instead of your account. The model's income is figured from each fund's real distribution history.

## Portfolio Builder

- Set an income target as a yield or $ per month, then **Balance to target**, with a max per holding and whole-share option.
- Starting balance, editable rows, a running total, and **Scale holdings** to fill the balance.
- Total return, max drawdown and beta cards. Weight optimization modes, each with Undo. Seed a model from an account's holdings.
- Import a Builder export (Excel or CSV, USD or CAD) as a new model.
- Models from every account are listed. The Dividend Calculator can load one with **From Builder**.
- Reinvestment Impact replays real DRIP records, runs on Builder models, and explains each figure on hover.

## Stock & ETF Analysis and comparers

- % levels (presets, ±5%, and custom upside/downside), support and resistance toggles with color pickers and distance from the close, and a support- or resistance-only view. Labels sit beside the chart, not over the bars.
- **Off High** is measured from the highest close. A Hi/Lo toggle labels the period's high and low.
- Automatic chart pattern detection, and candlestick pattern hunting with odds.
- The Technical tab follows Yahoo's live price, with price and moving-average tags. Zoom is kept while it updates.
- Compare ETFs, Compare Stocks and the Analysis Returns tab share one chart toolbar:
  - a metric menu and saved comparisons;
  - downloads to Excel, CSV, Google Sheets or an image;
  - 1D and 5D intraday periods, plus 3Y and 10Y on Returns.
- Yield on Cost names the tickers it can't chart, and why.
- Fixed overlapping chart labels, and clarified the dividend-adjusted price.

## Imports and records

- **Fidelity NetBenefits 401(k)** transaction history imports under Fidelity (Transactions). Funds named without tickers get a ticker box, and the choices are remembered for the next file. A template is included.
- **RBC Direct Investing** holdings and account activity import. Toronto symbols get a suggested US listing, offered only when the prices agree. Templates are included.
- **Records Check** on the Import page lists months with nothing on file, dividend payments that never arrived, and estimates no broker import has replaced yet.
- Schwab BRK/B and other slash share classes import instead of being skipped, and can be edited, renamed and researched. A Schwab and a Fidelity account both hold Berkshire as BRKB.
- Schwab qualified cash dividends and reinvested dividends are recognized for every holding.
- A positions file dated today imports its holdings by default. An older one still defaults to Record NAV only.
- Owner is updated right after a single account's broker positions import.
- Uploaded files are saved under safe names inside the uploads folder.

## Dividends and income

- The Dividend Calendar month view totals each week.
- Owner's Dividend History sums its linked accounts. MIN, MAX and AVERAGE use completed weeks, months or years only.
- One-off special distributions are left out of income estimates.
- ISSB, ISBG and IQQI distributions and AUM come from the issuer's site, with Yahoo as fallback.

## Aggregates, charts and categories

- Aggregate views combine their accounts' categories by name, instead of showing Owner's.
- Backfill History and Repair Chart:
  - work on aggregates, on Owner when it combines accounts, and on broker-position portfolios;
  - value money-market funds at $1.00 and funds with no Yahoo history from their own trade prices;
  - say why when they can't run.
- The Categories page shows share counts. The Holdings screen can assign sub-categories.

## Reliability

- A price refresh no longer holds the database while it waits on Yahoo, which caused "Database is busy" errors elsewhere in the app.
- A spinner shows for every wait: one in the corner while the app waits on its backend, and one beside each busy label such as "Saving…".

## Help and desktop packaging

- Help updated for the new imports, Records Check, Distributions, Portfolio Builder, Stock & ETF Analysis and the shared chart toolbar, with new screenshots.
- Increment the application, in-app Help version, installer metadata, and release tag to 1.37.21.

## Installers

- Windows PC: signed x64 `.exe` installer.
- macOS Intel: x64 `.dmg` installer.
- macOS Apple Silicon: arm64 `.dmg` installer.

Mac installers are not notarized by Apple; first launch may require Open Anyway in System Settings > Privacy & Security.

**Changes since the last release:** https://github.com/pressj01/portfolio-Tracking-client/compare/v1.37.20...v1.37.21

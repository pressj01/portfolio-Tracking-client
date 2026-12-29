# Portfolio Tracking Client v1.37.26

Desktop installers for Windows PC, Intel Mac, and Apple Silicon Mac, including everything merged since v1.37.25. This is a large release. Two new hub pages, **Income health** and **Performance**, gather the questions about your income and your returns into one place each. New planning tools let you try a change before you make it: the **What-If Sandbox**, **How does my account change if I buy this?**, the **Portfolio Replacement Analyzer** and the **Income Stress Test & Cash Runway**. Options gains an **Assignment Calendar**, the Dashboard shows what changed **since your last visit**, and **Privacy Mode** hides your figures for screenshots and screen sharing.

## Before you update

- **Windows** copies on v1.37.24 or later update themselves: the app offers **Restart now** or **Later** once the update has downloaded. Copies on v1.37.23 or earlier must install this version by hand once.
- **Your data is kept.** The installer leaves your database where it is, normally `%APPDATA%\Portfolio Tracking Client\portfolio.db`.
- **Macs** keep installing by hand: download the installer for your Mac below.
- **Pages have moved.** Growth, Total Return, Gains & Losses and the Portfolio Time Machine are now tabs of **Performance**. The income-safety tabs of Distributions, and the Income tab of Diversification, are now tabs of **Income health**. Old links and bookmarks open the matching tab.

## New: Income health

Portfolio → **Income health** asks whether your income is safe. Each tab answers one question:

- **Income Quality** — an income-weighted score for the portfolio, built from Dividend Reliability, Distribution Health, the NAV finding and the DRIP study, with Strong, Monitor, Elevated risk and High risk bands and a month-by-month history.
- **Sustainability Timeline** — month by month, whether each fund's price held up after its payouts.
- **Income at Risk** — Mild, Moderate or Severe cuts by quality band, with the income left and any shortfall against your monthly spending.
- **Income Concentration** — where the income comes from, by holding, issuer, underlying index, strategy, sector, covered-call exposure or payment frequency.
- **Distribution Health**, **Dividend Reliability** and **Forecast Accuracy** move here from Distributions. Reliability scores no longer count a payout twice or misread a fund's schedule, and Forecast Accuracy scores the calendar forecast and the trailing-year rate side by side.

Distributions keeps the payment records: Monthly Income, Distribution Analyzer, Distribution Changes, Income Change Analyzer, Portfolio Income, Income Floor and the DRIP Ledger.

## New: Performance

Portfolio → **Performance** has seven tabs that share one account selector and one date range: **Dollars**, **Vs market**, **Total return**, **Attribution**, **Opportunity cost**, **Gains & losses** and **Time machine**.

- **Attribution** shows why the account's value changed over the range: deposits, withdrawals, taxes withheld, distributions, interest, option profits and the market.
- **Opportunity cost** shows how the same deposits and withdrawals would have done in a single fund or a blend you choose.
- **Time machine** rebuilds your holdings, value, allocation, income forecast and cost basis as of a past date, and compares two dates.

## New planning tools

- **Portfolio What-If Sandbox** (Analysis → Planning & Optimization) — combine sales, purchases and reinvestment changes, keep a cash reserve, and compare income, quality, concentration and a stress loss before and after. Scenarios can be saved.
- **How does my account change if I buy this?** — up to five purchases with new money or cash distributions already in the account, checked against your **My Rules** limits, with the sector and asset-class shift.
- **Portfolio Replacement Analyzer** — replace a position with one or several funds and compare income, yield, NAV trend, coverage, overlap, risk and the estimated realized gain or loss on the sale.
- **Income Stress Test & Cash Runway** — send a payout cut, market drop or extra expense to the Cash Flow Calendar and see how long cash lasts.
- **Monthly Portfolio Report** — a month's review: value, performance, income, payout changes, options results and expense coverage.
- **Investment Decision Journal** — record why you bought, sold or replaced something, and review the outcome at 30, 90, 180 and 365 days.
- Every planning screen now takes income from the Dividend Calendar's next twelve months, so the figures agree from screen to screen.

## Options

- **Assignment Calendar** (Options) — open positions by account and expiration, put commitments against available cash, shares pledged to calls, ex-dividend dates, and positions that expire together. Its warnings also appear in the Action Center.

## Dashboard and Action Center

- **Since your last visit** — what changed in value, estimated income, payout announcements, Distribution Health, allocation limits and option expirations since you last opened the Dashboard.
- **Income dependency** cards show how much of your income comes from your top holdings.
- **Investment thesis monitoring** in the Action Center, with severity levels for distribution coverage.

## Privacy Mode

The **Privacy** button in the top bar hides account names, dollar amounts and share counts, and optionally tickers, fund names and percentages, including in chart tooltips. The gear beside it chooses what is hidden. It is meant for screenshots and screen sharing; exports and typed notes are not changed.

## Ask Your Portfolio

- **ChatGPT and Grok** join Claude, each with your own API key.
- **Conversations are saved** and can be reopened or deleted; a reopened conversation continues on the model that answered it.
- Optional **Search the web** for each assistant.
- Answers use the cost basis you selected and each account's own categories. The Help topic explains what it costs.

## Markets and research

- **Market Snapshot** adds S&P 500, Nasdaq 100 and Russell 2000 futures, global markets, more yields, credit, energy and Ethereum. The intraday chart fills its width and shows times.
- **Commodities** adds a 1-day change column.
- **Stock Valuation** gains **Fair Value**: a 12-month target, scenario intrinsic value and a price cone.
- **Holdings** flags funds that pay out more than they earn with the **TR/Und** badge; the over-distribution threshold is adjustable.
- **Alpha Vantage** can be added as a backup data source in Settings, and fills statement rows Yahoo leaves out.

## Imports and data

- **Funds exported by CUSIP** are filed under their ticker and priced, including holdings already stored under a CUSIP.
- **A renamed fund's history** is counted once, and YTD dividends come from the recorded payments.
- **Broker payments win over estimates**, and an estimate of a payment already recorded is skipped.
- **Schwab files for another portfolio's account** are refused instead of imported into the wrong portfolio.
- **Backups are verified**, and a restore shows a preview before it replaces your database.

## Fixes

- **Quarterly payers** were sometimes counted three times instead of four in the calendar's next twelve months around year-end.
- **Month-end payments** projected for a month stay in that month.
- **Monthly Portfolio Report** rankings no longer drop holdings or rank noisy payouts.
- **Chart hover boxes** show signed, rounded returns.
- **Cash Flow** reads no longer hold the database write lock, which could make other saves wait.

## Faster

- **Startup** fetches pay dates and price histories in parallel and keeps them between runs; charts load after the first screen.
- **Settings** loads each card as it scrolls into view, and the **Dashboard** reads holdings once.
- **Health of Data** can save privacy-filtered diagnostics as CSV or JSON, and explains each warning.

## Help

- **New screenshots** for the Income health and Performance tabs, Daily, Weekly & Monthly Payments, Fund Definitions, Income Growth, Macro Pulse, Orca, the Stock Checklist, the What-If Sandbox, How does my account change if I buy this?, Export, the Command Palette and the Dashboard.
- **New sections** for Income Quality, the Sustainability Timeline, Income at Risk and Opportunity cost, and a **Privacy Mode** topic.
- **Every Help topic is searchable** from the Help page and the command palette.

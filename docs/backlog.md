# Backlog: things to work on later

Follow-ups that were suggested but not built yet. Pick one, do it on its own,
and delete or tick it here when it ships.

Sources: the regime-forecast review behind the uncertainty bands (shipped in
`d09a316`, "Add 95% credible bands to the Quad regime projections") and that
session's own findings. The older product review from August 2026 lives
separately in [improvement-suggestions.md](improvement-suggestions.md).

The [December 16 recommendations](portfolio-improvements-2026-12-16.md)
cover ten additions, starting with Income Forecast Accuracy. All ten are on
master (checked 2026-12-29): Income Forecast Accuracy, Portfolio Replacement
Analyzer, Income Stress Test & Cash Runway, Monthly Portfolio Report,
Investment Decision Journal, Options Assignment Calendar, "Since your last
visit" on the Dashboard, Dividend Reliability, Privacy Mode and the Portfolio
Time Machine.

The [December 14 portfolio improvement proposals](portfolio-improvements-2026-12-14.md)
cover income changes, personal alerts, cash timing, a decision journal and options assignment.
All five are on master (checked 2026-12-29): Income Change Analyzer, Portfolio
Guardrails (Action Center → My Rules), Cash Flow Calendar, Investment Decision
Journal and Options Assignment Calendar.

## Regime model (Macro Regime Dashboard → Regime Quadrants)

- [x] **Log the band ranges with each prediction, then check calibration.**
  Done: `regime_predictions` stores `lo_q*`/`hi_q*`, and a Band check under
  the Brier scores compares each quad's realized share with the range its
  bands allow (`band_check` in `backend/regime_uncertainty.py`, 8 scored
  predictions per horizon minimum). Still to do: once months of checks have
  built up, see whether misses cluster, and revisit L = 2 if they do.

- [x] **Stationary distribution and dwell-time intervals.** Done: the
  Historical Regime Distribution cards show the long-run share and typical
  stay per quad with 95% bands, plus observed spells (`long_run_stats` in
  `backend/regime_uncertainty.py`, `long_run` in the quadrant response).

- [x] **Regime-conditional asset stats.** Done: the Asset Class table shows
  measured next-week returns (annualized, with range, volatility, hit rate
  and weeks) per market quad, ranked within each quad
  (`asset_stats_by_quadrant` in `backend/regime_backtest.py`,
  `GET /api/macro/quadrant/asset-stats`). `QUADRANT_ASSET_TILTS` still feeds
  the headline tilts and narrative; the rule of thumb shows in cell tooltips.

- [x] **Walk-forward backtest on ALFRED vintage data.** Done: the regime
  backtest has an "Economic data: As first published (ALFRED)" option that
  rebuilds the FRED map from first-release values (`output_type=4`), scored
  by the same shared helpers as the headline. Not done: full vintage-by-vintage
  reconstruction (each month as revised up to that date) and Z-scores scaled
  on an expanding window instead of the full history.

## Income and risk

- [x] **Distribution-health dashboard for covered-call funds and CEFs.**
  Done: the Distribution Health tab of Portfolio → Distributions
  (`backend/distribution_health.py`, `GET /api/distribution-health`).
  Coverage, estimated capital paid out, payout change and cuts, CEF
  discount/UNII/managed distribution, status and income by status. Still
  estimated: return of capital (Section 19 notices aren't loaded).

- [x] **Drawdown and implied-volatility stress scenarios.** Done: the Stress
  Test tab of Analysis → Portfolio Diagnostics → Diversification
  (`backend/stress_scenarios.py`,
  `POST /api/stress-test`). Replays 2007–09, 2020 and 2022 (own history, or
  beta × S&P), or a custom move; income via editable dividend, CEF and
  option-premium assumptions. Not done: cash balances, and a path-based
  IV model (the premium change is a single assumption).

## Platform

- [ ] **Schwab sync (skipped for now).** Pull positions and transactions from
  Schwab directly instead of importing files. Needs an app registered on
  Schwab's Developer Portal (App Key, Secret, callback URL) and a browser
  sign-in about every 7 days when the refresh token expires.

- [x] **Versioned migrations (instead of Alembic).** Done:
  `backend/schema_migrations.py`, a small runner in plain sqlite3 (Alembic
  would have added SQLAlchemy to the installer for this alone). Numbered
  steps run once, in order, each in a savepoint, recorded in the
  `schema_migrations` table; version 1 is the baseline that
  `ensure_tables_exist` builds. New schema changes go there.

- [x] **SQLite file in the user app-data folder.** Closed: the installed app
  already keeps `portfolio.db` in `%APPDATA%/Portfolio Tracking Client`
  (`PORTFOLIO_DB_DIR`). Running the backend directly keeps using
  `backend/portfolio.db` on purpose: that is the live dev database, while the
  app-data copy on a dev machine is a different, mostly empty one.

## Further suggestions (2026-12-12)

From building and checking the features above on a real portfolio. Suggested
first: 1, 5 and 8.

### Make the new features more accurate

- [x] **1. Better crash estimates for young funds in the Stress Test.** Done
  (`beec13a`, then a fix): a holding without its own crash history or beta
  uses the underlying recorded in `nav_reference_registry.json` (its crash
  move, else its beta); covered-call references keep 60% of a gain and the
  full loss. The fix applies the registry to every holding, not only those the
  name-based classifier already called option income. Assumed beta 1 is left
  for holdings, or references, too new to measure.

- [x] **2. Judge young funds on Distribution Health.** Done (`beec13a`, then a
  fix): funds under a year old are measured since their first close, labelled
  with the day count, once they have at least 90 days of prices. The fix also
  finds option-income funds the name-based classifier missed ("Options
  Income", "Premium Income", covered-call strategies in the registry), via
  `_income_fund_kind`, shared with the Stress Test.

- [x] **3. Include cash in the Stress Test.** Done (`beec13a`): account cash
  is in the totals, read like the Dashboard's (owner rollups included), and
  money-market holdings count as cash equivalents.

- [x] **4. Fill the Band check from history.** Done: `backend/regime_replay.py`
  replays every week from five years into the history, from the labels known
  that week, with its band, once per `REPLAY_VERSION`, in the background on a
  Regime Quadrants load. Rows carry `source = 'replay'` (schema migration 3);
  Brier scores read live rows only. Market-only: the FRED, credit, curve and
  sentiment tilts can't be replayed. Second check on L = 2: on the dev data,
  779 replayed weeks put all four quads inside the range at 1, 4 and 8 weeks,
  so the bands aren't too narrow (the check can't say if they're too wide).

### Surface problems without having to look

- [x] **5. Action Center alert when a fund turns Uncovered.** Done: each
  fund's status is logged per day (`distribution_health_log`, schema migration
  2) by the report and by a daily background sweep over every profile (run
  from the 10-minute collector, `_distribution_health_sweep`). The Action
  Center lists a held fund whose status got worse in the last 14 days, e.g.
  "<ticker> moved from Watch to Uncovered" (`distribution_health.worsened`).
  Improvements aren't flagged.

- [x] **6. Real return-of-capital figures for CEFs.** Done: Distribution Health
  reads each held CEF's per-payment sources from CEF Connect's distribution
  history (`/api/v3/distributionhistory/fund/...`, the Section 19(a) split)
  and shows the reported return of capital for the last 12 months of payouts
  in CEF details, with the full split on hover and as a sort option
  (`distribution_health.reported_sources`). It replaces the estimate under
  coverage for those CEFs; it doesn't change the status. Option-income ETFs
  keep the estimate (no reported source for them).

### Release and upkeep

- [ ] **7. Release notes and Help screenshots.** The features above need a
  `RELEASE_NOTES_<version>.md`, a version bump, and Help screenshots for the
  new tabs (other Help sections have them). Help screenshots done 2026-12-29:
  the Income health and Performance tabs, ten screens that had none, and the
  Dashboard. Release notes and the version bump go with v1.37.26.

- [x] **8. Fix the dev server missing edits.** Done: `vite.config.js` polls
  (`server.watch.usePolling`, 300 ms) and skips the folders with no UI source
  (backend, release, installer, ...). `VITE_NO_POLLING=1` turns it off.

- [x] **9. Split up `backend/app.py`.** Done: every route group is in its own
  module under `backend/routes/` (93 modules, one commit each, with
  `scripts/split_app_routes.py`); app.py is down from about 72,000 lines to
  21,000 of shared helpers. See [backend-routes.md](backend-routes.md) for
  the pattern and what could move next (the shared helpers).

### Still open from earlier lists

- [x] **10. Older August review.** Checked against the code on 2026-12-28:
  backups use SQLite's backup API (`db_backup.py`) and equity trades carry a
  duplicate-check identity (`transaction_identity.py`). Schwab sync is listed
  above.

## Remaining suggestions (2026-12-28)

What was still open from the 2026-12-28 suggestion list and the earlier lists,
checked against master's code that evening (some items were done in Codex and
Grok sessions). Tick an item and add where it landed when it ships.

### Started, not on master

- [ ] **Return of capital lowers cost basis.** Realized gains on Gains & Losses,
  the Annual Tax Report and Tax-Loss Harvest ignore return of capital.
  Unfinished work is saved as commit `31cd98f` on the local branch
  `feat/roc-reduces-cost-basis` (`backend/roc_basis.py`,
  `test_roc_basis.py`). Not reviewed or tested.
- [ ] **Keep NAV assessment and thesis price histories across restarts.** A cold
  Action Center still spends most of its time re-fetching them. Unfinished
  work (a 12-hour `market_data_cache` entry, `test_nav_history_cache.py`) is in
  the same commit `31cd98f`, mixed with the item above; split them into two
  PRs.
- [ ] **Count holdings entered directly on Owner in the dividend calendar.**
  The calendar reads only Owner's linked accounts, so such a holding is
  missing from the Dashboard's income while Cash Flow counts it. PR #161 is
  open and needs master merged in.

### Partly done

- [ ] **Run the smoke tests without live market data.** #157 gave Options
  Positioning fixed option chains; `scripts/smoke-backend.py` still reads
  Yahoo for everything else, so Monthly Report sometimes fails, then passes on
  retry.
- [ ] **Keep moving shared helpers out of `backend/app.py`.** One group moved
  (`dividend_calendar_data.py`, with `scripts/split_app_routes.py --helpers`);
  app.py is about 21,100 lines. Next: the "Startup" section (about 4,400
  lines of helpers).
- [ ] **More end-to-end tests of money flows.** Import, Dashboard totals,
  restore and Settings are covered (`e2e/`); other high-risk flows are not.

### Not started

- [ ] **Run the owner copy from a built UI.** `npm run electron` loads the Vite
  dev server (unminified Plotly, React development mode). E*TRADE and
  SnapTrade are switched on by `import.meta.env.DEV`, so this needs an owner
  build mode that keeps them (see AGENTS.md before touching either).
- [x] **Quarterly payers counted 3 of 4 times in the calendar's next twelve
  months.** Done in PR #163: a full year of calendar payments is counted
  around year-end.
- [x] **Load holdings once on the Dashboard.** Done in PR #165: the Dashboard
  reads holdings and categories once.
- [ ] **Split `src/index.css` by page.** It is about 650 KB and loads at startup.
- [ ] **Ship a release.** The last tag is v1.37.25 (2026-12-17); many features
  since then are unreleased.
- [x] **Privacy Mode misses the ticker badges in Upcoming Dividends This Week.**
  Done: the two-letter badges on the Dashboard week and the Dividend Calendar
  page carry `data-security="tickers"`, and `tickerBadgePrivacy.test.mjs`
  fails if a ticker-initials badge is added without it.
- [ ] **Check the numbers against the 1099s.** The Annual Tax Report only
  estimates a 1099-DIV; there is no way to enter or import the real forms
  and compare.


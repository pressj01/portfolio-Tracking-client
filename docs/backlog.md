# Backlog: things to work on later

Follow-ups that were suggested but not built yet. Pick one, do it on its own,
and delete or tick it here when it ships.

Sources: the regime-forecast review behind the uncertainty bands (shipped in
`d09a316`, "Add 95% credible bands to the Quad regime projections") and that
session's own findings. The older product review from August 2026 lives
separately in [improvement-suggestions.md](improvement-suggestions.md).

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

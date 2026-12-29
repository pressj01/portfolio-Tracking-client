# Splitting backend/app.py into route modules

`backend/app.py` was one Flask module of about 72,000 lines and 370 routes.
Every route group has now moved into its own module under `backend/routes/`
(93 modules, one commit each), with no change in behaviour, so changes to a
group touch a small file and its tests are easy to find. app.py is down to
about 21,000 lines: the shared helpers, caches and constants the route
modules read through `_app.<name>`, and the registration block.

## The pattern

Each moved group is a module `backend/routes/<group>.py`:

```python
_app = None            # the app module (app.py), set by register_routes
_routes = []

@_route("/api/macro/quadrant", methods=["POST"])   # was @app.route(...)
def macro_quadrant():
    key = _app.fred_provider.active_key()          # app.py-owned names: _app.<name>
    ...

def register_routes(app_module):
    ...  # adds every _route with its original rule and endpoint name
```

and `app.py`, next to the other `register_*_routes` calls:

```python
from routes import regime as _routes_regime
_routes_regime.register_routes(sys.modules[__name__])
from routes.regime import macro_quadrant, ...      # re-exported: app.<name> keeps working
```

Rules the move follows:

- **What moves.** Everything in the section that only that group uses, and
  its route handlers even when other app.py code calls them (they're
  re-exported, so `macro_quadrant()` in app.py still works).
- **What stays in app.py.** Anything else the rest of app.py reads or
  assigns, such as a helper several groups share (`_fetch_fred_series`), a
  cache another group reads (`_quadrant_cache`), or a constant used while
  app.py is imported. Keeping one copy means a test patch on the app module
  reaches every caller.
- **`_app.<name>`.** Inside the moved code, names app.py owns are read through
  the app module when the code runs. That keeps `patch.object(app_module, ...)`
  in tests and `app_module.get_connection = ...` swaps working. Standard-library
  and third-party imports (`pd`, `jsonify`, `request`, `time`) are imported
  directly in the new module.
- **Same routes.** Rules, methods and endpoint names don't change, so the
  frontend, `api_security` and the tests see the same API.
- **Re-exports.** Every moved name is imported back into app.py, so
  `app.<name>` still resolves for callers in app.py, other modules and tests.
- **Tests.** A test that patches a *moved* function through the app module
  must patch it on the new module instead (`patch.object(regime_routes, ...)`),
  because the moved code calls its own copy. The tool's output lists the
  candidates; search the tests for each moved name. A test that imports the
  app as `backend.app` while others import it as `app` must patch the module
  the moved code reads from: `fn.__globals__["_app"]` (the first one
  registered).
- **No `globals()` or `__file__`.** In a route module these are the route
  module's, not app.py's. Look names up with `vars(_app)`, and app.py's
  folder with `_app._BACKEND_DIR`. The tool refuses moved code that calls
  `globals()`.

## Moving a group

```
py -3.13 scripts/split_app_routes.py --start "# ── <section header>" --end "# ── <next section header>" --module <name> --dry-run
```

Read the dry run: what moves, what stays and why, the direct imports, and the
`_app.<name>` list. Then run it without `--dry-run`. The tool:

- writes `backend/routes/<name>.py`;
- removes the moved code from app.py and adds the registration and re-exports;
- adds the module to `backend/backend.spec` (PyInstaller hidden imports).

What stays in app.py: names the rest of app.py uses, names other route
modules read as `_app.<name>`, names tests patch on the app module, and
anything read while app.py is imported, together with what those statements
read (kept in their original order). It refuses, and changes nothing, if the
moved code would rebind an app.py global, call `globals()`, or use a name it
can't resolve. Keep such a function in app.py by moving it above the section
header, or pick a different section boundary.

Then:

1. Point any test that patches a moved function at the new module.
2. Run the group's tests, then the whole suite (`py -3.13 -m pytest backend`
   from the repo root).
3. Check the endpoints are byte-identical before and after: run them with the
   same mocked inputs on the previous commit (a temporary `git worktree`) and
   on the working tree, and compare the JSON and `app.url_map`. Results that
   depend on thread completion order (for example the FRED indicator order in
   the quadrant narrative) vary between runs of the same code; compare those
   ignoring order.
4. Commit one group per commit.

## Done

All route groups: the Macro Regime Dashboard first, then distributions,
scanners, simulators, portfolio data, and the shared infrastructure last.
Section is the app.py section header the module came from.

| Module | Section | Routes |
|---|---|---|
| `routes/accrual.py` | Accrual summary | 4 |
| `routes/analytics.py` | Portfolio Analytics | 1 |
| `routes/analytics_backtest.py` | Analytics: Backtest | 1 |
| `routes/analytics_income_calendar.py` | Analytics: Income Calendar | 1 |
| `routes/analytics_nav_chart.py` | Analytics: NAV Erosion Chart | 1 |
| `routes/analytics_peers.py` | Analytics: Peer Comparison | 1 |
| `routes/analytics_rolling.py` | Analytics: Rolling Metrics | 1 |
| `routes/analytics_yield_trend.py` | Analytics: Yield Trend | 1 |
| `routes/benchmark_targets.py` | Income Benchmark Targets | 3 |
| `routes/breadth.py` | Breadth: participation | 4 |
| `routes/builder.py` | Portfolio Builder CRUD | 4 |
| `routes/builder_analyze.py` | Portfolio Builder Analyze | 2 |
| `routes/builder_compare.py` | Portfolio Builder Compare | 1 |
| `routes/builder_export.py` | Portfolio Builder Export | 1 |
| `routes/builder_import.py` | Portfolio Builder Import | 1 |
| `routes/builder_rebalance.py` | Portfolio Builder Rebalance | 1 |
| `routes/categories.py` | Categories | 14 |
| `routes/consolidation_analysis.py` | Consolidation Analysis | 3 |
| `routes/correlation.py` | Correlation Matrix | 1 |
| `routes/data_management.py` | Data Management | 5 |
| `routes/dist_compare.py` | Distribution Comparison | 3 |
| `routes/dist_compare_sim.py` | Distribution-compare shared simulation helpers | 1 |
| `routes/dividend_analysis.py` | Dividend Analysis | 1 |
| `routes/dividend_calendar.py` | Dividend Calendar | 3 |
| `routes/dividend_comparison.py` | Dividend Comparison (Forward vs TTM) | 2 |
| `routes/dividend_history.py` | Dividend History | 1 |
| `routes/dividends.py` | Dividends | 2 |
| `routes/drip_matrix.py` | DRIP Matrix | 2 |
| `routes/drip_scores.py` | DRIP Score | 5 |
| `routes/drip_settings.py` | DRIP Settings & Projections | 4 |
| `routes/drip_sync.py` | Sync DRIP flags | 2 |
| `routes/earnings_calendar.py` | Earnings Calendar | 1 |
| `routes/etf_evaluate.py` | ETF Evaluate | 4 |
| `routes/etf_providers.py` | ETF Providers lookup | 8 |
| `routes/etf_screen.py` | ETF Screen | 4 |
| `routes/export_holdings.py` | Export Holdings | 3 |
| `routes/fund_scanners.py` | Fund scanners | 3 |
| `routes/fundamentals_watchlist.py` | Fundamentals watchlist | 2 |
| `routes/gains_losses.py` | Gains & Losses | 3 |
| `routes/general_scanner.py` | General Scanner | 5 |
| `routes/growth.py` | Growth | 1 |
| `routes/growth2.py` | Portfolio Growth 2 | 1 |
| `routes/growth_portfolio.py` | Growth / Aggressive Growth Portfolio | 1 |
| `routes/health_check.py` | Data health | 1 |
| `routes/holdings.py` | Holdings CRUD | 7 |
| `routes/import_backup.py` | Import Backup / Restore | 4 |
| `routes/imports.py` | Import endpoints | 5 |
| `routes/income_benchmark.py` | Income Benchmark | 1 |
| `routes/income_buckets.py` | Income Bucket Overrides | 3 |
| `routes/income_freedom.py` | Growth & Income Freedom Simulator | 7 |
| `routes/income_growth.py` | Income Growth Simulator | 1 |
| `routes/income_sim.py` | Portfolio Income Simulator | 5 |
| `routes/income_summary.py` | Income Summary | 2 |
| `routes/income_tracking.py` | Income Tracking | 1 |
| `routes/liquidity.py` | Liquidity: stablecoin | 1 |
| `routes/macro_dashboard.py` | 4-Quadrant regime model | 3 |
| `routes/macro_overrides.py` | Macro Classification Overrides | 3 |
| `routes/macro_risk.py` | Risk Consensus | 2 |
| `routes/nav_erosion.py` | NAV Erosion screens | 1 |
| `routes/nav_erosion_portfolio.py` | NAV Erosion Portfolio Screener | 6 |
| `routes/orca.py` | Orca market rules | 2 |
| `routes/overlay.py` | Trend Overlay | 3 |
| `routes/payment_ledger.py` | Daily / weekly / monthly payment ledger | 8 |
| `routes/payouts.py` | Payouts | 5 |
| `routes/portfolio_summary.py` | Portfolio Summary Data | 11 |
| `routes/profiles.py` | Profiles | 20 |
| `routes/pulse.py` | Macro Pulse | 1 |
| `routes/rebalance_wizard.py` | Rebalance Wizard | 13 |
| `routes/records.py` | Records Check | 13 |
| `routes/refresh.py` | Refresh Market Data | 1 |
| `routes/regime.py` | 4-Quadrant regime engine: FRED scoring, Markov projections, bands, backtest | 3 |
| `routes/reinvestment.py` | Reinvestment Impact | 1 |
| `routes/saved_comparisons.py` | Saved comparisons | 5 |
| `routes/scanner_universe.py` | Default universe | 2 |
| `routes/settings.py` | Settings API | 6 |
| `routes/shared_cash_flow.py` | Shared cash flow | 17 |
| `routes/snapshot.py` | Market Snapshot | 1 |
| `routes/sp500.py` | S&P 500 Performance | 1 |
| `routes/stock_checklist.py` | Stock Buying Checklist | 4 |
| `routes/symbols.py` | Broker symbol | 8 |
| `routes/tax_loss_harvest.py` | Tax-Loss Harvesting | 11 |
| `routes/technical_scanner.py` | Technical Scanner | 4 |
| `routes/templates.py` | Template download | 16 |
| `routes/tester.py` | Portfolio Tester | 4 |
| `routes/ticker_chart.py` | Ticker Return Chart | 4 |
| `routes/ticker_lookup.py` | Ticker Lookup | 2 |
| `routes/transaction_history_import.py` | Transaction History Import | 6 |
| `routes/transactions.py` | Transactions | 17 |
| `routes/upcoming_dividends.py` | Upcoming Dividends | 1 |
| `routes/verdicts.py` | Dashboard verdicts | 2 |
| `routes/vix.py` | VIX term structure | 1 |
| `routes/watchlist.py` | Watchlist | 8 |
| `routes/watchlist_io.py` | Watchlist Export / Import | 4 |

## Moving shared helpers (`--helpers`)

The route split keeps every helper that app.py, another route module or a test
patch uses, which is why about 21,000 lines are still in app.py. `--helpers`
moves such a group to a plain module, `backend/<module>.py`:

```
py -3.13 scripts/split_app_routes.py --helpers --start "def _is_money_market_holding" --end "def _safe_float" --module dividend_calendar_data --dry-run
```

`--start`/`--end` can be any line prefix, such as a `def`, since section
headers in app.py don't always match what follows them. What changes:

- **Shared names move too.** A moved name that the rest of app.py, a route
  module (`_app.<name>`) or a test patch uses is listed as "moved but shared".
  Every use of it, including calls between the moved functions, becomes
  `_app.<name>`, so `patch.object(app_module, "<name>")` still reaches every
  caller. Names only the moved code uses are called directly.
- **app.py binds and re-exports the module** in the registration block
  (`bind(sys.modules[__name__])`, then `from <module> import ...`), and the
  module is added to `backend.spec`.
- **It refuses** to move a route handler, or code that rebinds a shared name
  (`global X; X = ...`), because app.py's re-export would keep the old object.
- **New tests** for a moved helper that only the module itself uses must patch
  it on the module (`patch.object(dividend_calendar_data, ...)`); the shared
  ones can still be patched on the app module.

Then run the suite and compare the endpoints that use the helpers before and
after, as for a route group. `backend/test_split_app_routes_helpers.py` checks
the tool itself.

| Module | Moved from | Lines |
|---|---|---|
| `dividend_calendar_data.py` | `_is_money_market_holding` … `_recorded_month_cash_outside_holdings` (under "Annual Tax Report") | ~800 |

## What's left in app.py

About 21,000 lines of shared code and no routes: helpers, caches and
constants that several route modules read as `_app.<name>`, the statements
that run while app.py is imported, and the registration block (its own
`# ── Route registration` section). Next steps, if wanted:

- Move groups of shared helpers into plain modules (not route modules) that
  the route modules import, starting with the ones only two or three modules
  use. Keep patching in mind: tests that patch a helper on the app module
  need to follow it.
- Fold the many small route modules of one page (the analytics charts, the
  Portfolio Builder parts, the income benchmark overrides) together if that
  reads better; the endpoints don't change.

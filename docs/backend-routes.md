# Splitting backend/app.py into route modules

`backend/app.py` is one Flask module of about 72,000 lines and 370 routes.
It is being split gradually: one route group at a time moves into its own
module under `backend/routes/`, with no change in behaviour, so changes to a
group touch a small file and its tests are easy to find.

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
  candidates; search the tests for each moved name.

## Moving a group

```
py -3.13 scripts/split_app_routes.py --start "# ── <section header>" --end "# ── <next section header>" --module <name> --dry-run
```

Read the dry run: what moves, what stays and why, the direct imports, and the
`_app.<name>` list. Then run it without `--dry-run`. The tool:

- writes `backend/routes/<name>.py`;
- removes the moved code from app.py and adds the registration and re-exports;
- adds the module to `backend/backend.spec` (PyInstaller hidden imports).

It refuses, and changes nothing, if the moved code would rebind an app.py
global, read one while being imported, or use a name it can't resolve. Move
those statements by hand or pick a different section boundary.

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

| Module | Section | Routes | Notes |
|---|---|---|---|
| `routes/regime.py` | 4-Quadrant Regime & Markov Chain | `/api/macro/quadrant`, `/quadrant/asset-stats`, `/quadrant/backtest` | `_fetch_fred_series` stays in app.py (ORCA and others use it) |

## Suggested order for the rest

Start with self-contained groups that have good tests; leave the shared
infrastructure for last, since everything else calls into it.

1. **Rest of the Macro Regime Dashboard**, section by section: Risk
   Consensus, Macro Pulse, Trend Overlay, ORCA, VIX, Breadth, Liquidity,
   Summary, then the dashboard's own conditions / exposure / rebalancing /
   income-benchmark routes. Shared macro constants and caches
   (`QUADRANT_*`, `_quadrant_cache`, `_classify_soft`) can move to a
   `routes/macro_common.py` once the last macro group has moved.
2. **Distributions**: portfolio distributions, analyzer, Distribution
   Health, DRIP ledger, distribution compare, dividend history and ledger.
3. **Scanners and screens**: general scanner, fund scanners, ETF screen and
   evaluate, NAV erosion screener, stock checklist.
4. **Simulators**: income simulator, income growth, growth & income freedom,
   portfolio tester, builder analyze, rebalance wizard.
5. **Portfolio data**: holdings CRUD, categories, watchlists, settings,
   export, records check, gains & losses, growth.
6. **Shared infrastructure, last**: profiles, transactions and imports,
   refresh market data, ticker lookup, symbol mapping. Most other code calls
   these, so they become plain helper modules (not route modules) that the
   route modules import.

Sections whose code is tangled with others (the tool refuses, or most of a
section has to stay) are a sign to move a shared helper out first.

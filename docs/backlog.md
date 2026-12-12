# Backlog: things to work on later

Follow-ups that were suggested but not built yet. Pick one, do it on its own,
and delete or tick it here when it ships.

Sources: the regime-forecast review behind the uncertainty bands (shipped in
`d09a316`, "Add 95% credible bands to the Quad regime projections") and that
session's own findings. The older product review from August 2026 lives
separately in [improvement-suggestions.md](improvement-suggestions.md).

## Regime model (Macro Regime Dashboard → Regime Quadrants)

- [ ] **Log the band ranges with each prediction, then check calibration.**
  `regime_predictions` stores only the point probabilities, so there is no way
  yet to test whether ~95% of realized outcomes fall inside the 95% bands. Add
  `lo`/`hi` per quad (a schema change) when logging 1/4/8-week predictions,
  and once enough targets have passed, report band coverage next to the Brier
  scores. This is also the second validation of the effective-sample factor
  (now L = 2, set from a block bootstrap; see `backend/regime_uncertainty.py`).

- [ ] **Stationary distribution and dwell-time intervals.** Long-run share of
  weeks in each quad, and expected stay in each quad, both with credible
  bands from the same posterior draws (`sample_matrices` in
  `regime_uncertainty.py`). Stationary: solve `pi P = pi`, `sum(pi) = 1` per
  draw. Dwell: with `p_ii ~ Beta(a, b)`, `b = a_i0 - a_ii`, the posterior mean
  of `1 / (1 - p_ii)` is `(a + b - 1) / (b - 1)` for `b > 1`.

- [ ] **Regime-conditional asset stats.** Replace the fixed Best / Good / Low
  fit table ("Asset Class Performance by Quadrant", `QUADRANT_ASSET_TILTS`)
  with measured returns, volatility and hit rates per quad from the same
  weekly history, ideally with the sample size shown per cell.

- [ ] **Walk-forward backtest on ALFRED vintage data.** Re-run the FRED
  classification using the data as first published (ALFRED vintages), not
  revised series, so the backtest doesn't benefit from hindsight.

## Income and risk

- [ ] **Distribution-health dashboard for covered-call funds and CEFs.**
  One place to see whether distributions are covered: NAV erosion, return of
  capital, coverage ratio, distribution cuts.

- [ ] **Drawdown and implied-volatility stress scenarios.** Portfolio value
  and income under scenarios such as a 2008- or 2020-style drawdown, or an
  IV spike for the option-income funds.

## Platform

- [ ] **Schwab sync.** Pull positions and transactions from Schwab directly
  instead of importing files.

- [ ] **Alembic migrations.** Versioned schema changes in place of the
  create-if-missing setup in `database.py`.

- [ ] **SQLite file in the user app-data folder (mostly done).** Under
  Electron, `PORTFOLIO_DB_DIR` already puts `portfolio.db` in
  `%APPDATA%/Portfolio Tracking Client` (`backend/config.py`). Only running
  the backend directly (`py backend/app.py`) still falls back to the
  `backend/` folder. Decide whether that dev path should use app-data too, or
  close this item.

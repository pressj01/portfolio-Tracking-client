"""Backend for the page smoke tests (e2e/): a fresh, empty database on its own port.

Usage: python scripts/smoke-backend.py <database folder> <port>

The folder is wiped first. An empty portfolio.db is created before the app is
imported, because backend/config.py copies backend/portfolio.db into a new
PORTFOLIO_DB_DIR that has none, and the dev database must never reach a test.
No API token is set, so the dev UI needs none. Never point this at real data.
"""

import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "backend")


def use_sample_option_chains():
    """Exercise the real positioning route and calculations without live Yahoo access."""
    from datetime import datetime
    from types import SimpleNamespace

    import pandas as pd
    from routes import positioning

    # A fixed intraday session keeps the test out of the after-close history table.
    positioning.eastern_now = lambda: datetime(2026, 12, 11, 14)
    prices = pd.DataFrame({"Close": [95, 96, 97, 98, 99, 100]},
                          index=pd.bdate_range(end="2026-12-11", periods=6))
    contracts = pd.DataFrame({"strike": [99, 101], "impliedVolatility": [.2, .2],
                              "openInterest": [10, 20]})
    ticker = SimpleNamespace(
        history=lambda **kwargs: prices.copy(),
        options=["2026-12-18", "2026-12-24", "2027-01-08"],
        option_chain=lambda expiry: SimpleNamespace(calls=contracts, puts=contracts),
    )
    # Replace only this route's references. Other pages share the real modules
    # and can put the Yahoo gateway into cooldown while tests run in parallel.
    positioning.yf = SimpleNamespace(Ticker=lambda symbol: ticker)
    positioning.yahoo_gateway = SimpleNamespace(
        call=lambda fetch, **kwargs: fetch(),
        coalesce=lambda key, fetch: fetch(),
        is_cooling_down=lambda: False,
    )


def main():
    if len(sys.argv) != 3:
        sys.exit("Usage: python scripts/smoke-backend.py <database folder> <port>")
    db_dir, port = os.path.abspath(sys.argv[1]), int(sys.argv[2])
    if os.path.abspath(db_dir) in {os.path.abspath(BACKEND), ROOT}:
        sys.exit("Choose a throwaway folder, not the backend or project folder.")
    shutil.rmtree(db_dir, ignore_errors=True)
    os.makedirs(db_dir)
    open(os.path.join(db_dir, "portfolio.db"), "wb").close()
    os.environ["PORTFOLIO_DB_DIR"] = db_dir
    sys.path.insert(0, BACKEND)
    os.chdir(BACKEND)
    import app  # noqa: E402  (after PORTFOLIO_DB_DIR is set)
    import logging

    use_sample_option_chains()

    # One line per request drowns the test report; errors still print.
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    print(f"[smoke] backend on 127.0.0.1:{port} with an empty database in {db_dir}", flush=True)
    app.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()

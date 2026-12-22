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

    # One line per request drowns the test report; errors still print.
    logging.getLogger("werkzeug").setLevel(logging.WARNING)

    print(f"[smoke] backend on 127.0.0.1:{port} with an empty database in {db_dir}", flush=True)
    app.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()

"""Private Flask server for one financial workflow test. Never open a developer DB."""
import logging
import os
from pathlib import Path
import sys
import threading
from types import SimpleNamespace

import pandas as pd
from werkzeug.serving import make_server

backend = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(backend))
os.chdir(backend)
folder = Path(sys.argv[1]).resolve()
folder.mkdir(parents=True, exist_ok=False)
# config.py would copy the development database if this file were absent.
(folder / "portfolio.db").touch()
os.environ["PORTFOLIO_DB_DIR"] = str(folder)
import app  # noqa: E402


def quotes(symbols, **kwargs):
    prices = {"E2EAA": 12.50, "E2EBB": 31.25}
    return pd.DataFrame(
        {("Close", s): [prices[s] - 1, prices[s]] for s in symbols.split() if s in prices},
        index=pd.bdate_range(end=pd.Timestamp.today(), periods=2),
    )


# Keep the actual refresh, valuation, import, backup and restore code running.
app._chunked_yf_download = quotes
app._yf_ticker = lambda symbol: SimpleNamespace(info={}, dividends=pd.Series(dtype=float))
app._align_refresh_sessions = lambda *args: {}
app._extended_hours_setting = lambda: False
logging.getLogger("werkzeug").setLevel(logging.WARNING)
with make_server("127.0.0.1", 0, app.app, threaded=True) as server:
    # Closing the Playwright pipe also stops Python when launched via py.exe.
    def stop_when_disconnected():
        sys.stdin.read()
        server.shutdown()

    threading.Thread(target=stop_when_disconnected, daemon=True).start()
    print(f"READY http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()

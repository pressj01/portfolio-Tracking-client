"""Who may call the local API.

The backend listens on 127.0.0.1:5001, and any web page open in the user's
browser can send requests there. Before this module the API answered every
origin (``Access-Control-Allow-Origin: *``) and asked for no credential, so a
page on any site could read the portfolio or change it.

Now each run of the backend has a random token. The desktop launcher passes it
in ``PORTFOLIO_BACKEND_TOKEN`` and adds it to the app's own requests as the
``X-Portfolio-Token`` header; a run started from source makes its own token and
writes it to ``.backend-token`` beside the database, where the Vite dev proxy
and the dev Electron shell read it. A request without the token is refused, and
so is a browser request from an origin that is not the app's.

The guard is off until :func:`enable` runs, which ``app.py`` does only when it
starts the server, so tests that import the app are unaffected.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets

from flask import current_app, jsonify, request

TOKEN_HEADER = "X-Portfolio-Token"
TOKEN_ENV = "PORTFOLIO_BACKEND_TOKEN"
TOKEN_FILE_NAME = ".backend-token"

# The packaged app's pages are file:// documents, which browsers report as
# Origin "null" (older Chromium builds sent "file://"); the Vite dev server
# serves the UI on port 5173. "null" is also what a sandboxed frame on another
# site sends, which is why the token, not the origin, is what grants access.
ALLOWED_ORIGINS = (
    "null",
    "file://",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
)


def token_fingerprint(token: str) -> str:
    """A one-way stand-in for the token that is safe to show any caller."""
    return hashlib.sha256(str(token or "").encode("utf-8")).hexdigest()


def resolve_token(token_dir: str) -> str:
    """Return this run's token, making and saving one if the launcher gave none."""
    token = str(os.environ.get(TOKEN_ENV) or "").strip()
    if token:
        return token
    token = secrets.token_urlsafe(32)
    os.environ[TOKEN_ENV] = token
    path = os.path.join(token_dir, TOKEN_FILE_NAME)
    temp_path = f"{path}.tmp"
    try:
        os.makedirs(token_dir, exist_ok=True)
        fd = os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(token)
        os.replace(temp_path, path)
    except OSError as exc:
        print(f"[startup] could not save the API token to {path}: {exc}")
    return token


def enable(app, token: str) -> None:
    app.config["API_TOKEN"] = token


def guard():
    """before_request hook: refuse /api calls without this run's token."""
    token = current_app.config.get("API_TOKEN")
    if not token or request.method == "OPTIONS":
        return None
    path = request.path
    if not path.startswith("/api/") or path == "/api/health":
        return None
    origin = request.headers.get("Origin")
    if origin is not None and origin not in ALLOWED_ORIGINS:
        return jsonify({"error": "Requests from other web pages are not allowed."}), 403
    supplied = request.headers.get(TOKEN_HEADER, "")
    if not hmac.compare_digest(supplied.encode("utf-8"), token.encode("utf-8")):
        return jsonify({"error": "Missing or invalid API token."}), 401
    return None

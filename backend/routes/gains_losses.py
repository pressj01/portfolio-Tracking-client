"""Gains & Losses

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator




def _gains_losses_open_dividends_by_ticker(conn, scope, dividend_allocation):
    """Dividends on the shares still held: each account's own figure, added up.

    Owner's rows are a stored copy of its member accounts. That copy's
    total_divs_received is the members' stored totals as of the last reconcile
    (see _reconcile_owner_rollup), not this allocation, and the lot replay is
    keyed by the account that received the cash. Reading the view's own profile
    therefore handed Owner its stored total and threw away every member's
    allocation: ADX read $104.44 in Owner against $611.63 across the two
    accounts holding it. Working the figure out per account, the
    way that account's own page does, makes a combined row the sum of its
    accounts by construction.

    An account counts only where its own page lists the ticker: shares held and
    a cost basis on file. A ticker none of the accounts lists is left out of
    the result, and the caller keeps the figure its own row already carries.
    """
    account_ids = list(dict.fromkeys(int(pid) for pid in scope["account_profile_ids"]))
    if not account_ids:
        return {}
    basis_total = _app._basis_total_expr("")
    placeholders = ",".join("?" * len(account_ids))
    rows = conn.execute(
        f"""SELECT ticker, profile_id,
                   SUM(COALESCE(total_divs_received, 0)) AS total_divs_received
            FROM all_account_info
            WHERE {basis_total} IS NOT NULL AND {basis_total} > 0
              AND COALESCE(quantity, 0) > 1e-9
              AND profile_id IN ({placeholders})
            GROUP BY ticker, profile_id""",
        account_ids,
    ).fetchall()
    effective_totals = dividend_allocation["effective_totals"]
    open_dividends = dividend_allocation["open_dividends"]
    by_ticker = {}
    for row in rows:
        key = (row["ticker"], int(row["profile_id"]))
        # With neither ledger payments nor a snapshot total there is nothing to
        # allocate, and the account's stored figure stands.
        figure = (
            open_dividends.get(key, 0.0) if key in effective_totals
            else float(row["total_divs_received"] or 0)
        )
        by_ticker[row["ticker"]] = by_ticker.get(row["ticker"], 0.0) + figure
    return by_ticker


# A sold-out ticker is deleted from all_account_info along with its description,
# so a Realized or Combined row for a closed fund has no name left to show. These
# tables are already populated by imports, fund scans and the provider catalog,
# so recovering the name costs no network round-trip. Order is by trust: the
# portfolio's own wording first, then the curated fund catalogs, and last the
# constituent names scraped out of fund holdings, which are the least consistent.
_SECURITY_NAME_SOURCES = (
    ("security_names", "ticker", "name"),
    ("all_account_info", "ticker", "description"),
    ("holdings", "ticker", "description"),
    ("etf_provider_funds", "symbol", "fund_name"),
    ("general_scanner_cache", "ticker", "name"),
    ("fund_holdings", "symbol", "name"),
)


def _description_for(ticker, current, fallbacks):
    """Keep the row's own description, falling back to the resolved name."""
    text = "" if current is None else str(current).strip()
    if text and text.lower() not in ("nan", "none"):
        return text
    return fallbacks.get(str(ticker or "").strip().upper(), "")


@_route("/api/gains-losses/summary", methods=["GET"])
def gains_losses_summary():
    """Unified unrealized + realized gains/losses with price-only and total (price+divs) columns."""
    import math

    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)
    scope = _app._get_gains_losses_profile_scope(conn)
    profile_id = scope["primary_profile_id"]
    holding_profile_ids = scope["holding_profile_ids"]
    transaction_profile_ids = scope["transaction_profile_ids"]
    holding_placeholders = ",".join("?" * len(holding_profile_ids))
    txn_placeholders = ",".join("?" * len(transaction_profile_ids))
    basis_total = _app._basis_total_expr("")

    cats = conn.execute(
        f"SELECT id, name FROM categories WHERE profile_id IN ({holding_placeholders}) ORDER BY sort_order, name",
        holding_profile_ids,
    ).fetchall()
    categories = [{"id": c["id"], "name": c["name"]} for c in cats]
    _app._attach_subcategories(conn, holding_profile_ids, categories)

    cat_param = request.args.get("category", "").strip()
    cat_ids = [c.strip() for c in cat_param.split(",") if c.strip()] if cat_param else []
    sub_ids = _app._parse_subcategory_ids(request.args.get("subcategory"))
    sub_tickers = _app._subcategory_ticker_set(conn, holding_profile_ids, sub_ids)
    # The unrealized frame matches sub-category tickers against the raw stored
    # values on both sides, so that set is left untouched. Realized sales are
    # matched on an upper-cased symbol, so they need their own normalized copy.
    sub_tickers_upper = {str(ticker or "").strip().upper() for ticker in sub_tickers}
    selected_cat_names = {c["name"] for c in categories if str(c["id"]) in cat_ids}

    # A sold ticker is gone from all_account_info, so the realized filter below
    # cannot reuse the holdings join — its category has to come straight from
    # the assignment table. Realized rows span the transaction read scope, which
    # is wider than the holdings scope on Owner, so the lookup has to cover that
    # same scope or a sale whose category was assigned in the source account
    # falls through to "Other" and is filtered out of every category.
    category_lookup_profile_ids = list(
        dict.fromkeys([*holding_profile_ids, *transaction_profile_ids])
    )
    category_lookup_placeholders = ",".join("?" * len(category_lookup_profile_ids))
    cat_by_ticker = {}
    try:
        for row in conn.execute(
            "SELECT tc.ticker, c.name AS category_name "
            "FROM ticker_categories tc JOIN categories c ON c.id = tc.category_id "
            f"WHERE tc.profile_id IN ({category_lookup_placeholders})",
            category_lookup_profile_ids,
        ).fetchall():
            ticker = str(row["ticker"] or "").strip().upper()
            if ticker and ticker not in cat_by_ticker:
                cat_by_ticker[ticker] = row["category_name"]
    except Exception:
        cat_by_ticker = {}

    def _passes_category_filter(ticker):
        """Same rule the unrealized frame uses: category OR sub-category."""
        if not (cat_ids or sub_ids):
            return True
        symbol = str(ticker or "").strip().upper()
        return (
            cat_by_ticker.get(symbol, "Other") in selected_cat_names
            or symbol in sub_tickers_upper
        )

    # ── Unrealized (current holdings) ──
    rows = conn.execute(
        f"""SELECT ticker,
                  MAX(description) AS description,
                  MAX(classification_type) AS classification_type,
                  CASE WHEN SUM(COALESCE(quantity, 0)) > 0
                       THEN SUM(COALESCE({basis_total}, 0)) / SUM(COALESCE(quantity, 0))
                       ELSE 0 END AS price_paid,
                  CASE WHEN SUM(COALESCE(quantity, 0)) > 0
                       THEN SUM(COALESCE(current_value, 0)) / SUM(COALESCE(quantity, 0))
                       ELSE 0 END AS current_price,
                  SUM(COALESCE(quantity, 0)) AS quantity,
                  SUM(COALESCE({basis_total}, 0)) AS purchase_value,
                  SUM(COALESCE(current_value, 0)) AS current_value,
                  SUM(COALESCE(current_value, 0)) - SUM(COALESCE({basis_total}, 0)) AS gain_or_loss,
                  SUM(COALESCE(total_divs_received, 0)) AS total_divs_received,
                  MIN(purchase_date) AS purchase_date,
                  CASE WHEN SUM(COALESCE({basis_total}, 0)) > 0
                       THEN SUM(COALESCE(estim_payment_per_year, 0)) / SUM(COALESCE({basis_total}, 0))
                       ELSE 0 END AS annual_yield_on_cost,
                  CASE WHEN SUM(COALESCE(current_value, 0)) > 0
                       THEN SUM(COALESCE(estim_payment_per_year, 0)) / SUM(COALESCE(current_value, 0))
                       ELSE 0 END AS current_annual_yield
           FROM all_account_info
           WHERE {basis_total} IS NOT NULL AND {basis_total} > 0
             AND COALESCE(quantity, 0) > 1e-9
             AND profile_id IN ({holding_placeholders})
           GROUP BY ticker
           ORDER BY ticker""",
        holding_profile_ids,
    ).fetchall()
    udf = pd.DataFrame([dict(r) for r in rows])

    dividend_allocation = _app._gains_losses_dividend_allocation(
        conn,
        set(holding_profile_ids) | set(transaction_profile_ids),
    )
    open_dividends_by_ticker = _gains_losses_open_dividends_by_ticker(
        conn, scope, dividend_allocation,
    )
    if not udf.empty:
        # Rebuilt whole rather than assigned through a mask: a view whose stored
        # totals are all blank reads back as an integer column, and pandas
        # refuses to write a figure with cents into one.
        udf["total_divs_received"] = [
            open_dividends_by_ticker.get(ticker, stored)
            for ticker, stored in zip(udf["ticker"], udf["total_divs_received"])
        ]

    # Enrich category names
    if not udf.empty:
        try:
            cat_map_rows = conn.execute(
                "SELECT tc.ticker, c.name AS category_name "
                "FROM ticker_categories tc JOIN categories c ON c.id = tc.category_id "
                f"WHERE tc.profile_id IN ({holding_placeholders})",
                holding_profile_ids,
            ).fetchall()
            cat_map = pd.DataFrame([dict(r) for r in cat_map_rows])
            if not cat_map.empty:
                cat_map = cat_map.drop_duplicates(subset="ticker", keep="first")
                udf = udf.merge(cat_map, on="ticker", how="left")
            else:
                udf["category_name"] = None
        except Exception:
            udf["category_name"] = None

        if "classification_type" in udf.columns:
            mask = udf["category_name"].isna() | (udf["category_name"] == "")
            udf.loc[mask, "category_name"] = udf.loc[mask, "classification_type"].map(
                lambda c: _app._CLASSIFICATION_NAMES.get(str(c).strip(), str(c).strip()) if pd.notna(c) else "Other"
            )
        udf["category_name"] = udf["category_name"].fillna("Other")

        if cat_ids or sub_ids:
            udf = udf[
                udf["category_name"].isin(selected_cat_names)
                | udf["ticker"].isin(sub_tickers)
            ]

    # ── Realized (sold positions) ──
    # 1) Legacy watchlist_sold table
    sold_rows = conn.execute(
        "SELECT ticker, buy_price, sell_price, shares_sold, sell_date, divs_received, notes "
        "FROM watchlist_sold ORDER BY sell_date DESC, id DESC"
    ).fetchall()
    rdf = pd.DataFrame([dict(r) for r in sold_rows]) if sold_rows else pd.DataFrame()

    # 2) Transactions-based SELL records for the selected account scope.
    txn_sell_rows = conn.execute(
        f"""SELECT t.id AS sell_txn_id, t.ticker, t.profile_id, t.price_per_share AS sell_price,
                   t.shares AS shares_sold, t.transaction_date AS sell_date,
                   t.realized_gain, t.fees, t.notes
           FROM transactions t
           WHERE t.transaction_type = 'SELL'
             AND t.profile_id IN ({txn_placeholders})
           ORDER BY t.transaction_date DESC, {_app._transaction_order_expression(conn, 't')} DESC, t.id DESC""",
        transaction_profile_ids,
    ).fetchall()
    if txn_sell_rows:
        txn_rows = []
        for tr in txn_sell_rows:
            tr = dict(tr)
            if _app._is_transfer_txn(tr.get("notes")):
                continue
            sp = float(tr.get("sell_price") or 0)
            sh = float(tr.get("shares_sold") or 0)
            rg = float(tr.get("realized_gain") or 0)
            proceeds = sp * sh
            cost = proceeds - rg
            bp = cost / sh if sh else 0
            divs = dividend_allocation["sell_dividends"].get(tr["sell_txn_id"], 0.0)
            txn_rows.append({
                "ticker": tr["ticker"],
                "buy_price": bp,
                "sell_price": sp,
                "shares_sold": sh,
                "sell_date": tr.get("sell_date", ""),
                "divs_received": divs,
                "notes": tr.get("notes") or "",
            })
        if txn_rows:
            txn_df = pd.DataFrame(txn_rows)
            rdf = pd.concat([rdf, txn_df], ignore_index=True) if not rdf.empty else txn_df

    # The unrealized frame is filtered above; realized sales have to honour the
    # same selection. Without this the Realized and Combined tabs list every
    # sale ever made, and the lifetime cards add a filtered open side to an
    # unfiltered closed side.
    if (cat_ids or sub_ids) and not rdf.empty:
        rdf = rdf[rdf["ticker"].map(_passes_category_filter)]

    # Closed positions no longer exist in the holdings tables, so their name has
    # to be recovered before the connection closes. Open rows that imported
    # without a description get the same treatment.
    named_tickers = set(rdf["ticker"].tolist()) if not rdf.empty else set()
    if not udf.empty:
        blank_desc = udf["description"].isna() | (udf["description"].astype(str).str.strip() == "")
        named_tickers |= set(udf.loc[blank_desc, "ticker"].tolist())
    security_names = _app._resolve_security_descriptions(conn, named_tickers)

    conn.close()

    def _safe(v):
        if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 2)
        except (TypeError, ValueError):
            return None

    def _safe_shares(v):
        """Share counts keep four decimals — the money rounding in _safe drops
        fractional DRIP shares that the table then formats back out to three."""
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)
        except (TypeError, ValueError):
            return None

    def _safe_price(v):
        """Per-share prices keep six decimals. Rounded to cents, the open-lot
        panel priced any lot that does not reconcile to the holding at a
        different price than Holdings and Total Return, which send it unrounded,
        so the same lots showed a slightly different G/L on this page."""
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 6)
        except (TypeError, ValueError):
            return None

    def _safe_str(v):
        """Sanitize string/date values — return None for NaN/NaT."""
        if v is None:
            return None
        if isinstance(v, float) and math.isnan(v):
            return None
        if pd.isna(v):
            return None
        return str(v)

    # ── Build unrealized rows ──
    unrealized = []
    u_totals = {"invested": 0, "value": 0, "price_gl": 0, "divs": 0, "total_gl": 0}

    if not udf.empty:
        for c in ["price_paid", "current_price", "quantity", "purchase_value",
                   "current_value", "gain_or_loss", "total_divs_received",
                   "annual_yield_on_cost", "current_annual_yield"]:
            if c in udf.columns:
                udf[c] = pd.to_numeric(udf[c], errors="coerce")

        udf["gain_or_loss"] = udf["gain_or_loss"].fillna(0)
        udf["total_divs_received"] = udf["total_divs_received"].fillna(0)
        udf["total_gl"] = udf["gain_or_loss"] + udf["total_divs_received"]
        udf["price_gl_pct"] = (udf["gain_or_loss"] / udf["purchase_value"].replace(0, float("nan"))) * 100
        udf["total_gl_pct"] = (udf["total_gl"] / udf["purchase_value"].replace(0, float("nan"))) * 100

        for _, row in udf.sort_values("total_gl", ascending=False).iterrows():
            pv = float(row.get("purchase_value") or 0)
            cv = float(row.get("current_value") or 0)
            pgl = float(row.get("gain_or_loss") or 0)
            dvs = float(row.get("total_divs_received") or 0)
            tgl = pgl + dvs
            u_totals["invested"] += pv
            u_totals["value"] += cv
            u_totals["price_gl"] += pgl
            u_totals["divs"] += dvs
            u_totals["total_gl"] += tgl
            unrealized.append({
                "ticker": row["ticker"],
                "description": _description_for(row["ticker"], row.get("description"), security_names),
                "category_name": row.get("category_name", ""),
                "quantity": _safe_shares(row.get("quantity")),
                "price_paid": _safe_price(row.get("price_paid")),
                "current_price": _safe_price(row.get("current_price")),
                "purchase_value": _safe(pv),
                "current_value": _safe(cv),
                "price_gl": _safe(pgl),
                "price_gl_pct": _safe(row.get("price_gl_pct")),
                "divs_received": _safe(dvs),
                "total_gl": _safe(tgl),
                "total_gl_pct": _safe(row.get("total_gl_pct")),
                "annual_yield_on_cost": _safe(row.get("annual_yield_on_cost")),
                "current_annual_yield": _safe(row.get("current_annual_yield")),
                "purchase_date": _safe_str(row.get("purchase_date")),
            })

    # ── Build realized rows ──
    realized = []
    r_totals = {"cost": 0, "proceeds": 0, "price_gl": 0, "divs": 0, "total_gl": 0}

    if not rdf.empty:
        for c in ["buy_price", "sell_price", "shares_sold", "divs_received"]:
            if c in rdf.columns:
                rdf[c] = pd.to_numeric(rdf[c], errors="coerce").fillna(0)

        for _, row in rdf.iterrows():
            bp = float(row.get("buy_price") or 0)
            sp = float(row.get("sell_price") or 0)
            sh = float(row.get("shares_sold") or 0)
            dv = float(row.get("divs_received") or 0)
            cost = bp * sh
            proceeds = sp * sh
            pgl = proceeds - cost
            tgl = pgl + dv
            pgl_pct = (pgl / cost * 100) if cost else 0
            tgl_pct = (tgl / cost * 100) if cost else 0
            r_totals["cost"] += cost
            r_totals["proceeds"] += proceeds
            r_totals["price_gl"] += pgl
            r_totals["divs"] += dv
            r_totals["total_gl"] += tgl
            realized.append({
                "ticker": row["ticker"],
                "description": _description_for(row["ticker"], row.get("description"), security_names),
                "buy_price": _safe(bp),
                "sell_price": _safe(sp),
                "shares_sold": _safe_shares(sh),
                "sell_date": _safe_str(row.get("sell_date")) or "",
                "cost_basis": _safe(cost),
                "proceeds": _safe(proceeds),
                "price_gl": _safe(pgl),
                "price_gl_pct": _safe(pgl_pct),
                "divs_received": _safe(dv),
                "total_gl": _safe(tgl),
                "total_gl_pct": _safe(tgl_pct),
                "notes": row.get("notes", ""),
            })

    # ── Combined (one row per ticker across unrealized + realized) ──
    combined_map = {}
    for r in unrealized:
        t = r["ticker"]
        combined_map[t] = {
            "ticker": t, "description": r["description"],
            "unrealized_price_gl": r["price_gl"] or 0,
            "unrealized_divs": r["divs_received"] or 0,
            "unrealized_total_gl": r["total_gl"] or 0,
            "realized_price_gl": 0, "realized_divs": 0, "realized_total_gl": 0,
            "status": "Open",
        }
    for r in realized:
        t = r["ticker"]
        if t not in combined_map:
            combined_map[t] = {
                "ticker": t, "description": r.get("description") or "",
                "unrealized_price_gl": 0, "unrealized_divs": 0, "unrealized_total_gl": 0,
                "realized_price_gl": 0, "realized_divs": 0, "realized_total_gl": 0,
                "status": "Closed",
            }
        entry = combined_map[t]
        if not entry.get("description"):
            entry["description"] = r.get("description") or ""
        entry["realized_price_gl"] += (r["price_gl"] or 0)
        entry["realized_divs"] += (r["divs_received"] or 0)
        entry["realized_total_gl"] += (r["total_gl"] or 0)
        if entry["unrealized_total_gl"]:
            entry["status"] = "Open + Closed"

    combined = []
    for t, entry in combined_map.items():
        entry["net_price_gl"] = _safe(entry["unrealized_price_gl"] + entry["realized_price_gl"])
        entry["net_divs"] = _safe(entry["unrealized_divs"] + entry["realized_divs"])
        entry["net_total_gl"] = _safe(entry["unrealized_total_gl"] + entry["realized_total_gl"])
        entry["unrealized_price_gl"] = _safe(entry["unrealized_price_gl"])
        entry["unrealized_total_gl"] = _safe(entry["unrealized_total_gl"])
        entry["realized_price_gl"] = _safe(entry["realized_price_gl"])
        entry["realized_total_gl"] = _safe(entry["realized_total_gl"])
        entry["unrealized_divs"] = _safe(entry["unrealized_divs"])
        entry["realized_divs"] = _safe(entry["realized_divs"])
        combined.append(entry)
    combined.sort(key=lambda x: x["net_total_gl"] or 0, reverse=True)

    totals = {
        "unrealized_invested": _safe(u_totals["invested"]),
        "unrealized_value": _safe(u_totals["value"]),
        "unrealized_price_gl": _safe(u_totals["price_gl"]),
        "unrealized_divs": _safe(u_totals["divs"]),
        "unrealized_total_gl": _safe(u_totals["total_gl"]),
        "realized_cost": _safe(r_totals["cost"]),
        "realized_proceeds": _safe(r_totals["proceeds"]),
        "realized_price_gl": _safe(r_totals["price_gl"]),
        "realized_divs": _safe(r_totals["divs"]),
        "realized_total_gl": _safe(r_totals["total_gl"]),
        "combined_price_gl": _safe(u_totals["price_gl"] + r_totals["price_gl"]),
        "combined_divs": _safe(u_totals["divs"] + r_totals["divs"]),
        "combined_total_gl": _safe(u_totals["total_gl"] + r_totals["total_gl"]),
    }
    # Names the clock behind Current Value. These are stored prices, so the
    # figure holds still between refreshes while Total Return's End Value keeps
    # moving with the market — see _saved_price_timestamp.
    totals["prices_saved_at"] = _app._saved_price_timestamp(
        list(dict.fromkeys([*holding_profile_ids, *transaction_profile_ids])),
    )
    # Current Value is a lifetime accounting figure, not a period one, so it is
    # already an as-of-today number and needs no date gate here.
    totals["account_reconciliation"] = _app._account_value_reconciliation(
        _app._request_aggregate_id() is not None,
        holding_profile_ids,
        transaction_profile_ids,
        end_value=totals["unrealized_value"],
        cash_included=False,
        filtered=bool(cat_ids or sub_ids),
        ends_today=True,
    )

    return jsonify(
        unrealized=unrealized, realized=realized, combined=combined,
        totals=totals, categories=categories,
    )


_SECURITY_NAME_LOOKUP_LIMIT = 120
# How long a failed lookup is believed. Yahoo has no name for a delisted symbol
# and never will, so the miss is cached rather than retried on every page load.
_SECURITY_NAME_MISS_TTL = "-30 days"


@_route("/api/gains-losses/descriptions", methods=["POST"])
def gains_losses_descriptions():
    """Name the sold-out tickers that no local table knows.

    The summary endpoint resolves every name it can from the database for free.
    This is the paid follow-up the table asks for once it has rendered, so a slow
    Yahoo round-trip never holds up the numbers. Answers are cached in
    security_names, so a ticker costs one lookup rather than one per visit.
    """
    import yfinance as yf
    from concurrent.futures import ThreadPoolExecutor, as_completed

    payload = request.get_json(silent=True) or {}
    requested = []
    seen = set()
    for raw in (payload.get("tickers") or []):
        sym = str(raw or "").strip().upper()
        if sym and sym not in seen:
            seen.add(sym)
            requested.append(sym)
    if not requested:
        return jsonify(descriptions={}, unresolved=[], truncated=False)
    truncated = len(requested) > _SECURITY_NAME_LOOKUP_LIMIT
    requested = requested[:_SECURITY_NAME_LOOKUP_LIMIT]

    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    descriptions = _app._resolve_security_descriptions(conn, requested)

    placeholders = ",".join("?" * len(requested))
    recent_misses = {
        row["ticker"]
        for row in conn.execute(
            f"SELECT ticker FROM security_names WHERE ticker IN ({placeholders}) "
            "AND COALESCE(TRIM(name), '') = '' "
            "AND COALESCE(updated_at, '') >= datetime('now', ?)",
            [*requested, _SECURITY_NAME_MISS_TTL],
        ).fetchall()
    }
    pending = [s for s in requested if s not in descriptions and s not in recent_misses]

    def _load_name(sym):
        """Returns (ticker, name, answered).

        An answer that simply has no name in it is a real miss and worth
        remembering. A request that never got an answer — Yahoo's rate limiter,
        a dropped connection — is not: caching that would blank a perfectly live
        ticker for a month because one burst ran too fast.
        """
        try:
            info = _app._yf_ticker(sym).info or {}
        except Exception:  # noqa: BLE001 - one bad ticker must not kill the batch
            return sym, "", False
        name = str(info.get("longName") or info.get("shortName") or "").strip()[:200]
        return sym, name, True

    fetched = {}
    answered = {}
    if pending:
        # Deliberately shallow. Yahoo throttles bursts, and a throttled reply
        # here reads as "this fund has no name", which is the one wrong answer
        # this endpoint must not produce.
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(_load_name, sym) for sym in pending]
            for fut in as_completed(futures):
                sym, name, ok = fut.result()
                fetched[sym] = name
                answered[sym] = ok

    cacheable = [(sym, name) for sym, name in fetched.items() if answered.get(sym)]
    if cacheable:
        conn.executemany(
            "INSERT INTO security_names (ticker, name, source, updated_at) "
            "VALUES (?, ?, 'yfinance', CURRENT_TIMESTAMP) "
            "ON CONFLICT(ticker) DO UPDATE SET "
            "name = excluded.name, source = excluded.source, updated_at = excluded.updated_at",
            cacheable,
        )
        conn.commit()
    conn.close()

    descriptions.update({sym: name for sym, name in fetched.items() if name})
    unresolved = [sym for sym in requested if not descriptions.get(sym)]
    return jsonify(descriptions=descriptions, unresolved=unresolved, truncated=truncated)


@_route("/api/gains-losses/chart", methods=["GET"])
def gains_losses_chart():
    """Cumulative portfolio G/L over time using yfinance, plus realized events."""
    import math, warnings
    from datetime import date as date_type
    import yfinance as yf
    warnings.filterwarnings("ignore")

    period = request.args.get("period", "1y")
    conn = _app.get_connection()
    _app._ensure_basis_columns(conn)
    scope = _app._get_gains_losses_profile_scope(conn)
    profile_id = scope["primary_profile_id"]
    holding_profile_ids = scope["holding_profile_ids"]
    transaction_profile_ids = scope["transaction_profile_ids"]
    holding_placeholders = ",".join("?" * len(holding_profile_ids))
    txn_placeholders = ",".join("?" * len(transaction_profile_ids))
    basis_total = _app._basis_total_expr("")

    cat_param = request.args.get("category", "").strip()
    cat_ids = [c.strip() for c in cat_param.split(",") if c.strip()] if cat_param else []
    sub_ids = _app._parse_subcategory_ids(request.args.get("subcategory"))
    sub_tickers = _app._subcategory_ticker_set(conn, holding_profile_ids, sub_ids)

    rows = conn.execute(
        f"""SELECT ticker,
                  SUM(COALESCE(quantity, 0)) AS quantity,
                  CASE WHEN SUM(COALESCE(quantity, 0)) > 0
                       THEN SUM(COALESCE({basis_total}, 0)) / SUM(COALESCE(quantity, 0))
                       ELSE 0 END AS price_paid,
                  SUM(COALESCE({basis_total}, 0)) AS purchase_value,
                  SUM(COALESCE(total_divs_received, 0)) AS total_divs_received,
                  MAX(classification_type) AS classification_type
           FROM all_account_info
           WHERE {basis_total} IS NOT NULL AND {basis_total} > 0
             AND profile_id IN ({holding_placeholders})
           GROUP BY ticker
           ORDER BY ticker""",
        holding_profile_ids,
    ).fetchall()
    hdf = pd.DataFrame([dict(r) for r in rows])

    if hdf.empty:
        conn.close()
        return jsonify({"error": "No portfolio data"}), 404

    dividend_allocation = _app._gains_losses_dividend_allocation(
        conn,
        set(holding_profile_ids) | set(transaction_profile_ids),
    )
    open_dividends_by_ticker = _gains_losses_open_dividends_by_ticker(
        conn, scope, dividend_allocation,
    )
    hdf["total_divs_received"] = [
        open_dividends_by_ticker.get(ticker, stored)
        for ticker, stored in zip(hdf["ticker"], hdf["total_divs_received"])
    ]

    # Category / sub-category filter
    if cat_ids or sub_ids:
        try:
            cat_map_rows = conn.execute(
                "SELECT tc.ticker, c.name AS category_name "
                "FROM ticker_categories tc JOIN categories c ON c.id = tc.category_id "
                f"WHERE tc.profile_id IN ({holding_placeholders})",
                holding_profile_ids,
            ).fetchall()
            cat_map = pd.DataFrame([dict(r) for r in cat_map_rows])
            if not cat_map.empty:
                cat_map = cat_map.drop_duplicates(subset="ticker", keep="first")
                hdf = hdf.merge(cat_map, on="ticker", how="left")
            else:
                hdf["category_name"] = None
            if "classification_type" in hdf.columns:
                mask = hdf["category_name"].isna() | (hdf["category_name"] == "")
                hdf.loc[mask, "category_name"] = hdf.loc[mask, "classification_type"].map(
                    lambda c: _app._CLASSIFICATION_NAMES.get(str(c).strip(), str(c).strip()) if pd.notna(c) else "Other"
                )
            hdf["category_name"] = hdf["category_name"].fillna("Other")

            cats = conn.execute(
                f"SELECT id, name FROM categories WHERE profile_id IN ({holding_placeholders}) ORDER BY sort_order, name",
                holding_profile_ids,
            ).fetchall()
            cat_names = [c["name"] for c in cats if str(c["id"]) in cat_ids]
            hdf = hdf[hdf["category_name"].isin(cat_names) | hdf["ticker"].isin(sub_tickers)]
        except Exception:
            pass

    # Realized events (from watchlist_sold + transactions)
    sold_rows = conn.execute(
        "SELECT ticker, buy_price, sell_price, shares_sold, sell_date, divs_received "
        "FROM watchlist_sold WHERE sell_date IS NOT NULL AND sell_date != '' ORDER BY sell_date"
    ).fetchall()

    realized_events = []
    for sr in sold_rows:
        sr = dict(sr)
        try:
            bp = float(sr.get("buy_price") or 0)
            sp = float(sr.get("sell_price") or 0)
            sh = float(sr.get("shares_sold") or 0)
            dv = float(sr.get("divs_received") or 0)
            pgl = (sp - bp) * sh
            tgl = pgl + dv
            realized_events.append({
                "date": sr["sell_date"], "ticker": sr["ticker"],
                "price_gl": round(pgl, 2), "total_gl": round(tgl, 2),
            })
        except (TypeError, ValueError):
            pass

    # Also include SELL transactions for the selected account scope.
    txn_sell = conn.execute(
        f"""SELECT t.id AS sell_txn_id, t.ticker, t.profile_id, t.price_per_share, t.shares,
                   t.transaction_date, t.realized_gain, t.notes
           FROM transactions t
           WHERE t.transaction_type = 'SELL'
             AND t.profile_id IN ({txn_placeholders})
             AND t.transaction_date IS NOT NULL AND t.transaction_date != ''
           ORDER BY t.transaction_date, {_app._transaction_order_expression(conn, 't')}, t.id""",
        transaction_profile_ids,
    ).fetchall()

    for tr in txn_sell:
        tr = dict(tr)
        if _app._is_transfer_txn(tr.get("notes")):
            continue
        try:
            rg = float(tr.get("realized_gain") or 0)
            divs = dividend_allocation["sell_dividends"].get(tr["sell_txn_id"], 0.0)
            realized_events.append({
                "date": tr["transaction_date"], "ticker": tr["ticker"],
                "price_gl": round(rg, 2), "total_gl": round(rg + divs, 2),
            })
        except (TypeError, ValueError):
            pass
    realized_events.sort(key=lambda x: x["date"])

    conn.close()

    if hdf.empty:
        return jsonify({"error": "No holdings in selected categories"}), 404

    for c in ["quantity", "price_paid", "purchase_value", "total_divs_received"]:
        hdf[c] = pd.to_numeric(hdf[c], errors="coerce").fillna(0)

    period_map = {
        "3mo": dict(period="3mo"), "6mo": dict(period="6mo"),
        "1y":  dict(period="1y"),  "2y":  dict(period="2y"),
        "3y":  dict(period="3y"),  "5y":  dict(period="5y"),
    }
    yf_kwargs = period_map.get(period, dict(period="1y"))
    period_labels = {
        "3mo": "3 Months", "6mo": "6 Months", "1y": "1 Year",
        "2y": "2 Years", "3y": "3 Years", "5y": "5 Years",
    }
    period_label = period_labels.get(period, period)

    def _safe(v):
        if v is None:
            return None
        try:
            f = float(v)
            return None if (math.isnan(f) or math.isinf(f)) else round(f, 2)
        except (TypeError, ValueError):
            return None

    try:
        tickers_list = hdf["ticker"].tolist()
        raw = _app._chunked_yf_download(
            " ".join(tickers_list), **yf_kwargs, interval="1d",
            progress=False, auto_adjust=True,
        )

        if raw.empty or "Close" not in (raw.columns.get_level_values(0) if isinstance(raw.columns, pd.MultiIndex) else raw.columns):
            return jsonify({"error": "No price data from Yahoo Finance"}), 500

        if isinstance(raw.columns, pd.MultiIndex):
            close = raw["Close"]
        else:
            close = raw[["Close"]]
            close.columns = [tickers_list[0]]

        # Build portfolio cost basis and shares vectors
        total_cost = hdf["purchase_value"].sum()

        # Cumulative portfolio value over time
        dates = close.index
        port_values = pd.Series(0.0, index=dates)
        for _, h in hdf.iterrows():
            t = h["ticker"]
            if t in close.columns:
                port_values += close[t].ffill().fillna(0) * h["quantity"]

        price_gl = (port_values - total_cost).round(2)

        # For total G/L, prorate total_divs_received linearly across the period
        total_divs = hdf["total_divs_received"].sum()
        n_days = len(dates)
        div_series = pd.Series(
            [total_divs * (i + 1) / n_days for i in range(n_days)],
            index=dates,
        )
        total_gl = (price_gl + div_series).round(2)

        # Downsample for performance
        step = max(1, n_days // 250)
        sampled_dates = [dates[i].strftime("%Y-%m-%d") for i in range(0, n_days, step)]
        sampled_price_gl = [_safe(price_gl.iloc[i]) for i in range(0, n_days, step)]
        sampled_total_gl = [_safe(total_gl.iloc[i]) for i in range(0, n_days, step)]

        # Per-ticker G/L for bar chart
        ticker_gl = []
        for _, h in hdf.iterrows():
            t = h["ticker"]
            if t in close.columns:
                last = close[t].dropna()
                if len(last) > 0:
                    cv = float(last.iloc[-1]) * h["quantity"]
                    pv = h["purchase_value"]
                    dv = h["total_divs_received"]
                    ticker_gl.append({
                        "ticker": t,
                        "price_gl": _safe(cv - pv),
                        "total_gl": _safe(cv - pv + dv),
                    })
        ticker_gl.sort(key=lambda x: x["total_gl"] or 0, reverse=True)

        return jsonify(
            dates=sampled_dates,
            price_gl=sampled_price_gl,
            total_gl=sampled_total_gl,
            period_label=period_label,
            realized_events=realized_events,
            ticker_gl=ticker_gl,
        )

    except Exception as e:
        import traceback
        return jsonify({"error": str(e), "detail": traceback.format_exc(limit=3)}), 500



def register_routes(app_module):
    """Add this module's routes to the Flask app in ``app_module`` (app.py).

    The first app module registered is the one helpers are read from. A test
    run can import app.py twice under two names (``app`` and ``backend.app``);
    both get the routes, and the first one's helpers and patches apply.
    """
    global _app
    if _app is None:
        _app = app_module
    for rule, options, fn in _routes:
        app_module.app.route(rule, **options)(fn)

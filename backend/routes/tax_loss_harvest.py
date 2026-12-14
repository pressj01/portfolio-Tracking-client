"""Tax-Loss Harvesting

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Tax-Loss Harvesting ────────────────────────────────────────────────────────

@_route("/api/tax-loss/candidates", methods=["GET"])
def tax_loss_candidates():
    """Per-lot tax-loss harvest candidates with wash-sale status."""
    conn = _app.get_connection()
    try:
        scope = _app._get_gains_losses_profile_scope(conn)
        result = _app.tax_loss.build_candidates(conn, scope)
        # Lots and blocking purchases are per account; name the account rather
        # than leaving the reader with a bare profile number.
        account_ids = {c["profile_id"] for c in result["candidates"]}
        for candidate in result["candidates"]:
            account_ids.update(o["profile_id"] for o in candidate["wash_offenders"])
        names = _app._load_profile_name_map(conn, sorted(account_ids)) if account_ids else {}
        for candidate in result["candidates"]:
            candidate["account_name"] = names.get(candidate["profile_id"])
            candidate["wash_offenders"] = [
                {**o, "account_name": names.get(o["profile_id"])}
                for o in candidate["wash_offenders"]
            ]
        return jsonify(result)
    finally:
        conn.close()


@_route("/api/tax-loss/summary", methods=["GET"])
def tax_loss_summary():
    """Combined summary: harvestable loss, YTD realized, net after harvest."""
    conn = _app.get_connection()
    try:
        scope = _app._get_gains_losses_profile_scope(conn)
        cands = _app.tax_loss.build_candidates(conn, scope)
        ytd = _app.tax_loss.ytd_realized(conn, scope)
        s = cands["summary"]
        net_after = float(ytd["ytd_realized"]) + float(s["harvestable_loss"])
        return jsonify({
            "harvestable_loss": s["harvestable_loss"],
            "blocked_loss": s["blocked_loss"],
            "candidate_count": s["candidate_count"],
            "est_tax_saved": s["est_tax_saved"],
            "ytd_realized": ytd["ytd_realized"],
            "ytd_sell_count": ytd["ytd_sell_count"],
            "net_after_harvest": round(net_after, 2),
            "year": ytd["year"],
            "rates": cands["rates"],
            "as_of": cands["as_of"],
        })
    finally:
        conn.close()


@_route("/api/tax-loss/replacements", methods=["GET"])
def tax_loss_replacements():
    """Replacement suggestions for a losing ticker."""
    ticker = (request.args.get("ticker") or "").strip().upper()
    if not ticker:
        return jsonify(error="ticker query parameter is required"), 400
    conn = _app.get_connection()
    try:
        scope = _app._get_gains_losses_profile_scope(conn)
        suggestions = _app.tax_loss.candidate_replacements(conn, ticker, scope)
        return jsonify({"ticker": ticker, "suggestions": suggestions})
    finally:
        conn.close()


@_route("/api/tax-loss/plan", methods=["GET"])
def tax_loss_plan_list():
    """List planned/dismissed harvests for the current profile scope."""
    conn = _app.get_connection()
    try:
        scope = _app._get_gains_losses_profile_scope(conn)
        pids = scope["transaction_profile_ids"]
        placeholders = ",".join("?" * len(pids))
        rows = conn.execute(
            f"""SELECT id, profile_id, ticker, buy_txn_id, shares,
                       est_loss, est_tax_saved, replacement, status, notes, created_at
                FROM tax_loss_plan
                WHERE profile_id IN ({placeholders})
                ORDER BY created_at DESC, id DESC""",
            pids,
        ).fetchall()
        return jsonify({"plans": [dict(r) for r in rows]})
    finally:
        conn.close()


@_route("/api/tax-loss/plan", methods=["POST"])
def tax_loss_plan_create():
    """Add or update a planned harvest."""
    data = request.get_json(force=True, silent=True) or {}
    ticker = (data.get("ticker") or "").strip().upper()
    if not ticker:
        return jsonify(error="ticker is required"), 400
    try:
        shares = float(data.get("shares") or 0)
        est_loss = float(data.get("est_loss") or 0)
    except (TypeError, ValueError):
        return jsonify(error="shares and est_loss must be numeric"), 400
    if shares <= 0:
        return jsonify(error="shares must be > 0"), 400

    buy_txn_id = data.get("buy_txn_id")
    est_tax_saved = data.get("est_tax_saved")
    replacement = (data.get("replacement") or "").strip().upper() or None
    notes = data.get("notes")
    status = (data.get("status") or "planned").strip().lower()
    if status not in ("planned", "executed", "dismissed"):
        status = "planned"

    conn = _app.get_connection()
    try:
        scope = _app._get_gains_losses_profile_scope(conn)
        profile_id = scope["primary_profile_id"]

        plan_id = data.get("id")
        if plan_id:
            conn.execute(
                """UPDATE tax_loss_plan
                   SET ticker = ?, buy_txn_id = ?, shares = ?, est_loss = ?,
                       est_tax_saved = ?, replacement = ?, status = ?, notes = ?
                   WHERE id = ?""",
                (ticker, buy_txn_id, shares, est_loss, est_tax_saved,
                 replacement, status, notes, plan_id),
            )
        else:
            cur = conn.execute(
                """INSERT INTO tax_loss_plan
                   (profile_id, ticker, buy_txn_id, shares, est_loss,
                    est_tax_saved, replacement, status, notes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (profile_id, ticker, buy_txn_id, shares, est_loss,
                 est_tax_saved, replacement, status, notes),
            )
            plan_id = cur.lastrowid
        conn.commit()
        return jsonify({"ok": True, "id": plan_id})
    finally:
        conn.close()


@_route("/api/tax-loss/plan/<int:plan_id>", methods=["DELETE"])
def tax_loss_plan_delete(plan_id):
    conn = _app.get_connection()
    try:
        conn.execute("DELETE FROM tax_loss_plan WHERE id = ?", (plan_id,))
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


def _check_tax_advantaged(conn, profile_id):
    """Return profile name if the selected profile is tax-advantaged, else None."""
    if profile_id == 1:
        return None
    row = conn.execute("SELECT name FROM profiles WHERE id = ?", (profile_id,)).fetchone()
    name = dict(row).get("name") if row else None
    return name if _app.tax_report.is_tax_advantaged(name) else None


@_route("/api/tax-report/years", methods=["GET"])
def tax_report_years():
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    try:
        adv = _check_tax_advantaged(conn, profile_id)
        if adv:
            return jsonify({"years": [], "tax_advantaged": True, "profile_name": adv})
        years = _app.tax_report.available_years(conn, profile_id)
        return jsonify({"years": years})
    finally:
        conn.close()


@_route("/api/tax-report/summary", methods=["GET"])
def tax_report_summary():
    profile_id = _app.get_profile_id()
    try:
        year = int(request.args.get("year", "0"))
    except ValueError:
        return jsonify({"error": "year must be an integer"}), 400
    if year <= 0:
        return jsonify({"error": "year is required"}), 400
    conn = _app.get_connection()
    try:
        adv = _check_tax_advantaged(conn, profile_id)
        if adv:
            return jsonify({"tax_advantaged": True, "profile_name": adv,
                            "year": year})
        return jsonify(_app.tax_report.build_summary(conn, profile_id, year))
    except Exception as e:
        import traceback
        return jsonify({"error": str(e), "detail": traceback.format_exc(limit=3)}), 500
    finally:
        conn.close()


@_route("/api/tax-report/overrides", methods=["GET"])
def tax_report_list_overrides():
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    try:
        rows = conn.execute(
            "SELECT ticker, year, treatment, qualified_pct, ordinary_pct, roc_pct, total_amount, updated_at FROM dividend_tax_overrides "
            "WHERE profile_id = ? ORDER BY ticker, year",
            (profile_id,),
        ).fetchall()
        return jsonify({"overrides": [dict(r) for r in rows]})
    finally:
        conn.close()


@_route("/api/tax-report/overrides", methods=["PUT"])
def tax_report_set_override():
    """Body: {ticker, year (0 = all years), treatment in qualified|ordinary|roc|split|default}.
    Treatment of 'default' deletes the override."""
    profile_id = _app.get_profile_id()
    data = request.get_json(force=True) or {}
    ticker = (data.get("ticker") or "").strip().upper()
    treatment = (data.get("treatment") or "").strip().lower()
    try:
        year = int(data.get("year", 0))
    except (TypeError, ValueError):
        return jsonify({"error": "year must be an integer"}), 400
    if not ticker:
        return jsonify({"error": "ticker is required"}), 400
    if treatment not in ("qualified", "ordinary", "roc", "split", "default"):
        return jsonify({"error": "treatment must be qualified, ordinary, roc, split, or default"}), 400

    split_defaults = {
        "qualified": (100.0, 0.0, 0.0),
        "ordinary": (0.0, 100.0, 0.0),
        "roc": (0.0, 0.0, 100.0),
    }
    if treatment == "split":
        try:
            qualified_pct = float(data.get("qualified_pct", 0))
            ordinary_pct = float(data.get("ordinary_pct", 0))
            roc_pct = float(data.get("roc_pct", 0))
        except (TypeError, ValueError):
            return jsonify({"error": "split percentages must be numbers"}), 400
        if min(qualified_pct, ordinary_pct, roc_pct) < 0 or max(qualified_pct, ordinary_pct, roc_pct) > 100:
            return jsonify({"error": "split percentages must be between 0 and 100"}), 400
        if abs((qualified_pct + ordinary_pct + roc_pct) - 100.0) > 0.01:
            return jsonify({"error": "qualified, ordinary, and ROC percentages must sum to 100"}), 400
    else:
        qualified_pct, ordinary_pct, roc_pct = split_defaults.get(treatment, (None, None, None))

    total_amount = data.get("total_amount")
    if total_amount in ("", None):
        total_amount = None
    else:
        try:
            total_amount = float(total_amount)
        except (TypeError, ValueError):
            return jsonify({"error": "total amount must be a number"}), 400
        if total_amount < 0:
            return jsonify({"error": "total amount cannot be negative"}), 400

    conn = _app.get_connection()
    try:
        if treatment == "default":
            conn.execute(
                "DELETE FROM dividend_tax_overrides WHERE ticker = ? AND profile_id = ? AND year = ?",
                (ticker, profile_id, year),
            )
        else:
            conn.execute(
                "INSERT INTO dividend_tax_overrides (ticker, profile_id, year, treatment, qualified_pct, ordinary_pct, roc_pct, total_amount) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(ticker, profile_id, year) DO UPDATE SET "
                "treatment = excluded.treatment, qualified_pct = excluded.qualified_pct, "
                "ordinary_pct = excluded.ordinary_pct, roc_pct = excluded.roc_pct, "
                "total_amount = excluded.total_amount, "
                "updated_at = CURRENT_TIMESTAMP",
                (ticker, profile_id, year, treatment, qualified_pct, ordinary_pct, roc_pct, total_amount),
            )
        conn.commit()
        return jsonify({"ok": True})
    finally:
        conn.close()


@_route("/api/tax-report/export", methods=["GET"])
def tax_report_export():
    """Download CSV for the given year. format=1099div | 8949 | dividends | lots."""
    import io, csv
    profile_id = _app.get_profile_id()
    try:
        year = int(request.args.get("year", "0"))
    except ValueError:
        return jsonify({"error": "year must be an integer"}), 400
    if year <= 0:
        return jsonify({"error": "year is required"}), 400
    fmt = (request.args.get("format") or "dividends").strip().lower()

    conn = _app.get_connection()
    try:
        summary = _app.tax_report.build_summary(conn, profile_id, year)
    finally:
        conn.close()

    buf = io.StringIO()
    writer = csv.writer(buf)

    if fmt == "1099div":
        writer.writerow(["Box", "Description", "Amount"])
        p = summary["form_1099_div_preview"]
        writer.writerow(["1a", "Total Ordinary Dividends", p["box_1a_total_ordinary"]])
        writer.writerow(["1b", "Qualified Dividends", p["box_1b_qualified"]])
        writer.writerow(["3", "Nondividend Distributions (ROC)", p["box_3_nondividend_distributions"]])
        filename = f"1099-div-preview-{year}.csv"
    elif fmt == "8949":
        writer.writerow(["Description", "Date Acquired", "Date Sold", "Proceeds",
                         "Cost Basis", "Gain/Loss", "Term", "Holding Days"])
        for lot in summary["realized"]["lots"]:
            writer.writerow([
                f"{lot['shares']} sh {lot['ticker']}",
                lot["buy_date"] or "",
                lot["sell_date"] or "",
                lot["proceeds"],
                lot["cost"],
                lot["gain"],
                "Long-Term" if lot["term"] == "LT" else "Short-Term",
                lot["holding_days"] if lot["holding_days"] is not None else "",
            ])
        filename = f"form-8949-preview-{year}.csv"
    elif fmt == "lots":
        writer.writerow(["Ticker", "Shares", "Buy Date", "Buy Price", "Sell Date",
                         "Sell Price", "Proceeds", "Cost", "Gain/Loss", "Term",
                         "Holding Days"])
        for lot in summary["realized"]["lots"]:
            writer.writerow([
                lot["ticker"], lot["shares"],
                lot["buy_date"] or "", lot["buy_price"],
                lot["sell_date"] or "", lot["sell_price"],
                lot["proceeds"], lot["cost"], lot["gain"], lot["term"],
                lot["holding_days"] if lot["holding_days"] is not None else "",
            ])
        filename = f"realized-lots-{year}.csv"
    else:
        writer.writerow(["Ticker", "Classification", "Treatment", "Override?",
                         "Qualified", "Ordinary", "ROC", "Total", "Payments"])
        for row in summary["dividends"]["by_ticker"]:
            writer.writerow([
                row["ticker"], row.get("classification_type") or "",
                row.get("treatment") or "",
                "Yes" if row.get("is_override") else "",
                round(row.get("qualified", 0), 2),
                round(row.get("ordinary", 0), 2),
                round(row.get("roc", 0), 2),
                round(row.get("total", 0), 2),
                row.get("count", 0),
            ])
        filename = f"dividends-by-ticker-{year}.csv"

    payload = buf.getvalue().encode("utf-8")
    from flask import Response
    return Response(
        payload,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )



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

"""Import endpoints

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import os
import pandas as pd

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Import endpoints ──────────────────────────────────────────────────────────

@_route("/api/import/excel", methods=["POST"])
def api_import_excel():
    """Import the owner's Excel spreadsheet (All Accounts sheet)."""
    blocked = _app._reject_rollup_import_target("Importing an Excel workbook")
    if blocked:
        return blocked
    profile_id = _app.get_profile_id()
    multi = request.form.get("multi_sheet", "false").lower() == "true"
    # Multi-sheet imports affect multiple profiles, so leave those backups untagged.
    _app._create_import_backup(None if multi else profile_id)
    nav_date = _app._request_nav_date()
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    path = _app._upload_path("", f.filename)
    f.save(path)
    try:
        as_txns = request.form.get("as_transactions", "false").lower() == "true"
        if multi:
            # Snapshot all existing profiles before import
            pre_snaps = {}
            if as_txns:
                conn_snap = _app.get_connection()
                all_profiles = conn_snap.execute("SELECT id FROM profiles").fetchall()
                conn_snap.close()
                for p in all_profiles:
                    pid = p["id"] if isinstance(p, dict) else p[0]
                    pre_snaps[pid] = _app._snapshot_positions(pid)
            results = _app.import_multi_excel(path, default_profile_id=profile_id)
            # Populate derived tables for each imported profile
            for r in results:
                if r["rows"] > 0:
                    pid = r["profile_id"]
                    if as_txns:
                        _app._import_as_transactions(pid, pre_snaps.get(pid, {}))
                    _app.populate_holdings(pid)
                    _app.populate_dividends(pid)
                    _app.populate_income_tracking(pid)
                    _app.populate_pillar_weights(pid)
                    if not as_txns:
                        _app._rerollup_after_import(pid)
            total = sum(r["rows"] for r in results)
            # Mark owner import as used
            conn2 = _app.get_connection()
            conn2.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("owner_import_used", "true"))
            if any(r["profile_id"] == 1 and r["rows"] > 0 for r in results):
                _app._preserve_standalone_owner_import(1, conn2)
            conn2.commit()
            conn2.close()
            # Auto-reconcile Owner quantities from sub-profiles
            _app._auto_reconcile_owner()
            _app._snapshot_nav_after_multi_profile_update(
                (r["profile_id"] for r in results if r["rows"] > 0),
                nav_date=nav_date,
            )
            return jsonify({"rows": total, "message": f"Imported {len(results)} sheets ({total} total holdings)", "details": results})
        else:
            sheet = request.form.get("sheet_name", "All Accounts")
            # Snapshot BEFORE import so we know the pre-import state
            pre_snap = _app._snapshot_positions(profile_id) if as_txns else None
            count, msg = _app.import_from_excel(path, sheet_name=sheet, profile_id=profile_id)
            # Auto-populate derived tables
            if as_txns:
                _app._import_as_transactions(profile_id, pre_snap)
            _app.populate_holdings(profile_id)
            _app.populate_dividends(profile_id)
            _app.populate_income_tracking(profile_id)
            _app.populate_pillar_weights(profile_id)
            if not as_txns:
                _app._rerollup_after_import(profile_id)
            # Mark owner import as used
            conn2 = _app.get_connection()
            conn2.execute("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", ("owner_import_used", "true"))
            _app._preserve_standalone_owner_import(profile_id, conn2)
            conn2.commit()
            conn2.close()
            # Auto-reconcile Owner quantities from sub-profiles
            _app._auto_reconcile_owner()
            _app._snapshot_nav_after_profile_update(profile_id, nav_date=nav_date)
            return jsonify({"rows": count, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


@_route("/api/import/generic", methods=["POST"])
def api_import_generic():
    """Import a generic user spreadsheet (Ticker + Shares minimum)."""
    blocked = _app._reject_rollup_import_target("A generic positions import")
    if blocked:
        return blocked
    profile_id = _app.get_profile_id()
    _app._create_import_backup(profile_id)
    nav_date = _app._request_nav_date()
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    path = _app._upload_path("", f.filename)
    f.save(path)
    try:
        multi = request.form.get("multi_sheet", "false").lower() == "true"
        as_txns = request.form.get("as_transactions", "false").lower() == "true"
        if multi:
            # Snapshot all existing profiles before import
            pre_snaps = {}
            if as_txns:
                conn_snap = _app.get_connection()
                all_profiles = conn_snap.execute("SELECT id FROM profiles").fetchall()
                conn_snap.close()
                for p in all_profiles:
                    pid = p["id"] if isinstance(p, dict) else p[0]
                    pre_snaps[pid] = _app._snapshot_positions(pid)
            results = _app.import_multi_upload(path)
            for r in results:
                if r["rows"] > 0:
                    pid = r["profile_id"]
                    if as_txns:
                        _app._import_as_transactions(pid, pre_snaps.get(pid, {}))
                    else:
                        _app._finalize_generic_positions_snapshot(pid)
                    _app.populate_holdings(pid)
                    _app.populate_dividends(pid)
                    _app.populate_income_tracking(pid)
                    if not as_txns:
                        _app._rerollup_after_import(pid)
            total = sum(r["rows"] for r in results)
            if any(r["profile_id"] == 1 and r["rows"] > 0 for r in results):
                _app._preserve_standalone_owner_import(1)
            # Auto-reconcile Owner quantities from sub-profiles
            _app._auto_reconcile_owner()
            _app._snapshot_nav_after_multi_profile_update(
                (r["profile_id"] for r in results if r["rows"] > 0),
                nav_date=nav_date,
            )
            return jsonify({"rows": total, "message": f"Imported {len(results)} portfolios ({total} total holdings)", "details": results})
        else:
            # Snapshot BEFORE import
            pre_snap = _app._snapshot_positions(profile_id) if as_txns else None
            df = pd.read_excel(path, engine="openpyxl")
            count, msg = _app.import_from_upload(df, profile_id)
            _app._preserve_standalone_owner_import(profile_id)
            if as_txns:
                _app._import_as_transactions(profile_id, pre_snap)
            else:
                _app._finalize_generic_positions_snapshot(profile_id)
            _app.populate_holdings(profile_id)
            _app.populate_dividends(profile_id)
            _app.populate_income_tracking(profile_id)
            if not as_txns:
                _app._rerollup_after_import(profile_id)
            # Auto-reconcile Owner if a sub-profile was imported
            if profile_id != 1:
                _app._auto_reconcile_owner()
            _app._snapshot_nav_after_profile_update(profile_id, nav_date=nav_date)
            return jsonify({"rows": count, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


@_route("/api/import/weekly-payouts", methods=["POST"])
def api_import_weekly():
    # Weekly payouts are portfolio-wide actuals — always store under Owner (id=1)
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    import uuid
    path = _app._upload_path("weekly_", f.filename)
    try:
        f.save(path)
        count, msg = _app.import_weekly_payouts(path, 1)
        return jsonify({"rows": count, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


@_route("/api/import/monthly-payouts", methods=["POST"])
def api_import_monthly():
    # Monthly payouts are portfolio-wide actuals — always store under Owner (id=1)
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    import uuid
    path = _app._upload_path("monthly_", f.filename)
    try:
        f.save(path)
        count, msg = _app.import_monthly_payouts(path, 1)
        return jsonify({"rows": count, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass


@_route("/api/import/monthly-payout-tickers", methods=["POST"])
def api_import_monthly_tickers():
    # Monthly payout tickers are portfolio-wide — always store under Owner (id=1)
    profile_id = 1
    if "file" not in request.files:
        return jsonify({"error": "No file uploaded"}), 400
    f = request.files["file"]
    import uuid
    path = _app._upload_path("tickers_", f.filename)
    try:
        f.save(path)
        count, msg = _app.import_monthly_payout_tickers(path, profile_id)
        return jsonify({"rows": count, "message": msg})
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    finally:
        try:
            if os.path.exists(path):
                os.remove(path)
        except OSError:
            pass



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

"""Records Check

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import g as _flask_g
from flask import has_app_context
from flask import jsonify
from flask import request
import bisect
import datetime
import os
import pandas as pd
import sqlite3
import time

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Records Check ─────────────────────────────────────────────────────────────

@_route("/api/records-check", methods=["GET"])
def api_records_check():
    """Gaps in imported transaction and dividend records (see records_check.py).

    Checks the selected portfolio; Owner and aggregates check each member
    account, since each was imported on its own. ``scope=all`` checks every
    portfolio.
    """
    is_agg, pids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        owner_rollup = _app._get_owner_source_profile_ids(conn)
        if request.args.get("scope") == "all":
            # Owner has records of its own only when it is switched on and not
            # rolling up other accounts; hidden or as a rollup, it is skipped.
            owner_own = _app._owner_profile_is_active(conn) and not owner_rollup
            pids = [
                int(row[0]) for row in conn.execute("SELECT id FROM profiles ORDER BY id")
                if int(row[0]) != 1 or owner_own
            ]
        elif not is_agg and pids == [1] and owner_rollup:
            pids = owner_rollup
        names = _app._load_profile_name_map(conn, pids)
        today = datetime.date.today()
        portfolios = []
        for pid in pids:
            report = _app.records_check.check_portfolio(conn, pid, today, _app._NON_ACTUAL_DISTRIBUTION_SOURCES)
            report["name"] = names.get(pid) or f"Portfolio {pid}"
            portfolios.append(report)
    finally:
        conn.close()
    return jsonify({
        "checked_on": today.isoformat(),
        "gap_periods": _app.records_check.GAP_PERIODS,
        "portfolios": portfolios,
    })


@_route("/api/import/transactions", methods=["POST"])
def api_import_transactions(_parsed=None, _profile_id=None, _fmt=None, _nav_date=None):
    """Import trades, dividends, and optional account-level broker activity."""
    split_conversions = 0
    if _parsed is not None:
        profile_id = int(_profile_id)
        nav_date = _nav_date
        fmt = str(_fmt or _parsed.get("source_format") or "snowball")
        parsed = _parsed
        conn = _app.get_connection()
        try:
            profile_broker_source = _app._profile_broker_source(profile_id, conn)
        finally:
            conn.close()
    else:
        profile_id = _app.get_profile_id()
        nav_date = _app._request_nav_date()
        if "file" not in request.files:
            return jsonify({"error": "No file uploaded"}), 400
        f = request.files["file"]
        fmt = request.form.get("format", "snowball")
        if fmt not in _app.TXN_PARSERS:
            return jsonify({"error": f"Unknown format: {fmt}"}), 400
        conn = _app.get_connection()
        profile_broker_source = ""
        try:
            profile_broker_source = _app._profile_broker_source(profile_id, conn)
            blocked_msg = None
            if fmt == "portfolio_export" and _app._request_aggregate_id() is not None:
                blocked_msg = "Portfolio export imports cannot be run from an Aggregate view. Select a specific portfolio first."
            elif fmt in _app._MULTI_ACCOUNT_IMPORT_FORMATS:
                # Every account block names its own portfolio, so the portfolio the
                # user happens to be viewing is not the import target.
                blocked_msg = None
            elif fmt != "portfolio_export":
                blocked_msg = _app._broker_import_target_error(profile_id, fmt, conn)
        finally:
            conn.close()
        if blocked_msg:
            return jsonify({"error": blocked_msg}), 400

        # Create a backup before any import so the user can roll back. Portfolio
        # export imports touch multiple profiles, so leave those backups untagged.
        _app._create_import_backup(
            None if fmt == "portfolio_export" or fmt in _app._MULTI_ACCOUNT_IMPORT_FORMATS else profile_id
        )

        import uuid
        import broker_accounts
        path = _app._upload_path("txn_", f.filename)
        f.save(path)
        file_account = broker_accounts.account_from_file(fmt, f.filename, path)
        if file_account:
            # A file for another portfolio's account is refused before anything
            # is written, unless the user typed the file's account ending on the
            # Import page (a click alone is too easy to do by mistake).
            confirmed = request.form.get("confirm_account", "").strip().lstrip(".") == file_account["ref"]
            conn = _app.get_connection()
            try:
                mismatch = broker_accounts.check(conn, profile_id, file_account)
                if mismatch and not confirmed:
                    try:
                        os.remove(path)
                    except OSError:
                        pass
                    return jsonify({"error": mismatch["message"], "account_match": mismatch}), 400
                broker_accounts.remember(conn, profile_id, file_account)
            finally:
                conn.close()
        try:
            parsed = _app.TXN_PARSERS[fmt](path, f.filename)
            parsed = _app._filter_shear_group_result_for_profile(parsed, profile_id)
            parsed = _app._filter_fidelity_activity_for_profile(parsed, profile_id)
            parsed = _app._convert_rbc_amounts_to_usd(parsed)
            parsed = _app._apply_investment_tickers(
                parsed, request.form.get("investment_tickers"), commit=True,
            )
            # Before the split conversions: the preview showed, and keyed them
            # by, the normalized symbols.
            parsed = _app.normalize_parsed_tickers(parsed)
            split_conversions = _app._apply_import_split_conversions(
                parsed, request.form.get("split_conversions"),
            )
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        except Exception as e:
            return jsonify({"error": f"Failed to parse file: {e}"}), 400
        finally:
            try:
                if fmt != "portfolio_export" and os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass

    from datetime import date as _date, datetime as _dt

    if parsed.get("format_type") == "combined_export":
        try:
            return _app._import_portfolio_export_workbook(
                parsed, path, profile_id, nav_date=nav_date,
                scope=_app._requested_portfolio_export_scope(),
            )
        finally:
            try:
                if os.path.exists(path):
                    os.remove(path)
            except OSError:
                pass

    if parsed.get("format_type") == "transactions_multi":
        try:
            account_map = _app._requested_multi_account_map()
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return _app._import_transactions_multi(
            parsed,
            nav_date=nav_date,
            account_map=account_map,
        )

    if parsed.get("account_name"):
        profile_name = _app._get_profile_name(profile_id)
        account_match = _app._account_match_info(
            parsed.get("account_name"),
            profile_name,
            fmt,
            profile_broker_source,
        )
        if not account_match["matched"]:
            return jsonify({"error": account_match["message"]}), 400

    if parsed.get("format_type") == "categories":
        return _app._import_snowball_categories(parsed, profile_id)

    # -- Multi-account positions import (broker All Accounts) -----------------
    if parsed.get("format_type") == "positions_multi":
        nav_only = request.form.get("nav_only", "false").lower() == "true"
        if not nav_only and _app._is_backdated_nav(nav_date):
            return jsonify({
                "error": (
                    "Backdated position files can only be imported with Record NAV only. "
                    "This prevents an older file from replacing current holdings."
                )
            }), 400
        try:
            account_map = _app._requested_multi_account_map()
            accept_broker_quantity = _app._requested_accept_broker_quantity()
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return _app._import_positions_multi(
            parsed,
            nav_date=nav_date,
            nav_only=nav_only,
            account_map=account_map,
            accept_broker_quantity=accept_broker_quantity,
        )

    # ── Positions-based import (e.g. Schwab) ─────────────────────────────────
    if parsed.get("format_type") == "positions":
        if request.form.get("nav_only", "false").lower() == "true":
            return _app._record_positions_nav_only(parsed, profile_id, nav_date)
        if (
            _app._is_backdated_nav(nav_date)
            and parsed.get("source_format") != "interactive_brokers"
        ):
            return jsonify({
                "error": (
                    "Backdated position files can only be imported with Record NAV only. "
                    "This prevents an older file from replacing current holdings."
                )
            }), 400
        try:
            accept_broker_quantity = _app._requested_accept_broker_quantity()
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        if set(accept_broker_quantity) - {profile_id}:
            # The re-send follows the selected portfolio, so a switch in between
            # would otherwise import this account's file over another one.
            return jsonify({
                "error": (
                    "The holdings to take at the broker's share count belong to a different "
                    "portfolio than the one selected. Switch back to it and try again."
                )
            }), 400
        return _app._import_positions(
            parsed,
            profile_id,
            nav_date=nav_date,
            accept_broker_quantity=accept_broker_quantity.get(profile_id),
        )

    # ── Transaction-based import (e.g. Snowball) ─────────────────────────────
    conn = _app.get_connection()
    preserve_positions = _app._should_preserve_positions_for_transaction_import(profile_id, fmt, conn)
    inserted_buys = 0
    inserted_sells = 0
    dividends_applied = 0
    duplicates_skipped = 0
    account_activity_inserted = 0
    account_activity_duplicates = 0
    tickers_with_txns = set()
    tickers_seen_txns = set()
    tickers_with_divs = set()
    original_basis_updated = 0
    original_basis_skipped = 0
    original_basis_mismatches = []
    snapshot_roll_forward = {
        "positions_updated": 0,
        "positions_created": 0,
        "trades_applied": 0,
    }
    broker_count_settled = []
    missing_sales = []

    from collections import Counter

    # Pre-aggregate dividends by (ticker, date) so multiple distribution types
    # on the same day (Cash Div + Non-Qual Div, etc.) become a single row.
    from collections import defaultdict
    import_coverage_start, import_coverage_end = _app._distribution_import_coverage(parsed)
    div_agg = defaultdict(
        lambda: {"amount": 0.0, "notes_parts": [], "ex_dates": set()}
    )
    non_div_txns = []
    for txn in parsed["transactions"]:
        if txn["type"] == "DIVIDEND":
            key = (txn["ticker"], txn["date"])
            div_agg[key]["amount"] += txn["dividend_amount"] or 0
            if txn.get("notes"):
                div_agg[key]["notes_parts"].append(txn["notes"])
            if _app._portfolio_event_date(txn.get("ex_date")):
                div_agg[key]["ex_dates"].add(
                    _app._portfolio_event_date(txn.get("ex_date")).isoformat()
                )
        else:
            non_div_txns.append(txn)

    try:
        # Insert aggregated dividends
        for (ticker, date_str), info in div_agg.items():
            explicit_ex_date = (
                next(iter(info["ex_dates"])) if len(info["ex_dates"]) == 1 else None
            )
            ex_date = _app._resolve_imported_dividend_ex_date(
                conn, ticker, profile_id, date_str, explicit_ex_date,
            )
            div_freq = _app._ticker_div_frequency(conn, ticker, profile_id)
            dup = conn.execute(
                "SELECT id, source, amount, notes FROM dividend_payments "
                "WHERE ticker = ? AND profile_id = ? AND payment_date = ?",
                (ticker, profile_id, date_str),
            ).fetchone()
            if dup:
                notes = "; ".join(dict.fromkeys(info["notes_parts"]))  # dedupe note parts
                if _app._should_replace_imported_dividend(
                    dup["source"], dup["amount"], info["amount"],
                ):
                    conn.execute(
                        "UPDATE dividend_payments SET amount = ?, source = ?, notes = ? WHERE id = ?",
                        (round(info["amount"], 2), fmt, notes, dup["id"]),
                    )
                    dividends_applied += 1
                    tickers_with_divs.add(ticker)
                elif _app._imported_dividend_is_additional(
                    dup["notes"], dup["amount"], notes, info["amount"],
                ):
                    conn.execute(
                        "UPDATE dividend_payments SET amount = ?, source = ?, notes = ? WHERE id = ?",
                        (
                            round(float(dup["amount"] or 0) + info["amount"], 2),
                            fmt,
                            _app._merge_dividend_import_notes(dup["notes"], notes),
                            dup["id"],
                        ),
                    )
                    dividends_applied += 1
                    tickers_with_divs.add(ticker)
                else:
                    duplicates_skipped += 1
                _app._update_dividend_payment_metadata(
                    conn,
                    dup["id"],
                    ex_date=ex_date,
                    coverage_start_date=import_coverage_start,
                    coverage_end_date=import_coverage_end,
                )
                _app._prune_superseded_refresh_estimates(
                    conn, ticker, profile_id, date_str, div_freq
                )
                continue

            # After a rename a broker reports earlier payments again under the
            # fund's new ticker: the payment is already here under the old one.
            if _app._renamed_dividend_twin(conn, ticker, profile_id, date_str, info["amount"]):
                duplicates_skipped += 1
                # The holding under the new ticker counts it from here on.
                tickers_with_divs.add(ticker)
                continue

            # Layered imports: the same payment can arrive from a second feed
            # stamped with a slightly different date. Treat a nearby same-amount
            # dividend as the same payment instead of double-counting it.
            if preserve_positions and _app._layered_dividend_duplicate(
                conn, ticker, profile_id, date_str, info["amount"], fmt,
            ):
                duplicates_skipped += 1
                _app._prune_superseded_refresh_estimates(
                    conn, ticker, profile_id, date_str, div_freq
                )
                continue

            notes = "; ".join(dict.fromkeys(info["notes_parts"]))  # dedupe note parts
            payment_id = conn.execute(
                "INSERT INTO dividend_payments (ticker, profile_id, payment_date, amount, source, notes) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (ticker, profile_id, date_str, round(info["amount"], 2), fmt, notes),
            ).lastrowid
            _app._update_dividend_payment_metadata(
                conn,
                payment_id,
                ex_date=ex_date,
                coverage_start_date=import_coverage_start,
                coverage_end_date=import_coverage_end,
            )
            dividends_applied += 1
            tickers_with_divs.add(ticker)
            # The projection this payment settles almost never shares its date.
            _app._prune_superseded_refresh_estimates(conn, ticker, profile_id, date_str, div_freq)

        # Insert BUY/SELL transactions
        import_hash_occ = {}
        pre_import_max_txn_id = conn.execute(
            "SELECT COALESCE(MAX(id), 0) FROM transactions"
        ).fetchone()[0]
        date_shifted_drip_ids = set()
        for txn in non_div_txns:
            ticker = txn["ticker"]
            tickers_seen_txns.add(ticker)
            ident = _app.equity_identity(
                profile_id, ticker, txn["type"], txn["date"],
                txn["shares"], txn.get("price_per_share") or 0, txn.get("fees") or 0,
            )
            import_hash_occ[ident] = import_hash_occ.get(ident, 0) + 1
            # Count-based duplicate check so legitimate identical transactions
            # (same day/qty/price) are preserved while re-imports are deduped.
            # DB count includes uncommitted inserts from this batch (same conn).
            # See _TXN_PRICE_MATCH_TOLERANCE.
            layered_drip = (
                preserve_positions
                and txn["type"] == "BUY"
                and _app._is_drip_transaction_notes(txn.get("notes"))
            )
            # Every ticker the fund has had: after a rename a broker reports the
            # earlier trades again under the new ticker.
            spellings = _app._fund_spellings(ticker)
            spelling_marks = ",".join("?" * len(spellings))
            if layered_drip:
                existing_candidates = conn.execute(
                    "SELECT price_per_share, notes FROM transactions "
                    f"WHERE UPPER(TRIM(ticker)) IN ({spelling_marks}) AND profile_id = ? "
                    "AND transaction_type = ? AND transaction_date = ? "
                    "AND ABS(shares - ?) < 0.0001",
                    (*spellings, profile_id, txn["type"], txn["date"], txn["shares"]),
                ).fetchall()
                existing_count = sum(
                    1 for candidate in existing_candidates
                    if _app._is_drip_transaction_notes(candidate["notes"])
                    and _app._layered_drip_price_matches(
                        candidate["price_per_share"], txn.get("price_per_share"), txn["shares"]
                    )
                )
                import_count = sum(
                    1 for candidate in non_div_txns
                    if candidate["date"] == txn["date"]
                    and _app._layered_drip_same_reinvestment(candidate, txn)
                )
            else:
                price_tolerance = _app._txn_price_match_tolerance(txn["shares"])
                existing_count = conn.execute(
                    f"SELECT COUNT(*) FROM transactions WHERE UPPER(TRIM(ticker)) IN ({spelling_marks}) "
                    "AND profile_id = ? AND transaction_type = ? AND transaction_date = ? "
                    "AND ABS(shares - ?) < 0.0001 AND ABS(COALESCE(price_per_share, 0) - ?) < ?",
                    (*spellings, profile_id, txn["type"], txn["date"],
                     txn["shares"], txn["price_per_share"] or 0, price_tolerance),
                ).fetchone()[0]
                import_count = sum(1 for t in non_div_txns
                                   if t["type"] == txn["type"]
                                   and str(t["ticker"] or "").strip().upper() in spellings
                                   and t["date"] == txn["date"]
                                   and t["shares"] is not None
                                   and abs(t["shares"] - txn["shares"]) < 0.0001
                                   and abs((t["price_per_share"] or 0) - (txn["price_per_share"] or 0))
                                   < price_tolerance)
            if existing_count >= import_count:
                duplicates_skipped += 1
                continue

            if layered_drip:
                shifted_id = _app._layered_drip_date_shifted_duplicate(
                    conn, profile_id, txn, non_div_txns,
                    pre_import_max_txn_id, date_shifted_drip_ids,
                )
                if shifted_id is not None:
                    date_shifted_drip_ids.add(shifted_id)
                    duplicates_skipped += 1
                    continue

            # Ensure holding exists in all_account_info
            existing = conn.execute(
                "SELECT 1 FROM all_account_info WHERE ticker = ? AND profile_id = ?",
                (ticker, profile_id),
            ).fetchone()
            if not existing and not preserve_positions:
                conn.execute(
                    "INSERT INTO all_account_info (ticker, profile_id, description, import_date) "
                    "VALUES (?, ?, ?, ?)",
                    (ticker, profile_id, "", _date.today().isoformat()),
                )

            new_id = _app.insert_equity_transaction(
                conn,
                ticker,
                profile_id,
                transaction_type=txn["type"],
                transaction_date=txn["date"],
                shares=txn["shares"],
                price_per_share=txn["price_per_share"],
                fees=txn["fees"],
                notes=txn.get("notes", ""),
                dedupe_hash=_app.stored_equity_hash(_app.equity_identity_hash(ident), import_hash_occ[ident]),
            )
            if new_id is None:
                duplicates_skipped += 1
                continue

            if txn["type"] == "BUY":
                inserted_buys += 1
            else:
                inserted_sells += 1
            tickers_with_txns.add(ticker)

        account_activity_inserted, account_activity_duplicates = (
            _app._import_account_activity_rows(
                conn,
                profile_id,
                parsed.get("account_activity") or [],
                parsed.get("source_format") or fmt,
            )
        )
        _app._record_account_activity_coverage(
            conn, profile_id, parsed, parsed.get("source_format") or fmt,
        )
        conn.commit()

        if preserve_positions:
            # Ahead of the IB roll-forward, which moves the count this sets.
            broker_count_settled = _app._settle_broker_file_positions(conn, profile_id)
            tickers_seen_txns.update(item["ticker"] for item in broker_count_settled)
            conn.commit()

        if preserve_positions and fmt == "interactive_brokers_transactions":
            snapshot_roll_forward = _app._roll_forward_interactive_brokers_snapshot(
                conn, profile_id,
            )
            conn.commit()

        # Rollup each ticker that had BUY/SELL inserts
        if not preserve_positions:
            for ticker in tickers_with_txns:
                _app._rollup_transactions(ticker, profile_id, conn)
        else:
            for ticker in tickers_seen_txns:
                basis_result = _app._refresh_original_basis_from_transactions(ticker, profile_id, conn)
                if basis_result.get("status") == "updated":
                    original_basis_updated += 1
                elif basis_result.get("status") == "share_mismatch":
                    original_basis_skipped += 1
                    if len(original_basis_mismatches) < 10:
                        original_basis_mismatches.append(basis_result)
                _app._sync_preserved_position_purchase_date(ticker, profile_id, conn)
                # Broker-managed quantities stay put, but surface the reinvested
                # share/cash totals from the freshly imported [DRIP] buys.
                _app._refresh_drip_tracking_from_transactions(ticker, profile_id, conn)
            conn.commit()

        # Recompute dividend totals from dividend_payments for affected tickers
        for ticker in tickers_with_divs:
            _app._store_imported_dividend_totals(conn, ticker, profile_id, fmt)

        _app._preserve_standalone_owner_import(profile_id, conn)
        conn.commit()
        missing_sales = _app._missing_sale_positions(
            conn, profile_id, tickers_seen_txns | tickers_with_txns,
        )

        # Run standard post-import chain
        _app.populate_holdings(profile_id)
        _app.populate_dividends(profile_id)
        _app.populate_income_tracking(profile_id)
        _app._snapshot_nav_after_profile_update(profile_id, nav_date=nav_date)

    except Exception as e:
        conn.close()
        return jsonify({"error": f"Import failed: {e}"}), 500
    finally:
        conn.close()

    # Build a clear, plain-English summary of what happened.
    total_new = (
        inserted_buys + inserted_sells + dividends_applied
        + account_activity_inserted
    )
    total_duplicates = duplicates_skipped + account_activity_duplicates
    parts = []
    if total_new == 0 and total_duplicates > 0:
        parts.append(
            f"Nothing new to import — all {total_duplicates} record"
            f"{'s' if total_duplicates != 1 else ''} in this file "
            f"{'are' if total_duplicates != 1 else 'is'} already in your records, "
            f"so nothing was added. (This is normal when re-importing a file you've "
            f"imported before.)"
        )
    else:
        parts.append(
            f"Imported {inserted_buys} buy{'s' if inserted_buys != 1 else ''}, "
            f"{inserted_sells} sell{'s' if inserted_sells != 1 else ''}, and "
            f"{dividends_applied} dividend{'s' if dividends_applied != 1 else ''}."
        )
        if account_activity_inserted:
            parts.append(
                f"Captured {account_activity_inserted} account activity "
                f"record{'s' if account_activity_inserted != 1 else ''} for "
                "whole-account performance calculations."
            )
        if total_duplicates:
            parts.append(
                f"{total_duplicates} record"
                f"{'s' if total_duplicates != 1 else ''} already in your records "
                f"{'were' if total_duplicates != 1 else 'was'} skipped."
            )
    if split_conversions:
        parts.append(
            f"{split_conversions} pre-split trade{'s were' if split_conversions != 1 else ' was'} "
            "converted to post-split shares, as chosen in the preview."
        )

    if preserve_positions:
        parts.append("Your current share counts were kept from the broker positions import.")
        if broker_count_settled:
            settled = ", ".join(
                f"{item['ticker']} ({item['kept_quantity']:g} to {item['broker_quantity']:g})"
                for item in broker_count_settled
            )
            parts.append(
                "The sales in this file explain the drop the positions import held back, "
                f"so the broker's share count is now used for {settled}."
            )
        if snapshot_roll_forward["trades_applied"]:
            parts.append(
                f"Applied {snapshot_roll_forward['trades_applied']} trade"
                f"{'s' if snapshot_roll_forward['trades_applied'] != 1 else ''} "
                "that occurred after the IB positions snapshot."
            )
        if original_basis_updated:
            parts.append(
                f"Cost basis was refreshed for {original_basis_updated} ticker"
                f"{'s' if original_basis_updated != 1 else ''}."
            )
        if original_basis_skipped:
            shown = [m.get("ticker", "?") for m in original_basis_mismatches]
            more = original_basis_skipped - len(shown)
            ticker_list = ", ".join(shown) + (f", +{more} more" if more > 0 else "")
            parts.append(
                f"Cost basis was left unchanged for {original_basis_skipped} ticker"
                f"{'s' if original_basis_skipped != 1 else ''} because this file's "
                f"transaction history doesn't add up to their current share count"
                f"{'s' if original_basis_skipped != 1 else ''} — usually that means the "
                f"export doesn't go back far enough to cover the full position: {ticker_list}."
            )

    if missing_sales:
        parts.append(_app._missing_sale_message(missing_sales))

    # Imported actual payments can immediately change the recurring pay-date
    # pattern, so no caller should continue serving the pre-import schedule.
    _app._clear_dividend_event_caches()
    return jsonify({
        "missing_sales": missing_sales,
        "inserted_buys": inserted_buys,
        "inserted_sells": inserted_sells,
        "dividends_applied": dividends_applied,
        "duplicates_skipped": duplicates_skipped,
        "account_activity_inserted": account_activity_inserted,
        "account_activity_duplicates_skipped": account_activity_duplicates,
        "original_basis_updated": original_basis_updated,
        "original_basis_skipped": original_basis_skipped,
        "original_basis_mismatches": original_basis_mismatches,
        "snapshot_roll_forward": snapshot_roll_forward,
        "broker_count_settled": broker_count_settled,
        "split_conversions": split_conversions,
        "message": " ".join(parts),
    })


def _nav_history_flows(conn, profile_ids, first_date, last_date):
    """Money into (+) and out of (-) the recorded value, for the Total Return line.

    A broker-synced account's recorded value is the broker's own positions and
    cash, so every dividend is already in it (reinvested as shares or held as
    cash); only deposits, withdrawals and transfers move money in or out.
    Adding dividends on top would count them twice. A manually kept
    portfolio's value is shares x price and never sees a paid dividend, so
    there the dividend is the money that left.
    """
    managed = [pid for pid in profile_ids if _app._profile_is_positions_managed(pid, conn)]
    manual = [pid for pid in profile_ids if pid not in managed]
    flows = []
    try:
        if manual:
            placeholders = ",".join("?" * len(manual))
            payment_rows = conn.execute(
                f"""SELECT payment_date, amount, source
                    FROM dividend_payments
                    WHERE profile_id IN ({placeholders})
                      AND payment_date > ? AND payment_date <= ?""",
                [*manual, first_date, last_date],
            ).fetchall()
            flows.extend(_app.dividend_outflows(payment_rows))
        if managed:
            placeholders = ",".join("?" * len(managed))
            activity_rows = conn.execute(
                f"""SELECT profile_id, activity_date, direction, base_amount,
                           ticker, quantity, price_per_share
                    FROM account_activity
                    WHERE profile_id IN ({placeholders})
                      AND performance_treatment = 'EXTERNAL_FLOW'
                      AND activity_date > ? AND activity_date <= ?""",
                [*managed, first_date, last_date],
            ).fetchall()

            def price_on(ticker, _day):
                # An unpaired security transfer (an ACAT in or out) carries no
                # price; the stored price keeps the chart load off the network.
                row = conn.execute(
                    """SELECT MAX(current_price) FROM all_account_info
                       WHERE UPPER(ticker) = ? AND current_price > 0""",
                    (str(ticker).upper(),),
                ).fetchone()
                return float(row[0]) if row and row[0] else None

            activity, _unvalued = _app.activity_flows(activity_rows, price_on)
            flows.extend(activity)
    except sqlite3.OperationalError:
        # Minimal/older databases may lack the activity or payment tables.
        pass
    return flows


def _nav_history_flow_gaps(conn, profile_ids, first_date, last_date):
    """Broker accounts whose imported deposit/withdrawal record misses the chart.

    Only broker-synced accounts count: a manual portfolio's Total Return line
    rests on its dividend ledger, not on imported account activity.
    """
    managed = [pid for pid in profile_ids if _app._profile_is_positions_managed(pid, conn)]
    if not managed:
        return []
    spans = {pid: [] for pid in managed}
    try:
        placeholders = ",".join("?" * len(managed))
        for row in conn.execute(
            f"""SELECT profile_id, start_date, end_date FROM account_activity_coverage
                WHERE profile_id IN ({placeholders})""",
            managed,
        ).fetchall():
            spans[int(row["profile_id"])].append((row["start_date"], row["end_date"]))
    except sqlite3.OperationalError:
        # Older databases have no coverage table: no deposit history either.
        pass
    return _app.flow_coverage_gaps(first_date, last_date, spans, _app._load_profile_name_map(conn, managed))


@_route("/api/performance/inception", methods=["GET"])
def api_performance_inception():
    """First trade, purchase, or import date of the active portfolio.

    The shared date-range buttons gray out a preset whose start is earlier
    than this, because that window does not exist yet for this portfolio.
    """
    _is_aggregate, profile_ids = _app.get_profile_filter()
    if not profile_ids:
        return jsonify({"inception_date": None})
    conn = _app.get_connection()
    try:
        placeholders = ",".join("?" * len(profile_ids))
        holdings = [dict(row) for row in conn.execute(
            f"""SELECT purchase_date, import_date FROM all_account_info
                WHERE profile_id IN ({placeholders}) AND quantity > 0""",
            profile_ids,
        )]
        try:
            transactions = [dict(row) for row in conn.execute(
                f"""SELECT transaction_date FROM transactions
                    WHERE profile_id IN ({placeholders}) AND transaction_date IS NOT NULL""",
                profile_ids,
            )]
        except sqlite3.OperationalError:
            transactions = []
    finally:
        conn.close()
    return jsonify({"inception_date": _app._portfolio_inception_date(holdings, transactions)})


@_route("/api/monthly-report", methods=["GET"])
def monthly_portfolio_report():
    import monthly_report as report
    import option_trade_tracker as options

    today = datetime.date.today()
    try:
        first, last = report.window(request.args.get("month", ""), today)
    except ValueError:
        return jsonify(error="Choose a current or past month in YYYY-MM format."), 400
    prior_end = first - datetime.timedelta(days=1)
    history = api_nav_history().get_json()
    aggregate, profiles = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        ids = _app._cash_profile_ids_for_read(conn, aggregate, profiles)
        option_ids = options._option_trade_read_scope(conn, aggregate, profiles)[0] if profiles else []
        trades = options.load_trades(conn, option_ids)
        plan = _app._cash_flow_plan_for_scope(conn)

        def summarize(start, end):
            gaps = _nav_history_flow_gaps(conn, ids, report.close_date(start - datetime.timedelta(days=1)),
                                          report.close_date(end))
            payments = report.income(conn, ids, start, end, _app._distribution_coverage_contains_window)
            realized = [float(e["amount"]) for t in trades for e in t.get("realized_events") or []
                        if start.isoformat() <= str(e.get("date") or "")[:10] <= end.isoformat()]
            budget = _app._expand_cash_flow_plan(conn, plan["id"], start, 1)[0]
            return dict(month=start.isoformat()[:7], end=end.isoformat(),
                        performance=report.performance(history, start, end, gaps, to_date=end >= today),
                        income=payments, expenses=budget["expenses"],
                        options=dict(count=len(realized), net=round(sum(realized), 2)))

        return jsonify(as_of=today.isoformat(), plan=plan["name"],
                       current=summarize(first, last), previous=summarize(prior_end.replace(day=1), prior_end))
    finally:
        conn.close()


@_route("/api/nav/history", methods=["GET"])
def api_nav_history():
    """Return portfolio NAV snapshots for the current profile."""
    start = request.args.get("start")

    def trim_incompatible_position_history(rows, profile_id, conn):
        return _trim_incompatible_position_nav_history(rows, profile_id, conn)

    def history_payload(rows, flow_profile_ids, conn):
        trading_day_rows = [
            row for row in rows if _app.is_nyse_trading_day(row["nav_date"])
        ]
        if not trading_day_rows:
            return []
        dates = sorted(str(row["nav_date"])[:10] for row in trading_day_rows)
        flows = _nav_history_flows(conn, flow_profile_ids, dates[0], dates[-1])
        gaps = _nav_history_flow_gaps(conn, flow_profile_ids, dates[0], dates[-1])
        return _app.build_nav_history_payload(trading_day_rows, flows, gaps)

    conn = _app.get_connection()
    try:
        _agg_id = _app._request_aggregate_id()
        if _agg_id is not None:
            profile_ids = _app._get_aggregate_member_profile_ids(conn, _agg_id)
            if not profile_ids:
                return jsonify([])
            placeholders = ",".join("?" * len(profile_ids))
            # A summed day is the official close only when every member's is.
            query = (
                "SELECT nav_date, SUM(total_value) AS total_value, "
                "CASE WHEN SUM(source = 'close') = COUNT(*) THEN 'close' ELSE MAX(source) END AS source "
                f"FROM portfolio_nav WHERE profile_id IN ({placeholders})"
            )
            params = list(profile_ids)
            if start:
                query += " AND nav_date >= ?"
                params.append(start)
            query += " GROUP BY nav_date HAVING COUNT(DISTINCT profile_id) = ? ORDER BY nav_date"
            params.append(len(profile_ids))
            rows = conn.execute(query, params).fetchall()
            flow_profile_ids = _app._dividend_payment_profile_ids_for_read(conn, profile_ids)
            return jsonify(history_payload(rows, flow_profile_ids, conn))
        else:
            profile_id = _app.get_profile_id()
            query = "SELECT nav_date, total_value, source FROM portfolio_nav WHERE profile_id = ?"
            params = [profile_id]
            if start:
                query += " AND nav_date >= ?"
                params.append(start)
            query += " ORDER BY nav_date"
            rows = conn.execute(query, params).fetchall()
            rows = trim_incompatible_position_history(rows, profile_id, conn)
            flow_profile_ids = _app._dividend_payment_profile_ids_for_read(conn, [profile_id])
            return jsonify(history_payload(rows, flow_profile_ids, conn))
    finally:
        conn.close()


@_route("/api/portfolio-value", methods=["GET"])
def api_portfolio_value():
    """Return holdings, cash, account value, and IRR for the active view."""
    is_aggregate, profile_ids = _app.get_profile_filter()
    conn = _app.get_connection()
    try:
        placeholders = ",".join("?" * len(profile_ids))
        holdings_row = conn.execute(
            f"""SELECT COALESCE(SUM(current_value), 0)
                FROM all_account_info
                WHERE profile_id IN ({placeholders}) AND quantity > 0""",
            profile_ids,
        ).fetchone()
        holdings_value = float(holdings_row[0] if holdings_row else 0)

        cash_profile_ids = _app._cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
        cash_placeholders = ",".join("?" * len(cash_profile_ids))
        profile_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(profiles)").fetchall()
        }
        cash_value = 0.0
        if "cash_value" in profile_cols:
            cash_row = conn.execute(
                f"""SELECT COALESCE(SUM(cash_value), 0)
                    FROM profiles
                    WHERE id IN ({cash_placeholders})""",
                cash_profile_ids,
            ).fetchone()
            cash_value = float(cash_row[0] if cash_row else 0)

        # Paid since the broker file but not yet in its shares or cash; read
        # from the same accounts as the cash so Owner sums its sources.
        distributions = _app._distributions_since_file_summary(conn, cash_profile_ids)

        irr_profile_ids = profile_ids
        if not is_aggregate and profile_ids == [1]:
            owner_source_ids = _app._get_owner_source_profile_ids(conn)
            if owner_source_ids:
                irr_profile_ids = owner_source_ids
        irr_excluded_tickers = {
            ticker.strip().upper()
            for ticker in request.args.get("irr_exclude", "").split(",")
            if ticker.strip()
        }
        irr_details = _app._portfolio_irr_payload(
            conn,
            irr_profile_ids,
            excluded_tickers=irr_excluded_tickers,
        )
        irr_details["source_profile_ids"] = irr_profile_ids
        return jsonify({
            "holdings_value": round(holdings_value, 2),
            "cash_value": round(cash_value, 2),
            "distributions_since_import": distributions,
            "broker_value": round(holdings_value + cash_value, 2),
            "account_value": round(holdings_value + cash_value + distributions["value"], 2),
            "live_nav_date": _live_nav_date(),
            "irr": irr_details.get("irr"),
            "irr_pct": irr_details.get("irr_pct"),
            "irr_details": irr_details,
        })
    finally:
        conn.close()


# Broker-managed accounts don't grow share counts on refresh — reinvested (DRIP)
# shares only arrive on the next positions import. Once an import ages past this
# many days, the tracked quantities start drifting below the broker's real
# holdings, so the Dashboard warns the user to re-import.
BROKER_IMPORT_STALE_DAYS = 30


@_route("/api/broker-import-status", methods=["GET"])
def api_broker_import_status():
    """Flag broker-managed accounts with DRIP holdings that are overdue for an import.

    Only broker/position-managed accounts that have at least one dividend-
    reinvesting holding are considered, since those are the only accounts whose
    share counts silently drift when imports stop.
    """
    from datetime import date as _date

    conn = _app.get_connection()
    try:
        info = _app._get_refresh_target_info(conn)
        source_pids = info["source_profile_ids"]
        stale_accounts = _app._stale_broker_import_accounts(conn, source_pids, today=_date.today())
        return jsonify({
            "stale": bool(stale_accounts),
            "stale_days": BROKER_IMPORT_STALE_DAYS,
            # Quantities are only reset by a positions/holdings snapshot import.
            # A transactions import leaves broker-managed share counts frozen, so
            # it cannot correct the drift on its own.
            "resync_import_type": "positions",
            "stale_accounts": stale_accounts,
        })
    finally:
        conn.close()


def _trim_incompatible_position_nav_history(rows, profile_id, conn):
    """Hide transaction-replay NAV history when current broker positions supersede it."""
    if not rows or len(rows) < 2:
        return rows
    if not _app._profile_is_positions_managed(profile_id, conn):
        return rows
    if _app._profile_broker_source(profile_id, conn) not in _app._SNOWBALL_LAYERED_BROKER_SOURCES:
        return rows

    values = []
    for row in rows:
        try:
            values.append(float(row["total_value"] or 0))
        except (TypeError, ValueError):
            values.append(0.0)
    latest = values[-1] if values else 0.0
    if latest <= 0:
        return rows

    threshold = latest * 0.5
    for idx, value in enumerate(values):
        if value < threshold:
            continue
        if idx == 0:
            return rows
        previous = values[idx - 1]
        if previous > 0 and value / previous >= 3:
            return rows[idx:]
        return rows
    return rows


@_route("/api/nav/snapshot", methods=["POST"])
def api_nav_snapshot():
    """Record today's NAV for the current profile (and Owner if different)."""
    profile_id = _app.get_profile_id()
    today = datetime.date.today()
    closure_reason = _app.nyse_closure_reason(today)
    if closure_reason:
        label = "a weekend" if closure_reason == "weekend" else closure_reason
        return jsonify({
            "profile_id": profile_id,
            "value": None,
            "owner_value": None,
            "values": {},
            "skipped": True,
            "reason": f"NAV snapshot skipped because {today.isoformat()} is {label}.",
            "nav_date": today.isoformat(),
        })

    conn = _app.get_connection()
    try:
        profile_ids = _app._nav_snapshot_profile_ids(conn, profile_id)
        close_recorded = conn.execute(
            "SELECT 1 FROM portfolio_nav "
            "WHERE profile_id = ? AND nav_date = ? AND source = 'close'",
            (profile_id, today.isoformat()),
        ).fetchone()
    finally:
        conn.close()

    # With extended-hours prices on, the holdings now carry after-hours trades.
    # Recording them would overwrite the official close with a value that isn't.
    if close_recorded and _app._extended_hours_setting():
        return jsonify({
            "profile_id": profile_id,
            "value": None,
            "owner_value": None,
            "values": {},
            "skipped": True,
            "reason": (
                "Today's official closing NAV is already recorded. It is not "
                "replaced while extended-hours prices are on."
            ),
            "nav_date": today.isoformat(),
        })

    values = {}
    for pid in dict.fromkeys(profile_ids):
        values[str(pid)] = _app.snapshot_nav(pid)

    return jsonify({
        "profile_id": profile_id,
        "value": values.get(str(profile_id)),
        "owner_value": values.get("1") if profile_id != 1 else values.get("1"),
        "values": values,
    })


def _refresh_payload_complete_for_close(payload):
    """True only when every holding received a fresh price this refresh.

    A partial Yahoo download leaves yesterday's price on the failed tickers, and
    a chart with no bar for today does the same to the ones it priced
    (`price_stale`). Stamping source='close' on that mix would record an
    official NAV that is not today's close.
    """
    if not isinstance(payload, dict):
        return False
    failures = payload.get("price_failures")
    if failures or payload.get("price_stale"):
        return False
    if payload.get("price_complete") is not True:
        return False
    return True


@_route("/api/iv-rank/collect", methods=["POST"])
def api_iv_rank_collect():
    """Record today's ATM IV for held/watchlist/scanner names, in batches.

    Independent of option scans and not capped at 40 symbols. The frontend
    polls until remaining is empty so a large universe can warm IV Rank
    without blocking a scan.
    """
    from market_calendar import eastern_now, is_nyse_trading_day

    data = request.get_json(silent=True) or {}
    tickers = data.get("tickers")
    if tickers is not None and not isinstance(tickers, list):
        return jsonify({"error": "tickers must be a list"}), 400

    now_et = eastern_now()
    market_date = now_et.date()
    # The automatic sweep can cover hundreds of tickers. Check each batch
    # so a sweep started shortly before the close also stops at the bell.
    if data.get("background") and (not _app._spx_market_open(now_et)
                                   or _app.yahoo_gateway.is_cooling_down()):
        return jsonify(skipped=True, done=True, remaining=[], collected=[], failed=[],
                       observed_on=market_date.isoformat())
    if not is_nyse_trading_day(market_date):
        pending = (
            _app.pending_iv_collector_tickers(observed_on=market_date)
            if tickers is None else tickers
        )
        return jsonify({
            "collected": [],
            "failed": [],
            "remaining": [],
            "pending_before": len(pending),
            "done": True,
            "skipped": True,
            "reason": f"{market_date.isoformat()} is not a trading day.",
            "observed_on": market_date.isoformat(),
        })
    payload = _app.collect_daily_iv_rank(tickers=tickers, observed_on=market_date)
    payload["skipped"] = False
    return jsonify(payload)


def _live_nav_date():
    """The date of the Dashboard chart's last point, which shows the account value.

    It is the latest session that has opened, so overnight and over a weekend the
    chart still ends on the same figure as the Portfolio Value card.
    """
    _, latest_session = _app.current_sessions(_app.eastern_now())
    return latest_session.isoformat()


# A missing quote shouldn't trigger another full portfolio refresh on every
# 10-minute poll, whether it is the evening of the close or a later catch-up.
_CLOSE_CATCH_UP_RETRY_SEC = 60 * 60
_close_catch_up_tried = {}


@_route("/api/nav/auto-capture", methods=["POST"])
def api_nav_auto_capture():
    """Record the official closing NAV of the latest finished NYSE session.

    Polled by the frontend on a timer and at app launch. It is a cheap no-op
    while a session is running (until 16:00 ET + settle buffer); then it
    refreshes prices to the settled close and upserts a NAV snapshot tagged
    'close'. Because the snapshot is keyed on (profile_id, nav_date), it cleanly
    overwrites any intraday value recorded earlier for that date. Once that close
    is captured it skips until the next session ends, so the heavy price refresh
    runs at most once per session.

    Prices stay on a session's close until the next opening bell, so a close
    missed with the app shut is still caught up overnight, over a weekend or over
    a holiday. Once the next session opens, that close can no longer be read.
    """
    profile_id = _app.get_profile_id()
    now_et = _app.eastern_now()
    _, market_date = _app.current_sessions(now_et)
    market_date_str = market_date.isoformat()
    catching_up = market_date != now_et.date()

    if not catching_up and not _app.market_has_closed(now_et):
        return jsonify({
            "captured": False,
            "skipped": True,
            "reason": "The market has not closed yet.",
            "nav_date": market_date_str,
        })

    # Held from the refresh through the snapshot: the snapshot reads the holdings
    # table, and the page-load refresh that starts alongside this poll would put
    # after-hours prices there if it landed in between.
    with _app._market_refresh_lock:
        return _capture_session_close(profile_id, market_date_str)


def _capture_session_close(profile_id, market_date_str):
    """Refresh to the regular close and stamp it. The caller holds the refresh lock."""
    conn = _app.get_connection()
    try:
        already_captured = conn.execute(
            "SELECT 1 FROM portfolio_nav "
            "WHERE profile_id = ? AND nav_date = ? AND source = 'close'",
            (profile_id, market_date_str),
        ).fetchone()
        profile_ids = _app._nav_snapshot_profile_ids(conn, profile_id)
    finally:
        conn.close()

    if already_captured:
        return jsonify({
            "captured": False,
            "skipped": True,
            "reason": f"The {market_date_str} closing NAV was already captured.",
            "nav_date": market_date_str,
        })

    attempt_key = (profile_id, market_date_str)
    tried_at = _close_catch_up_tried.get(attempt_key)
    if _app.yahoo_gateway.is_cooling_down():
        return jsonify(captured=False, skipped=True, reason="Yahoo is cooling down.", nav_date=market_date_str)
    if tried_at is not None and time.monotonic() - tried_at < _CLOSE_CATCH_UP_RETRY_SEC:
        return jsonify({
            "captured": False,
            "skipped": True,
            "reason": f"The {market_date_str} close was just tried; retrying within the hour.",
            "nav_date": market_date_str,
        })

    # Pull the settled closing prices before snapshotting, so 'close' matches
    # "refresh, then Record NAV" exactly rather than reusing a stale intraday
    # price. Reuses the same refresh the manual button runs.
    # The official close is the 4 PM print: even with extended-hours prices
    # switched on, this refresh must not let an after-hours trade into it.
    if has_app_context():
        _flask_g.regular_prices_only = True
    try:
        refresh_response = _app.refresh_market_data()
    except Exception as exc:  # noqa: BLE001 - never let a refresh hiccup 500 the poll
        _close_catch_up_tried[attempt_key] = time.monotonic()
        return jsonify({
            "captured": False,
            "skipped": True,
            "reason": f"Price refresh failed: {exc}",
            "nav_date": market_date_str,
        })

    refresh_payload = {}
    status_code = getattr(refresh_response, "status_code", 200)
    if hasattr(refresh_response, "get_json"):
        try:
            refresh_payload = refresh_response.get_json() or {}
        except Exception:
            refresh_payload = {}
    if status_code >= 400:
        _close_catch_up_tried[attempt_key] = time.monotonic()
        detail = (refresh_payload or {}).get("error") or f"HTTP {status_code}"
        return jsonify({
            "captured": False,
            "skipped": True,
            "reason": f"Price refresh failed: {detail}",
            "nav_date": market_date_str,
        })
    if not _refresh_payload_complete_for_close(refresh_payload):
        _close_catch_up_tried[attempt_key] = time.monotonic()
        failures = list(refresh_payload.get("price_failures") or [])
        failures += sorted(refresh_payload.get("price_stale") or {})
        shown = ", ".join(failures[:8])
        extra = len(failures) - 8
        detail = shown + (f", +{extra} more" if extra > 0 else "")
        reason = (
            f"Price refresh was incomplete; the {market_date_str} close was not recorded "
            f"because {len(failures)} ticker(s) kept a prior price"
        )
        if detail:
            reason += f" ({detail})"
        reason += "."
        _app._restore_extended_prices_after_capture()
        return jsonify({
            "captured": False,
            "skipped": True,
            "reason": reason,
            "nav_date": market_date_str,
            "price_failures": failures,
        })

    values = {}
    for pid in dict.fromkeys(profile_ids):
        values[str(pid)] = _app.snapshot_nav(pid, nav_date=market_date_str, source="close")

    # Only after the close is stamped: the snapshot reads the holdings table.
    _app._restore_extended_prices_after_capture()

    return jsonify({
        "captured": True,
        "profile_id": profile_id,
        "value": values.get(str(profile_id)),
        "values": values,
        "nav_date": market_date_str,
    })


def _compute_backfill_nav_rows(profile_id, existing_nav, anchor_to_current=False):
    """Replay BUY/SELL transactions against actual (unadjusted) closing prices.

    Returns (nav_rows, earliest, error, status). nav_rows is a list of
    (profile_id, nav_date, total_value) tuples for trading days NOT already in
    `existing_nav`. On failure, nav_rows is None and (error, status) describe it.

    Two reconstruction modes:
      * Forward (default): start from a zero position and accumulate recorded
        BUY/SELL events. Correct when every share is explained by a transaction.
      * Anchored (anchor_to_current=True): start from the authoritative current
        holdings in all_account_info and walk BACKWARD, undoing later BUY/SELL
        events. Required for broker-position profiles whose opening lots were
        established by a positions import (or transferred in) and never appear as
        BUY rows -- forward replay would understate every past day. Anchoring
        makes the most recent computed day equal the true current value.
    """
    import warnings
    warnings.filterwarnings("ignore")

    conn = _app.get_connection()
    try:
        txns = conn.execute(
            "SELECT ticker, transaction_type, transaction_date, shares, price_per_share "
            "FROM transactions WHERE profile_id = ? AND transaction_type IN ('BUY', 'SELL') "
            f"ORDER BY {_app._transaction_order_by(conn)}",
            (profile_id,),
        ).fetchall()
        holding_rows = conn.execute(
            "SELECT ticker, description, current_price, quantity FROM all_account_info WHERE profile_id = ?",
            (profile_id,),
        ).fetchall()
        descriptions = {str(r[0] or "").upper(): r[1] for r in holding_rows}
        # Today's price of each fund still held, for one Yahoo cannot price.
        current_prices = {
            r[0]: float(r[2]) for r in holding_rows
            if r[0] and (r[2] or 0) > 0 and (r[3] or 0) > 0
        }
        current_positions = {}
        if anchor_to_current:
            for r in conn.execute(
                "SELECT ticker, quantity FROM all_account_info WHERE profile_id = ?",
                (profile_id,),
            ).fetchall():
                tk = (r["ticker"] if isinstance(r, dict) else r[0]) or ""
                qty = float((r["quantity"] if isinstance(r, dict) else r[1]) or 0)
                if tk:
                    current_positions[tk] = qty
    finally:
        conn.close()
    if not txns:
        return None, None, "No transactions found to backfill from.", 400

    events = []
    for t in txns:
        ticker = t["ticker"] if isinstance(t, dict) else t[0]
        ttype = t["transaction_type"] if isinstance(t, dict) else t[1]
        tdate = t["transaction_date"] if isinstance(t, dict) else t[2]
        shares = float((t["shares"] if isinstance(t, dict) else t[3]) or 0)
        events.append((tdate, ticker, ttype, shares))

    earliest = min(e[0] for e in events if e[0])
    ticker_universe = set(e[1] for e in events)
    if anchor_to_current:
        # Include tickers held today that were never traded in the ledger (e.g.
        # opening lots) so their historical price is downloaded and valued.
        ticker_universe |= set(current_positions.keys())
    all_tickers = sorted(ticker_universe)
    yahoo_map = {t: _app._yahoo_symbol_for_ticker(t) for t in all_tickers}
    yahoo_symbols = list(dict.fromkeys(yahoo_map.values()))

    try:
        # auto_adjust=False so we replay against the ACTUAL (unadjusted) close that
        # traded on each date. Adjusted closes back-discount every distribution since,
        # which for an income portfolio (CEFs, covered-call ETFs) understates past NAV
        # and makes backfilled days dip below real recorded snapshots -- corrupting the chart.
        # actions=True so the response carries each ticker's split history -- see below.
        raw = _app._chunked_yf_download(
            " ".join(yahoo_symbols), start=earliest, auto_adjust=False,
            actions=True, progress=False
        )
        if raw.empty:
            return None, None, "Could not download price history.", 500
    except Exception as e:
        return None, None, f"yfinance download failed: {e}", 500

    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"].dropna(how="all")
    else:
        close = raw[["Close"]].dropna(how="all")
        close.columns = [yahoo_symbols[0]]

    price_df = pd.DataFrame(index=close.index)
    for app_ticker, yahoo_sym in yahoo_map.items():
        if yahoo_sym in close.columns:
            price_df[app_ticker] = close[yahoo_sym]

    price_df = price_df.ffill()
    # A money-market fund holds $1.00 a share, but Yahoo often has no history
    # for one, so money exchanged into it was valued at zero until Yahoo's
    # first price, and the chart showed a dip that never happened.
    for ticker in all_tickers:
        if _app._is_money_market_holding({"ticker": ticker, "description": descriptions.get(ticker.upper())}):
            price_df[ticker] = price_df[ticker].fillna(1.0) if ticker in price_df.columns else 1.0
        elif ticker not in price_df.columns or price_df[ticker].isna().all():
            # No Yahoo history at all: a 401(k) plan's internal fund with no
            # public ticker, or a delisted fund. Value it
            # from its own trade prices (and today's price while it is held),
            # so the shares count instead of vanishing from the chart.
            fallback = _trade_price_series(
                txns, ticker, price_df.index,
                latest_price=current_prices.get(ticker), today=datetime.date.today(),
            )
            if fallback is not None:
                price_df[ticker] = fallback
    dates = sorted(price_df.index)
    if not dates:
        return None, None, "No price data available for backfill.", 500

    # IMPORTANT: yfinance's `auto_adjust=False` only turns off DIVIDEND adjustment --
    # it still SPLIT-adjusts the Close so the whole series is in today's share basis.
    # Schwab/Fidelity `shares` are the quantity that traded that day (pre-split).
    # Valuing those against a split-adjusted close massively distorts the chart:
    # ULTY's 1-for-10 reverse split (factor 0.1) on 2025-12-01 made every earlier
    # close ~10x higher, so 1787 recorded shares were valued at ~$55 instead of
    # ~$5.50 -- a phantom ~$90k spike. Snowball import, however, already rewrites
    # historical lots into today's units. Scaling those a second time is the
    # OXLC-style overstatement. Convert per ticker only when that lands closer
    # to the saved snapshot; current_positions are already in today's basis.
    split_factors = {}  # app_ticker -> sorted list of (date_str, factor)
    try:
        if isinstance(raw.columns, pd.MultiIndex) and "Stock Splits" in raw.columns.get_level_values(0):
            splits_df = raw["Stock Splits"]
            for app_ticker, yahoo_sym in yahoo_map.items():
                if yahoo_sym not in splits_df.columns:
                    continue
                col = splits_df[yahoo_sym]
                events_sp = [
                    (idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10],
                     float(val))
                    for idx, val in col.items()
                    if pd.notna(val) and float(val) not in (0.0, 1.0)
                ]
                if events_sp:
                    split_factors[app_ticker] = sorted(events_sp)
    except Exception:
        split_factors = {}

    if split_factors:
        events = _app._scale_transaction_events_for_yahoo_prices(
            events, current_positions, split_factors,
        )

    sorted_events = sorted(events, key=lambda e: e[0] or "")

    def _value_positions(dt, positions):
        total = 0.0
        for ticker, qty in positions.items():
            if qty < 1e-9:
                continue
            if ticker in price_df.columns:
                px = price_df.loc[dt, ticker]
                if pd.notna(px):
                    total += qty * float(px)
        return total

    nav_rows = []

    if anchor_to_current:
        # Anchored backward replay: position on a given day = current holdings,
        # minus BUYs that happened AFTER that day, plus SELLs that happened after.
        # Each day is derived independently from the authoritative current
        # position, so the most recent computed day equals the live value.
        for dt in dates:
            dt_str = dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt)[:10]
            if not _app.is_nyse_trading_day(dt_str):
                continue
            if dt_str in existing_nav:
                continue
            positions = dict(current_positions)
            for edate, ticker, ttype, shares in sorted_events:
                if edate and edate > dt_str:
                    if ttype == "BUY":
                        positions[ticker] = positions.get(ticker, 0) - shares
                    else:
                        positions[ticker] = positions.get(ticker, 0) + shares
            total = _value_positions(dt, positions)
            if total > 0:
                nav_rows.append((profile_id, dt_str, round(total, 2)))
    else:
        positions = {}
        event_idx = 0
        for dt in dates:
            dt_str = dt.strftime("%Y-%m-%d") if hasattr(dt, "strftime") else str(dt)[:10]

            while event_idx < len(sorted_events) and sorted_events[event_idx][0] <= dt_str:
                _, ticker, ttype, shares = sorted_events[event_idx]
                if ttype == "BUY":
                    positions[ticker] = positions.get(ticker, 0) + shares
                else:
                    positions[ticker] = max(positions.get(ticker, 0) - shares, 0)
                event_idx += 1

            if not positions or all(v < 1e-9 for v in positions.values()):
                continue
            if not _app.is_nyse_trading_day(dt_str):
                continue
            if dt_str in existing_nav:
                continue

            total = _value_positions(dt, positions)
            if total > 0:
                nav_rows.append((profile_id, dt_str, round(total, 2)))

    return nav_rows, earliest, None, 200


def _trade_price_series(txns, ticker, index, latest_price=None, today=None):
    """Prices on each date of ``index`` from one ticker's own trades, or None.

    Between two known prices the price moves in a straight line; before the
    first it is the first, and after the last, the last. ``latest_price`` (a
    held fund's current price) is a known price on ``today``, so a fund last
    traded months ago does not keep that old price to the end of the chart.
    """
    known = {}
    for row in txns:
        if row[0] == ticker and row[2] and row[4] is not None and float(row[4]) > 0:
            known[str(row[2])[:10]] = float(row[4])  # a day's last trade wins
    if latest_price and latest_price > 0 and today is not None:
        known[today.isoformat()] = float(latest_price)
    if not known:
        return None
    points = sorted(
        (datetime.date.fromisoformat(day).toordinal(), price) for day, price in known.items()
    )
    days = [day for day, _ in points]
    prices = []
    for stamp in index:
        day = (stamp.date() if hasattr(stamp, "date") else datetime.date.fromisoformat(str(stamp)[:10])).toordinal()
        after = bisect.bisect_right(days, day)
        if after == 0:
            prices.append(points[0][1])
        elif after == len(points):
            prices.append(points[-1][1])
        else:
            (day0, price0), (day1, price1) = points[after - 1], points[after]
            prices.append(price0 + (price1 - price0) * (day - day0) / (day1 - day0))
    return prices


def _write_backfill_nav_rows(nav_rows):
    """Upsert replayed NAV rows, tagging them 'backfill' so a repair can regenerate them."""
    conn = _app.get_connection()
    try:
        for row in nav_rows:
            conn.execute(
                "INSERT INTO portfolio_nav (profile_id, nav_date, total_value, source) "
                "VALUES (?, ?, ?, 'backfill') ON CONFLICT(profile_id, nav_date) DO UPDATE SET "
                "total_value = excluded.total_value, source = 'backfill'",
                row,
            )
        conn.commit()
    finally:
        conn.close()


def _nav_replay_targets(conn):
    """Accounts a backfill or repair replays: (profile ids, combined, owner_rollup).

    An aggregate has no ledger of its own: its chart sums its member
    accounts' rows (see api_nav_history), so the replay runs per member.
    Before this, an aggregate fell back to profile 1 (Owner), which usually
    holds nothing, and the backfill failed with nothing written. Owner, while
    it combines member accounts, keeps its trades in those accounts too; its
    chart reads Owner's own rows, which _fill_owner_nav_from_sources fills
    from the replayed accounts.
    """
    agg_id = _app._request_aggregate_id()
    if agg_id is not None:
        return _app._get_aggregate_member_profile_ids(conn, agg_id), True, False
    profile_id = _app.get_profile_id()
    if profile_id == 1:
        source_ids = _app._get_owner_source_profile_ids(conn)
        if source_ids:
            return list(source_ids), True, True
    return [profile_id], False, False


def _fill_owner_nav_from_sources(conn, source_ids, today_str, rebuild=False):
    """Give Owner a backfilled value on each past day all its accounts have one.

    Owner's chart reads Owner's own rows (a snapshot records Owner beside its
    accounts), so replaying the accounts alone leaves it unchanged. A day
    Owner has no row for gets the accounts' sum; a recorded day is kept.
    ``rebuild`` first drops Owner's earlier backfilled days, as Repair does
    for an account. Commits, and returns the number of days written.
    """
    if rebuild:
        conn.execute(
            "DELETE FROM portfolio_nav WHERE profile_id = 1 AND nav_date < ? AND source = 'backfill'",
            (today_str,),
        )
    placeholders = ",".join("?" * len(source_ids))
    sums = conn.execute(
        f"""SELECT nav_date, SUM(total_value) FROM portfolio_nav
             WHERE profile_id IN ({placeholders}) AND nav_date < ?
             GROUP BY nav_date HAVING COUNT(DISTINCT profile_id) = ?""",
        [*source_ids, today_str, len(source_ids)],
    ).fetchall()
    owner_days = {
        row[0] for row in conn.execute("SELECT nav_date FROM portfolio_nav WHERE profile_id = 1")
    }
    rows = [(1, day, round(total, 2)) for day, total in sums if day not in owner_days]
    conn.executemany(
        "INSERT INTO portfolio_nav (profile_id, nav_date, total_value, source) VALUES (?, ?, ?, 'backfill')",
        rows,
    )
    conn.commit()
    return len(rows)


def _combined_nav_start(conn, profile_ids):
    """First day every account has a value, and the account that starts last.

    The aggregate chart only plots days all its members have, so this is
    where the combined history begins.
    """
    if not profile_ids:
        return None, None
    placeholders = ",".join("?" * len(profile_ids))
    row = conn.execute(
        f"""SELECT MIN(nav_date) FROM (
                SELECT nav_date FROM portfolio_nav WHERE profile_id IN ({placeholders})
                GROUP BY nav_date HAVING COUNT(DISTINCT profile_id) = ?)""",
        [*profile_ids, len(profile_ids)],
    ).fetchone()
    latest_start = conn.execute(
        f"""SELECT profile_id, MIN(nav_date) AS first_day FROM portfolio_nav
             WHERE profile_id IN ({placeholders})
             GROUP BY profile_id ORDER BY first_day DESC, profile_id LIMIT 1""",
        profile_ids,
    ).fetchone()
    return (row[0] if row else None), (latest_start[0] if latest_start else None)


def _aggregate_nav_summary(conn, profile_ids, names, failures):
    """Plain-English tail for an aggregate backfill or repair message."""
    parts = []
    start, limiting = _combined_nav_start(conn, profile_ids)
    if start:
        parts.append(
            f"The combined chart starts {start}, the first day every account has a value"
            + (f" ({names.get(limiting, f'Portfolio {limiting}')} starts last)." if limiting is not None else ".")
        )
    if failures:
        parts.append("Skipped " + "; ".join(failures))
    return " ".join(parts)


@_route("/api/nav/backfill", methods=["POST"])
def api_nav_backfill():
    """Fill MISSING days in portfolio_nav by replaying transactions against actual prices.

    Never overwrites an existing row -- recorded snapshots and prior backfills are kept.
    On an aggregate, or Owner combining its accounts, each member account is backfilled.
    """
    conn = _app.get_connection()
    try:
        targets, combined, owner_rollup = _nav_replay_targets(conn)
        names = _app._load_profile_name_map(conn, targets)
        plans = []
        for pid in targets:
            # Positions-managed (broker) profiles anchor to authoritative current
            # holdings; pure transaction profiles replay forward from zero. Backfill
            # only fills MISSING days and never deletes, so it is safe for both.
            existing_nav = {
                r[0] for r in conn.execute(
                    "SELECT nav_date FROM portfolio_nav WHERE profile_id = ?", (pid,)
                ).fetchall()
            }
            plans.append((pid, _app._profile_is_positions_managed(pid, conn), existing_nav))
    finally:
        conn.close()
    if not targets:
        return jsonify({"error": "This aggregate has no member portfolios to backfill."}), 400

    added, starts, failures = 0, [], []
    for pid, anchored, existing_nav in plans:
        nav_rows, earliest, error, status = _compute_backfill_nav_rows(
            pid, existing_nav, anchor_to_current=anchored
        )
        if error:
            if not combined:
                return jsonify({"error": error}), status
            failures.append(f"{names.get(pid, f'Portfolio {pid}')}: {error}")
            continue
        _write_backfill_nav_rows(nav_rows)
        added += len(nav_rows)
        starts.append(earliest)

    if not combined:
        return jsonify({
            "message": f"Backfilled {added} NAV snapshots from {starts[0]} to today.",
            "rows_added": added,
            "start_date": starts[0],
        })
    if not starts:
        return jsonify({"error": "Nothing to backfill. " + "; ".join(failures)}), 400
    conn = _app.get_connection()
    try:
        if owner_rollup:
            added += _fill_owner_nav_from_sources(conn, targets, datetime.date.today().isoformat())
        combined_start, _ = _combined_nav_start(conn, targets)
        summary = _aggregate_nav_summary(conn, targets, names, failures)
    finally:
        conn.close()
    return jsonify({
        "message": (
            f"Backfilled {added} NAV snapshots across {len(starts)} "
            f"account{'s' if len(starts) != 1 else ''}. {summary}"
        ).strip(),
        "rows_added": added,
        "start_date": combined_start,
        "skipped": failures,
    })


@_route("/api/nav/repair", methods=["POST"])
def api_nav_repair():
    """Rebuild a distorted chart: drop replayed/legacy NAV rows and regenerate them.

    Deletes only rows that are NOT authoritative snapshots (source 'backfill' or the
    untagged legacy rows an older buggy backfill wrote) and never today's live value,
    then replays the corrected (unadjusted-price) history. Recorded snapshots are kept.
    A timestamped database backup is taken first. On an aggregate, or Owner
    combining its accounts, each member account is repaired. A broker-position
    account keeps its untagged points (see _plan_nav_repair).
    """
    today_str = datetime.date.today().isoformat()
    conn = _app.get_connection()
    try:
        targets, combined, owner_rollup = _nav_replay_targets(conn)
        names = _app._load_profile_name_map(conn, targets)
    finally:
        conn.close()
    if not targets:
        return jsonify({"error": "This aggregate has no member portfolios to repair."}), 400

    # Compute every account's corrected history BEFORE deleting anything, so a
    # price-download failure can never leave the chart with points removed
    # but not regenerated.
    plans, failures = [], []
    for pid in targets:
        plan, error, status = _plan_nav_repair(pid, today_str)
        if error:
            if not combined:
                return jsonify({"error": error}), status
            failures.append(f"{names.get(pid, f'Portfolio {pid}')}: {error}")
            continue
        plans.append(plan)
    if not plans:
        return jsonify({"error": "Nothing to repair. " + "; ".join(failures)}), 400

    backup_path = _app._create_import_backup(profile_id=None if combined else targets[0])
    backup_name = os.path.basename(backup_path) if backup_path else None

    conn = _app.get_connection()
    try:
        deleted = 0
        for plan in plans:
            replaced = "source = 'backfill'" if plan["keeps_untagged"] else "(source IS NULL OR source = 'backfill')"
            cur = conn.execute(
                f"DELETE FROM portfolio_nav WHERE profile_id = ? AND nav_date < ? AND {replaced}",
                (plan["profile_id"], today_str),
            )
            deleted += cur.rowcount
            for row in plan["nav_rows"]:
                conn.execute(
                    "INSERT INTO portfolio_nav (profile_id, nav_date, total_value, source) "
                    "VALUES (?, ?, ?, 'backfill') ON CONFLICT(profile_id, nav_date) DO UPDATE SET "
                    "total_value = excluded.total_value, source = 'backfill'",
                    row,
                )
        conn.commit()
        if owner_rollup:
            _fill_owner_nav_from_sources(conn, targets, today_str, rebuild=True)
        summary = _aggregate_nav_summary(conn, targets, names, failures) if combined else ""
    finally:
        conn.close()

    added = sum(len(plan["nav_rows"]) for plan in plans)
    if combined:
        message = (
            f"Repaired chart for {len(plans)} account{'s' if len(plans) != 1 else ''}: removed "
            f"{deleted} distorted point(s) and regenerated {added} from actual prices. "
            f"Recorded snapshots were preserved. {summary}"
        ).strip()
        start_date = min(plan["earliest"] for plan in plans)
    else:
        plan = plans[0]
        message = (
            f"Repaired chart: removed {deleted} distorted point(s) and regenerated "
            f"{added} from actual prices ({plan['earliest']} to today). "
            + ("History was anchored to your current holdings so it ends at the live "
               "value. " if plan["anchored"] else "")
            + "Recorded snapshots were preserved."
        )
        start_date = plan["earliest"]
    return jsonify({
        "message": message,
        "deleted": deleted,
        "rows_added": added,
        "start_date": start_date,
        "backup": backup_name,
        "skipped": failures,
    })


def _plan_nav_repair(profile_id, today_str):
    """One account's rebuilt history, computed without changing anything.

    Returns (plan, error, status); plan holds the rows that replace the
    account's replayed points.
    """
    conn = _app.get_connection()
    try:
        # Positions-managed (broker) profiles anchor the replay to authoritative
        # current holdings so the rebuilt curve ends at the true live value rather
        # than understating it (opening lots rarely appear as BUY transactions).
        anchored = _app._profile_is_positions_managed(profile_id, conn)
        # Rows we keep: authoritative snapshots and today's live value. Everything
        # else (replayed 'backfill' rows + untagged legacy rows) is what we rebuild.
        protected = set(
            r[0] for r in conn.execute(
                "SELECT nav_date FROM portfolio_nav WHERE profile_id = ? "
                "AND (source IN ('snapshot', 'close') OR nav_date >= ?)",
                (profile_id, today_str),
            ).fetchall()
        )
        # Untagged legacy rows (written before the source column existed). These
        # are ambiguous -- they may be genuine recorded daily snapshots -- so the
        # guard below uses them to decide whether a full rebuild is safe. Prior
        # 'backfill' rows are NOT counted: repair owns those and may always
        # regenerate them, which keeps repair re-runnable.
        legacy_dates = sorted(
            r[0] for r in conn.execute(
                "SELECT nav_date FROM portfolio_nav WHERE profile_id = ? AND nav_date < ? "
                "AND source IS NULL",
                (profile_id, today_str),
            ).fetchall()
        )
    finally:
        conn.close()

    # A broker-position portfolio keeps its untagged points. The Dashboard
    # used to hide Repair for these portfolios, so their untagged points are
    # recorded values, not an old forward replay's distortion; only the
    # points a backfill wrote are rebuilt.
    keeps_untagged = anchored
    if keeps_untagged:
        protected.update(legacy_dates)
        legacy_dates = []

    # Guard: never discard an established daily history that happens to be untagged.
    # Repair fixes a sparse/distorted chart -- it must not wipe months of genuine
    # recorded snapshots. If many legacy points already span a long window, refuse
    # and point the user at non-destructive Backfill instead.
    if len(legacy_dates) >= 30:
        try:
            span_days = (
                datetime.date.fromisoformat(legacy_dates[-1])
                - datetime.date.fromisoformat(legacy_dates[0])
            ).days
        except ValueError:
            span_days = 0
        if span_days >= 60:
            return None, (
                "This portfolio already has an established daily NAV history "
                f"({len(legacy_dates)} points spanning {span_days} days). Repair "
                "was skipped to avoid overwriting genuine recorded snapshots. Use "
                "Backfill History to fill only the missing days."
            ), 400

    nav_rows, earliest, error, status = _compute_backfill_nav_rows(
        profile_id, protected, anchor_to_current=anchored
    )
    if error:
        return None, error, status
    return {
        "profile_id": profile_id,
        "anchored": anchored,
        "keeps_untagged": keeps_untagged,
        "nav_rows": nav_rows,
        "earliest": earliest,
    }, None, 200


def _normalise_dividend_repair_mode(raw_mode):
    mode = str(raw_mode or "mixed").strip().lower().replace("_", "-")
    if mode in {"broker", "broker-only", "actuals", "actuals-only", "imported", "imported-only"}:
        return "broker"
    if mode in {"yahoo", "yahoo-only", "yhoo", "yhoo-only"}:
        return "yahoo"
    return "mixed"


def _dividend_repair_scope_label(scope, source_pids, selected_profile_id):
    if scope == "owner":
        return f"{len(source_pids)} Owner source portfolio{'s' if len(source_pids) != 1 else ''}"
    if scope == "aggregate":
        return f"{len(source_pids)} Aggregate member portfolio{'s' if len(source_pids) != 1 else ''}"
    return _app._get_profile_name(selected_profile_id)


def _dividend_repair_message(result, scope_label, mode, owner_actuals_updated=0, preview=False):
    action = "Would repair" if preview else "Repaired"
    if mode == "broker":
        mode_label = "imported actuals only"
    elif mode == "yahoo":
        mode_label = "Yahoo only"
    else:
        mode_label = "imported actuals + Yahoo"
    source_totals = result.get("source_totals") or {}
    imported_count = result.get("broker_updated", 0)
    yahoo_count = source_totals.get("yahoo", result.get("yahoo_updated", 0))
    snapshot_count = source_totals.get("snapshot", 0)
    none_count = source_totals.get("none", result.get("none_updated", 0))
    message = f"{action} dividend fields for {result['updated']} holding{'' if result['updated'] == 1 else 's'} in {scope_label} using {mode_label} mode: "
    if mode == "yahoo":
        message += f"{yahoo_count} Yahoo, {none_count} no-source."
    else:
        message += f"{imported_count} imported actuals, {yahoo_count} Yahoo fallback, {none_count} no-source."
    if snapshot_count:
        message += f" Preserved {snapshot_count} Snowball snapshot row{'' if snapshot_count == 1 else 's'}."
    metadata_count = result.get("metadata_updated", 0)
    official_count = result.get("official_updated", 0)
    if metadata_count:
        verb = "Would update" if preview else "Updated"
        official_note = f", including {official_count} from official issuer sites" if official_count else ""
        message += f" {verb} dividend dates/amounts for {metadata_count} holding{'' if metadata_count == 1 else 's'}{official_note}."
    if result["payment_rows"] and mode == "yahoo":
        message += (
            f" Ignored {result['payment_rows']} imported dividend payment"
            f"{'' if result['payment_rows'] == 1 else 's'} for this Yahoo-only run."
        )
    elif result["payment_rows"]:
        message += (
            f" Found {result['payment_rows']} imported dividend payment"
            f"{'' if result['payment_rows'] == 1 else 's'}."
        )
    if owner_actuals_updated:
        message += f" Owner dividend actuals updated for {owner_actuals_updated} ticker{'' if owner_actuals_updated == 1 else 's'}."
    return message


@_route("/api/repair-dividends-preview", methods=["POST"])
def api_preview_repair_dividends_from_transactions():
    """Preview source-aware dividend repair counts without writing changes."""
    conn = _app.get_connection()
    try:
        _app.ensure_tables_exist(conn)
        payload = request.get_json(silent=True) or {}
        mode = _normalise_dividend_repair_mode(payload.get("mode"))
        refresh_info = _app._get_refresh_target_info(conn)
        scope = refresh_info["scope"]
        source_pids = refresh_info["source_profile_ids"]
        selected_profile_id = refresh_info["selected_profile_id"]
        result = _app._recompute_dividend_fields_from_payments(
            conn,
            source_pids,
            use_yahoo_fallback=(mode != "broker"),
            use_imported_actuals=(mode != "yahoo"),
            preserve_snapshots=(mode != "yahoo"),
            dry_run=True,
        )
        scope_label = _dividend_repair_scope_label(scope, source_pids, selected_profile_id)
        return jsonify({
            "mode": mode,
            "scope": scope,
            "scope_label": scope_label,
            "updated": result["updated"],
            "payment_rows": result["payment_rows"],
            "broker_updated": result["broker_updated"],
            "yahoo_updated": result["yahoo_updated"],
            "none_updated": result["none_updated"],
            "snapshot_updated": result["snapshot_updated"],
            "metadata_updated": result["metadata_updated"],
            "official_updated": result["official_updated"],
            "source_totals": result["source_totals"],
            "accounts": result["accounts"],
            "message": _dividend_repair_message(result, scope_label, mode, preview=True),
        })
    except Exception as e:
        return jsonify({"error": f"Dividend repair preview failed: {e}"}), 500
    finally:
        conn.close()


@_route("/api/repair-dividends-from-transactions", methods=["POST"])
def api_repair_dividends_from_transactions():
    """Repair dividend fields from imported Schwab/broker dividend payments."""
    backup_path = _app._create_import_backup()
    conn = _app.get_connection()
    try:
        _app.ensure_tables_exist(conn)
        payload = request.get_json(silent=True) or {}
        mode = _normalise_dividend_repair_mode(payload.get("mode"))
        refresh_info = _app._get_refresh_target_info(conn)
        scope = refresh_info["scope"]
        source_pids = refresh_info["source_profile_ids"]
        selected_profile_id = refresh_info["selected_profile_id"]
        result = _app._recompute_dividend_fields_from_payments(
            conn,
            source_pids,
            use_yahoo_fallback=(mode != "broker"),
            use_imported_actuals=(mode != "yahoo"),
            preserve_snapshots=(mode != "yahoo"),
        )
        updated_pids = set(result["updated_profile_ids"])
        conn.commit()

        for pid in updated_pids:
            _app.populate_dividends(pid)
            _app.populate_income_tracking(pid)

        conn.close()
        conn = None

        owner_lookup_conn = _app.get_connection()
        try:
            owner_source_ids = set(_app._get_owner_source_profile_ids(owner_lookup_conn))
        finally:
            owner_lookup_conn.close()

        owner_actuals_updated = 0
        if scope == "owner" or any(pid in owner_source_ids for pid in source_pids):
            _app._auto_reconcile_owner()
            owner_conn = _app.get_connection()
            try:
                owner_actuals_updated = _app._sync_owner_dividend_actuals_from_sources(owner_conn, source_pids)
                owner_conn.commit()
                if owner_actuals_updated:
                    _app.populate_dividends(1)
                    _app.populate_income_tracking(1)
            finally:
                owner_conn.close()

        scope_label = _dividend_repair_scope_label(scope, source_pids, selected_profile_id)
        message = _dividend_repair_message(result, scope_label, mode, owner_actuals_updated)

        return jsonify({
            "mode": mode,
            "scope": scope,
            "scope_label": scope_label,
            "updated": result["updated"],
            "payment_rows": result["payment_rows"],
            "broker_updated": result["broker_updated"],
            "yahoo_updated": result["yahoo_updated"],
            "none_updated": result["none_updated"],
            "snapshot_updated": result["snapshot_updated"],
            "metadata_updated": result["metadata_updated"],
            "official_updated": result["official_updated"],
            "source_totals": result["source_totals"],
            "accounts": result["accounts"],
            "owner_actuals_updated": owner_actuals_updated,
            "backup_created": bool(backup_path),
            "message": message,
        })
    except Exception as e:
        if conn is not None:
            conn.rollback()
        return jsonify({"error": f"Dividend repair failed: {e}"}), 500
    finally:
        if conn is not None:
            conn.close()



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

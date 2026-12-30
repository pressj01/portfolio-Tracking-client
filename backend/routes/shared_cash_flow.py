"""Shared cash flow

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
from flask import send_file
from decimal import Decimal, ROUND_HALF_UP
import datetime
import json
import pandas as pd
import re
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


# ── Shared cash flow ─────────────────────────────────────────────────────────

def _cash_flow_scope():
    aggregate_id = _app._request_aggregate_id()
    if aggregate_id is not None:
        return "aggregate", aggregate_id
    return "profile", _app.get_profile_id()


def _cash_flow_item_result(conn, row):
    item = _app._serialize_cash_flow_item(row)
    schedule = _app._next_cash_flow_bill(row)
    item["linked_copies"] = _app._cash_flow_linked_copies(conn, row)
    item["current_due_date"] = schedule["due_date"]
    item["current_pay_date"] = schedule["pay_date"]
    item["paid"] = False
    item["paid_at"] = None
    if schedule["due_date"]:
        payment = conn.execute(
            """SELECT paid_at
               FROM cash_flow_item_payments
               WHERE item_id = ? AND due_date = ?""",
            (row["id"], schedule["due_date"]),
        ).fetchone()
        if payment:
            item["paid"] = True
            item["paid_at"] = payment["paid_at"]
    item["payment_history"] = []
    item["overdue_due_dates"] = []
    if row["kind"] == "expense":
        payments = conn.execute(
            """SELECT due_date, paid_at
               FROM cash_flow_item_payments
               WHERE item_id = ?
               ORDER BY due_date DESC""",
            (row["id"],),
        ).fetchall()
        item["payment_history"] = [
            {"due_date": p["due_date"], "paid_at": p["paid_at"]}
            for p in payments[:12]
        ]
        # Only bills the user already tracks can be overdue: a past due date
        # counts once a payment has been recorded for this bill before it.
        # Otherwise every bill would light up the first time someone opens the
        # screen without ever having used the checklist.
        if row["active"] and payments:
            paid_dates = {p["due_date"] for p in payments}
            first_tracked = min(paid_dates)
            item["overdue_due_dates"] = [
                value.isoformat()
                for value in _app._cash_flow_past_due_dates(row)
                if value.isoformat() > first_tracked
                and value.isoformat() not in paid_dates
            ]
    return item


@_route("/api/cash-flow/plans", methods=["GET", "POST"])
def cash_flow_plans():
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    scope_type, scope_id = _cash_flow_scope()

    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()
        if not name:
            conn.close()
            return jsonify(error="Plan name is required."), 400
        if len(name) > 100:
            conn.close()
            return jsonify(error="Plan name must be 100 characters or less."), 400
        try:
            cur = conn.execute(
                """INSERT INTO cash_flow_plans
                   (name, scope_type, scope_id, is_default)
                   VALUES (?, ?, ?, 0)""",
                (name, scope_type, scope_id),
            )
            conn.execute(
                """INSERT INTO cash_flow_settings (plan_id)
                   VALUES (?)""",
                (cur.lastrowid,),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM cash_flow_plans WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        except sqlite3.IntegrityError:
            conn.rollback()
            conn.close()
            return jsonify(error="A cash-flow plan with that name already exists."), 409
        result = _app._serialize_cash_flow_plan(row, conn)
        conn.close()
        return jsonify(plan=result), 201

    _app._get_or_create_default_cash_flow_plan(conn, scope_type, scope_id)
    rows = conn.execute(
        """SELECT * FROM cash_flow_plans
           WHERE scope_type = ? AND scope_id = ?
           ORDER BY is_default DESC, name, id""",
        (scope_type, scope_id),
    ).fetchall()
    result = [_app._serialize_cash_flow_plan(row, conn) for row in rows]
    conn.close()
    return jsonify(plans=result)


@_route("/api/cash-flow/plans/<int:plan_id>", methods=["PUT", "DELETE"])
def cash_flow_plan_detail(plan_id):
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan = _app._cash_flow_plan_for_scope(conn, plan_id)
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404

    if request.method == "DELETE":
        count = conn.execute(
            """SELECT COUNT(*) AS count FROM cash_flow_plans
               WHERE scope_type = ? AND scope_id = ?""",
            (plan["scope_type"], plan["scope_id"]),
        ).fetchone()["count"]
        if count <= 1:
            conn.close()
            return jsonify(error="The only cash-flow plan cannot be deleted."), 400
        item_ids = [
            row["id"]
            for row in conn.execute(
                "SELECT id FROM cash_flow_items WHERE plan_id = ?", (plan_id,)
            ).fetchall()
        ]
        if item_ids:
            placeholders = ",".join("?" * len(item_ids))
            conn.execute(
                f"DELETE FROM cash_flow_item_payments WHERE item_id IN ({placeholders})",
                item_ids,
            )
            conn.execute(
                f"DELETE FROM cash_flow_month_overrides WHERE item_id IN ({placeholders})",
                item_ids,
            )
        conn.execute("DELETE FROM cash_flow_items WHERE plan_id = ?", (plan_id,))
        conn.execute("DELETE FROM cash_flow_settings WHERE plan_id = ?", (plan_id,))
        conn.execute("DELETE FROM cash_flow_plans WHERE id = ?", (plan_id,))
        conn.commit()
        conn.close()
        return jsonify(ok=True)

    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        conn.close()
        return jsonify(error="Plan name is required."), 400
    try:
        conn.execute(
            """UPDATE cash_flow_plans
               SET name = ?, version = version + 1,
                   updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (name[:100], plan_id),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.rollback()
        conn.close()
        return jsonify(error="A cash-flow plan with that name already exists."), 409
    row = conn.execute(
        "SELECT * FROM cash_flow_plans WHERE id = ?", (plan_id,)
    ).fetchone()
    result = _app._serialize_cash_flow_plan(row, conn)
    conn.close()
    return jsonify(plan=result)


def _cash_flow_scope_label(conn, scope_type, scope_id):
    table = "aggregates" if scope_type == "aggregate" else "profiles"
    row = conn.execute(
        f"SELECT name FROM {table} WHERE id = ?", (int(scope_id),)
    ).fetchone()
    name = row["name"] if row else f"{scope_type} {scope_id}"
    return f"{name} (aggregate)" if scope_type == "aggregate" else name


@_route("/api/cash-flow/plan-sources", methods=["GET"])
def cash_flow_plan_sources():
    """Plans that the current selection could borrow bills and income from."""
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan = _app._cash_flow_plan_for_scope(conn, request.args.get("plan_id"))
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    rows = conn.execute(
        """SELECT p.*, COUNT(i.id) AS item_count
           FROM cash_flow_plans p
           LEFT JOIN cash_flow_items i
             ON i.plan_id = p.id AND i.active = 1
           GROUP BY p.id
           ORDER BY p.scope_type, p.scope_id, p.name"""
    ).fetchall()
    options = []
    for row in rows:
        # Cannot borrow from itself, and only one hop is followed, so a plan
        # that already borrows is not offered as a source.
        if row["id"] == plan["id"]:
            continue
        if _app._resolve_cash_flow_source(conn, row["id"]) != row["id"]:
            continue
        if not row["item_count"]:
            continue
        options.append({
            "id": row["id"],
            "name": row["name"],
            "scope_type": row["scope_type"],
            "scope_id": row["scope_id"],
            "item_count": row["item_count"],
            "label": _cash_flow_scope_label(
                conn, row["scope_type"], row["scope_id"]
            ),
        })
    plan_result = _app._serialize_cash_flow_plan(plan, conn)
    conn.close()
    return jsonify(plan=plan_result, sources=options)


@_route("/api/cash-flow/plans/<int:plan_id>/source", methods=["PUT"])
def cash_flow_plan_source(plan_id):
    """Point a plan at another plan's bills and income, or unlink it."""
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan = _app._cash_flow_plan_for_scope(conn, plan_id)
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    data = request.get_json(silent=True) or {}
    raw = data.get("source_plan_id")
    source_id = None
    if raw not in (None, "", "own"):
        try:
            source_id = int(raw)
        except (TypeError, ValueError):
            conn.close()
            return jsonify(error="Invalid source plan."), 400
        if source_id == plan_id:
            conn.close()
            return jsonify(error="A plan cannot borrow from itself."), 400
        source = conn.execute(
            "SELECT id FROM cash_flow_plans WHERE id = ?", (source_id,)
        ).fetchone()
        if not source:
            conn.close()
            return jsonify(error="Source plan not found."), 404
        # Only one hop is followed during expansion, so refuse to build a chain
        # that would silently resolve to something else.
        if _app._resolve_cash_flow_source(conn, source_id) != source_id:
            conn.close()
            return jsonify(
                error="That plan already borrows its bills from another plan."
            ), 400
    conn.execute(
        """UPDATE cash_flow_plans
           SET source_plan_id = ?, version = version + 1,
               updated_at = CURRENT_TIMESTAMP
           WHERE id = ?""",
        (source_id, plan_id),
    )
    conn.commit()
    row = conn.execute(
        "SELECT * FROM cash_flow_plans WHERE id = ?", (plan_id,)
    ).fetchone()
    result = _app._serialize_cash_flow_plan(row, conn)
    conn.close()
    return jsonify(plan=result)


@_route("/api/cash-flow/carry-targets", methods=["GET"])
def cash_flow_carry_targets():
    """The person's other portfolios, and how a new entry here reaches each."""
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan = _app._cash_flow_plan_for_scope(conn, request.args.get("plan_id"))
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    source_profile_id = _app._cash_flow_carry_source_profile_id(conn, plan)
    targets = []
    if source_profile_id is not None:
        for row in _app._cash_flow_carry_eligible_profiles(conn):
            if row["id"] == source_profile_id:
                continue
            state, state_plan_id = _app._cash_flow_carry_target_state(
                conn, plan["id"], row["id"]
            )
            target = {
                "profile_id": row["id"],
                "name": row["name"],
                "state": state,
            }
            if state == "borrowed":
                source = conn.execute(
                    "SELECT scope_type, scope_id FROM cash_flow_plans WHERE id = ?",
                    (state_plan_id,),
                ).fetchone()
                target["source_label"] = _cash_flow_scope_label(
                    conn, source["scope_type"], source["scope_id"]
                )
            targets.append(target)
    conn.close()
    return jsonify(source_profile_id=source_profile_id, targets=targets)


def _cash_flow_parse_id_list(raw):
    """The ids a request names for carrying, in the order sent."""
    if raw in (None, ""):
        return []
    if not isinstance(raw, list):
        raise ValueError("Choose which portfolios this applies to.")
    ids = []
    for value in raw:
        # bool is an int in Python, and True would otherwise mean id 1.
        if isinstance(value, bool):
            raise ValueError("Choose which portfolios this applies to.")
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            raise ValueError("Choose which portfolios this applies to.")
        if parsed not in ids:
            ids.append(parsed)
    return ids


def _cash_flow_requested_copies(conn, row, copy_ids):
    """The linked copies the request names and the entry is allowed to reach."""
    return [
        copy for copy in _app._cash_flow_linked_copies(conn, row)
        if copy["id"] in copy_ids
    ]


def _cash_flow_delete_item(conn, item_id, plan_id):
    conn.execute(
        "DELETE FROM cash_flow_item_payments WHERE item_id = ?", (item_id,)
    )
    conn.execute(
        "DELETE FROM cash_flow_month_overrides WHERE item_id = ?", (item_id,)
    )
    conn.execute("DELETE FROM cash_flow_items WHERE id = ?", (item_id,))
    _app._cash_flow_touch_plan(conn, plan_id)


def _cash_flow_carry_destinations(conn, plan, profile_ids):
    """Decide where a new entry carries to before anything is written.

    A portfolio's first plan commits as it is created, so this runs ahead of the
    inserts: the entry and its copies then land in one transaction. A portfolio
    that stopped qualifying since the page loaded is reported, not an error, so
    the entry the person typed is still saved.
    """
    eligible_ids = {row["id"] for row in _app._cash_flow_carry_eligible_profiles(conn)}
    source_profile_id = _app._cash_flow_carry_source_profile_id(conn, plan)
    destinations = []
    for profile_id in profile_ids:
        if profile_id == source_profile_id:
            continue
        destination = {
            "profile_id": profile_id,
            "name": _cash_flow_scope_label(conn, "profile", profile_id),
        }
        if source_profile_id is None or profile_id not in eligible_ids:
            destination["status"] = "not_owned"
        else:
            state, _state_plan_id = _app._cash_flow_carry_target_state(
                conn, plan["id"], profile_id
            )
            destination["status"] = state
            if state == "open":
                destination["plan_id"] = _app._get_or_create_default_cash_flow_plan(
                    conn, "profile", profile_id
                )["id"]
        destinations.append(destination)
    return destinations


def _cash_flow_carry_item(conn, destinations, item, item_id):
    """Copy a new entry to each open destination and link it to its copies.

    A destination that already has the same bill keeps its own row, but that row
    joins the link so a later edit reaches it, unless it already belongs to one.
    """
    signature = _app._cash_flow_import_signature(item)
    carried = []
    linked = False
    for destination in destinations:
        plan_id = destination.pop("plan_id", None)
        if plan_id is not None:
            matches = [
                row
                for row in conn.execute(
                    "SELECT * FROM cash_flow_items WHERE plan_id = ? ORDER BY id",
                    (plan_id,),
                ).fetchall()
                if _app._cash_flow_import_signature(dict(row)) == signature
            ]
            if matches:
                destination["status"] = "duplicate"
                unlinked = next(
                    (row for row in matches if not row["carry_group_id"]), None
                )
                if unlinked:
                    conn.execute(
                        "UPDATE cash_flow_items SET carry_group_id = ? WHERE id = ?",
                        (item_id, unlinked["id"]),
                    )
                    linked = True
            else:
                _app._cash_flow_insert_item(conn, plan_id, item, carry_group_id=item_id)
                _app._cash_flow_touch_plan(conn, plan_id)
                destination["status"] = "added"
                linked = True
        carried.append(destination)
    if linked:
        conn.execute(
            "UPDATE cash_flow_items SET carry_group_id = ? WHERE id = ?",
            (item_id, item_id),
        )
    return carried


@_route("/api/cash-flow/items", methods=["GET", "POST"])
def cash_flow_items():
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    if request.method == "GET":
        plan = _app._cash_flow_plan_for_scope(conn, request.args.get("plan_id"))
        if not plan:
            conn.close()
            return jsonify(error="Cash-flow plan not found."), 404
        # A borrowed plan lists the source's bills so the screen shows what is
        # actually being modelled. They stay read-only here: writes resolve to
        # the scope that owns them.
        items_plan_id = _app._resolve_cash_flow_source(conn, plan["id"])
        rows = conn.execute(
            """SELECT * FROM cash_flow_items
               WHERE plan_id = ?
               ORDER BY kind, active DESC, name, id""",
            (items_plan_id,),
        ).fetchall()
        result = [_cash_flow_item_result(conn, row) for row in rows]
        plan_result = _app._serialize_cash_flow_plan(plan, conn)
        conn.close()
        return jsonify(
            items=result,
            plan=plan_result,
            read_only=items_plan_id != plan["id"],
        )

    data = request.get_json(silent=True) or {}
    plan = _app._cash_flow_plan_for_scope(conn, data.get("plan_id"))
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    try:
        item = _app._validate_cash_flow_item(data)
        carry_to = _cash_flow_parse_id_list(data.get("carry_to"))
    except ValueError as exc:
        conn.close()
        return jsonify(error=str(exc)), 400
    destinations = _cash_flow_carry_destinations(conn, plan, carry_to)
    try:
        cur = _app._cash_flow_insert_item(conn, plan["id"], item)
        _app._cash_flow_touch_plan(conn, plan["id"])
        carried = _cash_flow_carry_item(conn, destinations, item, cur.lastrowid)
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        raise
    row = conn.execute(
        "SELECT * FROM cash_flow_items WHERE id = ?", (cur.lastrowid,)
    ).fetchone()
    result = _cash_flow_item_result(conn, row)
    conn.close()
    return jsonify(item=result, carried=carried), 201


@_route("/api/cash-flow/items/<int:item_id>", methods=["PUT", "DELETE"])
def cash_flow_item_detail(item_id):
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    row = conn.execute(
        """SELECT i.*, p.scope_type, p.scope_id
           FROM cash_flow_items i
           JOIN cash_flow_plans p ON p.id = i.plan_id
           WHERE i.id = ?""",
        (item_id,),
    ).fetchone()
    scope_type, scope_id = _cash_flow_scope()
    if (
        not row
        or row["scope_type"] != scope_type
        or int(row["scope_id"]) != int(scope_id)
    ):
        conn.close()
        return jsonify(error="Cash-flow item not found."), 404

    data = request.get_json(silent=True) or {}
    try:
        copy_ids = _cash_flow_parse_id_list(data.get("copy_ids"))
    except ValueError as exc:
        conn.close()
        return jsonify(error=str(exc)), 400

    # Copies only change when the request names them. Moving, paying or restoring
    # a backup of one portfolio's entry leaves the others alone.
    if request.method == "DELETE":
        copies = _cash_flow_requested_copies(conn, row, copy_ids)
        try:
            _cash_flow_delete_item(conn, item_id, row["plan_id"])
            for copy in copies:
                _cash_flow_delete_item(conn, copy["id"], copy["plan_id"])
            conn.commit()
        except Exception:
            conn.rollback()
            conn.close()
            raise
        conn.close()
        return jsonify(ok=True, copies=copies)

    try:
        item = _app._validate_cash_flow_item(data)
    except ValueError as exc:
        conn.close()
        return jsonify(error=str(exc)), 400
    # Only what this edit changed goes to the copies, so an amount or date set
    # differently in another portfolio survives an unrelated edit here.
    changes = {
        field: item[field]
        for field in _app._CASH_FLOW_CARRY_CHANGE_FIELDS
        if row[field] != item[field]
    }
    copies = _cash_flow_requested_copies(conn, row, copy_ids) if changes else []
    try:
        conn.execute(
            """UPDATE cash_flow_items
               SET kind = ?, name = ?, category = ?, amount_cents = ?,
                   frequency = ?, start_date = ?, end_date = ?, due_date = ?,
                   pay_date = ?, essential = ?, tax_rate_pct = ?,
                   medicare_deduction_cents = ?, annual_change_pct = ?, notes = ?,
                   active = ?, updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            (
                item["kind"],
                item["name"],
                item["category"],
                item["amount_cents"],
                item["frequency"],
                item["start_date"],
                item["end_date"],
                item["due_date"],
                item["pay_date"],
                item["essential"],
                item["tax_rate_pct"],
                item["medicare_deduction_cents"],
                item["annual_change_pct"],
                item["notes"],
                item["active"],
                item_id,
            ),
        )
        _app._cash_flow_touch_plan(conn, row["plan_id"])
        if copies:
            assignments = ", ".join(f"{field} = ?" for field in changes)
            for copy in copies:
                conn.execute(
                    f"""UPDATE cash_flow_items
                        SET {assignments}, updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?""",
                    (*changes.values(), copy["id"]),
                )
                _app._cash_flow_touch_plan(conn, copy["plan_id"])
        conn.commit()
    except Exception:
        conn.rollback()
        conn.close()
        raise
    updated = conn.execute(
        "SELECT * FROM cash_flow_items WHERE id = ?", (item_id,)
    ).fetchone()
    result = _cash_flow_item_result(conn, updated)
    conn.close()
    return jsonify(item=result, copies=copies, changed=bool(changes))


@_route("/api/cash-flow/items/<int:item_id>/move", methods=["POST"])
def cash_flow_item_move(item_id):
    """Move one expense or additional-income item to another profile."""
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    row = conn.execute(
        """SELECT i.*, p.scope_type, p.scope_id
           FROM cash_flow_items i
           JOIN cash_flow_plans p ON p.id = i.plan_id
           WHERE i.id = ?""",
        (item_id,),
    ).fetchone()
    scope_type, scope_id = _cash_flow_scope()
    if (
        not row
        or row["scope_type"] != scope_type
        or int(row["scope_id"]) != int(scope_id)
    ):
        conn.close()
        return jsonify(error="Cash-flow item not found."), 404

    data = request.get_json(silent=True) or {}
    target_scope_type = str(data.get("target_scope_type") or "").strip().lower()
    target_scope_id_raw = data.get("target_scope_id")
    if not target_scope_type and data.get("target_profile_id") not in (None, ""):
        # Backward compatibility for clients that predate aggregate destinations.
        target_scope_type = "profile"
        target_scope_id_raw = data.get("target_profile_id")
    if target_scope_type not in {"profile", "aggregate"}:
        conn.close()
        return jsonify(error="Choose a destination account."), 400
    try:
        target_scope_id = int(target_scope_id_raw)
    except (TypeError, ValueError):
        conn.close()
        return jsonify(error="Choose a destination account."), 400
    target_table = "profiles" if target_scope_type == "profile" else "aggregates"
    target_scope = conn.execute(
        f"SELECT id, name FROM {target_table} WHERE id = ?",
        (target_scope_id,),
    ).fetchone()
    if not target_scope:
        conn.close()
        return jsonify(error="Destination account not found."), 404
    if scope_type == target_scope_type and int(scope_id) == target_scope_id:
        conn.close()
        return jsonify(error="Choose a different destination account."), 400

    source_plan_id = int(row["plan_id"])
    target_plan = _app._get_or_create_default_cash_flow_plan(
        conn, target_scope_type, target_scope_id
    )
    # A moved entry belongs to its new portfolio on its own terms, so it leaves
    # any group of carried copies. It may be moving somewhere they cannot follow.
    conn.execute(
        """UPDATE cash_flow_items
           SET plan_id = ?, carry_group_id = NULL, updated_at = CURRENT_TIMESTAMP
           WHERE id = ?""",
        (target_plan["id"], item_id),
    )
    _app._cash_flow_touch_plan(conn, source_plan_id)
    _app._cash_flow_touch_plan(conn, target_plan["id"])
    conn.commit()
    updated = conn.execute(
        "SELECT * FROM cash_flow_items WHERE id = ?", (item_id,)
    ).fetchone()
    result = _cash_flow_item_result(conn, updated)
    target = {
        "scope_type": target_scope_type,
        "scope_id": int(target_scope["id"]),
        "scope_name": target_scope["name"],
        "profile_id": (
            int(target_scope["id"]) if target_scope_type == "profile" else None
        ),
        "profile_name": (
            target_scope["name"] if target_scope_type == "profile" else None
        ),
        "aggregate_id": (
            int(target_scope["id"]) if target_scope_type == "aggregate" else None
        ),
        "aggregate_name": (
            target_scope["name"] if target_scope_type == "aggregate" else None
        ),
        "plan_id": int(target_plan["id"]),
        "plan_name": target_plan["name"],
    }
    conn.close()
    return jsonify(ok=True, item=result, target=target)


@_route(
    "/api/cash-flow/items/<int:item_id>/months/<month>",
    methods=["PUT", "DELETE"],
)
def cash_flow_item_month_override(item_id, month):
    try:
        month = _app._parse_cash_flow_month(month).strftime("%Y-%m")
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    row = conn.execute(
        """SELECT i.plan_id, p.scope_type, p.scope_id
           FROM cash_flow_items i
           JOIN cash_flow_plans p ON p.id = i.plan_id
           WHERE i.id = ?""",
        (item_id,),
    ).fetchone()
    scope_type, scope_id = _cash_flow_scope()
    if (
        not row
        or row["scope_type"] != scope_type
        or int(row["scope_id"]) != int(scope_id)
    ):
        conn.close()
        return jsonify(error="Cash-flow item not found."), 404
    if request.method == "DELETE":
        conn.execute(
            "DELETE FROM cash_flow_month_overrides WHERE item_id = ? AND month = ?",
            (item_id, month),
        )
    else:
        data = request.get_json(silent=True) or {}
        amount_cents = None
        if data.get("amount") not in (None, ""):
            try:
                amount_cents = _app._cash_flow_money_to_cents(data.get("amount"))
            except ValueError as exc:
                conn.close()
                return jsonify(error=str(exc)), 400
        conn.execute(
            """INSERT INTO cash_flow_month_overrides
               (item_id, month, amount_cents, excluded, notes)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(item_id, month) DO UPDATE SET
                   amount_cents = excluded.amount_cents,
                   excluded = excluded.excluded,
                   notes = excluded.notes,
                   updated_at = CURRENT_TIMESTAMP""",
            (
                item_id,
                month,
                amount_cents,
                1 if data.get("excluded") else 0,
                str(data.get("notes", "") or "")[:1000] or None,
            ),
        )
    _app._cash_flow_touch_plan(conn, row["plan_id"])
    conn.commit()
    conn.close()
    return jsonify(ok=True)


@_route(
    "/api/cash-flow/items/<int:item_id>/payments/<due_date>",
    methods=["PUT"],
)
def cash_flow_item_payment(item_id, due_date):
    """Toggle one due occurrence without tying it to the selected view month."""
    try:
        due_date = datetime.date.fromisoformat(str(due_date)).isoformat()
    except (TypeError, ValueError):
        return jsonify(error="Due date must use YYYY-MM-DD format."), 400
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    row = conn.execute(
        """SELECT i.*, p.scope_type, p.scope_id
           FROM cash_flow_items i
           JOIN cash_flow_plans p ON p.id = i.plan_id
           WHERE i.id = ?""",
        (item_id,),
    ).fetchone()
    scope_type, scope_id = _cash_flow_scope()
    if (
        not row
        or row["scope_type"] != scope_type
        or int(row["scope_id"]) != int(scope_id)
    ):
        conn.close()
        return jsonify(error="Cash-flow item not found."), 404
    schedule = _app._next_cash_flow_bill(row)
    past_due = {value.isoformat() for value in _app._cash_flow_past_due_dates(row)}
    if schedule["due_date"] != due_date and due_date not in past_due:
        conn.close()
        return jsonify(error="This bill has rolled to a new due date. Refresh and try again."), 409
    data = request.get_json(silent=True) or {}
    if data.get("paid"):
        conn.execute(
            """INSERT INTO cash_flow_item_payments (item_id, due_date)
               VALUES (?, ?)
               ON CONFLICT(item_id, due_date) DO UPDATE SET
                   paid_at = CURRENT_TIMESTAMP""",
            (item_id, due_date),
        )
    else:
        conn.execute(
            """DELETE FROM cash_flow_item_payments
               WHERE item_id = ? AND due_date = ?""",
            (item_id, due_date),
        )
    _app._cash_flow_touch_plan(conn, row["plan_id"])
    conn.commit()
    updated = conn.execute(
        "SELECT * FROM cash_flow_items WHERE id = ?", (item_id,)
    ).fetchone()
    result = _cash_flow_item_result(conn, updated)
    conn.close()
    return jsonify(ok=True, item=result)


@_route("/api/cash-flow/settings", methods=["GET", "PUT"])
def cash_flow_settings():
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan_id = (
        request.args.get("plan_id")
        if request.method == "GET"
        else (request.get_json(silent=True) or {}).get("plan_id")
    )
    plan = _app._cash_flow_plan_for_scope(conn, plan_id)
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    if request.method == "GET":
        result = _app._cash_flow_settings_for_plan(conn, plan["id"])
        conn.commit()
        conn.close()
        return jsonify(settings=result)

    data = request.get_json(silent=True) or {}
    try:
        horizon = int(data.get("horizon_years", 20))
        inflation = float(data.get("expense_inflation_pct", 3))
        tax_rate = float(data.get("portfolio_tax_pct", 15))
        starting_cash_cents = _app._cash_flow_money_to_cents(
            data.get("starting_cash", 0), "Starting cash"
        )
    except (TypeError, ValueError) as exc:
        conn.close()
        return jsonify(error=str(exc)), 400
    surplus_mode = str(data.get("surplus_mode", "reinvest")).lower()
    if not 1 <= horizon <= 50:
        conn.close()
        return jsonify(error="Horizon must be between 1 and 50 years."), 400
    if not -10 <= inflation <= 30:
        conn.close()
        return jsonify(error="Expense inflation must be between -10 and 30."), 400
    if not 0 <= tax_rate <= 95:
        conn.close()
        return jsonify(error="Portfolio tax rate must be between 0 and 95."), 400
    if surplus_mode not in {"cash", "reinvest"}:
        conn.close()
        return jsonify(error="Surplus mode must be cash or reinvest."), 400
    conn.execute(
        """INSERT INTO cash_flow_settings
           (plan_id, horizon_years, expense_inflation_pct, portfolio_tax_pct,
            starting_cash_cents, surplus_mode, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(plan_id) DO UPDATE SET
               horizon_years = excluded.horizon_years,
               expense_inflation_pct = excluded.expense_inflation_pct,
               portfolio_tax_pct = excluded.portfolio_tax_pct,
               starting_cash_cents = excluded.starting_cash_cents,
               surplus_mode = excluded.surplus_mode,
               updated_at = CURRENT_TIMESTAMP""",
        (
            plan["id"],
            horizon,
            inflation,
            tax_rate,
            starting_cash_cents,
            surplus_mode,
        ),
    )
    _app._cash_flow_touch_plan(conn, plan["id"])
    conn.commit()
    result = _app._cash_flow_settings_for_plan(conn, plan["id"])
    conn.close()
    return jsonify(settings=result)


def _cash_flow_backup_filename(scope_label, plan_name, extension):
    parts = [str(scope_label or ""), str(plan_name or "")]
    slug = "-".join(
        re.sub(r"[^a-z0-9]+", "-", part.lower()).strip("-") for part in parts if part
    ).strip("-")
    stamp = datetime.date.today().isoformat()
    return f"cash-flow-{slug or 'plan'}-{stamp}.{extension}"


@_route("/api/cash-flow/export", methods=["GET"])
def cash_flow_export():
    """Download one plan as a restorable backup or as a spreadsheet."""
    from io import BytesIO

    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan = _app._cash_flow_plan_for_scope(conn, request.args.get("plan_id"))
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    export_format = (request.args.get("format") or "json").strip().lower()
    if export_format not in {"json", "csv"}:
        conn.close()
        return jsonify(error="Export format must be json or csv."), 400

    scope_label = _cash_flow_scope_label(conn, plan["scope_type"], plan["scope_id"])
    try:
        document = _app._build_cash_flow_export(conn, plan["id"], scope_label=scope_label)
    except ValueError as exc:
        conn.close()
        return jsonify(error=str(exc)), 404
    conn.close()

    if export_format == "csv":
        # The BOM keeps Excel from mangling non-ASCII names in a bill list.
        payload = _app._cash_flow_items_to_csv(document["items"]).encode("utf-8-sig")
        mimetype = "text/csv"
    else:
        payload = json.dumps(document, indent=2).encode("utf-8")
        mimetype = "application/json"

    return send_file(
        BytesIO(payload),
        as_attachment=True,
        download_name=_cash_flow_backup_filename(
            scope_label, plan["name"], export_format
        ),
        mimetype=mimetype,
    )


@_route("/api/cash-flow/import", methods=["POST"])
def cash_flow_import():
    """Restore or merge saved cash-flow entries from an exported file."""
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    body = request.get_json(silent=True) or {}
    upload = request.files.get("file")
    source = request.form if upload or request.form else body

    plan = _app._cash_flow_plan_for_scope(conn, source.get("plan_id"))
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    # Writes always resolve to the scope that owns the entries, so importing
    # into a borrowed plan would file the rows somewhere the screen never shows.
    if _app._resolve_cash_flow_source(conn, plan["id"]) != plan["id"]:
        conn.close()
        return jsonify(
            error="This plan borrows its entries from another selection. "
                  "Switch to that selection to import."
        ), 400

    mode = str(source.get("mode") or "add").strip().lower()
    if mode not in {"add", "replace"}:
        conn.close()
        return jsonify(error="Import mode must be add or replace."), 400

    raw = upload.read() if upload else body.get("content")
    if raw in (None, ""):
        conn.close()
        return jsonify(error="No file uploaded."), 400

    try:
        parsed = _app._parse_cash_flow_import(raw)
    except ValueError as exc:
        conn.close()
        return jsonify(error=str(exc)), 400

    prepared, errors = _app._validate_cash_flow_import_entries(parsed["items"])
    # Unreadable rows are found during parsing and invalid ones during
    # validation, so the two lists have to be merged back into file order or
    # the user is asked to fix line 4 before line 3.
    def _error_line(message):
        match = re.search(r"\d+", str(message))
        return int(match.group()) if match else 0

    errors = sorted(parsed["errors"] + errors, key=_error_line)
    # A backup restore is all-or-nothing: importing the readable half of a file
    # would leave a plan that looks complete but is not.
    if errors:
        conn.close()
        return jsonify(
            error=f"{len(errors)} entr{'y' if len(errors) == 1 else 'ies'} could not be read. Nothing was imported.",
            errors=errors[:20],
        ), 400
    if not prepared:
        conn.close()
        return jsonify(error="That file has no cash-flow entries."), 400

    replaced = 0
    try:
        if mode == "replace":
            old_ids = [
                row["id"] for row in conn.execute(
                    "SELECT id FROM cash_flow_items WHERE plan_id = ?", (plan["id"],)
                ).fetchall()
            ]
            replaced = len(old_ids)
            if old_ids:
                placeholders = ",".join("?" * len(old_ids))
                conn.execute(
                    f"DELETE FROM cash_flow_item_payments WHERE item_id IN ({placeholders})",
                    old_ids,
                )
                conn.execute(
                    f"DELETE FROM cash_flow_month_overrides WHERE item_id IN ({placeholders})",
                    old_ids,
                )
            conn.execute(
                "DELETE FROM cash_flow_items WHERE plan_id = ?", (plan["id"],)
            )
            existing = set()
        else:
            existing = {
                _app._cash_flow_import_signature(dict(row))
                for row in conn.execute(
                    "SELECT * FROM cash_flow_items WHERE plan_id = ?", (plan["id"],)
                ).fetchall()
            }

        imported = skipped = payments_restored = overrides_restored = 0
        for record in prepared:
            signature = _app._cash_flow_import_signature(record)
            if signature in existing:
                skipped += 1
                continue
            existing.add(signature)
            cur = _app._cash_flow_insert_item(conn, plan["id"], record)
            item_id = cur.lastrowid
            imported += 1
            for override in record["month_overrides"]:
                conn.execute(
                    """INSERT OR REPLACE INTO cash_flow_month_overrides
                       (item_id, month, amount_cents, excluded, paid, notes)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        item_id,
                        override["month"],
                        override["amount_cents"],
                        override["excluded"],
                        override["paid"],
                        override["notes"],
                    ),
                )
                overrides_restored += 1
            for payment in record["payments"]:
                conn.execute(
                    """INSERT OR IGNORE INTO cash_flow_item_payments
                       (item_id, due_date, paid_at)
                       VALUES (?, ?, COALESCE(?, CURRENT_TIMESTAMP))""",
                    (item_id, payment["due_date"], payment["paid_at"]),
                )
                payments_restored += 1

        # Assumptions ride along only on a restore. A merge is adding entries to
        # a plan the user is already using, so its horizon and tax stay put.
        settings_restored = False
        if mode == "replace" and parsed["settings"]:
            settings = _app._cash_flow_settings_for_plan(conn, plan["id"])
            settings.update(parsed["settings"])
            conn.execute(
                """INSERT INTO cash_flow_settings
                   (plan_id, horizon_years, expense_inflation_pct,
                    portfolio_tax_pct, starting_cash_cents, surplus_mode,
                    updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                   ON CONFLICT(plan_id) DO UPDATE SET
                       horizon_years = excluded.horizon_years,
                       expense_inflation_pct = excluded.expense_inflation_pct,
                       portfolio_tax_pct = excluded.portfolio_tax_pct,
                       starting_cash_cents = excluded.starting_cash_cents,
                       surplus_mode = excluded.surplus_mode,
                       updated_at = CURRENT_TIMESTAMP""",
                (
                    plan["id"],
                    settings["horizon_years"],
                    settings["expense_inflation_pct"],
                    settings["portfolio_tax_pct"],
                    settings["starting_cash_cents"],
                    settings["surplus_mode"],
                ),
            )
            settings_restored = True

        _app._cash_flow_touch_plan(conn, plan["id"])
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        conn.close()
        return jsonify(error=f"Import failed: {exc}"), 500
    conn.close()

    return jsonify(
        ok=True,
        mode=mode,
        source_format=parsed["kind"],
        imported=imported,
        skipped=skipped,
        replaced=replaced,
        payments_restored=payments_restored,
        overrides_restored=overrides_restored,
        settings_restored=settings_restored,
    )


def _calendar_budget(conn, series, start, end, warnings):
    """Unpaid bills and scheduled income as dated cash movements.

    A bill leaves cash on its Pay by date, not its due date (by default two
    days earlier), so a bill due just past the horizon can still land inside
    it. A Pay by date that has already passed while the bill is still unpaid
    lands on the first forecast day. Settled bills are keyed by due date.
    """
    paid = {
        (row["item_id"], row["due_date"])
        for row in conn.execute(
            "SELECT item_id, due_date FROM cash_flow_item_payments WHERE due_date >= ?",
            (start,),
        )
    }
    for month in series:
        for item in month["items"]:
            if item["paid"] or not item["net_amount"]:
                continue
            expense = item["kind"] == "expense"
            dates = item["due_dates"] if expense else item["income_dates"]
            if not dates:
                if start[:7] <= month["month"] <= end[:7]:
                    warnings.append(f"{item['name']} in {month['month']} has no scheduled date and was omitted.")
                continue
            pay_dates = (item.get("pay_dates") or dates) if expense else dates
            # Divide monthly overrides and net deductions across the full month
            # before dropping settled occurrences or clipping partial months.
            cents, extra = divmod(round(item["net_amount"] * 100), len(dates))
            for index, (due, day) in enumerate(zip(dates, pay_dates)):
                if due < start or (item["id"], due) in paid:
                    continue
                day = max(day, start)
                if day > end:
                    continue
                amount = cents + int(index < extra)
                if amount:
                    event = dict(date=day, name=item["name"], kind=item["kind"],
                                 cents=-amount if expense else amount, estimated=False)
                    if expense:
                        event["due_date"] = due
                    yield event


@_route("/api/cash-flow/calendar", methods=["GET"])
def cash_flow_calendar():
    """Forecast the next 90 complete days from today's closing cash."""
    today = datetime.date.today()
    start = (today + datetime.timedelta(days=1)).isoformat()
    last = today + datetime.timedelta(days=90)
    end = last.isoformat()
    # One extra month: a bill due early next month can be paid inside the window.
    months = (last.year - today.year) * 12 + last.month - today.month + 2
    aggregate, profiles = _app.get_profile_filter()
    warnings = []
    conn = _app.get_connection()
    try:
        _app.ensure_tables_exist(conn)
        plan = _app._cash_flow_plan_for_scope(conn)
        settings = _app._cash_flow_settings_for_plan(conn, plan["id"])
        series = _app._expand_cash_flow_plan(conn, plan["id"], today, months)
        events = list(_calendar_budget(conn, series, start, end, warnings))
        ids = _app._cash_profile_ids_for_read(conn, aggregate, profiles)
        cash_rows = conn.execute(
            f"""SELECT COALESCE(cash_value, 0) AS cash_value, cash_source, cash_updated_at
                  FROM profiles WHERE id IN ({','.join('?' for _ in ids)})""",
            ids,
        ).fetchall()
        cash = sum(float(row["cash_value"] or 0) for row in cash_rows)
        snapshot = _cash_snapshot_summary(cash_rows)
        drift = _app._cash_drift_by_profile(conn, ids)
        holdings = _app._dividend_calendar_holdings_for_view(conn, aggregate, profiles, cash_only=True)
        drip = (_app._dividend_calendar_holdings_for_view(conn, aggregate, profiles, drip_only=True)
                if request.args.get("stress") == "1" else [])
    finally:
        conn.close()

    tax = settings["portfolio_tax_pct"]

    def project(holdings, target):
        schedule = _app._build_cal_events(holdings, aggregate, profiles) if holdings else []
        for month in series:
            if not start[:7] <= month["month"] <= end[:7]:
                continue
            for row in _app._project_dividend_payments_for_month(holdings, schedule, month["month"]):
                day = row["calendar_pay_date"]
                if not start <= day <= end:
                    continue
                # Recorded cash already settled; only accounts whose import has
                # not reached this date still have their share to come.
                income = row.get("pending_income") if row.get("calendar_recorded") else row.get("payment_income")
                net = Decimal(str(income or 0)) * (100 - Decimal(str(tax)))
                cents = int(net.to_integral_value(rounding=ROUND_HALF_UP))
                if cents > 0:
                    target.append(dict(
                        date=day, name=row["ticker"], kind="dividend", cents=cents,
                        estimated=bool(row.get("calendar_estimated") or row.get("amount_estimated", True)
                                       or row.get("pay_estimated")),
                    ))
    try:
        project(holdings, events)
    except Exception:
        _app.app.logger.exception("Could not finish cash calendar dividend forecast")
        warnings.append("Some dividend projections are unavailable. Refresh to retry.")
    drip_events = []
    if drip:
        try:
            project(drip, drip_events)
        except Exception:
            drip_events.clear()
            _app.app.logger.exception("Could not project reinvested payments")
            warnings.append("Reinvested payments are unavailable. Refresh before testing a pause.")
    events.sort(key=lambda event: (event["date"], event["name"]))
    return jsonify(start=start, end=end, cash=round(cash, 2), cash_as_of=snapshot["as_of"],
                   cash_since=round(sum(d["amount"] for d in drift.values()), 2),
                   plan=plan["name"], tax=tax, events=events, drip_events=drip_events, warnings=warnings)


@_route("/api/cash-flow/summary", methods=["GET"])
def cash_flow_summary():
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan = _app._cash_flow_plan_for_scope(conn, request.args.get("plan_id"))
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    try:
        month = _app._cash_flow_month_or_current(request.args.get("month"))
    except ValueError as exc:
        conn.close()
        return jsonify(error=str(exc)), 400
    settings = _app._cash_flow_settings_for_plan(conn, plan["id"])
    series = _app._expand_cash_flow_plan(conn, plan["id"], month, 12)
    # The normalized figures answer "what does a typical month cost right now",
    # so they smooth quarterly and annual bills while staying in this month's
    # dollars. Escalating them would make a plan of plain monthly bills report a
    # normalized month that is dearer than the month it is standing in.
    level_series = _app._expand_cash_flow_plan(conn, plan["id"], month, 12, hold_growth=True)
    current = series[0]
    is_aggregate, profile_ids = _app.get_profile_filter()
    portfolio = _cash_flow_portfolio_for_view(conn, is_aggregate, profile_ids)
    portfolio_monthly_gross = portfolio["annual_income"] / 12.0
    portfolio_monthly_net = portfolio_monthly_gross * (
        1.0 - settings["portfolio_tax_pct"] / 100.0
    )
    total_spendable = portfolio_monthly_net + current["additional_income_net"]
    gap = total_spendable - current["expenses"]
    average_expenses = sum(row["expenses"] for row in level_series) / len(level_series)
    average_income = sum(
        row["additional_income_net"] for row in level_series
    ) / len(level_series)
    average_essential = sum(
        row["essential_expenses"] for row in level_series
    ) / len(level_series)
    essential_gap = total_spendable - current["essential_expenses"]
    result = {
        **current,
        "plan": _app._serialize_cash_flow_plan(plan, conn),
        "portfolio_value": portfolio["value"],
        "portfolio_profile_count": portfolio["profile_count"],
        "portfolio_annual_income": portfolio["annual_income"],
        "portfolio_monthly_income_gross": round(portfolio_monthly_gross, 2),
        "portfolio_monthly_income_net": round(portfolio_monthly_net, 2),
        "total_spendable_income": round(total_spendable, 2),
        "surplus_shortfall": round(gap, 2),
        "coverage_ratio": (
            round(total_spendable / current["expenses"], 4)
            if current["expenses"] > 0
            else None
        ),
        "covered": gap >= -0.005,
        "normalized_monthly_expenses": round(average_expenses, 2),
        "normalized_portfolio_required": round(
            max(0.0, average_expenses - average_income), 2
        ),
        "essential_surplus_shortfall": round(essential_gap, 2),
        "essential_coverage_ratio": (
            round(total_spendable / current["essential_expenses"], 4)
            if current["essential_expenses"] > 0
            else None
        ),
        "essential_covered": essential_gap >= -0.005,
        "normalized_essential_expenses": round(average_essential, 2),
        "normalized_essential_portfolio_required": round(
            max(0.0, average_essential - average_income), 2
        ),
        "normalized_additional_income_net": round(average_income, 2),
        # Twelve months starting at the viewed month, for the look-ahead chart
        # and the category breakdown.
        "outlook": [
            {
                "month": row["month"],
                "expenses": row["expenses"],
                "essential_expenses": row["essential_expenses"],
                "additional_income_gross": row["additional_income_gross"],
                "additional_income_net": row["additional_income_net"],
                "items": [
                    {
                        "id": entry["id"],
                        "kind": entry["kind"],
                        "name": entry["name"],
                        "category": entry["category"],
                        "essential": entry["essential"],
                        "amount": entry["amount"],
                    }
                    for entry in row["items"]
                ],
            }
            for row in series
        ],
    }
    conn.commit()
    conn.close()
    return jsonify(summary=result)


@_route("/api/cash-flow/series", methods=["GET"])
def cash_flow_series():
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan = _app._cash_flow_plan_for_scope(conn, request.args.get("plan_id"))
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    try:
        start_month = _app._cash_flow_month_or_current(request.args.get("start_month"))
        months = max(1, min(600, int(request.args.get("months", 12))))
        # Callers that inflate the result themselves ask for start-month dollars
        # so the plan's own escalation is not charged a second time.
        hold_growth = request.args.get("hold_growth") in {"1", "true", "yes"}
        series = _app._expand_cash_flow_plan(
            conn, plan["id"], start_month, months, hold_growth=hold_growth
        )
    except (ValueError, TypeError) as exc:
        conn.close()
        return jsonify(error=str(exc)), 400
    plan_result = _app._serialize_cash_flow_plan(plan, conn)
    conn.commit()
    conn.close()
    return jsonify(
        plan=plan_result,
        start_month=start_month,
        months=months,
        series=series,
    )


@_route("/api/cash-flow/simulate", methods=["POST"])
def cash_flow_simulate():
    data = request.get_json(silent=True) or {}
    conn = _app.get_connection()
    _app.ensure_tables_exist(conn)
    plan = _app._cash_flow_plan_for_scope(conn, data.get("plan_id"))
    if not plan:
        conn.close()
        return jsonify(error="Cash-flow plan not found."), 404
    settings = _app._cash_flow_settings_for_plan(conn, plan["id"])
    try:
        start_month = _app._cash_flow_month_or_current(data.get("start_month"))
        horizon = int(data.get("horizon_years", settings["horizon_years"]))
        essentials_only = bool(data.get("essentials_only"))
    except (TypeError, ValueError) as exc:
        conn.close()
        return jsonify(error=str(exc)), 400
    if not 1 <= horizon <= 50:
        conn.close()
        return jsonify(error="Horizon must be between 1 and 50 years."), 400

    months = horizon * 12
    series = _app._expand_cash_flow_plan(conn, plan["id"], start_month, months)
    is_aggregate, profile_ids = _app.get_profile_filter()
    portfolio = _cash_flow_portfolio_for_view(conn, is_aggregate, profile_ids)
    results = []
    for scenario in ("bullish", "neutral", "bearish"):
        for include_income in (True, False):
            results.append(
                _app._simulate_cash_flow_sustainability(
                    series,
                    portfolio_value=portfolio["value"],
                    annual_portfolio_income=portfolio["annual_income"],
                    portfolio_holdings=portfolio["holdings"],
                    portfolio_tax_pct=settings["portfolio_tax_pct"],
                    starting_cash=settings["starting_cash"],
                    surplus_mode=settings["surplus_mode"],
                    scenario=scenario,
                    include_additional_income=include_income,
                    essentials_only=essentials_only,
                )
            )
    scenario_assumptions = {
        scenario: _app._cash_flow_scenario_assumptions(
            portfolio["holdings"], scenario
        )
        for scenario in ("bullish", "neutral", "bearish")
    }
    portfolio_public = {
        key: value for key, value in portfolio.items() if key != "holdings"
    }
    portfolio_public["distribution_yield_pct"] = round(
        portfolio["annual_income"] / portfolio["value"] * 100.0, 2
    ) if portfolio["value"] > 0 else 0.0
    plan_result = _app._serialize_cash_flow_plan(plan, conn)
    conn.commit()
    conn.close()
    return jsonify(
        plan=plan_result,
        settings=settings,
        start_month=start_month,
        horizon_years=horizon,
        essentials_only=essentials_only,
        portfolio=portfolio_public,
        scenario_assumptions=scenario_assumptions,
        results=results,
    )


def _estimate_drip_tracking_from_dividend_history(ticker, profile_id, conn):
    """Estimate DRIP tracking when a broker feed lacks reinvestment buy lots."""
    holding = conn.execute(
        """SELECT quantity, current_price, price_paid, reinvest,
                  shares_bought_from_dividend, total_cash_reinvested,
                  ytd_divs, total_divs_received, dividend_paid
           FROM all_account_info
           WHERE ticker = ? AND profile_id = ?""",
        (ticker, profile_id),
    ).fetchone()
    if not holding or (holding["reinvest"] if isinstance(holding, dict) else holding[3]) != "Y":
        return False

    existing_shares = _app._num_or_zero(holding["shares_bought_from_dividend"] if isinstance(holding, dict) else holding[4])
    existing_cash = _app._num_or_zero(holding["total_cash_reinvested"] if isinstance(holding, dict) else holding[5])
    if existing_shares > 1e-9 or existing_cash > 1e-9:
        return False

    tagged_buys = conn.execute(
        "SELECT COUNT(*) FROM transactions "
        "WHERE ticker = ? AND profile_id = ? AND transaction_type = 'BUY' "
        "AND (notes LIKE '%[DRIP]%' OR LOWER(COALESCE(notes, '')) LIKE '%reinvest%')",
        (ticker, profile_id),
    ).fetchone()[0]
    if tagged_buys:
        return False

    payment_row = conn.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM dividend_payments "
        "WHERE ticker = ? AND profile_id = ? AND amount > 0 "
        "AND LOWER(COALESCE(source, '')) != 'refresh_estimate'",
        (ticker, profile_id),
    ).fetchone()
    payment_cash = _app._num_or_zero(payment_row[0] if payment_row else 0)
    # Only estimate reinvestment from dividends that have actually been
    # received. dividend_paid is a current-period accrual set on the ex-date
    # (before the cash is paid), so counting it here fabricated DRIP shares for
    # holdings whose latest distribution has not yet paid. Use cumulative
    # received figures instead.
    fallback_cash = max(
        payment_cash,
        _app._num_or_zero(holding["total_divs_received"] if isinstance(holding, dict) else holding[7]),
        _app._num_or_zero(holding["ytd_divs"] if isinstance(holding, dict) else holding[6]),
    )
    if fallback_cash <= 1e-9:
        return False

    qty = _app._num_or_zero(holding["quantity"] if isinstance(holding, dict) else holding[0])
    price = _app._num_or_zero(holding["current_price"] if isinstance(holding, dict) else holding[1])
    if price <= 1e-9:
        price = _app._num_or_zero(holding["price_paid"] if isinstance(holding, dict) else holding[2])
    if qty <= 1e-9 or price <= 1e-9:
        return False

    drip_shares = min(fallback_cash / price, qty)
    drip_cash = min(fallback_cash, drip_shares * price)
    conn.execute(
        "UPDATE all_account_info SET shares_bought_from_dividend = ?, "
        "total_cash_reinvested = ? WHERE ticker = ? AND profile_id = ?",
        (round(drip_shares, 6), round(drip_cash, 2), ticker, profile_id),
    )
    return True


def _basis_mode():
    mode = (request.args.get("basis_mode") or "original").strip().lower()
    return "broker_adjusted" if mode in {"broker", "broker_adjusted", "adjusted"} else "original"


def _repair_encoded_security_descriptions(conn):
    """Clean Excel line-break escapes already stored in holding descriptions."""
    for table in ("all_account_info", "holdings"):
        cols = {
            row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if "description" not in cols:
            continue
        rows = conn.execute(
            f"""SELECT rowid, description
                FROM {table}
                WHERE description IS NOT NULL
                  AND (
                      INSTR(LOWER(description), '_x000d_') > 0
                      OR INSTR(LOWER(description), '_x000a_') > 0
                      OR INSTR(description, CHAR(10)) > 0
                      OR INSTR(description, CHAR(13)) > 0
                  )"""
        ).fetchall()
        for row in rows:
            cleaned = _app.clean_security_description(row["description"])
            if cleaned != row["description"]:
                conn.execute(
                    f"UPDATE {table} SET description = ? WHERE rowid = ?",
                    (cleaned, row["rowid"]),
                )


# Above this dividends/basis multiple, a holding with no buy-transaction history is
# treated as a trimmed-but-untracked position and its paid-for-itself is shown as
# unknown rather than an absurd percentage. Legitimate long-held high-yield funds
# can exceed 100%, so this is set well clear of plausible real recovery ratios.
_PFI_NO_TXN_MAX_RATIO = 10.0  # i.e. 1000%


# What a combined holdings row takes from its accounts instead of working out
# for itself. Each is the figure the account's own page shows, added up.
_ACCOUNT_SUMMED_HOLDING_FIELDS = (
    "purchase_value", "gain_or_loss",
    "total_divs_received", "ytd_divs", "current_month_income",
    "total_return_basis", "total_return_divs_component",
    "total_return_realized_component", "realized_all_time",
)


_ACCOUNT_MATCH_IGNORED_TOKENS = {
    "account", "acct", "portfolio",
    "etrade", "e", "trade",
    "schwab", "charles", "fidelity", "robinhood", "shear", "group",
    "snowball", "analytics",
    "traditional",
    "interactive", "broker", "brokers", "ibkr", "ib",
    "rbc", "direct", "investing",
    "wells", "fargo", "wellstrade", "advisors",
}

_BROKER_SOURCE_ALIASES = {
    "charles schwab": "schwab",
    "charles_schwab": "schwab",
    "e trade": "etrade",
    "e*trade": "etrade",
    "shear group": "shear_group",
    "interactive broker": "interactive_brokers",
    "interactive brokers": "interactive_brokers",
    "interactive_broker": "interactive_brokers",
    "ibkr": "interactive_brokers",
    "ib": "interactive_brokers",
    "rbc direct investing": "rbc",
    "rbc_direct_investing": "rbc",
    "royal bank": "rbc",
    "wells fargo": "wells_fargo",
    "wellsfargo": "wells_fargo",
    "wellstrade": "wells_fargo",
    "wells fargo advisors": "wells_fargo",
}

_BROKER_SOURCE_LABELS = {
    "schwab": "Charles Schwab",
    "etrade": "E*TRADE",
    "fidelity": "Fidelity",
    "robinhood": "Robinhood",
    "shear_group": "Shear Group",
    "interactive_brokers": "Interactive Brokers",
    "rbc": "RBC Direct Investing",
    "wells_fargo": "Wells Fargo",
    "snowball": "Snowball",
    "other": "Other / Manual",
}

_BROKER_IMPORT_SOURCE_PREFIXES = (
    ("schwab", "schwab"),
    ("etrade", "etrade"),
    ("fidelity", "fidelity"),
    ("robinhood", "robinhood"),
    ("shear_group", "shear_group"),
    ("interactive_brokers", "interactive_brokers"),
    ("rbc", "rbc"),
    ("wells_fargo", "wells_fargo"),
)


def _normalize_account_tokens(label):
    text = re.sub(r"[^a-z0-9]+", " ", (label or "").strip().lower())
    return [tok for tok in text.split() if tok]


def _normalize_broker_source(value):
    normalized = (value or "").strip().lower()
    return _BROKER_SOURCE_ALIASES.get(normalized, normalized)


def _broker_source_for_import(source_format):
    normalized = (source_format or "").strip().lower()
    for prefix, broker_source in _BROKER_IMPORT_SOURCE_PREFIXES:
        if normalized == prefix or normalized.startswith(f"{prefix}_"):
            return broker_source
    return ""


def _broker_source_mismatch_message(profile_name, selected_source, import_source):
    selected_label = _BROKER_SOURCE_LABELS.get(selected_source, selected_source)
    import_label = _BROKER_SOURCE_LABELS.get(import_source, import_source)
    return (
        f"'{profile_name}' is marked as {selected_label}, so it cannot accept a "
        f"{import_label} import. Change Broker Source on Manage Portfolios or "
        f"select a {import_label} portfolio."
    )


def _held_broker_file_position(raw):
    """The positions-file row the drop guard held back, or None."""
    if not raw:
        return None
    try:
        held = json.loads(raw)
    except (TypeError, ValueError):
        return None
    return held if isinstance(held, dict) else None


def _sells_since_broker_file(conn, ticker, profile_id, since, until=None):
    """Shares sold from `since` through `until`; transfers out are not sales."""
    params = [ticker, profile_id]
    date_clause = ""
    if since:
        date_clause += " AND transaction_date >= ?"
        params.append(since)
    if until:
        date_clause += " AND substr(transaction_date, 1, 10) <= ?"
        params.append(str(until)[:10])
    sell_row = conn.execute(
        f"""SELECT COALESCE(SUM(shares), 0) AS shares
            FROM transactions
            WHERE ticker = ? AND profile_id = ?
              AND UPPER(COALESCE(transaction_type, '')) = 'SELL'
              AND NOT (LOWER(COALESCE(notes, '')) LIKE '%transfer%')
              {date_clause}""",
        params,
    ).fetchone()
    return _app._num_or_zero(sell_row["shares"] if isinstance(sell_row, dict) else sell_row[0])


def _cash_snapshot_summary(rows):
    """Date the cash figure so a reader can tell how far behind it is.

    Cash is a dated snapshot, never a live balance: it is written by a broker
    import and then stands untouched until the next one. On a book of weekly
    payers settling on staggered days that goes stale within about a day, so a
    bare dollar figure reads as current when it is not — which is exactly how
    an ordinary lag gets mistaken for a broken number.

    A rollup is only as fresh as its stalest member, so the oldest stamp is the
    honest one. An account carrying cash with no stamp at all leaves the total
    undateable, which has to be said rather than guessed around.
    """
    contributing = [row for row in rows if float(row["cash_value"] or 0) != 0]
    if not contributing:
        return {"as_of": None, "source": None, "accounts": 0, "undated_accounts": 0}

    undated = [row for row in contributing if not row["cash_updated_at"]]
    stamps = sorted(
        str(row["cash_updated_at"]) for row in contributing if row["cash_updated_at"]
    )
    sources = {
        str(row["cash_source"]).strip().lower()
        for row in contributing
        if row["cash_source"]
    }
    return {
        # None whenever any contributing account is undated: the total cannot
        # be dated more precisely than its least-known part.
        "as_of": (stamps[0] if stamps and not undated else None),
        "source": (sources.pop() if len(sources) == 1 else ("mixed" if sources else None)),
        "accounts": len(contributing),
        "undated_accounts": len(undated),
    }


def _cash_flow_portfolio_for_view(conn, is_aggregate, profile_ids):
    """Portfolio income/value snapshot for a cash-flow view.

    For the Owner view we read the linked source accounts so per-account
    imports are counted once. But holdings entered directly on the Owner
    profile (profile 1) — e.g. tickers a user added manually — live in no
    source account, so a plain source read silently drops them even though
    they show on every other screen (Manage Holdings, dashboard, etc.).

    Fold those Owner-only tickers back in, keyed by ticker, so an imported
    holding that also exists in a source account is never double-counted.
    Single-account users have no sources, so `_cash_profile_ids_for_read`
    already returns [1] and this fold-in is a no-op.
    """
    read_ids = _app._cash_profile_ids_for_read(conn, is_aggregate, profile_ids)
    snapshot = _app._cash_flow_portfolio_snapshot(conn, read_ids)
    ids = list(dict.fromkeys(int(pid) for pid in (profile_ids or [1])))
    is_owner_view = (not is_aggregate) and ids == [1]
    if is_owner_view and 1 not in read_ids:
        owner_direct = _app._cash_flow_portfolio_snapshot(conn, [1])
        seen = {h["ticker"] for h in snapshot["holdings"]}
        extra = [h for h in owner_direct["holdings"] if h["ticker"] not in seen]
        if extra:
            snapshot["holdings"].extend(extra)
            snapshot["holdings"].sort(
                key=lambda row: (-row["annual_income"], -row["value"], row["ticker"])
            )
            snapshot["value"] = round(
                sum(h["value"] for h in snapshot["holdings"]), 2
            )
            snapshot["annual_income"] = round(
                sum(h["annual_income"] for h in snapshot["holdings"]), 2
            )
            # Owner itself contributed unique holdings, so count it as a source.
            snapshot["profile_count"] = snapshot.get("profile_count", 0) + 1
    # Plan on the same income the Dashboard shows: the calendar's next twelve
    # months per fund (routes/dividend_calendar.py, _with_planning_income).
    from routes import dividend_calendar
    planning = dividend_calendar.planning_income_for_view(conn, is_aggregate, profile_ids)
    if planning:
        by_ticker = planning["by_ticker"]
        for holding in snapshot["holdings"]:
            holding["trailing_annual_income"] = holding["annual_income"]
            # A fund outside the calendar's view (one entered directly on
            # Owner, folded in above) keeps its stored estimate.
            if holding["ticker"] in by_ticker:
                holding["annual_income"] = float(by_ticker[holding["ticker"]])
        snapshot["holdings"].sort(key=lambda row: (-row["annual_income"], -row["value"], row["ticker"]))
        snapshot["trailing_annual_income"] = snapshot["annual_income"]
        snapshot["annual_income"] = round(sum(h["annual_income"] for h in snapshot["holdings"]), 2)
        snapshot["income_basis"] = "calendar"
    return snapshot


def _shear_group_account_aliases(account_name, account_number=None):
    tokens = [
        tok for tok in _normalize_account_tokens(account_name)
        if tok and tok not in _ACCOUNT_MATCH_IGNORED_TOKENS
    ]
    aliases = set()
    if tokens:
        aliases.add("".join(tokens))
        first_token = tokens[0]
        last_token = tokens[-1]
        if len(tokens) >= 2:
            aliases.add(f"{first_token}{last_token}")
            aliases.add(f"{last_token}{first_token}")
            aliases.add(f"{first_token}{last_token[:1]}")
            aliases.add(f"{last_token[:1]}{first_token}")
            aliases.add(f"{last_token}{first_token[:1]}")
            aliases.add(f"{first_token[:1]}{last_token}")
    account_number = re.sub(r"\D+", "", str(account_number or ""))
    if account_number:
        aliases.add(account_number)
        if len(account_number) > 4:
            aliases.add(account_number[-4:])
    return {alias for alias in aliases if alias}


def _shear_group_account_matches_profile(profile_name, account_name, account_number):
    profile_tokens = _normalize_account_tokens(profile_name)
    profile_compact = "".join(profile_tokens)
    profile_digits = re.sub(r"\D+", "", profile_name or "")
    for alias in _shear_group_account_aliases(account_name, account_number):
        if alias.isdigit():
            if alias and alias in profile_digits:
                return True
            continue
        if alias in profile_tokens or alias in profile_compact:
            return True
    return False


# -- Broker All-Accounts imports ---------------------------------------------
# Schwab and Fidelity export combined positions; Shear Group exports combined
# positions and activity. Each account is routed to its own portfolio, and the
# confirmed routing is remembered for the next file.
_SCHWAB_ACCOUNT_MAP_SETTING = "schwab_account_profile_map"
_FIDELITY_ACCOUNT_MAP_SETTING = "fidelity_account_profile_map"
_SHEAR_GROUP_ACCOUNT_MAP_SETTING = "shear_group_account_profile_map"

_MULTI_ACCOUNT_BROKER_CONFIG = {
    "schwab": {
        "label": "Charles Schwab",
        "fallback_account_name": "Schwab Account",
        "map_setting": _SCHWAB_ACCOUNT_MAP_SETTING,
    },
    "fidelity": {
        "label": "Fidelity",
        "fallback_account_name": "Fidelity Account",
        "map_setting": _FIDELITY_ACCOUNT_MAP_SETTING,
    },
    "shear_group": {
        "label": "Shear Group",
        "fallback_account_name": "Shear Group Account",
        "map_setting": _SHEAR_GROUP_ACCOUNT_MAP_SETTING,
    },
}

# Below this, a name overlap is too thin to route an account on its own.
_MULTI_ACCOUNT_MATCH_MIN_SCORE = 0.3


def _multi_account_key(account, broker_source):
    """Stable key for one account, preferring the broker's account number."""
    number = re.sub(r"\W+", "", str(account.get("account_number") or ""))
    if broker_source == "shear_group" and number:
        number = number[-4:]
    # Redacted Fidelity samples often replace every number with only x's. That
    # placeholder cannot distinguish accounts, so fall back to the account name.
    if number and not (
        broker_source == "fidelity" and set(number.casefold()).issubset({"x"})
    ):
        return f"num:{number}"
    return "label:" + str(account.get("account_label") or "").strip().lower()


def _load_multi_account_map(conn, broker_source):
    """Return the saved {account key: profile id} routing."""
    config = _MULTI_ACCOUNT_BROKER_CONFIG[broker_source]
    try:
        row = conn.execute(
            "SELECT value FROM settings WHERE key = ?",
            (config["map_setting"],),
        ).fetchone()
    except sqlite3.OperationalError:
        return {}
    if not row:
        return {}
    raw = row["value"] if isinstance(row, dict) else row[0]
    try:
        stored = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    if not isinstance(stored, dict):
        return {}
    cleaned = {}
    for key, value in stored.items():
        try:
            cleaned[str(key)] = int(value)
        except (TypeError, ValueError):
            continue
    return cleaned


def _save_multi_account_map(conn, broker_source, mapping):
    """Remember a confirmed routing so the next export maps itself."""
    if not mapping:
        return
    config = _MULTI_ACCOUNT_BROKER_CONFIG[broker_source]
    stored = _load_multi_account_map(conn, broker_source)
    stored.update({str(key): int(pid) for key, pid in mapping.items() if pid})
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
        (config["map_setting"], json.dumps(stored)),
    )


def _multi_account_import_target_profiles(conn, broker_source):
    """Portfolios one broker account may be imported into."""
    rows = conn.execute(
        "SELECT id, name, broker_source FROM profiles "
        "ORDER BY COALESCE(display_order, id), id"
    ).fetchall()
    candidates = []
    for row in rows:
        pid = row["id"] if isinstance(row, dict) else row[0]
        name = row["name"] if isinstance(row, dict) else row[1]
        broker = _normalize_broker_source(
            row["broker_source"] if isinstance(row, dict) else row[2]
        )
        # A portfolio pinned to another broker rejects this import anyway.
        if broker and broker != broker_source:
            continue
        # Owner is always a virtual destination. Every account block belongs in
        # a regular broker portfolio, including the very first account imported
        # into a new database.
        if pid == 1:
            continue
        candidates.append({"id": pid, "name": name, "broker_source": broker})
    return candidates


def _multi_account_match_score(account, profile_name, broker_source=None):
    """Score how well one file account block matches a portfolio name."""
    if broker_source == "shear_group" and _shear_group_account_matches_profile(
        profile_name,
        account.get("account_name") or account.get("account_label"),
        account.get("account_number"),
    ):
        return 1.0

    account_tokens = {
        tok for tok in _normalize_account_tokens(account.get("account_name"))
        if tok not in _ACCOUNT_MATCH_IGNORED_TOKENS
    }
    profile_tokens = {
        tok for tok in _normalize_account_tokens(profile_name)
        if tok not in _ACCOUNT_MATCH_IGNORED_TOKENS
    }
    if not account_tokens or not profile_tokens:
        return 0.0

    # A portfolio named with the masked account number is unambiguous.
    number = re.sub(r"\D+", "", str(account.get("account_number") or ""))
    profile_digits = re.sub(r"\D+", "", profile_name or "")
    if len(number) >= 3 and number in profile_digits:
        return 1.0

    if "".join(sorted(account_tokens)) == "".join(sorted(profile_tokens)):
        return 1.0

    overlap = account_tokens & profile_tokens
    if not overlap:
        return 0.0
    return len(overlap) / len(account_tokens | profile_tokens)


def _suggest_multi_account_profiles(accounts, conn, broker_source):
    """Pick a target portfolio per account block; returns (suggestions, candidates).

    A saved routing wins outright. The rest are matched on name, best score
    first, and a portfolio is only ever claimed by one account.
    """
    candidates = _multi_account_import_target_profiles(conn, broker_source)
    valid_ids = {candidate["id"] for candidate in candidates}
    saved = _load_multi_account_map(conn, broker_source)

    suggestions = {}
    taken = set()

    for account in accounts:
        key = _multi_account_key(account, broker_source)
        pid = saved.get(key)
        if pid in valid_ids and pid not in taken:
            suggestions[key] = {"profile_id": pid, "reason": "saved_mapping"}
            taken.add(pid)

    scored = []
    for account in accounts:
        key = _multi_account_key(account, broker_source)
        if key in suggestions:
            continue
        for candidate in candidates:
            score = _multi_account_match_score(account, candidate["name"], broker_source)
            if score >= _MULTI_ACCOUNT_MATCH_MIN_SCORE:
                scored.append((score, key, candidate["id"]))

    scored.sort(key=lambda item: (-item[0], item[1], item[2]))
    for score, key, pid in scored:
        if key in suggestions or pid in taken:
            continue
        # Two accounts can share a nickname ("Individual", "Joint"). When two
        # still-unrouted accounts tie for the same portfolio, neither is routed:
        # guessing would quietly load one account's holdings over the other's.
        tied = any(
            other_pid == pid
            and other_score == score
            and other_key != key
            and other_key not in suggestions
            for other_score, other_key, other_pid in scored
        )
        if tied:
            continue
        suggestions[key] = {
            "profile_id": pid,
            "reason": "name_match",
            "score": round(score, 3),
        }
        taken.add(pid)

    return suggestions, candidates


def _multi_account_new_profile_name(account, taken_names, broker_source):
    """A readable portfolio name for an account block that has no home yet."""
    base = re.sub(r"[_\s]+", " ", str(account.get("account_name") or "")).strip()
    if not base:
        fallback = _MULTI_ACCOUNT_BROKER_CONFIG[broker_source]["fallback_account_name"]
        base = str(account.get("account_label") or fallback).strip()
    if base.islower():
        base = base[0].upper() + base[1:]

    lowered = {str(name or "").strip().lower() for name in taken_names}
    if base.lower() not in lowered:
        return base

    # Two accounts can share a nickname; the masked number tells them apart.
    number = re.sub(r"\D+", "", str(account.get("account_number") or ""))
    if number and f"{base} {number}".lower() not in lowered:
        return f"{base} {number}"
    suffix = 2
    while f"{base} {suffix}".lower() in lowered:
        suffix += 1
    return f"{base} {suffix}"


def _create_multi_account_import_profile(conn, name, broker_source):
    """Create a broker portfolio to receive one account from the file."""
    next_order = conn.execute(
        "SELECT COALESCE(MAX(display_order), 0) + 1 AS next_order FROM profiles"
    ).fetchone()["next_order"]
    cur = conn.execute(
        "INSERT INTO profiles (name, broker_source, include_in_owner, display_order) "
        "VALUES (?, ?, 0, ?)",
        (name, broker_source, next_order),
    )
    conn.commit()
    return cur.lastrowid


def _flask_result_parts(result):
    """Unpack an import helper's return value into (payload, status)."""
    status = 200
    if isinstance(result, tuple):
        result, status = result[0], (result[1] if len(result) > 1 else 200)
    payload = result.get_json(silent=True) if hasattr(result, "get_json") else result
    return (payload if isinstance(payload, dict) else {}), status


def _merge_import_positions_by_ticker(positions):
    merged = {}
    for pos in positions:
        ticker = pos["ticker"]
        if ticker not in merged:
            merged[ticker] = dict(pos)
            continue

        existing = merged[ticker]
        total_qty = (existing.get("quantity") or 0) + (pos.get("quantity") or 0)
        total_purchase = (existing.get("purchase_value") or 0) + (pos.get("purchase_value") or 0)
        total_current = (existing.get("current_value") or 0) + (pos.get("current_value") or 0)
        total_gain = (existing.get("gain_or_loss") or 0) + (pos.get("gain_or_loss") or 0)

        existing["quantity"] = total_qty
        existing["purchase_value"] = round(total_purchase, 2)
        existing["current_value"] = round(total_current, 2)
        existing["gain_or_loss"] = round(total_gain, 2)
        existing["cost_per_share"] = round(total_purchase / total_qty, 4) if total_qty else 0
        existing["current_price"] = pos.get("current_price") or existing.get("current_price") or 0
        if not existing.get("description"):
            existing["description"] = pos.get("description") or ""
        if not existing.get("asset_type"):
            existing["asset_type"] = pos.get("asset_type") or ""
    return list(merged.values())


def _strip_shear_group_account_fields(items):
    for item in items or []:
        item.pop("_account_label", None)
        item.pop("_account_name", None)
        item.pop("_account_number", None)


def _load_investment_tickers(conn, settings_key):
    row = conn.execute("SELECT value FROM settings WHERE key = ?", (settings_key,)).fetchone()
    try:
        saved = json.loads(row["value"]) if row and row["value"] else {}
    except ValueError:
        saved = {}
    return saved if isinstance(saved, dict) else {}


def _load_401k_investment_tickers(conn):
    return _load_investment_tickers(conn, _app.FIDELITY_401K_TICKERS_KEY)


# Toronto symbols whose US listing is spelled differently. Only a suggestion:
# it is offered when Yahoo's price for it agrees with RBC's price in USD.
_RBC_US_LISTING_HINTS = {
    "CCO": "CCJ", "CNR": "CNI", "T": "TU", "K": "KGC", "PPL": "PBA", "ABX": "B",
    "TECK.B": "TECK", "RCI.B": "RCI", "GIB.A": "GIB", "PEY": "PEYUF",
    "ATD": "ANCTF", "CSU": "CNSWF", "CTC.A": "CDNAF", "EMA": "EMRAF",
    "POW": "PWCDF", "GWO": "GWLIF", "IFC": "IFCZF", "L": "LBLCF", "NA": "NTIOF",
    "KEY": "KEYUF", "TOU": "TRMLF", "ARX": "AETUF", "MRU": "MTRAF", "DOL": "DLMAF",
    "WN": "WNGRF", "CU": "CDUAF", "H": "HRNNF",
}
# Interlisted shares trade within a percent or two of each other once
# converted; a different security that happens to share the symbol does not.
_RBC_PRICE_TOLERANCE = 0.04


def _latest_closes(symbols):
    """{symbol: last close} from one batch download; unpriced symbols are absent."""
    symbols = sorted({str(s or "").strip().upper() for s in symbols if s})
    if not symbols:
        return {}
    try:
        # Yahoo's batch downloads drop a symbol now and then; the retry asks
        # again for just the ones that came back empty.
        frame = _app._chunked_yf_download(symbols, period="5d", progress=False, auto_adjust=False)
    except Exception:
        return {}
    if frame is None or getattr(frame, "empty", True):
        return {}
    columns = frame.columns
    if isinstance(columns, pd.MultiIndex):
        if "Close" in columns.get_level_values(0):
            close = frame["Close"]
        elif "Close" in columns.get_level_values(-1):
            close = frame.xs("Close", axis=1, level=-1)
        else:
            return {}
    elif "Close" in columns and len(symbols) == 1:
        close = frame[["Close"]].rename(columns={"Close": symbols[0]})
    else:
        return {}
    out = {}
    for symbol in close.columns:
        series = pd.to_numeric(close[symbol], errors="coerce").dropna()
        if len(series):
            out[str(symbol).upper()] = float(series.iloc[-1])
    return out


def _stored_usd_per_cad():
    stored = _app._fx_settings()
    rate = _app._valid_fx_rate(stored.get("usd_cad_manual_rate")) or _app._valid_fx_rate(stored.get("usd_cad_rate"))
    return (1.0 / rate) if rate else None


def _rbc_toronto_symbol(key):
    """Yahoo's spelling of a Toronto listing: RCI.B -> RCI-B.TO."""
    return key.replace(".", "-") + ".TO"


def _usd_per_cad_by_date(dates):
    """({date: USD per CAD}, source) for each ISO date, from Yahoo's daily USD/CAD.

    Each date takes the last close on or before it (a weekend dividend uses
    Friday's rate). Without Yahoo, the USD/CAD rate saved in Settings is used
    for every date; without that either, the import cannot convert.
    """
    dates = sorted(set(dates))
    rates = {}
    if dates:
        start = datetime.date.fromisoformat(dates[0]) - datetime.timedelta(days=10)
        end = datetime.date.fromisoformat(dates[-1]) + datetime.timedelta(days=2)
        try:
            frame = _app._chunked_yf_download(
                ["CAD=X"], start=start.isoformat(), end=end.isoformat(),
                progress=False, auto_adjust=False, retry_missing=False,
            )
        except Exception:
            frame = None
        close = _app._yf_close_series(frame, "CAD=X")
        if close is not None:
            close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
            close = close[close.map(lambda rate: _app._valid_fx_rate(rate) is not None)]
        if close is not None and len(close):
            for day in dates:
                stamp = pd.Timestamp(day)
                prior = close[close.index <= stamp]
                cad_per_usd = float(prior.iloc[-1]) if len(prior) else float(close.iloc[0])
                rates[day] = 1.0 / cad_per_usd
            return rates, "Yahoo's daily USD/CAD rate on each date"
    fallback = _stored_usd_per_cad()
    if fallback:
        return {day: fallback for day in dates}, "your saved USD/CAD rate (Yahoo's history was unavailable)"
    raise ValueError(
        "Could not load USD/CAD exchange rates from Yahoo, and no USD/CAD rate is saved. "
        "Set one in Settings, then import again."
    )


# Facts about the SECURITY rather than about one account's lot. Two accounts
# holding the same ticker cannot legitimately disagree about how often the fund
# distributes or what it is called, so an edit to any of these belongs to every
# row for that ticker.
_SECURITY_LEVEL_HOLDING_FIELDS = (
    "description",
    "classification_type",
    "div_frequency",
    "ex_div_date",
    "div_pay_date",
)


def _holding_payload_subcategory_id(conn, profile_id, category_id, data):
    """Resolve an existing subcategory id from a holdings create/update payload.

    Subcategories are created on the Categories screen. Holdings can only assign
    ones that already belong to the chosen parent category.
    """
    if category_id is None:
        return None

    raw_id = data.get("subcategory_id")
    if raw_id in ("", None):
        sub_name = str(data.get("subcategory") or "").strip()
        if not sub_name:
            return None
        row = conn.execute(
            "SELECT id FROM subcategories "
            "WHERE category_id = ? AND profile_id = ? AND lower(name) = lower(?) "
            "ORDER BY id LIMIT 1",
            (category_id, profile_id, sub_name),
        ).fetchone()
        return int(row["id"]) if row else None

    try:
        subcategory_id = int(raw_id)
    except (TypeError, ValueError):
        return None

    owner = conn.execute(
        "SELECT category_id FROM subcategories WHERE id = ? AND profile_id = ?",
        (subcategory_id, profile_id),
    ).fetchone()
    if owner and int(owner["category_id"]) == int(category_id):
        return subcategory_id
    # An aggregate lists each combined sub-category under one member account's
    # id (_combined_category_view); the account being edited keeps its own
    # sub-category of the same name.
    named = conn.execute("SELECT name FROM subcategories WHERE id = ?", (subcategory_id,)).fetchone()
    if not named:
        return None
    row = conn.execute(
        "SELECT id FROM subcategories "
        "WHERE category_id = ? AND profile_id = ? AND lower(name) = lower(?) "
        "ORDER BY id LIMIT 1",
        (category_id, profile_id, named["name"]),
    ).fetchone()
    return int(row["id"]) if row else None


def _calc_dividend_growth_batch(tickers):
    """Calculate 3-year and 5-year dividend growth rates for a list of tickers.
    Returns dict of ticker -> {"div_growth_3y": float|None, "div_growth_5y": float|None}.
    Uses yfinance Ticker.dividends for accurate per-share dividend history.
    Compares annual per-share dividends (excluding current partial year).
    """
    import yfinance as yf
    import warnings
    import datetime
    warnings.filterwarnings("ignore")

    result = {t: {"div_growth_3y": None, "div_growth_5y": None} for t in tickers}
    if not tickers:
        return result

    current_year = datetime.date.today().year

    for t in tickers:
        try:
            divs = _app._yf_ticker(t).dividends
            if divs is None or len(divs) < 2:
                continue
            divs = divs[divs > 0]
            divs.index = pd.to_datetime(divs.index)
            # Exclude current partial year
            divs = divs[divs.index.year < current_year]
            if len(divs) < 2:
                continue

            yearly = divs.resample("YE").sum()
            yearly = yearly[yearly > 0]
            if len(yearly) < 2:
                continue

            recent = float(yearly.iloc[-1])

            if len(yearly) >= 4:
                past_3 = float(yearly.iloc[-4])
                if past_3 > 0:
                    result[t]["div_growth_3y"] = round(((recent / past_3) ** (1 / 3) - 1) * 100, 2)

            if len(yearly) >= 6:
                past_5 = float(yearly.iloc[-6])
                if past_5 > 0:
                    result[t]["div_growth_5y"] = round(((recent / past_5) ** (1 / 5) - 1) * 100, 2)
        except Exception:
            continue

    return result


@_route("/api/holdings/dividend-growth", methods=["GET"])
def holdings_dividend_growth():
    """Return cached 3-year and 5-year dividend growth for requested holdings."""
    raw_tickers = request.args.get("tickers", "")
    if raw_tickers:
        tickers = sorted({
            t.strip().upper()
            for t in raw_tickers.split(",")
            if t and t.strip()
        })
    else:
        _, pids = _app.get_profile_filter()
        conn = _app.get_connection()
        try:
            placeholders = ",".join("?" * len(pids))
            rows = conn.execute(
                f"""SELECT DISTINCT ticker
                    FROM all_account_info
                    WHERE profile_id IN ({placeholders})
                      AND COALESCE(quantity, 0) > 1e-9
                    ORDER BY ticker""",
                pids,
            ).fetchall()
            tickers = []
            for row in rows:
                ticker = row["ticker"] if isinstance(row, dict) else row[0]
                ticker = (ticker or "").strip().upper()
                if ticker:
                    tickers.append(ticker)
        finally:
            conn.close()

    tickers = [t for t in tickers if t][:250]
    now = time.time()
    growth = {}
    missing = []
    yahoo_to_ticker = {}

    for ticker in tickers:
        cached = _app._DIVIDEND_GROWTH_CACHE.get(ticker)
        if cached and now - cached.get("ts", 0) < _app._DIVIDEND_GROWTH_TTL_SEC:
            growth[ticker] = cached.get("value") or {"div_growth_3y": None, "div_growth_5y": None}
            continue
        yahoo_symbol = _app._yahoo_symbol_for_ticker(ticker)
        yahoo_to_ticker[yahoo_symbol] = ticker
        missing.append(yahoo_symbol)

    if missing:
        fetched = _calc_dividend_growth_batch(missing)
        for yahoo_symbol in missing:
            ticker = yahoo_to_ticker.get(yahoo_symbol, yahoo_symbol)
            value = fetched.get(yahoo_symbol) or {"div_growth_3y": None, "div_growth_5y": None}
            _app._DIVIDEND_GROWTH_CACHE[ticker] = {"ts": now, "value": value}
            growth[ticker] = value

    return jsonify({"growth": growth})


def _reconcile_owner_rollup(conn):
    """Body of _auto_reconcile_owner, on a connection the caller closes."""
    from datetime import date as _date

    owner_id = 1

    # New databases keep an inactive compatibility row at profile 1 until the
    # user explicitly creates Owner. Normal broker imports must never wake or
    # populate that hidden row.
    if not _app._owner_profile_is_active(conn):
        return

    # Get all non-Owner profiles that are marked for inclusion
    rows = conn.execute("SELECT id FROM profiles WHERE id != ? AND include_in_owner = 1", (owner_id,)).fetchall()
    source_ids = [r["id"] if isinstance(r, dict) else r[0] for r in rows]
    if not source_ids:
        # No members does not mean the data is disposable: legacy single-account
        # installations can store all holdings in Owner without a broker tag.
        # Clear only a snapshot that this reconciliation actually produced.
        rollup_snapshot = conn.execute(
            "SELECT 1 FROM settings WHERE key = 'owner_rollup_snapshot' AND value = 'true'"
        ).fetchone()
        if rollup_snapshot:
            _app._clear_profile_data(conn, owner_id)
            conn.execute("DELETE FROM settings WHERE key = 'owner_rollup_snapshot'")
            conn.commit()
        return

    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES ('owner_rollup_snapshot', 'true')"
    )
    placeholders = ",".join("?" * len(source_ids))

    # Aggregate holdings from source portfolios
    agg_rows = conn.execute(f"""
        SELECT
            ticker,
            MAX(description) as description,
            MAX(classification_type) as classification_type,
            SUM(quantity) as quantity,
            CASE WHEN SUM(quantity) > 0 THEN SUM(purchase_value) / SUM(quantity) ELSE 0 END as price_paid,
            MAX(current_price) as current_price,
            SUM(purchase_value) as purchase_value,
            CASE WHEN SUM(quantity) > 0 THEN SUM(COALESCE(original_purchase_value, purchase_value)) / SUM(quantity) ELSE 0 END as original_price_paid,
            SUM(COALESCE(original_purchase_value, purchase_value)) as original_purchase_value,
            CASE WHEN SUM(quantity) > 0 THEN SUM(COALESCE(broker_purchase_value, purchase_value)) / SUM(quantity) ELSE 0 END as broker_price_paid,
            SUM(COALESCE(broker_purchase_value, purchase_value)) as broker_purchase_value,
            SUM(current_value) as current_value,
            SUM(gain_or_loss) as gain_or_loss,
            CASE WHEN SUM(purchase_value) > 0 THEN SUM(gain_or_loss) / SUM(purchase_value) ELSE 0 END as gain_or_loss_percentage,
            CASE WHEN SUM(purchase_value) > 0 THEN SUM(gain_or_loss) / SUM(purchase_value) ELSE 0 END as percent_change,
            MAX(div_frequency) as div_frequency,
            MAX(reinvest) as reinvest,
            MAX(ex_div_date) as ex_div_date,
            MAX(div_pay_date) as div_pay_date,
            MAX(div) as div,
            SUM(dividend_paid) as dividend_paid,
            SUM(estim_payment_per_year) as estim_payment_per_year,
            SUM(approx_monthly_income) as approx_monthly_income,
            CASE WHEN SUM(purchase_value) > 0
                 THEN SUM(estim_payment_per_year) / SUM(purchase_value)
                 ELSE 0 END as annual_yield_on_cost,
            CASE WHEN SUM(current_value) > 0
                 THEN SUM(estim_payment_per_year) / SUM(current_value)
                 ELSE 0 END as current_annual_yield,
            SUM(withdraw_8pct_cost_annually) as withdraw_8pct_cost_annually,
            SUM(withdraw_8pct_per_month) as withdraw_8pct_per_month,
            SUM(cash_not_reinvested) as cash_not_reinvested,
            SUM(total_cash_reinvested) as total_cash_reinvested,
            SUM(shares_bought_from_dividend) as shares_bought_from_dividend,
            SUM(shares_bought_in_year) as shares_bought_in_year,
            SUM(shares_in_month) as shares_in_month,
            MIN(purchase_date) as purchase_date
        FROM all_account_info
        WHERE profile_id IN ({placeholders})
        GROUP BY ticker
    """, source_ids).fetchall()

    agg_map = {r["ticker"]: dict(r) for r in agg_rows}

    owner_rows = conn.execute(
        "SELECT ticker FROM all_account_info WHERE profile_id = ?", (owner_id,)
    ).fetchall()
    owner_tickers = {r["ticker"] for r in owner_rows}

    # Sync these fields from sub-profiles. The payout history fields (ytd_divs,
    # total_divs_received, paid_for_itself, current_month_income) are refreshed
    # separately below, once the positions are in place.
    sync_fields = [
        "description", "classification_type", "quantity", "price_paid",
        "current_price", "purchase_value", "original_price_paid", "original_purchase_value",
        "broker_price_paid", "broker_purchase_value", "current_value", "gain_or_loss",
        "gain_or_loss_percentage", "percent_change", "div_frequency", "reinvest",
        "ex_div_date", "div_pay_date", "div", "dividend_paid",
        "estim_payment_per_year", "approx_monthly_income",
        "annual_yield_on_cost", "current_annual_yield",
        "withdraw_8pct_cost_annually", "withdraw_8pct_per_month",
        "cash_not_reinvested", "total_cash_reinvested",
        "shares_bought_from_dividend", "shares_bought_in_year", "shares_in_month",
        "purchase_date",
    ]

    for ticker, agg in agg_map.items():
        if ticker in owner_tickers:
            sets = [f"{f} = ?" for f in sync_fields] + ["import_date = ?"]
            vals = [agg.get(f) for f in sync_fields] + [_date.today().isoformat(), ticker, owner_id]
            conn.execute(
                f"UPDATE all_account_info SET {', '.join(sets)} WHERE ticker = ? AND profile_id = ?",
                vals,
            )
        else:
            cols = ["ticker", "profile_id", "import_date"] + sync_fields
            vals = [ticker, owner_id, _date.today().isoformat()] + [agg.get(f) for f in sync_fields]
            ph = ",".join("?" * len(cols))
            conn.execute(f"INSERT INTO all_account_info ({', '.join(cols)}) VALUES ({ph})", vals)

    # Remove tickers from Owner that no longer exist in any sub-portfolio
    for ticker in owner_tickers - set(agg_map.keys()):
        conn.execute(
            "DELETE FROM all_account_info WHERE ticker = ? AND profile_id = ?",
            (ticker, owner_id),
        )

    # Payout history used to be left as Owner had it, because member accounts
    # did not track it. They do now, and nothing else writes Owner's copy while
    # it is a rollup, so it froze at whatever it held when the ticker first
    # reached Owner: ARCC read $197.67 of dividends against $3,360.69 across
    # the three accounts holding it. Every screen that reads the stored figure
    # for Owner (Dividend Analysis, the dividends list) showed that.
    _app._sync_owner_dividend_actuals_from_sources(conn, source_ids, owner_id, only_tracked=True)

    # The field sync copies MAX(reinvest) but not the DRIP share count for a
    # ticker only some accounts reinvest; keep both in step.
    _app._sync_owner_drip_flags(conn)

    conn.commit()

    # Refresh derived tables for Owner
    _app.populate_holdings(owner_id)
    _app.populate_dividends(owner_id)
    _app.populate_income_tracking(owner_id)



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

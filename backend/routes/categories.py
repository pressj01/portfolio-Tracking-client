"""Categories

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import jsonify
from flask import request
import sqlite3

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator




def _subcategory_parent_column(conn):
    """parent_id, or NULL for a test fixture's hand-built pre-nesting table."""
    return "parent_id" if "parent_id" in _app._table_columns(conn, "subcategories") else "NULL"


def _subcategory_tree_order(rows):
    """Sub-categories in tree order: each one followed by everything nested
    under it, siblings by (sort_order, name). Each dict gains 'parent_id' and
    'depth' (0 = directly under the category). A row whose parent is missing,
    in another category, or part of a cycle is treated as top level, so a
    damaged tree still lists every row exactly once.
    """
    items = [dict(r) for r in rows]
    by_id = {item["id"]: item for item in items}
    children = {}
    for item in items:
        parent = by_id.get(item.get("parent_id"))
        if parent is None or parent.get("category_id") != item.get("category_id"):
            item["parent_id"] = None
        children.setdefault((item.get("category_id"), item["parent_id"]), []).append(item)
    sort_key = lambda s: (s.get("sort_order") or 0, str(s.get("name") or "").lower(), s["id"])
    for siblings in children.values():
        siblings.sort(key=sort_key)

    ordered, seen = [], set()

    def visit(item, depth):
        if item["id"] in seen:
            return
        seen.add(item["id"])
        item["depth"] = depth
        ordered.append(item)
        for child in children.get((item.get("category_id"), item["id"]), []):
            visit(child, depth + 1)

    roots = sorted(
        (item for item in items if item["parent_id"] is None),
        key=lambda s: (s.get("category_id") or 0, *sort_key(s)),
    )
    for root in roots:
        visit(root, 0)
    # Anything left was only reachable through a cycle: list it at the top.
    for item in sorted(items, key=sort_key):
        if item["id"] not in seen:
            item["parent_id"] = None
            visit(item, 0)
    return ordered


def _subcategory_rows(conn, profile_ids, columns="id, category_id, name"):
    """All sub-categories for these profiles, in tree order with depth."""
    if not profile_ids:
        return []
    ph = ",".join("?" * len(profile_ids))
    has_sort = "sort_order" in _app._table_columns(conn, "subcategories")
    rows = conn.execute(
        f"SELECT {columns}, {_subcategory_parent_column(conn)} AS parent_id"
        f"{', sort_order' if has_sort and 'sort_order' not in columns else ''} "
        f"FROM subcategories WHERE profile_id IN ({ph})",
        list(profile_ids),
    ).fetchall()
    return _subcategory_tree_order(rows)


def _subcategory_path_keys(conn, profile_ids, cat_name_by_id):
    """{profile_id: ["Category›Sub›Nested", ...]} — every sub-category keyed
    by its full path of names."""
    by_profile = {}
    if not profile_ids:
        return by_profile
    ph = ",".join("?" * len(profile_ids))
    rows = conn.execute(
        f"SELECT id, category_id, name, profile_id, {_subcategory_parent_column(conn)} AS parent_id "
        f"FROM subcategories WHERE profile_id IN ({ph})",
        list(profile_ids),
    ).fetchall()
    ordered = _subcategory_tree_order(rows)
    names_by_id = {s["id"]: s for s in ordered}
    for s in ordered:
        parts, node, guard = [], s, 0
        while node is not None and guard < 1000:
            parts.append(node["name"])
            node = names_by_id.get(node["parent_id"]) if node["parent_id"] is not None else None
            guard += 1
        cat_name = cat_name_by_id.get(s["category_id"], "")
        by_profile.setdefault(s["profile_id"], []).append("›".join([cat_name, *reversed(parts)]))
    return by_profile


def _account_category_view(conn, profile_id):
    """One account's categories, active holdings, assignments and sub-categories.

    Seeds the account's categories from its holdings' classification types
    on its first visit. Returns (categories, holdings, assignments,
    subcategories_by_category), the inputs categories_data builds from.
    """
    # Auto-seed categories from classification_type on a profile's first visit.
    # The marker is what makes this one-time: gated on the row count alone,
    # deleting every category silently rebuilt them on the very next load.
    seed_key = f"categories_seeded_{profile_id}"
    already_seeded = conn.execute(
        "SELECT 1 FROM settings WHERE key = ?", (seed_key,)
    ).fetchone() is not None

    cat_count = conn.execute(
        "SELECT COUNT(*) as c FROM categories WHERE profile_id = ?", (profile_id,)
    ).fetchone()["c"]

    if cat_count == 0 and not already_seeded:
        types = conn.execute(
            "SELECT DISTINCT classification_type FROM all_account_info WHERE profile_id = ? AND classification_type IS NOT NULL",
            (profile_id,),
        ).fetchall()
        for i, row in enumerate(types):
            ct = row["classification_type"]
            name = _app._CLASSIFICATION_NAMES.get(ct, ct)
            conn.execute(
                "INSERT OR IGNORE INTO categories (name, profile_id, sort_order) VALUES (?, ?, ?)",
                (name, profile_id, i),
            )
        conn.commit()
        # Auto-assign tickers to their seeded categories
        cats = conn.execute(
            "SELECT id, name FROM categories WHERE profile_id = ?", (profile_id,)
        ).fetchall()
        name_to_id = {r["name"]: r["id"] for r in cats}
        holdings = conn.execute(
            "SELECT ticker, classification_type FROM all_account_info WHERE profile_id = ?",
            (profile_id,),
        ).fetchall()
        for h in holdings:
            ct = h["classification_type"]
            cat_name = _app._CLASSIFICATION_NAMES.get(ct, ct)
            cat_id = name_to_id.get(cat_name)
            if cat_id:
                conn.execute(
                    "INSERT OR IGNORE INTO ticker_categories (ticker, category_id, profile_id) VALUES (?, ?, ?)",
                    (h["ticker"], cat_id, profile_id),
                )
        conn.commit()
        cat_count = conn.execute(
            "SELECT COUNT(*) as c FROM categories WHERE profile_id = ?", (profile_id,)
        ).fetchone()["c"]

    # Marking only once the profile actually has categories keeps a brand-new
    # account (imported later) eligible for its one seed.
    if cat_count > 0 and not already_seeded:
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, '1')", (seed_key,)
        )
        conn.commit()

    # Fetch categories
    cats = conn.execute(
        "SELECT id, name, target_pct, sort_order FROM categories WHERE profile_id = ? ORDER BY sort_order, name",
        (profile_id,),
    ).fetchall()

    # Fetch active holdings only
    all_holdings = conn.execute(
        """SELECT ticker, description, classification_type, quantity, current_price,
                  current_value, approx_monthly_income,
                  current_annual_yield, div_frequency, nav_erosion_scope, gain_or_loss_percentage
           FROM all_account_info
           WHERE profile_id = ? AND quantity > 0""",
        (profile_id,),
    ).fetchall()

    # Fetch ticker-category assignments
    assignments = conn.execute(
        "SELECT ticker, category_id, subcategory_id FROM ticker_categories WHERE profile_id = ?",
        (profile_id,),
    ).fetchall()
    # Fetch subcategories, nested to any depth, in tree order (each one is
    # followed by the sub-categories inside it).
    subcat_rows = _subcategory_rows(
        conn, [profile_id], columns="id, category_id, name, target_pct, sort_order",
    )
    subcats_by_category = {}
    for s in subcat_rows:
        subcats_by_category.setdefault(s["category_id"], []).append({
            "id": s["id"],
            "name": s["name"],
            "target_pct": s["target_pct"],
            "sort_order": s["sort_order"],
            "parent_id": s["parent_id"],
            "depth": s["depth"],
        })
    return cats, all_holdings, assignments, subcats_by_category


@_route("/api/categories/data", methods=["GET"])
def categories_data():
    """Return categories with assigned tickers, unallocated tickers, and total value.

    On an aggregate, its member accounts' categories are combined by name
    (see _combined_category_view).
    """
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    aggregate_id = _app._request_aggregate_id()
    if aggregate_id is not None:
        cats, all_holdings, assignments, subcats_by_category = _app._combined_category_view(
            conn, _app._get_aggregate_member_profile_ids(conn, aggregate_id),
        )
    else:
        cats, all_holdings, assignments, subcats_by_category = _account_category_view(conn, profile_id)
    total_value = sum(float(h["current_value"] or 0) for h in all_holdings)
    total_monthly_income = sum(float(h["approx_monthly_income"] or 0) for h in all_holdings)
    weekly_value = sum(
        float(h["current_value"] or 0)
        for h in all_holdings
        if str(h["div_frequency"] or "").strip().upper() in {"W", "52", "WEEKLY"}
    )
    weekly_income = sum(
        float(h["approx_monthly_income"] or 0)
        for h in all_holdings
        if str(h["div_frequency"] or "").strip().upper() in {"W", "52", "WEEKLY"}
    )

    # Build response
    holding_map = {h["ticker"]: h for h in all_holdings}
    categories = []
    assigned_tickers = set()
    for cat in cats:
        cat_tickers = []
        for a in assignments:
            if a["category_id"] == cat["id"]:
                t = a["ticker"]
                h = holding_map.get(t)
                if h:
                    h_value = float(h["current_value"] or 0)
                    h_monthly_income = float(h["approx_monthly_income"] or 0)
                    h_freq = str(h["div_frequency"] or "").strip().upper()
                    h_nav_risk = bool(_app._is_nav_erosion_candidate(
                        t,
                        h["description"] or "",
                        h["classification_type"] or "",
                    )) or str(h["nav_erosion_scope"] or "").strip().lower() == "test"
                    cat_tickers.append({
                        "ticker": t,
                        "description": h["description"],
                        "classification_type": h["classification_type"],
                        "quantity": float(h["quantity"] or 0),
                        "current_price": float(h["current_price"] or 0),
                        "current_value": h_value,
                        "monthly_income": h_monthly_income,
                        "current_yield": (h_monthly_income * 12 / h_value * 100) if h_value > 0 else 0,
                        "div_frequency": h["div_frequency"],
                        "weekly": h_freq in {"W", "52", "WEEKLY"},
                        "nav_erosion_scope": h["nav_erosion_scope"] or "auto",
                        "nav_risk": h_nav_risk,
                        "gain_or_loss_percentage": float(h["gain_or_loss_percentage"] or 0),
                        "subcategory_id": a["subcategory_id"],
                    })
                    assigned_tickers.add(t)
        cat_value = sum(t["current_value"] for t in cat_tickers)
        cat_monthly_income = sum(t["monthly_income"] for t in cat_tickers)
        cat_weekly_value = sum(t["current_value"] for t in cat_tickers if t["weekly"])
        cat_weekly_income = sum(t["monthly_income"] for t in cat_tickers if t["weekly"])
        cat_nav_risk_value = sum(t["current_value"] for t in cat_tickers if t["nav_risk"])
        cat_largest_holding_pct = (
            max((t["current_value"] for t in cat_tickers), default=0) / cat_value * 100
            if cat_value > 0 else 0
        )
        cat_income_concentration_pct = (
            max((t["monthly_income"] for t in cat_tickers), default=0) / cat_monthly_income * 100
            if cat_monthly_income > 0 else 0
        )
        weighted_gain_loss = (
            sum(t["gain_or_loss_percentage"] * t["current_value"] for t in cat_tickers) / cat_value
            if cat_value > 0 else 0
        )
        categories.append({
            "id": cat["id"],
            "name": cat["name"],
            "target_pct": cat["target_pct"],
            "sort_order": cat["sort_order"],
            "subcategories": subcats_by_category.get(cat["id"], []),
            "tickers": sorted(cat_tickers, key=lambda x: x["ticker"]),
            "actual_value": cat_value,
            "actual_pct": (cat_value / total_value * 100) if total_value else 0,
            "monthly_income": cat_monthly_income,
            "current_yield": (cat_monthly_income * 12 / cat_value * 100) if cat_value > 0 else 0,
            "weekly_value": cat_weekly_value,
            "weekly_income": cat_weekly_income,
            "weekly_value_pct": (cat_weekly_value / cat_value * 100) if cat_value > 0 else 0,
            "nav_risk_value_pct": (cat_nav_risk_value / cat_value * 100) if cat_value > 0 else 0,
            "nav_risk_count": sum(1 for t in cat_tickers if t["nav_risk"]),
            "largest_holding_pct": cat_largest_holding_pct,
            "income_concentration_pct": cat_income_concentration_pct,
            "weighted_gain_loss_pct": weighted_gain_loss,
        })

    unallocated = []
    for h in all_holdings:
        if h["ticker"] not in assigned_tickers:
            h_value = float(h["current_value"] or 0)
            h_monthly_income = float(h["approx_monthly_income"] or 0)
            h_freq = str(h["div_frequency"] or "").strip().upper()
            h_nav_risk = bool(_app._is_nav_erosion_candidate(
                h["ticker"],
                h["description"] or "",
                h["classification_type"] or "",
            )) or str(h["nav_erosion_scope"] or "").strip().lower() == "test"
            unallocated.append({
                "ticker": h["ticker"],
                "description": h["description"],
                "classification_type": h["classification_type"],
                "quantity": float(h["quantity"] or 0),
                "current_price": float(h["current_price"] or 0),
                "current_value": h_value,
                "monthly_income": h_monthly_income,
                "current_yield": (h_monthly_income * 12 / h_value * 100) if h_value > 0 else 0,
                "div_frequency": h["div_frequency"],
                "weekly": h_freq in {"W", "52", "WEEKLY"},
                "nav_erosion_scope": h["nav_erosion_scope"] or "auto",
                "nav_risk": h_nav_risk,
                "gain_or_loss_percentage": float(h["gain_or_loss_percentage"] or 0),
            })
    unallocated.sort(key=lambda x: x["ticker"])

    conn.close()
    return jsonify({
        "categories": categories,
        "unallocated": unallocated,
        "total_value": total_value,
        "monthly_income": total_monthly_income,
        "portfolio_yield": (total_monthly_income * 12 / total_value * 100) if total_value else 0,
        "weekly_value": weekly_value,
        "weekly_income": weekly_income,
        "weekly_value_pct": (weekly_value / total_value * 100) if total_value else 0,
    })


@_route("/api/categories/owner-target-reference", methods=["GET"])
def owner_target_reference():
    """Return read-only subaccount target weights for the Owner categories page."""
    if _app._request_aggregate_id() is not None or _app.get_profile_id() != 1:
        return jsonify({
            "is_owner": False,
            "profiles": [],
            "rows": [],
            "total_value": 0,
            "weighted_total_pct": None,
        })

    conn = _app.get_connection()
    source_ids = _app._get_owner_source_profile_ids(conn)
    if not source_ids:
        conn.close()
        return jsonify({
            "is_owner": True,
            "profiles": [],
            "rows": [],
            "total_value": 0,
            "weighted_total_pct": None,
        })

    placeholders = ",".join("?" * len(source_ids))
    profile_rows = conn.execute(
        f"SELECT id, name FROM profiles WHERE id IN ({placeholders})",
        source_ids,
    ).fetchall()
    profile_names = {
        int(row["id"]): row["name"]
        for row in profile_rows
    }

    value_rows = conn.execute(
        f"""SELECT profile_id, COALESCE(SUM(current_value), 0) AS total_value
            FROM all_account_info
            WHERE profile_id IN ({placeholders}) AND IFNULL(quantity, 0) > 0
            GROUP BY profile_id""",
        source_ids,
    ).fetchall()
    values_by_profile = {
        int(row["profile_id"]): float(row["total_value"] or 0)
        for row in value_rows
    }

    target_rows = conn.execute(
        f"""SELECT profile_id, name, target_pct, sort_order
            FROM categories
            WHERE profile_id IN ({placeholders})
            ORDER BY sort_order, name""",
        source_ids,
    ).fetchall()
    conn.close()

    targets_by_category = {}
    category_order = {}
    for row in target_rows:
        name = (row["name"] or "").strip()
        if not name:
            continue
        profile_id = int(row["profile_id"])
        target = row["target_pct"]
        targets_by_category.setdefault(name, {})[profile_id] = (
            None if target is None else float(target)
        )
        sort_order = int(row["sort_order"] or 0)
        category_order[name] = min(category_order.get(name, sort_order), sort_order)

    profiles = []
    for pid in source_ids:
        account_targets = [
            targets.get(pid)
            for targets in targets_by_category.values()
            if targets.get(pid) is not None
        ]
        target_total = sum(account_targets)
        profiles.append({
            "id": pid,
            "name": profile_names.get(pid, f"Profile {pid}"),
            "total_value": values_by_profile.get(pid, 0),
            "target_total_pct": target_total,
            "has_targets": target_total > 0.0001,
        })

    total_value = sum(profile["total_value"] for profile in profiles)
    rows = []
    for category in sorted(targets_by_category, key=lambda name: (category_order.get(name, 0), name.lower())):
        targets = targets_by_category[category]
        if not any(target is not None for target in targets.values()):
            continue
        weighted = None
        if total_value > 0:
            weighted = sum(
                values_by_profile.get(pid, 0) * float(targets.get(pid) or 0) / 100
                for pid in source_ids
            ) / total_value * 100
        rows.append({
            "category": category,
            "targets": {str(pid): targets.get(pid) for pid in source_ids},
            "weighted_guide_pct": weighted,
            "missing_profile_ids": [
                pid for pid in source_ids if targets.get(pid) is None
            ],
        })

    weighted_total = None
    if rows and total_value > 0:
        weighted_total = sum(row["weighted_guide_pct"] or 0 for row in rows)

    return jsonify({
        "is_owner": True,
        "profiles": profiles,
        "rows": rows,
        "total_value": total_value,
        "weighted_total_pct": weighted_total,
    })


@_route("/api/categories", methods=["POST"])
def create_category():
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    data = request.get_json()
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400
    target_pct = data.get("target_pct")
    conn = _app.get_connection()
    max_order = conn.execute(
        "SELECT COALESCE(MAX(sort_order), -1) + 1 as n FROM categories WHERE profile_id = ?",
        (profile_id,),
    ).fetchone()["n"]
    try:
        conn.execute(
            "INSERT INTO categories (name, target_pct, profile_id, sort_order) VALUES (?, ?, ?, ?)",
            (name, target_pct, profile_id, max_order),
        )
        conn.commit()
    except Exception:
        conn.close()
        return jsonify({"error": f"Category '{name}' already exists"}), 409
    conn.close()
    return jsonify({"message": f"Category '{name}' created"})


@_route("/api/categories/<int:cat_id>", methods=["PUT"])
def update_category(cat_id):
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    data = request.get_json()
    conn = _app.get_connection()
    sets, vals = [], []
    if "name" in data:
        sets.append("name = ?")
        vals.append(data["name"].strip())
    if "target_pct" in data:
        sets.append("target_pct = ?")
        vals.append(data["target_pct"])
    if not sets:
        conn.close()
        return jsonify({"error": "Nothing to update"}), 400
    vals.extend([cat_id, profile_id])
    try:
        cur = conn.execute(
            f"UPDATE categories SET {', '.join(sets)} WHERE id = ? AND profile_id = ?", vals
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        return jsonify({"error": "Another category in this account already uses that name"}), 409
    updated = cur.rowcount
    conn.close()
    if not updated:
        return jsonify({"error": "Category not found in this account"}), 404
    return jsonify({"message": "Category updated"})


@_route("/api/categories/<int:cat_id>", methods=["DELETE"])
def delete_category(cat_id):
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    conn.execute(
        "DELETE FROM ticker_categories WHERE category_id = ? AND profile_id = ?",
        (cat_id, profile_id),
    )
    conn.execute(
        "DELETE FROM subcategories WHERE category_id = ? AND profile_id = ?",
        (cat_id, profile_id),
    )
    conn.execute(
        "DELETE FROM categories WHERE id = ? AND profile_id = ?",
        (cat_id, profile_id),
    )
    # Deleting is deliberate, so record the profile as seeded: otherwise removing
    # the last category lets categories_data re-seed the whole set straight back.
    conn.execute(
        "INSERT OR REPLACE INTO settings (key, value) VALUES (?, '1')",
        (f"categories_seeded_{profile_id}",),
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Category deleted"})


@_route("/api/categories/assign", methods=["POST"])
def assign_tickers():
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    data = request.get_json() or {}
    category_id = data.get("category_id")
    subcategory_id = data.get("subcategory_id")
    tickers = [
        str(t).strip().upper()
        for t in data.get("tickers", [])
        if str(t or "").strip()
    ]
    try:
        category_id = int(category_id)
        if subcategory_id is not None:
            subcategory_id = int(subcategory_id)
    except (TypeError, ValueError):
        return jsonify({"error": "category_id and subcategory_id must be numeric"}), 400
    if not category_id or not tickers:
        return jsonify({"error": "category_id and tickers required"}), 400
    conn = _app.get_connection()
    category = conn.execute(
        "SELECT id FROM categories WHERE id = ? AND profile_id = ?",
        (category_id, profile_id),
    ).fetchone()
    if not category:
        conn.close()
        return jsonify({"error": "Category not found"}), 404
    # Validate the subcategory belongs to this category, if provided
    if subcategory_id is not None:
        owner = conn.execute(
            "SELECT category_id FROM subcategories WHERE id = ? AND profile_id = ?",
            (subcategory_id, profile_id),
        ).fetchone()
        if not owner or owner["category_id"] != category_id:
            conn.close()
            return jsonify({"error": "Sub-category does not belong to that category"}), 400
    for t in tickers:
        _app._replace_ticker_category(conn, profile_id, t, category_id, subcategory_id)
    conn.commit()
    conn.close()
    return jsonify({"message": f"Assigned {len(tickers)} ticker(s)"})


@_route("/api/categories/unassign", methods=["POST"])
def unassign_tickers():
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    data = request.get_json() or {}
    tickers = [
        str(t).strip().upper()
        for t in data.get("tickers", [])
        if str(t or "").strip()
    ]
    if not tickers:
        return jsonify({"error": "tickers required"}), 400
    conn = _app.get_connection()
    for t in tickers:
        conn.execute(
            "DELETE FROM ticker_categories WHERE ticker = ? AND profile_id = ?",
            (t, profile_id),
        )
    conn.commit()
    conn.close()
    return jsonify({"message": f"Unassigned {len(tickers)} ticker(s)"})


@_route("/api/categories/reorder", methods=["POST"])
def reorder_categories():
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    data = request.get_json()
    order = data.get("order", [])  # list of category IDs in desired order
    conn = _app.get_connection()
    for i, cat_id in enumerate(order):
        conn.execute(
            "UPDATE categories SET sort_order = ? WHERE id = ? AND profile_id = ?",
            (i, cat_id, profile_id),
        )
    conn.commit()
    conn.close()
    return jsonify({"message": "Reordered"})


@_route("/api/categories/<int:cat_id>/subcategories/reorder", methods=["POST"])
def reorder_subcategories(cat_id):
    """Save the order of one category's sub-categories.

    Body: {"order": [sub_id, ...]}. Only sub-categories that belong to this
    category and account are touched; ids from anywhere else are ignored.
    """
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    data = request.get_json(silent=True) or {}
    order = data.get("order")
    if not isinstance(order, list):
        return jsonify({"error": "order must be a list of sub-category ids"}), 400
    try:
        order = [int(sub_id) for sub_id in order]
    except (TypeError, ValueError):
        return jsonify({"error": "order must be a list of sub-category ids"}), 400
    conn = _app.get_connection()
    try:
        parent = conn.execute(
            "SELECT id FROM categories WHERE id = ? AND profile_id = ?",
            (cat_id, profile_id),
        ).fetchone()
        if not parent:
            return jsonify({"error": "Category not found"}), 404
        for i, sub_id in enumerate(order):
            conn.execute(
                "UPDATE subcategories SET sort_order = ? "
                "WHERE id = ? AND category_id = ? AND profile_id = ?",
                (i, sub_id, cat_id, profile_id),
            )
        conn.commit()
    finally:
        conn.close()
    return jsonify({"message": "Reordered"})


@_route("/api/categories/<int:cat_id>/subcategories", methods=["POST"])
def create_subcategory(cat_id):
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    data = request.get_json()
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Name is required"}), 400
    target_pct = data.get("target_pct")
    # parent_id: the sub-category to nest this one inside (omit or null for
    # directly under the category). Nesting has no depth limit.
    parent_id = data.get("parent_id")
    try:
        parent_id = int(parent_id) if parent_id not in (None, "") else None
    except (TypeError, ValueError):
        return jsonify({"error": "parent_id must be a sub-category id"}), 400
    conn = _app.get_connection()
    # Ensure the parent category exists for this profile
    parent = conn.execute(
        "SELECT id FROM categories WHERE id = ? AND profile_id = ?",
        (cat_id, profile_id),
    ).fetchone()
    if not parent:
        conn.close()
        return jsonify({"error": "Category not found"}), 404
    if parent_id is not None:
        parent_sub = conn.execute(
            "SELECT id FROM subcategories WHERE id = ? AND category_id = ? AND profile_id = ?",
            (parent_id, cat_id, profile_id),
        ).fetchone()
        if not parent_sub:
            conn.close()
            return jsonify({"error": "Parent sub-category not found in this category"}), 404
    max_order = conn.execute(
        "SELECT COALESCE(MAX(sort_order), -1) + 1 as n FROM subcategories "
        "WHERE category_id = ? AND profile_id = ? AND parent_id IS ?",
        (cat_id, profile_id, parent_id),
    ).fetchone()["n"]
    try:
        cur = conn.execute(
            "INSERT INTO subcategories (category_id, parent_id, name, target_pct, profile_id, sort_order) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (cat_id, parent_id, name, target_pct, profile_id, max_order),
        )
        new_id = cur.lastrowid
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        where = "inside that sub-category" if parent_id is not None else "in this category"
        return jsonify({"error": f"Sub-category '{name}' already exists {where}"}), 409
    conn.close()
    return jsonify({"message": f"Sub-category '{name}' created", "id": new_id})


@_route("/api/subcategories/<int:sub_id>", methods=["PUT"])
def update_subcategory(sub_id):
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    data = request.get_json()
    conn = _app.get_connection()
    sets, vals = [], []
    if "name" in data:
        name = (data.get("name") or "").strip()
        if not name:
            conn.close()
            return jsonify({"error": "Name is required"}), 400
        sets.append("name = ?")
        vals.append(name)
    if "target_pct" in data:
        sets.append("target_pct = ?")
        vals.append(data["target_pct"])
    if not sets:
        conn.close()
        return jsonify({"error": "Nothing to update"}), 400
    vals.extend([sub_id, profile_id])
    try:
        conn.execute(
            f"UPDATE subcategories SET {', '.join(sets)} WHERE id = ? AND profile_id = ?",
            vals,
        )
        conn.commit()
    except Exception:
        conn.close()
        return jsonify({"error": "A sub-category with that name already exists at this level"}), 409
    conn.close()
    return jsonify({"message": "Sub-category updated"})


@_route("/api/subcategories/<int:sub_id>", methods=["DELETE"])
def delete_subcategory(sub_id):
    """Delete a sub-category and everything nested inside it. Their holdings
    move up one level, to the deleted sub-category's parent (or straight into
    the category when it was at the top), so nothing leaves the category."""
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    profile_id = _app.get_profile_id()
    conn = _app.get_connection()
    try:
        row = conn.execute(
            "SELECT id, parent_id FROM subcategories WHERE id = ? AND profile_id = ?",
            (sub_id, profile_id),
        ).fetchone()
        if not row:
            return jsonify({"message": "Sub-category deleted"})
        branch = _app._expand_subcategory_ids(conn, [profile_id], [sub_id])
        bph = ",".join("?" * len(branch))
        conn.execute(
            f"UPDATE ticker_categories SET subcategory_id = ? "
            f"WHERE profile_id = ? AND subcategory_id IN ({bph})",
            [row["parent_id"], profile_id] + branch,
        )
        conn.execute(
            f"DELETE FROM subcategories WHERE profile_id = ? AND id IN ({bph})",
            [profile_id] + branch,
        )
        conn.commit()
    finally:
        conn.close()
    return jsonify({"message": "Sub-category deleted", "removed": len(branch)})


@_route("/api/categories/copy-targets", methods=["GET"])
def category_copy_targets():
    """Every other account you can copy categories into, with the category and
    sub-category names it already has. Powers the account picker and its
    "already has N of M" badge."""
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    source_id = _app.get_profile_id()
    conn = _app.get_connection()
    profiles = conn.execute(
        "SELECT id, name, include_in_owner FROM profiles WHERE id != ? ORDER BY id",
        (source_id,),
    ).fetchall()
    cat_names_by_profile = {}
    for r in conn.execute("SELECT profile_id, name FROM categories").fetchall():
        cat_names_by_profile.setdefault(r["profile_id"], []).append(r["name"])
    # Sub-categories are keyed by their path, "category › sub › nested sub",
    # so the frontend can tell which of the source's sub-categories a target
    # account is missing without needing that account's ids.
    cat_name_by_id = {
        r["id"]: r["name"] for r in conn.execute("SELECT id, name FROM categories").fetchall()
    }
    all_profile_ids = [r["profile_id"] for r in conn.execute(
        "SELECT DISTINCT profile_id FROM subcategories"
    ).fetchall()]
    sub_keys_by_profile = {}
    for pid, keys in _subcategory_path_keys(conn, all_profile_ids, cat_name_by_id).items():
        sub_keys_by_profile[pid] = keys
    conn.close()
    return jsonify({
        "source_profile_id": source_id,
        "accounts": [
            {
                "id": p["id"],
                "name": p["name"],
                "include_in_owner": bool(p["include_in_owner"]),
                "category_names": cat_names_by_profile.get(p["id"], []),
                "subcategory_keys": sub_keys_by_profile.get(p["id"], []),
            }
            for p in profiles
        ],
    })


@_route("/api/categories/copy-to-accounts", methods=["POST"])
def copy_categories_to_accounts():
    """Copy selected categories (optionally their sub-categories and targets)
    from the current account into any other accounts.

    Strictly additive: a same-named category in a target account is left exactly
    as it is — its target is never rewritten and its sub-categories are never
    deleted; only sub-categories it is missing get added. Ticker→category
    assignments are never touched, so holdings still have to be assigned inside
    each account."""
    aggregate_error = _app._reject_aggregate_category_write()
    if aggregate_error:
        return aggregate_error
    source_id = _app.get_profile_id()
    data = request.get_json() or {}

    def _ints(raw):
        out = []
        for v in raw or []:
            try:
                out.append(int(v))
            except (TypeError, ValueError):
                continue
        return out

    category_ids = _ints(data.get("category_ids"))
    target_ids = _ints(data.get("target_profile_ids"))
    include_subs = bool(data.get("include_subcategories", True))
    include_targets = bool(data.get("include_targets", False))

    if not category_ids:
        return jsonify({"error": "Select at least one category to copy"}), 400
    target_ids = [pid for pid in dict.fromkeys(target_ids) if pid != source_id]
    if not target_ids:
        return jsonify({"error": "Select at least one account to copy into"}), 400

    conn = _app.get_connection()
    cph = ",".join("?" * len(category_ids))
    src_cats = conn.execute(
        f"SELECT id, name, target_pct FROM categories WHERE profile_id = ? AND id IN ({cph}) "
        "ORDER BY sort_order, name",
        [source_id, *category_ids],
    ).fetchall()
    if not src_cats:
        conn.close()
        return jsonify({"error": "No matching categories in this account"}), 404

    src_subs_by_cat = {}
    if include_subs:
        wanted_cats = set(category_ids)
        for s in _subcategory_rows(
            conn, [source_id], columns="id, category_id, name, target_pct, sort_order",
        ):
            if s["category_id"] in wanted_cats:
                src_subs_by_cat.setdefault(s["category_id"], []).append(s)

    tph = ",".join("?" * len(target_ids))
    valid_targets = {
        r["id"]: r["name"]
        for r in conn.execute(
            f"SELECT id, name FROM profiles WHERE id IN ({tph})", target_ids
        ).fetchall()
    }
    if not valid_targets:
        conn.close()
        return jsonify({"error": "No matching accounts"}), 404

    results = []
    cats_created = subs_created = cats_skipped = 0
    for pid in target_ids:
        if pid not in valid_targets:
            continue
        next_sort = conn.execute(
            "SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM categories WHERE profile_id = ?",
            (pid,),
        ).fetchone()["n"]
        acct_cats = acct_subs = acct_skipped = 0
        for sc in src_cats:
            name = (sc["name"] or "").strip()
            if not name:
                continue
            # Case-insensitive: the UNIQUE(name, profile_id) index would happily
            # accept "anchors" next to an existing "Anchors", which is a duplicate
            # bucket from the user's point of view.
            existing = conn.execute(
                "SELECT id FROM categories WHERE name = ? COLLATE NOCASE AND profile_id = ?",
                (name, pid),
            ).fetchone()
            if existing:
                # Leave the account's own category and target alone.
                cat_id = existing["id"]
                acct_skipped += 1
            else:
                cur = conn.execute(
                    "INSERT INTO categories (name, target_pct, profile_id, sort_order) VALUES (?, ?, ?, ?)",
                    (name, sc["target_pct"] if include_targets else None, pid, next_sort),
                )
                cat_id = cur.lastrowid
                next_sort += 1
                acct_cats += 1
            src_subs = [s for s in src_subs_by_cat.get(sc["id"], []) if (s["name"] or "").strip()]
            if not src_subs:
                continue
            # Match level by level: a sub-category is "already there" when the
            # target has the same name under the matching parent. Source rows
            # come in tree order, so a parent is always mapped before its
            # children.
            existing_subs = {}
            next_sort_by_parent = {}
            for r in conn.execute(
                "SELECT id, parent_id, name, sort_order FROM subcategories "
                "WHERE category_id = ? AND profile_id = ?",
                (cat_id, pid),
            ).fetchall():
                existing_subs[(r["parent_id"], (r["name"] or "").strip().lower())] = r["id"]
                next_sort_by_parent[r["parent_id"]] = max(
                    next_sort_by_parent.get(r["parent_id"], 0), int(r["sort_order"] or 0) + 1,
                )
            target_id_for = {}
            for ss in src_subs:
                sub_name = (ss["name"] or "").strip()
                target_parent = target_id_for.get(ss["parent_id"]) if ss["parent_id"] is not None else None
                if ss["parent_id"] is not None and target_parent is None:
                    continue  # its parent couldn't be placed, so neither can it
                key = (target_parent, sub_name.lower())
                if key in existing_subs:
                    # additive only — never re-target an existing sub-category
                    target_id_for[ss["id"]] = existing_subs[key]
                    continue
                sort_order = next_sort_by_parent.get(target_parent, 0)
                cur = conn.execute(
                    "INSERT INTO subcategories (category_id, parent_id, name, target_pct, profile_id, sort_order) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (cat_id, target_parent, sub_name, ss["target_pct"] if include_targets else None, pid, sort_order),
                )
                next_sort_by_parent[target_parent] = sort_order + 1
                target_id_for[ss["id"]] = existing_subs[key] = cur.lastrowid
                acct_subs += 1
        cats_created += acct_cats
        subs_created += acct_subs
        cats_skipped += acct_skipped
        results.append({
            "profile_id": pid,
            "name": valid_targets[pid],
            "categories_created": acct_cats,
            "subcategories_created": acct_subs,
            "categories_skipped": acct_skipped,
        })
    conn.commit()
    conn.close()

    parts = [f"Created {cats_created} categor{'y' if cats_created == 1 else 'ies'}"]
    if include_subs:
        parts.append(f"{subs_created} sub-categor{'y' if subs_created == 1 else 'ies'}")
    msg = " and ".join(parts) + f" across {len(results)} account{'' if len(results) == 1 else 's'}."
    if cats_skipped:
        msg += f" {cats_skipped} already existed and were left unchanged."
    return jsonify({
        "message": msg,
        "accounts": len(results),
        "categories_created": cats_created,
        "subcategories_created": subs_created,
        "categories_skipped": cats_skipped,
        "results": results,
    })


# ── Sync Owner's categories from its accounts ────────────────────────────────

_OWNER_PROFILE_ID = 1


def _category_paths(conn, profile_ids):
    """Each account's categories and sub-categories keyed by their path of
    lower-cased names, e.g. ("metals",) or ("metals", "gold", "miners").

    Returns {profile_id: {"by_key": {key: node}, "order": [key, ...],
    "cat_key": {category_id: key}, "sub_key": {subcategory_id: key}}}. A node
    is {"key", "names", "id", "is_sub", "target", "sort"}. Names match without
    regard to case or surrounding spaces, so "Metals" and " metals" are one
    bucket; the first one met keeps the id.
    """
    out = {
        pid: {"by_key": {}, "order": [], "cat_key": {}, "sub_key": {}}
        for pid in profile_ids
    }
    if not profile_ids:
        return out
    ph = ",".join("?" * len(profile_ids))

    def add(bucket, key, names, row, is_sub):
        node = bucket["by_key"].get(key)
        if node is None:
            node = {
                "key": key,
                "names": names,
                "id": row["id"],
                "is_sub": is_sub,
                "target": None if row["target_pct"] is None else float(row["target_pct"]),
                "sort": int(row["sort_order"] or 0),
            }
            bucket["by_key"][key] = node
            bucket["order"].append(key)
        return node

    for r in conn.execute(
        f"SELECT id, name, target_pct, sort_order, profile_id FROM categories "
        f"WHERE profile_id IN ({ph}) ORDER BY sort_order, name, id",
        list(profile_ids),
    ).fetchall():
        name = (r["name"] or "").strip()
        if not name:
            continue
        bucket = out[r["profile_id"]]
        key = (name.lower(),)
        add(bucket, key, (name,), r, False)
        bucket["cat_key"][r["id"]] = key

    # Tree order puts every parent before the sub-categories inside it.
    for s in _subcategory_rows(
        conn, profile_ids, columns="id, category_id, name, target_pct, sort_order, profile_id",
    ):
        name = (s["name"] or "").strip()
        bucket = out.get(s["profile_id"])
        if not name or bucket is None:
            continue
        parent_key = (
            bucket["cat_key"].get(s["category_id"])
            if s["parent_id"] is None
            else bucket["sub_key"].get(s["parent_id"])
        )
        if parent_key is None:
            continue
        parent = bucket["by_key"][parent_key]
        key = parent_key + (name.lower(),)
        add(bucket, key, parent["names"] + (name,), s, True)
        bucket["sub_key"][s["id"]] = key
    return out


def _sync_owner_categories(conn, owner_id, source_ids):
    """Bring Owner's categories, sub-categories, targets and holding
    assignments in line with its included accounts. Additive for structure:
    nothing in Owner is deleted, and Owner categories no account uses keep
    their own target. The caller commits or rolls back."""
    # Account values weight the targets, the same way the "Weighted Owner
    # Guide" column on the Categories screen does.
    sph = ",".join("?" * len(source_ids))
    value_by_profile = {pid: 0.0 for pid in source_ids}
    held = {}  # (profile_id, TICKER) -> value
    for r in conn.execute(
        f"""SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, COALESCE(SUM(current_value), 0) AS value
            FROM all_account_info
            WHERE profile_id IN ({sph}) AND IFNULL(quantity, 0) > 0
            GROUP BY profile_id, UPPER(TRIM(ticker))""",
        source_ids,
    ).fetchall():
        value = float(r["value"] or 0)
        value_by_profile[r["profile_id"]] += value
        held[(r["profile_id"], r["ticker"])] = value
    total_value = sum(value_by_profile.values())

    src = _category_paths(conn, source_ids)
    own = _category_paths(conn, [owner_id])[owner_id]

    # Every path any account uses. A level sorts by the lowest position any
    # account gives it, then by name, so parents always come first.
    names_for, min_sort = {}, {}
    for pid in source_ids:
        for key in src[pid]["order"]:
            node = src[pid]["by_key"][key]
            names_for.setdefault(key, node["names"])
            min_sort[key] = min(min_sort.get(key, node["sort"]), node["sort"])
    union_keys = sorted(
        names_for,
        key=lambda k: tuple((min_sort[k[:i + 1]], k[i]) for i in range(len(k))),
    )

    # 1. Create what Owner is missing.
    owner_ids = {key: node["id"] for key, node in own["by_key"].items()}
    next_cat_sort = conn.execute(
        "SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM categories WHERE profile_id = ?",
        (owner_id,),
    ).fetchone()["n"]
    next_sub_sort = {}
    for r in conn.execute(
        f"SELECT category_id, {_subcategory_parent_column(conn)} AS parent_id, "
        "COALESCE(MAX(sort_order), -1) + 1 AS n FROM subcategories WHERE profile_id = ? "
        "GROUP BY category_id, parent_id",
        (owner_id,),
    ).fetchall():
        next_sub_sort[(r["category_id"], r["parent_id"])] = r["n"]

    cats_created = subs_created = 0
    for key in union_keys:
        if key in owner_ids:
            continue
        name = names_for[key][-1]
        if len(key) == 1:
            cur = conn.execute(
                "INSERT INTO categories (name, target_pct, profile_id, sort_order) VALUES (?, NULL, ?, ?)",
                (name, owner_id, next_cat_sort),
            )
            next_cat_sort += 1
            cats_created += 1
        else:
            cat_id = owner_ids.get(key[:1])
            parent_id = owner_ids.get(key[:-1]) if len(key) > 2 else None
            if cat_id is None or (len(key) > 2 and parent_id is None):
                continue
            slot = (cat_id, parent_id)
            sort_order = next_sub_sort.get(slot, 0)
            cur = conn.execute(
                "INSERT INTO subcategories (category_id, parent_id, name, target_pct, profile_id, sort_order) "
                "VALUES (?, ?, ?, NULL, ?, ?)",
                (cat_id, parent_id, name, owner_id, sort_order),
            )
            next_sub_sort[slot] = sort_order + 1
            subs_created += 1
        owner_ids[key] = cur.lastrowid

    # 2. Targets. A category's Owner target is the value-weighted average of
    # the accounts' targets (an account without that category counts as 0%).
    # A sub-category's target is a % of its parent, so it is the share of the
    # accounts' money aimed at the parent that they aim at the sub-category.
    def target_dollars(pid, key):
        by_key = src[pid]["by_key"]
        dollars = value_by_profile[pid]
        for i in range(1, len(key) + 1):
            node = by_key.get(key[:i])
            if node is None or node["target"] is None:
                return 0.0
            dollars *= node["target"] / 100
        return dollars

    current_target = {key: node["target"] for key, node in own["by_key"].items()}
    targets_updated = 0
    for key in union_keys:
        owner_node_id = owner_ids.get(key)
        if owner_node_id is None:
            continue
        with_target = [
            (pid, src[pid]["by_key"][key]["target"])
            for pid in source_ids
            if key in src[pid]["by_key"] and src[pid]["by_key"][key]["target"] is not None
        ]
        if not with_target:
            continue  # no account sets one, so Owner keeps its own
        new_target = None
        if len(key) == 1:
            if total_value > 0:
                new_target = sum(target_dollars(pid, key) for pid in source_ids) / total_value * 100
        else:
            parent_dollars = sum(target_dollars(pid, key[:-1]) for pid in source_ids)
            if parent_dollars > 0:
                new_target = sum(target_dollars(pid, key) for pid in source_ids) / parent_dollars * 100
        if new_target is None:
            # No money behind the parent's targets: average the accounts that
            # set this one, weighted by value when there is any.
            weight = sum(value_by_profile[pid] for pid, _ in with_target)
            new_target = (
                sum(value_by_profile[pid] * t for pid, t in with_target) / weight
                if weight > 0
                else sum(t for _, t in with_target) / len(with_target)
            )
        new_target = round(new_target, 2)
        old = current_target.get(key)
        if old is not None and abs(old - new_target) < 0.005:
            continue
        table = "subcategories" if len(key) > 1 else "categories"
        conn.execute(
            f"UPDATE {table} SET target_pct = ? WHERE id = ? AND profile_id = ?",
            (new_target, owner_node_id, owner_id),
        )
        targets_updated += 1

    # 3. Holding assignments. Each ticker goes where the account holding the
    # most of it put it (ties go to the lower account id).
    def assignment_key(bucket, category_id, subcategory_id):
        if subcategory_id is not None:
            sub_key = bucket["sub_key"].get(subcategory_id)
            if sub_key is not None and bucket["cat_key"].get(category_id) == sub_key[:1]:
                return sub_key
        return bucket["cat_key"].get(category_id)

    candidates = {}  # TICKER -> [(value, -pid, pid, key)]
    for r in conn.execute(
        f"SELECT profile_id, UPPER(TRIM(ticker)) AS ticker, category_id, subcategory_id "
        f"FROM ticker_categories WHERE profile_id IN ({sph})",
        source_ids,
    ).fetchall():
        ticker = r["ticker"]
        if not ticker or (r["profile_id"], ticker) not in held:
            continue
        key = assignment_key(src[r["profile_id"]], r["category_id"], r["subcategory_id"])
        if key is None or key not in owner_ids:
            continue
        value = held[(r["profile_id"], ticker)]
        candidates.setdefault(ticker, []).append((value, -r["profile_id"], r["profile_id"], key))

    owner_assignment = {}
    for r in conn.execute(
        "SELECT UPPER(TRIM(ticker)) AS ticker, category_id, subcategory_id FROM ticker_categories "
        "WHERE profile_id = ?",
        (owner_id,),
    ).fetchall():
        owner_assignment[r["ticker"]] = assignment_key(own, r["category_id"], r["subcategory_id"])

    names = {
        r["id"]: r["name"]
        for r in conn.execute(
            f"SELECT id, name FROM profiles WHERE id IN ({sph})", source_ids
        ).fetchall()
    }
    path_label = lambda key: " › ".join(names_for[key])
    assignments_changed = 0
    conflicts = []
    for ticker in sorted(candidates):
        options = sorted(candidates[ticker], reverse=True)
        _, _, winner_pid, key = options[0]
        if len({opt[3] for opt in options}) > 1:
            conflicts.append({
                "ticker": ticker,
                "chosen": path_label(key),
                "from_account": names.get(winner_pid, f"Profile {winner_pid}"),
                "others": sorted({
                    f"{path_label(opt[3])} ({names.get(opt[2], f'Profile {opt[2]}')})"
                    for opt in options[1:]
                    if opt[3] != key
                }),
            })
        if owner_assignment.get(ticker) == key:
            continue
        category_id = owner_ids[key[:1]]
        subcategory_id = owner_ids[key] if len(key) > 1 else None
        _app._replace_ticker_category(conn, owner_id, ticker, category_id, subcategory_id)
        assignments_changed += 1

    return {
        "accounts": [names.get(pid, f"Profile {pid}") for pid in source_ids],
        "categories_created": cats_created,
        "subcategories_created": subs_created,
        "targets_updated": targets_updated,
        "assignments_changed": assignments_changed,
        "conflicts": conflicts,
    }


def _sync_summary_message(summary, dry_run):
    def count(n, one, many):
        return f"{n} {one if n == 1 else many}"

    changes = [
        (summary["categories_created"], "add", "added", "category", "categories"),
        (summary["subcategories_created"], "add", "added", "sub-category", "sub-categories"),
        (summary["targets_updated"], "update", "updated", "target", "targets"),
        (summary["assignments_changed"], "move", "moved", "holding", "holdings"),
    ]
    parts = [
        f"{will if dry_run else did} {count(n, one, many)}"
        for n, will, did, one, many in changes
        if n
    ]
    accounts = count(len(summary["accounts"]), "account", "accounts")
    if not parts:
        return f"Owner's categories already match its {accounts}."
    action = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    if dry_run:
        return f"Syncing from {accounts} will {action}."
    return f"Synced from {accounts}: {action}."


@_route("/api/categories/sync-from-accounts", methods=["POST"])
def sync_categories_from_accounts():
    """Make Owner's categories match its included accounts: add the categories
    and sub-categories they use, set Owner's targets to the value-weighted
    average of theirs, and put each holding where the account holding the most
    of it put it. Nothing in Owner is deleted.

    Body: {"dry_run": true} reports what would change without saving it.
    """
    if _app._request_aggregate_id() is not None or _app.get_profile_id() != _OWNER_PROFILE_ID:
        return jsonify({"error": "Sync from Accounts is only available on the Owner portfolio."}), 400
    data = request.get_json(silent=True) or {}
    dry_run = bool(data.get("dry_run"))
    conn = _app.get_connection()
    try:
        source_ids = _app._get_owner_source_profile_ids(conn)
        if not source_ids:
            return jsonify({
                "error": "No accounts are included in Owner, so there is nothing to sync from."
            }), 400
        summary = _sync_owner_categories(conn, _OWNER_PROFILE_ID, source_ids)
        if dry_run:
            conn.rollback()
        else:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    summary["dry_run"] = dry_run
    summary["message"] = _sync_summary_message(summary, dry_run)
    return jsonify(summary)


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

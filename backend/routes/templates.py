"""Template download

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

from flask import send_file
import os

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


# ── Template download ──────────────────────────────────────────────────────────

@_route("/api/template/download", methods=["GET"])
def download_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'portfolio_upload_template.xlsx')
    if not os.path.exists(template_path):
        from create_template import create_template
        create_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='portfolio_upload_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/generic-transactions-download", methods=["GET"])
def download_generic_transactions_template():
    template_path = os.path.join(
        _app._BACKEND_DIR,
        '..',
        'templates',
        'generic_transactions_template.xlsx',
    )
    if not os.path.exists(template_path):
        from create_template import create_generic_transactions_template
        create_generic_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='generic_transactions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/etrade-download", methods=["GET"])
def download_etrade_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'etrade_positions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_etrade_template
        create_etrade_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='etrade_positions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/schwab-download", methods=["GET"])
def download_schwab_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'schwab_positions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_schwab_template
        create_schwab_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='schwab_positions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/schwab-transactions-download", methods=["GET"])
def download_schwab_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'schwab_transactions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_schwab_transactions_template
        create_schwab_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='schwab_transactions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/snowball-holdings-download", methods=["GET"])
def download_snowball_holdings_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'snowball_holdings_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_snowball_holdings_template
        create_snowball_holdings_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='snowball_holdings_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/etrade-transactions-download", methods=["GET"])
def download_etrade_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'etrade_transactions_template.xlsx')
    if not os.path.exists(template_path):
        from create_template import create_etrade_transactions_template
        create_etrade_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='etrade_transactions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/fidelity-download", methods=["GET"])
def download_fidelity_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'fidelity_positions_template.xlsx')
    if not os.path.exists(template_path):
        from create_template import create_fidelity_template
        create_fidelity_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='fidelity_positions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/fidelity-transactions-download", methods=["GET"])
def download_fidelity_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'fidelity_transactions_template.xlsx')
    if not os.path.exists(template_path):
        from create_template import create_fidelity_transactions_template
        create_fidelity_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='fidelity_transactions_template.xlsx',
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )


@_route("/api/template/fidelity-401k-download", methods=["GET"])
def download_fidelity_401k_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'fidelity_401k_history_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_fidelity_401k_template
        create_fidelity_401k_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='fidelity_401k_history_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/robinhood-holdings-download", methods=["GET"])
def download_robinhood_holdings_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'robinhood_holdings_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_robinhood_holdings_template
        create_robinhood_holdings_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='robinhood_holdings_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/robinhood-transactions-download", methods=["GET"])
def download_robinhood_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'robinhood_transactions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_robinhood_transactions_template
        create_robinhood_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='robinhood_transactions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/interactive-brokers-download", methods=["GET"])
def download_interactive_brokers_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'interactive_brokers_positions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_interactive_brokers_template
        create_interactive_brokers_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='interactive_brokers_positions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/interactive-brokers-transactions-download", methods=["GET"])
def download_interactive_brokers_transactions_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'interactive_brokers_transactions_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_interactive_brokers_transactions_template
        create_interactive_brokers_transactions_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='interactive_brokers_transactions_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/rbc-holdings-download", methods=["GET"])
def download_rbc_holdings_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'rbc_holdings_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_rbc_holdings_template
        create_rbc_holdings_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='rbc_holdings_template.csv',
        mimetype='text/csv',
    )


@_route("/api/template/rbc-activity-download", methods=["GET"])
def download_rbc_activity_template():
    template_path = os.path.join(_app._BACKEND_DIR, '..', 'templates', 'rbc_activity_template.csv')
    if not os.path.exists(template_path):
        from create_template import create_rbc_activity_template
        create_rbc_activity_template()
    return send_file(
        os.path.abspath(template_path),
        as_attachment=True,
        download_name='rbc_activity_template.csv',
        mimetype='text/csv',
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

"""scripts/split_app_routes.py --helpers moves shared helpers to a plain module.

A test that patches a helper on the app module must still reach every caller,
including callers that moved with it, or the move silently changes what tests
exercise.
"""
import importlib.util
import sys
import textwrap
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "split_app_routes.py"

APP_SOURCE = textwrap.dedent('''\
    import sys
    import json

    app = None
    _CACHE = {}


    def register_put_scanner_routes(flask_app):
        pass


    # ── Shared helpers ──
    def scaled(x):
        return doubled(x) + 1


    def doubled(x):
        _CACHE[x] = json.dumps(x)
        return x * 2


    def private_step(x):
        return x - 1


    def only_here(x):
        return private_step(x)


    # ── Callers ──
    def caller():
        return scaled(1)


    register_put_scanner_routes(app)
    ''')


def load_tool(backend):
    spec = importlib.util.spec_from_file_location("split_app_routes_under_test", SCRIPT)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    tool.ROOT, tool.BACKEND = backend.parent, backend
    tool.APP, tool.ROUTES = backend / "app.py", backend / "routes"
    return tool


@pytest.fixture
def fake_backend(tmp_path):
    backend = tmp_path / "backend"
    (backend / "routes").mkdir(parents=True)
    (backend / "app.py").write_text(APP_SOURCE, encoding="utf-8")
    (backend / "routes" / "other.py").write_text("def use():\n    return _app.only_here(3)\n", encoding="utf-8")
    # The tool finds the names tests patch on the app module.
    (backend / "test_fake.py").write_text(
        'from unittest.mock import patch\nimport app as app_module\n'
        'def test():\n    with patch.object(app_module, "doubled", return_value=10):\n        pass\n',
        encoding="utf-8")
    yield backend
    for name in ("fake_split_app", "shared_helpers"):
        sys.modules.pop(name, None)


def import_app(backend):
    sys.path.insert(0, str(backend))
    try:
        spec = importlib.util.spec_from_file_location("fake_split_app", backend / "app.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules["fake_split_app"] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(backend))


def test_shared_helpers_move_and_patches_reach_moved_callers(fake_backend):
    tool = load_tool(fake_backend)
    plan = tool.plan("# ── Shared helpers", "# ── Callers", "shared_helpers", helpers=True)
    tool.apply(plan, "shared_helpers", "Shared helpers", helpers=True)

    moved = (fake_backend / "shared_helpers.py").read_text(encoding="utf-8")
    assert "def scaled" in moved and "def doubled" not in (fake_backend / "app.py").read_text(encoding="utf-8")
    # Shared names go through the app module, even between moved functions;
    # a name nothing else uses is called directly.
    assert "_app.doubled(x)" in moved and "_app._CACHE" in moved
    assert "return private_step(x)" in moved
    assert plan["imports"] == ["import json"]

    app = import_app(fake_backend)
    assert app.caller() == 3 and app._CACHE == {1: "1"}
    with patch.object(app, "doubled", return_value=10):
        assert app.scaled(1) == 11
        assert app.caller() == 11


def test_without_helpers_shared_functions_stay(fake_backend):
    tool = load_tool(fake_backend)
    plan = tool.plan("# ── Shared helpers", "# ── Callers", "shared_helpers")
    kept = set().union(*(names for _, _, names, _ in plan["keep"]))
    assert {"scaled", "only_here"} <= kept


def test_helpers_refuses_to_rebind_a_shared_name(fake_backend):
    source = APP_SOURCE.replace(
        "def private_step(x):\n    return x - 1",
        "def private_step(x):\n    global _counter\n    _counter = x\n    return x - 1\n\n\n_counter = 0",
    ).replace("def caller():\n    return scaled(1)", "def caller():\n    return scaled(_counter)")
    (fake_backend / "app.py").write_text(source, encoding="utf-8")
    tool = load_tool(fake_backend)
    with pytest.raises(tool.SplitError, match="rebinds shared names"):
        tool.plan("# ── Shared helpers", "# ── Callers", "shared_helpers", helpers=True)

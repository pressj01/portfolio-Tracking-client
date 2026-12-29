"""Move one section of backend/app.py into its own module under backend/routes/
(or, with --helpers, shared helpers into a plain backend/<module>.py).

Usage (from the repository root):

    py -3.13 scripts/split_app_routes.py --start "# ── 4-Quadrant Regime" \
        --end "# ── Risk Consensus" --module regime [--dry-run]

The section runs from the first line starting with --start up to (not
including) the first later line starting with --end. See docs/backend-routes.md
for the pattern this produces and why.

What it does
------------
* Every top-level statement in the section moves to backend/routes/<module>.py,
  except one that defines a name the rest of app.py rebinds, assigns at module
  level, or reads while app.py is being imported: those stay where they are.
* Inside the moved code, names app.py owns (its own functions, caches and
  constants, and what it imports from local backend modules) become
  ``_app.<name>``, looked up on the app module when the code runs. Test
  patches on the app module and other app.py callers therefore keep working.
  Names app.py imports from the standard library or third-party packages are
  imported directly in the new module instead.
* ``@app.route(...)`` becomes ``@_route(...)``; ``register_routes(app_module)``
  adds the routes to the Flask app with the same rules and endpoint names.
* app.py registers the module next to the other ``register_*_routes`` calls
  and re-exports every moved name, so ``app.<name>`` still resolves for
  callers in app.py, other modules and tests.

It refuses (and changes nothing) when it meets something it can't move
mechanically: an app-owned name rebound inside the moved code, one used while
the new module is imported, or a name it can't resolve. Move those by hand.
"""

from __future__ import annotations

import argparse
import ast
import builtins
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
APP = BACKEND / "app.py"
ROUTES = BACKEND / "routes"
REGISTER_ANCHOR = "register_put_scanner_routes(app)\n"


class SplitError(Exception):
    pass


def local_module_names():
    names = {p.stem for p in BACKEND.glob("*.py")}
    names |= {p.name for p in BACKEND.iterdir() if p.is_dir() and (p / "__init__.py").exists()}
    return names


def find_section(lines, start, end):
    s = next((i for i, l in enumerate(lines) if l.startswith(start)), None)
    if s is None:
        raise SplitError(f"start marker not found: {start!r}")
    e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith(end)), None)
    if e is None:
        raise SplitError(f"end marker not found after line {s + 1}: {end!r}")
    return s, e


def node_names(node):
    """Names a top-level statement binds."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return {node.name}
    out = set()
    targets = []
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
        targets = [node.target]
    elif isinstance(node, (ast.Import, ast.ImportFrom)):
        return {(a.asname or a.name).split(".")[0] for a in node.names}
    for t in targets:
        for n in ast.walk(t):
            if isinstance(n, ast.Name):
                out.add(n.id)
    return out


def module_level_loads(tree):
    """Names read by statements that run while the module is imported
    (outside function bodies; decorators and default values included)."""
    loads = set()

    def visit(node, in_function):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            if not isinstance(node, ast.Lambda):
                for d in node.decorator_list:
                    visit(d, in_function)
            for d in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
                visit(d, in_function)
            return  # body runs later
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and not in_function:
            loads.add(node.id)
        for child in ast.iter_child_nodes(node):
            visit(child, in_function)

    for stmt in tree.body:
        visit(stmt, False)
    return loads


def global_rebinds(tree):
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Global):
            out |= set(n.names)
    return out


def top_level_statements(body):
    """Module-level statements, including those nested in if/try/with/for."""
    for node in body:
        yield node
        if isinstance(node, (ast.If, ast.For, ast.While, ast.With, ast.Try)) or type(node).__name__ == "TryStar":
            for field in ("body", "orelse", "finalbody"):
                yield from top_level_statements(getattr(node, field, []) or [])
            for h in getattr(node, "handlers", []) or []:
                yield from top_level_statements(h.body)


def app_bindings(tree, local_modules):
    """{name: ('import', source_line) | ('host', None)} for app.py's top level."""
    out = {}
    for node in top_level_statements(tree.body):
        if isinstance(node, ast.Import):
            for a in node.names:
                root = a.name.split(".")[0]
                name = a.asname or root
                stmt = f"import {a.name}" + (f" as {a.asname}" if a.asname else "")
                out[name] = ("host", None) if root in local_modules else ("import", stmt)
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            for a in node.names:
                name = a.asname or a.name
                stmt = f"from {node.module} import {a.name}" + (f" as {a.asname}" if a.asname else "")
                out[name] = ("host", None) if (node.level or root in local_modules) else ("import", stmt)
        else:
            for name in node_names(node):
                out.setdefault(name, ("host", None))
    return out


COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)


def _scope_bindings(body_nodes, params=()):
    """(locals, globals_declared) for one function or comprehension scope,
    following Python's rules: anything bound anywhere in the scope is local
    throughout it, nested functions/classes only bind their own name, and a
    walrus inside a comprehension binds in the enclosing function."""
    local, declared = set(params), set()

    def walk(node, in_comp):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            local.add(node.name)
            for d in node.decorator_list:
                walk(d, in_comp)
            return
        if isinstance(node, ast.Lambda):
            return
        if isinstance(node, COMPREHENSIONS):
            for child in ast.iter_child_nodes(node):
                walk(child, True)
            return
        if isinstance(node, ast.Global):
            declared.update(node.names)
            return
        if isinstance(node, ast.NamedExpr):
            local.add(node.target.id)
            walk(node.value, in_comp)
            return
        if isinstance(node, ast.comprehension):
            walk(node.iter, in_comp)
            for c in node.ifs:
                walk(c, in_comp)
            return  # comprehension targets are local to the comprehension
        if not in_comp:
            if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                local.add(node.id)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                for a in node.names:
                    local.add((a.asname or a.name).split(".")[0])
            elif isinstance(node, ast.ExceptHandler) and node.name:
                local.add(node.name)
            elif isinstance(node, ast.MatchAs) and node.name:
                local.add(node.name)
        for child in ast.iter_child_nodes(node):
            walk(child, in_comp)

    for n in body_nodes:
        walk(n, False)
    return local - declared, declared


def _params(fn):
    a = fn.args
    names = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
    names += [x.arg for x in (a.vararg, a.kwarg) if x]
    return names


def global_loads(tree):
    """Name nodes (Load) that resolve to module globals, each with a flag
    for whether it runs at import time (module level, decorators, defaults)."""
    found = []
    declared_globals = set()

    def visit(node, scopes, import_time):
        if isinstance(node, FUNCTIONS):
            if not isinstance(node, ast.Lambda):
                for d in node.decorator_list:
                    visit(d, scopes, import_time)
            for d in node.args.defaults + [d for d in node.args.kw_defaults if d is not None]:
                visit(d, scopes, import_time)
            body = node.body if isinstance(node.body, list) else [node.body]
            local, declared = _scope_bindings(body, _params(node))
            declared_globals.update(declared)
            for stmt in body:
                visit(stmt, scopes + [local], False)
            return
        if isinstance(node, ast.ClassDef):
            for d in node.decorator_list + node.bases:
                visit(d, scopes, import_time)
            for stmt in node.body:
                visit(stmt, scopes, import_time)
            return
        if isinstance(node, COMPREHENSIONS):
            targets = set()
            for gen in node.generators:
                for n in ast.walk(gen.target):
                    if isinstance(n, ast.Name):
                        targets.add(n.id)
            inner = scopes + [targets]
            for i, gen in enumerate(node.generators):
                visit(gen.iter, scopes if i == 0 else inner, import_time)
                visit(gen.target, inner, import_time)
                for c in gen.ifs:
                    visit(c, inner, import_time)
            for part in ("elt", "key", "value"):
                if getattr(node, part, None) is not None:
                    visit(getattr(node, part), inner, import_time)
            return
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            if not any(node.id in s for s in scopes):
                found.append((node, import_time))
            return
        for child in ast.iter_child_nodes(node):
            visit(child, scopes, import_time)

    for stmt in tree.body:
        visit(stmt, [], True)
    return found, declared_globals


def bound_names(tree):
    """Every name the code binds anywhere: parameters, targets, imports,
    function and class names, except-as, comprehension targets."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.arg):
            out.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            out.add(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            for a in n.names:
                out.add((a.asname or a.name).split(".")[0])
        elif isinstance(n, ast.ExceptHandler) and n.name:
            out.add(n.name)
        elif isinstance(n, ast.MatchAs) and n.name:
            out.add(n.name)
    return out


def is_route_handler(node):
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    for d in node.decorator_list:
        f = d.func if isinstance(d, ast.Call) else d
        if isinstance(f, ast.Attribute) and f.attr == "route" and isinstance(f.value, ast.Name) and f.value.id == "app":
            return True
    return False


def decorator_app_names(tree):
    """Positions of the `app` in top-level `@app.route(...)` decorators."""
    spots = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in node.decorator_list:
                f = d.func if isinstance(d, ast.Call) else d
                if isinstance(f, ast.Attribute) and f.attr == "route" and isinstance(f.value, ast.Name) \
                        and f.value.id == "app":
                    spots.add((f.value.lineno, f.value.col_offset))
    return spots


def rewrite(src_lines, positions, prefix="_app."):
    """Insert `prefix` at (1-based line, utf-8 byte column) positions."""
    by_line = {}
    for ln, col in positions:
        by_line.setdefault(ln, []).append(col)
    out = list(src_lines)
    for ln, cols in by_line.items():
        raw = out[ln - 1].encode("utf-8")
        for col in sorted(cols, reverse=True):
            raw = raw[:col] + prefix.encode() + raw[col:]
        out[ln - 1] = raw.decode("utf-8")
    return out


APP_ALIASES = r"(?:app_module|app_mod|app|A|self\.app)"


def external_reads(module):
    """Names read from the app module outside app.py: as ``_app.<name>`` in the
    other route modules, or patched on the app module by a test
    (``patch.object(app_module, "<name>")``, ``monkeypatch.setattr(app, ...)``,
    ``app_module.<name> = ...``). They stay in app.py, so the moved modules and
    the test patches keep sharing one copy."""
    names = set()
    for path in ROUTES.glob("*.py"):
        if path.stem != module:
            names |= set(re.findall(r"\b_app\.(\w+)", path.read_text(encoding="utf-8")))
    pat = re.compile(
        rf"(?:patch\.object|monkeypatch\.setattr)\(\s*{APP_ALIASES}\s*,\s*[\"'](\w+)[\"']"
        rf"|patch\(\s*[\"'](?:backend\.)?app\.(\w+)[\"']"
        rf"|^\s*{APP_ALIASES}\.(\w+)\s*=[^=]", re.M)
    for path in BACKEND.glob("test_*.py"):
        for m in pat.finditer(path.read_text(encoding="utf-8", errors="replace")):
            names.add(next(g for g in m.groups() if g))
    return names


def plan(start, end, module, helpers=False):
    text = APP.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    s, e = find_section(lines, start, end)
    section = "".join(lines[s:e])
    sec_tree = ast.parse(section)
    rest_lines = lines[:s] + lines[e:]
    rest_tree = ast.parse("".join(rest_lines))

    # Which statements stay: names the rest of app.py rebinds or reads at import time.
    rest_rebinds = global_rebinds(rest_tree)
    rest_import_time = module_level_loads(rest_tree)
    rest_assigned = set()
    for node in rest_tree.body:
        rest_assigned |= node_names(node)
    # Shared with the rest of app.py (read anywhere, even only at run time):
    # stays in app.py, so there is one copy, and a patch on the app module
    # reaches both the moved code and app.py's other callers.
    rest_reads = {n.id for n in ast.walk(rest_tree) if isinstance(n, ast.Name)}
    rest_reads |= external_reads(module)
    # --helpers: a shared helper may move to a plain module. app.py re-exports
    # it, and every use of it, inside the new module too, goes through the app
    # module (_app.<name>), so there is still one name a test patch replaces.
    shared_ok = helpers
    spans, keep, move = [], [], []
    prev_end = 0
    for node in sec_tree.body:
        first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        span = (prev_end, node.end_lineno)  # 0-based start (after previous node), 1-based end
        prev_end = node.end_lineno
        names = node_names(node)
        blocked = names & (rest_rebinds | rest_import_time | rest_assigned)
        # A route handler moves even when app.py calls it (through the
        # re-export); any other shared name stays in app.py.
        if not is_route_handler(node) and not shared_ok:
            blocked |= names & rest_reads
        (keep if blocked else move).append((span, node, names, blocked))
        del first
    trailing = "".join(section.splitlines(keepends=True)[prev_end:])

    # Import-time dependencies stay together, in their original order: a
    # moving statement that reads, while app.py is imported, a name that
    # stays in app.py stays too (a route module can't read app.py while it is
    # imported), and so does a moving statement whose name a staying one reads
    # at import time. Repeat until nothing changes.
    app_owned = {n for n, k in app_bindings(ast.parse(text), local_module_names()).items() if k[0] != "import"}

    def import_loads(node):
        loads = module_level_loads(ast.Module(body=[node], type_ignores=[]))
        return loads - {"app"} if is_route_handler(node) else loads

    changed = True
    while changed:
        changed = False
        moved_now = set().union(*(names for _, _, names, _ in move)) if move else set()
        kept_loads = set().union(*(import_loads(node) for _, node, _, _ in keep)) if keep else set()
        for item in list(move):
            span, node, names, _ = item
            reads_staying = (import_loads(node) & app_owned) - moved_now
            if names & kept_loads or reads_staying:
                move.remove(item)
                keep.append((span, node, names, (names & kept_loads) | reads_staying))
                changed = True
    keep.sort(key=lambda item: item[0])
    move.sort(key=lambda item: item[0])

    sec_lines = section.splitlines(keepends=True)
    moved_src = "".join("".join(sec_lines[a:b]) for (a, b), *_ in move)
    kept_src = "".join("".join(sec_lines[a:b]) for (a, b), *_ in keep)
    moved_tree = ast.parse(moved_src)
    moved_names = set()
    for node in moved_tree.body:
        moved_names |= node_names(node)

    kept_tree = ast.parse(kept_src) if kept_src.strip() else ast.Module(body=[], type_ignores=[])
    kept_uses_moved = {n.id for n in ast.walk(kept_tree) if isinstance(n, ast.Name)} & moved_names
    if kept_uses_moved & module_level_loads(kept_tree):
        raise SplitError(f"statements that stay in app.py read moved names at import time: {sorted(kept_uses_moved)}")

    # Free names of the moved code.
    app_tree = ast.parse(text)
    bindings = app_bindings(app_tree, local_module_names())
    builtin_names = set(dir(builtins))
    deco_spots = decorator_app_names(moved_tree)
    found, declared_globals = global_loads(moved_tree)
    loads = {}
    for node, import_time in found:
        if node.id == "app" and (node.lineno, node.col_offset) in deco_spots:
            continue  # @app.route -> @_route
        loads.setdefault(node.id, []).append((node, import_time))
    imports, host, problems = set(), set(), []
    kept_reads = {n.id for n in ast.walk(kept_tree) if isinstance(n, ast.Name)}
    shared = moved_names & (rest_reads | kept_reads) if helpers else set()
    for name in sorted(loads):
        if name in shared:
            host.add(name)
            if any(t for _, t in loads[name]):
                problems.append(f"moved code reads shared {name!r} at import time")
            continue
        if name in moved_names:
            continue
        kind = bindings.get(name)
        if kind is None:
            if name not in builtin_names:
                problems.append(f"can't resolve {name!r}")
            continue
        if kind[0] == "import":
            imports.add(kind[1])
            continue
        host.add(name)
        if any(t for _, t in loads[name]):
            problems.append(f"moved code reads app-owned {name!r} at import time")
    if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in ("globals", "locals", "vars")
           and not n.args for n in ast.walk(moved_tree)):
        problems.append("moved code calls globals()/vars(): after the move that is the route module, "
                        "not app.py; read from the app module (vars(_app)) by hand first")
    rebinds = declared_globals & set(bindings) - moved_names
    if rebinds:
        problems.append(f"moved code rebinds app globals: {sorted(rebinds)}")
    if declared_globals & shared:
        # app.py's re-export would keep the old object while the module rebinds its own.
        problems.append(f"moved code rebinds shared names: {sorted(declared_globals & shared)}")
    if helpers and any(is_route_handler(node) for node in moved_tree.body):
        problems.append("--helpers moves no routes; end the section before the first @app.route")
    if problems:
        raise SplitError("; ".join(problems))

    positions = [(x.lineno, x.col_offset) for name in host for x, _ in loads[name]]
    body = "".join(rewrite(moved_src.splitlines(keepends=True), positions))
    body = re.sub(r"^@app\.route\(", "@_route(", body, flags=re.M)

    return {
        "lines": lines, "s": s, "e": e, "keep": keep, "move": move, "kept_src": kept_src,
        "trailing": trailing, "body": body, "imports": sorted(imports), "host": sorted(host),
        "moved_names": sorted(moved_names), "start": start, "shared": sorted(shared),
    }


MODULE_TEMPLATE = '''"""{title}

Moved out of backend/app.py by scripts/split_app_routes.py (see
docs/backend-routes.md). Names app.py still owns are read as ``_app.<name>``
when the code runs, so app.py callers and test patches on the app module keep
working. Routes are added by ``register_routes`` with their original rules and
endpoint names.
"""

{imports}

_app = None  # the app module (app.py), set by register_routes
_routes = []


def _route(rule, **options):
    """Collects ``@_route(...)`` like ``@app.route(...)``; added in register_routes."""
    def decorator(fn):
        _routes.append((rule, options, fn))
        return fn
    return decorator


{body}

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
'''


HELPERS_TEMPLATE = '''"""{title}

Moved out of backend/app.py by scripts/split_app_routes.py --helpers (see
docs/backend-routes.md). app.py re-exports every name here. Names app.py
owns, and the names here that app.py, route modules or tests also use, are
read as ``_app.<name>`` when the code runs, so a test patch on the app module
reaches every caller, including the ones in this module.
"""

{imports}

_app = None  # the app module (app.py), set by bind


{body}

def bind(app_module):
    """Read app.py's names from ``app_module``. The first module bound wins:
    a test run can import app.py twice, as ``app`` and ``backend.app``."""
    global _app
    if _app is None:
        _app = app_module
'''


def apply(p, module, title, helpers=False):
    if helpers:
        target = BACKEND / f"{module}.py"
        template, package = HELPERS_TEMPLATE, ""
    else:
        ROUTES.mkdir(exist_ok=True)
        init = ROUTES / "__init__.py"
        if not init.exists():
            init.write_text('"""Route groups moved out of app.py; see docs/backend-routes.md."""\n', encoding="utf-8")
        target = ROUTES / f"{module}.py"
        template, package = MODULE_TEMPLATE, "routes."
    if target.exists():
        raise SplitError(f"{target} already exists")
    content = template.format(title=title, imports="\n".join(p["imports"]), body=p["body"].rstrip() + "\n\n")
    ast.parse(content)
    target.write_text(content, encoding="utf-8", newline="\n")

    lines = p["lines"]
    new = lines[:p["s"]] + [p["kept_src"]] + ([p["trailing"]] if p["trailing"].strip() else []) + lines[p["e"]:]
    text = "".join(new)
    if REGISTER_ANCHOR not in text:
        raise SplitError(f"registration anchor not found: {REGISTER_ANCHOR!r}")
    names = p["moved_names"]
    reexport = ",\n    ".join(names)
    if helpers:
        block = (
            f"\n# {title}: moved to {module}.py (scripts/split_app_routes.py --helpers).\n"
            f"import {module} as _helpers_{module}  # noqa: E402\n"
            f"_helpers_{module}.bind(sys.modules[__name__])\n"
            f"from {module} import (  # noqa: E402,F401  re-exported: app.<name> keeps working\n"
            f"    {reexport},\n)\n"
        )
    else:
        block = (
            f"\n# {title}: moved to routes/{module}.py (scripts/split_app_routes.py).\n"
            f"from routes import {module} as _routes_{module}  # noqa: E402\n"
            f"_routes_{module}.register_routes(sys.modules[__name__])\n"
            f"from routes.{module} import (  # noqa: E402,F401  re-exported: app.<name> keeps working\n"
            f"    {reexport},\n)\n"
        )
    text = text.replace(REGISTER_ANCHOR, REGISTER_ANCHOR + block, 1)
    ast.parse(text)
    APP.write_text(text, encoding="utf-8", newline="")

    # The packaged app (PyInstaller) lists backend modules explicitly.
    spec = BACKEND / "backend.spec"
    if spec.exists():
        s = spec.read_text(encoding="utf-8")
        for mod in ((module,) if helpers else ("routes", f"routes.{module}")):
            if f"'{mod}'" not in s:
                s = s.replace("'curl_cffi'] + curl_hiddenimports", f"'{mod}', 'curl_cffi'] + curl_hiddenimports", 1)
        spec.write_text(s, encoding="utf-8")
    return target


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--module", required=True)
    ap.add_argument("--title", help="one-line description for the module docstring")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--helpers", action="store_true",
                    help="move shared helpers (no routes) to backend/<module>.py; every use of a "
                         "shared name goes through the app module, so test patches still reach it")
    args = ap.parse_args()
    try:
        p = plan(args.start, args.end, args.module, helpers=args.helpers)
    except SplitError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 2
    moved = sum(n.end_lineno - n.lineno + 1 for _, n, _, _ in p["move"])
    print(f"Section lines {p['s'] + 1}-{p['e']} of app.py")
    print(f"Moving {len(p['move'])} statements (~{moved} lines); keeping {len(p['keep'])}:")
    for _, node, names, blocked in p["keep"]:
        print(f"  keep {sorted(names)} (used by the rest of app.py, other route modules or test patches: {sorted(blocked)})")
    print(f"Direct imports: {p['imports']}")
    print(f"Read from app.py as _app.<name> ({len(p['host'])}): {', '.join(p['host'])}")
    if args.helpers:
        print(f"Moved but shared, so used through _app ({len(p['shared'])}): {', '.join(p['shared'])}")
    if args.dry_run:
        return 0
    target = apply(p, args.module, args.title or args.start.strip("# ─").strip(), helpers=args.helpers)
    print(f"Wrote {target.relative_to(ROOT)} and updated backend/app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())

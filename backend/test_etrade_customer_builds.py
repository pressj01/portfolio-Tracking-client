"""E*TRADE data stays out of customer builds until a Vendor key is approved.

See docs/etrade-customer-builds.md. A failure here means an installer could ship
a feature the owner is not licensed to offer. Do not loosen it to make it pass.
"""
import re
import subprocess
import sys
from pathlib import Path

import options_api

ROOT = Path(__file__).resolve().parent.parent
MODULES = ("etrade", "routes.etrade")


def _read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_every_backend_build_excludes_the_modules():
    workflow = [line for line in _read(".github/workflows/build-installer.yml").splitlines()
                if re.match(r"\s*(run:\s*)?pyinstaller\s", line)]
    assert workflow, "the installer jobs no longer run pyinstaller the way this test expects"
    script = re.sub(r'["\',]', " ", _read("scripts/build-backend.ps1"))
    for command in (*workflow, script):
        for module in MODULES:
            assert re.search(rf"--exclude-module\s+{re.escape(module)}(\s|$)", command), module
            assert not re.search(rf"--hidden-import\s+{re.escape(module)}(\s|$)", command), module
    spec = _read("backend/backend.spec")
    excludes = re.search(r"excludes=\[(.*?)\]", spec).group(1)
    hidden = re.search(r"hiddenimports=\[(.*?)\]", spec).group(1)
    for module in MODULES:
        assert f"'{module}'" in excludes and f"'{module}'" not in hidden


def test_packaged_app_runs_without_it_even_if_it_was_bundled():
    """sys.frozen is what PyInstaller sets in an installed app."""
    code = (
        "import sys; sys.frozen = True\n"
        "import app, options_api\n"
        "assert options_api.etrade is None\n"
        "rules = [r.rule for r in app.app.url_map.iter_rules()]\n"
        "assert '/api/options/chain' in rules\n"
        "assert not [r for r in rules if r.startswith('/api/etrade')]\n"
        "print('ok')\n")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT / "backend", capture_output=True, text=True, timeout=180)
    assert done.returncode == 0 and done.stdout.strip().endswith("ok"), done.stderr[-2000:]


def test_options_pages_still_work_without_it(monkeypatch):
    monkeypatch.setattr(options_api, "etrade", None)
    good = {"calls": [], "puts": []}
    monkeypatch.setattr(options_api, "_fetch_chain", lambda *a, **k: good)
    monkeypatch.setattr(options_api, "_fetch_expirations", lambda t: [])
    assert options_api.chain_with_backup("SPY", "2027-01-15") is good
    assert options_api.expirations_with_backup("SPY") == []


def test_interface_switch_is_off_in_builds_and_the_rule_is_written_down():
    assert "export const ETRADE_DATA = import.meta.env.DEV\n" in _read("src/features.js").replace("\r\n", "\n")
    assert "{ETRADE_DATA && <ETradeSettingsCard />}" in _read("src/pages/Settings.jsx")
    assert "Vendor" in _read("AGENTS.md") and "docs/etrade-customer-builds.md" in _read("AGENTS.md")
    for pointer in ("CLAUDE.md", "GEMINI.md", ".github/copilot-instructions.md"):
        assert "AGENTS.md" in _read(pointer)

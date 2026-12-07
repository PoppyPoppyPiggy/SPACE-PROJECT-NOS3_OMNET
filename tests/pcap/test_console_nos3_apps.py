"""The plain-name table for NOS3 apps and devices is console-only data (console/static/nos3_apps.js).
It was taken out of explain.yaml, which is shared with Qtenv (it lives in one place only); checks that no policy flow numbers mix into names shown on the screen."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
JS = (REPO / "console" / "static" / "nos3_apps.js").read_text(encoding="utf-8")
EXPLAIN_JS = (REPO / "console" / "static" / "explain.js").read_text(encoding="utf-8")
YAML = (REPO / "sot" / "ot_target" / "explain.yaml").read_text(encoding="utf-8")
FLOW_CODE = re.compile(r"(?<![A-Za-z0-9])[FNOSC][0-9]{1,2}[a-e]?(?![A-Za-z0-9])")
ENTRY = re.compile(r'(\w+):\s*\{\s*name:\s*"([^"]+)",\s*group:\s*"([^"]+)"\s*\}')


def _entries():
    return ENTRY.findall(JS)


def test_module_has_the_app_table():
    entries = _entries()
    assert len(entries) >= 20, len(entries)
    assert all(name.strip() and group.strip() for _k, name, group in entries)


def test_visible_names_have_no_flow_codes():
    # what the screen shows is plain names and groups (telemetryPlain returns name, not key).
    for _k, name, group in _entries():
        assert not FLOW_CODE.search(name) and not FLOW_CODE.search(group), (name, group)


def test_table_lives_only_in_the_console_module():
    # no longer in explain.yaml (shared with Qtenv); the console explain.js takes it from this module — one source.
    assert not re.search(r"(?m)^nos3_apps:", YAML)
    assert 'from "./nos3_apps.js"' in EXPLAIN_JS
    assert "nos3_apps: NOS3_APPS" in EXPLAIN_JS

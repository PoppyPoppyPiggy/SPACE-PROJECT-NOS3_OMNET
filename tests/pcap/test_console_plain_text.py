"""Console-only plain-wording dictionary (console/static/plain_text.js): view badges (VIEWS) · NOS3 commands (NOS3_COMMANDS) · DB state values (DB_VALUES).
It was taken out of explain.yaml, which is shared with Qtenv (it lives in one place only); checks that no policy flow numbers mix into text shown on the screen."""
import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
JS = (REPO / "console" / "static" / "plain_text.js").read_text(encoding="utf-8")
EXPLAIN_JS = (REPO / "console" / "static" / "explain.js").read_text(encoding="utf-8")
YAML = (REPO / "sot" / "ot_target" / "explain.yaml").read_text(encoding="utf-8")
FLOW_CODE = re.compile(r"(?<![A-Za-z0-9])[FNOSC][0-9]{1,2}[a-e]?(?![A-Za-z0-9])")


def _keys(name):
    m = re.search(r"export const " + name + r" = \{(.*?)\n\};", JS, re.S)
    assert m, name
    return re.findall(r"^  (\w+):", m.group(1), re.M)


def test_dicts_kept_their_entries():
    assert set(_keys("VIEWS")) == {"sim", "ground", "sat"}
    assert '{ name: "Simulator"' in JS  # the {name, plain} form is kept (viewBadge uses both)
    cmds = set(_keys("NOS3_COMMANDS"))
    assert {"NOOP", "ENABLE_OUTPUT", "DISABLE"} <= cmds and len(cmds) >= 5
    vals = set(_keys("DB_VALUES"))
    assert {"PASS", "STAGED", "ACTIVE"} <= vals and len(vals) >= 10


def test_every_command_the_judgment_tests_send_has_a_plain_name():
    # The command table in the scenario tab shows commands by their Korean name. The rule for finding the name is the same as explain.js commandPlain:
    # the command name before the arguments equals the key or ends in "_key".
    keys = _keys("NOS3_COMMANDS")
    for path in sorted((REPO / "ivv" / "tests").glob("T-*.yaml")):
        for item in yaml.safe_load(path.read_text(encoding="utf-8"))["schedule"]:
            name = item["command"].split(" with ", 1)[0].split(" ")[-1]
            assert [k for k in keys if name == k or name.endswith("_" + k)], f"{path.name}: {name}"


def test_visible_text_has_no_flow_codes():
    # quoted values = plain wording shown on the screen (explain.js comments have no quoted strings)
    for s in re.findall(r'"([^"]+)"', JS):
        assert not FLOW_CODE.search(s), s


def test_tables_live_only_in_the_console_module():
    for key in ("views", "nos3_commands", "db_values"):
        assert not re.search(r"(?m)^" + key + r":", YAML), key
    assert 'from "./plain_text.js"' in EXPLAIN_JS
    for d in ("VIEWS", "NOS3_COMMANDS", "DB_VALUES"):
        assert f"{d.lower()}: {d}" in EXPLAIN_JS, d  # used as the EX default

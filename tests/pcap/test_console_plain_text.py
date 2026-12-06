"""콘솔 전용 쉬운-말 사전(console/static/plain_text.js): 시점 배지(VIEWS)·NOS3 명령(NOS3_COMMANDS)·DB 상태 값(DB_VALUES).
Qtenv와 공유하는 explain.yaml에서 빠졌고(한 군데에만 있음), 화면에 보이는 글에 정책 흐름 번호가 섞이지 않는지 본다."""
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
    assert '{ name: "Simulator"' in JS  # {name, plain} 꼴이 살아 있다(viewBadge가 둘 다 쓴다)
    cmds = set(_keys("NOS3_COMMANDS"))
    assert {"NOOP", "ENABLE_OUTPUT", "DISABLE"} <= cmds and len(cmds) >= 5
    vals = set(_keys("DB_VALUES"))
    assert {"PASS", "STAGED", "ACTIVE"} <= vals and len(vals) >= 10


def test_every_command_the_judgment_tests_send_has_a_plain_name():
    # 시나리오 탭의 명령 표는 명령을 한국어 이름으로 표시한다. 이름을 찾는 규칙은 explain.js commandPlain과 같다:
    # 인자 앞의 명령 이름이 키와 같거나 "_키"로 끝난다.
    keys = _keys("NOS3_COMMANDS")
    for path in sorted((REPO / "ivv" / "tests").glob("T-*.yaml")):
        for item in yaml.safe_load(path.read_text(encoding="utf-8"))["schedule"]:
            name = item["command"].split(" with ", 1)[0].split(" ")[-1]
            assert [k for k in keys if name == k or name.endswith("_" + k)], f"{path.name}: {name}"


def test_visible_text_has_no_flow_codes():
    # 따옴표 값 = 화면에 보이는 쉬운 말(explain.js 주석엔 따옴표 문자열이 없다)
    for s in re.findall(r'"([^"]+)"', JS):
        assert not FLOW_CODE.search(s), s


def test_tables_live_only_in_the_console_module():
    for key in ("views", "nos3_commands", "db_values"):
        assert not re.search(r"(?m)^" + key + r":", YAML), key
    assert 'from "./plain_text.js"' in EXPLAIN_JS
    for d in ("VIEWS", "NOS3_COMMANDS", "DB_VALUES"):
        assert f"{d.lower()}: {d}" in EXPLAIN_JS, d  # EX 기본값으로 쓴다

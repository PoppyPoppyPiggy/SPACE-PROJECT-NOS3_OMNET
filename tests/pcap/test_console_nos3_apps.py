"""NOS3 앱·장치 쉬운 이름 표는 콘솔 전용 데이터(console/static/nos3_apps.js)로 둔다.
Qtenv와 공유하는 explain.yaml에서 빠졌고(한 군데에만 있음), 화면에 보이는 이름에 정책 흐름 번호가 섞이지 않는지 본다."""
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
    # 화면에 보이는 건 쉬운 이름·묶음이다(telemetryPlain은 key가 아니라 name을 돌려준다).
    for _k, name, group in _entries():
        assert not FLOW_CODE.search(name) and not FLOW_CODE.search(group), (name, group)


def test_table_lives_only_in_the_console_module():
    # explain.yaml(Qtenv 공유)에는 더 없고, 콘솔 explain.js가 이 모듈에서 가져온다 — 원천이 하나다.
    assert not re.search(r"(?m)^nos3_apps:", YAML)
    assert 'from "./nos3_apps.js"' in EXPLAIN_JS
    assert "nos3_apps: NOS3_APPS" in EXPLAIN_JS

"""시나리오 탭 '임무 영향 평가(측정 기록)' 칸은 콘솔 전용 데이터(console/static/scenarios.js)로 그린다.
그 칸이 가리키는 공격 시나리오 위키 쪽이 실제로 있고, 화면 글에 정책 흐름 번호가 섞이지 않으며,
막대의 측정값과 문장의 수치가 결과 문서의 표와 같은지 본다.
(이 데이터는 Qtenv와 공유하는 explain.yaml에 넣지 않는다 — 콘솔에서만 쓴다.)"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
JS = (REPO / "console" / "static" / "scenarios.js").read_text(encoding="utf-8")
FLOW_CODE = re.compile(r"(?<![A-Za-z0-9])[FNOSC][0-9]{1,2}[a-e]?(?![A-Za-z0-9])")


def _vals(field: str) -> list[str]:
    return re.findall(field + r':\s*"([^"]+)"', JS)


def test_visible_text_has_no_flow_codes():
    # 보이는 글(제목·영역·영향)만 본다. sparta 번호는 툴팁에만 나오고 정책 흐름 번호가 아니라 제외한다.
    for field in ("title", "dimension", "impact"):
        for v in _vals(field):
            assert not FLOW_CODE.search(v), (field, v)


def _blocks() -> list[str]:
    body = JS[JS.index("export const SCENARIOS = ["):JS.index("export const OPS_SCENARIOS")]
    return re.split(r"\n  \{\n", body)[1:]


def _runs(block: str) -> list[tuple[str, list[float]]]:
    rows = re.findall(r'name:\s*"([^"]+)".*?runs:\s*\[([^\]]+)\]', block)
    return [(name, [float(x) for x in runs.split(",")]) for name, runs in rows]


def test_measured_values_match_the_wiki_result_tables():
    """막대의 값은 결과 문서(record)의 표에 있는 1회차 / 2회차 값이다. 조건의 줄도 같아야 한다."""
    in_table = {"정상": "정상", "공격": "공격·무대응", "공격·대응": "공격·대응"}
    blocks = _blocks()
    assert len(blocks) >= 2
    for block in blocks:
        record = re.search(r'record:\s*"([^"]+)"', block).group(1)
        lines = (REPO / "docs" / "wiki" / f"{record}.md").read_text(encoding="utf-8").splitlines()
        rows = _runs(block)
        assert [name for name, _ in rows] == list(in_table), (record, rows)
        for name, (first, second) in rows:
            cell = f"{first:.3f} / {second:.3f}"
            assert any(cell in ln and f"| {in_table[name]} |" in ln for ln in lines), (record, name, cell)


def test_impact_sentences_use_numbers_from_the_tables():
    attitude, files = _blocks()[:2]
    table = (REPO / "docs" / "wiki" / "Data-Manipulation.md").read_text(encoding="utf-8")
    assert "34.2 s and 29.7 s" in attitude and "| 34.2 / 29.7 |" in table
    assert re.search(r"limit:\s*5,", attitude) and "5° 이하" in table
    attack = dict(_runs(files))["공격"]
    assert f"{sum(attack) / len(attack):.1f} % on average" in files, "문장의 평균은 두 회차 값의 평균이다"

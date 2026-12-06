"""지역 이름(대전·경남·전남, 지상국의 고흥)은 위치를 가정한 것이다. 화면·코드·시험·문서·DB 예시 데이터에는 쓰지 않고
DT&E 클러스터 · OT&E 클러스터 · 임무 운용으로 부른다(GLOSSARY.md "지역 이름").

지역 이름을 둘 수 있는 곳은 sot/ot_target/topology.yaml의 '위치 가정' 주석 한 줄뿐이다.
지역 이름 목록을 가진 이 파일은 훑지 않는다. 글자를 그대로 찾는다. 영문 글의 로마자 표기도 목록에 있다. 그 밖의 표기는 잡지 못한다.
"""
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REGIONS = re.compile("대전|경남|전남|고흥|Daejeon|Gyeongnam|Jeonnam|Goheung")   # 로마자는 영문 글과 42 지도의 지상국 이름
ALLOW = "위치 가정"                        # 이 표시가 있는 주석 줄에서만 지역 이름을 허용한다
SOT_NOTE = "sot/ot_target/topology.yaml"   # 그 주석이 있는 파일
FILES = [SOT_NOTE, "sot/ot_target/explain.yaml", "sot/ot_target/policy.yaml", "sot/ot_target/ipam.yaml", "sot/ot_target/view.yaml",
         "live_ot/console.yaml", "live_ot/space.yaml", "live_ot/simulations/omnetpp.ini", "live_ot/README.md", "README.md",
         "console/README.md", "docs/EXPERIMENTS.md", "tools/space/nos3_sync.py"]
GLOBS = [("console", "*.py"), ("console/static", "*.js"), ("console/static", "*.html"), ("console/static", "*.css"),
         ("tests", "*.py"), ("live_ot/services", "*.py"), ("live_ot/services/db", "*.sql"), ("docs/wiki", "*.md"), ("model", "*.ned")]


def _files():
    out = {REPO / p for p in FILES}
    for d, pat in GLOBS:
        out |= set((REPO / d).rglob(pat))
    return sorted(out - {Path(__file__).resolve()})


def _hits(rel: str, text: str) -> list[str]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        allowed = rel == SOT_NOTE and ALLOW in line and line.lstrip().startswith("#")
        if REGIONS.search(line) and not allowed:
            out.append(f"{rel}:{i}: {line.strip()[:80]}")
    return out


def test_no_region_names_outside_the_location_assumption_note():
    hits = []
    for f in _files():
        hits += _hits(f.relative_to(REPO).as_posix(), f.read_text(encoding="utf-8"))
    assert hits == [], "\n".join(hits)


# 공개 문서. 지역 이름을 설명하는 줄(README의 위치 가정 문장, 용어집의 '지역 이름' 항목)만 예외다
DOCS = ["README.md", "GLOSSARY.md", "console/README.md", "live_ot/README.md", "docs/EXPERIMENTS.md",
        "scenarios/README.md", "experiments/README.md", "docs/diagrams/README.md"]
DOC_NOTES = (ALLOW, "지역 이름")


def test_public_docs_name_sites_by_role_not_region():
    hits = []
    for f in [REPO / d for d in DOCS] + sorted((REPO / "docs" / "wiki").glob("*.md")):
        rel = f.relative_to(REPO).as_posix()
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if REGIONS.search(line) and not any(note in line for note in DOC_NOTES):
                hits.append(f"{rel}:{i}: {line.strip()[:80]}")
    assert hits == [], "\n".join(hits)


def test_the_location_assumption_is_noted_once_in_the_sot():
    lines = [x for x in (REPO / SOT_NOTE).read_text(encoding="utf-8").splitlines() if REGIONS.search(x)]
    assert len(lines) == 1 and ALLOW in lines[0] and lines[0].lstrip().startswith("#")
    assert len(set(REGIONS.findall(lines[0]))) == 3   # 세 사이트(dj·gn·jn)의 위치를 모두 적는다


def test_generated_model_has_no_region_names(tmp_path):
    """SoT에서 만든 OMNeT++ 입력(구역 판 라벨, 장비 표시 이름)에도 지역 이름이 없다."""
    gen = REPO / "tools" / "gen" / "sot_to_omnet.py"
    r = subprocess.run([sys.executable, str(gen), str(REPO / "sot" / "ot_target"), "--network", "LiveOt",
                        "-o", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    hits = []
    for f in sorted(p for p in tmp_path.iterdir() if p.is_file()):
        hits += _hits(f.name, f.read_text(encoding="utf-8"))
    assert hits == [], "\n".join(hits)


def test_the_scan_allows_only_the_comment_line_in_the_sot():
    note = "# 위치 가정: dj = 대전"
    assert _hits(SOT_NOTE, note) == []
    assert _hits(SOT_NOTE, "  - {id: dj, name: 대전}   # 위치 가정") != []   # 주석 줄이 아니면 값이다
    assert _hits("console/static/datatab.js", note) != []                     # 다른 파일에는 예외가 없다
    assert len(_hits("live_ot/services/db/ops-db.sql", "('전남', '경남으로 송신')\n-- 대전")) == 2

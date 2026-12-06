"""위키 탭: docs/wiki의 Markdown 문서 목록과 본문을 안전하게 꺼낸다."""
import asyncio
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import server  # noqa: E402
import wiki  # noqa: E402

WIKI = REPO / "docs" / "wiki"


def test_title_falls_back_to_stem_and_groups(tmp_path):
    crumb = "[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > {} > 제목\n"
    (tmp_path / "Notes.md").write_text("no heading here\n## second level\n", encoding="utf-8")
    (tmp_path / "Attack-Scenarios.md").write_text(
        "# S\n\n| 정찰 | 실행 |\n| --- | --- |\n| [b](B.md) | [x](X.md) |\n| [a](A.md) | |\n", encoding="utf-8")
    (tmp_path / "A.md").write_text("# A\n\n_요약_\n\n" + crumb.format("정찰"), encoding="utf-8")
    (tmp_path / "B.md").write_text("intro\n# Real Title\n\n" + crumb.format("정찰"), encoding="utf-8")
    (tmp_path / "X.md").write_text("# X\n\n" + crumb.format("실행"), encoding="utf-8")
    (tmp_path / "Stray.md").write_text("# 색인에 없는 시나리오\n\n" + crumb.format("정찰"), encoding="utf-8")
    (tmp_path / "Home.md").write_text("# H\n\n- [z](Zeta.md)\n- [g](Guide.md)\n", encoding="utf-8")
    (tmp_path / "Guide.md").write_text("# G\n\n[위키](Home.md) > G\n", encoding="utf-8")
    (tmp_path / "Zeta.md").write_text("# Z\n\n[위키](Home.md) > Z\n", encoding="utf-8")
    (tmp_path / "_Sidebar.md").write_text("- [a](A.md)\n", encoding="utf-8")
    (tmp_path / "skip.txt").write_text("# not markdown\n", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "Inner.md").write_text("# inner\n", encoding="utf-8")
    pages = wiki.list_pages(tmp_path)
    assert [p["name"] for p in pages] == ["Home", "Zeta", "Guide", "Attack-Scenarios", "B", "A", "Stray", "X", "Notes"]
    by = {p["name"]: p for p in pages}
    assert by["Notes"]["title"] == "Notes" and by["Notes"]["group"] == "Other"
    assert by["B"]["title"] == "Real Title" and by["B"]["group"] == "Reconnaissance"
    assert by["X"]["group"] == "Execution" and by["Guide"]["group"] == "Guide" and by["Attack-Scenarios"]["group"] == "Guide"


def test_scenario_without_an_index_still_lists(tmp_path):
    (tmp_path / "A.md").write_text("# A\n\n[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 정찰 > A\n", encoding="utf-8")
    assert wiki.list_pages(tmp_path) == [{"name": "A", "title": "A", "group": "Reconnaissance", "point": None}]


def test_check_points_come_from_the_impact_page(tmp_path):
    """시나리오의 대조 지점은 시나리오별 영향 문서의 '대조 지점' 행에서 읽는다. '없음'인 시나리오에는 붙지 않는다."""
    (tmp_path / "A.md").write_text("# A\n", encoding="utf-8")
    (tmp_path / "B.md").write_text("# B\n", encoding="utf-8")
    (tmp_path / "C.md").write_text("# C\n", encoding="utf-8")
    (tmp_path / "Impact-By-Scenario.md").write_text(
        "# 시나리오별 영향\n\n## 실행\n\n### [A](A.md)\n\n| 항목 | 내용 |\n| --- | --- |\n| 대조 지점 | A · 배포본 불일치(DT&E) |\n\n"
        "### [B](B.md)\n\n| 대조 지점 | B · 운용 설정 불일치(OT&E) |\n\n### [C](C.md)\n\n| 대조 지점 | 없음(영향 판정에서 확인) |\n",
        encoding="utf-8")
    by = {p["name"]: p["point"] for p in wiki.list_pages(tmp_path)}
    assert (by["A"], by["B"], by["C"]) == ("A", "B", None)


def test_operational_scenarios_end_in_an_observation_and_are_not_blocked_routes():
    """이 실행 환경에서 수행하는 시나리오는 정상 운용에 허용된 연결만 쓴다: 풀이가 운용에서 관측되는 값으로 끝나고,
    공격자 호스트에서 출발하는 막아야 할 경로(차단되는 연결)를 수행 절차로 쓰지 않는다."""
    import re
    import yaml
    js = (REPO / "console" / "static" / "scenarios.js").read_text(encoding="utf-8")
    block = js[js.index("export const OPS_SCENARIOS"):]
    block = block[:block.index("};")]
    ops = re.findall(r'^\s*"([A-Za-z0-9-]+)":\s*\{', block, flags=re.M)
    assert len(ops) == 4
    policy = yaml.safe_load((REPO / "sot" / "ot_target" / "policy.yaml").read_text(encoding="utf-8"))
    allowed = {(f["src"], f["dst"]) for f in policy["flows"] if f["expect"] == "allow"}
    nodes = {f["src"] for f in policy["flows"]} | {f["dst"] for f in policy["flows"]}
    by = {p["name"]: p for p in wiki.list_pages(WIKI)}
    for name in ops:
        assert name in by and by[name]["group"] != "Guide", name
        text = (WIKI / f"{name}.md").read_text(encoding="utf-8")
        assert "수행 환경: 이 저장소의 실행 환경" in text, name
        steps = [ln for ln in text.splitlines() if ln.startswith("### ")]
        assert any("관측되는 값" in s for s in steps), (name, steps)
        assert "공격자 호스트" not in text, name
    denied = {(f["src"], f["dst"]) for f in policy["flows"] if f["expect"] == "deny"}
    paths = re.findall(r'"([A-Za-z0-9-]+)":\s*\{[^}]*path:\s*\["([a-z0-9-]+)",\s*"([a-z0-9-]+)"\]', block)
    assert [n for n, _, _ in paths] == ops
    for name, a, b in paths:   # 그래프에 표시하는 경로: 정책에 있는 노드이고 막아야 할 경로가 아니다
        assert a in nodes and b in nodes and (a, b) not in denied, (name, a, b)
    assert ("jn-mcs", "jn-gsw") in allowed and ("jn-fds", "jn-acu") in allowed, "수행 위치의 연결은 정책이 허용한다"
    wjs = (REPO / "console" / "static" / "wiki.js").read_text(encoding="utf-8")
    keys = {k for rows in re.findall(r"rows:\s*\[([^\]]*)\]", block) for k in re.findall(r'"([a-z_]+)"', rows)}
    assert keys and all(re.search(rf"^  {k}\(c\) \{{$", wjs, flags=re.M) for k in keys), keys


def _slug(text):   # console/static/wiki.js slugify와 같은 규칙. 제목의 `코드`·**굵게** 표시는 화면 글자에 없다
    plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text).replace("`", "").replace("*", "")
    return re.sub(r"[^\w -]", "", plain.lower()).replace(" ", "-")


def _anchors(md):   # 문서 하나에서 화면이 만드는 이동 지점: 제목(같은 제목은 -1, -2 …)과 <a id="…"></a>
    seen, out, fenced = {}, set(), False
    for line in md.splitlines():
        if re.match(r"\s*```", line):
            fenced = not fenced
        if fenced:
            continue
        m = re.match(r"#{1,6}\s+(.*?)\s*#*\s*$", line)
        if m:
            base = _slug(m.group(1))
            n = seen.get(base)
            seen[base] = 0 if n is None else n + 1
            out.add(base if n is None else f"{base}-{n + 1}")
        out.update(re.findall(r'<a\s+(?:id|name)="([^"]+)"\s*>\s*</a>', line))
    return out


def test_links_to_a_section_resolve_to_a_heading_of_that_page():
    pages = {p.stem: p.read_text(encoding="utf-8") for p in WIKI.glob("*.md")}
    anchors = {name: _anchors(md) for name, md in pages.items()}
    broken, seen = [], 0
    for name, md in sorted(pages.items()):
        for target, anchor in re.findall(r"\]\(([A-Za-z0-9._-]*?)(?:\.md)?#([^)\s]+)\)", md):
            seen += 1
            if anchor not in anchors.get(target or name, set()):
                broken.append(f"{name}: {target or name}#{anchor}")
    assert seen > 10 and broken == []


def test_mission_requirements_on_the_page_match_the_test_definition():
    # 기본 운용 문서의 운용 요구조건 표는 시험 정의의 값을 그대로 쓴다. 시험 정의의 임시값을 조정하면 문서도 함께 바꾼다
    raw = yaml.safe_load((REPO / "ivv" / "tests" / "T-0120.yaml").read_text(encoding="utf-8"))
    att, file = raw["mission"]["attitude"], raw["mission"]["file"]
    page = (WIKI / "Basic-Operations.md").read_text(encoding="utf-8")
    section = page.split("### Mission performance and operational requirements", 1)[1].split("\n## ", 1)[0]
    assert att["to"] == "LOS-0s" and f"{att['from'][:-1]} s to LOS" in section
    assert f"Within {att['limit_deg']:.1f}°" in section
    mode = raw["schedule"][att["commands"][-1] - 1]["at"]            # 자세 과업을 시작하는 명령(지향 모드)
    wait = int(att["from"][4:-1]) - int(mode[4:-1])
    assert f"starts {wait} s after the inertial pointing mode command ({mode[:-1]} s)" in section
    assert f"The {wait} s and the requirement of {att['limit_deg']:.1f}°" in section
    assert "[" + ", ".join(f"{q:g}" for q in att["target_q"]) + "]" in section
    assert f"{file['size_bytes']:,} bytes" in section and f"{file['min_pct']:g} %" in section
    row = next(line for line in page.splitlines() if line.startswith("| T-0120 "))
    assert all(f"+{item['at'][4:-1]} s" in row for item in raw["schedule"]), "명령 일정의 시각"
    other = yaml.safe_load((REPO / "ivv" / "tests" / "T-0121.yaml").read_text(encoding="utf-8"))
    assert (other["schedule"], other["mission"]) == (raw["schedule"], raw["mission"]), "비교 시험은 조건만 다르다"


def test_missing_dir_is_empty(tmp_path):
    assert wiki.list_pages(tmp_path / "nope") == []


def test_read_page_rejects_unsafe_and_unknown_names():
    for bad in ["../README", "a/b", "..", ".", "", "Home.md/../x", "a\\b", "Home\n", "없는문서"]:
        assert wiki.read_page(WIKI, bad) is None, bad


def test_file_outside_the_directory_is_unreachable(tmp_path):
    inner = tmp_path / "wiki"
    inner.mkdir()
    (tmp_path / "secret.md").write_text("outside", encoding="utf-8")
    (inner / "Page.md").write_text("# p", encoding="utf-8")
    assert wiki.read_page(inner, "Page") == "# p"
    for bad in ["../secret", "..%2Fsecret", "/secret", str(tmp_path / "secret")]:
        assert wiki.read_page(inner, bad) is None, bad


def test_wiki_handlers(monkeypatch):
    app = server.App.__new__(server.App)
    monkeypatch.setattr(server, "WIKI", WIKI)
    listing = json.loads(asyncio.run(app.wiki_list(SimpleNamespace(match_info={}))).text)
    assert listing["pages"][0]["name"] == "Home"
    ok = asyncio.run(app.wiki_page(SimpleNamespace(match_info={"name": "Home"})))
    body = json.loads(ok.text)
    assert ok.status == 200 and body["name"] == "Home" and body["title"] and body["markdown"]
    missing = asyncio.run(app.wiki_page(SimpleNamespace(match_info={"name": "../README"})))
    assert missing.status == 404 and json.loads(missing.text) == {"error": "Unknown page"}

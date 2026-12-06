"""위키 탭: docs/wiki의 Markdown 문서 목록과 본문을 꺼낸다(서버 없이 쓰는 순수 함수).

묶음은 문서가 스스로 밝힌다. 시나리오 문서의 경로 줄 `[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 전술 > 제목`에서
전술을 읽고, 경로 줄이 색인을 거치지 않는 문서는 '안내'다. 안내 문서는 Home.md가 먼저고 그다음은 Home.md가 링크한 순서(= 읽는 순서)다.
시나리오 문서의 순서는 색인(Attack-Scenarios.md)의 표를 따른다."""
from __future__ import annotations

import re
from pathlib import Path

INDEX, HOME = "Attack-Scenarios", "Home"   # 전술별 색인과 시작 문서
GUIDE, OTHER = "Guide", "Other"                # 색인을 거치지 않는 문서 묶음, 경로 줄이 없는 문서 묶음
# 한국어 본문을 그대로 둔 문서의 경로 줄·색인 표 머리에 남은 전술·묶음 이름 → 화면 이름(영문 색인 표 머리와 같다).
# 영문 이름은 그대로 지난다. 묶음이 색인의 전술 이름과 맞아야 순서와 셸 자리의 전술 목록이 맞는다
GROUP_EN = {"정찰": "Reconnaissance", "자원 개발": "Resource development", "초기 접근": "Initial access", "실행": "Execution",
            "방어 회피": "Defense evasion", "영향": "Impact", "영향성 평가": "Impact assessment", "공격 시나리오": "Attack scenarios"}
SAFE_NAME = re.compile(r"[A-Za-z0-9._-]+")
RE_CRUMB = re.compile(r"^\[[^\]]*\]\(Home\.md\)\s*>\s*(.+)$")
RE_VIA = re.compile(r"\[([^\]]+)\]\([A-Za-z0-9._-]+\.md\)")
RE_LINK = re.compile(r"\[[^\]]*\]\(([A-Za-z0-9._-]+)\.md(?:#[^)]*)?\)")
LAST = 10 ** 6   # 순서를 모르는 문서는 묶음 끝에 이름순으로 둔다
SIDEBAR = "_Sidebar"   # 문서 목록 나무(GitHub 위키의 옆 목록과 같은 파일)
RE_NAV = re.compile(r"^(\s*)[-*]\s+(?:\[([^\]]+)\]\(([A-Za-z0-9._-]+)\.md(?:#([^)\s]+))?\)|(.+?))\s*$")
IMPACT = "Impact-By-Scenario"   # 시나리오별 영향: 시나리오 제목(### [제목](문서.md)) 아래 표에 '대조 지점' 행이 있다
RE_SCEN = re.compile(r"^###\s+\[[^\]]+\]\(([A-Za-z0-9._-]+)\.md\)")
RE_POINT = re.compile(r"^\|\s*(?:대조 지점|Check point)\s*\|\s*([AB])\b")   # 영문 위키 표도 읽는다


def group_of(name: str, text: str = "") -> str:
    """문서 묶음: 색인과 Home은 '안내', 그 밖에는 경로 줄이 말한다. 색인을 거치면 전술, 다른 문서를 거치면 그 문서의 이름,
    바로 아래면 '안내', 경로 줄이 없으면 '기타'."""
    if name in (INDEX, HOME):
        return GUIDE
    for line in text.splitlines()[:12]:
        m = RE_CRUMB.match(line.strip())
        if not m:
            continue
        parts = [p.strip() for p in m.group(1).split(" > ")]
        if len(parts) >= 3 and parts[0].endswith(f"({INDEX}.md)") and parts[1]:
            return GROUP_EN.get(parts[1], parts[1])
        via = RE_VIA.fullmatch(parts[0]) if len(parts) >= 2 else None   # 예: [영향성 평가](Impact-Assessment.md) > 시나리오별 영향
        return GROUP_EN.get(via.group(1), via.group(1)) if via else GUIDE
    return OTHER


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def index_order(text: str) -> tuple[list[str], dict[str, int]]:
    """색인의 첫 표에서 (열 머리 = 전술 이름, 문서 이름 → 표 안 순서). 순서는 열을 먼저, 그 안에서 위에서 아래로 센다."""
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.startswith("|")), None)
    if start is None:
        return [], {}
    table = []
    for ln in lines[start:]:
        if not ln.startswith("|"):
            break
        table.append(_cells(ln))
    if len(table) < 2:
        return [], {}
    header, body, order = [GROUP_EN.get(h, h) for h in table[0]], table[2:], {}
    for col in range(len(header)):
        for row in body:
            m = RE_LINK.search(row[col]) if col < len(row) else None
            if m:
                order.setdefault(m.group(1), len(order))
    return header, order


def link_order(text: str) -> dict[str, int]:
    """글에서 처음 링크된 순서(문서 이름 → 순서)."""
    order: dict[str, int] = {}
    for m in RE_LINK.finditer(text):
        order.setdefault(m.group(1), len(order))
    return order


def check_points(text: str) -> dict[str, str]:
    """시나리오별 영향 문서에서 (시나리오 문서 이름 → 대조 지점 "A" 또는 "B"). 대조 지점이 없는 시나리오는 넣지 않는다."""
    out: dict[str, str] = {}
    cur = None
    for line in text.splitlines():
        m = RE_SCEN.match(line)
        if m:
            cur = m.group(1)
        elif line.startswith("#"):
            cur = None
        elif cur and (m := RE_POINT.match(line)):
            out[cur] = m.group(1)
    return out


def tactics(wiki_dir: Path) -> list[str]:
    """색인 문서의 첫 표에 있는 전술 이름을 차례대로. 색인이 없으면 빈 목록."""
    path = wiki_dir / f"{INDEX}.md"
    return index_order(path.read_text(encoding="utf-8", errors="replace"))[0] if path.is_file() else []


def title_of(text: str, stem: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip() or stem
    return stem


def list_pages(wiki_dir: Path) -> list[dict]:
    """문서 목록: 안내(Home, 그다음 Home이 링크한 순서) → 색인 표의 전술 순서대로 시나리오 → 기타. `_`로 시작하는 파일은 뺀다.
    point는 그 시나리오를 식별하는 대조 지점("A"·"B", 없으면 None)이다."""
    if not wiki_dir.is_dir():
        return []
    texts = {}
    for path in wiki_dir.glob("*.md"):
        if path.is_file() and not path.name.startswith("_"):
            texts[path.stem] = path.read_text(encoding="utf-8", errors="replace")
    tactics, in_index = index_order(texts.get(INDEX, ""))
    in_home = link_order(texts.get(HOME, ""))
    points = check_points(texts.get(IMPACT, ""))
    pages = []
    for name, text in texts.items():
        pages.append({"name": name, "title": title_of(text, name), "group": group_of(name, text),
                      "point": points.get(name)})

    def key(p: dict) -> tuple:
        name, group = p["name"], p["group"]
        if group == GUIDE:
            pos = 0 if name == HOME else 1 + in_home.get(name, LAST)
            return (0, "", pos, name)
        if group == OTHER:
            return (3, "", 0, name)
        if group in tactics:
            return (1, f"{tactics.index(group):04d}", in_index.get(name, LAST), name)
        return (2, group, in_index.get(name, LAST), name)   # 색인 표에 없는 전술 이름

    pages.sort(key=key)
    return pages


def sidebar(wiki_dir: Path) -> list[dict]:
    """문서 목록 나무: `_Sidebar.md`의 들여쓴 목록을 [{title, name, anchor, children}]으로 읽는다.
    링크가 없는 줄은 묶음 이름이다(name이 빈 글자). 없는 문서를 가리키는 줄은 뺀다.
    `[절](문서.md#절)`처럼 문서 안의 절을 가리키는 줄은 anchor에 그 절의 닻을 담는다(DVD 위키의 옆 목록과 같은 하위 항목)."""
    path = wiki_dir / f"{SIDEBAR}.md"
    if not path.is_file():
        return []
    root: list[dict] = []
    stack: list[tuple[int, list[dict]]] = [(-1, root)]
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = RE_NAV.match(line)
        if not m:
            continue
        name = m.group(3) or ""
        if name and page_path(wiki_dir, name) is None:
            continue
        depth = len(m.group(1).replace("\t", "  "))
        node = {"title": (m.group(2) or m.group(5)).strip(), "name": name, "anchor": m.group(4) or "", "children": []}
        while stack[-1][0] >= depth:
            stack.pop()
        stack[-1][1].append(node)
        stack.append((depth, node["children"]))
    return root


def page_path(wiki_dir: Path, name: str) -> Path | None:
    """안전한 이름이면 문서 파일 경로, 아니면 None(폴더 밖이나 하위 폴더는 받지 않는다)."""
    if not isinstance(name, str) or not SAFE_NAME.fullmatch(name) or name in (".", ".."):
        return None
    base = wiki_dir.resolve()
    path = (wiki_dir / f"{name}.md").resolve()
    if path.parent != base or not path.is_file():
        return None
    return path


def read_page(wiki_dir: Path, name: str) -> str | None:
    path = page_path(wiki_dir, name)
    return path.read_text(encoding="utf-8", errors="replace") if path else None

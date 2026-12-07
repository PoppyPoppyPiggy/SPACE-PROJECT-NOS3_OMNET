"""Wiki tab: extracts the page list and bodies of the Markdown pages in docs/wiki (pure functions, no server needed).

Pages state their own group. The tactic is read from a scenario page's path row `[Wiki](Home.md) > [Attack scenarios](Attack-Scenarios.md) > tactic > title`,
and a page whose path row does not go through the index is a 'guide'. Guide pages start with Home.md, then follow the order Home.md links them (= reading order).
Scenario pages follow the order of the table in the index (Attack-Scenarios.md)."""
from __future__ import annotations

import re
from pathlib import Path

INDEX, HOME = "Attack-Scenarios", "Home"   # index per tactic and start page
GUIDE, OTHER = "Guide", "Other"                # page groups that do not go through the index, page groups without a path row
# tactic and group names left in the path rows and index table headers of pages that keep their Korean body → screen names (same as the English index table headers).
# English names pass through unchanged. Groups must match the index's tactic names for the order and the tactic list of the shell seat to match
GROUP_EN = {"정찰": "Reconnaissance", "자원 개발": "Resource development", "초기 접근": "Initial access", "실행": "Execution",
            "방어 회피": "Defense evasion", "영향": "Impact", "영향성 평가": "Impact assessment", "공격 시나리오": "Attack scenarios"}
SAFE_NAME = re.compile(r"[A-Za-z0-9._-]+")
RE_CRUMB = re.compile(r"^\[[^\]]*\]\(Home\.md\)\s*>\s*(.+)$")
RE_VIA = re.compile(r"\[([^\]]+)\]\([A-Za-z0-9._-]+\.md\)")
RE_LINK = re.compile(r"\[[^\]]*\]\(([A-Za-z0-9._-]+)\.md(?:#[^)]*)?\)")
LAST = 10 ** 6   # pages of unknown order go at the end of the group, by name
SIDEBAR = "_Sidebar"   # page list tree (the same file as the GitHub wiki's side list)
RE_NAV = re.compile(r"^(\s*)[-*]\s+(?:\[([^\]]+)\]\(([A-Za-z0-9._-]+)\.md(?:#([^)\s]+))?\)|(.+?))\s*$")
IMPACT = "Impact-By-Scenario"   # impact by scenario: the table below a scenario heading (### [title](page.md)) has a 'check point' row
RE_SCEN = re.compile(r"^###\s+\[[^\]]+\]\(([A-Za-z0-9._-]+)\.md\)")
RE_POINT = re.compile(r"^\|\s*(?:대조 지점|Check point)\s*\|\s*([AB])\b")   # English wiki tables are read too


def group_of(name: str, text: str = "") -> str:
    """Page group: the index and Home are 'guide'; otherwise the path row says. Through the index it is the tactic, through another page that page's name,
    directly below it is 'guide', and without a path row it is 'other'."""
    if name in (INDEX, HOME):
        return GUIDE
    for line in text.splitlines()[:12]:
        m = RE_CRUMB.match(line.strip())
        if not m:
            continue
        parts = [p.strip() for p in m.group(1).split(" > ")]
        if len(parts) >= 3 and parts[0].endswith(f"({INDEX}.md)") and parts[1]:
            return GROUP_EN.get(parts[1], parts[1])
        via = RE_VIA.fullmatch(parts[0]) if len(parts) >= 2 else None   # e.g. [영향성 평가](Impact-Assessment.md) > 시나리오별 영향 (path row of a Korean page)
        return GROUP_EN.get(via.group(1), via.group(1)) if via else GUIDE
    return OTHER


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def index_order(text: str) -> tuple[list[str], dict[str, int]]:
    """From the first table of the index: (column header = tactic name, page name → order in the table). Order counts columns first, then top to bottom within each."""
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
    """Order of first link in the text (page name → order)."""
    order: dict[str, int] = {}
    for m in RE_LINK.finditer(text):
        order.setdefault(m.group(1), len(order))
    return order


def check_points(text: str) -> dict[str, str]:
    """From the impact-by-scenario page: (scenario page name → check point "A" or "B"). Scenarios without a check point are left out."""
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
    """Tactic names in the first table of the index page, in order. Empty list without an index."""
    path = wiki_dir / f"{INDEX}.md"
    return index_order(path.read_text(encoding="utf-8", errors="replace"))[0] if path.is_file() else []


def title_of(text: str, stem: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip() or stem
    return stem


def list_pages(wiki_dir: Path) -> list[dict]:
    """Page list: guide (Home, then the order Home links) → scenarios in the index table's tactic order → other. Files starting with `_` are left out.
    point is the check point identifying that scenario ("A"·"B", None if none)."""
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
        return (2, group, in_index.get(name, LAST), name)   # tactic names not in the index table

    pages.sort(key=key)
    return pages


def sidebar(wiki_dir: Path) -> list[dict]:
    """Page list tree: reads the indented list of `_Sidebar.md` into [{title, name, anchor, children}].
    A line without a link is a group name (name is an empty string). Lines pointing to missing pages are left out.
    A line pointing to a section inside a page, like `[section](page.md#section)`, puts that section's anchor in anchor (sub-items like the DVD wiki's side list)."""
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
    """Page file path for a safe name, otherwise None (paths outside the folder and subfolders are refused)."""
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

"""Wiki tab: safely reads the list and bodies of the Markdown documents in docs/wiki."""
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
    crumb = "[Wiki](Home.md) > [Attack scenarios](Attack-Scenarios.md) > {} > Title\n"
    (tmp_path / "Notes.md").write_text("no heading here\n## second level\n", encoding="utf-8")
    (tmp_path / "Attack-Scenarios.md").write_text(
        "# S\n\n| Reconnaissance | Execution |\n| --- | --- |\n| [b](B.md) | [x](X.md) |\n| [a](A.md) | |\n", encoding="utf-8")
    (tmp_path / "A.md").write_text("# A\n\n_Summary_\n\n" + crumb.format("Reconnaissance"), encoding="utf-8")
    (tmp_path / "B.md").write_text("intro\n# Real Title\n\n" + crumb.format("Reconnaissance"), encoding="utf-8")
    (tmp_path / "X.md").write_text("# X\n\n" + crumb.format("Execution"), encoding="utf-8")
    (tmp_path / "Stray.md").write_text("# Scenario not in the index\n\n" + crumb.format("Reconnaissance"), encoding="utf-8")
    (tmp_path / "Home.md").write_text("# H\n\n- [z](Zeta.md)\n- [g](Guide.md)\n", encoding="utf-8")
    (tmp_path / "Guide.md").write_text("# G\n\n[Wiki](Home.md) > G\n", encoding="utf-8")
    (tmp_path / "Zeta.md").write_text("# Z\n\n[Wiki](Home.md) > Z\n", encoding="utf-8")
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
    (tmp_path / "A.md").write_text("# A\n\n[Wiki](Home.md) > [Attack scenarios](Attack-Scenarios.md) > Reconnaissance > A\n", encoding="utf-8")
    assert wiki.list_pages(tmp_path) == [{"name": "A", "title": "A", "group": "Reconnaissance", "point": None}]


def test_check_points_come_from_the_impact_page(tmp_path):
    """A scenario's check point is read from the 'Check point' row of the impact-by-scenario document. Scenarios marked 'None' get none."""
    (tmp_path / "A.md").write_text("# A\n", encoding="utf-8")
    (tmp_path / "B.md").write_text("# B\n", encoding="utf-8")
    (tmp_path / "C.md").write_text("# C\n", encoding="utf-8")
    (tmp_path / "Impact-By-Scenario.md").write_text(
        "# Impact by scenario\n\n## Execution\n\n### [A](A.md)\n\n| Item | Content |\n| --- | --- |\n| Check point | A · release mismatch (DT&E) |\n\n"
        "### [B](B.md)\n\n| Check point | B · operational settings mismatch (OT&E) |\n\n### [C](C.md)\n\n| Check point | None (checked in the impact verdict) |\n",
        encoding="utf-8")
    by = {p["name"]: p["point"] for p in wiki.list_pages(tmp_path)}
    assert (by["A"], by["B"], by["C"]) == ("A", "B", None)


def _slug(text):   # same rule as console/static/wiki.js slugify. `code` and **bold** marks in titles are not in the screen text
    plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text).replace("`", "").replace("*", "")
    return re.sub(r"[^\w -]", "", plain.lower()).replace(" ", "-")


def _anchors(md):   # jump targets the screen makes from one document: headings (repeated headings get -1, -2 …) and <a id="…"></a>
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
    # the operational requirement table in the basic operations document uses the test definition values as is. When the provisional values in the test definition change, the document changes too
    raw = yaml.safe_load((REPO / "ivv" / "tests" / "T-0120.yaml").read_text(encoding="utf-8"))
    att, file = raw["mission"]["attitude"], raw["mission"]["file"]
    page = (WIKI / "Basic-Operations.md").read_text(encoding="utf-8")
    section = page.split("### Mission performance and operational requirements", 1)[1].split("\n## ", 1)[0]
    assert att["to"] == "LOS-0s" and f"{att['from'][:-1]} s to LOS" in section
    assert f"Within {att['limit_deg']:.1f}°" in section
    mode = raw["schedule"][att["commands"][-1] - 1]["at"]            # command that starts the attitude task (pointing mode)
    wait = int(att["from"][4:-1]) - int(mode[4:-1])
    assert f"starts {wait} s after the inertial pointing mode command ({mode[:-1]} s)" in section
    assert f"The {wait} s and the requirement of {att['limit_deg']:.1f}°" in section
    assert "[" + ", ".join(f"{q:g}" for q in att["target_q"]) + "]" in section
    assert f"{file['size_bytes']:,} bytes" in section and f"{file['min_pct']:g} %" in section
    row = next(line for line in page.splitlines() if line.startswith("| T-0120 "))
    assert all(f"+{item['at'][4:-1]} s" in row for item in raw["schedule"]), "times of the command schedule"
    other = yaml.safe_load((REPO / "ivv" / "tests" / "T-0121.yaml").read_text(encoding="utf-8"))
    assert (other["schedule"], other["mission"]) == (raw["schedule"], raw["mission"]), "the comparison test differs only in its conditions"


def test_missing_dir_is_empty(tmp_path):
    assert wiki.list_pages(tmp_path / "nope") == []


def test_read_page_rejects_unsafe_and_unknown_names():
    for bad in ["../README", "a/b", "..", ".", "", "Home.md/../x", "a\\b", "Home\n", "NoSuchPage"]:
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

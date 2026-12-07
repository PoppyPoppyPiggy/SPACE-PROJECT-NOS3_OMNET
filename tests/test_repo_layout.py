"""Relative links in repository documents lead to real files. Catches broken guidance after folders are moved or deleted."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\((?!https?://|#|mailto:)([^)#\s]+)")
# guide documents in use now
DOCS = ["README.md", "console/README.md", "live_ot/README.md", "tools/inet-patches/README.md",
        "scenarios/README.md", "experiments/README.md", "docs/wiki/Home.md", "docs/wiki/Learning-Resources.md"]


def test_relative_links_resolve():
    broken = []
    for name in DOCS:
        doc = REPO / name
        assert doc.exists(), name
        broken += [f"{name} → {t}" for t in LINK.findall(doc.read_text(encoding="utf-8"))
                   if not (doc.parent / t).exists()]
    assert broken == []

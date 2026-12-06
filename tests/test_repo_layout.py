"""저장소 문서의 상대 링크가 실제 파일로 이어지는지. 폴더를 옮기거나 지운 뒤 깨진 안내를 잡는다."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\((?!https?://|#|mailto:)([^)#\s]+)")
# 지금 쓰는 안내 문서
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

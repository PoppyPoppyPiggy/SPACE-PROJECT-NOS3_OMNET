"""저장소 문서의 상대 링크가 실제 파일로 이어지는지. 폴더를 옮기거나 지운 뒤 깨진 안내를 잡는다."""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\((?!https?://|#|mailto:)([^)#\s]+)")
# 지금 쓰는 안내 문서. docs/design·docs/superpowers의 옛 기록은 당시 경로를 그대로 둔다
DOCS = ["README.md", "console/README.md", "live_ot/README.md", "tools/inet-patches/README.md",
        "archive/README.md", "archive/phase1_spaceeco/README.md", "archive/pilot_a/README.md",
        "archive/live_02/README.md", "docs/design/04_testbed_plan.md", "scenarios/README.md",
        "experiments/README.md", "docs/design/02_docker_network_workflow_design.md",
        "docs/design/reviews/qtenv-quality-review.md"]


def test_relative_links_resolve():
    broken = []
    for name in DOCS:
        doc = REPO / name
        assert doc.exists(), name
        broken += [f"{name} → {t}" for t in LINK.findall(doc.read_text(encoding="utf-8"))
                   if not (doc.parent / t).exists()]
    assert broken == []

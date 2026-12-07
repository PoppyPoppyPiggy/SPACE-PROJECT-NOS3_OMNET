"""Policy flow codes (F0a·N5·O1…) do not appear as is in screen text. Codes go only into title tooltips.

Reads source text only, without running JS. Catches: old forms that drew codes as visible text (`class: "flowtag"`, `}, p.flow)`,
`(${p.flow…})`, `흐름 ${f.id}` and the like). Does not catch: code output in a new, different form. That is left to the visual check
(shot.py --eval) that looks for code-like text on the screen.
"""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "console" / "static"

# forms that drew codes as text. `${f.id}` used in keys, title or data attributes is not caught.
BANNED = [
    (r'class:\s*"(?:flowtag|m-id)"', "코드 꼬리표 클래스"),
    (r'\}\s*,\s*(?:[plhf])\.(?:flow|id)\s*\)', "자식으로 코드 변수를 그대로 그림"),
    (r'textContent\s*=\s*\w+\.flow\b', "코드를 textContent로 그림"),
    (r'\(\$\{\w+\.flow\b', "괄호 안에 코드"),
    (r'(?:(?<!정책 )흐름|방금:)\s*\$\{\w+\.(?:flow|id)\b', "라벨 뒤에 코드"),
    (r'\["정책 흐름",\s*p\.flow\]', "패킷 상세에 코드"),
    (r'\$\{h\.flow\} \$\{CTX', "구간 점 말풍선 앞머리가 코드"),
]


def _hits(name, text):
    return [f"{name}: {why}: {m.group(0)}" for pat, why in BANNED for m in re.finditer(pat, text)]


def test_no_flow_code_is_rendered_as_visible_text():
    bad = []
    for p in sorted(STATIC.glob("*.js")):
        bad += _hits(p.name, p.read_text(encoding="utf-8"))
    assert bad == []


def test_the_pattern_catches_the_old_forms():
    old = '''
      el("span", { class: "flowtag" }, p.flow)
      const what = `${L(p.src)}${p.flow ? ` (${p.flow.replace("↩", "")})` : ""}`;
      facts.push(["정책 흐름", p.flow]);
      pushEvent("bad", `흐름 ${f.id} 뚫림`);
      t.textContent = l.flow;
      el("b", { class: "mono" }, h.flow), " ", step.title
      el("b", {}, `방금: ${p.flow} ${p.name}`)
    '''
    assert len(_hits("old", old)) >= 6

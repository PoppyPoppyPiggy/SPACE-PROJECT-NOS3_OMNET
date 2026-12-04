"""화면 글에 정책 흐름 코드(F0a·N5·O1…)가 그대로 나오지 않는다. 코드는 title 말풍선에만 둔다.

JS를 돌리지 않고 소스 글만 본다. 잡는 것: 코드를 보이는 글로 그리던 옛 꼴(`class: "flowtag"`, `}, p.flow)`,
`(${p.flow…})`, `흐름 ${f.id}` 따위). 못 잡는 것: 새로 생긴 다른 꼴의 코드 출력. 그건 화면에서 코드 모양 글을
찾는 눈 검사(shot.py --eval)가 맡는다.
"""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "console" / "static"

# 코드를 글로 그리던 꼴. 키·title·data 속성에 쓰는 `${f.id}`는 잡지 않는다.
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

"""Policy flow codes (F0a·N5·O1…) do not appear as is in screen text. Codes go only into title tooltips.

Reads source text only, without running JS. Catches: old forms that drew codes as visible text (`class: "flowtag"`, `}, p.flow)`,
`(${p.flow…})`, `Flow ${f.id}` and the like). Does not catch: code output in a new, different form. That is left to the visual check
(shot.py --eval) that looks for code-like text on the screen.
"""
import re
from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "console" / "static"

# forms that drew codes as text. `${f.id}` used in keys, title or data attributes is not caught.
BANNED = [
    (r'class:\s*"(?:flowtag|m-id)"', "code tag class"),
    (r'\}\s*,\s*(?:[plhf])\.(?:flow|id)\s*\)', "code variable drawn as a child"),
    (r'textContent\s*=\s*\w+\.flow\b', "code drawn as textContent"),
    (r'\(\$\{\w+\.flow\b', "code in parentheses"),
    (r'(?:(?<![Pp]olicy )\b[Ff]low|Just now:)\s*\$\{\w+\.(?:flow|id)\b', "code after a label"),
    (r'\["Policy flow",\s*p\.flow\]', "code in packet details"),
    (r'\$\{h\.flow\} \$\{CTX', "code at the head of the pass point tooltip"),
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
      facts.push(["Policy flow", p.flow]);
      pushEvent("bad", `Flow ${f.id} breached`);
      t.textContent = l.flow;
      el("b", { class: "mono" }, h.flow), " ", step.title
      el("b", {}, `Just now: ${p.flow} ${p.name}`)
    '''
    assert len(_hits("old", old)) >= 6

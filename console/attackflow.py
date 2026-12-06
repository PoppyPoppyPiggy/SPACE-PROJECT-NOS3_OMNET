"""시나리오 탭의 Attack Flow: Attack Flow Builder 파일(.afb)을 화면이 그릴 상자와 연결로 바꾼다(서버 없이 쓰는 순수 함수).

빌더(MITRE CTID, https://center-for-threat-informed-defense.github.io/attack-flow/ui/)가 저장하는 형식을 그대로 읽는다.
`objects` 한 목록에 상자(id = 틀 이름, instance = 식별자, properties, anchors), 닻(latches), 선(source·target = 래치)이 들어 있고
`layout`이 상자의 중심 좌표다. 선의 방향은 source → target이다. 빌더에서 고쳐 저장한 파일을 같은 자리에 두면 화면이 따라 바뀐다."""
from __future__ import annotations

import json
import re
from pathlib import Path

SAFE_FILE = re.compile(r"[A-Za-z0-9._-]+\.(?:afb|png|json)")
SUFFIX = ".afb"
OPERATORS = {"OR_operator": "OR", "AND_operator": "AND"}
LINE, FLOW = "dynamic_line", "flow"


def _props(pairs) -> dict:
    """빌더의 속성([[이름, 값], ...]) → dict. 형식이 다르면 빈 dict."""
    try:
        return {k: v for k, v in pairs}
    except (TypeError, ValueError):
        return {}


def _split(text) -> tuple[str, str]:
    """"ST0003 초기 접근" → ("ST0003", "초기 접근"). 번호가 없으면 ("", 글)."""
    text = str(text or "").strip()
    head, _, tail = text.partition(" ")
    return (head, tail.strip()) if any(c.isdigit() for c in head) else ("", text)


def _node(obj: dict, pos) -> dict:
    kind, p = obj["id"], _props(obj.get("properties"))
    node = {"id": obj["instance"], "kind": kind, "name": "", "text": "", "x": pos[0], "y": pos[1]}
    if kind in OPERATORS:
        return {**node, "kind": "operator", "name": p.get("operator") or OPERATORS[kind]}
    if kind == "action":
        ttp = _props(p.get("ttp"))   # 옛 파일은 tactic_id·technique_id에 적는다
        node["tactic_id"], node["tactic"] = _split(ttp.get("tactic") or p.get("tactic_id"))
        node["technique_id"], node["technique"] = _split(ttp.get("technique") or p.get("technique_id"))
    if kind == "condition":
        return {**node, "name": str(p.get("description") or "")}
    ident = next((p[k] for k in ("detection_id", "mitigation_id", "countermeasure_id") if p.get(k)), "")
    return {**node, "name": str(p.get("name") or p.get("abstract") or ""), "text": str(p.get("description") or p.get("content") or ""),
            **({"ident": str(ident)} if ident else {}), **({"system": str(p["system"])} if p.get("system") else {})}


def parse(doc: dict) -> dict:
    """빌더 파일 → {name, description, scope, author, nodes, links}. 상자가 아닌 것(닻·래치·손잡이)은 연결을 잇는 데만 쓴다."""
    objects = [o for o in doc.get("objects") or [] if isinstance(o, dict) and "id" in o and "instance" in o]
    layout = doc.get("layout") or {}
    by_id = {o["instance"]: o for o in objects}
    flow = _props(next((o.get("properties") for o in objects if o["id"] == FLOW), None))
    owner = {}   # 래치 → (상자, 닻 이름)
    nodes = []
    for o in objects:
        if not isinstance(o.get("anchors"), dict):
            continue
        nodes.append(_node(o, layout.get(o["instance"]) or [0, 0]))
        for key, anchor in o["anchors"].items():
            for latch in (by_id.get(anchor) or {}).get("latches") or []:
                owner[latch] = (o["instance"], key)
    links = []
    for o in objects:
        src, dst = owner.get(o.get("source")), owner.get(o.get("target"))
        if o["id"] != LINE or not src or not dst:
            continue
        link = {"src": src[0], "dst": dst[0]}
        if str(src[1]).startswith("branch:"):
            link["branch"] = str(src[1]).split(":", 1)[1]
        links.append(link)
    return {"name": str(flow.get("name") or ""), "description": str(flow.get("description") or ""), "scope": str(flow.get("scope") or ""),
            "author": str(_props(flow.get("author")).get("name") or ""), "nodes": nodes, "links": links}


def file_path(folder: Path, name: str) -> Path | None:
    """흐름 폴더 안의 파일 하나(.afb, .png, .json). 이름이 안전하지 않거나 없으면 None."""
    if not SAFE_FILE.fullmatch(name or ""):
        return None
    path = folder / name
    return path if path.is_file() else None


def list_flows(folder: Path) -> list[dict]:
    """폴더의 .afb마다 parse 결과에 id(파일 이름)와 곁 파일(files: afb, png, png_dark, stix)을 붙인다. 읽지 못한 파일은 error를 담는다.
    그림(png = 밝은 바탕, png_dark = 어두운 바탕)은 빌더의 Save as Image로 내보낸 것이다. 콘솔은 그림 대신 상자와 연결로 차트를 그린다."""
    out = []
    for path in sorted(folder.glob(f"*{SUFFIX}")) if folder.is_dir() else []:
        files = {"afb": path.name}
        for key, name in (("png", f"{path.stem}.png"), ("png_dark", f"{path.stem}-dark.png"), ("stix", f"{path.stem}.stix.json")):
            if (folder / name).is_file():
                files[key] = name
        try:
            flow = parse(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            flow = {"name": path.stem, "description": "", "scope": "", "author": "", "nodes": [], "links": [], "error": str(e)}
        out.append({"id": path.stem, **flow, "files": files})
    return out

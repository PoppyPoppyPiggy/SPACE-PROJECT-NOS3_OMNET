"""Attack Flow of the scenario tab: turns an Attack Flow Builder file (.afb) into the boxes and links the screen draws (pure functions, no server needed).

Reads the format the builder (MITRE CTID, https://center-for-threat-informed-defense.github.io/attack-flow/ui/) saves, as is.
One list `objects` holds boxes (id = template name, instance = identifier, properties, anchors), anchors (latches) and lines (source·target = latches), and
`layout` holds the box centre coordinates. A line goes from source → target. If a file edited and saved in the builder is put in the same place, the screen follows."""
from __future__ import annotations

import json
import re
from pathlib import Path

SAFE_FILE = re.compile(r"[A-Za-z0-9._-]+\.(?:afb|png|json)")
SUFFIX = ".afb"
OPERATORS = {"OR_operator": "OR", "AND_operator": "AND"}
LINE, FLOW = "dynamic_line", "flow"


def _props(pairs) -> dict:
    """Builder properties ([[name, value], ...]) → dict. Empty dict if the format differs."""
    try:
        return {k: v for k, v in pairs}
    except (TypeError, ValueError):
        return {}


def _split(text) -> tuple[str, str]:
    """"ST0003 초기 접근" → ("ST0003", "초기 접근"). ("", text) if there is no number."""
    text = str(text or "").strip()
    head, _, tail = text.partition(" ")
    return (head, tail.strip()) if any(c.isdigit() for c in head) else ("", text)


def _node(obj: dict, pos) -> dict:
    kind, p = obj["id"], _props(obj.get("properties"))
    node = {"id": obj["instance"], "kind": kind, "name": "", "text": "", "x": pos[0], "y": pos[1]}
    if kind in OPERATORS:
        return {**node, "kind": "operator", "name": p.get("operator") or OPERATORS[kind]}
    if kind == "action":
        ttp = _props(p.get("ttp"))   # older files write it in tactic_id·technique_id
        node["tactic_id"], node["tactic"] = _split(ttp.get("tactic") or p.get("tactic_id"))
        node["technique_id"], node["technique"] = _split(ttp.get("technique") or p.get("technique_id"))
    if kind == "condition":
        return {**node, "name": str(p.get("description") or "")}
    ident = next((p[k] for k in ("detection_id", "mitigation_id", "countermeasure_id") if p.get(k)), "")
    return {**node, "name": str(p.get("name") or p.get("abstract") or ""), "text": str(p.get("description") or p.get("content") or ""),
            **({"ident": str(ident)} if ident else {}), **({"system": str(p["system"])} if p.get("system") else {})}


def parse(doc: dict) -> dict:
    """Builder file → {name, description, scope, author, nodes, links}. Things that are not boxes (anchors, latches, handles) are used only to connect links."""
    objects = [o for o in doc.get("objects") or [] if isinstance(o, dict) and "id" in o and "instance" in o]
    layout = doc.get("layout") or {}
    by_id = {o["instance"]: o for o in objects}
    flow = _props(next((o.get("properties") for o in objects if o["id"] == FLOW), None))
    owner = {}   # latch → (box, anchor name)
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
    """One file in the flow folder (.afb, .png, .json). None if the name is unsafe or the file is missing."""
    if not SAFE_FILE.fullmatch(name or ""):
        return None
    path = folder / name
    return path if path.is_file() else None


def list_flows(folder: Path) -> list[dict]:
    """For each .afb in the folder, adds id (file name) and side files (files: afb, png, png_dark, stix) to the parse result. A file that cannot be read holds error.
    The images (png = light background, png_dark = dark background) were exported with the builder's Save as Image. The console draws the chart from boxes and links instead of images."""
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

"""Shell seat card: adds real commands (node quick commands, reachability check per path) and the last result per path
to the seats content of explain.yaml. No attack commands are included. Each path has only one TCP reachability check line."""
import netcmds


def _button(b: dict, banner_cmds: list[dict]) -> dict | None:
    """A button resolves to the first quick command containing match. None if there is none (only that button is dropped)."""
    for c in banner_cmds:
        if b["match"] in c["cmd"]:
            return {"label": b["label"], "cmd": c["cmd"]}
    return None


def _step(s: dict, banner_cmds: list[dict]) -> dict:
    buttons = [x for x in (_button(b, banner_cmds) for b in s.get("buttons") or []) if x]
    return {"text": s["text"], "small": s.get("small", ""), "action": s.get("action"),
            "label": s.get("label"), "buttons": buttons}


def _last(flow: str, conns: list[dict]) -> dict | None:
    """fields of the most recent row of this flow in conns (most recent row first)."""
    for c in conns:
        f = c.get("fields") or {}
        if f.get("flow_id") == flow:
            return f
    return None


def _path(p: dict, by_flow: dict, explain_flows: dict, bindings: dict, tools: set[str], conns: list[dict]) -> dict:
    f = by_flow.get(p["flow"])
    ip = ((bindings.get(f["dst"]) or {}).get("ip")) if f else None
    cmd = netcmds.reach_command(ip, f["port"], f.get("proto", ""), tools) if f and ip and f.get("port") else None
    ex = explain_flows.get(p["flow"]) or {}
    return {"flow": p["flow"], "name": p["name"], "touches": p["touches"],
            "impact": ex.get("impact") or ex.get("why", ""), "cmd": cmd, "last": _last(p["flow"], conns)}


def seat_view(node: str, seat: dict, flows: list[dict], explain_flows: dict, bindings: dict,
              tools: set[str], banner_cmds: list[dict], conns: list[dict]) -> dict:
    by_flow = {f["id"]: f for f in flows}
    return {"node": node, "role": seat["role"], "note": seat.get("note", ""), "lede": seat.get("lede", ""),
            "can_see": seat.get("can_see", ""), "paths_note": seat.get("paths_note", ""),   # sentence introducing the path list (folds together with the list)
            "steps": [_step(s, banner_cmds) for s in seat.get("steps") or []],
            "paths": [_path(p, by_flow, explain_flows, bindings, tools, conns) for p in seat.get("paths") or []],
            "meaning": seat.get("meaning") or {}}

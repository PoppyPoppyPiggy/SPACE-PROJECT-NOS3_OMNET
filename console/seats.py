"""셸 자리 카드: explain.yaml의 seats 내용에 실제 명령(노드 빠른 명령, 경로별 도달 확인)과
경로별 마지막 결과를 붙인다. 공격 명령은 넣지 않는다. 경로마다 TCP 도달 확인 한 줄뿐이다."""
import netcmds


def _button(b: dict, banner_cmds: list[dict]) -> dict | None:
    """단추는 match를 담은 첫 빠른 명령으로 푼다. 없으면 None(그 단추만 뺀다)."""
    for c in banner_cmds:
        if b["match"] in c["cmd"]:
            return {"label": b["label"], "cmd": c["cmd"]}
    return None


def _step(s: dict, banner_cmds: list[dict]) -> dict:
    buttons = [x for x in (_button(b, banner_cmds) for b in s.get("buttons") or []) if x]
    return {"text": s["text"], "small": s.get("small", ""), "action": s.get("action"),
            "label": s.get("label"), "buttons": buttons}


def _last(flow: str, conns: list[dict]) -> dict | None:
    """conns(최근 줄이 앞)에서 이 흐름의 가장 최근 줄의 fields."""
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
            "can_see": seat.get("can_see", ""), "paths_note": seat.get("paths_note", ""),   # 경로 목록을 소개하는 문장(목록과 함께 접힌다)
            "steps": [_step(s, banner_cmds) for s in seat.get("steps") or []],
            "paths": [_path(p, by_flow, explain_flows, bindings, tools, conns) for p in seat.get("paths") or []],
            "meaning": seat.get("meaning") or {}}

#!/usr/bin/env python3
"""노드 셸 콘솔의 안내문: 역할, 주소, 이 노드가 시작하는 흐름의 예시 명령, 들어오는 흐름."""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOT = ROOT.parent / "sot" / "current_02"
BINDINGS = ROOT / "simulations" / "generated" / "bindings.json"
POSTGRES_PORT = 5432


def role_of(node: str) -> str:
    if node.endswith("-db"):
        return "PostgreSQL 16(실제 DB)"
    if node.endswith(("-api", "-objects")):
        return "임시 HTTP 서버(443, TLS 없음)"
    return "요청을 보내는 쪽(서버 없음)"


def example_command(flow: dict, ip: str) -> str:
    """이 노드에서 흐름 하나를 직접 보내 보는 명령."""
    if flow["port"] == POSTGRES_PORT:
        return f"psql -h {ip} -U postgres -c \"select now(), '{flow['id']}'\""
    return f"wget -qO- http://{ip}:443/{flow['id']}"


def main() -> None:
    node = sys.argv[1]
    topo = yaml.safe_load((SOT / "topology.yaml").read_text())
    policy = yaml.safe_load((SOT / "policy.yaml").read_text())
    endpoints = {e["node"]: e for e in json.loads(BINDINGS.read_text())["endpoints"]}
    topo_node = next(x for x in topo["nodes"] if x["id"] == node)
    site = next((s["name"] for s in topo["sites"] if topo_node["zone"].startswith(s["id"])), "")
    ep = endpoints[node]
    lines = [f"■ {node} · {site} · {role_of(node)}",
             f"  lab0 {ep['ip']}/{ep['prefixlen']}  MAC {ep['mac']}  게이트웨이 {ep['gateway']} (INET 라우터)",
             "  이 셸의 트래픽도 INET 시뮬레이션 망을 지난다. 시뮬레이션을 멈추면 밖으로 나가지 못한다.", ""]
    outgoing = [f for f in policy["flows"] if f["src"] == node]
    incoming = [f for f in policy["flows"] if f["dst"] == node]
    if outgoing:
        lines.append("  이 노드가 시작하는 흐름(복사해서 실행):")
        for f in outgoing:
            cmd = example_command(f, endpoints[f["dst"]]["ip"])
            lines.append(f"    {cmd:<62} # {f['id']} → {f['dst']}")
    if incoming:
        lines.append("  들어오는 흐름: " + ", ".join(f"{f['id']}←{f['src']}" for f in incoming))
    if node.endswith("-db"):
        lines.append("  DB 확인: psql -U postgres -c 'select count(*) from pg_stat_activity'")
    lines += ["  그 밖에: ip addr · ip route · ip neigh · ping <IP>", ""]
    print("\n".join(lines))


if __name__ == "__main__":
    main()

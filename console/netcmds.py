"""노드 셸에서 망을 살펴보는 명령: 주소·경로·이웃, 게이트웨이, TTL, 홉 추적, 포트.

컨테이너마다 든 도구가 다르다(업무 컨테이너는 busybox, OT 장비는 python3뿐). 그래서 있는 도구만으로 만든다.
명령은 그대로 붙여 넣어 돌릴 수 있게 실제 주소를 넣는다.
"""

# 컨테이너에 있는지 묻는 도구. 순서는 뜻이 없다
import re

# 정책 흐름 번호처럼 생긴 글자(F1, O7, N11, F0a …)
FLOW_CODE = re.compile(r"(?<![A-Za-z0-9])[FNOSC][0-9]{1,2}[a-e]?(?![A-Za-z0-9])")

TOOLS = ("ip", "ping", "traceroute", "arping", "nc", "ss", "netstat", "python3", "cat")
PROBE = "for t in " + " ".join(TOOLS) + "; do command -v $t >/dev/null 2>&1 && echo $t; done"


def tools_from(output: str) -> set[str]:
    """PROBE를 컨테이너에서 돌린 출력에서 도구 이름만 고른다."""
    return {line.strip() for line in output.splitlines()} & set(TOOLS)


def pick_peers(node: str, flows: list[dict]) -> list[dict]:
    """이 노드와 정책 흐름으로 이어진 상대 가운데 허용 하나, 차단 하나. 나가는 흐름을 먼저 본다.
    돌려주는 항목: {"node", "port"(나가는 흐름일 때만), "expect"}"""
    out = [{"node": f["dst"], "port": f["port"], "expect": f["expect"]} for f in flows if f["src"] == node]
    inc = [{"node": f["src"], "port": None, "expect": f["expect"]} for f in flows if f["dst"] == node]
    peers, seen = [], set()
    for expect in ("allow", "deny"):
        for p in out + inc:
            if p["expect"] == expect and p["node"] not in seen and p["node"] != node:
                peers.append(p)
                seen.add(p["node"])
                break
    return peers


def _ttl_connect(ip: str, port: int, ttl: int) -> str:
    """ping이 없는 컨테이너에서 TTL을 정해 TCP 연결을 걸어 보는 python 한 줄."""
    return ('python3 -c "import socket as s; c = s.socket(); c.settimeout(3); '
            f"c.setsockopt(s.IPPROTO_IP, s.IP_TTL, {ttl}); print(c.connect_ex(('{ip}', {port})))\"")


def _nc_reach(ip: str, port: int) -> str:
    """nc로 TCP 포트에 도달하는지 보는 한 줄. 연결 실패가 방화벽 차단을 뜻하지는 않으므로 관측한 것만 출력한다."""
    return f"nc -w 3 {ip} {port} < /dev/null && echo reached || echo not reached"


def reach_command(ip: str, port: int, proto: str, tools: set[str]) -> str | None:
    """경로 하나의 TCP 도달 확인 한 줄. UDP이거나 nc·python3이 둘 다 없으면 None."""
    if proto != "tcp":
        return None
    if "nc" in tools:
        return _nc_reach(ip, port)
    if "python3" in tools:
        return ('python3 -c "import socket as s; c = s.socket(); c.settimeout(3); '
                f"print('reached' if c.connect_ex(('{ip}', {port})) == 0 else 'not reached')\"")
    return None


def net_commands(me: dict, peers: list[dict], tools: set[str]) -> list[dict]:
    """네트워크 점검 명령 목록. 항목: {"cmd", "why", "kind": "net"}.

    me: {"ip", "gateway", "ifname"}, peers: [{"label", "ip", "port"(없으면 None), "expect"}], tools: 컨테이너에 있는 도구.
    """
    rows: list[tuple[str, str]] = []
    dev, gw = me.get("ifname") or "lab0", me.get("gateway")

    # 이 노드 자신
    if "ip" in tools:
        rows += [(f"ip addr show {dev}", "Address and MAC of this node"),
                 ("ip route", "Routing table: the gateway for packets to other networks"),
                 ("ip neigh", "ARP table: devices on the same network whose MAC address is known")]
    elif "cat" in tools:
        rows += [(f"cat /sys/class/net/{dev}/address", "MAC of this node"),
                 ("cat /proc/net/arp", "ARP table: devices on the same network whose MAC address is known")]
    if "cat" in tools:
        rows.append(("cat /proc/sys/net/ipv4/ip_default_ttl", "Initial TTL of the packets this node sends"))
    if "ss" in tools:
        rows.append(("ss -tln", "TCP ports this node is listening on"))
    elif "netstat" in tools:
        rows.append(("netstat -tln", "TCP ports this node is listening on"))

    # 게이트웨이(구역을 나가는 첫 홉)
    if gw and "ping" in tools:
        rows.append((f"ping -c 3 {gw}", "Round-trip time to the gateway (firewall). The ttl= value is the TTL left in the reply packet"))
    if gw and "arping" in tools:
        rows.append((f"arping -c 2 -I {dev} {gw}", "Finds the MAC address of the gateway with an ARP request"))

    # 다른 노드까지: 왕복, TTL, 홉, 포트
    for i, p in enumerate(peers):
        name, ip, port = p["label"], p["ip"], p.get("port")
        deny = " (to be blocked by policy)" if p["expect"] == "deny" else ""
        if "ping" in tools:
            rows.append((f"ping -c 3 {ip}", f"Round-trip time to {name}. The TTL drops by 1 at each hop{deny}"))
            if i == 0:
                rows.append((f"ping -c 1 -t 1 {ip}", "Sends with TTL 1: the first hop drops the packet and replies Time to live exceeded"))
                rows.append((f"ping -c 1 -t 3 {ip}", "Sends with TTL 3: dropped at the third hop. Raise the TTL step by step to see which hop is reached"))
        if "traceroute" in tools:
            rows.append((f"traceroute -n -q 1 -w 2 -m 8 {ip}", f"Shows the hops on the way to {name}, raising the TTL from 1{deny}"))
        if port and "nc" in tools:
            rows.append((_nc_reach(ip, port), f"Whether port {port} of {name} is reached{deny}"))
        if port and "ping" not in tools and "python3" in tools:
            rows.append((_ttl_connect(ip, port, 64), f"TCP connection to port {port} of {name} (0 means connected){deny}"))
            if i == 0:
                rows.append((_ttl_connect(ip, port, 1), "TCP connection with TTL 1: dropped at the first hop, so it prints a non-zero value"))
    if not peers:
        if "ping" in tools:
            rows.append(("ping -c 1 -t 1 <IP>", "Sends with TTL 1: the first hop drops the packet and replies Time to live exceeded"))
        if "traceroute" in tools:
            rows.append(("traceroute -n -q 1 -w 2 -m 8 <IP>", "Shows the hops on the path, raising the TTL from 1"))
    return [{"cmd": cmd, "why": why, "kind": "net"} for cmd, why in rows]


def screen_commands(rows: list[dict]) -> list[dict]:
    """빠른 명령 줄을 화면용으로: 설명에서 정책 흐름 번호를 빼 flows에 옮기고 남는 구두점을 다듬는다.
    명령 글자(cmd)는 셸에 그대로 넣는 것이라 건드리지 않는다."""
    out = []
    for r in rows:
        why = r.get("why") or ""
        codes = FLOW_CODE.findall(why)
        if codes:
            why = FLOW_CODE.sub("", why)
            why = re.sub(r"\s*,\s*(?=[)\]]|$)", "", why)      # "(차단 대상, )" → "(차단 대상)"
            why = re.sub(r"\(\s*,?\s*\)", "", why)           # 빈 괄호
            why = re.sub(r"\(\s*,\s*", "(", why)             # "(, 값" → "(값"
            why = re.sub(r"\s*,\s*,", ",", why)
            why = re.sub(r"\s{2,}", " ", why).strip()
            why = re.sub(r"\s+(?=[)])", "", why)
            if why.startswith("→"):
                why = "→ " + why[1:].strip()
        out.append(dict(r, why=why, flows=codes))
    return out

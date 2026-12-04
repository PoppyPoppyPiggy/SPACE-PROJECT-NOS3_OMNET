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
    return f"nc -w 3 {ip} {port} < /dev/null && echo 도달 || echo 미도달"


def reach_command(ip: str, port: int, proto: str, tools: set[str]) -> str | None:
    """경로 하나의 TCP 도달 확인 한 줄. UDP이거나 nc·python3이 둘 다 없으면 None."""
    if proto != "tcp":
        return None
    if "nc" in tools:
        return _nc_reach(ip, port)
    if "python3" in tools:
        return ('python3 -c "import socket as s; c = s.socket(); c.settimeout(3); '
                f"print('도달' if c.connect_ex(('{ip}', {port})) == 0 else '미도달')\"")
    return None


def net_commands(me: dict, peers: list[dict], tools: set[str]) -> list[dict]:
    """네트워크 점검 명령 목록. 항목: {"cmd", "why", "kind": "net"}.

    me: {"ip", "gateway", "ifname"}, peers: [{"label", "ip", "port"(없으면 None), "expect"}], tools: 컨테이너에 있는 도구.
    """
    rows: list[tuple[str, str]] = []
    dev, gw = me.get("ifname") or "lab0", me.get("gateway")

    # 이 노드 자신
    if "ip" in tools:
        rows += [(f"ip addr show {dev}", "이 노드의 주소와 MAC"),
                 ("ip route", "라우팅 테이블: 다른 망으로 가는 패킷의 게이트웨이"),
                 ("ip neigh", "ARP 테이블: 같은 망에서 MAC 주소를 확인한 장비")]
    elif "cat" in tools:
        rows += [(f"cat /sys/class/net/{dev}/address", "이 노드의 MAC"),
                 ("cat /proc/net/arp", "ARP 테이블: 같은 망에서 MAC 주소를 확인한 장비")]
    if "cat" in tools:
        rows.append(("cat /proc/sys/net/ipv4/ip_default_ttl", "이 노드가 송신하는 패킷의 초기 TTL"))
    if "ss" in tools:
        rows.append(("ss -tln", "이 노드가 수신 대기 중인 TCP 포트"))
    elif "netstat" in tools:
        rows.append(("netstat -tln", "이 노드가 수신 대기 중인 TCP 포트"))

    # 게이트웨이(구역을 나가는 첫 홉)
    if gw and "ping" in tools:
        rows.append((f"ping -c 3 {gw}", "게이트웨이(방화벽)까지 왕복 시간. ttl= 값은 응답 패킷에 남은 TTL이다"))
    if gw and "arping" in tools:
        rows.append((f"arping -c 2 -I {dev} {gw}", "ARP 요청으로 게이트웨이의 MAC 주소를 확인한다"))

    # 다른 노드까지: 왕복, TTL, 홉, 포트
    for i, p in enumerate(peers):
        name, ip, port = p["label"], p["ip"], p.get("port")
        deny = " (정책상 차단 대상)" if p["expect"] == "deny" else ""
        if "ping" in tools:
            rows.append((f"ping -c 3 {ip}", f"{name}까지 왕복 시간. 홉을 지날 때마다 TTL이 1씩 줄어든다{deny}"))
            if i == 0:
                rows.append((f"ping -c 1 -t 1 {ip}", "TTL 1로 송신: 첫 홉이 패킷을 폐기하고 Time to live exceeded를 응답한다"))
                rows.append((f"ping -c 1 -t 3 {ip}", "TTL 3으로 송신: 세 번째 홉에서 폐기된다. TTL을 늘리며 도달하는 홉을 확인한다"))
        if "traceroute" in tools:
            rows.append((f"traceroute -n -q 1 -w 2 -m 8 {ip}", f"TTL을 1부터 늘려 {name}까지 경유하는 홉을 표시한다{deny}"))
        if port and "nc" in tools:
            rows.append((_nc_reach(ip, port), f"{name}의 {port} 포트 도달 여부{deny}"))
        if port and "ping" not in tools and "python3" in tools:
            rows.append((_ttl_connect(ip, port, 64), f"{name}의 {port} 포트에 TCP 연결(0이면 연결 성공){deny}"))
            if i == 0:
                rows.append((_ttl_connect(ip, port, 1), "TTL 1로 TCP 연결: 첫 홉에서 폐기되어 0이 아닌 값을 출력한다"))
    if not peers:
        if "ping" in tools:
            rows.append(("ping -c 1 -t 1 <IP>", "TTL 1로 송신: 첫 홉이 패킷을 폐기하고 Time to live exceeded를 응답한다"))
        if "traceroute" in tools:
            rows.append(("traceroute -n -q 1 -w 2 -m 8 <IP>", "TTL을 1부터 늘려 경유하는 홉을 표시한다"))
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

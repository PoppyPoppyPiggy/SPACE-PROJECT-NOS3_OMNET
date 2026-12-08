"""Commands to inspect the network from a node shell: addresses, routes, neighbours, gateway, TTL, hop trace, ports.

Each container has different tools (business containers have busybox, OT devices only python3), so commands are built from the tools present.
Commands contain real addresses so they can be pasted and run as is.
"""

# tools to ask the container about. The order has no meaning
import re

# text that looks like a policy flow number (F1, O7, N11, F0a …)
FLOW_CODE = re.compile(r"(?<![A-Za-z0-9])[FNOSC][0-9]{1,2}[a-e]?(?![A-Za-z0-9])")

TOOLS = ("ip", "ping", "traceroute", "arping", "nc", "ss", "netstat", "python3", "cat")
PROBE = "for t in " + " ".join(TOOLS) + "; do command -v $t >/dev/null 2>&1 && echo $t; done"


def tools_from(output: str) -> set[str]:
    """Pick only tool names from the output of running PROBE in the container."""
    return {line.strip() for line in output.splitlines()} & set(TOOLS)


def pick_peers(node: str, flows: list[dict]) -> list[dict]:
    """Among the peers linked to this node by policy flows, one allowed and one blocked. Outgoing flows are checked first.
    Returned item: {"node", "port" (only for outgoing flows), "expect"}"""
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
    """Python one-liner that sets the TTL and tries a TCP connection, for containers without ping."""
    return ('python3 -c "import socket as s; c = s.socket(); c.settimeout(3); '
            f"c.setsockopt(s.IPPROTO_IP, s.IP_TTL, {ttl}); print(c.connect_ex(('{ip}', {port})))\"")


def _nc_reach(ip: str, port: int) -> str:
    """One line that checks with nc whether a TCP port is reachable. A failed connection does not mean a firewall drop, so only what was observed is printed."""
    return f"nc -w 3 {ip} {port} < /dev/null && echo reached || echo not reached"


def reach_command(ip: str, port: int, proto: str, tools: set[str]) -> str | None:
    """One TCP reachability check line for a path. None for UDP or when neither nc nor python3 exists."""
    if proto != "tcp":
        return None
    if "nc" in tools:
        return _nc_reach(ip, port)
    if "python3" in tools:
        return ('python3 -c "import socket as s; c = s.socket(); c.settimeout(3); '
                f"print('reached' if c.connect_ex(('{ip}', {port})) == 0 else 'not reached')\"")
    return None


def net_commands(me: dict, peers: list[dict], tools: set[str]) -> list[dict]:
    """Network check command list. Item: {"cmd", "why", "kind": "net"}.

    me: {"ip", "gateway", "ifname"}, peers: [{"label", "ip", "port" (None if absent), "expect"}], tools: tools present in the container.
    """
    rows: list[tuple[str, str]] = []
    dev, gw = me.get("ifname") or "lab0", me.get("gateway")

    # this node itself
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

    # gateway (first hop out of the zone)
    if gw and "ping" in tools:
        rows.append((f"ping -c 3 {gw}", "Round-trip time to the gateway (firewall). The ttl= value is the TTL left in the reply packet"))
    if gw and "arping" in tools:
        rows.append((f"arping -c 2 -I {dev} {gw}", "Finds the MAC address of the gateway with an ARP request"))

    # to another node: round trip, TTL, hops, port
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
    """Quick command rows for the screen: move policy flow numbers from the description to flows and tidy the leftover punctuation.
    The command text (cmd) goes into the shell as is, so it is not touched."""
    out = []
    for r in rows:
        why = r.get("why") or ""
        codes = FLOW_CODE.findall(why)
        if codes:
            why = FLOW_CODE.sub("", why)
            why = re.sub(r"\s*,\s*(?=[)\]]|$)", "", why)      # "(to block, )" → "(to block)"
            why = re.sub(r"\(\s*,?\s*\)", "", why)           # empty parentheses
            why = re.sub(r"\(\s*,\s*", "(", why)             # "(, value" → "(value"
            why = re.sub(r"\s*,\s*,", ",", why)
            why = re.sub(r"\s{2,}", " ", why).strip()
            why = re.sub(r"\s+(?=[)])", "", why)
            if why.startswith("→"):
                why = "→ " + why[1:].strip()
        out.append(dict(r, why=why, flows=codes))
    return out

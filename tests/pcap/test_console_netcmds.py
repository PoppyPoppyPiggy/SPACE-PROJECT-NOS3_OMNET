"""Network check commands in the web console: only tools present in the container are used, with real addresses filled in so they can be pasted."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import netcmds  # noqa: E402

ME = {"ip": "10.10.40.10", "gateway": "10.10.40.1", "ifname": "lab0"}
PEERS = [{"label": "Test DMZ relay", "ip": "10.20.35.10", "port": 443, "expect": "allow"},
         {"label": "Test DB", "ip": "10.20.30.12", "port": 5432, "expect": "deny"}]
BUSYBOX = {"ip", "ping", "traceroute", "arping", "nc", "cat"}


def cmds(tools, peers=PEERS):
    return [c["cmd"] for c in netcmds.net_commands(ME, peers, tools)]


def test_busybox_node_gets_ttl_and_hop_commands_with_real_addresses():
    got = cmds(BUSYBOX)
    assert "ip route" in got and "ip neigh" in got and "ip addr show lab0" in got
    assert "ping -c 3 10.10.40.1" in got
    assert "ping -c 1 -t 1 10.20.35.10" in got                       # TTL 1: dropped at the first hop
    assert "traceroute -n -q 1 -w 2 -m 8 10.20.35.10" in got
    assert "traceroute -n -q 1 -w 2 -m 8 10.20.30.12" in got         # also looks at peers that should be blocked
    assert "nc -w 3 10.20.35.10 443 < /dev/null && echo reached || echo not reached" in got
    assert not any("<IP>" in c for c in got)


def test_python_only_node_uses_proc_files_and_ttl_connect():
    got = cmds({"python3", "cat"})
    assert "cat /proc/net/arp" in got and "cat /proc/sys/net/ipv4/ip_default_ttl" in got
    assert any("s.IP_TTL, 1" in c and "('10.20.35.10', 443)" in c for c in got)
    assert not any(c.split()[0] in ("ping", "traceroute", "ip", "nc", "arping") for c in got)


def test_no_tools_means_no_commands_and_no_peers_means_placeholders():
    assert cmds(set()) == []
    assert "traceroute -n -q 1 -w 2 -m 8 <IP>" in cmds(BUSYBOX, peers=[])


def test_every_command_is_tagged_and_explained():
    rows = netcmds.net_commands(ME, PEERS, BUSYBOX)
    assert rows and all(r["kind"] == "net" and r["why"] for r in rows)


def test_pick_peers_takes_one_allowed_and_one_denied_outgoing_first():
    flows = [{"src": "a", "dst": "b", "port": 443, "expect": "allow"},
             {"src": "a", "dst": "c", "port": 443, "expect": "allow"},
             {"src": "a", "dst": "d", "port": 502, "expect": "deny"},
             {"src": "e", "dst": "a", "port": 22, "expect": "allow"}]
    assert netcmds.pick_peers("a", flows) == [{"node": "b", "port": 443, "expect": "allow"},
                                             {"node": "d", "port": 502, "expect": "deny"}]
    assert netcmds.pick_peers("b", flows) == [{"node": "a", "port": None, "expect": "allow"}]   # a node that only receives


def test_tools_from_ignores_unknown_lines():
    assert netcmds.tools_from("ping\nip\nsomething else\n") == {"ping", "ip"}


def test_reach_command_per_tool():
    assert netcmds.reach_command("10.30.35.10", 443, "tcp", {"nc"}) == "nc -w 3 10.30.35.10 443 < /dev/null && echo reached || echo not reached"
    py = netcmds.reach_command("10.30.35.10", 443, "tcp", {"python3"})
    assert "connect_ex(('10.30.35.10', 443))" in py and "'reached'" in py and "'not reached'" in py
    assert netcmds.reach_command("10.30.35.10", 5100, "udp", {"nc", "python3"}) is None
    assert netcmds.reach_command("10.30.35.10", 443, "tcp", set()) is None

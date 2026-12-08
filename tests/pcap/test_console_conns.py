"""A node's outgoing connections and their results: judged only from observation point packets and the firewall drop log (the policy table is not read)."""
import asyncio
import socket
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import conns  # noqa: E402
import dissect  # noqa: E402
import server  # noqa: E402

ATK, FEP, WEB, RTR = "10.10.40.11", "10.30.10.10", "10.10.40.20", "10.10.40.1"
SYN, ACK, RST = 0x02, 0x10, 0x04


def eth_ip(src, dst, proto, body, ipid):
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(body), ipid, 0, 64, proto, 0,
                     socket.inet_aton(src), socket.inet_aton(dst))
    return bytes.fromhex("0aaa0000000c" "02000a0a140a" "0800") + ip + body


def tcp(src, dst, sport, dport, flags, ipid=1):
    return eth_ip(src, dst, 6, struct.pack("!HHIIBBHHH", sport, dport, 0, 0, 5 << 4, flags, 1024, 0, 0), ipid)


def udp(src, dst, sport, dport, ipid=1):
    return eth_ip(src, dst, 17, struct.pack("!HHHH", sport, dport, 9, 0) + b"x", ipid)


def icmp(src, dst, kind, rest=b"\0\0\0\0", data=b"", ipid=1):
    return eth_ip(src, dst, 1, struct.pack("!BBH", kind, 0, 0) + rest + data, ipid)


def seen(log, t, raw, site="dj"):
    return log.packet(t, site, dissect.dissect(raw, detail=False))


def only_row(log, ip):
    rows = log.rows(ip, now=100.0)
    assert len(rows) == 1, rows
    return rows[0]


def test_dissect_reads_the_original_header_inside_icmp_errors():
    probe = udp(ATK, FEP, 40000, 33434)
    d = dissect.dissect(icmp(RTR, ATK, 11, data=probe[14:42]), detail=False)
    assert d["inner"] == {"src": ATK, "dst": FEP, "ipproto": 17, "sport": 40000, "dport": 33434}
    assert "inner" not in dissect.dissect(icmp(ATK, WEB, 8), detail=False)


def test_syn_dropped_by_firewall_is_blocked_with_firewall_and_reason():
    log = conns.ConnLog()
    seen(log, 10.0, tcp(ATK, FEP, 40000, 5100, SYN))
    log.drop(10.0, "dj-fw", ATK, FEP, 6, 40000, 5100, "default deny")
    r = only_row(log, ATK)
    assert (r["dst_ip"], r["l4"], r["port"]) == (FEP, "tcp", 5100)
    assert (r["result"], r["fw"], r["reason"]) == ("blocked", "dj-fw", "default deny")
    assert r["sent"] == 1 and r["sites"] == ["dj"]


def test_drop_logged_before_the_capture_still_ends_blocked():
    log = conns.ConnLog()
    log.drop(10.0, "dj-fw", ATK, FEP, 6, 40000, 5100, "default deny")
    seen(log, 10.0, tcp(ATK, FEP, 40000, 5100, SYN))      # at the same time, the result (blocked) comes after the attempt
    assert only_row(log, ATK)["result"] == "blocked"


def test_syn_ack_means_connected_and_rst_means_refused():
    log = conns.ConnLog()
    seen(log, 1.0, tcp(ATK, WEB, 40001, 443, SYN))
    seen(log, 1.1, tcp(WEB, ATK, 443, 40001, SYN | ACK))
    seen(log, 2.0, tcp(ATK, WEB, 40002, 22, SYN, ipid=2))
    seen(log, 2.1, tcp(WEB, ATK, 22, 40002, RST | ACK, ipid=2))
    by_port = {r["port"]: r for r in log.rows(ATK, now=3.0)}
    assert by_port[443]["result"] == "connected" and by_port[443]["recv"] == 1
    assert by_port[22]["result"] == "refused"
    assert log.rows(WEB, now=3.0) == []                    # the replying side gets no outgoing connection


def test_later_attempt_replaces_older_result():
    log = conns.ConnLog()
    seen(log, 10.0, tcp(ATK, WEB, 40000, 443, SYN))
    log.drop(10.0, "dj-fw", ATK, WEB, 6, 40000, 443, "default deny")
    seen(log, 20.0, tcp(ATK, WEB, 40003, 443, SYN, ipid=3))
    r = only_row(log, ATK)
    assert r["result"] == "no-reply" and r["sent"] == 2
    seen(log, 20.1, tcp(WEB, ATK, 443, 40003, SYN | ACK, ipid=4))
    assert only_row(log, ATK)["result"] == "connected"


def test_udp_reply_and_ping_reply_mean_answered():
    log = conns.ConnLog()
    seen(log, 1.0, udp(ATK, FEP, 40000, 5100))
    seen(log, 1.1, udp(FEP, ATK, 5100, 40000, ipid=2))
    seen(log, 2.0, icmp(ATK, WEB, 8, ipid=3))
    seen(log, 2.1, icmp(WEB, ATK, 0, ipid=4))
    by_l4 = {r["l4"]: r for r in log.rows(ATK, now=3.0)}
    assert by_l4["udp"]["result"] == "answered" and by_l4["udp"]["port"] == 5100
    assert by_l4["icmp"]["result"] == "answered" and by_l4["icmp"]["port"] is None
    assert log.rows(FEP, now=3.0) == []


def test_traceroute_probes_fold_into_one_row_and_count_answering_hops():
    log = conns.ConnLog()
    probe = udp(ATK, FEP, 40000, 33434)
    seen(log, 1.0, probe)
    seen(log, 1.1, udp(ATK, FEP, 40000, 33435, ipid=2))
    seen(log, 1.2, icmp(RTR, ATK, 11, data=probe[14:42], ipid=3))   # an ICMP error carries the original IP header and 8 B
    r = only_row(log, ATK)
    assert r["port"] == "traceroute" and r["sent"] == 2
    assert r["result"] == "hops" and r["hops"] == [RTR]


def test_unreachable_icmp_is_matched_to_the_original_connection():
    log = conns.ConnLog()
    syn = tcp(ATK, FEP, 40000, 5100, SYN)
    seen(log, 1.0, syn)
    seen(log, 1.1, icmp(RTR, ATK, 3, data=syn[14:42], ipid=5))
    assert only_row(log, ATK)["result"] == "unreachable"


def test_tcp_segment_without_a_seen_syn_makes_no_row():
    log = conns.ConnLog()
    seen(log, 1.0, tcp(WEB, ATK, 443, 40000, ACK))
    assert log.rows(WEB, now=2.0) == [] and log.rows(ATK, now=2.0) == []


def test_rows_are_newest_first_and_capped_per_source():
    log = conns.ConnLog(per_src=2)
    for i, port in enumerate((21, 22, 23)):
        seen(log, float(i), tcp(ATK, WEB, 40000 + i, port, SYN, ipid=i + 1))
    rows = log.rows(ATK, now=10.0)
    assert [r["port"] for r in rows] == [23, 22]
    assert rows[0]["age_s"] == 8.0


class FakeModel:
    NODES = {ATK: "atk-it", FEP: "jn-fep"}

    def node_of(self, ip):
        return self.NODES.get(ip)

    def flow(self, src, dst, sport, dport):
        return None

    def path_links(self, a, b):
        return []

    def label(self, node):
        return node

    def zone_label(self, zone):
        return zone


def test_packet_hub_feeds_connections_from_captures_and_drop_log(tmp_path):
    hub = server.PacketHub(FakeModel(), tmp_path, None, None)
    syn = tcp(ATK, FEP, 40000, 5100, SYN)

    async def feed():
        await hub.add("dj", 10.0, syn)
        await hub.add("wan1", 10.0, syn)                   # the same packet was seen at the next observation point too
        await hub.add_drop("10.0,dj_fw,it,wan,10.10.40.11,10.30.10.10,6,40000,5100,default deny")
    asyncio.run(feed())
    r = only_row(hub.conns, ATK)
    assert r["sites"] == ["dj", "wan1"]
    assert (r["result"], r["fw"]) == ("blocked", "dj-fw")
    hub.new_run()
    assert hub.conns.rows(ATK, now=100.0) == []


# ---------------------------------------------------------------- server: node detail and shell quick commands

class Req:
    def __init__(self, node):
        self.match_info = {"node": node}


class CmdModel(FakeModel):
    bindings = {"atk-it": {"ip": ATK, "gateway": RTR, "ifname": "eth0"}, "it-web": {"ip": WEB}, "jn-fep": {"ip": FEP}}
    node_by_id = {"atk-it": {"id": "atk-it", "zone": "it"}, "it-web": {"id": "it-web", "zone": "it"},
                  "jn-fep": {"id": "jn-fep", "zone": "jn-ctl"}}
    topo = {"nodes": [{"id": "atk-it", "role": "host", "zone": "it"}, {"id": "it-web", "role": "server", "zone": "it"},
                      {"id": "jn-fep", "role": "server", "zone": "jn-ctl"}],
            "zones": [{"id": "it", "site": "dj"}, {"id": "jn-ctl", "site": "jn"}]}
    # Derived data used by the result field (result.attach_fields). This test does not read fields, so it is left empty.
    result_flows: list = []
    result_labels = {"fw": {}, "ip": {}}
    ip_bindings: dict = {}
    explain: dict = {}

    def __init__(self, flows):
        self.policy = {"flows": flows}

    def node_of(self, ip):
        return {ATK: "atk-it", WEB: "it-web", FEP: "jn-fep"}.get(ip)


DENY = {"id": "N18", "src": "atk-it", "dst": "jn-fep", "port": 5100, "proto": "tcp", "expect": "deny"}
ALLOW = {"id": "F1", "src": "atk-it", "dst": "it-web", "port": 443, "proto": "tcp", "expect": "allow"}


class Banner:   # like live_ot/tools/node_banner.py, gives only allowed flows and manual device commands (tests/live/test_node_banner.py)
    @staticmethod
    def commands(node):
        return [{"cmd": f"wget -q -O - http://{WEB}:443/F1", "why": "F1 → it-web", "kind": "flow"},
                {"cmd": "nc -lk -p 9000 > /dev/null", "why": "receiver", "kind": "tool"}]


def cmd_app(tmp_path, flows):
    app = server.App.__new__(server.App)
    app.model, app.banner, app.flow_results = CmdModel(flows), Banner(), {}
    app.hub = server.PacketHub(app.model, tmp_path, None, None)
    app.container_tools = lambda node: {"ip", "ping", "nc", "traceroute"}
    return app


def body(resp):
    import json
    return json.loads(resp.text)


def test_node_state_lists_the_connections_the_node_sent(tmp_path):
    app = cmd_app(tmp_path, [DENY, ALLOW])
    asyncio.run(app.hub.add("dj", 10.0, tcp(ATK, FEP, 40000, 5100, SYN)))
    rows = body(asyncio.run(app.node_state(Req("atk-it"))))["conns"]
    assert [(r["dst"], r["port"], r["result"]) for r in rows] == [("jn-fep", 5100, "waiting")]   # just sent, waiting for a reply


def test_network_checks_name_no_peer_the_policy_blocks(tmp_path):
    cmds = body(asyncio.run(cmd_app(tmp_path, [DENY, ALLOW]).node_commands(Req("atk-it"))))["commands"]
    net = " ".join(c["cmd"] + " " + c["why"] for c in cmds if c["kind"] == "net")
    assert net and FEP not in net and "blocked by policy" not in net
    assert WEB in net
    assert [c["kind"] for c in cmds[:2]] == ["flow", "tool"]   # the banner commands come first as they are


def test_background_traffic_sends_only_allowed_flows(tmp_path):
    app = cmd_app(tmp_path, [DENY, ALLOW])
    app.loop_state = {"running": True, "sent": 0, "ok": 0, "fail": 0}
    sent = []

    async def fake_run(f):
        sent.append(f["id"])
    app._run_counted = fake_run

    async def run_briefly():
        task = asyncio.create_task(app._traffic_loop(0))
        await asyncio.sleep(0.02)
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    asyncio.run(run_briefly())
    assert sent and set(sent) == {"F1"}       # the user makes attack attempts directly in the shell


def test_node_with_only_blocked_flows_gets_a_same_zone_example_only(tmp_path):
    cmds = body(asyncio.run(cmd_app(tmp_path, [DENY]).node_commands(Req("atk-it"))))["commands"]
    text = " ".join(c["cmd"] for c in cmds if c["kind"] == "net")
    assert WEB in text and FEP not in text


# ---------------------------------------------------------------- repeated connections: while a new attempt waits for a reply

FDS, ACU = "10.30.20.11", "10.30.10.11"


def row_at(log, ip, now):
    rows = log.rows(ip, now=now)
    assert len(rows) == 1, rows
    return rows[0]


def test_repeated_connection_keeps_last_result_while_a_new_attempt_waits():
    # Flight dynamics sends the pointing to the antenna controller over a new TCP connection every second. Viewed before the new SYN gets a reply,
    # it shows the previous connection's result (connected) as is, and becomes 'no reply' only when no reply has come after the wait time
    log = conns.ConnLog()
    seen(log, 10.0, tcp(FDS, ACU, 40000, 5200, SYN), site="jn_ctl")
    seen(log, 10.01, tcp(ACU, FDS, 5200, 40000, SYN | ACK), site="jn_ctl")
    seen(log, 11.0, tcp(FDS, ACU, 40002, 5200, SYN), site="jn_ctl")
    assert row_at(log, FDS, now=11.2)["result"] == "connected"
    assert row_at(log, FDS, now=11.0 + conns.REPLY_WAIT_S + 0.5)["result"] == "no-reply"


def test_first_attempt_waits_before_no_reply():
    log = conns.ConnLog()
    seen(log, 10.0, tcp(FDS, ACU, 40000, 5200, SYN), site="jn_ctl")
    assert row_at(log, FDS, now=10.5)["result"] == "waiting"
    assert row_at(log, FDS, now=10.0 + conns.REPLY_WAIT_S + 0.5)["result"] == "no-reply"


def test_a_new_connection_is_not_evicted_by_its_own_trim():
    """A drop record read late (with the earliest time) for an address that has already sent many connections still keeps its row."""
    log = conns.ConnLog(per_src=3)
    for i, t in enumerate((10.0, 11.0, 12.0)):
        seen(log, t, tcp(ATK, FEP, 40000 + i, 6000 + i, SYN, ipid=i + 1))
    log.drop(5.0, "dj_fw", ATK, FEP, 6, 40100, 5100, "no allow rule")
    rows = log.rows(ATK, 20.0)
    assert any(r["port"] == 5100 and r["result"] == "blocked" for r in rows)
    assert len(rows) == 3

#!/usr/bin/env python3
"""노드 셸 콘솔 안내문(OT 구조): 한국어 이름·역할, 주소, 이 노드가 시작하는 흐름의 예시 명령.

    node_banner.py NODE      (웹 콘솔이 셸을 열 때 부른다)
"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOT = ROOT.parent / "sot" / "ot_target"
sys.path.insert(0, str(ROOT / "tools"))
from flows import OT_NODES, flow_cmd  # noqa: E402

NOS3_NODES = ("jn-gsw", "jn-crypto", "jn-nos3")
SIM = "python3 /sim/ot_sim.py"
RAW_HTTP = r"printf 'GET /hi HTTP/1.0\r\n\r\n' | nc -w 3 <IP> 443"


def tip(cmd: str, why: str) -> str:
    """예시 명령 한 줄: 명령을 70칸에 맞추고 # 뒤에 설명."""
    return f"    {cmd:<70} # {why}"


def nos3_tips(node: str) -> list[str]:
    return ["  NOS3 boundary container (NASA NOS3 image). Commands are sent from the host shell:",
            "    live_ot/nos3/nos3.sh cmd 'CFS_RADIO TO_NOOP'          # COSMOS → CryptoLib → space link → cFS",
            "    live_ot/nos3/nos3.sh enable-radio-tm                  # enable cFS radio telemetry output",
            "    live_ot/nos3/nos3.sh gui                              # COSMOS tools (send commands, view packets)",
            f"  Logs: docker logs -f {node} in the host shell"]


def ot_pairs(node: str, ip: dict) -> list[tuple[str, str]]:
    """OT·우주 장비 컨테이너(python3만 있다)의 ot_sim.py 손 명령: (명령, 설명).
    flow_pairs와 같이 막혀야 하는 연결은 넣지 않는다."""
    pairs = []
    direct = {"gn-ccs": f"{SIM} tc {ip['gn-egse']} 5001 HK_REQ PWR_ON",
              "jn-mcs": f"{SIM} tc {ip['jn-fep']} 5100 PING ADCS_STATUS",
              "gn-scada": f"{SIM} regs {ip['gn-tvac-plc']}",
              "jn-fds": f"{SIM} point {ip['jn-acu']} 135 45"}
    if node in direct:
        pairs.append((direct[node], "Direct command to the device"))
    space = {"jn-fep": [(f"{SIM} udptc {ip['jn-sat']} 8010 PING", "Send a TC to the satellite over the space link (answers only while the satellite is in view)"),
                        (f"{SIM} tc 127.0.0.1 5100 LINK_STATUS", "Link state (AOS/LOS, recent beacon count)")],
             "jn-fds": [(f"{SIM} pass", "Current satellite elevation, azimuth, range and next AOS"),
                        (f"{SIM} bias 15", "Add a 15° pointing azimuth error (bias 0 clears it). The link drops")],
             "jn-sat": [(f"{SIM} udpping {ip['jn-fep']} 8011 hi", "PING the ground station front-end processor (FEP) over the downlink")],
             "jn-mcs": [(f"{SIM} nos3 {ip['jn-gsw']} 7701 'CFS_RADIO TO_NOOP'",
                         "Send a NOOP command to the NOS3 satellite (control network → COSMOS → CryptoLib → space link, O7)"),
                        (f"{SIM} nos3 {ip['jn-gsw']} 7701 \"CFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011\"",
                         "Turn on NOS3 satellite telemetry output"),
                        (f"{SIM} nos3 {ip['jn-gsw']} 7701 'CFS_RADIO TO_RESUME_OUTPUT'", "Resume NOS3 telemetry output")]}
    pairs += space.get(node, [])
    pairs += [(f"{SIM} send <IP> <port> <text>", "Send a string to any TCP port"),
              (f"{SIM} listen 7000", "Listen on this device (a device in the same zone sends with send)")]
    return pairs


def ot_tips(node: str, ip: dict) -> list[str]:
    return [tip(cmd, why) for cmd, why in ot_pairs(node, ip)] + [
        "  This container has no ping or nc (only python3). Device log: docker logs -f " + node + " in the host shell"]


def business_pairs(gateway: str) -> list[tuple[str, str]]:
    """업무 컨테이너(busybox 도구가 있다)의 손 명령: (명령, 설명).
    ping·traceroute 같은 망 점검은 웹 콘솔이 netcmds로 실제 주소를 넣어 따로 보인다. 여기는 데이터를 보내는 것만 둔다."""
    return [(RAW_HTTP, "Raw HTTP request"),
            ("nc -lk -p 9000 > /dev/null", "Listen (container in the same zone)"),
            ("dd if=/dev/zero bs=1k count=1000 | nc -w 2 <IP> 9000", "1 MB bulk transfer")]


def business_tips(gateway: str) -> list[str]:
    return [tip(cmd, why) for cmd, why in business_pairs(gateway)]


def flow_pairs(node: str, policy: dict, ip: dict) -> list[tuple[str, str]]:
    """이 노드가 평소에 하는 연결(허용 흐름)의 명령. 막혀야 하는 연결은 알려 주지 않는다:
    무엇이 어디서 막히는지는 사용자가 셸에서 직접 해 보고 알아낸다(웹 콘솔 셸 아래 '발신 연결').
    NOS3 흐름은 실제 트래픽 관측으로 판정하므로 뺀다."""
    pairs = []
    for f in policy["flows"]:
        if f["src"] != node or f.get("scope") == "nos3" or f["expect"] != "allow":
            continue
        cmd, _ = flow_cmd("docker", f, ip[f["dst"]])
        pairs.append((cmd, f"{f['id']} → {f['dst']}"))
    return pairs


def _load() -> tuple[dict, dict, dict]:
    topo = yaml.safe_load((SOT / "topology.yaml").read_text(encoding="utf-8"))
    policy = yaml.safe_load((SOT / "policy.yaml").read_text(encoding="utf-8"))
    endpoints = json.loads((ROOT / "simulations" / "generated" / "bindings.json").read_text())["endpoints"]
    return topo, policy, {e["node"]: e for e in endpoints}


def commands(node: str) -> list[dict]:
    """웹 콘솔 셸의 빠른 명령: 이 노드가 시작하는 흐름과 장비 손 명령. NOS3 경계 노드는 호스트에서 보내므로 없다."""
    _, policy, bindings = _load()
    if node not in bindings or node in NOS3_NODES:
        return []
    ip = {k: v["ip"] for k, v in bindings.items()}
    if node in OT_NODES:
        tools = ot_pairs(node, ip)
    else:
        tools = business_pairs(bindings[node]["gateway"])
    return ([{"cmd": c, "why": w, "kind": "flow"} for c, w in flow_pairs(node, policy, ip)]
            + [{"cmd": c, "why": w, "kind": "tool"} for c, w in tools])


def banner(node: str) -> list[str]:
    topo, policy, bindings = _load()
    ip = {k: v["ip"] for k, v in bindings.items()}
    info = next(x for x in topo["nodes"] if x["id"] == node)
    zone = next(z for z in topo["zones"] if z["id"] == info["zone"])
    me = bindings[node]
    lines = [f"■ {info.get('label', node)} ({node}) · {zone.get('note', zone['id'])}",
             f"  {info.get('function', '')}",
             f"  lab0 {me['ip']}/{me['prefixlen']}  gateway {me['gateway']}  · Purdue L{zone['level']}",
             "  Packets sent from this shell pass through the network twin (OMNeT++) and the firewalls. Results appear under 'Outgoing connections' on the Shell tab.", ""]

    outgoing = flow_pairs(node, policy, ip)
    if outgoing:
        lines.append("  Normal operation connections of this node (copy and run):")
        lines += [tip(cmd, why) for cmd, why in outgoing]
    incoming = [f for f in policy["flows"] if f["dst"] == node and f["expect"] == "allow"]
    if incoming:
        lines.append("  Incoming flows: " + ", ".join(f"{f['id']}←{f['src']}" for f in incoming))

    lines.append("  Direct sending (more examples: live_ot/README.md, sending packets by hand):")
    if node in NOS3_NODES:
        lines += nos3_tips(node)
    elif node in OT_NODES:
        lines += ot_tips(node, ip)
    else:
        lines += business_tips(me["gateway"])
    return lines + ["", ""]


if __name__ == "__main__":
    print("\n".join(banner(sys.argv[1])))

#!/usr/bin/env python3
"""Node shell console notice (OT&E structure): Korean name and role, address, example commands for the flows this node starts.

    node_banner.py NODE      (called by the web console when it opens a shell)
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
    """One example command line: the command padded to 70 columns and a description after #."""
    return f"    {cmd:<70} # {why}"


def nos3_tips(node: str) -> list[str]:
    return ["  NOS3 boundary container (NASA NOS3 image). Commands are sent from the host shell:",
            "    live_ot/nos3/nos3.sh cmd 'CFS_RADIO TO_NOOP'          # COSMOS → CryptoLib → space link → cFS",
            "    live_ot/nos3/nos3.sh enable-radio-tm                  # enable cFS radio telemetry output",
            "    live_ot/nos3/nos3.sh gui                              # COSMOS tools (send commands, view packets)",
            f"  Logs: docker logs -f {node} in the host shell"]


def ot_pairs(node: str, ip: dict) -> list[tuple[str, str]]:
    """Manual ot_sim.py commands of the OT&E and space device containers (only python3 available): (command, description).
    Connections that must be blocked, as in flow_pairs, are not included."""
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
    """Manual commands of the business containers (busybox tools available): (command, description).
    Network checks such as ping and traceroute are shown separately by the web console through netcmds with the real addresses. Only commands that send data are here."""
    return [(RAW_HTTP, "Raw HTTP request"),
            ("nc -lk -p 9000 > /dev/null", "Listen (container in the same zone)"),
            ("dd if=/dev/zero bs=1k count=1000 | nc -w 2 <IP> 9000", "1 MB bulk transfer")]


def business_tips(gateway: str) -> list[str]:
    return [tip(cmd, why) for cmd, why in business_pairs(gateway)]


def flow_pairs(node: str, policy: dict, ip: dict) -> list[tuple[str, str]]:
    """Commands for the connections this node normally makes (allowed flows). Connections that must be blocked are not shown:
    what is blocked where, the user finds out by trying it in the shell (under the web console shell, 'outgoing connections').
    NOS3 flows are judged by observing real traffic, so they are left out."""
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
    """Quick commands of the web console shell: flows this node starts and manual device commands. None for NOS3 boundary nodes, which send from the host."""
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
             "  Packets sent from this shell pass through the network model (OMNeT++) and the firewalls. Results appear under 'Outgoing connections' on the Shell tab.", ""]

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

#!/usr/bin/env python3
"""Generates OMNeT++/INET input and Docker attachment scripts from the SoT.

    python3 tools/gen/sot_to_omnet.py sot/ot_target --network LiveOt -o live_ot/simulations/generated

Generated files (all in the same directory):
  <Network>.ned      network. Node types from model/ned/dtwin/node, channels are INET Eth* (delay = length / 2e8)
  ipv4config.xml     Ipv4NetworkConfigurator addresses (as in ipam.yaml)
  generated.ini      items included inside [General]: configurator XML, TAP, MAC and MTU of real terminals, STP, firewall rules, display names
  bindings.json      real terminal ↔ container ↔ host interface table (02 §10 binding inventory)
  net-up.sh          run with sudo: creates TAP and veth, joins them directly with tc, and attaches one experiment NIC to each container
  net-down.sh        run with sudo: removes only what net-up.sh created (including leftovers of the earlier bridge method)

Before generating, the structure checker (check_topology) runs and stops on errors. Generated files are not edited by hand.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "check"))
sys.path.insert(0, str(REPO / "tools" / "gen"))
import check_topology as ct  # noqa: E402

# Node types with a NED implementation in model/ned/dtwin/node. If the SoT has no type, the role decides
NED_TYPES = {"DtRouter", "DtSwitch", "DtHost", "RealEndpoint", "DtFirewall", "DtGroundStation", "DtSatelliteRf"}
ROLE_DEFAULT_TYPE = {"router": "DtRouter", "switch": "DtSwitch", "host": "DtHost", "server": "DtHost"}
# Radio channel: not a cable, so no NED connection is made. Both ends are wlanN interfaces and the signal goes through radioMedium
RADIO_CHANNELS = {"SpaceS"}
WLAN_IFNAME = re.compile(r"wlan\d+")
CHANNEL_BITRATE = {"Eth10M": "10Mbps", "Eth100M": "100Mbps", "Eth1G": "1Gbps", "Eth10G": "10Gbps"}
LAB_IFNAME = "lab0"
MTU = 1500

# Qtenv canvas (px). The top holds the title and legend besides the margin. The right margin is for plate labels and auxiliary modules
HEADER_H = 190
PAD_LEFT, PAD_TOP, PAD_RIGHT, PAD_BOTTOM = 60, 20, 260, 80
LEGEND_LINE_H = 19

# Qtenv icons: chosen by role first, terminals and servers by the end of the node ID (first match from the top)
ROLE_ICONS = {"router": "abstract/router", "switch": "device/switch", "firewall": "device/firewall"}
SUFFIX_ICONS = (
    ("-db", "abstract/db"),
    ("-objects", "device/disk"),
    ("-gw", "abstract/dispatcher"),
    ("-api", "device/server2"),
    ("-egse", "device/satellite"),
    ("-fep", "device/modem"),          # baseband modem and frame processing
    ("-sat", "device/cpu"),            # satellite bus (on-board computer)
    ("-acu", "device/receiverdish"),
    ("-plc", "device/card"),
    (("-ccs", "-mcs", "-fds", "-scada"), "device/pc3"),
)


def ned_id(nid: str) -> str:
    return nid.replace("-", "_")


def iface_index(ifname: str) -> int:
    m = re.fullmatch(r"(?:eth|p)(\d+)", ifname)
    if not m:
        raise SystemExit(f"interface name {ifname} must have the form ethN or pN (used as the INET gate number)")
    return int(m.group(1))


def inet_ifname(ifname: str) -> str:
    """SoT interface name → INET interface name. ethN, pN → ethN (wired gate number), wlanN → wlanN (radio)."""
    if WLAN_IFNAME.fullmatch(ifname):
        return ifname
    return f"eth{iface_index(ifname)}"


def mac_from_ip(ip: str) -> str:
    """02:00:<4 IPv4 bytes>. Locally administered unicast; if the address is unique (G5), the MAC is unique too."""
    return "02:00:" + ":".join(f"{b:02x}" for b in ipaddress.IPv4Address(ip).packed)


def host_names(nid: str) -> dict:
    """Host-side interface name. A 6-character hash of the node ID is appended to stay within IFNAMSIZ (15 characters)."""
    h = hashlib.sha1(nid.encode()).hexdigest()[:6]
    return {"tap": f"dtt{h}", "veth_host": f"dth{h}", "veth_ctr": f"dtc{h}", "legacy_bridge": f"dtb{h}"}


# ---------------------------------------------------------------- Qtenv canvas

def canvas_layout(sot_dir: Path) -> dict:
    """If view.yaml exists, makes the same layout as the draw.io diagram in Qtenv canvas coordinates.

    Returns: node positions, zone plate polygons (isometric parallelograms), site labels, canvas size.
    The plate calculation is the same as sot_to_drawio (u-v rectangle = parallelogram on screen).
    """
    if not (sot_dir / "view.yaml").exists():
        return {"pos": {}, "plates": [], "sites": [], "size": (900, 700), "view": {}}
    import sot_to_drawio as sd
    page = sd.Page(sot_dir)
    pts = {n: page.xy(*p) for n, p in page.pos.items()}
    plates = []
    for zid, z in page.zones.items():
        rect = page.plate_rect(zid)
        if rect is None:
            continue
        _, u1, v0, _ = rect
        level = float(z["level"])
        fill, stroke = sd.LEVEL_COLORS[level]
        if z.get("site"):
            site = page.sites.get(z["site"], {}).get("name", "WAN")
            label = f"{site} · L{level:g} {z.get('name') or sd.LEVEL_NAMES.get(level, '')}"
        else:
            label = "Carrier WAN"
        plates.append({"zone": zid, "points": page.plate_corners(rect), "fill": fill, "stroke": stroke, "label": label,
                       "label_at": page.xy(*page.XY(u1, v0))})
    sites = []
    for sid, at in page.view.get("site_labels", {}).items():
        X, Y = page.to_xy(at)
        role = page.view.get("site_roles", {}).get(sid, page.sites[sid]["role"])
        # The header leads with the §4 cluster name (site_roles). The region stays inside it as an 'assumption'.
        # The graph finds headers by site id (graph.js), so it need not start with the region.
        sites.append({"id": sid, "text": role, "at": page.xy(X, Y)})

    # Find the extent covering all drawn elements and shift it so that the top left is near (0, 0)
    allx = ([x for x, _ in pts.values()] + [x for pl in plates for x, _ in pl["points"]]
            + [st["at"][0] for st in sites] + [st["at"][0] + sd.SITE_LABEL_W for st in sites])
    ally = [y for _, y in pts.values()] + [y for pl in plates for _, y in pl["points"]] + [st["at"][1] for st in sites]
    x0, y0 = min(allx) - PAD_LEFT, min(ally) - HEADER_H - PAD_TOP

    def shift(xy: tuple[float, float]) -> tuple[float, float]:
        return xy[0] - x0, xy[1] - y0

    for pl in plates:
        pl["points"] = [shift(c) for c in pl["points"]]
        pl["label_at"] = shift(pl["label_at"])
    for st in sites:
        st["at"] = shift(st["at"])
    size = (max(allx) - x0 + PAD_RIGHT, max(ally) - y0 + PAD_BOTTOM)
    return {"pos": {n: shift(xy) for n, xy in pts.items()}, "plates": plates, "sites": sites, "size": size,
            "view": page.view}


def node_icon(n: dict) -> str:
    if n.get("type") == "DtGroundStation":
        return "device/receiverdish"
    if n.get("type") == "DtSatelliteRf":
        return "device/satellite"
    if n["role"] in ROLE_ICONS:
        return ROLE_ICONS[n["role"]]
    for suffix, icon in SUFFIX_ICONS:
        if n["id"].endswith(suffix):
            return icon
    return "device/laptop" if n.get("realization") == "docker" else "device/terminal"


def load_explain(sot_dir: Path) -> dict:
    """Plain explanations (explain.yaml). Same source as the web console. Empty if missing."""
    path = sot_dir / "explain.yaml"
    return ct.load_rules(path) if path.exists() else {}


def display_text(text: str) -> str:
    """Text for a display string value. Commas (argument separator), semicolons (tag separator) and equals signs are replaced; quotes, backslashes and line breaks are removed."""
    for a, b in ((", ", " · "), (",", " · "), (";", "."), ("=", "＝"), ('"', "'"), ("\\", "/"), ("\n", " ")):
        text = text.replace(a, b)
    return text.strip()


def node_tooltip(n: dict, explain: dict) -> str | None:
    """Plain explanation shown when hovering over a node in Qtenv (tt): "what — what it does". Same words as the web console tooltip."""
    e = (explain.get("systems") or {}).get(n["id"]) or (explain.get("roles") or {}).get(n["role"])
    return display_text(f"{e['what']} — {e['does']}") if e else None


def node_display(n: dict, ip: str | None, explain: dict | None = None) -> str:
    """Icon and label per role and function. Real Docker terminals are marked with a green status dot (i2) and a green IP label."""
    d = [f"i={node_icon(n)}"]
    tip = node_tooltip(n, explain or {})
    if tip:
        d.append(f"tt={tip}")
    # The Korean name appears in the name slot below the icon (display-name in generated.ini). t= here holds only the address and realisation.
    # Real Docker terminals get a green dot and green text. For firewalls, DtFirewallAcl fills t= with the allow and drop counts
    if n.get("realization") == "docker":
        d.append("i2=status/green")
        d.append(f"t={ip or ''} · real Docker,r,#1A7F37")
    elif n["role"] in ("host", "server"):
        d.append(f"t={ip or ''} · INET simulation,r,#57606A")
    return ";".join(d)


def ned_quote(s: str) -> str:
    """Text for inside a NED string value. Double quotes become single quotes."""
    return s.replace('"', "'")


def text_width(text: str, size: int = 11) -> float:
    """Rough text width (px): Hangul is full width, the rest half width."""
    return sum(size if ord(ch) > 0x2E80 else size * 0.58 for ch in text)


def ned_figures(layout: dict, network_title: str, explain: dict | None = None, zone_level: dict | None = None) -> list[str]:
    """Zone plates, labels, title and legend as NED @figure. Plates are drawn below the devices (zIndex<0).
    With explain, the plain explanation of the level (levels.hint) follows the zone label, and the legend uses qtenv_legend."""
    explain, zone_level = explain or {}, zone_level or {}
    levels = explain.get("levels") or {}
    figs = []
    for i, pl in enumerate(layout["plates"]):
        pts = ",".join(f"{x:.0f},{y:.0f}" for x, y in pl["points"])
        figs.append(f'        @figure[zone{i}](type=polygon; points={pts}; fillColor="{pl["fill"]}"; '
                    f'fillOpacity=0.75; lineColor="{pl["stroke"]}"; lineWidth=2; zIndex=-2);')
        x, y = pl["label_at"]
        level = zone_level.get(pl.get("zone"))
        hint = (levels.get(f"{float(level):g}") or {}).get("hint") if level is not None else None
        label = f'{pl["label"]} — {hint}' if hint else pl["label"]
        figs.append(f'        @figure[zone{i}label](type=text; pos={x + 8:.0f},{y - 8:.0f}; text="{ned_quote(label)}"; '
                    f'color="{pl["stroke"]}"; font=,11,bold; zIndex=-1);')
    for i, st in enumerate(layout["sites"]):
        x, y = st["at"]
        figs.append(f'        @figure[site{i}](type=text; pos={x:.0f},{y:.0f}; text="{ned_quote(st["text"])}"; '
                    f'color="#24292F"; font=,18,bold; zIndex=-1);')
    view = layout["view"]
    # Title and legend box. Qtenv writes the network name at the very top left, so they start below it (y=30)
    legend = explain.get("qtenv_legend") or view.get("omnet_legend", [])
    box_h = 44 + LEGEND_LINE_H * len(legend)
    box_w = max(860, round(28 + max((text_width(t) for _, t in legend), default=0)))
    figs.append(f'        @figure[legendbox](type=rectangle; pos=14,30; size={box_w},{box_h}; cornerRadius=6; '
                f'fillColor="#FFFFFF"; fillOpacity=0.92; lineColor="#D0D7DE"; zIndex=-1);')
    figs.append(f'        @figure[title](type=text; pos=26,38; text="{ned_quote(view.get("title", network_title))}"; '
                f'color="#24292F"; font=,15,bold);')
    for i, (color, text) in enumerate(legend):
        figs.append(f'        @figure[legend{i}](type=text; pos=26,{64 + i * LEGEND_LINE_H}; text="{ned_quote(text)}"; '
                    f'color="{color}"; font=,11);')
    return figs


# ---------------------------------------------------------------- generation

def generate(sot_dir: Path, network: str, out: Path, accept: set[str] | None = None) -> dict:
    """accept: known unmet rules (e.g. G2 and G8 of the 02 structure). Generates when errors are only in these rules, and records it in the generated files."""
    accept = accept or set()
    rep = ct.run(sot_dir)
    errors = rep.errors()
    rejected = [f for f in errors if f.rule not in accept]
    if rejected:
        for f in rejected:
            print(f"✗ {f.rule} {f.message}", file=sys.stderr)
        raise SystemExit(f"{sot_dir}: structure check errors, nothing generated"
                         + (f" (errors outside --accept {','.join(sorted(accept))})" if accept else ""))
    sot = ct.load_sot(sot_dir)
    topo, ipam = sot["topology"], sot["ipam"]
    nodes = {n["id"]: n for n in topo["nodes"]}
    digest = ct.sot_digest(sot_dir)
    accepted = sorted({f.rule for f in errors})
    note = f" Known and accepted unmet rules: {', '.join(accepted)} ({len(errors)} errors)." if accepted else ""
    header = f"generated by tools/gen/sot_to_omnet.py from {sot_dir} (sha256 {digest[:16]}).{note} Do not edit by hand."
    out.mkdir(parents=True, exist_ok=True)

    for n in nodes.values():
        t = n.get("type") or ROLE_DEFAULT_TYPE.get(n["role"])
        if t not in NED_TYPES:
            raise SystemExit(f"{n['id']}: no NED implementation for type {t}")
        n["_ned"] = t

    ned, radio_links = ned_network(sot_dir, network, header, topo, ipam, nodes)
    (out / f"{network}.ned").write_text(ned, encoding="utf-8")
    (out / "ipv4config.xml").write_text(ipv4config_xml(ipam, header), encoding="utf-8")
    bindings = endpoint_bindings(network, ipam, nodes)
    (out / "bindings.json").write_text(json.dumps({"generated": header, "network": network, "endpoints": bindings},
                                                  ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ini = generated_ini(network, header, sot, nodes, bindings, radio_links)
    (out / "generated.ini").write_text("\n".join(ini) + "\n", encoding="utf-8")
    (out / "net-up.sh").write_text(net_up(bindings, header), encoding="utf-8")
    (out / "net-down.sh").write_text(net_down(bindings, header), encoding="utf-8")
    for f in ("net-up.sh", "net-down.sh"):
        (out / f).chmod(0o755)
    return {"nodes": len(nodes), "links": len(topo["links"]), "endpoints": len(bindings), "digest": digest}


def ned_network(sot_dir: Path, network: str, header: str, topo: dict, ipam: dict,
                nodes: dict) -> tuple[str, list[tuple[str, str]]]:
    """NED network file content and the list of radio links (node pairs at both ends). Radio links are joined through radioMedium without connection lines."""
    gates: dict[str, int] = {}
    conns = []
    channels = set()
    radio_links = []
    for link in topo["links"]:
        if link["channel"] in RADIO_CHANNELS:
            ends = [e.split(".") for e in (link["a"], link["b"])]
            if not all(WLAN_IFNAME.fullmatch(ifn) for _, ifn in ends):
                raise SystemExit(f"{link['id']}: both ends of radio channel {link['channel']} must be wlanN interfaces")
            radio_links.append((ends[0][0], ends[1][0]))
            continue
        ends = []
        for end in (link["a"], link["b"]):
            nid, ifname = end.split(".")
            idx = iface_index(ifname)
            gates[nid] = max(gates.get(nid, 0), idx + 1)
            ends.append(f"{ned_id(nid)}.ethg[{idx}]")
        channels.add(link["channel"])
        conns.append(f"        {ends[0]} <--> {link['channel']} {{ length = {link['length_m']:g}m; }} <--> {ends[1]};"
                     f"  // {link['id']}")

    layout = canvas_layout(sot_dir)
    explain = load_explain(sot_dir)
    zone_level = {z["id"]: z.get("level") for z in topo["zones"]}
    pos = layout["pos"]
    node_ip = {i["if"].split(".")[0]: i["addr"].split("/")[0] for i in ipam["interfaces"]
               if nodes[i["if"].split(".")[0]]["role"] in ("host", "server")}
    subs = []
    for nid, n in nodes.items():
        disp = node_display(n, node_ip.get(nid), explain)
        if nid in pos:
            disp = f"p={pos[nid][0]:.0f},{pos[nid][1]:.0f};" + disp
        subs.append(f'        {ned_id(nid)}: {n["_ned"]} {{ parameters: @display("{disp}"); gates: ethg[{gates.get(nid, 0)}]; }}')
    w, h = layout["size"]
    bx, by = w - 150, h - 40  # auxiliary modules (configurator, scenario, visualisation) go small in the lower right corner
    radio_import = []
    radio_module = []
    if radio_links:
        radio_import = ["import inet.physicallayer.wireless.apsk.packetlevel.ApskScalarRadioMedium;"]
        radio_module = [f'        radioMedium: ApskScalarRadioMedium {{ @display("p={bx - 50:.0f},{by:.0f};is=vs"); }}']
    ned = "\n".join([
        f"// {header}",
        "",
        "import dtwin.node.*;",
        *[f"import inet.node.ethernet.{c};" for c in sorted(channels)],
        "import inet.networklayer.configurator.ipv4.Ipv4NetworkConfigurator;",
        "import inet.common.scenario.ScenarioManager;",
        "import inet.visualizer.canvas.integrated.IntegratedMultiCanvasVisualizer;",
        *radio_import,
        "",
        f"network {network}",
        "{",
        "    parameters:",
        f'        @display("bgb={w:.0f},{h:.0f},#FFFFFF");',
        *ned_figures(layout, network, explain, zone_level),
        "    submodules:",
        f'        configurator: Ipv4NetworkConfigurator {{ @display("p={bx:.0f},{by:.0f};is=vs"); }}',
        f'        scenarioManager: ScenarioManager {{ @display("p={bx + 50:.0f},{by:.0f};is=vs"); }}',
        f'        visualizer: IntegratedMultiCanvasVisualizer {{ @display("p={bx + 100:.0f},{by:.0f};is=vs"); }}',
        *radio_module,
        *subs,
        "    connections:",
        *conns,
        "}",
        "",
    ])
    return ned, radio_links


def ipv4config_xml(ipam: dict, header: str) -> str:
    lines = [f"<!-- {header} -->", "<config>"]
    for item in ipam["interfaces"]:
        nid, ifname = item["if"].split(".")
        iface = ipaddress.ip_interface(item["addr"])
        lines.append(f'  <interface hosts="{ned_id(nid)}" names="{inet_ifname(ifname)}" '
                     f'address="{iface.ip}" netmask="{iface.network.netmask}"/>')
    lines.append("</config>")
    return "\n".join(lines) + "\n"


def endpoint_bindings(network: str, ipam: dict, nodes: dict) -> list[dict]:
    """Table of real terminals (realization: docker): INET module and interface, container address and routes, host interface name."""
    addr = {i["if"]: ipaddress.ip_interface(i["addr"]) for i in ipam["interfaces"]}
    gw = {e["node"]: e for e in ipam["endpoints"]}
    bindings = []
    for nid, n in nodes.items():
        if n.get("realization") != "docker":
            continue
        ifs = [k for k in addr if k.split(".")[0] == nid]
        if len(ifs) != 1:
            raise SystemExit(f"{nid}: a real endpoint must have exactly one interface (02 §4)")
        ia = addr[ifs[0]]
        bindings.append({
            "node": nid, "container": nid, "ned_module": f"{network}.{ned_id(nid)}",
            "inet_interface": f"eth[{iface_index(ifs[0].split('.')[1])}]", "ifname": LAB_IFNAME,
            "ip": str(ia.ip), "prefixlen": ia.network.prefixlen, "mac": mac_from_ip(str(ia.ip)), "mtu": MTU,
            "gateway": gw[nid]["gateway"], "routes": gw[nid].get("routes", []),
            "attach": n.get("attach", "sole"), **host_names(nid),
        })
    names = [b[k] for b in bindings for k in ("tap", "veth_host", "veth_ctr", "legacy_bridge")]
    if len(names) != len(set(names)):
        raise SystemExit("host interface names collide (hash collision). Change the node ID")
    return bindings


def generated_ini(network: str, header: str, sot: dict, nodes: dict, bindings: list[dict],
                  radio_links: list[tuple[str, str]]) -> list[str]:
    """generated.ini lines (included right below [General] in omnetpp.ini)."""
    ini = [f"# {header}", f"network = {network}", '*.configurator.config = xmldoc("ipv4config.xml")']
    # The Ext interface bit rate defaults to nan, so it must be set to match the channel bit rate (INET stops if the two differ)
    channel_of = {end: l["channel"] for l in sot["topology"]["links"] for end in (l["a"], l["b"])}
    for b in bindings:
        m = f"*.{ned_id(b['node'])}.{b['inet_interface']}"
        end = next(k for k in channel_of if k.split(".")[0] == b["node"])
        ini += [f'{m}.device = "{b["tap"]}"', f'{m}.address = "{b["mac"]}"', f"{m}.mtu = {b['mtu']}B",
                f"{m}.bitrate = {CHANNEL_BITRATE[channel_of[end]]}"]
    ini += firewall_ini(sot, nodes)
    # Tell the ground station antenna the orbit module of the satellite at the other end of the radio link, so that it shows the error to the satellite direction (also used by the auto tracking test)
    for a, b in radio_links:
        for gs, sat in ((a, b), (b, a)):
            if nodes[gs]["_ned"] == "DtGroundStation" and nodes[sat]["_ned"] == "DtSatelliteRf":
                ini.append(f'*.{ned_id(gs)}.mount.targetMobilityModule = "^.^.{ned_id(sat)}.orbit"')
    # Name below the Qtenv icon: the Korean SoT name instead of the module name (dj_fw). run.sh sets the Qtenv name format to "display name"
    ini += [f'*.{ned_id(nid)}.display-name = "{n["label"]}"' for nid, n in nodes.items() if n.get("label")]
    for nid, n in nodes.items():
        if n["role"] == "switch" and n.get("stp", "none") != "none":
            protocol = "Rstp" if n["stp"] == "rstp" else "Stp"
            ini += [f"*.{ned_id(nid)}.hasStp = true", f'*.{ned_id(nid)}.spanningTreeProtocol = "{protocol}"']
    return ini


def firewall_ini(sot: dict, nodes: dict) -> list[str]:
    """Makes, for each firewall, the interface→zone map and the allow rules (conduit rules) as DtFirewallAcl parameters.

    The src/dst of rules resolve the source selectors to addresses: node ID → that node address/32, zone ID → subnets of the nodes in that zone, * → *.
    """
    topo, ipam, policy = sot["topology"], sot["ipam"], sot["policy"]
    addrs: dict[str, list] = {}
    for i in ipam["interfaces"]:
        addrs.setdefault(i["if"].split(".")[0], []).append(ipaddress.ip_interface(i["addr"]))
    zone_nets: dict[str, set] = {}
    for nid, n in nodes.items():
        if n.get("zone"):
            for a in addrs.get(nid, []):
                zone_nets.setdefault(n["zone"], set()).add(str(a.network))

    def resolve(sel) -> str:
        if sel == "*":
            return "*"
        out = []
        for item in ct.as_list(sel):
            if item in nodes:
                out += [f"{a.ip}/32" for a in addrs.get(item, [])]
            else:
                out += sorted(zone_nets.get(item, []))
        return ",".join(out) if out else "0.0.0.0/32"   # an address that matches nothing when there are no addresses

    def ports(sel) -> str:
        if sel == "*":
            return "*"
        return ",".join(str(x) for x in ct.as_list(sel))

    lines = []
    for nid, n in nodes.items():
        if n["role"] != "firewall":
            continue
        zones = []
        for link in topo["links"]:
            for mine, other in ((link["a"], link["b"]), (link["b"], link["a"])):
                if mine.split(".")[0] == nid:
                    peer_zone = nodes[other.split(".")[0]].get("zone", "?")
                    zones.append(f"{inet_ifname(mine.split('.')[1])}={peer_zone}")
        rules = []
        for c in policy["conduits"]:
            if c["device"] != nid:
                continue
            for r in c["rules"]:
                rules.append(f"{r['in']} {r['out']} {resolve(r['src'])} {resolve(r['dst'])} {r['proto']} {ports(r['port'])}")
        m = f"*.{ned_id(nid)}.acl"
        lines += [f'{m}.zones = "{" ".join(sorted(zones))}"', f'{m}.rules = "{"; ".join(rules)}"',
                  f'{m}.dropLog = "${{resultdir}}/{ned_id(nid)}-drops.csv"']
    return lines


# ---------------------------------------------------------------- host scripts

def net_up(bindings: list[dict], header: str) -> str:
    """02 §4 path: container lab0 → veth → (tc mirred) → TAP (no host IP) → INET.

    At first a terminal-only Linux bridge joined the veth and the TAP. On a real Docker host, Docker
    sets net.bridge.bridge-nf-call-iptables=1 globally, so IPv4 crossing the bridge was dropped in iptables FORWARD
    (Docker default DROP). Per-bridge nf_call_iptables 0 does not turn the global setting off
    (measured 2026-11-10: veth receive +5, TAP send +0, only ARP passed). tc mirred redirection does not go through the bridge or
    netfilter and does not touch the host firewall.
    """
    s = [
        "#!/usr/bin/env bash",
        f"# {header}",
        "# Run: sudo ./net-up.sh   (the containers must be running first. If an old setup exists, run net-down.sh first)",
        "# Creates, per real endpoint: 1 TAP (owner = the user who called sudo), 1 veth pair, 2 tc redirects joining them.",
        "# Only one experiment NIC (lab0) is attached to the container. The host-side TAP and veth get no IP.",
        "# No bridge is used, so Docker's br_netfilter/iptables policy does not apply and no firewall rules are changed.",
        "set -euo pipefail",
        'OWNER="${SUDO_USER:-}"',
        '[[ $EUID -eq 0 && -n "$OWNER" ]] || { echo "run as sudo ./net-up.sh" >&2; exit 1; }',
        "for c in ip tc docker nsenter ethtool sysctl; do command -v $c >/dev/null || { echo \"$c not found\" >&2; exit 1; }; done",
        "",
        "check_no_ip() {  # the host-side interface must have no IPv4/IPv6 address (prevents a bypass path)",
        '    if ip -o addr show dev "$1" | grep -q inet; then echo "$1 has an address" >&2; exit 1; fi',
        "}",
        "redirect() {  # sends every frame received on $1 out of $2",
        '    tc qdisc add dev "$1" clsact',
        '    tc filter add dev "$1" ingress matchall action mirred egress redirect dev "$2"',
        "}",
        "wired() {  # $1 PID, $2 IP, $3 TAP, $4 veth: true if the endpoint is already connected (a rerun leaves that endpoint alone)",
        '    nsenter -t "$1" -n ip -o addr show dev lab0 2>/dev/null | grep -q "inet $2/" &&',
        '        tc filter show dev "$3" ingress 2>/dev/null | grep -qi "redirect to device $4"',
        "}",
        "clear_stale() {  # $1 TAP, $2 veth: deletes old interfaces with the same name (including ones made by another run folder)",
        "    # If a running simulation holds the TAP open, it is not deleted and creating it again fails with 'TUNSETIFF: Device or resource busy'",
        '    if ip link show dev "$1" >/dev/null 2>&1 && ! ip tuntap del dev "$1" mode tap 2>/dev/null; then',
        '        echo "$1 is held open by a running simulation (opp_run). Close Qtenv/Cmdenv and run again" >&2; exit 1; fi',
        '    ip link del "$2" 2>/dev/null || true',
        "}",
    ]
    for b in bindings:
        t, vh, vc, ifname = b["tap"], b["veth_host"], b["veth_ctr"], b["ifname"]
        # attach: extra — keep the original NIC of the container (default route) and attach one more experiment NIC
        extra = b["attach"] == "extra"
        s += [
            "",
            f"# ---- {b['node']}  ({b['ip']}/{b['prefixlen']}, {b['mac']}, INET {b['ned_module']}.{b['inet_interface']})",
            f"PID=$(docker inspect -f '{{{{.State.Pid}}}}' {b['container']})",
            f'[[ "$PID" -gt 0 ]] || {{ echo "container {b["container"]} is not running" >&2; exit 1; }}',
            f'if wired "$PID" {b["ip"]} {t} {vh}; then echo "{b["node"]}: already connected (skipped)"; else',
        ]
        if extra:
            s += ["# attach: extra — this container keeps its original NIC (default route) and sends only the routes below through INET",
                  f'nsenter -t "$PID" -n ip link del {ifname} 2>/dev/null || true']
        else:
            s += [f'if [[ $(nsenter -t "$PID" -n ip -o link | grep -cv " lo:") -ne 0 ]]; then',
                  f'    echo "{b["container"]} has a NIC other than lo (start it with network_mode none and remove old setups with net-down.sh)" >&2; exit 1; fi']
        s += [
            f"clear_stale {t} {vh}",
            f'ip tuntap add dev {t} mode tap user "$OWNER"',
            f"ip link add {vh} type veth peer name {vc}",
            f'ip link set {vc} netns "$PID"',
            f"for i in {t} {vh}; do sysctl -q -w net.ipv6.conf.$i.disable_ipv6=1; done",
            f"ip link set {t} mtu {b['mtu']} up",
            f"ip link set {vh} mtu {b['mtu']} up",
            f"ethtool -K {vh} tx off tso off gso off gro off >/dev/null 2>&1 || true",
            f"redirect {vh} {t}",
            f"redirect {t} {vh}",
            f'nsenter -t "$PID" -n ip link set {vc} name {ifname}',
            f'nsenter -t "$PID" -n ip link set {ifname} address {b["mac"]} mtu {b["mtu"]}',
            f'nsenter -t "$PID" -n ethtool -K {ifname} tx off tso off gso off gro off >/dev/null',
            'nsenter -t "$PID" -n sysctl -q -w net.ipv6.conf.all.disable_ipv6=1',
            f'nsenter -t "$PID" -n ip addr add {b["ip"]}/{b["prefixlen"]} dev {ifname}',
            f'nsenter -t "$PID" -n ip link set {ifname} up',
        ]
        if not extra:
            s.append(f'nsenter -t "$PID" -n ip route add default via {b["gateway"]} dev {ifname}')
        s += [f'nsenter -t "$PID" -n ip route add {r["prefix"]} via {r["via"]} dev {ifname}' for r in b["routes"]]
        extra_note = " · extra attachment" if extra else ""
        s += [
            f"check_no_ip {t}; check_no_ip {vh}",
            f'echo "{b["node"]}: {ifname} {b["ip"]}/{b["prefixlen"]} → {vh} ⇄(tc) {t} (owner $OWNER){extra_note}"',
            "fi",
        ]
    s += ["", 'echo "Done. Now start the simulation: scripts/run.sh sim"', ""]
    return "\n".join(s)


def net_down(bindings: list[dict], header: str) -> str:
    s = [
        "#!/usr/bin/env bash",
        f"# {header}",
        "# Run: sudo ./net-down.sh   Deletes only the interfaces net-up.sh made. Skips any that do not exist.",
        "set -uo pipefail",
        '[[ $EUID -eq 0 ]] || { echo "run as sudo ./net-down.sh" >&2; exit 1; }',
        "rc=0   # 1 only if a TAP could not be deleted. It must be 0 when all are deleted so that `net-down.sh && run.sh down` continues",
    ]
    for b in bindings:
        s += [
            f"# ---- {b['node']}",
            f"ip link del {b['veth_host']} 2>/dev/null && echo 'deleted {b['veth_host']} (+peer)' || true",
            f"ip link del {b['legacy_bridge']} 2>/dev/null && echo 'deleted {b['legacy_bridge']} (old bridge method)' || true",
            f"ip tuntap del dev {b['tap']} mode tap 2>/dev/null && echo 'deleted {b['tap']}' || true",
            f"ip link show dev {b['tap']} >/dev/null 2>&1 && {{ echo '{b['tap']} could not be deleted: a running simulation holds it open. "
            f"Close Qtenv/Cmdenv and run again' >&2; rc=1; }}",
        ]
    s += ['exit "$rc"', ""]
    return "\n".join(s)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sot_dir", type=Path)
    ap.add_argument("--network", required=True)
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--accept", default="", help="known and accepted unmet rules (comma-separated), e.g. G2,G8")
    args = ap.parse_args()
    info = generate(args.sot_dir, args.network, args.out, {r for r in args.accept.split(",") if r})
    print(f"{args.sot_dir} → {args.out}: nodes {info['nodes']}, links {info['links']}, real endpoints {info['endpoints']}, "
          f"SoT sha256 {info['digest'][:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

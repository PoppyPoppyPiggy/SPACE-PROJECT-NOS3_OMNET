#!/usr/bin/env python3
"""SoT에서 OMNeT++/INET 입력과 Docker 접속 스크립트를 생성한다.

    python3 tools/gen/sot_to_omnet.py sot/ot_target --network LiveOt -o live_ot/simulations/generated

생성물(모두 같은 디렉터리):
  <Network>.ned      네트워크. 노드 타입은 model/ned/dtwin/node, 채널은 INET Eth* (지연 = 길이 / 2e8)
  ipv4config.xml     Ipv4NetworkConfigurator 주소(ipam.yaml 그대로)
  generated.ini      [General] 안에 include하는 항목: 구성기 XML, 실제 단말의 TAP·MAC·MTU, STP, 방화벽 규칙, 표시 이름
  bindings.json      실제 단말 ↔ 컨테이너 ↔ 호스트 인터페이스 대응표(02 §10 binding inventory)
  net-up.sh          sudo로 실행: TAP·veth를 만들어 tc로 직접 잇고, 컨테이너에 실험 NIC 하나를 붙인다
  net-down.sh        sudo로 실행: net-up.sh가 만든 것만 지운다(예전 bridge 방식의 잔여물 포함)

생성 전에 구조 검사기(check_topology)를 돌려 오류가 있으면 멈춘다. 생성물은 손으로 고치지 않는다.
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

# model/ned/dtwin/node에 NED 구현이 있는 노드 타입. SoT에 type이 없으면 역할로 정한다
NED_TYPES = {"DtRouter", "DtSwitch", "DtHost", "RealEndpoint", "DtFirewall", "DtGroundStation", "DtSatelliteRf", "DtLinkJammer"}
ROLE_DEFAULT_TYPE = {"router": "DtRouter", "switch": "DtSwitch", "host": "DtHost", "server": "DtHost"}
# 무선 채널: 케이블이 아니므로 NED 연결을 만들지 않는다. 양 끝은 wlanN 인터페이스이고, 신호는 radioMedium으로 오간다
RADIO_CHANNELS = {"SpaceS"}
WLAN_IFNAME = re.compile(r"wlan\d+")
CHANNEL_BITRATE = {"Eth10M": "10Mbps", "Eth100M": "100Mbps", "Eth1G": "1Gbps", "Eth10G": "10Gbps"}
LAB_IFNAME = "lab0"
MTU = 1500

# Qtenv 캔버스(px). 위쪽에는 여백 말고도 제목·범례 자리를 둔다. 오른쪽 여백은 바닥판 라벨과 보조 모듈 자리다
HEADER_H = 190
PAD_LEFT, PAD_TOP, PAD_RIGHT, PAD_BOTTOM = 60, 20, 260, 80
LEGEND_LINE_H = 19

# Qtenv 아이콘: 역할로 먼저 고르고, 단말·서버는 노드 ID 끝말로 고른다(위에서부터 처음 맞는 것)
ROLE_ICONS = {"router": "abstract/router", "switch": "device/switch", "firewall": "device/firewall"}
SUFFIX_ICONS = (
    ("-db", "abstract/db"),
    ("-objects", "device/disk"),
    ("-gw", "abstract/dispatcher"),
    ("-api", "device/server2"),
    ("-egse", "device/satellite"),
    ("-fep", "device/modem"),          # 기저대역 모뎀·프레임 처리
    ("-sat", "device/cpu"),            # 위성 본체(탑재 컴퓨터)
    ("-acu", "device/receiverdish"),
    ("-plc", "device/card"),
    (("-ccs", "-mcs", "-fds", "-scada"), "device/pc3"),
)


def ned_id(nid: str) -> str:
    return nid.replace("-", "_")


def iface_index(ifname: str) -> int:
    m = re.fullmatch(r"(?:eth|p)(\d+)", ifname)
    if not m:
        raise SystemExit(f"인터페이스 이름 {ifname}은(는) ethN 또는 pN 형식이어야 한다(INET 게이트 번호로 쓴다)")
    return int(m.group(1))


def inet_ifname(ifname: str) -> str:
    """SoT 인터페이스 이름 → INET 인터페이스 이름. ethN·pN → ethN(유선 게이트 번호), wlanN → wlanN(무선)."""
    if WLAN_IFNAME.fullmatch(ifname):
        return ifname
    return f"eth{iface_index(ifname)}"


def mac_from_ip(ip: str) -> str:
    """02:00:<IPv4 4바이트>. 로컬 관리 유니캐스트이며, 주소가 유일하면(G5) MAC도 유일하다."""
    return "02:00:" + ":".join(f"{b:02x}" for b in ipaddress.IPv4Address(ip).packed)


def host_names(nid: str) -> dict:
    """호스트 쪽 인터페이스 이름. 노드 ID 해시 6자리를 붙여 IFNAMSIZ(15자) 안에 들게 한다."""
    h = hashlib.sha1(nid.encode()).hexdigest()[:6]
    return {"tap": f"dtt{h}", "veth_host": f"dth{h}", "veth_ctr": f"dtc{h}", "legacy_bridge": f"dtb{h}"}


# ---------------------------------------------------------------- Qtenv 캔버스

def canvas_layout(sot_dir: Path) -> dict:
    """view.yaml이 있으면 draw.io 그림과 같은 배치를 Qtenv 캔버스 좌표로 만든다.

    돌려주는 것: 노드 위치, 구역 바닥판 다각형(아이소메트릭 평행사변형), 사이트 라벨, 캔버스 크기.
    바닥판 계산은 sot_to_drawio와 같다(u-v 직사각형 = 화면의 평행사변형).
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
            label = "사업자 WAN"
        plates.append({"zone": zid, "points": page.plate_corners(rect), "fill": fill, "stroke": stroke, "label": label,
                       "label_at": page.xy(*page.XY(u1, v0))})
    sites = []
    for sid, at in page.view.get("site_labels", {}).items():
        X, Y = page.to_xy(at)
        role = page.view.get("site_roles", {}).get(sid, page.sites[sid]["role"])
        # 머리말은 §4 클러스터 이름(site_roles)이 앞선다. 지역은 그 안에 '가정'으로 남는다.
        # 그래프는 사이트 id로 머리말을 찾으므로(graph.js) 지역으로 시작하지 않아도 된다.
        sites.append({"id": sid, "text": role, "at": page.xy(X, Y)})

    # 모든 그림 요소를 덮는 범위를 구해, 왼쪽 위가 (0, 0) 근처에 오도록 옮긴다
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
    if n.get("type") == "DtLinkJammer":
        return "device/antennatower"
    if n["role"] in ROLE_ICONS:
        return ROLE_ICONS[n["role"]]
    for suffix, icon in SUFFIX_ICONS:
        if n["id"].endswith(suffix):
            return icon
    return "device/laptop" if n.get("realization") == "docker" else "device/terminal"


def load_explain(sot_dir: Path) -> dict:
    """쉬운 설명(explain.yaml). 웹 콘솔과 같은 원천이다. 없으면 빈 것."""
    path = sot_dir / "explain.yaml"
    return ct.load_rules(path) if path.exists() else {}


def display_text(text: str) -> str:
    """display string 값에 넣을 글자. 쉼표(인자 구분)·세미콜론(태그 구분)·등호를 다른 글자로, 따옴표·역슬래시·줄바꿈을 뺀다."""
    for a, b in ((", ", " · "), (",", " · "), (";", "."), ("=", "＝"), ('"', "'"), ("\\", "/"), ("\n", " ")):
        text = text.replace(a, b)
    return text.strip()


def node_tooltip(n: dict, explain: dict) -> str | None:
    """Qtenv에서 노드에 마우스를 올렸을 때의 쉬운 풀이(tt): "무엇 — 하는 일". 웹 콘솔 툴팁과 같은 말이다."""
    e = (explain.get("systems") or {}).get(n["id"]) or (explain.get("roles") or {}).get(n["role"])
    return display_text(f"{e['what']} — {e['does']}") if e else None


def node_display(n: dict, ip: str | None, explain: dict | None = None) -> str:
    """역할·기능별 아이콘과 라벨. 실제 Docker 단말은 초록 상태 점(i2)과 초록 IP 라벨로 구분한다."""
    d = [f"i={node_icon(n)}"]
    tip = node_tooltip(n, explain or {})
    if tip:
        d.append(f"tt={tip}")
    # 한국어 이름은 아이콘 아래 이름 자리에 나온다(generated.ini의 display-name). 여기 t= 에는 주소·실현 방식만 둔다.
    # 실제 Docker 단말은 초록 점과 초록 글씨. 방화벽의 t= 는 DtFirewallAcl이 허용·차단 집계로 채운다
    if n.get("realization") == "docker":
        d.append("i2=status/green")
        d.append(f"t={ip or ''} · 실제 Docker,r,#1A7F37")
    elif n["role"] in ("host", "server"):
        d.append(f"t={ip or ''} · INET 시뮬레이션,r,#57606A")
    return ";".join(d)


def ned_quote(s: str) -> str:
    """NED 문자열 값 안에 넣을 글자. 큰따옴표는 작은따옴표로 바꾼다."""
    return s.replace('"', "'")


def text_width(text: str, size: int = 11) -> float:
    """글자 폭 어림(px): 한글은 전각, 나머지는 반각."""
    return sum(size if ord(ch) > 0x2E80 else size * 0.58 for ch in text)


def ned_figures(layout: dict, network_title: str, explain: dict | None = None, zone_level: dict | None = None) -> list[str]:
    """구역 바닥판·라벨·제목·범례를 NED @figure로. 바닥판은 장비 아래(zIndex<0)에 그린다.
    explain이 있으면 구역 라벨 뒤에 그 층의 쉬운 풀이(levels.hint)를, 범례는 qtenv_legend를 쓴다."""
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
    # 제목·범례 상자. Qtenv가 맨 왼쪽 위에 네트워크 이름을 쓰므로 그 아래(y=30)부터 둔다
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


# ---------------------------------------------------------------- 생성

def generate(sot_dir: Path, network: str, out: Path, accept: set[str] | None = None) -> dict:
    """accept: 알고 있는 미충족 규칙(예: 02 구조의 G2·G8). 오류가 이 규칙에만 있을 때 생성하고, 생성물에 남긴다."""
    accept = accept or set()
    rep = ct.run(sot_dir)
    errors = rep.errors()
    rejected = [f for f in errors if f.rule not in accept]
    if rejected:
        for f in rejected:
            print(f"✗ {f.rule} {f.message}", file=sys.stderr)
        raise SystemExit(f"{sot_dir}: 구조 검사 오류가 있어 생성하지 않는다"
                         + (f" (--accept {','.join(sorted(accept))} 밖의 오류)" if accept else ""))
    sot = ct.load_sot(sot_dir)
    topo, ipam = sot["topology"], sot["ipam"]
    nodes = {n["id"]: n for n in topo["nodes"]}
    digest = ct.sot_digest(sot_dir)
    accepted = sorted({f.rule for f in errors})
    note = f" 알고 수용한 미충족 규칙: {', '.join(accepted)} (오류 {len(errors)}건)." if accepted else ""
    header = f"generated by tools/gen/sot_to_omnet.py from {sot_dir} (sha256 {digest[:16]}).{note} 손으로 고치지 않는다."
    out.mkdir(parents=True, exist_ok=True)

    for n in nodes.values():
        t = n.get("type") or ROLE_DEFAULT_TYPE.get(n["role"])
        if t not in NED_TYPES:
            raise SystemExit(f"{n['id']}: 타입 {t}의 NED 구현이 없다")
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
    """NED 네트워크 파일 내용과 무선 링크(양 끝 노드 쌍) 목록. 무선 링크는 연결선 없이 radioMedium으로 잇는다."""
    gates: dict[str, int] = {}
    conns = []
    channels = set()
    radio_links = []
    for link in topo["links"]:
        if link["channel"] in RADIO_CHANNELS:
            ends = [e.split(".") for e in (link["a"], link["b"])]
            if not all(WLAN_IFNAME.fullmatch(ifn) for _, ifn in ends):
                raise SystemExit(f"{link['id']}: 무선 채널 {link['channel']}의 양 끝은 wlanN 인터페이스여야 한다")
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
    bx, by = w - 150, h - 40  # 보조 모듈(구성기·시나리오·시각화)은 오른쪽 아래 구석에 작게 둔다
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
    """실제 단말(realization: docker) 대응표: INET 모듈·인터페이스, 컨테이너 주소·경로, 호스트 인터페이스 이름."""
    addr = {i["if"]: ipaddress.ip_interface(i["addr"]) for i in ipam["interfaces"]}
    gw = {e["node"]: e for e in ipam["endpoints"]}
    bindings = []
    for nid, n in nodes.items():
        if n.get("realization") != "docker":
            continue
        ifs = [k for k in addr if k.split(".")[0] == nid]
        if len(ifs) != 1:
            raise SystemExit(f"{nid}: 실제 단말은 인터페이스가 하나여야 한다(02 §4)")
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
        raise SystemExit("호스트 인터페이스 이름이 겹친다(해시 충돌). 노드 ID를 바꾼다")
    return bindings


def generated_ini(network: str, header: str, sot: dict, nodes: dict, bindings: list[dict],
                  radio_links: list[tuple[str, str]]) -> list[str]:
    """generated.ini 줄(omnetpp.ini의 [General] 바로 아래에서 include한다)."""
    ini = [f"# {header}", f"network = {network}", '*.configurator.config = xmldoc("ipv4config.xml")']
    # Ext 인터페이스는 비트율 기본값이 nan이라 채널 비트율과 맞춰 주어야 한다(INET이 둘이 다르면 멈춘다)
    channel_of = {end: l["channel"] for l in sot["topology"]["links"] for end in (l["a"], l["b"])}
    for b in bindings:
        m = f"*.{ned_id(b['node'])}.{b['inet_interface']}"
        end = next(k for k in channel_of if k.split(".")[0] == b["node"])
        ini += [f'{m}.device = "{b["tap"]}"', f'{m}.address = "{b["mac"]}"', f"{m}.mtu = {b['mtu']}B",
                f"{m}.bitrate = {CHANNEL_BITRATE[channel_of[end]]}"]
    ini += firewall_ini(sot, nodes)
    # 지상국 안테나가 위성 방향 오차를 보이도록(자동 추적 시험에도 쓴다) 무선 링크 맞은편 위성의 궤도 모듈을 알려 준다
    for a, b in radio_links:
        for gs, sat in ((a, b), (b, a)):
            if nodes[gs]["_ned"] == "DtGroundStation" and nodes[sat]["_ned"] == "DtSatelliteRf":
                ini.append(f'*.{ned_id(gs)}.mount.targetMobilityModule = "^.^.{ned_id(sat)}.orbit"')
    # Qtenv 아이콘 아래 이름: 모듈 이름(dj_fw) 대신 SoT의 한국어 이름. run.sh가 Qtenv 이름 형식을 "표시 이름"으로 맞춘다
    ini += [f'*.{ned_id(nid)}.display-name = "{n["label"]}"' for nid, n in nodes.items() if n.get("label")]
    for nid, n in nodes.items():
        if n["role"] == "switch" and n.get("stp", "none") != "none":
            protocol = "Rstp" if n["stp"] == "rstp" else "Stp"
            ini += [f"*.{ned_id(nid)}.hasStp = true", f'*.{ned_id(nid)}.spanningTreeProtocol = "{protocol}"']
    return ini


def firewall_ini(sot: dict, nodes: dict) -> list[str]:
    """방화벽마다 인터페이스→구역 대응과 허용 규칙(관로 규칙)을 DtFirewallAcl 파라미터로 만든다.

    규칙의 src/dst는 원본 선택자를 주소로 푼다: 노드 ID → 그 노드 주소/32, 구역 ID → 그 구역 노드들의 서브넷, * → *.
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
        return ",".join(out) if out else "0.0.0.0/32"   # 아무 주소도 없으면 어디에도 맞지 않는 주소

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


# ---------------------------------------------------------------- 호스트 스크립트

def net_up(bindings: list[dict], header: str) -> str:
    """02 §4 경로: 컨테이너 lab0 → veth → (tc mirred) → TAP(호스트 IP 없음) → INET.

    처음에는 단말 전용 Linux bridge로 veth와 TAP을 이었다. 실제 Docker 호스트에서는 Docker가
    net.bridge.bridge-nf-call-iptables=1을 전역으로 켜 두어, bridge를 지나는 IPv4가 iptables FORWARD
    (Docker 기본 DROP)에서 버려졌다. bridge별 nf_call_iptables 0은 전역 설정을 끄지 못한다
    (2026-11-10 실측: veth 수신 +5, TAP 송신 +0, ARP만 통과). tc mirred 리다이렉트는 bridge와
    netfilter를 거치지 않고, 호스트 방화벽도 건드리지 않는다.
    """
    s = [
        "#!/usr/bin/env bash",
        f"# {header}",
        "# 실행: sudo ./net-up.sh   (컨테이너가 먼저 실행 중이어야 한다. 예전 설정이 있으면 net-down.sh 먼저)",
        "# 만드는 것: 실제 단말마다 TAP 1(소유자 = sudo를 부른 사용자), veth 쌍 1, 둘을 잇는 tc 리다이렉트 2.",
        "# 컨테이너에는 실험 NIC(lab0) 하나만 붙인다. 호스트 쪽 TAP·veth에는 IP를 두지 않는다.",
        "# bridge를 쓰지 않으므로 Docker의 br_netfilter/iptables 정책과 무관하고, 방화벽 규칙도 바꾸지 않는다.",
        "set -euo pipefail",
        'OWNER="${SUDO_USER:-}"',
        '[[ $EUID -eq 0 && -n "$OWNER" ]] || { echo "sudo ./net-up.sh 로 실행한다" >&2; exit 1; }',
        "for c in ip tc docker nsenter ethtool sysctl; do command -v $c >/dev/null || { echo \"$c 없음\" >&2; exit 1; }; done",
        "",
        "check_no_ip() {  # 호스트 쪽 인터페이스에 IPv4/IPv6 주소가 없어야 한다(우회 경로 방지)",
        '    if ip -o addr show dev "$1" | grep -q inet; then echo "$1 에 주소가 있다" >&2; exit 1; fi',
        "}",
        "redirect() {  # $1 이 받은 프레임을 모두 $2 로 내보낸다",
        '    tc qdisc add dev "$1" clsact',
        '    tc filter add dev "$1" ingress matchall action mirred egress redirect dev "$2"',
        "}",
        "wired() {  # $1 PID, $2 IP, $3 TAP, $4 veth: 이미 연결된 단말이면 참(다시 실행해도 그 단말은 건드리지 않는다)",
        '    nsenter -t "$1" -n ip -o addr show dev lab0 2>/dev/null | grep -q "inet $2/" &&',
        '        tc filter show dev "$3" ingress 2>/dev/null | grep -qi "redirect to device $4"',
        "}",
        "clear_stale() {  # $1 TAP, $2 veth: 이름이 같은 예전 인터페이스(다른 실행 폴더가 만든 것 포함)를 지운다",
        "    # 실행 중인 시뮬레이션이 TAP을 열고 있으면 지워지지 않고, 새로 만들 때 'TUNSETIFF: Device or resource busy'가 난다",
        '    if ip link show dev "$1" >/dev/null 2>&1 && ! ip tuntap del dev "$1" mode tap 2>/dev/null; then',
        '        echo "$1 을(를) 실행 중인 시뮬레이션(opp_run)이 열고 있다. Qtenv/Cmdenv를 끈 뒤 다시 실행한다" >&2; exit 1; fi',
        '    ip link del "$2" 2>/dev/null || true',
        "}",
    ]
    for b in bindings:
        t, vh, vc, ifname = b["tap"], b["veth_host"], b["veth_ctr"], b["ifname"]
        # attach: extra — 컨테이너의 원래 NIC(기본 경로)를 두고 실험 NIC를 하나 더 붙인다
        extra = b["attach"] == "extra"
        s += [
            "",
            f"# ---- {b['node']}  ({b['ip']}/{b['prefixlen']}, {b['mac']}, INET {b['ned_module']}.{b['inet_interface']})",
            f"PID=$(docker inspect -f '{{{{.State.Pid}}}}' {b['container']})",
            f'[[ "$PID" -gt 0 ]] || {{ echo "컨테이너 {b["container"]} 가 실행 중이 아니다" >&2; exit 1; }}',
            f'if wired "$PID" {b["ip"]} {t} {vh}; then echo "{b["node"]}: 이미 연결됨(건너뜀)"; else',
        ]
        if extra:
            s += ["# attach: extra — 이 컨테이너는 원래 NIC(기본 경로)를 그대로 두고, INET으로는 아래 경로만 보낸다",
                  f'nsenter -t "$PID" -n ip link del {ifname} 2>/dev/null || true']
        else:
            s += [f'if [[ $(nsenter -t "$PID" -n ip -o link | grep -cv " lo:") -ne 0 ]]; then',
                  f'    echo "{b["container"]} 에 lo 말고 다른 NIC가 있다(network_mode none으로 시작하고, 예전 설정은 net-down.sh로 지운다)" >&2; exit 1; fi']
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
        extra_note = " · 추가 접속" if extra else ""
        s += [
            f"check_no_ip {t}; check_no_ip {vh}",
            f'echo "{b["node"]}: {ifname} {b["ip"]}/{b["prefixlen"]} → {vh} ⇄(tc) {t} (owner $OWNER){extra_note}"',
            "fi",
        ]
    s += ["", 'echo "완료. 이제 시뮬레이션을 시작한다: scripts/run.sh sim"', ""]
    return "\n".join(s)


def net_down(bindings: list[dict], header: str) -> str:
    s = [
        "#!/usr/bin/env bash",
        f"# {header}",
        "# 실행: sudo ./net-down.sh   net-up.sh가 만든 인터페이스만 지운다. 없으면 건너뛴다.",
        "set -uo pipefail",
        '[[ $EUID -eq 0 ]] || { echo "sudo ./net-down.sh 로 실행한다" >&2; exit 1; }',
        "rc=0   # 못 지운 TAP이 있을 때만 1. 다 지웠으면 0이라야 `net-down.sh && run.sh down`이 이어진다",
    ]
    for b in bindings:
        s += [
            f"# ---- {b['node']}",
            f"ip link del {b['veth_host']} 2>/dev/null && echo 'deleted {b['veth_host']} (+peer)' || true",
            f"ip link del {b['legacy_bridge']} 2>/dev/null && echo 'deleted {b['legacy_bridge']} (예전 bridge 방식)' || true",
            f"ip tuntap del dev {b['tap']} mode tap 2>/dev/null && echo 'deleted {b['tap']}' || true",
            f"ip link show dev {b['tap']} >/dev/null 2>&1 && {{ echo '{b['tap']} 을(를) 지우지 못했다: 실행 중인 시뮬레이션이 열고 있다. "
            f"Qtenv/Cmdenv를 끈 뒤 다시 실행한다' >&2; rc=1; }}",
        ]
    s += ['exit "$rc"', ""]
    return "\n".join(s)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sot_dir", type=Path)
    ap.add_argument("--network", required=True)
    ap.add_argument("-o", "--out", type=Path, required=True)
    ap.add_argument("--accept", default="", help="알고 수용하는 미충족 규칙(쉼표 구분), 예: G2,G8")
    args = ap.parse_args()
    info = generate(args.sot_dir, args.network, args.out, {r for r in args.accept.split(",") if r})
    print(f"{args.sot_dir} → {args.out}: 노드 {info['nodes']}, 링크 {info['links']}, 실제 단말 {info['endpoints']}, "
          f"SoT sha256 {info['digest'][:16]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

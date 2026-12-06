#!/usr/bin/env python3
"""SoT에서 아이소메트릭 draw.io 네트워크 구조도를 생성한다.

    python3 tools/gen/sot_to_drawio.py sot/ot_target sot/current_02 -o docs/diagrams/network.drawio

SoT 디렉터리마다 draw.io 페이지 하나를 만든다. 장비·링크·구역·흐름은 topology/ipam/policy에서,
화면 배치만 같은 디렉터리의 view.yaml에서 읽는다(02 설계 §10: view를 업무 식별자와 분리).
그림은 생성물이다. 고칠 것이 있으면 SoT나 view.yaml을 고치고 다시 생성한다.

좌표: view.yaml의 위치는 아이소메트릭 단위 (X, Y)다. X는 화면 오른쪽, Y는 아래쪽이며
X 1단위 = grid[0] px, Y 1단위 = grid[1] px. 등각 축 위의 좌표는 u = (X+Y)/2, v = (Y-X)/2로
바꾸어 구역 바닥판(u-v 직사각형 = 화면의 평행사변형)을 계산한다.

레이어: 구역 바닥판 / 링크 / 장비 / 허용 업무 흐름 / 차단 확인(기본 숨김) / 모델 밖 맥락.
"""
from __future__ import annotations

import argparse
import base64
import html
import itertools
import re
import sys
import urllib.parse
import zlib
from datetime import date
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "check"))
import check_topology as ct  # noqa: E402

# draw.io Citrix 라이브러리(아이소메트릭 아이콘). 크기는 draw.io 사이드바 기본값(Sidebar-Citrix.js)의 비율을 유지한다.
CITRIX = {
    "router": (110, 73), "switch": (184, 83), "firewall": (150, 186), "web_server": (153, 180),
    "file_server": (142, 194), "database_server": (160, 180), "proxy_server": (153, 180),
    "laptop_1": (182, 154), "command_center": (151, 192), "1u_2u_server": (200, 78.2),
    "cloud": (190, 124), "tower_server": (130, 170),
}
ICON_SCALE = {"router": 0.55, "switch": 0.38, "firewall": 0.32, "laptop_1": 0.36, "1u_2u_server": 0.34,
              "cloud": 1.0}
DEFAULT_SCALE = 0.36

LEVEL_COLORS = {  # (fill, stroke) — Purdue 수준별 바닥판
    5: ("#F5F5F5", "#9E9E9E"), 4: ("#DAE8FC", "#6C8EBF"), 3.5: ("#FFE6CC", "#D79B00"),
    3: ("#D5E8D4", "#82B366"), 2: ("#FFF2CC", "#D6B656"), 1: ("#F8CECC", "#B85450"), 0: ("#EEEEEE", "#999999"),
}
LEVEL_NAMES = {5: "WAN", 4: "Enterprise", 3.5: "DMZ", 3: "Operations", 2: "Supervisory", 1: "Basic control", 0: "Physical process"}
# 위 두 표는 수준(float)으로 바로 찾는다. 4.0 == 4이고 해시도 같아 정수 키에도 맞는다.

PLATE_LABEL_W = 160   # 바닥판 라벨 상자 폭(px)
SITE_LABEL_W = 260    # 사이트 라벨 상자 폭(px)
VERTEX_GEOMETRY = re.compile(r'<mxGeometry x="([-0-9.]+)" y="([-0-9.]+)" width="([0-9.]+)" height="([0-9.]+)"')


def compress_stencil(xml: str) -> str:
    """draw.io Graph.compress와 같은 방식: encodeURIComponent → raw deflate → base64."""
    data = urllib.parse.quote(xml, safe="~()*!.'-_").encode()
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return base64.b64encode(c.compress(data) + c.flush()).decode()


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def icon_for(node: dict) -> str:
    nid, role = node["id"], node["role"]
    if role == "router":
        return "router"
    if role == "switch":
        return "switch"
    if role == "firewall":
        return "firewall"
    if role == "server":
        if nid.endswith("-db"):
            return "database_server"
        if nid.endswith("-objects"):
            return "file_server"
        if nid.endswith("-gw"):
            return "proxy_server"
        if nid.endswith("-api"):
            return "web_server"
        return "tower_server"
    # host: Docker 사용자 단말은 노트북, L2 감시·제어 단말은 관제 콘솔, L1 제어 장비는 랙 장비
    if node.get("realization") == "docker":
        return "laptop_1"
    if node.get("_level") == 2.0:
        return "command_center"
    if node.get("_level") == 1.0:
        return "1u_2u_server"
    return "laptop_1"


class Page:
    def __init__(self, sot_dir: Path):
        self.sot_dir = sot_dir
        self.sot = ct.load_sot(sot_dir)
        with (sot_dir / "view.yaml").open(encoding="utf-8") as fh:
            self.view = yaml.safe_load(fh)
        topo = self.sot["topology"]
        self.nodes = {n["id"]: dict(n) for n in topo["nodes"]}
        self.zones = {z["id"]: z for z in topo["zones"]}
        self.sites = {s["id"]: s for s in topo["sites"]}
        self.links = topo["links"]
        self.flows = self.sot["policy"]["flows"]
        # 차단 흐름의 글자는 화면 문구 원천(explain.yaml의 why)에서 가져온다. 없는 구조는 policy의 desc를 쓴다
        self.why: dict[str, str] = {}
        explain = sot_dir / "explain.yaml"
        if explain.exists():
            with explain.open(encoding="utf-8") as fh:
                self.why = {k: v.get("why", "") for k, v in (yaml.safe_load(fh).get("flows") or {}).items()}
        self.addr = {i["if"].split(".")[0]: i["addr"].split("/")[0]
                     for i in self.sot["ipam"]["interfaces"]}
        for n in self.nodes.values():
            if "zone" in n:
                n["_level"] = float(self.zones[n["zone"]]["level"])
        self.gx, self.gy = self.view.get("grid", [95, 55])
        self.pos = self._positions()
        self.cells: list[str] = []
        self.warnings: list[str] = []

    # ---------------------------------------------------------- 배치

    def _positions(self) -> dict[str, tuple[float, float]]:
        """노드 위치를 (X, Y)로 돌려준다. view.yaml이 coords: uv면 place·rows를 (u, v)로 읽는다."""
        uv_mode = self.view.get("coords", "xy") == "uv"
        pos = {k: tuple(v) for k, v in self.view.get("place", {}).items()}
        neighbors: dict[str, list[str]] = {n: [] for n in self.nodes}
        for link in self.links:
            a, b = ct.link_nodes(link)
            neighbors[a].append(b)
            neighbors[b].append(a)
        for sw, spec in self.view.get("rows", {}).items():
            if sw not in pos:
                raise SystemExit(f"{self.sot_dir}: rows의 {sw}에 위치가 없음")
            eps = [n for n in neighbors[sw] if self.nodes[n]["role"] in ("host", "server")]
            x0, y0 = pos[sw]
            sx, sy = spec["start"]
            dx, dy = spec["step"]
            for k, ep in enumerate(eps):
                if ep in pos:
                    raise SystemExit(f"{self.sot_dir}: {ep} 위치가 place와 rows에 모두 있음")
                pos[ep] = (x0 + sx + k * dx, y0 + sy + k * dy)
        missing = sorted(set(self.nodes) - set(pos))
        extra = sorted(set(pos) - set(self.nodes))
        if missing or extra:
            raise SystemExit(f"{self.sot_dir}: view 위치 누락 {missing}, 없는 노드 {extra}")
        if uv_mode:
            pos = {k: self.XY(u, v) for k, (u, v) in pos.items()}
        return pos

    def to_xy(self, p) -> tuple[float, float]:
        """view.yaml의 좌표 한 개(at, site_labels)를 (X, Y)로."""
        return self.XY(*p) if self.view.get("coords", "xy") == "uv" else tuple(p)

    def xy(self, X: float, Y: float) -> tuple[float, float]:
        return X * self.gx, Y * self.gy

    @staticmethod
    def uv(X: float, Y: float) -> tuple[float, float]:
        return (X + Y) / 2, (Y - X) / 2

    @staticmethod
    def XY(u: float, v: float) -> tuple[float, float]:
        return u - v, u + v

    def plate_rect(self, zid: str) -> tuple[float, float, float, float] | None:
        """구역 바닥판의 u-v 직사각형 (u0, u1, v0, v1): 구역 노드를 모두 덮고 plate_margin만큼 넓힌다.

        구역에 노드가 없으면 None. Qtenv 캔버스(sot_to_omnet.canvas_layout)도 이 계산을 쓴다.
        """
        members = [n for n in self.nodes if self.nodes[n].get("zone") == zid]
        if not members:
            return None
        margin = self.view.get("plate_margin", 0.75)
        uvs = [self.uv(*self.pos[n]) for n in members]
        us, vs = [u for u, _ in uvs], [v for _, v in uvs]
        return min(us) - margin, max(us) + margin, min(vs) - margin, max(vs) + margin

    def plate_corners(self, rect: tuple[float, float, float, float]) -> list[tuple[float, float]]:
        """u-v 직사각형의 네 꼭짓점을 화면 좌표(px)로. 화면에서는 평행사변형이다."""
        u0, u1, v0, v1 = rect
        return [self.xy(*self.XY(u, v)) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]

    # ---------------------------------------------------------- 셀

    def add(self, cid: str, value: str, style: str, x: float, y: float, w: float, h: float, parent: str) -> None:
        self.cells.append(
            f'<mxCell id="{esc(cid)}" value="{esc(value)}" style="{esc(style)}" vertex="1" parent="{parent}">'
            f'<mxGeometry x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" as="geometry"/></mxCell>')

    def edge(self, cid: str, value: str, style: str, src: str, dst: str, parent: str,
             points: list[tuple[float, float]] | None = None,
             label_offset: tuple[float, float] | None = None) -> None:
        pts = ""
        if points:
            pts = '<Array as="points">' + "".join(f'<mxPoint x="{x:.1f}" y="{y:.1f}"/>' for x, y in points) + "</Array>"
        if label_offset:
            pts += f'<mxPoint x="{label_offset[0]:.1f}" y="{label_offset[1]:.1f}" as="offset"/>'
        self.cells.append(
            f'<mxCell id="{esc(cid)}" value="{esc(value)}" style="{esc(style)}" edge="1" parent="{parent}" '
            f'source="{esc(src)}" target="{esc(dst)}"><mxGeometry relative="1" as="geometry">{pts}</mxGeometry></mxCell>')

    # ---------------------------------------------------------- 그리기

    def draw_plates(self) -> None:
        rects = {}
        for zid, z in self.zones.items():
            rect = self.plate_rect(zid)
            if rect is None:
                continue
            rects[zid] = rect
            u0, u1, v0, v1 = rect
            corners = self.plate_corners(rect)
            xs, ys = [c[0] for c in corners], [c[1] for c in corners]
            bx, by, bw, bh = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
            path = "".join(f'<{"move" if i == 0 else "line"} x="{x - bx:.1f}" y="{y - by:.1f}"/>'
                           for i, (x, y) in enumerate(corners)) + "<close/>"
            stencil = (f'<shape name="plate" h="{bh:.1f}" w="{bw:.1f}" aspect="variable" strokewidth="inherit">'
                       f'<connections/><background><path>{path}</path></background>'
                       f'<foreground><fillstroke/></foreground></shape>')
            level = float(z["level"])
            fill, stroke = LEVEL_COLORS[level]
            self.add(f"plate-{zid}", "", f"shape=stencil({compress_stencil(stencil)});fillColor={fill};"
                     f"strokeColor={stroke};strokeWidth=1.5;opacity=75;movable=1;", bx, by, bw, bh, "L-plates")
            # 바닥판 라벨: 기본은 화면 오른쪽 꼭짓점(u1, v0)의 오른쪽. view.yaml plate_label로 left(왼쪽 꼭짓점)를 고를 수 있다
            if self.view.get("plate_label", {}).get(zid, "right") == "right":
                (lx, ly), align = self.xy(*self.XY(u1, v0)), "left"
            else:
                (lx, ly), align = self.xy(*self.XY(u0, v1)), "right"
                lx -= PLATE_LABEL_W
            sl = f" · SL-T {z['sl_t']}" if z.get("sl_t") else ""
            transit = " · transit" if z.get("transit") else ""
            self.add(f"plate-label-{zid}",
                     f"<b>L{level:g} {z.get('name') or LEVEL_NAMES.get(level, '')}</b><br>{zid}{sl}{transit}",
                     f"text;html=1;align={align};verticalAlign=middle;fontSize=10;"
                     f"fontColor={stroke};spacingLeft=6;spacingRight=6;whiteSpace=nowrap;",
                     lx, ly - 15, PLATE_LABEL_W, 30, "L-plates")
        for za, zb in itertools.combinations(sorted(rects), 2):
            (au0, au1, av0, av1), (bu0, bu1, bv0, bv1) = rects[za], rects[zb]
            if au0 < bu1 and bu0 < au1 and av0 < bv1 and bv0 < av1:
                self.warnings.append(f"바닥판 겹침: {za} ↔ {zb}")
        for n, (X, Y) in self.pos.items():
            u, v = self.uv(X, Y)
            for zid, (u0, u1, v0, v1) in rects.items():
                if self.nodes[n].get("zone") != zid and u0 < u < u1 and v0 < v < v1:
                    self.warnings.append(f"{n}이(가) 다른 구역 {zid}의 바닥판 위에 있음")

    def node_label(self, n: dict) -> str:
        nid = n["id"]
        if n["role"] in ("switch", "router"):
            return f'<font style="font-size:9px">{nid}</font>'
        if n["role"] == "firewall":
            return f'<b><font color="#C05A00">{nid}</font></b>'
        if n.get("realization") == "docker":
            tag = '<font color="#1A7F37">● Docker</font>'
        else:
            tag = '<font color="#6E7781">○ INET 시뮬레이션</font>'
        label = f"<b>{nid}</b><br>{self.addr.get(nid, '')}<br>{tag}"
        # 기능 설명은 괄호·가운뎃점 앞의 짧은 이름만 붙인다
        short = (n.get("function") or "").split("(")[0].split("·")[0].strip()
        if short:
            label += f'<br><font color="#57606A" style="font-size:9px">{esc(short)}</font>'
        return label

    def draw_nodes(self) -> None:
        for nid, n in self.nodes.items():
            icon = icon_for(n)
            w0, h0 = CITRIX[icon]
            s = ICON_SCALE.get(icon, DEFAULT_SCALE)
            w, h = w0 * s, h0 * s
            cx, cy = self.xy(*self.pos[nid])
            style = ("verticalLabelPosition=bottom;verticalAlign=top;aspect=fixed;html=1;strokeColor=none;"
                     f"align=center;outlineConnect=0;fontSize=10;shape=mxgraph.citrix.{icon};"
                     "labelBackgroundColor=#FFFFFFCC;")
            self.add(f"n-{nid}", self.node_label(n), style, cx - w / 2, cy - h / 2, w, h, "L-nodes")

    def draw_links(self) -> None:
        for link in self.links:
            a, b = ct.link_nodes(link)
            wan = "wan" in (self.nodes[a].get("zone"), self.nodes[b].get("zone"))
            ring = self.nodes[a]["role"] == "switch" and self.nodes[b]["role"] == "switch"
            radio = link["channel"] == "SpaceS"
            if wan:
                color, width = "#7EA6E0", 4
            elif ring:
                color, width = "#C77C7C", 3
            else:
                color, width = "#A7B0BA", 3
            if link["channel"] == "Eth100M":
                width = 2
            dash = ""
            if radio:  # 무선 링크: 주황 점선, 라벨에 대역과 최저 거리
                color, width, dash = "#E16F24", 3, "dashed=1;dashPattern=6 4;"
            style = (f"endArrow=none;html=1;strokeColor={color};strokeWidth={width};{dash}"
                     "exitX=0.5;exitY=0.5;exitPerimeter=0;entryX=0.5;entryY=0.5;entryPerimeter=0;"
                     "fontSize=8;fontColor=#8C959F;labelBackgroundColor=none;")
            if wan:
                label = f"{link['channel']} · {link['length_m'] / 1000:g} km"
            elif radio:
                label = "S밴드 무선 · 605–2,270 km"
            else:
                label = ""
            self.edge(f"l-{link['id']}", label, style, f"n-{a}", f"n-{b}", "L-links")

    def _arc(self, a: str, b: str, bend: float):
        """곡선 흐름의 제어점과 라벨 보정값.

        draw.io curved 선은 제어점 하나를 2차 곡선의 제어점으로 쓰므로 곡선의 가운데는 현의 중점과
        제어점의 중간에 온다. 라벨은 제어점에 놓이므로 그 차이의 절반만큼 되돌린다.
        """
        (x1, y1), (x2, y2) = self.xy(*self.pos[a]), self.xy(*self.pos[b])
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        dx, dy = x2 - x1, y2 - y1
        cx, cy = mx - dy * bend, my + dx * bend
        return [(cx, cy)], ((mx - cx) / 2, (my - cy) / 2)

    def draw_flows(self) -> None:
        zone = {n: self.nodes[n].get("zone") for n in self.nodes}
        site = {n: self.zones[zone[n]]["site"] if zone[n] else None for n in self.nodes}
        pairs: dict[tuple[str, str], list[dict]] = {}
        for f in self.flows:
            if f["expect"] != "allow" or zone[f["src"]] == zone[f["dst"]]:
                continue
            key = tuple(sorted((f["src"], f["dst"])))
            pairs.setdefault(key, []).append(f)
        for (a, b), fl in sorted(pairs.items()):
            fwd = [f["id"] for f in fl if f["src"] == a]
            back = [f["id"] for f in fl if f["src"] == b]
            cross_site = site[a] != site[b]
            if cross_site:
                color = "#1F6FEB"
            elif any(f.get("scope") == "ot-extension" for f in fl):
                color = "#8250DF"
            else:
                color = "#0F9D8A"
            label = " · ".join(fwd + back)
            style = (f"curved=1;html=1;dashed=1;dashPattern=8 5;strokeWidth=2.5;strokeColor={color};"
                     f"endArrow={'block' if fwd else 'none'};startArrow={'block' if back else 'none'};"
                     "endFill=1;startFill=1;exitX=0.5;exitY=0.5;exitPerimeter=0;entryX=0.5;entryY=0.5;"
                     f"entryPerimeter=0;fontSize=10;fontStyle=1;fontColor={color};labelBackgroundColor=#FFFFFF;")
            self.edge(f"f-{a}-{b}", label, style, f"n-{a}", f"n-{b}", "L-flows",
                      *self._arc(a, b, 0.18 if cross_site else 0.3))
        for f in self.flows:
            if f["expect"] != "deny":
                continue
            style = ("curved=1;html=1;dashed=1;dashPattern=3 3;strokeWidth=2;strokeColor=#CF222E;endArrow=cross;"
                     "endFill=0;exitX=0.5;exitY=0.5;exitPerimeter=0;entryX=0.5;entryY=0.5;entryPerimeter=0;"
                     "fontSize=10;fontColor=#CF222E;labelBackgroundColor=#FFFFFF;")
            self.edge(f"d-{f['id']}", f"{f['id']} ✕ {self.why.get(f['id']) or f.get('desc', '')}", style, f"n-{f['src']}", f"n-{f['dst']}",
                      "L-deny", *self._arc(f["src"], f["dst"], -0.12))

    def draw_context(self) -> None:
        for c in self.view.get("context", []):
            X, Y = self.to_xy(c["at"])
            cx, cy = self.xy(X, Y)
            w, h = c.get("size", [60, 60])
            style = (f"shape={c['shape']};html=1;verticalLabelPosition=bottom;verticalAlign=top;align=center;"
                     "aspect=fixed;fillColor=#E1E4E8;strokeColor=#8C959F;fontSize=10;fontColor=#57606A;"
                     "outlineConnect=0;")
            self.add(f"ctx-{c['id']}", c["label"], style, cx - w / 2, cy - h / 2, w, h, "L-context")
            if c.get("attach"):
                self.edge(f"ctx-l-{c['id']}", c.get("link_label", ""),
                          "endArrow=none;html=1;dashed=1;dashPattern=2 4;strokeColor=#8C959F;strokeWidth=2;"
                          "fontSize=9;fontColor=#8C959F;exitX=0.5;exitY=0.5;exitPerimeter=0;entryX=0.5;entryY=0.5;"
                          "entryPerimeter=0;", f"ctx-{c['id']}", f"n-{c['attach']}", "L-context")
        for sid, at in self.view.get("site_labels", {}).items():
            X, Y = self.to_xy(at)
            s = self.sites[sid]
            x, y = self.xy(X, Y)
            self.add(f"site-{sid}", f"<b>{self.view.get('site_roles', {}).get(sid, s['role'])}</b>",
                     "text;html=1;align=left;fontSize=16;fontColor=#24292F;whiteSpace=nowrap;", x, y, SITE_LABEL_W, 28,
                     "L-context")

    def draw_header(self) -> None:
        xs, ys = self._extent()
        x0, y0 = xs[0], ys[0] - 200
        meta = self.sot["topology"]["meta"]
        digest = ct.sot_digest(self.sot_dir)[:12]
        docker = sum(1 for n in self.nodes.values() if n.get("realization") == "docker")
        sim = sum(1 for n in self.nodes.values() if n.get("realization") == "simulated")
        sub = (f"SoT <b>{meta['name']}</b> ({meta['status']}) · 노드 {len(self.nodes)} · 링크 {len(self.links)} · "
               f"실제 Docker 단말 {docker} · INET 시뮬레이션 단말 {sim} · SoT sha256 {digest} · 생성 {date.today()}")
        self.add("title", f"<b>{self.view['title']}</b>", "text;html=1;align=left;fontSize=22;fontColor=#24292F;"
                 "whiteSpace=nowrap;", x0, y0, 900, 34, "L-context")
        self.add("subtitle", sub, "text;html=1;align=left;fontSize=11;fontColor=#57606A;whiteSpace=nowrap;",
                 x0, y0 + 34, 900, 20, "L-context")
        legend = [
            ("#1A7F37", "● = 실제 컨테이너. 업무 TCP 트래픽이 망 트윈을 경유한다"),
            ("#6E7781", "○ = INET 시뮬레이션 단말. 트래픽 모델을 정하기 전까지 구조 검증에만 쓴다"),
            ("#C05A00", "벽돌 = 방화벽(관로 장비). 구역 간 연결은 방화벽만 경유한다"),
            ("#1F6FEB", "파란 점선 = 기관 간 허용 업무 흐름. 화살표 = 연결을 시작하는 방향"),
            ("#0F9D8A", "청록 점선 = 기관 내부 구역 간 흐름 / 보라 점선 = OT 내부 흐름(확장 범위)"),
            ("#CF222E", "빨간 ✕ = 차단 흐름. '차단 확인' 레이어를 켜면 표시한다"),
        ]
        legend = self.view.get("legend_override", legend)
        for i, (color, text) in enumerate(legend):
            self.add(f"legend-{i}", f'<font color="{color}">{text}</font>',
                     "text;html=1;align=left;fontSize=11;whiteSpace=nowrap;", x0, y0 + 62 + i * 18, 900, 18,
                     "L-context")
        if self.view.get("note"):
            self.add("note", self.view["note"], "text;html=1;align=left;fontSize=11;fontColor=#9A6700;"
                     "whiteSpace=wrap;", x0, y0 + 62 + len(legend) * 18 + 6, 900, 34, "L-context")

    def _extent(self) -> tuple[tuple[float, float], tuple[float, float]]:
        """지금까지 만든 정점 셀(바닥판·장비·맥락)의 화면 범위."""
        xs, ys = [], []
        for c in self.cells:
            m = VERTEX_GEOMETRY.search(c)
            if m:
                x, y, w, h = map(float, m.groups())
                xs += [x, x + w]
                ys += [y, y + h]
        return (min(xs), max(xs)), (min(ys), max(ys))

    def build(self, index: int) -> str:
        self.draw_plates()
        self.draw_links()
        self.draw_nodes()
        self.draw_flows()
        self.draw_context()
        self.draw_header()
        layers = [("L-plates", "구역 바닥판(Purdue 수준)", True), ("L-links", "링크", True),
                  ("L-nodes", "장비", True), ("L-flows", "허용 업무 흐름", True),
                  ("L-deny", "차단 확인(N 흐름)", False), ("L-context", "제목·범례·모델 밖 맥락", True)]
        head = '<mxCell id="0"/>' + "".join(
            f'<mxCell id="{lid}" value="{esc(name)}" parent="0"{"" if vis else " visible=\"0\""}/>'
            for lid, name, vis in layers)
        body = head + "".join(self.cells)
        return (f'<diagram id="page-{index}" name="{esc(self.view["page_name"])}">'
                '<mxGraphModel dx="1600" dy="1000" grid="0" gridSize="10" guides="1" tooltips="1" connect="1" '
                'arrows="1" fold="1" page="0" pageScale="1" math="0" shadow="0">'
                f"<root>{body}</root></mxGraphModel></diagram>")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sot_dirs", type=Path, nargs="+")
    ap.add_argument("-o", "--out", type=Path, required=True)
    args = ap.parse_args()
    pages, ok = [], True
    for i, d in enumerate(args.sot_dirs):
        page = Page(d)
        pages.append(page.build(i))
        n_nodes = sum(1 for c in page.cells if c.startswith('<mxCell id="n-'))
        n_links = sum(1 for c in page.cells if c.startswith('<mxCell id="l-'))
        print(f"{d}: 장비 {n_nodes}/{len(page.nodes)}, 링크 {n_links}/{len(page.links)}")
        if (n_nodes, n_links) != (len(page.nodes), len(page.links)):
            ok = False
        for w in page.warnings:
            print(f"  ! {w}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text('<mxfile host="sot_to_drawio" type="device">' + "".join(pages) + "</mxfile>\n",
                        encoding="utf-8")
    print(args.out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

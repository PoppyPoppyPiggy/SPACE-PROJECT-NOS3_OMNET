#!/usr/bin/env python3
"""Generates an isometric draw.io network structure diagram from the SoT.

    python3 tools/gen/sot_to_drawio.py sot/ot_target sot/current_02 -o docs/diagrams/network.drawio

Makes one draw.io page per SoT directory. Devices, links, zones and flows are read from topology/ipam/policy,
and only the screen layout from view.yaml in the same directory (design 02 §10: view kept apart from work identifiers).
The diagram is a generated file. To change something, edit the SoT or view.yaml and generate again.

Coordinates: positions in view.yaml are isometric units (X, Y). X is to the right of the screen and Y downward;
1 X unit = grid[0] px, 1 Y unit = grid[1] px. Coordinates on the isometric axes are u = (X+Y)/2, v = (Y-X)/2,
used to compute the zone plates (u-v rectangle = parallelogram on screen).

Layers: zone plates / links / devices / allowed work flows / block checks (hidden by default) / context outside the model.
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

# draw.io Citrix library (isometric icons). Sizes keep the ratios of the draw.io sidebar defaults (Sidebar-Citrix.js).
CITRIX = {
    "router": (110, 73), "switch": (184, 83), "firewall": (150, 186), "web_server": (153, 180),
    "file_server": (142, 194), "database_server": (160, 180), "proxy_server": (153, 180),
    "laptop_1": (182, 154), "command_center": (151, 192), "1u_2u_server": (200, 78.2),
    "cloud": (190, 124), "tower_server": (130, 170),
}
ICON_SCALE = {"router": 0.55, "switch": 0.38, "firewall": 0.32, "laptop_1": 0.36, "1u_2u_server": 0.34,
              "cloud": 1.0}
DEFAULT_SCALE = 0.36

LEVEL_COLORS = {  # (fill, stroke) — plate per Purdue level
    5: ("#F5F5F5", "#9E9E9E"), 4: ("#DAE8FC", "#6C8EBF"), 3.5: ("#FFE6CC", "#D79B00"),
    3: ("#D5E8D4", "#82B366"), 2: ("#FFF2CC", "#D6B656"), 1: ("#F8CECC", "#B85450"), 0: ("#EEEEEE", "#999999"),
}
LEVEL_NAMES = {5: "WAN", 4: "Enterprise", 3.5: "DMZ", 3: "Operations", 2: "Supervisory", 1: "Basic control", 0: "Physical process"}
# The two tables above are looked up directly by level (float). 4.0 == 4 with the same hash, so integer keys match too.

PLATE_LABEL_W = 160   # plate label box width (px)
SITE_LABEL_W = 260    # site label box width (px)
VERTEX_GEOMETRY = re.compile(r'<mxGeometry x="([-0-9.]+)" y="([-0-9.]+)" width="([0-9.]+)" height="([0-9.]+)"')


def compress_stencil(xml: str) -> str:
    """Same method as draw.io Graph.compress: encodeURIComponent → raw deflate → base64."""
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
    # host: Docker user terminals are laptops, L2 supervision and control terminals are control consoles, L1 control devices are rack devices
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
        # The text of blocked flows comes from the source of screen wording (why in explain.yaml). Structures without it use desc from policy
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

    # ---------------------------------------------------------- layout

    def _positions(self) -> dict[str, tuple[float, float]]:
        """Returns node positions as (X, Y). If view.yaml has coords: uv, place and rows are read as (u, v)."""
        uv_mode = self.view.get("coords", "xy") == "uv"
        pos = {k: tuple(v) for k, v in self.view.get("place", {}).items()}
        neighbors: dict[str, list[str]] = {n: [] for n in self.nodes}
        for link in self.links:
            a, b = ct.link_nodes(link)
            neighbors[a].append(b)
            neighbors[b].append(a)
        for sw, spec in self.view.get("rows", {}).items():
            if sw not in pos:
                raise SystemExit(f"{self.sot_dir}: {sw} in rows has no position")
            eps = [n for n in neighbors[sw] if self.nodes[n]["role"] in ("host", "server")]
            x0, y0 = pos[sw]
            sx, sy = spec["start"]
            dx, dy = spec["step"]
            for k, ep in enumerate(eps):
                if ep in pos:
                    raise SystemExit(f"{self.sot_dir}: position of {ep} is in both place and rows")
                pos[ep] = (x0 + sx + k * dx, y0 + sy + k * dy)
        missing = sorted(set(self.nodes) - set(pos))
        extra = sorted(set(pos) - set(self.nodes))
        if missing or extra:
            raise SystemExit(f"{self.sot_dir}: view positions missing {missing}, unknown nodes {extra}")
        if uv_mode:
            pos = {k: self.XY(u, v) for k, (u, v) in pos.items()}
        return pos

    def to_xy(self, p) -> tuple[float, float]:
        """One coordinate of view.yaml (at, site_labels) as (X, Y)."""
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
        """u-v rectangle (u0, u1, v0, v1) of a zone plate: covers all zone nodes, widened by plate_margin.

        None if the zone has no nodes. The Qtenv canvas (sot_to_omnet.canvas_layout) uses this calculation too.
        """
        members = [n for n in self.nodes if self.nodes[n].get("zone") == zid]
        if not members:
            return None
        margin = self.view.get("plate_margin", 0.75)
        uvs = [self.uv(*self.pos[n]) for n in members]
        us, vs = [u for u, _ in uvs], [v for _, v in uvs]
        return min(us) - margin, max(us) + margin, min(vs) - margin, max(vs) + margin

    def plate_corners(self, rect: tuple[float, float, float, float]) -> list[tuple[float, float]]:
        """The four corners of a u-v rectangle in screen coordinates (px). A parallelogram on screen."""
        u0, u1, v0, v1 = rect
        return [self.xy(*self.XY(u, v)) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]

    # ---------------------------------------------------------- cells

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

    # ---------------------------------------------------------- drawing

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
            # Plate label: by default to the right of the right corner on screen (u1, v0). view.yaml plate_label can choose left (left corner)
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
                self.warnings.append(f"plates overlap: {za} ↔ {zb}")
        for n, (X, Y) in self.pos.items():
            u, v = self.uv(X, Y)
            for zid, (u0, u1, v0, v1) in rects.items():
                if self.nodes[n].get("zone") != zid and u0 < u < u1 and v0 < v < v1:
                    self.warnings.append(f"{n} lies on the plate of another zone {zid}")

    def node_label(self, n: dict) -> str:
        nid = n["id"]
        if n["role"] in ("switch", "router"):
            return f'<font style="font-size:9px">{nid}</font>'
        if n["role"] == "firewall":
            return f'<b><font color="#C05A00">{nid}</font></b>'
        if n.get("realization") == "docker":
            tag = '<font color="#1A7F37">● Docker</font>'
        else:
            tag = '<font color="#6E7781">○ INET simulation</font>'
        label = f"<b>{nid}</b><br>{self.addr.get(nid, '')}<br>{tag}"
        # Only the short name before brackets or middle dots of the function description is added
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
            if radio:  # radio link: orange dashed line, band and minimum range in the label
                color, width, dash = "#E16F24", 3, "dashed=1;dashPattern=6 4;"
            style = (f"endArrow=none;html=1;strokeColor={color};strokeWidth={width};{dash}"
                     "exitX=0.5;exitY=0.5;exitPerimeter=0;entryX=0.5;entryY=0.5;entryPerimeter=0;"
                     "fontSize=8;fontColor=#8C959F;labelBackgroundColor=none;")
            if wan:
                label = f"{link['channel']} · {link['length_m'] / 1000:g} km"
            elif radio:
                label = "S-band radio · 605–2,270 km"
            else:
                label = ""
            self.edge(f"l-{link['id']}", label, style, f"n-{a}", f"n-{b}", "L-links")

    def _arc(self, a: str, b: str, bend: float):
        """Control point and label offset of a curved flow.

        A draw.io curved line uses its one control point as the control point of a quadratic curve, so the middle of the curve lies halfway between
        the midpoint of the chord and the control point. The label sits on the control point, so it is moved back by half of that difference.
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
        sub = (f"SoT <b>{meta['name']}</b> ({meta['status']}) · nodes {len(self.nodes)} · links {len(self.links)} · "
               f"real Docker endpoints {docker} · INET simulated endpoints {sim} · SoT sha256 {digest} · generated {date.today()}")
        self.add("title", f"<b>{self.view['title']}</b>", "text;html=1;align=left;fontSize=22;fontColor=#24292F;"
                 "whiteSpace=nowrap;", x0, y0, 900, 34, "L-context")
        self.add("subtitle", sub, "text;html=1;align=left;fontSize=11;fontColor=#57606A;whiteSpace=nowrap;",
                 x0, y0 + 34, 900, 20, "L-context")
        legend = [
            ("#1A7F37", "● = real container. Business TCP traffic passes through the network model"),
            ("#6E7781", "○ = INET simulated endpoint. Used only for structure checks until a traffic model is set"),
            ("#C05A00", "Brick = firewall (conduit device). Connections between zones pass only through firewalls"),
            ("#1F6FEB", "Blue dashed line = allowed business flow between organisations. Arrow = direction that opens the connection"),
            ("#0F9D8A", "Teal dashed line = flow between zones inside an organisation / purple dashed line = flow inside OT (extended scope)"),
            ("#CF222E", "Red ✕ = denied flow. Shown when the 'Block check' layer is turned on"),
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
        """Screen extent of the vertex cells made so far (plates, devices, context)."""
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
        layers = [("L-plates", "Zone plates (Purdue levels)", True), ("L-links", "Links", True),
                  ("L-nodes", "Devices", True), ("L-flows", "Allowed business flows", True),
                  ("L-deny", "Block check (N flows)", False), ("L-context", "Title, legend and context outside the model", True)]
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
        print(f"{d}: devices {n_nodes}/{len(page.nodes)}, links {n_links}/{len(page.links)}")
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

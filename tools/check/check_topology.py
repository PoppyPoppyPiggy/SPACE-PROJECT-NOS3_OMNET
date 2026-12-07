#!/usr/bin/env python3
"""SoT structure checker.

Reads a SoT directory (topology.yaml, ipam.yaml, policy.yaml) and checks the structural invariants (G1–G12)
of docs/design/01 §3.2 and the OT&E profile rules (sot/rules/<profile>.yaml).

    python3 tools/check/check_topology.py sot/ot_target
    python3 tools/check/check_topology.py sot/current_02 --json out.json --check-host

Exit code: 1 if there is any error, otherwise 0. If there are schema or reference errors, the remaining checks are not run.

Policy model summary
- A node with the firewall role is a conduit device that belongs to no zone.
- For a path to cross a conduit device into another zone, the conduit of that device and zone pair needs a rule that matches the flow.
    Rules are written in the direction that opens the connection; replies are assumed to be allowed statefully.
- A link between nodes in different zones where neither is a conduit device is an 'uncontrolled boundary' (G8 error).
    Flow search treats this boundary as passable, as in reality.
- A transit=false zone can be passed only as the source or destination zone of a flow (DMZ termination principle).
- Policy path search (BFS) counts hops. The real static routes are chosen by the INET configurator with weights inverse to link bit rate,
    so for allowed flows it is checked separately (warning) that all shortest physical paths by that measure keep the policy.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import itertools
import json
import subprocess
import sys
from collections import Counter, defaultdict, deque
from dataclasses import asdict, dataclass, field
from pathlib import Path

import jsonschema
import networkx as nx
import yaml

REPO = Path(__file__).resolve().parents[2]
SCHEMA = REPO / "sot" / "schema" / "sot.schema.json"
RULES_DIR = REPO / "sot" / "rules"
SOT_PARTS = ("topology", "ipam", "policy")

RULE_TITLES = {
    "S0": "스키마",
    "G1": "허용·차단 흐름",
    "G2": "중복성과 단일 장애점",
    "G3": "링크 역할 쌍",
    "G4": "L2 루프와 STP",
    "G5": "주소·서브넷·게이트웨이",
    "G6": "상향 링크 과가입",
    "G7": "채널과 물리 길이",
    "G8": "구역 경계는 관로 장비만",
    "G9": "ID·참조",
    "G10": "역할↔NED 타입",
    "G11": "인접 수준과 금지 도달",
    "G12": "허용 주소 대역",
}


@dataclass
class Finding:
    rule: str
    severity: str  # error | warning | info
    message: str


@dataclass
class Report:
    sot: str
    findings: list[Finding] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    flows: list[dict] = field(default_factory=list)

    def add(self, rule: str, severity: str, message: str) -> None:
        self.findings.append(Finding(rule, severity, message))

    def _by_severity(self, severity: str, rule: str | None) -> list[Finding]:
        return [f for f in self.findings if f.severity == severity and (rule is None or f.rule == rule)]

    def errors(self, rule: str | None = None) -> list[Finding]:
        return self._by_severity("error", rule)

    def warnings(self, rule: str | None = None) -> list[Finding]:
        return self._by_severity("warning", rule)


# ---------------------------------------------------------------- loading

def load_sot(sot_dir: Path) -> dict:
    doc = {}
    for part in SOT_PARTS:
        path = sot_dir / f"{part}.yaml"
        with path.open(encoding="utf-8") as fh:
            doc[part] = yaml.safe_load(fh)
    return doc


def sot_digest(sot_dir: Path) -> str:
    """sha256 of the three SoT files (topology, ipam, policy) concatenated. Written in the header of generated files to show which SoT they came from."""
    data = "".join((sot_dir / f"{part}.yaml").read_text(encoding="utf-8") for part in SOT_PARTS)
    return hashlib.sha256(data.encode()).hexdigest()


def load_rules(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def as_list(sel) -> list:
    """Always a list for SoT items that may be a single value or a list (src, dst, port of rules)."""
    return sel if isinstance(sel, list) else [sel]


def link_nodes(link: dict) -> tuple[str, str]:
    """Node IDs at both ends of a link. A link end has the form 'node.interface'."""
    return link["a"].split(".")[0], link["b"].split(".")[0]


# ---------------------------------------------------------------- model

class Model:
    def __init__(self, sot: dict, rules: dict):
        topo, self.ipam, self.policy = sot["topology"], sot["ipam"], sot["policy"]
        self.rules = rules
        self.sites = {s["id"]: s for s in topo["sites"]}
        self.zones = {z["id"]: z for z in topo["zones"]}
        self.nodes = {n["id"]: n for n in topo["nodes"]}
        self.links = topo["links"]
        self.conduits = self.policy["conduits"]
        self.flows = self.policy["flows"]
        roles = rules["roles"]
        self.endpoint_roles = set(roles["endpoint"])
        self.infra_roles = set(roles["infrastructure"])
        self.conduit_roles = set(roles["conduit_device"])
        self.level_order = [float(x) for x in rules["level_order"]]

        self.graph = nx.MultiGraph()
        self.graph.add_nodes_from(self.nodes)
        for link in self.links:
            a, b = link_nodes(link)
            self.graph.add_edge(a, b, key=link["id"], a=link["a"], b=link["b"])

        self.conduits_by_device: dict[str, list[dict]] = defaultdict(list)
        for c in self.conduits:
            self.conduits_by_device[c["device"]].append(c)

    def role(self, n: str) -> str:
        return self.nodes[n]["role"]

    def is_endpoint(self, n: str) -> bool:
        return self.role(n) in self.endpoint_roles

    def is_conduit(self, n: str) -> bool:
        return self.role(n) in self.conduit_roles

    def is_infra(self, n: str) -> bool:
        return self.role(n) in self.infra_roles

    def zone_of(self, n: str) -> str | None:
        return self.nodes[n].get("zone")

    def level(self, zone: str) -> float:
        return float(self.zones[zone]["level"])

    def level_distance(self, za: str, zb: str) -> int:
        return abs(self.level_order.index(self.level(za)) - self.level_order.index(self.level(zb)))

    # -- policy

    def _selector_matches(self, sel, node: str) -> bool:
        if sel == "*":
            return True
        items = as_list(sel)
        return node in items or self.zone_of(node) in items

    @staticmethod
    def _port_matches(sel, port: int) -> bool:
        return sel == "*" or port in as_list(sel)

    def permits(self, device: str, zin: str, zout: str, flow: dict) -> dict | None:
        for c in self.conduits_by_device.get(device, []):
            if set(c["zones"]) != {zin, zout}:
                continue
            for r in c["rules"]:
                if r["in"] != zin or r["out"] != zout:
                    continue
                if r["proto"] != "*" and r["proto"] != flow["proto"]:
                    continue
                if not self._port_matches(r["port"], flow["port"]):
                    continue
                if self._selector_matches(r["src"], flow["src"]) and self._selector_matches(r["dst"], flow["dst"]):
                    return c
        return None

    def step(self, flow: dict, zs: str, zd: str, u: str, zin: str, v: str):
        """One hop. (None, reason) if it cannot be taken, otherwise ((v, zone), boundary info)."""
        if self.is_endpoint(v) and v != flow["dst"]:
            return None, f"단말 {v}은(는) 중계할 수 없음"
        if self.is_conduit(v):
            if self.is_conduit(u):
                return None, f"관로 장비 {u}–{v} 직결은 구역이 없음"
            return (v, zin), None
        zv = self.zone_of(v)
        if zv not in (zs, zd) and not self.zones[zv]["transit"]:
            return None, f"구역 {zv}은(는) transit=false라 지나갈 수 없음"
        if self.is_conduit(u):
            if zv == zin:
                return (v, zv), None
            conduit = self.permits(u, zin, zv, flow)
            if conduit is None:
                return None, f"{u}에서 {zin}→{zv} 허용 규칙 없음"
            return (v, zv), ("conduit", conduit["id"])
        if zv != zin:
            return (v, zv), ("uncontrolled", f"{u}→{v} ({zin}→{zv})")
        return (v, zv), None

    def search(self, flow: dict):
        """Shortest path that keeps the policy (BFS). None if there is none."""
        src, dst = flow["src"], flow["dst"]
        zs, zd = self.zone_of(src), self.zone_of(dst)
        start = (src, zs)
        parent = {start: None}
        crossing = {start: None}
        queue = deque([start])
        while queue:
            state = queue.popleft()
            u, zin = state
            if u == dst:
                path, marks, s = [], [], state
                while s is not None:
                    path.append(s[0])
                    if crossing[s]:
                        marks.append(crossing[s])
                    s = parent[s]
                return list(reversed(path)), list(reversed(marks))
            for v in sorted(set(self.graph.neighbors(u))):
                nxt, info = self.step(flow, zs, zd, u, zin, v)
                if nxt is None or nxt in parent:
                    continue
                parent[nxt] = state
                crossing[nxt] = info
                queue.append(nxt)
        return None

    def evaluate_path(self, path: list[str], flow: dict):
        zs, zd = self.zone_of(flow["src"]), self.zone_of(flow["dst"])
        zin = zs
        for u, v in zip(path, path[1:]):
            nxt, info = self.step(flow, zs, zd, u, zin, v)
            if nxt is None:
                return False, info
            zin = nxt[1]
        return True, None


# ---------------------------------------------------------------- checks

def check_schema(sot: dict, rep: Report) -> bool:
    with SCHEMA.open(encoding="utf-8") as fh:
        schema = json.load(fh)
    validator = jsonschema.Draft202012Validator(schema)
    errors = sorted(validator.iter_errors(sot), key=lambda e: list(e.path))
    for e in errors:
        loc = "/".join(str(p) for p in e.path)
        rep.add("S0", "error", f"{loc}: {e.message}")
    return not errors


def check_ids_and_refs(m: Model, sot: dict, rep: Report) -> bool:
    ok = True

    def bad(msg: str) -> None:
        nonlocal ok
        rep.add("G9", "error", msg)
        ok = False

    def dup(kind: str, ids: list[str]) -> None:
        for i, n in Counter(ids).items():
            if n > 1:
                bad(f"{kind} ID 중복: {i}")

    topo = sot["topology"]
    dup("site", [s["id"] for s in topo["sites"]])
    dup("zone", [z["id"] for z in topo["zones"]])
    dup("node", [n["id"] for n in topo["nodes"]])
    dup("link", [l["id"] for l in topo["links"]])
    dup("subnet", [s["id"] for s in m.ipam["subnets"]])
    dup("conduit", [c["id"] for c in m.conduits])
    dup("flow", [f["id"] for f in m.flows])

    for z in m.zones.values():
        if z["site"] is not None and z["site"] not in m.sites:
            bad(f"zone {z['id']}: 없는 site {z['site']}")
    for n in m.nodes.values():
        if n["role"] in m.conduit_roles:
            if "zone" in n:
                bad(f"관로 장비 {n['id']}에 zone이 있음(관로 장비는 구역 밖에 둔다)")
        elif n.get("zone") not in m.zones:
            bad(f"node {n['id']}: zone 없음 또는 없는 zone {n.get('zone')}")
        if n.get("realization") == "docker" and n["role"] not in m.endpoint_roles:
            bad(f"node {n['id']}: docker 실현은 단말 역할만 가능")
    used_ifs = Counter()
    for link in m.links:
        for end in (link["a"], link["b"]):
            node = end.split(".")[0]
            if node not in m.nodes:
                bad(f"link {link['id']}: 없는 node {node}")
            used_ifs[end] += 1
        a, b = link_nodes(link)
        if a == b:
            bad(f"link {link['id']}: 자기 자신 연결")
    for end, n in used_ifs.items():
        if n > 1:
            bad(f"인터페이스 {end}가 링크 {n}개에 쓰임")
    for c in m.conduits:
        if c["device"] not in m.nodes:
            bad(f"conduit {c['id']}: 없는 device {c['device']}")
        elif not m.is_conduit(c["device"]):
            bad(f"conduit {c['id']}: device {c['device']}가 관로 장비 역할이 아님")
        for z in c["zones"]:
            if z not in m.zones:
                bad(f"conduit {c['id']}: 없는 zone {z}")
        if len(set(c["zones"])) != 2:
            bad(f"conduit {c['id']}: 서로 다른 구역 2개를 이어야 함")
        for i, r in enumerate(c["rules"]):
            if {r["in"], r["out"]} != set(c["zones"]) or r["in"] == r["out"]:
                bad(f"conduit {c['id']} rule {i}: in/out이 관로의 두 구역이 아님")
            for key in ("src", "dst"):
                items = [] if r[key] == "*" else as_list(r[key])
                for item in items:
                    if item not in m.zones and item not in m.nodes:
                        bad(f"conduit {c['id']} rule {i}: {key} {item}은(는) 없는 zone/node")
    for f in m.flows:
        for key in ("src", "dst"):
            if f[key] not in m.nodes:
                bad(f"flow {f['id']}: 없는 {key} {f[key]}")
            elif not m.is_endpoint(f[key]):
                bad(f"flow {f['id']}: {key} {f[key]}이(가) 단말이 아님")
    for e in m.ipam["endpoints"]:
        if e["node"] not in m.nodes:
            bad(f"ipam endpoint: 없는 node {e['node']}")
    return ok


def check_types(m: Model, rep: Report) -> None:
    allowed = m.rules["role_types"]
    for n in m.nodes.values():
        t = n.get("type")
        if t is not None and t not in allowed.get(n["role"], []):
            rep.add("G10", "error", f"{n['id']}: 역할 {n['role']}에 타입 {t} 불가(허용 {allowed.get(n['role'])})")
        if t == "RealEndpoint" and n.get("realization") != "docker":
            rep.add("G10", "error", f"{n['id']}: RealEndpoint는 realization=docker여야 함")


def check_link_pairs(m: Model, rep: Report) -> None:
    allowed = {frozenset(p) for p in m.rules["allowed_link_pairs"]}
    for link in m.links:
        a, b = link_nodes(link)
        pair = frozenset((m.role(a), m.role(b)))
        if pair not in allowed:
            rep.add("G3", "error", f"{link['id']}: {a}({m.role(a)})–{b}({m.role(b)}) 연결은 허용 쌍이 아님")


def check_channels(m: Model, rep: Report) -> None:
    for link in m.links:
        if link["channel"] not in m.rules["channels"]:
            rep.add("G7", "error", f"{link['id']}: 채널 {link['channel']}은(는) 허용 목록에 없음")
    counts = Counter(l["length_source"] for l in m.links)
    rep.add("G7", "info", "길이 출처: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


def check_l2_loops(m: Model, rep: Report) -> None:
    switches = [n for n in m.nodes if m.role(n) == "switch"]
    sub = m.graph.subgraph(switches)
    for comp in nx.connected_components(sub):
        csub = sub.subgraph(comp)
        if csub.number_of_edges() >= csub.number_of_nodes():
            missing = sorted(n for n in comp if m.nodes[n].get("stp", "none") == "none")
            if missing:
                rep.add("G4", "error", f"스위치 루프 {sorted(comp)}에서 STP/RSTP 없음: {missing}")
            else:
                rep.add("G4", "info", f"스위치 루프 {sorted(comp)}: STP/RSTP 설정됨")


def check_zone_boundaries(m: Model, rep: Report) -> None:
    for link in m.links:
        a, b = link_nodes(link)
        if m.is_conduit(a) or m.is_conduit(b):
            continue
        za, zb = m.zone_of(a), m.zone_of(b)
        if za != zb:
            rep.add("G8", "error", f"{link['id']}: {a}({za})–{b}({zb}) 구역 경계에 관로 장비가 없음")
    for n in m.nodes:
        if not m.is_conduit(n):
            continue
        touched = {m.zone_of(v) for v in m.graph.neighbors(n) if not m.is_conduit(v)}
        declared = {z for c in m.conduits_by_device.get(n, []) for z in c["zones"]}
        if not m.conduits_by_device.get(n):
            rep.add("G8", "error", f"관로 장비 {n}에 정의된 관로가 없음")
        for z in sorted(touched - declared):
            rep.add("G8", "error", f"{n}이(가) 구역 {z}에 물리 연결되었지만 그 구역을 잇는 관로가 없음")
        for z in sorted(declared - touched):
            rep.add("G8", "error", f"{n}의 관로가 구역 {z}을(를) 잇는다고 했지만 물리 연결이 없음")


def check_adjacency_and_reach(m: Model, rep: Report) -> None:
    max_d = m.rules["adjacent_max_distance"]
    for c in m.conduits:
        za, zb = c["zones"]
        d = m.level_distance(za, zb)
        if d > max_d:
            rep.add("G11", "error",
                    f"conduit {c['id']}: {za}(L{m.level(za):g})↔{zb}(L{m.level(zb):g}) 수준 거리 {d} > {max_d}")

    rf = m.rules["reach_forbidden"]
    hi = [n for n in m.nodes if m.is_endpoint(n) and m.level(m.zone_of(n)) >= rf["high_min_level"]]
    lo = [n for n in m.nodes if m.is_endpoint(n) and m.level(m.zone_of(n)) <= rf["low_max_level"]]
    # Test each service that appears in rules and flows. Port "*" rules are represented by port 0
    # (0 matches only "*" rules). An uncontrolled boundary passes regardless of service, so one is always included.
    services = {("tcp", 0)}
    for c in m.conduits:
        for r in c["rules"]:
            protos = ["tcp", "udp"] if r["proto"] == "*" else [r["proto"]]
            ports = [0] if r["port"] == "*" else as_list(r["port"])
            services |= {(pr, po) for pr in protos for po in ports}
    services |= {(f["proto"], f["port"]) for f in m.flows}
    reached = []
    for s in hi:
        for d in lo:
            for a, b in ((s, d), (d, s)):
                for proto, port in sorted(services):
                    probe = {"src": a, "dst": b, "proto": proto, "port": port}
                    if m.search(probe):
                        reached.append((a, b, proto, port))
                        break
    for a, b, proto, port in reached:
        rep.add("G11", "error",
                f"금지 도달: {a}(L{m.level(m.zone_of(a)):g}) → {b}(L{m.level(m.zone_of(b)):g}) {proto}/{port}")
    rep.add("G11", "info", f"금지 도달 검사: 상위 단말 {len(hi)} × 하위 단말 {len(lo)} × 양방향, 서비스 {len(services)}종")


CHANNEL_BPS = {"SpaceS": 1e6, "Eth10M": 1e7, "Eth100M": 1e8, "Eth1G": 1e9, "Eth10G": 1e10, "Eth40G": 4e10, "Eth100G": 1e11}


def routing_graph(m: Model) -> nx.Graph:
    """Path graph built the same way as the INET Ipv4NetworkConfigurator.

    The configurator sets link weights inversely proportional to bit rate and vertex weights of routers and L2 devices to 0
    (inet-4.5.4 src/inet/networklayer/configurator/ipv4/Ipv4NetworkConfigurator.ned lines 60–100).
    Parallel links count as the single fastest link.
    """
    g = nx.Graph()
    for link in m.links:
        a, b = link_nodes(link)
        # Unknown channels are reported as errors by G7. Here they are taken as 1 Gb/s and the check continues.
        w = 1e9 / CHANNEL_BPS.get(link["channel"], 1e9)
        if not g.has_edge(a, b) or g[a][b]["w"] > w:
            g.add_edge(a, b, w=w)
    return g


def check_flows(m: Model, rep: Report) -> None:
    rgraph = routing_graph(m)
    for f in m.flows:
        result = m.search(f)
        entry = {"id": f["id"], "expect": f["expect"], "src": f["src"], "dst": f["dst"],
                 "service": f"{f['proto']}/{f['port']}"}
        if f["expect"] == "allow":
            if result is None:
                entry["result"] = "FAIL"
                rep.add("G1", "error", f"{f['id']}: 허용 흐름 {f['src']}→{f['dst']} {f['proto']}/{f['port']} 경로 없음")
            else:
                path, marks = result
                entry.update(result="PASS", path=path, crossings=marks)
                for kind, what in marks:
                    if kind == "uncontrolled":
                        rep.add("G1", "warning", f"{f['id']}: 통제되지 않은 경계를 지남 {what}")
                # Do all shortest physical paths that static routing can choose keep the policy
                violations = []
                for p in nx.all_shortest_paths(rgraph, f["src"], f["dst"], weight="w"):
                    ok, why = m.evaluate_path(p, f)
                    if not ok:
                        violations.append((p, why))
                if violations:
                    p, why = violations[0]
                    rep.add("G1", "warning",
                            f"{f['id']}: 최단 물리 경로 {len(violations)}개가 정책 위반({why}), 예: {' → '.join(p)}")
        else:
            if result is None:
                entry["result"] = "PASS"
            else:
                path, marks = result
                entry.update(result="FAIL", path=path, crossings=marks)
                rep.add("G1", "error", f"{f['id']}: 차단해야 할 흐름이 도달함: {' → '.join(path)}")
        rep.flows.append(entry)


def check_redundancy(m: Model, rep: Report) -> None:
    red = m.rules["redundancy"]
    internal_levels = [float(x) for x in red["zone_internal_levels"]]
    dual_homing_levels = [float(x) for x in red["dual_homing_levels"]]
    infra_all = [n for n in m.nodes if m.is_infra(n) or m.is_conduit(n)]
    simple_all = nx.Graph(m.graph.subgraph(infra_all))

    for zid in m.zones:
        if m.level(zid) not in internal_levels:
            continue
        members = [n for n in infra_all if m.zone_of(n) == zid and m.is_infra(n)]
        sub = m.graph.subgraph(members)
        if len(members) < 2:
            rep.add("G2", "error", f"구역 {zid}: 중복성 요구 수준인데 기반장비가 {len(members)}대")
            continue
        if not nx.is_connected(sub):
            rep.add("G2", "error", f"구역 {zid}: 기반장비가 구역 안에서 연결되지 않음")
            continue
        simple = nx.Graph(sub)
        for u, v in nx.bridges(simple):
            if sub.number_of_edges(u, v) == 1:   # parallel links mean it is not a cut link
                rep.add("G2", "error", f"구역 {zid}: 단절 링크 {u}–{v}")
        for ap in sorted(nx.articulation_points(simple)):
            rep.add("G2", "error", f"구역 {zid}: 단절점 {ap}")

    for zid in m.zones:
        if m.level(zid) not in dual_homing_levels:
            continue
        members = {n for n in infra_all if m.zone_of(n) == zid and m.is_infra(n)}
        attach: dict[str, set] = defaultdict(set)
        for n in members:
            for v in m.graph.neighbors(n):
                if v not in members and not m.is_endpoint(v):
                    attach[v].add(n)
        for ext, peers in sorted(attach.items()):
            if len(peers) < 2:
                rep.add("G2", "error", f"구역 {zid}: {ext}이(가) 기반장비 {sorted(peers)} 하나에만 연결(이중 접속 필요)")

    aps = set(nx.articulation_points(simple_all))
    for n in sorted(aps):
        reason = m.nodes[n].get("spof_accepted")
        if reason:
            rep.add("G2", "info", f"단일 장애점 수용: {n} — {reason}")
        elif red["spof_requires_acceptance"]:
            rep.add("G2", "error", f"단일 장애점 {n}에 spof_accepted 사유가 없음")
    for n, node in m.nodes.items():
        if node.get("spof_accepted") and n not in aps:
            rep.add("G2", "warning", f"{n}: spof_accepted가 있지만 단일 장애점이 아님(사유 갱신 필요)")


def l2_segments(m: Model) -> list[dict]:
    h = nx.Graph()
    for link in m.links:
        ends = []
        for end in (link["a"], link["b"]):
            node = end.split(".")[0]
            ends.append(("sw", node) if m.role(node) == "switch" else ("if", end))
        h.add_edge(*ends)
    segs = []
    for comp in nx.connected_components(h):
        segs.append({"ifaces": sorted(x[1] for x in comp if x[0] == "if"),
                     "switches": sorted(x[1] for x in comp if x[0] == "sw")})
    return sorted(segs, key=lambda s: (s["ifaces"], s["switches"]))


def check_addressing(m: Model, rep: Report, host_prefixes: list | None) -> None:
    subnets = {s["id"]: ipaddress.ip_network(s["prefix"], strict=True) for s in m.ipam["subnets"]}
    for (ia, na), (ib, nb) in itertools.combinations(subnets.items(), 2):
        if na.overlaps(nb):
            rep.add("G5", "error", f"서브넷 겹침: {ia} {na} ↔ {ib} {nb}")

    addr = {item["if"]: ipaddress.ip_interface(item["addr"]) for item in m.ipam["interfaces"]}
    link_ifs = {end for l in m.links for end in (l["a"], l["b"])}
    for i in sorted(set(addr) - link_ifs):
        rep.add("G5", "error", f"{i}: 링크에 없는 인터페이스에 주소가 있음")
    for ip, n in Counter(str(a.ip) for a in addr.values()).items():
        if n > 1:
            rep.add("G5", "error", f"주소 중복: {ip} ({n}회)")

    segs = l2_segments(m)
    subnet_use: dict[str, list[int]] = defaultdict(list)
    l3_count = 0
    for idx, seg in enumerate(segs):
        nets = set()
        owners = Counter(i.split(".")[0] for i in seg["ifaces"])
        for node, n in owners.items():
            if n > 1:
                rep.add("G5", "error", f"{node}의 인터페이스 {n}개가 같은 L2 세그먼트에 있음")
        for i in seg["ifaces"]:
            l3_count += 1
            if i not in addr:
                rep.add("G5", "error", f"{i}: L3 인터페이스에 주소가 없음")
                continue
            a = addr[i]
            nets.add(a.network)
            if a.network.prefixlen < 31 and a.ip in (a.network.network_address, a.network.broadcast_address):
                rep.add("G5", "error", f"{i}: {a.ip}는 네트워크/브로드캐스트 주소")
        label = ",".join(seg["switches"]) or "p2p:" + "|".join(seg["ifaces"])
        if len(nets) > 1:
            rep.add("G5", "error", f"세그먼트 {label}에 서브넷이 섞임: {sorted(map(str, nets))}")
        for net in nets:
            sid = next((k for k, v in subnets.items() if v == net), None)
            if sid is None:
                rep.add("G5", "error", f"세그먼트 {label}의 {net}이(가) ipam subnets에 없음")
            else:
                subnet_use[sid].append(idx)
    for sid, idxs in subnet_use.items():
        if len(set(idxs)) > 1:
            rep.add("G5", "error", f"서브넷 {sid}가 L2 세그먼트 {len(set(idxs))}곳에 쓰임")
    for sid in sorted(set(subnets) - set(subnet_use)):
        rep.add("G5", "warning", f"서브넷 {sid}은(는) 선언만 되고 쓰이지 않음")

    check_endpoint_gateways(m, rep, addr, segs)
    check_allowed_ranges(m, rep, subnets, host_prefixes)

    roles = Counter(m.role(n) for n in m.nodes)
    rep.stats.update({
        "nodes": len(m.nodes),
        "nodes_by_role": dict(sorted(roles.items())),
        "docker_endpoints": sum(1 for n in m.nodes.values() if n.get("realization") == "docker"),
        "links": len(m.links),
        "ports": 2 * len(m.links),
        "l3_interfaces": l3_count,
        "l2_segments": len(segs),
        "subnets_used": len(subnet_use),
        "zones": len(m.zones),
        "conduits": len(m.conduits),
        "conduit_rules": sum(len(c["rules"]) for c in m.conduits),
        "flows": len(m.flows),
    })


def check_endpoint_gateways(m: Model, rep: Report, addr: dict, segs: list[dict]) -> None:
    """G5: checks that the gateway and static route next hops of a terminal are router or firewall addresses in the same L2 segment."""
    seg_of_if = {i: s for s in segs for i in s["ifaces"]}
    gw_cfg = {e["node"]: e for e in m.ipam["endpoints"]}
    for n in sorted(x for x in m.nodes if m.is_endpoint(x)):
        ifs = [i for i in seg_of_if if i.split(".")[0] == n]
        if n not in gw_cfg:
            rep.add("G5", "error", f"{n}: ipam endpoints에 게이트웨이가 없음")
            continue
        if len(ifs) != 1:
            rep.add("G5", "error", f"{n}: 단말 인터페이스가 {len(ifs)}개(1개 기대)")
            continue
        seg = seg_of_if[ifs[0]]
        router_ips = {str(addr[i].ip) for i in seg["ifaces"]
                      if i in addr and not m.is_endpoint(i.split(".")[0])}
        hops = [("gateway", gw_cfg[n]["gateway"])] + [(r["prefix"], r["via"]) for r in gw_cfg[n].get("routes", [])]
        for what, via in hops:
            if via not in router_ips:
                rep.add("G5", "error", f"{n}: {what} 다음 홉 {via}이(가) 같은 세그먼트의 라우터/방화벽 주소가 아님")


def check_allowed_ranges(m: Model, rep: Report, subnets: dict, host_prefixes: list | None) -> None:
    """G12: checks that subnets are inside the allowed ranges and do not overlap the avoided ranges and (if given) the ranges of this host."""
    allowed = [ipaddress.ip_network(p) for p in m.rules["addressing"]["allowed_prefixes"]]
    avoid = [ipaddress.ip_network(p) for p in m.rules["addressing"]["avoid_prefixes"]]
    for sid, net in subnets.items():
        if not any(net.subnet_of(a) for a in allowed):
            rep.add("G12", "error", f"서브넷 {sid} {net}이(가) 허용 대역 밖")
        for av in avoid:
            if net.overlaps(av):
                rep.add("G12", "error", f"서브넷 {sid} {net}이(가) 회피 대역 {av}와 겹침")
        for hp, dev in host_prefixes or []:
            if net.overlaps(hp):
                rep.add("G12", "error", f"서브넷 {sid} {net}이(가) 호스트 {dev}의 {hp}와 겹침")
    if host_prefixes is not None:
        rep.add("G12", "info", f"호스트 대역 {len(host_prefixes)}개와 충돌 검사함")


def read_host_prefixes() -> list:
    out = subprocess.run(["ip", "-j", "-4", "addr"], capture_output=True, text=True, check=True).stdout
    prefixes = []
    for dev in json.loads(out):
        for a in dev.get("addr_info", []):
            prefixes.append((ipaddress.ip_network(f"{a['local']}/{a['prefixlen']}", strict=False), dev["ifname"]))
    return prefixes


# ---------------------------------------------------------------- driver

def run(sot_dir: Path, rules_path: Path | None = None, check_host: bool = False) -> Report:
    sot = load_sot(sot_dir)
    rep = Report(sot=str(sot_dir))
    if not check_schema(sot, rep):
        return rep
    if rules_path is None:
        rules_path = RULES_DIR / f"{sot['topology']['meta']['profile']}.yaml"
    rules = load_rules(rules_path)
    rep.stats["rules"] = str(rules_path)
    m = Model(sot, rules)
    if not check_ids_and_refs(m, sot, rep):
        return rep
    check_types(m, rep)
    check_link_pairs(m, rep)
    check_channels(m, rep)
    check_l2_loops(m, rep)
    check_zone_boundaries(m, rep)
    check_addressing(m, rep, read_host_prefixes() if check_host else None)
    check_redundancy(m, rep)
    check_adjacency_and_reach(m, rep)
    check_flows(m, rep)
    rep.add("G6", "info", "평가하지 않음: 트래픽 행렬과 계층별 과가입 기준이 아직 없음")
    return rep


SEVERITY_MARK = {"error": "  ✗", "warning": "  !", "info": "  ·"}


def print_report(rep: Report) -> None:
    print(f"SoT: {rep.sot}")
    s = rep.stats
    if "nodes" in s:
        print(f"노드 {s['nodes']} {s['nodes_by_role']} (docker {s['docker_endpoints']}) · 링크 {s['links']} · "
              f"포트 {s['ports']} · L3 인터페이스 {s['l3_interfaces']} · L2 세그먼트 {s['l2_segments']} · "
              f"서브넷 {s['subnets_used']} · 구역 {s['zones']} · 관로 {s['conduits']}(규칙 {s['conduit_rules']}) · "
              f"흐름 {s['flows']}")
    print()
    by_rule = defaultdict(list)
    for f in rep.findings:
        by_rule[f.rule].append(f)
    for rule in RULE_TITLES:
        items = by_rule.get(rule, [])
        if rule == "S0" and not items:
            continue
        errs = sum(1 for f in items if f.severity == "error")
        warns = sum(1 for f in items if f.severity == "warning")
        if errs:
            status = "FAIL"
        elif "nodes" not in s and rule != "S0":
            status = "SKIPPED"
        elif rule == "G6":
            status = "NOT-EVALUATED"
        elif warns:
            status = "WARN"
        else:
            status = "PASS"
        counts = f"  (오류 {errs}, 경고 {warns})" if errs or warns else ""
        print(f"[{status:>13}] {rule:<3} {RULE_TITLES[rule]}{counts}")
        for f in items:
            print(f"{SEVERITY_MARK[f.severity]} {f.message}")
    if rep.flows:
        print("\n흐름")
        for e in rep.flows:
            route = " → ".join(e["path"]) if e.get("path") else "(경로 없음)"
            print(f"  {e['result']:<4} {e['id']:<5} {e['expect']:<5} {e['src']}→{e['dst']} {e['service']}: {route}")
    print(f"\n오류 {len(rep.errors())} · 경고 {len(rep.warnings())}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sot_dir", type=Path)
    ap.add_argument("--rules", type=Path, help="규칙 파일(기본: sot/rules/<meta.profile>.yaml)")
    ap.add_argument("--json", type=Path, help="결과를 JSON으로도 저장")
    ap.add_argument("--check-host", action="store_true", help="이 호스트의 IPv4 대역과 충돌 검사")
    args = ap.parse_args(argv)
    rep = run(args.sot_dir, args.rules, args.check_host)
    print_report(rep)
    if args.json:
        args.json.write_text(json.dumps({
            "sot": rep.sot, "stats": rep.stats, "flows": rep.flows,
            "findings": [asdict(f) for f in rep.findings],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if rep.errors() else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""SOS web console.

    python3 console/server.py --live live_ot     # prints an address http://localhost:8080/?token=… when started

console.yaml in the run folder (--live) sets the observation points (pcap), the source (SoT) and the firewall drop logs.

What the one screen does
- topology (same layout as the SoT) and live link activity (HTTP blue, PostgreSQL green, OT and space purple)
- packet list with per-layer details and hex (live parsing of INET router and firewall pcaps, flow IDs shown)
- firewall drop events (DtFirewall *-drops.csv live, mixed into the packet list as red rows)
- running business flows (one, all, continuous) and results. A blocked flow (expect: deny) passes when it is blocked
- browser shell per node (real shell inside the container, xterm.js)
- Wireshark: pcap download per run, live stream (pipe), Decode-As settings

Security: listens on 127.0.0.1 only, and API and shell access need a token created fresh on each start. Websockets also check Origin.
This keeps other web pages in the browser from opening a shell through localhost.
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import fcntl
import functools
import importlib.util
import json
import math
import os
import pty
import secrets
import shlex
import struct
import subprocess
import sys
import termios
import time
import traceback
from pathlib import Path

import networkx as nx
import yaml
from aiohttp import WSMsgType, web

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO))   # ivv package (judgment tests)
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tools" / "gen"))
import conns  # noqa: E402
import result  # noqa: E402  builds the five result fields on top of the conns evidence
import dissect  # noqa: E402
import nos3_link  # noqa: E402
import netcmds  # noqa: E402
import satstatus  # noqa: E402
import dbview  # noqa: E402
import sot_to_omnet  # noqa: E402  uses the same layout as the Qtenv screen (canvas_layout)
import space  # noqa: E402
import seats  # noqa: E402  shell seat cards
import ivv_view  # noqa: E402  Scenario tab screen data
import wiki  # noqa: E402  Wiki tab pages
import attackflow  # noqa: E402  Attack Flow of the Scenario tab (builder files)
import acceptance  # noqa: E402  acceptance check (hash comparison)
import results_import  # noqa: E402  reads the results workbook uploaded by the user into mission impact measurements and requirement checks
from ivv import bundle, chain, equip, ledger, testdef  # noqa: E402
from ivv.run import sim_time_limit  # noqa: E402  the simulation time limit is read the same way as the runner

SITES: dict[str, str] = {}       # observation point key → pcap file name (filled from console.yaml)
SITE_LABEL: dict[str, str] = {}  # observation point key → screen name
WIKI = REPO / "docs" / "wiki"                              # Markdown pages shown in the Wiki tab
FLOWS = WIKI / "attack-flow"                               # Attack Flow Builder files (.afb) and side files drawn in the Scenario tab
IVV_RUNNER = REPO / "ivv" / "run.py"                       # judgment test runner (if absent, /api/ivv/run returns 503)
LIVE_COMMAND_LOG = 500   # number of commands the live NOS3 counter keeps. The Scenario tab links all commands of one pass (screen default is 30)
ivv_json = functools.partial(web.json_response, dumps=functools.partial(json.dumps, ensure_ascii=False))   # output Korean text as is
IVV_VIEWS = ("developer", "operator", "analyst")           # views accepted by /api/ivv
SIM_UIS = ("Cmdenv", "Qtenv")   # run screens accepted by /api/sim/start
SIM_START_WAIT_S = 3.0   # if the start script exits abnormally within this time, the screen is told why
# NOS3 commands callable from the web console (nos3.sh arguments). Request values are never put into the command as is
NOS3_ACTIONS = {
    "noop": ("send", "CFS_RADIO TO_NOOP"),      # one NOOP over the in-band command path (mission control (MCS) → network model control network → COSMOS relay)
    "enable_tm": ("send-tm-on",),               # turn on cFS radio telemetry over the in-band command path
    "cosmos_status": ("status",),               # COSMOS RADIO interface counts and per-packet counts
    "sync": ("sync",),                          # time and position difference between NOS3 (42) and our orbit
}
NOS3_ACTION_TIMEOUT_S = 90
SHUTDOWN_TIMEOUT_S = 3    # time to wait for requests still open at shutdown (live pcap streams etc.)
SIM_IDLE_S = 10           # while the simulation runs, no new pcap records for this long counts as stopped
NOS3_SEEN_WINDOW_S = 120  # NOS3 flows: pass if seen at an observation point within this time (simulation seconds)
ADD_ERRORS_SHOWN = 3      # number of packet processing exceptions logged in detail (traceback) to the terminal
LEDGER_TTL_S = 15           # interval (s) at which the Scenario tab re-reads the business DB hashes and the approved profile
SPACE_MARGIN_DEG = 1      # space flows: send only when the elevation is this much above the mask angle (same as flows.py)
ANTENNA_BEAM_HALF_DEG = 3.2   # beyond this offset from the satellite the antenna is out of beam (DtAntennaMount.ned pointingTolerance default)
NOS3_OUTPUT_MAX = 4000
PORT_PROTOS = ("tcp", "udp", "http", "pg", "ccsds", "modbus", "acu", "nos3")   # protocols with ports. Flow IDs are attached
ICMP_INFO = {8: "ping request", 0: "ping reply"}
DROP_PROTO_NAME = {"6": "TCP", "17": "UDP", "1": "ICMP"}               # IP protocol numbers in the drop log

PCAP_HEADER_LEN = 24
PCAP_RECORD_HEADER_LEN = 16
PCAP_MAGIC_LE = (0xA1B2C3D4, 0xA1B23C4D)   # read as little endian, this value means a little-endian file (microseconds, nanoseconds)

RING_SIZE = 4000      # number of recent packets kept. Details and hex can be viewed only within these
DEDUP_MAX = 8000      # when the keys for finding the same packet exceed this
DEDUP_TRIM = 2000     # drop this many, oldest first
CATCH_UP_YIELD = 200  # yield to the event loop after reading this many pcap records
BACKLOG = 400         # number of packets sent first to a newly connected page
FLOW_TIMEOUT_S = 25   # time to wait for one flow. A blocked flow usually waits this long
TIMEOUT_RC = 124      # exit code meaning timeout (same as the timeout command)


def read_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_console_config(live: Path) -> dict:
    cfg = read_yaml(live / "console.yaml")
    SITES.clear()
    SITE_LABEL.clear()
    for key, pcap in cfg["pcaps"].items():
        SITES[key] = pcap["file"]
        SITE_LABEL[key] = pcap.get("label", key)
    return cfg


DEV_SCRIPT = '<script type="module" src="/static/dev_reload.js"></script>'   # loaded into the page only in the working preview (--dev)


def static_stamp(folder: Path) -> str:
    """Fingerprint of the screen files (file count and latest modification time). Changes when a file is edited or removed. The working preview reloads when it changes."""
    times = [f.stat().st_mtime_ns for f in Path(folder).rglob("*") if f.is_file()]
    return f"{len(times)}-{max(times, default=0)}"


def pick_token(given: str | None, env) -> str:
    """Console token: --token, else the environment variable CONSOLE_TOKEN, else a new one on each start.

    The environment variable is how a restarted working preview takes over the previous token (the token is not left on the command line or in a file)."""
    return given or env.get("CONSOLE_TOKEN") or secrets.token_urlsafe(18)


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def endpoint_node(ref: str) -> str:
    """'node.interface' → node."""
    return ref.split(".")[0]


def display_path(path: Path) -> str:
    """Inside the repository, shown as a path relative to the repository."""
    return str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)


class Model:
    """Static information read from the source (SoT) and generated files."""

    def __init__(self, sot: Path, live: Path, title: str = ""):
        self.sot, self.live, self.title = sot, live, title
        self.topo = read_yaml(sot / "topology.yaml")
        self.ipam = read_yaml(sot / "ipam.yaml")
        self.policy = read_yaml(sot / "policy.yaml")
        explain = sot / "explain.yaml"   # plain explanations (same source as the Qtenv tooltips). Empty if absent
        self.explain = read_yaml(explain) if explain.exists() else {}
        bindings = json.loads((live / "simulations/generated/bindings.json").read_text())
        self.bindings = {e["node"]: e for e in bindings["endpoints"]}
        self.ip_node = {i["addr"].split("/")[0]: endpoint_node(i["if"]) for i in self.ipam["interfaces"]}
        self.graph = nx.Graph()
        for link in self.topo["links"]:
            self.graph.add_edge(endpoint_node(link["a"]), endpoint_node(link["b"]), id=link["id"])
        self.flow_by_key = {(f["src"], f["dst"], f["port"]): f["id"] for f in self.policy["flows"]}
        self.node_by_id = {n["id"]: n for n in self.topo["nodes"]}
        self._paths: dict[tuple[str, str], list[str]] = {}
        self.layout = sot_to_omnet.canvas_layout(sot)

    def label(self, node: str | None) -> str:
        n = self.node_by_id.get(node or "")
        return n.get("label", node) if n else (node or "?")

    def node_of(self, ip: str | None) -> str | None:
        return self.ip_node.get(ip, ip) if ip else None

    def path_links(self, a: str, b: str) -> list[str]:
        """Link IDs of the shortest path between two nodes (used to highlight links on the screen)."""
        key = (a, b)
        if key not in self._paths:
            try:
                p = nx.shortest_path(self.graph, a, b)
                self._paths[key] = [self.graph[u][v]["id"] for u, v in zip(p, p[1:])]
            except (nx.NetworkXException, KeyError):
                self._paths[key] = []
        return self._paths[key]

    def flow(self, src: str, dst: str, sport: int | None, dport: int | None) -> str | None:
        """Policy flow ID. For the response direction, ↩ is appended to the ID."""
        f = self.flow_by_key.get((src, dst, dport))
        if f:
            return f
        r = self.flow_by_key.get((dst, src, sport))
        return f"{r}↩" if r else None

    @functools.cached_property
    def result_flows(self) -> list[dict]:
        """Flow list for the result fields: policy flows with display name, kind (blocked/allowed) and meaning added.
        'meaning' is filled from explain in advance — the principle name for a blocked flow (principles[p].name), why for an allowed one."""
        flows_ex = self.explain.get("flows", {})
        principles = self.explain.get("principles", {})
        return [{"id": f["id"], "src": f["src"], "dst": f["dst"], "proto": f["proto"], "port": f["port"],
                 "kind": "block" if f["expect"] == "deny" else "allow",
                 "src_label": self.label(f["src"]), "dst_label": self.label(f["dst"]),
                 "meaning": result.flow_meaning(flows_ex.get(f["id"]), principles, f["expect"] == "deny")}
                for f in self.policy["flows"]]

    @functools.cached_property
    def result_labels(self) -> dict:
        """Labels for the result fields: node ID→name including firewalls, IP→node name, observation point key→name."""
        names = {nid: self.label(nid) for nid in self.node_by_id}
        ip = {e["ip"]: self.label(n) for n, e in self.bindings.items() if e.get("ip")}
        return {"fw": names, "ip": ip, "site": dict(SITE_LABEL)}

    @functools.cached_property
    def ip_bindings(self) -> dict:
        """Node→IP map used by flow matching for the result fields."""
        return {n: e["ip"] for n, e in self.bindings.items() if e.get("ip")}

    @functools.cached_property
    def zone_names(self) -> dict[str, str]:
        """Zone ID → screen name (e.g. gn-ctl → OT&E cluster · L1 basic control). Same as the Qtenv floor plate name.
        Zones without a floor plate are called 'site · L level'."""
        names = {pl["zone"]: pl["label"] for pl in self.layout["plates"]}
        site_name = {s["id"]: s["name"] for s in self.topo["sites"]}
        for z in self.topo["zones"]:
            names.setdefault(z["id"], f"{site_name.get(z.get('site'), 'WAN')} · L{float(z['level']):g}")
        return names

    def zone_label(self, zone: str) -> str:
        return self.zone_names.get(zone, zone)

    def as_json(self) -> dict:
        zone_site = {z["id"]: z.get("site") for z in self.topo["zones"]}
        site_name = {st["id"]: st["name"] for st in self.topo["sites"]}

        def cross_site(f: dict) -> bool:
            return zone_site.get(self._zone(f["src"])) != zone_site.get(self._zone(f["dst"]))

        links = [{"id": link["id"], "a": endpoint_node(link["a"]), "b": endpoint_node(link["b"]),
                  "channel": link["channel"], "length_m": link["length_m"]} for link in self.topo["links"]]
        return {
            "title": self.title or self.layout["view"].get("title", ""),
            "nodes": [self._node_json(n) for n in self.topo["nodes"]],
            "links": links,
            "flows": [dict(f, cross_site=cross_site(f)) for f in self.policy["flows"]],
            "plates": self.layout["plates"], "sites": self.layout["sites"], "size": self.layout["size"],
            "zones": self.zone_names,
            "zone_info": {z["id"]: {"site": z.get("site"), "site_name": site_name.get(z.get("site")),
                                    "level": float(z["level"]), "transit": bool(z.get("transit"))}
                          for z in self.topo["zones"]},
            "sot": display_path(self.sot),
            "pcaps": {k: SITE_LABEL[k] for k in SITES},
            "explain": self.explain,
        }

    def _node_json(self, n: dict) -> dict:
        b = self.bindings.get(n["id"], {})
        return {"id": n["id"], "label": n.get("label", n["id"]), "role": n["role"], "zone": n.get("zone"),
                "type": n.get("type"),   # the screen distinguishes DtFirewall and DtGroundStation (ground station antenna and RF)
                "realization": n.get("realization"), "function": n.get("function"),
                "ip": b.get("ip") or self._first_ip(n["id"]),
                "mac": b.get("mac"), "gateway": b.get("gateway"), "tap": b.get("tap"),
                "pos": self.layout["pos"].get(n["id"])}

    def _first_ip(self, node: str) -> str | None:
        return next((ip for ip, owner in self.ip_node.items() if owner == node), None)

    def _zone(self, node: str) -> str | None:
        return self.node_by_id.get(node, {}).get("zone")


def pcap_endian(header: bytes) -> str:
    """Sets the byte order from the magic number in the pcap file header (struct format character)."""
    return "<" if struct.unpack("<I", header[:4])[0] in PCAP_MAGIC_LE else ">"


def read_pcap_record(fh, endian: str) -> tuple[float, bytes] | None:
    """Reads one record at the current position (time s, frame). None if it is not fully written yet."""
    rec = fh.read(PCAP_RECORD_HEADER_LEN)
    if len(rec) < PCAP_RECORD_HEADER_LEN:
        return None
    ts_s, ts_us, incl, _ = struct.unpack(endian + "IIII", rec)
    data = fh.read(incl)
    if len(data) < incl:
        return None
    return ts_s + ts_us / 1e6, data


def complete_records_len(chunk: bytes) -> int:
    """Byte count of the complete records at the start of chunk (little-endian pcap)."""
    pos = 0
    while pos + PCAP_RECORD_HEADER_LEN <= len(chunk):
        (incl,) = struct.unpack("<I", chunk[pos + 8:pos + 12])
        end = pos + PCAP_RECORD_HEADER_LEN + incl
        if end > len(chunk):
            break
        pos = end
    return pos


def merge_pcaps(paths: list[Path]) -> bytes:
    """Merges several pcaps in time order (to open at once in Wireshark). The same packet at several observation points is kept."""
    header, records = None, []
    for p in paths:
        if not p.exists() or p.stat().st_size < PCAP_HEADER_LEN:
            continue
        data = p.read_bytes()
        header = header or data[:PCAP_HEADER_LEN]
        off = PCAP_HEADER_LEN
        while off + PCAP_RECORD_HEADER_LEN <= len(data):
            ts_s, ts_us, incl, _ = struct.unpack("<IIII", data[off:off + PCAP_RECORD_HEADER_LEN])
            end = off + PCAP_RECORD_HEADER_LEN + incl
            records.append((ts_s, ts_us, data[off:end]))
            off = end
    records.sort(key=lambda r: (r[0], r[1]))
    return (header or b"") + b"".join(r[2] for r in records)


def read_new_lines(path: Path, offsets: dict[Path, int]) -> list[str]:
    """Reads only completed lines from where the last read stopped. A last piece without a newline yet is read next time."""
    off = offsets.get(path, 0)
    try:
        with path.open(encoding="utf-8") as fh:
            fh.seek(off)
            chunk = fh.read()
    except OSError:
        return []
    lines = chunk.split("\n")
    rest = lines.pop()
    offsets[path] = off + len(chunk.encode()) - len(rest.encode())
    return lines


def dedup_key(d: dict, t: float) -> tuple:
    """Key that identifies the same IP packet (source, destination, IP ID, protocol). ARP has no IP ID, so the operation and time (ms) are used."""
    arp_time = round(t, 3) if d["proto"] == "arp" else None
    return (d.get("src"), d.get("dst"), d.get("ipid"), d.get("ipproto"), d.get("op"), arp_time)


def packet_info(d: dict, src: str | None, dst: str | None) -> str:
    """The 'content' column of the packet list."""
    proto = d["proto"]
    if proto == "arp":
        if d.get("op") == 1:
            return f"ARP request: {src} asks for the MAC address of {dst}"
        return f"ARP reply: MAC address of {src}"
    if proto == "icmp":
        return ICMP_INFO.get(d.get("icmp_type"), f"ICMP {d.get('icmp_type')}")
    if d.get("frag_offset"):
        return f"IP fragment · offset {d['frag_offset']} B"
    if proto not in PORT_PROTOS:
        return f"IP proto {d.get('ipproto')}"
    if not d.get("flags") and d.get("ipproto") == dissect.IP_UDP:
        info = f"UDP {d['sport']}→{d['dport']} len={d['payload_len']}"
    else:
        info = f"{d['sport']}→{d['dport']} [{' '.join(d['flags'])}] len={d['payload_len']}"
    if d.get("app"):
        info += f" · {d['app']}"
    return info


class NodeTraffic:
    """Counts packets the console saw per node (container): sent and received counts and bytes per protocol, counts per peer node."""

    def __init__(self):
        self.nodes: dict[str, dict] = {}

    def _node(self, node: str) -> dict:
        return self.nodes.setdefault(node, {"sent": {}, "recv": {}, "peers": {}, "first_t": None, "last_t": None})

    def add(self, src: str | None, dst: str | None, proto: str, length: int, t: float) -> None:
        for node, way, peer in ((src, "sent", dst), (dst, "recv", src)):
            if not node:
                continue
            n = self._node(node)
            counts = n[way].setdefault(proto, [0, 0])
            counts[0] += 1
            counts[1] += length
            if peer:
                pair = n["peers"].setdefault(peer, [0, 0])   # [sent, received]
                pair[0 if way == "sent" else 1] += 1
            n["first_t"] = t if n["first_t"] is None else n["first_t"]
            n["last_t"] = t

    def snapshot(self, node: str, peers: int = 8) -> dict:
        n = self.nodes.get(node)
        if not n:
            return {"node": node, "sent": {}, "recv": {}, "peers": [], "first_t": None, "last_t": None}
        top = sorted(n["peers"].items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:peers]
        return {"node": node, "sent": n["sent"], "recv": n["recv"], "first_t": n["first_t"], "last_t": n["last_t"],
                "peers": [{"node": p, "sent": c[0], "recv": c[1]} for p, c in top]}


class PacketHub:
    """Follows the observation-point pcaps, parses packets, and lists each IP packet only once.
    It also follows the firewall drop logs (*-drops.csv) and puts drop events into the same list."""

    def __init__(self, model: Model, results: Path, drops_glob: str | None = None,
                 link: nos3_link.LinkMonitor | None = None):
        self.model, self.results, self.drops_glob = model, results, drops_glob
        self.link = link                  # NOS3 link segment counts (when console.yaml has nos3:)
        self.traffic = NodeTraffic()
        self.conns = conns.ConnLog()      # outgoing connections of nodes and their results (next to the shell, node details)
        self.pkt_conn: dict[int, tuple] = {}   # packet ID → (connection key, whether the packet is from the sender). Used when adding the next observation point to a connection
        self.site_t: dict[str, float] = {}   # last time read from the current run's pcap, per observation point
        self.last_record_wall = 0.0       # wall clock of the last pcap record read
        self.ring: collections.deque = collections.deque(maxlen=RING_SIZE)
        self.raw: dict[int, bytes] = {}
        self.drop_layers: dict[int, list] = {}
        self.drop_counts: dict[str, int] = {}
        self.by_key: dict[tuple, dict] = {}
        self.next_id = 1
        self.clients: set = set()
        self.run_dir: Path | None = None
        self.antenna: dict | None = None  # last ACU response (pointing angles and difference from the satellite direction). Drawn on the sky map of the Satellite tab
        self.add_errors = 0               # number of packets that raised an exception while processing (only the first few are logged in detail to the terminal)

    @property
    def latest_t(self) -> float:
        """Latest pcap time seen in the current run (= simulation time)."""
        return max(self.site_t.values(), default=0.0)

    def new_run(self) -> None:
        """Clears the per-run counts (NOS3 segments, node traffic, outgoing connections) when a new run starts."""
        self.traffic = NodeTraffic()
        self.conns = conns.ConnLog()
        self.pkt_conn = {}
        self.antenna = None
        if self.link:
            self.link = nos3_link.LinkMonitor(self.link.spec, command_log=self.link.command_log)

    def antenna_state(self) -> dict | None:
        """Last ACU response and the simulation seconds since then (age). age grows when the simulation stops."""
        if not self.antenna:
            return None
        a = dict(self.antenna)
        t = a.pop("t")
        return dict(a, age=round(self.latest_t - t, 1))

    def latest(self) -> Path | None:
        f = self.results / "LATEST"
        return Path(f.read_text().strip()) if f.exists() else None

    async def tail(self, site: str) -> None:
        """Keeps following one observation-point pcap. When a new run starts (LATEST changes), moves to that run's file."""
        current, fh, off, endian = None, None, 0, "<"
        caught_up = 0
        history_end = 0   # end of file at the time it was opened. Records before it are only counted, not sent to the screen one by one
        while True:
            run = self.latest()
            path = run / SITES[site] if run else None
            if path != current:
                if fh:
                    fh.close()
                fh, current = None, path
                self.site_t[site] = 0.0
                if run != self.run_dir:
                    first_run = self.run_dir is None
                    self.run_dir = run
                    if not first_run:
                        self.new_run()
                    await self.broadcast({"type": "run", "run": run.name if run else None})
            if fh is None and current and current.exists() and current.stat().st_size >= PCAP_HEADER_LEN:
                fh = current.open("rb")
                endian = pcap_endian(fh.read(PCAP_HEADER_LEN))
                off = PCAP_HEADER_LEN
                history_end = current.stat().st_size
            if fh is None:
                await asyncio.sleep(0.5)
                continue
            fh.seek(off)
            record = read_pcap_record(fh, endian)
            if record is None:
                await asyncio.sleep(0.15)
                continue
            t, data = record
            live = off >= history_end   # whether the packet was recorded after opening
            off += PCAP_RECORD_HEADER_LEN + len(data)
            self.site_t[site] = max(self.site_t.get(site, 0.0), t)
            try:
                await self.add(site, t, data, live=live)
            except Exception:   # keep one packet from silently stopping all reading of this observation point
                self.add_errors += 1
                if self.add_errors <= ADD_ERRORS_SHOWN:
                    print(f"Observation point {site}: packet processing failed (skipped, time {t:.3f} s):", file=sys.stderr, flush=True)
                    traceback.print_exc()
            caught_up += 1
            if caught_up % CATCH_UP_YIELD == 0:   # keep answering web requests while catching up on a large pcap
                await asyncio.sleep(0)

    def _new_packet(self, *, t: float, site: str, src: str | None, dst: str | None, proto: str,
                    flow: str | None, info: str, length: int, path: list[str]) -> dict:
        pkt = {"id": self.next_id, "t": round(t, 6), "wall": time.time(), "sites": [site], "src": src, "dst": dst,
               "proto": proto, "flow": flow, "info": info, "len": length, "path": path}
        self.next_id += 1
        return pkt

    def _observe_link(self, flow: str | None, site: str, d: dict, t: float) -> None:
        if self.link and "nos3" in d:
            self.link.observe((flow or "").rstrip("↩"), site, d["nos3"], t)

    async def add(self, site: str, t: float, data: bytes, live: bool = True) -> None:
        """Counts one packet. If live is false (already in the pcap when the console opened), it is not sent to the screen one by one.
        A newly attached page sees the earlier part from the recent packets (BACKLOG) in hello."""
        self.last_record_wall = time.time()
        d = dissect.dissect(data, detail=False)   # for the list: telemetry fields are decoded when details are opened
        if d["proto"] == "other" and "src" not in d:
            return
        key = dedup_key(d, t)
        if key in self.by_key:  # the same packet seen again when a router receives and sends it, or at another observation point
            pkt = self.by_key[key]
            if site not in pkt["sites"]:
                pkt["sites"].append(site)
                self._observe_link(pkt["flow"], site, d, t)   # the same packet passed the next observation point
                conn = self.pkt_conn.get(pkt["id"])
                if conn and conn[1]:
                    self.conns.seen(conn[0], site)
                if live:
                    await self.broadcast({"type": "seen", "id": pkt["id"], "site": site})
            return
        src, dst = self.model.node_of(d.get("src")), self.model.node_of(d.get("dst"))
        flow = self.model.flow(src, dst, d.get("sport"), d.get("dport")) if d["proto"] in PORT_PROTOS else None
        path = self.model.path_links(src, dst) if d["proto"] != "arp" and src and dst else []
        pkt = self._new_packet(t=t, site=site, src=src, dst=dst, proto=d["proto"], flow=flow,
                               info=packet_info(d, src, dst), length=d["len"], path=path)
        if (n := d.get("nos3")) and n.get("kind") == "tm_frame" and not n.get("packets"):
            pkt["idle"] = True   # idle TM frames: hidden by default in the packet list
        self.by_key[key] = pkt
        if len(self.by_key) > DEDUP_MAX:
            for k in list(self.by_key)[:DEDUP_TRIM]:
                del self.by_key[k]
        self._remember(pkt)
        self.raw[pkt["id"]] = data
        self._observe_link(flow, site, d, t)
        self.traffic.add(src, dst, d["proto"], d["len"], t)
        if d["proto"] == "acu" and (reply := dissect.acu_reply(d.get("payload") or b"")):
            if not self.antenna or t >= self.antenna["t"]:
                self.antenna = dict(reply, t=t)
        conn = self.conns.packet(t, site, d)
        if conn:
            self.pkt_conn[pkt["id"]] = conn
        if live:
            await self.broadcast({"type": "pkt", "pkt": pkt})

    async def tail_drops(self) -> None:
        """Follows the DtFirewall drop logs (CSV). One file per firewall; the first line is the header."""
        offsets: dict[Path, int] = {}
        run_seen = None
        while True:
            run = self.latest()
            if run != run_seen:
                offsets, run_seen = {}, run
                self.drop_counts = {}
            if run and self.drops_glob:
                for f in sorted(run.glob(self.drops_glob)):
                    for line in read_new_lines(f, offsets):
                        if line and not line.startswith("simtime,"):
                            await self.add_drop(line)
            await asyncio.sleep(0.3)

    async def add_drop(self, line: str) -> None:
        cols = line.split(",")
        if len(cols) < 10:
            return
        t, fw, zin, zout, sip, dip, proto, sport, dport, reason = cols[:10]
        fw = fw.replace("_", "-")                    # the CSV keeps the NED name (gn_fw_ctl)
        m = self.model
        src, dst = m.node_of(sip), m.node_of(dip)
        pname = DROP_PROTO_NAME.get(proto, proto)
        flow = m.flow(src, dst, int(sport or 0), int(dport or 0)) if proto in ("6", "17") else None
        self.drop_counts[fw] = self.drop_counts.get(fw, 0) + 1
        info = f"{m.label(fw)} blocked · {pname} {dport} · {m.zone_label(zin)} → {m.zone_label(zout)} · {reason}"
        pkt = self._new_packet(t=float(t), site=fw, src=src, dst=dst, proto="drop", flow=flow,
                               info=info, length=0, path=[])
        self.drop_layers[pkt["id"]] = [{"name": "Firewall drop (DtFirewall)", "fields": [
            ("Firewall", f"{m.label(fw)} ({fw})"),
            ("Ingress zone", f"{m.zone_label(zin)} ({zin})"),
            ("Egress zone", f"{m.zone_label(zout)} ({zout})"),
            ("Source", f"{sip} {m.label(src)}"),
            ("Destination", f"{dip} {m.label(dst)}"),
            ("Protocol", pname),
            ("Port", f"{sport} → {dport}"),
            ("Reason", reason),
            ("Simulation time", t),
        ]}]
        if proto.isdigit():
            self.conns.drop(float(t), fw, sip, dip, int(proto), int(sport or 0), int(dport or 0), reason)
        self._remember(pkt)
        await self.broadcast({"type": "pkt", "pkt": pkt})

    def _remember(self, pkt: dict) -> None:
        if len(self.ring) == self.ring.maxlen:   # also drop the raw data and drop details of packets pushed out
            old = self.ring[0]["id"]
            self.raw.pop(old, None)
            self.drop_layers.pop(old, None)
            self.pkt_conn.pop(old, None)
        self.ring.append(pkt)

    async def broadcast(self, msg: dict) -> None:
        dead = []
        text = json.dumps(msg, ensure_ascii=False)
        # iterate over a copy of the list: browser tabs joining or leaving during the send (await) change the set
        for ws in list(self.clients):
            try:
                await ws.send_str(text)
            except (ConnectionError, RuntimeError):
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


def run_cmd(cmd: list[str], timeout: float = 10) -> tuple[int, str]:
    """Runs a command and returns (exit code, stdout+stderr). A missing command or timeout gives TIMEOUT_RC."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        return TIMEOUT_RC, str(e)


def docker_states() -> dict[str, str] | None:
    """Container name → docker ps status (e.g. Up 3 minutes). None if docker cannot be used (tells not read apart from no container)."""
    rc, out = run_cmd(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}"])
    if rc != 0:
        return None
    return dict(line.split("\t", 1) for line in out.splitlines() if "\t" in line)


def tc_wired(binding: dict) -> bool:
    """Whether it is connected to the INET network. Checks both directions, as the run.sh pre-check does:
    tc filters passing from the TAP ingress to the container veth and from the container veth ingress to the TAP must both exist."""
    for dev, peer in ((binding["tap"], binding["veth_host"]), (binding["veth_host"], binding["tap"])):
        _, out = run_cmd(["tc", "filter", "show", "dev", dev, "ingress"])
        if f"redirect to device {peer}" not in out.lower():
            return False
    return True


def decode_tlm(mid: int, data: bytes) -> dict:
    """Decodes telemetry fields with the COSMOS definitions ({field: text}). Empty for a MID without a definition."""
    names = nos3_link.dictionary()
    defn = names.tlm.get(mid)
    return dict(names.decode(defn, data)) if defn else {}


def pcap_sizes(run_dir: Path | None) -> dict[str, int]:
    sizes = {}
    for key, name in SITES.items():
        path = run_dir / name if run_dir else None
        sizes[key] = path.stat().st_size if path and path.exists() else 0
    return sizes


def handle_shell_message(master: int, m: dict) -> None:
    """Message from the browser shell: key input or terminal resize."""
    if m.get("type") == "input":
        os.write(master, m["data"].encode())
    elif m.get("type") == "resize":
        size = struct.pack("HHHH", int(m["rows"]), int(m["cols"]), 0, 0)
        fcntl.ioctl(master, termios.TIOCSWINSZ, size)


class App:
    dev = False      # working preview (--dev)
    boot = 0.0       # server start time (unix seconds)
    def __init__(self, args):
        self.args = args
        self.live = REPO / args.live
        self.cfg = load_console_config(self.live)
        sot = REPO / (args.sot or self.cfg.get("sot") or "sot/ot_target")
        self.model = Model(sot, self.live, self.cfg.get("title", ""))
        nos3_spec = self.cfg.get("nos3")
        self.nos3_script = self.live / nos3_spec["script"] if nos3_spec and nos3_spec.get("script") else None
        link = nos3_link.LinkMonitor(nos3_spec, command_log=LIVE_COMMAND_LOG) if nos3_spec else None
        self.hub = PacketHub(self.model, self.live / "results", self.cfg.get("drops"), link)
        self.trends = satstatus.Trends()   # status value trends of the Satellite tab (a new run changes hub.link, which clears them)
        self.run_starts: dict[Path, float] = {}   # run folder → start orbit time (only found ones are kept)
        self.flows = load_module(self.live / "tools" / "flows.py", "flows_mod")
        # space segment (only run folders that have one): passes are computed with the same orbit formula as the FDS container (services/ot_sim.py)
        self.runtime = Path(os.environ.get("LIVE_RUNTIME") or self.live / "runtime")
        self.ivv_dir = REPO / "ivv" / "tests"
        self.ivv_proc: subprocess.Popen | None = None   # started judgment test runner (prevents repeated clicks)
        orbit_src = self.live / "services" / "ot_sim.py"
        self.ot_sim = load_module(orbit_src, "ot_sim_mod") if orbit_src.exists() else None
        skip_src = REPO / "tools" / "space" / "pass_skip.py"   # to the next pass (skip the gap between passes)
        self.pass_skip = load_module(skip_src, "pass_skip_mod") if skip_src.exists() and self.ot_sim else None
        banner_src = self.live / "tools" / "node_banner.py"
        self.banner = load_module(banner_src, "node_banner_mod") if banner_src.exists() else None
        self.sim_limit = sim_time_limit(self.live / "simulations" / "omnetpp.ini")
        self.token = pick_token(args.token, os.environ)
        self.dev = bool(getattr(args, "dev", False))
        self.boot = time.time()
        self.allowed_origins = {f"http://localhost:{args.port}", f"http://127.0.0.1:{args.port}"}
        self.loop_task: asyncio.Task | None = None
        self.loop_state = {"running": False, "sent": 0, "ok": 0, "fail": 0}
        self.flow_results: dict[str, dict] = {}
        self.impact_file = self.runtime / "impact_import.json"   # measurements and checks of the results uploaded by the user (the original workbook is not kept)
        self.impact_import = self._load_impact_import()

    # -------------------------------------------------------------- security

    @web.middleware
    async def auth(self, request: web.Request, handler):
        if request.path.startswith("/static/") or request.path == "/favicon.ico":
            resp = await handler(request)
            # make the browser ask the server for static files every time (304 is cheap when the ETag matches). Without Cache-Control
            # the browser guesses freshness from Last-Modified and keeps using stale JS for hours, so edited screens do not show.
            resp.headers["Cache-Control"] = "no-cache"
            return resp
        tok = request.query.get("token") or request.cookies.get("dt_token") or request.headers.get("X-DT-Token")
        if not secrets.compare_digest(tok or "", self.token):
            return web.Response(status=401, text="A token is required. Open the address printed in the terminal that started the server.")
        if request.path.startswith("/ws/"):
            origin = request.headers.get("Origin", "")
            if origin not in self.allowed_origins:
                return web.Response(status=403, text=f"Origin not allowed: {origin}")
        resp = await handler(request)
        if request.path == "/" and isinstance(resp, web.StreamResponse):
            resp.set_cookie("dt_token", self.token, httponly=True, samesite="Strict")
        return resp

    # -------------------------------------------------------------- page, model, state

    async def index(self, request: web.Request) -> web.StreamResponse:
        page = HERE / "static" / "index.html"
        if not self.dev:
            return web.FileResponse(page)
        text = page.read_text(encoding="utf-8")          # working preview: append the script that reloads when screen files change
        return web.Response(text=text.replace("</body>", DEV_SCRIPT + "\n</body>", 1), content_type="text/html")

    async def dev_stamp(self, request: web.Request) -> web.Response:
        """Polled every second by the working preview: whether the server restarted (boot) and whether screen files changed (static)."""
        return web.json_response({"boot": self.boot, "static": static_stamp(HERE / "static")})

    async def model_json(self, request: web.Request) -> web.StreamResponse:
        return web.json_response(self.model.as_json())

    def sim_ui(self) -> str | None:
        """Screen the simulation of this run folder runs in (Qtenv, Cmdenv). None if it is not running."""
        _, out = run_cmd(["pgrep", "-af", f"opp_run.*{self.args.live}"])
        procs = [line for line in out.splitlines() if "opp_run" in line and "pgrep" not in line]
        if any("-u Qtenv" in line for line in procs):
            return "Qtenv"
        if procs:
            return "Cmdenv"
        return None

    def names_short(self, nodes: list[str]) -> str:
        """Names up to three, the rest as a count (\"A, B, C and 22 more\")."""
        names = [self.model.label(n) for n in nodes]
        if len(names) <= 3:
            return ", ".join(names)
        return f"{', '.join(names[:3])} and {len(names) - 3} more"

    def sim_block_reason(self, states: dict[str, str] | None, wired: dict[str, bool] | None = None) -> str | None:
        """One sentence on why the simulation cannot start, or None if it can. The same two conditions as the run.sh pre-check.
        Without wired, tc is checked directly (with a stopped container there is no need to check tc)."""
        bindings = self.model.bindings
        if states is None and bindings:   # the docker query itself failed: do not conclude it is off
            return "Cannot start: could not read the container states from docker. Check that docker is running, then start again."
        down = [n for n in bindings if not states.get(n, "").startswith("Up")]
        if down:
            labels = self.names_short(down)
            return (f"Cannot start: these containers are stopped: {labels}. "
                    "Restart the containers, run the network connection (sudo net-up) again, then start again.")
        if wired is None:
            wired = {n: tc_wired(e) for n, e in bindings.items()}
        loose = [n for n in bindings if not wired.get(n)]
        if loose:
            labels = self.names_short(loose)
            return f"Cannot start: these containers are not connected to the network model: {labels}. Run the network connection (sudo net-up) again, then start again."
        return None

    def net_state(self) -> tuple[dict[str, str] | None, dict[str, bool]]:
        """(container state, network connection). Calls docker and tc subprocesses, so call it outside the event loop (to_thread)."""
        return docker_states(), {n: tc_wired(e) for n, e in self.model.bindings.items()}

    async def status(self, request: web.Request) -> web.StreamResponse:
        states, wired = await asyncio.to_thread(self.net_state)   # outside the loop so websockets and shells do not stall
        containers = {n: (states or {}).get(n, "None") for n in self.model.bindings}
        sim_block = self.sim_block_reason(states, wired)   # do not ask for the same docker and tc results again
        sim = self.sim_ui()
        run_dir = self.hub.latest()
        hub = self.hub
        idle = round(time.time() - hub.last_record_wall, 1) if hub.last_record_wall else None
        traffic = {n: [sum(c[0] for c in v["sent"].values()), sum(c[0] for c in v["recv"].values())]
                   for n, v in hub.traffic.nodes.items() if n in self.model.bindings}
        return web.json_response({
            "containers": containers, "wired": wired, "sim": sim, "sim_block": sim_block, "run": run_dir.name if run_dir else None,
            "pcaps": pcap_sizes(run_dir), "loop": self.loop_state, "packets": hub.next_id - 1,
            "drops": hub.drop_counts, "flow_results": self.flow_results, "traffic": traffic,
            "sim_clock": {"t": round(hub.latest_t, 1), "limit": self.sim_limit, "idle_s": idle,
                          "idle_limit_s": SIM_IDLE_S},
        })

    async def space_state(self, request: web.Request) -> web.StreamResponse:
        sc = space.load_json(self.runtime / "scenario.json") if self.ot_sim else None
        if not sc:
            return web.json_response({"available": False})
        nos3 = self.runtime / "nos3"
        st = space.state(self.ot_sim.orbit_azel, sc, time.time(), space.load_json(nos3 / "time.json"),
                         space.follow_running(nos3 / "follow.pid"), subpoint=getattr(self.ot_sim, "subpoint", None))
        cfg = self.live / "space.yaml"   # the name follows the source: scenario.json made at run start keeps the name of that time
        st["site"] = space.site_label(read_yaml(cfg) if cfg.exists() else None, sc)
        # to the next pass: only when the running INET accepts an epoch during the run (models that use clock0_unix on ▶▶)
        can_skip = bool(self.pass_skip) and "clock0_unix" in sc
        return web.json_response(dict(st, available=True, antenna=self.hub.antenna_state(),
                                      beam_half_deg=ANTENNA_BEAM_HALF_DEG, can_skip=can_skip))

    async def nos3_state(self, request: web.Request) -> web.StreamResponse:
        """NOS3 link segment: count and rate per observation point, command log and satellite arrival, count and gaps per telemetry MID, time sync state."""
        if not self.hub.link:
            return web.json_response({"available": False})
        nos3_dir = self.runtime / "nos3"
        timing = space.load_json(nos3_dir / "time.json") or {}
        names = nos3_link.dictionary()
        return web.json_response(dict(
            self.hub.link.snapshot(), available=True,
            status=satstatus.build(self.hub.link.latest(), decode_tlm),
            sync={"offset": timing.get("offset"), "delta": timing.get("delta"),
                  "follow": space.follow_running(nos3_dir / "follow.pid")},
            dictionary={"tlm": len(names.tlm), "cmd": len(names.cmd)},
            actions=list(NOS3_ACTIONS) if self.nos3_script and self.nos3_script.exists() else []))

    async def nos3_trends(self, request: web.Request) -> web.StreamResponse:
        """Satellite tab: status value trends, command counts and GPS track during the pass, and the distance between GPS and the network model orbit. Called only while the tab is visible."""
        if not self.hub.link:
            return web.json_response({"available": False})
        self.trends.update(self.hub.link, decode_tlm)
        out = self.trends.json()
        run_dir = self.hub.run_dir
        # that run's orbital elements (run.sh leaves them in the run folder when the run ends). During a run, the current scenario
        sc = space.load_json(run_dir / "scenario.json") if run_dir else None
        sc = sc or space.load_json(self.runtime / "scenario.json")
        start = self.run_starts.get(run_dir) if run_dir else None
        if start is None and (start := space.run_start(run_dir)) is not None:
            self.run_starts[run_dir] = start
        sub_fn = getattr(self.ot_sim, "subpoint", None)
        out["gps"]["twin"] = (space.gps_vs_twin(out["gps"]["trail"], sc, sub_fn, start)
                              if sc and sub_fn and start is not None else None)
        return web.json_response(dict(out, available=True))

    def _reap_ivv_runner(self) -> bool:
        """Reaps the started judgment test runner (poll) and answers whether it is still running. Called before looking at the progress marker so a finished child left as a zombie does not look alive."""
        proc = getattr(self, "ivv_proc", None)
        return proc is not None and proc.poll() is None

    async def space_skip(self, request: web.Request) -> web.StreamResponse:
        """To the next pass (an operation of the experiment management area): while there is no pass, moves the orbit time to just before the next pass.
        Changes only the epoch in runtime/scenario.json and records it in jumps (tools/space/pass_skip.py). The INET orbit follows within 1 s,
        NOS3 is realigned by follow. 409 during a pass or just before one. Also 409 while a judgment test runs (it would break the same sky track)."""
        path = self.runtime / "scenario.json"
        if not (self.pass_skip and path.exists()):
            return web.json_response({"ok": False, "error": "This run has no space segment"}, status=404)
        running = self._reap_ivv_runner()   # also block the gap before the progress marker appears, as ivv_run does
        if running or bundle.marker_status(self.runtime)[0] == "live":
            return web.json_response({"ok": False, "error": "Cannot skip to the next pass while a judgment test is running"}, status=409)
        plan = await asyncio.to_thread(self.pass_skip.apply_skip, path)
        if not plan["ok"]:
            return web.json_response({"ok": False, "error": plan["reason"]}, status=409)
        return web.json_response({"ok": True, "skipped_s": round(plan["skipped_s"]), "aos_in_s": round(plan["aos_in_s"])})

    async def nos3_action(self, request: web.Request) -> web.StreamResponse:
        body = await request.json() if request.can_read_body else {}
        action = body.get("action") if isinstance(body, dict) else None
        if not isinstance(action, str) or action not in NOS3_ACTIONS:
            return web.json_response({"error": f"action must be one of {'|'.join(NOS3_ACTIONS)}"}, status=400)
        if not (self.nos3_script and self.nos3_script.exists()):
            return web.json_response({"error": "This run folder has no NOS3 link"}, status=404)
        proc = await asyncio.create_subprocess_exec(str(self.nos3_script), *NOS3_ACTIONS[action],
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), NOS3_ACTION_TIMEOUT_S)
        except asyncio.TimeoutError:
            proc.kill()
            return web.json_response({"ok": False, "output": f"Did not finish within {NOS3_ACTION_TIMEOUT_S} s"})
        lines = [line for line in out.decode(errors="replace").splitlines()
                 if not line.startswith("Warning: overwriting previous environment")]   # setenv warning from env.sh
        return web.json_response({"ok": proc.returncode == 0, "output": "\n".join(lines)[-NOS3_OUTPUT_MAX:]})

    # -------------------------------------------------------------- data (DB)

    def db_nodes(self) -> list[str]:
        """DB containers: real containers whose ID ends with -db (dev-db, test-db, ops-db)."""
        return [n for n in self.model.bindings if n.endswith("-db")]

    def db_seed_file(self, node: str) -> Path:
        return self.live / "services" / "db" / f"{node}.sql"

    def _db_card(self, node: str) -> dict:
        n = self.model.node_by_id.get(node, {})
        card = {"node": node, "label": self.model.label(node), "zone": self.model.zone_label(n.get("zone", "")),
                "ip": self.model.bindings[node]["ip"], "seed": self.db_seed_file(node).exists()}
        try:
            card.update(ok=True, tables=dbview.tables(node))
        except dbview.DbError as e:
            card.update(ok=False, error=str(e), tables=[])
        return card

    async def db_list(self, request: web.Request) -> web.StreamResponse:
        cards = await asyncio.gather(*(asyncio.to_thread(self._db_card, n) for n in self.db_nodes()))
        return web.json_response({"dbs": list(cards)})

    async def db_rows(self, request: web.Request) -> web.StreamResponse:
        node, table = request.match_info["node"], request.match_info["table"]
        if node not in self.db_nodes():
            return web.json_response({"error": "Unknown DB"}, status=404)
        try:
            return web.json_response(await asyncio.to_thread(dbview.rows, node, table))
        except KeyError:
            return web.json_response({"error": "No such table in that DB"}, status=400)
        except dbview.DbError as e:
            return web.json_response({"error": str(e)}, status=502)

    async def db_erd(self, request: web.Request) -> web.StreamResponse:
        """ERD of the three DBs (tables, columns, foreign keys) and references between DBs (explain.yaml db_links: linked by number or fingerprint)."""
        def one(node: str) -> dict:
            try:
                return dict(dbview.erd(node), node=node, label=self.model.label(node), ok=True)
            except dbview.DbError as e:
                return {"node": node, "label": self.model.label(node), "ok": False, "error": str(e), "tables": [], "fks": []}
        dbs = await asyncio.gather(*(asyncio.to_thread(one, n) for n in self.db_nodes()))
        return web.json_response({"dbs": list(dbs), "links": self.model.explain.get("db_links", [])})

    async def db_trace(self, request: web.Request) -> web.StreamResponse:
        def one(node: str) -> list[dict]:
            try:
                return dbview.events(node)
            except dbview.DbError:
                return []
        nodes = self.db_nodes()
        per_db = dict(zip(nodes, await asyncio.gather(*(asyncio.to_thread(one, n) for n in nodes))))
        return web.json_response({"workflows": dbview.trace(per_db),
                                  "labels": {n: self.model.label(n) for n in nodes}})

    async def db_seed(self, request: web.Request) -> web.StreamResponse:
        """Loads sample business data (management path, same result if pressed again). Works while the simulated network is stopped."""
        def one(node: str) -> dict:
            f = self.db_seed_file(node)
            if not f.exists():
                return {"node": node, "ok": False, "message": "No sample data file"}
            ok, msg = dbview.seed(node, f.read_text(encoding="utf-8"))
            return {"node": node, "ok": ok, "message": msg}
        results = await asyncio.gather(*(asyncio.to_thread(one, n) for n in self.db_nodes()))
        self.__dict__.pop("ivv_ledger_cache", None)   # make the Scenario tab re-read the new record right away
        return web.json_response({"results": list(results)})

    async def node_commands(self, request: web.Request) -> web.StreamResponse:
        """Shell quick commands: the connections this node normally makes and manual device commands (live_ot/tools/node_banner.py), and network check commands.
        Connections the policy blocks are put in neither. The user finds out what is blocked where by trying it in the shell."""
        node = request.match_info["node"]
        if node not in self.model.bindings:
            return web.json_response({"error": "Unknown container"}, status=404)
        cmds = netcmds.screen_commands(self.banner.commands(node)) if self.banner else []
        cmds += self.net_commands(node)
        return web.json_response({"node": node, "commands": cmds})

    async def wiki_list(self, request: web.Request) -> web.StreamResponse:
        return ivv_json({"pages": wiki.list_pages(WIKI), "nav": wiki.sidebar(WIKI), "tactics": wiki.tactics(WIKI)})

    async def wiki_page(self, request: web.Request) -> web.StreamResponse:
        name = request.match_info["name"]
        text = wiki.read_page(WIKI, name)
        if text is None:
            return ivv_json({"error": "Unknown page"}, status=404)
        return ivv_json({"name": name, "title": wiki.title_of(text, name), "markdown": text})

    async def attack_flows(self, request: web.Request) -> web.StreamResponse:
        """Attack Flow of the Scenario tab: boxes and links per builder file. When an action's name matches a wiki page title, that page is put into page."""
        titles = {p["title"]: p["name"] for p in wiki.list_pages(WIKI)}
        flows = attackflow.list_flows(FLOWS)
        for flow in flows:
            for node in flow["nodes"]:
                if node["kind"] == "action" and node["name"] in titles:
                    node["page"] = titles[node["name"]]
        return ivv_json({"flows": flows})

    async def attack_flow_file(self, request: web.Request) -> web.StreamResponse:
        """Serves builder files (.afb), images exported by the builder (.png) and STIX bundles (.json) as is. Everything except images is served as a download."""
        name = request.match_info["name"]
        path = attackflow.file_path(FLOWS, name)
        if path is None:
            return web.json_response({"error": "Unknown file"}, status=404)
        headers = {} if path.suffix == ".png" else {"Content-Disposition": f'attachment; filename="{name}"'}
        return web.FileResponse(path, headers=headers)

    # -------------------------------------------------------------- mission impact: results workbook uploaded by the user
    def _load_impact_import(self) -> dict | None:
        try:
            return json.loads(self.impact_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    async def impact_get(self, request: web.Request) -> web.StreamResponse:
        """The imported result currently shown (null if none). The imported result stays when the page is reopened."""
        return ivv_json({"import": self.impact_import})

    async def impact_upload(self, request: web.Request) -> web.StreamResponse:
        """Reads the results workbook (xlsx) uploaded by the user into measurements and requirement checks. Only reads, runs nothing."""
        data = await request.read()
        if not data:
            return ivv_json({"ok": False, "error": "The file is empty"}, status=400)
        if len(data) > 64 * 1024 * 1024:
            return ivv_json({"ok": False, "error": "The file is too large (64 MB at most)"}, status=413)
        name = request.query.get("name", "")
        out = await asyncio.get_running_loop().run_in_executor(None, results_import.parse, data, name)
        if not out.get("ok"):
            return ivv_json(out, status=400)
        self.impact_import = out
        try:
            self.impact_file.parent.mkdir(parents=True, exist_ok=True)
            self.impact_file.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass                                 # even if it cannot be saved, show it on this screen (it can be uploaded again next time)
        return ivv_json(out)

    async def impact_clear(self, request: web.Request) -> web.StreamResponse:
        """Clears the imported result and returns to the stored record (scenarios.js)."""
        self.impact_import = None
        self.impact_file.unlink(missing_ok=True)
        return ivv_json({"import": None})

    async def node_seat(self, request: web.Request) -> web.StreamResponse:
        """Shell seat card: adds real commands and the last result per path to the seats content of explain.yaml. None if there is no seat."""
        node = request.match_info["node"]
        if node not in self.model.bindings:
            return web.json_response({"error": "Unknown container"}, status=404)
        explain = self.model.explain
        seat = (explain.get("seats") or {}).get(node)
        if not seat:
            return web.json_response({"seat": None})
        banner_cmds = netcmds.screen_commands(self.banner.commands(node)) if self.banner else []
        view = seats.seat_view(node, seat, self.model.policy["flows"], explain.get("flows") or {},
                               self.model.bindings, self.container_tools(node), banner_cmds, self.conn_rows(node))
        return web.json_response({"seat": view})

    _tools_cache: dict[str, set] = {}

    def container_tools(self, node: str) -> set:
        """Network tools inside the container. Asked once and kept (the image does not change)."""
        if node not in self._tools_cache:
            rc, out = run_cmd(["docker", "exec", node, "sh", "-c", netcmds.PROBE])
            self._tools_cache[node] = netcmds.tools_from(out) if rc == 0 else set()
        return self._tools_cache[node]

    def net_commands(self, node: str) -> list[dict]:
        """Address, route, neighbour, gateway, TTL, hop and port check commands. Only tools present in the container, with real addresses."""
        b = self.model.bindings.get(node, {})
        me = {"ip": b.get("ip"), "gateway": b.get("gateway"), "ifname": b.get("ifname")}
        flows = [f for f in self.model.policy["flows"] if f.get("scope") != "nos3" and node in (f["src"], f["dst"])]
        peers = []
        for p in netcmds.pick_peers(node, flows):
            peers.append({"label": self.model.label(p["node"]), "ip": self.model.bindings.get(p["node"], {}).get("ip"),
                          "port": p["port"], "expect": p["expect"]})
        peers = [p for p in peers if p["ip"] and p["expect"] == "allow"]   # do not reveal peers that should be blocked
        if not peers:
            peers = self.sample_peers(node)   # show nodes without allowed flows (e.g. the attacker host) with real addresses too
        return netcmds.net_commands(me, peers, self.container_tools(node))

    def sample_peers(self, node: str) -> list[dict]:
        """Example peer for a node without allowed flows: one real container in the same zone (reachable without a firewall).
        The port is that of an allowed flow the peer receives (443 if none). Ready to paste and run."""
        my_zone = self.model.node_by_id.get(node, {}).get("zone")
        port_for = {}
        for f in self.model.policy["flows"]:
            if f["expect"] == "allow" and f.get("scope") != "nos3":
                port_for.setdefault(f["dst"], f["port"])
        for n in self.model.topo["nodes"]:
            nid = n["id"]
            if (nid != node and nid in self.model.bindings and n.get("role") in ("host", "server")
                    and n.get("zone") == my_zone):
                return [{"label": self.model.label(nid), "ip": self.model.bindings[nid]["ip"],
                         "port": port_for.get(nid, 443), "expect": "allow"}]
        return []

    async def node_state(self, request: web.Request) -> web.StreamResponse:
        node = request.match_info["node"]
        if node not in self.model.node_by_id:
            return web.json_response({"error": "Unknown node"}, status=404)
        snap = self.hub.traffic.snapshot(node)
        snap["flows"] = [dict(f, result=self.flow_results.get(f["id"])) for f in self.model.policy["flows"]
                         if node in (f["src"], f["dst"])]
        snap["conns"] = self.conn_rows(node)
        return web.json_response(snap)

    def conn_rows(self, node: str) -> list[dict]:
        """Outgoing connections of this node and their results (as seen from observation points and drop records). The receiver is also given as a node ID,
        and each connection gets the five result fields (fields: result, location, flow, evidence, meaning)."""
        ip = self.model.bindings.get(node, {}).get("ip")
        rows = self.hub.conns.rows(ip, self.hub.latest_t) if ip else []
        for r in rows:
            r["dst"] = self.model.node_of(r["dst_ip"])
            r["src"] = node   # everything in this list is an outgoing connection of this node → flow matching can narrow by source
        return result.attach_fields(rows, self.model.result_flows, self.model.result_labels,
                                    self.model.ip_bindings)

    async def packet_detail(self, request: web.Request) -> web.StreamResponse:
        pid = int(request.match_info["pid"])
        if pid in self.hub.drop_layers:
            return web.json_response({"id": pid, "layers": self.hub.drop_layers[pid],
                                      "hex": ["(Firewall drop record. The dropped frame is in the pcap at the same time)"]})
        raw = self.hub.raw.get(pid)
        if raw is None:
            return web.json_response({"error": "Packet deleted after the buffer limit was exceeded"}, status=404)
        d = dissect.dissect(raw)
        layers = [{"name": layer["name"], "fields": [[str(k), str(v)] for k, v in layer["fields"]]}
                  for layer in d["layers"]]
        return web.json_response({"id": pid, "layers": layers, "hex": dissect.hexdump(raw)})

    # -------------------------------------------------------------- flows

    def _flow_result(self, f: dict, status: str, seconds: float, output: str) -> dict:
        r = {"id": f["id"], "status": status, "seconds": round(seconds, 3), "output": output[-160:],
             "at": time.strftime("%H:%M:%S")}
        self.flow_results[f["id"]] = r
        return r

    def satellite_elevation(self) -> tuple[float, float] | None:
        """(current elevation, mask angle). None for a run folder without a space segment."""
        sc = space.load_json(self.runtime / "scenario.json") if self.ot_sim else None
        if not sc:
            return None
        return self.ot_sim.elevation_now(sc), self.ot_sim.horizon_mask(sc)

    def judge_nos3_flow(self, f: dict) -> tuple[str, str]:
        """NOS3 flows cannot send flow probes (real NOS3 traffic), so the result is whether they were seen recently at an observation point."""
        snap = self.hub.link.snapshot() if self.hub.link else {"up": [], "down": []}
        hops = [h for h in snap["up"] + snap["down"] if h["flow"] == f["id"]]
        seen = [h for h in hops if h["age"] is not None and h["age"] <= NOS3_SEEN_WINDOW_S]
        if seen:
            where = ", ".join(f"{SITE_LABEL.get(h['site'], h['site'])} ({h['count']})" for h in seen)
            return "PASS", f"Observed in the last {NOS3_SEEN_WINDOW_S} s: {where}"
        return "FAIL", f"No observation point record in the last {NOS3_SEEN_WINDOW_S} s (during a pass, turn on telemetry output and send again)"

    async def run_flow(self, f: dict) -> dict:
        """Sends one flow and gives the result. An allowed flow is PASS if it succeeds, a blocked flow if it fails.
        Space flows are sent only when the satellite is visible (otherwise SKIP); NOS3 flows get their result from observation-point counts."""
        scope = f.get("scope")
        if scope in ("space-pass", "nos3"):
            sky = self.satellite_elevation()
            if sky and sky[0] < sky[1] + SPACE_MARGIN_DEG and scope == "space-pass":
                r = self._flow_result(f, "SKIP", 0, f"No result: the satellite is out of view (elevation {sky[0]:.1f}°, mask angle {sky[1]:g}°)")
                await self.hub.broadcast({"type": "flow", "result": r})
                return r
            if scope == "nos3":
                status, text = self.judge_nos3_flow(f)
                if status == "FAIL" and sky and sky[0] < sky[1] + SPACE_MARGIN_DEG:
                    status, text = "SKIP", f"The satellite is out of view and there is no recent observation (elevation {sky[0]:.1f}°)"
                r = self._flow_result(f, status, 0, text)
                await self.hub.broadcast({"type": "flow", "result": r})
                return r
        ip = self.model.bindings[f["dst"]]["ip"]
        cmd, want = self.flows.flow_cmd("docker", f, ip)
        t0 = time.monotonic()
        proc = await asyncio.create_subprocess_exec("docker", "exec", f["src"], "sh", "-c", cmd,
                                                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), FLOW_TIMEOUT_S)
            rc = proc.returncode
        except asyncio.TimeoutError:
            proc.kill()
            out, rc = b"(timeout)", TIMEOUT_RC
        text = out.decode(errors="replace").strip()
        if f["expect"] == "allow":
            ok = rc == 0 and want in text
        else:
            ok = rc != 0
        r = self._flow_result(f, "PASS" if ok else "FAIL", time.monotonic() - t0, text)
        await self.hub.broadcast({"type": "flow", "result": r})
        return r

    async def flow_one(self, request: web.Request) -> web.StreamResponse:
        fid = request.match_info["fid"]
        f = next((x for x in self.model.policy["flows"] if x["id"] == fid), None)
        if not f:
            return web.json_response({"error": "Unknown flow"}, status=404)
        return web.json_response(await self.run_flow(f))

    async def flow_all(self, request: web.Request) -> web.StreamResponse:
        res = [await self.run_flow(f) for f in self.model.policy["flows"]]
        return web.json_response({"results": res, "passed": sum(r["status"] == "PASS" for r in res), "total": len(res)})

    async def _run_counted(self, f: dict) -> None:
        r = await self.run_flow(f)
        self.loop_state["sent"] += 1
        self.loop_state["ok" if r["status"] == "PASS" else "fail"] += 1

    async def _traffic_loop(self, interval: float) -> None:
        # normal business traffic: only allowed flows are repeated in turn. Connections that should be blocked (attack attempts) are sent by the user from the shell
        allow = [f for f in self.model.policy["flows"] if f["expect"] == "allow"]
        try:
            while allow:
                for f in allow:
                    await self._run_counted(f)
                    await asyncio.sleep(interval)
        finally:
            self.loop_state["running"] = False

    async def loop_ctl(self, request: web.Request) -> web.StreamResponse:
        body = await request.json() if request.can_read_body else {}
        action = request.match_info["action"]
        loop_active = self.loop_task is not None and not self.loop_task.done()
        if action == "start" and not loop_active:
            interval = float(body.get("interval", 1.5))
            self.loop_state.update(running=True, sent=0, ok=0, fail=0)
            self.loop_task = asyncio.create_task(self._traffic_loop(interval))
        elif action == "stop" and self.loop_task:
            self.loop_task.cancel()
        return web.json_response(self.loop_state)

    # -------------------------------------------------------------- simulation

    async def sim_ctl(self, request: web.Request) -> web.StreamResponse:
        action = request.match_info["action"]
        if action == "start":
            # set the marker before the first await so a second request arriving almost at once cannot start another
            if self.sim_starting:
                return web.json_response({"error": "Already starting"}, status=409)
            self.sim_starting = True
            try:
                return await self.sim_start(request)
            finally:
                self.sim_starting = False
        if action == "stop":
            rc, _ = run_cmd(["pkill", "-f", f"opp_run.*--result-dir={self.live}/results"])
            return web.json_response({"stopped": rc == 0})
        return web.json_response({"error": "start|stop"}, status=400)

    sim_starting = False

    async def sim_start(self, request: web.Request) -> web.StreamResponse:
        _, sims = run_cmd(["pgrep", "-f", f"opp_run.*{self.args.live}"])
        if sims.strip():
            return web.json_response({"error": "A simulation is already running"}, status=409)
        ui = (await request.json()).get("ui", "Cmdenv") if request.can_read_body else "Cmdenv"
        if ui not in SIM_UIS:   # request values are never put into the command as is
            return web.json_response({"error": f"ui must be one of {'|'.join(SIM_UIS)}"}, status=400)
        states, wired = await asyncio.to_thread(self.net_state)
        reason = self.sim_block_reason(states, wired)   # report first what run.sh would refuse
        if reason:
            return web.json_response({"error": reason}, status=409)
        log_path = self.live / "logs" / f"sim-web-{ui.lower()}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w") as log:   # the child inherits the file, so it can be closed here
            proc = subprocess.Popen([str(self.live / "scripts" / "run.sh"), "sim", ui], stdout=log,
                                    stderr=subprocess.STDOUT, start_new_session=True)
        # if the pre-check refuses, it stops within a few seconds. Wait without blocking the event loop and return the reason
        deadline = time.monotonic() + SIM_START_WAIT_S
        while (rc := proc.poll()) is None and time.monotonic() < deadline:
            await asyncio.sleep(0.1)
        if rc:
            lines = [ln.strip() for ln in log_path.read_text(errors="replace").splitlines() if ln.strip()]
            return web.json_response(
                {"error": f"Could not start. The start script stopped: {lines[-1] if lines else '(no log)'}"}, status=409)
        return web.json_response({"started": ui})

    # -------------------------------------------------------------- Scenario tab

    async def ivv_state(self, request: web.Request) -> web.StreamResponse:
        self._reap_ivv_runner()   # reap own runners that finished before looking at the progress marker (and pick_source)
        view = request.query.get("view") or "operator"
        if view not in IVV_VIEWS:   # judge_all raises on unknown views, so filter first
            return ivv_json({"error": f"view must be one of {'|'.join(IVV_VIEWS)}"}, status=400)
        try:
            defs = testdef.load_all(self.ivv_dir)
        except testdef.TestDefError as e:
            return ivv_json({"available": True, "tests": [], "error": str(e)})
        if not defs:
            return ivv_json({"available": True, "tests": [], "error": None, "source": "none",
                                      "message": "No test definitions (ivv/tests)."})
        hub = self.hub
        results = hub.results
        tests = [{"id": i, "title": d.title, "baseline": d.baseline,
                  "has_bundle": bundle.latest(results, i, testdef.schedule_key(d)) is not None}
                 for i, d in sorted(defs.items())]
        status, marker = bundle.marker_status(self.runtime)
        stale = marker if status == "stale" else None   # a stopped progress marker is not in a pass, and the screen is told why
        if status != "live":
            marker = None
        test = request.query.get("test")
        if not test:
            test = marker["test"] if marker and marker.get("test") in defs else tests[0]["id"]
        td = defs.get(test)
        if td is None:
            return ivv_json({"error": f"Not in the test definitions: {test}"}, status=400)
        run_dir = hub.run_dir
        source, data = ivv_view.pick_source(test, run_dir, results, self.runtime, td)
        if source == "live" and hub.link is None:
            # if the pass observations cannot be read, fall back to the bundle or empty state as if there were no progress marker
            source, data = ivv_view.pick_source(test, run_dir, results, self.runtime / "no progress marker", td)
        now_sim = 0
        if source == "live":
            decode = lambda log, pk: chain.decode_reports(log, nos3_link.dictionary(), pk)  # noqa: E731
            try:
                now_sim = hub.link.now
                # during a pass the on-board processing record is not read (no events = not read). Status reports are counted so far
                record = ivv_view.live_record(td, hub.link, decode, data["aos_sim"], data["los_sim"], data["tm_on_sim"],
                                              now=now_sim)
                data = {"active": data, "record": record}
            except (OSError, ValueError, KeyError, TypeError):   # a broken progress marker or observation counts as absent
                now_sim = 0
                source, data = ivv_view.pick_source(test, run_dir, results, self.runtime / "no progress marker", td)
        base = None
        if td.baseline:
            folder = None
            if source == "bundle":   # baseline bundle that produced the bundle's verdict (newest if absent)
                recorded = (data.get("manifest") or {}).get("baseline_run")
                if isinstance(recorded, str) and recorded and Path(recorded).name == recorded:
                    cand = results / recorded / "evidence" / td.baseline
                    folder = cand if (cand / "manifest.json").exists() else None
            folder = folder or bundle.latest(results, td.baseline, testdef.schedule_key(td))
            try:
                base = bundle.read(folder) if folder else None
            except (OSError, ValueError, KeyError, TypeError):   # a broken baseline bundle counts as absent
                base = None
        dt, profile, ledger_read = self.ivv_ledger(td.approved)
        body = ivv_view.payload(td, view, source, data, base, now_sim, tests, run=run_dir.name if run_dir else None,
                                settings=self.ivv_settings(), profile=profile, dt=dt, ledger_read=ledger_read,
                                last=bundle.read_last(self.runtime))
        if status == "stale":
            body["message"] = bundle.stale_text(stale)
        body["clock0"] = self.ivv_clock0(source, data, run_dir)
        return ivv_json(body)

    def ivv_ledger_read(self, approved: dict) -> tuple[dict, dict | None]:
        """Reads (release mismatch table, approved mission profile) from the business DB. Management path (docker exec psql), select only."""
        def db(node: str, sql: str):
            try:
                return dbview.query(node, sql)
            except dbview.DbError:
                return None
        points = self.model.explain.get("acceptance") or []
        return (ledger.dt_box(acceptance.check, points, ledger.reader(db, approved)),
                ledger.profile(db, approved.get("profile")))

    def ivv_ledger(self, approved: dict) -> tuple[dict | None, dict | None, bool]:
        """Last read (release mismatch table, approved mission profile, whether it was ever read). The Scenario tab asks every 2 s, but
        the DB is read only every LEDGER_TTL_S, and in the background: this request gets the previous value (not read yet on the first), later requests get the new value."""
        cache = self.__dict__.setdefault("ivv_ledger_cache", {})
        key = tuple(sorted((k, str(v)) for k, v in (approved or {}).items()))
        entry = cache.setdefault(key, {"at": None, "value": (None, None), "read": False, "busy": False})
        known = (*entry["value"], entry["read"])
        if not entry["busy"] and (entry["at"] is None or time.monotonic() - entry["at"] >= LEDGER_TTL_S):
            entry["busy"] = True

            def work():
                try:
                    entry["value"] = self.ivv_ledger_read(dict(approved or {}))
                    entry["read"] = True
                except Exception:   # if the read fails, keep the previous value (on the first read it stays as not read)
                    traceback.print_exc()
                finally:
                    entry["at"] = time.monotonic()
                    entry["busy"] = False
            asyncio.get_running_loop().run_in_executor(None, work)
        return known

    def ivv_settings(self) -> dict | None:
        """Result of the last [Read settings] (runtime/ivv/settings.json). None if missing or broken."""
        try:
            v = json.loads((self.runtime / "ivv" / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return v if isinstance(v, dict) else None

    async def ivv_read_settings(self, request: web.Request) -> web.StreamResponse:
        """Reads the pointing azimuth offset from the flight dynamics container and keeps it. It only reads, so it is not blocked while a test runs."""
        bias = await asyncio.get_running_loop().run_in_executor(None, equip.read_bias, run_cmd)
        body = {"read_unix": time.time(), "pointing_bias_deg": bias}   # null if it cannot be read. Not 0
        path = self.runtime / "ivv" / "settings.json"
        tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        except OSError:
            tmp.unlink(missing_ok=True)
            return ivv_json({"error": "Could not save the settings record"}, status=500)
        return ivv_json(body)

    def ivv_clock0(self, source: str, data: dict | None, run_dir: Path | None) -> float | None:
        """Wall clock (unix seconds) at simulation second 0 of the run the shown record belongs to. None if unknown. Same rule as space.scenario_time_at.

        For a bundle, the clock0_unix written by the runner comes first. Without it, a bundle of the current run uses the runtime scenario (the run folder's
        scenario record is created when the run ends), and a bundle of a past run uses that run folder's scenario."""
        try:
            if source == "live":
                shown, sc = run_dir, space.load_json(self.runtime / "scenario.json")
            elif source == "bundle":
                c0 = (data.get("manifest") or {}).get("clock0_unix")
                if isinstance(c0, (int, float)) and not isinstance(c0, bool) and math.isfinite(c0):
                    return float(c0)
                shown = Path(data["folder"]).parent.parent
                current = run_dir is not None and shown.resolve() == Path(run_dir).resolve()
                sc = space.load_json((self.runtime if current else shown) / "scenario.json")
            else:
                return None
            if not sc:
                return None
            if sc.get("clock0_unix"):
                return float(sc["clock0_unix"])
            start = self.run_starts.get(shown)
            if start is None and shown is not None and (start := space.run_start(shown)) is not None:
                self.run_starts[shown] = start
            return float(sc["epoch"]) + start if start is not None else None
        except (OSError, ValueError, TypeError, KeyError):
            return None

    async def ivv_run(self, request: web.Request) -> web.StreamResponse:
        test = request.match_info["test"]
        try:
            defs = testdef.load_all(self.ivv_dir)
        except testdef.TestDefError as e:
            return ivv_json({"error": str(e)}, status=400)
        if test not in defs:   # pass to the runner only the numbers present in the test definition folder
            return ivv_json({"error": f"Not in the test definitions: {test}"}, status=400)
        running = self._reap_ivv_runner()   # reap first: so an own runner that finished does not look alive
        status, marker = bundle.marker_status(self.runtime)
        if status == "stale":
            return ivv_json({"error": bundle.stale_text(marker)}, status=409)
        if status == "live" or running:   # running blocks repeated clicks before the progress marker appears
            return ivv_json({"error": "Another judgment test is running"}, status=409)
        if not IVV_RUNNER.exists():
            return ivv_json({"error": "The test runner is not available yet"}, status=503)
        log_path = self.live / "logs" / f"ivv-{test}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        # pass the run folder and runtime the console sees: so the runner does not touch another run's orbit time or pointing azimuth offset
        env = {**os.environ, "LIVE_RUNTIME": str(self.runtime)}
        with log_path.open("a") as log:   # keep the previous run's log. The child inherits the file, so it can be closed here
            self.ivv_proc = subprocess.Popen([sys.executable, str(IVV_RUNNER), test, "--live", str(self.live)],
                                             stdout=log, stderr=subprocess.STDOUT, env=env, start_new_session=True)
        return ivv_json({"started": test})

    # -------------------------------------------------------------- pcap (Wireshark)

    async def pcap_file(self, request: web.Request) -> web.StreamResponse:
        site = request.match_info["site"]
        run_dir = self.hub.latest()
        if not run_dir:
            return web.Response(status=404, text="No run")
        if site == "all":
            data = merge_pcaps([run_dir / f for f in SITES.values()])
        elif site in SITES:
            data = (run_dir / SITES[site]).read_bytes()
        else:
            return web.Response(status=404)
        return web.Response(body=data, content_type="application/vnd.tcpdump.pcap",
                            headers={"Content-Disposition": f'attachment; filename="{run_dir.name}-{site}.pcap"'})

    async def pcap_live(self, request: web.Request) -> web.StreamResponse:
        """Live stream for a Wireshark pipe: curl.exe -sN URL | Wireshark.exe -k -i -"""
        site = request.match_info["site"]
        if site not in SITES:
            return web.Response(status=404)
        resp = web.StreamResponse(headers={"Content-Type": "application/vnd.tcpdump.pcap"})
        await resp.prepare(request)
        run_dir = self.hub.latest()
        path = run_dir / SITES[site]
        while not path.exists() or path.stat().st_size < PCAP_HEADER_LEN:
            await asyncio.sleep(0.5)
        with path.open("rb") as fh:
            await resp.write(fh.read(PCAP_HEADER_LEN))
            off = fh.seek(0, os.SEEK_END)  # only packets arriving from now on
            while True:
                fh.seek(off)
                chunk = fh.read()
                whole = complete_records_len(chunk)  # send while keeping record boundaries
                if whole:
                    await resp.write(chunk[:whole])
                    off += whole
                await asyncio.sleep(0.2)

    # -------------------------------------------------------------- websocket

    async def ws_packets(self, request: web.Request) -> web.StreamResponse:
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        # right after start, catching up per observation point mixes the order, so re-sort by time
        backlog = sorted(list(self.hub.ring)[-BACKLOG:], key=lambda p: p["t"])
        hello = {"type": "hello", "run": self.hub.run_dir.name if self.hub.run_dir else None, "backlog": backlog}
        await ws.send_str(json.dumps(hello, ensure_ascii=False))
        self.hub.clients.add(ws)
        try:
            async for _ in ws:
                pass
        finally:
            self.hub.clients.discard(ws)
        return ws

    def shell_script(self, node: str) -> str:
        """Shows the node banner, then switches to the container shell. The prompt contains the node ID and IP."""
        ip = self.model.bindings[node]["ip"]
        banner = self.live / "tools" / "node_banner.py"
        prompt = f"[{node} {ip}] \\w # "
        return (f"python3 {shlex.quote(str(banner))} {shlex.quote(node)}; "
                f"exec docker exec -it -e PS1={shlex.quote(prompt)} {shlex.quote(node)} sh")

    async def ws_shell(self, request: web.Request) -> web.StreamResponse:
        node = request.match_info["node"]
        if node not in self.model.bindings:
            return web.Response(status=404, text="Unknown node")
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        master, slave = pty.openpty()
        proc = await asyncio.create_subprocess_exec("bash", "-c", self.shell_script(node),
                                                    stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
        os.close(slave)
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()

        def readable():
            try:
                data = os.read(master, 65536)
            except OSError:
                data = b""
            queue.put_nowait(data)
        loop.add_reader(master, readable)

        async def pump():   # shell output → browser. Empty data means the shell ended
            while True:
                data = await queue.get()
                if not data:
                    await ws.close()
                    return
                await ws.send_bytes(data)
        pump_task = asyncio.create_task(pump())
        try:
            async for msg in ws:
                if msg.type == WSMsgType.TEXT:
                    handle_shell_message(master, json.loads(msg.data))
        finally:
            loop.remove_reader(master)
            pump_task.cancel()
            if proc.returncode is None:
                proc.terminate()
            os.close(master)
        return ws


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--live", default="live_ot", help="Run folder (relative to the repository). The console.yaml in it is read")
    ap.add_argument("--sot", help="SoT folder (default: sot in console.yaml)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--token", help="Fixed token (default: environment variable CONSOLE_TOKEN; without it, a new token at every start)")
    ap.add_argument("--dev", action="store_true",
                    help="Work preview: open pages reload themselves when screen files change (used by console/preview.sh)")
    args = ap.parse_args()
    app_state = App(args)
    # results workbook upload (time-series sheets exceed the default 1 MB). Raised because this is a local console.
    app = web.Application(middlewares=[app_state.auth], client_max_size=64 * 1024 * 1024)
    app.add_routes([
        web.get("/", app_state.index),
        web.get("/api/model", app_state.model_json),
        web.get("/api/status", app_state.status),
        web.get("/api/space", app_state.space_state),
        web.post("/api/space/next-pass", app_state.space_skip),
        web.get("/api/nos3", app_state.nos3_state),
        web.post("/api/nos3/action", app_state.nos3_action),
        web.get("/api/nos3/trends", app_state.nos3_trends),
        web.get("/api/node/{node}", app_state.node_state),
        web.get("/api/node/{node}/commands", app_state.node_commands),
        web.get("/api/node/{node}/seat", app_state.node_seat),
        web.get("/api/packet/{pid}", app_state.packet_detail),
        web.get("/api/db", app_state.db_list),
        web.get("/api/db/trace", app_state.db_trace),
        web.get("/api/db/erd", app_state.db_erd),
        web.post("/api/db/seed", app_state.db_seed),
        web.get("/api/db/{node}/{table}", app_state.db_rows),
        web.post("/api/flow/{fid}", app_state.flow_one),
        web.post("/api/flows/all", app_state.flow_all),
        web.post("/api/loop/{action}", app_state.loop_ctl),
        web.post("/api/sim/{action}", app_state.sim_ctl),
        web.get("/api/ivv", app_state.ivv_state),
        web.get("/api/wiki", app_state.wiki_list),
        web.get("/api/wiki/{name}", app_state.wiki_page),
        web.get("/api/attack-flow", app_state.attack_flows),
        web.get("/api/attack-flow/{name}", app_state.attack_flow_file),
        web.get("/api/impact", app_state.impact_get),
        web.post("/api/impact/import", app_state.impact_upload),
        web.post("/api/impact/clear", app_state.impact_clear),
        web.post("/api/ivv/run/{test}", app_state.ivv_run),
        web.post("/api/ivv/read-settings", app_state.ivv_read_settings),
        web.get("/pcap/{site}.pcap", app_state.pcap_file),
        web.get("/pcap/{site}/live", app_state.pcap_live),
        web.get("/ws/packets", app_state.ws_packets),
        web.get("/ws/shell/{node}", app_state.ws_shell),
        web.static("/static", HERE / "static"),
    ])
    if app_state.dev:
        app.add_routes([web.get("/api/dev/stamp", app_state.dev_stamp)])

    async def start_tailers(app):
        for site in SITES:
            app[f"tail_{site}"] = asyncio.create_task(app_state.hub.tail(site))
        app["tail_drops"] = asyncio.create_task(app_state.hub.tail_drops())
    app.on_startup.append(start_tailers)

    async def stop_background(app):   # stop the endless pcap following, drop log and continuous traffic, and close the open page connections
        tasks = [app[k] for k in list(app) if isinstance(k, str) and k.startswith("tail_")]
        if app_state.loop_task:
            tasks.append(app_state.loop_task)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for ws in list(app_state.hub.clients):
            await ws.close()
    app.on_shutdown.append(stop_background)
    where = f"{args.live}, {app_state.model.sot.relative_to(REPO)}"
    print(f"Web console ({where}): http://localhost:{args.port}/?token={app_state.token}", flush=True)
    web.run_app(app, host=args.host, port=args.port, print=None, shutdown_timeout=SHUTDOWN_TIMEOUT_S)
    return 0


if __name__ == "__main__":
    sys.exit(main())

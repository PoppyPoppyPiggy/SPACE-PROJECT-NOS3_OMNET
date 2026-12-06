#!/usr/bin/env python3
"""Digital twin web console.

    python3 console/server.py --live live_ot     # 실행하면 http://localhost:8080/?token=… 주소를 출력한다

실행 폴더(--live)의 console.yaml이 관측점(pcap), 원본(SoT), 방화벽 차단 로그를 정한다.

한 화면에서 하는 일
- 토폴로지(원본 SoT와 같은 배치)와 실시간 링크 활동(HTTP 파랑, PostgreSQL 초록, OT·우주 보라)
- 패킷 목록과 계층별 상세·16진수(INET 라우터·방화벽 pcap 실시간 해석, 흐름 ID 표시)
- 방화벽 차단 이벤트(DtFirewall *-drops.csv 실시간, 패킷 목록에 빨간 행으로 섞인다)
- 업무 흐름 실행(한 개, 전체, 연속), 결과. 차단 흐름(expect: deny)은 막혀야 통과
- 노드별 브라우저 셸(컨테이너 안 실제 셸, xterm.js)
- Wireshark: 실행별 pcap 내려받기, 실시간 스트림(파이프), Decode-As 설정

보안: 127.0.0.1에만 열고, 실행할 때마다 새로 만드는 토큰이 있어야 API·셸에 접근한다. 웹소켓은 Origin도 확인한다.
브라우저의 다른 웹페이지가 localhost로 셸을 여는 것을 막기 위해서다.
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
sys.path.insert(0, str(REPO))   # ivv 꾸러미(판정 시험)
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tools" / "gen"))
import conns  # noqa: E402
import result  # noqa: E402  conns 증거 위에 결과 다섯 칸을 조립한다
import dissect  # noqa: E402
import nos3_link  # noqa: E402
import netcmds  # noqa: E402
import satstatus  # noqa: E402
import dbview  # noqa: E402
import sot_to_omnet  # noqa: E402  Qtenv 화면과 같은 배치(canvas_layout)를 쓴다
import space  # noqa: E402
import seats  # noqa: E402  셸 자리 카드
import ivv_view  # noqa: E402  시나리오 탭 화면 데이터
import wiki  # noqa: E402  위키 탭 문서
import attackflow  # noqa: E402  시나리오 탭의 Attack Flow(빌더 파일)
import acceptance  # noqa: E402  인수 점검(해시값 대조)
import results_import  # noqa: E402  사용자가 올린 결과 워크북을 읽어 임무 영향 측정값·요구사항 점검으로
from ivv import bundle, chain, equip, ledger, testdef  # noqa: E402
from ivv.run import sim_time_limit  # noqa: E402  시뮬레이션 시간 한도는 실행기와 같은 읽기로 읽는다

SITES: dict[str, str] = {}       # 관측점 키 → pcap 파일 이름(console.yaml에서 채운다)
SITE_LABEL: dict[str, str] = {}  # 관측점 키 → 화면 이름
WIKI = REPO / "docs" / "wiki"                              # 위키 탭이 보여 주는 Markdown 문서
FLOWS = WIKI / "attack-flow"                               # 시나리오 탭이 그리는 Attack Flow Builder 파일(.afb)과 곁 파일
IVV_RUNNER = REPO / "ivv" / "run.py"                       # 판정 시험 실행기(없으면 /api/ivv/run이 503)
LIVE_COMMAND_LOG = 500   # 실시간 NOS3 집계가 기억할 명령 수. 시나리오 탭이 교신 하나의 명령을 모두 잇는다(화면 기본은 30)
ivv_json = functools.partial(web.json_response, dumps=functools.partial(json.dumps, ensure_ascii=False))   # 한글을 그대로 낸다
IVV_VIEWS = ("developer", "operator", "analyst")           # /api/ivv가 받는 관점
SIM_UIS = ("Cmdenv", "Qtenv")   # /api/sim/start가 받는 실행 화면
SIM_START_WAIT_S = 3.0   # 시작 스크립트가 이 시간 안에 비정상 종료하면 까닭을 화면에 알린다
# 웹 콘솔에서 부를 수 있는 NOS3 명령(nos3.sh 인자). 요청 값을 명령에 그대로 넣지 않는다
NOS3_ACTIONS = {
    "noop": ("send", "CFS_RADIO TO_NOOP"),      # 대역 내 명령 경로(임무관제(MCS) → 망 트윈 관제망 → COSMOS 중계)로 NOOP 하나
    "enable_tm": ("send-tm-on",),               # 대역 내 명령 경로로 cFS 무선 텔레메트리 켜기
    "cosmos_status": ("status",),               # COSMOS RADIO 인터페이스 집계·패킷별 수
    "sync": ("sync",),                          # NOS3(42)와 우리 궤도의 시각 차·위치 차
}
NOS3_ACTION_TIMEOUT_S = 90
SHUTDOWN_TIMEOUT_S = 3    # 끌 때 남은 요청(실시간 pcap 스트림 등)을 기다리는 시간
SIM_IDLE_S = 10           # 시뮬레이션이 돌고 있는데 이만큼 새 pcap 기록이 없으면 멈춘 것으로 본다
NOS3_SEEN_WINDOW_S = 120  # NOS3 흐름: 이 안(시뮬레이션 초)에 관측점에서 보였으면 통과
ADD_ERRORS_SHOWN = 3      # 패킷 처리 예외를 터미널에 자세히(traceback) 남기는 수
LEDGER_TTL_S = 15           # 시나리오 탭이 업무 DB의 해시값과 승인 프로파일을 다시 읽는 간격(초)
SPACE_MARGIN_DEG = 1      # 우주 흐름: 앙각이 차폐각 + 이만큼 위일 때만 보낸다(flows.py와 같다)
ANTENNA_BEAM_HALF_DEG = 3.2   # 안테나가 위성에서 이만큼 넘게 벗어나면 빔 밖(DtAntennaMount.ned pointingTolerance 기본값)
NOS3_OUTPUT_MAX = 4000
PORT_PROTOS = ("tcp", "udp", "http", "pg", "ccsds", "modbus", "acu", "nos3")   # 포트가 있는 프로토콜. 흐름 ID를 붙인다
ICMP_INFO = {8: "ping request", 0: "ping reply"}
DROP_PROTO_NAME = {"6": "TCP", "17": "UDP", "1": "ICMP"}               # 차단 로그의 IP 프로토콜 번호

PCAP_HEADER_LEN = 24
PCAP_RECORD_HEADER_LEN = 16
PCAP_MAGIC_LE = (0xA1B2C3D4, 0xA1B23C4D)   # 리틀 엔디언으로 읽어 이 값이면 리틀 엔디언 파일(마이크로초·나노초)

RING_SIZE = 4000      # 기억하는 최근 패킷 수. 상세·16진수는 이 안에서만 볼 수 있다
DEDUP_MAX = 8000      # 같은 패킷 찾기용 키가 이보다 많아지면
DEDUP_TRIM = 2000     # 오래된 키부터 이만큼 버린다
CATCH_UP_YIELD = 200  # pcap 기록을 이만큼 읽을 때마다 이벤트 루프에 양보한다
BACKLOG = 400         # 새로 연결한 화면에 먼저 보내는 패킷 수
FLOW_TIMEOUT_S = 25   # 흐름 하나를 기다리는 시간. 차단 흐름은 보통 여기까지 기다린다
TIMEOUT_RC = 124      # 시간 초과를 나타내는 종료 코드(timeout 명령과 같다)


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


DEV_SCRIPT = '<script type="module" src="/static/dev_reload.js"></script>'   # 작업 미리보기(--dev)에서만 화면에 싣는다


def static_stamp(folder: Path) -> str:
    """화면 파일들의 지문(파일 수와 가장 늦은 고친 때). 파일을 고치거나 지우면 달라진다. 작업 미리보기가 이것을 보고 다시 읽는다."""
    times = [f.stat().st_mtime_ns for f in Path(folder).rglob("*") if f.is_file()]
    return f"{len(times)}-{max(times, default=0)}"


def pick_token(given: str | None, env) -> str:
    """콘솔 토큰: --token, 없으면 환경 변수 CONSOLE_TOKEN, 그것도 없으면 실행할 때마다 새로 만든다.

    환경 변수는 작업 미리보기를 다시 띄울 때 앞의 토큰을 이어받는 길이다(명령줄과 파일에 토큰을 남기지 않는다)."""
    return given or env.get("CONSOLE_TOKEN") or secrets.token_urlsafe(18)


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def endpoint_node(ref: str) -> str:
    """'노드.인터페이스' → 노드."""
    return ref.split(".")[0]


def display_path(path: Path) -> str:
    """저장소 안이면 저장소 기준 상대 경로로 보인다."""
    return str(path.relative_to(REPO)) if path.is_relative_to(REPO) else str(path)


class Model:
    """원본(SoT)·생성물에서 읽는 정적 정보."""

    def __init__(self, sot: Path, live: Path, title: str = ""):
        self.sot, self.live, self.title = sot, live, title
        self.topo = read_yaml(sot / "topology.yaml")
        self.ipam = read_yaml(sot / "ipam.yaml")
        self.policy = read_yaml(sot / "policy.yaml")
        explain = sot / "explain.yaml"   # 쉬운 설명(Qtenv 툴팁과 같은 원천). 없으면 빈 것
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
        """두 노드 사이 최단 경로의 링크 ID들(화면에서 링크를 강조할 때 쓴다)."""
        key = (a, b)
        if key not in self._paths:
            try:
                p = nx.shortest_path(self.graph, a, b)
                self._paths[key] = [self.graph[u][v]["id"] for u, v in zip(p, p[1:])]
            except (nx.NetworkXException, KeyError):
                self._paths[key] = []
        return self._paths[key]

    def flow(self, src: str, dst: str, sport: int | None, dport: int | None) -> str | None:
        """정책 흐름 ID. 응답 방향이면 ID 뒤에 ↩를 붙인다."""
        f = self.flow_by_key.get((src, dst, dport))
        if f:
            return f
        r = self.flow_by_key.get((dst, src, sport))
        return f"{r}↩" if r else None

    @functools.cached_property
    def result_flows(self) -> list[dict]:
        """결과 칸이 쓸 흐름 목록: 정책 흐름에 표시 이름·종류(차단/허용)·의미를 더한 것.
        '의미'는 explain으로 미리 푼다 — 차단 흐름은 원칙 이름(principles[p].name), 허용은 why."""
        flows_ex = self.explain.get("flows", {})
        principles = self.explain.get("principles", {})
        return [{"id": f["id"], "src": f["src"], "dst": f["dst"], "proto": f["proto"], "port": f["port"],
                 "kind": "block" if f["expect"] == "deny" else "allow",
                 "src_label": self.label(f["src"]), "dst_label": self.label(f["dst"]),
                 "meaning": result.flow_meaning(flows_ex.get(f["id"]), principles, f["expect"] == "deny")}
                for f in self.policy["flows"]]

    @functools.cached_property
    def result_labels(self) -> dict:
        """결과 칸이 쓸 라벨: 방화벽을 포함한 노드 ID→이름, IP→노드 이름, 관측점 키→이름."""
        names = {nid: self.label(nid) for nid in self.node_by_id}
        ip = {e["ip"]: self.label(n) for n, e in self.bindings.items() if e.get("ip")}
        return {"fw": names, "ip": ip, "site": dict(SITE_LABEL)}

    @functools.cached_property
    def ip_bindings(self) -> dict:
        """결과 칸의 흐름 매칭이 쓸 노드→IP 맵."""
        return {n: e["ip"] for n, e in self.bindings.items() if e.get("ip")}

    @functools.cached_property
    def zone_names(self) -> dict[str, str]:
        """구역 ID → 화면 이름(예: gn-ctl → OT&E 클러스터 · L1 기본 제어). Qtenv 바닥판 이름과 같다.
        바닥판이 없는 구역은 '사이트 · L수준'으로 부른다."""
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
                "type": n.get("type"),   # DtFirewall과 DtGroundStation(지상국 안테나·RF)을 화면이 구분한다
                "realization": n.get("realization"), "function": n.get("function"),
                "ip": b.get("ip") or self._first_ip(n["id"]),
                "mac": b.get("mac"), "gateway": b.get("gateway"), "tap": b.get("tap"),
                "pos": self.layout["pos"].get(n["id"])}

    def _first_ip(self, node: str) -> str | None:
        return next((ip for ip, owner in self.ip_node.items() if owner == node), None)

    def _zone(self, node: str) -> str | None:
        return self.node_by_id.get(node, {}).get("zone")


def pcap_endian(header: bytes) -> str:
    """pcap 파일 머리의 매직 번호로 바이트 순서를 정한다(struct 형식 문자)."""
    return "<" if struct.unpack("<I", header[:4])[0] in PCAP_MAGIC_LE else ">"


def read_pcap_record(fh, endian: str) -> tuple[float, bytes] | None:
    """지금 위치에서 레코드 하나를 읽는다(시각 s, 프레임). 아직 다 쓰이지 않았으면 None."""
    rec = fh.read(PCAP_RECORD_HEADER_LEN)
    if len(rec) < PCAP_RECORD_HEADER_LEN:
        return None
    ts_s, ts_us, incl, _ = struct.unpack(endian + "IIII", rec)
    data = fh.read(incl)
    if len(data) < incl:
        return None
    return ts_s + ts_us / 1e6, data


def complete_records_len(chunk: bytes) -> int:
    """chunk 앞부분에서 끝까지 다 들어온 레코드들의 바이트 수(리틀 엔디언 pcap)."""
    pos = 0
    while pos + PCAP_RECORD_HEADER_LEN <= len(chunk):
        (incl,) = struct.unpack("<I", chunk[pos + 8:pos + 12])
        end = pos + PCAP_RECORD_HEADER_LEN + incl
        if end > len(chunk):
            break
        pos = end
    return pos


def merge_pcaps(paths: list[Path]) -> bytes:
    """여러 pcap을 시각 순서로 합친다(Wireshark에서 한 번에 열기용). 같은 패킷이 여러 관측점에 있으면 그대로 둔다."""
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
    """지난번에 읽은 곳부터 끝난 줄만 읽는다. 아직 줄바꿈이 오지 않은 마지막 조각은 다음에 읽는다."""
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
    """같은 IP 패킷을 알아보는 키(출발, 도착, IP ID, 프로토콜). ARP에는 IP ID가 없어 동작과 시각(ms)을 쓴다."""
    arp_time = round(t, 3) if d["proto"] == "arp" else None
    return (d.get("src"), d.get("dst"), d.get("ipid"), d.get("ipproto"), d.get("op"), arp_time)


def packet_info(d: dict, src: str | None, dst: str | None) -> str:
    """패킷 목록의 '내용' 칸."""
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
    """노드(컨테이너)별로 콘솔이 본 패킷을 센다: 프로토콜별 보낸·받은 수와 바이트, 상대 노드별 수."""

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
                pair = n["peers"].setdefault(peer, [0, 0])   # [보낸 수, 받은 수]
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
    """관측점 pcap들을 따라가며 패킷을 해석하고, 같은 IP 패킷은 한 번만 목록에 올린다.
    방화벽 차단 로그(*-drops.csv)도 따라가며 차단 이벤트를 같은 목록에 올린다."""

    def __init__(self, model: Model, results: Path, drops_glob: str | None = None,
                 link: nos3_link.LinkMonitor | None = None):
        self.model, self.results, self.drops_glob = model, results, drops_glob
        self.link = link                  # NOS3 연계 구간 집계(console.yaml에 nos3:가 있을 때)
        self.traffic = NodeTraffic()
        self.conns = conns.ConnLog()      # 노드의 발신 연결과 결과(셸 옆·노드 상세)
        self.pkt_conn: dict[int, tuple] = {}   # 패킷 ID → (연결 키, 보낸 쪽 패킷인가). 다음 관측점을 연결에 더할 때 쓴다
        self.site_t: dict[str, float] = {}   # 관측점마다 지금 실행 pcap에서 읽은 마지막 시각
        self.last_record_wall = 0.0       # 마지막으로 pcap 기록을 읽은 벽시계
        self.ring: collections.deque = collections.deque(maxlen=RING_SIZE)
        self.raw: dict[int, bytes] = {}
        self.drop_layers: dict[int, list] = {}
        self.drop_counts: dict[str, int] = {}
        self.by_key: dict[tuple, dict] = {}
        self.next_id = 1
        self.clients: set = set()
        self.run_dir: Path | None = None
        self.antenna: dict | None = None  # 마지막 ACU 응답(지향각과 위성 방향과의 차이). 위성 탭 하늘 지도에 그린다
        self.add_errors = 0               # 처리하다 예외가 난 패킷 수(앞의 몇 개만 터미널에 자세히 남긴다)

    @property
    def latest_t(self) -> float:
        """지금 실행에서 본 가장 늦은 pcap 시각(= 시뮬레이션 시각)."""
        return max(self.site_t.values(), default=0.0)

    def new_run(self) -> None:
        """새 실행이 시작되면 실행별 집계(NOS3 구간, 노드 트래픽, 발신 연결)를 비운다."""
        self.traffic = NodeTraffic()
        self.conns = conns.ConnLog()
        self.pkt_conn = {}
        self.antenna = None
        if self.link:
            self.link = nos3_link.LinkMonitor(self.link.spec, command_log=self.link.command_log)

    def antenna_state(self) -> dict | None:
        """마지막 ACU 응답과 그 뒤 지난 시뮬레이션 초(age). 시뮬레이션이 멈추면 age가 커진다."""
        if not self.antenna:
            return None
        a = dict(self.antenna)
        t = a.pop("t")
        return dict(a, age=round(self.latest_t - t, 1))

    def latest(self) -> Path | None:
        f = self.results / "LATEST"
        return Path(f.read_text().strip()) if f.exists() else None

    async def tail(self, site: str) -> None:
        """관측점 pcap 하나를 계속 따라 읽는다. 새 실행이 시작되면(LATEST가 바뀌면) 그 실행의 파일로 옮긴다."""
        current, fh, off, endian = None, None, 0, "<"
        caught_up = 0
        history_end = 0   # 파일을 열 때 이미 있던 끝. 그 앞은 집계만 하고 화면에 패킷마다 보내지 않는다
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
            live = off >= history_end   # 연 뒤에 새로 기록된 패킷인가
            off += PCAP_RECORD_HEADER_LEN + len(data)
            self.site_t[site] = max(self.site_t.get(site, 0.0), t)
            try:
                await self.add(site, t, data, live=live)
            except Exception:   # 패킷 하나 때문에 이 관측점 읽기 전체가 조용히 멈추지 않게 한다
                self.add_errors += 1
                if self.add_errors <= ADD_ERRORS_SHOWN:
                    print(f"Observation point {site}: packet processing failed (skipped, time {t:.3f} s):", file=sys.stderr, flush=True)
                    traceback.print_exc()
            caught_up += 1
            if caught_up % CATCH_UP_YIELD == 0:   # 큰 pcap을 따라잡는 동안에도 웹 요청에 답한다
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
        """패킷 하나를 집계한다. live가 거짓(콘솔을 열 때 이미 pcap에 있던 것)이면 화면에 하나씩 보내지 않는다.
        새로 붙은 화면은 hello의 최근 패킷(BACKLOG)으로 앞부분을 본다."""
        self.last_record_wall = time.time()
        d = dissect.dissect(data, detail=False)   # 목록용: 텔레메트리 필드는 상세를 열 때 푼다
        if d["proto"] == "other" and "src" not in d:
            return
        key = dedup_key(d, t)
        if key in self.by_key:  # 라우터가 받을 때와 보낼 때, 또는 다른 관측점에서 다시 본 같은 패킷
            pkt = self.by_key[key]
            if site not in pkt["sites"]:
                pkt["sites"].append(site)
                self._observe_link(pkt["flow"], site, d, t)   # 같은 패킷이 다음 관측점을 지났다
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
            pkt["idle"] = True   # 유휴 TM 프레임: 패킷 목록이 기본으로 숨긴다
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
        """DtFirewall 차단 로그(CSV)를 따라간다. 방화벽마다 파일 하나, 첫 줄은 머리글."""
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
        fw = fw.replace("_", "-")                    # CSV에는 NED 이름(gn_fw_ctl)이 남는다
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
        if len(self.ring) == self.ring.maxlen:   # 밀려날 패킷의 원본·차단 상세도 함께 버린다
            old = self.ring[0]["id"]
            self.raw.pop(old, None)
            self.drop_layers.pop(old, None)
            self.pkt_conn.pop(old, None)
        self.ring.append(pkt)

    async def broadcast(self, msg: dict) -> None:
        dead = []
        text = json.dumps(msg, ensure_ascii=False)
        # 목록을 복사해 돈다: 보내는 동안(await) 브라우저 탭이 붙거나 떨어지면 집합이 바뀐다
        for ws in list(self.clients):
            try:
                await ws.send_str(text)
            except (ConnectionError, RuntimeError):
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


def run_cmd(cmd: list[str], timeout: float = 10) -> tuple[int, str]:
    """명령을 실행해 (종료 코드, 표준 출력+오류)를 돌려준다. 없는 명령이나 시간 초과는 TIMEOUT_RC."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (subprocess.TimeoutExpired, FileNotFoundError) as e:
        return TIMEOUT_RC, str(e)


def docker_states() -> dict[str, str] | None:
    """컨테이너 이름 → docker ps 상태(예: Up 3 minutes). docker를 쓸 수 없으면 None(읽지 못한 것과 컨테이너가 없는 것을 가른다)."""
    rc, out = run_cmd(["docker", "ps", "-a", "--format", "{{.Names}}\t{{.Status}}"])
    if rc != 0:
        return None
    return dict(line.split("\t", 1) for line in out.splitlines() if "\t" in line)


def tc_wired(binding: dict) -> bool:
    """INET 망과 이어진 것인가. run.sh의 사전 점검과 같게 양방향을 본다:
    TAP 입구에서 컨테이너 veth로, 컨테이너 veth 입구에서 TAP으로 넘기는 tc 필터가 둘 다 있어야 한다."""
    for dev, peer in ((binding["tap"], binding["veth_host"]), (binding["veth_host"], binding["tap"])):
        _, out = run_cmd(["tc", "filter", "show", "dev", dev, "ingress"])
        if f"redirect to device {peer}" not in out.lower():
            return False
    return True


def decode_tlm(mid: int, data: bytes) -> dict:
    """COSMOS 정의로 텔레메트리 필드를 푼다({필드: 글자}). 정의가 없는 MID면 빈 것."""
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
    """브라우저 셸에서 온 메시지: 키 입력이거나 터미널 크기 바꾸기."""
    if m.get("type") == "input":
        os.write(master, m["data"].encode())
    elif m.get("type") == "resize":
        size = struct.pack("HHHH", int(m["rows"]), int(m["cols"]), 0, 0)
        fcntl.ioctl(master, termios.TIOCSWINSZ, size)


class App:
    dev = False      # 작업 미리보기(--dev)
    boot = 0.0       # 서버가 뜬 때(unix 초)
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
        self.trends = satstatus.Trends()   # 위성 탭 상태값 추이(새 실행이면 hub.link가 바뀌어 저절로 비운다)
        self.run_starts: dict[Path, float] = {}   # 실행 폴더 → 시작 궤도 시각(찾은 것만 기억한다)
        self.flows = load_module(self.live / "tools" / "flows.py", "flows_mod")
        # 우주 구간(있는 실행 폴더만): 컨테이너 FDS와 같은 궤도 식(services/ot_sim.py)으로 패스를 계산한다
        self.runtime = Path(os.environ.get("LIVE_RUNTIME") or self.live / "runtime")
        self.ivv_dir = REPO / "ivv" / "tests"
        self.ivv_proc: subprocess.Popen | None = None   # 띄운 판정 시험 실행기(연타 방지)
        orbit_src = self.live / "services" / "ot_sim.py"
        self.ot_sim = load_module(orbit_src, "ot_sim_mod") if orbit_src.exists() else None
        skip_src = REPO / "tools" / "space" / "pass_skip.py"   # 다음 교신으로(교신 공백 건너뛰기)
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
        self.impact_file = self.runtime / "impact_import.json"   # 사용자가 올린 결과의 측정값·점검(원본 워크북은 남기지 않는다)
        self.impact_import = self._load_impact_import()

    # -------------------------------------------------------------- 보안

    @web.middleware
    async def auth(self, request: web.Request, handler):
        if request.path.startswith("/static/") or request.path == "/favicon.ico":
            resp = await handler(request)
            # 정적 파일은 매번 서버에 물어보게 한다(ETag가 같으면 304로 가볍다). Cache-Control이 없으면
            # 브라우저가 Last-Modified로 신선도를 추측해 묵은 JS를 몇 시간씩 그냥 써서, 고친 화면이 안 보인다.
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

    # -------------------------------------------------------------- 페이지·모델·상태

    async def index(self, request: web.Request) -> web.StreamResponse:
        page = HERE / "static" / "index.html"
        if not self.dev:
            return web.FileResponse(page)
        text = page.read_text(encoding="utf-8")          # 작업 미리보기: 화면 파일이 바뀌면 다시 읽는 스크립트를 덧붙인다
        return web.Response(text=text.replace("</body>", DEV_SCRIPT + "\n</body>", 1), content_type="text/html")

    async def dev_stamp(self, request: web.Request) -> web.Response:
        """작업 미리보기가 1초마다 묻는다: 서버가 다시 떴는가(boot), 화면 파일이 바뀌었는가(static)."""
        return web.json_response({"boot": self.boot, "static": static_stamp(HERE / "static")})

    async def model_json(self, request: web.Request) -> web.StreamResponse:
        return web.json_response(self.model.as_json())

    def sim_ui(self) -> str | None:
        """이 실행 폴더의 시뮬레이션이 도는 화면(Qtenv·Cmdenv). 돌지 않으면 None."""
        _, out = run_cmd(["pgrep", "-af", f"opp_run.*{self.args.live}"])
        procs = [line for line in out.splitlines() if "opp_run" in line and "pgrep" not in line]
        if any("-u Qtenv" in line for line in procs):
            return "Qtenv"
        if procs:
            return "Cmdenv"
        return None

    def names_short(self, nodes: list[str]) -> str:
        """이름은 세 개까지만 부르고 나머지는 개수로(\"A, B, C 외 22개\")."""
        names = [self.model.label(n) for n in nodes]
        if len(names) <= 3:
            return ", ".join(names)
        return f"{', '.join(names[:3])} and {len(names) - 3} more"

    def sim_block_reason(self, states: dict[str, str] | None, wired: dict[str, bool] | None = None) -> str | None:
        """시뮬레이션을 켤 수 없는 이유 한 문장, 켤 수 있으면 None. run.sh 사전 점검과 같은 두 조건이다.
        wired를 안 주면 tc를 직접 본다(꺼진 컨테이너가 있으면 tc는 볼 필요가 없다)."""
        bindings = self.model.bindings
        if states is None and bindings:   # docker 조회 자체가 실패: 꺼졌다고 단정하지 않는다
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
            return f"Cannot start: these containers are not connected to the network twin: {labels}. Run the network connection (sudo net-up) again, then start again."
        return None

    def net_state(self) -> tuple[dict[str, str] | None, dict[str, bool]]:
        """(컨테이너 상태, 망 연결). docker·tc 하위 프로세스를 부르므로 이벤트 루프 밖(to_thread)에서 부른다."""
        return docker_states(), {n: tc_wired(e) for n, e in self.model.bindings.items()}

    async def status(self, request: web.Request) -> web.StreamResponse:
        states, wired = await asyncio.to_thread(self.net_state)   # 웹소켓·셸이 멈추지 않게 루프 밖에서
        containers = {n: (states or {}).get(n, "없음") for n in self.model.bindings}
        sim_block = self.sim_block_reason(states, wired)   # 같은 docker·tc 결과를 다시 묻지 않는다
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
        cfg = self.live / "space.yaml"   # 이름은 원본을 따른다: 실행 시작 때 만든 scenario.json에는 그때의 이름이 남아 있다
        st["site"] = space.site_label(read_yaml(cfg) if cfg.exists() else None, sc)
        # 다음 교신으로: 지금 도는 INET이 실행 중 epoch를 받아들일 때만(▶▶ 때 clock0_unix를 쓰는 모델)
        can_skip = bool(self.pass_skip) and "clock0_unix" in sc
        return web.json_response(dict(st, available=True, antenna=self.hub.antenna_state(),
                                      beam_half_deg=ANTENNA_BEAM_HALF_DEG, can_skip=can_skip))

    async def nos3_state(self, request: web.Request) -> web.StreamResponse:
        """NOS3 연계 구간: 관측점별 수·속도, 명령 기록과 위성 도달, 텔레메트리 MID별 수·끊김, 시각 맞춤 상태."""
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
        """위성 탭: 패스 동안의 상태값 추이·명령 수·GPS 자취, 그리고 GPS와 트윈 궤도의 거리. 탭이 보일 때만 부른다."""
        if not self.hub.link:
            return web.json_response({"available": False})
        self.trends.update(self.hub.link, decode_tlm)
        out = self.trends.json()
        run_dir = self.hub.run_dir
        # 그 실행의 궤도 요소(실행이 끝나면 run.sh가 실행 폴더에 남긴다). 실행 중이면 지금 시나리오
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
        """띄운 판정 시험 실행기를 거두고(poll) 아직 도는지 답한다. 끝난 자식이 좀비로 남아 산 것으로 보이지 않게 진행 표시를 보기 전에 부른다."""
        proc = getattr(self, "ivv_proc", None)
        return proc is not None and proc.poll() is None

    async def space_skip(self, request: web.Request) -> web.StreamResponse:
        """다음 교신으로(실험 관리 영역의 조작): 교신이 없는 동안 궤도 시각을 다음 교신 직전으로 옮긴다.
        runtime/scenario.json의 epoch만 바꾸고 jumps에 남긴다(tools/space/pass_skip.py). INET 궤도는 1 s 안에,
        NOS3는 follow가 다시 맞춘다. 교신 중이거나 곧 교신이면 409. 판정 시험이 도는 동안에도 409(같은 하늘 길이 깨진다)."""
        path = self.runtime / "scenario.json"
        if not (self.pass_skip and path.exists()):
            return web.json_response({"ok": False, "error": "This run has no space segment"}, status=404)
        running = self._reap_ivv_runner()   # 진행 표시가 생기기 전 틈도 ivv_run처럼 막는다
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
                 if not line.startswith("Warning: overwriting previous environment")]   # env.sh의 setenv 경고
        return web.json_response({"ok": proc.returncode == 0, "output": "\n".join(lines)[-NOS3_OUTPUT_MAX:]})

    # -------------------------------------------------------------- 데이터(DB)

    def db_nodes(self) -> list[str]:
        """DB 컨테이너: 실제 컨테이너 가운데 ID가 -db로 끝나는 것(dev-db·test-db·ops-db)."""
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
        """세 DB의 ERD(테이블·열·외래키)와 DB 사이 참조(explain.yaml db_links: 번호·지문으로 잇는 것)."""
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
        """예시 업무 데이터를 넣는다(관리 경로, 다시 눌러도 같은 결과). 시뮬레이션 망이 멈춰 있어도 된다."""
        def one(node: str) -> dict:
            f = self.db_seed_file(node)
            if not f.exists():
                return {"node": node, "ok": False, "message": "No sample data file"}
            ok, msg = dbview.seed(node, f.read_text(encoding="utf-8"))
            return {"node": node, "ok": ok, "message": msg}
        results = await asyncio.gather(*(asyncio.to_thread(one, n) for n in self.db_nodes()))
        self.__dict__.pop("ivv_ledger_cache", None)   # 시나리오 탭이 새 기록을 바로 다시 읽게 한다
        return web.json_response({"results": list(results)})

    async def node_commands(self, request: web.Request) -> web.StreamResponse:
        """셸 빠른 명령: 이 노드가 평소에 하는 연결과 장비 손 명령(live_ot/tools/node_banner.py), 망 점검 명령.
        정책이 막는 연결은 어느 쪽에도 넣지 않는다. 무엇이 어디서 막히는지는 사용자가 셸에서 직접 해 보고 알아낸다."""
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
        """시나리오 탭의 Attack Flow: 빌더 파일마다 상자와 연결. 행위의 이름이 위키 문서 제목과 같으면 그 문서를 page에 담는다."""
        titles = {p["title"]: p["name"] for p in wiki.list_pages(WIKI)}
        flows = attackflow.list_flows(FLOWS)
        for flow in flows:
            for node in flow["nodes"]:
                if node["kind"] == "action" and node["name"] in titles:
                    node["page"] = titles[node["name"]]
        return ivv_json({"flows": flows})

    async def attack_flow_file(self, request: web.Request) -> web.StreamResponse:
        """빌더 파일(.afb), 빌더가 내보낸 그림(.png)과 STIX 묶음(.json)을 그대로 준다. 그림 말고는 내려받기로 준다."""
        name = request.match_info["name"]
        path = attackflow.file_path(FLOWS, name)
        if path is None:
            return web.json_response({"error": "Unknown file"}, status=404)
        headers = {} if path.suffix == ".png" else {"Content-Disposition": f'attachment; filename="{name}"'}
        return web.FileResponse(path, headers=headers)

    # -------------------------------------------------------------- 임무 영향: 사용자가 올린 결과 워크북
    def _load_impact_import(self) -> dict | None:
        try:
            return json.loads(self.impact_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    async def impact_get(self, request: web.Request) -> web.StreamResponse:
        """지금 표시 중인 가져온 결과(없으면 null). 화면을 다시 열어도 가져온 결과가 이어진다."""
        return ivv_json({"import": self.impact_import})

    async def impact_upload(self, request: web.Request) -> web.StreamResponse:
        """사용자가 올린 결과 워크북(xlsx)을 읽어 측정값과 요구사항 점검으로 바꾼다. 읽기만 하고 실행하지 않는다."""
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
            pass                                 # 저장 못 해도 이번 화면에는 보여 준다(다음에 다시 올리면 된다)
        return ivv_json(out)

    async def impact_clear(self, request: web.Request) -> web.StreamResponse:
        """가져온 결과를 치우고 저장된 기록(scenarios.js)으로 되돌린다."""
        self.impact_import = None
        self.impact_file.unlink(missing_ok=True)
        return ivv_json({"import": None})

    async def node_seat(self, request: web.Request) -> web.StreamResponse:
        """셸 자리 카드: explain.yaml의 seats 내용에 실제 명령과 경로별 마지막 결과를 붙인다. 자리가 없으면 None."""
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
        """컨테이너 안에 있는 네트워크 도구. 한 번 물어 기억한다(이미지는 바뀌지 않는다)."""
        if node not in self._tools_cache:
            rc, out = run_cmd(["docker", "exec", node, "sh", "-c", netcmds.PROBE])
            self._tools_cache[node] = netcmds.tools_from(out) if rc == 0 else set()
        return self._tools_cache[node]

    def net_commands(self, node: str) -> list[dict]:
        """주소·경로·이웃·게이트웨이·TTL·홉·포트 점검 명령. 컨테이너에 있는 도구만, 실제 주소로."""
        b = self.model.bindings.get(node, {})
        me = {"ip": b.get("ip"), "gateway": b.get("gateway"), "ifname": b.get("ifname")}
        flows = [f for f in self.model.policy["flows"] if f.get("scope") != "nos3" and node in (f["src"], f["dst"])]
        peers = []
        for p in netcmds.pick_peers(node, flows):
            peers.append({"label": self.model.label(p["node"]), "ip": self.model.bindings.get(p["node"], {}).get("ip"),
                          "port": p["port"], "expect": p["expect"]})
        peers = [p for p in peers if p["ip"] and p["expect"] == "allow"]   # 막혀야 하는 상대는 알려 주지 않는다
        if not peers:
            peers = self.sample_peers(node)   # 허용 흐름이 없는 노드(예: 공격자 호스트)도 실제 주소로 보이게
        return netcmds.net_commands(me, peers, self.container_tools(node))

    def sample_peers(self, node: str) -> list[dict]:
        """허용 흐름이 없는 노드에 넣을 보기용 상대: 같은 구역의 실제 컨테이너 하나(방화벽 없이 닿는다).
        포트는 그 상대가 받는 허용 흐름의 포트(없으면 443)를 쓴다. 붙여 넣어 바로 돌릴 수 있게 한다."""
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
        """이 노드의 발신 연결과 결과(관측점·차단 기록으로 본 것). 받는 쪽은 노드 ID로도 주고,
        각 연결에 결과 다섯 칸(fields: 결과·위치·흐름·근거·의미)을 붙인다."""
        ip = self.model.bindings.get(node, {}).get("ip")
        rows = self.hub.conns.rows(ip, self.hub.latest_t) if ip else []
        for r in rows:
            r["dst"] = self.model.node_of(r["dst_ip"])
            r["src"] = node   # 이 목록은 모두 이 노드의 발신 연결이다 → 흐름 매칭이 출발지로 좁힐 수 있다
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

    # -------------------------------------------------------------- 흐름

    def _flow_result(self, f: dict, status: str, seconds: float, output: str) -> dict:
        r = {"id": f["id"], "status": status, "seconds": round(seconds, 3), "output": output[-160:],
             "at": time.strftime("%H:%M:%S")}
        self.flow_results[f["id"]] = r
        return r

    def satellite_elevation(self) -> tuple[float, float] | None:
        """(지금 앙각, 차폐각). 우주 구간이 없는 실행 폴더면 None."""
        sc = space.load_json(self.runtime / "scenario.json") if self.ot_sim else None
        if not sc:
            return None
        return self.ot_sim.elevation_now(sc), self.ot_sim.horizon_mask(sc)

    def judge_nos3_flow(self, f: dict) -> tuple[str, str]:
        """NOS3 흐름은 흐름 프로브를 보낼 수 없어(실제 NOS3 트래픽) 관측점에서 최근에 보였는지로 결과를 낸다."""
        snap = self.hub.link.snapshot() if self.hub.link else {"up": [], "down": []}
        hops = [h for h in snap["up"] + snap["down"] if h["flow"] == f["id"]]
        seen = [h for h in hops if h["age"] is not None and h["age"] <= NOS3_SEEN_WINDOW_S]
        if seen:
            where = ", ".join(f"{SITE_LABEL.get(h['site'], h['site'])} ({h['count']})" for h in seen)
            return "PASS", f"Observed in the last {NOS3_SEEN_WINDOW_S} s: {where}"
        return "FAIL", f"No observation point record in the last {NOS3_SEEN_WINDOW_S} s (during a pass, turn on telemetry output and send again)"

    async def run_flow(self, f: dict) -> dict:
        """흐름 하나를 보내 결과를 낸다. 허용 흐름은 성공해야, 차단 흐름은 실패해야 PASS다.
        우주 흐름은 위성이 보일 때만 보내고(아니면 SKIP), NOS3 흐름은 관측점 집계로 결과를 낸다."""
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
        # 평소 업무 트래픽: 허용 흐름만 차례로 되풀이한다. 막혀야 하는 연결(공격 시도)은 사용자가 셸에서 직접 보낸다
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

    # -------------------------------------------------------------- 시뮬레이션

    async def sim_ctl(self, request: web.Request) -> web.StreamResponse:
        action = request.match_info["action"]
        if action == "start":
            # 첫 await 앞에서 표시를 세워, 거의 동시에 온 두 번째 요청이 또 띄우지 못하게 한다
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
        if ui not in SIM_UIS:   # 요청 값을 명령에 그대로 넣지 않는다
            return web.json_response({"error": f"ui must be one of {'|'.join(SIM_UIS)}"}, status=400)
        states, wired = await asyncio.to_thread(self.net_state)
        reason = self.sim_block_reason(states, wired)   # run.sh가 거절할 것을 먼저 알린다
        if reason:
            return web.json_response({"error": reason}, status=409)
        log_path = self.live / "logs" / f"sim-web-{ui.lower()}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w") as log:   # 자식이 파일을 물려받으므로 여기서는 닫아도 된다
            proc = subprocess.Popen([str(self.live / "scripts" / "run.sh"), "sim", ui], stdout=log,
                                    stderr=subprocess.STDOUT, start_new_session=True)
        # 사전 점검에서 거절하면 몇 초 안에 멈춘다. 이벤트 루프를 막지 않고 기다려 그 까닭을 돌려준다
        deadline = time.monotonic() + SIM_START_WAIT_S
        while (rc := proc.poll()) is None and time.monotonic() < deadline:
            await asyncio.sleep(0.1)
        if rc:
            lines = [ln.strip() for ln in log_path.read_text(errors="replace").splitlines() if ln.strip()]
            return web.json_response(
                {"error": f"Could not start. The start script stopped: {lines[-1] if lines else '(no log)'}"}, status=409)
        return web.json_response({"started": ui})

    # -------------------------------------------------------------- 시나리오 탭

    async def ivv_state(self, request: web.Request) -> web.StreamResponse:
        self._reap_ivv_runner()   # 진행 표시(와 pick_source)를 보기 전에 끝난 자기 실행기를 거둔다
        view = request.query.get("view") or "operator"
        if view not in IVV_VIEWS:   # judge_all이 모르는 관점에 예외를 내므로 먼저 거른다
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
        stale = marker if status == "stale" else None   # 멈춘 진행 표시는 교신 중이 아니고, 화면에 까닭을 알린다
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
            # 교신 관측을 읽을 수 없으면 진행 표시가 없는 것처럼 묶음이나 빈 상태로 되돌린다
            source, data = ivv_view.pick_source(test, run_dir, results, self.runtime / "진행 표시 없음", td)
        now_sim = 0
        if source == "live":
            decode = lambda log, pk: chain.decode_reports(log, nos3_link.dictionary(), pk)  # noqa: E731
            try:
                now_sim = hub.link.now
                # 교신 중에는 탑재 처리 기록을 읽지 않는다(events 없음 = 읽지 않음). 상태 확인 보고는 지금까지 센다
                record = ivv_view.live_record(td, hub.link, decode, data["aos_sim"], data["los_sim"], data["tm_on_sim"],
                                              now=now_sim)
                data = {"active": data, "record": record}
            except (OSError, ValueError, KeyError, TypeError):   # 깨진 진행 표시·관측은 없는 것으로 친다
                now_sim = 0
                source, data = ivv_view.pick_source(test, run_dir, results, self.runtime / "진행 표시 없음", td)
        base = None
        if td.baseline:
            folder = None
            if source == "bundle":   # 묶음의 판정을 낸 기준 묶음(없으면 가장 새 것)
                recorded = (data.get("manifest") or {}).get("baseline_run")
                if isinstance(recorded, str) and recorded and Path(recorded).name == recorded:
                    cand = results / recorded / "evidence" / td.baseline
                    folder = cand if (cand / "manifest.json").exists() else None
            folder = folder or bundle.latest(results, td.baseline, testdef.schedule_key(td))
            try:
                base = bundle.read(folder) if folder else None
            except (OSError, ValueError, KeyError, TypeError):   # 깨진 기준 묶음은 없는 것으로 친다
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
        """업무 DB에서 (배포본 불일치 표, 승인 임무 프로파일)을 읽는다. 관리 경로(docker exec psql)이고 select만 한다."""
        def db(node: str, sql: str):
            try:
                return dbview.query(node, sql)
            except dbview.DbError:
                return None
        points = self.model.explain.get("acceptance") or []
        return (ledger.dt_box(acceptance.check, points, ledger.reader(db, approved)),
                ledger.profile(db, approved.get("profile")))

    def ivv_ledger(self, approved: dict) -> tuple[dict | None, dict | None, bool]:
        """마지막으로 읽은 (배포본 불일치 표, 승인 임무 프로파일, 한 번이라도 읽었는가). 시나리오 탭은 2초마다 묻지만
        DB는 LEDGER_TTL_S마다, 그것도 뒤에서 읽는다: 이번 물음에는 지난 값을 주고(처음이면 읽기 전), 다음 물음부터 새 값을 준다."""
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
                except Exception:   # 읽기가 실패하면 지난 값을 그대로 둔다(처음이면 읽기 전으로 남는다)
                    traceback.print_exc()
                finally:
                    entry["at"] = time.monotonic()
                    entry["busy"] = False
            asyncio.get_running_loop().run_in_executor(None, work)
        return known

    def ivv_settings(self) -> dict | None:
        """마지막 [설정 읽기] 결과(runtime/ivv/settings.json). 없거나 깨졌으면 None."""
        try:
            v = json.loads((self.runtime / "ivv" / "settings.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return v if isinstance(v, dict) else None

    async def ivv_read_settings(self, request: web.Request) -> web.StreamResponse:
        """비행역학 컨테이너에서 지향 방위 오차를 읽어 남긴다. 읽기만 하므로 시험이 도는 중에도 막지 않는다."""
        bias = await asyncio.get_running_loop().run_in_executor(None, equip.read_bias, run_cmd)
        body = {"read_unix": time.time(), "pointing_bias_deg": bias}   # 못 읽으면 null이다. 0이 아니다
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
        """보이는 기록이 속한 실행에서 시뮬레이션 0초의 벽시계(unix 초). 모르면 None. space.scenario_time_at과 같은 규칙.

        묶음은 실행기가 적어 둔 clock0_unix가 먼저다. 없으면 지금 실행의 묶음은 runtime 시나리오(실행 폴더의 시나리오
        기록은 실행이 끝날 때 생긴다), 지난 실행의 묶음은 그 실행 폴더의 시나리오로 정한다."""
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
        if test not in defs:   # 시험 정의 폴더에 있는 번호만 실행기에 넘긴다
            return ivv_json({"error": f"Not in the test definitions: {test}"}, status=400)
        running = self._reap_ivv_runner()   # 먼저 거둔다: 끝난 자기 실행기가 산 것으로 보이지 않게
        status, marker = bundle.marker_status(self.runtime)
        if status == "stale":
            return ivv_json({"error": bundle.stale_text(marker)}, status=409)
        if status == "live" or running:   # running은 진행 표시가 생기기 전 연타를 막는다
            return ivv_json({"error": "Another judgment test is running"}, status=409)
        if not IVV_RUNNER.exists():
            return ivv_json({"error": "The test runner is not available yet"}, status=503)
        log_path = self.live / "logs" / f"ivv-{test}.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        # 콘솔이 보는 실행 폴더와 runtime을 그대로 넘긴다: 실행기가 다른 실행의 궤도 시각·지향 방위 오차를 건드리지 않게
        env = {**os.environ, "LIVE_RUNTIME": str(self.runtime)}
        with log_path.open("a") as log:   # 이전 실행의 기록을 남긴다. 자식이 파일을 물려받으므로 여기서는 닫아도 된다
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
        """Wireshark 파이프용 실시간 스트림: curl.exe -sN URL | Wireshark.exe -k -i -"""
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
            off = fh.seek(0, os.SEEK_END)  # 지금부터 들어오는 패킷만
            while True:
                fh.seek(off)
                chunk = fh.read()
                whole = complete_records_len(chunk)  # 레코드 경계를 지키며 보낸다
                if whole:
                    await resp.write(chunk[:whole])
                    off += whole
                await asyncio.sleep(0.2)

    # -------------------------------------------------------------- 웹소켓

    async def ws_packets(self, request: web.Request) -> web.StreamResponse:
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        # 시작 직후에는 관측점별로 따라잡느라 순서가 섞이므로 시각으로 다시 줄 세운다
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
        """노드 안내문을 보인 뒤 컨테이너 셸로 바꾼다. 프롬프트에 노드 ID와 IP를 넣는다."""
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

        async def pump():   # 셸 출력 → 브라우저. 빈 데이터는 셸이 끝났다는 뜻이다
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
    # 결과 워크북 업로드(시계열 시트가 커서 기본 1MB를 넘는다). 로컬 콘솔이라 올려 둔다.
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

    async def stop_background(app):   # 끝없이 도는 pcap 따라읽기·차단 로그·연속 트래픽을 끝내고, 열린 화면 연결을 닫는다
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

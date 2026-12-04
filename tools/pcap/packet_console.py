#!/usr/bin/env python3
"""INET이 기록하는 pcap을 실시간으로 읽어 패킷과 데이터 내용을 보여 주는 콘솔.

    packet_console.py --run-root live_ot/results --file dj_fw.pcap --sot sot/ot_target \\
        --bindings live_ot/simulations/generated/bindings.json [--node dev-api] [--port 5432] [--hex]

- results/LATEST가 가리키는 실행 폴더의 pcap을 따라간다. 시뮬레이션을 다시 시작하면 새 파일로 옮겨 간다.
- 주소를 원본(SoT)의 노드 이름으로 바꾸고, 정책의 흐름 ID(F1, F2a …)를 붙인다.
- 데이터 해석: HTTP 요청·응답 줄과 본문 일부, PostgreSQL 메시지(시작, 질의 SQL, 행 데이터, 완료), CCSDS·Modbus·ACU, ICMP, ARP.
- 라우터 pcap은 한 패킷을 받을 때와 보낼 때 두 번 기록하므로, 같은 IP 패킷(출발·도착·IP ID)은 한 번만 보인다.
- 지금 서비스는 TLS가 없어 내용이 보인다. TLS를 쓰면 내용 대신 "TLS 암호화"로만 표시된다.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import struct
import sys
import time
from collections import OrderedDict
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "console"))
import dissect  # noqa: E402  OT·우주 프로토콜(CCSDS·Modbus·ACU) 해석은 웹 콘솔과 같은 코드를 쓴다
# 프로토콜 값(EtherType·포트·PostgreSQL 코드 등)도 웹 콘솔 해석기와 한 곳에서 쓴다
from dissect import (ACU_PORT, ETHERTYPE_ARP, ETHERTYPE_IPV4, HTTP_PORTS, HTTP_STARTS, IP_ICMP, IP_TCP,  # noqa: E402
                     MODBUS_PORT, PG_FIELD_META_LEN, PG_PORT, PG_PROTOCOL_V3, PG_SSL_REQUEST, TCP_FLAGS)

C = {"reset": "\033[0m", "dim": "\033[2m", "bold": "\033[1m", "blue": "\033[38;5;33m",
     "green": "\033[38;5;35m", "gray": "\033[38;5;245m", "yellow": "\033[38;5;178m", "red": "\033[38;5;196m",
     "cyan": "\033[38;5;44m", "magenta": "\033[38;5;170m"}

TCP_FIN_SYN_RST = 0x07

OT_PORTS = set(dissect.CCSDS_PORTS) | {MODBUS_PORT, ACU_PORT}
SERVICE_PORTS = HTTP_PORTS | {PG_PORT} | OT_PORTS

PCAP_HEADER_LEN, PCAP_RECORD_LEN = 24, 16
PCAP_MAGIC_LE = (0xA1B2C3D4, 0xA1B23C4D)   # little-endian으로 읽어 맞으면 little-endian 파일(마이크로초·나노초)
SEEN_MAX = 5000                             # 중복을 가리려고 기억하는 최근 IP 패킷 수
DATA_INDENT = " " * 14                      # 데이터 줄을 패킷 줄 내용과 맞추는 들여쓰기


def color(s: str, c: str) -> str:
    return f"{C[c]}{s}{C['reset']}"


class Names:
    """IP·MAC → 노드 이름, (출발, 도착, 포트) → 흐름 ID."""

    def __init__(self, sot: Path, bindings: Path):
        ipam = yaml.safe_load((sot / "ipam.yaml").read_text(encoding="utf-8"))
        policy = yaml.safe_load((sot / "policy.yaml").read_text(encoding="utf-8"))
        self.ip = {}
        for i in ipam["interfaces"]:
            node, _ifname = i["if"].split(".")
            self.ip[i["addr"].split("/")[0]] = node
        self.mac = {}
        if bindings.exists():
            for e in json.loads(bindings.read_text())["endpoints"]:
                self.mac[e["mac"]] = e["node"]
        self.node_ip = {}                       # 노드 → 첫 주소(--node 거르기에 쓴다)
        for ip, node in self.ip.items():
            self.node_ip.setdefault(node, ip)
        self.flows = {(f["src"], f["dst"], f["port"]): f["id"] for f in policy["flows"]}
        topo = yaml.safe_load((sot / "topology.yaml").read_text(encoding="utf-8"))
        self.label = {n["id"]: n.get("label", n["id"]) for n in topo["nodes"]}

    def node(self, ip: str) -> str:
        return self.ip.get(ip, ip)

    def name(self, ip: str) -> str:
        """화면 이름: SoT의 한국어 이름(label). 없으면 노드 ID, 그것도 없으면 IP."""
        n = self.ip.get(ip)
        return self.label.get(n, n) if n else ip

    def flow(self, src: str, dst: str, sport: int, dport: int) -> str | None:
        """흐름 ID. 응답 방향(흐름의 도착 → 출발)이면 ID 뒤에 ↩를 붙인다."""
        a, b = self.node(src), self.node(dst)
        forward = self.flows.get((a, b, dport))
        if forward:
            return forward
        if (b, a, sport) in self.flows:
            return f"{self.flows[(b, a, sport)]}↩"
        return None


def printable(b: bytes, n: int = 120) -> str:
    s = "".join(chr(x) if 32 <= x < 127 else "·" for x in b[:n])
    return s + ("…" if len(b) > n else "")


# ---------------------------------------------------------------- HTTP

def decode_http(payload: bytes) -> str | None:
    if not payload[:16].startswith(HTTP_STARTS):
        return None
    text = payload.decode("latin-1", errors="replace")
    head, _, body = text.partition("\r\n\r\n")
    lines = head.split("\r\n")
    out = color(lines[0], "blue")
    headers = {}
    for line in lines[1:]:
        name, sep, value = line.partition(":")
        if sep:
            headers[name.lower()] = value.strip()
    if "content-length" in headers:
        out += color(f"  (본문 {headers['content-length']} B)", "dim")
    if body:
        out += "\n" + DATA_INDENT + color("본문: ", "dim") + printable(body.encode("latin-1"), 100)
    return out


# ---------------------------------------------------------------- PostgreSQL

PG_FRONT = {b"Q": "질의", b"P": "Parse", b"B": "Bind", b"E": "Execute", b"S": "Sync", b"X": "종료", b"p": "비밀번호"}
PG_BACK = {b"R": "인증", b"S": "파라미터", b"K": "키", b"Z": "준비", b"T": "열 정의", b"D": "행", b"C": "완료",
           b"E": "오류", b"N": "알림", b"1": "Parse완료", b"2": "Bind완료"}


def _pg_startup(payload: bytes) -> str | None:
    """클라이언트의 첫 메시지(StartupMessage·SSLRequest). 형식 바이트 없이 길이와 코드로 시작한다."""
    length, code = struct.unpack("!II", payload[:8])
    if code == PG_PROTOCOL_V3 and length <= len(payload):
        kv = payload[8:length].split(b"\0")
        params = dict(zip(kv[0::2], kv[1::2]))
        return color("시작 ", "green") + " ".join(f"{k.decode()}={v.decode()}" for k, v in params.items() if k)
    if code == PG_SSL_REQUEST:
        return color("SSL 요청(서버 거절 시 평문으로 진행)", "green")
    return None


def _pg_data_row(body: bytes) -> str:
    (cols,) = struct.unpack("!H", body[:2])
    vals, p = [], 2
    for _ in range(cols):
        (ln,) = struct.unpack("!i", body[p:p + 4])
        p += 4
        vals.append("NULL" if ln < 0 else body[p:p + ln].decode(errors="replace"))
        p += max(ln, 0)
    return color("행 ", "green") + " | ".join(vals)


def _pg_row_description(body: bytes) -> str:
    (cols,) = struct.unpack("!H", body[:2])
    names, p = [], 2
    for _ in range(cols):
        end = body.index(b"\0", p)
        names.append(body[p:end].decode(errors="replace"))
        p = end + 1 + PG_FIELD_META_LEN
    return color("열 ", "green") + ", ".join(names)


def decode_pg(payload: bytes, to_server: bool) -> str | None:
    if to_server and len(payload) >= 8 and payload[0] == 0:
        startup = _pg_startup(payload)
        if startup is not None:
            return startup
    if payload in (b"N", b"S"):
        return color(f"SSL 응답 {payload.decode()}", "green")
    msgs = []
    table = PG_FRONT if to_server else PG_BACK
    off = 0
    while off + 5 <= len(payload):          # 메시지 = 형식 1바이트 + 길이 4바이트(자신 포함) + 본문
        t = payload[off:off + 1]
        (n,) = struct.unpack("!I", payload[off + 1:off + 5])
        if t not in table or n < 4 or off + 1 + n > len(payload):
            break
        body = payload[off + 5:off + 1 + n]
        if t == b"Q":
            msgs.append(color("SQL ", "green") + color(body.rstrip(b"\0").decode(errors="replace"), "bold"))
        elif to_server:
            msgs.append(color(table[t], "green"))
        elif t == b"D":
            msgs.append(_pg_data_row(body))
        elif t == b"C":
            msgs.append(color("완료 ", "green") + body.rstrip(b"\0").decode(errors="replace"))
        elif t == b"E":
            fields = [f[1:].decode(errors="replace") for f in body.split(b"\0") if f[:1] == b"M"]   # 메시지 필드만
            msgs.append(color("오류 " + "; ".join(fields), "red"))
        elif t == b"R":
            (code,) = struct.unpack("!I", body[:4])
            msgs.append(color("인증 " + ("OK" if code == 0 else f"방식 {code}"), "green"))
        elif t == b"T":
            msgs.append(_pg_row_description(body))
        elif t not in (b"S", b"K"):         # 서버의 파라미터(S)·키(K) 메시지는 보이지 않는다
            msgs.append(color(table[t], "green"))
        off += 1 + n
    if not msgs:
        return None
    return "  ".join(msgs)


# ---------------------------------------------------------------- 프레임

def service_color(port: int) -> str:
    if port == PG_PORT:
        return "green"
    if port in HTTP_PORTS:
        return "blue"
    if port in OT_PORTS:
        return "magenta"
    return "cyan"


def ot_layer(payload: bytes, svc_port: int, dport: int) -> dict | None:
    if svc_port in dissect.CCSDS_PORTS:
        return dissect.ccsds_layer(payload, svc_port)
    if svc_port == MODBUS_PORT:
        return dissect.modbus_layer(payload, to_server=(dport == MODBUS_PORT))
    return dissect.acu_layer(payload)


def describe_tcp_data(payload: bytes, svc_port: int, dport: int) -> str:
    """TCP 데이터 설명 한 줄. 서비스 포트로 해석기를 고르고, 맞는 것이 없으면 내용을 그대로 보인다."""
    if svc_port in OT_PORTS:
        layer = ot_layer(payload, svc_port, dport)
        if layer:
            return color(layer["name"] + " ", "magenta") + layer["summary"]
    if svc_port == PG_PORT:
        data = decode_pg(payload, to_server=(dport == PG_PORT))
        if data is not None:
            return data
    data = decode_http(payload)
    if data is not None:
        return data
    if svc_port in HTTP_PORTS and b"\r\n\r\n" in payload:
        # 응답이 여러 세그먼트로 나뉘면 두 번째부터는 헤더 나머지와 본문이 온다
        _, _, rest = payload.partition(b"\r\n\r\n")
        return color("HTTP 계속 ", "blue") + color("본문: ", "dim") + printable(rest, 100)
    # TLS 레코드 머리: 형식 0x16(핸드셰이크)·0x17(응용 데이터), 버전 3.1(TLS 1.0)·3.3(TLS 1.2)
    if payload[:1] in (b"\x16", b"\x17") and payload[1:3] in (b"\x03\x01", b"\x03\x03"):
        return color("TLS 암호화 데이터(내용은 보이지 않음)", "dim")
    return color("데이터: ", "dim") + printable(payload)


def decode_arp(f: bytes, names: Names, args) -> str | None:
    if args.port or args.no_arp:
        return None
    (op,) = struct.unpack("!H", f[20:22])
    spa, tpa = str(ipaddress.IPv4Address(f[28:32])), str(ipaddress.IPv4Address(f[38:42]))
    if args.node and names.node_ip.get(args.node) not in (spa, tpa):
        return None
    if op == 1:   # 요청
        return color(f"ARP  요청 {names.name(spa)} → {names.name(tpa)}({tpa})의 MAC 질의", "gray")
    src_mac = ":".join(f"{b:02x}" for b in f[6:12])
    return color(f"ARP  응답 {names.name(spa)}({spa}) = {src_mac}", "gray")


def decode_frame(f: bytes, names: Names, seen: OrderedDict, args) -> str | None:
    if len(f) < 14:
        return None
    (etype,) = struct.unpack("!H", f[12:14])
    if etype == ETHERTYPE_ARP and len(f) >= 42:
        return decode_arp(f, names, args)
    if etype != ETHERTYPE_IPV4 or len(f) < 34:
        return None
    ip = f[14:]
    ihl = (ip[0] & 0x0F) * 4
    total, ipid = struct.unpack("!HH", ip[2:6])
    ttl, proto = ip[8], ip[9]
    src, dst = str(ipaddress.IPv4Address(ip[12:16])), str(ipaddress.IPv4Address(ip[16:20]))
    key = (src, dst, ipid, proto)
    if key in seen:
        return None
    seen[key] = True
    if len(seen) > SEEN_MAX:
        seen.popitem(last=False)
    if args.node and names.node_ip.get(args.node) not in (src, dst):
        return None
    body = ip[ihl:total]
    who = f"{names.name(src)} → {names.name(dst)}"
    if proto == IP_ICMP and len(body) >= 8:
        if args.port:
            return None
        icmp_type = body[0]
        ident, seq = struct.unpack("!HH", body[4:8])
        kind = {8: "ping 요청", 0: "ping 응답"}.get(icmp_type, f"ICMP type {icmp_type}")
        return color(f"ICMP {who}  {kind} id={ident} seq={seq} TTL={ttl}", "gray")
    if proto != IP_TCP or len(body) < 20:
        return color(f"IP   {who} proto={proto}", "gray")

    sport, dport = struct.unpack("!HH", body[:4])
    doff = (body[12] >> 4) * 4
    flags = body[13]
    if args.port and args.port not in (sport, dport):
        return None
    flag_text = "".join(name for bit, name in TCP_FLAGS if flags & bit)
    payload = body[doff:]
    flow = names.flow(src, dst, sport, dport)
    svc_port = dport if dport in SERVICE_PORTS else sport
    tag = color(f"[{flow}]", "yellow") + " " if flow else ""
    line = (f"{tag}{color('TCP', service_color(svc_port))}  {who}  {sport}→{dport} "
            f"{color(flag_text, 'magenta')} len={len(payload)}")
    if not payload:
        # 데이터 없는 세그먼트는 SYN·FIN·RST만 보인다(--verbose면 ACK도)
        return line if args.verbose or flags & TCP_FIN_SYN_RST else None
    out = line + "\n" + DATA_INDENT + describe_tcp_data(payload, svc_port, dport)
    if args.hex:
        out += "\n" + DATA_INDENT + color(payload[:64].hex(" "), "dim")
    return out


# ---------------------------------------------------------------- 따라가기

def follow(args) -> None:
    names = Names(Path(args.sot), Path(args.bindings))
    root = Path(args.run_root)
    seen: OrderedDict = OrderedDict()
    current, fh, off, endian = None, None, 0, "<"
    title = f"패킷 콘솔 · {args.file}"
    if args.node:
        title += f" · 노드 {args.node}"
    if args.port:
        title += f" · 포트 {args.port}"
    print(color(title, "bold"))
    print(color("파랑=HTTP 443 · 초록=PostgreSQL 5432 · 회색=ARP/ping · [F..]=원본 정책의 업무 흐름 ID · ↩=응답 방향", "dim"))
    while True:
        latest = (root / "LATEST").read_text().strip() if (root / "LATEST").exists() else None
        path = Path(latest) / args.file if latest else None
        if path != current:               # 시뮬레이션을 다시 시작해 실행 폴더가 바뀌었다
            if fh:
                fh.close()
            fh, current = None, path
            if path:
                print(color(f"\n── 실행 {Path(latest).name} ──", "cyan"))
        if fh is None and current and current.exists() and current.stat().st_size >= PCAP_HEADER_LEN:
            fh = current.open("rb")
            magic = struct.unpack("<I", fh.read(PCAP_HEADER_LEN)[:4])[0]
            endian = "<" if magic in PCAP_MAGIC_LE else ">"
            off = PCAP_HEADER_LEN
        if fh is None:
            time.sleep(0.5)
            continue
        # 기록이 다 쓰이지 않았으면 같은 자리에서 다시 읽는다
        fh.seek(off)
        rec = fh.read(PCAP_RECORD_LEN)
        if len(rec) < PCAP_RECORD_LEN:
            time.sleep(0.2)
            continue
        ts_s, ts_us, incl, _ = struct.unpack(endian + "IIII", rec)
        data = fh.read(incl)
        if len(data) < incl:
            time.sleep(0.2)
            continue
        off += PCAP_RECORD_LEN + incl
        text = decode_frame(data, names, seen, args)
        if text:
            print(color(f"{ts_s + ts_us / 1e6:9.3f}s ", "dim") + text, flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-root", required=True, help="results 폴더(LATEST 파일이 있는 곳)")
    ap.add_argument("--file", required=True, help="실행 폴더 안의 pcap 파일 이름")
    ap.add_argument("--sot", required=True)
    ap.add_argument("--bindings", required=True)
    ap.add_argument("--node", help="이 노드가 보내거나 받는 패킷만")
    ap.add_argument("--port", type=int, help="이 TCP 포트만(443, 5432 …)")
    ap.add_argument("--no-arp", action="store_true")
    ap.add_argument("--verbose", action="store_true", help="데이터 없는 ACK도 표시한다")
    ap.add_argument("--hex", action="store_true", help="데이터 앞 64바이트를 16진수로도 표시한다")
    args = ap.parse_args()
    try:
        follow(args)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

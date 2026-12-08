#!/usr/bin/env python3
"""Console that reads the pcap recorded by INET in real time and shows packets and their data.

    packet_console.py --run-root live_ot/results --file dj_fw.pcap --sot sot/ot_target \\
        --bindings live_ot/simulations/generated/bindings.json [--node dev-api] [--port 5432] [--hex]

- Follows the pcap of the run folder that results/LATEST points to. Moves to the new file when the simulation restarts.
- Replaces addresses with source (SoT) node names and adds the policy flow ID (F1, F2a …).
- Data decoding: HTTP request and response lines and part of the body, PostgreSQL messages (startup, query SQL, row data, completion), CCSDS, Modbus, ACU, ICMP, ARP.
- Router pcaps record a packet twice, on receive and on send, so the same IP packet (source, destination, IP ID) is shown once.
- The current services have no TLS, so the content is visible. With TLS it is shown only as "TLS encrypted data" instead of the content.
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
import dissect  # noqa: E402  OT&E and space protocol (CCSDS, Modbus, ACU) decoding uses the same code as the web console
# Protocol values (EtherType, ports, PostgreSQL codes, etc.) are shared with the web console decoder too
from dissect import (ACU_PORT, ETHERTYPE_ARP, ETHERTYPE_IPV4, HTTP_PORTS, HTTP_STARTS, IP_ICMP, IP_TCP,  # noqa: E402
                     MODBUS_PORT, PG_FIELD_META_LEN, PG_PORT, PG_PROTOCOL_V3, PG_SSL_REQUEST, TCP_FLAGS)

C = {"reset": "\033[0m", "dim": "\033[2m", "bold": "\033[1m", "blue": "\033[38;5;33m",
     "green": "\033[38;5;35m", "gray": "\033[38;5;245m", "yellow": "\033[38;5;178m", "red": "\033[38;5;196m",
     "cyan": "\033[38;5;44m", "magenta": "\033[38;5;170m"}

TCP_FIN_SYN_RST = 0x07

OT_PORTS = set(dissect.CCSDS_PORTS) | {MODBUS_PORT, ACU_PORT}
SERVICE_PORTS = HTTP_PORTS | {PG_PORT} | OT_PORTS

PCAP_HEADER_LEN, PCAP_RECORD_LEN = 24, 16
PCAP_MAGIC_LE = (0xA1B2C3D4, 0xA1B23C4D)   # read as little-endian; if it matches, a little-endian file (microseconds, nanoseconds)
SEEN_MAX = 5000                             # number of recent IP packets remembered to filter duplicates
DATA_INDENT = " " * 14                      # indent that aligns data lines with the packet line content


def color(s: str, c: str) -> str:
    return f"{C[c]}{s}{C['reset']}"


class Names:
    """IP, MAC → node name; (source, destination, port) → flow ID."""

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
        self.node_ip = {}                       # node → first address (used for --node filtering)
        for ip, node in self.ip.items():
            self.node_ip.setdefault(node, ip)
        self.flows = {(f["src"], f["dst"], f["port"]): f["id"] for f in policy["flows"]}
        topo = yaml.safe_load((sot / "topology.yaml").read_text(encoding="utf-8"))
        self.label = {n["id"]: n.get("label", n["id"]) for n in topo["nodes"]}

    def node(self, ip: str) -> str:
        return self.ip.get(ip, ip)

    def name(self, ip: str) -> str:
        """Screen name: Korean SoT name (label). If missing, the node ID; if that is missing too, the IP."""
        n = self.ip.get(ip)
        return self.label.get(n, n) if n else ip

    def flow(self, src: str, dst: str, sport: int, dport: int) -> str | None:
        """Flow ID. In the reply direction (destination → source of the flow), ↩ is appended to the ID."""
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
        out += color(f"  (body {headers['content-length']} B)", "dim")
    if body:
        out += "\n" + DATA_INDENT + color("Body: ", "dim") + printable(body.encode("latin-1"), 100)
    return out


# ---------------------------------------------------------------- PostgreSQL

PG_FRONT = {b"Q": "Query", b"P": "Parse", b"B": "Bind", b"E": "Execute", b"S": "Sync", b"X": "Terminate", b"p": "Password"}
PG_BACK = {b"R": "Auth", b"S": "Parameter", b"K": "Key", b"Z": "Ready", b"T": "Row description", b"D": "Row", b"C": "Complete",
           b"E": "Error", b"N": "Notice", b"1": "ParseComplete", b"2": "BindComplete"}


def _pg_startup(payload: bytes) -> str | None:
    """First client message (StartupMessage, SSLRequest). Starts with length and code, without a type byte."""
    length, code = struct.unpack("!II", payload[:8])
    if code == PG_PROTOCOL_V3 and length <= len(payload):
        kv = payload[8:length].split(b"\0")
        params = dict(zip(kv[0::2], kv[1::2]))
        return color("Startup ", "green") + " ".join(f"{k.decode()}={v.decode()}" for k, v in params.items() if k)
    if code == PG_SSL_REQUEST:
        return color("SSL request (continues in plain text if the server refuses)", "green")
    return None


def _pg_data_row(body: bytes) -> str:
    (cols,) = struct.unpack("!H", body[:2])
    vals, p = [], 2
    for _ in range(cols):
        (ln,) = struct.unpack("!i", body[p:p + 4])
        p += 4
        vals.append("NULL" if ln < 0 else body[p:p + ln].decode(errors="replace"))
        p += max(ln, 0)
    return color("Row ", "green") + " | ".join(vals)


def _pg_row_description(body: bytes) -> str:
    (cols,) = struct.unpack("!H", body[:2])
    names, p = [], 2
    for _ in range(cols):
        end = body.index(b"\0", p)
        names.append(body[p:end].decode(errors="replace"))
        p = end + 1 + PG_FIELD_META_LEN
    return color("Columns ", "green") + ", ".join(names)


def decode_pg(payload: bytes, to_server: bool) -> str | None:
    if to_server and len(payload) >= 8 and payload[0] == 0:
        startup = _pg_startup(payload)
        if startup is not None:
            return startup
    if payload in (b"N", b"S"):
        return color(f"SSL response {payload.decode()}", "green")
    msgs = []
    table = PG_FRONT if to_server else PG_BACK
    off = 0
    while off + 5 <= len(payload):          # message = type 1 byte + length 4 bytes (including itself) + body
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
            msgs.append(color("Complete ", "green") + body.rstrip(b"\0").decode(errors="replace"))
        elif t == b"E":
            fields = [f[1:].decode(errors="replace") for f in body.split(b"\0") if f[:1] == b"M"]   # message fields only
            msgs.append(color("Error " + "; ".join(fields), "red"))
        elif t == b"R":
            (code,) = struct.unpack("!I", body[:4])
            msgs.append(color("Auth " + ("OK" if code == 0 else f"method {code}"), "green"))
        elif t == b"T":
            msgs.append(_pg_row_description(body))
        elif t not in (b"S", b"K"):         # server parameter (S) and key (K) messages are not shown
            msgs.append(color(table[t], "green"))
        off += 1 + n
    if not msgs:
        return None
    return "  ".join(msgs)


# ---------------------------------------------------------------- frames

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
    """One line describing TCP data. The decoder is chosen by service port; if none matches, the content is shown as is."""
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
        # When a reply is split into several segments, the rest of the header and the body come from the second on
        _, _, rest = payload.partition(b"\r\n\r\n")
        return color("HTTP continued ", "blue") + color("Body: ", "dim") + printable(rest, 100)
    # TLS record header: type 0x16 (handshake), 0x17 (application data), version 3.1 (TLS 1.0), 3.3 (TLS 1.2)
    if payload[:1] in (b"\x16", b"\x17") and payload[1:3] in (b"\x03\x01", b"\x03\x03"):
        return color("TLS encrypted data (content not visible)", "dim")
    return color("Data: ", "dim") + printable(payload)


def decode_arp(f: bytes, names: Names, args) -> str | None:
    if args.port or args.no_arp:
        return None
    (op,) = struct.unpack("!H", f[20:22])
    spa, tpa = str(ipaddress.IPv4Address(f[28:32])), str(ipaddress.IPv4Address(f[38:42]))
    if args.node and names.node_ip.get(args.node) not in (spa, tpa):
        return None
    if op == 1:   # request
        return color(f"ARP  request {names.name(spa)} → MAC query for {names.name(tpa)}({tpa})", "gray")
    src_mac = ":".join(f"{b:02x}" for b in f[6:12])
    return color(f"ARP  reply {names.name(spa)}({spa}) = {src_mac}", "gray")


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
        kind = {8: "ping request", 0: "ping reply"}.get(icmp_type, f"ICMP type {icmp_type}")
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
        # Segments without data show only SYN, FIN, RST (ACK too with --verbose)
        return line if args.verbose or flags & TCP_FIN_SYN_RST else None
    out = line + "\n" + DATA_INDENT + describe_tcp_data(payload, svc_port, dport)
    if args.hex:
        out += "\n" + DATA_INDENT + color(payload[:64].hex(" "), "dim")
    return out


# ---------------------------------------------------------------- following

def follow(args) -> None:
    names = Names(Path(args.sot), Path(args.bindings))
    root = Path(args.run_root)
    seen: OrderedDict = OrderedDict()
    current, fh, off, endian = None, None, 0, "<"
    title = f"Packet console · {args.file}"
    if args.node:
        title += f" · node {args.node}"
    if args.port:
        title += f" · port {args.port}"
    print(color(title, "bold"))
    print(color("blue=HTTP 443 · green=PostgreSQL 5432 · gray=ARP/ping · [F..]=business flow ID in the source policy · ↩=reply direction", "dim"))
    while True:
        latest = (root / "LATEST").read_text().strip() if (root / "LATEST").exists() else None
        path = Path(latest) / args.file if latest else None
        if path != current:               # the simulation restarted and the run folder changed
            if fh:
                fh.close()
            fh, current = None, path
            if path:
                print(color(f"\n── run {Path(latest).name} ──", "cyan"))
        if fh is None and current and current.exists() and current.stat().st_size >= PCAP_HEADER_LEN:
            fh = current.open("rb")
            magic = struct.unpack("<I", fh.read(PCAP_HEADER_LEN)[:4])[0]
            endian = "<" if magic in PCAP_MAGIC_LE else ">"
            off = PCAP_HEADER_LEN
        if fh is None:
            time.sleep(0.5)
            continue
        # If the record is not fully written, read again from the same position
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
    ap.add_argument("--run-root", required=True, help="results folder (where the LATEST file is)")
    ap.add_argument("--file", required=True, help="name of the pcap file in the run folder")
    ap.add_argument("--sot", required=True)
    ap.add_argument("--bindings", required=True)
    ap.add_argument("--node", help="only packets this node sends or receives")
    ap.add_argument("--port", type=int, help="only this TCP port (443, 5432 …)")
    ap.add_argument("--no-arp", action="store_true")
    ap.add_argument("--verbose", action="store_true", help="also show ACKs without data")
    ap.add_argument("--hex", action="store_true", help="also show the first 64 bytes of data in hex")
    args = ap.parse_args()
    try:
        follow(args)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

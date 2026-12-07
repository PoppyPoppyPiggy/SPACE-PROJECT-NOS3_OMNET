"""Parses Ethernet frames layer by layer (for the web console). No external library; handles only what this project needs.

Parsed: Ethernet II, ARP, IPv4, ICMP, TCP, UDP, HTTP (plain text), PostgreSQL v3 messages,
OT and space equipment (live_ot/services/ot_sim.py): CCSDS space packets (5001 EGSE, 5100 FEP, space link UDP 8010·8011),
Modbus/TCP (502 PLC), ACU line commands (5200), NOS3 link (nos3_link.py: cFS commands and telemetry, TC/TM transfer frames, SDLS header).
INET PcapRecorder records frames with the 4-byte FCS, so the payload is cut by the IP total length.
"""
from __future__ import annotations

import ipaddress
import json
import re
import struct

import nos3_link

ETH_HEADER_LEN = 14
ETHERTYPE_IPV4 = 0x0800
ETHERTYPE_ARP = 0x0806
ARP_FRAME_LEN = 42                   # Ethernet header + ARP body for IPv4
IPV4_FRAME_MIN = 34                  # Ethernet header + IPv4 header without options
IP_ICMP, IP_TCP, IP_UDP = 1, 6, 17
IP_PROTO_NAME = {IP_ICMP: "ICMP", IP_TCP: "TCP", IP_UDP: "UDP"}
TCP_FLAGS = ((0x02, "SYN"), (0x10, "ACK"), (0x08, "PSH"), (0x01, "FIN"), (0x04, "RST"))
ICMP_KIND = {8: "Echo request", 0: "Echo reply", 3: "Destination unreachable", 11: "TTL exceeded"}
ICMP_ERRORS = (3, 11)                # error notice carrying the original packet's IP header and first 8 B

HTTP_PORTS = {443, 80}
PG_PORT = 5432
MODBUS_PORT = 502
ACU_PORT = 5200
RELAY_PORT = 7701   # NOS3 ground software (COSMOS) command relay (live_ot/nos3/gsw_relay.rb). The part where operator commands cross the control network

HTTP_STARTS = (b"GET ", b"POST ", b"PUT ", b"HEAD ", b"DELETE ", b"HTTP/")

PG_FRONT = {b"Q": "Query", b"P": "Parse", b"B": "Bind", b"E": "Execute", b"S": "Sync", b"X": "Terminate",
            b"p": "Password"}
PG_BACK = {b"R": "Authentication", b"S": "ParameterStatus", b"K": "BackendKeyData", b"Z": "ReadyForQuery",
           b"T": "RowDescription", b"D": "DataRow", b"C": "CommandComplete", b"E": "ErrorResponse",
           b"N": "NoticeResponse", b"1": "ParseComplete", b"2": "BindComplete"}
PG_PROTOCOL_V3 = 196608              # protocol number 3.0 in StartupMessage
PG_SSL_REQUEST = 80877103            # request code of SSLRequest
PG_FIELD_META_LEN = 18               # fixed-length fields after the column name in RowDescription (table OID, type, etc.)

CCSDS_PORTS = {5001: "EGSE", 5100: "FEP"}
SPACE_PORTS = {8010: "uplink TC", 8011: "downlink TM"}   # space link (FEP ↔ satellite, UDP)
CCSDS_HEADER_LEN = 6                 # space packet primary header. The length field is data length − 1
APID_NAME = {0x101: "satellite bus (EGSE)", 0x201: "orbit and attitude (FEP)", 0x301: "satellite beacon", 0x302: "satellite TM (TC reply)"}

MODBUS_FC = {1: "Read Coils", 2: "Read Discrete Inputs", 3: "Read Holding Registers", 4: "Read Input Registers",
             5: "Write Single Coil", 6: "Write Single Register", 16: "Write Multiple Registers"}
MODBUS_READ_HOLDING = 3
MODBUS_EXCEPTION_BIT = 0x80


def _plc_pressure(v: int) -> str:
    return f"{10 ** (v / 1000 - 6):.2e} mbar"


def _plc_temperature(v: int) -> str:
    return f"{v / 10 - 100:.1f} °C"


def _plc_pump(v: int) -> str:
    return {1: "roughing", 2: "high vacuum"}.get(v, str(v))


# thermal vacuum chamber PLC registers (ot_sim.py chamber_registers): 0 pressure log scale, 1·2 temperature (×10, +100 °C), 3 pump stage, 4 time
PLC_REG = [("Chamber pressure", _plc_pressure), ("Chamber temperature", _plc_temperature), ("Shroud temperature", _plc_temperature),
           ("Vacuum pump", _plc_pump), ("PLC time", str), ("Spare", str)]


def mac(b: bytes) -> str:
    return ":".join(f"{x:02x}" for x in b)


def ip4(b: bytes) -> str:
    return str(ipaddress.IPv4Address(b))


def icmp_inner(b: bytes) -> dict | None:
    """Address and ports of the original packet carried in an ICMP error notice. Used to attach the notice to the original connection."""
    if len(b) < 20 or b[0] >> 4 != 4:
        return None
    ihl = (b[0] & 0x0F) * 4
    out = {"src": ip4(b[12:16]), "dst": ip4(b[16:20]), "ipproto": b[9]}
    if b[9] in (IP_TCP, IP_UDP) and len(b) >= ihl + 4:
        out["sport"], out["dport"] = struct.unpack("!HH", b[ihl:ihl + 4])
    return out


def printable(b: bytes, n: int = 160) -> str:
    s = "".join(chr(x) if 32 <= x < 127 else "·" for x in b[:n])
    return s + ("…" if len(b) > n else "")


def hexdump(b: bytes, limit: int = 512) -> list[str]:
    out = []
    for i in range(0, min(len(b), limit), 16):
        chunk = b[i:i + 16]
        out.append(f"{i:04x}  {chunk.hex(' '):<47}  {printable(chunk, 16)}")
    if len(b) > limit:
        out.append(f"… ({len(b) - limit} B omitted)")
    return out


def _data_layer(payload: bytes) -> dict:
    """Data that could not be parsed is shown as its printable characters only."""
    return {"name": "Data", "fields": [("Content", printable(payload))], "summary": printable(payload, 60)}


def relay_layer(p: bytes, to_server: bool) -> dict | None:
    """COSMOS command relay: a request is one COSMOS command line, a response is one JSON line. For requests, information for the NOS3 link count is added."""
    try:
        text = p.decode("utf-8").strip()
    except UnicodeDecodeError:
        return None
    if not text or "\n" in text:
        return None
    if to_server:
        return {"name": "Operator command (COSMOS relay)", "fields": [("Command", text), ("Path", "Mission control (MCS) → COSMOS → CryptoLib → space link → satellite")],
                "summary": f"Operator command {text}",
                "nos3": {"kind": "opcmd", "packets": [{"kind": "OPCMD", "name": text}], "frame": {}}}
    try:
        r = json.loads(text)
    except ValueError:
        return None
    verdict = f"Sent {r.get('sent', '')}" if r.get("ok") else f"Refused {r.get('error', '')}"
    return {"name": "COSMOS relay reply", "fields": [("Result", verdict), ("Time", r.get("at", ""))], "summary": f"Relay reply · {verdict}"}


def http_layer(p: bytes) -> dict | None:
    head, sep, body = p.partition(b"\r\n\r\n")
    if p.startswith(HTTP_STARTS):
        lines = head.decode("latin-1").split("\r\n")
        fields = [("Start line", lines[0])] + [tuple(l.split(":", 1)) for l in lines[1:] if ":" in l]
        summary = lines[0]
        if body:
            fields.append(("Body", printable(body, 200)))
            summary += f" · body {printable(body, 60)}"
        return {"name": "HTTP", "fields": fields, "summary": summary}
    if sep:   # later part of a response split over several segments
        return {"name": "HTTP (continued)", "fields": [("Body", printable(body, 200))], "summary": f"Body {printable(body, 60)}"}
    return None


def _pg_text(body: bytes) -> str:
    return body.rstrip(b"\0").decode(errors="replace")


def _pg_data_row(body: bytes) -> list[str]:
    (cols,) = struct.unpack("!H", body[:2])
    values, pos = [], 2
    for _ in range(cols):
        (n,) = struct.unpack("!i", body[pos:pos + 4])
        pos += 4
        if n < 0:
            values.append("NULL")
        else:
            values.append(body[pos:pos + n].decode(errors="replace"))
            pos += n
    return values


def _pg_row_names(body: bytes) -> list[str]:
    (cols,) = struct.unpack("!H", body[:2])
    names, pos = [], 2
    for _ in range(cols):
        end = body.index(b"\0", pos)
        names.append(body[pos:end].decode(errors="replace"))
        pos = end + 1 + PG_FIELD_META_LEN
    return names


def _pg_startup(p: bytes) -> dict | None:
    """The client's first message (StartupMessage, SSLRequest). Starts with the length, without a type byte."""
    length, code = struct.unpack("!II", p[:8])
    if code == PG_PROTOCOL_V3 and length <= len(p):
        kv = p[8:length].split(b"\0")
        params = {k.decode(): v.decode() for k, v in zip(kv[0::2], kv[1::2]) if k}
        pairs = [f"{k}={v}" for k, v in params.items()]
        return {"name": "PostgreSQL", "fields": [("StartupMessage", ", ".join(pairs))],
                "summary": "Startup " + " ".join(pairs)}
    if code == PG_SSL_REQUEST:
        return {"name": "PostgreSQL", "fields": [("SSLRequest", "")], "summary": "SSLRequest"}
    return None


def _pg_message(t: bytes, body: bytes, to_server: bool) -> tuple[tuple[str, str], str | None]:
    """One message → (fields, summary piece). The summary piece is None when there is nothing to put in the summary."""
    if to_server:
        if t == b"Q":
            sql = _pg_text(body)
            return ("Query", sql), f"SQL {sql}"
        return (PG_FRONT[t], ""), None
    if t == b"D":
        row = " | ".join(_pg_data_row(body))
        return ("DataRow", row), f"row {row}"
    if t == b"T":
        return ("RowDescription", ", ".join(_pg_row_names(body))), None
    if t == b"C":
        tag = _pg_text(body)
        return ("CommandComplete", tag), f"done {tag}"
    if t == b"E":
        msg = "; ".join(f[1:].decode(errors="replace") for f in body.split(b"\0") if f[:1] == b"M")
        return ("ErrorResponse", msg), f"error {msg}"
    if t == b"R":
        (code,) = struct.unpack("!I", body[:4])
        return ("Authentication", "OK" if code == 0 else f"method {code}"), None
    if t == b"S":
        kv = body.split(b"\0")
        value = kv[1].decode(errors="replace") if len(kv) > 1 else ""
        return ("ParameterStatus", f"{kv[0].decode(errors='replace')}={value}"), None
    return (PG_BACK[t], ""), None


def pg_layer(p: bytes, to_server: bool) -> dict | None:
    if to_server and len(p) >= 8 and p[0] == 0:
        startup = _pg_startup(p)
        if startup:
            return startup
    if p in (b"N", b"S"):
        return {"name": "PostgreSQL", "fields": [("SSL response", p.decode())], "summary": f"SSL response {p.decode()}"}
    table = PG_FRONT if to_server else PG_BACK
    fields, summary = [], []
    off = 0
    while off + 5 <= len(p):   # 1-byte type + 4-byte length (the length includes itself)
        t = p[off:off + 1]
        (n,) = struct.unpack("!I", p[off + 1:off + 5])
        if t not in table or n < 4 or off + 1 + n > len(p):
            break
        field, piece = _pg_message(t, p[off + 5:off + 1 + n], to_server)
        fields.append(field)
        if piece:
            summary.append(piece)
        off += 1 + n
    if not fields:
        return None
    return {"name": "PostgreSQL", "fields": fields, "summary": " · ".join(summary) or ", ".join(f[0] for f in fields)}


def ccsds_layer(p: bytes, port: int) -> dict | None:
    """6-byte space packet primary header + JSON data field. One segment can carry several packets."""
    fields, summary, off = [], [], 0
    while off + CCSDS_HEADER_LEN + 1 <= len(p):
        w1, w2, ln = struct.unpack("!HHH", p[off:off + CCSDS_HEADER_LEN])
        end = off + CCSDS_HEADER_LEN + ln + 1
        if w1 >> 13 != 0 or end > len(p):   # version number must be 0
            break
        kind = "TC" if (w1 >> 12) & 1 else "TM"
        apid = w1 & 0x7FF
        seq = w2 & 0x3FFF
        body = p[off + CCSDS_HEADER_LEN:end]
        try:
            data = json.loads(body)
            text = ", ".join(f"{k}={v}" for k, v in data.items())
        except ValueError:
            data, text = None, printable(body, 120)
        header = f"APID 0x{apid:03x} {APID_NAME.get(apid, '')} · sequence {seq} · length {ln + 1} B"
        fields += [(f"{kind} primary header", header), (f"{kind} data", text)]
        if kind == "TC" and data:
            summary.append(f"TC {data.get('cmd', '?')} (APID 0x{apid:03x}, seq {seq})")
        else:
            summary.append(f"TM seq {seq} · {text[:70]}")
        off = end
    if not fields:
        return None
    where = CCSDS_PORTS.get(port) or SPACE_PORTS.get(port, "")
    return {"name": f"CCSDS space packet ({where})", "fields": fields, "summary": " · ".join(summary)}


def modbus_layer(p: bytes, to_server: bool) -> dict | None:
    if len(p) < 8:
        return None
    tid, pid, ln, unit = struct.unpack("!HHHB", p[:7])   # MBAP header. Length counts from the unit identifier
    if pid != 0 or ln + 6 > len(p) or ln < 2:
        return None
    pdu = p[7:6 + ln]
    fc = pdu[0]
    base_fc = fc & 0x7F   # function code without the exception bit
    fields = [("MBAP", f"transaction {tid} · unit {unit} · length {ln}"), ("Function code", f"{fc} {MODBUS_FC.get(base_fc, '')}")]
    if fc & MODBUS_EXCEPTION_BIT:
        fields.append(("Exception", f"code {pdu[1] if len(pdu) > 1 else '?'}"))
        return {"name": "Modbus/TCP", "fields": fields, "summary": f"Exception response fc={base_fc}"}
    if fc == MODBUS_READ_HOLDING and to_server and len(pdu) >= 5:
        start, qty = struct.unpack("!HH", pdu[1:5])
        fields.append(("Request", f"{qty} registers from {start}"))
        return {"name": "Modbus/TCP", "fields": fields, "summary": f"Register read request {start}..{start + qty - 1}"}
    if fc == MODBUS_READ_HOLDING and len(pdu) >= 2:
        count = pdu[1] // 2   # byte count → register count
        values = struct.unpack(f"!{count}H", pdu[2:2 + count * 2])
        for i, v in enumerate(values):
            name, fmt = PLC_REG[i] if i < len(PLC_REG) else (f"Register {i}", str)
            fields.append((f"{name} [{i}]", f"{v} → {fmt(v)}"))
        pretty = ", ".join(f"{name} {fmt(v)}" for (name, fmt), v in zip(PLC_REG, values[:3]))
        return {"name": "Modbus/TCP", "fields": fields, "summary": f"Register response · {pretty}"}
    return {"name": "Modbus/TCP", "fields": fields, "summary": f"fc={fc}"}


def acu_layer(p: bytes) -> dict | None:
    text = p.decode("ascii", errors="replace").strip()
    if not text.startswith(("POINT", "ACU")):
        return None
    lines = [l for l in text.splitlines() if l]
    return {"name": "Antenna controller (ACU)", "fields": [("Command" if l.startswith("POINT") else "Reply", l) for l in lines],
            "summary": " · ".join(lines)[:120]}


ACU_REPLY_RE = re.compile(r"ACU (\w+) az=(-?\d+(?:\.\d+)?) el=(-?\d+(?:\.\d+)?) err=(\S+)")


def acu_reply(p: bytes) -> dict | None:
    """One ACU response line → {state (TRACK·STOW), pointing azimuth °, pointing elevation °, difference from satellite direction ° | None}.
    err is measured by the INET antenna mount (live_ot/services/ot_sim.py antenna_command). If INET does not answer, ? is returned."""
    m = ACU_REPLY_RE.search(p.decode("ascii", errors="replace"))
    if not m:
        return None
    try:
        err = float(m.group(4))
    except ValueError:
        err = None
    return {"state": m.group(1), "az": float(m.group(2)), "el": float(m.group(3)), "err": err}


def _looks_like_tls(payload: bytes) -> bool:
    """TLS record header: handshake (0x16) or application data (0x17), version 1.0 or 1.2."""
    return payload[:1] in (b"\x16", b"\x17") and payload[1:3] in (b"\x03\x01", b"\x03\x03")


def _udp_app(payload: bytes, sport: int, dport: int, detail: bool = True) -> tuple[str, dict | None]:
    """UDP data → (proto, application layer). The NOS3 link (commands, telemetry, transfer frames) is checked first;
    the rest on space link ports is OT simulator CCSDS packets or link test strings (PING·PONG)."""
    nos3 = nos3_link.udp_app(payload, sport, dport, detail)
    if nos3:
        return "nos3", nos3
    space_port = next((x for x in (dport, sport) if x in SPACE_PORTS), None)
    if space_port:
        if payload.startswith((b"PING", b"PONG")):
            return "ccsds", {"name": f"Space link test ({SPACE_PORTS[space_port]})",
                             "fields": [("Content", printable(payload))], "summary": printable(payload, 40)}
        app = ccsds_layer(payload, space_port)
        if app:
            return "ccsds", app
    if payload:
        return "udp", _data_layer(payload)
    return "udp", None


def _tcp_app(payload: bytes, sport: int, dport: int) -> tuple[str, dict]:
    """TCP data → (proto, application layer). If not recognised, proto is tcp and the layer is generic data."""
    ports = {sport, dport}
    ccsds_port = next((x for x in (sport, dport) if x in CCSDS_PORTS), None)
    # an OT port tries only that device's format; if it does not fit, fall through to the general parsing below
    if ccsds_port:
        app = ccsds_layer(payload, ccsds_port)
        if app:
            return "ccsds", app
    elif MODBUS_PORT in ports:
        app = modbus_layer(payload, to_server=(dport == MODBUS_PORT))
        if app:
            return "modbus", app
    elif ACU_PORT in ports:
        app = acu_layer(payload)
        if app:
            return "acu", app
    if PG_PORT in ports:
        app = pg_layer(payload, to_server=(dport == PG_PORT))
        if app:
            return "pg", app
    if RELAY_PORT in ports:
        app = relay_layer(payload, to_server=(dport == RELAY_PORT))
        if app:
            return "nos3", app
    app = http_layer(payload)
    if app:
        return "http", app
    if _looks_like_tls(payload):
        return "tcp", {"name": "TLS", "fields": [("Content", "Encrypted (cannot be decoded)")], "summary": "TLS encrypted data"}
    return "tcp", _data_layer(payload)


def _tcp_proto_by_port(sport: int, dport: int) -> str:
    """Segments without data (SYN, ACK, FIN, etc.) get their kind from the port."""
    ports = {sport, dport}
    if PG_PORT in ports:
        return "pg"
    if HTTP_PORTS & ports:
        return "http"
    if CCSDS_PORTS.keys() & ports:
        return "ccsds"
    if MODBUS_PORT in ports:
        return "modbus"
    if ACU_PORT in ports:
        return "acu"
    if RELAY_PORT in ports:
        return "nos3"
    return "tcp"


def dissect(raw: bytes, detail: bool = True) -> dict:
    """Parses one frame. Returned dict: layers (fields per layer) and summary keys (proto, src, dst, sport, dport, …).
    With detail=False the costly field decoding (NOS3 telemetry fields) is skipped (for the packet list)."""
    d: dict = {"len": len(raw), "layers": [], "proto": "other"}
    if len(raw) < ETH_HEADER_LEN:
        return d
    (etype,) = struct.unpack("!H", raw[12:14])
    d["layers"].append({"name": "Ethernet II", "fields": [
        ("Destination MAC", mac(raw[0:6])), ("Source MAC", mac(raw[6:12])), ("EtherType", f"0x{etype:04x}")]})

    if etype == ETHERTYPE_ARP and len(raw) >= ARP_FRAME_LEN:
        (op,) = struct.unpack("!H", raw[20:22])
        d.update(proto="arp", src=ip4(raw[28:32]), dst=ip4(raw[38:42]), op=op)
        d["layers"].append({"name": "ARP", "fields": [
            ("Operation", "request" if op == 1 else "reply"), ("Sender MAC", mac(raw[22:28])), ("Sender IP", d["src"]),
            ("Target MAC", mac(raw[32:38])), ("Target IP", d["dst"])]})
        return d
    if etype != ETHERTYPE_IPV4 or len(raw) < IPV4_FRAME_MIN:
        return d

    ip = raw[ETH_HEADER_LEN:]
    ihl = (ip[0] & 0x0F) * 4
    total, ipid, frag = struct.unpack("!HHH", ip[2:8])
    ttl, proto = ip[8], ip[9]
    frag_offset, more_fragments = (frag & 0x1FFF) * 8, bool(frag & 0x2000)
    d.update(src=ip4(ip[12:16]), dst=ip4(ip[16:20]), ipid=ipid, ttl=ttl, ipproto=proto)
    ip_fields = [("Source", d["src"]), ("Destination", d["dst"]), ("TTL", ttl), ("Protocol", IP_PROTO_NAME.get(proto, proto)),
                 ("ID", ipid), ("Total length", total)]
    if more_fragments and not frag_offset:
        ip_fields.append(("Fragment", "First fragment (the rest is in the next fragments with the same ID)"))
    d["layers"].append({"name": "IPv4", "fields": ip_fields})
    body = ip[ihl:total]   # cut to the total length to drop the FCS

    if frag_offset:   # fragments after the first have no UDP/TCP header. Do not read data as a header
        d["frag_offset"] = frag_offset
        d["layers"].append({"name": "IPv4 fragment", "fields": [
            ("Fragment offset", f"{frag_offset} B"), ("More fragments (MF)", "yes" if more_fragments else "no (last)"),
            ("Data", f"{len(body)} B · continues the {IP_PROTO_NAME.get(proto, proto)} data of the first fragment with the same ID")]})
        return d

    if proto == IP_ICMP and len(body) >= 8:
        icmp_type = body[0]
        d.update(proto="icmp", icmp_type=icmp_type)
        fields = [("Type", ICMP_KIND.get(icmp_type, icmp_type))]
        inner = icmp_inner(body[8:]) if icmp_type in ICMP_ERRORS else None
        if inner:
            d["inner"] = inner
            l4 = IP_PROTO_NAME.get(inner["ipproto"], inner["ipproto"])
            port = f" port {inner['dport']}" if "dport" in inner else ""
            fields.append(("Original packet", f"{inner['src']} → {inner['dst']} {l4}{port}"))
        else:
            ident, seq = struct.unpack("!HH", body[4:8])
            fields += [("ID", ident), ("seq", seq)]
        d["layers"].append({"name": "ICMP", "fields": fields})
        return d

    if proto == IP_UDP and len(body) >= 8:
        sport, dport, ulen = struct.unpack("!HHH", body[:6])
        payload = body[8:ulen] if 8 <= ulen <= len(body) else body[8:]
        d.update(proto="udp", sport=sport, dport=dport, payload_len=len(payload), flags=[])
        d["layers"].append({"name": "UDP", "fields": [
            ("Source port", sport), ("Destination port", dport), ("Data length", len(payload))]})
        d["proto"], app = _udp_app(payload, sport, dport, detail)
        if app:
            more, nos3 = app.pop("more", []), app.pop("nos3", None)
            d["layers"].append(app)
            d["layers"].extend(more)
            d["app"] = app["summary"]
            if nos3:
                d["nos3"] = nos3
        return d

    if proto != IP_TCP or len(body) < 20:
        return d
    sport, dport, seq, ack = struct.unpack("!HHII", body[:12])
    data_offset = (body[12] >> 4) * 4
    flag_bits = body[13]
    (win,) = struct.unpack("!H", body[14:16])
    flags = [name for bit, name in TCP_FLAGS if flag_bits & bit]
    payload = body[data_offset:]
    d.update(proto="tcp", sport=sport, dport=dport, flags=flags, payload_len=len(payload), payload=payload)
    d["layers"].append({"name": "TCP", "fields": [
        ("Source port", sport), ("Destination port", dport), ("Flags", " ".join(flags)), ("seq", seq), ("ack", ack),
        ("Window", win), ("Data length", len(payload))]})
    if payload:
        d["proto"], app = _tcp_app(payload, sport, dport)
        nos3 = app.pop("nos3", None)
        d["layers"].append(app)
        d["app"] = app["summary"]
        if nos3:
            d["nos3"] = nos3
    else:
        d["proto"] = _tcp_proto_by_port(sport, dport)
    return d

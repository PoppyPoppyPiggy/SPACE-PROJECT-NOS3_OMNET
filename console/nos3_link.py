"""NOS3 link segment: parsing of CCSDS frames and space packets, COSMOS dictionary (packet names, fields), per-segment counts.

NOS3 path in live_ot (C1, S3, S4, C2 in sot/ot_target/policy.yaml):

    C1  COSMOS → CryptoLib      UDP 6010  cFS command space packet (TC)
    S3  CryptoLib → radio-sim   UDP 8010  TC transfer frame: header 5 B + segment header 1 B + SDLS header (SPI 2 B, IV 12 B) + command
    S4  radio-sim → CryptoLib   UDP 8011  sync marker 1ACFFC1D + TM transfer frame header 6 B + SDLS header + telemetry
                                          + filled with idle packets (APID 0x7FF). 1790 B, so it is split into IP fragments
    C2  CryptoLib → COSMOS      UDP 6011  cFS telemetry space packet (TM)

The OT simulator (FEP ↔ satellite, CCSDS + JSON) uses the same UDP 8010·8011, so traffic is told apart by content, not port.
Packet names and fields are read from the NOS3 COSMOS definitions (cmd_tlm/*.txt under gsw/cosmos). Without NOS3 only the MID is shown.
"""
from __future__ import annotations

import bisect
import collections
import os
import re
import shlex
import struct
from dataclasses import dataclass, field
from pathlib import Path

ASM = bytes.fromhex("1ACFFC1D")      # sync marker in front of a TM frame (Attached Sync Marker)
TC_HEADER_LEN = 5
TC_SEGMENT_HEADER_LEN = 1
TM_HEADER_LEN = 6
SDLS_SPI_LEN = 2
SDLS_IV_LEN = 12                     # IV length of the NOS3 CryptoLib default security association (plain text, no authentication)
CCSDS_HEADER_LEN = 6
TM_TIME_LEN = 6                      # cFS telemetry secondary header: 4 B seconds + 2 B 1/65536 s
IDLE_APID = 0x7FF                    # idle packet (frame fill)
NO_PACKET_START = 0x7FF              # first header pointer (FHP): no packet starts in this frame
SEQ_MOD = 1 << 14                    # space packet sequence count
FRAME_COUNT_MOD = 1 << 8             # master and virtual channel frame count (1 byte)
GAP_LIMIT = 1000                     # a sequence jump larger than this is treated as a restart, not a gap

CMD_PORT, TLM_PORT = 6010, 6011      # COSMOS ↔ CryptoLib
TC_FRAME_PORT, TM_FRAME_PORT = 8010, 8011   # CryptoLib ↔ radio-sim (space link)

ENDIANS = ("BIG_ENDIAN", "LITTLE_ENDIAN")
CFS_ENDIAN = "LITTLE_ENDIAN"         # cFS runs on x86 (COSMOS PROCESSOR_ENDIANNESS)
MAX_FIELDS = 48                      # maximum number of fields shown in packet details
ERB_ENDIAN = re.compile(r"<%=\s*CosmosCfsConfig::PROCESSOR_ENDIAN\s*%>")


# ---------------------------------------------------------------- space packets and transfer frames

@dataclass
class SpacePacket:
    kind: str          # "TC" or "TM"
    apid: int
    mid: int           # cFS message ID = first 16 bits of the primary header
    seq: int
    length: int        # data field length (B)
    offset: int        # position in the containing buffer
    data: bytes        # whole packet (up to what is there if truncated)
    truncated: bool = False

    @property
    def fc(self) -> int | None:
        """Command function code (first byte of the cFS command secondary header)."""
        if self.kind == "TC" and len(self.data) > CCSDS_HEADER_LEN:
            return self.data[CCSDS_HEADER_LEN]
        return None

    @property
    def time(self) -> float | None:
        """Spacecraft time (s). cFS telemetry secondary header."""
        if self.kind != "TM" or len(self.data) < CCSDS_HEADER_LEN + TM_TIME_LEN:
            return None
        seconds, subsecs = struct.unpack_from("!IH", self.data, CCSDS_HEADER_LEN)
        return seconds + subsecs / 65536

    @property
    def idle(self) -> bool:
        return self.apid == IDLE_APID


def space_packets(buf: bytes, start: int = 0) -> list[SpacePacket]:
    """Space packets packed one after another from buf[start:]. Stops when the version number is not 0. The last packet may be truncated."""
    packets, off = [], start
    while off + CCSDS_HEADER_LEN <= len(buf):
        w1, w2, ln = struct.unpack_from("!HHH", buf, off)
        if w1 >> 13:
            break
        size = CCSDS_HEADER_LEN + ln + 1
        truncated = off + size > len(buf)
        packets.append(SpacePacket(kind="TC" if (w1 >> 12) & 1 else "TM", apid=w1 & 0x7FF, mid=w1, seq=w2 & 0x3FFF,
                                   length=ln + 1, offset=off, data=buf[off:off + size], truncated=truncated))
        if truncated:
            break
        off += size
    return packets


@dataclass
class TcFrame:
    scid: int
    vcid: int
    bypass: bool
    control: bool
    seq: int
    length: int
    segment_flags: int
    map_id: int
    spi: int
    iv: bytes
    packets: list[SpacePacket]


def parse_tc_frame(p: bytes) -> TcFrame | None:
    """TC transfer frame sent by CryptoLib to radio-sim. The frame length field must match the actual length."""
    data_start = TC_HEADER_LEN + TC_SEGMENT_HEADER_LEN + SDLS_SPI_LEN + SDLS_IV_LEN
    if len(p) < data_start + CCSDS_HEADER_LEN:
        return None
    w1, w2, seq = struct.unpack_from("!HHB", p)
    length = (w2 & 0x3FF) + 1
    if w1 >> 14 or length != len(p):
        return None
    packets = space_packets(p, data_start)
    if not packets or packets[0].truncated:
        return None
    segment = p[TC_HEADER_LEN]
    (spi,) = struct.unpack_from("!H", p, TC_HEADER_LEN + TC_SEGMENT_HEADER_LEN)
    iv_start = TC_HEADER_LEN + TC_SEGMENT_HEADER_LEN + SDLS_SPI_LEN
    return TcFrame(scid=w1 & 0x3FF, vcid=w2 >> 10, bypass=bool(w1 & 0x2000), control=bool(w1 & 0x1000), seq=seq,
                   length=length, segment_flags=segment >> 6, map_id=segment & 0x3F, spi=spi,
                   iv=p[iv_start:data_start], packets=packets)


@dataclass
class TmFrame:
    scid: int
    vcid: int
    ocf: bool
    mc_count: int
    vc_count: int
    first_header: int
    spi: int
    iv: bytes
    packets: list[SpacePacket]      # drop idle packets
    idle_bytes: int
    truncated: bool


def parse_tm_frame(p: bytes) -> TmFrame | None:
    """TM transfer frame sent by radio-sim (starts with the sync marker). Even with only the first IP fragment, the leading packets are decoded."""
    data_start = len(ASM) + TM_HEADER_LEN + SDLS_SPI_LEN + SDLS_IV_LEN
    if not p.startswith(ASM) or len(p) < data_start:
        return None
    w1, mc_count, vc_count, status = struct.unpack_from("!HBBH", p, len(ASM))
    if w1 >> 14:
        return None
    first_header = status & 0x7FF
    packets = [] if first_header >= NO_PACKET_START - 1 else space_packets(p, data_start + first_header)
    (spi,) = struct.unpack_from("!H", p, len(ASM) + TM_HEADER_LEN)
    return TmFrame(scid=(w1 >> 4) & 0x3FF, vcid=(w1 >> 1) & 0x7, ocf=bool(w1 & 1), mc_count=mc_count,
                   vc_count=vc_count, first_header=first_header, spi=spi,
                   iv=p[len(ASM) + TM_HEADER_LEN + SDLS_SPI_LEN:data_start],
                   packets=[x for x in packets if not x.idle],
                   idle_bytes=sum(len(x.data) for x in packets if x.idle),
                   truncated=any(x.truncated for x in packets))


# ---------------------------------------------------------------- COSMOS dictionary

@dataclass
class Item:
    name: str
    offset: int | None   # bit position. None means an item of unknown length comes before, so the position is unknown
    bits: int            # 0 or less means all the rest
    type: str
    endian: str
    item_bits: int = 0   # bits per array element


@dataclass
class PacketDef:
    kind: str            # "TM" or "TC"
    target: str
    name: str
    endian: str
    desc: str = ""
    items: list[Item] = field(default_factory=list)
    stream_id: int | None = None
    fc: int | None = None

    @property
    def full_name(self) -> str:
        return f"{self.target} {self.name}"


def _number(text: str) -> int | None:
    try:
        return int(text, 0)
    except ValueError:
        return None


_ITEM_KINDS = {"ITEM", "ID_ITEM", "ARRAY_ITEM", "PARAMETER", "ID_PARAMETER", "ARRAY_PARAMETER"}


def _parse_item(tokens: list[str], endian: str) -> tuple[Item, int | None, bool] | None:
    """One item line → (item, ID or default value, whether the item gives its position directly). None if not an item line."""
    keyword = tokens[0]
    appended = keyword.startswith("APPEND_")
    kind = keyword[len("APPEND_"):] if appended else keyword
    if kind not in _ITEM_KINDS:
        return None
    args = tokens[1:]
    name, i, offset = args[0], 1, None
    if not appended:
        offset, i = _number(args[1]), 2
    bits, type_ = _number(args[i]), args[i + 1]
    rest = args[i + 2:]
    if bits is None or type_ == "DERIVED":
        return None
    item_bits = 0
    if kind.startswith("ARRAY"):
        item_bits, bits, rest = bits, _number(rest[0]) or 0, rest[1:]
    value = None
    if kind == "ID_ITEM" and rest:
        value = _number(rest[0])
    elif kind in ("PARAMETER", "ID_PARAMETER"):
        if type_ in ("STRING", "BLOCK"):
            value = None
        elif len(rest) >= 3:
            value = _number(rest[2])     # minimum, maximum, default (or ID) value
    item_endian = tokens[-1] if tokens[-1] in ENDIANS else endian
    return Item(name=name, offset=offset, bits=bits, type=type_, endian=item_endian, item_bits=item_bits), value, not appended


def parse_cosmos(text: str, default_endian: str = CFS_ENDIAN) -> list[PacketDef]:
    """COSMOS command and telemetry definitions → list of packet definitions. If an ERB loop or similar appears, that packet keeps only the items before it."""
    defs: list[PacketDef] = []
    current: PacketDef | None = None
    position: int | None = 0
    frozen = False
    for raw in text.splitlines():
        line = ERB_ENDIAN.sub(default_endian, raw).strip()
        if not line or line.startswith("#"):
            continue
        if "<%" in line:
            frozen = current is not None     # positions of the items after this cannot be known
            continue
        try:
            tokens = shlex.split(line, comments=True)
        except ValueError:
            continue
        if not tokens:
            continue
        if tokens[0] in ("TELEMETRY", "COMMAND") and len(tokens) >= 3:
            endian = tokens[3] if len(tokens) > 3 and tokens[3] in ENDIANS else default_endian
            current = PacketDef(kind="TM" if tokens[0] == "TELEMETRY" else "TC", target=tokens[1], name=tokens[2],
                                endian=endian, desc=tokens[4] if len(tokens) > 4 else "")
            defs.append(current)
            position, frozen = 0, False
            continue
        if current is None or frozen:
            continue
        try:
            parsed = _parse_item(tokens, current.endian)
        except IndexError:
            continue
        if parsed is None:
            continue
        item, value, explicit = parsed
        if not explicit:
            item.offset = position
            position = None if position is None or item.bits <= 0 else position + item.bits
        current.items.append(item)
        if item.name == "CCSDS_STREAMID":
            current.stream_id = value
        elif item.name == "CCSDS_FC":
            current.fc = value
    return defs


ARRAY_SHOWN = 8   # arrays show only the first few elements


def _render_array(item: Item, data: bytes) -> str:
    count = item.bits // item.item_bits
    values = [_render(Item(name=item.name, offset=item.offset + k * item.item_bits, bits=item.item_bits,
                           type=item.type, endian=item.endian), data) for k in range(min(count, ARRAY_SHOWN))]
    more = ", …" if count > ARRAY_SHOWN else ""
    return f"[{', '.join(values)}{more}] ({count} items)"


def _render(item: Item, data: bytes) -> str:
    if item.item_bits:
        return _render_array(item, data)
    start, bits = item.offset, item.bits
    little = item.endian == "LITTLE_ENDIAN"
    aligned = start % 8 == 0 and bits % 8 == 0
    chunk = data[start // 8:(start + bits) // 8] if aligned else b""
    if item.type in ("UINT", "INT") and aligned:
        return str(int.from_bytes(chunk, "little" if little else "big", signed=item.type == "INT"))
    if item.type in ("UINT", "INT"):   # bit field: read with big-endian bit numbering
        first, last = start // 8, (start + bits + 7) // 8
        value = (int.from_bytes(data[first:last], "big") >> (last * 8 - start - bits)) & ((1 << bits) - 1)
        if item.type == "INT" and value >> (bits - 1):
            value -= 1 << bits
        return str(value)
    if item.type == "FLOAT" and aligned and bits in (32, 64):
        (value,) = struct.unpack(("<" if little else ">") + ("f" if bits == 32 else "d"), chunk)
        return f"{value:.6g}"
    if item.type == "STRING" and aligned:
        return chunk.split(b"\0")[0].decode("latin-1")
    return chunk[:16].hex() + ("…" if len(chunk) > 16 else "")


class Dictionary:
    """cFS message dictionary read from the COSMOS definitions: telemetry MID → definition, (command MID, function code) → definition."""

    def __init__(self, defs: list[PacketDef] = ()):
        self.tlm: dict[int, PacketDef] = {}
        self.cmd: dict[tuple[int, int], PacketDef] = {}
        for d in defs:
            if d.stream_id is None:
                continue
            if d.kind == "TM":
                self.tlm.setdefault(d.stream_id, d)
            elif d.fc is not None:
                self.cmd.setdefault((d.stream_id, d.fc), d)

    @classmethod
    def from_texts(cls, texts: list[str], default_endian: str = CFS_ENDIAN) -> "Dictionary":
        return cls([d for text in texts for d in parse_cosmos(text, default_endian)])

    @classmethod
    def load(cls, cosmos_dir: Path) -> "Dictionary":
        """Reads all definition files in the NOS3 gsw/cosmos folder. Empty dictionary if the folder does not exist."""
        files = sorted(cosmos_dir.glob("config/targets/*/cmd_tlm/*.txt")) + sorted(cosmos_dir.glob("COMPONENTS/*/cmd_tlm/*.txt"))
        return cls.from_texts([f.read_text(encoding="utf-8", errors="replace") for f in files])

    def tlm_name(self, mid: int) -> str:
        d = self.tlm.get(mid)
        return d.full_name if d else f"MID 0x{mid:04x}"

    def cmd_name(self, mid: int, fc: int | None) -> str:
        d = self.cmd.get((mid, fc))
        return d.full_name if d else f"MID 0x{mid:04x} function {fc}"

    def decode(self, d: PacketDef, data: bytes) -> list[tuple[str, str]]:
        """Packet bytes → (field, value). CCSDS header fields are left out. Stops where the position is unknown or the data runs out."""
        fields = []
        for item in d.items:
            if item.name.startswith("CCSDS_"):
                continue
            if item.offset is None:
                break
            if item.bits <= 0:
                rest = data[item.offset // 8:]
                fields.append((item.name, rest[:16].hex() + ("…" if len(rest) > 16 else "")))
                break
            if item.offset + item.bits > len(data) * 8:
                break
            if len(fields) >= MAX_FIELDS:
                fields.append(("…", "more fields"))
                break
            fields.append((item.name, _render(item, data)))
        return fields


def default_cosmos_dir() -> Path:
    return Path(os.environ.get("NOS3_DIR", Path.home() / "nos3")) / "gsw" / "cosmos"


_dictionary: Dictionary | None = None


def dictionary() -> Dictionary:
    """Reads the NOS3 COSMOS definitions on first use."""
    global _dictionary
    if _dictionary is None:
        _dictionary = Dictionary.load(default_cosmos_dir())
    return _dictionary


def set_dictionary(d: Dictionary) -> None:
    global _dictionary
    _dictionary = d


# ---------------------------------------------------------------- web console layer

def _packet(pkt: SpacePacket, detail: bool) -> tuple[dict, dict]:
    """Space packet → (parsed layer, summary for counting)."""
    d = dictionary()
    is_cmd = pkt.kind == "TC"
    name = d.cmd_name(pkt.mid, pkt.fc) if is_cmd else d.tlm_name(pkt.mid)
    defn = d.cmd.get((pkt.mid, pkt.fc)) if is_cmd else d.tlm.get(pkt.mid)
    fields = [("MID", f"0x{pkt.mid:04x} (APID 0x{pkt.apid:03x})"), ("Sequence", pkt.seq), ("Data length", f"{pkt.length} B")]
    if is_cmd:
        fields.append(("Function code", pkt.fc))
    elif pkt.time is not None:
        fields.append(("Spacecraft time", f"{pkt.time:.3f} s"))
    if pkt.truncated:
        fields.append(("Truncated", "The rest is in the next IP fragment"))
    params = ""
    if defn and (is_cmd or detail):   # commands are rare and always decoded; telemetry is decoded only when details are viewed
        decoded = d.decode(defn, pkt.data)
        fields += decoded
        if is_cmd:
            params = ", ".join(f"{k}={v}" for k, v in decoded)
    info = {"mid": pkt.mid, "fc": pkt.fc, "seq": pkt.seq, "name": name, "kind": pkt.kind, "params": params}
    if not is_cmd and not pkt.truncated:
        info["data"] = pkt.data   # used by satellite status (satstatus) to decode the last value. Not put into the screen JSON
    layer = {"name": f"cFS {'command' if is_cmd else 'telemetry'}: {name}", "fields": fields, "summary": name}
    return layer, info


def _short(name: str) -> str:
    """'TARGET PACKET' → packet name only (the list column is narrow)."""
    return name.split(" ", 1)[-1]


def _sdls_layer(spi: int, iv: bytes) -> dict:
    iv_text = "All zero (plaintext security association)" if not any(iv) else iv.hex()
    return {"name": "SDLS security header (CryptoLib)", "fields": [("SPI", spi), (f"IV {len(iv)} B", iv_text)],
            "summary": f"SPI {spi}"}


def _space_packets_app(payload: bytes, kind: str, detail: bool) -> dict | None:
    packets = space_packets(payload)
    if not packets:
        return None
    layers, infos = zip(*(_packet(p, detail) for p in packets))
    head = infos[0]
    if kind == "cmd":
        summary = f"Command {_short(head['name'])}" + (f" · {head['params']}" if head["params"] else "")
        title = "COSMOS → CryptoLib command"
    else:
        summary = f"Telemetry {_short(head['name'])} seq {head['seq']}"
        title = "CryptoLib → COSMOS telemetry"
    first = dict(layers[0], name=f"{title} · {layers[0]['name']}")
    return {**first, "summary": summary, "more": list(layers[1:]),
            "nos3": {"kind": kind, "packets": list(infos), "frame": {}}}


def _tc_frame_app(f: TcFrame, detail: bool) -> dict:
    layers, infos = zip(*(_packet(p, detail) for p in f.packets))
    frame = {"name": "CCSDS TC transfer frame (uplink)", "fields": [
        ("Spacecraft ID", f.scid), ("Virtual channel", f.vcid), ("Bypass and control", f"{'bypass (BD)' if f.bypass else 'sequence-controlled (AD)'}"
                                                   f"{' · control frame' if f.control else ''}"),
        ("Frame length", f"{f.length} B"), ("Frame sequence", f.seq),
        ("Segment", f"sequence flags {f.segment_flags} · MAP {f.map_id}")]}
    summary = f"TC frame VC{f.vcid} #{f.seq} · command {_short(infos[0]['name'])}"
    return {**frame, "summary": summary, "more": [_sdls_layer(f.spi, f.iv), *layers],
            "nos3": {"kind": "tc_frame", "packets": list(infos), "frame": {"vcid": f.vcid, "seq": f.seq}}}


def _first_header_text(fhp: int) -> str:
    if fhp == NO_PACKET_START:
        return f"{fhp}: no packet starts in this frame (continued from the previous frame)"
    if fhp == NO_PACKET_START - 1:
        return f"{fhp}: idle data only (there was no telemetry to send)"
    return f"{fhp} B"


def _tm_frame_app(f: TmFrame, detail: bool) -> dict:
    pairs = [_packet(p, detail) for p in f.packets]
    layers = [layer for layer, _ in pairs]
    infos = [info for _, info in pairs]
    fields = [("Spacecraft ID", f.scid), ("Virtual channel", f.vcid), ("Master channel frame count", f.mc_count),
              ("Virtual channel frame count", f.vc_count), ("First header pointer (FHP)", _first_header_text(f.first_header)),
              ("OCF", "present" if f.ocf else "absent")]
    if f.idle_bytes:
        fields.append(("Idle packet", f"{f.idle_bytes} B"))
    if f.truncated:
        fields.append(("Truncated", "The rest of the frame is in the next IP fragment"))
    frame = {"name": "CCSDS TM transfer frame (downlink, ASM 1ACFFC1D)", "fields": fields}
    what = f"{_short(infos[0]['name'])} seq {infos[0]['seq']}" if infos else "Idle frame (no telemetry)"
    summary = f"TM frame VC{f.vcid} #{f.vc_count} · {what}"
    return {**frame, "summary": summary, "more": [_sdls_layer(f.spi, f.iv), *layers],
            "nos3": {"kind": "tm_frame", "packets": infos,
                     "frame": {"vcid": f.vcid, "vc_count": f.vc_count, "mc_count": f.mc_count}}}


def udp_app(payload: bytes, sport: int, dport: int, detail: bool = True) -> dict | None:
    """NOS3 link UDP data → parsed layer (dissect format, later layers in 'more', counting summary in 'nos3'). None if not NOS3."""
    if dport == CMD_PORT:
        return _space_packets_app(payload, "cmd", detail)
    if dport == TLM_PORT:
        return _space_packets_app(payload, "tlm", detail)
    if TM_FRAME_PORT in (dport, sport) or TC_FRAME_PORT in (dport, sport):
        tm = parse_tm_frame(payload)
        if tm:
            return _tm_frame_app(tm, detail)
        tc = parse_tc_frame(payload)
        if tc:
            return _tc_frame_app(tc, detail)
    return None


# ---------------------------------------------------------------- per-segment counts

RATE_WINDOW_S = 10.0
COMMAND_LOG = 30
TM_LOG = 20000             # raw telemetry for status value trends (about 9000 per 10-minute pass)
DELIVERY_WINDOW_S = 60.0   # if the same command (MID, function code, sequence) is seen on the satellite side within this time after the command, it counts as delivered
OPERATOR_WINDOW_S = 10.0   # if COSMOS sends the same command within this time after an operator command passed the relay, it counts as coming from that operator command


def command_token(line: str) -> str:
    """Command name. In an operator command line ('TARGET COMMAND with ARGS …') it is the token before the arguments, or the last token if there are no arguments."""
    return line.split(" with ", 1)[0].split(" ")[-1]


def _non_decreasing(times: list) -> bool:
    return all(a <= b for a, b in zip(times, times[1:]))


class _Hop:
    def __init__(self, spec: dict):
        self.flow, self.site, self.label = spec["flow"], spec["site"], spec.get("label", "")
        self.count = 0
        self.last_t: float | None = None
        self.recent: collections.deque = collections.deque(maxlen=5000)

    def seen(self, t: float) -> None:
        self.count += 1
        self.last_t = t
        self.recent.append(t)

    def as_json(self, now: float, previous: "_Hop | None") -> dict:
        rate = sum(1 for x in self.recent if x > now - RATE_WINDOW_S) / RATE_WINDOW_S
        ratio = self.count / previous.count if previous and previous.count else None
        return {"flow": self.flow, "site": self.site, "label": self.label, "count": self.count,
                "rate": round(rate, 2), "age": None if self.last_t is None else round(now - self.last_t, 1),
                "ratio": ratio}


class LinkMonitor:
    """Counts the NOS3 link segments per observation point (nos3: up·down in console.yaml). Times are pcap times (simulation seconds).

    - per segment: count passed, rate over the last 10 s, time since last seen, ratio to the previous segment
    - command log of the first uplink segment (COSMOS → CryptoLib), and whether the same command arrived at the last segment (satellite receive).
      Each observation point's pcap is read separately, so the order seen is mixed; pcap times are used to match (COSMOS always sends sequence number 0)
    - count per telemetry MID and sequence gaps at the last downlink segment (arrival at COSMOS)
    - TM frame master channel count jumps at the second-to-last downlink segment (ground station receive) = frames lost on the space link during a pass.
      NOS3 radio-sim always sends virtual channel count 0, so the master channel count is used. Jumps of 128 or more (gap between passes)
      are not counted as loss
    """

    def __init__(self, spec: dict, tm_log: int = TM_LOG, command_log: int | None = None):
        self.spec = spec
        # number of commands to keep. If not given, the current COMMAND_LOG (the screen sees only recent ones). The verdict side gives a generous value
        self.command_log = COMMAND_LOG if command_log is None else command_log
        self.up = [_Hop(s) for s in spec.get("up", [])]
        self.down = [_Hop(s) for s in spec.get("down", [])]
        self.now = 0.0
        # raw telemetry that reached COSMOS (number, MID, name, time, raw). Status value trends read and decode each once in number order
        self.tm_log: collections.deque = collections.deque(maxlen=tm_log)
        self.tm_n = 0
        # TCs received by the satellite communication payload (number, time, command name). The Satellite tab counts "commands that reached the satellite"
        self.tc_log: collections.deque = collections.deque(maxlen=tm_log)
        self.tc_n = 0
        self.commands: collections.deque = collections.deque(maxlen=self.command_log)
        # TC packets passed at each uplink stage (MID, function, sequence, time). Used to match how far one command got
        self.arrivals: dict[int, collections.deque] = {i: collections.deque(maxlen=self.command_log * 4)
                                                       for i in range(len(self.up))}
        self.operator: collections.deque = collections.deque(maxlen=self.command_log)   # operator commands (control room → COSMOS relay)
        self.cmd_hop: int | None = None   # stage where a command sent by COSMOS (C1) was seen
        self.telemetry: dict[int, dict] = {}
        self.frame_gaps = 0
        self._last_mc: int | None = None

    def _hop(self, hops: list[_Hop], flow: str, site: str) -> int | None:
        return next((i for i, h in enumerate(hops) if h.flow == flow and h.site == site), None)

    def observe(self, flow: str | None, site: str, info: dict, t: float) -> None:
        self.now = max(self.now, t)
        up, down = self._hop(self.up, flow, site), self._hop(self.down, flow, site)
        if up is not None:
            self.up[up].seen(t)
            kind = info.get("kind")
            if kind == "opcmd":
                self.operator.extend({"t": t, "name": p["name"], "hop": up} for p in info.get("packets", []))
            elif kind == "cmd":
                self.cmd_hop = up
                self._log_commands(info, t)
            for p in info.get("packets", []):
                if p.get("kind") == "TC":
                    self.arrivals[up].append((p["mid"], p.get("fc"), p["seq"], t))
                    if up == len(self.up) - 1:
                        self.tc_n += 1
                        self.tc_log.append((self.tc_n, t, p.get("name", "")))
        if down is not None:
            self.down[down].seen(t)
            if down == len(self.down) - 1:
                self._count_telemetry(info, t)
            elif down == len(self.down) - 2:
                self._count_frame_gap(info)

    def _log_commands(self, info: dict, t: float) -> None:
        for p in info.get("packets", []):
            if p["kind"] == "TC":
                self.commands.append({"t": t, "name": p["name"], "params": p.get("params", ""),
                                      "mid": p["mid"], "fc": p.get("fc"), "seq": p["seq"]})

    def _pairing(self):
        """Two pairing lookups built fresh on each call: (find operator row, find arrival time). Each deque is scanned only once.

        - operator_for(c): the operator command that produced COSMOS command c. Among rows with the same command name (command_token), the latest
          in deque order, if it lies within OPERATOR_WINDOW_S just before (both ends included).
        - reached(c, hop): pcap time at which command c reached uplink stage hop. Among arrivals with the same (MID, function, sequence), the first
          in deque order, if it lies within DELIVERY_WINDOW_S (both ends included); otherwise None.
        If a group's times are non-decreasing (always so when one observation point's pcap is read in file order), bisect finds the same answer;
        otherwise only that group is scanned linearly. The window comparison keeps the original expression (subtract and compare), so it matches to the last floating-point digit."""
        ops: dict[str, list] = {}
        for o in self.operator:
            ops.setdefault(command_token(o["name"]), []).append(o)
        op_times: dict[str, tuple[list, bool]] = {}
        for tail, g in ops.items():
            times = [o["t"] for o in g]
            op_times[tail] = (times, _non_decreasing(times))
        arrivals: dict[int, dict] = {}   # stage → {(MID, function, sequence): (times, non-decreasing or not)}, built on use

        def operator_for(c: dict) -> dict | None:
            tail = command_token(c["name"])
            group = ops.get(tail)
            if group is None:
                return None
            times, ordered = op_times[tail]
            if not ordered:
                return next((o for o in reversed(group) if 0 <= c["t"] - o["t"] <= OPERATOR_WINDOW_S), None)
            i = bisect.bisect_right(times, c["t"])   # latest with t <= c.t. Earlier rows are farther away, outside the window
            return group[i - 1] if i and c["t"] - times[i - 1] <= OPERATOR_WINDOW_S else None

        def reached(c: dict, hop: int) -> float | None:
            if hop not in arrivals:
                grouped: dict[tuple, list] = {}
                for mid, fc, seq, t in self.arrivals[hop]:
                    grouped.setdefault((mid, fc, seq), []).append(t)
                arrivals[hop] = {k: (ts, _non_decreasing(ts)) for k, ts in grouped.items()}
            found = arrivals[hop].get((c["mid"], c["fc"], c["seq"]))
            if found is None:
                return None
            times, ordered = found
            if not ordered:
                return next((t for t in times if 0 <= t - c["t"] <= DELIVERY_WINDOW_S), None)
            i = bisect.bisect_left(times, c["t"])    # first with t >= c.t. Later arrivals are farther away, outside the window
            return times[i] if i < len(times) and times[i] - c["t"] <= DELIVERY_WINDOW_S else None

        return operator_for, reached

    def _command_rows(self) -> list[dict]:
        """Command table: for each command sent by COSMOS, arrival per stage, delay and path (operator/management). Operator commands that never reached COSMOS are included."""
        n, last = len(self.up), len(self.up) - 1
        rows, used = [], set()
        operator_for, reached = self._pairing()
        for c in self.commands:
            op = operator_for(c)
            hops = [False] * n
            for i in range(n):
                if i == self.cmd_hop:
                    hops[i] = True
                elif op is not None and i == op["hop"]:
                    hops[i] = True
                elif self.cmd_hop is not None and i > self.cmd_hop:
                    hops[i] = reached(c, i) is not None
            sat_t = reached(c, last) if last > (self.cmd_hop or 0) else None
            start = op["t"] if op else c["t"]
            if op:
                used.add(id(op))
            rows.append({"t": round(start, 3), "name": c["name"], "params": c["params"], "mid": f"0x{c['mid']:04x}",
                         "seq": c["seq"], "delivered": sat_t is not None, "hops": hops,
                         "via": "operator" if op else "management",
                         "latency_ms": round((sat_t - start) * 1000) if sat_t is not None else None})
        for o in self.operator:   # passed the relay but did not go out as a COSMOS command (refused, COSMOS error)
            if id(o) not in used:   # used holds exactly the rows paired with some command
                hops = [i == o["hop"] for i in range(n)]
                rows.append({"t": round(o["t"], 3), "name": o["name"], "params": "", "mid": "", "seq": None,
                             "delivered": False, "hops": hops, "via": "operator", "latency_ms": None})
        return sorted(rows, key=lambda r: r["t"], reverse=True)

    def command_chains(self) -> list[dict]:
        """Stage times per command (oldest first). This is the source the verdict reads, and it uses the same pairing as `_command_rows`.

        hops gives, for each uplink stage ("flow@observation point"), the pcap time the command reached it, or None if it did not.
        t is the ground send time: the time it passed the operator relay if it did, otherwise the time COSMOS sent it.
        """
        keys = [f"{h['flow']}@{h['site']}" for h in self.spec.get("up", [])]
        n = len(keys)
        chains, used = [], set()
        operator_for, reached = self._pairing()
        for c in self.commands:
            op = operator_for(c)
            times: list[float | None] = [None] * n
            for i in range(n):
                if i == self.cmd_hop:
                    times[i] = c["t"]
                elif op is not None and i == op["hop"]:
                    times[i] = op["t"]
                elif self.cmd_hop is not None and i > self.cmd_hop:
                    times[i] = reached(c, i)
            if op:
                used.add(id(op))
            chains.append({"t": op["t"] if op else c["t"], "name": c["name"], "mid": c["mid"], "fc": c["fc"],
                           "via": "operator" if op else "management", "hops": dict(zip(keys, times))})
        for o in self.operator:   # passed the relay but did not go out as a COSMOS command
            if id(o) not in used:   # used holds exactly the rows paired with some command
                chains.append({"t": o["t"], "name": o["name"], "mid": None, "fc": None, "via": "operator",
                               "hops": {k: (o["t"] if i == o["hop"] else None) for i, k in enumerate(keys)}})
        return sorted(chains, key=lambda r: r["t"])

    def _count_telemetry(self, info: dict, t: float) -> None:
        for p in info.get("packets", []):
            if p["kind"] != "TM":
                continue
            row = self.telemetry.setdefault(p["mid"], {"name": p["name"], "count": 0, "gaps": 0, "last_seq": None})
            if row["last_seq"] is not None:
                skipped = (p["seq"] - row["last_seq"] - 1) % SEQ_MOD
                if 0 < skipped < GAP_LIMIT:
                    row["gaps"] += skipped
            row.update(count=row["count"] + 1, last_seq=p["seq"], last_t=t)
            if p.get("data") is not None:
                row["data"] = p["data"]
                self.tm_n += 1
                self.tm_log.append((self.tm_n, p["mid"], p["name"], t, p["data"]))

    def _count_frame_gap(self, info: dict) -> None:
        mc = info.get("frame", {}).get("mc_count")
        if mc is None:
            return
        if self._last_mc is not None:
            skipped = (mc - self._last_mc - 1) % FRAME_COUNT_MOD
            if 0 < skipped < FRAME_COUNT_MOD // 2:
                self.frame_gaps += skipped
        self._last_mc = mc

    def latest(self) -> dict[int, dict]:
        """Last raw data per telemetry MID: {mid: {"name", "data", "age"}}. The satellite status screen decodes it into plain values."""
        return {mid: {"name": r["name"], "data": r["data"], "age": round(self.now - r["last_t"], 1)}
                for mid, r in self.telemetry.items() if r.get("data") is not None}

    def snapshot(self) -> dict:
        def hops(items: list[_Hop]) -> list[dict]:
            return [h.as_json(self.now, items[i - 1] if i else None) for i, h in enumerate(items)]

        telemetry = [{"mid": f"0x{mid:04x}", "name": r["name"], "count": r["count"], "gaps": r["gaps"],
                      "last_seq": r["last_seq"], "age": round(self.now - r["last_t"], 1)}
                     for mid, r in sorted(self.telemetry.items(), key=lambda kv: kv[1]["name"])]
        commands = self._command_rows()
        return {"now": round(self.now, 3), "up": hops(self.up), "down": hops(self.down),
                "commands": commands, "telemetry": telemetry,
                "downlink": {"frame_gaps": self.frame_gaps}}

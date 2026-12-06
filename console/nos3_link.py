"""NOS3 연계 구간의 CCSDS 프레임·우주 패킷 해석, COSMOS 사전(패킷 이름·필드), 구간별 집계.

live_ot의 NOS3 경로(sot/ot_target/policy.yaml의 C1·S3·S4·C2):

    C1  COSMOS → CryptoLib      UDP 6010  cFS 명령 우주 패킷(TC)
    S3  CryptoLib → radio-sim   UDP 8010  TC 전송 프레임: 머리 5 B + 세그먼트 머리 1 B + SDLS 머리(SPI 2 B, IV 12 B) + 명령
    S4  radio-sim → CryptoLib   UDP 8011  동기 표지 1ACFFC1D + TM 전송 프레임 머리 6 B + SDLS 머리 + 텔레메트리
                                          + 빈 패킷(APID 0x7FF)으로 채움. 1790 B라 IP 조각으로 나뉜다
    C2  CryptoLib → COSMOS      UDP 6011  cFS 텔레메트리 우주 패킷(TM)

같은 UDP 8010·8011을 OT 모의기(FEP ↔ 위성, CCSDS + JSON)도 쓰므로 포트가 아니라 내용으로 가린다.
패킷 이름과 필드는 NOS3 COSMOS 정의(gsw/cosmos의 cmd_tlm/*.txt)에서 읽는다. NOS3가 없으면 MID만 보인다.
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

ASM = bytes.fromhex("1ACFFC1D")      # TM 프레임 앞의 동기 표지(Attached Sync Marker)
TC_HEADER_LEN = 5
TC_SEGMENT_HEADER_LEN = 1
TM_HEADER_LEN = 6
SDLS_SPI_LEN = 2
SDLS_IV_LEN = 12                     # NOS3 CryptoLib 기본 보안 연계(평문·인증 없음)의 IV 길이
CCSDS_HEADER_LEN = 6
TM_TIME_LEN = 6                      # cFS 텔레메트리 2차 머리: 초 4 B + 1/65536초 2 B
IDLE_APID = 0x7FF                    # 빈 패킷(프레임 채움)
NO_PACKET_START = 0x7FF              # 첫 헤더 포인터(FHP): 이 프레임에서 시작하는 패킷이 없다
SEQ_MOD = 1 << 14                    # 우주 패킷 순서 번호
FRAME_COUNT_MOD = 1 << 8             # 마스터·가상 채널 프레임 카운트(1바이트)
GAP_LIMIT = 1000                     # 이보다 큰 순서 건너뜀은 끊김이 아니라 재시작으로 본다

CMD_PORT, TLM_PORT = 6010, 6011      # COSMOS ↔ CryptoLib
TC_FRAME_PORT, TM_FRAME_PORT = 8010, 8011   # CryptoLib ↔ radio-sim(우주 링크)

ENDIANS = ("BIG_ENDIAN", "LITTLE_ENDIAN")
CFS_ENDIAN = "LITTLE_ENDIAN"         # cFS가 x86에서 돈다(COSMOS PROCESSOR_ENDIANNESS)
MAX_FIELDS = 48                      # 패킷 상세에 보이는 필드 수 상한
ERB_ENDIAN = re.compile(r"<%=\s*CosmosCfsConfig::PROCESSOR_ENDIAN\s*%>")


# ---------------------------------------------------------------- 우주 패킷·전송 프레임

@dataclass
class SpacePacket:
    kind: str          # "TC" 또는 "TM"
    apid: int
    mid: int           # cFS 메시지 ID = 1차 머리 첫 16비트
    seq: int
    length: int        # 데이터 필드 길이(B)
    offset: int        # 담긴 버퍼 안의 위치
    data: bytes        # 패킷 전체(잘렸으면 있는 데까지)
    truncated: bool = False

    @property
    def fc(self) -> int | None:
        """명령 기능 코드(cFS 명령 2차 머리 첫 바이트)."""
        if self.kind == "TC" and len(self.data) > CCSDS_HEADER_LEN:
            return self.data[CCSDS_HEADER_LEN]
        return None

    @property
    def time(self) -> float | None:
        """우주선 시각(s). cFS 텔레메트리 2차 머리."""
        if self.kind != "TM" or len(self.data) < CCSDS_HEADER_LEN + TM_TIME_LEN:
            return None
        seconds, subsecs = struct.unpack_from("!IH", self.data, CCSDS_HEADER_LEN)
        return seconds + subsecs / 65536

    @property
    def idle(self) -> bool:
        return self.apid == IDLE_APID


def space_packets(buf: bytes, start: int = 0) -> list[SpacePacket]:
    """buf[start:]에 이어 붙은 우주 패킷들. 버전 번호가 0이 아니면 멈춘다. 마지막 패킷은 잘려 있을 수 있다."""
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
    """CryptoLib가 radio-sim으로 보내는 TC 전송 프레임. 프레임 길이 필드가 실제 길이와 맞아야 한다."""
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
    packets: list[SpacePacket]      # 빈 패킷은 뺀다
    idle_bytes: int
    truncated: bool


def parse_tm_frame(p: bytes) -> TmFrame | None:
    """radio-sim이 보내는 TM 전송 프레임(동기 표지로 시작). 첫 IP 단편만 있어도 앞부분 패킷은 푼다."""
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


# ---------------------------------------------------------------- COSMOS 사전

@dataclass
class Item:
    name: str
    offset: int | None   # 비트 위치. None이면 앞에 길이를 모르는 항목이 있어 위치를 모른다
    bits: int            # 0 이하면 나머지 전부
    type: str
    endian: str
    item_bits: int = 0   # 배열 원소 하나의 비트 수


@dataclass
class PacketDef:
    kind: str            # "TM" 또는 "TC"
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
    """항목 줄 하나 → (항목, ID·기본값, 위치를 직접 준 항목인지). 항목 줄이 아니면 None."""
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
            value = _number(rest[2])     # 최소 최대 기본(또는 ID)값
    item_endian = tokens[-1] if tokens[-1] in ENDIANS else endian
    return Item(name=name, offset=offset, bits=bits, type=type_, endian=item_endian, item_bits=item_bits), value, not appended


def parse_cosmos(text: str, default_endian: str = CFS_ENDIAN) -> list[PacketDef]:
    """COSMOS 명령·텔레메트리 정의 → 패킷 정의 목록. ERB 반복 등이 나오면 그 패킷은 그 앞 항목까지만 쓴다."""
    defs: list[PacketDef] = []
    current: PacketDef | None = None
    position: int | None = 0
    frozen = False
    for raw in text.splitlines():
        line = ERB_ENDIAN.sub(default_endian, raw).strip()
        if not line or line.startswith("#"):
            continue
        if "<%" in line:
            frozen = current is not None     # 이 뒤 항목의 위치를 알 수 없다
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


ARRAY_SHOWN = 8   # 배열은 앞 원소 몇 개만 보인다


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
    if item.type in ("UINT", "INT"):   # 비트 필드: 큰 엔디언 비트 번호로 읽는다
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
    """COSMOS 정의에서 읽은 cFS 메시지 사전: 텔레메트리 MID → 정의, (명령 MID, 기능 코드) → 정의."""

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
        """NOS3 gsw/cosmos 폴더의 정의 파일을 모두 읽는다. 폴더가 없으면 빈 사전."""
        files = sorted(cosmos_dir.glob("config/targets/*/cmd_tlm/*.txt")) + sorted(cosmos_dir.glob("COMPONENTS/*/cmd_tlm/*.txt"))
        return cls.from_texts([f.read_text(encoding="utf-8", errors="replace") for f in files])

    def tlm_name(self, mid: int) -> str:
        d = self.tlm.get(mid)
        return d.full_name if d else f"MID 0x{mid:04x}"

    def cmd_name(self, mid: int, fc: int | None) -> str:
        d = self.cmd.get((mid, fc))
        return d.full_name if d else f"MID 0x{mid:04x} function {fc}"

    def decode(self, d: PacketDef, data: bytes) -> list[tuple[str, str]]:
        """패킷 바이트 → (필드, 값). CCSDS 머리 필드는 뺀다. 위치를 모르거나 데이터가 모자라면 거기서 멈춘다."""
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
    """처음 쓸 때 NOS3 COSMOS 정의를 읽어 둔다."""
    global _dictionary
    if _dictionary is None:
        _dictionary = Dictionary.load(default_cosmos_dir())
    return _dictionary


def set_dictionary(d: Dictionary) -> None:
    global _dictionary
    _dictionary = d


# ---------------------------------------------------------------- 웹 콘솔 계층

def _packet(pkt: SpacePacket, detail: bool) -> tuple[dict, dict]:
    """우주 패킷 → (해석 계층, 집계용 요약)."""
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
    if defn and (is_cmd or detail):   # 명령은 드물어 늘 풀고, 텔레메트리는 상세를 볼 때만 푼다
        decoded = d.decode(defn, pkt.data)
        fields += decoded
        if is_cmd:
            params = ", ".join(f"{k}={v}" for k, v in decoded)
    info = {"mid": pkt.mid, "fc": pkt.fc, "seq": pkt.seq, "name": name, "kind": pkt.kind, "params": params}
    if not is_cmd and not pkt.truncated:
        info["data"] = pkt.data   # 위성 상태(satstatus)가 마지막 값을 풀 때 쓴다. 화면 JSON에는 넣지 않는다
    layer = {"name": f"cFS {'command' if is_cmd else 'telemetry'}: {name}", "fields": fields, "summary": name}
    return layer, info


def _short(name: str) -> str:
    """'대상 패킷' → 패킷 이름만(목록 칸이 좁다)."""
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
    """NOS3 연계 UDP 데이터 → 해석 계층(dissect 형식, 'more'에 뒤 계층, 'nos3'에 집계용 요약). NOS3가 아니면 None."""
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


# ---------------------------------------------------------------- 구간 집계

RATE_WINDOW_S = 10.0
COMMAND_LOG = 30
TM_LOG = 20000             # 상태값 추이용 텔레메트리 원본(10분 패스 하나에 약 9000개)
DELIVERY_WINDOW_S = 60.0   # 명령을 본 뒤 이 안에 위성 쪽에서 같은 명령(MID·기능 코드·순서)을 보면 도달로 본다
OPERATOR_WINDOW_S = 10.0   # 운용자 명령이 중계를 지난 뒤 이 안에 COSMOS가 같은 명령을 내면 그 운용자 명령에서 나온 것으로 본다


def command_token(line: str) -> str:
    """명령 이름. 운용자 명령 줄('대상 명령 with 인자 …')에서는 인자 앞의 토큰, 인자가 없으면 끝 토큰이다."""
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
    """NOS3 연계 구간을 관측점별로 센다(console.yaml의 nos3: up·down). 시각은 pcap 시각(시뮬레이션 초)이다.

    - 구간마다 지난 수, 최근 10초 속도, 마지막으로 본 뒤 지난 시간, 앞 구간 대비 비율
    - 상향 첫 구간(COSMOS → CryptoLib)의 명령 기록과, 마지막 구간(위성 수신)에 같은 명령이 닿았는지.
      관측점마다 pcap을 따로 읽어 보는 순서가 섞이므로 pcap 시각으로 맞춘다(COSMOS는 순서 번호를 늘 0으로 보낸다)
    - 하향 마지막 구간(COSMOS 도착)의 텔레메트리 MID별 수·순서 끊김
    - 하향 끝에서 둘째 구간(지상국 수신)의 TM 프레임 마스터 채널 수 건너뜀 = 패스 중 우주 링크에서 잃은 프레임.
      NOS3 radio-sim은 가상 채널 수를 늘 0으로 보내므로 마스터 채널 수를 쓴다. 128 이상 건너뛰면(패스 사이 공백)
      손실로 세지 않는다
    """

    def __init__(self, spec: dict, tm_log: int = TM_LOG, command_log: int | None = None):
        self.spec = spec
        # 기억할 명령 수. 안 주면 지금의 COMMAND_LOG(화면은 최근 것만 본다). 판정이 읽는 쪽은 넉넉히 준다
        self.command_log = COMMAND_LOG if command_log is None else command_log
        self.up = [_Hop(s) for s in spec.get("up", [])]
        self.down = [_Hop(s) for s in spec.get("down", [])]
        self.now = 0.0
        # COSMOS에 닿은 텔레메트리 원본(번호, MID, 이름, 시각, 원본). 상태값 추이가 번호 순으로 한 번씩 읽어 푼다
        self.tm_log: collections.deque = collections.deque(maxlen=tm_log)
        self.tm_n = 0
        # 위성 통신 탑재체가 받은 TC(번호, 시각, 명령 이름). 위성 탭이 "위성에 닿은 명령"을 센다
        self.tc_log: collections.deque = collections.deque(maxlen=tm_log)
        self.tc_n = 0
        self.commands: collections.deque = collections.deque(maxlen=self.command_log)
        # 상향 단계마다 지난 TC 패킷(MID, 기능, 순서, 시각). 명령 하나가 어느 단계까지 닿았는지 맞춘다
        self.arrivals: dict[int, collections.deque] = {i: collections.deque(maxlen=self.command_log * 4)
                                                       for i in range(len(self.up))}
        self.operator: collections.deque = collections.deque(maxlen=self.command_log)   # 운용자 명령(관제실 → COSMOS 중계)
        self.cmd_hop: int | None = None   # COSMOS가 낸 명령(C1)을 본 단계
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
        """한 번 부를 때마다 새로 짓는 짝짓기 조회 둘: (운용자 줄 찾기, 도달 시각 찾기). 덱은 한 번씩만 훑는다.

        - operator_for(c): COSMOS 명령 c를 낸 운용자 명령. 같은 명령 이름(command_token)의 줄 중 덱 순서로 가장
          나중의 것이 바로 앞 OPERATOR_WINDOW_S 안(양끝 포함)에 있으면 그것.
        - reached(c, hop): 명령 c가 상향 단계 hop에 닿은 pcap 시각. (MID, 기능, 순서)가 같은 도착 중 덱 순서로
          처음 것이 DELIVERY_WINDOW_S 안(양끝 포함)에 있으면 그 시각, 없으면 None.
        묶음의 시각이 줄지 않는 순서면(관측점 하나의 pcap을 파일 순서로 읽으면 늘 그렇다) bisect로 같은 답을 찾고,
        아니면 그 묶음만 선형으로 훑는다. 창 비교는 원래 식(빼서 비교)을 그대로 써 부동소수 끝값까지 같다."""
        ops: dict[str, list] = {}
        for o in self.operator:
            ops.setdefault(command_token(o["name"]), []).append(o)
        op_times: dict[str, tuple[list, bool]] = {}
        for tail, g in ops.items():
            times = [o["t"] for o in g]
            op_times[tail] = (times, _non_decreasing(times))
        arrivals: dict[int, dict] = {}   # 단계 → {(MID, 기능, 순서): (시각들, 줄지 않는가)}, 쓸 때 만든다

        def operator_for(c: dict) -> dict | None:
            tail = command_token(c["name"])
            group = ops.get(tail)
            if group is None:
                return None
            times, ordered = op_times[tail]
            if not ordered:
                return next((o for o in reversed(group) if 0 <= c["t"] - o["t"] <= OPERATOR_WINDOW_S), None)
            i = bisect.bisect_right(times, c["t"])   # t <= c.t 중 가장 나중. 더 앞 줄은 더 멀어 창 밖이다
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
            i = bisect.bisect_left(times, c["t"])    # t >= c.t 중 처음. 더 뒤 도착은 더 멀어 창 밖이다
            return times[i] if i < len(times) and times[i] - c["t"] <= DELIVERY_WINDOW_S else None

        return operator_for, reached

    def _command_rows(self) -> list[dict]:
        """명령 표: COSMOS가 낸 명령마다 단계별 도달·지연·경로(운용자/관리). COSMOS까지 못 간 운용자 명령도 넣는다."""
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
        for o in self.operator:   # 중계를 지났지만 COSMOS 명령으로 나가지 않은 것(거절·COSMOS 오류)
            if id(o) not in used:   # used가 곧 어느 명령에 짝지어진 줄들이다
                hops = [i == o["hop"] for i in range(n)]
                rows.append({"t": round(o["t"], 3), "name": o["name"], "params": "", "mid": "", "seq": None,
                             "delivered": False, "hops": hops, "via": "operator", "latency_ms": None})
        return sorted(rows, key=lambda r: r["t"], reverse=True)

    def command_chains(self) -> list[dict]:
        """명령별 단계 시각(오래된 것부터). 판정이 읽는 원천이며 `_command_rows`와 같은 짝짓기를 쓴다.

        hops는 상향 단계("흐름@관측점")마다 그 명령이 닿은 pcap 시각, 못 닿았으면 None.
        t는 지상 송신 시각: 운용자 중계를 지났으면 그 시각, 아니면 COSMOS가 낸 시각.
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
        for o in self.operator:   # 중계를 지났지만 COSMOS 명령으로 나가지 않은 것
            if id(o) not in used:   # used가 곧 어느 명령에 짝지어진 줄들이다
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
        """텔레메트리 MID별 마지막 원본 데이터: {mid: {"name", "data", "age"}}. 위성 상태 화면이 쉬운 값으로 푼다."""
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

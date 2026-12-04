"""시험용 CF PDU 패킷: cFS 텔레메트리 머리 16 B 뒤에 CFDP PDU를 붙인다(cf_codec.c의 배치)."""
import struct

MID = 0x0FFD


def pdu_packet(kind, tsn=1, src=24, dst=12594, offset=0, length=200, size=1000, eid_len=2, tsn_len=1, flags=None):
    """kind: data | eof | metadata | ack. 돌려주는 값은 우주 패킷 전체다."""
    if kind == "data":
        body = struct.pack("!I", offset) + bytes(length)
        first = 0x34 if flags is None else flags          # 버전 1, 파일 데이터, 비확인 모드
    else:
        first = 0x24 if flags is None else flags          # 버전 1, 파일 지시, 비확인 모드
        if kind == "eof":
            body = bytes([0x04, 0x00]) + struct.pack("!II", 0xDEADBEEF, size)
        elif kind == "metadata":
            body = bytes([0x07, 0x00]) + struct.pack("!I", size) + b"\x0a/data/a.bin" + b"\x05/tmp/"
        else:
            body = bytes([0x06, 0x00, 0x00])
    ids = src.to_bytes(eid_len, "big") + tsn.to_bytes(tsn_len, "big") + dst.to_bytes(eid_len, "big")
    pdu = bytes([first]) + struct.pack("!H", len(body)) + bytes([((eid_len - 1) << 4) | (tsn_len - 1)]) + ids + body
    rest = bytes(6) + bytes(4) + pdu                       # 시각 6 B + 채움 4 B + PDU
    return struct.pack("!HHH", MID, 0xC000, len(rest) - 1) + rest


def tm_row(n, t, data, mid=MID, name="CF PDU"):
    """`LinkMonitor.tm_log`의 한 줄."""
    return (n, mid, name, t, data)

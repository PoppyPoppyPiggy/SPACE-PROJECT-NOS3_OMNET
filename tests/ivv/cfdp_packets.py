"""CF PDU packets for tests: a CFDP PDU after the 16 B cFS telemetry header (layout of cf_codec.c)."""
import struct

MID = 0x0FFD


def pdu_packet(kind, tsn=1, src=24, dst=12594, offset=0, length=200, size=1000, eid_len=2, tsn_len=1, flags=None):
    """kind: data | eof | metadata | ack. The return value is the whole space packet."""
    if kind == "data":
        body = struct.pack("!I", offset) + bytes(length)
        first = 0x34 if flags is None else flags          # version 1, file data, unacknowledged mode
    else:
        first = 0x24 if flags is None else flags          # version 1, file directive, unacknowledged mode
        if kind == "eof":
            body = bytes([0x04, 0x00]) + struct.pack("!II", 0xDEADBEEF, size)
        elif kind == "metadata":
            body = bytes([0x07, 0x00]) + struct.pack("!I", size) + b"\x0a/data/a.bin" + b"\x05/tmp/"
        else:
            body = bytes([0x06, 0x00, 0x00])
    ids = src.to_bytes(eid_len, "big") + tsn.to_bytes(tsn_len, "big") + dst.to_bytes(eid_len, "big")
    pdu = bytes([first]) + struct.pack("!H", len(body)) + bytes([((eid_len - 1) << 4) | (tsn_len - 1)]) + ids + body
    rest = bytes(6) + bytes(4) + pdu                       # time 6 B + padding 4 B + PDU
    return struct.pack("!HHH", MID, 0xC000, len(rest) - 1) + rest


def tm_row(n, t, data, mid=MID, name="CF PDU"):
    """One line of `LinkMonitor.tm_log`."""
    return (n, mid, name, t, data)

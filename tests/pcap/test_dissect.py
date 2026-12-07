"""Web console dissector (console/dissect.py) tests: synthetic frames are decoded layer by layer."""
import importlib.util
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import dissect  # noqa: E402

FCS = b"\0\0\0\0"   # adds a 4-byte FCS at the end of the frame, as in INET pcap


def ipv4_header(src_ip, dst_ip, proto, ipid, body_len):
    return struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + body_len, ipid, 0, 64, proto, 0,
                       bytes(map(int, src_ip.split("."))), bytes(map(int, dst_ip.split("."))))


def frame(src_ip, dst_ip, sport, dport, payload, flags=0x18):
    tcp = struct.pack("!HHIIBBHHH", sport, dport, 1, 1, 5 << 4, flags, 65535, 0, 0) + payload
    eth = bytes.fromhex("0aaa0000000c" "02000a0a140a" "0800")
    return eth + ipv4_header(src_ip, dst_ip, 6, 7, len(tcp)) + tcp + FCS


def test_pg_query_layer():
    q = b"Q" + struct.pack("!I", 4 + 18) + b"select 'flow-F0c'\0"
    d = dissect.dissect(frame("10.10.20.10", "10.10.30.20", 54000, 5432, q))
    assert d["proto"] == "pg" and [l["name"] for l in d["layers"]] == ["Ethernet II", "IPv4", "TCP", "PostgreSQL"]
    assert ("Query", "select 'flow-F0c'") in d["layers"][-1]["fields"]
    assert d["payload_len"] == len(q)  # the FCS does not go into the payload


def test_http_layer_and_hexdump():
    d = dissect.dissect(frame("10.20.20.10", "10.10.30.10", 47000, 443, b"GET /F2a HTTP/1.1\r\nHost: x\r\n\r\n"))
    assert d["proto"] == "http" and d["app"].startswith("GET /F2a")
    assert dissect.hexdump(b"\x00" * 20)[0].startswith("0000  00 00")


# ---- OT and space devices (same byte format as live_ot/services/ot_sim.py)
_spec = importlib.util.spec_from_file_location("ot_sim", REPO / "live_ot" / "services" / "ot_sim.py")
ot_sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ot_sim)


def test_ccsds_tc_and_tm():
    tc = ot_sim.ccsds_pack(0x081, True, 160, {"cmd": "HK_REQ", "src": "gn-ccs"})
    d = dissect.dissect(frame("10.20.20.10", "10.20.10.10", 53780, 5001, tc))
    assert d["proto"] == "ccsds" and d["app"] == "TC HK_REQ (APID 0x081, seq 160)"
    tm = ot_sim.ccsds_pack(0x101, False, 160, {"bus_v": 28.2, "ack": "HK_REQ"})
    d = dissect.dissect(frame("10.20.10.10", "10.20.20.10", 5001, 53780, tm + tm))   # two packets in one segment
    assert d["proto"] == "ccsds" and d["app"].count("TM seq 160") == 2
    assert ("TM primary header", "APID 0x101 satellite bus (EGSE) · sequence 160 · length %d B" % (len(tm) - 6)) in d["layers"][-1]["fields"]


def test_modbus_read_registers():
    req = struct.pack("!HHHB", 7, 0, 6, 1) + struct.pack("!BHH", 3, 0, 6)
    d = dissect.dissect(frame("10.20.20.11", "10.20.10.11", 39714, 502, req))
    assert d["proto"] == "modbus" and d["app"] == "Register read request 0..5"
    regs = [3000, 1259, 1109, 2, 77, 0]                       # 1e-3 mbar, 25.9 °C, 10.9 °C, high vacuum
    resp = bytes([3, 12]) + struct.pack("!6H", *regs)
    d = dissect.dissect(frame("10.20.10.11", "10.20.20.11", 502, 39714, struct.pack("!HHHB", 7, 0, len(resp) + 1, 1) + resp))
    assert d["proto"] == "modbus" and "Chamber pressure 1.00e-03 mbar" in d["app"] and "Chamber temperature 25.9 °C" in d["app"]
    assert ("Vacuum pump [3]", "2 → high vacuum") in d["layers"][-1]["fields"]


def test_acu_line_protocol():
    d = dissect.dissect(frame("10.30.20.11", "10.30.10.11", 51656, 5200, b"POINT 7.20 38.90\n"))
    assert d["proto"] == "acu" and d["app"] == "POINT 7.20 38.90"
    d = dissect.dissect(frame("10.30.10.11", "10.30.20.11", 5200, 51656, b"ACU TRACK az=7.20 el=38.90 err=0.07\n"))
    assert d["proto"] == "acu" and d["app"].startswith("ACU TRACK")


def test_acu_reply_gives_pointing_and_error():
    # err in the ACU reply is the difference (degrees) from the satellite direction measured by the INET antenna mount. If INET does not answer, '?' comes
    assert dissect.acu_reply(b"ACU TRACK az=123.40 el=45.60 err=0.12\n") == {
        "state": "TRACK", "az": 123.4, "el": 45.6, "err": 0.12}
    assert dissect.acu_reply(b"ACU STOW az=10.00 el=2.00 err=?\n")["err"] is None
    assert dissect.acu_reply(b"POINT 123.40 45.60\n") is None
    assert dissect.acu_reply(b"ACU TRACK az=x el=1\n") is None
    assert dissect.acu_reply(b"ACU TRACK az=. el=1.2.3 err=0\n") is None   # dropped if not a number


def udp_frame(src_ip, dst_ip, sport, dport, payload):
    udp = struct.pack("!HHHH", sport, dport, 8 + len(payload), 0) + payload
    eth = bytes.fromhex("0aaa0000000c" "02000a1e0a0a" "0800")
    return eth + ipv4_header(src_ip, dst_ip, 17, 9, len(udp)) + udp + FCS


def test_space_link_udp_ccsds_beacon_and_ping():
    beacon = ot_sim.ccsds_pack(0x301, False, 42, {"lat": 34.9, "lon": 130.1, "beacon": 42})
    d = dissect.dissect(udp_frame("10.30.1.10", "10.30.10.10", 8010, 8011, beacon))
    assert d["proto"] == "ccsds" and "TM seq 42" in d["app"]
    assert any("satellite beacon" in v for _, v in d["layers"][-1]["fields"])
    d = dissect.dissect(udp_frame("10.30.1.10", "10.30.10.10", 40000, 8011, b"PING S2"))
    assert d["proto"] == "ccsds" and d["app"] == "PING S2"

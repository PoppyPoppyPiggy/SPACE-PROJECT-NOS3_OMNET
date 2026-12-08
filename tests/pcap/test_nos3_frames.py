"""NOS3 link section decoding (console/nos3_link.py) tests: uses command, telemetry and TC/TM frames taken from real run pcaps.

The samples (data/nos3_samples.json) were taken from jn_fw_ctl.pcap and jn_gs_rf.pcap of a live_ot run (2026-11-16).
"""
import collections
import json
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
sys.path.insert(0, str(REPO / "live_ot" / "services"))
import dissect  # noqa: E402
import nos3_link as nos3  # noqa: E402
import ot_sim  # noqa: E402

SAMPLES = json.loads((Path(__file__).parent / "data" / "nos3_samples.json").read_text())


def payload(name: str) -> bytes:
    return bytes.fromhex(SAMPLES[name]["udp_payload"])


def frame(name: str) -> bytes:
    return bytes.fromhex(SAMPLES[name]["first_frame"])


# a shortened COSMOS definition format (cmd_tlm/*.txt in NOS3 gsw/cosmos)
COSMOS_TEXT = '''
COMMAND TO TO_ENABLE_OUTPUT <%= CosmosCfsConfig::PROCESSOR_ENDIAN %> "TO Enable Output Command"
  APPEND_PARAMETER CCSDS_STREAMID 16 UINT MIN_UINT16 MAX_UINT16 0x1880 "CCSDS Packet Identification"  BIG_ENDIAN
  APPEND_PARAMETER CCSDS_SEQUENCE 16 UINT MIN_UINT16 MAX_UINT16 0xC000 "CCSDS Packet Sequence Control" BIG_ENDIAN
  APPEND_PARAMETER CCSDS_LENGTH 16 UINT MIN_UINT16 MAX_UINT16 19 "CCSDS Packet Data Length" BIG_ENDIAN
  APPEND_PARAMETER CCSDS_FC 8  UINT MIN_UINT8 MAX_UINT8 2 "CCSDS Command Function Code"
  APPEND_PARAMETER CCSDS_CHECKSUM 8  UINT MIN_UINT8 MAX_UINT8 0 "CCSDS Command Checksum"
  APPEND_PARAMETER DEST_IP 128 STRING "radio-sim" "Destination IP"
  APPEND_PARAMETER DEST_PORT 16 UINT MIN_UINT16 MAX_UINT16 5011 "Destination Port"

COMMAND TO TO_RESUME_OUTPUT <%= CosmosCfsConfig::PROCESSOR_ENDIAN %> "TO Resume Output Command"
  APPEND_PARAMETER CCSDS_STREAMID 16 UINT MIN_UINT16 MAX_UINT16 0x1880 "CCSDS Packet Identification"  BIG_ENDIAN
  APPEND_PARAMETER CCSDS_SEQUENCE 16 UINT MIN_UINT16 MAX_UINT16 0xC000 "" BIG_ENDIAN
  APPEND_PARAMETER CCSDS_LENGTH 16 UINT MIN_UINT16 MAX_UINT16 1 "" BIG_ENDIAN
  APPEND_PARAMETER CCSDS_FC 8 UINT MIN_UINT8 MAX_UINT8 5 "CCSDS Command Function Code"
  APPEND_PARAMETER CCSDS_CHECKSUM 8 UINT MIN_UINT8 MAX_UINT8 0 ""

TELEMETRY NOVATEL_OEM615 NOVATEL_OEM615_DATA_TLM <%= CosmosCfsConfig::PROCESSOR_ENDIAN %> "NOVATEL_OEM615_Device_tlm_t"
  APPEND_ID_ITEM CCSDS_STREAMID 16 UINT 0x0871 "CCSDS Packet Identification" BIG_ENDIAN
  APPEND_ITEM CCSDS_SEQUENCE 16 UINT "CCSDS Packet Sequence Control" BIG_ENDIAN
  APPEND_ITEM CCSDS_LENGTH 16 UINT "CCSDS Packet Data Length" BIG_ENDIAN
  APPEND_ITEM CCSDS_SECONDS 32 UINT "" BIG_ENDIAN
  APPEND_ITEM CCSDS_SUBSECS 16 UINT "" BIG_ENDIAN
  APPEND_ITEM WEEKS 16 UINT "GPS weeks"   # end-of-line comment
    UNITS weeks w
  APPEND_ITEM SPARE 16 UINT ""
  APPEND_ITEM SECONDS_INTO_WEEK 32 UINT "Seconds into the week"
  APPEND_ITEM FRACTIONS 64 FLOAT "Fractions of a second"
  APPEND_ITEM ECEF_X 64 FLOAT "ECEF X"

TELEMETRY LC LC_HKPACKET LITTLE_ENDIAN "loop"
  APPEND_ID_ITEM CCSDS_STREAMID 16 UINT 0x08A7 "" BIG_ENDIAN
  APPEND_ITEM CCSDS_SEQUENCE 16 UINT "" BIG_ENDIAN
  APPEND_ITEM CCSDS_LENGTH 16 UINT "" BIG_ENDIAN
  APPEND_ITEM FIRST 8 UINT ""
  <% (0..3).each do |x| %>
    APPEND_ITEM WP_<%= x %> 2 UINT ""
  <% end %>
  APPEND_ITEM AFTER 8 UINT ""
'''


@pytest.fixture
def dictionary():
    d = nos3.Dictionary.from_texts([COSMOS_TEXT])
    nos3.set_dictionary(d)
    yield d
    nos3.set_dictionary(nos3.Dictionary())   # so the dictionary does not carry over to other tests


# ---------------------------------------------------------------- space packets and frames

def test_command_packet_header():
    pkts = nos3.space_packets(payload("cmd_fc2"))
    assert len(pkts) == 1
    p = pkts[0]
    assert (p.kind, p.apid, p.mid, p.fc, p.length) == ("TC", 0x080, 0x1880, 2, 20)


def test_tc_frame_from_cryptolib():
    f = nos3.parse_tc_frame(payload("tc_frame"))
    assert f is not None
    assert (f.scid, f.vcid, f.bypass, f.length, f.spi) == (3, 0, True, 46, 1)
    assert len(f.iv) == nos3.SDLS_IV_LEN
    assert [(p.mid, p.fc) for p in f.packets] == [(0x1880, 2)]


def test_tm_frame_with_idle_fill():
    f = nos3.parse_tm_frame(payload("tm_frame"))
    assert f is not None
    assert (f.scid, f.vcid, f.mc_count, f.vc_count, f.spi) == (3, 1, 1, 0, 5)
    assert [(p.mid, p.seq, p.length) for p in f.packets] == [(0x0871, 1650, 84)]
    assert f.idle_bytes == 1676 and not f.truncated


def test_tm_frame_first_fragment_only():
    # a 1790 B frame is split into IP fragments. The telemetry packet is visible from the first fragment (1472 B) alone
    f = nos3.parse_tm_frame(payload("tm_frame")[:1472])
    assert [p.mid for p in f.packets] == [0x0871]
    assert f.truncated


def test_ot_sim_space_link_is_not_a_nos3_frame():
    # the OT simulator (FEP ↔ satellite) uses the same UDP 8010·8011. Its CCSDS+JSON packets are not taken for NOS3 frames
    tc = ot_sim.ccsds_pack(0x301, True, 7, {"cmd": "PING"})
    tm = ot_sim.ccsds_pack(0x302, False, 7, {"lat": 1.0})
    assert nos3.parse_tc_frame(tc) is None and nos3.parse_tm_frame(tc) is None
    assert nos3.parse_tc_frame(tm) is None and nos3.parse_tm_frame(tm) is None


# ---------------------------------------------------------------- COSMOS dictionary

def test_dictionary_names_and_command_fields(dictionary):
    assert dictionary.tlm_name(0x0871) == "NOVATEL_OEM615 NOVATEL_OEM615_DATA_TLM"
    assert dictionary.cmd_name(0x1880, 2) == "TO TO_ENABLE_OUTPUT"
    assert dictionary.cmd_name(0x1880, 5) == "TO TO_RESUME_OUTPUT"
    fields = dict(dictionary.decode(dictionary.cmd[(0x1880, 2)], payload("cmd_fc2")))
    assert fields == {"DEST_IP": "radio-sim", "DEST_PORT": "5011"}   # numbers are cFS (x86) little endian


def test_dictionary_telemetry_fields(dictionary):
    data = payload("tlm_0871")
    fields = dict(dictionary.decode(dictionary.tlm[0x0871], data))
    assert set(fields) == {"WEEKS", "SPARE", "SECONDS_INTO_WEEK", "FRACTIONS", "ECEF_X"}
    assert fields["WEEKS"] == str(struct.unpack("<H", data[12:14])[0])
    assert "CCSDS_SEQUENCE" not in fields          # header fields are shown separately in the packet layer


def test_dictionary_stops_at_erb_loop(dictionary):
    # a definition with an ERB loop (<% ... %>) is decoded only up to it (the position of later fields is unknown)
    names = [i.name for i in dictionary.tlm[0x08A7].items]
    assert names[-1] == "FIRST"


def test_unknown_ids_without_dictionary():
    d = nos3.Dictionary()
    assert d.tlm_name(0x0871) == "MID 0x0871"
    assert d.cmd_name(0x1880, 2) == "MID 0x1880 function 2"


# ---------------------------------------------------------------- together with the web console dissector (dissect)

def test_dissect_command_to_cryptolib(dictionary):
    d = dissect.dissect(frame("cmd_fc2"))
    assert d["proto"] == "nos3"
    assert "TO_ENABLE_OUTPUT" in d["app"]
    assert d["nos3"]["kind"] == "cmd" and d["nos3"]["packets"][0]["name"] == "TO TO_ENABLE_OUTPUT"
    names = [layer["name"] for layer in d["layers"]]
    assert names[:3] == ["Ethernet II", "IPv4", "UDP"]
    assert any("DEST_IP" == k for layer in d["layers"] for k, _ in layer["fields"])


def test_dissect_tm_frame_summary_without_field_decoding(dictionary):
    d = dissect.dissect(frame("tm_frame"), detail=False)   # for the packet list: fields are not decoded
    assert d["proto"] == "nos3"
    assert d["nos3"]["kind"] == "tm_frame"
    assert d["nos3"]["frame"]["vc_count"] == 0 and d["nos3"]["frame"]["mc_count"] == 1
    assert d["nos3"]["packets"][0]["name"] == "NOVATEL_OEM615 NOVATEL_OEM615_DATA_TLM"
    assert not any(k == "ECEF_X" for layer in d["layers"] for k, _ in layer["fields"])


def test_dissect_telemetry_to_cosmos_with_fields(dictionary):
    d = dissect.dissect(frame("tlm_0871"))
    assert d["nos3"]["kind"] == "tlm"
    assert any(k == "ECEF_X" for layer in d["layers"] for k, _ in layer["fields"])


def test_dissect_later_ip_fragment_is_not_parsed_as_udp():
    first = frame("tm_frame")
    ip = bytearray(first[14:34])
    struct.pack_into("!H", ip, 6, (1472 + 8) // 8)        # second fragment header with only the fragment offset changed
    second = first[:14] + bytes(ip) + b"\x00" * 40
    d = dissect.dissect(second)
    assert d["proto"] == "other" and d["frag_offset"] == 1480
    assert d["layers"][-1]["name"] == "IPv4 fragment"


def test_dissect_ot_sim_space_link_stays_ccsds():
    tc = ot_sim.ccsds_pack(0x301, True, 7, {"cmd": "PING"})
    udp = struct.pack("!HHHH", 40000, 8010, 8 + len(tc), 0) + tc
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(udp), 9, 0, 64, 17, 0, bytes([10, 30, 10, 10]),
                     bytes([10, 30, 1, 10]))
    d = dissect.dissect(b"\x02" * 12 + b"\x08\x00" + ip + udp)
    assert d["proto"] == "ccsds"


# ---------------------------------------------------------------- link section aggregation

HOPS = {"up": [{"flow": "C1", "site": "ctl", "label": "COSMOS → CryptoLib"},
               {"flow": "S3", "site": "gs", "label": "ground station sends"},
               {"flow": "S3", "site": "sat", "label": "satellite receives"}],
        "down": [{"flow": "S4", "site": "sat", "label": "satellite sends"},
                 {"flow": "S4", "site": "gs", "label": "ground station receives"},
                 {"flow": "C2", "site": "ctl", "label": "CryptoLib → COSMOS"}]}


def info(kind, packets, frame=None):
    return {"kind": kind, "packets": packets, "frame": frame or {}}


def test_link_monitor_counts_hops_rates_and_delivery():
    m = nos3.LinkMonitor(HOPS)
    cmd = {"mid": 0x1880, "fc": 2, "seq": 0, "name": "TO TO_ENABLE_OUTPUT", "kind": "TC", "params": "DEST_PORT=5011"}
    m.observe("C1", "ctl", info("cmd", [cmd]), t=10.0)
    m.observe("S3", "gs", info("tc_frame", [cmd]), t=10.1)
    assert m.snapshot()["commands"][0]["delivered"] is False
    m.observe("S3", "sat", info("tc_frame", [cmd]), t=10.2)
    snap = m.snapshot()
    assert [h["count"] for h in snap["up"]] == [1, 1, 1]
    assert snap["commands"][0]["delivered"] is True
    assert snap["commands"][0]["name"] == "TO TO_ENABLE_OUTPUT"


def test_link_monitor_telemetry_sequence_gaps_and_frame_loss():
    m = nos3.LinkMonitor(HOPS)
    tlm = {"mid": 0x0871, "fc": None, "name": "NOVATEL_OEM615 NOVATEL_OEM615_DATA_TLM", "kind": "TM"}
    for seq, t in [(100, 1.0), (101, 2.0), (104, 3.0)]:       # 102·103 are missing
        m.observe("C2", "ctl", info("tlm", [dict(tlm, seq=seq)]), t=t)
    for mc, t in [(5, 1.0), (6, 2.0), (9, 3.0)]:              # ground station received frames 7·8 are missing (master channel count)
        m.observe("S4", "gs", info("tm_frame", [], {"vc_count": 0, "mc_count": mc}), t=t)
    m.observe("S4", "gs", info("tm_frame", [], {"vc_count": 0, "mc_count": 200}), t=4.0)   # the gap between passes is not a loss
    for t in (1.0, 1.5, 2.0, 2.5, 3.0):
        m.observe("S4", "sat", info("tm_frame", [], {"vc_count": 0, "mc_count": 0}), t=t)
    snap = m.snapshot()
    row = snap["telemetry"][0]
    assert (row["mid"], row["count"], row["gaps"], row["last_seq"]) == ("0x0871", 3, 2, 104)
    assert snap["downlink"]["frame_gaps"] == 2
    down = {h["site"] + h["flow"]: h for h in snap["down"]}
    assert down["satS4"]["count"] == 5 and down["gsS4"]["count"] == 4
    assert snap["down"][1]["ratio"] == pytest.approx(4 / 5)   # ratio passed relative to the previous section


def test_link_monitor_command_log_size_is_a_constructor_argument(monkeypatch):
    # M2: the writer of the command record read by the verdict sets the size (console 500, runner re-read 2000). If not given, the module value (now 30)
    m = nos3.LinkMonitor(HOPS, command_log=7)
    assert m.commands.maxlen == 7 and m.operator.maxlen == 7 and m.arrivals[0].maxlen == 28
    monkeypatch.setattr(nos3, "COMMAND_LOG", 30)
    d = nos3.LinkMonitor(HOPS)
    assert d.commands.maxlen == 30 and d.arrivals[0].maxlen == 120
    cmd = {"mid": 0x1880, "fc": 2, "seq": 0, "name": "TO TO_ENABLE_OUTPUT", "kind": "TC", "params": ""}
    for i in range(10):
        m.observe("C1", "ctl", info("cmd", [dict(cmd, seq=i)]), t=float(i))
    assert len(m.command_chains()) == 7


def test_link_monitor_keeps_telemetry_log_for_trends():
    # The state value trend (satstatus.Trends) reads each once in number order: (number, MID, name, time, raw).
    # Only packets with raw data in the COSMOS arrival section, up to the set count
    m = nos3.LinkMonitor(HOPS, tm_log=3)
    tlm = {"mid": 0x091A, "fc": None, "name": "GENERIC_EPS GENERIC_EPS_HK_TLM", "kind": "TM"}
    for seq in (1, 2, 3, 4):
        m.observe("C2", "ctl", info("tlm", [dict(tlm, seq=seq, data=bytes([seq]))]), t=float(seq))
    m.observe("C2", "ctl", info("tlm", [dict(tlm, seq=5)]), t=5.0)                  # no raw data
    m.observe("S4", "sat", info("tm_frame", [dict(tlm, seq=6, data=b"x")]), t=6.0)  # satellite send section
    assert [(n, mid, t, data) for n, mid, _, t, data in m.tm_log] == [
        (2, 0x091A, 2.0, b"\x02"), (3, 0x091A, 3.0, b"\x03"), (4, 0x091A, 4.0, b"\x04")]


def test_link_monitor_logs_commands_reaching_the_satellite():
    # only the last uplink section (TC frames received by the satellite communication payload) is kept as (number, time, command name)
    m = nos3.LinkMonitor(HOPS)
    cmd = {"mid": 0x1880, "fc": 0, "seq": 0, "name": "TO TO_NOOP", "kind": "TC"}
    m.observe("C1", "ctl", info("cmd", [cmd]), t=10.0)
    m.observe("S3", "gs", info("tc_frame", [cmd]), t=10.1)
    m.observe("S3", "sat", info("tc_frame", [cmd]), t=10.2)
    assert list(m.tc_log) == [(1, 10.2, "TO TO_NOOP")]


def test_link_monitor_delivery_is_order_independent():
    # observation point pcaps are read separately, so a satellite-side frame can be seen before the command. Matched by pcap time
    m = nos3.LinkMonitor(HOPS)
    enable = {"mid": 0x1880, "fc": 2, "seq": 0, "name": "TO TO_ENABLE_OUTPUT", "kind": "TC"}
    resume = dict(enable, fc=5, name="TO TO_RESUME_OUTPUT")
    m.observe("S3", "sat", info("tc_frame", [enable]), t=10.2)
    m.observe("C1", "ctl", info("cmd", [enable]), t=10.0)
    m.observe("C1", "ctl", info("cmd", [resume]), t=10.1)          # this command did not reach the satellite
    m.observe("C1", "ctl", info("cmd", [enable]), t=500.0)         # the same command much later: not counted as the earlier arrival
    delivered = [(c["name"], c["t"], c["delivered"]) for c in m.snapshot()["commands"]]
    assert delivered == [("TO TO_ENABLE_OUTPUT", 500.0, False), ("TO TO_RESUME_OUTPUT", 10.1, False),
                         ("TO TO_ENABLE_OUTPUT", 10.0, True)]


# ---------------------------------------------------------------- in-band command path (control room → COSMOS relay) and arrival per stage

OP_HOPS = {"up": [{"flow": "O7", "site": "sup", "label": "control room → COSMOS"}] + HOPS["up"], "down": HOPS["down"]}


def test_command_records_each_hop_reached_and_latency():
    m = nos3.LinkMonitor(OP_HOPS)
    noop = {"mid": 0x1880, "fc": 0, "seq": 0, "name": "TO TO_NOOP", "kind": "TC"}
    m.observe("O7", "sup", info("opcmd", [{"kind": "OPCMD", "name": "CFS_RADIO TO_NOOP"}]), t=9.8)
    m.observe("C1", "ctl", info("cmd", [noop]), t=10.0)
    m.observe("S3", "gs", info("tc_frame", [noop]), t=10.1)
    m.observe("S3", "sat", info("tc_frame", [noop]), t=10.25)
    c = m.snapshot()["commands"][0]
    assert c["via"] == "operator" and c["hops"] == [True, True, True, True]
    assert c["delivered"] is True and c["latency_ms"] == 450   # from when the control room sent it to when the satellite received it
    assert [h["count"] for h in m.snapshot()["up"]] == [1, 1, 1, 1]


def test_management_path_command_and_stuck_operator_command():
    m = nos3.LinkMonitor(OP_HOPS)
    enable = {"mid": 0x1880, "fc": 2, "seq": 0, "name": "TO TO_ENABLE_OUTPUT", "kind": "TC"}
    m.observe("C1", "ctl", info("cmd", [enable]), t=20.0)                 # a command that came in over the out-of-band management path (docker exec)
    m.observe("O7", "sup", info("opcmd", [{"kind": "OPCMD", "name": "CFS_RADIO TO_NOOP"}]), t=40.0)   # stopped at COSMOS
    rows = {c["name"]: c for c in m.snapshot()["commands"]}
    assert rows["TO TO_ENABLE_OUTPUT"]["via"] == "management" and rows["TO TO_ENABLE_OUTPUT"]["hops"] == [False, True, False, False]
    stuck = rows["CFS_RADIO TO_NOOP"]
    assert stuck["via"] == "operator" and stuck["hops"] == [True, False, False, False] and stuck["delivered"] is False


def test_command_chains_give_each_hop_time():
    hops = {"up": [{"flow": "O7", "site": "sup"}] + HOPS["up"], "down": HOPS["down"]}
    m = nos3.LinkMonitor(hops)
    cmd = {"mid": 0x18B3, "fc": 0, "seq": 0, "name": "CF CF_NOOP", "kind": "TC", "params": ""}
    m.observe("O7", "sup", info("opcmd", [{"name": "CFS_RADIO CF_NOOP"}]), t=9.9)
    m.observe("C1", "ctl", info("cmd", [cmd]), t=10.0)
    m.observe("S3", "gs", info("tc_frame", [cmd]), t=10.1)
    m.observe("O7", "sup", info("opcmd", [{"name": "CFS_RADIO NOPE"}]), t=20.0)   # a line COSMOS did not send
    assert m.command_chains() == [
        {"t": 9.9, "name": "CF CF_NOOP", "mid": 0x18B3, "fc": 0, "via": "operator",
         "hops": {"O7@sup": 9.9, "C1@ctl": 10.0, "S3@gs": 10.1, "S3@sat": None}},
        {"t": 20.0, "name": "CFS_RADIO NOPE", "mid": None, "fc": None, "via": "operator",
         "hops": {"O7@sup": 20.0, "C1@ctl": None, "S3@gs": None, "S3@sat": None}}]


def test_operator_line_with_arguments_pairs_with_the_cosmos_command():
    """An operator line is one line with arguments, and a COSMOS command name has no arguments. Pairing is by command name."""
    m = nos3.LinkMonitor(OP_HOPS)
    mode = {"mid": 0x1940, "fc": 2, "seq": 3, "name": "GENERIC_ADCS GENERIC_ADCS_SET_MODE_CC", "kind": "TC"}
    line = "GENERIC_ADCS_RADIO GENERIC_ADCS_SET_MODE_CC with GNC_MODE 'INERTIAL_MODE'"
    m.observe("O7", "sup", info("opcmd", [{"kind": "OPCMD", "name": line}]), t=9.8)
    m.observe("C1", "ctl", info("cmd", [mode]), t=10.0)
    m.observe("S3", "gs", info("tc_frame", [mode]), t=10.1)
    rows = m.snapshot()["commands"]
    assert [(c["name"], c["via"], c["hops"]) for c in rows] == [
        ("GENERIC_ADCS GENERIC_ADCS_SET_MODE_CC", "operator", [True, True, True, False])]
    assert m.command_chains()[0]["hops"]["O7@sup"] == 9.8


def test_command_token_is_the_name_before_the_arguments():
    assert nos3.command_token("CFS_RADIO TO_NOOP") == "TO_NOOP"
    assert nos3.command_token("TO TO_NOOP") == "TO_NOOP"
    assert nos3.command_token("CFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011") == "TO_ENABLE_OUTPUT"
    assert nos3.command_token("CFS_RADIO CF_TX_FILE with CLASS 0, SRCFILENAME '/data/dummy.txt'") == "CF_TX_FILE"
    assert nos3.command_token("") == ""


# ---------------------------------------------------------------- command pairing: equivalence and workload tests with the pre-optimisation algorithm as the answer
# The ref_* functions below are the answer (oracle), copied as is from _reached/_operator_for/_command_rows/command_chains before optimisation.
# The new implementation must give the same output (window ends included, same times, unsorted bundles included) and scan the deque only a few times.

def ref_reached(m, c, hop):
    return next((t for mid, fc, seq, t in m.arrivals[hop]
                 if mid == c["mid"] and fc == c["fc"] and seq == c["seq"] and 0 <= t - c["t"] <= nos3.DELIVERY_WINDOW_S), None)


def ref_operator_for(m, c):
    tail = c["name"].split(" ")[-1]
    return next((o for o in reversed(m.operator)
                 if o["name"].split(" ")[-1] == tail and 0 <= c["t"] - o["t"] <= nos3.OPERATOR_WINDOW_S), None)


def ref_rows(m):
    n, last = len(m.up), len(m.up) - 1
    rows, used = [], set()
    for c in m.commands:
        op = ref_operator_for(m, c)
        hops = [False] * n
        for i in range(n):
            if i == m.cmd_hop:
                hops[i] = True
            elif op is not None and i == op["hop"]:
                hops[i] = True
            elif m.cmd_hop is not None and i > m.cmd_hop:
                hops[i] = ref_reached(m, c, i) is not None
        sat_t = ref_reached(m, c, last) if last > (m.cmd_hop or 0) else None
        start = op["t"] if op else c["t"]
        if op:
            used.add(id(op))
        rows.append({"t": round(start, 3), "name": c["name"], "params": c["params"], "mid": f"0x{c['mid']:04x}",
                     "seq": c["seq"], "delivered": sat_t is not None, "hops": hops,
                     "via": "operator" if op else "management",
                     "latency_ms": round((sat_t - start) * 1000) if sat_t is not None else None})
    for o in m.operator:
        if id(o) not in used and not any(ref_operator_for(m, c) is o for c in m.commands):
            hops = [i == o["hop"] for i in range(n)]
            rows.append({"t": round(o["t"], 3), "name": o["name"], "params": "", "mid": "", "seq": None,
                         "delivered": False, "hops": hops, "via": "operator", "latency_ms": None})
    return sorted(rows, key=lambda r: r["t"], reverse=True)


def ref_chains(m):
    keys = [f"{h['flow']}@{h['site']}" for h in m.spec.get("up", [])]
    n = len(keys)
    chains, used = [], set()
    for c in m.commands:
        op = ref_operator_for(m, c)
        times = [None] * n
        for i in range(n):
            if i == m.cmd_hop:
                times[i] = c["t"]
            elif op is not None and i == op["hop"]:
                times[i] = op["t"]
            elif m.cmd_hop is not None and i > m.cmd_hop:
                times[i] = ref_reached(m, c, i)
        if op:
            used.add(id(op))
        chains.append({"t": op["t"] if op else c["t"], "name": c["name"], "mid": c["mid"], "fc": c["fc"],
                       "via": "operator" if op else "management", "hops": dict(zip(keys, times))})
    for o in m.operator:
        if id(o) not in used and not any(ref_operator_for(m, c) is o for c in m.commands):
            chains.append({"t": o["t"], "name": o["name"], "mid": None, "fc": None, "via": "operator",
                           "hops": {k: (o["t"] if i == o["hop"] else None) for i, k in enumerate(keys)}})
    return sorted(chains, key=lambda r: r["t"])


PAIR_SPEC = {"up": [{"flow": "O7", "site": "sup"}] + HOPS["up"], "down": HOPS["down"]}
# a setup where the operator relay has two stages (two control rooms): the hop of operator lines splits in two
PAIR_SPEC2 = {"up": [{"flow": "O7", "site": "sup"}, {"flow": "O7", "site": "sup2"}] + HOPS["up"], "down": HOPS["down"]}
PAIR_TAILS = ("A_NOOP", "B_NOOP", "C_NOOP")
PAIR_PREFIXES = ("CFS_RADIO", "CI")      # names with the same ending and a different start: lines at the same time also differ in content


def adversarial_monitor(seed, fine=False):
    """fine=False: whole seconds (both ends match exactly). fine=True: fractional times built from 0.1 s sums (floating-point end values),
    two operator relay stages, two name prefixes."""
    import random
    rng = random.Random(seed)
    unit = 0.1 if fine else 1.0
    spec = PAIR_SPEC2 if fine else PAIR_SPEC
    m = nos3.LinkMonitor(spec, command_log=rng.choice([3, 5, 8, 40]))
    m.observed_commands = 0                                 # for the test: number of commands seen (if larger than the deque length, some were pushed out)
    keys = [(0x1880 + rng.randrange(2), rng.choice([0, 2]), 0 if rng.random() < 0.8 else rng.randrange(3))
            for _ in range(rng.randrange(2, 5))]

    def at(base, k):                                        # with fine, sums of the form base + 0.1*k
        return base + unit * k if fine else base + k

    events, t = [], 100.3 if fine else 100
    for _ in range(rng.randrange(20, 70)):
        t = at(t, rng.choice([0, 0, 1, 5, 10, 11, 30]) * (10 if fine else 1))
        if rng.random() < 0.15:
            t = at(t, -rng.choice([3, 12, 70]) * (10 if fine else 1))   # time goes backwards, so the bundle is not sorted
        events.append(("cmd", t, rng.choice(keys), rng.choice(PAIR_TAILS), "CF"))
    scale = 10 if fine else 1
    for _, tc, key, tail, _p in list(events):
        if rng.random() < 0.7:                              # operator lines: inside and outside the window, and both ends (10 s)
            events.append((rng.choice(["op", "op2"]) if fine else "op",
                           at(tc, -rng.choice([0, 1, 9, 10, 11]) * scale), key,
                           rng.choice(PAIR_TAILS + ("NOPE",)), rng.choice(PAIR_PREFIXES if fine else PAIR_PREFIXES[:1])))
        for hop_site in ("gs", "sat"):                      # arrivals: inside and outside the window, both ends (60 s), same time
            for dt in rng.sample([-1, 0, 0, 1, 59, 60, 61], rng.randrange(0, 3)):
                events.append(("arr" + hop_site, at(tc, dt * scale), key, "", "CF"))
    for _ in range(rng.randrange(0, 8)):
        events.append(("op", at(100, rng.randrange(80) * scale), keys[0], "NOPE", "CFS_RADIO"))
    rng.shuffle(events)
    if rng.random() < 0.5:                                  # half are fed in time order, so sorted bundles are made too
        events.sort(key=lambda e: e[1])
    for kind, et, (mid, fc, seq), tail, prefix in events:
        pkt = {"mid": mid, "fc": fc, "seq": seq, "name": f"X {tail}", "kind": "TC", "params": ""}
        if kind == "cmd":
            m.observed_commands += 1
            m.observe("C1", "ctl", info("cmd", [pkt]), t=float(et))
        elif kind in ("op", "op2"):
            m.observe("O7", "sup2" if kind == "op2" else "sup", info("opcmd", [{"name": f"{prefix} {tail}"}]), t=float(et))
        else:
            m.observe("S3", kind[3:], info("tc_frame", [pkt]), t=float(et))
    return m


@pytest.mark.parametrize("seed", range(48))
def test_pairing_equals_the_pre_optimisation_algorithm(seed):
    m = adversarial_monitor(seed)
    assert m.command_chains() == ref_chains(m)
    assert m.snapshot()["commands"] == ref_rows(m)


@pytest.mark.parametrize("seed", range(300))
def test_pairing_equals_the_oracle_on_float_times_and_two_operator_hops(seed):
    m = adversarial_monitor(seed, fine=True)
    assert m.command_chains() == ref_chains(m)
    assert m.snapshot()["commands"] == ref_rows(m)


def test_the_adversarial_monitors_really_cover_the_hard_cases():
    hit = dict(op_edge=0, op_zero=0, arr_edge=0, arr_zero=0, unsorted=0, evicted=0, paired=0)
    for seed in range(48):
        m = adversarial_monitor(seed)
        hit["paired"] += sum(1 for r in ref_rows(m) if r["via"] == "operator" and r["mid"])
        hit["evicted"] += m.observed_commands > m.command_log
        for hop in range(m.cmd_hop + 1, len(m.up)):          # only the (MID, function, order) bundle of the asked stage is looked at
            groups = {}
            for mid, fc, seq, t in m.arrivals[hop]:
                groups.setdefault((mid, fc, seq), []).append(t)
            hit["unsorted"] += sum(ts != sorted(ts) for ts in groups.values())
            for c in m.commands:
                hit["arr_edge"] += any(t - c["t"] == nos3.DELIVERY_WINDOW_S for t in groups.get((c["mid"], c["fc"], c["seq"]), []))
                hit["arr_zero"] += any(t == c["t"] for t in groups.get((c["mid"], c["fc"], c["seq"]), []))
        for c in m.commands:
            tail = c["name"].split(" ")[-1]
            same = [o for o in m.operator if o["name"].split(" ")[-1] == tail]
            hit["op_edge"] += any(c["t"] - o["t"] == nos3.OPERATOR_WINDOW_S for o in same)
            hit["op_zero"] += any(c["t"] == o["t"] for o in same)
    assert all(hit.values()), hit


class CountingDeque(collections.deque):
    """A deque that counts scans (one per __iter__ or __reversed__ call)."""
    walks = 0

    def __iter__(self):
        self.walks += 1
        return super().__iter__()

    def __reversed__(self):
        self.walks += 1
        return super().__reversed__()


def test_pairing_walks_each_deque_a_bounded_number_of_times():
    m = nos3.LinkMonitor(PAIR_SPEC, command_log=200)
    for i in range(200):
        cmd = {"mid": 0x1880, "fc": 0, "seq": 0, "name": f"CF {PAIR_TAILS[i % 3]}", "kind": "TC", "params": ""}
        m.observe("O7", "sup", info("opcmd", [{"name": f"CFS_RADIO {PAIR_TAILS[i % 3]}"}]), t=i * 11.0 - 1)
        m.observe("C1", "ctl", info("cmd", [cmd]), t=i * 11.0)
        m.observe("S3", "gs", info("tc_frame", [cmd]), t=i * 11.0 + 0.5)
        m.observe("S3", "sat", info("tc_frame", [cmd]), t=i * 11.0 + 1)
    for i in range(50):                                      # an operator line without a pair
        m.observe("O7", "sup", info("opcmd", [{"name": "CFS_RADIO NOPE"}]), t=5000.0 + i)
    m.operator = CountingDeque(m.operator, maxlen=m.operator.maxlen)
    walked = [m.operator]
    for hop in list(m.arrivals):
        m.arrivals[hop] = CountingDeque(m.arrivals[hop], maxlen=m.arrivals[hop].maxlen)
        walked.append(m.arrivals[hop])
    for call in (m.command_chains, m.snapshot):
        for dq in walked:
            dq.walks = 0
        call()
        for dq in walked:
            assert dq.walks <= 2, (call.__name__, dq.walks)

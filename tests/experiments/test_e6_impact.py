"""Tests of experiment E6 scenario impact: measures before, during and after indicators on a synthetic run folder (pcaps built from real NOS3 sample frames).

One scenario step lies at simulation time 200–201 s (settling 60 s), and during it COSMOS receives no telemetry while the ground station
keeps receiving (ground segment outage). Commands reach the satellite in 17 ms in the before window and do not reach it in the during window.
"""
import csv
import importlib.util
import json
import socket
import struct
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SAMPLES = json.loads((REPO / "tests" / "pcap" / "data" / "nos3_samples.json").read_text())
EPOCH = 1_800_000_000.0
IP = {"jn-mcs": "10.30.20.10", "jn-gsw": "10.30.20.12", "jn-crypto": "10.30.10.12", "jn-nos3": "10.30.1.11"}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs_e6", REPO / "tools" / "runs.py")
e6 = _load("dt_e6", REPO / "experiments" / "e6_impact.py")


def payload(name, seq=None):
    p = bytearray.fromhex(SAMPLES[name]["udp_payload"])
    if seq is not None:                      # changes only the space packet sequence count (14 bits)
        p[2:4] = struct.pack("!H", (p[2] & 0xC0) << 8 | seq)
    return bytes(p)


NL = e6.nos3_link
TM_DATA = len(NL.ASM) + NL.TM_HEADER_LEN + NL.SDLS_SPI_LEN + NL.SDLS_IV_LEN   # first packet position in a TM frame whose first packet pointer is 0
ETH = b"\x02\x00\x00\x00\x00\x02" + b"\x02\x00\x00\x00\x00\x01" + b"\x08\x00"


def tm_payload(seq=None, mc=1):
    """Sample TM frame (1790 B). If seq is given, changes the sequence count of the carried packet; otherwise makes a frame with only fill."""
    p = bytearray.fromhex(SAMPLES["tm_frame"]["udp_payload"])
    p[len(NL.ASM) + 2] = mc                                   # master channel frame count
    if seq is None:
        status = struct.unpack_from("!H", p, len(NL.ASM) + 4)[0]
        struct.pack_into("!H", p, len(NL.ASM) + 4, (status & ~0x7FF) | (NL.NO_PACKET_START - 1))
    else:
        p[TM_DATA + 2:TM_DATA + 4] = struct.pack("!H", (p[TM_DATA + 2] & 0xC0) << 8 | seq)
    return bytes(p)


IPID = iter(range(1, 60_000))


def udp(src, dst, sport, dport, data, ipid=None):
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 28 + len(data), ipid or next(IPID), 0, 64, 17, 0,
                     socket.inet_aton(IP[src]), socket.inet_aton(IP[dst]))
    return ETH + ip + struct.pack("!HHHH", sport, dport, 8 + len(data), 0) + data


def frags(src, dst, sport, dport, data, ipid, size=1480):
    """Splits one UDP datagram into IP fragments (one Ethernet frame per fragment). This is how the TM frames seen by the ground station RF arrive."""
    body = struct.pack("!HHHH", sport, dport, 8 + len(data), 0) + data
    out = []
    for off in range(0, len(body), size):
        chunk, more = body[off:off + size], off + size < len(body)
        ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(chunk), ipid, (0x2000 if more else 0) | off // 8, 64, 17, 0,
                         socket.inet_aton(IP[src]), socket.inet_aton(IP[dst]))
        out.append(ETH + ip + chunk)
    return out


def write_pcap(path, records):
    with path.open("wb") as fh:
        fh.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for t, frame in sorted(records):
            sec = int(t)
            fh.write(struct.pack("<IIII", sec, round((t - sec) * 1e6), len(frame), len(frame)) + frame)


def utc(sim_t):
    return datetime.fromtimestamp(EPOCH + sim_t, tz=timezone.utc).isoformat()


def write_base(run_dir):
    (run_dir / "scenario.json").write_text(json.dumps({"epoch": EPOCH}))
    (run_dir / "sim.log").write_text("DtOrbitMobility: run started at orbit time 0 s (epoch …)\n")


def make_run(tmp_path, with_scenario=True):
    ctl, gs, sat = [], [], []
    cmd = lambda t: ctl.append((t, udp("jn-gsw", "jn-crypto", 40000, 6010, payload("cmd_fc2"))))
    tc = lambda where, t: where.append((t, udp("jn-crypto", "jn-nos3", 40001, 8010, payload("tc_frame"))))
    tm = lambda where, t, s=None: where.append((t, udp("jn-nos3", "jn-crypto", 40002, 8011, tm_payload(s))))
    tlm = lambda t, s: ctl.append((t, udp("jn-crypto", "jn-gsw", 40003, 6011, payload("tlm_0871", s))))
    # before (0–200 s): one command reaches the satellite in 17 ms. Six TM frames, each carrying one packet (sequence 1·2·4·5·6·7), reach the ground station, and
    # COSMOS receives five of them at 1 s intervals (the satellite did not send 3, and 7 was lost on the ground segment). There are also four frames with only fill
    cmd(100.000), tc(gs, 100.005), tc(sat, 100.017)
    ctl.append((100.0002, ctl[-1][1]))     # the firewall records the same packet twice, on receive and on send
    for k, s in zip(range(100, 106), (1, 2, 4, 5, 6, 7)):
        tm(sat, k + 0.001, s), tm(gs, k + 0.002, s)
    for k in range(110, 114):
        tm(sat, k + 0.001), tm(gs, k + 0.002)
    for k, s in zip(range(100, 105), (1, 2, 4, 5, 6)):
        tlm(k + 0.003, s)
    # during (200–261 s): commands reach only the ground station and not the satellite. The ground station receives TM but COSMOS receives none during 205–240 s
    cmd(210.000), tc(gs, 210.005)
    for k in range(200, 250):
        tm(sat, k + 0.001, 100 + k), tm(gs, k + 0.002, 100 + k)
    for k in (200, 201, 202, 203, 204, 205, 240, 241, 242):
        tlm(k + 0.003, 100 + k)
    # after (261 s on): 1 s intervals again. 304–399 s is between passes (the satellite sends, the ground station does not receive); only the ground station receives briefly at 380–390 s
    for k in range(300, 304):
        tm(gs, k + 0.002, 500 + k), tlm(k + 0.003, 500 + k)
    for k in range(300, 402):
        tm(sat, k + 0.001, 500 + k)
    for k in list(range(380, 391)) + [400, 401]:
        tm(gs, k + 0.002, 500 + k)
    for k in (400, 401):
        tlm(k + 0.003, 500 + k)
    write_pcap(tmp_path / "jn_fw_ctl.pcap", ctl)
    write_pcap(tmp_path / "jn_gs_rf.pcap", gs)
    write_pcap(tmp_path / "jn_sat_rf.pcap", sat)
    write_pcap(tmp_path / "jn_sup_sw.pcap", [])
    write_base(tmp_path)
    with (tmp_path / "jn_fw_ctl-drops.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["simtime", "firewall", "in_zone", "out_zone", "src", "dst", "proto", "sport", "dport", "reason"])
        w.writerow(["50.0", "jn_fw_ctl", "a", "b", "1.1.1.1", "2.2.2.2", "6", "1", "2", "no allow rule"])
        w.writerow(["205.0", "jn_fw_ctl", "a", "b", "1.1.1.1", "2.2.2.2", "6", "1", "2", "no allow rule"])
    if with_scenario:
        (tmp_path / "scenario-SC9.json").write_text(json.dumps({
            "scenario": "SC9", "steps": [{"n": 1, "started_utc": utc(200.0), "ended_utc": utc(201.0)}]}))
    return tmp_path


def window(s, name):
    return next(w for w in s["windows"] if w["name"] == name)


def test_windows_follow_the_scenario_steps(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    assert [w["name"] for w in s["windows"]] == ["baseline", "during", "after"]
    assert window(s, "baseline")["t1"] == 200.0 and window(s, "during")["t1"] == 261.0
    assert s["scenarios"] == ["SC9"]


def test_commands_latency_and_delivery_per_window(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    base, during = window(s, "baseline")["commands"], window(s, "during")["commands"]
    assert base["issued"] == 1 and base["delivered"] == 1 and base["latency_ms"]["median"] == 17
    assert during["issued"] == 1 and during["delivered"] == 0 and during["latency_ms"] is None


def test_telemetry_gap_is_placed_on_the_ground_segment(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    gaps = window(s, "during")["telemetry"]["gaps"]
    assert gaps["ground"]["count"] == 1 and round(gaps["ground"]["seconds"]) == 35
    base = window(s, "baseline")["telemetry"]
    assert base["packets"] == 5 and base["lost_by_seq"] == 1
    assert base["jitter_s"] == 0.0 and base["interval_s"]["median"] == 1.0


def test_hop_counts_delivery_and_drops(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    during = window(s, "during")
    assert during["hops"]["S4@space"]["count"] == 50 and during["hops"]["C2@jn_ctl"]["count"] == 9
    assert during["delivery"]["downlink_ground"] == round(9 / 50, 3)
    assert during["delivery"]["uplink_space"] == 0.0           # none of the TCs that reached the ground station arrived at the satellite
    assert during["drops"] == {"total": 1, "by_firewall": {"jn_fw_ctl": 1}}


def test_without_scenario_reports_the_whole_run_is_one_window(tmp_path):
    s = e6.summarize(make_run(tmp_path, with_scenario=False), runs.load_sot(), IP)
    assert [w["name"] for w in s["windows"]] == ["run"]
    assert s["windows"][0]["commands"]["issued"] == 2


def test_cli_writes_json_and_markdown(tmp_path):
    (tmp_path / "run").mkdir()
    run_dir = make_run(tmp_path / "run")
    bindings = tmp_path / "bindings.json"
    bindings.write_text(json.dumps({"endpoints": [{"node": k, "ip": v} for k, v in IP.items()]}))
    r = subprocess.run([sys.executable, "experiments/e6_impact.py", "--run-dir", str(run_dir), "--bindings", str(bindings)],
                       cwd=REPO, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    rep = json.loads((run_dir / "experiments" / "e6_impact.json").read_text())
    assert [w["name"] for w in rep["windows"]] == ["baseline", "during", "after"]
    md = (run_dir / "experiments" / "e6_impact.md").read_text()
    assert "ground segment" in md and "SC9" in md


def test_same_packet_seen_twice_at_one_capture_point_counts_once(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    base = window(s, "baseline")
    assert base["hops"]["C1@jn_ctl"]["count"] == 1 and base["commands"]["issued"] == 1


def test_a_gap_between_passes_is_split_by_where_it_happened(tmp_path):
    """COSMOS received nothing during 303–400 s. Most of that is outside the pass (space link); only 380–390 s, when the ground station was receiving, is the ground segment."""
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    gaps = window(s, "after")["telemetry"]["gaps"]
    assert gaps["space_link"]["count"] == 1 and gaps["ground"]["count"] == 0
    assert abs(gaps["ground"]["seconds"] - 10) <= 0.5 and abs(gaps["space_link"]["seconds"] - 87) <= 0.5
    assert gaps["source"]["seconds"] == 0


def test_ground_delivery_counts_packets_not_frames(tmp_path):
    """Before window: the ground station received 10 frames, but four carried only fill. Of the 6 packets carried, 5 reached COSMOS."""
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    base = window(s, "baseline")
    assert base["hops"]["S4@space"]["count"] == 10 and base["hops"]["S4@space"]["packets"] == 6
    assert base["delivery"]["downlink_ground"] == round(5 / 6, 3)
    assert base["telemetry"]["lost_ground"] == 1


def test_a_frame_that_lost_an_ip_fragment_was_not_received(tmp_path):
    """A TM frame arrives as two IP fragments. The third frame lost its second fragment on the space link, so it is not a frame the ground station received.
    The ground station RF recorded each fragment of the second frame twice (on receive and on send)."""
    gs, sat, ctl = [], [], []
    for n in range(1, 5):
        parts = frags("jn-nos3", "jn-crypto", 40002, 8011, tm_payload(10 + n, mc=n), ipid=500 + n)
        sat += [(10 + n + 0.0001 * i, f) for i, f in enumerate(parts)]
        gs += [(10 + n + 0.002 + 0.0001 * i, f) for i, f in enumerate(parts[:1] if n == 3 else parts)]
        if n == 2:
            gs += [(12.003 + 0.0001 * i, f) for i, f in enumerate(parts)]
        if n != 3:
            ctl.append((10 + n + 0.005, udp("jn-crypto", "jn-gsw", 40003, 6011, payload("tlm_0871", 10 + n))))
    write_pcap(tmp_path / "jn_gs_rf.pcap", gs)
    write_pcap(tmp_path / "jn_sat_rf.pcap", sat)
    write_pcap(tmp_path / "jn_fw_ctl.pcap", ctl)
    write_base(tmp_path)
    w = e6.summarize(tmp_path, runs.load_sot(), IP)["windows"][0]
    assert w["hops"]["S4@space"]["count"] == 3
    assert w["hops"]["S4@space"]["packets"] == 3 and w["hops"]["S4@sat"]["count"] == 4
    assert w["telemetry"]["frames_lost_space"] == 1 and w["delivery"]["downlink_space_in_pass"] == 0.75
    assert w["delivery"]["downlink_ground"] == 1.0 and w["telemetry"]["lost_ground"] == 0


def make_fill_run(tmp_path):
    """At 10–13 s and 30–33 s frames carrying packets arrive; during 14–29 s the satellite sends frames with only fill (and the ground station receives only those)."""
    gs, sat, ctl = [], [], []
    for k in range(10, 34):
        s = 10 + k if k <= 13 or k >= 30 else None
        sat.append((k + 0.001, udp("jn-nos3", "jn-crypto", 40002, 8011, tm_payload(s))))
        gs.append((k + 0.002, udp("jn-nos3", "jn-crypto", 40002, 8011, tm_payload(s))))
        if s is not None:
            ctl.append((k + 0.003, udp("jn-crypto", "jn-gsw", 40003, 6011, payload("tlm_0871", s))))
    write_pcap(tmp_path / "jn_gs_rf.pcap", gs)
    write_pcap(tmp_path / "jn_sat_rf.pcap", sat)
    write_pcap(tmp_path / "jn_fw_ctl.pcap", ctl)
    write_base(tmp_path)
    return tmp_path


def test_a_gap_while_the_satellite_sends_only_fill_is_not_a_ground_gap(tmp_path):
    gaps = e6.summarize(make_fill_run(tmp_path), runs.load_sot(), IP)["windows"][0]["telemetry"]["gaps"]
    assert gaps["source"]["count"] == 1 and gaps["ground"]["count"] == 0


def test_gap_edges_do_not_borrow_time_from_the_arrivals_around_them(tmp_path):
    """The 17 s COSMOS received nothing during 13–30 s is all satellite stopped sending. Arrivals at both ends of the outage do not borrow ground segment time."""
    gaps = e6.summarize(make_fill_run(tmp_path), runs.load_sot(), IP)["windows"][0]["telemetry"]["gaps"]
    assert gaps["ground"]["seconds"] < 0.01 and abs(gaps["source"]["seconds"] - 17) < 0.01


def test_time_base_uses_clock0_after_orbit_time_jump(tmp_path):
    """Even if 'to next pass' moves the epoch during the run, wall clock → simulation time is based on clock0_unix and stays the same."""
    run = tmp_path / "run"
    run.mkdir()
    (run / "scenario.json").write_text(json.dumps({"epoch": EPOCH - 3000.0, "clock0_unix": EPOCH}))
    (run / "sim.log").write_text("DtOrbitMobility: run started at orbit time 0 s (epoch …)\n")
    tb = e6.time_base(run)
    assert abs(e6.to_sim(utc(50.0), tb) - 50.0) < 1e-6

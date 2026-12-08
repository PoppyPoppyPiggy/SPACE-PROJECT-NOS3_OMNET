"""Gathering records: reading the on-board processing record, time check, rereading pcap. Outside work is tested only with fakes."""
import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "console"))

from ivv import chain, collect  # noqa: E402

from cfdp_packets import pdu_packet, tm_row  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs_collect", REPO / "tools" / "runs.py")
e6 = _load("dt_e6_collect", REPO / "experiments" / "e6_impact.py")
FLOWS = runs.load_sot()["flows"]
IP = {"jn-mcs": "10.30.20.10", "jn-gsw": "10.30.20.12", "jn-crypto": "10.30.10.12", "jn-nos3": "10.30.1.11"}

LOG = """2026-11-30T12:00:05.120000000Z EVS Port1 EVS Port1 42/1/CF 2: CF NOOP received
2026-11-30T12:00:06.500000000Z some other line
2026-11-30T12:00:07.250000000Z EVS Port1 42/1/CFE_ES 3: No-op command
"""
CLOCK0 = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc).timestamp()


def test_parse_events_reads_docker_timestamps_and_doubled_prefix():
    ev = collect.parse_events(LOG, CLOCK0)
    assert [(e["app"], e["eid"], e["text"]) for e in ev] == [("CF", 2, "CF NOOP received"), ("CFE_ES", 3, "No-op command")]
    assert ev[0]["t"] == pytest.approx(5.12) and ev[1]["t"] == pytest.approx(7.25)


def test_fsw_events_uses_docker_logs_argv_and_does_not_shell():
    calls = []

    def run(argv):
        calls.append(argv)
        return 0, LOG

    ev = collect.fsw_events(run, CLOCK0, CLOCK0)
    assert calls == [["docker", "logs", "--timestamps", "--since", "2026-11-30T12:00:00+00:00", "sc01_nos_fsw"]]
    assert len(ev) == 2


def test_fsw_events_is_none_when_docker_fails_or_times_out():
    # not read (None) differs from read with no events ([]) (F-C2)
    assert collect.fsw_events(lambda argv: (1, "boom"), CLOCK0, CLOCK0) is None
    assert collect.fsw_events(lambda argv: (124, "Timed out: docker logs"), CLOCK0, CLOCK0) is None
    assert collect.fsw_events(lambda argv: (127, "No such file"), CLOCK0, CLOCK0) is None
    assert collect.fsw_events(lambda argv: (0, ""), CLOCK0, CLOCK0) == []


def test_proc_times_are_dropped_when_they_do_not_line_up():
    ok = chain.Chain(1, "x", 0, 10, True, sent=1.0, sat_rx=1.2, proc=1.3)
    late = chain.Chain(2, "y", 0, 10, True, sent=2.0, sat_rx=2.2, proc=4.0)
    kept, note = collect.trust_proc([ok, chain.Chain(**{**ok.__dict__})])
    assert note is None and kept[0].proc == 1.3
    dropped, note = collect.trust_proc([ok, late])
    assert [c.proc for c in dropped] == [None, None] and "cannot be used" in note
    assert all(c.proc_withheld for c in dropped)
    assert ok.proc == 1.3 and not ok.proc_withheld          # the input is not changed


def test_proc_before_sat_rx_is_also_untrusted():
    early = chain.Chain(1, "x", 0, 10, True, sent=1.0, sat_rx=1.2, proc=1.0)
    out, note = collect.trust_proc([early])
    assert out[0].proc is None and note


def test_dropped_processing_names_the_clock_as_its_cause():
    ok = chain.Chain(1, "x", 0, 10, True, sent=1.0, sat_rx=1.2, proc=1.3)
    late = chain.Chain(2, "y", 0, 10, True, sent=2.0, sat_rx=2.2, proc=4.0)
    empty = chain.Chain(3, "z", 0, 10, True, sent=3.0, sat_rx=3.2)               # a chain that never had a processing record also changes
    quiet = chain.Chain(4, "w", 0, 10, False, sent=4.0, sat_rx=4.2)
    out, _ = collect.trust_proc([ok, late, empty, quiet])
    assert [(c.proc_withheld, c.proc_cause) for c in out] == [(True, "clock")] * 3 + [(False, None)]
    kept, _ = collect.trust_proc([ok])
    assert kept[0].proc_cause is None


def test_scan_passes_tm_log_and_command_log_through(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(e6.nos3_link, "LinkMonitor",
                        lambda spec, tm_log=1, command_log=None: seen.append((tm_log, command_log)) or SimpleNamespace())
    monkeypatch.setattr(e6, "iter_records", lambda path: iter(()))
    ip = {n: "10.0.0.1" for n in {f[k] for f in FLOWS.values() for k in ("src", "dst")}}
    e6.scan(tmp_path, ip, FLOWS, [{"name": "test", "t0": 0.0, "t1": 1.0}], tm_log=50_000)
    e6.scan(tmp_path, ip, FLOWS, [{"name": "test", "t0": 0.0, "t1": 1.0}], tm_log=50_000, command_log=2000)
    assert seen == [(50_000, None), (50_000, 2000)]       # if not given, the module value (E6 matches the whole run)


def test_replay_link_returns_the_windows_monitor(monkeypatch, tmp_path):
    got = {}

    mon = SimpleNamespace()

    def fake_scan(run_dir, ip, flows, wins, tm_log=1, command_log=None):
        got.update(wins=wins, tm_log=tm_log, command_log=command_log)
        return [mon], [], [], 7.25

    fake = SimpleNamespace(scan=fake_scan)
    assert collect.replay_link(fake, tmp_path, IP, FLOWS, 3.0, 9.0) is mon
    assert got == {"wins": [{"name": "test", "t0": 3.0, "t1": 9.0}], "tm_log": 50_000, "command_log": 2000}
    assert mon.capture_end == 7.25, "Last record time of the capture file read: if earlier than the end of the pass, capture stopped during the pass"


# ---------------------------------------------------------------- 42 attitude record

def write_42(folder, quats, times, cut=""):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "qbn.42").write_text("".join(" ".join(f"{x:e}" for x in q) + "\n" for q in quats) + cut, encoding="ascii")
    (folder / "time.42").write_text("".join(f"{t:f}\n" for t in times), encoding="ascii")


def test_read_42_keeps_whole_lines_and_joins_missing_times(tmp_path):
    quats = [(0.0, 0.0, 0.0, 1.0)] * 5
    write_42(tmp_path, quats, [0.0, 0.989982, 1.990017], cut="7.071068e-01 2.1648")   # the last line was cut off while being written
    times, got, joined = collect.read_42(tmp_path)
    assert got == quats and joined == 2
    assert times == pytest.approx([0.0, 0.989982, 1.990017, 2.990017, 3.990017]), "Missing times are filled in with the 1 s record interval"


def test_read_42_without_any_time_line_counts_from_zero(tmp_path):
    write_42(tmp_path, [(0.0, 0.0, 0.0, 1.0)] * 3, [])
    assert collect.read_42(tmp_path) == ([0.0, 1.0, 2.0], [(0.0, 0.0, 0.0, 1.0)] * 3, 3)


def test_read_42_stops_at_a_broken_line_and_ignores_extra_times(tmp_path):
    write_42(tmp_path, [(0.0, 0.0, 0.0, 1.0)] * 2, [0.0, 1.0, 2.0, 3.0], cut="nan 0 0 1\n0 0 0 1\n")
    times, got, joined = collect.read_42(tmp_path)
    assert len(got) == 2 and times == [0.0, 1.0] and joined == 0


def test_read_42_is_none_when_a_file_is_missing(tmp_path):
    assert collect.read_42(tmp_path) is None
    (tmp_path / "qbn.42").write_text("0 0 0 1\n", encoding="ascii")
    assert collect.read_42(tmp_path) is None, "There is no time.42"


def test_attitude_samples_map_42_time_to_simulation_time(tmp_path):
    s15, c15 = 0.25881904510252074, 0.9659258262890683          # 30° rotation
    write_42(tmp_path, [(0.0, 0.0, 0.0, 1.0), (s15, 0.0, 0.0, c15), (0.0, 0.0, 0.0, 0.0)], [0.0, 1.0, 2.0])
    rows, joined = collect.attitude_samples(tmp_path, {"start": 1000.0, "offset": 0.25}, 900.0, (0.0, 0.0, 0.0, 1.0))
    assert joined == 0 and len(rows) == 2, "Quaternion lines with zero norm are dropped"
    assert rows[0][0] == pytest.approx(99.75), "simulation time = start + SimTime − offset − clock0"
    assert rows[1][0] == pytest.approx(100.75) and rows[1][1] == pytest.approx(30.0, abs=1e-3)
    assert rows[1][2] == pytest.approx((s15, 0.0, 0.0, c15), abs=1e-6), "42 writes 7 significant digits"


@pytest.mark.parametrize("timing", [None, {}, {"start": "x"}, {"offset": 0.1}])
def test_attitude_samples_need_the_nos3_start_time(tmp_path, timing):
    write_42(tmp_path, [(0.0, 0.0, 0.0, 1.0)], [0.0])
    assert collect.attitude_samples(tmp_path, timing, 0.0, (0, 0, 0, 1)) is None


def test_attitude_samples_are_none_without_the_record(tmp_path):
    assert collect.attitude_samples(tmp_path, {"start": 1.0}, 0.0, (0, 0, 0, 1)) is None


# ---------------------------------------------------------------- CFDP file data

def test_parse_pdu_reads_file_data_with_any_id_width():
    wide = collect.parse_pdu(pdu_packet("data", tsn=7, offset=1200, length=200))
    assert wide == {"src": 24, "tsn": 7, "dst": 12594, "kind": "data", "offset": 1200, "length": 200}
    narrow = collect.parse_pdu(pdu_packet("data", tsn=300, dst=21, offset=5, length=1, eid_len=1, tsn_len=2))
    assert narrow == {"src": 24, "tsn": 300, "dst": 21, "kind": "data", "offset": 5, "length": 1}
    assert collect.parse_pdu(pdu_packet("data", length=0))["length"] == 0


def test_parse_pdu_reads_directives():
    assert collect.parse_pdu(pdu_packet("eof", size=1048576)) == {"src": 24, "tsn": 1, "dst": 12594, "kind": "eof", "size": 1048576}
    assert collect.parse_pdu(pdu_packet("metadata", size=119054))["size"] == 119054
    assert collect.parse_pdu(pdu_packet("ack"))["kind"] == "other"


def test_parse_pdu_refuses_what_it_cannot_read():
    good = pdu_packet("data", length=50)
    assert collect.parse_pdu(good[:-1]) is None, "truncated packet"
    assert collect.parse_pdu(good[:18]) is None
    assert collect.parse_pdu(pdu_packet("data", flags=0x35)) is None, "64-bit offsets (large files) are not handled"
    with_crc = collect.parse_pdu(pdu_packet("data", length=50, flags=0x36))
    assert with_crc["length"] == 48, "The 2 B CRC is not file data"


def test_file_segments_take_the_first_transfer_after_the_command():
    log = [tm_row(1, 90.0, pdu_packet("data", tsn=1, offset=0)),               # another transfer before the command
           tm_row(2, 100.2, b"\x08\xb0" + bytes(30), mid=0x08B0, name="CF CF_HKPACKET"),
           tm_row(3, 101.0, pdu_packet("metadata", tsn=2, size=600)),
           tm_row(4, 101.1, pdu_packet("data", tsn=2, offset=0)),
           tm_row(5, 101.2, pdu_packet("data", tsn=2, offset=400)),            # 200–400 did not arrive
           tm_row(6, 101.3, pdu_packet("data", tsn=3, offset=200)),            # another transfer that started later
           tm_row(7, 101.4, pdu_packet("eof", tsn=2, size=600)),
           tm_row(8, 101.5, pdu_packet("data", tsn=2)[:-3])]                   # unreadable PDU
    got = collect.file_segments(log, 100.0)
    assert got == {"src": 24, "tsn": 2, "pdus": 4, "segments": [(101.1, 0, 200), (101.2, 400, 200)],
                   "meta_size": 600, "eof_size": 600, "first": 101.0, "last": 101.4}
    assert collect.file_segments(log, 200.0) is None
    assert collect.file_segments([], 0.0) is None


def test_file_record_counts_what_arrived_after_the_command():
    log = [tm_row(1, 101.0, pdu_packet("metadata", tsn=2, size=600)),
           tm_row(2, 101.1, pdu_packet("data", tsn=2, offset=0)),
           tm_row(3, 101.2, pdu_packet("data", tsn=2, offset=400))]
    rec, timed = collect.file_record(log, 100.0, 600, 95.0, 500.0)
    assert timed == [(101.1, 0, 200), (101.2, 400, 200)]
    assert (rec["received"], rec["size"], rec["gaps"], rec["pdus"]) == (400, 600, 1, 3)
    assert rec["pct"] == pytest.approx(66.667, abs=1e-3) and rec["series"][-1] == [101.2, pytest.approx(66.667, abs=1e-3)]
    assert (rec["w1"], rec["min_pct"], rec["sent"], rec["tsn"], rec["meta_size"], rec["eof_size"]) == (500.0, 95.0, 100.0, 2, 600, None)
    # if the transfer command could not be sent, segments are not counted (even if there is data from another transfer)
    rec, timed = collect.file_record(log, None, 600, 95.0, 500.0)
    assert timed == [] and rec["sent"] is None and rec["received"] == 0 and rec["pdus"] == 0 and rec["series"] == []
    # the command was sent but nothing arrived
    rec, timed = collect.file_record([], 100.0, 600, 95.0, 500.0)
    assert timed == [] and rec["sent"] == 100.0 and rec["pct"] == 0.0 and rec["tsn"] is None


def test_read_42_stops_at_a_time_that_is_not_finite(tmp_path):
    write_42(tmp_path, [(0.0, 0.0, 0.0, 1.0)] * 4, [0.0, 1.0])
    with open(tmp_path / "time.42", "a", encoding="ascii") as f:
        f.write("nan\n3.0\n")
    times, _got, joined = collect.read_42(tmp_path)
    assert times == [0.0, 1.0, 2.0, 3.0] and joined == 2, "From a non-finite time on, times are filled in with the record interval"


def test_file_data_that_arrives_after_the_pass_is_not_counted():
    # the operational requirement is receipt within the pass. The runner reads the capture up to 60 s after the pass ends
    log = [tm_row(1, 101.0, pdu_packet("metadata", tsn=2, size=600)),
           tm_row(2, 101.1, pdu_packet("data", tsn=2, offset=0)),
           tm_row(3, 104.6, pdu_packet("data", tsn=2, offset=200)),
           tm_row(4, 104.7, pdu_packet("eof", tsn=2, size=600))]
    rec, timed = collect.file_record(log, 100.0, 600, 95.0, 104.5)
    assert timed == [(101.1, 0, 200)]
    assert (rec["received"], rec["pdus"], rec["last"], rec["eof_size"]) == (200, 2, 101.1, None)
    assert collect.file_record(log, 100.0, 600, 95.0, 104.6)[0]["received"] == 400, "A segment that arrives at the moment the pass ends is counted"
    assert collect.file_segments(log, 100.0)["pdus"] == 4, "Without an end, later segments are gathered too"

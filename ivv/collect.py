"""Gathering records: reading the on-board processing record of the flight software container, checking processing times, rereading a window from pcap,
reading the 42 attitude record, gathering CFDP file data that reached the ground."""
from __future__ import annotations

import dataclasses
import math
import re
from datetime import datetime, timezone
from pathlib import Path

from . import mission
from .chain import PROC_GUARD_S, Chain

FSW_CONTAINER = "sc01_nos_fsw"
INOUT_42 = Path.home() / ".nos3" / "42" / "NOS3InOut"   # folder where nos3.sh starts 42. Recreated each time NOS3 starts
STEP_42_S = 1.0                    # 42 record interval (output interval in Inp_Sim.txt)
CF_PDU_MID = 0x0FFD                # message ID of the PDUs from CF channel 0 (cf_def_config.c). TO sends them on the RF downlink path
_PDU_AT = 16                       # the CFDP PDU follows the cFS telemetry header (primary 6 B + time 6 B + padding 4 B)
_EOF, _METADATA = 0x04, 0x07       # directive codes of file directive PDUs
REPLAY_TM_LOG = 50_000
REPLAY_COMMAND_LOG = 2000          # the commands of one pass (including one minute before and after) are far fewer than this
NOTE_PROC_UNTRUSTED = "On-board processing times cannot be used: the output times do not match the satellite reception times"

# <RFC3339 nanoseconds Z> (EVS Port1 )+<sc>/<cpu>/<app> <eid>: <text>   (NOS3 output has EVS Port1 twice)
_LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z\s+(?:EVS Port1\s+)+\d+/\d+/(\w+)\s+(\d+):\s?(.*)$")


def _unix(stamp: str) -> float:
    head, _, frac = stamp.partition(".")
    text = f"{head}.{frac[:6].ljust(6, '0')}" if frac else head
    return datetime.fromisoformat(text + "+00:00").timestamp()


def parse_events(text: str, clock0: float) -> list[dict]:
    events = []
    for line in text.splitlines():
        m = _LINE.match(line.strip())
        if m is None:
            continue
        events.append({"t": _unix(m.group(1)) - clock0, "app": m.group(2), "eid": int(m.group(3)), "text": m.group(4)})
    return events


def fsw_events(run, since_unix: float, clock0: float) -> list[dict] | None:
    """On-board processing record. If docker fails or times out (nonzero return code), it was not read and the result is None.
    An empty list means it was read and there were no events."""
    since = datetime.fromtimestamp(since_unix, tz=timezone.utc).isoformat()
    code, out = run(["docker", "logs", "--timestamps", "--since", since, FSW_CONTAINER])
    return parse_events(out, clock0) if code == 0 else None


def trust_proc(chains: list[Chain]) -> tuple[list[Chain], str | None]:
    """On-board processing times are used only when they match satellite receipt. If any one is off, every chain with an event to look for (has_event),
    whether it had a processing record or not, gets its processing slot emptied and marked unusable (proc_withheld, reason "clock").
    The verdict does not read this as a break. Chains with no event to look for are left as is. If off, returns the reason sentence."""
    bad = any(c.proc is not None and c.sat_rx is not None and not 0 <= c.proc - c.sat_rx <= PROC_GUARD_S for c in chains)
    if not bad:
        return list(chains), None
    return [dataclasses.replace(c, proc=None, proc_withheld=True, proc_cause="clock") if c.has_event else c
            for c in chains], NOTE_PROC_UNTRUSTED


def replay_link(e6, run_dir: Path, ip: dict, flows: dict, t0: float, t1: float):
    """Window aggregator that reread the observation point captures of the pass. capture_end is the last record time of the capture files read (simulation seconds):
    if earlier than the end of the pass, the simulation stopped during the pass."""
    monitors, _times, _packets, last_t = e6.scan(run_dir, ip, flows, [{"name": "test", "t0": t0, "t1": t1}],
                                                 tm_log=REPLAY_TM_LOG, command_log=REPLAY_COMMAND_LOG)
    link = monitors[0]
    link.capture_end = last_t
    return link


def _whole_lines(path: Path) -> list[str]:
    """Returns only whole lines. 42 writes its records in 4 KiB blocks, so the last line of a file may be cut."""
    return path.read_text(encoding="ascii", errors="replace").split("\n")[:-1]


def read_42(folder: Path) -> tuple[list[float], list[tuple[float, ...]], int] | None:
    """42 attitude record: (record times SimTime, body quaternions, number of lines whose time was extended). None if it cannot be read.

    Line i of time.42 and of qbn.42 is the same record instant. time.42 has short lines, so it shows up in the file up to about 5 minutes later
    than qbn.42. Times not yet present are extended from the last time read at the record interval (STEP_42_S)."""
    try:
        q_lines, t_lines = _whole_lines(Path(folder) / "qbn.42"), _whole_lines(Path(folder) / "time.42")
    except OSError:
        return None
    quats: list[tuple[float, ...]] = []
    for line in q_lines:
        try:
            q = tuple(float(x) for x in line.split())
        except ValueError:
            break
        if len(q) != 4 or not all(math.isfinite(x) for x in q):
            break
        quats.append(q)
    times: list[float] = []
    for line in t_lines[:len(quats)]:
        try:
            t = float(line)
        except ValueError:
            break
        if not math.isfinite(t):                 # later times are extended from this value, so only finite values are accepted
            break
        times.append(t)
    known = len(times)
    at, t0 = (known - 1, times[-1]) if times else (0, 0.0)
    times += [t0 + (i - at) * STEP_42_S for i in range(known, len(quats))]
    return times, quats, len(quats) - known


def attitude_samples(folder: Path, timing: dict, clock0: float, target_q) -> tuple[list[tuple], int] | None:
    """Samples (simulation time, attitude error °, quaternion) and the number of samples whose time was extended. None if it cannot be read.

    timing is runtime/nos3/time.json: start is the NOS3 UTC at 42 SimTime 0 s, offset is NOS3 − wall clock."""
    try:
        start, offset = float(timing["start"]), float(timing.get("offset") or 0.0)
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    got = read_42(folder)
    if got is None:
        return None
    times, quats, joined = got
    rows = []
    for t, q in zip(times, quats):
        try:
            rows.append((start + t - offset - clock0, mission.rotation_deg(q, target_q), q))
        except ValueError:          # skip quaternion lines of size 0
            continue
    return rows, joined


def parse_pdu(data: bytes) -> dict | None:
    """CFDP PDU header of one packet sent by CF. None if it cannot be read as a PDU.

    {"kind": "data" | "eof" | "metadata" | "other", "src", "tsn", "dst"}. data also has offset and length,
    eof and metadata also have size (file size). 64-bit offsets (large files) and segment metadata are not handled."""
    if len(data) < _PDU_AT + 4:
        return None
    flags, lens = data[_PDU_AT], data[_PDU_AT + 3]
    n = int.from_bytes(data[_PDU_AT + 1:_PDU_AT + 3], "big")          # PDU data field length
    e, s = ((lens >> 4) & 7) + 1, (lens & 7) + 1                      # lengths (B) of the entity ID and the transaction sequence number
    at = _PDU_AT + 4 + 2 * e + s
    if flags & 0x01 or lens & 0x08 or len(data) < at + n:
        return None
    ids = data[_PDU_AT + 4:at]
    out = {"src": int.from_bytes(ids[:e], "big"), "tsn": int.from_bytes(ids[e:e + s], "big"),
           "dst": int.from_bytes(ids[e + s:], "big")}
    body = data[at:at + n]
    if flags & 0x10:                                                  # file data PDU: offset 4 B + data
        crc = 2 if flags & 0x02 else 0
        if n < 4 + crc:
            return None
        return {**out, "kind": "data", "offset": int.from_bytes(body[:4], "big"), "length": n - 4 - crc}
    if n >= 10 and body[0] == _EOF:                                   # directive code, condition, checksum 4 B, file size 4 B
        return {**out, "kind": "eof", "size": int.from_bytes(body[6:10], "big")}
    if n >= 6 and body[0] == _METADATA:                               # directive code, flags, file size 4 B, file names
        return {**out, "kind": "metadata", "size": int.from_bytes(body[2:6], "big")}
    return {**out, "kind": "other"}


def file_segments(tm_log, since: float, until: float = math.inf) -> dict | None:
    """From telemetry at the ground observation point (arrival at COSMOS), gathers the file data segments of the first CFDP transfer that started after since, up to until.

    tm_log is the (number, MID, name, time, raw) of `LinkMonitor.tm_log`. None if there is no PDU in that span.
    {"src", "tsn", "pdus", "segments": [(time, offset, length)], "meta_size", "eof_size", "first", "last"}"""
    out = None
    for _n, mid, _name, t, data in tm_log:
        if mid != CF_PDU_MID or not since <= t <= until:
            continue
        pdu = parse_pdu(data)
        if pdu is None:
            continue
        if out is None:
            out = {"src": pdu["src"], "tsn": pdu["tsn"], "pdus": 0, "segments": [], "meta_size": None,
                   "eof_size": None, "first": t, "last": t}
        if (pdu["src"], pdu["tsn"]) != (out["src"], out["tsn"]):
            continue
        out["pdus"] += 1
        out["last"] = t
        if pdu["kind"] == "data":
            out["segments"].append((t, pdu["offset"], pdu["length"]))
        elif pdu["kind"] == "metadata":
            out["meta_size"] = pdu["size"]
        elif pdu["kind"] == "eof":
            out["eof_size"] = pdu["size"]
    return out


def file_record(tm_log, sent: float | None, size: int, min_pct: float, w1: float) -> tuple[dict, list]:
    """Record of the file task, and the received file data segments (time, offset, length).

    sent is the time the transfer command was sent from the ground. If None, it could not be sent and no segments are counted.
    w1 is the time the pass ends. The operational requirement is receipt within the pass, so segments that arrived after it are not counted.
    The runner does the same calculation after the pass ends; the console does it during the pass with the observations so far."""
    seg = file_segments(tm_log, sent, w1) if sent is not None else None
    timed = seg["segments"] if seg else []
    got = {k: (seg[k] if seg else None) for k in ("tsn", "meta_size", "eof_size", "first", "last")}
    rec = {**mission.file_coverage([(off, n) for _t, off, n in timed], size), "w1": w1, "min_pct": min_pct,
           "sent": sent, "pdus": seg["pdus"] if seg else 0, **got, "series": mission.coverage_series(timed, size)}
    return rec, timed

#!/usr/bin/env python3
"""Experiment E6 scenario impact: measures the NOS3 command and telemetry segments split into before, during and after the scenario.

    experiments/e6_impact.py [--run-dir R] [--out DIR] [--bindings bindings.json] [--gap S] [--settle S]

Input (run folder): observation point pcaps (jn_sup_sw·jn_fw_ctl·jn_gs_rf·jn_sat_rf), firewall drop records (*-drops.csv),
scenario reports (start and end UTC per step in scenario-*.json), time reference (epoch in scenario.json, run start orbit time in sim.log).
Output: DIR/e6_impact.json, .md (default DIR = <run folder>/experiments).

Windows: if there are scenario steps, before (0 to start of first step), during (start of first step to end of last step + settling time), after (the rest).
Otherwise the whole run is one window. Measured per window:
- count and rate per segment: O7·C1·S3 (ground station)·S3 (satellite)·S4 (satellite)·S4 (ground station)·C2. Observation points and segments follow nos3 in live_ot/console.yaml.
  Packets reassembled from IP fragments are counted. A frame that lost any IP fragment counts as not received (the receiver cannot process it either)
- delivery ratio: space link uplink (S3 satellite / S3 ground station), downlink (S4 ground station / S4 satellite, including outside the pass),
  downlink during the pass (ground station received frames / (received frames + lost frames counted from the master channel frame count)),
  ground segment (share of TM packets in frames received by the ground station that arrived at COSMOS, compared by MID and sequence count).
  Most TM frames are idle frames with no telemetry to send, so the ground segment is not divided by frame count
- commands: number sent, number delivered to the satellite, latency (median, p95, maximum), jitter (standard deviation of latency). Command matching is the same as in the web console (MID, function code, order)
- telemetry: packets arriving at COSMOS, arrival interval (median, p95, between groups of packets carried in one frame), jitter (standard deviation of the interval),
  lost packets counted by sequence count (at COSMOS), lost packets on the ground segment, lost TM frames during the pass, outages (gaps over --gap s).
  For each outage its time is split by where it broke off and the seconds are added up; it is counted once under the longest part:
  ground segment (ground station received, COSMOS did not) · space link (only the satellite sent, including outside the pass) · satellite stopped sending (the satellite did not send either).
  Receiving or sending lasts as long as frames carrying telemetry packets follow each other within --gap s (idle frames excluded)
- the same IP fragment observed again at the same observation point within 1 s (firewall receive and send) is counted once (same as the web console)
- network: drops per firewall
Time: pcap and drop records use simulation time, scenario steps use the wall clock.
simulation time = wall clock − epoch − run start orbit time. Assumes the real-time scheduler did not lag.
"""
from __future__ import annotations

import argparse
import bisect
import importlib.util
import json
import math
import os
import statistics
import struct
import sys
from datetime import datetime
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
CONSOLE_YAML = REPO / "live_ot" / "console.yaml"
RUNTIME = Path(os.environ.get("LIVE_RUNTIME", REPO / "live_ot" / "runtime"))
PROTO_NUM = {"tcp": 6, "udp": 17}
DEDUP_S = 1.0     # the same IP fragment seen again at the same observation point within this (firewall receive and send) is counted once. Same as the web console
REASM_S = 1.0     # fragments of one IP packet must all arrive within this to be reassembled
BURST_S = 0.01    # TM arrivals closer than this are treated as one group (packets carried in one frame) when measuring intervals
MATCH_S = 5.0     # a TM packet received by the ground station, seen at COSMOS with the same MID and sequence count within this, passed the ground segment
WINDOW_NAMES = {"baseline": "Before scenario", "during": "During scenario", "after": "After scenario", "run": "Whole run"}
GAP_PLACES = {"source": "satellite stopped sending", "space_link": "space link", "ground": "ground segment"}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs", REPO / "tools" / "runs.py")
sys.path.insert(0, str(REPO / "console"))
import dissect  # noqa: E402  same parser as the web console (operator command line)
import nos3_link  # noqa: E402  same NOS3 frame parsing and segment aggregation as the web console
import space as console_space  # noqa: E402  run start orbit time (start of sim.log)

nos3_link.COMMAND_LOG = 1_000_000   # matches the commands of the whole run (the console looks only at the latest 30)


# ---------------------------------------------------------------- time and windows
def _is_latest(run_dir: Path) -> bool:
    latest = runs.RESULTS / "LATEST"
    return latest.exists() and latest.read_text(encoding="utf-8").strip() == str(run_dir.resolve())


def time_base(run_dir: Path) -> dict:
    """Epoch and run start orbit time for wall clock → simulation time. For the last run, still running, uses the runtime epoch rewritten at ▶▶."""
    own, live = run_dir / "scenario.json", RUNTIME / "scenario.json"
    src = own
    if live.exists() and (not own.exists() or (_is_latest(run_dir) and live.stat().st_mtime > own.stat().st_mtime)):
        src = live
    sc = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}
    epoch, run_start = sc.get("epoch"), console_space.run_start(run_dir) or 0.0
    # wall clock at simulation time 0. INET writes it as clock0_unix at ▶▶. It stays the same even if 'to next pass' moves the epoch during the run
    clock0 = sc.get("clock0_unix") or (epoch + run_start if epoch is not None else None)
    return {"epoch": epoch, "run_start": run_start, "clock0": clock0, "source": "runtime" if src == live else "run"}


def to_sim(iso: str, tb: dict) -> float:
    return datetime.fromisoformat(iso).timestamp() - tb["clock0"]


def make_windows(run_dir: Path, tb: dict, settle_s: float) -> tuple[list[dict], list[str]]:
    starts, ends, ids = [], [], []
    for path in sorted(run_dir.glob("scenario-*.json")):
        rep = json.loads(path.read_text(encoding="utf-8"))
        steps = [s for s in rep.get("steps", []) if s.get("started_utc") and s.get("ended_utc")]
        if steps and tb["clock0"] is not None:
            ids.append(rep.get("scenario", path.stem.removeprefix("scenario-")))
            starts += [to_sim(s["started_utc"], tb) for s in steps]
            ends += [to_sim(s["ended_utc"], tb) for s in steps]
    if not starts:
        return [{"name": "run", "t0": 0.0, "t1": None}], ids
    a, b = round(min(starts), 3), round(max(ends) + settle_s, 3)
    return [{"name": "baseline", "t0": 0.0, "t1": a}, {"name": "during", "t0": a, "t1": b},
            {"name": "after", "t0": b, "t1": None}], ids


def _which(t: float, wins: list[dict]) -> int | None:
    for i, w in enumerate(wins):
        if t >= w["t0"] and (w["t1"] is None or t < w["t1"]):
            return i
    return None


# ---------------------------------------------------------------- reading pcap
def iter_records(path: Path):
    """(simulation time, Ethernet frame) for each pcap record."""
    if not path.exists():
        return
    with path.open("rb") as fh:
        head = fh.read(24)
        if len(head) < 24:
            return
        endian = "<" if head[:4] == b"\xd4\xc3\xb2\xa1" else ">"
        while True:
            rh = fh.read(16)
            if len(rh) < 16:
                return
            sec, usec, incl, _ = struct.unpack(endian + "IIII", rh)
            data = fh.read(incl)
            if len(data) < incl:
                return
            yield sec + usec / 1e6, data


class Reassembler:
    """Turns pcap records back into IPv4 TCP and UDP packets (reassembling IP fragments too). A TM frame arrives as two fragments.
    If the same fragment is seen again within DEDUP_S (firewall receive and send), it is used once.
    A packet that cannot be reassembled because a fragment was lost is not emitted. The receiver (CryptoLib, COSMOS) cannot use that packet either."""

    def __init__(self, flows: set[tuple]):
        self.flows = flows                       # (source 4 B, destination 4 B, protocol) to watch
        self.seen: dict[tuple, float] = {}
        self.parts: dict[tuple, dict] = {}

    def push(self, t: float, raw: bytes):
        """When a packet is reassembled, (time of first fragment, source, destination, protocol, source port, destination port, data). Otherwise None."""
        if len(raw) < 34 or raw[12:14] != b"\x08\x00":
            return None
        ip = raw[14:]
        flow = (ip[12:16], ip[16:20], ip[9])
        if flow not in self.flows:
            return None
        frag = struct.unpack("!H", ip[6:8])[0]
        off, more = (frag & 0x1FFF) * 8, bool(frag & 0x2000)
        key = flow + (ip[4:6],)
        if t - self.seen.get(key + (off,), -DEDUP_S - 1) <= DEDUP_S:
            return None
        self.seen[key + (off,)] = t
        if len(self.seen) > 100_000:
            self.seen = {k: v for k, v in self.seen.items() if t - v <= DEDUP_S}
        ihl, total = (ip[0] & 0x0F) * 4, struct.unpack("!H", ip[2:4])[0]
        body = ip[ihl:total] if total > ihl else ip[ihl:]
        if off or more:
            t, body = self._join(key, t, off, more, body)
            if body is None:
                return None
        return self._transport(t, flow, body)

    def _join(self, key: tuple, t: float, off: int, more: bool, body: bytes) -> tuple[float, bytes | None]:
        p = self.parts.get(key)
        if p is None or t - p["t"] > REASM_S:          # IP IDs wrap around, so old fragments are not mixed in
            p = self.parts[key] = {"t": t, "chunks": {}, "end": None}
        p["chunks"][off] = body
        if not more:
            p["end"] = off + len(body)
        pos, out = 0, []
        for o in sorted(p["chunks"]):
            if o != pos:
                break
            out.append(p["chunks"][o])
            pos += len(p["chunks"][o])
        if pos != p["end"]:
            if len(self.parts) > 1000:
                self.parts = {k: v for k, v in self.parts.items() if t - v["t"] <= REASM_S}
            return t, None
        del self.parts[key]
        return p["t"], b"".join(out)

    @staticmethod
    def _transport(t: float, flow: tuple, body: bytes):
        src, dst, proto = flow
        if proto == 17:
            if len(body) < 8:
                return None
            sport, dport, ulen = struct.unpack("!HHH", body[:6])
            data = body[8:ulen] if 8 <= ulen <= len(body) else body[8:]
        else:
            if len(body) < 20:
                return None
            sport, dport = struct.unpack("!HH", body[:4])
            data = body[(body[12] >> 4) * 4:]
        return t, src, dst, proto, sport, dport, data


def _nos3_info(proto: int, sport: int, dport: int, data: bytes) -> dict | None:
    if not data:
        return None
    if proto == 17:
        app = nos3_link.udp_app(data, sport, dport, detail=False)
        return app.get("nos3") if app else None
    layer = dissect.relay_layer(data, to_server=True)   # one operator command line (control room → COSMOS relay)
    return layer.get("nos3") if layer else None


def scan(run_dir: Path, ip: dict[str, str], flows: dict, wins: list[dict],
         tm_log: int = 1, command_log: int | None = None) -> tuple[list, list, list, float]:
    """Reads the NOS3 observation point pcaps and builds, per window, the segment aggregator (LinkMonitor), arrival times per segment, and the space packets carried per segment
    (time, MID, sequence count). If command_log is not given, the aggregator uses the module's COMMAND_LOG (raised above to cover the whole run)."""
    cfg = yaml.safe_load(CONSOLE_YAML.read_text(encoding="utf-8"))
    spec, pcaps = cfg["nos3"], cfg["pcaps"]
    hops = [(h["flow"], h["site"]) for h in spec["up"] + spec["down"]]
    want: dict[str, dict] = {}
    for flow, site in hops:
        f = flows[flow]
        key = (bytes(map(int, ip[f["src"]].split("."))), bytes(map(int, ip[f["dst"]].split("."))),
               PROTO_NUM[f["proto"]], int(f["port"]))
        want.setdefault(pcaps[site]["file"], {})[key] = (flow, site)
    monitors = [nos3_link.LinkMonitor(spec, tm_log=tm_log, command_log=command_log) for _ in wins]
    times = [{f"{fl}@{si}": [] for fl, si in hops} for _ in wins]
    packets = [{f"{fl}@{si}": [] for fl, si in hops} for _ in wins]
    last_t = 0.0
    for pcap, keys in want.items():
        asm = Reassembler({k[:3] for k in keys})
        for t, raw in iter_records(run_dir / pcap):
            last_t = max(last_t, t)
            d = asm.push(t, raw)
            if d is None:
                continue
            t0, src, dst, proto, sport, dport, data = d
            hop = keys.get((src, dst, proto, dport))
            info = _nos3_info(proto, sport, dport, data) if hop else None
            i = _which(t0, wins)
            if info is None or i is None:
                continue
            flow, site = hop
            monitors[i].observe(flow, site, info, t0)
            times[i][f"{flow}@{site}"].append(t0)
            packets[i][f"{flow}@{site}"] += [(t0, p.get("mid"), p.get("seq")) for p in info.get("packets", [])]
    for per_window in times:
        for v in per_window.values():
            v.sort()
    for per_window in packets:
        for v in per_window.values():
            v.sort(key=lambda x: x[0])
    return monitors, times, packets, last_t


# ---------------------------------------------------------------- indicators
def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def _p95(xs: list[float]) -> float:
    s = sorted(xs)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def _bursts(ts: list[float], eps: float = BURST_S) -> list[float]:
    """Groups arrivals that are close together: the first time of each group."""
    out, last = [], None
    for t in ts:
        if last is None or t - last > eps:
            out.append(t)
        last = t
    return out


def _active(ts: list[float], gap_s: float) -> list[list[float]]:
    """Spans taken as 'when that segment was alive' while neighbouring arrivals are within gap_s. A single isolated arrival has length 0.
    Adding margin around arrivals would let the arrivals at both ends of an outage borrow time into it."""
    out: list[list[float]] = []
    for t in ts:
        if out and t - out[-1][1] <= gap_s:
            out[-1][1] = t
        else:
            out.append([t, t])
    return out


def _overlap(intervals: list[list[float]], a: float, b: float) -> float:
    """Length by which the spans overlap (a, b)."""
    i = max(0, bisect.bisect_right([s for s, _ in intervals], a) - 1)
    total = 0.0
    while i < len(intervals) and intervals[i][0] < b:
        total += max(0.0, min(b, intervals[i][1]) - max(a, intervals[i][0]))
        i += 1
    return total


def _matched(src: list[tuple], dst: list[tuple]) -> int:
    """Number of src packets (time, MID, sequence count) seen again at dst within MATCH_S with the same MID and sequence count. dst is in time order."""
    at: dict[tuple, list[float]] = {}
    for t, mid, seq in dst:
        at.setdefault((mid, seq), []).append(t)
    n = 0
    for t, mid, seq in src:
        ts = at.get((mid, seq), [])
        i = bisect.bisect_left(ts, t)
        n += i < len(ts) and ts[i] - t <= MATCH_S
    return n


def telemetry(times: dict, packets: dict, mon, gap_s: float) -> dict:
    c2 = times["C2@jn_ctl"]
    gs_pk, cosmos_pk = packets["S4@space"], packets["C2@jn_ctl"]
    ground_ok = _matched(gs_pk, cosmos_pk)
    events = _bursts(c2)
    flowing = [b - a for a, b in zip(events, events[1:]) if b - a <= gap_s]
    # only frames carrying packets are looked at. COSMOS being quiet while frames with only fill arrive means there is no telemetry to send
    gs_on = _active([t for t, _, _ in gs_pk], gap_s)
    sat_on = _active([t for t, _, _ in packets["S4@sat"]], gap_s)
    gaps = {k: {"count": 0, "seconds": 0.0} for k in GAP_PLACES}
    for a, b in zip(events, events[1:]):
        if b - a <= gap_s:
            continue
        ground = _overlap(gs_on, a, b)                      # ground station received but COSMOS did not
        space_link = max(0.0, _overlap(sat_on, a, b) - ground)   # only the satellite sent (including outside the pass)
        share = {"ground": ground, "space_link": space_link, "source": max(0.0, (b - a) - ground - space_link)}
        gaps[max(share, key=share.get)]["count"] += 1
        for k, v in share.items():
            gaps[k]["seconds"] = round(gaps[k]["seconds"] + v, 3)
    snap = mon.snapshot()
    return {"packets": len(cosmos_pk),
            "interval_s": {"median": round(statistics.median(flowing), 3), "p95": round(_p95(flowing), 3)} if flowing else None,
            "jitter_s": round(statistics.pstdev(flowing), 3) if len(flowing) >= 2 else None,
            "lost_by_seq": sum(r["gaps"] for r in snap["telemetry"]),
            "frames_lost_space": snap["downlink"]["frame_gaps"],
            "ground_station_packets": len(gs_pk),
            "lost_ground": len(gs_pk) - ground_ok,
            "gaps": gaps}


def commands(mon) -> dict:
    rows = mon.snapshot()["commands"]
    lat = [r["latency_ms"] for r in rows if r["delivered"] and r["latency_ms"] is not None]
    return {"issued": len(rows), "delivered": sum(1 for r in rows if r["delivered"]),
            "via_operator": sum(1 for r in rows if r["via"] == "operator"),
            "latency_ms": {"median": statistics.median(lat), "p95": _p95(lat), "max": max(lat)} if lat else None,
            "jitter_ms": round(statistics.pstdev(lat), 1) if len(lat) >= 2 else None}


def drops(run_dir: Path, wins: list[dict]) -> list[dict]:
    out = [{"total": 0, "by_firewall": {}} for _ in wins]
    for d in runs.flows_tool().read_drops(run_dir):
        try:
            i = _which(float(d["simtime"]), wins)
        except (KeyError, ValueError):
            continue
        if i is not None:
            out[i]["total"] += 1
            out[i]["by_firewall"][d["firewall"]] = out[i]["by_firewall"].get(d["firewall"], 0) + 1
    return out


def summarize(run_dir: Path, sot: dict, ip: dict[str, str], *, gap_s: float = 3.0, settle_s: float = 60.0) -> dict:
    tb = time_base(run_dir)
    wins, ids = make_windows(run_dir, tb, settle_s)
    monitors, times, packets, last_t = scan(run_dir, ip, sot["flows"], wins)
    dr = drops(run_dir, wins)
    out = []
    for w, mon, ts, pk, d in zip(wins, monitors, times, packets, dr):
        end = w["t1"] if w["t1"] is not None else max(last_t, w["t0"])
        dur = max(end - w["t0"], 0.0)
        n = {k: len(v) for k, v in ts.items()}
        tel = telemetry(ts, pk, mon, gap_s)
        gs_pk = tel["ground_station_packets"]
        out.append({**w, "seconds": round(dur, 3),
                    "hops": {k: {"count": c, "packets": len(pk[k]), "rate": round(c / dur, 3) if dur else None}
                             for k, c in n.items()},
                    "delivery": {"uplink_space": _ratio(n["S3@sat"], n["S3@space"]),
                                 "downlink_space": _ratio(n["S4@space"], n["S4@sat"]),
                                 "downlink_space_in_pass": _ratio(n["S4@space"], n["S4@space"] + tel["frames_lost_space"]),
                                 "downlink_ground": _ratio(gs_pk - tel["lost_ground"], gs_pk)},
                    "commands": commands(mon), "telemetry": tel, "drops": d})
    return {"run_dir": str(run_dir), "time_base": tb, "gap_s": gap_s, "settle_s": settle_s, "scenarios": ids,
            "windows": out}


# ---------------------------------------------------------------- report
def _fmt(v, unit: str = "") -> str:
    if v is None:
        return "–"
    if isinstance(v, float):
        v = f"{v:.3f}".rstrip("0").rstrip(".")
    return f"{v}{unit}"


def to_markdown(s: dict) -> str:
    wins = s["windows"]
    head = [WINDOW_NAMES[w["name"]] + (f" (+settling {s['settle_s']:g} s)" if w["name"] == "during" else "") for w in wins]
    rows: list[tuple[str, list[str]]] = []

    def add(label, fn):
        rows.append((label, [fn(w) for w in wins]))

    add("Window (simulation s)", lambda w: f"{w['t0']:g} ~ {_fmt(w['t1'])}")
    add("Commands sent / reached satellite", lambda w: f"{w['commands']['issued']} / {w['commands']['delivered']}")
    add("Command latency median · p95 (ms)", lambda w: "–" if not w["commands"]["latency_ms"] else
        f"{w['commands']['latency_ms']['median']} · {w['commands']['latency_ms']['p95']}")
    add("Command latency jitter (ms)", lambda w: _fmt(w["commands"]["jitter_ms"]))
    add("TM frames sent by satellite", lambda w: str(w["hops"]["S4@sat"]["count"]))
    add("TM frames received by ground station · downlink delivery rate (outside contact window included)",
        lambda w: f"{w['hops']['S4@space']['count']} · {_fmt(w['delivery']['downlink_space'])}")
    add("TM frames lost on space link during pass · delivery rate",
        lambda w: f"{w['telemetry']['frames_lost_space']} · {_fmt(w['delivery']['downlink_space_in_pass'])}")
    add("TM packets received by ground station → arrived at COSMOS · ground segment delivery rate",
        lambda w: f"{w['telemetry']['ground_station_packets']} → {w['telemetry']['packets']} · {_fmt(w['delivery']['downlink_ground'])}")
    add("TM arrival interval median (s)", lambda w: "–" if not w["telemetry"]["interval_s"] else _fmt(w["telemetry"]["interval_s"]["median"]))
    add("TM arrival jitter (s)", lambda w: _fmt(w["telemetry"]["jitter_s"]))
    for key, label in GAP_PLACES.items():
        add(f"TM gaps: {label} (count · s)", lambda w, k=key: f"{w['telemetry']['gaps'][k]['count']} · {_fmt(w['telemetry']['gaps'][k]['seconds'])}")
    add("Lost TM packets counted by sequence count (at COSMOS)", lambda w: str(w["telemetry"]["lost_by_seq"]))
    add("Space link uplink delivery rate (TC)", lambda w: _fmt(w["delivery"]["uplink_space"]))
    add("Firewall drops", lambda w: f"{w['drops']['total']}" + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(w["drops"]["by_firewall"].items())) + ")" if w["drops"]["by_firewall"] else ""))

    tb = s["time_base"]
    lines = ["# Experiment E6 scenario impact", "",
             f"Run folder {s['run_dir']} · scenarios {', '.join(s['scenarios']) or 'none (whole run as one window)'} · "
             f"gap threshold {s['gap_s']:g} s", "",
             "| Indicator | " + " | ".join(head) + " |", "| --- |" + " --- |" * len(head)]
    lines += [f"| {label} | " + " | ".join(vals) + " |" for label, vals in rows]
    lines += ["", "- A gap is a period in which COSMOS received no telemetry for longer than the gap threshold. Gap time is split by place and summed. "
              "Time in which the ground station received and COSMOS did not is **ground segment**, time in which only the satellite sent is **space link** "
              "(outside contact window included), and time in which the satellite did not send either is **satellite stopped sending**. Receiving or sending time is "
              "time in which frames carrying telemetry packets followed each other within the gap threshold (idle frames excluded). Each gap is counted once, "
              "at the place where it was longest.",
              "- The TM arrival interval is the interval between groups of packets carried in one frame. Jitter is the standard deviation of command latency and "
              "the standard deviation of TM arrival intervals within the gap threshold.",
              "- Frames are counted after IP fragments are reassembled. A frame that lost even one IP fragment is counted as not received (CryptoLib "
              "cannot process it either). The same IP fragment seen again at the same observation point within 1 s (firewall receive and send) is counted once.",
              "- When there is no telemetry to send, TM frames are sent as idle frames. So the ground segment delivery rate is not computed from frame counts but by "
              "comparing the TM packets carried in frames at the ground station and at COSMOS by MID and sequence count.",
              "- Frames lost during the pass are the counts skipped by the master channel frame count of the frames the ground station received. "
              "Delivery rate during pass = received frames / (received frames + lost frames). The 'outside contact window included' rate mainly reflects visibility time.",
              f"- Time: simulation time = wall clock − wall clock at simulation time 0 ({_fmt(tb['clock0'])}, {tb['source']}). "
              "This reference stays the same when 'to next pass' moves the orbit time. If the real-time scheduler falls behind, the windows shift by that much.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", help="run folder (default: live_ot/results/LATEST)")
    ap.add_argument("--out", help="folder to write the report to (default: <run folder>/experiments)")
    ap.add_argument("--bindings", type=Path, default=runs.BINDINGS, help="node address table (default: generated bindings.json)")
    ap.add_argument("--gap", type=float, default=3.0, help="gap counted as a TM gap (s, default 3)")
    ap.add_argument("--settle", type=float, default=60.0, help="time after the last step during which the impact is taken to remain (s, default 60)")
    a = ap.parse_args(argv)

    run_dir = runs.resolve_run_dir(a.run_dir)
    if not (run_dir / "jn_fw_ctl.pcap").exists():
        runs.die(f"No NOS3 observation point pcap: {run_dir}/jn_fw_ctl.pcap")
    s = summarize(run_dir, runs.load_sot(), runs.bindings_ip(a.bindings), gap_s=a.gap, settle_s=a.settle)
    out = Path(a.out) if a.out else run_dir / "experiments"
    out.mkdir(parents=True, exist_ok=True)
    (out / "e6_impact.json").write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = out / "e6_impact.md"
    md.write_text(to_markdown(s), encoding="utf-8")
    for w in s["windows"]:
        c, t, dv = w["commands"], w["telemetry"], w["delivery"]
        print(f"E6 {WINDOW_NAMES[w['name']]}: commands {c['issued']}/{c['delivered']} reached · TM {t['packets']} · "
              f"delivery rate space link during pass {_fmt(dv['downlink_space_in_pass'])} · ground segment {_fmt(dv['downlink_ground'])} · "
              f"gaps ground segment {t['gaps']['ground']['count']} · space link {t['gaps']['space_link']['count']} · "
              f"satellite {t['gaps']['source']['count']}")
    print(f"Report: {md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

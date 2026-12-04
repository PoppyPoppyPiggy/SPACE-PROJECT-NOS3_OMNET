#!/usr/bin/env python3
"""Verify every named UDP packet against scalar counts and observed IPv4 paths."""

import argparse
import csv
import json
import math
import re
import shlex
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path


NETWORK = "SpaceEcoNetwork"
LIMITATIONS = (
    "These are synthetic Ethernet/IPv4/UDP network simulation measurements, "
    "not real industrial process or satellite radio measurements. TestResult "
    "is independently scheduled; it does not prove a build or test completed. "
    "Routes list IPv4 nodes; transparent Ethernet switches are not IPv4 hops."
)
CSV_COLUMNS = ["time", "event", "node", "module", "packet", "bytes", "treeId"]
CSV_EVENTS = {"ipv4Origin", "ipv4Receive", "appReceived"}
COUNT_SCALARS = ("packetSent:count", "packetReceived:count")
APP_MODULE = re.compile(r"\.app\[\d+\]$")
# 오류는 모두 세지만 메시지는 앞의 100개만 보고서에 남긴다
MAX_RECORDED_ERRORS = 100


@dataclass(frozen=True)
class Flow:
    name: str
    count: int
    route: tuple[str, ...]
    source_app_index: int
    sink_app_index: int
    payload_bytes: int
    start: Decimal
    interval: Decimal

    @property
    def source_app(self):
        return f"{self.route[0]}.app[{self.source_app_index}]"

    @property
    def sink_app(self):
        return f"{self.route[-1]}.app[{self.sink_app_index}]"


def artifact_route(company):
    return (
        f"daejeon.company[{company}].work.workstation",
        f"daejeon.company[{company}].edgeRouter",
        "daejeon.regionalRouter", "wanCore", "gyeongnam.regionalRouter",
        f"gyeongnam.company[{company}].edgeRouter",
        f"gyeongnam.company[{company}].test.server",
    )


TELEMETRY_ROUTE = (
    "jeonnam.company[0].work.workstation",
    "jeonnam.company[0].edgeRouter", "jeonnam.regionalRouter",
    "wanCore", "daejeon.regionalRouter", "daejeon.company[0].edgeRouter",
    "daejeon.company[0].office.server",
)


def flow_specs(config):
    """설정별 기대 흐름. 값은 simulations/omnetpp.ini와 같아야 한다."""
    if config == "Demo":
        # Demo는 Baseline과 시작·종료 시각이 같고 전송 간격만 길다
        artifact_count, artifact_interval = 10, Decimal("1")
        result_count, result_interval = 4, Decimal("0.5")
        telemetry_count, telemetry_interval = 10, Decimal("1")
    else:
        artifact_count, artifact_interval = 500, Decimal("0.02")
        result_count, result_interval = 100, Decimal("0.02")
        telemetry_count, telemetry_interval = 100, Decimal("0.1")
    flows = [
        Flow("Artifact", artifact_count, artifact_route(0),
             source_app_index=0, sink_app_index=0, payload_bytes=1200,
             start=Decimal("10"), interval=artifact_interval),
        Flow("TestResult", result_count, tuple(reversed(artifact_route(0))),
             source_app_index=1, sink_app_index=1, payload_bytes=256,
             start=Decimal("21"), interval=result_interval),
        Flow("Telemetry", telemetry_count, TELEMETRY_ROUTE,
             source_app_index=0, sink_app_index=0, payload_bytes=256,
             start=Decimal("12"), interval=telemetry_interval),
    ]
    if config == "Scaled":
        flows.append(Flow("ScaledArtifact", 100, artifact_route(1),
                          source_app_index=0, sink_app_index=0, payload_bytes=1200,
                          start=Decimal("14"), interval=Decimal("0.1")))
    return flows


class Checks:
    def __init__(self):
        self.errors = []
        self.error_count = 0

    def require(self, condition, message):
        if not condition:
            self.error_count += 1
            if len(self.errors) < MAX_RECORDED_ERRORS:
                self.errors.append(message)
        return bool(condition)


def relative(module):
    prefix = NETWORK + "."
    return module[len(prefix):] if module.startswith(prefix) else module


def select_file(directory, preferred, pattern):
    matches = sorted(directory.glob(pattern))
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        raise ValueError(f"Ambiguous result files: {[p.name for p in matches]}")
    candidate = directory / preferred
    if candidate.is_file():
        return candidate
    raise ValueError(f"Missing result file: {candidate}")


def read_scalars(path, config, checks):
    counts = {}
    runs = []
    configurations = []
    with path.open(encoding="utf-8") as handle:
        for lineno, line in enumerate(handle, 1):
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            fields = shlex.split(line, comments=False, posix=True)
            if fields[0] == "run":
                runs.append(fields[1])
            elif fields[:2] == ["attr", "configname"]:
                configurations.append(fields[2])
            elif fields[0] == "scalar" and len(fields) == 4:
                if fields[2] not in COUNT_SCALARS:
                    continue
                key = (relative(fields[1]), fields[2])
                checks.require(key not in counts, f"Duplicate scalar {key} at line {lineno}")
                value = float(fields[3])
                checks.require(math.isfinite(value) and value >= 0 and value.is_integer(),
                               f"Invalid packet count {fields[3]} for {key}")
                counts[key] = value
    checks.require(len(runs) == 1, f"Expected one scalar run, found {len(runs)}")
    checks.require(configurations == [config],
                   f"Scalar configuration is {configurations}, expected [{config}]")
    run_id = runs[0] if len(runs) == 1 else None
    return counts, run_id


def read_paths(path, checks):
    packets = defaultdict(list)
    tree_names = defaultdict(set)
    last_time = Decimal("-1")
    row_count = 0
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != CSV_COLUMNS:
            raise ValueError(f"Unexpected CSV columns: {reader.fieldnames}; expected {CSV_COLUMNS}")
        for lineno, row in enumerate(reader, 2):
            row_count += 1
            if None in row or any(value is None for value in row.values()):
                checks.require(False, f"Wrong number of CSV fields at line {lineno}")
                continue
            try:
                time = Decimal(row["time"])
                size = int(row["bytes"])
                tree_id = int(row["treeId"])
                if not time.is_finite():
                    raise ValueError("time is not finite")
            except (ValueError, InvalidOperation, TypeError) as exc:
                checks.require(False, f"Invalid CSV values at line {lineno}: {exc}")
                continue
            checks.require(time >= 0 and time >= last_time,
                           f"CSV time out of order at line {lineno}")
            checks.require(size > 0 and tree_id >= 0,
                           f"Nonpositive size or invalid treeId at line {lineno}")
            checks.require(row["module"].startswith(NETWORK + "."),
                           f"Unexpected network root at CSV line {lineno}")
            checks.require(row["event"] in CSV_EVENTS,
                           f"Unknown event {row['event']} at line {lineno}")
            last_time = time
            row.update(time=time, bytes=size, treeId=tree_id, line=lineno)
            packets[row["packet"]].append(row)
            tree_names[tree_id].add(row["packet"])
    for tree_id, names in tree_names.items():
        checks.require(len(names) == 1, f"treeId {tree_id} identifies multiple packets: {sorted(names)}")
    return packets, row_count


def expected_events(flow):
    """한 패킷이 남겨야 할 (event, node) 순서: 송신 IPv4, 이후 IPv4 홉마다, 목적지 앱."""
    events = [("ipv4Origin", flow.route[0])]
    events += [("ipv4Receive", node) for node in flow.route[1:]]
    events.append(("appReceived", flow.route[-1]))
    return events


def check_packet(flow, index, rows, expected, checks):
    """패킷 하나의 CSV 행을 검사한다. (목적지 도착 행 수, 네트워크 지연 ms 또는 None)을 돌려준다."""
    packet_name = f"{flow.name}-{index}"
    observed = [(row["event"], row["node"]) for row in rows]
    checks.require(observed == expected,
                   f"{packet_name}: expected full ordered IPv4 route and one sink event; got {observed}")
    checks.require(len({row["treeId"] for row in rows}) == 1,
                   f"{packet_name}: more than one message tree (duplicate/reused packet name)")
    arrivals = [row for row in rows if row["event"] == "appReceived"]
    checks.require(len(arrivals) == 1, f"{packet_name}: expected one sink event, got {len(arrivals)}")
    for row in rows:
        if row["event"] == "appReceived":
            expected_module = flow.sink_app
        else:
            expected_module = row["node"] + ".ipv4.ip"
        checks.require(relative(row["module"]) == expected_module,
                       f"{packet_name}: unexpected signal source {row['module']}")
    expected_start = flow.start + index * flow.interval
    checks.require(rows[0]["time"] == expected_start,
                   f"{packet_name}: origin time {rows[0]['time']}, expected {expected_start}")
    for previous, current in zip(rows, rows[1:]):
        checks.require(current["time"] >= previous["time"],
                       f"{packet_name}: event times decrease")
        if current["node"] != previous["node"]:
            checks.require(current["time"] > previous["time"],
                           f"{packet_name}: nonpositive delay between IPv4 nodes")
    delay_ms = None
    if len(arrivals) == 1:
        arrival = arrivals[0]
        checks.require(arrival["bytes"] == flow.payload_bytes,
                       f"{packet_name}: sink payload {arrival['bytes']}B, expected {flow.payload_bytes}B")
        delay = arrival["time"] - rows[0]["time"]
        checks.require(delay > 0, f"{packet_name}: nonpositive end-to-end network delay")
        delay_value = float(delay * 1000)
        if checks.require(math.isfinite(delay_value), f"{packet_name}: network delay is not finite"):
            delay_ms = delay_value
    return len(arrivals), delay_ms


def optional_count(value):
    """스칼라 값을 정수로. 없거나 유한하지 않으면 None."""
    if value is None or not math.isfinite(value):
        return None
    return int(value)


def delay_summary(delays):
    if not delays:
        return None
    return {"min": min(delays), "mean": statistics.fmean(delays), "max": max(delays)}


def verify(directory, config, checks):
    scalar_path = select_file(directory, f"{config}-0.sca", f"{config}-*.sca")
    path_csv = select_file(directory, f"{config}-paths.csv", f"{config}-paths.csv")
    counts, run_id = read_scalars(scalar_path, config, checks)
    packets, row_count = read_paths(path_csv, checks)
    specs = flow_specs(config)
    expected_names = {f"{flow.name}-{i}" for flow in specs for i in range(flow.count)}
    missing = sorted(expected_names - packets.keys())
    unexpected = sorted(packets.keys() - expected_names)
    checks.require(not missing, f"Missing {len(missing)} packet names: {missing[:12]}")
    checks.require(not unexpected, f"Unexpected {len(unexpected)} packet names: {unexpected[:12]}")

    allowed_nonzero = {}
    summaries = []
    total_delivered = 0
    for flow in specs:
        source_key = (flow.source_app, "packetSent:count")
        sink_key = (flow.sink_app, "packetReceived:count")
        allowed_nonzero[source_key] = flow.count
        allowed_nonzero[sink_key] = flow.count
        sent = counts.get(source_key)
        received = counts.get(sink_key)
        checks.require(sent == flow.count,
                       f"{flow.name}: sent scalar {sent}, expected {flow.count} at {flow.source_app}")
        checks.require(received == flow.count,
                       f"{flow.name}: received scalar {received}, expected {flow.count} at {flow.sink_app}")

        expected = expected_events(flow)
        delays = []
        verified_packets = 0
        delivered = 0
        for index in range(flow.count):
            rows = packets.get(f"{flow.name}-{index}", [])
            if not rows:
                continue
            errors_before = checks.error_count
            arrivals, delay_ms = check_packet(flow, index, rows, expected, checks)
            delivered += arrivals
            if delay_ms is not None:
                delays.append(delay_ms)
            if checks.error_count == errors_before:
                verified_packets += 1

        checks.require(delivered == flow.count,
                       f"{flow.name}: CSV sink count {delivered}, expected {flow.count}")
        checks.require(received == delivered,
                       f"{flow.name}: scalar sink count {received} differs from CSV {delivered}")
        total_delivered += delivered
        summaries.append({
            "name": flow.name, "expected": flow.count,
            "sent": optional_count(sent),
            "received": optional_count(received),
            "csv_sink_events": delivered, "verified_packets": verified_packets,
            "source_app": flow.source_app, "sink_app": flow.sink_app,
            "ipv4_route": list(flow.route), "payload_bytes": flow.payload_bytes,
            "network_delay_ms": delay_summary(delays),
        })
    for key, value in counts.items():
        if APP_MODULE.search(key[0]) and value != 0:
            checks.require(key in allowed_nonzero,
                           f"Unexpected nonzero application packet count: {key}={value}")
    return {
        "run_id": run_id, "scalar_file": str(scalar_path), "path_file": str(path_csv),
        "total_packets_expected": len(expected_names), "total_packets_delivered": total_delivered,
        "recorded_event_rows": row_count, "flows": summaries,
    }


def save_report(directory, report):
    (directory / "verification.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    lines = [f"# {report['configuration']}: {report['status'].upper()}", "", LIMITATIONS, ""]
    if "flows" in report:
        lines += ["| Flow | Expected | Sent | Received | Complete routes verified | Mean network delay (ms) |",
                  "|---|---:|---:|---:|---:|---:|"]
        for flow in report["flows"]:
            delay = flow["network_delay_ms"]
            mean = f"{delay['mean']:.6f}" if delay else "—"
            lines.append(f"| {flow['name']} | {flow['expected']} | {flow['sent']} | {flow['received']} "
                         f"| {flow['verified_packets']} | {mean} |")
        lines += ["", "Every packet is checked for its complete ordered IPv4 route, "
                  "unique message tree, scheduled origin time, positive network delay, "
                  "expected payload size, and exactly one application delivery.", ""]
        for flow in report["flows"]:
            lines.append(f"- **{flow['name']}:** " + " → ".join(flow["ipv4_route"]))
    if report["error_count"]:
        lines += ["", f"Verification errors: {report['error_count']}", ""]
        lines += [f"- {error}" for error in report["errors"]]
    (directory / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, choices=("Baseline", "Demo", "Scaled"))
    parser.add_argument("--results", required=True, type=Path,
                        help="Existing directory containing this run's .sca and paths CSV")
    args = parser.parse_args()
    directory = args.results.expanduser().resolve()
    if not directory.is_dir():
        parser.error(f"Result directory does not exist: {directory}")
    checks = Checks()
    report = {"configuration": args.config, "limitations": LIMITATIONS}
    try:
        report.update(verify(directory, args.config, checks))
    except (OSError, ValueError, KeyError, IndexError, ArithmeticError, csv.Error) as exc:
        checks.require(False, f"Cannot verify result data: {exc}")
    status = "passed" if checks.error_count == 0 else "failed"
    report.update(status=status, error_count=checks.error_count, errors=checks.errors)
    save_report(directory, report)
    print(f"{args.config}: {report['status'].upper()} "
          f"({report.get('total_packets_delivered', 0)}/{report.get('total_packets_expected', 0)} packets delivered)")
    for error in checks.errors[:10]:
        print(f"  {error}", file=sys.stderr)
    return 0 if checks.error_count == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""OT&E structure flow verdicts: allowed flows (F, O) must succeed, blocked flows (N) must fail by being blocked at a firewall.

    flows.py once --run-dir R [--mode docker|netns --pid node=PID ...]
    flows.py loop --run-dir R --minutes 30 --interval 2      (allowed flows only, repeated)

The command depends on the source node.
- business containers (postgres:16-alpine): wget for 443, psql for 5432, nc connect for other ports
- OT&E and space containers (python:3.11-slim): ot_sim.py probe (HTTP, CCSDS, Modbus, ACU, space link UDP)
- COSMOS container (jn-gsw): one UDP datagram with Ruby
Evidence for blocked flows: besides the failure (exit code ≠ 0), check that the firewall drop log (*-drops.csv) holds the same source, destination and port.
NOS3 flows (scope: nos3) send no commands; they are judged by whether real NOS3 traffic appears in the pcap.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
SOT = REPO / "sot" / "ot_target"
BINDINGS = ROOT / "simulations" / "generated" / "bindings.json"
SERVICES = ROOT / "services"
OT_NODES = {"gn-ccs", "gn-scada", "gn-egse", "gn-tvac-plc", "jn-mcs", "jn-fds", "jn-fep", "jn-acu", "jn-sat"}
PROBE_KIND = {443: "http", 5001: "ccsds", 5100: "ccsds", 502: "modbus", 5200: "acu", 8010: "udptc", 8011: "udpping"}
# per ot_sim.py probe type, the string that must appear in the output on success
PROBE_EXPECT = {"http": "placeholder", "ccsds": "ack", "modbus": "registers", "acu": "ACU", "tcp": "tcp-ok",
                "udptc": "TM", "udpping": "PONG"}
SCENARIO = Path(os.environ.get("LIVE_RUNTIME", ROOT / "runtime")) / "scenario.json"   # the rehearsal has its own folder
NOS3 = ROOT / "nos3" / "nos3.sh"
# NOS3 flows: in which pcap a packet shows that it passed that segment
NOS3_OBSERVE = {"C1": "jn_fw_ctl.pcap", "C2": "jn_fw_ctl.pcap", "S3": "jn_sat_rf.pcap", "S4": "jn_gs_rf.pcap"}

PCAP_HEADER = 24     # pcap file header
RECORD_HEADER = 16   # record header: seconds, microseconds, stored length, original length (4 B each, little endian)


def space_visible() -> tuple[bool, str]:
    """Space link flows (scope: space-pass) are judged only while the satellite is visible. The current elevation is computed with the same orbit equations as the scenario."""
    if str(SERVICES) not in sys.path:
        sys.path.insert(0, str(SERVICES))
    import ot_sim
    if not SCENARIO.exists():
        return False, "no scenario file"
    sc = json.loads(SCENARIO.read_text())
    el = ot_sim.elevation_now(sc)
    mask = ot_sim.horizon_mask(sc)
    return el >= mask + 1, f"elevation {el:.1f}° (mask {mask}°)"


def pcap_mark(run_dir: Path, pcap: str) -> int:
    """Current pcap size (bytes). Used to count only records appended after it (pcap times are simulation times and cannot be compared with the wall clock)."""
    path = run_dir / pcap
    return path.stat().st_size if path.exists() else 0


def _records_after(path: Path, mark: int) -> bytes:
    """From the first record boundary after mark (byte position) to the end of the file.

    The pcap recorder flushes after every record (alwaysFlush). So mark (the file size then) is usually a record boundary: if the record header there looks valid,
    go straight there. Otherwise skip record headers from the start to find the first boundary after mark (either way the whole pcap is not read)."""
    size = path.stat().st_size
    pos = PCAP_HEADER
    with path.open("rb") as fh:
        fh.seek(mark)
        head = fh.read(RECORD_HEADER)
        if mark > pos and len(head) == RECORD_HEADER:
            _, usec, incl, orig = struct.unpack("<IIII", head)
            if usec < 1_000_000 and incl <= orig <= 262_144 and mark + RECORD_HEADER + incl <= size:
                pos = mark
        while pos < mark and pos + RECORD_HEADER <= size:
            fh.seek(pos + 8)                                          # stored length field
            pos += RECORD_HEADER + struct.unpack("<I", fh.read(4))[0]
        fh.seek(pos)
        return fh.read()


def _udp_matches(frame: bytes, src: bytes, dst: bytes, dport: int) -> bool:
    """Whether an Ethernet frame is IPv4 UDP src → dst:dport. From the second fragment on there is no UDP header, so only the first fragment matches."""
    if len(frame) < 42 or frame[12:14] != b"\x08\x00" or frame[23] != 17:   # Ethernet 14 + IPv4 20 + UDP 8 B, IPv4, UDP
        return False
    if struct.unpack("!H", frame[20:22])[0] & 0x1FFF:                       # fragment offset ≠ 0
        return False
    udp = 14 + (frame[14] & 0x0F) * 4                                        # Ethernet header + IPv4 header length
    return frame[26:30] == src and frame[30:34] == dst and struct.unpack("!H", frame[udp + 2:udp + 4])[0] == dport


def observed(run_dir: Path, pcap: str, src_ip: str, dst_ip: str, dport: int, mark: int = 0) -> int:
    """Number of UDP frames src → dst:dport recorded in the pcap after mark (byte position, pcap_mark). IP fragments count only the first fragment."""
    path = run_dir / pcap
    if not path.exists() or path.stat().st_size <= mark:
        return 0                                   # no records appended after mark
    data = _records_after(path, mark)
    src, dst = bytes(map(int, src_ip.split("."))), bytes(map(int, dst_ip.split(".")))
    n, off = 0, 0
    while off + RECORD_HEADER <= len(data):
        _, _, incl, _ = struct.unpack("<IIII", data[off:off + RECORD_HEADER])
        frame = data[off + RECORD_HEADER:off + RECORD_HEADER + incl]
        off += RECORD_HEADER + incl
        if _udp_matches(frame, src, dst, dport):
            n += 1
    return n


def flow_cmd(mode: str, f: dict, ip: str) -> tuple[str, str]:
    """(command, string that must appear in the output on success). mode is docker or netns (rehearsal: uses host tools)."""
    port, src = f["port"], f["src"]
    if src == "jn-gsw" and mode == "docker":   # COSMOS image: no Python, so Ruby sends the UDP datagram and waits 3 s for a reply
        return (f"ruby -rsocket -e 's=UDPSocket.new; s.send(\"PROBE {f['id']}\",0,\"{ip}\",{port}); "
                f"exit(IO.select([s],nil,nil,3) ? 0 : 1)'", "")
    if src in OT_NODES or mode == "netns":
        sim = "/sim/ot_sim.py" if mode == "docker" else str(SERVICES / "ot_sim.py")
        kind = PROBE_KIND.get(port, "tcp")
        env = "" if mode == "docker" else f"SCENARIO={SCENARIO} "   # the container reads /run/dtwin/scenario.json
        return f"{env}python3 {sim} probe {kind} {ip} {port} {f['id']}", PROBE_EXPECT[kind]
    if f.get("proto") == "udp":   # send UDP with busybox nc and read replies for 2 s. Any reply counts as arrived
        return (f"r=$(printf 'PROBE {f['id']}' | nc -u -w 2 {ip} {port}); [ -n \"$r\" ] && echo \"udp-reply $r\"",
                "udp-reply")
    if port == 5432:
        return f"PGCONNECT_TIMEOUT=6 psql -h {ip} -U postgres -tAc \"select 'flow-{f['id']}'\"", f"flow-{f['id']}"
    if port == 443:
        return f"wget -q -T 6 -O - 'http://{ip}:443/{f['id']}'", "placeholder"
    return f"nc -w 6 {ip} {port} </dev/null && echo tcp-ok", "tcp-ok"


def run_in_node(mode: str, pids: dict, node: str, cmd: str, timeout: float = 25) -> tuple[int, str]:
    """One shell command inside a node: (exit code, output). docker uses docker exec, netns uses nsenter."""
    argv = (["docker", "exec", node, "sh", "-c", cmd] if mode == "docker"
            else ["nsenter", "-t", str(pids[node]), "-n", "bash", "-c", cmd])
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "(timeout)"


def read_drops(run_dir: Path) -> list[dict]:
    """All firewall drop records (*-drops.csv)."""
    out = []
    for f in run_dir.glob("*-drops.csv"):
        with f.open(encoding="utf-8") as fh:
            out += list(csv.DictReader(fh))
    return out


PROTO_NUM = {"tcp": "6", "udp": "17", "icmp": "1"}   # the proto field of a drop record is the IP protocol number


def same_flow(d: dict, ip: dict, f: dict) -> bool:
    """Whether a drop record line belongs to flow f (source, destination, protocol, port). For flows with unknown protocol the protocol is not checked."""
    proto = PROTO_NUM.get(str(f.get("proto", "")).lower())
    return (d["src"] == ip[f["src"]] and d["dst"] == ip[f["dst"]] and int(d["dport"]) == int(f["port"])
            and (proto is None or str(d.get("proto", proto)) == proto))


def in_drops(log: list[dict], ip: dict, f: dict) -> bool:
    """Whether flow f is in the firewall drop records."""
    return any(same_flow(d, ip, f) for d in log)


def logged_cell(r: dict) -> str:
    """Drop record column of the verdict table: not applicable to allowed flows."""
    if r.get("firewall_logged"):
        return "yes"
    if r["expect"] == "allow":
        return "–"
    return "no"


def loop_allowed(mode: str, pids: dict, flows: list[dict], ip: dict, minutes: float, interval: float) -> int:
    """Repeats only the allowed flows for minutes (continuous traffic). No verdicts."""
    end, n = time.monotonic() + minutes * 60, 0
    while time.monotonic() < end:
        for f in (x for x in flows if x["expect"] == "allow"):
            run_in_node(mode, pids, f["src"], flow_cmd(mode, f, ip[f["dst"]])[0])
            time.sleep(interval)
        n += 1
        print(f"loop {n}", flush=True)
    return 0


def enable_nos3_tm() -> None:
    """Enable telemetry sending through COSMOS (2 commands) → command and telemetry traffic appears. Wait briefly so that the packets are recorded."""
    out = subprocess.run([str(NOS3), "enable-radio-tm"], capture_output=True, text=True, timeout=60)
    lines = out.stdout.strip().splitlines()
    said = lines[-1] if lines else out.stderr.strip()[-80:]   # env.sh warnings are mixed into stderr
    print(f"       NOS3: enable telemetry sending through COSMOS → {said}", flush=True)
    time.sleep(6)


def report(run_dir: Path, mode: str, results: list[dict], ip: dict) -> int:
    """Matches blocked flows against the firewall drop records, prints a summary and writes flows-once.json and .md. 0 if all match."""
    time.sleep(1)   # until the drop record of the last flow is written to the file
    log = read_drops(run_dir)
    for r in results:
        if r["expect"] == "deny":
            r["firewall_logged"] = in_drops(log, ip, r)
    denied = [r for r in results if r["expect"] == "deny"]
    logged = sum(1 for r in denied if r.get("firewall_logged"))
    passed = sum(r["status"] == "PASS" for r in results)
    skipped = sum(r["status"] == "SKIP" for r in results)
    judged = len(results) - skipped

    skipped_note = f" (skipped {skipped}: satellite out of visibility or no NOS3 in the rehearsal)" if skipped else ""
    print(f"\n{passed}/{judged} PASS{skipped_note} · {logged} of {len(denied)} denied flows confirmed by firewall drop records")

    summary = {"checked_utc": datetime.now(timezone.utc).isoformat(), "mode": mode, "passed": passed,
               "total": judged, "skipped": skipped, "deny_logged": logged, "results": results}
    (run_dir / "flows-once.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")

    md_skipped = f" · skipped {skipped}" if skipped else ""
    lines = [f"# OT structure flow verdict ({mode})", "",
             f"{passed}/{judged} PASS{md_skipped} · denied flows with drop record {logged}/{len(denied)}", "",
             "| Flow | Expected | Source → destination | Verdict | Time | Drop record |", "| --- | --- | --- | --- | --- | --- |"]
    for r in results:
        lines.append(f"| {r['id']} | {r['expect']} | {r['src']} → {r['dst']}:{r['port']} | {r['status']} | {r['seconds']} s | "
                     f"{logged_cell(r)} |")
    (run_dir / "flows-once.md").write_text("\n".join(lines) + "\n")
    return 0 if passed == judged and logged == len(denied) else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["once", "loop"])
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["docker", "netns"], default="docker")
    ap.add_argument("--pid", action="append", default=[])
    ap.add_argument("--minutes", type=float, default=30)
    ap.add_argument("--interval", type=float, default=2)
    a = ap.parse_args()
    flows = yaml.safe_load((SOT / "policy.yaml").read_text(encoding="utf-8"))["flows"]
    ip = {e["node"]: e["ip"] for e in json.loads(BINDINGS.read_text())["endpoints"]}
    pids = {k: int(v) for k, v in (p.split("=") for p in a.pid)}

    if a.action == "loop":
        return loop_allowed(a.mode, pids, flows, ip, a.minutes, a.interval)

    results = []

    def record(f: dict, status: str, seconds: float, output: str, line: str) -> None:
        results.append({"id": f["id"], "src": f["src"], "dst": f["dst"], "proto": f.get("proto"), "port": f["port"],
                        "expect": f["expect"], "status": status, "seconds": round(seconds, 2), "output": output})
        print(f"[{status}] {f['id']:<4} {f['expect']:<5} {f['src']} → {f['dst']}:{f['port']} {line}", flush=True)

    nos3_marks = None   # pcap size noted when a NOS3 flow is first seen
    for f in flows:
        if f.get("scope") == "nos3":
            visible, why = space_visible()
            if a.mode != "docker" or not visible:
                reason = "no NOS3 in the rehearsal" if a.mode != "docker" else f"satellite out of visibility ({why})"
                record(f, "SKIP", 0, reason, f" {reason}")
                continue
            if nos3_marks is None:   # First time: note the current pcap size and enable radio telemetry
                nos3_marks = {p: pcap_mark(a.run_dir, p) for p in set(NOS3_OBSERVE.values())}
                enable_nos3_tm()
            t0 = time.monotonic()
            pcap = NOS3_OBSERVE[f["id"]]
            n = observed(a.run_dir, pcap, ip[f["src"]], ip[f["dst"]], f["port"], nos3_marks[pcap])
            dropped = in_drops(read_drops(a.run_dir), ip, f)
            text = f"{n} observed in {pcap}" + (" · drop record present" if dropped else "")
            record(f, "PASS" if n > 0 and not dropped else "FAIL", time.monotonic() - t0, text, f" {text}")
            continue
        if f.get("scope") == "space-pass":
            visible, why = space_visible()
            if not visible:
                record(f, "SKIP", 0, f"not judged, satellite out of visibility: {why}", f" satellite out of visibility ({why})")
                continue
        cmd, want = flow_cmd(a.mode, f, ip[f["dst"]])
        t0 = time.monotonic()
        rc, out = run_in_node(a.mode, pids, f["src"], cmd)
        dt = time.monotonic() - t0
        if f["expect"] == "allow":
            ok = rc == 0 and want in out
        else:
            ok = rc != 0
        record(f, "PASS" if ok else "FAIL", dt, out[-160:], f"{dt:.1f}s  {out[:70]!r}")
    return report(a.run_dir, a.mode, results, ip)


if __name__ == "__main__":
    sys.exit(main())

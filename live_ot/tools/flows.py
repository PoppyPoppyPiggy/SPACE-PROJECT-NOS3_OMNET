#!/usr/bin/env python3
"""OT 구조 흐름 판정: 허용 흐름(F·O)은 성공해야 하고, 차단 흐름(N)은 방화벽에서 막혀 실패해야 한다.

    flows.py once --run-dir R [--mode docker|netns --pid node=PID ...]
    flows.py loop --run-dir R --minutes 30 --interval 2      (허용 흐름만 반복)

출발 노드에 따라 명령이 다르다.
- 업무 컨테이너(postgres:16-alpine): 443은 wget, 5432는 psql, 그 밖의 포트는 nc 접속
- OT·우주 컨테이너(python:3.11-slim): ot_sim.py probe(HTTP, CCSDS, Modbus, ACU, 우주 링크 UDP)
- COSMOS 컨테이너(jn-gsw): 루비로 UDP 한 개
차단 흐름의 판정 근거: 실패(종료 코드 ≠ 0)와 함께, 방화벽 차단 로그(*-drops.csv)에 같은 출발·도착·포트가 남는지 확인한다.
NOS3 흐름(scope: nos3)은 명령을 보내지 않고, 실제 NOS3 트래픽이 pcap에 찍혔는지로 판정한다.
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
# ot_sim.py probe 종류별로, 성공하면 출력에 있어야 할 문자열
PROBE_EXPECT = {"http": "placeholder", "ccsds": "ack", "modbus": "registers", "acu": "ACU", "tcp": "tcp-ok",
                "udptc": "TM", "udpping": "PONG"}
SCENARIO = Path(os.environ.get("LIVE_RUNTIME", ROOT / "runtime")) / "scenario.json"   # 리허설은 전용 폴더
NOS3 = ROOT / "nos3" / "nos3.sh"
# NOS3 흐름: 어느 pcap에서 보면 그 구간을 지난 것인지
NOS3_OBSERVE = {"C1": "jn_fw_ctl.pcap", "C2": "jn_fw_ctl.pcap", "S3": "jn_sat_rf.pcap", "S4": "jn_gs_rf.pcap"}

PCAP_HEADER = 24     # pcap 파일 머리
RECORD_HEADER = 16   # 기록 머리: 초·마이크로초·저장 길이·원래 길이(각 4 B, 리틀 엔디언)


def space_visible() -> tuple[bool, str]:
    """우주 링크 흐름(scope: space-pass)은 위성이 보일 때만 판정한다. 시나리오와 같은 궤도 식으로 지금 앙각을 본다."""
    if str(SERVICES) not in sys.path:
        sys.path.insert(0, str(SERVICES))
    import ot_sim
    if not SCENARIO.exists():
        return False, "시나리오 파일 없음"
    sc = json.loads(SCENARIO.read_text())
    el = ot_sim.elevation_now(sc)
    mask = ot_sim.horizon_mask(sc)
    return el >= mask + 1, f"앙각 {el:.1f}° (차폐 {mask}°)"


def pcap_mark(run_dir: Path, pcap: str) -> int:
    """지금 pcap 크기(바이트). 이 뒤에 붙는 기록만 세려고 쓴다(pcap 시각은 시뮬레이션 시각이라 벽시계와 비교할 수 없다)."""
    path = run_dir / pcap
    return path.stat().st_size if path.exists() else 0


def _records_after(path: Path, mark: int) -> bytes:
    """mark(바이트 위치) 뒤 첫 기록 경계부터 파일 끝까지.

    pcap 기록기는 기록마다 비운다(alwaysFlush). 그래서 mark(그때 파일 크기)는 보통 기록 경계다: 거기 기록 머리가 그럴듯하면
    바로 간다. 아니면 처음부터 기록 머리만 건너뛰며 mark 뒤 첫 경계를 찾는다(어느 쪽이든 pcap 전체를 읽지 않는다)."""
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
            fh.seek(pos + 8)                                          # 저장 길이 칸
            pos += RECORD_HEADER + struct.unpack("<I", fh.read(4))[0]
        fh.seek(pos)
        return fh.read()


def _udp_matches(frame: bytes, src: bytes, dst: bytes, dport: int) -> bool:
    """이더넷 프레임이 src → dst:dport IPv4 UDP인지. 둘째 조각부터는 UDP 헤더가 없으므로 첫 조각만 맞다고 본다."""
    if len(frame) < 42 or frame[12:14] != b"\x08\x00" or frame[23] != 17:   # 이더넷 14 + IPv4 20 + UDP 8 B, IPv4, UDP
        return False
    if struct.unpack("!H", frame[20:22])[0] & 0x1FFF:                       # 조각 위치 ≠ 0
        return False
    udp = 14 + (frame[14] & 0x0F) * 4                                        # 이더넷 머리 + IPv4 머리 길이
    return frame[26:30] == src and frame[30:34] == dst and struct.unpack("!H", frame[udp + 2:udp + 4])[0] == dport


def observed(run_dir: Path, pcap: str, src_ip: str, dst_ip: str, dport: int, mark: int = 0) -> int:
    """pcap에서 mark(바이트 위치, pcap_mark) 뒤에 기록된 src → dst:dport UDP 프레임 수. IP 조각은 첫 조각만 센다."""
    path = run_dir / pcap
    if not path.exists() or path.stat().st_size <= mark:
        return 0                                   # mark 뒤에 붙은 기록이 없다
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
    """(명령, 성공 시 출력에 있어야 할 문자열). mode는 docker 또는 netns(리허설: 호스트 도구 사용)."""
    port, src = f["port"], f["src"]
    if src == "jn-gsw" and mode == "docker":   # COSMOS 이미지: 파이썬이 없어 루비로 UDP를 보내고 답을 3초 기다린다
        return (f"ruby -rsocket -e 's=UDPSocket.new; s.send(\"PROBE {f['id']}\",0,\"{ip}\",{port}); "
                f"exit(IO.select([s],nil,nil,3) ? 0 : 1)'", "")
    if src in OT_NODES or mode == "netns":
        sim = "/sim/ot_sim.py" if mode == "docker" else str(SERVICES / "ot_sim.py")
        kind = PROBE_KIND.get(port, "tcp")
        env = "" if mode == "docker" else f"SCENARIO={SCENARIO} "   # 컨테이너는 /run/dtwin/scenario.json을 본다
        return f"{env}python3 {sim} probe {kind} {ip} {port} {f['id']}", PROBE_EXPECT[kind]
    if f.get("proto") == "udp":   # busybox nc로 UDP를 보내고 2초 동안 답을 읽는다. 무엇이든 답이 와야 닿은 것으로 본다
        return (f"r=$(printf 'PROBE {f['id']}' | nc -u -w 2 {ip} {port}); [ -n \"$r\" ] && echo \"udp-reply $r\"",
                "udp-reply")
    if port == 5432:
        return f"PGCONNECT_TIMEOUT=6 psql -h {ip} -U postgres -tAc \"select 'flow-{f['id']}'\"", f"flow-{f['id']}"
    if port == 443:
        return f"wget -q -T 6 -O - 'http://{ip}:443/{f['id']}'", "placeholder"
    return f"nc -w 6 {ip} {port} </dev/null && echo tcp-ok", "tcp-ok"


def run_in_node(mode: str, pids: dict, node: str, cmd: str, timeout: float = 25) -> tuple[int, str]:
    """노드 안에서 셸 명령 하나: (종료 코드, 출력). docker는 docker exec, netns는 nsenter."""
    argv = (["docker", "exec", node, "sh", "-c", cmd] if mode == "docker"
            else ["nsenter", "-t", str(pids[node]), "-n", "bash", "-c", cmd])
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, "(timeout)"


def read_drops(run_dir: Path) -> list[dict]:
    """방화벽 차단 기록(*-drops.csv) 전부."""
    out = []
    for f in run_dir.glob("*-drops.csv"):
        with f.open(encoding="utf-8") as fh:
            out += list(csv.DictReader(fh))
    return out


PROTO_NUM = {"tcp": "6", "udp": "17", "icmp": "1"}   # 차단 기록의 proto 칸은 IP 프로토콜 번호다


def same_flow(d: dict, ip: dict, f: dict) -> bool:
    """차단 기록 한 줄이 흐름 f(출발·도착·프로토콜·포트)의 것인지. 프로토콜을 모르는 흐름은 프로토콜을 보지 않는다."""
    proto = PROTO_NUM.get(str(f.get("proto", "")).lower())
    return (d["src"] == ip[f["src"]] and d["dst"] == ip[f["dst"]] and int(d["dport"]) == int(f["port"])
            and (proto is None or str(d.get("proto", proto)) == proto))


def in_drops(log: list[dict], ip: dict, f: dict) -> bool:
    """흐름 f가 방화벽 차단 기록에 있는지."""
    return any(same_flow(d, ip, f) for d in log)


def logged_cell(r: dict) -> str:
    """판정표의 차단 기록 칸: 허용 흐름은 해당 없음."""
    if r.get("firewall_logged"):
        return "예"
    if r["expect"] == "allow":
        return "–"
    return "아니오"


def loop_allowed(mode: str, pids: dict, flows: list[dict], ip: dict, minutes: float, interval: float) -> int:
    """허용 흐름만 minutes 동안 되풀이한다(연속 트래픽). 판정하지 않는다."""
    end, n = time.monotonic() + minutes * 60, 0
    while time.monotonic() < end:
        for f in (x for x in flows if x["expect"] == "allow"):
            run_in_node(mode, pids, f["src"], flow_cmd(mode, f, ip[f["dst"]])[0])
            time.sleep(interval)
        n += 1
        print(f"loop {n}", flush=True)
    return 0


def enable_nos3_tm() -> None:
    """COSMOS로 텔레메트리 송신 켜기(명령 2개) → 명령·텔레메트리 트래픽이 생긴다. 패킷이 찍히도록 잠깐 기다린다."""
    out = subprocess.run([str(NOS3), "enable-radio-tm"], capture_output=True, text=True, timeout=60)
    lines = out.stdout.strip().splitlines()
    said = lines[-1] if lines else out.stderr.strip()[-80:]   # stderr에는 env.sh 경고가 섞인다
    print(f"       NOS3: COSMOS로 텔레메트리 송신 켜기 → {said}", flush=True)
    time.sleep(6)


def report(run_dir: Path, mode: str, results: list[dict], ip: dict) -> int:
    """차단 흐름을 방화벽 차단 기록과 맞춰 보고, 요약을 출력하고 flows-once.json·.md에 쓴다. 모두 맞으면 0."""
    time.sleep(1)   # 마지막 흐름의 차단 기록이 파일에 쓰일 때까지
    log = read_drops(run_dir)
    for r in results:
        if r["expect"] == "deny":
            r["firewall_logged"] = in_drops(log, ip, r)
    denied = [r for r in results if r["expect"] == "deny"]
    logged = sum(1 for r in denied if r.get("firewall_logged"))
    passed = sum(r["status"] == "PASS" for r in results)
    skipped = sum(r["status"] == "SKIP" for r in results)
    judged = len(results) - skipped

    skipped_note = f" (건너뜀 {skipped}: 위성이 가시 범위 밖이거나 리허설에 NOS3가 없음)" if skipped else ""
    print(f"\n{passed}/{judged} PASS{skipped_note} · 차단 흐름 {len(denied)}개 중 방화벽 차단 기록으로 확인 {logged}개")

    summary = {"checked_utc": datetime.now(timezone.utc).isoformat(), "mode": mode, "passed": passed,
               "total": judged, "skipped": skipped, "deny_logged": logged, "results": results}
    (run_dir / "flows-once.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")

    md_skipped = f" · 건너뜀 {skipped}" if skipped else ""
    lines = [f"# OT 구조 흐름 판정 ({mode})", "",
             f"{passed}/{judged} PASS{md_skipped} · 차단 흐름 차단 기록 확인 {logged}/{len(denied)}", "",
             "| 흐름 | 기대 | 출발 → 도착 | 판정 | 시간 | 차단 기록 |", "| --- | --- | --- | --- | --- | --- |"]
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

    nos3_marks = None   # NOS3 흐름을 처음 볼 때 적어 둔 pcap 크기
    for f in flows:
        if f.get("scope") == "nos3":
            visible, why = space_visible()
            if a.mode != "docker" or not visible:
                reason = "리허설에는 NOS3가 없다" if a.mode != "docker" else f"위성이 가시 범위 밖({why})"
                record(f, "SKIP", 0, reason, f" {reason}")
                continue
            if nos3_marks is None:   # 처음 한 번: 지금 pcap 크기를 적고 무선 텔레메트리를 켠다
                nos3_marks = {p: pcap_mark(a.run_dir, p) for p in set(NOS3_OBSERVE.values())}
                enable_nos3_tm()
            t0 = time.monotonic()
            pcap = NOS3_OBSERVE[f["id"]]
            n = observed(a.run_dir, pcap, ip[f["src"]], ip[f["dst"]], f["port"], nos3_marks[pcap])
            dropped = in_drops(read_drops(a.run_dir), ip, f)
            text = f"{pcap}에서 {n}개 관측" + (" · 차단 기록 있음" if dropped else "")
            record(f, "PASS" if n > 0 and not dropped else "FAIL", time.monotonic() - t0, text, f" {text}")
            continue
        if f.get("scope") == "space-pass":
            visible, why = space_visible()
            if not visible:
                record(f, "SKIP", 0, f"위성이 가시 범위 밖이라 판정하지 않음: {why}", f" 위성이 가시 범위 밖({why})")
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

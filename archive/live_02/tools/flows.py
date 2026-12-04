#!/usr/bin/env python3
"""02 구조 업무 흐름(F0–F7)을 실제 컨테이너 트래픽으로 보내고 판정한다.

    flows.py --run-dir R --mode docker once        흐름마다 한 번 보내고 PASS/FAIL, WAN pcap 대조
    flows.py --run-dir R --mode docker loop --minutes 15 --interval 3   Qtenv에서 보기 위한 연속 트래픽
    flows.py ... --mode netns --pid node=PID ...   (sudo 없는 리허설)

흐름 목록과 주소는 sot/current_02(policy.yaml)와 생성된 bindings.json에서 읽는다.
서비스는 임시다. 443은 TLS 없는 HTTP 자리표시 서버이고, 5432는 실제 PostgreSQL이다(리허설에서는 TCP 접속만 본다).
웹 콘솔(console/server.py --live live_02)도 이 파일을 읽어 flow_cmd()를 쓴다.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
SOT = REPO / "sot" / "current_02"
BINDINGS = ROOT / "simulations" / "generated" / "bindings.json"
POSTGRES_PORT = 5432
HTTP_PORT = 443  # 임시 서버는 443에서 TLS 없는 HTTP를 받는다

ETH_HEADER_BYTES = 14
ETHERTYPE_IPV4 = 0x0800
IPPROTO_TCP = 6
TCP_SYN = 0x02
TCP_ACK = 0x10
MIN_TCP_FRAME_BYTES = ETH_HEADER_BYTES + 20 + 20  # 이더넷 + 최소 IPv4 + 최소 TCP 헤더
PCAP_GLOBAL_HEADER_BYTES = 24
PCAP_RECORD_HEADER_BYTES = 16


class Exec:
    def __init__(self, mode: str, pids: dict[str, int]):
        self.mode, self.pids = mode, pids

    def run(self, node: str, cmd: str, timeout: float = 25) -> tuple[int, str]:
        if self.mode == "docker":
            argv = ["docker", "exec", node, "sh", "-c", cmd]
        else:
            # 리허설의 DB 흐름은 bash의 /dev/tcp로 접속만 본다
            argv = ["nsenter", "-t", str(self.pids[node]), "-n", "bash", "-c", cmd]
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
            return p.returncode, (p.stdout + p.stderr).strip()
        except subprocess.TimeoutExpired:
            return 124, "(timeout)"


def flow_cmd(mode: str, flow: dict, ip: str) -> tuple[str, str]:
    """(명령, 성공 시 출력에 있어야 할 문자열)"""
    if flow["port"] != POSTGRES_PORT:
        return f"wget -q -T 10 -O - 'http://{ip}:{HTTP_PORT}/{flow['id']}'", "placeholder"
    if mode == "docker":
        marker = f"flow-{flow['id']}"
        return f"PGCONNECT_TIMEOUT=10 psql -h {ip} -U postgres -tAc \"select '{marker}'\"", marker
    return f"timeout 10 bash -c '</dev/tcp/{ip}/{POSTGRES_PORT}' && echo tcp-ok", "tcp-ok"


def pcap_frames(path: Path):
    """pcap 파일의 프레임을 차례로 돌려준다(파일이 없거나 헤더가 짧으면 없음)."""
    if not path.exists():
        return
    data = path.read_bytes()
    if len(data) < PCAP_GLOBAL_HEADER_BYTES:
        return
    endian = "<" if struct.unpack("<I", data[:4])[0] in (0xA1B2C3D4, 0xA1B23C4D) else ">"
    offset = PCAP_GLOBAL_HEADER_BYTES
    while offset + PCAP_RECORD_HEADER_BYTES <= len(data):
        _, _, captured_len, _ = struct.unpack(endian + "IIII", data[offset:offset + PCAP_RECORD_HEADER_BYTES])
        offset += PCAP_RECORD_HEADER_BYTES
        yield data[offset:offset + captured_len]
        offset += captured_len


def wan_pcap_pairs(path: Path) -> dict[tuple[str, str, int], int]:
    """WAN core pcap에서 (출발 IP, 도착 IP, 도착 포트)별 TCP SYN 수. 사이트 간 흐름이 INET WAN을 지났는지 본다."""
    syn_counts: dict[tuple[str, str, int], int] = {}
    for frame in pcap_frames(path):
        if len(frame) < MIN_TCP_FRAME_BYTES or struct.unpack("!H", frame[12:14])[0] != ETHERTYPE_IPV4:
            continue
        ip = frame[ETH_HEADER_BYTES:]
        if ip[9] != IPPROTO_TCP:
            continue
        ihl = (ip[0] & 0x0F) * 4
        tcp = ip[ihl:]
        flags = tcp[13]
        if flags & TCP_SYN and not flags & TCP_ACK:  # SYN만(연결 시작)
            key = (str(ipaddress.IPv4Address(ip[12:16])), str(ipaddress.IPv4Address(ip[16:20])),
                   struct.unpack("!H", tcp[2:4])[0])
            syn_counts[key] = syn_counts.get(key, 0) + 1
    return syn_counts


def send_loop(ex: Exec, mode: str, flows: list[dict], ip: dict[str, str], minutes: float, interval: float) -> int:
    """Qtenv에서 보기 위해 흐름을 정해진 시간 동안 반복해서 보낸다. 판정은 하지 않는다."""
    end = time.monotonic() + minutes * 60
    rounds = 0
    while time.monotonic() < end:
        for f in flows:
            cmd, _ = flow_cmd(mode, f, ip[f["dst"]])
            ex.run(f["src"], cmd)
            time.sleep(interval)
            if time.monotonic() >= end:
                break
        rounds += 1
        print(f"loop {rounds}: 흐름 {len(flows)}개 보냄", flush=True)
    return 0


def check_once(ex: Exec, mode: str, run_dir: Path, flows: list[dict], ip: dict[str, str],
               site: dict[str, str | None]) -> int:
    """흐름마다 한 번 보내 판정하고, 사이트 간 흐름은 WAN core pcap에서 SYN을 확인한다."""
    results = []
    for f in flows:
        cmd, want = flow_cmd(mode, f, ip[f["dst"]])
        t0 = time.monotonic()
        rc, out = ex.run(f["src"], cmd)
        dt = time.monotonic() - t0
        status = "PASS" if rc == 0 and want in out else "FAIL"
        cross = site[f["src"]] != site[f["dst"]]
        results.append({"id": f["id"], "src": f["src"], "dst": f["dst"], "port": f["port"], "cross_site": cross,
                        "status": status, "seconds": round(dt, 3), "output": out[-200:]})
        scope = "(사이트 간)" if cross else "(사이트 안)"
        print(f"[{status}] {f['id']:<4} {f['src']} → {f['dst']}:{f['port']} {scope} {dt:.2f}s  {out[:60]!r}",
              flush=True)
    time.sleep(1)  # 마지막 프레임이 pcap에 기록될 시간

    pairs = wan_pcap_pairs(run_dir / "wan_core.pcap")
    cross_results = [r for r in results if r["cross_site"]]
    for r in cross_results:
        r["wan_syn_seen"] = pairs.get((ip[r["src"]], ip[r["dst"]], r["port"]), 0)
    seen_ok = all(r["wan_syn_seen"] > 0 for r in cross_results)
    print(f"\nWAN core pcap: 사이트 간 흐름 {len(cross_results)}개 중 SYN이 관측된 흐름 "
          f"{sum(1 for r in cross_results if r['wan_syn_seen'] > 0)}개")

    passed = sum(1 for r in results if r["status"] == "PASS")
    summary = {"checked_utc": datetime.now(timezone.utc).isoformat(), "mode": mode,
               "passed": passed, "total": len(results), "wan_all_cross_site_seen": seen_ok, "results": results}
    (run_dir / "flows-once.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    wan_note = "모두" if seen_ok else "일부 누락"
    lines = [f"# 02 구조 업무 흐름 판정 ({mode})", "",
             f"{passed}/{len(results)} PASS · 사이트 간 흐름 WAN 관측 {wan_note}", "",
             "| 흐름 | 출발 → 도착 | 사이트 간 | 판정 | 시간 | WAN SYN |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in results:
        cross_label = "예" if r["cross_site"] else "아니오"
        lines.append(f"| {r['id']} | {r['src']} → {r['dst']}:{r['port']} | {cross_label} | "
                     f"{r['status']} | {r['seconds']} s | {r.get('wan_syn_seen', '–')} |")
    (run_dir / "flows-once.md").write_text("\n".join(lines) + "\n")
    print(f"{passed}/{len(results)} PASS → {run_dir}/flows-once.md")
    return 0 if passed == len(results) and seen_ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["once", "loop"])
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--mode", choices=["docker", "netns"], default="docker")
    ap.add_argument("--pid", action="append", default=[])
    ap.add_argument("--minutes", type=float, default=15)
    ap.add_argument("--interval", type=float, default=3)
    args = ap.parse_args()

    flows = [f for f in yaml.safe_load((SOT / "policy.yaml").read_text())["flows"] if f["expect"] == "allow"]
    topo = yaml.safe_load((SOT / "topology.yaml").read_text())
    site = {n["id"]: n.get("zone") for n in topo["nodes"]}
    ip = {e["node"]: e["ip"] for e in json.loads(BINDINGS.read_text())["endpoints"]}
    ex = Exec(args.mode, {k: int(v) for k, v in (p.split("=") for p in args.pid)})

    if args.action == "loop":
        return send_loop(ex, args.mode, flows, ip, args.minutes, args.interval)
    return check_once(ex, args.mode, args.run_dir, flows, ip, site)


if __name__ == "__main__":
    sys.exit(main())

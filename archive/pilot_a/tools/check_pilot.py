#!/usr/bin/env python3
"""파일럿 A 판정(02 설계 §11 A).

    check_pilot.py --bindings B --run-dir R --test basic|stop|linkbreak --mode docker
    check_pilot.py ... --mode netns --pid pa-client=1234 --pid pa-server=1235   (sudo 없는 리허설)

basic      컨테이너 NIC·경로, 호스트 쪽 주소 없음, ARP, 게이트웨이·상대 ping, HTTP 왕복, 처리량, INET pcap, 실시간 지연
stop       시뮬레이션을 멈춘 뒤 새 요청이 실패하는지(우회 없음)
linkbreak  LinkBreak 설정으로 시작한 실행에서, 링크를 끊기 전 요청은 성공하고 끊은 뒤 새 요청은 실패하는지

기대값은 SoT에서 계산한다. 예: 최소 왕복 지연 ≥ 경로 길이 합 × 2 / 2e8 m/s.
결과는 run-dir에 check-<test>.json과 check-<test>.md로 남긴다. 실패는 숨기지 않고, 측정하지 못한 항목은 '미측정'으로 적는다.
"""
from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import signal
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SOT = REPO / "sot" / "pilot_a"
SIGNAL_SPEED_M_PER_S = 2e8  # INET EthernetLink: delay = length / 2e8
CHANNEL_BPS = {"Eth10M": 1e7, "Eth100M": 1e8, "Eth1G": 1e9, "Eth10G": 1e10}
BLOB_BYTES = 20 * 1048576   # 서버의 /blob 크기(run.sh up과 리허설 모두 20 MiB)
ETH_HEADER_BYTES = 14
ETH_FCS_BYTES = 4
ETHERTYPE_IPV4 = 0x0800
ETHERTYPE_ARP = 0x0806
IPPROTO_ICMP = 1
IPPROTO_TCP = 6
PCAP_GLOBAL_HEADER_BYTES = 24
PCAP_RECORD_HEADER_BYTES = 16
EVIDENCE_TAIL_CHARS = 1500  # 판정 파일에는 명령 출력의 끝부분만 남긴다


class Exec:
    """노드(docker 모드는 컨테이너, netns 모드는 리허설 네임스페이스) 안에서 셸 명령을 실행한다."""

    def __init__(self, mode: str, pids: dict[str, int]):
        self.mode, self.pids = mode, pids

    def run(self, node: str, cmd: str, timeout: float = 30) -> tuple[int, str, float]:
        """(종료 코드, 출력, 걸린 초). 시간 초과는 종료 코드 124다."""
        if self.mode == "docker":
            argv = ["docker", "exec", node, "sh", "-c", cmd]
        else:
            argv = ["nsenter", "-t", str(self.pids[node]), "-n", "sh", "-c", cmd]
        t0 = time.monotonic()
        try:
            p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
            return p.returncode, p.stdout + p.stderr, time.monotonic() - t0
        except subprocess.TimeoutExpired as e:
            # text=True여도 시간 초과 때 받은 일부 출력은 bytes로 올 수 있다
            partial = e.stdout or ""
            if isinstance(partial, bytes):
                partial = partial.decode()
            return 124, partial + "\n(timeout)", time.monotonic() - t0


def parse_pids(items: list[str] | None) -> dict[str, int]:
    """netns 모드의 --pid 노드=PID 목록을 사전으로 바꾼다."""
    pairs = dict(item.split("=") for item in items or [])
    return {node: int(pid) for node, pid in pairs.items()}


def load_yaml(path: Path):
    import yaml
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def sot_path_links(sot_dir: Path, a: str, b: str) -> list[dict]:
    """SoT 토폴로지에서 a → b 최단 경로가 지나는 링크마다 {length_m, bps}."""
    import networkx as nx
    topo = load_yaml(sot_dir / "topology.yaml")
    g = nx.Graph()
    for link in topo["links"]:
        g.add_edge(link["a"].split(".")[0], link["b"].split(".")[0],
                   length_m=link["length_m"], bps=CHANNEL_BPS[link["channel"]])
    path = nx.shortest_path(g, a, b)
    return [g[u][v] for u, v in zip(path, path[1:])]


def parse_ping(out: str) -> dict:
    counts = re.search(r"(\d+) packets transmitted, (\d+) (?:packets )?received", out)
    rtt = re.search(r"(?:rtt|round-trip) min/avg/max(?:/mdev)? = ([\d.]+)/([\d.]+)/([\d.]+)", out)
    result = {}
    if counts:
        result["sent"], result["received"] = int(counts.group(1)), int(counts.group(2))
    if rtt:
        result["rtt_min_ms"], result["rtt_avg_ms"], result["rtt_max_ms"] = map(float, rtt.groups())
    return result


def read_pcap(path: Path) -> list[bytes]:
    data = path.read_bytes()
    if len(data) < PCAP_GLOBAL_HEADER_BYTES:
        return []
    magic = struct.unpack("<I", data[:4])[0]
    endian = "<" if magic in (0xA1B2C3D4, 0xA1B23C4D) else ">"
    frames = []
    offset = PCAP_GLOBAL_HEADER_BYTES
    while offset + PCAP_RECORD_HEADER_BYTES <= len(data):
        _, _, captured_len, _ = struct.unpack(endian + "IIII", data[offset:offset + PCAP_RECORD_HEADER_BYTES])
        offset += PCAP_RECORD_HEADER_BYTES
        frames.append(data[offset:offset + captured_len])
        offset += captured_len
    return frames


def pcap_summary(path: Path, client_ip: str, server_ip: str) -> dict:
    endpoints = {ipaddress.IPv4Address(client_ip).packed, ipaddress.IPv4Address(server_ip).packed}
    frames = read_pcap(path)
    summary = {"frames": len(frames), "arp": 0, "tcp_80": 0, "icmp": 0, "max_frame_bytes": 0, "between_endpoints": 0}
    for frame in frames:
        summary["max_frame_bytes"] = max(summary["max_frame_bytes"], len(frame))
        if len(frame) < ETH_HEADER_BYTES:
            continue
        ethertype = struct.unpack("!H", frame[12:14])[0]
        if ethertype == ETHERTYPE_ARP:
            summary["arp"] += 1
        elif ethertype == ETHERTYPE_IPV4 and len(frame) >= ETH_HEADER_BYTES + 20:
            ip = frame[ETH_HEADER_BYTES:]
            proto, src, dst = ip[9], ip[12:16], ip[16:20]
            if {src, dst} == endpoints:
                summary["between_endpoints"] += 1
                ihl = (ip[0] & 0x0F) * 4
                if proto == IPPROTO_TCP and len(ip) >= ihl + 4:
                    sport, dport = struct.unpack("!HH", ip[ihl:ihl + 4])
                    if 80 in (sport, dport):
                        summary["tcp_80"] += 1
                elif proto == IPPROTO_ICMP:
                    summary["icmp"] += 1
    return summary


def sim_status(log: Path) -> dict:
    """Cmdenv 상태 줄에서 시뮬레이션 시각과 경과 벽시계 시각의 차이(지연)를 읽는다."""
    if not log.exists():
        return {"status": "미측정", "why": "sim.log 없음"}
    text = log.read_text(errors="replace")
    points = [(float(m.group(1)), float(m.group(2)))
              for m in re.finditer(r"t=([\d.]+)\s+Elapsed: ([\d.]+)s", text)]
    rates = [float(x) for x in re.findall(r"simsec/sec=([\d.eE+-]+)", text)]
    if not points:
        return {"status": "미측정", "why": "상태 줄 없음(cmdenv-status-frequency 확인)"}
    lags = [elapsed - simtime for simtime, elapsed in points]
    return {"samples": len(points), "last_simtime_s": points[-1][0], "last_elapsed_s": points[-1][1],
            "lag_s_first": round(lags[0], 3), "lag_s_last": round(lags[-1], 3),
            "lag_growth_s": round(lags[-1] - lags[0], 3), "simsec_per_sec": rates[-5:]}


def matching_pids(pattern: str) -> list[str]:
    return subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True).stdout.split()


class Checker:
    def __init__(self, args):
        bindings = json.loads(Path(args.bindings).read_text())
        self.run_dir = Path(args.run_dir)
        self.mode = args.mode
        self.ex = Exec(args.mode, parse_pids(args.pid))
        endpoints = {e["node"]: e for e in bindings["endpoints"]}
        flow = load_yaml(SOT / "policy.yaml")["flows"][0]
        self.client, self.server = endpoints[flow["src"]], endpoints[flow["dst"]]
        self.results: list[dict] = []
        links = sot_path_links(SOT, flow["src"], flow["dst"])
        self.min_rtt_ms = 2 * sum(link["length_m"] for link in links) / SIGNAL_SPEED_M_PER_S * 1e3
        self.bottleneck = min(link["bps"] for link in links)

    def rec(self, tid: str, name: str, ok: bool | None, expect: str, observed, evidence: str = "") -> None:
        """판정 하나를 기록한다. ok가 None이면 측정하지 못한 항목이다."""
        if ok is None:
            status = "미측정"
        elif ok:
            status = "PASS"
        else:
            status = "FAIL"
        self.results.append({"id": tid, "name": name, "status": status, "expect": expect,
                             "observed": observed, "evidence": evidence[-EVIDENCE_TAIL_CHARS:]})
        print(f"[{status:>4}] {tid} {name}: {observed}")

    # ------------------------------------------------------------ basic

    def basic(self) -> None:
        c, s = self.client, self.server
        for ep in (c, s):
            _, out, _ = self.ex.run(ep["node"], "ip -o link")
            names = sorted({m.group(1).split("@")[0] for m in re.finditer(r"^\d+: ([^:]+):", out, re.M)})
            mac_ok = ep["mac"] in out.lower()
            mtu_ok = re.search(rf"{ep['ifname']}.*mtu {ep['mtu']}\b", out) is not None
            self.rec(f"T1-{ep['node']}", "컨테이너 NIC는 lo와 lab0뿐, MAC·MTU 일치",
                     names == ["lab0", "lo"] and mac_ok and mtu_ok,
                     f"lo, {ep['ifname']} / {ep['mac']} / mtu {ep['mtu']}",
                     {"names": names, "mac": mac_ok, "mtu": mtu_ok}, out)
            _, out, _ = self.ex.run(ep["node"], "ip -4 route")
            routes = [line.strip() for line in out.splitlines() if line.strip()]
            default_ok = any(r.startswith(f"default via {ep['gateway']} dev {ep['ifname']}") for r in routes)
            other = [r for r in routes if not r.startswith("default") and "scope link" not in r
                     and not any(r.startswith(sot_route["prefix"]) for sot_route in ep["routes"])]
            self.rec(f"T2-{ep['node']}", "경로는 SoT 게이트웨이뿐", default_ok and not other,
                     f"default via {ep['gateway']}", routes, out)
        # 호스트 쪽 인터페이스에 주소가 없어야 한다
        bad = {}
        for ep in (c, s):
            for key in ("tap", "veth_host"):
                dev = ep[key]
                out = subprocess.run(["ip", "-o", "addr", "show", "dev", dev], capture_output=True, text=True)
                if out.returncode != 0:
                    bad[dev] = "인터페이스 없음"
                elif "inet" in out.stdout:
                    bad[dev] = out.stdout.strip()
        self.rec("T3", "호스트 TAP·veth에 IP 없음(우회 경로 없음)", not bad, "주소 0개", bad or "없음")
        # 게이트웨이 ping과 ARP
        _, out, _ = self.ex.run(c["node"], f"ping -c 3 -W 2 {c['gateway']}")
        p = parse_ping(out)
        self.rec("T4", "게이트웨이(INET 라우터) ping", p.get("received", 0) == 3, "3/3 응답", p, out)
        _, out, _ = self.ex.run(c["node"], "ip neigh")
        m = re.search(rf"{re.escape(c['gateway'])} .*lladdr ([0-9a-f:]+)", out.lower())
        gw_mac = m.group(1) if m else None
        self.rec("T5", "ARP: 게이트웨이 MAC 학습(INET 라우터 MAC, 상대 컨테이너 MAC 아님)",
                 bool(gw_mac) and gw_mac != s["mac"], "lladdr 있음, ≠ 서버 MAC", gw_mac, out)
        # 상대 ping: 최소 왕복 지연이 SoT 경로 길이에서 나온 값 이상이어야 INET을 지난 것이다
        _, out, _ = self.ex.run(c["node"], f"ping -c 10 -i 0.2 -W 2 {s['ip']}", timeout=40)
        p = parse_ping(out)
        ok = p.get("received", 0) >= 9 and p.get("rtt_min_ms", 0) >= self.min_rtt_ms
        self.rec("T6", "상대 컨테이너 ping, 최소 RTT ≥ 전파 지연(경로 길이×2/2e8)", ok,
                 f"≥9/10 응답, rtt_min ≥ {self.min_rtt_ms:.3f} ms", p, out)
        # HTTP 왕복
        rc, out, _ = self.ex.run(c["node"], f"wget -q -T 5 -O - http://{s['ip']}/index.html")
        self.rec("T7", "HTTP 왕복(실제 TCP)", rc == 0 and "pilot-a-ok" in out, "본문 pilot-a-ok", out.strip()[:80], out)
        # 처리량: 병목 링크보다 빠르면 우회다
        rc, out, dt = self.ex.run(c["node"], f"wget -q -T 30 -O /dev/null http://{s['ip']}/blob", timeout=120)
        mbps = (BLOB_BYTES * 8 / dt / 1e6) if rc == 0 else None
        limit = self.bottleneck / 1e6
        self.rec("T8", f"20 MiB 처리량 < 병목 {limit:g} Mb/s(초과하면 우회)",
                 rc == 0 and mbps is not None and mbps < limit,
                 f"0 < 처리량 < {limit:g} Mb/s",
                 {"seconds": round(dt, 2), "mbit_s": round(mbps, 1) if mbps else None}, out)
        # INET 안에서 기록한 pcap
        pcap = self.run_dir / "pa_r1.pcap"
        if pcap.exists():
            ps = pcap_summary(pcap, c["ip"], s["ip"])
            # 최대 프레임 = MTU 1500 + 이더넷 헤더 14 + FCS 4. INET PcapRecorder는 FCS를 포함해 기록한다
            # (2026-11-10 리허설에서 1518 B 관측). FCS 없이 기록되는 경우를 위해 1514도 받아들인다.
            without_fcs = c["mtu"] + ETH_HEADER_BYTES
            with_fcs = without_fcs + ETH_FCS_BYTES
            ok = (ps["tcp_80"] > 0 and ps["icmp"] > 0 and ps["arp"] > 0
                  and ps["max_frame_bytes"] in (without_fcs, with_fcs))
            self.rec("T9", f"INET 라우터 pcap에 실제 TCP·ICMP·ARP, 최대 프레임 {with_fcs} B(MTU+헤더+FCS)", ok,
                     f"tcp_80>0, icmp>0, arp>0, max ∈ {{{without_fcs}, {with_fcs}}}", ps)
        else:
            self.rec("T9", "INET 라우터 pcap", None, "pa_r1.pcap", "pcap 없음")
        st = sim_status(self.run_dir / "sim.log")
        # sim_status가 "status"를 돌려주면 상태 줄을 읽지 못한 것(미측정)이다
        lag_ok = None if "status" in st else abs(st["lag_growth_s"]) < 1.0
        self.rec("T10", "실시간 지연: 상태 줄의 (경과 − 시뮬레이션 시각) 증가 < 1 s", lag_ok,
                 "증가 < 1 s", st)

    # ------------------------------------------------------------ stop

    def stop(self) -> None:
        c, s = self.client, self.server
        rc, out, _ = self.ex.run(c["node"], f"wget -q -T 5 -O - http://{s['ip']}/index.html")
        self.rec("S0", "정지 전 HTTP 성공(전제)", rc == 0 and "pilot-a-ok" in out, "성공", rc, out)
        # 이 실행(run-dir)의 opp_run만 멈춘다
        pattern = f"opp_run.*--result-dir={self.run_dir}"
        pids = matching_pids(pattern)
        for pid in pids:
            os.kill(int(pid), signal.SIGTERM)
        time.sleep(2)
        alive = matching_pids(pattern)
        self.rec("S1", "시뮬레이션 정지", bool(pids) and not alive, "프로세스 종료", {"killed": pids, "alive": alive})
        _, ping_out, _ = self.ex.run(c["node"], f"ping -c 3 -W 1 {s['ip']}")
        p = parse_ping(ping_out)
        http_rc, http_out, _ = self.ex.run(c["node"], f"wget -q -T 4 -O - http://{s['ip']}/index.html?after-stop")
        self.rec("S2", "정지 뒤 ping 0 응답, 새 HTTP 요청 실패(우회 없음)", p.get("received", 1) == 0 and http_rc != 0,
                 "ping 0/3, HTTP 실패", {"ping": p, "http_rc": http_rc}, ping_out + http_out)

    # ------------------------------------------------------------ linkbreak

    def linkbreak(self) -> None:
        c, s = self.client, self.server
        manifest = json.loads((self.run_dir / "manifest.json").read_text())
        if manifest.get("config") != "LinkBreak":
            self.rec("L0", "LinkBreak 설정 실행", False, "config = LinkBreak", manifest.get("config"))
            return
        start = datetime.fromisoformat(manifest["started_utc"])

        def wait_until(sim_s: float):
            # 실시간 스케줄러이므로 실행 시작 뒤 벽시계 경과 ≈ 시뮬레이션 시각
            while (datetime.now(timezone.utc) - start).total_seconds() < sim_s:
                time.sleep(0.5)

        # omnetpp.ini [Config LinkBreak]는 40 s에 A3 링크를 끊는다
        wait_until(30)
        rc, out, _ = self.ex.run(c["node"], f"wget -q -T 5 -O - http://{s['ip']}/index.html?t=30")
        self.rec("L1", "끊기 전(≈30 s) 새 HTTP 요청 성공", rc == 0 and "pilot-a-ok" in out, "성공", rc, out)
        wait_until(48)
        rc, out, _ = self.ex.run(c["node"], f"wget -q -T 5 -O - http://{s['ip']}/index.html?t=48")
        self.rec("L2", "끊은 뒤(≈48 s) 새 HTTP 요청 실패", rc != 0, "실패", rc, out)

    def save(self, test: str) -> int:
        report = {"test": test, "mode": self.mode, "checked_utc": datetime.now(timezone.utc).isoformat(),
                  "client": self.client["node"], "server": self.server["node"],
                  "expected_min_rtt_ms": round(self.min_rtt_ms, 4), "bottleneck_mbit_s": self.bottleneck / 1e6,
                  "results": self.results}
        (self.run_dir / f"check-{test}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        lines = [f"# 파일럿 A 판정: {test} ({self.mode})", "", f"- 실행: `{self.run_dir.name}`",
                 f"- 기대 최소 RTT {self.min_rtt_ms:.3f} ms, 병목 {self.bottleneck / 1e6:g} Mb/s (sot/pilot_a에서 계산)", "",
                 "| ID | 항목 | 판정 | 기대 | 관측 |", "| --- | --- | --- | --- | --- |"]
        for r in self.results:
            if isinstance(r["observed"], str):
                observed = r["observed"]
            else:
                observed = json.dumps(r["observed"], ensure_ascii=False)
            lines.append(f"| {r['id']} | {r['name']} | {r['status']} | {r['expect']} | {observed.replace('|', '/')} |")
        (self.run_dir / f"check-{test}.md").write_text("\n".join(lines) + "\n")
        fails = [r for r in self.results if r["status"] != "PASS"]
        print(f"\n{len(self.results) - len(fails)}/{len(self.results)} PASS → {self.run_dir}/check-{test}.md")
        return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bindings", required=True)
    ap.add_argument("--run-dir", required=True)
    ap.add_argument("--test", choices=["basic", "stop", "linkbreak"], default="basic")
    ap.add_argument("--mode", choices=["docker", "netns"], default="docker")
    ap.add_argument("--pid", action="append", help="netns 모드: 노드=PID")
    args = ap.parse_args()
    checker = Checker(args)
    getattr(checker, args.test)()
    return checker.save(args.test)


if __name__ == "__main__":
    sys.exit(main())

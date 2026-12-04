#!/usr/bin/env python3
"""실험 E6 시나리오 영향: NOS3 명령·텔레메트리 구간을 시나리오 전·중·후로 나눠 잰다.

    experiments/e6_impact.py [--run-dir R] [--out DIR] [--bindings bindings.json] [--gap S] [--settle S]

입력(실행 폴더): 관측점 pcap(jn_sup_sw·jn_fw_ctl·jn_gs_rf·jn_sat_rf), 방화벽 차단 기록(*-drops.csv),
시나리오 보고(scenario-*.json의 단계별 시작·끝 UTC), 시각 기준(scenario.json의 epoch, sim.log의 실행 시작 궤도 시각).
출력: DIR/e6_impact.json, .md(기본 DIR = <실행 폴더>/experiments).

구간(창): 시나리오 단계가 있으면 전(0 ~ 첫 단계 시작), 중(첫 단계 시작 ~ 마지막 단계 끝 + 정착 시간), 후(그 뒤).
없으면 실행 전체가 한 창이다. 창마다 잰다:
- 구간별 수와 속도: O7·C1·S3(지상국)·S3(위성)·S4(위성)·S4(지상국)·C2. 관측점과 구간은 live_ot/console.yaml의 nos3를 따른다.
  IP 단편을 재조립한 패킷을 센다. IP 단편을 하나라도 손실한 프레임은 수신 없음으로 센다(수신 측도 처리하지 못한다)
- 전달률: 우주 링크 상향(S3 위성 / S3 지상국), 하향(S4 지상국 / S4 위성, 교신 구간 밖 포함),
  교신 중 하향(지상국 수신 프레임 / (수신 프레임 + 마스터 채널 프레임 카운트로 센 손실 프레임)),
  지상 구간(지상국 수신 프레임에 실린 TM 패킷 가운데 COSMOS에 도달한 비율, MID·순서 번호로 대조한다).
  TM 프레임 대부분은 송신할 텔레메트리가 없는 유휴 프레임이므로 지상 구간을 프레임 수로 나누지 않는다
- 명령: 송신 수, 위성 도달 수, 지연(중앙값·p95·최대), 지터(지연의 표준편차). 명령 맞추기는 웹 콘솔과 같다(MID·기능 코드·순서)
- 텔레메트리: COSMOS 도착 패킷 수, 도착 간격(중앙값·p95, 프레임 하나에 실린 패킷 묶음 사이), 지터(간격의 표준편차),
  순서 번호로 센 손실 패킷(COSMOS 기준), 지상 구간 손실 패킷, 교신 중 손실 TM 프레임, 끊김(--gap초 넘는 공백).
  끊김마다 그 시간을 어디서 끊겼는지로 나눠 초를 더하고, 가장 긴 쪽으로 한 번 센다:
  지상 구간(지상국 수신, COSMOS 수신 없음) · 우주 링크(위성만 송신, 교신 구간 밖 포함) · 위성 송신 멈춤(위성도 송신 없음).
  수신·송신 중은 텔레메트리 패킷이 실린 프레임이 --gap초 이내 간격으로 이어진 동안이다(유휴 프레임은 제외)
- 같은 관측점에서 1초 이내에 다시 관측된 같은 IP 단편(방화벽 수신 시와 송신 시)은 한 번만 센다(웹 콘솔과 같다)
- 망: 방화벽별 차단 수
시각: pcap과 차단 기록은 시뮬레이션 시각, 시나리오 단계는 벽시계다.
시뮬레이션 시각 = 벽시계 − epoch − 실행 시작 궤도 시각. 실시간 스케줄러가 뒤처지지 않았다고 본다.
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
DEDUP_S = 1.0     # 같은 관측점에서 이 안에 다시 본 같은 IP 조각(방화벽이 받을 때와 보낼 때)은 한 번만 센다. 웹 콘솔과 같다
REASM_S = 1.0     # 한 IP 패킷의 조각은 이 안에 다 와야 다시 맞춘다
BURST_S = 0.01    # 이보다 가까운 TM 도착은 한 묶음(프레임 하나에 실린 패킷들)으로 보고 간격을 잰다
MATCH_S = 5.0     # 지상국이 받은 TM 패킷을 이 안에 COSMOS에서 같은 MID·순서 번호로 보면 지상 구간을 지난 것이다
WINDOW_NAMES = {"baseline": "시나리오 전", "during": "시나리오 중", "after": "시나리오 후", "run": "실행 전체"}
GAP_PLACES = {"source": "위성 송신 멈춤", "space_link": "우주 링크", "ground": "지상 구간"}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs", REPO / "tools" / "runs.py")
sys.path.insert(0, str(REPO / "console"))
import dissect  # noqa: E402  웹 콘솔과 같은 해석기(운용자 명령 줄)
import nos3_link  # noqa: E402  웹 콘솔과 같은 NOS3 프레임 해석·구간 집계
import space as console_space  # noqa: E402  실행 시작 궤도 시각(sim.log 앞부분)

nos3_link.COMMAND_LOG = 1_000_000   # 실행 전체의 명령을 다 맞춘다(콘솔은 최근 30개만 본다)


# ---------------------------------------------------------------- 시각과 창
def _is_latest(run_dir: Path) -> bool:
    latest = runs.RESULTS / "LATEST"
    return latest.exists() and latest.read_text(encoding="utf-8").strip() == str(run_dir.resolve())


def time_base(run_dir: Path) -> dict:
    """벽시계 → 시뮬레이션 시각에 쓸 epoch와 실행 시작 궤도 시각. 도는 중인 마지막 실행은 ▶▶ 때 고쳐 쓴 runtime 쪽 epoch를 쓴다."""
    own, live = run_dir / "scenario.json", RUNTIME / "scenario.json"
    src = own
    if live.exists() and (not own.exists() or (_is_latest(run_dir) and live.stat().st_mtime > own.stat().st_mtime)):
        src = live
    sc = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}
    epoch, run_start = sc.get("epoch"), console_space.run_start(run_dir) or 0.0
    # 시뮬레이션 시각 0의 벽시계. INET이 ▶▶ 때 clock0_unix로 쓴다. 실행 중 '다음 교신으로'로 epoch를 옮겨도 그대로다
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


# ---------------------------------------------------------------- pcap 읽기
def iter_records(path: Path):
    """pcap 기록마다 (시뮬레이션 시각, 이더넷 프레임)."""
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
    """pcap 기록을 IPv4 TCP·UDP 패킷으로 되돌린다(IP 조각까지 다시 맞춘다). TM 프레임은 조각 둘로 온다.
    같은 조각을 DEDUP_S 안에 다시 보면(방화벽이 받을 때와 보낼 때) 한 번만 쓴다.
    조각을 잃어 맞추지 못한 패킷은 내지 않는다. 받는 쪽(CryptoLib·COSMOS)도 그 패킷을 쓰지 못한다."""

    def __init__(self, flows: set[tuple]):
        self.flows = flows                       # 볼 (출발 4 B, 도착 4 B, 프로토콜)
        self.seen: dict[tuple, float] = {}
        self.parts: dict[tuple, dict] = {}

    def push(self, t: float, raw: bytes):
        """맞춘 패킷이 생기면 (첫 조각 시각, 출발, 도착, 프로토콜, 출발 포트, 도착 포트, 데이터). 아니면 None."""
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
        if p is None or t - p["t"] > REASM_S:          # IP ID는 돌아 쓰이므로 오래된 조각과 섞지 않는다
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
    layer = dissect.relay_layer(data, to_server=True)   # 운용자 명령 한 줄(관제실 → COSMOS 중계)
    return layer.get("nos3") if layer else None


def scan(run_dir: Path, ip: dict[str, str], flows: dict, wins: list[dict],
         tm_log: int = 1, command_log: int | None = None) -> tuple[list, list, list, float]:
    """NOS3 관측점 pcap을 읽어 창마다 구간 집계기(LinkMonitor), 구간별 도착 시각, 구간별로 실려 온 우주 패킷
    (시각, MID, 순서 번호)을 만든다. command_log를 안 주면 집계기는 모듈의 COMMAND_LOG(위에서 실행 전체로 늘림)를 쓴다."""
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


# ---------------------------------------------------------------- 지표
def _ratio(a: int, b: int) -> float | None:
    return round(a / b, 3) if b else None


def _p95(xs: list[float]) -> float:
    s = sorted(xs)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)]


def _bursts(ts: list[float], eps: float = BURST_S) -> list[float]:
    """가까이 붙은 도착을 한 묶음으로: 묶음마다 첫 시각."""
    out, last = [], None
    for t in ts:
        if last is None or t - last > eps:
            out.append(t)
        last = t
    return out


def _active(ts: list[float], gap_s: float) -> list[list[float]]:
    """이웃 도착 사이가 gap_s 안쪽인 동안을 '그 구간이 살아 있던 때'로 본 구간들. 외딴 도착 하나는 길이가 0이다.
    도착 앞뒤로 여유를 주면 끊김 양 끝의 도착이 끊김 안으로 시간을 빌려 온다."""
    out: list[list[float]] = []
    for t in ts:
        if out and t - out[-1][1] <= gap_s:
            out[-1][1] = t
        else:
            out.append([t, t])
    return out


def _overlap(intervals: list[list[float]], a: float, b: float) -> float:
    """구간들이 (a, b)와 겹치는 길이."""
    i = max(0, bisect.bisect_right([s for s, _ in intervals], a) - 1)
    total = 0.0
    while i < len(intervals) and intervals[i][0] < b:
        total += max(0.0, min(b, intervals[i][1]) - max(a, intervals[i][0]))
        i += 1
    return total


def _matched(src: list[tuple], dst: list[tuple]) -> int:
    """src 패킷(시각, MID, 순서 번호) 가운데 dst에서 MATCH_S 안에 같은 MID·순서 번호로 다시 본 수. dst는 시각 순이다."""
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
    # 패킷이 실린 프레임만 본다. 채움만 실린 프레임이 오는 동안 COSMOS가 조용한 것은 보낼 텔레메트리가 없어서다
    gs_on = _active([t for t, _, _ in gs_pk], gap_s)
    sat_on = _active([t for t, _, _ in packets["S4@sat"]], gap_s)
    gaps = {k: {"count": 0, "seconds": 0.0} for k in GAP_PLACES}
    for a, b in zip(events, events[1:]):
        if b - a <= gap_s:
            continue
        ground = _overlap(gs_on, a, b)                      # 지상국은 받았는데 COSMOS가 못 받음
        space_link = max(0.0, _overlap(sat_on, a, b) - ground)   # 위성만 보냄(패스 밖 포함)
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


# ---------------------------------------------------------------- 보고
def _fmt(v, unit: str = "") -> str:
    if v is None:
        return "–"
    if isinstance(v, float):
        v = f"{v:.3f}".rstrip("0").rstrip(".")
    return f"{v}{unit}"


def to_markdown(s: dict) -> str:
    wins = s["windows"]
    head = [WINDOW_NAMES[w["name"]] + (f"(+정착 {s['settle_s']:g}초)" if w["name"] == "during" else "") for w in wins]
    rows: list[tuple[str, list[str]]] = []

    def add(label, fn):
        rows.append((label, [fn(w) for w in wins]))

    add("창(시뮬레이션 초)", lambda w: f"{w['t0']:g} ~ {_fmt(w['t1'])}")
    add("명령 송신 / 위성 도달", lambda w: f"{w['commands']['issued']} / {w['commands']['delivered']}")
    add("명령 지연 중앙값 · p95 (ms)", lambda w: "–" if not w["commands"]["latency_ms"] else
        f"{w['commands']['latency_ms']['median']} · {w['commands']['latency_ms']['p95']}")
    add("명령 지연 지터 (ms)", lambda w: _fmt(w["commands"]["jitter_ms"]))
    add("위성 송신 TM 프레임", lambda w: str(w["hops"]["S4@sat"]["count"]))
    add("지상국 수신 TM 프레임 · 하향 전달률(교신 구간 밖 포함)",
        lambda w: f"{w['hops']['S4@space']['count']} · {_fmt(w['delivery']['downlink_space'])}")
    add("교신 중 우주 링크 손실 TM 프레임 · 전달률",
        lambda w: f"{w['telemetry']['frames_lost_space']} · {_fmt(w['delivery']['downlink_space_in_pass'])}")
    add("지상국 수신 TM 패킷 → COSMOS 도착 · 지상 구간 전달률",
        lambda w: f"{w['telemetry']['ground_station_packets']} → {w['telemetry']['packets']} · {_fmt(w['delivery']['downlink_ground'])}")
    add("TM 도착 간격 중앙값 (s)", lambda w: "–" if not w["telemetry"]["interval_s"] else _fmt(w["telemetry"]["interval_s"]["median"]))
    add("TM 도착 지터 (s)", lambda w: _fmt(w["telemetry"]["jitter_s"]))
    for key, label in GAP_PLACES.items():
        add(f"TM 끊김: {label} (횟수 · 초)", lambda w, k=key: f"{w['telemetry']['gaps'][k]['count']} · {_fmt(w['telemetry']['gaps'][k]['seconds'])}")
    add("순서 번호로 센 손실 TM 패킷(COSMOS 기준)", lambda w: str(w["telemetry"]["lost_by_seq"]))
    add("우주 링크 상향 전달률(TC)", lambda w: _fmt(w["delivery"]["uplink_space"]))
    add("방화벽 차단", lambda w: f"{w['drops']['total']}" + (" (" + ", ".join(f"{k} {v}" for k, v in sorted(w["drops"]["by_firewall"].items())) + ")" if w["drops"]["by_firewall"] else ""))

    tb = s["time_base"]
    lines = ["# 실험 E6 시나리오 영향", "",
             f"실행 폴더 {s['run_dir']} · 시나리오 {', '.join(s['scenarios']) or '없음(실행 전체 한 창)'} · "
             f"끊김 기준 {s['gap_s']:g}초", "",
             "| 지표 | " + " | ".join(head) + " |", "| --- |" + " --- |" * len(head)]
    lines += [f"| {label} | " + " | ".join(vals) + " |" for label, vals in rows]
    lines += ["", "- 끊김은 COSMOS의 텔레메트리 수신이 끊김 기준보다 오래 없었던 공백이다. 공백 시간은 위치별로 나눠 더한다. "
              "지상국은 수신하고 COSMOS는 수신하지 않은 시간은 **지상 구간**, 위성만 송신한 시간은 **우주 링크**"
              "(교신 구간 밖 포함), 위성도 송신하지 않은 시간은 **위성 송신 멈춤**이다. 수신·송신 중인 시간은 텔레메트리 "
              "패킷이 실린 프레임이 끊김 기준 이내 간격으로 이어진 시간이다(유휴 프레임은 제외). 횟수는 공백마다 가장 긴 "
              "위치에 한 번 센다.",
              "- TM 도착 간격은 프레임 하나에 실린 패킷 묶음 사이의 간격이다. 지터는 명령 지연의 표준편차와, 끊김 기준 이내 "
              "TM 도착 간격의 표준편차다.",
              "- 프레임은 IP 단편을 재조립한 뒤 센다. IP 단편을 하나라도 손실한 프레임은 수신 없음으로 센다(CryptoLib도 "
              "처리하지 못한다). 같은 관측점에서 1초 이내에 다시 관측된 같은 IP 단편(방화벽 수신 시와 송신 시)은 한 번만 센다.",
              "- TM 프레임은 송신할 텔레메트리가 없으면 유휴 프레임으로 송신된다. 그래서 지상 구간 전달률은 프레임 수가 아니라 "
              "프레임에 실린 TM 패킷을 지상국과 COSMOS에서 MID·순서 번호로 대조해 계산한다.",
              "- 교신 중 손실 프레임 수는 지상국이 수신한 프레임의 마스터 채널 프레임 카운트가 건너뛴 수다. "
              "교신 중 전달률 = 수신 프레임 / (수신 프레임 + 손실 프레임). '교신 구간 밖 포함' 전달률은 주로 가시 시간을 반영한다.",
              f"- 시각: 시뮬레이션 시각 = 벽시계 − 시뮬레이션 시각 0의 벽시계({_fmt(tb['clock0'])}, {tb['source']}). "
              "'다음 교신으로'로 궤도 시각을 옮겨도 이 기준은 그대로다. 실시간 스케줄러가 뒤처지면 창이 그만큼 어긋난다.", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", help="실행 폴더(기본: live_ot/results/LATEST)")
    ap.add_argument("--out", help="보고를 쓸 폴더(기본: <실행 폴더>/experiments)")
    ap.add_argument("--bindings", type=Path, default=runs.BINDINGS, help="노드 주소표(기본: 생성물 bindings.json)")
    ap.add_argument("--gap", type=float, default=3.0, help="TM 끊김으로 셀 공백(초, 기본 3)")
    ap.add_argument("--settle", type=float, default=60.0, help="마지막 단계 뒤 영향이 남는다고 볼 시간(초, 기본 60)")
    a = ap.parse_args(argv)

    run_dir = runs.resolve_run_dir(a.run_dir)
    if not (run_dir / "jn_fw_ctl.pcap").exists():
        runs.die(f"NOS3 관측점 pcap 없음: {run_dir}/jn_fw_ctl.pcap")
    s = summarize(run_dir, runs.load_sot(), runs.bindings_ip(a.bindings), gap_s=a.gap, settle_s=a.settle)
    out = Path(a.out) if a.out else run_dir / "experiments"
    out.mkdir(parents=True, exist_ok=True)
    (out / "e6_impact.json").write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = out / "e6_impact.md"
    md.write_text(to_markdown(s), encoding="utf-8")
    for w in s["windows"]:
        c, t, dv = w["commands"], w["telemetry"], w["delivery"]
        print(f"E6 {WINDOW_NAMES[w['name']]}: 명령 {c['issued']}/{c['delivered']} 도달 · TM {t['packets']} · "
              f"전달률 교신 중 우주 링크 {_fmt(dv['downlink_space_in_pass'])} · 지상 구간 {_fmt(dv['downlink_ground'])} · "
              f"끊김 지상 구간 {t['gaps']['ground']['count']} · 우주 링크 {t['gaps']['space_link']['count']} · "
              f"위성 {t['gaps']['source']['count']}")
    print(f"보고: {md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

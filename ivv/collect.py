"""기록 모으기: 비행 소프트웨어 컨테이너의 탑재 처리 기록 읽기, 처리 시각 점검, pcap에서 한 구간 다시 읽기,
42의 자세 기록 읽기, 지상에 닿은 CFDP 파일 데이터 모으기."""
from __future__ import annotations

import dataclasses
import math
import re
from datetime import datetime, timezone
from pathlib import Path

from . import mission
from .chain import PROC_GUARD_S, Chain

FSW_CONTAINER = "sc01_nos_fsw"
INOUT_42 = Path.home() / ".nos3" / "42" / "NOS3InOut"   # nos3.sh가 42를 띄우는 폴더. NOS3를 띄울 때마다 새로 만든다
STEP_42_S = 1.0                    # 42의 기록 간격(Inp_Sim.txt의 출력 간격)
CF_PDU_MID = 0x0FFD                # CF 채널 0이 내는 PDU의 메시지 ID(cf_def_config.c). TO가 무선 하향 경로로 내보낸다
_PDU_AT = 16                       # cFS 텔레메트리 머리(1차 6 B + 시각 6 B + 채움 4 B) 뒤에 CFDP PDU가 온다
_EOF, _METADATA = 0x04, 0x07       # 파일 지시 PDU의 지시 코드
REPLAY_TM_LOG = 50_000
REPLAY_COMMAND_LOG = 2000          # 교신 하나(앞뒤 1분 포함)의 명령은 이보다 훨씬 적다
NOTE_PROC_UNTRUSTED = "탑재 처리 시각을 사용할 수 없다: 출력 시각이 위성 수신 시각과 맞지 않는다"

# <RFC3339 나노초 Z> (EVS Port1 )+<sc>/<cpu>/<app> <eid>: <text>   (NOS3 출력은 EVS Port1이 두 번 붙는다)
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
    """탑재 처리 기록. docker가 실패하거나 시간을 넘기면(반환 코드가 0이 아니면) 읽지 못한 것이라 None이다.
    빈 목록은 읽었는데 사건이 없는 것이다."""
    since = datetime.fromtimestamp(since_unix, tz=timezone.utc).isoformat()
    code, out = run(["docker", "logs", "--timestamps", "--since", since, FSW_CONTAINER])
    return parse_events(out, clock0) if code == 0 else None


def trust_proc(chains: list[Chain]) -> tuple[list[Chain], str | None]:
    """탑재 처리 시각은 위성 수신과 맞을 때만 쓴다. 하나라도 어긋나면 찾을 사건이 있는(has_event) 사슬은 모두,
    처리 기록이 있었든 없었든, 처리 칸을 비우고 쓸 수 없다고 표시한다(proc_withheld, 까닭 "clock").
    판정은 이를 끊김으로 읽지 않는다. 찾을 사건이 없는 사슬은 그대로 둔다. 어긋났으면 까닭 문장을 돌려준다."""
    bad = any(c.proc is not None and c.sat_rx is not None and not 0 <= c.proc - c.sat_rx <= PROC_GUARD_S for c in chains)
    if not bad:
        return list(chains), None
    return [dataclasses.replace(c, proc=None, proc_withheld=True, proc_cause="clock") if c.has_event else c
            for c in chains], NOTE_PROC_UNTRUSTED


def replay_link(e6, run_dir: Path, ip: dict, flows: dict, t0: float, t1: float):
    """교신 구간의 관측점 수집을 다시 읽은 구간 집계기. capture_end는 읽은 수집 파일들의 마지막 기록 시각(시뮬레이션 초)이다:
    교신 끝보다 이르면 시뮬레이션이 교신 중에 멈춘 것이다."""
    monitors, _times, _packets, last_t = e6.scan(run_dir, ip, flows, [{"name": "test", "t0": t0, "t1": t1}],
                                                 tm_log=REPLAY_TM_LOG, command_log=REPLAY_COMMAND_LOG)
    link = monitors[0]
    link.capture_end = last_t
    return link


def _whole_lines(path: Path) -> list[str]:
    """온전한 줄만 돌려준다. 42는 기록을 4 KiB씩 모아 쓰므로 파일의 마지막 줄은 잘려 있을 수 있다."""
    return path.read_text(encoding="ascii", errors="replace").split("\n")[:-1]


def read_42(folder: Path) -> tuple[list[float], list[tuple[float, ...]], int] | None:
    """42의 자세 기록: (기록 시각 SimTime들, 몸체 쿼터니언들, 시각을 이어 붙인 줄 수). 읽지 못하면 None.

    time.42와 qbn.42의 i번째 줄은 같은 기록 시점이다. time.42는 한 줄이 짧아 qbn.42보다 최대 5분쯤 늦게 파일에
    보인다. 아직 없는 시각은 마지막으로 읽은 시각에서 기록 간격(STEP_42_S)으로 이어 붙인다."""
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
        if not math.isfinite(t):                 # 뒤의 시각을 이 값에서 이어 붙이므로 유한한 값만 받는다
            break
        times.append(t)
    known = len(times)
    at, t0 = (known - 1, times[-1]) if times else (0, 0.0)
    times += [t0 + (i - at) * STEP_42_S for i in range(known, len(quats))]
    return times, quats, len(quats) - known


def attitude_samples(folder: Path, timing: dict, clock0: float, target_q) -> tuple[list[tuple], int] | None:
    """(시뮬레이션 시각, 자세오차°, 쿼터니언) 표본들과 시각을 이어 붙인 표본 수. 읽지 못하면 None.

    timing은 runtime/nos3/time.json이다: start는 42 SimTime 0초의 NOS3 UTC, offset은 NOS3 − 벽시계다."""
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
        except ValueError:          # 크기가 0인 쿼터니언 줄은 건너뛴다
            continue
    return rows, joined


def parse_pdu(data: bytes) -> dict | None:
    """CF가 낸 패킷 하나의 CFDP PDU 머리. PDU로 읽을 수 없으면 None.

    {"kind": "data" | "eof" | "metadata" | "other", "src", "tsn", "dst"}. data에는 offset과 length,
    eof와 metadata에는 size(파일 크기)가 더 있다. 64비트 오프셋(큰 파일)과 구획 메타데이터는 다루지 않는다."""
    if len(data) < _PDU_AT + 4:
        return None
    flags, lens = data[_PDU_AT], data[_PDU_AT + 3]
    n = int.from_bytes(data[_PDU_AT + 1:_PDU_AT + 3], "big")          # PDU 데이터 필드 길이
    e, s = ((lens >> 4) & 7) + 1, (lens & 7) + 1                      # 개체 ID와 전송 순서 번호의 길이(B)
    at = _PDU_AT + 4 + 2 * e + s
    if flags & 0x01 or lens & 0x08 or len(data) < at + n:
        return None
    ids = data[_PDU_AT + 4:at]
    out = {"src": int.from_bytes(ids[:e], "big"), "tsn": int.from_bytes(ids[e:e + s], "big"),
           "dst": int.from_bytes(ids[e + s:], "big")}
    body = data[at:at + n]
    if flags & 0x10:                                                  # 파일 데이터 PDU: 오프셋 4 B + 데이터
        crc = 2 if flags & 0x02 else 0
        if n < 4 + crc:
            return None
        return {**out, "kind": "data", "offset": int.from_bytes(body[:4], "big"), "length": n - 4 - crc}
    if n >= 10 and body[0] == _EOF:                                   # 지시 코드, 상태, 체크섬 4 B, 파일 크기 4 B
        return {**out, "kind": "eof", "size": int.from_bytes(body[6:10], "big")}
    if n >= 6 and body[0] == _METADATA:                               # 지시 코드, 플래그, 파일 크기 4 B, 파일 이름들
        return {**out, "kind": "metadata", "size": int.from_bytes(body[2:6], "big")}
    return {**out, "kind": "other"}


def file_segments(tm_log, since: float, until: float = math.inf) -> dict | None:
    """지상 관측점(COSMOS 도착)의 텔레메트리에서, since 뒤에 처음 시작한 CFDP 전송의 파일 데이터 조각을 until까지 모은다.

    tm_log는 `LinkMonitor.tm_log`의 (번호, MID, 이름, 시각, 원본)이다. 그 사이에 PDU가 하나도 없으면 None.
    {"src", "tsn", "pdus", "segments": [(시각, 오프셋, 길이)], "meta_size", "eof_size", "first", "last"}"""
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
    """파일 과업의 기록과, 수신한 파일 데이터 조각들(시각, 오프셋, 길이).

    sent는 전송 명령을 지상에서 송신한 시각이다. None이면 송신하지 못한 것이고 조각을 세지 않는다.
    w1은 교신이 끝나는 시각이다. 운용 요구조건이 교신 구간 안의 수신이므로 그 뒤에 도착한 조각은 세지 않는다.
    실행기는 교신이 끝난 뒤에, 콘솔은 교신 중에 지금까지의 관측으로 같은 계산을 한다."""
    seg = file_segments(tm_log, sent, w1) if sent is not None else None
    timed = seg["segments"] if seg else []
    got = {k: (seg[k] if seg else None) for k in ("tsn", "meta_size", "eof_size", "first", "last")}
    rec = {**mission.file_coverage([(off, n) for _t, off, n in timed], size), "w1": w1, "min_pct": min_pct,
           "sent": sent, "pdus": seg["pdus"] if seg else 0, **got, "series": mission.coverage_series(timed, size)}
    return rec, timed

TC_SITE_PCAP = "jn_gs_rf.pcap"     # 지상국 안테나·RF 관측점: 상향 TC 프레임(S3)이 무선으로 나가는 곳. 엿듣는 공격자가 보는 프레임과 같다


def tc_frames(e6, run_dir: Path, ip: dict, flows: dict, t_from: float, limit: int = 4) -> list[tuple[float, str]]:
    """t_from(시뮬레이션 초) 이후 지상국 RF에서 관측한 상향 TC 프레임 (시각, 16진). 링크 부문 시작 지점의 재전송에 쓴다."""
    f = flows["S3"]
    key = (bytes(map(int, ip[f["src"]].split("."))), bytes(map(int, ip[f["dst"]].split("."))), 17)
    asm = e6.Reassembler({key})
    out = []
    path = Path(run_dir) / TC_SITE_PCAP
    if not path.exists():
        return out
    for t, raw in e6.iter_records(path):
        if t < t_from:
            continue
        d = asm.push(t, raw)
        if d is None:
            continue
        t0, _src, _dst, _proto, _sport, dport, data = d
        if dport == int(f["port"]):
            out.append((t0, bytes(data).hex()))
            if len(out) >= limit:
                break
    return out

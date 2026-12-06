#!/usr/bin/env python3
"""NOS3(42·장비 모의기·cFS)의 시각과 위성 궤도를 live_ot 우주 구간(INET·FDS·FEP)과 맞춘다(NOS3 연계 3단계).

시각: NOS3 시각 = 시작 시각 + 틱 × 0.01 s이고, 틱은 시각 구동기가 뜬 순간부터 실시간으로 센다.
      시작 시각을 시각 구동기를 띄우는 UTC 순간으로 두면 NOS3 시각 ≈ 벽시계다. 남는 차이(offset = NOS3 − 벽시계)는
      GPS 모의기 기록으로 잰다(measure).
궤도: 우리 궤도(지구 고정 좌표로 정의, ot_sim.orbit_ecef = OrbitMath.h)를 42 시작 시각의 관성 위치·속도(N, J2000)로
      바꿔 42 궤도 파일에 RV로 넣는다. 지구 고정 ↔ 관성 회전은 42와 같은 식(cwn42, 세차·장동 포함)으로 계산한다.
      42는 섭동 없는 2체 운동이라 그 뒤로도 우리 궤도와 같이 간다.

    nos3_sync.py sims-xml SRC OUT --start UNIX            NOS3 장비 모의기 설정 사본(시작 시각, 42 접속 재시도, radio UDP판, 밀림 없는 시각 구동기)
    nos3_sync.py inout SRC_DIR OUT_DIR --scenario JSON --time JSON --cwn PATH [--graphics]
                                                          42 입력 폴더 사본(시작 시각, 궤도 RV). time.json에 epoch를 적는다
    nos3_sync.py measure --scenario JSON [--text] < 'docker logs -t sc01_gps'
                                                          시각 차와 42 ↔ 우리 궤도 위치 차(JSON, --text면 한 줄)
    nos3_sync.py learn TIME_JSON MEASURED_JSON            잰 시각 차(measure JSON)로 time.json의 offset·delta를 고친다
    nos3_sync.py ipc-ports INP_IPC                        42가 받아들일 소켓 포트(접속 확인용)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "live_ot" / "services"))
import ot_sim  # noqa: E402  궤도 식의 기준 구현(OrbitMath.h와 같다)

# 시각·궤도 상수는 42 쪽 값을 따른다(ot_sim과 맞추지 않는다)
J2000_UNIX = 946728000.0           # 2000-01-01 12:00:00 UTC. NOS3 absolute-start-time의 기준(scripts/cfg/configure.py)
GPS_EPOCH_UNIX = 315964800.0       # 1980-01-06 00:00:00 UTC
GPS_MINUS_UTC = 18.0               # 42: GPS = UTC + 윤초(37) − 19
GPS_WEEK_S = 604800
GPS_WEEK_ROLLOVER = 1024           # GPS 주 번호는 1024주마다 0으로 돌아간다(롤오버 횟수는 따로 센다)
MU_EARTH = 3.986004e14             # 지구 중력 상수(m³/s²), 42와 같은 값
UNIX_EPOCH_JD = 2440587.5          # 1970-01-01 00:00 UTC의 율리우스일
DAY_S = 86400.0
STEADY_S = 0.2                     # 시각 차 표본의 편차가 이보다 작으면 고르다(42가 쌓인 틱을 따라잡는 중이면 들쭉날쭉하다)
RETRY_ATTEMPTS, RETRY_WAIT = 180, 1  # 42 소켓 접속 재시도(원본 5회 × 5 s면 42가 늦게 뜰 때 영영 못 붙는다)
INP_VALUE_WIDTH = 32               # 42 입력 파일에서 값이 차지하는 칸. 그 뒤에 '! 설명'이 온다


# ---------- 좌표 변환 ----------

def _cross(a: list[float], b: list[float]) -> list[float]:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _norm(a: list[float]) -> float:
    return math.sqrt(sum(x * x for x in a))


def _mat_vec(m: list[list[float]], v: list[float]) -> list[float]:
    """M · v"""
    return [sum(m[i][k] * v[k] for k in range(3)) for i in range(3)]


def _mat_t_vec(m: list[list[float]], v: list[float]) -> list[float]:
    """Mᵀ · v"""
    return [sum(m[k][i] * v[k] for k in range(3)) for i in range(3)]


def unix_to_jd(t: float) -> float:
    return t / DAY_S + UNIX_EPOCH_JD


def cwn(helper: Path, t_unix: float) -> tuple[float, list[list[float]]]:
    """(GMST 회전수, CWN 3×3). 42와 같은 식."""
    out = subprocess.run([str(helper), f"{unix_to_jd(t_unix):.10f}"], capture_output=True, text=True, check=True).stdout
    v = [float(x) for x in out.split()]
    return v[0], [v[1:4], v[4:7], v[7:10]]


def earth_rate(helper: Path, t_unix: float) -> float:
    """42의 지구 자전 각속도(rad/s): GMST 변화율. 율리우스일 0시 경계를 피해 앞뒤로 잰다."""
    half = 30.0
    g0, _ = cwn(helper, t_unix - half)
    g1, _ = cwn(helper, t_unix + half)
    return 2 * math.pi * (((g1 - g0) % 1.0) / (2 * half))


def state_ecef(sc: dict, tau: float) -> tuple[list[float], list[float]]:
    """우리 궤도의 지구 고정 위치(m)·속도(m/s, 지구 고정 좌표계에서 본 속도). tau = 벽시계 − epoch."""
    p = ot_sim.orbit_ecef(sc, tau)
    before, after = ot_sim.orbit_ecef(sc, tau - 0.5), ot_sim.orbit_ecef(sc, tau + 0.5)   # 1 s 중앙 차분
    return list(p), [after[i] - before[i] for i in range(3)]


def state_inertial(sc: dict, epoch: float, nos_start: float, offset: float, helper: Path) -> tuple[list[float], list[float]]:
    """42 시작 시각(NOS3 시각 nos_start)의 관성 위치(km)·속도(km/s). 그 순간의 벽시계는 nos_start − offset."""
    tau = nos_start - offset - epoch
    r, v = state_ecef(sc, tau)
    _, C = cwn(helper, nos_start)
    w = earth_rate(helper, nos_start)
    vi = [v[0] - w * r[1], v[1] + w * r[0], v[2]]          # 관성 속도 = 상대 속도 + ω × r (지구 고정 좌표에서)
    rn = [x / 1000 for x in _mat_t_vec(C, r)]               # N = CWNᵀ · W
    vn = [x / 1000 for x in _mat_t_vec(C, vi)]
    return rn, vn


def inertial_to_ecef(rn_km: list[float], t_unix: float, helper: Path) -> list[float]:
    _, C = cwn(helper, t_unix)
    return [x * 1000 for x in _mat_vec(C, rn_km)]


def kepler_propagate(rn_km: list[float], vn_kms: list[float], dt_s: float, mu: float = MU_EARTH) -> list[float]:
    """2체 원궤도 근사 전파(시험용): 각운동량 축으로 평균 운동만큼 돌린다. 42 궤도가 우리 궤도를 따라가는지 볼 때 쓴다."""
    r = [x * 1000 for x in rn_km]
    v = [x * 1000 for x in vn_kms]
    h = _cross(r, v)                         # 각운동량: 궤도면 법선 방향
    hn = _norm(h)
    k = [x / hn for x in h]
    th = math.sqrt(mu / _norm(r) ** 3) * dt_s
    c, s = math.cos(th), math.sin(th)
    kxr = _cross(k, r)
    kdr = sum(k[i] * r[i] for i in range(3))
    # 로드리게스 회전: r을 축 k 둘레로 th만큼
    return [(r[i] * c + kxr[i] * s + k[i] * kdr * (1 - c)) / 1000 for i in range(3)]


# ---------- 설정 파일 사본 ----------

def _with_42_retries(m: re.Match) -> str:
    """42(fortytwo)에 붙는 data-provider 블록의 접속 재시도 횟수·간격을 RETRY_*로 바꾼다."""
    block = m.group(0)
    if "<hostname>fortytwo</hostname>" not in block:
        return block
    block = re.sub(r"\s*<max-connection-attempts>[^<]*</max-connection-attempts>", "", block)
    block = re.sub(r"\s*<retry-wait-seconds>[^<]*</retry-wait-seconds>", "", block)
    return block.replace("</data-provider>",
                         f"    <max-connection-attempts>{RETRY_ATTEMPTS}</max-connection-attempts>\n"
                         f"                    <retry-wait-seconds>{RETRY_WAIT}</retry-wait-seconds>\n"
                         "                </data-provider>", 1)


def sims_xml(src: str, start_unix: float) -> str:
    s = re.sub(r"<absolute-start-time>[^<]*</absolute-start-time>",
               f"<absolute-start-time>{start_unix - J2000_UNIX:.3f}</absolute-start-time>", src, count=1)
    s = re.sub(r"<data-provider>.*?</data-provider>", _with_42_retries, s, flags=re.S)
    # radio 모의기(jn-nos3): 수신 주소를 0.0.0.0으로(INET lab0으로 오는 TC 프레임도 받게), UDP판 플러그인(build_udp.sh)
    start = s.index("<name>generic-radio-sim</name>")
    end = s.index("</simulator>", start)
    radio = re.sub(r"(<name>radio</name>\s*<ip>)radio-sim(</ip>)", r"\g<1>0.0.0.0\g<2>", s[start:end])
    radio = radio.replace("<library>libgeneric_radio_sim.so</library>", "<library>/dtwin/lib/libgeneric_radio_sim.so</library>")
    assert "/dtwin/lib/libgeneric_radio_sim.so" in radio and "<ip>0.0.0.0</ip>" in radio
    s = s[:start] + radio + s[end:]
    # 시각 구동기: 밀림 없는 사본(build_udp.sh). 원본은 틱마다 10 ms를 넘긴 시간이 쌓여 벽시계보다 느려진다
    s = s.replace("<library>libnos_time_driver.so</library>", "<library>/dtwin/lib/libnos_time_driver.so</library>")
    assert "/dtwin/lib/libnos_time_driver.so" in s
    return s


def _set_line(text: str, comment: str, value: str) -> str:
    """'! comment'가 붙은 42 입력 줄의 값 칸을 value로 바꾼다(설명은 그대로 둔다)."""
    pat = re.compile(r"^.*?(!\s*" + re.escape(comment) + r".*)$", re.M)
    m = pat.search(text)
    assert m, f"줄을 찾지 못했다: {comment}"
    return text[:m.start()] + f"{value:<{INP_VALUE_WIDTH}}{m.group(1)}" + text[m.end():]


def inp_sim(text: str, start_unix: float, graphics: bool, site: dict | None = None) -> str:
    t = dt.datetime.fromtimestamp(start_unix, dt.timezone.utc)
    text = _set_line(text, "Date (UTC)", t.strftime("%m %d %Y"))
    text = _set_line(text, "Time (UTC)", f"{t.hour} {t.minute} {t.second + t.microsecond / 1e6:.3f}")
    text = _set_line(text, "Graphics Front End?", "TRUE" if graphics else "FALSE")
    if site:   # 우리 지상국을 42 지도(42 Map)에 맨 앞에 넣는다. 42 글꼴이 ASCII라 이름은 영문
        m = re.search(r"^(\d+)(\s+!\s*Number of Ground Stations.*\n)", text, re.M)
        line = f'TRUE  EARTH  {site["longitude_deg"]:.4f}  {site["latitude_deg"]:.4f}  "Ground station"'
        if "GS_DTWIN" in text:   # 예전에 넣은 줄은 이름만 바꾼다(지역 이름을 쓰지 않는다)
            text = re.sub(r'^TRUE  EARTH  .*"[^"]*"(\s*! Exists, World, Lng, Lat, Label  GS_DTWIN)$',
                          lambda g: f"{line:<45}" + g.group(1).lstrip(), text, flags=re.M)
        elif m:
            text = (text[:m.start()] + f"{int(m.group(1)) + 1}{m.group(2)}"
                    + f"{line:<45}! Exists, World, Lng, Lat, Label  GS_DTWIN\n" + text[m.end():])
    return text


def orb_file(text: str, rn: list[float], vn: list[float], label: str) -> str:
    text = _set_line(text, "Description", label)
    text = _set_line(text, "Use Keplerian elements (KEP) or (RV) or FILE", "RV")
    text = _set_line(text, "Secular Orbit Drift Due to J2", "FALSE")
    text = _set_line(text, "RV Initial Position (km)", "  ".join(f"{x:.6f}" for x in rn))
    return _set_line(text, "RV Initial Velocity (km/sec)", "  ".join(f"{x:.9f}" for x in vn))


IPC_OFF = ("Truth data to sim to pass to COSMOS", "Write to file for analysis")   # 끄는 IPC 블록
IPC_MOVE_AFTER = ("EPS IPC", "Thruster IPC")                                      # 앞 블록을 뒤 블록 다음으로 옮긴다


def _ipc_block_title(title_line: str) -> str:
    return title_line.strip("*\n ").strip()


def inp_ipc(text: str) -> str:
    """42 IPC 설정을 고친다(42가 스스로 보낸 메시지를 다시 읽어 궤도를 되돌리는 문제를 피한다, 2026-11-11).

    42 ReadFromSocket은 받은 바이트 뒤까지 [ENDMSG]가 나올 때까지 줄을 읽는데, 버퍼(스택 배열)를 비우지 않는다.
    반작용 휠 모의기의 명령(SC[0].Whl[i].Tcmd)에는 [ENDMSG]가 없어서, 바로 앞에 42가 보낸 메시지의 나머지를 다시 읽는다.
    그 안에 SC[0].qn·PosR·Orb[0].PosN 같은 줄이 있으면 42가 '상태 갱신'을 하며 기준 궤도를 그 값(한 걸음 전 위치)으로
    다시 계산한다. 원래 순서에서는 한 걸음의 마지막 송신이 EPS(svb·PosR·qn·Orb[0].PosN)라서, cFS가 휠 명령을 보내기
    시작하면(약 20 s) 궤도가 조금씩 어긋났다(5분에 위치 차 7 km, 이심률 0.0015).
    - EPS 소켓을 추진기 뒤로 옮겨, 마지막 송신이 상태 갱신 줄이 없는 별 추적기가 되게 한다
    - 전체 상태(SC·Orb)를 보내는 진실값 소켓과 분석 파일 쓰기를 끈다(진실값은 여기서 COSMOS로 보내지 않는다)
    """
    parts = re.split(r"(?m)^(\*{5,}[^\n]*\n)", text)
    # 원본의 마지막 블록(EPS)은 줄바꿈 없이 끝난다. 옮기면 다음 제목 줄과 붙어 42가 잘못 읽으므로 블록마다 줄바꿈으로 끝낸다
    head = parts[0]
    blocks = [(parts[i], parts[i + 1].rstrip("\n") + "\n") for i in range(1, len(parts), 2)]
    for k, (title_line, body) in enumerate(blocks):
        if _ipc_block_title(title_line) in IPC_OFF:
            blocks[k] = (title_line, re.sub(r"^\S+(\s+!\s*IPC Mode)", r"OFF\1", body, count=1, flags=re.M))
    move, after = IPC_MOVE_AFTER
    titles = [_ipc_block_title(t) for t, _ in blocks]
    if move in titles and after in titles:
        moved = blocks.pop(titles.index(move))
        titles = [_ipc_block_title(t) for t, _ in blocks]
        blocks.insert(titles.index(after) + 1, moved)
    return head + "".join(t + body for t, body in blocks)


def inout(src: Path, out: Path, scenario: dict, time_base: dict, helper: Path, graphics: bool) -> dict:
    start, offset = float(time_base["start"]), float(time_base.get("offset", 0.0))
    rn, vn = state_inertial(scenario, float(scenario["epoch"]), start, offset, helper)
    # 사본을 옆 폴더(.new)에 다 만든 뒤 바꿔 끼운다
    tmp = out.with_name(out.name + ".new")
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(src, tmp)
    sim = tmp / "Inp_Sim.txt"
    sim.write_text(inp_sim(sim.read_text(), start, graphics, scenario.get("site")))
    ipc = tmp / "Inp_IPC.txt"
    ipc.write_text(inp_ipc(ipc.read_text()))
    orb_name = re.search(r"^TRUE\s+(\S+)\s+!\s*Input file name for Orb 0", sim.read_text(), re.M).group(1)
    orb = tmp / orb_name
    o = scenario["orbit"]
    orb.write_text(orb_file(orb.read_text(), rn, vn,
                            f"live_ot {o['altitude_km']}km {o['inclination_deg']}deg"))
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)
    return {"orbit_file": orb_name, "pos_km": rn, "vel_kms": vn, "start": start, "offset": offset,
            "epoch": float(scenario["epoch"])}


# ---------- 측정 ----------

GPS_LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?Z .*GPS Data Point:.*?GPS Time:\s*(\d+)/(\d+)/(\d+)/([\d.]+)"
                      r".*?ECEF:\s*([-\d.eE+]+),\s*([-\d.eE+]+),\s*([-\d.eE+]+)")


def parse_gps(lines) -> list[tuple[float, float, list[float]]]:
    """docker logs -t 줄 → (벽시계 UNIX, 42의 UTC UNIX, GPS ECEF m). 0으로 채운 무효 자료는 뺀다."""
    out = []
    for line in lines:
        m = GPS_LINE.search(line)
        if not m:
            continue
        wall = dt.datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp()
        fraction = m.group(2) or ".0"
        wall += float("0" + fraction[:10])      # 소수점과 9자리(나노초)까지만
        roll, week, sec, frac = int(m.group(3)), int(m.group(4)), int(m.group(5)), float(m.group(6))
        ecef = [float(m.group(i)) for i in (7, 8, 9)]
        if (week == 0 and sec == 0) or not any(ecef):
            continue
        nos = GPS_EPOCH_UNIX + (roll * GPS_WEEK_ROLLOVER + week) * GPS_WEEK_S + sec + frac - GPS_MINUS_UTC
        out.append((wall, nos, ecef))
    return out


def measure(samples, scenario: dict) -> dict:
    """시각 차(NOS3 − 벽시계)와, 같은 벽시계에서 42 위치(GPS ECEF)와 우리 궤도(INET·FDS) 위치의 차(km)."""
    if not samples:
        return {"ok": False, "why": "GPS 모의기에 유효한 42 자료가 없다(42가 아직 돌지 않는다)"}
    epoch = float(scenario["epoch"])
    offs = [nos - wall for wall, nos, _ in samples]
    errs = []
    for wall, _, ecef in samples:
        p = ot_sim.orbit_ecef(scenario, wall - epoch)
        errs.append(math.dist(p, ecef) / 1000)
    m = {"ok": True, "samples": len(samples), "offset_s": statistics.median(offs), "offset_spread_s": max(offs) - min(offs),
         "pos_err_km": statistics.median(errs), "pos_err_max_km": max(errs)}
    m["steady"] = m["offset_spread_s"] < STEADY_S
    m["text"] = (f"NOS3 시각 − 벽시계 {m['offset_s']:+.3f} s · 42 ↔ 우리 궤도(INET·FDS) 위치 차 {m['pos_err_km']:.2f} km"
                 f"(최대 {m['pos_err_max_km']:.2f}) · 표본 {m['samples']}개")
    return m


def learn(timing: dict, m: dict) -> str:
    """잰 시각 차(measure)로 time.json을 고친다(timing을 바꾼다). 화면에 보일 한 줄을 돌려준다.

    offset은 늘 고쳐 쓴다. delta(실행 → 첫 틱 지연, 다음 시작에 쓴다)는 고르게 잰 값으로만 배운다."""
    if not m.get("ok"):
        return "시각 차를 재지 못했다(" + m.get("why", "GPS 자료 없음") + "). 'nos3.sh sync'로 다시 본다"
    timing["offset"] = round(m["offset_s"], 4)
    if not m["steady"]:
        return m["text"] + f" — 아직 들쭉날쭉하다(편차 {m['offset_spread_s']:.2f} s): 보정값 delta는 그대로 둔다"
    timing["delta"] = round(min(1.0, max(0.0, timing.get("delta", 0.1) - m["offset_s"])), 3)
    return m["text"]


def ipc_ports(text: str) -> list[int]:
    """42가 SERVER로 여는(받아들이는) 소켓 포트: 모드가 TX·RX·TXRX인 것."""
    ports = []
    for body in re.split(r"\*{5,}[^\n]*\n", text)[1:]:
        mode = body.split("!")[0].strip()
        m = re.search(r"^(SERVER|CLIENT)\s+!.*\n\s*\S+\s+(\d+)\s+!", body, re.M)
        if mode in ("TX", "RX", "TXRX") and m and m.group(1) == "SERVER":
            ports.append(int(m.group(2)))
    return ports


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sims-xml")
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--start", type=float, required=True)
    p = sub.add_parser("inout")
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--scenario", type=Path, required=True)
    p.add_argument("--time", type=Path, required=True)
    p.add_argument("--cwn", type=Path, required=True)
    p.add_argument("--graphics", action="store_true")
    p = sub.add_parser("measure")
    p.add_argument("--scenario", type=Path, required=True)
    p.add_argument("--text", action="store_true", help="JSON 대신 사람이 읽는 한 줄")
    p = sub.add_parser("learn")
    p.add_argument("time", type=Path)
    p.add_argument("measured")
    p = sub.add_parser("ipc-ports")
    p.add_argument("inp", type=Path)
    args = ap.parse_args()

    if args.cmd == "sims-xml":
        tmp = args.out.with_suffix(".tmp")
        tmp.write_text(sims_xml(args.src.read_text(encoding="utf-8"), args.start), encoding="utf-8")
        tmp.replace(args.out)
    elif args.cmd == "inout":
        timing = json.loads(args.time.read_text(encoding="utf-8"))
        scenario = json.loads(args.scenario.read_text(encoding="utf-8"))
        info = inout(args.src, args.out, scenario, timing, args.cwn, args.graphics)
        timing["epoch"] = info["epoch"]          # 42를 맞춘 epoch(follow가 이 값과 같으면 다시 띄우지 않는다)
        args.time.write_text(json.dumps(timing) + "\n", encoding="utf-8")
        print(json.dumps(info))
    elif args.cmd == "measure":
        m = measure(parse_gps(sys.stdin), json.loads(args.scenario.read_text(encoding="utf-8")))
        if args.text:
            print(m.get("text") or m["why"])
        else:
            print(json.dumps(m))
    elif args.cmd == "learn":
        timing = json.loads(args.time.read_text(encoding="utf-8"))
        try:
            m = json.loads(args.measured)
        except ValueError:
            m = {}
        line = learn(timing, m)
        args.time.write_text(json.dumps(timing) + "\n", encoding="utf-8")
        # 고르게 잰 값을 배웠으면 stdout, 못 쟀거나 아직 들쭉날쭉하면 stderr
        print(line, file=sys.stdout if m.get("ok") and m.get("steady") else sys.stderr)
    else:
        print(" ".join(map(str, ipc_ports(args.inp.read_text()))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

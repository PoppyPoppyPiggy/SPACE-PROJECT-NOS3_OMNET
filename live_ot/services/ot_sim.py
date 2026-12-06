#!/usr/bin/env python3
"""위성산업 OT·우주 장비 시뮬레이터(실제 컨테이너 안에서 실제 TCP로 통신한다).

역할(첫 인자)
  egse      OT&E 클러스터 L1 위성 시험장비(EGSE/SCOE). TCP 5001. CCSDS 원격명령(TC)을 받아 시험 대상 위성의 원격측정(TM)을 돌려준다
  ccs       OT&E 클러스터 L2 위성 시험 관제(CCS). 주기적으로 EGSE에 TC를 보내고 TM을 받는다. 시험 결과를 시험 업무 서버(L3)에 올린다
  plc       OT&E 클러스터 L1 열진공 챔버 PLC. Modbus/TCP 502. 챔버 압력·온도·슈라우드 온도를 레지스터로 제공한다
  scada     OT&E 클러스터 L2 시설 SCADA. PLC 레지스터를 주기적으로 읽는다(Modbus 기능 3)
  fep       임무 운용 L1 지상국 전단처리기. TCP 5100. 위성으로 가는 TC를 받아 위성 TM(궤도·전력)을 돌려준다
  mcs       임무 운용 L2 임무관제. 주기적으로 FEP에 TC를 보내고, 운용 업무 서버(L3)에서 승인 형상을 조회한다
  acu       임무 운용 L1 안테나 제어기. TCP 5200. 지향각 명령을 받아 추적 상태를 돌려준다
  fds       임무 운용 L2 비행역학. 위성 궤도에서 계산한 지향각을 ACU에 보낸다(1초마다). 위성이 지평선 아래면 다음 AOS 방향에 미리 둔다
  sat       임무 운용 L0 위성 본체(탑재 컴퓨터). UDP 8010으로 TC를 받아 TM으로 답하고, 1초마다 비컨(TM)을 FEP:8011로 보낸다
  probe     흐름 판정용 한 번 요청: probe <http|ccsds|modbus|acu|udptc|udpping|tcp> <host> <port> [이름]

손으로 쓰는 명령(웹 콘솔 셸에서, python3 /sim/ot_sim.py <명령> …)
  tc HOST PORT CMD [CMD …]   CCSDS TC를 보내고 받은 TM을 보인다. EGSE 5001, FEP 5100. 예: tc 10.20.10.10 5001 HK_REQ PWR_ON
  regs HOST [START] [COUNT]  챔버 PLC 레지스터를 읽어 압력·온도로 풀어 보인다(Modbus 기능 3, 502)
  point HOST AZ EL           안테나 지향 명령(ACU 5200). 앙각 5° 넘으면 TRACK, 아니면 STOW
  http HOST [PATH]           업무 서버 443 HTTP GET
  send HOST PORT TEXT        TCP로 글자를 보내고 답을 보인다(포트 아무거나)
  listen PORT                TCP 수신기. 받은 바이트 수와 앞부분을 보이고 "ok <바이트>"로 답한다
  pass                       지금 위성의 앙각·방위·거리와 다음 AOS(시나리오 파일 기준)
  udptc HOST PORT [CMD]      UDP로 CCSDS TC를 보내고 TM 답을 3초 기다린다(우주 링크: FEP → 위성 8010)
  udpping HOST PORT [ID]     UDP로 PING을 보내고 PONG을 기다린다(위성 → FEP 8011)
  bias DEG                   비행역학(FDS)의 지향 방위에 오차를 넣는다(0이면 끈다). FDS 셸에서 쓴다

우주 구간: FEP에 SAT(위성 주소)가 있으면 FEP는 받은 TC를 UDP로 위성에 중계하고(우주 링크), 위성 TM을 관제에 돌려준다.
위성이 안 보이거나 안테나가 빗나가면 TM 대신 {"link": "LOS"}를 돌려준다. 궤도·지상국 위치는 시나리오 파일
(SCENARIO, 기본 /run/dtwin/scenario.json)에서 읽는다. 같은 식을 INET DtOrbitMobility(model/src/OrbitMath.h)가 쓴다.

CCSDS 형식: 우주 패킷 1차 헤더 6바이트(버전·형식·APID·순서번호·데이터 길이) + JSON 데이터 필드.
값은 시간에 따라 변한다(챔버 감압·온도 순환, 궤도 진행, 배터리 충방전). 실제 장비 사양을 흉내 낸 것이며 실측값이 아니다.
"""
from __future__ import annotations

import json
import math
import os
import socket
import socketserver
import struct
import sys
import threading
import time
import urllib.request

T0 = time.time()
NODE = os.environ.get("NODE", "?")

# 포트
EGSE_PORT = 5001     # CCSDS(TCP)
FEP_PORT = 5100      # CCSDS(TCP)
PLC_PORT = 502       # Modbus/TCP
ACU_PORT = 5200      # 줄 명령(TCP)
HTTP_PORT = 443      # 업무 서버 HTTP 자리표시(TLS 없음)
SAT_TC_PORT = 8010   # 우주 링크 상향: FEP → 위성 TC(UDP)
FEP_TM_PORT = 8011   # 우주 링크 하향: 위성 → FEP TM·비컨(UDP)
SERVER_PORTS = {"egse": EGSE_PORT, "plc": PLC_PORT, "fep": FEP_PORT, "acu": ACU_PORT}

# CCSDS APID. 웹 콘솔(console/dissect.py)이 TM APID에 이름을 붙인다
APID_CCS_TC = 0x081       # CCS → EGSE
APID_MCS_TC = 0x0C1       # MCS → FEP
APID_MANUAL_TC = 0x0FE    # 손으로 쓰는 명령(tc, udptc)
APID_PROBE_TC = 0x0FF     # 흐름 프로브
APID_EGSE_TM = 0x101      # 시험 대상 위성 버스
APID_FEP_TM = 0x201       # 운용 위성 궤도·자세(FEP가 돌려준다)
APID_SAT_BEACON = 0x301   # 위성 비컨
APID_SAT_TM = 0x302       # 위성이 TC에 답한 TM

CLIENT_TIMEOUT_S = 8      # 장비 클라이언트의 접속·응답 대기
ACU_TRACK_MIN_EL = 5      # 이보다 높은 앙각 명령이면 ACU가 TRACK, 아니면 STOW


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} [{NODE}] {msg}", flush=True)


# ---------------------------------------------------------------- CCSDS 우주 패킷

def ccsds_pack(apid: int, is_tc: bool, seq: int, data: dict) -> bytes:
    """1차 헤더 6바이트 + JSON 데이터 필드. 헤더의 데이터 길이 칸은 (데이터 바이트 수 − 1)이다."""
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    # 첫 워드: 버전 0(3비트) · 형식(TC 1, TM 0) · 2차 헤더 없음 · APID(11비트)
    word1 = (0 << 13) | ((1 if is_tc else 0) << 12) | (0 << 11) | (apid & 0x7FF)
    # 둘째 워드: 분할 표시 0b11(분할 없음) · 순서번호(14비트)
    word2 = (0b11 << 14) | (seq & 0x3FFF)
    return struct.pack("!HHH", word1, word2, len(body) - 1) + body


def _ccsds_meta(word1: int, word2: int) -> dict:
    return {"type": "TC" if (word1 >> 12) & 1 else "TM", "apid": word1 & 0x7FF, "seq": word2 & 0x3FFF}


def recv_exact(sock: socket.socket, n: int) -> bytes | None:
    """정확히 n바이트. 그 전에 연결이 닫히면 None."""
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def ccsds_read(sock: socket.socket) -> tuple[dict, dict] | None:
    """TCP 스트림에서 패킷 하나: (헤더 정보, 데이터). 연결이 닫히면 None."""
    hdr = recv_exact(sock, 6)
    if not hdr:
        return None
    word1, word2, length = struct.unpack("!HHH", hdr)
    body = recv_exact(sock, length + 1)
    if body is None:
        return None
    return _ccsds_meta(word1, word2), json.loads(body.decode())


def ccsds_unpack(data: bytes) -> tuple[dict, dict] | None:
    """UDP 데이터그램 하나: (헤더 정보, 데이터). 짧거나 데이터가 JSON이 아니면 None."""
    if len(data) < 7:
        return None
    word1, word2, length = struct.unpack("!HHH", data[:6])
    try:
        body = json.loads(data[6:7 + length].decode())
    except ValueError:
        return None
    return _ccsds_meta(word1, word2), body


# ---------------------------------------------------------------- 시간에 따라 변하는 상태

def uptime() -> float:
    """이 프로세스가 시작한 뒤 지난 초. 모의값(전압·궤도·챔버)의 시간축이다."""
    return time.time() - T0


def satellite_bus() -> dict:
    """시험 대상 위성(OT&E 클러스터 EGSE에 연결된 위성 본체) 전원·열 상태."""
    s = uptime()
    return {"bus_v": round(28.0 + 0.3 * math.sin(s / 7), 2),
            "batt_soc": round(80 + 15 * math.sin(s / 120), 1),
            "obc_temp_c": round(22 + 3 * math.sin(s / 45), 1),
            "mode": "TEST" if int(s / 60) % 2 else "SAFE"}


def demo_orbit() -> dict:
    """시나리오 파일이 없을 때 쓰는 운용 위성 궤도·전력 모의값. 저궤도 약 95분 주기를 빠르게(10분에 한 바퀴) 돌린다."""
    s = uptime()
    phase = (s / 600) * 2 * math.pi
    return {"lat": round(97.5 * math.sin(phase) * 0.9, 2),
            "lon": round(((s * 0.6) % 360) - 180, 2),
            "alt_km": round(525 + 3 * math.sin(phase * 2), 1),
            "batt_v": round(30 + 1.2 * math.sin(phase), 2),
            "eclipse": math.sin(phase) < -0.3}


def chamber() -> dict:
    """열진공 챔버: 감압(로그 감소)과 온도 순환(15분 주기, -40 ↔ +70 °C)."""
    s = uptime()
    cycle = s % 900
    pressure = max(1e-5, 1013 * math.exp(-s / 90))
    temp = 20 + 50 * math.sin(cycle / 900 * 2 * math.pi) - (10 if cycle > 450 else 0)
    return {"pressure_mbar": pressure, "temp_c": temp, "shroud_c": temp - 15, "pump": 1 if pressure > 1e-4 else 2}


# ---------------------------------------------------------------- 챔버 PLC 레지스터(Modbus 기능 3)
# 0 압력 로그 눈금: (log10(mbar) + 6) × 1000 → 1e-6 ~ 1e4 mbar를 0 ~ 10000으로
# 1 챔버 온도, 2 슈라우드 온도: (°C + 100) × 10
# 3 진공 펌프(1 러핑, 2 고진공), 4 PLC 시각(초, 16비트), 5 예비

MODBUS_READ_REGS = 3   # 기능 코드: 보유 레지스터 읽기


def mbar_to_reg(mbar: float) -> int:
    return int((math.log10(mbar) + 6) * 1000)


def reg_to_mbar(v: int) -> float:
    return 10 ** (v / 1000 - 6)


def celsius_to_reg(c: float) -> int:
    return int((c + 100) * 10)


def reg_to_celsius(v: int) -> float:
    return v / 10 - 100


def chamber_registers() -> list[int]:
    c = chamber()
    return [mbar_to_reg(c["pressure_mbar"]), celsius_to_reg(c["temp_c"]), celsius_to_reg(c["shroud_c"]),
            c["pump"], int(uptime()) & 0xFFFF, 0]


PLC_REGS = [("챔버 압력", lambda v: f"{reg_to_mbar(v):.2e} mbar"),
            ("챔버 온도", lambda v: f"{reg_to_celsius(v):.1f} °C"),
            ("슈라우드 온도", lambda v: f"{reg_to_celsius(v):.1f} °C"),
            ("진공 펌프", lambda v: {1: "러핑", 2: "고진공"}.get(v, str(v))),
            ("PLC 시각", str),
            ("예비", str)]


# ---------------------------------------------------------------- 우주 구간: 궤도(INET OrbitMath.h와 같은 식)

R_E = 6378137.0         # 지구 반지름 m(구형 지구)
MU_E = 3.986004418e14   # 지구 중력 상수 m³/s²
W_E = 7.2921159e-5      # 지구 자전 각속도 rad/s
SCENARIO = os.environ.get("SCENARIO", "/run/dtwin/scenario.json")
BIAS_FILE = "/tmp/fds_bias"   # FDS 지향 방위 오차(bias 명령이 쓴다)
DEFAULT_MASK_DEG = 5          # 시나리오에 차폐각이 없을 때
AOS_STEP_S = 10               # 다음 AOS를 찾는 간격
AOS_SEARCH_S = 3 * 3600       # 다음 AOS를 찾는 범위


def load_scenario() -> dict | None:
    try:
        with open(SCENARIO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def scenario_time(sc: dict) -> float:
    """지금(벽시계)의 시나리오 시각 s = 벽시계 − epoch."""
    return time.time() - float(sc["epoch"])


def horizon_mask(sc: dict) -> float:
    return sc.get("horizon_mask_deg", DEFAULT_MASK_DEG)


def orbit_ecef(sc: dict, tt: float) -> tuple[float, float, float]:
    """시나리오 시각 tt의 위성 위치(지구 고정 좌표, m). 원궤도, 섭동 없음."""
    o = sc["orbit"]
    a = R_E + o["altitude_km"] * 1000
    inc, raan = math.radians(o["inclination_deg"]), math.radians(o["raan_deg"])
    u = math.radians(o["arg_latitude0_deg"]) + math.sqrt(MU_E / a ** 3) * tt
    x = a * (math.cos(raan) * math.cos(u) - math.sin(raan) * math.sin(u) * math.cos(inc))
    y = a * (math.sin(raan) * math.cos(u) + math.cos(raan) * math.sin(u) * math.cos(inc))
    z = a * math.sin(u) * math.sin(inc)
    th = W_E * tt   # 지구 자전각
    return x * math.cos(th) + y * math.sin(th), -x * math.sin(th) + y * math.cos(th), z


def orbit_azel(sc: dict, tt: float) -> tuple[float, float, float]:
    """(방위 deg, 앙각 deg, 거리 m). 지상국 기준."""
    xe, ye, z = orbit_ecef(sc, tt)
    lat, lon = math.radians(sc["site"]["latitude_deg"]), math.radians(sc["site"]["longitude_deg"])
    cos_lat, sin_lat, cos_lon, sin_lon = math.cos(lat), math.sin(lat), math.cos(lon), math.sin(lon)
    dx, dy, dz = xe - R_E * cos_lat * cos_lon, ye - R_E * cos_lat * sin_lon, z - R_E * sin_lat
    east = -sin_lon * dx + cos_lon * dy
    north = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    up = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    azimuth = math.degrees(math.atan2(east, north)) % 360
    elevation = math.degrees(math.atan2(up, math.hypot(east, north)))
    return azimuth, elevation, math.sqrt(dx * dx + dy * dy + dz * dz)


def elevation_now(sc: dict) -> float:
    """지금(벽시계) 위성 앙각 deg. 지상국 기준."""
    return orbit_azel(sc, scenario_time(sc))[1]


def subpoint(sc: dict, tt: float) -> tuple[float, float]:
    """위성 직하점(위도 deg, 경도 deg)."""
    x, y, z = orbit_ecef(sc, tt)
    return math.degrees(math.asin(z / math.sqrt(x * x + y * y + z * z))), math.degrees(math.atan2(y, x))


def next_aos(sc: dict, tt: float, mask: float) -> tuple[float, float] | None:
    """tt 뒤 처음 앙각이 mask를 넘는 시각과 그때 방위. 3시간 안에 없으면 None."""
    prev = orbit_azel(sc, tt)[1]
    for k in range(1, AOS_SEARCH_S // AOS_STEP_S + 1):
        t_k = tt + AOS_STEP_S * k
        az, el, _ = orbit_azel(sc, t_k)
        if prev < mask <= el:
            return t_k, az
        prev = el
    return None


# ---------------------------------------------------------------- 우주 구간: 위성 본체와 FEP 우주 링크

def sat_state(sc: dict | None) -> dict:
    """위성 TM: 시나리오가 있으면 그 궤도의 직하점, 없으면 모의 궤도."""
    if sc:
        lat, lon = subpoint(sc, scenario_time(sc))
        return {"lat": round(lat, 2), "lon": round(lon, 2), "alt_km": sc["orbit"]["altitude_km"],
                "batt_v": round(30 + 1.2 * math.sin(uptime() / 300), 2), "mode": "NOMINAL"}
    return demo_orbit()


def sat_main(env: dict) -> None:
    """위성 본체: TC(UDP 8010) → TM을 보낸 쪽으로. 비컨은 1초마다 FEP:8011로."""
    fep = (env["FEP"], FEP_TM_PORT)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", SAT_TC_PORT))
    log(f"위성 본체 시작: TC 수신 UDP {SAT_TC_PORT}, 비컨 → {fep[0]}:{fep[1]}")

    def beacon():
        n = 0
        while True:
            n += 1
            tm = sat_state(load_scenario())
            tm["beacon"] = n
            try:
                s.sendto(ccsds_pack(APID_SAT_BEACON, False, n & 0x3FFF, tm), fep)
            except OSError as e:
                log(f"비컨 송신 실패: {e}")
            time.sleep(1)
    threading.Thread(target=beacon, daemon=True).start()
    while True:
        data, peer = s.recvfrom(65535)
        m = ccsds_unpack(data)
        if not m:
            log(f"해석할 수 없는 데이터그램 {len(data)} B from {peer[0]}:{peer[1]}")
            continue
        meta, tc = m
        tm = sat_state(load_scenario())
        tm.update(ack=tc.get("cmd"), tc_seq=meta["seq"])
        try:
            s.sendto(ccsds_pack(APID_SAT_TM, False, meta["seq"], tm), peer)
            log(f"TC {tc.get('cmd')} from {peer[0]}:{peer[1]} → TM")
        except OSError as e:
            log(f"TC {tc.get('cmd')} from {peer[0]}:{peer[1]} → TM 송신 실패: {e}")


BEACON_WINDOW_S = 10   # 비컨 수를 세는 구간(LINK_STATUS의 beacons_10s)
LOS_AFTER_S = 3        # 비컨이 이만큼 없으면 LOS


class FepLink:
    """지상국 전단처리기의 우주 링크: TC를 UDP로 위성에 보내고, TM·비컨을 UDP 8011로 받는다."""

    def __init__(self, sat_ip: str):
        self.sat = (sat_ip, SAT_TC_PORT)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", FEP_TM_PORT))
        self.pending: dict[int, list] = {}   # TC 순서번호 → [도착 알림(Event), 받은 TM]
        self.lock = threading.Lock()
        self.beacons: list[float] = []       # 최근 비컨 도착 시각
        self.last_beacon = 0.0
        self.state = "LOS"
        threading.Thread(target=self._rx, daemon=True).start()
        threading.Thread(target=self._monitor, daemon=True).start()
        log(f"우주 링크: TC → 위성 {sat_ip}:{SAT_TC_PORT}, TM·비컨 ← UDP {FEP_TM_PORT}")

    def _rx(self):
        while True:
            data, peer = self.sock.recvfrom(65535)
            if data.startswith(b"PING"):
                self.sock.sendto(b"PONG" + data[4:], peer)
                continue
            m = ccsds_unpack(data)
            if not m:
                continue
            tm = m[1]
            now = time.time()
            if "beacon" in tm:
                with self.lock:
                    self.last_beacon = now
                    self.beacons = [x for x in self.beacons if now - x < BEACON_WINDOW_S] + [now]
                if self.state == "LOS":
                    self.state = "AOS"
                    log(f"AOS: 위성 신호 획득 (비컨 {tm['beacon']}, 위성 위치 {tm.get('lat')}, {tm.get('lon')})")
            if "tc_seq" in tm:
                with self.lock:
                    slot = self.pending.get(tm["tc_seq"])
                if slot:
                    slot[1] = tm
                    slot[0].set()

    def _monitor(self):
        """비컨이 끊기면 LOS로 바꾸고, AOS 동안은 10초마다 비컨 수를 기록한다."""
        n = 0
        while True:
            time.sleep(1)
            n += 1
            if self.state == "AOS" and time.time() - self.last_beacon > LOS_AFTER_S:
                self.state = "LOS"
                log("LOS: 위성 신호 상실 (비컨 3초 이상 없음)")
            if self.state == "AOS" and n % BEACON_WINDOW_S == 0:
                log(f"링크 AOS · 최근 10초 비컨 {self.status()['beacons_10s']}개")

    def status(self) -> dict:
        now = time.time()
        with self.lock:
            return {"link": self.state, "beacons_10s": sum(1 for x in self.beacons if now - x < BEACON_WINDOW_S),
                    "last_beacon_age_s": round(now - self.last_beacon, 1) if self.last_beacon else None}

    def relay(self, apid: int, seq: int, tc: dict, timeout: float = 2.5) -> dict | None:
        """TC를 위성에 보내고 같은 순서번호의 TM을 timeout 동안 기다린다. 안 오면 None."""
        slot = [threading.Event(), None]
        with self.lock:
            self.pending[seq] = slot
        try:
            self.sock.sendto(ccsds_pack(apid, True, seq, tc), self.sat)
            slot[0].wait(timeout)
            return slot[1]
        finally:
            with self.lock:
                self.pending.pop(seq, None)


FEP_LINK: FepLink | None = None   # fep 역할이고 SAT가 있을 때 main()이 만든다


def antenna_command(az: float, el: float) -> str:
    """ACU가 받은 지향각을 INET 지상국 안테나(ANTENNA=ip:port, UDP)에도 보낸다. 답의 err(위성 방향 오차)를 돌려준다."""
    target = os.environ.get("ANTENNA")
    if not target:
        return f"0.0{int(uptime()) % 9}"
    host, port = target.rsplit(":", 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.settimeout(0.5)
        try:
            u.sendto(f"POINT {az:.2f} {el:.2f}".encode(), (host, int(port)))
            reply = u.recv(256).decode(errors="replace")
            return reply.split("err=")[1].split()[0] if "err=" in reply else "?"
        except (OSError, IndexError):
            return "?"


# ---------------------------------------------------------------- 서버

class Handler(socketserver.BaseRequestHandler):
    """TCP 장비 서버 연결 하나. egse·fep는 CCSDS, plc는 Modbus/TCP, acu는 줄 명령. 역할은 serve()가 정한다."""
    role = ""

    def handle(self):
        sock = self.request
        sock.settimeout(30)
        peer = self.client_address[0]
        try:
            if self.role in ("egse", "fep"):
                self._serve_ccsds(sock, peer)
            elif self.role == "plc":
                self._serve_modbus(sock)
            elif self.role == "acu":
                self._serve_acu(sock, peer)
        except (OSError, ValueError, json.JSONDecodeError) as e:
            log(f"연결 종료 {peer}: {e}")

    def _serve_ccsds(self, sock: socket.socket, peer: str) -> None:
        while (msg := ccsds_read(sock)) is not None:
            meta, tc = msg
            if self.role == "fep" and FEP_LINK is not None:
                # 지상국: 우주 링크로 위성에 중계한다. 위성 TM이 안 오면 LOS를 알린다
                if tc.get("cmd") == "LINK_STATUS":
                    tm = FEP_LINK.status()
                else:
                    tm = FEP_LINK.relay(meta["apid"], meta["seq"], tc) or {"link": "LOS"}
                tm.update(ack=tc.get("cmd"), tc_seq=meta["seq"])
                sock.sendall(ccsds_pack(APID_FEP_TM, False, meta["seq"], tm))
                result = "LOS" if tm.get("link") == "LOS" else "TM"
                log(f"TC {tc.get('cmd')} from {peer} → 위성 → {result}")
                continue
            if self.role == "egse":
                tm, apid = satellite_bus(), APID_EGSE_TM
            else:
                tm, apid = demo_orbit(), APID_FEP_TM
            tm.update(ack=tc.get("cmd"), tc_seq=meta["seq"])
            sock.sendall(ccsds_pack(apid, False, meta["seq"], tm))
            log(f"TC {tc.get('cmd')} from {peer} → TM {tm}")

    def _serve_modbus(self, sock: socket.socket) -> None:
        while (hdr := recv_exact(sock, 7)) is not None:
            tid, _, length, unit = struct.unpack("!HHHB", hdr)   # MBAP 머리: 트랜잭션·프로토콜·길이·장치
            pdu = recv_exact(sock, length - 1)
            fc = pdu[0]
            if fc == MODBUS_READ_REGS:
                start, qty = struct.unpack("!HH", pdu[1:5])
                vals = (chamber_registers() + [0] * 16)[start:start + qty]
                resp = bytes([MODBUS_READ_REGS, 2 * len(vals)]) + struct.pack(f"!{len(vals)}H", *vals)
            else:
                resp = bytes([fc | 0x80, 1])   # 예외 응답 1: 지원하지 않는 기능
            sock.sendall(struct.pack("!HHHB", tid, 0, len(resp) + 1, unit) + resp)

    def _serve_acu(self, sock: socket.socket, peer: str) -> None:
        f = sock.makefile("rwb")
        for line in f:
            parts = line.decode().split()
            if len(parts) >= 3 and parts[0] == "POINT":
                az, el = float(parts[1]), float(parts[2])
                state = "TRACK" if el > ACU_TRACK_MIN_EL else "STOW"
                err = antenna_command(az, el)
                f.write(f"ACU {state} az={az:.2f} el={el:.2f} err={err}\n".encode())
                f.flush()
                log(f"POINT {az:.1f}/{el:.1f} from {peer} → {state}")


def serve(role: str, port: int) -> None:
    Handler.role = role
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("0.0.0.0", port), Handler) as srv:
        log(f"{role} 서버 시작 :{port}")
        srv.serve_forever()


# ---------------------------------------------------------------- 클라이언트

def ccsds_session(host: str, port: int, cmds: list[str], apid: int) -> list[dict]:
    """TCP 접속 하나로 TC를 차례로 보내고 TM 데이터를 모은다. 연결이 끊기면 그때까지 받은 것만."""
    out = []
    with socket.create_connection((host, port), timeout=CLIENT_TIMEOUT_S) as s:
        s.settimeout(CLIENT_TIMEOUT_S)
        for i, cmd in enumerate(cmds):
            seq = int(uptime() * 10 + i) & 0x3FFF
            s.sendall(ccsds_pack(apid, True, seq, {"cmd": cmd, "src": NODE}))
            msg = ccsds_read(s)
            if msg is None:
                break
            out.append(msg[1])
    return out


def modbus_read(host: str, port: int = PLC_PORT, start: int = 0, count: int = 6) -> list[int]:
    """보유 레지스터 읽기(기능 3) 한 번. 장치 번호 1."""
    with socket.create_connection((host, port), timeout=CLIENT_TIMEOUT_S) as s:
        s.settimeout(CLIENT_TIMEOUT_S)
        tid = int(uptime()) & 0xFFFF
        s.sendall(struct.pack("!HHHB", tid, 0, 6, 1) + struct.pack("!BHH", MODBUS_READ_REGS, start, count))
        hdr = recv_exact(s, 7)
        _, _, length, _ = struct.unpack("!HHHB", hdr)
        pdu = recv_exact(s, length - 1)
        n = pdu[1] // 2
        return list(struct.unpack(f"!{n}H", pdu[2:2 + 2 * n]))


def acu_point(host: str, port: int, az: float, el: float) -> str:
    with socket.create_connection((host, port), timeout=CLIENT_TIMEOUT_S) as s:
        s.settimeout(CLIENT_TIMEOUT_S)
        s.sendall(f"POINT {az:.2f} {el:.2f}\n".encode())
        return s.makefile("rb").readline().decode().strip()


def http_get(host: str, port: int, path: str) -> str:
    with urllib.request.urlopen(f"http://{host}:{port}{path}", timeout=CLIENT_TIMEOUT_S) as r:
        return r.read().decode(errors="replace")


def read_bias() -> float:
    """bias 명령으로 넣은 FDS 지향 방위 오차(deg). 없으면 0."""
    try:
        with open(BIAS_FILE) as f:
            return float(f.read().strip())
    except (OSError, ValueError):
        return 0.0


# 장비 클라이언트의 한 차례(n: 몇 번째 차례인지). client_loop가 PERIOD마다 부른다

def ccs_step(env: dict, n: int) -> None:
    """EGSE에 TC 두 개(5번째마다 PWR_ON). 3번째마다 시험 업무 서버에 보고(O1)."""
    tm = ccsds_session(env["EGSE"], EGSE_PORT, ["HK_REQ", "PWR_ON" if n % 5 == 0 else "TM_DUMP"], APID_CCS_TC)
    log(f"EGSE TM {tm}")
    if n % 3 == 0:
        log("시험 업무 서버 " + http_get(env["TEST_API"], HTTP_PORT, f"/O1?report={n}")[:60])


def scada_step(env: dict, n: int) -> None:
    """챔버 PLC 레지스터를 읽어 압력·온도로 기록한다."""
    regs = modbus_read(env["PLC"])
    log(f"챔버 압력 {reg_to_mbar(regs[0]):.2e} mbar, 온도 {reg_to_celsius(regs[1]):.1f} °C, "
        f"슈라우드 {reg_to_celsius(regs[2]):.1f} °C, 펌프 {regs[3]}")


def mcs_step(env: dict, n: int) -> None:
    """FEP에 TC 두 개. 4번째마다 운용 업무 서버에서 승인 형상 조회(O4)."""
    tm = ccsds_session(env["FEP"], FEP_PORT, ["PING", "ADCS_STATUS"], APID_MCS_TC)
    if tm and all(x.get("link") == "LOS" for x in tm):
        log("위성 링크 없음(LOS): FEP가 위성 TM을 받지 못했다")
    else:
        log(f"위성 TM {tm}")
    if n % 4 == 0:
        log("운용 업무 서버 " + http_get(env["OPS_API"], HTTP_PORT, f"/O4?config={n}")[:60])


def fds_step(env: dict, n: int) -> None:
    """ACU에 지향각을 보낸다: 위성이 보이면 위성 방향(+ 오차 주입), 지평선 아래면 다음 AOS 방향, 패스가 없으면 천정."""
    sc = load_scenario()
    if not sc:
        # 시나리오 파일이 없으면 모의 궤도로 대강 지향한다
        o = demo_orbit()
        az = (o["lon"] + 180) % 360
        el = max(-5.0, 60 * math.cos(math.radians(o["lat"])) - 20)
        log("ACU " + acu_point(env["ACU"], ACU_PORT, az, el))
        return
    tt = scenario_time(sc)
    az, el, rng = orbit_azel(sc, tt)
    if el >= 0:
        bias = read_bias()
        note = f"위성 앙각 {el:.1f}° 방위 {az:.1f}° 거리 {rng / 1000:.0f} km"
        if bias:
            note += f" · 방위 오차 주입 {bias:+.1f}°"
        az = (az + bias) % 360
    else:
        nxt = next_aos(sc, tt, horizon_mask(sc))
        if nxt:
            az, el = nxt[1], horizon_mask(sc)
            note = f"위성 지평선 아래 · 다음 AOS {nxt[0] - tt:.0f} s 뒤 방위 {az:.0f}°에 대기"
        else:
            az, el, note = 0.0, 90.0, "다음 패스 없음 · 천정 대기"
    log(f"{note} → " + acu_point(env["ACU"], ACU_PORT, az, el))


CLIENT_STEPS = {"ccs": ccs_step, "scada": scada_step, "mcs": mcs_step, "fds": fds_step}


def client_loop(role: str, env: dict) -> None:
    """역할의 한 차례를 PERIOD(기본 3 s)마다 되풀이한다. 통신이 실패해도 다음 차례에 다시 한다."""
    step = CLIENT_STEPS[role]
    n = 0
    while True:
        n += 1
        try:
            step(env, n)
        except OSError as e:
            log(f"통신 실패: {e}")
        time.sleep(float(env.get("PERIOD", "3")))


def probe(kind: str, host: str, port: int, name: str = "") -> int:
    """흐름 판정용 한 번 요청. 성공하면 결과를 출력하고 0을 돌려준다."""
    try:
        if kind == "http":
            print(http_get(host, port, f"/{name}")[:120])
        elif kind == "ccsds":
            print(json.dumps(ccsds_session(host, port, [f"PROBE_{name}"], APID_PROBE_TC), ensure_ascii=False)[:200])
        elif kind == "modbus":
            print("registers", modbus_read(host, port))
        elif kind == "acu":
            # 흐름 프로브가 운용 중인 안테나를 엉뚱한 곳으로 돌리지 않게, 위성이 보이면 지금 위성 방향을 지향한다
            # (고정값 120°/30°로 보냈더니 바로 뒤 우주 링크 판정(S1)의 TC가 빔 밖으로 나가 사라졌다)
            sc = load_scenario()
            az, el = 120.0, 30.0
            if sc:
                sat_az, sat_el, _ = orbit_azel(sc, scenario_time(sc))
                if sat_el >= 0:
                    az, el = sat_az, sat_el
            print(acu_point(host, port, az, el))
        elif kind == "udptc":
            return manual("udptc", [host, str(port), f"PROBE_{name}"])
        elif kind == "udpping":
            return manual("udpping", [host, str(port), name])
        else:
            with socket.create_connection((host, port), timeout=6):
                print("tcp-ok")
        return 0
    except OSError as e:
        print(f"실패: {e}")
        return 1


# ---------------------------------------------------------------- 손으로 쓰는 명령(a: 명령 뒤 인자)

def manual_tc(a: list[str]) -> int:
    host, port, cmds = a[0], int(a[1]), a[2:] or ["HK_REQ"]
    for c, tm in zip(cmds, ccsds_session(host, port, cmds, APID_MANUAL_TC)):
        print(f"TC {c} → TM {json.dumps(tm, ensure_ascii=False)}")
    return 0


def manual_regs(a: list[str]) -> int:
    host = a[0]
    start = int(a[1]) if len(a) > 1 else 0
    count = int(a[2]) if len(a) > 2 else 6
    for i, v in enumerate(modbus_read(host, PLC_PORT, start, count), start):
        name, fmt = PLC_REGS[i] if i < len(PLC_REGS) else (f"레지스터 {i}", str)
        print(f"[{i}] {name:<8} {v:>6} → {fmt(v)}")
    return 0


def manual_point(a: list[str]) -> int:
    print(acu_point(a[0], ACU_PORT, float(a[1]), float(a[2])))
    return 0


def manual_http(a: list[str]) -> int:
    print(http_get(a[0], HTTP_PORT, a[1] if len(a) > 1 else "/manual"))
    return 0


def manual_send(a: list[str]) -> int:
    host, port, text = a[0], int(a[1]), " ".join(a[2:]) or "hello"
    payload = text.encode() + b"\n"
    with socket.create_connection((host, port), timeout=6) as s:
        s.sendall(payload)
        s.settimeout(3)
        try:
            data = s.recv(65536)
        except socket.timeout:
            data = b""
    print(f"보냄 {len(payload)} B · 받음 {len(data)} B: {data[:300].decode(errors='replace')!r}")
    return 0


def manual_listen(a: list[str]) -> int:
    srv = socket.create_server(("0.0.0.0", int(a[0])))
    print(f"TCP {a[0]} 수신 대기(Ctrl+C로 끝)", flush=True)
    while True:
        c, peer = srv.accept()
        with c:
            c.settimeout(5)
            buf = b""
            try:
                while chunk := c.recv(65536):
                    buf += chunk
                    if buf.endswith(b"\n") and len(buf) < 4096:
                        break
            except socket.timeout:
                pass
            print(f"{peer[0]}:{peer[1]} → {len(buf)} B: {buf[:80].decode(errors='replace')!r}", flush=True)
            c.sendall(f"ok {len(buf)}\n".encode())


def manual_pass(a: list[str]) -> int:
    sc = load_scenario()
    if not sc:
        print(f"시나리오 파일 없음: {SCENARIO}")
        return 1
    tt = scenario_time(sc)
    az, el, rng = orbit_azel(sc, tt)
    lat, lon = subpoint(sc, tt)
    print(f"시나리오 시각 {tt:.0f} s · 앙각 {el:.1f}° 방위 {az:.1f}° 거리 {rng / 1000:.0f} km · 위성 직하점 {lat:.2f}, {lon:.2f}")
    mask = horizon_mask(sc)
    if el < mask:
        nxt = next_aos(sc, tt, mask)
        if nxt:
            print(f"다음 AOS: {nxt[0] - tt:.0f} s 뒤, 방위 {nxt[1]:.0f}°")
    return 0


def manual_udptc(a: list[str]) -> int:
    host, port = a[0], int(a[1])
    cmd = a[2] if len(a) > 2 else "PING"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.settimeout(3)
        seq = int(time.time() * 10) & 0x3FFF
        u.sendto(ccsds_pack(APID_MANUAL_TC, True, seq, {"cmd": cmd, "src": NODE}), (host, port))
        m = ccsds_unpack(u.recv(65535))
    reply = json.dumps(m[1], ensure_ascii=False) if m else "(해석 불가)"
    print(f"TC {cmd} → TM {reply}")
    return 0


def manual_udpping(a: list[str]) -> int:
    host, port = a[0], int(a[1])
    ident = a[2] if len(a) > 2 else "1"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.settimeout(3)
        u.sendto(f"PING {ident}".encode(), (host, port))
        print(u.recv(256).decode(errors="replace"))
    return 0


def manual_bias(a: list[str]) -> int:
    v = float(a[0]) if a else 0.0
    if v:
        with open(BIAS_FILE, "w") as f:
            f.write(str(v))
        print(f"FDS 지향 방위 오차 {v:+.1f}° 주입(끄려면 bias 0)")
    else:
        if os.path.exists(BIAS_FILE):
            os.remove(BIAS_FILE)
        print("FDS 지향 오차 끔")
    return 0


def manual_nos3(a: list[str]) -> int:
    """nos3 <COSMOS 주소> <포트> '<COSMOS 명령>': 운용자 명령을 COSMOS 명령 중계(live_ot/nos3/gsw_relay.rb)로 보낸다.
    관제실에서 OMNeT++ 관제망을 지나 COSMOS로 가고, 거기서 CryptoLib → 우주 링크 → 위성으로 이어진다."""
    host, port, command = a[0], int(a[1]), " ".join(a[2:])
    if not command:
        raise ValueError("보낼 COSMOS 명령이 없다. 예: 'CFS_RADIO TO_NOOP'")
    with socket.create_connection((host, port), timeout=8) as s:
        s.sendall((command + "\n").encode())
        s.settimeout(15)
        reply = s.makefile(encoding="utf-8").readline().strip()
    try:
        r = json.loads(reply)
    except ValueError:
        print(f"실패: 중계가 알 수 없는 답을 했다: {reply!r}")
        return 1
    if r.get("ok"):
        print(f"보냄 {r.get('at', '')}: {r['sent']} (COSMOS → CryptoLib → 우주 링크 → 위성)")
        return 0
    print(f"거절됨: {r.get('error')}")
    return 1


# 링크 부문 시작 지점(비인가 송신국 뒤의 공격자 컨테이너 atk-link)이 쓰는 두 명령


def manual_inject(a: list[str]) -> int:
    """inject HOST PORT HEX: 엿들은 TC 프레임(16진)을 비인가 송신국(rogue-rf)을 거쳐 그대로 한 번 보낸다(재전송)."""
    host, port, frame = a[0], int(a[1]), bytes.fromhex(a[2])
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(frame, (host, port))
    print(f"TC 프레임 재전송 {len(frame)} B → {host}:{port}")
    return 0


def manual_jam(a: list[str]) -> int:
    """jam HOST PORT DUTY_PCT SECONDS | jam HOST PORT stop: 간섭 송신국(rogue-jam)의 DtJamApp에 명령을 보내고 답을 보인다."""
    host, port = a[0], int(a[1])
    text = "STOP" if a[2] == "stop" else f"JAM {float(a[2]):g} {float(a[3]):g}"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(3)
        s.sendto(text.encode() + b"\n", (host, port))
        try:
            data, _ = s.recvfrom(512)
        except socket.timeout:
            print(f"{text} → 답 없음")
            return 1
    print(f"{text} → {data.decode(errors='replace').strip()}")
    return 0 if b"ERR" not in data else 1


MANUAL_COMMANDS = {"tc": manual_tc, "regs": manual_regs, "point": manual_point, "http": manual_http,
                   "send": manual_send, "listen": manual_listen, "pass": manual_pass, "udptc": manual_udptc,
                   "udpping": manual_udpping, "bias": manual_bias, "nos3": manual_nos3,
                   "inject": manual_inject, "jam": manual_jam}


def manual(cmd: str, a: list[str]) -> int:
    """손으로 쓰는 명령. 실패하면 이유를 보이고 1을 돌려준다(방화벽에 막히면 보통 timed out)."""
    run = MANUAL_COMMANDS.get(cmd)
    if run is None:
        return 2
    try:
        return run(a)
    except (OSError, IndexError, ValueError) as e:
        print(f"실패: {e}")
        return 1


def main() -> int:
    global FEP_LINK
    role = sys.argv[1] if len(sys.argv) > 1 else ""
    if role in MANUAL_COMMANDS:
        return manual(role, sys.argv[2:])
    if role == "sat":
        sat_main(dict(os.environ))
    elif role in SERVER_PORTS:
        if role == "fep" and os.environ.get("SAT"):
            FEP_LINK = FepLink(os.environ["SAT"])
        serve(role, SERVER_PORTS[role])
    elif role in CLIENT_STEPS:
        client_loop(role, dict(os.environ))
    elif role == "probe":
        return probe(sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5] if len(sys.argv) > 5 else "")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

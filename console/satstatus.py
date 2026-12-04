"""위성 상태: NOS3 텔레메트리의 마지막 값을 일반 사용자가 읽을 수 있는 값으로 바꾼다.

입력은 LinkMonitor.latest()(MID별 마지막 원본)와 decode(mid, data) → {필드 이름: 글자}다.
단위 변환은 NOS3 COSMOS 정의(READ_CONVERSION)를 따른다. 예: 전원 전압 = 원값 × 0.001 V,
온도 = 원값 × 0.01 − 60 °C (gsw/cosmos/COMPONENTS/GENERIC_EPS/cmd_tlm/GENERIC_EPS_TLM.txt).
값이 없는 칸은 만들지 않는다. 화면은 빈 묶음에 "아직 받은 값 없음"을 쓴다.

Trends는 LinkMonitor.tm_log(COSMOS에 닿은 텔레메트리 원본)를 번호 순으로 한 번씩 읽어 시간 흐름을 모은다:
전원·온도 추이, 위성이 받아들이거나 거절한 명령 수, GPS 자취, 텔레메트리가 이어서 들어온 구간(패스).
"""
from __future__ import annotations

import collections
import math
from typing import Callable

Decode = Callable[[int, bytes], dict]

RAIL_TOLERANCE = 0.05   # 전원선(3.3·5·12 V)이 공칭값에서 이 비율 안이면 정상

# 앱 하우스키핑 패킷의 명령 수 필드. cFS 앱마다 이름이 다르다(CI·TO: CMDCOUNTER/ERRCOUNTER, NOS3 부품 앱: CMD_COUNT/CMD_ERR_COUNT …).
# ES_CMDCOUNTER처럼 앞에 붙은 이름은 다른 패킷의 요약이라 세지 않는다(두 번 센다).
# 받아들인 수는 지상 명령의 증거로 쓰지 않는다: 자세 제어(ADCS) 앱은 위성 안 스케줄러가 보내는 명령도 세어
# 하우스키핑마다 5씩 늘어난다(2026-11-19 실행 기록). 거절한 수는 스스로 늘지 않았다
CMD_OK_FIELDS = ("CMDCOUNTER", "CMD_COUNT", "CMDCOUNT", "COMMANDCOUNTER", "COMMANDCNT", "COMMANDCOUNT", "CMDCTR",
                 "VALIDCMDCNTR", "CMDACCEPTEDCOUNTER")
CMD_ERR_FIELDS = ("ERRCOUNTER", "CMD_ERR_COUNT", "CMDERRCOUNT", "CMDERRCOUNTER", "COMMANDERRCOUNTER", "CMDERRCNT",
                  "CMDERRCTR", "INVALIDCMDCNTR", "CMDREJECTEDCOUNTER", "COMMANDERRORCOUNT")

MODES = {1: ("안전 모드", "warn", "이상 발생 후 필수 기능만 수행하며 지상 명령을 대기하는 상태"),
         2: ("안전 모드(재부팅 후)", "warn", "필수 기능만 수행하며 지상 명령을 대기하는 상태"),
         3: ("임무 수행", "ok", "임무(관측 등)를 정상 수행하는 상태"),
         4: ("임무 수행(재부팅 후)", "ok", "임무(관측 등)를 계속 수행하는 상태")}

GROUPS = [("mode", "운용 모드", "비행 소프트웨어가 보고한 운용 모드"),
          ("power", "전력(EPS)", "배터리·태양전지·전원 버스"),
          ("position", "위치(GPS)", "GPS 수신기 보고값"),
          ("attitude", "자세(ADCS)", "각속도와 자세 센서·구동기 상태"),
          ("comms", "통신", "명령 수신과 텔레메트리 송신"),
          ("computer", "탑재 컴퓨터", "비행 소프트웨어(cFS) 시각과 버전")]


def _num(fields: dict, key: str) -> float | None:
    try:
        return float(fields[key])
    except (KeyError, TypeError, ValueError):
        return None


def volts(raw: float) -> float:
    return raw * 0.001


def celsius(raw: float) -> float:
    return raw * 0.01 - 60


def command_counts(fields: dict) -> tuple[int, int] | None:
    """앱 하우스키핑 패킷 하나의 (받아들인 명령, 거절한 명령). 명령 수 칸이 없는 패킷이면 None."""
    ok = next((_num(fields, k) for k in CMD_OK_FIELDS if k in fields), None)
    if ok is None:
        return None
    err = next((_num(fields, k) for k in CMD_ERR_FIELDS if k in fields), None)
    return int(ok), int(err or 0)


def _duration(sec: float) -> str:
    s = int(sec)
    h, m, s = s // 3600, s % 3600 // 60, s % 60
    if h:
        return f"{h}시간 {m}분 {s}초"
    return f"{m}분 {s}초" if m else f"{s}초"


def _find(latest: dict, suffix: str) -> tuple[int, dict] | None:
    """패킷 이름이 suffix로 끝나는 텔레메트리."""
    for mid, r in latest.items():
        if r["name"].endswith(suffix):
            return mid, r
    return None


def build(latest: dict[int, dict], decode: Decode) -> dict:
    """{"received", "groups": [{key, title, about, readings: [{label, value, state, note, age}]}], "gps",
    "mode": 머리 줄용 운용 모드 요약 | None, "tm_enabled": 텔레메트리 송신 켜짐 | None(아직 모름)}."""
    groups = {key: {"key": key, "title": title, "about": about, "readings": []} for key, title, about in GROUPS}
    decoded: dict[int, tuple[dict, float]] = {}
    for mid, r in latest.items():
        try:
            decoded[mid] = (decode(mid, r["data"]) or {}, r["age"])
        except Exception:   # 정의와 맞지 않는 패킷이면 그 칸만 뺀다
            pass

    def fields(suffix: str) -> tuple[dict, float] | None:
        hit = _find(latest, suffix)
        return decoded.get(hit[0]) if hit else None

    def add(group: str, label: str, value: str, age: float, state: str = "", note: str = "") -> None:
        groups[group]["readings"].append({"label": label, "value": value, "state": state, "note": note, "age": age})

    # 운용 모드
    summary = None
    if (hit := fields("MGR_HK_TLM")):
        f, age = hit
        mode, boots, anom = _num(f, "SPACECRAFT_MODE"), _num(f, "BOOT_COUNTER"), _num(f, "ANOM_REBOOT_COUNTER")
        if mode is not None:
            name, state, note = MODES.get(int(mode), (f"알 수 없음({int(mode)})", "warn", ""))
            add("mode", "운용 모드", name, age, state, note)
            summary = {"name": name, "state": state, "note": note, "age": age,
                       "boots": None if boots is None else int(boots), "anom": None if anom is None else int(anom)}
        if boots is not None:
            add("mode", "부팅 횟수", f"{int(boots)}회", age)
        if anom is not None:
            add("mode", "비정상 재부팅", f"{int(anom)}회", age, "warn" if anom else "ok",
                "이상으로 자동 재부팅한 횟수")

    # 전원
    if (hit := fields("GENERIC_EPS_HK_TLM")):
        f, age = hit
        if (v := _num(f, "RAW_BATTERY_VOLTAGE")) is not None:
            add("power", "배터리 전압", f"{volts(v):.1f} V", age, note="식 구간에서 내려가고 일조 구간에서 충전된다")
        if (v := _num(f, "RAW_BATTERY_TEMPERATURE")) is not None:
            add("power", "배터리 온도", f"{celsius(v):.1f} °C", age)
        if (v := _num(f, "RAW_SA_VOLTAGE")) is not None:
            add("power", "태양전지 전압", f"{volts(v):.1f} V", age, note="일조 중에 오르고 식 구간에서는 0 V에 가깝다")
        for key, nominal, label in (("RAW_BUS_3P3V", 3.3, "3.3 V 버스"), ("RAW_BUS_5P0V", 5.0, "5 V 버스"),
                                    ("RAW_BUS_12V", 12.0, "12 V 버스")):
            if (v := _num(f, key)) is not None:
                rail = volts(v)
                ok = abs(rail - nominal) <= nominal * RAIL_TOLERANCE
                add("power", label, f"{rail:.2f} V", age, "ok" if ok else "warn",
                    "전원 버스 전압. 공칭값 ±5% 이내면 정상")
        if (v := _num(f, "RAW_EPS_TEMPERATURE")) is not None:
            add("power", "EPS 온도", f"{celsius(v):.1f} °C", age)

    # 위치(GPS)
    gps = None
    if (hit := fields("NOVATEL_OEM615_DATA_TLM")):
        f, age = hit
        lat, lon, alt = _num(f, "LAT"), _num(f, "LON"), _num(f, "ALT")
        if lat is not None and lon is not None:
            gps = {"lat": round(lat, 2), "lon": round(lon, 2), "alt_km": round(alt / 1000, 1) if alt else None, "age": age}
            ns, ew = ("북위" if lat >= 0 else "남위"), ("동경" if lon >= 0 else "서경")
            # 좁은 칸에서 줄이 바뀌어도 "동경"과 숫자가 갈리지 않게 붙임 공백(U+00A0)을 쓴다
            add("position", "위치", f"{ns}\u00a0{abs(lat):.2f}°, {ew}\u00a0{abs(lon):.2f}°", age, note="GPS 수신기가 보고한 위도·경도")
        if alt is not None:
            add("position", "고도", f"{alt / 1000:,.0f} km", age, note="지표면 기준 높이")
        vel = [_num(f, k) for k in ("VEL_X", "VEL_Y", "VEL_Z")]
        if all(x is not None for x in vel):
            add("position", "속도", f"{math.sqrt(sum(x * x for x in vel)) / 1000:.2f} km/s", age,
                note="궤도 속도")

    # 자세
    if (hit := fields("GENERIC_IMU_DATA_TLM")):
        f, age = hit
        rates = [_num(f, f"{a}_ANGULAR_RATE") for a in "XYZ"]
        if all(r is not None for r in rates):
            deg = math.degrees(math.sqrt(sum(r * r for r in rates)))
            add("attitude", "각속도", f"{deg:.2f} °/s", age, "ok" if deg < 1 else "warn",
                "위성 본체의 회전 속도. 0에 가까울수록 자세가 안정적이다")
    if (hit := fields("GENERIC_CSS_DATA_TLM")):
        f, age = hit
        raw = [_num(f, f"RAW_CSS_{i}") for i in range(6)]
        raw = [x for x in raw if x is not None]
        if raw:
            lit = max(raw) > 100
            add("attitude", "태양 센서", "일조" if lit else "식(지구 그림자)", age,
                note="태양 센서(CSS) 출력으로 판단한 일조 여부")
    if (hit := fields("GENRW_HK_TLM_T")):
        f, age = hit
        on = [_num(f, f"DEVICE_ENABLED_RW{i}") for i in range(3)]
        on = [x for x in on if x is not None]
        if on:
            n = sum(1 for x in on if x)
            add("attitude", "반작용 휠", f"{len(on)}개 중 {n}개 동작", age, "ok" if n == len(on) else "warn",
                "회전 속도를 바꿔 자세를 제어하는 구동기")
    if (hit := fields("GENERIC_STAR_TRACKER_HK_TLM")):
        f, age = hit
        if (v := _num(f, "DEVICE_ENABLED")) is not None:
            add("attitude", "별 추적기", "켜짐" if v else "꺼짐", age, note="별 영상으로 자세를 측정하는 센서")

    # 통신: 거절한 명령은 앱마다(CI는 CI 자신에게 온 명령만 센다) 하우스키핑 패킷의 수를 더한다
    counted = [(c, age) for f, age in decoded.values() if (c := command_counts(f))]
    if counted:
        rejected = sum(c[1] for c, _ in counted)
        add("comms", "거부된 명령", f"{rejected}건", min(a for _, a in counted), "warn" if rejected else "ok",
            f"형식 오류나 미정의 명령이라 비행 소프트웨어가 거부한 명령 수(앱 {len(counted)}개 합계). "
            "증가하면 NOS3 탭의 명령 표에서 송신 내역을 확인한다")
    tm_enabled = None
    if (hit := fields("TO_HKPACKET")):
        f, age = hit
        if (v := _num(f, "ENABLEDROUTES")) is not None:
            tm_enabled = bool(v)
            add("comms", "텔레메트리 송신", "켜짐" if v else "꺼짐", age, "ok" if v else "warn",
                "꺼져 있으면 위성이 텔레메트리를 송신하지 않는다(NOS3 탭에서 켠다)")

    # 위성 컴퓨터
    if (hit := fields("CFE_TIME_HKPACKET")):
        f, age = hit
        if (v := _num(f, "SECONDSMET")) is not None:
            add("computer", "임무 경과 시간(MET)", _duration(v), age, note="비행 소프트웨어 시계")
    if (hit := fields("CFE_ES_HKPACKET")):
        f, age = hit
        ver = [_num(f, k) for k in ("CFEMAJORVERSION", "CFEMINORVERSION", "CFEREVISION")]
        if all(x is not None for x in ver):
            add("computer", "비행 소프트웨어", "cFE " + ".".join(str(int(x)) for x in ver), age)

    return {"received": len(latest), "groups": list(groups.values()), "gps": gps, "mode": summary,
            "tm_enabled": tm_enabled}


# ---------------------------------------------------------------- 추이

SEGMENT_GAP_S = 60.0    # 텔레메트리가 이보다 오래 끊기면 다른 패스로 나눈다
SEGMENTS_MAX = 24
TREND_CAP = 1800        # 줄마다 기억하는 점(2초에 하나면 1시간)
TREND_STEP_S = 2.0      # 전원·온도는 2초에 한 점까지만
GPS_STEP_S = 10.0       # GPS 자취는 10초에 한 점
GPS_PACKET = "NOVATEL_OEM615_DATA_TLM"
EPS_PACKET = "GENERIC_EPS_HK_TLM"

# (차트 키, 줄 이름, 필드, 변환, 소수 자리). 모두 전원 장치(EPS) 하우스키핑에서 온다
LINES = [("power", "배터리", "RAW_BATTERY_VOLTAGE", volts, 3),
         ("power", "태양전지", "RAW_SA_VOLTAGE", volts, 3),
         ("temp", "배터리", "RAW_BATTERY_TEMPERATURE", celsius, 2),
         ("temp", "EPS", "RAW_EPS_TEMPERATURE", celsius, 2)]
CHARTS = [("cmd", "명령", "건", "위성 통신 탑재체가 수신한 지상 명령(TC)과 비행 소프트웨어가 거부한 명령의 누적 수(콘솔 시작 이후)"),
          ("power", "전력", "V", "배터리와 태양전지 전압"),
          ("temp", "온도", "°C", "배터리와 EPS 온도")]


def _unread(log: collections.deque, last_n: int) -> list:
    """번호(첫 칸)가 last_n보다 큰 것만 오래된 순으로. 뒤에서부터 보다가 읽은 것을 만나면 멈춘다."""
    new = []
    for entry in reversed(log):
        if entry[0] <= last_n:
            break
        new.append(entry)
    return new[::-1]


class Trends:
    """NOS3 텔레메트리의 시간 흐름. update()가 LinkMonitor.tm_log에서 아직 안 읽은 것만 풀어 더한다.
    집계기(LinkMonitor)가 바뀌면(새 실행) 처음부터 다시 모은다. 시각은 pcap 시각(시뮬레이션 초)이다."""

    def __init__(self) -> None:
        self.source = None
        self.last_n = 0
        self.segments: collections.deque = collections.deque(maxlen=SEGMENTS_MAX)
        self.lines = {(chart, label): collections.deque(maxlen=TREND_CAP) for chart, label, *_ in LINES}
        self.tc_last_n = 0
        self.reached: collections.deque = collections.deque(maxlen=TREND_CAP)    # [시각, 위성에 닿은 명령 누적]
        self.rejected: collections.deque = collections.deque(maxlen=TREND_CAP)   # [시각, 거절한 명령 누적]
        self.err_last: dict[int, int] = {}                                       # 앱(MID)마다 마지막 거절 수
        self.gps: collections.deque = collections.deque(maxlen=TREND_CAP)

    def update(self, link, decode: Decode) -> None:
        if link is not self.source:
            self.__init__()
            self.source = link
        if link is None:
            return
        for n, t, _ in _unread(link.tc_log, self.tc_last_n):
            self.tc_last_n = n
            self.reached.append([round(t, 1), (self.reached[-1][1] if self.reached else 0) + 1])
        for n, mid, name, t, data in _unread(link.tm_log, self.last_n):
            self.last_n = n
            self._segment(t)
            short = name.split(" ")[-1]
            if "HK" not in short and short != GPS_PACKET:   # 하우스키핑과 GPS만 푼다(자세·태양 센서 자료는 빠르고 많다)
                continue
            try:
                f = decode(mid, data) or {}
            except Exception:
                continue
            self._commands(mid, f, t)
            if short == EPS_PACKET:
                self._eps(f, t)
            elif short == GPS_PACKET:
                self._gps(f, t)

    def _segment(self, t: float) -> None:
        last = self.segments[-1] if self.segments else None
        if last and t - last["t1"] <= SEGMENT_GAP_S:
            last["t1"] = max(last["t1"], round(t, 1))
        elif not last or t > last["t1"]:
            self.segments.append({"t0": round(t, 1), "t1": round(t, 1)})

    def _commands(self, mid: int, f: dict, t: float) -> None:
        c = command_counts(f)
        if c is None:
            return
        err, last = c[1], self.err_last.get(mid)
        self.err_last[mid] = err
        if last is None or err == last:   # 처음 본 값은 기준
            return
        added = err - last if err > last else err   # 줄었으면 위성 컴퓨터가 다시 켜져 0부터 센 것
        if added:
            self.rejected.append([round(t, 1), (self.rejected[-1][1] if self.rejected else 0) + added])

    def _eps(self, f: dict, t: float) -> None:
        for chart, label, key, conv, digits in LINES:
            v = _num(f, key)
            line = self.lines[(chart, label)]
            if v is not None and (not line or t - line[-1][0] >= TREND_STEP_S):
                line.append([round(t, 1), round(conv(v), digits)])

    def _gps(self, f: dict, t: float) -> None:
        lat, lon = _num(f, "LAT"), _num(f, "LON")
        if lat is not None and lon is not None and (not self.gps or t - self.gps[-1][0] >= GPS_STEP_S):
            self.gps.append([round(t, 1), round(lat, 3), round(lon, 3)])

    def json(self) -> dict:
        charts = []
        for key, title, unit, about in CHARTS:
            if key == "cmd":
                lines = [{"label": "위성 수신 명령", "points": list(self.reached)},
                         {"label": "거부된 명령", "points": list(self.rejected)}]
            else:
                lines = [{"label": label, "points": list(self.lines[(chart, label)])}
                         for chart, label, *_ in LINES if chart == key]
            charts.append({"key": key, "title": title, "unit": unit, "about": about, "step": key == "cmd", "lines": lines})
        return {"segments": [dict(s) for s in self.segments], "charts": charts, "gps": {"trail": list(self.gps)}}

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

MODES = {1: ("Safe mode", "warn", "After an anomaly, performs only essential functions and waits for ground commands"),
         2: ("Safe mode (after reboot)", "warn", "Performs only essential functions and waits for ground commands"),
         3: ("Mission mode", "ok", "Performs the mission (observation etc.) normally"),
         4: ("Mission mode (after reboot)", "ok", "Continues the mission (observation etc.)")}

GROUPS = [("mode", "Operating mode", "Operating mode reported by the flight software"),
          ("power", "Power (EPS)", "Battery, solar array and power buses"),
          ("position", "Position (GPS)", "Values reported by the GPS receiver"),
          ("attitude", "Attitude (ADCS)", "Angular rate and states of the attitude sensors and actuators"),
          ("comms", "Communications", "Command reception and telemetry output"),
          ("computer", "On-board computer", "Flight software (cFS) time and version")]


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
        return f"{h} h {m} min {s} s"
    return f"{m} min {s} s" if m else f"{s} s"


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
            name, state, note = MODES.get(int(mode), (f"Unknown ({int(mode)})", "warn", ""))
            add("mode", "Operating mode", name, age, state, note)
            summary = {"name": name, "state": state, "note": note, "age": age,
                       "boots": None if boots is None else int(boots), "anom": None if anom is None else int(anom)}
        if boots is not None:
            add("mode", "Boot count", f"{int(boots)}", age)
        if anom is not None:
            add("mode", "Anomalous reboots", f"{int(anom)}", age, "warn" if anom else "ok",
                "Number of automatic reboots after an anomaly")

    # 전원
    if (hit := fields("GENERIC_EPS_HK_TLM")):
        f, age = hit
        if (v := _num(f, "RAW_BATTERY_VOLTAGE")) is not None:
            add("power", "Battery voltage", f"{volts(v):.1f} V", age, note="Drops in eclipse and charges in sunlight")
        if (v := _num(f, "RAW_BATTERY_TEMPERATURE")) is not None:
            add("power", "Battery temperature", f"{celsius(v):.1f} °C", age)
        if (v := _num(f, "RAW_SA_VOLTAGE")) is not None:
            add("power", "Solar array voltage", f"{volts(v):.1f} V", age, note="Rises in sunlight and is near 0 V in eclipse")
        for key, nominal, label in (("RAW_BUS_3P3V", 3.3, "3.3 V bus"), ("RAW_BUS_5P0V", 5.0, "5 V bus"),
                                    ("RAW_BUS_12V", 12.0, "12 V bus")):
            if (v := _num(f, key)) is not None:
                rail = volts(v)
                ok = abs(rail - nominal) <= nominal * RAIL_TOLERANCE
                add("power", label, f"{rail:.2f} V", age, "ok" if ok else "warn",
                    "Power bus voltage. Normal within ±5% of the nominal value")
        if (v := _num(f, "RAW_EPS_TEMPERATURE")) is not None:
            add("power", "EPS temperature", f"{celsius(v):.1f} °C", age)

    # 위치(GPS)
    gps = None
    if (hit := fields("NOVATEL_OEM615_DATA_TLM")):
        f, age = hit
        lat, lon, alt = _num(f, "LAT"), _num(f, "LON"), _num(f, "ALT")
        if lat is not None and lon is not None:
            gps = {"lat": round(lat, 2), "lon": round(lon, 2), "alt_km": round(alt / 1000, 1) if alt else None, "age": age}
            ns, ew = ("N" if lat >= 0 else "S"), ("E" if lon >= 0 else "W")
            # 좁은 칸에서 줄이 바뀌어도 숫자와 "E"가 갈리지 않게 붙임 공백(U+00A0)을 쓴다
            add("position", "Position", f"{abs(lat):.2f}°\u00a0{ns}, {abs(lon):.2f}°\u00a0{ew}", age, note="Latitude and longitude reported by the GPS receiver")
        if alt is not None:
            add("position", "Altitude", f"{alt / 1000:,.0f} km", age, note="Height above the Earth's surface")
        vel = [_num(f, k) for k in ("VEL_X", "VEL_Y", "VEL_Z")]
        if all(x is not None for x in vel):
            add("position", "Speed", f"{math.sqrt(sum(x * x for x in vel)) / 1000:.2f} km/s", age,
                note="Orbital speed")

    # 자세
    if (hit := fields("GENERIC_IMU_DATA_TLM")):
        f, age = hit
        rates = [_num(f, f"{a}_ANGULAR_RATE") for a in "XYZ"]
        if all(r is not None for r in rates):
            deg = math.degrees(math.sqrt(sum(r * r for r in rates)))
            add("attitude", "Angular rate", f"{deg:.2f} °/s", age, "ok" if deg < 1 else "warn",
                "Rotation rate of the satellite body. The closer to 0, the more stable the attitude")
    if (hit := fields("GENERIC_CSS_DATA_TLM")):
        f, age = hit
        raw = [_num(f, f"RAW_CSS_{i}") for i in range(6)]
        raw = [x for x in raw if x is not None]
        if raw:
            lit = max(raw) > 100
            add("attitude", "Sun sensor", "Sunlight" if lit else "Eclipse (Earth's shadow)", age,
                note="Sunlight or eclipse, judged from the sun sensor (CSS) output")
    if (hit := fields("GENRW_HK_TLM_T")):
        f, age = hit
        on = [_num(f, f"DEVICE_ENABLED_RW{i}") for i in range(3)]
        on = [x for x in on if x is not None]
        if on:
            n = sum(1 for x in on if x)
            add("attitude", "Reaction wheels", f"{n} of {len(on)} running", age, "ok" if n == len(on) else "warn",
                "Actuators that control the attitude by changing their spin rate")
    if (hit := fields("GENERIC_STAR_TRACKER_HK_TLM")):
        f, age = hit
        if (v := _num(f, "DEVICE_ENABLED")) is not None:
            add("attitude", "Star tracker", "On" if v else "Off", age, note="Sensor that measures the attitude from star images")

    # 통신: 거절한 명령은 앱마다(CI는 CI 자신에게 온 명령만 센다) 하우스키핑 패킷의 수를 더한다
    counted = [(c, age) for f, age in decoded.values() if (c := command_counts(f))]
    if counted:
        rejected = sum(c[1] for c, _ in counted)
        add("comms", "Rejected commands", f"{rejected}", min(a for _, a in counted), "warn" if rejected else "ok",
            f"Number of commands the flight software rejected as malformed or undefined (sum over {len(counted)} apps). "
            "If it rises, check the sent commands in the command table of the NOS3 tab")
    tm_enabled = None
    if (hit := fields("TO_HKPACKET")):
        f, age = hit
        if (v := _num(f, "ENABLEDROUTES")) is not None:
            tm_enabled = bool(v)
            add("comms", "Telemetry output", "On" if v else "Off", age, "ok" if v else "warn",
                "When off, the satellite does not send telemetry (turn it on in the NOS3 tab)")

    # 위성 컴퓨터
    if (hit := fields("CFE_TIME_HKPACKET")):
        f, age = hit
        if (v := _num(f, "SECONDSMET")) is not None:
            add("computer", "Mission elapsed time (MET)", _duration(v), age, note="Flight software clock")
    if (hit := fields("CFE_ES_HKPACKET")):
        f, age = hit
        ver = [_num(f, k) for k in ("CFEMAJORVERSION", "CFEMINORVERSION", "CFEREVISION")]
        if all(x is not None for x in ver):
            add("computer", "Flight software", "cFE " + ".".join(str(int(x)) for x in ver), age)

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
LINES = [("power", "Battery", "RAW_BATTERY_VOLTAGE", volts, 3),
         ("power", "Solar array", "RAW_SA_VOLTAGE", volts, 3),
         ("temp", "Battery", "RAW_BATTERY_TEMPERATURE", celsius, 2),
         ("temp", "EPS", "RAW_EPS_TEMPERATURE", celsius, 2)]
# 단위 "건"은 화면(satchart.js)이 비교하는 값이라 그대로 둔다
CHARTS = [("cmd", "Commands", "건", "Cumulative number of ground commands (TC) received by the satellite comms payload "
           "and of commands rejected by the flight software (since the console started)"),
          ("power", "Power", "V", "Battery and solar array voltage"),
          ("temp", "Temperature", "°C", "Battery and EPS temperature")]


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
                lines = [{"label": "Commands received by the satellite", "points": list(self.reached)},
                         {"label": "Rejected commands", "points": list(self.rejected)}]
            else:
                lines = [{"label": label, "points": list(self.lines[(chart, label)])}
                         for chart, label, *_ in LINES if chart == key]
            charts.append({"key": key, "title": title, "unit": unit, "about": about, "step": key == "cmd", "lines": lines})
        return {"segments": [dict(s) for s in self.segments], "charts": charts, "gps": {"trail": list(self.gps)}}

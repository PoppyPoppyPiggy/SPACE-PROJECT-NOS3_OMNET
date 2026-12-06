"""임무 성능 지표: 자세 제어(자세오차)와 데이터 전달(파일 수신율)을 구하고 운용 요구조건에 따라 판정한다.

- 자세오차: 42가 기록한 몸체 쿼터니언과 자세 과업의 목표 쿼터니언 사이의 회전각이다. 시뮬레이터 기록이므로
  운용자는 교신 중에 알 수 없다. 사후 분석자 관점에서만 판정한다.
- 파일 수신율: 지상 관측점(COSMOS 도착)에서 수신한 CFDP 파일 데이터의 고유 바이트를 파일 크기로 나눈 값이다.
  도착한 바이트를 센다. 내용이 원본과 같은지는 대조하지 않는다.
- 허용 기준을 넘은 자세오차는 과업을 시작할 때 별 추적기가 유효했다는 위성 보고가 있을 때만 과업의 결과로 판정한다.
  유효하지 않았거나 그때의 보고가 없으면 판정을 유보한다. 별 추적기가 유효하지 않으면 자세 제어가 시작되지 않는다.
  42의 날짜는 NOS3를 기동한 벽시계 시각이어서, 기동한 시각에 따라 별 추적기의 시야가 가려질 수 있다.
  다만 과업을 시작하는 명령(모드 명령, 별 추적기를 켜는 명령)이 위성에 도달하지 않은 것이 기록에 있으면 판정한다:
  과업이 수행되지 않은 원인이 명령 기록에 있다.
- 판정은 운용 요구조건을 기준으로 한다. 기준 시험이 요구조건을 충족했는데 비교 시험이 충족하지 못하면 영향 확인이다.
  기준 시험에는 요구조건의 충족 여부만 표시한다.
- 판정 문장에는 결론만 쓴다. 최대값·평균·바이트 수는 metric에 담아 화면의 근거 줄이 표시한다.
"""
from __future__ import annotations

import bisect
import math
import statistics

from .judge import HOLD, IMPACT, WAIT

MET = "요구조건 충족"
UNMET = "요구조건 미충족"
TAIL_S = 60.0          # 자세오차의 마지막 구간 평균을 내는 길이(초)
SERIES_MAX = 240       # 근거 묶음과 화면에 남기는 추이 표본 수의 상한
COVER_TOL_S = 3.0      # 자세 기록의 첫 표본과 마지막 표본이 평가 구간의 양 끝에서 이 안에 있어야 구간을 다 본 것이다
GAP_MAX_S = 10.0       # 표본 사이가 이보다 벌어지면 구간을 다 본 것이 아니다(42는 1초마다 기록한다)
SENSOR_START_S = 10.0  # 과업을 시작한 뒤 이 안의 첫 보고로 센서의 유효 여부를 본다. 없으면 시작 전 이 안의 마지막 보고로 본다
TASKS = (("attitude", "Attitude control"), ("file", "Data delivery"))
METRICS = {"attitude": ("Attitude error", "m"), "file": ("File reception", "g")}   # 지표 이름과 근거의 출처(m 시뮬레이터, g 지상)
NO_BASE = "No baseline test"
OTHER_PASS = "The two tests had different passes"
ATTITUDE_HIDDEN = "Attitude error is computed from simulator records. It cannot be observed during a pass"
SENSOR_INVALID = "The star tracker did not report a valid attitude when the task started"
SENSOR_UNKNOWN = "There is no star tracker report from when the task started, so it cannot be confirmed that attitude control started"


def _v(label: str, text: str, metric: dict | None = None) -> dict:
    return {"label": label, "text": text, "metric": metric}


def hidden(key: str, view: str) -> bool:
    """운용자 관점에서 가리는 지표인가. 근거의 출처가 시뮬레이터인 지표는 교신 중에 관측할 수 없다."""
    return view == "operator" and METRICS[key][1] == "m"


def _tasks(td, view: str):
    """이 관점에 보이는 시험의 임무 과업: (열쇠, 과업 이름, 시험 정의의 과업). 개발 담당자 관점과 임무 과업이 없는 시험에는 없다."""
    if td.mission is None or view == "developer":
        return
    for key, task in TASKS:
        spec = getattr(td.mission, key)
        if spec is not None:
            yield key, task, spec


def rotation_deg(q, target) -> float:
    """두 쿼터니언 사이의 회전각(도). 두 값의 성분 순서가 같으면 스칼라 위치와 무관하다. 부호가 반대여도 같은 자세다."""
    nq = math.sqrt(sum(x * x for x in q))
    nt = math.sqrt(sum(x * x for x in target))
    if not (math.isfinite(nq) and math.isfinite(nt)) or not nq or not nt:   # NaN은 아래의 min()에서 0°가 된다
        raise ValueError("The quaternion norm is zero or not finite")
    dot = abs(sum(a * b for a, b in zip(q, target))) / (nq * nt)
    return math.degrees(2.0 * math.acos(min(1.0, dot)))


def _thin(points: list[tuple[float, float]], keep: tuple[float, float] | None = None) -> list[list[float]]:
    """추이를 SERIES_MAX개 안으로 줄인다. 마지막 표본과 keep(최대값)은 남긴다."""
    if not points:
        return []
    step = max(1, math.ceil(len(points) / SERIES_MAX))
    out = points[::step]
    if out[-1] != points[-1]:
        out.append(points[-1])
    if keep is not None and keep not in out:
        out = sorted(out + [keep])
    return [[round(t, 2), round(v, 3)] for t, v in out]


def attitude_stats(samples: list[tuple[float, float]], w0: float, w1: float, limit_deg: float,
                   tail_s: float = TAIL_S, show0: float | None = None) -> dict:
    """평가 구간 [w0, w1]의 자세오차 표본(시각, 도)을 요약한다. 추이(series)는 show0부터 남긴다(기본은 w0).

    over_s는 허용 기준을 넘은 시간이다: 넘은 표본에서 다음 표본까지의 간격을 더한다(마지막 표본은 표본 간격만큼,
    구간 끝을 넘기지 않는다). 구간의 마지막 표본만 넘었으면 0에 가깝다.
    complete는 기록이 구간을 다 덮는지다: 양 끝에서 COVER_TOL_S 안에 표본이 있고 표본 사이가 GAP_MAX_S보다 벌어지지 않는다."""
    clean = sorted((t, e) for t, e in samples if math.isfinite(t) and math.isfinite(e))
    win = [(t, e) for t, e in clean if w0 <= t <= w1]
    out = {"w0": w0, "w1": w1, "limit_deg": limit_deg, "tail_s": tail_s, "n": len(win), "complete": False,
           "max": None, "max_at": None, "tail_mean": None, "over_s": 0.0, "first": None, "last": None, "series": []}
    if not win:
        return out
    peak = max(win, key=lambda s: s[1])
    tail = [e for t, e in win if t >= win[-1][0] - tail_s]
    step = statistics.median(b[0] - a[0] for a, b in zip(win, win[1:])) if len(win) > 1 else 1.0
    over = 0.0
    for i, (t, e) in enumerate(win):
        if e > limit_deg:
            over += win[i + 1][0] - t if i + 1 < len(win) else max(0.0, min(step, w1 - t))
    shown = [(t, e) for t, e in clean if (w0 if show0 is None else show0) <= t <= w1]
    gap = max((b[0] - a[0] for a, b in zip(win, win[1:])), default=0.0)
    covered = win[0][0] <= w0 + COVER_TOL_S and win[-1][0] >= w1 - COVER_TOL_S and gap <= GAP_MAX_S
    out.update(max=peak[1], max_at=peak[0], tail_mean=sum(tail) / len(tail), over_s=over, first=win[0][0], last=win[-1][0],
               complete=covered, series=_thin(shown, peak))
    return out


def sensor_validity(samples: list[tuple[float, object]], t0: float | None, t1: float) -> dict:
    """과업 시작(t0)부터 평가 구간 끝(t1)까지 자세 센서가 위성 보고로 알린 유효 여부. samples는 (시각, 값)이다.

    {"t0", "n": 구간의 보고 수, "valid": 그 가운데 유효하다고 한 보고 수, "at_start": 과업을 시작할 때 유효했는가}.
    at_start는 t0부터 SENSOR_START_S 안의 첫 보고의 값이다. 명령은 그 뒤에 위성에 닿으므로 시작 뒤의 보고를 먼저 본다.
    그 안에 보고가 없으면 t0 전 SENSOR_START_S 안의 마지막 보고의 값이고, 그것도 없으면 None이다(모른다).
    t0이 None이면 과업을 시작하지 못한 것이다."""
    if t0 is None:
        return {"t0": None, "n": 0, "valid": 0, "at_start": None}
    clean = sorted((t, v != 0) for t, v in samples if isinstance(v, int) and not isinstance(v, bool) and math.isfinite(t))
    win = [ok for t, ok in clean if t0 <= t <= t1]
    after = [ok for t, ok in clean if t0 <= t <= t0 + SENSOR_START_S]
    before = [ok for t, ok in clean if t0 - SENSOR_START_S <= t < t0]
    return {"t0": t0, "n": len(win), "valid": sum(win), "at_start": after[0] if after else before[-1] if before else None}


def lost_commands(sensor: dict, mode: int, sensor_commands, arrived) -> list[int]:
    """과업이 수행되지 않은 원인이 되는 미도달 명령의 번호. sensor는 sensor_validity의 결과다. arrived는 위성에 도달한 것이
    기록에 있는 명령의 번호들이다(위성 수신, 탑재 처리, 처리 확인 보고 가운데 하나).

    모드 명령(mode)이 도달하지 않으면 과업은 시작되지 않는다. 센서를 켜는 명령(sensor_commands)은 과업 구간에 센서의
    보고가 하나도 없을 때만 센다: 보고가 있으면 센서는 켜져 있었다."""
    silent = sensor.get("at_start") is None and not sensor.get("n")
    return sorted(i for i in {mode, *(sensor_commands if silent else ())} if i not in arrived)


def file_coverage(segments: list[tuple[int, int]], size: int) -> dict:
    """파일 데이터 조각(오프셋, 길이)의 고유 바이트 수와 수신율. 겹친 조각과 파일 크기 밖의 바이트는 세지 않는다."""
    if size <= 0:
        raise ValueError("The file size must be greater than 0")
    spans = sorted((max(0, off), min(size, off + n)) for off, n in segments if n > 0)
    spans = [(a, b) for a, b in spans if b > a]      # 파일 크기 밖에서 시작한 조각은 세지 않는다
    got, gaps, end = 0, 0, 0
    for a, b in spans:
        if b <= end:
            continue
        if a > end:
            gaps += 1
        got += b - max(a, end)
        end = b
    if spans and end < size:
        gaps += 1
    return {"size": size, "received": got, "pct": 100.0 * got / size, "segments": len(spans), "gaps": gaps}


def coverage_series(timed: list[tuple[float, int, int]], size: int) -> list[list[float]]:
    """수신 시각순 조각(시각, 오프셋, 길이)의 누적 수신율 추이 [[시각, %], ...]. 겹친 바이트는 한 번만 센다."""
    spans: list[tuple[int, int]] = []          # 겹치지 않는 구간, 시작 순
    got, points = 0, []
    for t, off, n in sorted(timed):
        a, b = max(0, off), min(size, off + n)
        if b <= a:
            continue
        i = bisect.bisect_left(spans, (a, a))
        if i and spans[i - 1][1] >= a:         # 앞 구간과 닿거나 겹친다
            i -= 1
        j = i
        while j < len(spans) and spans[j][0] <= b:
            a, b = min(a, spans[j][0]), max(b, spans[j][1])
            got -= spans[j][1] - spans[j][0]
            j += 1
        spans[i:j] = [(a, b)]
        got += b - a
        points.append((t, 100.0 * got / size))
    return _thin(points)


def pending(td) -> dict:
    """교신 중의 자리 표시. 임무 지표는 교신이 끝나고 기록을 모은 뒤에 구한다."""
    m = td.mission
    out = {}
    if m.attitude is not None:
        out["attitude"] = {"pending": True, "limit_deg": m.attitude.limit_deg}
    if m.file is not None:
        out["file"] = {"pending": True, "min_pct": m.file.min_pct, "size": m.file.size_bytes}
    return out


def _deg(x: float) -> str:
    return f"{x:.1f}°"


def _pct(x: float) -> str:
    return f"{x:.1f} %"


def _waits(rec: dict, now: float) -> bool:
    w1 = rec.get("w1")
    return bool(rec.get("pending")) or (isinstance(w1, (int, float)) and now < w1)


def _not_started(rec: dict) -> str | None:
    """자세 센서를 보는 시험에서, 허용 기준을 넘은 자세오차를 과업의 결과로 판정하지 못하는 까닭. 판정할 수 있으면 None이다.

    과업을 시작할 때 센서가 유효했다는 보고가 있으면 판정한다. 과업을 시작하는 명령이 위성에 도달하지 않은 것이
    기록에 있어도(lost) 판정한다. 센서를 보지 않는 시험은 언제나 판정한다."""
    sensor = rec.get("sensor")
    if not isinstance(sensor, dict) or sensor.get("at_start") is True or sensor.get("lost"):
        return None
    return SENSOR_INVALID if sensor.get("at_start") is False else SENSOR_UNKNOWN


def judge_attitude(cmp: dict | None, base: dict | None, is_baseline: bool, now: float = math.inf) -> dict:
    """자세오차의 운용 요구조건: 평가 구간에서 허용 기준을 넘지 않는다."""
    if cmp is None:
        return _v(HOLD, "Could not read the attitude record")
    if _waits(cmp, now):
        return _v(WAIT, "")
    if cmp.get("unsent"):
        return _v(HOLD, "The attitude task commands could not be sent to the satellite")
    if not cmp["n"]:
        return _v(HOLD, "No attitude record in the evaluation window")
    limit = cmp["limit_deg"]
    base_seen = base is not None and not base.get("pending") and bool(base.get("n"))
    metric = {"kind": "attitude", "cmp": cmp["max"], "base": base["max"] if base_seen else None,
              "limit": limit, "over_s": cmp["over_s"], "tail_mean": cmp["tail_mean"]}
    over = cmp["max"] > limit
    if not over and not cmp.get("complete", True):
        return _v(HOLD, "The attitude record covers only part of the evaluation window", metric)
    if over and (why := _not_started(cmp)):           # 넘은 값은 과업이 시작된 것이 확인될 때만 과업의 결과다
        return _v(HOLD, why, metric)
    met = f"Attitude error stayed within the requirement {_deg(limit)} in the evaluation window"
    lasted = f" for {cmp['over_s']:.0f} s" if cmp["over_s"] >= 0.5 else ""      # 마지막 표본만 넘었으면 시간을 적지 않는다
    unmet = f"Attitude error exceeded the requirement {_deg(limit)}{lasted}"
    if is_baseline:
        return _v(UNMET if over else MET, unmet if over else met, metric)
    if not base_seen:
        return _v(HOLD, "The baseline test has no attitude record", metric)
    if base.get("unsent"):
        return _v(HOLD, "In the baseline test, the attitude task commands could not be sent to the satellite", metric)
    if base["max"] > base["limit_deg"]:
        why = _not_started(base)
        return _v(HOLD, f"Baseline test: {why}" if why else "The baseline test did not meet the operational requirement for attitude error", metric)
    if not base.get("complete", True):
        return _v(HOLD, "The attitude record of the baseline test covers only part of the evaluation window", metric)
    return _v(IMPACT if over else MET, unmet if over else met, metric)


def judge_file(cmp: dict | None, base: dict | None, is_baseline: bool, now: float = math.inf) -> dict:
    """파일 수신율의 운용 요구조건: 교신 구간 안에 min_pct 이상 수신한다."""
    if cmp is None:
        return _v(HOLD, "Could not read the file reception record")
    if _waits(cmp, now):
        return _v(WAIT, "")
    if cmp.get("sent") is None:
        return _v(HOLD, "The file transfer command could not be sent to the satellite")
    need = cmp["min_pct"]
    base_seen = base is not None and not base.get("pending") and base.get("sent") is not None
    metric = {"kind": "file", "cmp": cmp["pct"], "base": base["pct"] if base_seen else None, "limit": need,
              "received": cmp["received"], "size": cmp["size"]}
    ok = cmp["pct"] >= need
    met = f"File reception was at or above the operational requirement {_pct(need)}"
    unmet = f"File reception fell short of the operational requirement {_pct(need)}"
    if is_baseline:
        return _v(MET if ok else UNMET, met if ok else unmet, metric)
    if not base_seen:
        return _v(HOLD, "The baseline test has no file reception record", metric)
    if base["pct"] < base["min_pct"]:
        return _v(HOLD, "The baseline test did not meet the operational requirement for file reception", metric)
    return _v(MET if ok else IMPACT, met if ok else unmet, metric)


_JUDGES = {"attitude": judge_attitude, "file": judge_file}


def judge_mission(cmp: dict | None, base: dict | None, view: str, now: float, td, has_base: bool,
                  same_pass: bool, invalid: str | None = None) -> list[dict]:
    """임무 과업마다 판정 한 줄: {"key", "task", "label", "text", "metric"}. 개발 담당자 관점에는 없다.

    cmp·base는 기록의 mission 부분이고, has_base는 기준 시험의 기록이 있는지다. 사후 분석자의 판정이 운용자와
    다르면 changed_from에 운용자의 판정을 적는다(명령 판정과 같은 규칙). invalid는 이 기록으로 판정하지 않는
    이유다(judge.unusable). 있으면 모든 과업을 그 문장으로 유보한다."""
    is_baseline = td.baseline is None

    def one(key: str, v: str) -> dict:
        if hidden(key, v):
            return _v(HOLD, ATTITUDE_HIDDEN)
        if invalid:
            return _v(HOLD, invalid)
        verdict = _JUDGES[key]((cmp or {}).get(key), (base or {}).get(key), is_baseline, now)
        if is_baseline or verdict["label"] == WAIT:
            return verdict
        if not has_base:
            return _v(HOLD, NO_BASE, verdict["metric"])
        if not same_pass:
            return _v(HOLD, OTHER_PASS, verdict["metric"])
        return verdict

    rows = []
    for key, task, _spec in _tasks(td, view):
        verdict = one(key, view)
        if view == "analyst":
            op = one(key, "operator")
            if verdict["label"] != WAIT and op["label"] != verdict["label"]:   # 기다리는 동안은 바뀐 판정이 아니다
                verdict["changed_from"] = op["label"]
        rows.append({"key": key, "task": task, **verdict})
    return rows


_STATE = {MET: "met", UNMET: "unmet", HOLD: "hold", WAIT: "wait"}
_VALUES = {"attitude": ("max", "tail_mean", "tail_s", "over_s"), "file": ("pct", "received", "size")}


def _need(key: str, spec, rec: dict | None) -> str:
    """요구조건 문장. 기록이 있으면 그 기록을 판정한 기준(기록에 적힌 값)을 쓴다: 시험 정의는 기록한 뒤에 바뀔 수 있다."""
    name, unit = ("limit_deg", _deg) if key == "attitude" else ("min_pct", _pct)
    judged = rec.get(name) if isinstance(rec, dict) else None
    if isinstance(judged, bool) or not isinstance(judged, (int, float)) or not math.isfinite(judged):
        judged = getattr(spec, name)
    return f"Within {unit(judged)} in the evaluation window" if key == "attitude" else f"{unit(judged)} or more within the pass"


def _values(key: str, rec: dict | None) -> dict | None:
    """기록에서 읽은 값. 자리 표시, 표본이 없는 자세 기록, 전송 명령을 송신하지 못한 파일 기록에는 값이 없다."""
    if not isinstance(rec, dict) or rec.get("pending"):
        return None
    seen = rec.get("n") if key == "attitude" else rec.get("sent") is not None
    return {k: rec.get(k) for k in _VALUES[key]} if seen else None


def _cell(key: str, rec: dict | None, view: str, now: float, invalid: str | None = None) -> dict:
    """시험 하나가 운용 요구조건을 충족했는지: {"state": met|unmet|hold|wait|hidden, "note", "values"}.

    기준 시험과 비교하지 않는다. values는 기록에서 읽은 값이다. 교신 중(wait)에도 지금까지의 값이 있으면 보인다.
    invalid는 그 시험의 기록으로 판정하지 않는 이유다. 읽은 값은 그대로 두고 유보로 표시한다."""
    if hidden(key, view):
        return {"state": "hidden", "note": None, "values": None}
    if invalid:
        return {"state": "hold", "note": invalid, "values": _values(key, rec)}
    verdict = _JUDGES[key](rec, None, True, now)
    held = verdict["label"] == HOLD
    return {"state": _STATE[verdict["label"]], "note": verdict["text"] if held else None, "values": _values(key, rec)}


def requirement_rows(td, cmp: dict | None, base: dict | None, view: str, now: float, has_base: bool,
                     invalid: str | None = None, base_invalid: str | None = None) -> list[dict]:
    """운용 요구조건 표의 행: 과업마다 요구조건과, 이 시험(cmp)·기준 시험(base)이 각각 그것을 충족했는지.

    비교 판정(judge_mission)과 따로다. 여기서는 시험 하나를 요구조건에만 대조한다. cmp·base는 기록의 mission 부분이다.
    개발 담당자 관점에는 없다. 기준 시험이 없는 시험(기준 시험 자신)은 base 칸이 None이다.
    invalid·base_invalid는 그 시험의 기록으로 판정하지 않는 이유다(기록의 invalid)."""
    rows = []
    for key, task, spec in _tasks(td, view):
        metric, source = METRICS[key]
        if td.baseline is None:
            base_cell = None
        elif not has_base:
            base_cell = {"state": "hold", "note": NO_BASE, "values": None}
        else:
            base_cell = _cell(key, (base or {}).get(key), view, math.inf, base_invalid)
        rec = (cmp or {}).get(key)
        rows.append({"key": key, "task": task, "metric": metric, "source": source, "need": _need(key, spec, rec),
                     "cmp": _cell(key, rec, view, now, invalid), "base": base_cell})
    return rows

"""Mission performance indicators: computes attitude control (attitude error) and data delivery (file reception) and judges them against the operational requirement.

- Attitude error: the rotation angle between the body quaternion recorded by 42 and the target quaternion of the attitude task. It is a simulator record, so
  the operator cannot know it during the pass. It is judged only from the post-analyst viewpoint.
- File reception: the unique bytes of CFDP file data received at the ground observation point (arrival at COSMOS) divided by the file size.
  It counts arrived bytes. Whether the content equals the original is not compared.
- An attitude error above requirement is judged as the result of the task only when a satellite report says the star tracker was valid when the task started.
  If it was not valid, or there is no report from that time, the verdict is withheld. If the star tracker is not valid, attitude control does not start.
  The 42 date is the wall-clock time NOS3 was started, so depending on the start time the star tracker's view can be occluded.
  But if the record shows that a command starting the task (mode command, star tracker on command) did not arrive at the satellite, a verdict is made:
  the cause of the task not being carried out is in the command record.
- The verdict is based on the operational requirement. If the reference test met the requirement and the comparison test did not, it is impact confirmed.
  For the reference test only whether the requirement was met is shown.
- Verdict sentences state only the conclusion. Maximum, mean and byte counts go into metric, and the evidence line on the screen shows them.
"""
from __future__ import annotations

import bisect
import math
import statistics

from .judge import HOLD, IMPACT, WAIT

MET = "Requirement met"
UNMET = "Requirement not met"
TAIL_S = 60.0          # length (s) over which the last-window mean of the attitude error is taken
SERIES_MAX = 240       # upper limit on the number of trend samples kept in the evidence bundle and on screen
COVER_TOL_S = 3.0      # the window is fully seen only if the first and last samples of the attitude record are within this of both ends of the evaluation window
GAP_MAX_S = 10.0       # if samples are farther apart than this, the window is not fully seen (42 records every second)
SENSOR_START_S = 10.0  # the sensor's validity is taken from the first report within this after the task starts. If none, from the last report within this before the start
TASKS = (("attitude", "Attitude control"), ("file", "Data delivery"))
METRICS = {"attitude": ("Attitude error", "m"), "file": ("File reception", "g")}   # indicator name and evidence source (m simulator, g ground)
NO_BASE = "No baseline test"
OTHER_PASS = "The two tests had different passes"
ATTITUDE_HIDDEN = "Attitude error is computed from simulator records. It cannot be observed during a pass"
SENSOR_INVALID = "The star tracker did not report a valid attitude when the task started"
SENSOR_UNKNOWN = "There is no star tracker report from when the task started, so it cannot be confirmed that attitude control started"


def _v(label: str, text: str, metric: dict | None = None) -> dict:
    return {"label": label, "text": text, "metric": metric}


def hidden(key: str, view: str) -> bool:
    """Is this an indicator hidden from the operator viewpoint? An indicator whose evidence comes from the simulator cannot be observed during the pass."""
    return view == "operator" and METRICS[key][1] == "m"


def _tasks(td, view: str):
    """Mission tasks of the test visible from this viewpoint: (key, task name, task in the test definition). None for the developer viewpoint and for tests without mission tasks."""
    if td.mission is None or view == "developer":
        return
    for key, task in TASKS:
        spec = getattr(td.mission, key)
        if spec is not None:
            yield key, task, spec


def rotation_deg(q, target) -> float:
    """Rotation angle (degrees) between two quaternions. Independent of the scalar position if both have the same component order. Opposite sign is the same attitude."""
    nq = math.sqrt(sum(x * x for x in q))
    nt = math.sqrt(sum(x * x for x in target))
    if not (math.isfinite(nq) and math.isfinite(nt)) or not nq or not nt:   # NaN would become 0° in min() below
        raise ValueError("The quaternion norm is zero or not finite")
    dot = abs(sum(a * b for a, b in zip(q, target))) / (nq * nt)
    return math.degrees(2.0 * math.acos(min(1.0, dot)))


def _thin(points: list[tuple[float, float]], keep: tuple[float, float] | None = None) -> list[list[float]]:
    """Reduces the trend to within SERIES_MAX samples. The last sample and keep (maximum) are kept."""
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
    """Summarises attitude error samples (time, degrees) in the evaluation window [w0, w1]. The trend (series) is kept from show0 (default w0).

    over_s is the time above requirement: adds the interval from each sample above it to the next sample (the last sample counts one sample interval,
    not past the end of the window). If only the last sample of the window is above it, this is close to 0.
    complete tells whether the record covers the whole window: samples within COVER_TOL_S of both ends, and no gap between samples wider than GAP_MAX_S."""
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
    """Validity of the attitude sensor reported by the satellite from task start (t0) to the end of the evaluation window (t1). samples are (time, value).

    {"t0", "n": number of reports in the window, "valid": how many of them said valid, "at_start": was it valid when the task started}.
    at_start is the value of the first report within SENSOR_START_S after t0. Commands reach the satellite after that, so reports after the start are looked at first.
    If there is no report in that span, it is the value of the last report within SENSOR_START_S before t0, and if there is none either, None (unknown).
    If t0 is None, the task could not be started."""
    if t0 is None:
        return {"t0": None, "n": 0, "valid": 0, "at_start": None}
    clean = sorted((t, v != 0) for t, v in samples if isinstance(v, int) and not isinstance(v, bool) and math.isfinite(t))
    win = [ok for t, ok in clean if t0 <= t <= t1]
    after = [ok for t, ok in clean if t0 <= t <= t0 + SENSOR_START_S]
    before = [ok for t, ok in clean if t0 - SENSOR_START_S <= t < t0]
    return {"t0": t0, "n": len(win), "valid": sum(win), "at_start": after[0] if after else before[-1] if before else None}


def lost_commands(sensor: dict, mode: int, sensor_commands, arrived) -> list[int]:
    """Index of the undelivered command that caused the task not to be carried out. sensor is the result of sensor_validity. arrived holds the indices of commands whose
    arrival at the satellite is in the record (satellite receipt, on-board processing, or a processing confirmation report).

    If the mode command (mode) does not arrive, the task does not start. The sensor on commands (sensor_commands) count only when the sensor sent no
    report at all in the task window: if there were reports, the sensor was on."""
    silent = sensor.get("at_start") is None and not sensor.get("n")
    return sorted(i for i in {mode, *(sensor_commands if silent else ())} if i not in arrived)


def file_coverage(segments: list[tuple[int, int]], size: int) -> dict:
    """Unique byte count and reception of file data segments (offset, length). Overlapping segments and bytes outside the file size are not counted."""
    if size <= 0:
        raise ValueError("The file size must be greater than 0")
    spans = sorted((max(0, off), min(size, off + n)) for off, n in segments if n > 0)
    spans = [(a, b) for a, b in spans if b > a]      # segments that start outside the file size are not counted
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
    """Cumulative reception trend [[time, %], ...] of segments (time, offset, length) in receipt order. Overlapping bytes are counted once."""
    spans: list[tuple[int, int]] = []          # non-overlapping spans, in start order
    got, points = 0, []
    for t, off, n in sorted(timed):
        a, b = max(0, off), min(size, off + n)
        if b <= a:
            continue
        i = bisect.bisect_left(spans, (a, a))
        if i and spans[i - 1][1] >= a:         # touches or overlaps the previous span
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
    """Placeholder during the pass. Mission indicators are computed after the pass ends and the records are gathered."""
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
    """In a test that watches the attitude sensor, why an attitude error above requirement cannot be judged as the result of the task. None if it can be judged.

    A verdict is made if there is a report that the sensor was valid when the task started. A verdict is also made if the record shows that a command starting the task
    did not arrive at the satellite (lost). A test that does not watch the sensor is always judged."""
    sensor = rec.get("sensor")
    if not isinstance(sensor, dict) or sensor.get("at_start") is True or sensor.get("lost"):
        return None
    return SENSOR_INVALID if sensor.get("at_start") is False else SENSOR_UNKNOWN


def judge_attitude(cmp: dict | None, base: dict | None, is_baseline: bool, now: float = math.inf) -> dict:
    """Operational requirement of the attitude error: not above requirement in the evaluation window."""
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
    if over and (why := _not_started(cmp)):           # a value above requirement is the task's result only when the task is confirmed to have started
        return _v(HOLD, why, metric)
    met = f"Attitude error stayed within the requirement {_deg(limit)} in the evaluation window"
    lasted = f" for {cmp['over_s']:.0f} s" if cmp["over_s"] >= 0.5 else ""      # if only the last sample is above, no duration is written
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
    """Operational requirement of file reception: at least min_pct received within the pass."""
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
    """One verdict line per mission task: {"key", "task", "label", "text", "metric"}. None for the developer viewpoint.

    cmp·base are the mission part of the record, has_base tells whether the reference test's record exists. If the post-analyst's verdict differs from
    the operator's, changed_from holds the operator's verdict (same rule as the command verdict). invalid is the reason no verdict is made from this record
    (judge.unusable). If present, every task is withheld with that sentence."""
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
            if verdict["label"] != WAIT and op["label"] != verdict["label"]:   # while waiting it is not a changed verdict
                verdict["changed_from"] = op["label"]
        rows.append({"key": key, "task": task, **verdict})
    return rows


_STATE = {MET: "met", UNMET: "unmet", HOLD: "hold", WAIT: "wait"}
_VALUES = {"attitude": ("max", "tail_mean", "tail_s", "over_s"), "file": ("pct", "received", "size")}


def _need(key: str, spec, rec: dict | None) -> str:
    """Requirement sentence. If there is a record, uses the criterion that record was judged with (the value written in the record): the test definition can change after recording."""
    name, unit = ("limit_deg", _deg) if key == "attitude" else ("min_pct", _pct)
    judged = rec.get(name) if isinstance(rec, dict) else None
    if isinstance(judged, bool) or not isinstance(judged, (int, float)) or not math.isfinite(judged):
        judged = getattr(spec, name)
    return f"Within {unit(judged)} in the evaluation window" if key == "attitude" else f"{unit(judged)} or more within the pass"


def _values(key: str, rec: dict | None) -> dict | None:
    """Values read from the record. A placeholder, an attitude record with no samples, or a file record whose transfer command could not be sent have no value."""
    if not isinstance(rec, dict) or rec.get("pending"):
        return None
    seen = rec.get("n") if key == "attitude" else rec.get("sent") is not None
    return {k: rec.get(k) for k in _VALUES[key]} if seen else None


def _cell(key: str, rec: dict | None, view: str, now: float, invalid: str | None = None) -> dict:
    """Whether one test met the operational requirement: {"state": met|unmet|hold|wait|hidden, "note", "values"}.

    Not compared with the reference test. values are the values read from the record. During the pass (wait) values so far are shown if present.
    invalid is the reason no verdict is made from that test's record. Values read are kept and shown as withheld."""
    if hidden(key, view):
        return {"state": "hidden", "note": None, "values": None}
    if invalid:
        return {"state": "hold", "note": invalid, "values": _values(key, rec)}
    verdict = _JUDGES[key](rec, None, True, now)
    held = verdict["label"] == HOLD
    return {"state": _STATE[verdict["label"]], "note": verdict["text"] if held else None, "values": _values(key, rec)}


def requirement_rows(td, cmp: dict | None, base: dict | None, view: str, now: float, has_base: bool,
                     invalid: str | None = None, base_invalid: str | None = None) -> list[dict]:
    """Rows of the operational requirement table: per task, the requirement and whether this test (cmp) and the reference test (base) each met it.

    Separate from the comparison verdict (judge_mission). Here one test is compared only with the requirement. cmp·base are the mission part of the record.
    None for the developer viewpoint. A test without a reference test (the reference test itself) has None in the base cell.
    invalid·base_invalid are the reasons no verdict is made from that test's record (invalid in the record)."""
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

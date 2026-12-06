"""시험 정의: YAML을 읽어 검사하고, 일정과 기준 시험 짝을 확인한다."""
from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import yaml


class TestDefError(ValueError):
    """시험 정의가 틀렸다. 메시지는 한국어 까닭이다."""
    __test__ = False


@dataclass(frozen=True)
class Confirm:
    """명령의 처리를 위성 보고로 확인하는 방법: packet의 field가 change만큼 늘거나 equals가 된다.

    change와 equals가 모두 없으면 지상 보고로 처리를 확인할 수 없는 명령이다(field도 없다). 그 응용이 내려보내는 보고에
    지상 명령만 세는 값이 없는 경우다."""
    app: str
    packet: str
    field: str | None
    change: int | None
    equals: int | None
    reject_field: str | None
    period_s: float

    @property
    def observable(self) -> bool:
        return self.change is not None or self.equals is not None


@dataclass(frozen=True)
class Planned:
    index: int
    at: str
    command: str
    confirm: Confirm
    event: str | None

    @property
    def tail(self) -> str:
        return self.command.split()[1]


@dataclass(frozen=True)
class Criteria:
    deadline_s: float = 10.0
    tm_packet: str = "CF CF_HKPACKET"
    tm_period_s: float = 1.0
    latency_tol_ms: float = 10.0
    latency_tol_rel: float = 0.2
    rtt_tol_rel: float = 0.2
    miss_tol: int = 10
    miss_tol_rel: float = 0.05
    interval_p95_tol_s: float = 0.2
    pass_el_tol_deg: float = 0.5
    pass_len_tol_s: float = 5.0
    nos3_clock_tol_s: float = 2.0   # NOS3 시각 − 벽시계가 기동 때 잰 값에서 이보다 벗어나면 위성 쪽 기록을 판정에 쓰지 않는다


@dataclass(frozen=True)
class Sensor:
    """자세 센서가 위성 보고로 내려보내는 유효 여부: packet의 field가 0이 아니면 유효하다.

    commands는 이 센서를 켜는 명령의 번호다(자세 과업의 명령 가운데 마지막 명령을 뺀 것). 이 명령이 위성에 도달하지
    않으면 센서의 보고도 없다."""
    packet: str
    field: str
    commands: tuple[int, ...] = ()


@dataclass(frozen=True)
class AttitudeTask:
    """자세 과업: 일정의 commands번 명령으로 목표 자세를 잡고 유지한다. 마지막 명령(지향 모드 전환)이 과업을 시작한다.
    운용 요구조건은 평가 구간 [start, end]에서 자세오차가 limit_deg 이하인 것이다."""
    commands: tuple[int, ...]                     # 이 과업에 속한 명령 번호. 하나라도 송신하지 못하면 판정을 유보한다
    target_q: tuple[float, float, float, float]   # 42의 몸체 쿼터니언 기록(qbn)과 같은 성분 순서
    start: str
    end: str
    limit_deg: float
    sensor: Sensor | None = None                  # 과업을 시작할 때 이 센서가 유효하지 않으면 판정을 유보한다

    @property
    def start_command(self) -> int:
        """과업을 시작하는 명령의 번호: commands의 마지막 명령(지향 모드 전환)이다."""
        return self.commands[-1]


@dataclass(frozen=True)
class FileTask:
    """데이터 전달 과업: 일정의 command번 명령이 파일 하향 전송을 시작한다. 운용 요구조건은 파일 수신율 min_pct 이상이다."""
    command: int
    size_bytes: int
    min_pct: float


@dataclass(frozen=True)
class Mission:
    attitude: AttitudeTask | None
    file: FileTask | None


@dataclass(frozen=True)
class TestDef:
    __test__ = False
    id: str
    title: str
    baseline: str | None
    approved: dict
    condition: dict | None
    pass_aos_tt: float
    schedule: tuple[Planned, ...]
    criteria: Criteria
    mission: Mission | None = None


_AT = re.compile(r"^(AOS|LOS)([+-])(\d+(?:\.\d+)?)s$")
# 자세 목표를 싣는 명령(관성 기준 쿼터니언)의 인자. 성분 순서는 target_q와 같다
_TARGET_ARGS = re.compile(r" with GNC_INER_QUAT1 (\S+), GNC_INER_QUAT2 (\S+), GNC_INER_QUAT3 (\S+), GNC_INER_QUAT4 (\S+)$")
_ID = re.compile(r"T-[0-9]{4}")          # 시험 번호. 근거 묶음 폴더 이름이 되므로 이 꼴만 받는다


def planned_time(at: str, aos: float, los: float) -> float:
    m = _AT.match(at) if isinstance(at, str) else None
    if not m:
        raise TestDefError(f"Cannot read the time '{at}' (AOS+<seconds>s or LOS-<seconds>s)")
    base = aos if m.group(1) == "AOS" else los
    off = float(m.group(3))
    return base + off if m.group(2) == "+" else base - off


def _bad(what: str) -> TestDefError:
    return TestDefError(f"{what} is missing or malformed")


def _num(v, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise _bad(what)
    return float(v)


def _finite(v, what: str, positive: bool) -> float:
    x = _num(v, what)
    if not math.isfinite(x) or x < 0 or (positive and x == 0):
        raise _bad(what)
    return x


def _text(v, what: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise _bad(what)
    return v


def _opt_int(d: dict, key: str, what: str) -> int | None:
    v = d.get(key)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int):
        raise _bad(what)
    return v


def _confirm(d, n: int) -> Confirm:
    if not isinstance(d, dict):
        raise _bad(f"schedule #{n} confirm")
    w = f"schedule #{n} confirm."
    change, equals = _opt_int(d, "change", w + "change"), _opt_int(d, "equals", w + "equals")
    if change is not None and equals is not None:
        raise TestDefError(f"#{n}: use only one confirmation method, change or equals")
    field, reject = d.get("field"), d.get("reject_field")
    if change is None and equals is None:
        # 지상 보고로 처리를 확인할 수 없는 명령. 확인할 값이 없으므로 칸 이름도 받지 않는다: change를 빠뜨린 것과 구분한다
        if field is not None or reject is not None:
            raise TestDefError(f"#{n}: without a confirmation method (change or equals), field and reject_field are not written either")
    else:
        field = _text(field, w + "field")
        if reject is not None:
            reject = _text(reject, w + "reject_field")
    return Confirm(_text(d.get("app"), w + "app"), _text(d.get("packet"), w + "packet"), field, change, equals, reject,
                   _finite(d.get("period_s"), w + "period_s", True))


def _planned(d, n: int) -> Planned:
    if not isinstance(d, dict):
        raise _bad(f"schedule #{n}")
    at = _text(d.get("at"), f"schedule #{n} at")
    if not _AT.match(at):
        raise TestDefError(f"#{n}: cannot read the time '{at}' (AOS+<seconds>s or LOS-<seconds>s)")
    command = _text(d.get("command"), f"schedule #{n} command")
    if len(command.split()) < 2:
        raise _bad(f"schedule #{n} command")
    event = d.get("event")
    if event is not None:
        event = _text(event, f"schedule #{n} event")
    return Planned(n, at, command, _confirm(d.get("confirm"), n), event)


def _criteria(d) -> Criteria:
    if not isinstance(d, dict):
        raise _bad("criteria")
    known = {f.name: f for f in fields(Criteria)}
    kw = {}
    for k, v in d.items():
        if k not in known:
            raise _bad(f"criteria.{k}")
        if k == "tm_packet":
            kw[k] = _text(v, f"criteria.{k}")
        else:
            kw[k] = _finite(v, f"criteria.{k}", k in ("deadline_s", "tm_period_s", "nos3_clock_tol_s"))
        if known[k].type == "int":
            kw[k] = int(kw[k])
    return Criteria(**kw)


def _attitude(d, n_commands: int) -> AttitudeTask:
    if not isinstance(d, dict) or set(d) - {"sensor"} != {"commands", "target_q", "from", "to", "limit_deg"}:
        raise _bad("mission.attitude")
    commands = d["commands"]
    if not isinstance(commands, list) or not commands or len(set(map(repr, commands))) != len(commands):
        raise _bad("mission.attitude.commands")
    for c in commands:
        if isinstance(c, bool) or not isinstance(c, int) or not 1 <= c <= n_commands:
            raise TestDefError(f"mission.attitude.commands {c!r} is not a command number in the schedule (1–{n_commands})")
    q = d["target_q"]
    if not isinstance(q, list) or len(q) != 4:
        raise _bad("mission.attitude.target_q")
    q = tuple(_num(x, "mission.attitude.target_q") for x in q)
    if not all(math.isfinite(x) for x in q) or not any(q):
        raise _bad("mission.attitude.target_q")
    for key in ("from", "to"):
        if not isinstance(d[key], str) or not _AT.match(d[key]):
            raise TestDefError(f"mission.attitude.{key}: cannot read the time '{d[key]}' (AOS+<seconds>s or LOS-<seconds>s)")
    sensor = None
    if "sensor" in d:
        v = d["sensor"]
        if not isinstance(v, dict) or set(v) - {"commands"} != {"packet", "field"}:
            raise _bad("mission.attitude.sensor")
        on = v.get("commands", [])
        if (not isinstance(on, list) or len(set(map(repr, on))) != len(on)
                or any(isinstance(c, bool) or not isinstance(c, int) or c not in commands[:-1] for c in on)):
            raise TestDefError("mission.attitude.sensor.commands must be numbers of the attitude task commands other than the last one")
        sensor = Sensor(_text(v["packet"], "mission.attitude.sensor.packet"), _text(v["field"], "mission.attitude.sensor.field"),
                        tuple(on))
    return AttitudeTask(tuple(commands), q, d["from"], d["to"], _finite(d["limit_deg"], "mission.attitude.limit_deg", True),
                        sensor)


def _check_target(task: AttitudeTask, schedule: tuple[Planned, ...]) -> None:
    """자세 과업의 명령이 싣는 목표 쿼터니언이 target_q와 같은지 확인한다. 목표는 명령과 target_q 두 곳에 적는다:
    다르면 위성이 향하는 자세와 자세오차를 재는 기준이 달라진다."""
    for p in schedule:
        m = _TARGET_ARGS.search(p.command) if p.index in task.commands else None
        if m is None:
            continue
        try:
            commanded = tuple(float(x) for x in m.groups())
        except ValueError:
            commanded = None
        if commanded != task.target_q:
            raise TestDefError(f"#{p.index}: the target quaternion of the command differs from mission.attitude.target_q")


def _file(d, n_commands: int) -> FileTask:
    if not isinstance(d, dict) or set(d) != {"command", "size_bytes", "min_pct"}:
        raise _bad("mission.file")
    command, size = d["command"], d["size_bytes"]
    if isinstance(command, bool) or not isinstance(command, int) or not 1 <= command <= n_commands:
        raise TestDefError(f"mission.file.command {command!r} is not a command number in the schedule (1–{n_commands})")
    if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
        raise _bad("mission.file.size_bytes")
    min_pct = _finite(d["min_pct"], "mission.file.min_pct", True)
    if min_pct > 100:
        raise _bad("mission.file.min_pct")
    return FileTask(command, size, min_pct)


def _mission(d, n_commands: int) -> Mission:
    if not isinstance(d, dict) or not d or not set(d) <= {"attitude", "file"}:
        raise _bad("mission")
    return Mission(_attitude(d["attitude"], n_commands) if "attitude" in d else None,
                   _file(d["file"], n_commands) if "file" in d else None)


def _build(raw) -> TestDef:
    if not isinstance(raw, dict):
        raise _bad("top level")
    baseline = raw.get("baseline")
    if baseline is not None:
        baseline = _text(baseline, "baseline")
    approved = raw.get("approved")
    if not isinstance(approved, dict):
        raise _bad("approved")
    condition = raw.get("condition")
    if condition is not None:
        if not isinstance(condition, dict):
            raise _bad("condition")
        if set(condition) != {"kind", "item", "value"}:
            raise _bad("condition")
        kind, item = condition["kind"], condition["item"]
        if (kind, item) != ("ot", "pointing_bias_deg"):
            raise TestDefError(f"The changed condition '{kind}/{item}' cannot be applied yet (the first version supports ot/pointing_bias_deg)")
        _num(condition.get("value"), "condition.value")
    elif baseline is not None:
        raise TestDefError("A comparison test needs a changed condition (for a baseline test, leave baseline empty)")
    if condition is not None and baseline is None:
        raise TestDefError("A baseline test has no changed condition (for a comparison test, set baseline)")
    pas = raw.get("pass")
    if not isinstance(pas, dict):
        raise _bad("pass")
    sched = raw.get("schedule")
    if not isinstance(sched, list) or not sched:
        raise _bad("schedule")
    schedule = tuple(_planned(p, i) for i, p in enumerate(sched, 1))
    criteria = _criteria(raw.get("criteria", {}))
    for p in schedule:
        if criteria.deadline_s < p.confirm.period_s + 2:
            raise TestDefError(f"#{p.index}: the verdict deadline {criteria.deadline_s:g} s is shorter than the report period "
                               f"{p.confirm.period_s:g} s + 2 s, so the command cannot be confirmed")
    test_id = raw.get("id")
    if not isinstance(test_id, str) or not _ID.fullmatch(test_id):
        raise _bad("id")
    mission = _mission(raw["mission"], len(schedule)) if "mission" in raw else None
    if mission is not None and mission.attitude is not None:
        _check_target(mission.attitude, schedule)
    return TestDef(test_id, _text(raw.get("title"), "title"), baseline,
                   approved, condition, _num(pas.get("aos_tt"), "pass.aos_tt"), schedule, criteria, mission)


def load(path: Path) -> TestDef:
    path = Path(path)
    try:
        return _build(yaml.safe_load(path.read_text(encoding="utf-8")))
    except TestDefError as e:
        raise TestDefError(f"{path.name}: {e}") from None
    except (yaml.YAMLError, OSError, UnicodeDecodeError) as e:
        raise TestDefError(f"{path.name}: cannot read ({e})") from None


def schedule_key(td: TestDef) -> str:
    body = {"approved": td.approved, "pass_aos_tt": td.pass_aos_tt,
            "schedule": [asdict(p) for p in td.schedule]}
    if td.mission is not None:      # 임무 과업이 없는 시험의 열쇠는 그대로 둔다(이미 기록한 근거 묶음과 맞아야 한다)
        body["mission"] = asdict(td.mission)
    raw = json.dumps(body, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def load_all(folder: Path) -> dict[str, TestDef]:
    out: dict[str, TestDef] = {}
    files: dict[str, str] = {}
    for p in sorted(Path(folder).glob("*.yaml")):
        td = load(p)
        if td.id in out:
            raise TestDefError(f"Test number {td.id} appears in both {files[td.id]} and {p.name}")
        files[td.id] = p.name
        out[td.id] = td
    for td in out.values():
        if td.baseline is None:
            continue
        base = out.get(td.baseline)
        if base is None:
            raise TestDefError(f"Baseline test {td.baseline} of {td.id} does not exist")
        if schedule_key(td) != schedule_key(base):
            raise TestDefError(f"{td.id} and its baseline test {td.baseline} differ in approved baseline, pass or command schedule")
    return out

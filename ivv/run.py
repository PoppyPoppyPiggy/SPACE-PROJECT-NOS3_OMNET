"""판정 시험 한 건을 실제로 돌린다. 바깥과 닿는 일은 모두 `Env`로 받아서, 시험에서는 가짜로 바꾼다.

차례(설계 §5.7): 예비 점검, 같은 교신 구간 다시 맞추기, 진행 표시, NOS3 맞춤 기다리기, 조건 걸기, 교신 전 설정 읽기,
일정대로 명령 보내기, 기다리기, 기록 모으기, 판정, 조건과 진행 표시 풀기(언제나), 근거 묶음 쓰기.

`python3 ivv/run.py T-0117` 은 지금 도는 시뮬레이션의 궤도 시각·지향 방위 오차·명령을 실제로 바꾼다.
"""
from __future__ import annotations

import importlib.util
import json
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

if str(REPO / "console") not in sys.path:
    sys.path.insert(0, str(REPO / "console"))

from ivv import attacks, bundle, chain, collect, equip, judge, ledger, mission, orbit, testdef  # noqa: E402

import ivv_view  # noqa: E402

SETTLE_S = 30
SYNC_POLL_S = 2
SYNC_CUTOFF_S = 30                 # NOS3 맞춤은 교신 시작 이만큼 전까지 기다린다
DOCKER_TIMEOUT_S = 30
HOP_KEYS = {"rf": "S3@space", "sat": "S3@sat"}
DEFAULT_TM_ENABLE_EL = 8.0
CLEAR_TRIES = 3
PAD_S = 60
DEFAULT_LIVE = REPO / "live_ot"
CLEAR_FAILED_TEXT = "지향 방위 오차를 되돌리지 못했다: 비행역학(FDS) 셸에서 bias 0을 직접 입력한다"
NOTE_EVENTS_UNREAD = "탑재 처리 기록을 읽지 못했다: 처리 지연 대신 왕복시간으로 판정한다"
NOTE_ORBIT_MOVED = "시험 중에 궤도 시각이 다시 바뀌었다"
NOTE_SCENARIO_UNREAD = "시나리오 파일을 다시 읽지 못해 교신 구간이 유지됐는지 확인할 수 없다"
ATTITUDE_WAIT_S = 120              # 42는 자세 기록을 4 KiB씩 모아 쓴다: 마지막 줄이 최대 80초쯤 늦게 파일에 보인다
ATTITUDE_POLL_S = 5
NOTE_ATTITUDE_UNREAD = "42의 자세 기록을 읽지 못했다: 자세오차를 판정하지 않는다"
NOTE_ATTITUDE_SHORT = "42의 자세 기록이 평가 구간의 일부에만 있다"
NOTE_ATTITUDE_NONE = "42의 자세 기록에 평가 구간의 표본이 없다"
NOTE_ATTITUDE_JOINED = "42의 시각 기록이 자세 기록보다 늦게 쓰여, 표본 {n}개의 시각은 기록 간격으로 이어 붙였다"
NOTE_FILE_SIZE = "수신한 CFDP 메타데이터의 파일 크기({seen}바이트)가 시험 정의({want}바이트)와 다르다"
NOTE_SEND_FAILED = "명령 #{n}의 송신 요청이 실패했다: {why}"
NOTE_SEND_FAILED_BUT_SEEN = "명령 #{n}의 송신 요청은 실패로 끝났지만 COSMOS 송신이나 그 뒤 단계의 기록이 있다: {why}"
NOTE_NOT_EMITTED = "명령 #{n}의 송신 요청은 수락됐지만 COSMOS가 이 명령을 송신한 기록이 없다"
NOTE_SENSOR = "별 추적기가 과업 구간의 보고 {n}개 가운데 {bad}개에서 유효하지 않다고 보고했다"
NOTE_SENSOR_SILENT = "과업을 시작할 때의 별 추적기 보고가 없어 그때의 유효 여부를 확인하지 못했다"
NOTE_SENSOR_START = "과업을 시작할 때 별 추적기가 유효하지 않다고 보고했다"
NOTE_TASK_LOST = "자세 과업을 시작하는 명령 가운데 위성에 도달하지 않은 명령이 있다: {which}"
RELAY_HINT = "live_ot/nos3/nos3.sh relay 로 COSMOS 명령 중계를 다시 시작한다"
GPS_CONTAINER = "sc01_gps"         # 42의 값을 NOS3 시각과 함께 기록하는 모의기. nos3.sh sync가 시각 차를 재는 기록이다
GPS_WINDOW_S = 6                   # 시각 차를 잴 때 읽는 기록의 길이(nos3.sh sync와 같다)
CLOCK_POLL_S = 10                  # 교신 시작부터 기록을 모을 때까지 NOS3 시각 차를 이 간격으로 다시 잰다
CLOCK_GUARD_S = 5                  # 예정된 명령이 이 안으로 다가오면 재지 않는다(재는 일이 명령을 늦추지 않게)
NOS3_CLOCK_SLIPPED = "NOS3 시각이 벽시계보다 {s:.1f}초 {way}"
NOS3_CLOCK_OFF = "시험 중 NOS3 시각이 벽시계보다 최대 {s:.1f}초 {way}(허용 기준 {tol:g}초)"
NOS3_CLOCK_UNREAD = "NOS3 시각을 잴 수 없다"
NOTE_CLOCK_OK = "시험 중 NOS3 시각과 벽시계의 차는 최대 {s:.1f}초였다(허용 기준 {tol:g}초, 측정 {n}회{unread})"
NOTE_CLOCK_UNREAD = " 가운데 {k}회는 재지 못했다"
NOS3_CLOCK_HINT = "live_ot/nos3/nos3.sh sync 로 시각 차를 확인한다"
STALL_S = 10                       # 관측점 수집 파일이 이보다 오래 그대로면 시뮬레이션이 멈춘 것이다(기록 사이는 2초를 넘지 않는다)
_LIMIT_UNITS = {"ms": 0.001, "s": 1.0, "min": 60.0, "h": 3600.0, "d": 86400.0}
USAGE = "사용법: python3 ivv/run.py <시험 번호> [--live <실행 폴더>]"
_state = {"cleaning": False, "signaled": False, "clear_failed": False, "claimed": False}
_UNREAD_BOX = {"label": judge.UNKNOWN, "rows": [], "note": "아직 읽지 않았다"}


class RunError(Exception):
    """사람이 읽는 까닭. 이 경우 조건은 걸리기 전이거나 이미 풀렸다."""


@dataclass
class Env:
    run: Callable          # (argv) -> (반환 코드, 출력)
    sleep: Callable        # (초)
    now: Callable          # () -> 벽시계 unix 초
    runtime: Path
    results: Path
    run_dir: Path
    gsw_ip: str
    azel: Callable
    follow_ok: Callable    # () -> NOS3 따라가기가 살아 있는가
    link_for: Callable     # (t0_sim, t1_sim) -> LinkMonitor
    decode: Callable       # (tm_log, packets) -> 풀어 낸 보고들
    events: Callable       # (since_unix, clock0) -> 탑재 처리 기록들
    profile: Callable      # (시험의 승인 번호들) -> 승인 임무 프로파일 또는 None
    dt_box: Callable       # (시험의 승인 번호들) -> 배포본 불일치(DT&E) 표
    attitude: Callable | None = None   # (목표 쿼터니언, epoch, clock0) -> ((시각, 자세오차°, 쿼터니언)들, 이어 붙인 수) 또는 None
    sim_limit: float | None = None     # 시뮬레이션 시간 한도(초). None이면 한도를 모른다
    capture_age: Callable | None = None   # () -> 관측점 수집 파일에 마지막 기록이 쓰인 뒤 지난 시간(초). 모르면 None
    nos3_clock: Callable | None = None    # () -> 지금 잰 NOS3 시각 − 벽시계에서 기동 때 잰 값을 뺀 것(초). 잴 수 없으면 None
    read_spec: Callable | None = None     # (승인 번호들) -> spec을 읽는 함수(ledger.reader). DB 기록 변조의 되돌릴 값을 읽는다
    request_of: Callable | None = None    # (승인 번호들) -> 시험 요청 번호 또는 None(시험 DB 기록 변조의 행)
    ip: dict | None = None                # 노드 -> 주소(링크 부문 시작 지점의 공격 명령)
    tc_frames: Callable | None = None     # (시뮬레이션 시각부터) -> [(시각, TC 프레임 16진)] 지상국 RF에서 관측한 상향 프레임


def _sleep_until(env: Env, t: float, watch: Callable | None = None) -> None:
    """t까지 기다린다. watch를 주면 기다리기 시작할 때와 그 뒤 CLOCK_POLL_S마다 부른다. t가 CLOCK_GUARD_S 안으로 다가오면
    부르지 않는다: watch가 그보다 오래 걸리지 않으면 t를 넘기지 않는다."""
    while (d := t - env.now()) > 0:
        if watch is None or d <= CLOCK_GUARD_S:
            env.sleep(d)
            return
        watch()
        if (d := t - env.now()) > 0:
            env.sleep(min(d, CLOCK_POLL_S))


def _read_json(path: Path) -> dict | None:
    try:
        v = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return v if isinstance(v, dict) else None


def _claim(runtime: Path, marker: dict) -> None:
    """진행 표시를 배타적으로 만든다. 온전한 내용을 임시 파일에 쓴 뒤 한 번에 이름을 붙여, 빈 파일이 보이는 순간이 없다.
    이미 있으면 다른 시험이 먼저 잡은 것이다."""
    path = Path(runtime) / "ivv" / "active.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix="active.json.", suffix=".claim")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(marker, f, ensure_ascii=False, indent=2)
        os.chmod(tmp, 0o644)
        try:
            os.link(tmp, path)
        except FileExistsError:
            raise RunError("다른 판정 시험이 실행 중이다") from None
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _preflight(env: Env, td: testdef.TestDef) -> tuple[dict, Path | None]:
    rc, out = env.run(["pgrep", "-af", "opp_run.*live_ot"])
    # 시간 초과 문구는 명령을 되풀이하므로, 반환 코드 0과 pgrep 자신이 아닌 opp_run 줄이 함께 있어야 한다
    if rc != 0 or not any("opp_run" in ln and "pgrep" not in ln for ln in out.splitlines()):
        raise RunError("시뮬레이션이 실행 중이 아니다")
    if not env.follow_ok():
        raise RunError("NOS3 따라가기가 실행 중이 아니다")
    status, marker = bundle.marker_status(env.runtime)
    if status == "stale":
        raise RunError(bundle.stale_text(marker))
    if status == "live":
        raise RunError("다른 판정 시험이 실행 중이다")
    base = None
    if td.baseline:
        base = bundle.latest(env.results, td.baseline, testdef.schedule_key(td))
        if base is None:
            raise RunError(f"기준 시험 {td.baseline}의 근거 묶음이 없다")
    sc = _read_json(env.runtime / "scenario.json")
    if sc is None:
        raise RunError("시나리오 파일을 읽을 수 없다")
    if "clock0_unix" not in sc:
        raise RunError("현재 모델은 실행 중 궤도 시각 변경을 지원하지 않는다")
    refused = equip.relay_refuses(env.run, [p.command for p in td.schedule])
    if refused is None:
        raise RunError(f"실행 중인 COSMOS 명령 중계의 허용 목록을 읽지 못했다. {RELAY_HINT}")
    if refused:
        which = ", ".join(f"#{i}" for i in refused)
        raise RunError(f"실행 중인 COSMOS 명령 중계가 이 시험의 명령 {len(refused)}개를 수락하지 않는다({which}). {RELAY_HINT}")
    if not equip.relay_running(env.run):                 # 사본만 바뀌고 중계가 뜨지 못했으면 명령이 하나도 나가지 않는다
        raise RunError(f"COSMOS 컨테이너에서 명령 중계 프로세스를 찾지 못했다. {RELAY_HINT}")
    return sc, base


def _fits(env: Env, td: testdef.TestDef, geom: dict, epoch: float, clock0: float, started: float) -> None:
    """교신을 시작하기 전에, 아무것도 바꾸지 않고 거절할 것들: 시뮬레이션 시간 한도, 멈춘 시뮬레이션, 자세 평가 구간의 차례."""
    if env.sim_limit is not None:
        now_sim = started - clock0
        if now_sim >= env.sim_limit:
            raise RunError(f"시뮬레이션이 시간 한도({env.sim_limit:.0f}초)에 도달했다. 시뮬레이션을 다시 시작한다")
        end_sim = epoch + geom["los_tt"] + SETTLE_S + td.criteria.deadline_s - clock0
        if end_sim > env.sim_limit:
            raise RunError(f"시뮬레이션 시간 한도({env.sim_limit:.0f}초)까지 {env.sim_limit - now_sim:.0f}초 남았고 "
                           f"이 시험은 {end_sim - now_sim:.0f}초가 필요하다. 시뮬레이션을 다시 시작한다")
    age = env.capture_age() if env.capture_age is not None else None
    if age is not None and age > STALL_S:                # 프로세스는 있지만 시뮬레이션 시각이 가지 않는다(일시 정지 따위)
        raise RunError(f"관측점 수집 파일에 {age:.0f}초 동안 새 기록이 없다(실행 폴더 {env.run_dir.name}). "
                       "시뮬레이션이 멈췄는지 확인한다")
    a = td.mission.attitude if td.mission is not None else None
    if a is not None and (testdef.planned_time(a.start, geom["aos_tt"], geom["los_tt"])
                          >= testdef.planned_time(a.end, geom["aos_tt"], geom["los_tt"])):
        raise RunError(f"자세 평가 구간의 시작({a.start})이 끝({a.end})보다 이르지 않다")


def _way(d: float) -> str:
    return "뒤처졌다" if d < 0 else "앞섰다"


def _nos3_slip(env: Env, tol: float) -> str | None:
    """NOS3 시각이 기동 때 잰 시각 차에서 허용 기준(tol, 시험 정의의 판정 기준)보다 벗어났으면 그 문장, 아니면 None.
    재는 길이 없는 Env에서는 확인하지 않는다."""
    if env.nos3_clock is None:
        return None
    d = env.nos3_clock()
    if d is None:
        return NOS3_CLOCK_UNREAD
    return None if abs(d) <= tol else NOS3_CLOCK_SLIPPED.format(s=abs(d), way=_way(d))


def _not_synced(env: Env, epoch: float, tol: float) -> str | None:
    """NOS3가 이 시험의 궤도 시각으로 다시 떴고 그 시각이 벽시계와 맞으면 None, 아니면 기다리는 이유."""
    if not orbit.nos3_synced(_read_json(env.runtime / "nos3" / "time.json"), epoch):
        return "NOS3가 새 궤도 시각에 동기화되지 않았다"
    slip = _nos3_slip(env, tol)
    return f"{slip}. {NOS3_CLOCK_HINT}" if slip else None


def _clock_summary(samples: list[tuple[float, float | None]], tol: float) -> tuple[dict, str | None]:
    """시험 중에 잰 NOS3 시각 차들((시뮬레이션 시각, 차 또는 재지 못했으면 None))의 요약(record["nos3_clock"])과,
    위성 쪽 기록을 판정에 쓰지 못하는 이유(쓸 수 있으면 None).

    42와 비행 소프트웨어의 기록은 기동 때 잰 시각 차로 시뮬레이션 시각에 놓는다. NOS3가 실시간으로 돌지 못해 그 차가 한 번이라도
    허용 기준을 넘었으면 그 사이의 위성 쪽 기록은 지상 관측과 시각으로 대응시킬 수 없다. 교신 중에 벗어났다가 끝에 돌아온
    경우도 같다. 기록을 모으기 직전의 값을 재지 못한 경우에도 쓰지 않는다."""
    got = [(t, d) for t, d in samples if d is not None]
    at, worst = max(got, key=lambda s: abs(s[1])) if got else (None, None)
    seen = {"tol_s": tol, "n": len(samples), "unread": len(samples) - len(got), "worst_s": worst, "worst_at": at}
    if worst is not None and abs(worst) > tol:
        return seen, NOS3_CLOCK_OFF.format(s=abs(worst), way=_way(worst), tol=tol)
    return seen, NOS3_CLOCK_UNREAD if samples[-1][1] is None else None


def _clear_bias(env: Env) -> bool:
    for i in range(CLEAR_TRIES):
        try:
            if equip.set_bias(env.run, 0):
                return True
            if i + 1 < CLEAR_TRIES:
                env.sleep(1)
        except SystemExit:
            raise
        except BaseException:                        # Ctrl+C 같은 것도 다시 시도를 끊지 못한다
            pass
    return False


def _orbit_moved(path: Path, epoch: float, at_unix: float) -> str | None:
    """기록을 모을 때 시나리오를 다시 읽는다. 건 epoch와 다르거나 그 뒤에 또 옮긴 기록(jumps)이 있으면 그 까닭."""
    sc = _read_json(path)
    if sc is None:
        return NOTE_SCENARIO_UNREAD
    try:
        if abs(float(sc["epoch"]) - epoch) > orbit.EPOCH_MATCH_S:
            return NOTE_ORBIT_MOVED
    except (KeyError, TypeError, ValueError):
        return NOTE_SCENARIO_UNREAD
    for j in sc.get("jumps") or []:
        t = j.get("at_unix") if isinstance(j, dict) else None
        if isinstance(t, (int, float)) and not isinstance(t, bool) and t > at_unix:
            return NOTE_ORBIT_MOVED
    return None


def _keep_marker(runtime: Path, marker: dict) -> None:
    """조건을 되돌리지 못했다: 진행 표시를 지우지 않고 그렇다고 적어 둔다. 실행기가 끝나면(pid가 죽으면) 멈춘 표시가
    되어 새 시험을 막고, 콘솔은 지향 방위 오차를 확인한 뒤 지우라고 알린다."""
    try:
        bundle.write_active(runtime, {**marker, "bias_uncleared": True})
    except OSError:
        pass                                         # 쓰지 못해도 옛 진행 표시가 그대로 남아 같은 길로 막힌다


def _pcaps(t0: float, t1: float) -> list[dict]:
    try:
        import yaml
        cfg = yaml.safe_load((REPO / "live_ot" / "console.yaml").read_text(encoding="utf-8"))
        sites = [h["site"] for h in cfg["nos3"]["up"] + cfg["nos3"]["down"]]
        files = sorted({cfg["pcaps"][s]["file"] for s in sites})
    except Exception:
        files = []
    return [{"file": f, "t0": t0, "t1": t1} for f in files]


def _attitude_rows(env: Env, task: testdef.AttitudeTask, epoch: float, clock0: float, w1: float):
    """자세 기록이 평가 구간 끝(w1)까지 파일에 보일 때까지 잠깐 기다려 읽는다. 읽지 못하면 None."""
    if env.attitude is None:
        return None
    until = env.now() + ATTITUDE_WAIT_S
    while True:
        got = env.attitude(task.target_q, epoch, clock0)
        if got is None or (got[0] and got[0][-1][0] >= w1) or env.now() >= until:
            return got
        env.sleep(ATTITUDE_POLL_S)


def _mission_record(env: Env, td: testdef.TestDef, geom: dict, epoch: float, clock0: float, chains: list,
                    tm_log, reports: list[dict] = ()) -> tuple[dict, list[str], dict[str, str]]:
    """임무 과업의 기록(record["mission"]), 실행기 기록 문장들, 근거 묶음에 함께 둘 원본 파일들.

    COSMOS가 내지 않은 명령(send_failed)은 운용자 명령이 관측점에 남아도 과업에서는 송신하지 못한 명령으로 본다."""
    m, notes, files = td.mission, [], {}
    aos, los = orbit.to_sim(geom["aos_tt"], epoch, clock0), orbit.to_sim(geom["los_tt"], epoch, clock0)
    sent = {c.index: c.sent_to_sat for c in chains}
    out = {"aos": aos, "los": los}

    def sim(at: str) -> float:
        return orbit.to_sim(testdef.planned_time(at, geom["aos_tt"], geom["los_tt"]), epoch, clock0)

    if m.attitude is not None:
        w0, w1 = sim(m.attitude.start), sim(m.attitude.end)
        got = _attitude_rows(env, m.attitude, epoch, clock0, w1)
        if got is None:
            out["attitude"] = None
            notes.append(NOTE_ATTITUDE_UNREAD)
        else:
            rows, tail = got                             # tail: 시각을 이어 붙인 끝쪽 표본의 수
            shown = [r for r in rows if aos <= r[0] <= w1]
            joined = sum(1 for r in rows[len(rows) - tail:] if aos <= r[0] <= w1) if tail else 0
            stats = mission.attitude_stats([(t, e) for t, e, _q in rows], w0, w1, m.attitude.limit_deg, show0=aos)
            stats.update(target_q=list(m.attitude.target_q), joined=joined,
                         unsent=[i for i in m.attitude.commands if sent.get(i) is None])
            sensor = m.attitude.sensor
            if sensor is not None and not stats["unsent"]:
                mode = m.attitude.start_command
                seen = [(r["t"], r["values"].get(sensor.field)) for r in reports if r["packet"] == sensor.packet]
                stats["sensor"] = found = mission.sensor_validity(seen, sent.get(mode), w1)
                # 도달한 명령: 위성 수신, 탑재 처리, 처리 확인 보고 가운데 하나라도 기록에 있다(명령 판정과 같은 기준)
                arrived = {c.index for c in chains if judge.depth(c, "analyst") >= 3}
                found["lost"] = mission.lost_commands(found, mode, sensor.commands, arrived)
                if found["lost"]:
                    notes.append(NOTE_TASK_LOST.format(which=", ".join(f"#{i}" for i in found["lost"])))
                if found["at_start"] is None:
                    notes.append(NOTE_SENSOR_SILENT)
                elif not found["at_start"]:
                    notes.append(NOTE_SENSOR_START)
                if found["valid"] < found["n"]:
                    notes.append(NOTE_SENSOR.format(n=found["n"], bad=found["n"] - found["valid"]))
            out["attitude"] = stats
            if not stats["complete"]:
                notes.append(NOTE_ATTITUDE_SHORT if stats["n"] else NOTE_ATTITUDE_NONE)
            if joined:
                notes.append(NOTE_ATTITUDE_JOINED.format(n=joined))
            files["attitude.csv"] = "sim_s,q1,q2,q3,q4,error_deg\n" + "".join(
                f"{t:.3f},{q[0]:.9g},{q[1]:.9g},{q[2]:.9g},{q[3]:.9g},{e:.4f}\n" for t, e, q in shown)
    if m.file is not None:
        out["file"], timed = collect.file_record(tm_log, sent.get(m.file.command), m.file.size_bytes, m.file.min_pct, los)
        if out["file"]["meta_size"] not in (None, m.file.size_bytes):
            notes.append(NOTE_FILE_SIZE.format(seen=out["file"]["meta_size"], want=m.file.size_bytes))
        if timed:
            files["file_pdus.csv"] = "sim_s,offset,length\n" + "".join(f"{t:.3f},{off},{n}\n" for t, off, n in timed)
    return out, notes, files


def run_test(env: Env, td: testdef.TestDef, text: str) -> Path:
    sc, base_dir = _preflight(env, td)
    clock0 = float(sc["clock0_unix"])
    profile = env.profile(td.approved)
    tm_el = (profile or {}).get("tm_enable_el_deg") or DEFAULT_TM_ENABLE_EL
    try:
        geom = orbit.pass_geometry(env.azel, sc, td.pass_aos_tt, tm_el)
    except ValueError as e:
        raise RunError(str(e)) from None
    started = env.now()
    epoch = orbit.replay_epoch(geom["aos_tt"], started)
    _fits(env, td, geom, epoch, clock0, started)
    aos = orbit.to_sim(geom["aos_tt"], epoch, clock0)
    los = orbit.to_sim(geom["los_tt"], epoch, clock0)
    tm_on = orbit.to_sim(geom["tm_on_tt"], epoch, clock0)
    marker = {"test": td.id, "run": env.run_dir.name, "pid": os.getpid(), "started_unix": started,
              "aos_sim": aos, "los_sim": los, "tm_on_sim": tm_on, "max_el": geom["max_el"],
              "length_s": geom["length_s"], "mismatch": {"dt": dict(_UNREAD_BOX), "ot": dict(_UNREAD_BOX)}}
    _claim(env.runtime, marker)                      # 여기부터 어디서 멈추든 finally가 푼다
    _state["claimed"] = True                         # 이 뒤의 RunError는 거절이 아니라 중간에 멈춘 것이다

    cond = None
    result = None
    try:
        jump = orbit.apply_epoch(env.runtime / "scenario.json", epoch, started, td.id)
        # NOS3가 새 궤도 시각에 맞춰질 때까지. 조건은 그 뒤에 건다.
        limit = epoch + geom["aos_tt"] - SYNC_CUTOFF_S
        tol = td.criteria.nos3_clock_tol_s
        while (why := _not_synced(env, epoch, tol)) is not None:
            if env.now() >= limit:
                raise RunError(why)
            env.sleep(SYNC_POLL_S)

        applied = None
        if td.condition is not None and attacks.timing(td.condition) == "before":
            read = env.read_spec(td.approved) if env.read_spec is not None else (lambda spec: None)
            request = env.request_of(td.approved) if env.request_of is not None else None
            cond = attacks.Applied(td.condition)             # 거는 도중에 멈춰도 finally가 되돌리게 먼저 둔다
            try:
                applied = attacks.apply_before(env.run, td.condition, td.approved, read, request, env.now)
            except attacks.ConditionError as e:
                raise RunError(str(e)) from None
            cond = applied
            print(f"조건 적용: {attacks.describe(td.condition)}")
        elif td.condition is not None:
            cond = attacks.Applied(td.condition)            # 교신 중에 건다(아래 명령 순서에 끼운다)

        read_unix = env.now()
        bias = equip.read_bias(env.run)
        mismatch = {"dt": env.dt_box(td.approved), "ot": equip.ot_box(profile, bias, read_unix)}
        marker["mismatch"] = mismatch
        bundle.write_active(env.runtime, marker)

        clock: list[tuple[float, float | None]] = []     # 교신 시작부터 잰 (시뮬레이션 시각, NOS3 시각 차 또는 None)

        def watch() -> None:
            if env.now() >= epoch + geom["aos_tt"]:
                clock.append((env.now() - clock0, env.nos3_clock()))
        watching = watch if env.nos3_clock is not None else None

        failed = {}                                      # 명령 번호 -> 중계나 경로가 응답한 줄(송신 요청이 실패한 것만)
        plan = [(testdef.planned_time(p.at, geom["aos_tt"], geom["los_tt"]), 0, "cmd", p) for p in td.schedule]
        if cond is not None and attacks.timing(cond.cond) == "timed":
            for at, action in attacks.events(cond.cond):
                plan.append((testdef.planned_time(at, geom["aos_tt"], geom["los_tt"]), 1, action, None))
        sent_sim = {}                                    # 계획 명령 번호 -> 송신한 시뮬레이션 시각(재전송할 프레임을 찾는다)
        for tt, _, action, p in sorted(plan, key=lambda x: (x[0], x[1])):
            _sleep_until(env, epoch + tt, watching)
            if p is not None:
                sent_sim[p.index] = orbit.to_sim(tt, epoch, clock0)
                ok, why = equip.send_command(env.run, env.gsw_ip, p.command)   # 실패해도 다음 명령으로 간다
                if not ok:
                    failed[p.index] = why or "응답이 없다"   # 판정에는 쓰지 않는다: 송신 여부는 관측 기록으로 정한다
                continue

            def frames(n: int, _sent=sent_sim):
                t = _sent.get(n)
                if t is None or env.tc_frames is None:
                    return None
                got = env.tc_frames(t)
                return got[0][1] if got else None
            attacks.fire(env.run, cond, action, gsw_ip=env.gsw_ip, ip=env.ip or {}, frames=frames,
                         seconds=max(1.0, geom["los_tt"] - tt), now=env.now)
            print(f"조건 {action}: {attacks.describe(cond.cond)} → {cond.outcome[-1] if cond.outcome else ''}")
        _sleep_until(env, epoch + geom["los_tt"] + SETTLE_S + td.criteria.deadline_s, watching)

        if watching:
            watch()                                      # 기록을 모으기 직전에 한 번 더 잰다(모으는 동안의 지연은 섞지 않는다)
        seen, slip = _clock_summary(clock, tol) if clock else (None, None)
        link = env.link_for(aos - PAD_S, los + PAD_S)
        end = getattr(link, "capture_end", None)       # 읽은 수집 파일들의 마지막 기록 시각. 기록이 없으면 0이다
        if end is not None and end < los:                # 수집이 교신 중에 끊겼다: 못 받은 것과 안 온 것을 가릴 수 없다
            if end <= 0:
                raise RunError(f"관측점 수집 파일에 기록이 없다. 실행 폴더 {env.run_dir.name}의 수집 파일을 확인한다")
            raise RunError(f"관측점 수집이 교신이 끝나기 {los - end:.0f}초 전에 끝났다. 시뮬레이션이 멈췄는지 확인한다")
        cmds = link.command_chains()
        sensor = td.mission.attitude.sensor if td.mission is not None and td.mission.attitude is not None else None
        packets = {p.confirm.packet for p in td.schedule} | {td.criteria.tm_packet} | ({sensor.packet} if sensor else set())
        reports = env.decode(link.tm_log, packets)
        notes = []
        events = env.events(started, clock0)             # None: 읽지 못했다(빈 목록은 읽었는데 없다)
        if events is None:
            notes.append(NOTE_EVENTS_UNREAD)
        chains, classes = chain.build_chains(td, aos, los, cmds, reports, events, HOP_KEYS)
        chains, note = collect.trust_proc(chains)
        if note:
            notes.append(note)
        for c in chains:                                 # 실행기가 받은 응답과 관측 기록을 함께 적는다. 판정은 관측 기록을 따른다
            why = failed.get(c.index)
            if why is not None:
                recorded = c.sent is not None and not c.send_failed       # COSMOS 송신이나 그 뒤 단계가 관측됐다
                notes.append((NOTE_SEND_FAILED_BUT_SEEN if recorded else NOTE_SEND_FAILED).format(n=c.index, why=why))
            elif c.send_failed:
                notes.append(NOTE_NOT_EMITTED.format(n=c.index))
        tm = chain.tm_stats(reports, td.criteria.tm_packet, td.criteria.tm_period_s, tm_on, los, classes["auto"])
        record = {"chains": chains, "tm": tm, "classes": classes}
        if seen is not None:                             # 잰 값은 유효한 시험에서도 근거로 남긴다
            record["nos3_clock"] = seen
            notes.append(slip or NOTE_CLOCK_OK.format(
                s=abs(seen["worst_s"]), tol=tol, n=seen["n"],
                unread=NOTE_CLOCK_UNREAD.format(k=seen["unread"]) if seen["unread"] else ""))
        if slip:                                         # 위성 쪽 기록 전체를 판정에 쓰지 않는다(judge_all이 이 문장으로 유보한다)
            record["invalid"] = slip
        files = {}
        if td.mission is not None:
            record["mission"], more, files = _mission_record(env, td, geom, epoch, clock0, chains, link.tm_log, reports)
            notes += more
        if clock:
            files["nos3_clock.csv"] = "sim_s,diff_s\n" + "".join(
                f"{t:.1f},{'' if d is None else format(d, '.3f')}\n" for t, d in clock)

        base = bundle.read(base_dir) if base_dir is not None else None
        this_pass = {"max_el": geom["max_el"], "length_s": geom["length_s"]}
        same = ivv_view.same_pass(this_pass, base["manifest"].get("pass") if base else None, td.criteria)
        moved = _orbit_moved(env.runtime / "scenario.json", epoch, jump["at_unix"])
        if moved:                                        # 시험 중에 궤도 시각이 또 바뀌었다: 같은 하늘 길이 아니다
            same = False
            notes.append(moved)
        verdicts = {v: judge.judge_all(record, base["record"] if base else None, v, math.inf, td, same)
                    for v in judge.VIEWS}
        result = (record, verdicts, mismatch, notes, base, files)
    finally:
        _state["cleaning"] = True
        uncleared = cond is not None                     # 되돌린 것을 확인하기 전까지는 걸려 있다고 본다
        try:
            if cond is not None:
                request = env.request_of(td.approved) if (env.request_of is not None and cond.cond["entry"] == "ote") else None
                if cond.cond["kind"] == "pointing_bias_deg":
                    done = _clear_bias(env)
                    if done:
                        cond.cleared_unix = env.now()
                else:
                    done = attacks.clear(env.run, cond, td.approved, request, env.now, CLEAR_TRIES, env.sleep, env.ip)
                if done:
                    uncleared = False
                    print(f"{attacks.describe(cond.cond)}: 적용 시각 {cond.applied_unix}, 해제 시각 {cond.cleared_unix}")
                else:
                    text = CLEAR_FAILED_TEXT if cond.cond["kind"] == "pointing_bias_deg" else \
                        f"조건을 되돌리지 못했다: {attacks.describe(cond.cond)}. 해당 노드에서 직접 되돌린다"
                    print(text, file=sys.stderr)
                    print(text)
        finally:
            if uncleared:
                _state["clear_failed"] = True
                _keep_marker(env.runtime, marker)        # 지우지 않는다: 멈춘 표시가 새 시험을 막는다
            else:
                bundle.clear_active(env.runtime)       # cleaning은 main이 핸들러를 되돌릴 때까지 켜 둔다

    record, verdicts, mismatch, notes, base, files = result
    manifest = {"baseline_run": base["manifest"].get("run") if base else None,
                # 판정에 쓴 기준 묶음을 가리킨다: 같은 실행 폴더에서 기준 시험을 다시 실행하면 그 폴더의 묶음이 바뀐다
                "baseline_finished_unix": base["manifest"].get("finished_unix") if base else None,
                "started_unix": started,
                "finished_unix": env.now(), "condition": cond.record() if cond is not None else None, "clock0_unix": clock0,
                "pass": {"aos_sim": aos, "los_sim": los, "tm_on_sim": tm_on, "max_el": geom["max_el"],
                           "length_s": geom["length_s"]},
                "pcaps": _pcaps(aos - PAD_S, los + PAD_S), "mismatch": mismatch, "notes": notes}
    return bundle.write(env.run_dir, td, text, record, verdicts, manifest, files)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _real_run(argv, timeout: float = DOCKER_TIMEOUT_S):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout,
                           start_new_session=True)       # 터미널의 Ctrl+C가 docker exec까지 닿지 않게
    except subprocess.TimeoutExpired:
        return 124, "시간 초과: " + " ".join(map(str, argv[:4]))
    except OSError as e:
        return 127, str(e)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _real_attitude(runtime: Path, target_q, epoch: float, clock0: float):
    """42가 쓴 자세 기록. NOS3를 이 시험의 궤도 시각으로 띄운 것이 아니면(time.json의 epoch가 다르면) 읽지 않는다."""
    timing = _read_json(runtime / "nos3" / "time.json")
    if not orbit.nos3_synced(timing, epoch):
        return None
    return collect.attitude_samples(collect.INOUT_42, timing, clock0, target_q)


def capture_age(run_dir: Path, now: float) -> float | None:
    """NOS3 관측점 수집 파일 가운데 가장 늦게 쓰인 것이 쓰인 뒤 지난 시간(초). 파일을 하나도 찾지 못하면 None이다.

    수집 파일은 기록마다 바로 쓰이고 기록 사이는 2초를 넘지 않는다. 오래 그대로면 시뮬레이션 시각이 가지 않는 것이다."""
    times = []
    for p in _pcaps(0.0, 0.0):
        try:
            times.append((Path(run_dir) / p["file"]).stat().st_mtime)
        except OSError:
            pass
    return now - max(times) if times else None


def nos3_clock_moved(run, runtime: Path, sync) -> float | None:
    """NOS3 시각 − 벽시계를 GPS 모의기 기록으로 다시 재서(nos3.sh sync와 같은 방법), 기동 때 잰 값(time.json의 offset)에서
    벗어난 양(초)을 돌려준다. 음수면 NOS3가 벽시계보다 뒤처진 것이다. 잴 수 없으면 None이다(42가 돌지 않는다).

    sync는 tools/space/nos3_sync.py 모듈이다(읽기만 한다)."""
    timing, sc = _read_json(Path(runtime) / "nos3" / "time.json"), _read_json(Path(runtime) / "scenario.json")
    rc, out = run(["docker", "logs", "-t", "--since", f"{GPS_WINDOW_S}s", GPS_CONTAINER])
    if rc != 0 or timing is None or sc is None:
        return None
    try:
        m = sync.measure(sync.parse_gps(out.splitlines()), sc)
        return float(m["offset_s"]) - float(timing.get("offset") or 0.0) if m.get("ok") else None
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return None


def sim_time_limit(ini: Path) -> float | None:
    """omnetpp.ini의 sim-time-limit(초). 없거나 읽지 못하면 None이다. 주석으로 막은 줄은 읽지 않는다."""
    try:
        m = re.search(r"^[ \t]*sim-time-limit[ \t]*=[ \t]*([0-9]+(?:\.[0-9]+)?)[ \t]*(ms|s|min|h|d)\b",
                      Path(ini).read_text(encoding="utf-8"), re.M)
    except (OSError, UnicodeDecodeError):
        return None
    return float(m.group(1)) * _LIMIT_UNITS[m.group(2)] if m else None


def runtime_of(live: Path) -> Path:
    """콘솔과 같은 규칙: LIVE_RUNTIME이 있으면 그것, 없으면 실행 폴더의 runtime."""
    return Path(os.environ.get("LIVE_RUNTIME") or Path(live) / "runtime")


def build_env(live: Path = DEFAULT_LIVE) -> Env:
    """진짜 Env. 이것을 만드는 것만으로는 아무것도 바꾸지 않는다. live는 콘솔이 넘긴 실행 폴더다."""
    import acceptance
    import dbview
    import nos3_link
    import space
    live = Path(live)
    runs = _load("ivv_runs", REPO / "tools" / "runs.py")
    e6 = _load("ivv_e6", REPO / "experiments" / "e6_impact.py")
    ot_sim = _load("ivv_ot_sim", live / "services" / "ot_sim.py")
    sync = _load("ivv_nos3_sync", REPO / "tools" / "space" / "nos3_sync.py")
    runtime = runtime_of(live)
    results = live / "results"
    try:
        run_dir = runs.resolve_run_dir(None, results / "LATEST")
    except SystemExit:
        raise RunError(f"실행 폴더를 정할 수 없다: {results / 'LATEST'}를 확인한다") from None
    ip = runs.bindings_ip(live / "simulations" / "generated" / "bindings.json")
    sot = runs.load_sot()
    flows = sot["flows"]
    points = (sot["explain"] or {}).get("acceptance") or []

    run = _real_run

    def db(node: str, sql: str):
        """업무 DB를 관리 경로로 읽는다(select만). 읽지 못하면 None."""
        try:
            return dbview.query(node, sql, run)
        except dbview.DbError:
            return None

    return Env(
        run=run, sleep=time.sleep, now=time.time, runtime=runtime, results=results, run_dir=run_dir,
        gsw_ip=ip["jn-gsw"], azel=ot_sim.orbit_azel,
        follow_ok=lambda: space.follow_running(runtime / "nos3" / "follow.pid"),
        link_for=lambda t0, t1: collect.replay_link(e6, run_dir, ip, flows, t0, t1),
        decode=lambda tm_log, packets: chain.decode_reports(tm_log, nos3_link.dictionary(), packets),
        events=lambda since, clock0: collect.fsw_events(run, since, clock0),
        profile=lambda approved: ledger.profile(db, (approved or {}).get("profile")),
        dt_box=lambda approved: ledger.dt_box(acceptance.check, points, ledger.reader(db, approved or {})),
        attitude=lambda target_q, epoch, clock0: _real_attitude(runtime, target_q, epoch, clock0),
        sim_limit=sim_time_limit(live / "simulations" / "omnetpp.ini"),
        capture_age=lambda: capture_age(run_dir, time.time()),
        nos3_clock=lambda: nos3_clock_moved(run, runtime, sync),
        read_spec=lambda approved: ledger.reader(db, approved or {}),
        request_of=lambda approved: ledger.request_of(db, approved or {}),
        ip=ip,
        tc_frames=lambda t_from: collect.tc_frames(e6, run_dir, ip, flows, t_from))


def _on_signal(signum, _frame):
    if _state["signaled"] or _state["cleaning"]:
        return                                       # 정리하는 동안 다시 와도 끊지 않는다
    _state["signaled"] = True
    raise SystemExit(128 + signum)


def _parse(args: list[str]) -> tuple[str, Path] | None:
    """<시험 번호> [--live <실행 폴더>]. 실행 폴더는 콘솔처럼 저장소 루트 기준이다(절대 경로면 그대로)."""
    test, live, it = None, None, iter(args)
    for a in it:
        if a == "--live":
            live = next(it, None)
            if not live:
                return None
        elif test is None and not a.startswith("-"):
            test = a
        else:
            return None
    if test is None:
        return None
    return test, (REPO / live) if live else DEFAULT_LIVE


def _write_last(runtime: Path, test: str, finished: float, outcome: str, message: str) -> None:
    """runtime/ivv/last.json: 시나리오 탭이 '마지막 시험' 한 줄로 보인다. 못 써도 실행기의 끝맺음은 그대로다."""
    try:
        bundle.write_last(runtime, {"test": test, "finished_unix": float(finished), "outcome": outcome,
                                    "message": message})
    except (OSError, TypeError, ValueError) as e:
        print(f"마지막 시험 기록을 쓰지 못했다: {e}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    parsed = _parse(sys.argv[1:] if argv is None else argv)
    if parsed is None:
        print(USAGE, file=sys.stderr)
        return 2
    test, live = parsed
    runtime = runtime_of(live)
    path = REPO / "ivv" / "tests" / f"{test}.yaml"
    try:
        td = testdef.load(path)
        text = path.read_text(encoding="utf-8")
    except (testdef.TestDefError, OSError) as e:
        msg = f"시험 정의를 읽을 수 없다: {e}"
        print(msg, file=sys.stderr)
        _write_last(runtime, test, time.time(), "refused", f"시작하지 않았다: {msg}")
        return 2
    sigs = [signal.SIGINT, signal.SIGTERM]
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:       # nohup으로 띄웠으면 그 뜻을 따른다
        sigs.append(signal.SIGHUP)
    old = {sig: signal.signal(sig, _on_signal) for sig in sigs}
    _state.update(cleaning=False, signaled=False, clear_failed=False, claimed=False)
    rc, env = 0, None
    outcome, message = "failed", "종료 상태를 알 수 없다"
    try:
        env = build_env(live)
        folder = run_test(env, td, text)
        print(folder)
        outcome, message = "ok", f"판정을 마치고 근거 묶음을 기록했다({Path(folder).parent.parent.name})"
    except RunError as e:
        print(str(e), file=sys.stderr)
        rc = 2
        outcome, message = ("failed", f"중단됐다: {e}") if _state["claimed"] else ("refused", f"시작하지 않았다: {e}")
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 1
        outcome, message = "stopped", "중지 신호를 받아 종료했다"
    except Exception as e:
        traceback.print_exc()
        rc = 1
        outcome, message = "failed", f"예기치 않은 오류로 중단됐다({type(e).__name__}: {e})"
    finally:
        _state["cleaning"] = True                        # 마지막 기록을 쓰는 동안 오는 신호는 끊지 않는다
        try:
            if _state["clear_failed"]:
                outcome, message = "failed", f"{message}. {CLEAR_FAILED_TEXT}"
            rt = getattr(env, "runtime", None) or runtime
            now = getattr(env, "now", None)
            _write_last(Path(rt), test, now() if callable(now) else time.time(), outcome, message)
        finally:
            for sig, h in old.items():
                signal.signal(sig, h)
    return 3 if _state["clear_failed"] else rc


if __name__ == "__main__":
    sys.exit(main())

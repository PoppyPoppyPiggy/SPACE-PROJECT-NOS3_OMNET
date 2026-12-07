"""Actually runs one judgment test. Everything that touches the outside comes in through `Env`, so tests replace it with fakes.

Order (design §5.7): pre-check, matching the same pass again, progress marker, waiting for the NOS3 match, setting conditions, reading settings before the pass,
sending commands on schedule, waiting, gathering records, verdict, clearing conditions and the progress marker (always), writing the evidence bundle.

`python3 ivv/run.py T-0117` actually changes the orbit time, pointing azimuth error and commands of the running simulation.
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

from ivv import bundle, chain, collect, equip, judge, ledger, mission, orbit, testdef  # noqa: E402

import ivv_view  # noqa: E402

SETTLE_S = 30
SYNC_POLL_S = 2
SYNC_CUTOFF_S = 30                 # the NOS3 match is waited for until this long before the pass starts
DOCKER_TIMEOUT_S = 30
HOP_KEYS = {"rf": "S3@space", "sat": "S3@sat"}
DEFAULT_TM_ENABLE_EL = 8.0
CLEAR_TRIES = 3
PAD_S = 60
DEFAULT_LIVE = REPO / "live_ot"
CLEAR_FAILED_TEXT = "Could not restore the pointing azimuth error: enter bias 0 directly in the flight dynamics (FDS) shell"
NOTE_EVENTS_UNREAD = "Could not read the on-board processing records: judged by round-trip time instead of processing delay"
NOTE_ORBIT_MOVED = "The orbit time changed again during the test"
NOTE_SCENARIO_UNREAD = "Could not read the scenario file again, so it cannot be confirmed that the pass was kept"
ATTITUDE_WAIT_S = 120              # 42 writes the attitude record in 4 KiB blocks: the last line shows up in the file up to about 80 s late
ATTITUDE_POLL_S = 5
NOTE_ATTITUDE_UNREAD = "Could not read the attitude record of 42: attitude error is not judged"
NOTE_ATTITUDE_SHORT = "The attitude record of 42 covers only part of the evaluation window"
NOTE_ATTITUDE_NONE = "The attitude record of 42 has no samples in the evaluation window"
NOTE_ATTITUDE_JOINED = "The time record of 42 was written later than the attitude record; the times of {n} samples were joined at the record interval"
NOTE_FILE_SIZE = "The file size in the received CFDP metadata ({seen} bytes) differs from the test definition ({want} bytes)"
NOTE_SEND_FAILED = "The send request for command #{n} failed: {why}"
NOTE_SEND_FAILED_BUT_SEEN = "The send request for command #{n} ended in failure, but there are records of the COSMOS send or of later steps: {why}"
NOTE_NOT_EMITTED = "The send request for command #{n} was accepted, but there is no record of COSMOS sending this command"
NOTE_SENSOR = "The star tracker reported invalid in {bad} of {n} reports in the task window"
NOTE_SENSOR_SILENT = "There is no star tracker report from when the task started, so its validity at that time could not be confirmed"
NOTE_SENSOR_START = "The star tracker reported invalid when the task started"
NOTE_TASK_LOST = "Some of the commands that start the attitude task did not reach the satellite: {which}"
RELAY_HINT = "Restart the COSMOS command relay with live_ot/nos3/nos3.sh relay"
GPS_CONTAINER = "sc01_gps"         # simulator that records the 42 values with the NOS3 time. It is the record nos3.sh sync measures the clock difference from
GPS_WINDOW_S = 6                   # length of the record read when measuring the clock difference (same as nos3.sh sync)
CLOCK_POLL_S = 10                  # from pass start until the records are gathered, the NOS3 clock difference is measured again at this interval
CLOCK_GUARD_S = 5                  # not measured when a scheduled command is closer than this (so measuring does not delay a command)
NOS3_CLOCK_SLIPPED = "The NOS3 clock is {s:.1f} s {way} the wall clock"
NOS3_CLOCK_OFF = "During the test, the NOS3 clock was up to {s:.1f} s {way} the wall clock (requirement {tol:g} s)"
NOS3_CLOCK_UNREAD = "The NOS3 clock cannot be measured"
NOTE_CLOCK_OK = ("During the test, the difference between the NOS3 clock and the wall clock was at most {s:.1f} s "
                 "(requirement {tol:g} s, {n} measurements{unread})")
NOTE_CLOCK_UNREAD = ", {k} of which could not be measured"
NOS3_CLOCK_HINT = "Check the clock difference with live_ot/nos3/nos3.sh sync"
STALL_S = 10                       # if the observation point capture file stays unchanged longer than this, the simulation has stopped (records are never more than 2 s apart)
_LIMIT_UNITS = {"ms": 0.001, "s": 1.0, "min": 60.0, "h": 3600.0, "d": 86400.0}
USAGE = "Usage: python3 ivv/run.py <test number> [--live <run folder>]"
_state = {"cleaning": False, "signaled": False, "clear_failed": False, "claimed": False}
_UNREAD_BOX = {"label": judge.UNKNOWN, "rows": [], "note": "Not read yet"}


class RunError(Exception):
    """Human-readable reason. In this case the conditions were not set yet or are already cleared."""


@dataclass
class Env:
    run: Callable          # (argv) -> (return code, output)
    sleep: Callable        # (seconds)
    now: Callable          # () -> wall-clock unix seconds
    runtime: Path
    results: Path
    run_dir: Path
    gsw_ip: str
    azel: Callable
    follow_ok: Callable    # () -> is NOS3 following alive
    link_for: Callable     # (t0_sim, t1_sim) -> LinkMonitor
    decode: Callable       # (tm_log, packets) -> unpacked reports
    events: Callable       # (since_unix, clock0) -> on-board processing records
    profile: Callable      # (the test's approval numbers) -> approved mission profile or None
    dt_box: Callable       # (the test's approval numbers) -> release mismatch (DT&E) table
    attitude: Callable | None = None   # (target quaternion, epoch, clock0) -> ((time, attitude error °, quaternion) list, extended count) or None
    sim_limit: float | None = None     # simulation time limit (s). None if the limit is unknown
    capture_age: Callable | None = None   # () -> time (s) since the last record was written to the observation point capture file. None if unknown
    nos3_clock: Callable | None = None    # () -> NOS3 clock − wall clock measured now, minus the value measured at start (s). None if it cannot be measured


def _sleep_until(env: Env, t: float, watch: Callable | None = None) -> None:
    """Waits until t. If watch is given, it is called when waiting starts and every CLOCK_POLL_S after that. When t is closer than CLOCK_GUARD_S
    it is not called: as long as watch does not take longer than that, t is not overrun."""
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
    """Creates the progress marker exclusively. The whole content is written to a temporary file and then named in one step, so an empty file is never visible.
    If it already exists, another test claimed it first."""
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
            raise RunError("Another judgment test is running") from None
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _preflight(env: Env, td: testdef.TestDef) -> tuple[dict, Path | None]:
    rc, out = env.run(["pgrep", "-af", "opp_run.*live_ot"])
    # the timeout message repeats the command, so return code 0 and an opp_run line that is not pgrep itself must both be present
    if rc != 0 or not any("opp_run" in ln and "pgrep" not in ln for ln in out.splitlines()):
        raise RunError("The simulation is not running")
    if not env.follow_ok():
        raise RunError("NOS3 follow is not running")
    status, marker = bundle.marker_status(env.runtime)
    if status == "stale":
        raise RunError(bundle.stale_text(marker))
    if status == "live":
        raise RunError("Another judgment test is running")
    base = None
    if td.baseline:
        base = bundle.latest(env.results, td.baseline, testdef.schedule_key(td))
        if base is None:
            raise RunError(f"There is no evidence bundle for baseline test {td.baseline}")
    sc = _read_json(env.runtime / "scenario.json")
    if sc is None:
        raise RunError("Cannot read the scenario file")
    if "clock0_unix" not in sc:
        raise RunError("The current model does not support changing the orbit time during a run")
    refused = equip.relay_refuses(env.run, [p.command for p in td.schedule])
    if refused is None:
        raise RunError(f"Could not read the allow list of the running COSMOS command relay. {RELAY_HINT}")
    if refused:
        which = ", ".join(f"#{i}" for i in refused)
        raise RunError(f"The running COSMOS command relay does not accept {len(refused)} {'command' if len(refused) == 1 else 'commands'} of this test ({which}). {RELAY_HINT}")
    if not equip.relay_running(env.run):                 # if only the copy changed and the relay failed to start, no command goes out
        raise RunError(f"No command relay process found in the COSMOS container. {RELAY_HINT}")
    return sc, base


def _fits(env: Env, td: testdef.TestDef, geom: dict, epoch: float, clock0: float, started: float) -> None:
    """Things to refuse before the pass starts, without changing anything: simulation time limit, stopped simulation, order of the attitude evaluation window."""
    if env.sim_limit is not None:
        now_sim = started - clock0
        if now_sim >= env.sim_limit:
            raise RunError(f"The simulation reached its time limit ({env.sim_limit:.0f} s). Restart the simulation")
        end_sim = epoch + geom["los_tt"] + SETTLE_S + td.criteria.deadline_s - clock0
        if end_sim > env.sim_limit:
            raise RunError(f"{env.sim_limit - now_sim:.0f} s remain until the simulation time limit ({env.sim_limit:.0f} s), "
                           f"and this test needs {end_sim - now_sim:.0f} s. Restart the simulation")
    age = env.capture_age() if env.capture_age is not None else None
    if age is not None and age > STALL_S:                # the process exists but simulation time does not advance (paused and the like)
        raise RunError(f"No new record in the observation point capture files for {age:.0f} s (run folder {env.run_dir.name}). "
                       "Check whether the simulation has stopped")
    a = td.mission.attitude if td.mission is not None else None
    if a is not None and (testdef.planned_time(a.start, geom["aos_tt"], geom["los_tt"])
                          >= testdef.planned_time(a.end, geom["aos_tt"], geom["los_tt"])):
        raise RunError(f"The start of the attitude evaluation window ({a.start}) is not earlier than its end ({a.end})")


def _way(d: float) -> str:
    return "behind" if d < 0 else "ahead of"


def _nos3_slip(env: Env, tol: float) -> str | None:
    """The sentence if the NOS3 clock departs from the clock difference measured at start by more than the requirement (tol, the verdict criterion of the test definition), otherwise None.
    Not checked in an Env with no way to measure."""
    if env.nos3_clock is None:
        return None
    d = env.nos3_clock()
    if d is None:
        return NOS3_CLOCK_UNREAD
    return None if abs(d) <= tol else NOS3_CLOCK_SLIPPED.format(s=abs(d), way=_way(d))


def _not_synced(env: Env, epoch: float, tol: float) -> str | None:
    """None if NOS3 restarted at this test's orbit time and that time matches the wall clock, otherwise the reason to wait."""
    if not orbit.nos3_synced(_read_json(env.runtime / "nos3" / "time.json"), epoch):
        return "NOS3 is not synchronised to the new orbit time"
    slip = _nos3_slip(env, tol)
    return f"{slip}. {NOS3_CLOCK_HINT}" if slip else None


def _clock_summary(samples: list[tuple[float, float | None]], tol: float) -> tuple[dict, str | None]:
    """Summary (record["nos3_clock"]) of the NOS3 clock differences measured during the test ((simulation time, difference or None if not measured)), and
    the reason the satellite-side records cannot be used for the verdict (None if they can).

    The records of 42 and the flight software are placed on simulation time with the clock difference measured at start. If NOS3 could not run in real time and that difference
    went above requirement even once, the satellite-side records of that span cannot be matched in time with the ground observation. The same holds if it departed during the pass
    and came back at the end. They are also not used if the value just before gathering the records could not be measured."""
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
        except BaseException:                        # even something like Ctrl+C cannot break off the retry
            pass
    return False


def _orbit_moved(path: Path, epoch: float, at_unix: float) -> str | None:
    """Rereads the scenario when gathering records. The reason if it differs from the epoch set, or if there is a later move record (jumps)."""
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
    """The conditions could not be reverted: the progress marker is not deleted, and this is written in it. When the runner ends (its pid dies) it becomes a stale marker
    that blocks new tests, and the console says to delete it after checking the pointing azimuth error."""
    try:
        bundle.write_active(runtime, {**marker, "bias_uncleared": True})
    except OSError:
        pass                                         # even if it cannot be written, the old progress marker remains and blocks in the same way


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
    """Waits briefly until the attitude record is visible in the file up to the end of the evaluation window (w1), then reads it. None if it cannot be read."""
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
    """Record of the mission tasks (record["mission"]), runner record sentences, and raw files to keep with the evidence bundle.

    A command COSMOS did not issue (send_failed) counts for the task as a command that could not be sent, even if the operator command remains at the observation point."""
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
            rows, tail = got                             # tail: number of samples at the end whose time was extended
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
                # delivered command: satellite receipt, on-board processing, or a processing confirmation report is in the record (same criterion as the command verdict)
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
    _claim(env.runtime, marker)                      # from here, wherever it stops, finally clears it
    _state["claimed"] = True                         # a RunError after this is not a refusal but a stop midway

    cond = None
    result = None
    try:
        jump = orbit.apply_epoch(env.runtime / "scenario.json", epoch, started, td.id)
        # until NOS3 is matched to the new orbit time. Conditions are set after that.
        limit = epoch + geom["aos_tt"] - SYNC_CUTOFF_S
        tol = td.criteria.nos3_clock_tol_s
        while (why := _not_synced(env, epoch, tol)) is not None:
            if env.now() >= limit:
                raise RunError(why)
            env.sleep(SYNC_POLL_S)

        if td.condition is not None:
            value = float(td.condition["value"])
            cond = {"kind": td.condition["kind"], "item": td.condition["item"], "value": value,
                    "applied_unix": None, "cleared_unix": None}
            if not equip.set_bias(env.run, value):
                raise RunError("Could not apply the pointing azimuth error")
            cond["applied_unix"] = env.now()

        read_unix = env.now()
        bias = equip.read_bias(env.run)
        mismatch = {"dt": env.dt_box(td.approved), "ot": equip.ot_box(profile, bias, read_unix)}
        marker["mismatch"] = mismatch
        bundle.write_active(env.runtime, marker)

        clock: list[tuple[float, float | None]] = []     # (simulation time, NOS3 clock difference or None) measured from pass start

        def watch() -> None:
            if env.now() >= epoch + geom["aos_tt"]:
                clock.append((env.now() - clock0, env.nos3_clock()))
        watching = watch if env.nos3_clock is not None else None

        failed = {}                                      # command index -> line the relay or path answered (only for failed send requests)
        for p in td.schedule:
            _sleep_until(env, epoch + testdef.planned_time(p.at, geom["aos_tt"], geom["los_tt"]), watching)
            ok, why = equip.send_command(env.run, env.gsw_ip, p.command)   # moves on to the next command even if it fails
            if not ok:
                failed[p.index] = why or "No reply"   # not used for the verdict: whether it was sent is decided from the observation records
        _sleep_until(env, epoch + geom["los_tt"] + SETTLE_S + td.criteria.deadline_s, watching)

        if watching:
            watch()                                      # measure once more just before gathering records (delay during gathering is not mixed in)
        seen, slip = _clock_summary(clock, tol) if clock else (None, None)
        link = env.link_for(aos - PAD_S, los + PAD_S)
        end = getattr(link, "capture_end", None)       # last record time of the capture files read. 0 if there are no records
        if end is not None and end < los:                # the capture broke off during the pass: not received and not sent cannot be told apart
            if end <= 0:
                raise RunError(f"No record in the observation point capture files. Check the capture files in run folder {env.run_dir.name}")
            raise RunError(f"Observation point capture ended {los - end:.0f} s before the end of the pass. Check whether the simulation has stopped")
        cmds = link.command_chains()
        sensor = td.mission.attitude.sensor if td.mission is not None and td.mission.attitude is not None else None
        packets = {p.confirm.packet for p in td.schedule} | {td.criteria.tm_packet} | ({sensor.packet} if sensor else set())
        reports = env.decode(link.tm_log, packets)
        notes = []
        events = env.events(started, clock0)             # None: could not be read (an empty list means read and none)
        if events is None:
            notes.append(NOTE_EVENTS_UNREAD)
        chains, classes = chain.build_chains(td, aos, los, cmds, reports, events, HOP_KEYS)
        chains, note = collect.trust_proc(chains)
        if note:
            notes.append(note)
        for c in chains:                                 # writes the replies the runner got together with the observation records. The verdict follows the observation records
            why = failed.get(c.index)
            if why is not None:
                recorded = c.sent is not None and not c.send_failed       # COSMOS send or a later stage was observed
                notes.append((NOTE_SEND_FAILED_BUT_SEEN if recorded else NOTE_SEND_FAILED).format(n=c.index, why=why))
            elif c.send_failed:
                notes.append(NOTE_NOT_EMITTED.format(n=c.index))
        tm = chain.tm_stats(reports, td.criteria.tm_packet, td.criteria.tm_period_s, tm_on, los, classes["auto"])
        record = {"chains": chains, "tm": tm, "classes": classes}
        if seen is not None:                             # measured values are kept as evidence even for a valid test
            record["nos3_clock"] = seen
            notes.append(slip or NOTE_CLOCK_OK.format(
                s=abs(seen["worst_s"]), tol=tol, n=seen["n"],
                unread=NOTE_CLOCK_UNREAD.format(k=seen["unread"]) if seen["unread"] else ""))
        if slip:                                         # the whole satellite-side record is not used for the verdict (judge_all withholds with this sentence)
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
        if moved:                                        # the orbit time changed again during the test: not the same sky path
            same = False
            notes.append(moved)
        verdicts = {v: judge.judge_all(record, base["record"] if base else None, v, math.inf, td, same)
                    for v in judge.VIEWS}
        result = (record, verdicts, mismatch, notes, base, files)
    finally:
        _state["cleaning"] = True
        uncleared = cond is not None                     # considered set until the revert is confirmed
        try:
            if cond is not None:
                if _clear_bias(env):
                    uncleared = False
                    cond["cleared_unix"] = env.now()
                    print(f"Pointing azimuth error {cond['value']:g}°: applied at {cond['applied_unix']}, cleared at {cond['cleared_unix']}")
                else:
                    print(CLEAR_FAILED_TEXT, file=sys.stderr)
                    print(CLEAR_FAILED_TEXT)
        finally:
            if uncleared:
                _state["clear_failed"] = True
                _keep_marker(env.runtime, marker)        # not deleted: the stale marker blocks new tests
            else:
                bundle.clear_active(env.runtime)       # cleaning stays on until main restores the handlers

    record, verdicts, mismatch, notes, base, files = result
    manifest = {"baseline_run": base["manifest"].get("run") if base else None,
                # points to the reference bundle used for the verdict: rerunning the reference test in the same run folder changes the bundle in that folder
                "baseline_finished_unix": base["manifest"].get("finished_unix") if base else None,
                "started_unix": started,
                "finished_unix": env.now(), "condition": cond, "clock0_unix": clock0,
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
                           start_new_session=True)       # so a Ctrl+C in the terminal does not reach docker exec
    except subprocess.TimeoutExpired:
        return 124, "Timed out: " + " ".join(map(str, argv[:4]))
    except OSError as e:
        return 127, str(e)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def _real_attitude(runtime: Path, target_q, epoch: float, clock0: float):
    """Attitude record written by 42. Not read unless NOS3 was started at this test's orbit time (if the epoch in time.json differs)."""
    timing = _read_json(runtime / "nos3" / "time.json")
    if not orbit.nos3_synced(timing, epoch):
        return None
    return collect.attitude_samples(collect.INOUT_42, timing, clock0, target_q)


def capture_age(run_dir: Path, now: float) -> float | None:
    """Time (s) since the most recently written NOS3 observation point capture file was written. None if no file is found.

    Capture files are written at each record, and records are never more than 2 s apart. If one stays unchanged for long, simulation time is not advancing."""
    times = []
    for p in _pcaps(0.0, 0.0):
        try:
            times.append((Path(run_dir) / p["file"]).stat().st_mtime)
        except OSError:
            pass
    return now - max(times) if times else None


def nos3_clock_moved(run, runtime: Path, sync) -> float | None:
    """Measures NOS3 clock − wall clock again from the GPS simulator record (same method as nos3.sh sync) and returns how far (s) it departs from
    the value measured at start (offset in time.json). Negative means NOS3 is behind the wall clock. None if it cannot be measured (42 is not running).

    sync is the tools/space/nos3_sync.py module (read only)."""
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
    """sim-time-limit (s) in omnetpp.ini. None if missing or unreadable. Commented-out lines are not read."""
    try:
        m = re.search(r"^[ \t]*sim-time-limit[ \t]*=[ \t]*([0-9]+(?:\.[0-9]+)?)[ \t]*(ms|s|min|h|d)\b",
                      Path(ini).read_text(encoding="utf-8"), re.M)
    except (OSError, UnicodeDecodeError):
        return None
    return float(m.group(1)) * _LIMIT_UNITS[m.group(2)] if m else None


def runtime_of(live: Path) -> Path:
    """Same rule as the console: LIVE_RUNTIME if set, otherwise the runtime of the run folder."""
    return Path(os.environ.get("LIVE_RUNTIME") or Path(live) / "runtime")


def build_env(live: Path = DEFAULT_LIVE) -> Env:
    """The real Env. Creating it alone changes nothing. live is the run folder the console passed."""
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
        raise RunError(f"Cannot determine the run folder: check {results / 'LATEST'}") from None
    ip = runs.bindings_ip(live / "simulations" / "generated" / "bindings.json")
    sot = runs.load_sot()
    flows = sot["flows"]
    points = (sot["explain"] or {}).get("acceptance") or []

    run = _real_run

    def db(node: str, sql: str):
        """Reads a business DB over the management path (select only). None if it cannot be read."""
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
        nos3_clock=lambda: nos3_clock_moved(run, runtime, sync))


def _on_signal(signum, _frame):
    if _state["signaled"] or _state["cleaning"]:
        return                                       # not broken off even if it comes again during cleanup
    _state["signaled"] = True
    raise SystemExit(128 + signum)


def _parse(args: list[str]) -> tuple[str, Path] | None:
    """<test number> [--live <run folder>]. The run folder is relative to the repository root, as in the console (an absolute path is used as is)."""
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
    """runtime/ivv/last.json: the scenario tab shows it as one 'last test' line. Even if it cannot be written, the runner's finish is unchanged."""
    try:
        bundle.write_last(runtime, {"test": test, "finished_unix": float(finished), "outcome": outcome,
                                    "message": message})
    except (OSError, TypeError, ValueError) as e:
        print(f"Could not write the last test record: {e}", file=sys.stderr)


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
        msg = f"Cannot read the test definition: {e}"
        print(msg, file=sys.stderr)
        _write_last(runtime, test, time.time(), "refused", f"Not started: {msg}")
        return 2
    sigs = [signal.SIGINT, signal.SIGTERM]
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:       # if started with nohup, follow that intent
        sigs.append(signal.SIGHUP)
    old = {sig: signal.signal(sig, _on_signal) for sig in sigs}
    _state.update(cleaning=False, signaled=False, clear_failed=False, claimed=False)
    rc, env = 0, None
    outcome, message = "failed", "Exit state unknown"
    try:
        env = build_env(live)
        folder = run_test(env, td, text)
        print(folder)
        outcome, message = "ok", f"Judged and recorded the evidence bundle ({Path(folder).parent.parent.name})"
    except RunError as e:
        print(str(e), file=sys.stderr)
        rc = 2
        outcome, message = ("failed", f"Stopped: {e}") if _state["claimed"] else ("refused", f"Not started: {e}")
    except SystemExit as e:
        rc = e.code if isinstance(e.code, int) else 1
        outcome, message = "stopped", "Exited on a stop signal"
    except Exception as e:
        traceback.print_exc()
        rc = 1
        outcome, message = "failed", f"Stopped by an unexpected error ({type(e).__name__}: {e})"
    finally:
        _state["cleaning"] = True                        # signals arriving while the last record is written do not break it off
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

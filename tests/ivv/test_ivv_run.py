"""Judgment test runner. All outside work goes through a fake Env (sleep advances the clock). No real run is made."""
import importlib.util
import json
import os
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "console"))

from ivv import bundle, chain, judge, mission, orbit, run, testdef  # noqa: E402

from cfdp_packets import pdu_packet, tm_row  # noqa: E402

_spec = importlib.util.spec_from_file_location("ot_sim_run_test", REPO / "live_ot" / "services" / "ot_sim.py")
ot_sim = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ot_sim)

RELAY_TEXT = (REPO / "live_ot" / "nos3" / "gsw_relay.rb").read_text(encoding="utf-8")
CLOCK0 = 1_000_000.0
T0 = 2_000_000.0
SC = {"epoch": 1_999_000.0, "site": {"name": "Ground station", "latitude_deg": 34.43, "longitude_deg": 127.53},
      "orbit": {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12},
      "horizon_mask_deg": 5, "clock0_unix": CLOCK0}


def td_of(name):
    return testdef.load(REPO / "ivv" / "tests" / f"{name}.yaml")


def bias_calls(env):
    return [a[a.index("bias") + 1] for a in env.box.calls if "bias" in a]


def send_calls(env):
    return [a for a in env.box.calls if "nos3" in a]


def make_env(tmp_path, profile=None):
    runtime, results = tmp_path / "runtime", tmp_path / "results"
    (runtime / "nos3").mkdir(parents=True)
    results.mkdir()
    run_dir = results / "20261130-000000-Run"
    run_dir.mkdir()
    (runtime / "scenario.json").write_text(json.dumps(SC), encoding="utf-8")
    (runtime / "nos3" / "time.json").write_text(json.dumps({"epoch": SC["epoch"]}), encoding="utf-8")
    clock = [T0]
    box = SimpleNamespace(calls=[], never_sync=False, bias_fail=False, bias=0.0, marks=[], td=None,
                         pgrep=True, set_fail=False, clear_raises=False, send_times=[], link_times=[], asked=[],
                         relay=RELAY_TEXT, relay_up=True, send_reply=None)

    def fake_run(argv):
        box.calls.append(list(argv))
        if argv[0] == "pgrep":
            return (0, "4242 opp_run -u Cmdenv live_ot") if box.pgrep else (1, "")
        if argv[:4] == ["docker", "exec", "jn-gsw", "cat"]:      # copy of the running COSMOS command relay
            return (0, box.relay) if box.relay is not None else (1, "Error: No such container: jn-gsw")
        if argv[:4] == ["docker", "exec", "jn-gsw", "pgrep"]:    # relay process started from that copy
            return (0, "16\n") if box.relay_up else (1, "")
        if "nos3" in argv:
            box.send_times.append(clock[0])
            if box.send_reply is not None:                       # (return code, output): for cases such as the relay refusing
                return box.send_reply(argv[-1]) if callable(box.send_reply) else box.send_reply
        if "bias" in argv:
            if argv[-1] == "0" and box.clear_raises:
                raise OSError("docker stopped")
            if box.bias_fail and argv[-1] == "0":
                return 1, "fail"
            box.bias = float(argv[-1])
            return (1, "fail") if box.set_fail and argv[-1] != "0" else (0, "")
        if "-c" in argv:
            return 0, f"{box.bias:g}\n"
        return 0, ""

    def fake_sleep(s):
        clock[0] += s
        m = bundle.read_active(runtime)
        if m is not None:
            box.marks.append(m)
        if not box.never_sync:
            sc = json.loads((runtime / "scenario.json").read_text(encoding="utf-8"))
            (runtime / "nos3" / "time.json").write_text(json.dumps({"epoch": sc["epoch"]}), encoding="utf-8")

    def link_for(t0, t1):
        box.link_times.append(clock[0])
        aos, los = t0 + 60, t1 - 60
        cmds = [{"t": testdef.planned_time(p.at, aos, los) + 0.3, "name": p.command, "mid": 1, "fc": 0, "via": "operator",
                 "hops": {"S3@space": testdef.planned_time(p.at, aos, los) + 0.5,
                          "S3@sat": testdef.planned_time(p.at, aos, los) + 0.6}} for p in box.td.schedule]
        return SimpleNamespace(command_chains=lambda: cmds, tm_log=[])

    e = run.Env(run=fake_run, sleep=fake_sleep, now=lambda: clock[0], runtime=runtime, results=results,
                run_dir=run_dir, gsw_ip="10.30.20.12", azel=ot_sim.orbit_azel, follow_ok=lambda: True,
                link_for=link_for, decode=lambda log, packets: [], events=lambda since, c0: [],
                profile=lambda approved: box.asked.append(("profile", approved)) or profile,
                dt_box=lambda approved: box.asked.append(("dt", approved)) or {
                    "label": "Match", "rows": [{"point": "ops", "what": "release manifest", "ref": "m1", "seen": "m1"}], "note": None})
    e.box = box
    return e


def _baseline(env):
    td = td_of("T-0116")
    chains = [chain.Chain(p.index, p.command, 0.0, 10.0, False, sent=1.0, rf=1.1, sat_rx=1.2) for p in td.schedule]
    rec = {"chains": chains, "tm": {"expected": 100, "received": 100, "missing_total": 0, "missing_head": 0,
                                    "missing_other": 0, "interval_median": 1.0, "interval_p95": 1.0,
                                    "period_s": 1.0, "auto_count": 0, "auto_last_t": None},
           "classes": {"auto": [], "unplanned": []}}
    bundle.write(env.results / "20261129-000000-Run", td, "id: T-0116\n", rec, {},
                 {"finished_unix": 5.0, "pass": {"max_el": 64.25, "length_s": 579.06}})


@pytest.fixture(autouse=True)
def _never_the_live_runtime(tmp_path, monkeypatch):
    # if main() ends without an Env, it writes last.json to LIVE_RUNTIME (or live_ot/runtime). Tests always point it to a temporary folder
    monkeypatch.setenv("LIVE_RUNTIME", str(tmp_path / "fallback-runtime"))


@pytest.fixture
def env(tmp_path):
    return make_env(tmp_path)


@pytest.fixture
def env_with_baseline(tmp_path):
    e = make_env(tmp_path)
    _baseline(e)
    return e


def go(env, name, text=""):
    td = td_of(name)
    env.box.td = td
    return run.run_test(env, td, text)


def test_comparison_without_baseline_bundle_changes_nothing(env):
    before = (env.runtime / "scenario.json").read_text()
    with pytest.raises(run.RunError, match="There is no evidence bundle for baseline test T-0116"):
        go(env, "T-0117")
    assert (env.runtime / "scenario.json").read_text() == before and bias_calls(env) == []


def test_refuses_while_another_test_runs(env):
    bundle.write_active(env.runtime, {"test": "T-0116", "run": "x", "pid": os.getpid()})
    with pytest.raises(run.RunError, match="Another judgment test is running"):
        go(env, "T-0116")


def test_condition_is_cleared_when_sending_blows_up(env_with_baseline, monkeypatch):
    env = env_with_baseline
    monkeypatch.setattr(run.equip, "send_command", lambda *a: (_ for _ in ()).throw(OSError("docker died")))
    with pytest.raises(OSError):
        go(env, "T-0117")
    assert bias_calls(env) == ["3", "0"] and bundle.read_active(env.runtime) is None


def test_unsynced_nos3_stops_before_the_condition(env_with_baseline):
    env = env_with_baseline
    env.box.never_sync = True
    with pytest.raises(run.RunError, match="NOS3 is not synchronised to the new orbit time"):
        go(env, "T-0117")
    assert bias_calls(env) == [] and bundle.read_active(env.runtime) is None


def test_happy_path_writes_a_bundle_with_three_views(env_with_baseline):
    folder = go(env_with_baseline, "T-0117", "id: T-0117\n")
    got = bundle.read(folder)
    assert set(got["verdicts"]) == {"developer", "operator", "analyst"}
    m = got["manifest"]
    assert m["condition"]["value"] == 3.0 and m["condition"]["cleared_unix"] >= m["condition"]["applied_unix"]
    assert m["pass"]["max_el"] > 0 and m["pcaps"] and m["baseline_run"]
    assert [c[:3] for c in send_calls(env_with_baseline)] == [["docker", "exec", "jn-mcs"]] * 3
    assert set(m["pass"]) == {"aos_sim", "los_sim", "tm_on_sim", "max_el", "length_s"}
    assert set(got["record"]) == {"chains", "tm", "classes"} and len(got["record"]["chains"]) == 3
    assert bundle.read_active(env_with_baseline.runtime) is None


def test_failed_clear_is_reported_and_the_marker_is_kept_with_bias_uncleared(env_with_baseline, capsys):
    # F-I2: if it cannot revert, the progress marker is not deleted. When the runner ends (pid dead) it becomes a stale marker that blocks new tests
    env = env_with_baseline
    env.box.bias_fail = True
    folder = go(env, "T-0117")
    assert "Could not restore the pointing azimuth error" in capsys.readouterr().err
    assert bias_calls(env) == ["3", "0", "0", "0"]
    marker = bundle.read_active(env.runtime)
    assert marker["bias_uncleared"] is True and marker["test"] == "T-0117" and marker["pid"] == os.getpid()
    assert bundle.read(folder)["manifest"]["condition"]["cleared_unix"] is None
    bundle.write_active(env.runtime, {**marker, "pid": 2 ** 22 + 12345})          # after the runner has ended
    status, m = bundle.marker_status(env.runtime)
    assert status == "stale" and "Check that the pointing azimuth error of flight dynamics (FDS) is 0" in bundle.stale_text(m)


def test_baseline_test_never_touches_the_bias(env):
    folder = go(env, "T-0116")
    assert bias_calls(env) == [] and bundle.read(folder)["manifest"]["condition"] is None
    assert bundle.read(folder)["manifest"]["baseline_run"] is None


def test_marker_carries_the_console_keys_while_running(env_with_baseline):
    env = env_with_baseline
    go(env, "T-0117")
    marks = env.box.marks
    assert marks
    keys = {"test", "run", "pid", "started_unix", "aos_sim", "los_sim", "tm_on_sim", "max_el", "length_s", "mismatch"}
    assert all(keys <= set(m) for m in marks)
    assert marks[0]["test"] == "T-0117" and marks[0]["run"] == env.run_dir.name
    assert set(marks[-1]["mismatch"]) == {"dt", "ot"} and marks[-1]["mismatch"]["ot"]["label"] == "Not checked"
    assert marks[-1]["mismatch"]["dt"]["label"] == "Match" and marks[-1]["mismatch"]["dt"]["rows"]


def test_profile_and_dt_box_are_read_for_this_tests_approved_numbers(env_with_baseline):
    td = td_of("T-0117")
    env_with_baseline.box.td = td
    env_with_baseline.box.asked.clear()
    run.run_test(env_with_baseline, td, "text")
    assert ("profile", td.approved) in env_with_baseline.box.asked and ("dt", td.approved) in env_with_baseline.box.asked
    assert td.approved["approval"] == "APR-0117" and td.approved["profile"] == "PRF-0117"


def test_main_reports_a_run_error_with_exit_2(monkeypatch, capsys):
    monkeypatch.setattr(run, "build_env", lambda *a: object())
    monkeypatch.setattr(run, "run_test", lambda *a: (_ for _ in ()).throw(run.RunError("the reason")))
    assert run.main(["T-0116"]) == 2
    assert "the reason" in capsys.readouterr().err
    assert run.main(["T-9999"]) == 2


def _epoch_and_geom(env):
    epoch = json.loads((env.runtime / "scenario.json").read_text(encoding="utf-8"))["epoch"]
    return epoch, orbit.pass_geometry(ot_sim.orbit_azel, SC, 82, 8.0)


def test_commands_go_out_at_their_planned_wall_time_and_collecting_waits_for_the_deadline(env_with_baseline):
    env = env_with_baseline
    go(env, "T-0117")
    epoch, g = _epoch_and_geom(env)
    td = td_of("T-0117")
    want = [epoch + testdef.planned_time(p.at, g["aos_tt"], g["los_tt"]) for p in td.schedule]
    assert env.box.send_times == pytest.approx(want, abs=1e-6)
    assert env.box.link_times[0] >= epoch + g["los_tt"] + run.SETTLE_S + td.criteria.deadline_s - 1e-6


@pytest.mark.parametrize("what", ["no_clock0", "no_opp_run", "follow_off", "stale_marker"])
def test_refusals_change_nothing(env_with_baseline, what):
    env = env_with_baseline
    sc_path = env.runtime / "scenario.json"
    marker = None
    if what == "no_clock0":
        sc = json.loads(sc_path.read_text())
        sc.pop("clock0_unix")
        sc_path.write_text(json.dumps(sc))
        want = "does not support changing the orbit time during a run"
    elif what == "no_opp_run":
        env.box.pgrep = False
        want = "The simulation is not running"
    elif what == "follow_off":
        env.follow_ok = lambda: False
        want = "NOS3 follow is not running"
    else:
        bundle.write_active(env.runtime, {"test": "T-0116", "run": "x", "pid": 2 ** 22 + 12345})
        marker = (env.runtime / "ivv" / "active.json").read_text()
        want = r"The earlier judgment test T-0116 stopped without cleaning up.*pointing azimuth error of flight dynamics \(FDS\) is 0"
    before = sc_path.read_bytes()
    with pytest.raises(run.RunError, match=want):
        go(env, "T-0117")
    assert sc_path.read_bytes() == before and bias_calls(env) == [] and env.box.send_times == []
    if marker is not None:
        assert (env.runtime / "ivv" / "active.json").read_text() == marker
    elif what != "stale_marker":
        assert bundle.read_active(env.runtime) is None


def test_marker_without_pid_is_stale(env_with_baseline):
    bundle.write_active(env_with_baseline.runtime, {"test": "T-0116", "run": "x"})
    with pytest.raises(run.RunError, match="stopped without cleaning up"):
        go(env_with_baseline, "T-0117")


def test_failed_set_bias_is_cleared_and_the_marker_removed(env_with_baseline):
    env = env_with_baseline
    env.box.set_fail = True
    with pytest.raises(run.RunError, match="Could not apply the pointing azimuth error"):
        go(env, "T-0117")
    assert bias_calls(env) == ["3", "0"] and env.box.bias == 0.0 and bundle.read_active(env.runtime) is None


def test_marker_is_cleared_when_apply_epoch_fails(env_with_baseline, monkeypatch):
    monkeypatch.setattr(run.orbit, "apply_epoch", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(OSError):
        go(env_with_baseline, "T-0117")
    assert bundle.read_active(env_with_baseline.runtime) is None and bias_calls(env_with_baseline) == []


def test_lost_claim_race_leaves_the_other_marker_alone(env_with_baseline, monkeypatch):
    env = env_with_baseline
    orig = run._preflight

    def pf(*a):
        out = orig(*a)                                                   # another test claimed it first after the check had passed
        bundle.write_active(env.runtime, {"test": "T-0116", "run": "x", "pid": os.getpid()})
        other["text"] = (env.runtime / "ivv" / "active.json").read_text()
        return out
    other = {}
    monkeypatch.setattr(run, "_preflight", pf)
    sc_before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError, match="Another judgment test is running"):
        go(env, "T-0117")
    assert (env.runtime / "ivv" / "active.json").read_text() == other["text"]
    assert [q.name for q in (env.runtime / "ivv").iterdir()] == ["active.json"]
    assert (env.runtime / "scenario.json").read_bytes() == sc_before


def test_main_exits_3_when_the_clear_raises(env_with_baseline, monkeypatch, capsys):
    env = env_with_baseline
    env.box.clear_raises = True
    env.box.td = td_of("T-0117")
    monkeypatch.setattr(run, "build_env", lambda *a: env)
    assert run.main(["T-0117"]) == 3
    out = capsys.readouterr()
    assert "Could not restore the pointing azimuth error" in out.err and "Could not restore the pointing azimuth error" in out.out
    assert bundle.read_active(env.runtime)["bias_uncleared"] is True                  # F-I2: not deleted
    last = bundle.read_last(env.runtime)
    assert last["outcome"] == "failed" and "Could not restore the pointing azimuth error" in last["message"]


def test_real_run_times_out_and_tolerates_bad_bytes():
    rc, out = run._real_run([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.5)
    assert rc == 124 and out.startswith("Timed out: ")
    rc, out = run._real_run([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'ok\\xff\\xfe')"])
    assert rc == 0 and out.startswith("ok")


CHILD = textwrap.dedent("""
    import json, sys, time
    from pathlib import Path
    sys.path.insert(0, {tests!r})
    import test_ivv_run as t
    from ivv import run
    tmp = Path({tmp!r})
    env = t.make_env(tmp)
    t._baseline(env)
    env.box.td = t.td_of("T-0117")
    real_sleep = env.sleep
    def sleep(s):
        real_sleep(s)
        if env.box.bias != 0:
            (tmp / "ready").write_text("1")
            time.sleep(60)
    env.sleep = sleep
    run.build_env = lambda *a: env
    try:
        rc = run.main(["T-0117"])
    finally:
        (tmp / "calls.json").write_text(json.dumps(env.box.calls))
    sys.exit(rc)
""")


def test_sigterm_clears_the_bias_and_the_marker(tmp_path):
    code = CHILD.format(tests=str(REPO / "tests" / "ivv"), tmp=str(tmp_path))
    p = subprocess.Popen([sys.executable, "-c", code], cwd=REPO, start_new_session=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(200):
            if (tmp_path / "ready").exists() or p.poll() is not None:
                break
            time.sleep(0.05)
        assert (tmp_path / "ready").exists(), p.communicate()[1].decode()
        assert (tmp_path / "runtime" / "ivv" / "active.json").exists()
        p.send_signal(signal.SIGTERM)
        p.communicate(timeout=20)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode == 143
    assert not (tmp_path / "runtime" / "ivv" / "active.json").exists()
    calls = json.loads((tmp_path / "calls.json").read_text())
    assert [c[c.index("bias") + 1] for c in calls if "bias" in c][-1] == "0"
    last = json.loads((tmp_path / "runtime" / "ivv" / "last.json").read_text(encoding="utf-8"))   # F-I2
    assert last["outcome"] == "stopped" and last["test"] == "T-0117"


@pytest.mark.parametrize("rc,out", [(124, "4242 opp_run -u Cmdenv live_ot"),
                                    (0, "9999 pgrep -af opp_run.*live_ot"),
                                    (124, "Timed out: pgrep -af opp_run.*live_ot")])
def test_pgrep_needs_rc_zero_and_a_real_opp_run_line(env, rc, out):
    env.run = lambda argv: (rc, out) if argv[0] == "pgrep" else (0, "")
    before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError, match="The simulation is not running"):
        go(env, "T-0116")
    assert (env.runtime / "scenario.json").read_bytes() == before and bundle.read_active(env.runtime) is None


@pytest.mark.parametrize("body", ["", "{broken", "[1, 2]"])
def test_unreadable_marker_is_stale_and_left_alone(env, body):
    path = env.runtime / "ivv" / "active.json"
    path.parent.mkdir(parents=True)
    path.write_text(body, encoding="utf-8")
    with pytest.raises(run.RunError, match="The earlier judgment test unknown stopped without cleaning up"):
        go(env, "T-0116")
    assert path.read_text(encoding="utf-8") == body


def test_main_exits_3_when_another_exception_follows_a_failed_clear(env_with_baseline, monkeypatch, capsys):
    env = env_with_baseline
    env.box.clear_raises = True
    env.box.td = td_of("T-0117")
    monkeypatch.setattr(run.equip, "send_command", lambda *a: (_ for _ in ()).throw(OSError("docker died")))
    monkeypatch.setattr(run, "build_env", lambda *a: env)
    assert run.main(["T-0117"]) == 3
    err = capsys.readouterr().err
    assert "OSError" in err and "Could not restore the pointing azimuth error" in err
    assert bundle.read_active(env.runtime)["bias_uncleared"] is True                  # F-I2: not deleted
    assert bundle.read_last(env.runtime)["outcome"] == "failed"


SIGINT_CHILD = textwrap.dedent("""
    import json, os, signal, sys, time
    from pathlib import Path
    sys.path.insert(0, {tests!r})
    import test_ivv_run as t
    from ivv import run
    tmp = Path({tmp!r})
    env = t.make_env(tmp)
    t._baseline(env)
    env.box.td = t.td_of("T-0117")
    real_sleep, real_run = env.sleep, env.run
    def sleep(s):
        real_sleep(s)
        if env.box.bias != 0 and not (tmp / "ready").exists():
            (tmp / "ready").write_text("1")
            time.sleep(60)
    zero = []
    def fake_run(argv):
        if "bias" in argv and argv[-1] == "0" and not zero:
            zero.append(1)
            env.box.calls.append(list(argv))
            os.kill(os.getpid(), signal.SIGINT)          # a second Ctrl+C while restoring
            return 1, "fail"
        return real_run(argv)
    env.sleep, env.run = sleep, fake_run
    run.build_env = lambda *a: env
    try:
        rc = run.main(["T-0117"])
    finally:
        (tmp / "calls.json").write_text(json.dumps(env.box.calls))
    sys.exit(rc)
""")


def test_double_sigint_still_clears_the_bias(tmp_path):
    code = SIGINT_CHILD.format(tests=str(REPO / "tests" / "ivv"), tmp=str(tmp_path))
    p = subprocess.Popen([sys.executable, "-c", code], cwd=REPO, start_new_session=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(200):
            if (tmp_path / "ready").exists() or p.poll() is not None:
                break
            time.sleep(0.05)
        assert (tmp_path / "ready").exists(), p.communicate()[1].decode()
        p.send_signal(signal.SIGINT)
        p.communicate(timeout=20)
    finally:
        if p.poll() is None:
            p.kill()
    assert p.returncode == 130
    assert not (tmp_path / "runtime" / "ivv" / "active.json").exists()
    calls = json.loads((tmp_path / "calls.json").read_text())
    assert [c[c.index("bias") + 1] for c in calls if "bias" in c] == ["3", "0", "0"]


HANDLER_CHILD = textwrap.dedent("""
    import json, signal, sys
    sys.path.insert(0, {repo!r})
    from ivv import run
    if {ignore!r}:
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
    seen = {{}}
    def fake_run_test(*a):
        seen["hup_ignored"] = signal.getsignal(signal.SIGHUP) == signal.SIG_IGN
        seen["int_handled"] = signal.getsignal(signal.SIGINT) == run._on_signal
        seen["term_handled"] = signal.getsignal(signal.SIGTERM) == run._on_signal
        seen["hup_handled"] = signal.getsignal(signal.SIGHUP) == run._on_signal
        raise run.RunError("x")
    run.build_env = lambda *a: object()
    run.run_test = fake_run_test
    run.main(["T-0116"])
    seen["hup_after"] = signal.getsignal(signal.SIGHUP) == signal.SIG_IGN
    print(json.dumps(seen))
""")


@pytest.mark.parametrize("ignore", [True, False])
def test_sighup_handler_is_not_installed_over_an_inherited_ignore(ignore):
    out = subprocess.run([sys.executable, "-c", HANDLER_CHILD.format(repo=str(REPO), ignore=ignore)],
                         capture_output=True, text=True, timeout=20, cwd=REPO).stdout
    seen = json.loads(out.strip().splitlines()[-1])
    assert seen["int_handled"] and seen["term_handled"]
    assert seen["hup_ignored"] is ignore and seen["hup_handled"] is (not ignore)
    assert seen["hup_after"] is ignore


def test_clear_survives_keyboard_interrupt_in_a_try_and_in_the_pause():
    calls, naps = [], []

    def fake_run(argv):
        calls.append(argv[-1])
        if len(calls) == 1:
            raise KeyboardInterrupt
        return 0, ""
    e = SimpleNamespace(run=fake_run, sleep=lambda s: naps.append(s))
    assert run._clear_bias(e) is True and calls == ["0", "0"]

    calls.clear()
    def always(argv):
        calls.append(argv[-1])
        raise KeyboardInterrupt
    def nap(s):
        raise KeyboardInterrupt
    assert run._clear_bias(SimpleNamespace(run=always, sleep=nap)) is False and calls == ["0", "0", "0"]


def test_signals_after_cleanup_are_ignored_until_main_restores_handlers(env_with_baseline):
    go(env_with_baseline, "T-0117")
    assert run._state["cleaning"] is True
    run._on_signal(signal.SIGTERM, None)                       # does not raise, and is not counted as the first signal
    assert run._state["signaled"] is False


def test_claim_leaves_no_temp_file_and_never_exposes_a_partial_marker(env_with_baseline, monkeypatch):
    env = env_with_baseline
    seen = []
    real_link = os.link

    def link(src, dst, *a, **k):
        seen.append(json.loads(Path(src).read_text(encoding="utf-8")))     # already whole before it gets its name
        assert not Path(dst).exists()
        return real_link(src, dst, *a, **k)
    monkeypatch.setattr(run.os, "link", link)
    go(env, "T-0117")
    assert seen and seen[0]["pid"] == os.getpid() and seen[0]["test"] == "T-0117"
    assert list((env.runtime / "ivv").iterdir()) == []


def test_claim_removes_its_temp_file_when_linking_fails(env_with_baseline, monkeypatch):
    env = env_with_baseline
    monkeypatch.setattr(run.os, "link", lambda *a, **k: (_ for _ in ()).throw(OSError("link failed")))
    with pytest.raises(OSError):
        go(env, "T-0117")
    assert list((env.runtime / "ivv").iterdir()) == []


GROUP_CHILD = textwrap.dedent("""
    import json, signal, sys
    from pathlib import Path
    sys.path.insert(0, {repo!r})
    from ivv import run
    signal.signal(signal.SIGINT, lambda *a: None)
    Path({ready!r}).write_text("1")
    rc, out = run._real_run([sys.executable, "-c", "import time; time.sleep(1.5)"])
    print(json.dumps(rc))
""")


def test_real_run_children_do_not_get_the_terminals_group_signal(tmp_path):
    ready = tmp_path / "ready"
    p = subprocess.Popen([sys.executable, "-c", GROUP_CHILD.format(repo=str(REPO), ready=str(ready))],
                         start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for _ in range(200):
            if ready.exists():
                break
            time.sleep(0.05)
        time.sleep(0.7)
        os.killpg(p.pid, signal.SIGINT)                        # to the whole group, like a Ctrl+C in the terminal
        out, err = p.communicate(timeout=20)
    finally:
        if p.poll() is None:
            p.kill()
    assert json.loads(out.decode().strip().splitlines()[-1]) == 0, err.decode()


# ---- final review fixes: F-C2 record not read, F-I2 last result, F-I3 time reference, F-I4 orbit time changed again, M8 run folder ----

def via_main(env, name, monkeypatch, *extra):
    env.box.td = td_of(name)
    monkeypatch.setattr(run, "build_env", lambda *a: env)
    return run.main([name, *extra])


def test_last_run_is_written_for_ok(env_with_baseline, monkeypatch):
    env = env_with_baseline
    assert via_main(env, "T-0117", monkeypatch) == 0
    last = bundle.read_last(env.runtime)
    assert set(last) == {"test", "finished_unix", "outcome", "message"}
    assert (last["test"], last["outcome"]) == ("T-0117", "ok") and env.run_dir.name in last["message"]
    assert isinstance(last["finished_unix"], float)


@pytest.mark.parametrize("what,outcome,words", [
    ("no_opp_run", "refused", "Not started: The simulation is not running"),
    ("no_baseline", "refused", "Not started: There is no evidence bundle for baseline test T-0116"),
    ("set_fail", "failed", "Stopped: Could not apply the pointing azimuth error"),
    ("send_blows_up", "failed", "Stopped by an unexpected error"),
])
def test_last_run_is_written_for_refusals_and_failures(tmp_path, monkeypatch, what, outcome, words):
    env = make_env(tmp_path)
    if what != "no_baseline":
        _baseline(env)
    if what == "no_opp_run":
        env.box.pgrep = False
    elif what == "set_fail":
        env.box.set_fail = True
    elif what == "send_blows_up":
        monkeypatch.setattr(run.equip, "send_command", lambda *a: (_ for _ in ()).throw(OSError("docker died")))
    assert via_main(env, "T-0117", monkeypatch) in (1, 2)
    last = bundle.read_last(env.runtime)
    assert (last["test"], last["outcome"]) == ("T-0117", outcome) and last["message"].startswith(words)
    assert bundle.read_active(env.runtime) is None                     # reverted, so the progress marker was deleted too


def test_last_run_for_an_unreadable_definition_goes_to_live_runtime(tmp_path, monkeypatch):
    assert run.main(["T-9999"]) == 2
    last = bundle.read_last(tmp_path / "fallback-runtime")
    assert (last["test"], last["outcome"]) == ("T-9999", "refused") and "Cannot read the test definition" in last["message"]


def test_unread_fsw_events_are_noted_in_the_manifest(env_with_baseline):
    env = env_with_baseline
    env.events = lambda since, c0: None
    m = bundle.read(go(env, "T-0117"))["manifest"]
    assert "Could not read the on-board processing records: judged by round-trip time instead of processing delay" in m["notes"]
    read = make_env(env.run_dir.parent.parent / "again")
    _baseline(read)
    assert bundle.read(go(read, "T-0117"))["manifest"]["notes"] == []


def test_manifest_carries_the_runs_clock0(env_with_baseline):
    assert bundle.read(go(env_with_baseline, "T-0117"))["manifest"]["clock0_unix"] == CLOCK0


def test_second_orbit_clock_change_during_the_test_holds_every_command(env_with_baseline):
    # F-I4: if someone moved the orbit time again during the test, it cannot be called the same sky path
    env = env_with_baseline
    path = env.runtime / "scenario.json"
    real = env.sleep
    done = []

    def sleep(s):
        real(s)
        if len(env.box.send_times) == 3 and not done:                   # after all commands are sent, before the records are gathered
            done.append(1)
            sc = json.loads(path.read_text(encoding="utf-8"))
            sc["epoch"] -= 600
            path.write_text(json.dumps(sc), encoding="utf-8")
    env.sleep = sleep
    got = bundle.read(go(env, "T-0117"))
    assert done and "The orbit time changed again during the test" in got["manifest"]["notes"]
    for view in ("operator", "analyst"):
        assert [(v["rule"], v["text"]) for v in got["verdicts"][view]["commands"]] == \
            [(2, "The two tests had different passes")] * 3


def test_main_takes_the_live_folder_and_honours_live_runtime(tmp_path, monkeypatch):
    # M8: uses the run folder the console passed (--live), and runtime prefers LIVE_RUNTIME as the console does
    seen = []

    def fake_build(live):
        seen.append(live)
        raise run.RunError("Cannot decide the run folder")
    monkeypatch.setattr(run, "build_env", fake_build)
    monkeypatch.setenv("LIVE_RUNTIME", str(tmp_path / "rt"))
    assert run.main(["T-0116", "--live", str(tmp_path / "other")]) == 2
    assert run.main(["--live", "archive/live_02", "T-0116"]) == 2
    assert run.main(["T-0116"]) == 2
    assert seen == [tmp_path / "other", run.REPO / "archive" / "live_02", run.REPO / "live_ot"]
    assert bundle.read_last(tmp_path / "rt")["outcome"] == "refused"
    monkeypatch.delenv("LIVE_RUNTIME")
    assert run.runtime_of(tmp_path / "other") == tmp_path / "other" / "runtime"


@pytest.mark.parametrize("argv", [[], ["T-0116", "--live"], ["T-0116", "T-0117"], ["--bogus", "T-0116"]])
def test_main_usage_errors(argv, capsys):
    assert run.main(argv) == 2
    assert "Usage" in capsys.readouterr().err


# ---------------------------------------------------------------- mission tasks (attitude error · file reception)

MISSION = """mission:
  attitude: {commands: [1, 2], target_q: [0, 0, 0, 1], from: AOS+240s, to: LOS-0s, limit_deg: 5.0}
  file: {command: 1, size_bytes: 2000, min_pct: 100.0}
"""
ALL_OFFSETS = list(range(0, 2000, 200))
TM_OK = {"expected": 100, "received": 100, "missing_total": 0, "missing_head": 0, "missing_other": 0,
         "interval_median": 1.0, "interval_p95": 1.0, "period_s": 1.0, "auto_count": 0, "auto_last_t": None}


def mission_td(tmp_path, name, mission_text=MISSION):
    path = tmp_path / "defs" / f"{name}.yaml"
    path.parent.mkdir(exist_ok=True)
    path.write_text((REPO / "ivv" / "tests" / f"{name}.yaml").read_text(encoding="utf-8") + mission_text, encoding="utf-8")
    return testdef.load(path), path.read_text(encoding="utf-8")


def downlink(env, offsets, meta_size=2000, drop_command=None):
    """Fakes CF PDUs reaching the ground after command 1 is sent. Command number drop_command is removed from the send record."""
    inner = env.link_for

    def link_for(t0, t1):
        link = inner(t0, t1)
        cmds = link.command_chains()
        sent = cmds[0]["t"]
        if drop_command is not None:
            kept = [c for i, c in enumerate(cmds, 1) if i != drop_command]
            link.command_chains = lambda: kept
        link.tm_log = [tm_row(1, sent + 1.0, pdu_packet("metadata", size=meta_size))] + [
            tm_row(i + 2, sent + 1.1 + 0.1 * i, pdu_packet("data", offset=off)) for i, off in enumerate(offsets)]
        return link
    env.link_for = link_for


def attitude_record(env, err_deg=0.3, lag_s=0.0):
    """Fakes 42 recording the attitude every second, with the file showing it lag_s seconds late."""
    env.box.att_calls, env.box.att_bias = [], []

    def attitude(target_q, epoch, clock0):
        env.box.att_calls.append((tuple(target_q), env.now()))
        env.box.att_bias.append(env.box.bias)                # the condition that was set at the moment the attitude record was read
        upto = env.now() - lag_s - clock0
        return [(float(t), err_deg, (0.0, 0.0, 0.0, 1.0)) for t in range(int(epoch - clock0), int(upto) + 1)], 0
    env.attitude = attitude


def run_mission(env, tmp_path, name, mission_text=MISSION):
    td, text = mission_td(tmp_path, name, mission_text)
    env.box.td = td
    folder = run.run_test(env, td, text)
    return folder, bundle.read(folder)


def mission_labels(data, view):
    return [(r["key"], r["label"]) for r in data["verdicts"][view]["mission"]]


def test_mission_record_goes_into_the_bundle(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    folder, data = run_mission(env, tmp_path, "T-0116")
    m, p = data["record"]["mission"], data["manifest"]["pass"]
    assert (m["aos"], m["los"]) == (p["aos_sim"], p["los_sim"])
    att = m["attitude"]
    assert att["w0"] == pytest.approx(p["aos_sim"] + 240) and att["w1"] == pytest.approx(p["los_sim"])
    assert att["max"] == 0.3 and att["over_s"] == 0.0 and att["complete"] is True and att["n"] > 300
    assert att["target_q"] == [0, 0, 0, 1] and att["unsent"] == [] and att["joined"] == 0
    assert att["series"][0][0] == pytest.approx(p["aos_sim"], abs=1.0), "The trend is kept from the start of the pass"
    fil = m["file"]
    assert (fil["pct"], fil["received"], fil["size"], fil["gaps"], fil["pdus"]) == (100.0, 2000, 2000, 0, 11)
    assert fil["sent"] == pytest.approx(p["aos_sim"] + 120.3) and fil["meta_size"] == 2000 and fil["w1"] == p["los_sim"]
    assert fil["series"][-1][1] == 100.0
    assert env.box.att_calls[0][0] == (0.0, 0.0, 0.0, 1.0), "Attitude error is computed from the target attitude of the test definition"
    assert mission_labels(data, "analyst") == [("attitude", mission.MET), ("file", mission.MET)]
    assert mission_labels(data, "operator") == [("attitude", judge.HOLD), ("file", mission.MET)]
    assert data["verdicts"]["developer"]["mission"] == []
    assert data["manifest"]["notes"] == []
    rows = (folder / "attitude.csv").read_text(encoding="utf-8").splitlines()
    assert rows[0] == "sim_s,q1,q2,q3,q4,error_deg" and rows[1].endswith(",0,0,0,1,0.3000")
    assert len(rows) - 1 == int(p["los_sim"]) - int(p["aos_sim"] - 1e-9), "The samples of the pass are kept without thinning"
    pdus = (folder / "file_pdus.csv").read_text(encoding="utf-8").splitlines()
    assert pdus[0] == "sim_s,offset,length" and len(pdus) == 11 and pdus[-1].endswith(",1800,200")


def test_mission_impact_against_a_baseline_that_met_the_requirements(env, tmp_path):
    base_td, _ = mission_td(tmp_path, "T-0116")
    chains = [chain.Chain(p.index, p.command, 0.0, 10.0, False, sent=1.0, rf=1.1, sat_rx=1.2) for p in base_td.schedule]
    att = {"w0": 240.0, "w1": 579.0, "limit_deg": 5.0, "tail_s": 60.0, "n": 340, "complete": True, "max": 0.2,
           "max_at": 300.0, "tail_mean": 0.2, "over_s": 0.0, "first": 240.0, "last": 579.0, "series": [], "unsent": []}
    fil = {"size": 2000, "received": 2000, "pct": 100.0, "segments": 10, "gaps": 0, "w1": 579.0, "min_pct": 100.0,
           "sent": 120.3, "pdus": 11, "series": []}
    rec = {"chains": chains, "tm": TM_OK, "classes": {"auto": [], "unplanned": []},
           "mission": {"aos": 0.0, "los": 579.0, "attitude": att, "file": fil}}
    bundle.write(env.results / "20261129-000000-Run", base_td, "id: T-0116\n", rec, {},
                 {"finished_unix": 5.0, "pass": {"max_el": 64.25, "length_s": 579.06}})
    downlink(env, ALL_OFFSETS[:3])
    attitude_record(env, err_deg=30.8)
    _folder, data = run_mission(env, tmp_path, "T-0117")
    an = data["verdicts"]["analyst"]["mission"]
    assert [(r["key"], r["label"]) for r in an] == [("attitude", judge.IMPACT), ("file", judge.IMPACT)]
    assert an[0]["changed_from"] == judge.HOLD and an[0]["metric"]["base"] == 0.2 and an[0]["metric"]["cmp"] == 30.8
    assert an[1]["metric"]["cmp"] == 30.0 and an[1]["metric"]["received"] == 600
    assert mission_labels(data, "operator") == [("attitude", judge.HOLD), ("file", judge.IMPACT)]
    assert env.box.att_bias and set(env.box.att_bias) == {3.0}, "The attitude record is read while the condition is applied"
    assert bias_calls(env) == ["3", "0"] and env.box.bias == 0.0, "The condition is removed after that"


def test_runner_waits_for_the_attitude_record_to_reach_the_window_end(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env, lag_s=75.0)                 # 42's file writes are delayed, so the last line shows up 75 s late
    _folder, data = run_mission(env, tmp_path, "T-0116")
    att = data["record"]["mission"]["attitude"]
    waited = env.box.att_calls[-1][1] - env.box.att_calls[0][1]
    assert len(env.box.att_calls) > 1 and 0 < waited <= run.ATTITUDE_WAIT_S
    assert att["complete"] is True and att["last"] >= att["w1"] - 1.0
    assert run.NOTE_ATTITUDE_SHORT not in data["manifest"]["notes"]


def test_runner_stops_waiting_and_holds_when_the_record_stays_short(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env, lag_s=400.0)
    _folder, data = run_mission(env, tmp_path, "T-0116")
    waited = env.box.att_calls[-1][1] - env.box.att_calls[0][1]
    assert run.ATTITUDE_WAIT_S <= waited < run.ATTITUDE_WAIT_S + 2 * run.ATTITUDE_POLL_S
    assert data["record"]["mission"]["attitude"]["complete"] is False
    assert run.NOTE_ATTITUDE_SHORT in data["manifest"]["notes"]
    row = data["verdicts"]["analyst"]["mission"][0]
    assert (row["label"], row["text"]) == (judge.HOLD, "The attitude record covers only part of the evaluation window")


def test_an_attitude_record_that_never_reaches_the_window_is_noted(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env, lag_s=600.0)                # the record stopped before the evaluation window opened
    _folder, data = run_mission(env, tmp_path, "T-0116")
    att = data["record"]["mission"]["attitude"]
    assert att["n"] == 0 and data["manifest"]["notes"] == [run.NOTE_ATTITUDE_NONE]
    row = data["verdicts"]["analyst"]["mission"][0]
    assert (row["label"], row["text"]) == (judge.HOLD, "No attitude record in the evaluation window")


def test_unread_attitude_record_and_missing_file_data(env, tmp_path):
    folder, data = run_mission(env, tmp_path, "T-0116")        # there is no way to read the attitude record and no PDU arrived
    m = data["record"]["mission"]
    assert m["attitude"] is None and data["manifest"]["notes"] == [run.NOTE_ATTITUDE_UNREAD]
    assert (m["file"]["pct"], m["file"]["pdus"], m["file"]["tsn"], m["file"]["series"]) == (0.0, 0, None, [])
    an = data["verdicts"]["analyst"]["mission"]
    assert (an[0]["label"], an[0]["text"]) == (judge.HOLD, "Could not read the attitude record")
    assert an[1]["label"] == mission.UNMET, "The command was sent but no file data arrived"
    assert not (folder / "attitude.csv").exists() and not (folder / "file_pdus.csv").exists()


def test_unsent_task_commands_hold_the_mission_verdicts(env, tmp_path):
    downlink(env, ALL_OFFSETS, drop_command=1)       # command 1 is both an attitude task command and the command that starts the file transfer
    attitude_record(env, err_deg=160.0)
    _folder, data = run_mission(env, tmp_path, "T-0116")
    m = data["record"]["mission"]
    assert m["attitude"]["unsent"] == [1] and m["file"]["sent"] is None and m["file"]["pct"] == 0.0
    assert [(r["label"], r["text"]) for r in data["verdicts"]["analyst"]["mission"]] == [
        (judge.HOLD, "The attitude task commands could not be sent to the satellite"), (judge.HOLD, "The file transfer command could not be sent to the satellite")]
    assert data["manifest"]["notes"] == [], "An operator line missing at the observation point is different from a failed send request"


def test_file_size_that_differs_from_the_definition_is_noted(env, tmp_path):
    downlink(env, ALL_OFFSETS, meta_size=2500)
    attitude_record(env)
    _folder, data = run_mission(env, tmp_path, "T-0116")
    assert data["manifest"]["notes"] == [run.NOTE_FILE_SIZE.format(seen=2500, want=2000)]
    assert data["record"]["mission"]["file"]["pct"] == 100.0, "The reception rate is computed from the file size of the test definition"


def test_tests_without_a_mission_section_keep_their_record_shape(env):
    data = bundle.read(go(env, "T-0116"))
    assert "mission" not in data["record"] and "mission" not in data["verdicts"]["analyst"]


# ---------------------------------------------------------------- refused before the pass: old command relay, simulation time limit, order of windows

def _relay_with(first: int) -> str:
    """Copy of the current relay with only the first first lines of the allow list. The first three lines are the list before the mission operations scenario commands were added."""
    head, rest = RELAY_TEXT.split("ALLOWED = [", 1)
    block, tail = rest.split("].freeze", 1)
    rows = [ln for ln in block.splitlines() if ln.strip().startswith("/")]
    return head + "ALLOWED = [\n" + "\n".join(rows[:first]) + "\n].freeze" + tail


OLD_RELAY = _relay_with(3)


def nothing_changed(env, before):
    assert (env.runtime / "scenario.json").read_bytes() == before
    assert bias_calls(env) == [] and env.box.send_times == [] and bundle.read_active(env.runtime) is None
    assert not (env.run_dir / "evidence").exists()


def test_an_old_relay_copy_refuses_the_mission_schedule_before_anything_changes(env):
    # if only the simulation is restarted, the command relay in the COSMOS container stays the old copy. This must be known before the pass starts
    env.box.relay = OLD_RELAY
    before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError) as e:
        go(env, "T-0120")
    assert str(e.value) == ("The running COSMOS command relay does not accept 5 commands of this test (#1, #2, #3, #4, #5). "
                            "Restart the COSMOS command relay with live_ot/nos3/nos3.sh relay")
    nothing_changed(env, before)
    assert ["docker", "exec", "jn-gsw", "cat", "/tmp/gsw_relay.rb"] in env.box.calls


def test_an_old_relay_copy_still_runs_the_tests_whose_commands_it_accepts(env):
    env.box.relay = OLD_RELAY
    assert bundle.read(go(env, "T-0116"))["manifest"]["test"] == "T-0116"


def test_a_relay_copy_that_lacks_one_command_names_that_command(env):
    env.box.relay = _relay_with(7)                    # copy missing only the file downlink
    with pytest.raises(run.RunError, match=r"does not accept 1 command of this test \(#5\)\. Restart the COSMOS command relay with live_ot/nos3/nos3\.sh relay"):
        go(env, "T-0120")


@pytest.mark.parametrize("relay", [None, "puts 1\n", "ALLOWED = [\n].freeze\n"])
def test_an_unreadable_relay_copy_refuses_before_anything_changes(env, relay):
    env.box.relay = relay
    before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError) as e:
        go(env, "T-0116")
    assert str(e.value) == ("Could not read the allow list of the running COSMOS command relay. "
                            "Restart the COSMOS command relay with live_ot/nos3/nos3.sh relay")
    nothing_changed(env, before)


def test_a_relay_that_is_not_running_refuses_before_anything_changes(env):
    # nos3.sh relay replaced the copy but the new relay failed to start: looking only at the copy, every command would be accepted
    env.box.relay_up = False
    before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError) as e:
        go(env, "T-0120")
    assert str(e.value) == ("No command relay process found in the COSMOS container. "
                            "Restart the COSMOS command relay with live_ot/nos3/nos3.sh relay")
    nothing_changed(env, before)
    asked = [a for a in env.box.calls if a[:4] == ["docker", "exec", "jn-gsw", "pgrep"]]
    assert asked == [["docker", "exec", "jn-gsw", "pgrep", "-f", r"ruby .*gsw_relay\.rb"]], "Runs only pgrep, without going through a shell"


def need_s(name):
    """Simulation time this test uses from now until it ends: margin before the pass, the pass, margin after, verdict time limit."""
    g = orbit.pass_geometry(ot_sim.orbit_azel, SC, 82, 8.0)
    return orbit.LEAD_S + (g["los_tt"] - g["aos_tt"]) + run.SETTLE_S + td_of(name).criteria.deadline_s


NOW_SIM = T0 - CLOCK0


def test_refuses_when_the_simulation_has_reached_its_time_limit(env):
    env.sim_limit = NOW_SIM - 5.0
    before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError) as e:
        go(env, "T-0116")
    assert str(e.value) == f"The simulation reached its time limit ({NOW_SIM - 5.0:.0f} s). Restart the simulation"
    nothing_changed(env, before)


def test_refuses_when_the_test_would_run_past_the_time_limit(env):
    need = need_s("T-0116")
    env.sim_limit = NOW_SIM + need - 1.0
    before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError) as e:
        go(env, "T-0116")
    assert str(e.value) == (f"{need - 1.0:.0f} s remain until the simulation time limit ({env.sim_limit:.0f} s), "
                            f"and this test needs {need:.0f} s. Restart the simulation")
    assert 700 < need < 900
    nothing_changed(env, before)


def test_runs_when_the_test_fits_before_the_time_limit(env):
    env.sim_limit = NOW_SIM + need_s("T-0116") + 1.0
    folder = go(env, "T-0116")
    finished = bundle.read(folder)["manifest"]["finished_unix"]
    assert finished - CLOCK0 <= env.sim_limit, "The time the bundle was written is within the limit"


def test_a_simulation_whose_capture_stopped_growing_is_refused_before_anything_changes(env):
    # the process exists and time limit remains, but simulation time does not advance (paused and the like): refused now, not after the pass
    env.capture_age = lambda: 43.4
    before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError) as e:
        go(env, "T-0116")
    assert str(e.value) == (f"No new record in the observation point capture files for 43 s (run folder {env.run_dir.name}). "
                            "Check whether the simulation has stopped")
    nothing_changed(env, before)


@pytest.mark.parametrize("age", [float(run.STALL_S), None])
def test_a_capture_that_is_still_growing_or_unknown_does_not_stop_the_test(env, age):
    env.capture_age = lambda: age
    assert bundle.read(go(env, "T-0116"))["manifest"]["test"] == "T-0116"


def test_the_time_limit_is_named_before_the_stalled_capture(env):
    # a simulation that reached its time limit has also stopped capturing. The reason is the time limit
    env.sim_limit, env.capture_age = NOW_SIM - 5.0, lambda: 26000.0
    with pytest.raises(run.RunError, match="reached its time limit"):
        go(env, "T-0116")


def test_capture_age_reads_the_newest_capture_file(tmp_path):
    files = [p["file"] for p in run._pcaps(0.0, 0.0)]
    assert len(files) >= 2, "capture files of the NOS3 observation point"
    assert run.capture_age(tmp_path, 1000.0) is None, "Unknown if no file is found"
    for i, name in enumerate(files[:2]):
        (tmp_path / name).write_bytes(b"")
        os.utime(tmp_path / name, (900.0 + 50 * i, 900.0 + 50 * i))
    assert run.capture_age(tmp_path, 1000.0) == 50.0, "Measured from the file written last"


def test_sim_time_limit_reads_the_ini(tmp_path):
    ini = tmp_path / "omnetpp.ini"
    for text, want in [("[General]\nsim-time-limit = 7200s\n", 7200.0), ("sim-time-limit=2h\n", 7200.0),
                       ("  sim-time-limit = 90min  # comment\n", 5400.0), ("sim-time-limit = 0.5d\n", 43200.0),
                       ("# sim-time-limit = 7200s\n", None), ("cpu-time-limit = 7200s\n", None), ("", None),
                       ("sim-time-limit = ${limit}\n", None)]:
        ini.write_text(text, encoding="utf-8")
        assert run.sim_time_limit(ini) == want, text
    assert run.sim_time_limit(tmp_path / "missing-file.ini") is None
    live = (REPO / "live_ot" / "simulations" / "omnetpp.ini")
    has_line = any(ln.startswith("sim-time-limit") for ln in live.read_text(encoding="utf-8").splitlines())
    assert (run.sim_time_limit(live) is not None) == has_line, "Reads the form written in the ini of the run folder"


def test_an_attitude_window_that_does_not_open_before_it_closes_is_refused(env, tmp_path):
    td, text = mission_td(tmp_path, "T-0116", MISSION.replace("from: AOS+240s", "from: AOS+900s"))   # the pass is about 579 s
    env.box.td = td
    before = (env.runtime / "scenario.json").read_bytes()
    with pytest.raises(run.RunError, match=r"The start of the attitude evaluation window \(AOS\+900s\) is not earlier than its end \(LOS-0s\)"):
        run.run_test(env, td, text)
    nothing_changed(env, before)


@pytest.mark.parametrize("what,words", [
    ("relay", "Not started: Could not read the allow list of the running COSMOS command relay"),
    ("relay_down", "Not started: No command relay process found in the COSMOS container"),
    ("limit", "Not started: The simulation reached its time limit"),
    ("stalled", "Not started: No new record in the observation point capture files for 60 s"),
])
def test_last_run_names_these_refusals_as_not_started(env_with_baseline, monkeypatch, what, words):
    env = env_with_baseline
    if what == "relay":
        env.box.relay = None
    elif what == "relay_down":
        env.box.relay_up = False
    elif what == "stalled":
        env.capture_age = lambda: 60.0
    else:
        env.sim_limit = NOW_SIM
    assert via_main(env, "T-0117", monkeypatch) == 2
    last = bundle.read_last(env.runtime)
    assert last["outcome"] == "refused" and last["message"].startswith(words)


# ---------------------------------------------------------------- commands the relay refused during the pass, capture broken off during the pass

REFUSED = "Refused: Command not in the allow list"


def refuse(env, numbers, why=REFUSED):
    """Fakes the relay refusing the send requests of the commands in numbers: the operator command remains at the observation point, and there is no record of COSMOS issuing it (mid)
    and no record of later segments."""
    def reply(command):
        if command in {env.box.td.schedule[n - 1].command for n in numbers}:
            return 1, f"NOS3 operator command 10.30.20.12:7701\n{why}\n"
        return 0, f"Sent {command}\n"
    env.box.send_reply = reply
    inner = env.link_for

    def link_for(t0, t1):
        link = inner(t0, t1)
        for n in numbers:
            link.command_chains()[n - 1].update(mid=None, fc=None, hops={})
        return link
    env.link_for = link_for


def test_a_command_the_relay_refused_is_not_sent_for_its_task(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env, err_deg=160.0)              # the task did not start, so the attitude is far from the target
    refuse(env, [2])
    _folder, data = run_mission(env, tmp_path, "T-0116")
    m = data["record"]["mission"]
    assert m["attitude"]["unsent"] == [2] and m["attitude"]["max"] == 160.0 and m["file"]["sent"] is not None
    an = data["verdicts"]["analyst"]["mission"]
    assert (an[0]["label"], an[0]["text"]) == (judge.HOLD, "The attitude task commands could not be sent to the satellite")
    assert an[1]["label"] == mission.MET, "Command no. 1 was sent and the whole file arrived"
    assert data["manifest"]["notes"] == [run.NOTE_SEND_FAILED.format(n=2, why=REFUSED)]
    ch = data["record"]["chains"][1]
    assert ch.sent is not None and ch.rf is None and ch.sat_rx is None, "The operator line remains at the observation point"


def test_a_refused_file_command_holds_the_file_verdict_instead_of_failing_it(env, tmp_path):
    attitude_record(env)
    refuse(env, [1], why="Refused: Command parameter 'DEST_ID' = 21 not in valid range")
    _folder, data = run_mission(env, tmp_path, "T-0116")
    m = data["record"]["mission"]
    assert m["file"]["sent"] is None and m["file"]["pct"] == 0.0 and m["attitude"]["unsent"] == [1]
    assert [(r["label"], r["text"]) for r in data["verdicts"]["analyst"]["mission"]] == [
        (judge.HOLD, "The attitude task commands could not be sent to the satellite"), (judge.HOLD, "The file transfer command could not be sent to the satellite")]
    assert mission_labels(data, "operator") == [("attitude", judge.HOLD), ("file", judge.HOLD)]
    assert data["manifest"]["notes"] == [
        "The send request for command #1 failed: Refused: Command parameter 'DEST_ID' = 21 not in valid range"]


def test_a_send_that_failed_but_was_seen_on_the_satellite_side_counts_as_sent(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    env.box.send_reply = (124, "")                   # no reply was received (timeout). The command was observed on the satellite-side segments
    _folder, data = run_mission(env, tmp_path, "T-0116")
    m = data["record"]["mission"]
    assert m["attitude"]["unsent"] == [] and m["file"]["sent"] is not None
    assert mission_labels(data, "analyst") == [("attitude", mission.MET), ("file", mission.MET)]
    assert data["manifest"]["notes"] == [run.NOTE_SEND_FAILED_BUT_SEEN.format(n=n, why="No reply") for n in (1, 2, 3)]


def capture_ends(env, at):
    """Fakes the last record time of the capture file. at is (aos, los) -> simulation seconds."""
    inner = env.link_for

    def link_for(t0, t1):
        link = inner(t0, t1)
        link.capture_end = at(t0 + run.PAD_S, t1 - run.PAD_S)
        return link
    env.link_for = link_for


def test_a_capture_that_ends_before_los_stops_the_test_without_a_bundle(env, tmp_path):
    # the simulation stopped during the pass. Later commands and reports were not missing but not captured
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    capture_ends(env, lambda aos, los: los - 40.0)
    with pytest.raises(run.RunError) as e:
        run_mission(env, tmp_path, "T-0116")
    assert str(e.value) == "Observation point capture ended 40 s before the end of the pass. Check whether the simulation has stopped"
    assert bundle.read_active(env.runtime) is None and not (env.run_dir / "evidence").exists()
    assert env.box.att_calls == [], "Mission indicators are not computed either"


def test_a_capture_without_any_record_stops_the_test(env):
    capture_ends(env, lambda aos, los: 0.0)
    with pytest.raises(run.RunError, match=r"No record in the observation point capture files\. Check the capture files in run folder 20261130-000000-Run"):
        go(env, "T-0116")
    assert bundle.read_active(env.runtime) is None and not (env.run_dir / "evidence").exists()


def test_a_capture_that_reaches_los_is_judged(env):
    capture_ends(env, lambda aos, los: los)
    assert bundle.read(go(env, "T-0116"))["manifest"]["test"] == "T-0116"


def test_last_run_says_the_test_was_interrupted_when_the_capture_ended_early(env_with_baseline, monkeypatch):
    env = env_with_baseline
    capture_ends(env, lambda aos, los: los - 300.0)
    assert via_main(env, "T-0117", monkeypatch) == 2
    last = bundle.read_last(env.runtime)
    assert last["outcome"] == "failed" and last["message"].startswith("Stopped: Observation point capture ended 300 s before the end of the pass")
    assert bias_calls(env) == ["3", "0"] and bundle.read_active(env.runtime) is None


# ---------------------------------------------------------------- attitude sensor validity (satellite reports)

SENSOR_PACKET = "GENERIC_STAR_TRACKER GENERIC_STAR_TRACKER_DATA_TLM"
MISSION_SENSOR = MISSION.replace(
    "limit_deg: 5.0}",
    "limit_deg: 5.0,\n             sensor: {packet: " + SENSOR_PACKET + ", field: STAR_TRACKER_IS_VALID, commands: [1]}}")
TASK_START_S = 180                                   # the attitude task in MISSION starts with command 2 (AOS+180 s). Command 1 turns the sensor on


def sensor_reports(env, valid):
    """Fakes the star tracker reporting every second from pass start. valid(seconds after pass start) -> is it valid (None means no
    report then). If valid is None there are no reports at all."""
    env.box.decoded = []
    inner = env.link_for

    def link_for(t0, t1):
        env.box.window = (t0 + run.PAD_S, t1 - run.PAD_S)
        return inner(t0, t1)

    def decode(tm_log, packets):
        env.box.decoded.append(set(packets))
        if valid is None:
            return []
        aos, los = env.box.window
        return [{"t": aos + k, "packet": SENSOR_PACKET, "seq": k & 0x3FFF,
                 "values": {"STAR_TRACKER_IS_VALID": 1 if valid(k) else 0, "STAR_TRACKER_Q0": "0.5"}}
                for k in range(int(los - aos) + 1) if valid(k) is not None]
    env.link_for, env.decode = link_for, decode


def lose(env, numbers):
    """Fakes the commands in numbers being observed only up to ground station RF send and not arriving at the satellite. The send request was accepted."""
    inner = env.link_for

    def link_for(t0, t1):
        link = inner(t0, t1)
        for n in numbers:
            link.command_chains()[n - 1]["hops"].pop("S3@sat", None)
        return link
    env.link_for = link_for


def sensor_run(env, tmp_path, valid, err_deg=0.3):
    downlink(env, ALL_OFFSETS)
    attitude_record(env, err_deg=err_deg)
    sensor_reports(env, valid)
    _folder, data = run_mission(env, tmp_path, "T-0116", MISSION_SENSOR)
    return data, data["record"]["mission"]["attitude"], data["verdicts"]["analyst"]["mission"][0]


def test_sensor_validity_is_recorded_from_the_satellites_reports(env, tmp_path):
    data, att, row = sensor_run(env, tmp_path, lambda k: True)
    p = data["manifest"]["pass"]
    reports = int(p["los_sim"] - p["aos_sim"]) + 1 - (TASK_START_S + 1)       # reports after task start (+180.3 s): from +181 s
    assert att["sensor"] == {"t0": pytest.approx(p["aos_sim"] + TASK_START_S + 0.3), "n": reports, "valid": reports,
                             "at_start": True, "lost": []}
    assert SENSOR_PACKET in env.box.decoded[0], "The sensor packets are also decoded from the satellite reports"
    assert row["label"] == mission.MET and data["manifest"]["notes"] == []


def test_an_invalid_star_tracker_at_the_start_holds_the_attitude_verdict(env, tmp_path):
    # if the star tracker does not give a valid attitude, attitude control does not start: the attitude error then is not the condition's impact
    data, att, row = sensor_run(env, tmp_path, lambda k: k >= 400, err_deg=160.0)
    assert att["sensor"]["at_start"] is False and att["max"] == 160.0
    assert (row["label"], row["text"]) == (judge.HOLD, "The star tracker did not report a valid attitude when the task started")
    bad = 400 - (TASK_START_S + 1)
    assert att["sensor"]["n"] - att["sensor"]["valid"] == bad
    assert data["manifest"]["notes"] == [run.NOTE_SENSOR_START, run.NOTE_SENSOR.format(n=att["sensor"]["n"], bad=bad)]
    assert mission_labels(data, "operator")[0] == ("attitude", judge.HOLD)
    assert data["verdicts"]["analyst"]["mission"][1]["label"] == mission.MET, "File reception rate is judged as it is"


def test_a_star_tracker_that_drops_out_later_is_noted_and_the_attitude_is_still_judged(env, tmp_path):
    data, att, row = sensor_run(env, tmp_path, lambda k: not 300 <= k < 310)
    assert att["sensor"]["at_start"] is True and att["sensor"]["n"] - att["sensor"]["valid"] == 10
    assert row["label"] == mission.MET
    assert data["manifest"]["notes"] == [run.NOTE_SENSOR.format(n=att["sensor"]["n"], bad=10)]


def test_missing_star_tracker_reports_are_noted_and_a_met_requirement_stays_met(env, tmp_path):
    data, att, row = sensor_run(env, tmp_path, None)
    assert att["sensor"] == {"t0": pytest.approx(data["manifest"]["pass"]["aos_sim"] + TASK_START_S + 0.3),
                             "n": 0, "valid": 0, "at_start": None, "lost": []}
    assert row["label"] == mission.MET and data["manifest"]["notes"] == [run.NOTE_SENSOR_SILENT]


def test_missing_star_tracker_reports_hold_a_requirement_miss(env, tmp_path):
    # an attitude error above requirement is judged as the result of the task only when there is a report that the star tracker was valid when the task started
    data, att, row = sensor_run(env, tmp_path, None, err_deg=160.0)
    assert att["sensor"]["at_start"] is None and att["max"] == 160.0
    assert (row["label"], row["text"]) == (
        judge.HOLD, "There is no star tracker report from when the task started, so it cannot be confirmed that attitude control started")
    assert data["manifest"]["notes"] == [run.NOTE_SENSOR_SILENT]


def test_a_star_tracker_that_was_invalid_at_the_start_does_not_undo_a_met_requirement(env, tmp_path):
    data, att, row = sensor_run(env, tmp_path, lambda k: k >= 200)
    assert att["sensor"]["at_start"] is False and row["label"] == mission.MET
    assert data["manifest"]["notes"] == [run.NOTE_SENSOR_START,
                                         run.NOTE_SENSOR.format(n=att["sensor"]["n"], bad=200 - (TASK_START_S + 1))]


def test_a_report_just_before_the_start_does_not_hold_a_task_the_tracker_was_valid_for(env, tmp_path):
    # only the report 0.3 s before the command is not valid and all after are valid: attitude control worked throughout the task
    data, att, row = sensor_run(env, tmp_path, lambda k: k > TASK_START_S, err_deg=160.0)
    assert att["sensor"]["at_start"] is True and att["sensor"]["valid"] == att["sensor"]["n"]
    assert row["label"] == mission.UNMET and data["manifest"]["notes"] == []


def test_a_hold_for_the_star_tracker_is_noted_even_when_every_later_report_is_valid(env, tmp_path):
    # no report for 15 s after the start and the report just before is not valid: the reason for withholding also remains in the runner record
    def valid(k):
        return False if k <= TASK_START_S else None if k <= TASK_START_S + 15 else True
    data, att, row = sensor_run(env, tmp_path, valid, err_deg=160.0)
    assert att["sensor"]["at_start"] is False and att["sensor"]["valid"] == att["sensor"]["n"] > 0
    assert (row["label"], row["text"]) == (judge.HOLD, "The star tracker did not report a valid attitude when the task started")
    assert data["manifest"]["notes"] == [run.NOTE_SENSOR_START]


def test_a_tracker_command_that_did_not_arrive_explains_the_silence_and_the_miss_is_judged(env, tmp_path):
    # the star tracker on command did not arrive at the satellite: the reason there are no reports is in the command record, so the attitude error above requirement is judged
    lose(env, [1])
    data, att, row = sensor_run(env, tmp_path, None, err_deg=160.0)
    assert att["sensor"]["at_start"] is None and att["sensor"]["lost"] == [1] and att["unsent"] == []
    assert row["label"] == mission.UNMET and row["text"].startswith("Attitude error exceeded the requirement 5.0°")
    assert data["manifest"]["notes"] == [run.NOTE_TASK_LOST.format(which="#1"), run.NOTE_SENSOR_SILENT]
    first = data["record"]["chains"][0]
    assert first.sat_rx is None and first.rf is not None, "Observed only up to the ground station RF transmission"


def test_a_mode_command_that_did_not_arrive_is_judged_whatever_the_tracker_reported(env, tmp_path):
    lose(env, [2])
    data, att, row = sensor_run(env, tmp_path, lambda k: False, err_deg=160.0)
    assert att["sensor"]["at_start"] is False and att["sensor"]["lost"] == [2]
    assert row["label"] == mission.UNMET
    assert data["manifest"]["notes"][0] == run.NOTE_TASK_LOST.format(which="#2")


def test_a_tracker_that_reported_was_on_even_if_its_command_was_not_seen_arriving(env, tmp_path):
    # if there are reports, the star tracker was on: with a report saying not valid, the attitude error above requirement stays withheld
    lose(env, [1])
    data, att, row = sensor_run(env, tmp_path, lambda k: False, err_deg=160.0)
    assert att["sensor"]["at_start"] is False and att["sensor"]["lost"] == []
    assert (row["label"], row["text"]) == (judge.HOLD, "The star tracker did not report a valid attitude when the task started")


def test_a_command_the_satellite_confirmed_is_not_lost_without_a_capture_record(env, tmp_path):
    # a command not in the satellite-side capture but reported as processed by the satellite was delivered: it is not a reason for the star tracker having no reports
    downlink(env, ALL_OFFSETS)
    attitude_record(env, err_deg=160.0)
    sensor_reports(env, None)
    lose(env, [1])

    def decode(tm_log, packets):
        sent = env.box.window[0] + 120 + 0.3              # ground send of command 1 (AOS+120 s)
        return [{"t": sent + dt, "packet": "CF CF_HKPACKET", "seq": i, "values": {"CMDCOUNTER": n, "ERRCOUNTER": 0}}
                for i, (dt, n) in enumerate([(-1.0, 5), (1.0, 6)])]
    env.decode = decode
    _folder, data = run_mission(env, tmp_path, "T-0116", MISSION_SENSOR)
    first = data["record"]["chains"][0]
    assert first.sat_rx is None and first.report.kind == "ok"
    assert data["record"]["mission"]["attitude"]["sensor"]["lost"] == []
    row = data["verdicts"]["analyst"]["mission"][0]
    assert (row["label"], row["text"]) == (
        judge.HOLD, "There is no star tracker report from when the task started, so it cannot be confirmed that attitude control started")
    assert data["manifest"]["notes"] == [run.NOTE_SENSOR_SILENT]


def test_a_lost_tracker_command_shows_the_impact_against_a_baseline_that_met_the_requirement(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env, err_deg=0.3)
    sensor_reports(env, lambda k: True)
    _folder, base = run_mission(env, tmp_path, "T-0116", MISSION_SENSOR)
    assert base["verdicts"]["analyst"]["mission"][0]["label"] == mission.MET
    attitude_record(env, err_deg=160.0)              # comparison test following in the same run: command 1 does not arrive at the satellite
    sensor_reports(env, None)
    lose(env, [1])
    _folder, data = run_mission(env, tmp_path, "T-0117", MISSION_SENSOR)
    row = data["verdicts"]["analyst"]["mission"][0]
    assert (row["label"], row["changed_from"]) == (judge.IMPACT, judge.HOLD)
    assert data["record"]["mission"]["attitude"]["sensor"]["lost"] == [1]
    assert data["verdicts"]["analyst"]["commands"][0]["text"] == "The command did not reach the satellite", "The cause is in the command verdict"


def test_sensor_validity_is_not_read_when_the_task_never_started(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env, err_deg=160.0)
    sensor_reports(env, lambda k: False)
    refuse(env, [2])
    _folder, data = run_mission(env, tmp_path, "T-0116", MISSION_SENSOR)
    att = data["record"]["mission"]["attitude"]
    assert "sensor" not in att and att["unsent"] == [2]
    assert data["manifest"]["notes"] == [run.NOTE_SEND_FAILED.format(n=2, why=REFUSED)]
    assert data["verdicts"]["analyst"]["mission"][0]["text"] == "The attitude task commands could not be sent to the satellite"


def test_tests_without_a_sensor_keep_the_attitude_record_shape(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    sensor_reports(env, lambda k: False)
    _folder, data = run_mission(env, tmp_path, "T-0116")
    assert "sensor" not in data["record"]["mission"]["attitude"] and SENSOR_PACKET not in env.box.decoded[0]


def test_a_command_cosmos_never_sent_holds_the_command_verdict(env_with_baseline):
    # for a command the relay refused, only the operator command remains at the observation point. Not read as not arrived at the ground station RF (impact confirmed)
    env = env_with_baseline
    refuse(env, [2])
    data = bundle.read(go(env, "T-0117"))
    assert [c.send_failed for c in data["record"]["chains"]] == [False, True, False]
    for view in ("operator", "analyst"):
        v = data["verdicts"][view]["commands"][1]
        assert (v["label"], v["text"]) == (judge.HOLD, "The operator command was observed, but there is no record of COSMOS sending this command"), view
    assert data["verdicts"]["analyst"]["commands"][0]["label"] != judge.HOLD, "The verdicts of other commands are unchanged"
    assert data["manifest"]["notes"] == [run.NOTE_SEND_FAILED.format(n=2, why=REFUSED)]
    assert not [m for m in env.box.marks if "send_failed" in m], "The runner's reply is not written to the progress marks: the console also decides from the observation records"


def test_the_verdict_follows_the_capture_when_the_runner_reply_and_the_capture_disagree(env_with_baseline):
    # the evidence for the verdict is ground observation. The reply the runner got remains only as a record sentence in the evidence bundle
    env = env_with_baseline
    env.box.send_reply = lambda command: ((1, "No reply\n") if command == env.box.td.schedule[1].command
                                          else (0, f"Sent {command}\n"))
    inner = env.link_for

    def link_for(t0, t1):
        link = inner(t0, t1)
        cmds = link.command_chains()
        cmds[1]["hops"] = {}                             # command 2: the request ended in failure, but COSMOS issued the command and it is not at the ground station RF
        cmds[2].update(mid=None, fc=None, hops={})       # command 3: the request was accepted, but only the operator command was observed
        return link
    env.link_for = link_for
    data = bundle.read(go(env, "T-0117"))
    assert [c.send_failed for c in data["record"]["chains"]] == [False, False, True]
    second, third = data["verdicts"]["analyst"]["commands"][1:]
    assert (second["label"], second["text"]) == (judge.IMPACT, "The command did not reach the ground station RF")
    assert (third["label"], third["text"]) == (judge.HOLD, "The operator command was observed, but there is no record of COSMOS sending this command")
    assert data["manifest"]["notes"] == [run.NOTE_SEND_FAILED_BUT_SEEN.format(n=2, why="No reply"),
                                         run.NOTE_NOT_EMITTED.format(n=3)]


def test_the_comparison_bundle_names_the_baseline_bundle_it_was_judged_against(env_with_baseline):
    data = bundle.read(go(env_with_baseline, "T-0117"))
    assert (data["manifest"]["baseline_run"], data["manifest"]["baseline_finished_unix"]) == ("20261129-000000-Run", 5.0)
    own = make_env(env_with_baseline.runtime.parent / "own")
    assert bundle.read(go(own, "T-0116"))["manifest"]["baseline_finished_unix"] is None


# ---------------------------------------------------------------- tests where the NOS3 clock departs from the wall clock

SLIPPED = "During the test, the NOS3 clock was up to 40.0 s behind the wall clock (requirement 2 s)"


def clock_calls(env, answer, takes=0.0):
    """Returns answer(which measurement it is) each time the NOS3 clock difference is measured, and collects the wall-clock times measuring started in env.box.clock_at.
    takes is the time (s) one measurement takes."""
    env.box.clock_at = []

    def measure():
        env.box.clock_at.append(env.now())
        if takes:
            env.sleep(takes)
        return answer(len(env.box.clock_at))
    env.nos3_clock = measure


def test_the_runner_waits_until_the_nos3_clock_can_be_measured_and_is_in_step(env_with_baseline):
    env = env_with_baseline
    answers = iter([None, -3.5])                         # just after restart: cannot measure yet, catching up on accumulated ticks
    env.nos3_clock = lambda: next(answers, 0.2)
    data = bundle.read(go(env, "T-0117"))
    assert "invalid" not in data["record"]
    said = [n for n in data["manifest"]["notes"] if "NOS3 clock" in n]
    assert len(said) == 1 and said[0].startswith("During the test, the difference between the NOS3 clock and the wall clock was at most 0.2 s"), "It remains only as evidence of a valid test"
    assert [c["label"] for c in data["verdicts"]["analyst"]["commands"]] != [judge.HOLD] * 3


@pytest.mark.parametrize("answer,words", [
    (-3.5, "The NOS3 clock is 3.5 s behind the wall clock. Check the clock difference with live_ot/nos3/nos3.sh sync"),
    (2.5, "The NOS3 clock is 2.5 s ahead of the wall clock. Check the clock difference with live_ot/nos3/nos3.sh sync"),
    (None, "The NOS3 clock cannot be measured. Check the clock difference with live_ot/nos3/nos3.sh sync"),
])
def test_the_runner_stops_before_the_condition_when_the_nos3_clock_stays_off(env_with_baseline, answer, words):
    env = env_with_baseline
    env.nos3_clock = lambda: answer
    with pytest.raises(run.RunError) as e:
        go(env, "T-0117")
    assert str(e.value) == words
    assert bias_calls(env) == [] and send_calls(env) == [], "Before the condition was applied, and no command was sent"
    assert bundle.read_active(env.runtime) is None


@pytest.mark.parametrize("after,why", [(-40.0, SLIPPED), (None, "The NOS3 clock cannot be measured")])
def test_a_nos3_clock_that_slipped_during_the_pass_holds_every_verdict(env, tmp_path, after, why):
    # the records of 42 and the flight software are placed on simulation time with the clock difference measured at start. If that difference changed, the record times are wrong:
    # lagging 42 samples are placed earlier than they really were, so a slew that ended late reads as ended before the evaluation window
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    answers = iter([0.1])                                # it matched before the pass
    env.nos3_clock = lambda: next(answers, after)
    _folder, data = run_mission(env, tmp_path, "T-0116")
    assert data["record"]["invalid"] == why and why in data["manifest"]["notes"]
    assert data["record"]["mission"]["attitude"]["max"] is not None, "The values read are kept in the evidence bundle"
    for view in ("operator", "analyst"):
        v = data["verdicts"][view]
        assert {(c["label"], c["text"]) for c in v["commands"]} == {(judge.HOLD, why)}, view
        assert (v["state"]["label"], v["state"]["text"]) == (judge.HOLD, why)
        assert (v["mission"][1]["label"], v["mission"][1]["text"]) == (judge.HOLD, why)
    assert data["verdicts"]["analyst"]["mission"][0]["text"] == why
    assert data["verdicts"]["operator"]["mission"][0]["text"] == mission.ATTITUDE_HIDDEN


def test_a_small_nos3_clock_difference_changes_nothing(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    env.nos3_clock = lambda: -td_of("T-0116").criteria.nos3_clock_tol_s   # the edge of the requirement
    _folder, data = run_mission(env, tmp_path, "T-0116")
    assert "invalid" not in data["record"]
    assert mission_labels(data, "analyst") == [("attitude", mission.MET), ("file", mission.MET)]


def test_a_nos3_clock_that_slipped_and_recovered_within_the_pass_still_holds_every_verdict(env, tmp_path):
    # measuring only right after the pass ends misses a clock difference that departed during the pass and came back: the satellite-side records of that span have wrong times
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    clock_calls(env, lambda k: -7.5 if k == 9 else 0.2)
    _folder, data = run_mission(env, tmp_path, "T-0116")
    why = "During the test, the NOS3 clock was up to 7.5 s behind the wall clock (requirement 2 s)"
    assert data["record"]["invalid"] == why and why in data["manifest"]["notes"]
    seen, p = data["record"]["nos3_clock"], data["manifest"]["pass"]
    assert (seen["worst_s"], seen["tol_s"], seen["unread"]) == (-7.5, 2.0, 0)
    assert p["aos_sim"] <= seen["worst_at"] <= p["los_sim"], "The value was measured within the pass"
    for view in ("operator", "analyst"):
        assert {(c["label"], c["text"]) for c in data["verdicts"][view]["commands"]} == {(judge.HOLD, why)}, view


def test_a_run_in_step_records_the_largest_nos3_clock_difference_as_evidence(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    clock_calls(env, lambda k: (0.1, -0.4, 0.3)[k % 3])
    folder, data = run_mission(env, tmp_path, "T-0116")
    n = len(env.box.clock_at) - 1                        # the first measurement is the check before the pass: it is not put into the test record
    seen = data["record"]["nos3_clock"]
    assert "invalid" not in data["record"] and n > 20
    assert (seen["tol_s"], seen["n"], seen["unread"], seen["worst_s"]) == (2.0, n, 0, -0.4)
    said = [x for x in data["manifest"]["notes"] if "NOS3 clock" in x]
    assert said == [f"During the test, the difference between the NOS3 clock and the wall clock was at most 0.4 s (requirement 2 s, {n} measurements)"]
    rows = (folder / "nos3_clock.csv").read_text(encoding="utf-8").splitlines()
    assert rows[0] == "sim_s,diff_s" and len(rows) == n + 1 and float(rows[1].split(",")[1]) == 0.3
    first, last = float(rows[1].split(",")[0]), float(rows[-1].split(",")[0])
    p = data["manifest"]["pass"]
    assert p["aos_sim"] <= first < p["aos_sim"] + run.CLOCK_POLL_S + 1 and last > p["los_sim"], "From the start of the pass until the records are gathered"


def test_measurements_that_fail_in_the_middle_are_counted_but_do_not_hold_the_verdicts(env, tmp_path):
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    clock_calls(env, lambda k: None if k in (5, 6) else 0.2)
    folder, data = run_mission(env, tmp_path, "T-0116")
    seen = data["record"]["nos3_clock"]
    assert "invalid" not in data["record"] and seen["unread"] == 2
    assert (f"During the test, the difference between the NOS3 clock and the wall clock was at most 0.2 s "
            f"(requirement 2 s, {seen['n']} measurements, 2 of which could not be measured)"
            in data["manifest"]["notes"])
    assert [r for r in (folder / "nos3_clock.csv").read_text(encoding="utf-8").splitlines() if r.endswith(",")], \
        "Times that could not be measured also remain in the raw record"


def test_the_nos3_clock_tolerance_is_read_from_the_test_definition(env, tmp_path):
    # the requirement is a verdict criterion set before the test: it remains in the copy of the test definition in the evidence bundle
    downlink(env, ALL_OFFSETS)
    attitude_record(env)
    clock_calls(env, lambda k: 0.1 if k == 1 else 1.0)
    _folder, data = run_mission(env, tmp_path, "T-0116")
    assert "invalid" not in data["record"], "The default limit is 2 s"
    path = tmp_path / "defs" / "T-0116.yaml"
    text = path.read_text(encoding="utf-8").replace("criteria: {", "criteria: {nos3_clock_tol_s: 0.5, ")
    path.write_text(text, encoding="utf-8")
    td = testdef.load(path)
    env.box.td = td
    clock_calls(env, lambda k: 0.1 if k == 1 else 1.0)
    data = bundle.read(run.run_test(env, td, text))
    assert data["record"]["invalid"] == "During the test, the NOS3 clock was up to 1.0 s ahead of the wall clock (requirement 0.5 s)"
    assert data["record"]["nos3_clock"]["tol_s"] == 0.5


def test_the_nos3_clock_check_before_the_pass_uses_the_same_tolerance(env, tmp_path):
    td, text = mission_td(tmp_path, "T-0116")
    path = tmp_path / "defs" / "T-0116.yaml"
    path.write_text(text.replace("criteria: {", "criteria: {nos3_clock_tol_s: 0.5, "), encoding="utf-8")
    td = testdef.load(path)
    env.box.td = td
    env.nos3_clock = lambda: 1.0
    with pytest.raises(run.RunError, match="The NOS3 clock is 1.0 s ahead of the wall clock"):
        run.run_test(env, td, text)
    assert bias_calls(env) == [] and send_calls(env) == []


def test_clock_measurements_never_delay_a_scheduled_command(tmp_path):
    # if measuring (docker logs) delays a scheduled command, the command times differ from the reference test: no measurement just before a command
    plain, watched = make_env(tmp_path / "a"), make_env(tmp_path / "b")
    for e in (plain, watched):
        _baseline(e)
    clock_calls(watched, lambda k: 0.2, takes=2.0)
    go(plain, "T-0117")
    go(watched, "T-0117")
    assert watched.box.send_times == plain.box.send_times and len(plain.box.send_times) == 3
    for s in watched.box.send_times:
        assert not [t for t in watched.box.clock_at if s - run.CLOCK_GUARD_S < t < s], "Not measured just before a command"
        assert [t for t in watched.box.clock_at if s <= t <= s + 1.0], "Measured right after a command is sent"
    assert watched.box.link_times[0] - plain.box.link_times[0] == 2.0, "Later only by the one extra measurement just before gathering the records"


def _gps_line(sync, wall, nos):
    """One line of the GPS simulator record (docker logs -t): at wall clock wall, the 42 UTC was nos."""
    from datetime import datetime, timezone
    stamp = datetime.fromtimestamp(int(wall), tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%S") + f"{wall % 1:.9f}"[1:]
    weeks, rest = divmod(nos - sync.GPS_EPOCH_UNIX + sync.GPS_MINUS_UTC, sync.GPS_WEEK_S)
    roll, week = divmod(int(weeks), sync.GPS_WEEK_ROLLOVER)
    return (f"{stamp}Z GPS Data Point:  AbsTime: 1.0 Leap Seconds: 37 GPS Time: {roll}/{week}/{int(rest)}/{rest % 1:.9f} "
            "ECEF: 5223346.7,4426661.3,-1058506.2")


def test_nos3_clock_moved_measures_the_gps_log_against_the_launch_offset(tmp_path):
    sync = run._load("t_nos3_sync", REPO / "tools" / "space" / "nos3_sync.py")
    runtime = tmp_path / "runtime"
    (runtime / "nos3").mkdir(parents=True)
    (runtime / "scenario.json").write_text(json.dumps(SC), encoding="utf-8")
    (runtime / "nos3" / "time.json").write_text(json.dumps({"start": 1.0, "offset": 0.1}), encoding="utf-8")
    wall0, calls = 1_796_000_000.25, []

    def logs(offset):
        text = "".join(_gps_line(sync, wall0 + i, wall0 + i + offset) + "\n" for i in range(5))
        return lambda argv: calls.append(argv) or (0, "other line\n" + text)
    assert run.nos3_clock_moved(logs(0.1), runtime, sync) == pytest.approx(0.0, abs=1e-3)
    assert run.nos3_clock_moved(logs(-39.9), runtime, sync) == pytest.approx(-40.0, abs=1e-3), "Negative means NOS3 is behind"
    assert calls[0] == ["docker", "logs", "-t", "--since", "6s", "sc01_gps"], "This is the record nos3.sh sync reads"
    assert run.nos3_clock_moved(lambda argv: (0, "no record\n"), runtime, sync) is None, "Cannot be measured if 42 is not running"
    assert run.nos3_clock_moved(lambda argv: (1, ""), runtime, sync) is None
    (runtime / "nos3" / "time.json").unlink()
    assert run.nos3_clock_moved(logs(0.1), runtime, sync) is None, "Without a value measured at start, there is nothing to compare with"

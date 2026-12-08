"""'To the next pass': while there is no pass, moves the orbit time to just before the next pass (an action in the experiment management area). Runs without docker or OMNeT++."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pass_skip", REPO / "tools" / "space" / "pass_skip.py")
pass_skip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pass_skip)
ot_sim = pass_skip.ot_sim

NOW = 1795454010.0
ORBIT = {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}
SITE = {"name": "Ground station", "latitude_deg": 34.43, "longitude_deg": 127.53}


def sc_at(tt_now: float) -> dict:
    """A scenario whose scenario time now (NOW) is tt_now. The first pass is about 90–670 s."""
    return {"epoch": NOW - tt_now, "epoch_utc": "x", "site": SITE, "orbit": ORBIT, "horizon_mask_deg": 5,
            "clock0_unix": NOW - tt_now}


def elevation(sc: dict, wall: float) -> float:
    return ot_sim.orbit_azel(sc, wall - sc["epoch"])[1]


def test_skip_puts_next_rise_lead_seconds_ahead():
    sc = sc_at(1000.0)                       # after the first pass (no pass)
    plan = pass_skip.plan_skip(sc, NOW, lead=90.0)
    assert plan["ok"] and plan["skipped_s"] > 600
    moved = dict(sc, epoch=plan["epoch"])
    assert elevation(moved, NOW) < 5                          # still below the horizon mask angle
    assert abs(elevation(moved, NOW + 90.0) - 5) < 0.3        # crosses the mask angle 90 s later
    assert plan["epoch"] == pytest.approx(sc["epoch"] - plan["skipped_s"])


def test_skip_goes_past_low_passes():
    """Passes with a low maximum elevation are skipped. NOS3 telemetry turns on only above 8°, so moving to such a pass is of no use
    (2026-11-25 screen: next pass maximum 6.4°)."""
    mask = 5
    for tt in range(700, 400000, 300):                 # finds a time when the next pass is low
        sc = sc_at(float(tt))
        rise = pass_skip.next_rise(sc, float(tt), mask) if elevation(sc, NOW) < mask else None
        if rise and pass_skip.pass_peak(sc, rise, mask)[0] < pass_skip.MIN_PEAK_EL:
            break
    else:
        pytest.fail("found no time when the next contact is low")
    plan = pass_skip.plan_skip(sc, NOW)
    moved = dict(sc, epoch=plan["epoch"])
    rise_moved = NOW + plan["aos_in_s"] - moved["epoch"]
    assert plan["ok"] and pass_skip.pass_peak(moved, rise_moved, mask)[0] >= pass_skip.MIN_PEAK_EL


def test_refuses_when_the_running_simulation_cannot_follow():
    """Without clock0_unix, the running INET is an older model (it cannot take an epoch during a run). Moving would move only the containers and NOS3
    and leave the simulation out of step, so nothing is moved."""
    sc = sc_at(1000.0)
    del sc["clock0_unix"]
    plan = pass_skip.plan_skip(sc, NOW)
    assert not plan["ok"] and "rebuild" in plan["reason"]


def test_refuses_during_a_pass():
    plan = pass_skip.plan_skip(sc_at(300.0), NOW)
    assert not plan["ok"] and "in contact" in plan["reason"]


def test_refuses_when_the_next_pass_is_close():
    plan = pass_skip.plan_skip(sc_at(30.0), NOW, lead=90.0)   # rises about 60 s later
    assert not plan["ok"] and "soon" in plan["reason"]


def test_apply_changes_only_the_orbit_clock_and_records_the_jump(tmp_path):
    path = tmp_path / "scenario.json"
    sc = sc_at(1000.0)
    path.write_text(json.dumps(sc, ensure_ascii=False))
    first = pass_skip.apply_skip(path, now=NOW)
    second_now = NOW + 2000.0
    saved = json.loads(path.read_text())
    assert first["ok"] and saved["epoch"] == pytest.approx(first["epoch"])
    assert saved["epoch_utc"] != "x" and saved["clock0_unix"] == sc["clock0_unix"]   # the simulation time reference is unchanged
    assert saved["site"] == SITE and saved["orbit"] == ORBIT
    assert saved["jumps"] == [{"at_unix": NOW, "skipped_s": pytest.approx(first["skipped_s"]),
                               "epoch_before": sc["epoch"], "epoch_after": pytest.approx(first["epoch"])}]
    pass_skip.apply_skip(path, now=second_now)
    assert len(json.loads(path.read_text())["jumps"]) == 2


def test_apply_leaves_the_file_alone_when_refused(tmp_path):
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(sc_at(300.0)))
    before = path.read_text()
    assert not pass_skip.apply_skip(path, now=NOW)["ok"]
    assert path.read_text() == before


def test_cli_exit_codes(tmp_path):
    import time
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(dict(sc_at(300.0), epoch=time.time() - 300.0)))   # the command line uses the wall clock now: in a pass now
    run = lambda p: subprocess.run([sys.executable, str(REPO / "tools/space/pass_skip.py"), str(p)],
                                   capture_output=True, text=True)
    refused = run(path)
    assert refused.returncode == 1 and "in contact" in refused.stdout
    assert run(tmp_path / "missing.json").returncode == 2

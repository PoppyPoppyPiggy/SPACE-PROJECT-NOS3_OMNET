"""Space section tests (inside INET, no Docker): orbit, steerable antenna, Earth occlusion, S-band link.

Runs the test network in model/test/space (FEP role — ground station ~ S-band ~ satellite payload — satellite bus role) with Cmdenv.
- Track: with ideal tracking, beacons are received only while elevation is 5° or more (about 83–663 s), and without gaps
- Bias: with a 15° azimuth error, they are received only briefly near maximum elevation (when the real pointing error shrinks into the beam)
- Stow: fixed at zenith, none are received
- Burst: bursts at 1 ms intervals are not lost either
- the Python orbit formula (ot_sim.py) and the C++ orbit formula (OrbitMath.h) give the same elevation
- Frag·FragRecede: IP fragments (1,500 B + 338 B back to back) pass both while the satellite approaches and recedes, and the firewall judges by the first fragment
- WallStart: the wall-clock orbit runs from runStartTime at run start and rewrites the epoch in scenario.json for the containers
"""
import importlib.util
import json
import re
import time
from pathlib import Path

import pytest

from toolchain import NO_DTWIN_BUILD, REPO, have_dtwin_build, run_cmdenv, scalar_reader

TEST = REPO / "model" / "test" / "space"

pytestmark = pytest.mark.skipif(not have_dtwin_build(), reason=NO_DTWIN_BUILD)


def run_config(out: Path, config: str, *extra: str) -> dict:
    """Runs one configuration and returns a scalar lookup function, the FEP receive times and standard output. extra is quoted and appended to the command line."""
    p = run_cmdenv(TEST, "-c", config, f"--result-dir={out}", *(f"'{a}'" for a in extra), timeout=600)
    scalar = scalar_reader((out / f"{config}-#0.sca").read_text(), "SpaceLinkTest")
    vec_file = out / f"{config}-#0.vec"
    vec = vec_file.read_text() if vec_file.exists() else ""   # no vector file is created when no packet was received
    # times of the fep.app[1] (UdpSink) receive vector
    times = []
    vector = re.search(r"^vector (\d+) SpaceLinkTest\.fep\.app\[1\] packetReceived:vector\(packetBytes\)", vec, re.M)
    if vector:
        prefix = vector.group(1) + "\t"
        times = [float(line.split()[2]) for line in vec.splitlines() if line.startswith(prefix)]
    return {"scalar": scalar, "times": times, "stdout": p.stdout}


@pytest.fixture(scope="module")
def results(tmp_path_factory):
    out = tmp_path_factory.mktemp("space")
    return {c: run_config(out, c) for c in ("Track", "Bias", "Stow", "Burst", "Large", "Frag", "FragRecede")}


def test_tracking_receives_only_while_visible(results):
    r = results["Track"]
    t = r["times"]
    assert len(t) > 560, len(t)                      # every second for about 580 s
    assert 75 <= t[0] <= 95 and 650 <= t[-1] <= 670, (t[0], t[-1])
    # near the horizon (downlink SNR about 8.6 dB) bit errors sometimes drop a beacon. While high up there are no gaps
    gaps = [(a, b) for a, b in zip(t, t[1:]) if b - a > 1.5]
    assert len(gaps) <= 5, gaps
    assert all(a < t[0] + 60 or a > t[-1] - 60 for a, _ in gaps), gaps
    assert r["scalar"]("obc.app[1]", "packetReceived:count") > 280   # uplink TC
    assert r["scalar"]("gs.mount", "pointingError:max") < 1.0
    assert r["scalar"]("sat.orbit", "satElevation:max") == pytest.approx(64.26, abs=0.1)


def test_pointing_bias_only_near_peak(results):
    t = results["Bias"]["times"]
    assert 0 < len(t) < 80, len(t)
    assert all(330 <= x <= 410 for x in t), (t[0], t[-1])   # near maximum elevation (370 s)


def test_stowed_antenna_receives_nothing(results):
    assert results["Stow"]["scalar"]("fep.app[1]", "packetReceived:count") == 0


def test_back_to_back_frames_not_lost(results):
    r = results["Burst"]["scalar"]
    assert r("fep.app[0]", "packetSent:count") == r("obc.app[1]", "packetReceived:count") == 1000


def load_ot_sim():
    spec = importlib.util.spec_from_file_location("ot_sim", REPO / "live_ot" / "services" / "ot_sim.py")
    ot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ot)
    return ot


def test_python_and_cpp_orbit_agree(results):
    """ot_sim.orbit_azel (Python) and DtOrbitMobility (C++) give the same maximum elevation and time."""
    ot = load_ot_sim()
    sc = {"epoch": 0, "site": {"latitude_deg": 34.43, "longitude_deg": 127.53},
          "orbit": {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}}
    els = [(ot.orbit_azel(sc, t)[1], t) for t in range(0, 720)]
    peak, at = max(els)
    assert peak == pytest.approx(results["Track"]["scalar"]("sat.orbit", "satElevation:max"), abs=0.05)
    assert 360 <= at <= 380


def test_large_frames_cross_space_link(results):
    """NOS3 cFS telemetry sizes (frames of about 1,500 B) pass too. With the INET default maximum transmission time (10 ms) the simulation stops."""
    r = results["Large"]["scalar"]
    assert r("obc.app[1]", "packetReceived:count") >= 25      # 200–260 s, 1,400 B TC every 2 s
    assert r("fep.app[1]", "packetReceived:count") >= 55      # 1,400 B beacon every second


def test_wall_clock_starts_when_run_starts(tmp_path):
    """Starting Qtenv and pressing ▶▶ much later does not let the pass go by (actually happened 2026-11-11).
    Even when started with a scenario.json whose epoch is 10 hours old, the orbit runs from runStartTime (200 s) at run start
    and only epoch·epoch_utc in scenario.json change to match (so the container FDS uses the same clock)."""
    orbit = {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}
    site = {"name": "test", "latitude_deg": 34.43, "longitude_deg": 127.53}
    sc = tmp_path / "scenario.json"
    stale = time.time() - 36000
    sc.write_text(json.dumps({"epoch": stale, "epoch_utc": "stale", "site": site, "orbit": orbit,
                              "horizon_mask_deg": 5}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    t0 = time.time()
    r = run_config(tmp_path, "WallStart", f'--**.orbit.scenarioFile="{sc}"')
    t1 = time.time()
    d = json.loads(sc.read_text(encoding="utf-8"))
    assert t0 - 200 <= d["epoch"] <= t1 - 200, (t0 - 200, d["epoch"], t1 - 200)
    assert d["epoch_utc"] == time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(d["epoch"]))
    assert d["site"] == site and d["orbit"] == orbit and d["horizon_mask_deg"] == 5
    assert not (tmp_path / "scenario.json.tmp").exists()
    assert "run started at orbit time 200 s" in r["stdout"]
    # during 3 s of simulation the satellite is at its position around 200 s (with the 10-hour-old epoch it would be below the horizon)
    ot = load_ot_sim()
    el = r["scalar"]("sat.orbit", "satElevation:max")
    expect = ot.orbit_azel({"epoch": 0, "site": site, "orbit": orbit}, 200 + (t1 - t0))[1]
    assert el == pytest.approx(expect, abs=2.0), (el, expect)
    assert el > 5


@pytest.mark.parametrize("config", ["Frag", "FragRecede"])
def test_fragmented_datagrams_cross_space_link(results, config):
    """NOS3 cFS telemetry shapes (1,790 B → 1,500 B + 338 B fragments back to back) pass too.
    Without the DtSpaceLinkMac spacing, while the satellite approached (Frag) the first fragment had bit errors and the second could not be received, so none arrived.
    This also prevents the ground station firewall stopping when it tried to read the UDP header in the second fragment (FragRecede)."""
    r = results[config]["scalar"]
    sent = r("obc.app[0]", "packetSent:count")
    assert sent > 50
    assert r("fep.app[1]", "packetReceived:count") >= sent - 1          # the last one may still be in flight at the end
    assert r("gs.wlan[0].mac", "packetDropIncorrectlyReceived:count") == 0
    assert r("sat.wlan[0].mac", "interFrameGapsInserted") > 0
    assert r("gs.acl", "fragmentsAccepted") >= sent - 1
    # a port that is not allowed (9999): the first fragment is blocked with no rule and logged; the second is dropped without a log (orphan fragment)
    denied = r("obc.app[2]", "packetSent:count")
    assert denied > 0
    assert r("gs.acl", "dropped") == denied
    assert r("gs.acl", "orphanFragmentsDropped") == denied


def test_orbit_follows_epoch_moved_while_running(tmp_path):
    """When 'to the next pass' (tools/space/pass_skip.py) moves the epoch in scenario.json during a run, the INET orbit follows within 1–2 s.
    The wall clock at simulation time 0 (clock0_unix) is written once at run start and then left alone."""
    import os
    import subprocess
    from toolchain import cmdenv_command
    orbit = {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}
    site = {"name": "test", "latitude_deg": 34.43, "longitude_deg": 127.53}
    sc = tmp_path / "scenario.json"
    sc.write_text(json.dumps({"epoch": time.time() - 36000, "epoch_utc": "stale", "site": site, "orbit": orbit,
                              "horizon_mask_deg": 5}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cmd = cmdenv_command(TEST, "-c", "WallJump", f"--result-dir={tmp_path}", f"'--**.orbit.scenarioFile=\"{sc}\"'")
    p = subprocess.Popen(["bash", "-c", cmd], cwd=TEST, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    started = {}
    deadline = time.time() + 120
    while time.time() < deadline and "clock0_unix" not in started:   # at run start INET writes clock0_unix
        time.sleep(0.2)
        started = json.loads(sc.read_text(encoding="utf-8"))
    assert "clock0_unix" in started, "clock0_unix was not written at run start"
    moved = dict(started, epoch=started["epoch"] - 1000)           # orbit time 1000 s ahead: the satellite goes below the horizon
    tmp = tmp_path / "scenario.json.new"
    tmp.write_text(json.dumps(moved, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, sc)
    out, _ = p.communicate(timeout=120)
    assert p.returncode == 0, out[-2000:]
    assert "orbit time moved by 1000 s" in out
    final = json.loads(sc.read_text(encoding="utf-8"))
    assert final["epoch"] == pytest.approx(moved["epoch"]) and final["clock0_unix"] == pytest.approx(started["clock0_unix"])
    scalar = scalar_reader((tmp_path / "WallJump-#0.sca").read_text(), "SpaceLinkTest")
    assert scalar("sat.orbit", "satElevation:max") > 5        # before the move: up around 200 s
    assert scalar("sat.orbit", "satElevation:min") < 0        # after the move: below the horizon around 1200 s

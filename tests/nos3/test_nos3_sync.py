"""NOS3 link-up phase 3 tests: the time and orbit handed to 42 match our orbit (INET DtOrbitMobility · FDS ot_sim).

- an inertial initial state converted with the same formula as 42 (cwn42: GMST + precession·nutation) stays within 0.1 km of our orbit after one hour of two-body motion
- without precession·nutation it is off by tens of km (so the 42 formula is used as is)
- copies of the device simulator settings: start time, 42 socket retry, radio UDP version
- 42 input: start date and time, orbit RV
- time and position differences are measured from the GPS simulator log
"""
import datetime as dt
import importlib.util
import math
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
from toolchain import KIT42 as KIT, NOS3  # noqa: E402

spec = importlib.util.spec_from_file_location("nos3_sync", REPO / "tools" / "space" / "nos3_sync.py")
ns = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ns)
ot_sim = ns.ot_sim

SC = {"epoch": 1794360000.0, "site": {"latitude_deg": 34.43, "longitude_deg": 127.53},
      "orbit": {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}}

need_kit = pytest.mark.skipif(not (KIT / "Source" / "envkit.c").exists() or not shutil.which("gcc"),
                              reason="no NOS3 42 Kit source or gcc")
need_nos3 = pytest.mark.skipif(not (NOS3 / "cfg" / "build" / "InOut" / "Inp_Sim.txt").exists(), reason="no NOS3 configuration")


@pytest.fixture(scope="module")
def cwn(tmp_path_factory):
    exe = tmp_path_factory.mktemp("cwn") / "cwn42"
    src = [str(KIT / "Source" / f) for f in ("envkit.c", "timekit.c", "mathkit.c", "dcmkit.c", "iokit.c")]
    p = subprocess.run(["gcc", "-O2", f"-I{KIT}/Include", str(REPO / "tools" / "space" / "cwn42.c"), *src, "-lm", "-o", str(exe)],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr[-1500:]
    return exe


@need_kit
def test_gmst_matches_standard_formula(cwn):
    t = 1794360000.0
    g, C = ns.cwn(cwn, t)
    jd = ns.unix_to_jd(t)
    ref = (280.46061837 + 360.98564736629 * (jd - 2451545.0)) % 360 / 360
    assert abs(g - ref) < 1e-6
    for i in range(3):                       # orthogonal matrix
        for j in range(3):
            assert abs(sum(C[i][k] * C[j][k] for k in range(3)) - (i == j)) < 1e-12


@need_kit
@pytest.mark.parametrize("offset", [0.0, 0.37])
def test_inertial_state_keeps_42_on_our_orbit(cwn, offset):
    """The inertial state at the 42 start time, propagated by two-body motion and turned back into Earth-fixed coordinates with the 42 formula, is within 0.1 km of our orbit at the same wall-clock time."""
    start = SC["epoch"] + 600.0                          # 42 start (NOS3 time). In wall-clock terms start − offset
    rn, vn = ns.state_inertial(SC, SC["epoch"], start, offset, cwn)
    for dt_s in (0, 90, 370, 670, 3600):
        nos_t = start + dt_s
        ecef42 = ns.inertial_to_ecef(ns.kepler_propagate(rn, vn, dt_s), nos_t, cwn)
        ours = ot_sim.orbit_ecef(SC, nos_t - offset - SC["epoch"])
        assert math.dist(ecef42, ours) / 1000 < 0.1, (dt_s, math.dist(ecef42, ours))


@need_kit
def test_without_precession_nutation_positions_drift(cwn):
    """With GMST only, without precession·nutation, it is off by tens of km → the 42 formula (cwn42) is needed."""
    t = SC["epoch"]
    g, C = ns.cwn(cwn, t)
    r = ot_sim.orbit_ecef(SC, 0)
    rn_true = [sum(C[k][i] * r[k] for k in range(3)) for i in range(3)]
    th = 2 * math.pi * g
    rn_gmst = [math.cos(th) * r[0] - math.sin(th) * r[1], math.sin(th) * r[0] + math.cos(th) * r[1], r[2]]
    assert math.dist(rn_true, rn_gmst) / 1000 > 20


@need_nos3
def test_sims_xml_sets_start_retries_and_radio():
    src = (NOS3 / "sims" / "build" / "bin" / "nos3-simulator.xml").read_text(encoding="utf-8")
    out = ns.sims_xml(src, 1794360000.0)
    assert f"<absolute-start-time>{1794360000.0 - ns.J2000_UNIX:.3f}</absolute-start-time>" in out
    providers = [b for b in re.findall(r"<data-provider>.*?</data-provider>", out, flags=re.S) if "fortytwo" in b]
    assert len(providers) >= 10
    assert all(f"<max-connection-attempts>{ns.RETRY_ATTEMPTS}<" in b and f"<retry-wait-seconds>{ns.RETRY_WAIT}<" in b
               for b in providers)
    assert "<ip>0.0.0.0</ip>" in out and "/dtwin/lib/libgeneric_radio_sim.so" in out
    assert "<library>/dtwin/lib/libnos_time_driver.so</library>" in out   # copy of the time driver without drift
    assert ns.sims_xml(out, 1794360000.0) == out          # same result when run again


@need_nos3
@need_kit
def test_inout_sets_date_and_rv(cwn, tmp_path):
    info = ns.inout(NOS3 / "cfg" / "build" / "InOut", tmp_path / "InOut", SC, {"start": 1794360037.0, "offset": 0.2}, cwn, False)
    sim = (tmp_path / "InOut" / "Inp_Sim.txt").read_text()
    d = dt.datetime.fromtimestamp(1794360037.0, dt.timezone.utc)
    assert d.strftime("%m %d %Y") in sim and f"{d.hour} {d.minute} {d.second}.000" in sim
    assert "FALSE                           !  Graphics Front End?" in sim
    orb = (tmp_path / "InOut" / info["orbit_file"]).read_text()
    assert "RV                              !  Use Keplerian" in orb
    r = [float(x) for x in orb.split("!  RV Initial Position")[0].splitlines()[-1].split()]
    assert abs(math.hypot(*r) - (6378.137 + 550)) < 0.01


def test_measure_reads_offset_and_position_error():
    """Measures time and position differences from GPS simulator lines (docker logs -t). If 42 is on our orbit, position difference ≈ 0."""
    lines = []
    for k in range(5):
        wall = SC["epoch"] + 200 + k * 0.01
        nos = wall + 0.25
        p = ot_sim.orbit_ecef(SC, wall - SC["epoch"])       # 42 at the same place as our orbit
        gps = nos - ns.GPS_EPOCH_UNIX + ns.GPS_MINUS_UTC
        week, sec = divmod(gps, 604800)
        ts = dt.datetime.fromtimestamp(wall, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "123Z"
        lines.append(f"{ts} GPS Data Point:  AbsTime: 1.0 Leap Seconds: 37 GPS Time: {int(week)//1024}/{int(week)%1024}/"
                     f"{int(sec)}/{sec - int(sec):.6f} ECEF: {p[0]:.3f},{p[1]:.3f},{p[2]:.3f} ECEF Velocity0,0,0")
    lines.append("2026-11-11T01:14:11.478506123Z GPS Data Point:  AbsTime: -630763269.184 Leap Seconds: 37 GPS Time: "
                 "0/0/0/0.000 ECEF: 0.0,0.0,0.0 ECEF Velocity0,0,0")      # leave out the zero data from when 42 was stopped
    r = ns.measure(ns.parse_gps(lines), SC)
    assert r["ok"] and r["samples"] == 5
    assert abs(r["offset_s"] - 0.25) < 1e-3
    assert r["pos_err_km"] < 0.01


def test_measure_reports_stalled_42():
    assert not ns.measure([], SC)["ok"]


@need_nos3
def test_ipc_ports_in_accept_order():
    ports = ns.ipc_ports((NOS3 / "cfg" / "build" / "InOut" / "Inp_IPC.txt").read_text())
    assert ports[0] == 4278 and 4245 in ports and 9999 in ports
    assert 4280 not in ports and 6008 not in ports           # thrusters (OFF) and file writing (WRITEFILE) have no socket


@need_nos3
def test_ipc_last_sender_has_no_state_refresh_lines():
    """So that 42 does not read back its own sent messages and reset the orbit: the last send socket has no state update lines (qn·PosR·Orb.PosN),
    and truth values and file writing, which send the full state, are off. The block structure (title line, 17 items) stays as is."""
    src = (NOS3 / "cfg" / "build" / "InOut" / "Inp_IPC.txt").read_text()
    out = ns.inp_ipc(src)
    titles = [l.strip("* \n") for l in out.splitlines() if l.startswith("*****")]
    assert len(titles) == 17 and titles[-1] == "Star Tracker IPC"
    assert titles.index("EPS IPC") == titles.index("Thruster IPC") + 1
    blocks = re.split(r"(?m)^\*{5,}[^\n]*\n", out)[1:]
    modes = {t: b.split()[0] for t, b in zip(titles, blocks)}
    assert modes["Truth data to sim to pass to COSMOS"] == "OFF" and modes["Write to file for analysis"] == "OFF"
    assert all(l.rstrip().endswith("*") or not l.startswith("*") for l in out.splitlines())   # the title line is not joined to another line
    last_tx = [b for t, b in zip(titles, blocks) if b.split()[0] == "TX"][-1]
    assert not re.search(r'"SC\[0\]\.(qn|wn|PosR|VelR|svb|bvb|Hvb)"|"Orb', last_tx)
    assert 9999 not in ns.ipc_ports(out) and ns.ipc_ports(out)[-1] == 4282


@need_nos3
def test_inp_sim_adds_our_ground_station_once():
    """Adds our ground station to the 42 map. Running it again adds it only once."""
    src = (NOS3 / "cfg" / "build" / "InOut" / "Inp_Sim.txt").read_text()
    n0 = int(re.search(r"^(\d+)\s+! Number of Ground Stations", src, re.M).group(1))
    site = {"latitude_deg": 34.43, "longitude_deg": 127.53}
    out = ns.inp_sim(src, 1794360000.0, True, site)
    assert int(re.search(r"^(\d+)\s+! Number of Ground Stations", out, re.M).group(1)) == n0 + 1
    assert 'TRUE  EARTH  127.5300  34.4300  "Ground station"' in out
    assert ns.inp_sim(out, 1794360000.0, True, site).count('"Ground station"') == 1
    assert "TRUE                            !  Graphics Front End?" in out


def test_learn_updates_delta_only_when_steady():
    """offset is always written; delta (run → first tick delay) is changed only from a steadily measured value. The one-line summary is also made by measure."""
    base = {"ok": True, "samples": 5, "offset_s": 0.05, "pos_err_km": 0.2, "pos_err_max_km": 0.3}
    steady = dict(base, offset_spread_s=0.01, steady=True, text="summary")
    t = {"start": 1, "offset": 0.0, "delta": 0.4}
    assert ns.learn(t, steady) == "summary" and t == {"start": 1, "offset": 0.05, "delta": 0.35}
    shaky = dict(base, offset_spread_s=0.5, steady=False, text="summary")
    t = {"start": 1, "offset": 0.0, "delta": 0.4}
    assert "left as it is" in ns.learn(t, shaky) and t["delta"] == 0.4 and t["offset"] == 0.05
    t = {"delta": 0.4}
    assert "Could not measure" in ns.learn(t, {"ok": False, "why": "x"}) and t == {"delta": 0.4}


def test_measure_marks_steady_and_text():
    samples = [(100.0 + k, 100.0 + k + 0.1 + 0.001 * k, ot_sim.orbit_ecef(SC, 100.0 + k - SC["epoch"])) for k in range(3)]
    m = ns.measure(samples, SC)
    assert m["steady"] and m["text"].startswith("NOS3 time − wall clock +0.10")


def test_cosmos_ruby_passes_dash_args_to_ruby_not_as_options():
    """When Ruby read an argument such as received bytes -1 as an option, it failed with 'invalid option -1', and with set -e the follow watcher died (2026-11-16)."""
    nos3 = REPO / "live_ot" / "nos3" / "nos3.sh"
    script = ("set -euo pipefail; GSW_DIR=/x; docker() { printf '%s\\n' \"$@\"; }\n"
              f"eval \"$(sed -n '/^cosmos_ruby()/,/^}}/p' {nos3})\"\n"
              "cosmos_ruby 'puts ARGV[0]' -1")
    argv = subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=True).stdout.splitlines()
    assert argv[-2:] == ["--", "-1"]

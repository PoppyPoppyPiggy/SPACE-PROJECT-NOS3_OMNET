"""Space segment state for the web console. Computes the current satellite position and the passes before and after from the scenario file (runtime/scenario.json).

The orbit formula is orbit_azel from live_ot/services/ot_sim.py, used by the flight dynamics container (FDS), taken as is.
It is the same formula as INET DtOrbitMobility (model/src/OrbitMath.h), so the console, the containers and INET see the same passes.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Callable

AzEl = Callable[[dict, float], tuple[float, float, float]]   # (scenario, scenario time s) → (azimuth °, elevation °, range m)

BEFORE_S = 30 * 60          # from 30 minutes ago
AFTER_S = 3 * 3600          # draw up to 3 hours ahead (about 2 orbits at 550 km)
FAR_S = 36 * 3600           # if there is no pass within 3 hours, search for the next pass up to this (not drawn on the strip, only its time is reported)
FAR_STEP_S = 60
NEAR_S = 9000               # end of the strip's near window (2 h 30 min). If the next pass ends after this, a separate far track is added to the strip
FAR_PAD_S = 900             # time added before and after the pass on the far track (15 minutes)
FAR_TRACK_STEP_S = 15       # far track sample interval
STEP_S = 10                 # sample interval for drawing (one pass of about 10 minutes → 60 samples)
EDGE_TOL_S = 0.5            # width at which the AOS/LOS bisection stops
EPOCH_MATCH_S = 0.01        # NOS3 (42) epoch within this of the scenario epoch counts as aligned


def _edge(azel: AzEl, sc: dict, lo: float, hi: float, mask: float) -> float:
    """Time between lo and hi at which the elevation crosses mask (bisection, within EDGE_TOL_S)."""
    above_lo = azel(sc, lo)[1] >= mask
    while hi - lo > EDGE_TOL_S:
        mid = (lo + hi) / 2
        if (azel(sc, mid)[1] >= mask) == above_lo:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def passes(azel: AzEl, sc: dict, t0: float, t1: float, mask: float, step: float = STEP_S) -> list[dict]:
    """List of passes within [t0, t1]. Times are scenario times (s). A pass cut by the window edge ends at the window boundary."""
    out: list[dict] = []
    el0 = azel(sc, t0)[1]
    cur = {"aos": t0, "max_el": el0} if el0 >= mask else None
    prev_t = t = t0
    while t < t1:
        t = min(t + step, t1)
        el = azel(sc, t)[1]
        if cur is None and el >= mask:
            cur = {"aos": _edge(azel, sc, prev_t, t, mask), "max_el": el}
        elif cur is not None and el < mask:
            cur["los"] = _edge(azel, sc, prev_t, t, mask)
            out.append(cur)
            cur = None
        if cur is not None:
            cur["max_el"] = max(cur["max_el"], el)
        prev_t = t
    if cur is not None:
        cur["los"] = t1
        out.append(cur)
    return out


def load_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def follow_running(pidfile: Path) -> bool:
    """Whether the nos3.sh follow started by run.sh is alive. If the PID was reused by another process, it counts as not alive."""
    try:
        pid = pidfile.read_text().strip()
        return b"nos3.sh" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except (OSError, ValueError):
        return False


SubPoint = Callable[[dict, float], tuple[float, float]]   # (scenario, scenario time s) → (latitude °, longitude °)

R_EARTH_KM = 6378.137
MU_KM = 398600.4418          # Earth gravitational constant km³/s²
SKY_STEP_S = 5               # sky map path sample interval
SKY_MARGIN_S = 60            # extra time drawn before and after the pass
GROUND_STEP_S = 30           # ground track sample interval


def orbit_numbers(orbit: dict) -> dict:
    """Period (min) and speed (km/s) of a circular orbit."""
    a = R_EARTH_KM + float(orbit["altitude_km"])
    return {"period_min": round(2 * math.pi * math.sqrt(a ** 3 / MU_KM) / 60, 1),
            "speed_kms": round(math.sqrt(MU_KM / a), 2)}


def footprint_deg(altitude_km: float, mask_deg: float) -> float:
    """Radius (Earth central angle, degrees) of the area in which the ground station sees the satellite above the mask angle.
    The satellite is visible when its sub-satellite point is within this angle of the ground station."""
    eps = math.radians(mask_deg)
    rho = math.asin(R_EARTH_KM / (R_EARTH_KM + altitude_km))
    return math.degrees(math.pi / 2 - eps - math.asin(math.sin(rho) * math.cos(eps)))


def sky_path(azel: AzEl, sc: dict, t0: float, t1: float, step: float = SKY_STEP_S) -> list[list[float]]:
    """List of [relative s, azimuth °, elevation °]. Drawn on the sky map (points below the horizon are included)."""
    out, t = [], t0
    while t <= t1:
        az, el, _ = azel(sc, t)
        out.append([t, round(az, 1), round(el, 1)])
        t += step
    return out


def compass(az: float) -> str:
    """Azimuth → plain direction word (north, northeast, …)."""
    names = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return names[int(((az % 360) + 22.5) // 45) % 8]


RUN_START_RE = re.compile(r"DtOrbitMobility: run started at orbit time ([-+0-9.eE]+) s")
RUN_START_SCAN = 64 * 1024   # this line appears on ▶▶ near the start of sim.log (the log can exceed 10 MB)


def run_start(run_dir: Path | None) -> float | None:
    """Orbit time (s) when the run was started (Qtenv ▶▶). INET writes it to sim.log (DtOrbitMobility::startClock).
    Orbit time = simulation time + this value. None before start or without a record."""
    try:
        with (run_dir / "sim.log").open("rb") as f:
            text = f.read(RUN_START_SCAN).decode("utf-8", errors="replace")
    except (OSError, TypeError):
        return None
    m = RUN_START_RE.search(text)
    return float(m.group(1)) if m else None


def _ground_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Ground distance (km, spherical) between two points (latitude °, longitude °)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R_EARTH_KM * math.asin(min(1.0, math.sqrt(h)))


def scenario_time_at(sc: dict, run_start: float, sim_t: float) -> float:
    """Orbit time at simulation time sim_t.
    The wall clock at simulation time 0 is clock0_unix (written by INET on ▶▶), or epoch + run_start if absent (older runs).
    If the epoch was moved during the run with 'to the next pass' (jumps), the epoch in use at that wall clock is chosen."""
    epoch = float(sc["epoch"])
    wall = float(sc.get("clock0_unix") or epoch + run_start) + sim_t
    for j in reversed(sc.get("jumps") or []):   # moves made after this time are undone
        if wall < j["at_unix"]:
            epoch = float(j["epoch_before"])
    return wall - epoch


def gps_vs_twin(trail: list, sc: dict, subpoint: SubPoint, run_start: float) -> dict | None:
    """Position reported by the NOS3 satellite GPS (trail: [[simulation s, latitude, longitude], …]) and its distance (km) to the network model orbit's sub-satellite point at the same moment.
    Shows how well the two separately computed orbits (NOS3 42 and the INET/FDS orbit formula) agree."""
    if not trail:
        return None
    dist = sorted(_ground_km((lat, lon), subpoint(sc, scenario_time_at(sc, run_start, t))) for t, lat, lon in trail)
    last = trail[-1]
    return {"n": len(dist), "median_km": round(dist[len(dist) // 2], 1), "max_km": round(dist[-1], 1),
            "last_km": round(_ground_km((last[1], last[2]), subpoint(sc, scenario_time_at(sc, run_start, last[0]))), 1)}


def site_label(cfg: dict | None, sc: dict) -> str:
    """Ground station name used on screen. The name in the source (space.yaml) if present, else the name in scenario.json created at run start."""
    site = (cfg or {}).get("site")
    name = site.get("name") if isinstance(site, dict) else None
    if isinstance(name, str) and name.strip():
        return name.strip()
    return str((sc.get("site") or {}).get("name", ""))


def state(azel: AzEl, sc: dict, now: float, nos3: dict | None = None, follow: bool = False,
          subpoint: SubPoint | None = None) -> dict:
    """Space segment state to draw on screen. All times are seconds relative to now (future is +)."""
    epoch = float(sc["epoch"])
    sc_now = now - epoch                        # current scenario time
    mask = float(sc.get("horizon_mask_deg", 0))
    az, el, rng = azel(sc, sc_now)
    track = [[k, round(azel(sc, sc_now + k)[1], 1)] for k in range(-BEFORE_S, AFTER_S + 1, STEP_S)]
    rel_passes = [{"aos": round(p["aos"] - sc_now, 1), "los": round(p["los"] - sc_now, 1),
                   "max_el": round(p["max_el"], 1)}
                  for p in passes(azel, sc, sc_now - BEFORE_S, sc_now + AFTER_S, mask)]
    out = {
        "site": sc["site"].get("name", ""), "mask": mask,
        "az": round(az, 1), "el": round(el, 1), "range_km": round(rng / 1000), "visible": el >= mask,
        "pass": next((p for p in rel_passes if p["aos"] <= 0 < p["los"]), None),
        "next": next((p for p in rel_passes if p["aos"] > 0), None),
        "passes": rel_passes, "track": track, "window": [-BEFORE_S, AFTER_S], "orbit": sc["orbit"],
    }
    out["direction"] = compass(az)
    out["station"] = {"lat": sc["site"]["latitude_deg"], "lon": sc["site"]["longitude_deg"]}
    out["orbit_numbers"] = orbit_numbers(sc["orbit"])
    out["footprint_deg"] = round(footprint_deg(float(sc["orbit"]["altitude_km"]), mask), 2)
    # if there is no pass within 3 hours, search further (36 hours), so the screen can say e.g. "next pass: tomorrow 02:14"
    if out["next"] is None:
        far = passes(azel, sc, sc_now + AFTER_S, sc_now + FAR_S, mask, step=FAR_STEP_S)
        if far:
            p = far[0]
            out["next_far"] = {"aos": round(p["aos"] - sc_now, 1), "los": round(p["los"] - sc_now, 1),
                               "max_el": round(p["max_el"], 1)}
    # if the next pass is outside the strip's near window, give more track around that pass (the strip draws it after a break)
    target = out["next"] or out.get("next_far")
    if target and target["los"] > NEAR_S:
        out["far_track"] = [[k, round(azel(sc, sc_now + k)[1], 1)]
                            for k in range(int(target["aos"]) - FAR_PAD_S, int(target["los"]) + FAR_PAD_S + 1,
                                           FAR_TRACK_STEP_S)]
    # sky map: the current pass, else the next pass, with 1 minute added on each side. Times are seconds relative to now
    focus = out["pass"] or out["next"] or out.get("next_far")
    if focus:
        sky = sky_path(azel, sc, sc_now + focus["aos"] - SKY_MARGIN_S, sc_now + focus["los"] + SKY_MARGIN_S)
        out["sky"] = [[round(t - sc_now, 1), a, e] for t, a, e in sky]
        out["sky_pass"] = focus
        mx = max(sky, key=lambda r: r[2])
        rise, fall = sky[0], sky[-1]
        out["sky_words"] = {"rise": compass(rise[1]), "set": compass(fall[1]), "peak": compass(mx[1])}
    if subpoint:
        lat, lon = subpoint(sc, sc_now)
        out["sub"] = {"lat": round(lat, 2), "lon": round(lon, 2)}
        period_s = out["orbit_numbers"]["period_min"] * 60
        out["ground"] = [[k, *(round(v, 2) for v in subpoint(sc, sc_now + k))]
                         for k in range(-int(period_s / 2), int(period_s) + 1, GROUND_STEP_S)]
    if nos3:
        out["nos3"] = {"offset": nos3.get("offset"), "delta": nos3.get("delta"), "follow": follow,
                       "synced_epoch": abs(float(nos3.get("epoch", 0)) - epoch) < EPOCH_MATCH_S}
    return out

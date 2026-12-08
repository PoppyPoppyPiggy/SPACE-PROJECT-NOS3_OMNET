#!/usr/bin/env python3
"""Aligns the clock and satellite orbit of NOS3 (42, device simulators, cFS) with the live_ot space link (INET, FDS, FEP) (NOS3 link phase 3).

Clock: NOS3 time = start time + ticks × 0.01 s, and ticks count in real time from the moment the time driver starts.
      With the start time set to the UTC instant at which the time driver starts, NOS3 time ≈ wall clock. The remaining difference (offset = NOS3 − wall clock)
      is measured from the GPS simulator log (measure).
Orbit: our orbit (defined in Earth-fixed coordinates, ot_sim.orbit_ecef = OrbitMath.h) is converted to the inertial position and velocity (N, J2000) at the 42 start time
      and written as RV into the 42 orbit file. The Earth-fixed ↔ inertial rotation is computed with the same equations as 42 (cwn42, precession and nutation included).
      42 propagates unperturbed two-body motion, so it stays with our orbit after that.

    nos3_sync.py sims-xml SRC OUT --start UNIX            copy of the NOS3 device simulator settings (start time, 42 connection retries, radio UDP version, time driver without drift)
    nos3_sync.py inout SRC_DIR OUT_DIR --scenario JSON --time JSON --cwn PATH [--graphics]
                                                          copy of the 42 input folder (start time, orbit RV). Writes epoch into time.json
    nos3_sync.py measure --scenario JSON [--text] < 'docker logs -t sc01_gps'
                                                          clock difference and position difference 42 ↔ our orbit (JSON, one line with --text)
    nos3_sync.py learn TIME_JSON MEASURED_JSON            corrects offset and delta in time.json from the measured clock difference (measure JSON)
    nos3_sync.py ipc-ports INP_IPC                        socket ports 42 will accept (for connection checks)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "live_ot" / "services"))
import ot_sim  # noqa: E402  reference implementation of the orbit equations (same as OrbitMath.h)

# Clock and orbit constants follow the 42 values (not aligned with ot_sim)
J2000_UNIX = 946728000.0           # 2000-01-01 12:00:00 UTC. Base of the NOS3 absolute-start-time (scripts/cfg/configure.py)
GPS_EPOCH_UNIX = 315964800.0       # 1980-01-06 00:00:00 UTC
GPS_MINUS_UTC = 18.0               # 42: GPS = UTC + leap seconds (37) − 19
GPS_WEEK_S = 604800
GPS_WEEK_ROLLOVER = 1024           # the GPS week number wraps to 0 every 1024 weeks (the rollovers are counted separately)
MU_EARTH = 3.986004e14             # Earth gravitational constant (m³/s²), same value as 42
UNIX_EPOCH_JD = 2440587.5          # Julian date of 1970-01-01 00:00 UTC
DAY_S = 86400.0
STEADY_S = 0.2                     # clock difference samples are steady if their spread is below this (uneven while 42 catches up with queued ticks)
RETRY_ATTEMPTS, RETRY_WAIT = 180, 1  # 42 socket connection retries (with the original 5 × 5 s, they never connect when 42 starts late)
INP_VALUE_WIDTH = 32               # column width of a value in a 42 input file. '! description' follows it


# ---------- coordinate transforms ----------

def _cross(a: list[float], b: list[float]) -> list[float]:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _norm(a: list[float]) -> float:
    return math.sqrt(sum(x * x for x in a))


def _mat_vec(m: list[list[float]], v: list[float]) -> list[float]:
    """M · v"""
    return [sum(m[i][k] * v[k] for k in range(3)) for i in range(3)]


def _mat_t_vec(m: list[list[float]], v: list[float]) -> list[float]:
    """Mᵀ · v"""
    return [sum(m[k][i] * v[k] for k in range(3)) for i in range(3)]


def unix_to_jd(t: float) -> float:
    return t / DAY_S + UNIX_EPOCH_JD


def cwn(helper: Path, t_unix: float) -> tuple[float, list[list[float]]]:
    """(GMST revolutions, CWN 3×3). Same equations as 42."""
    out = subprocess.run([str(helper), f"{unix_to_jd(t_unix):.10f}"], capture_output=True, text=True, check=True).stdout
    v = [float(x) for x in out.split()]
    return v[0], [v[1:4], v[4:7], v[7:10]]


def earth_rate(helper: Path, t_unix: float) -> float:
    """Earth rotation rate of 42 (rad/s): rate of change of GMST. Measured before and after, avoiding the 0 h boundary of the Julian date."""
    half = 30.0
    g0, _ = cwn(helper, t_unix - half)
    g1, _ = cwn(helper, t_unix + half)
    return 2 * math.pi * (((g1 - g0) % 1.0) / (2 * half))


def state_ecef(sc: dict, tau: float) -> tuple[list[float], list[float]]:
    """Earth-fixed position (m) and velocity (m/s, as seen in the Earth-fixed frame) of our orbit. tau = wall clock − epoch."""
    p = ot_sim.orbit_ecef(sc, tau)
    before, after = ot_sim.orbit_ecef(sc, tau - 0.5), ot_sim.orbit_ecef(sc, tau + 0.5)   # 1 s central difference
    return list(p), [after[i] - before[i] for i in range(3)]


def state_inertial(sc: dict, epoch: float, nos_start: float, offset: float, helper: Path) -> tuple[list[float], list[float]]:
    """Inertial position (km) and velocity (km/s) at the 42 start time (NOS3 time nos_start). The wall clock at that instant is nos_start − offset."""
    tau = nos_start - offset - epoch
    r, v = state_ecef(sc, tau)
    _, C = cwn(helper, nos_start)
    w = earth_rate(helper, nos_start)
    vi = [v[0] - w * r[1], v[1] + w * r[0], v[2]]          # inertial velocity = relative velocity + ω × r (in Earth-fixed coordinates)
    rn = [x / 1000 for x in _mat_t_vec(C, r)]               # N = CWNᵀ · W
    vn = [x / 1000 for x in _mat_t_vec(C, vi)]
    return rn, vn


def inertial_to_ecef(rn_km: list[float], t_unix: float, helper: Path) -> list[float]:
    _, C = cwn(helper, t_unix)
    return [x * 1000 for x in _mat_vec(C, rn_km)]


def kepler_propagate(rn_km: list[float], vn_kms: list[float], dt_s: float, mu: float = MU_EARTH) -> list[float]:
    """Approximate two-body circular orbit propagation (for tests): rotates about the angular momentum axis by the mean motion. Used to see whether the 42 orbit follows ours."""
    r = [x * 1000 for x in rn_km]
    v = [x * 1000 for x in vn_kms]
    h = _cross(r, v)                         # angular momentum: normal of the orbit plane
    hn = _norm(h)
    k = [x / hn for x in h]
    th = math.sqrt(mu / _norm(r) ** 3) * dt_s
    c, s = math.cos(th), math.sin(th)
    kxr = _cross(k, r)
    kdr = sum(k[i] * r[i] for i in range(3))
    # Rodrigues rotation: r about axis k by th
    return [(r[i] * c + kxr[i] * s + k[i] * kdr * (1 - c)) / 1000 for i in range(3)]


# ---------- settings file copies ----------

def _with_42_retries(m: re.Match) -> str:
    """Changes the connection retry count and interval of the data-provider blocks that connect to 42 (fortytwo) to RETRY_*."""
    block = m.group(0)
    if "<hostname>fortytwo</hostname>" not in block:
        return block
    block = re.sub(r"\s*<max-connection-attempts>[^<]*</max-connection-attempts>", "", block)
    block = re.sub(r"\s*<retry-wait-seconds>[^<]*</retry-wait-seconds>", "", block)
    return block.replace("</data-provider>",
                         f"    <max-connection-attempts>{RETRY_ATTEMPTS}</max-connection-attempts>\n"
                         f"                    <retry-wait-seconds>{RETRY_WAIT}</retry-wait-seconds>\n"
                         "                </data-provider>", 1)


def sims_xml(src: str, start_unix: float) -> str:
    s = re.sub(r"<absolute-start-time>[^<]*</absolute-start-time>",
               f"<absolute-start-time>{start_unix - J2000_UNIX:.3f}</absolute-start-time>", src, count=1)
    s = re.sub(r"<data-provider>.*?</data-provider>", _with_42_retries, s, flags=re.S)
    # radio simulator (jn-nos3): receive address 0.0.0.0 (so it also takes TC frames arriving on INET lab0), UDP plugin (build_udp.sh)
    start = s.index("<name>generic-radio-sim</name>")
    end = s.index("</simulator>", start)
    radio = re.sub(r"(<name>radio</name>\s*<ip>)radio-sim(</ip>)", r"\g<1>0.0.0.0\g<2>", s[start:end])
    radio = radio.replace("<library>libgeneric_radio_sim.so</library>", "<library>/dtwin/lib/libgeneric_radio_sim.so</library>")
    assert "/dtwin/lib/libgeneric_radio_sim.so" in radio and "<ip>0.0.0.0</ip>" in radio
    s = s[:start] + radio + s[end:]
    # time driver: copy without drift (build_udp.sh). The original adds up the time past 10 ms on every tick and runs slower than the wall clock
    s = s.replace("<library>libnos_time_driver.so</library>", "<library>/dtwin/lib/libnos_time_driver.so</library>")
    assert "/dtwin/lib/libnos_time_driver.so" in s
    return s


def _set_line(text: str, comment: str, value: str) -> str:
    """Replaces the value column of a 42 input line followed by '! comment' with value (the description stays)."""
    pat = re.compile(r"^.*?(!\s*" + re.escape(comment) + r".*)$", re.M)
    m = pat.search(text)
    assert m, f"Line not found: {comment}"
    return text[:m.start()] + f"{value:<{INP_VALUE_WIDTH}}{m.group(1)}" + text[m.end():]


def inp_sim(text: str, start_unix: float, graphics: bool, site: dict | None = None) -> str:
    t = dt.datetime.fromtimestamp(start_unix, dt.timezone.utc)
    text = _set_line(text, "Date (UTC)", t.strftime("%m %d %Y"))
    text = _set_line(text, "Time (UTC)", f"{t.hour} {t.minute} {t.second + t.microsecond / 1e6:.3f}")
    text = _set_line(text, "Graphics Front End?", "TRUE" if graphics else "FALSE")
    if site:   # put our ground station first on the 42 map (42 Map). The 42 font is ASCII, so the name is in English
        m = re.search(r"^(\d+)(\s+!\s*Number of Ground Stations.*\n)", text, re.M)
        line = f'TRUE  EARTH  {site["longitude_deg"]:.4f}  {site["latitude_deg"]:.4f}  "Ground station"'
        if "GS_DTWIN" in text:   # lines added earlier only get their name changed (no region names)
            text = re.sub(r'^TRUE  EARTH  .*"[^"]*"(\s*! Exists, World, Lng, Lat, Label  GS_DTWIN)$',
                          lambda g: f"{line:<45}" + g.group(1).lstrip(), text, flags=re.M)
        elif m:
            text = (text[:m.start()] + f"{int(m.group(1)) + 1}{m.group(2)}"
                    + f"{line:<45}! Exists, World, Lng, Lat, Label  GS_DTWIN\n" + text[m.end():])
    return text


def orb_file(text: str, rn: list[float], vn: list[float], label: str) -> str:
    text = _set_line(text, "Description", label)
    text = _set_line(text, "Use Keplerian elements (KEP) or (RV) or FILE", "RV")
    text = _set_line(text, "Secular Orbit Drift Due to J2", "FALSE")
    text = _set_line(text, "RV Initial Position (km)", "  ".join(f"{x:.6f}" for x in rn))
    return _set_line(text, "RV Initial Velocity (km/sec)", "  ".join(f"{x:.9f}" for x in vn))


IPC_OFF = ("Truth data to sim to pass to COSMOS", "Write to file for analysis")   # IPC blocks to turn off
IPC_MOVE_AFTER = ("EPS IPC", "Thruster IPC")                                      # move the first block after the second block


def _ipc_block_title(title_line: str) -> str:
    return title_line.strip("*\n ").strip()


def inp_ipc(text: str) -> str:
    """Fixes the 42 IPC settings (avoids 42 rereading its own messages and setting the orbit back, 2026-11-11).

    42 ReadFromSocket reads lines until [ENDMSG] appears, past the bytes received, but does not clear its buffer (stack array).
    Commands of the reaction wheel simulator (SC[0].Whl[i].Tcmd) have no [ENDMSG], so it rereads the rest of the message 42 sent just before.
    If that holds lines such as SC[0].qn, PosR or Orb[0].PosN, 42 does a 'state update' and recomputes the reference orbit from those values (the position one step earlier).
    In the original order the last send of a step was EPS (svb, PosR, qn, Orb[0].PosN), so once cFS started sending wheel commands
    (about 20 s) the orbit drifted little by little (7 km position difference in 5 min, eccentricity 0.0015).
    - The EPS socket is moved after the thrusters, so the last send is the star tracker, which has no state update lines
    - The truth socket that sends the full state (SC, Orb) and analysis file writing are turned off (truth values are not sent to COSMOS here)
    """
    parts = re.split(r"(?m)^(\*{5,}[^\n]*\n)", text)
    # The last block of the original (EPS) ends without a line break. Moved, it would join the next title line and 42 would misread it, so every block ends with a line break
    head = parts[0]
    blocks = [(parts[i], parts[i + 1].rstrip("\n") + "\n") for i in range(1, len(parts), 2)]
    for k, (title_line, body) in enumerate(blocks):
        if _ipc_block_title(title_line) in IPC_OFF:
            blocks[k] = (title_line, re.sub(r"^\S+(\s+!\s*IPC Mode)", r"OFF\1", body, count=1, flags=re.M))
    move, after = IPC_MOVE_AFTER
    titles = [_ipc_block_title(t) for t, _ in blocks]
    if move in titles and after in titles:
        moved = blocks.pop(titles.index(move))
        titles = [_ipc_block_title(t) for t, _ in blocks]
        blocks.insert(titles.index(after) + 1, moved)
    return head + "".join(t + body for t, body in blocks)


def inout(src: Path, out: Path, scenario: dict, time_base: dict, helper: Path, graphics: bool) -> dict:
    start, offset = float(time_base["start"]), float(time_base.get("offset", 0.0))
    rn, vn = state_inertial(scenario, float(scenario["epoch"]), start, offset, helper)
    # Build the whole copy in a side folder (.new), then swap it in
    tmp = out.with_name(out.name + ".new")
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(src, tmp)
    sim = tmp / "Inp_Sim.txt"
    sim.write_text(inp_sim(sim.read_text(), start, graphics, scenario.get("site")))
    ipc = tmp / "Inp_IPC.txt"
    ipc.write_text(inp_ipc(ipc.read_text()))
    orb_name = re.search(r"^TRUE\s+(\S+)\s+!\s*Input file name for Orb 0", sim.read_text(), re.M).group(1)
    orb = tmp / orb_name
    o = scenario["orbit"]
    orb.write_text(orb_file(orb.read_text(), rn, vn,
                            f"live_ot {o['altitude_km']}km {o['inclination_deg']}deg"))
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)
    return {"orbit_file": orb_name, "pos_km": rn, "vel_kms": vn, "start": start, "offset": offset,
            "epoch": float(scenario["epoch"])}


# ---------- measurement ----------

GPS_LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(\.\d+)?Z .*GPS Data Point:.*?GPS Time:\s*(\d+)/(\d+)/(\d+)/([\d.]+)"
                      r".*?ECEF:\s*([-\d.eE+]+),\s*([-\d.eE+]+),\s*([-\d.eE+]+)")


def parse_gps(lines) -> list[tuple[float, float, list[float]]]:
    """docker logs -t line → (wall clock UNIX, 42 UTC UNIX, GPS ECEF m). Invalid zero-filled records are dropped."""
    out = []
    for line in lines:
        m = GPS_LINE.search(line)
        if not m:
            continue
        wall = dt.datetime.strptime(m.group(1), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=dt.timezone.utc).timestamp()
        fraction = m.group(2) or ".0"
        wall += float("0" + fraction[:10])      # decimal point and up to 9 digits (nanoseconds) only
        roll, week, sec, frac = int(m.group(3)), int(m.group(4)), int(m.group(5)), float(m.group(6))
        ecef = [float(m.group(i)) for i in (7, 8, 9)]
        if (week == 0 and sec == 0) or not any(ecef):
            continue
        nos = GPS_EPOCH_UNIX + (roll * GPS_WEEK_ROLLOVER + week) * GPS_WEEK_S + sec + frac - GPS_MINUS_UTC
        out.append((wall, nos, ecef))
    return out


def measure(samples, scenario: dict) -> dict:
    """Clock difference (NOS3 − wall clock) and the difference (km) between the 42 position (GPS ECEF) and our orbit (INET, FDS) position at the same wall clock."""
    if not samples:
        return {"ok": False, "why": "The GPS simulator has no valid 42 data (42 is not running yet)"}
    epoch = float(scenario["epoch"])
    offs = [nos - wall for wall, nos, _ in samples]
    errs = []
    for wall, _, ecef in samples:
        p = ot_sim.orbit_ecef(scenario, wall - epoch)
        errs.append(math.dist(p, ecef) / 1000)
    m = {"ok": True, "samples": len(samples), "offset_s": statistics.median(offs), "offset_spread_s": max(offs) - min(offs),
         "pos_err_km": statistics.median(errs), "pos_err_max_km": max(errs)}
    m["steady"] = m["offset_spread_s"] < STEADY_S
    m["text"] = (f"NOS3 time − wall clock {m['offset_s']:+.3f} s · 42 ↔ our orbit (INET·FDS) position difference {m['pos_err_km']:.2f} km"
                 f" (max {m['pos_err_max_km']:.2f}) · {m['samples']} samples")
    return m


def learn(timing: dict, m: dict) -> str:
    """Corrects time.json from the measured clock difference (measure) (changes timing). Returns one line to show on screen.

    offset is always rewritten. delta (delay from run to first tick, used at the next start) is learned only from steady measurements."""
    if not m.get("ok"):
        return "Could not measure the clock difference (" + m.get("why", "no GPS data") + "). Check again with 'nos3.sh sync'"
    timing["offset"] = round(m["offset_s"], 4)
    if not m["steady"]:
        return m["text"] + f" — still uneven (spread {m['offset_spread_s']:.2f} s): the correction delta is left as it is"
    timing["delta"] = round(min(1.0, max(0.0, timing.get("delta", 0.1) - m["offset_s"])), 3)
    return m["text"]


def ipc_ports(text: str) -> list[int]:
    """Socket ports 42 opens as SERVER (accepts): those with mode TX, RX or TXRX."""
    ports = []
    for body in re.split(r"\*{5,}[^\n]*\n", text)[1:]:
        mode = body.split("!")[0].strip()
        m = re.search(r"^(SERVER|CLIENT)\s+!.*\n\s*\S+\s+(\d+)\s+!", body, re.M)
        if mode in ("TX", "RX", "TXRX") and m and m.group(1) == "SERVER":
            ports.append(int(m.group(2)))
    return ports


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sims-xml")
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--start", type=float, required=True)
    p = sub.add_parser("inout")
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--scenario", type=Path, required=True)
    p.add_argument("--time", type=Path, required=True)
    p.add_argument("--cwn", type=Path, required=True)
    p.add_argument("--graphics", action="store_true")
    p = sub.add_parser("measure")
    p.add_argument("--scenario", type=Path, required=True)
    p.add_argument("--text", action="store_true", help="one human-readable line instead of JSON")
    p = sub.add_parser("learn")
    p.add_argument("time", type=Path)
    p.add_argument("measured")
    p = sub.add_parser("ipc-ports")
    p.add_argument("inp", type=Path)
    args = ap.parse_args()

    if args.cmd == "sims-xml":
        tmp = args.out.with_suffix(".tmp")
        tmp.write_text(sims_xml(args.src.read_text(encoding="utf-8"), args.start), encoding="utf-8")
        tmp.replace(args.out)
    elif args.cmd == "inout":
        timing = json.loads(args.time.read_text(encoding="utf-8"))
        scenario = json.loads(args.scenario.read_text(encoding="utf-8"))
        info = inout(args.src, args.out, scenario, timing, args.cwn, args.graphics)
        timing["epoch"] = info["epoch"]          # epoch 42 was set to (follow does not restart if it equals this value)
        args.time.write_text(json.dumps(timing) + "\n", encoding="utf-8")
        print(json.dumps(info))
    elif args.cmd == "measure":
        m = measure(parse_gps(sys.stdin), json.loads(args.scenario.read_text(encoding="utf-8")))
        if args.text:
            print(m.get("text") or m["why"])
        else:
            print(json.dumps(m))
    elif args.cmd == "learn":
        timing = json.loads(args.time.read_text(encoding="utf-8"))
        try:
            m = json.loads(args.measured)
        except ValueError:
            m = {}
        line = learn(timing, m)
        args.time.write_text(json.dumps(timing) + "\n", encoding="utf-8")
        # stdout if a steady value was learned, stderr if it could not be measured or is still uneven
        print(line, file=sys.stdout if m.get("ok") and m.get("steady") else sys.stderr)
    else:
        print(" ".join(map(str, ipc_ports(args.inp.read_text()))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""SOS ground equipment and space device simulator (runs inside a real container and communicates over real TCP).

Roles (first argument)
  egse      OT&E cluster L1 satellite test equipment (EGSE/SCOE). TCP 5001. Receives CCSDS telecommands (TC) and returns telemetry (TM) of the satellite under test
  ccs       OT&E cluster L2 satellite test control (CCS). Periodically sends TC to the EGSE and receives TM. Uploads test results to the test business server (L3)
  plc       OT&E cluster L1 thermal vacuum chamber PLC. Modbus/TCP 502. Provides chamber pressure, temperature and shroud temperature as registers
  scada     OT&E cluster L2 facility SCADA. Periodically reads the PLC registers (Modbus function 3)
  fep       mission operations L1 ground station front-end processor. TCP 5100. Receives TC for the satellite and returns satellite TM (orbit, power)
  mcs       mission operations L2 mission control. Periodically sends TC to the FEP and queries the approved configuration from the operations business server (L3)
  acu       mission operations L1 antenna control unit. TCP 5200. Receives pointing angle commands and returns the tracking state
  fds       mission operations L2 flight dynamics. Sends pointing angles computed from the satellite orbit to the ACU (every second). Below the horizon, pre-points to the next AOS direction
  sat       mission operations L0 satellite bus (on-board computer). Receives TC on UDP 8010 and answers with TM; sends a beacon (TM) to FEP:8011 every second
  probe     one request for flow verdicts: probe <http|ccsds|modbus|acu|udptc|udpping|tcp> <host> <port> [name]

Manual commands (in a web console shell, python3 /sim/ot_sim.py <command> …)
  tc HOST PORT CMD [CMD …]   Sends a CCSDS TC and shows the TM received. EGSE 5001, FEP 5100. e.g. tc 10.20.10.10 5001 HK_REQ PWR_ON
  regs HOST [START] [COUNT]  Reads the chamber PLC registers and shows them as pressure and temperature (Modbus function 3, 502)
  point HOST AZ EL           Antenna pointing command (ACU 5200). TRACK above 5° elevation, otherwise STOW
  http HOST [PATH]           HTTP GET to a business server on 443
  send HOST PORT TEXT        Sends text over TCP and shows the reply (any port)
  listen PORT                TCP receiver. Shows the number of bytes received and the first part, replies "ok <bytes>"
  pass                       Current satellite elevation, azimuth and range, and the next AOS (from the scenario file)
  udptc HOST PORT [CMD]      Sends a CCSDS TC over UDP and waits 3 s for the TM reply (space link: FEP → satellite 8010)
  udpping HOST PORT [ID]     Sends PING over UDP and waits for PONG (satellite → FEP 8011)
  bias DEG                   Adds an error to the pointing azimuth of flight dynamics (FDS) (0 turns it off). Used in the FDS shell

Space link: if the FEP has SAT (satellite address), the FEP relays received TC to the satellite over UDP (space link) and returns satellite TM to control.
If the satellite is not visible or the antenna is off target, it returns {"link": "LOS"} instead of TM. Orbit and ground station position are read from the scenario file
(SCENARIO, default /run/dtwin/scenario.json). INET DtOrbitMobility (model/src/OrbitMath.h) uses the same equations.

CCSDS format: space packet primary header of 6 bytes (version, type, APID, sequence count, data length) + JSON data field.
Values change over time (chamber pump-down and temperature cycling, orbit progress, battery charge and discharge). They imitate real equipment specifications and are not measured values.
"""
from __future__ import annotations

import json
import math
import os
import socket
import socketserver
import struct
import sys
import threading
import time
import urllib.request

T0 = time.time()
NODE = os.environ.get("NODE", "?")

# Ports
EGSE_PORT = 5001     # CCSDS(TCP)
FEP_PORT = 5100      # CCSDS(TCP)
PLC_PORT = 502       # Modbus/TCP
ACU_PORT = 5200      # line commands (TCP)
HTTP_PORT = 443      # business server HTTP placeholder (no TLS)
SAT_TC_PORT = 8010   # space link uplink: FEP → satellite TC (UDP)
FEP_TM_PORT = 8011   # space link downlink: satellite → FEP TM and beacon (UDP)
SERVER_PORTS = {"egse": EGSE_PORT, "plc": PLC_PORT, "fep": FEP_PORT, "acu": ACU_PORT}

# CCSDS APIDs. The web console (console/dissect.py) names the TM APIDs
APID_CCS_TC = 0x081       # CCS → EGSE
APID_MCS_TC = 0x0C1       # MCS → FEP
APID_MANUAL_TC = 0x0FE    # manual commands (tc, udptc)
APID_PROBE_TC = 0x0FF     # flow probe
APID_EGSE_TM = 0x101      # satellite bus under test
APID_FEP_TM = 0x201       # operational satellite orbit and attitude (returned by the FEP)
APID_SAT_BEACON = 0x301   # satellite beacon
APID_SAT_TM = 0x302       # TM the satellite sent in reply to a TC

CLIENT_TIMEOUT_S = 8      # connection and reply timeout of the device clients
ACU_TRACK_MIN_EL = 5      # ACU goes to TRACK for a commanded elevation above this, otherwise STOW


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} [{NODE}] {msg}", flush=True)


# ---------------------------------------------------------------- CCSDS space packet

def ccsds_pack(apid: int, is_tc: bool, seq: int, data: dict) -> bytes:
    """6-byte primary header + JSON data field. The data length field of the header is (number of data bytes − 1)."""
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    # First word: version 0 (3 bits) · type (TC 1, TM 0) · no secondary header · APID (11 bits)
    word1 = (0 << 13) | ((1 if is_tc else 0) << 12) | (0 << 11) | (apid & 0x7FF)
    # Second word: sequence flags 0b11 (unsegmented) · sequence count (14 bits)
    word2 = (0b11 << 14) | (seq & 0x3FFF)
    return struct.pack("!HHH", word1, word2, len(body) - 1) + body


def _ccsds_meta(word1: int, word2: int) -> dict:
    return {"type": "TC" if (word1 >> 12) & 1 else "TM", "apid": word1 & 0x7FF, "seq": word2 & 0x3FFF}


def recv_exact(sock: socket.socket, n: int) -> bytes | None:
    """Exactly n bytes. None if the connection closes before that."""
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def ccsds_read(sock: socket.socket) -> tuple[dict, dict] | None:
    """One packet from a TCP stream: (header info, data). None if the connection closes."""
    hdr = recv_exact(sock, 6)
    if not hdr:
        return None
    word1, word2, length = struct.unpack("!HHH", hdr)
    body = recv_exact(sock, length + 1)
    if body is None:
        return None
    return _ccsds_meta(word1, word2), json.loads(body.decode())


def ccsds_unpack(data: bytes) -> tuple[dict, dict] | None:
    """One UDP datagram: (header info, data). None if it is short or the data is not JSON."""
    if len(data) < 7:
        return None
    word1, word2, length = struct.unpack("!HHH", data[:6])
    try:
        body = json.loads(data[6:7 + length].decode())
    except ValueError:
        return None
    return _ccsds_meta(word1, word2), body


# ---------------------------------------------------------------- state that changes over time

def uptime() -> float:
    """Seconds since this process started. Time axis of the simulated values (voltage, orbit, chamber)."""
    return time.time() - T0


def satellite_bus() -> dict:
    """Power and thermal state of the satellite under test (satellite bus connected to the OT&E cluster EGSE)."""
    s = uptime()
    return {"bus_v": round(28.0 + 0.3 * math.sin(s / 7), 2),
            "batt_soc": round(80 + 15 * math.sin(s / 120), 1),
            "obc_temp_c": round(22 + 3 * math.sin(s / 45), 1),
            "mode": "TEST" if int(s / 60) % 2 else "SAFE"}


def demo_orbit() -> dict:
    """Simulated orbit and power of the operational satellite when there is no scenario file. Runs the low Earth orbit of about 95 min fast (one revolution in 10 min)."""
    s = uptime()
    phase = (s / 600) * 2 * math.pi
    return {"lat": round(97.5 * math.sin(phase) * 0.9, 2),
            "lon": round(((s * 0.6) % 360) - 180, 2),
            "alt_km": round(525 + 3 * math.sin(phase * 2), 1),
            "batt_v": round(30 + 1.2 * math.sin(phase), 2),
            "eclipse": math.sin(phase) < -0.3}


def chamber() -> dict:
    """Thermal vacuum chamber: pump-down (log decrease) and temperature cycling (15 min period, -40 ↔ +70 °C)."""
    s = uptime()
    cycle = s % 900
    pressure = max(1e-5, 1013 * math.exp(-s / 90))
    temp = 20 + 50 * math.sin(cycle / 900 * 2 * math.pi) - (10 if cycle > 450 else 0)
    return {"pressure_mbar": pressure, "temp_c": temp, "shroud_c": temp - 15, "pump": 1 if pressure > 1e-4 else 2}


# ---------------------------------------------------------------- chamber PLC registers (Modbus function 3)
# 0 pressure, log scale: (log10(mbar) + 6) × 1000 → 1e-6 to 1e4 mbar as 0 to 10000
# 1 chamber temperature, 2 shroud temperature: (°C + 100) × 10
# 3 vacuum pump (1 roughing, 2 high vacuum), 4 PLC time (s, 16 bits), 5 spare

MODBUS_READ_REGS = 3   # function code: read holding registers


def mbar_to_reg(mbar: float) -> int:
    return int((math.log10(mbar) + 6) * 1000)


def reg_to_mbar(v: int) -> float:
    return 10 ** (v / 1000 - 6)


def celsius_to_reg(c: float) -> int:
    return int((c + 100) * 10)


def reg_to_celsius(v: int) -> float:
    return v / 10 - 100


def chamber_registers() -> list[int]:
    c = chamber()
    return [mbar_to_reg(c["pressure_mbar"]), celsius_to_reg(c["temp_c"]), celsius_to_reg(c["shroud_c"]),
            c["pump"], int(uptime()) & 0xFFFF, 0]


PLC_REGS = [("Chamber pressure", lambda v: f"{reg_to_mbar(v):.2e} mbar"),
            ("Chamber temperature", lambda v: f"{reg_to_celsius(v):.1f} °C"),
            ("Shroud temperature", lambda v: f"{reg_to_celsius(v):.1f} °C"),
            ("Vacuum pump", lambda v: {1: "roughing", 2: "high vacuum"}.get(v, str(v))),
            ("PLC time", str),
            ("Spare", str)]


# ---------------------------------------------------------------- space link: orbit (same equations as INET OrbitMath.h)

R_E = 6378137.0         # Earth radius m (spherical Earth)
MU_E = 3.986004418e14   # Earth gravitational constant m³/s²
W_E = 7.2921159e-5      # Earth rotation rate rad/s
SCENARIO = os.environ.get("SCENARIO", "/run/dtwin/scenario.json")
BIAS_FILE = "/tmp/fds_bias"   # FDS pointing azimuth error (written by the bias command)
DEFAULT_MASK_DEG = 5          # when the scenario has no mask angle
AOS_STEP_S = 10               # step for finding the next AOS
AOS_SEARCH_S = 3 * 3600       # range for finding the next AOS


def load_scenario() -> dict | None:
    try:
        with open(SCENARIO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def scenario_time(sc: dict) -> float:
    """Scenario time now (wall clock) s = wall clock − epoch."""
    return time.time() - float(sc["epoch"])


def horizon_mask(sc: dict) -> float:
    return sc.get("horizon_mask_deg", DEFAULT_MASK_DEG)


def orbit_ecef(sc: dict, tt: float) -> tuple[float, float, float]:
    """Satellite position at scenario time tt (Earth-fixed coordinates, m). Circular orbit, no perturbations."""
    o = sc["orbit"]
    a = R_E + o["altitude_km"] * 1000
    inc, raan = math.radians(o["inclination_deg"]), math.radians(o["raan_deg"])
    u = math.radians(o["arg_latitude0_deg"]) + math.sqrt(MU_E / a ** 3) * tt
    x = a * (math.cos(raan) * math.cos(u) - math.sin(raan) * math.sin(u) * math.cos(inc))
    y = a * (math.sin(raan) * math.cos(u) + math.cos(raan) * math.sin(u) * math.cos(inc))
    z = a * math.sin(u) * math.sin(inc)
    th = W_E * tt   # Earth rotation angle
    return x * math.cos(th) + y * math.sin(th), -x * math.sin(th) + y * math.cos(th), z


def orbit_azel(sc: dict, tt: float) -> tuple[float, float, float]:
    """(azimuth deg, elevation deg, range m) from the ground station."""
    xe, ye, z = orbit_ecef(sc, tt)
    lat, lon = math.radians(sc["site"]["latitude_deg"]), math.radians(sc["site"]["longitude_deg"])
    cos_lat, sin_lat, cos_lon, sin_lon = math.cos(lat), math.sin(lat), math.cos(lon), math.sin(lon)
    dx, dy, dz = xe - R_E * cos_lat * cos_lon, ye - R_E * cos_lat * sin_lon, z - R_E * sin_lat
    east = -sin_lon * dx + cos_lon * dy
    north = -sin_lat * cos_lon * dx - sin_lat * sin_lon * dy + cos_lat * dz
    up = cos_lat * cos_lon * dx + cos_lat * sin_lon * dy + sin_lat * dz
    azimuth = math.degrees(math.atan2(east, north)) % 360
    elevation = math.degrees(math.atan2(up, math.hypot(east, north)))
    return azimuth, elevation, math.sqrt(dx * dx + dy * dy + dz * dz)


def elevation_now(sc: dict) -> float:
    """Satellite elevation now (wall clock) in deg, from the ground station."""
    return orbit_azel(sc, scenario_time(sc))[1]


def subpoint(sc: dict, tt: float) -> tuple[float, float]:
    """Sub-satellite point (latitude deg, longitude deg)."""
    x, y, z = orbit_ecef(sc, tt)
    return math.degrees(math.asin(z / math.sqrt(x * x + y * y + z * z))), math.degrees(math.atan2(y, x))


def next_aos(sc: dict, tt: float, mask: float) -> tuple[float, float] | None:
    """First time after tt when elevation exceeds mask, and the azimuth then. None if none within 3 hours."""
    prev = orbit_azel(sc, tt)[1]
    for k in range(1, AOS_SEARCH_S // AOS_STEP_S + 1):
        t_k = tt + AOS_STEP_S * k
        az, el, _ = orbit_azel(sc, t_k)
        if prev < mask <= el:
            return t_k, az
        prev = el
    return None


# ---------------------------------------------------------------- space link: satellite bus and FEP space link

def sat_state(sc: dict | None) -> dict:
    """Satellite TM: sub-satellite point of the scenario orbit if there is one, otherwise the simulated orbit."""
    if sc:
        lat, lon = subpoint(sc, scenario_time(sc))
        return {"lat": round(lat, 2), "lon": round(lon, 2), "alt_km": sc["orbit"]["altitude_km"],
                "batt_v": round(30 + 1.2 * math.sin(uptime() / 300), 2), "mode": "NOMINAL"}
    return demo_orbit()


def sat_main(env: dict) -> None:
    """Satellite bus: TC (UDP 8010) → TM back to the sender. Beacon to FEP:8011 every second."""
    fep = (env["FEP"], FEP_TM_PORT)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("0.0.0.0", SAT_TC_PORT))
    log(f"Satellite bus started: TC receive UDP {SAT_TC_PORT}, beacon → {fep[0]}:{fep[1]}")

    def beacon():
        n = 0
        while True:
            n += 1
            tm = sat_state(load_scenario())
            tm["beacon"] = n
            try:
                s.sendto(ccsds_pack(APID_SAT_BEACON, False, n & 0x3FFF, tm), fep)
            except OSError as e:
                log(f"Beacon send failed: {e}")
            time.sleep(1)
    threading.Thread(target=beacon, daemon=True).start()
    while True:
        data, peer = s.recvfrom(65535)
        m = ccsds_unpack(data)
        if not m:
            log(f"Undecodable datagram {len(data)} B from {peer[0]}:{peer[1]}")
            continue
        meta, tc = m
        tm = sat_state(load_scenario())
        tm.update(ack=tc.get("cmd"), tc_seq=meta["seq"])
        try:
            s.sendto(ccsds_pack(APID_SAT_TM, False, meta["seq"], tm), peer)
            log(f"TC {tc.get('cmd')} from {peer[0]}:{peer[1]} → TM")
        except OSError as e:
            log(f"TC {tc.get('cmd')} from {peer[0]}:{peer[1]} → TM send failed: {e}")


BEACON_WINDOW_S = 10   # period for counting beacons (beacons_10s of LINK_STATUS)
LOS_AFTER_S = 3        # LOS if no beacon for this long


class FepLink:
    """Space link of the ground station front-end processor: sends TC to the satellite over UDP and receives TM and beacons on UDP 8011."""

    def __init__(self, sat_ip: str):
        self.sat = (sat_ip, SAT_TC_PORT)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("0.0.0.0", FEP_TM_PORT))
        self.pending: dict[int, list] = {}   # TC sequence count → [arrival signal (Event), TM received]
        self.lock = threading.Lock()
        self.beacons: list[float] = []       # time of the latest beacon arrival
        self.last_beacon = 0.0
        self.state = "LOS"
        threading.Thread(target=self._rx, daemon=True).start()
        threading.Thread(target=self._monitor, daemon=True).start()
        log(f"Space link: TC → satellite {sat_ip}:{SAT_TC_PORT}, TM · beacon ← UDP {FEP_TM_PORT}")

    def _rx(self):
        while True:
            data, peer = self.sock.recvfrom(65535)
            if data.startswith(b"PING"):
                self.sock.sendto(b"PONG" + data[4:], peer)
                continue
            m = ccsds_unpack(data)
            if not m:
                continue
            tm = m[1]
            now = time.time()
            if "beacon" in tm:
                with self.lock:
                    self.last_beacon = now
                    self.beacons = [x for x in self.beacons if now - x < BEACON_WINDOW_S] + [now]
                if self.state == "LOS":
                    self.state = "AOS"
                    log(f"AOS: satellite signal acquired (beacon {tm['beacon']}, satellite position {tm.get('lat')}, {tm.get('lon')})")
            if "tc_seq" in tm:
                with self.lock:
                    slot = self.pending.get(tm["tc_seq"])
                if slot:
                    slot[1] = tm
                    slot[0].set()

    def _monitor(self):
        """Switches to LOS when beacons stop, and logs the beacon count every 10 s during AOS."""
        n = 0
        while True:
            time.sleep(1)
            n += 1
            if self.state == "AOS" and time.time() - self.last_beacon > LOS_AFTER_S:
                self.state = "LOS"
                log("LOS: satellite signal lost (no beacon for 3 s or more)")
            if self.state == "AOS" and n % BEACON_WINDOW_S == 0:
                log(f"Link AOS · {self.status()['beacons_10s']} beacons in the last 10 s")

    def status(self) -> dict:
        now = time.time()
        with self.lock:
            return {"link": self.state, "beacons_10s": sum(1 for x in self.beacons if now - x < BEACON_WINDOW_S),
                    "last_beacon_age_s": round(now - self.last_beacon, 1) if self.last_beacon else None}

    def relay(self, apid: int, seq: int, tc: dict, timeout: float = 2.5) -> dict | None:
        """Sends a TC to the satellite and waits timeout for the TM with the same sequence count. None if it does not come."""
        slot = [threading.Event(), None]
        with self.lock:
            self.pending[seq] = slot
        try:
            self.sock.sendto(ccsds_pack(apid, True, seq, tc), self.sat)
            slot[0].wait(timeout)
            return slot[1]
        finally:
            with self.lock:
                self.pending.pop(seq, None)


FEP_LINK: FepLink | None = None   # made by main() for the fep role when SAT is set


def antenna_command(az: float, el: float) -> str:
    """Also sends the pointing angles the ACU received to the INET ground station antenna (ANTENNA=ip:port, UDP). Returns err (error to the satellite direction) from the reply."""
    target = os.environ.get("ANTENNA")
    if not target:
        return f"0.0{int(uptime()) % 9}"
    host, port = target.rsplit(":", 1)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.settimeout(0.5)
        try:
            u.sendto(f"POINT {az:.2f} {el:.2f}".encode(), (host, int(port)))
            reply = u.recv(256).decode(errors="replace")
            return reply.split("err=")[1].split()[0] if "err=" in reply else "?"
        except (OSError, IndexError):
            return "?"


# ---------------------------------------------------------------- servers

class Handler(socketserver.BaseRequestHandler):
    """One TCP device server connection. egse and fep use CCSDS, plc uses Modbus/TCP, acu uses line commands. serve() sets the role."""
    role = ""

    def handle(self):
        sock = self.request
        sock.settimeout(30)
        peer = self.client_address[0]
        try:
            if self.role in ("egse", "fep"):
                self._serve_ccsds(sock, peer)
            elif self.role == "plc":
                self._serve_modbus(sock)
            elif self.role == "acu":
                self._serve_acu(sock, peer)
        except (OSError, ValueError, json.JSONDecodeError) as e:
            log(f"Connection closed {peer}: {e}")

    def _serve_ccsds(self, sock: socket.socket, peer: str) -> None:
        while (msg := ccsds_read(sock)) is not None:
            meta, tc = msg
            if self.role == "fep" and FEP_LINK is not None:
                # Ground station: relay to the satellite over the space link. Report LOS if no satellite TM comes
                if tc.get("cmd") == "LINK_STATUS":
                    tm = FEP_LINK.status()
                else:
                    tm = FEP_LINK.relay(meta["apid"], meta["seq"], tc) or {"link": "LOS"}
                tm.update(ack=tc.get("cmd"), tc_seq=meta["seq"])
                sock.sendall(ccsds_pack(APID_FEP_TM, False, meta["seq"], tm))
                result = "LOS" if tm.get("link") == "LOS" else "TM"
                log(f"TC {tc.get('cmd')} from {peer} → satellite → {result}")
                continue
            if self.role == "egse":
                tm, apid = satellite_bus(), APID_EGSE_TM
            else:
                tm, apid = demo_orbit(), APID_FEP_TM
            tm.update(ack=tc.get("cmd"), tc_seq=meta["seq"])
            sock.sendall(ccsds_pack(apid, False, meta["seq"], tm))
            log(f"TC {tc.get('cmd')} from {peer} → TM {tm}")

    def _serve_modbus(self, sock: socket.socket) -> None:
        while (hdr := recv_exact(sock, 7)) is not None:
            tid, _, length, unit = struct.unpack("!HHHB", hdr)   # MBAP header: transaction, protocol, length, unit
            pdu = recv_exact(sock, length - 1)
            fc = pdu[0]
            if fc == MODBUS_READ_REGS:
                start, qty = struct.unpack("!HH", pdu[1:5])
                vals = (chamber_registers() + [0] * 16)[start:start + qty]
                resp = bytes([MODBUS_READ_REGS, 2 * len(vals)]) + struct.pack(f"!{len(vals)}H", *vals)
            else:
                resp = bytes([fc | 0x80, 1])   # exception response 1: function not supported
            sock.sendall(struct.pack("!HHHB", tid, 0, len(resp) + 1, unit) + resp)

    def _serve_acu(self, sock: socket.socket, peer: str) -> None:
        f = sock.makefile("rwb")
        for line in f:
            parts = line.decode().split()
            if len(parts) >= 3 and parts[0] == "POINT":
                az, el = float(parts[1]), float(parts[2])
                state = "TRACK" if el > ACU_TRACK_MIN_EL else "STOW"
                err = antenna_command(az, el)
                f.write(f"ACU {state} az={az:.2f} el={el:.2f} err={err}\n".encode())
                f.flush()
                log(f"POINT {az:.1f}/{el:.1f} from {peer} → {state}")


def serve(role: str, port: int) -> None:
    Handler.role = role
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("0.0.0.0", port), Handler) as srv:
        log(f"{role} server started :{port}")
        srv.serve_forever()


# ---------------------------------------------------------------- clients

def ccsds_session(host: str, port: int, cmds: list[str], apid: int) -> list[dict]:
    """Sends TCs one after another over one TCP connection and collects the TM data. If the connection drops, only what was received so far."""
    out = []
    with socket.create_connection((host, port), timeout=CLIENT_TIMEOUT_S) as s:
        s.settimeout(CLIENT_TIMEOUT_S)
        for i, cmd in enumerate(cmds):
            seq = int(uptime() * 10 + i) & 0x3FFF
            s.sendall(ccsds_pack(apid, True, seq, {"cmd": cmd, "src": NODE}))
            msg = ccsds_read(s)
            if msg is None:
                break
            out.append(msg[1])
    return out


def modbus_read(host: str, port: int = PLC_PORT, start: int = 0, count: int = 6) -> list[int]:
    """One read of holding registers (function 3). Unit 1."""
    with socket.create_connection((host, port), timeout=CLIENT_TIMEOUT_S) as s:
        s.settimeout(CLIENT_TIMEOUT_S)
        tid = int(uptime()) & 0xFFFF
        s.sendall(struct.pack("!HHHB", tid, 0, 6, 1) + struct.pack("!BHH", MODBUS_READ_REGS, start, count))
        hdr = recv_exact(s, 7)
        _, _, length, _ = struct.unpack("!HHHB", hdr)
        pdu = recv_exact(s, length - 1)
        n = pdu[1] // 2
        return list(struct.unpack(f"!{n}H", pdu[2:2 + 2 * n]))


def acu_point(host: str, port: int, az: float, el: float) -> str:
    with socket.create_connection((host, port), timeout=CLIENT_TIMEOUT_S) as s:
        s.settimeout(CLIENT_TIMEOUT_S)
        s.sendall(f"POINT {az:.2f} {el:.2f}\n".encode())
        return s.makefile("rb").readline().decode().strip()


def http_get(host: str, port: int, path: str) -> str:
    with urllib.request.urlopen(f"http://{host}:{port}{path}", timeout=CLIENT_TIMEOUT_S) as r:
        return r.read().decode(errors="replace")


def read_bias() -> float:
    """FDS pointing azimuth error (deg) set with the bias command. 0 if none."""
    try:
        with open(BIAS_FILE) as f:
            return float(f.read().strip())
    except (OSError, ValueError):
        return 0.0


# One round of a device client (n: round number). client_loop calls it every PERIOD

def ccs_step(env: dict, n: int) -> None:
    """Two TCs to the EGSE (PWR_ON every 5th). Report to the test business server every 3rd (O1)."""
    tm = ccsds_session(env["EGSE"], EGSE_PORT, ["HK_REQ", "PWR_ON" if n % 5 == 0 else "TM_DUMP"], APID_CCS_TC)
    log(f"EGSE TM {tm}")
    if n % 3 == 0:
        log("Test business server " + http_get(env["TEST_API"], HTTP_PORT, f"/O1?report={n}")[:60])


def scada_step(env: dict, n: int) -> None:
    """Reads the chamber PLC registers and logs them as pressure and temperature."""
    regs = modbus_read(env["PLC"])
    log(f"Chamber pressure {reg_to_mbar(regs[0]):.2e} mbar, temperature {reg_to_celsius(regs[1]):.1f} °C, "
        f"shroud {reg_to_celsius(regs[2]):.1f} °C, pump {regs[3]}")


def mcs_step(env: dict, n: int) -> None:
    """Two TCs to the FEP. Every 4th, query the approved configuration from the operations business server (O4)."""
    tm = ccsds_session(env["FEP"], FEP_PORT, ["PING", "ADCS_STATUS"], APID_MCS_TC)
    if tm and all(x.get("link") == "LOS" for x in tm):
        log("No satellite link (LOS): the FEP received no satellite TM")
    else:
        log(f"Satellite TM {tm}")
    if n % 4 == 0:
        log("Ops business server " + http_get(env["OPS_API"], HTTP_PORT, f"/O4?config={n}")[:60])


def fds_step(env: dict, n: int) -> None:
    """Sends pointing angles to the ACU: satellite direction if visible (+ injected error), next AOS direction if below the horizon, zenith if there is no pass."""
    sc = load_scenario()
    if not sc:
        # Without a scenario file, point roughly with the simulated orbit
        o = demo_orbit()
        az = (o["lon"] + 180) % 360
        el = max(-5.0, 60 * math.cos(math.radians(o["lat"])) - 20)
        log("ACU " + acu_point(env["ACU"], ACU_PORT, az, el))
        return
    tt = scenario_time(sc)
    az, el, rng = orbit_azel(sc, tt)
    if el >= 0:
        bias = read_bias()
        note = f"Satellite elevation {el:.1f}° azimuth {az:.1f}° range {rng / 1000:.0f} km"
        if bias:
            note += f" · azimuth error injected {bias:+.1f}°"
        az = (az + bias) % 360
    else:
        nxt = next_aos(sc, tt, horizon_mask(sc))
        if nxt:
            az, el = nxt[1], horizon_mask(sc)
            note = f"Satellite below the horizon · next AOS in {nxt[0] - tt:.0f} s, waiting at azimuth {az:.0f}°"
        else:
            az, el, note = 0.0, 90.0, "No next pass · waiting at zenith"
    log(f"{note} → " + acu_point(env["ACU"], ACU_PORT, az, el))


CLIENT_STEPS = {"ccs": ccs_step, "scada": scada_step, "mcs": mcs_step, "fds": fds_step}


def client_loop(role: str, env: dict) -> None:
    """Repeats one round of the role every PERIOD (default 3 s). If communication fails, it tries again in the next round."""
    step = CLIENT_STEPS[role]
    n = 0
    while True:
        n += 1
        try:
            step(env, n)
        except OSError as e:
            log(f"Communication failed: {e}")
        time.sleep(float(env.get("PERIOD", "3")))


def probe(kind: str, host: str, port: int, name: str = "") -> int:
    """One request for flow verdicts. On success prints the result and returns 0."""
    try:
        if kind == "http":
            print(http_get(host, port, f"/{name}")[:120])
        elif kind == "ccsds":
            print(json.dumps(ccsds_session(host, port, [f"PROBE_{name}"], APID_PROBE_TC), ensure_ascii=False)[:200])
        elif kind == "modbus":
            print("registers", modbus_read(host, port))
        elif kind == "acu":
            # So that a flow probe does not turn the operational antenna somewhere else, point at the current satellite direction when it is visible
            # (with fixed values 120°/30°, the TC of the space link verdict (S1) right after went out of the beam and was lost)
            sc = load_scenario()
            az, el = 120.0, 30.0
            if sc:
                sat_az, sat_el, _ = orbit_azel(sc, scenario_time(sc))
                if sat_el >= 0:
                    az, el = sat_az, sat_el
            print(acu_point(host, port, az, el))
        elif kind == "udptc":
            return manual("udptc", [host, str(port), f"PROBE_{name}"])
        elif kind == "udpping":
            return manual("udpping", [host, str(port), name])
        else:
            with socket.create_connection((host, port), timeout=6):
                print("tcp-ok")
        return 0
    except OSError as e:
        print(f"Failed: {e}")
        return 1


# ---------------------------------------------------------------- manual commands (a: arguments after the command)

def manual_tc(a: list[str]) -> int:
    host, port, cmds = a[0], int(a[1]), a[2:] or ["HK_REQ"]
    for c, tm in zip(cmds, ccsds_session(host, port, cmds, APID_MANUAL_TC)):
        print(f"TC {c} → TM {json.dumps(tm, ensure_ascii=False)}")
    return 0


def manual_regs(a: list[str]) -> int:
    host = a[0]
    start = int(a[1]) if len(a) > 1 else 0
    count = int(a[2]) if len(a) > 2 else 6
    for i, v in enumerate(modbus_read(host, PLC_PORT, start, count), start):
        name, fmt = PLC_REGS[i] if i < len(PLC_REGS) else (f"Register {i}", str)
        print(f"[{i}] {name:<19} {v:>6} → {fmt(v)}")
    return 0


def manual_point(a: list[str]) -> int:
    print(acu_point(a[0], ACU_PORT, float(a[1]), float(a[2])))
    return 0


def manual_http(a: list[str]) -> int:
    print(http_get(a[0], HTTP_PORT, a[1] if len(a) > 1 else "/manual"))
    return 0


def manual_send(a: list[str]) -> int:
    host, port, text = a[0], int(a[1]), " ".join(a[2:]) or "hello"
    payload = text.encode() + b"\n"
    with socket.create_connection((host, port), timeout=6) as s:
        s.sendall(payload)
        s.settimeout(3)
        try:
            data = s.recv(65536)
        except socket.timeout:
            data = b""
    print(f"Sent {len(payload)} B · received {len(data)} B: {data[:300].decode(errors='replace')!r}")
    return 0


def manual_listen(a: list[str]) -> int:
    srv = socket.create_server(("0.0.0.0", int(a[0])))
    print(f"TCP {a[0]} listening (Ctrl+C to end)", flush=True)
    while True:
        c, peer = srv.accept()
        with c:
            c.settimeout(5)
            buf = b""
            try:
                while chunk := c.recv(65536):
                    buf += chunk
                    if buf.endswith(b"\n") and len(buf) < 4096:
                        break
            except socket.timeout:
                pass
            print(f"{peer[0]}:{peer[1]} → {len(buf)} B: {buf[:80].decode(errors='replace')!r}", flush=True)
            c.sendall(f"ok {len(buf)}\n".encode())


def manual_pass(a: list[str]) -> int:
    sc = load_scenario()
    if not sc:
        print(f"No scenario file: {SCENARIO}")
        return 1
    tt = scenario_time(sc)
    az, el, rng = orbit_azel(sc, tt)
    lat, lon = subpoint(sc, tt)
    print(f"Scenario time {tt:.0f} s · elevation {el:.1f}° azimuth {az:.1f}° range {rng / 1000:.0f} km · sub-satellite point {lat:.2f}, {lon:.2f}")
    mask = horizon_mask(sc)
    if el < mask:
        nxt = next_aos(sc, tt, mask)
        if nxt:
            print(f"Next AOS: in {nxt[0] - tt:.0f} s, azimuth {nxt[1]:.0f}°")
    return 0


def manual_udptc(a: list[str]) -> int:
    host, port = a[0], int(a[1])
    cmd = a[2] if len(a) > 2 else "PING"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.settimeout(3)
        seq = int(time.time() * 10) & 0x3FFF
        u.sendto(ccsds_pack(APID_MANUAL_TC, True, seq, {"cmd": cmd, "src": NODE}), (host, port))
        m = ccsds_unpack(u.recv(65535))
    reply = json.dumps(m[1], ensure_ascii=False) if m else "(undecodable)"
    print(f"TC {cmd} → TM {reply}")
    return 0


def manual_udpping(a: list[str]) -> int:
    host, port = a[0], int(a[1])
    ident = a[2] if len(a) > 2 else "1"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
        u.settimeout(3)
        u.sendto(f"PING {ident}".encode(), (host, port))
        print(u.recv(256).decode(errors="replace"))
    return 0


def manual_bias(a: list[str]) -> int:
    v = float(a[0]) if a else 0.0
    if v:
        with open(BIAS_FILE, "w") as f:
            f.write(str(v))
        print(f"FDS pointing azimuth error {v:+.1f}° injected (bias 0 to turn it off)")
    else:
        if os.path.exists(BIAS_FILE):
            os.remove(BIAS_FILE)
        print("FDS pointing error off")
    return 0


def manual_nos3(a: list[str]) -> int:
    """nos3 <COSMOS address> <port> '<COSMOS command>': sends an operator command to the COSMOS command relay (live_ot/nos3/gsw_relay.rb).
    It goes from the control room through the OMNeT++ control network to COSMOS, and from there on CryptoLib → space link → satellite."""
    host, port, command = a[0], int(a[1]), " ".join(a[2:])
    if not command:
        raise ValueError("No COSMOS command to send. E.g. 'CFS_RADIO TO_NOOP'")
    with socket.create_connection((host, port), timeout=8) as s:
        s.sendall((command + "\n").encode())
        s.settimeout(15)
        reply = s.makefile(encoding="utf-8").readline().strip()
    try:
        r = json.loads(reply)
    except ValueError:
        print(f"Failed: the relay gave an unknown reply: {reply!r}")
        return 1
    if r.get("ok"):
        print(f"Sent {r.get('at', '')}: {r['sent']} (COSMOS → CryptoLib → space link → satellite)")
        return 0
    print(f"Refused: {r.get('error')}")
    return 1


MANUAL_COMMANDS = {"tc": manual_tc, "regs": manual_regs, "point": manual_point, "http": manual_http,
                   "send": manual_send, "listen": manual_listen, "pass": manual_pass, "udptc": manual_udptc,
                   "udpping": manual_udpping, "bias": manual_bias, "nos3": manual_nos3}


def manual(cmd: str, a: list[str]) -> int:
    """Manual commands. On failure shows the reason and returns 1 (usually timed out when blocked by a firewall)."""
    run = MANUAL_COMMANDS.get(cmd)
    if run is None:
        return 2
    try:
        return run(a)
    except (OSError, IndexError, ValueError) as e:
        print(f"Failed: {e}")
        return 1


def main() -> int:
    global FEP_LINK
    role = sys.argv[1] if len(sys.argv) > 1 else ""
    if role in MANUAL_COMMANDS:
        return manual(role, sys.argv[2:])
    if role == "sat":
        sat_main(dict(os.environ))
    elif role in SERVER_PORTS:
        if role == "fep" and os.environ.get("SAT"):
            FEP_LINK = FepLink(os.environ["SAT"])
        serve(role, SERVER_PORTS[role])
    elif role in CLIENT_STEPS:
        client_loop(role, dict(os.environ))
    elif role == "probe":
        return probe(sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5] if len(sys.argv) > 5 else "")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

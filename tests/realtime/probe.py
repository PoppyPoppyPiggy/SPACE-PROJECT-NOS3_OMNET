"""Runs inside a user and network namespace: unshare --user --map-root-user --net python3 probe.py CONFIG RESULTDIR

Starts RtStarve with Cmdenv, sends NUM_FRAMES frames from the kernel side of the TAP (dtrt0), then
prints as JSON how many INET actually read (TAP tx_packets: frames read() by user space).
"""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # this script runs on its own outside the tests (no pytest conftest)
from toolchain import REPO, cmdenv_command  # noqa: E402

TEST = REPO / "model" / "test" / "realtime"
TAP = "dtrt0"              # *.ep.eth[0].device in omnetpp.ini
NUM_FRAMES = 200
FRAME_INTERVAL = 0.01      # s, gap between sent frames
TAP_WAIT_STEP = 0.05       # s, interval for checking whether the TAP exists
TAP_WAIT_TRIES = 400       # number of checks (up to 20 s)


def tx_read() -> int | None:
    """TAP tx packet count = frames taken by user space (INET) with read(). None if the device is missing."""
    p = subprocess.run(["ip", "-j", "-s", "link", "show", "dev", TAP], capture_output=True, text=True)
    if p.returncode != 0:
        return None
    return json.loads(p.stdout)[0]["stats64"]["tx"]["packets"]


def main() -> int:
    config, out = sys.argv[1], sys.argv[2]
    subprocess.run(["ip", "link", "set", "lo", "up"], check=True)
    cmd = cmdenv_command(TEST, "-c", config, f"--result-dir={out}", "--cmdenv-express-mode=true", exec_opp_run=True)
    Path(out).mkdir(parents=True, exist_ok=True)
    log_path = Path(out) / "sim.log"
    with log_path.open("w") as log_fh:
        sim = subprocess.Popen(["bash", "-c", cmd], cwd=TEST, stdout=log_fh, stderr=subprocess.STDOUT)
    # even in a new network namespace /sys/class/net shows the outside (host) one, so the ip command is used to check
    for _ in range(TAP_WAIT_TRIES):                    # the TAP appears only after NED reading and initialisation finish (a few seconds)
        if tx_read() is not None:
            break
        time.sleep(TAP_WAIT_STEP)
    else:
        sim.kill()
        print(json.dumps({"error": "the TAP was not created", "log": log_path.read_text()[-1500:]}, ensure_ascii=False))
        return 1
    Path(f"/proc/sys/net/ipv6/conf/{TAP}/disable_ipv6").write_text("1")  # blocks the IPv6 ND the kernel sends on its own
    subprocess.run(["ip", "link", "set", TAP, "up"], check=True)
    time.sleep(1.0)                                    # sent after the overload has started and the simulation has fallen behind
    read0 = tx_read()
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW)
    s.bind((TAP, 0))
    # broadcast destination, locally administered source MAC, experimental EtherType 0x88B5. The body is padded to the Ethernet minimum length (46 B)
    frame = bytes.fromhex("ffffffffffff" "02000a000099" "88b5") + b"dtwin-starve-probe".ljust(46, b".")
    for _ in range(NUM_FRAMES):
        s.send(frame)
        time.sleep(FRAME_INTERVAL)
    time.sleep(1.0)
    read = tx_read() - read0
    sim.terminate()                                    # Cmdenv calls finish and endRun on SIGTERM too
    sim.wait(timeout=30)
    log = log_path.read_text()
    print(json.dumps({"config": config, "sent": NUM_FRAMES, "read": read,
                      "dt_line": next((line for line in log.splitlines() if line.startswith("DtRealTimeScheduler")), "")},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

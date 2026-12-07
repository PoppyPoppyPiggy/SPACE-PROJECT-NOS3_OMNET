"""Tests for live_ot helper tools: the scenario file (--keep) and the pcap observation (observed) of the flow verdict."""
import importlib.util
import json
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("flows", REPO / "live_ot" / "tools" / "flows.py")
flows = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flows)


def test_keep_preserves_epoch_but_refreshes_orbit_and_site(tmp_path):
    """--keep keeps only the epoch. Changes to the orbit or ground station in space.yaml also reach scenario.json (otherwise only INET changes)."""
    yml = tmp_path / "space.yaml"
    base = (REPO / "live_ot" / "space.yaml").read_text(encoding="utf-8")
    yml.write_text(base, encoding="utf-8")
    out = tmp_path / "scenario.json"

    def run(*args: str) -> str:   # space_scenario.py runtime → stamped epoch
        cmd = [sys.executable, str(REPO / "tools/space/space_scenario.py"), "runtime", str(yml), str(out), *args]
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()

    e1 = run()
    yml.write_text(base.replace("altitude_km: 550", "altitude_km: 600"), encoding="utf-8")
    e2 = run("--keep")
    d = json.loads(out.read_text(encoding="utf-8"))
    assert e1 == e2 and abs(d["epoch"] - float(e1)) < 1e-3
    assert d["orbit"]["altitude_km"] == 600


def _frame(src, dst, dport, frag=0):
    """One Ethernet + IPv4 + UDP frame (frag: fragment offset field)."""
    ip = bytes([0x45, 0, 0, 28, 0, 1]) + struct.pack("!H", frag) + bytes([64, 17, 0, 0]) + bytes(src) + bytes(dst)
    return b"\0" * 12 + b"\x08\x00" + ip + struct.pack("!HHHH", 5000, dport, 8, 0) + b"\0" * 8


def _record(frame):
    """One pcap record (16 B record header + frame)."""
    return struct.pack("<IIII", 0, 0, len(frame), len(frame)) + frame


def _pcap(path, frames):
    """A pcap file (header + records)."""
    with path.open("wb") as f:
        f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for fr in frames:
            f.write(_record(fr))


def test_observed_counts_only_records_after_mark(tmp_path):
    a, b = [10, 30, 1, 11], [10, 30, 10, 12]
    p = tmp_path / "x.pcap"
    _pcap(p, [_frame(a, b, 8011)] * 3)
    mark = flows.pcap_mark(tmp_path, "x.pcap")
    with p.open("ab") as f:
        for fr in [_frame(a, b, 8011), _frame(a, b, 8011, frag=185), _frame(a, b, 9999), _frame(a, b, 8011)]:
            f.write(_record(fr))
    assert flows.observed(tmp_path, "x.pcap", "10.30.1.11", "10.30.10.12", 8011, 0) == 5
    assert flows.observed(tmp_path, "x.pcap", "10.30.1.11", "10.30.10.12", 8011, mark) == 2   # leave out the second fragment and other ports
    assert flows.observed(tmp_path, "x.pcap", "10.30.1.11", "10.30.10.12", 8011, mark + 5) == 1   # if in the middle of a record, from the next record


def test_flow_cmd_sends_udp_for_udp_flows_from_plain_containers():
    """A UDP flow leaving a plain container (busybox nc) is sent over UDP. Trying TCP would leave a different protocol in the firewall."""
    f = {"id": "X1", "src": "atk-it", "dst": "jn-fep", "proto": "udp", "port": 8010}
    cmd, want = flows.flow_cmd("docker", f, "10.30.10.10")
    assert "nc -u" in cmd and "10.30.10.10 8010" in cmd
    assert want           # counted as arrived only when a reply comes. With an empty string, sending alone would count as arrived


def test_flow_cmd_keeps_tcp_for_tcp_flows_from_plain_containers():
    f = {"id": "X2", "src": "atk-it", "dst": "jn-fep", "proto": "tcp", "port": 5100}
    cmd, want = flows.flow_cmd("docker", f, "10.30.10.10")
    assert cmd.startswith("nc -w") and " -u " not in cmd and want == "tcp-ok"


def test_in_drops_matches_the_protocol():
    """A drop record belongs to a flow only when its proto field (IP protocol number) matches the flow's protocol."""
    ip = {"atk-it": "10.10.40.11", "jn-fep": "10.30.10.10"}
    f = {"src": "atk-it", "dst": "jn-fep", "proto": "udp", "port": 8010}
    tcp_line = {"src": "10.10.40.11", "dst": "10.30.10.10", "proto": "6", "dport": "8010"}
    assert not flows.in_drops([tcp_line], ip, f)
    assert flows.in_drops([dict(tcp_line, proto="17")], ip, f)


def test_udp_reach_counts_any_reply_from_plain_containers():
    """UDP sent from a plain container has arrived when the other side replies with anything (no fixed text is awaited)."""
    f = {"id": "X3", "src": "atk-it", "dst": "jn-crypto", "proto": "udp", "port": 6010}
    cmd, want = flows.flow_cmd("docker", f, "10.30.10.12")
    assert "nc -u" in cmd and want == "udp-reply"
    assert '[ -n "$r" ]' in cmd          # no mark when the reply is empty: a blocked attempt must not look as arrived

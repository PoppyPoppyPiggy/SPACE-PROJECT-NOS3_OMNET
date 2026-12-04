"""live_ot 보조 도구 시험: 시나리오 파일(--keep)과 흐름 판정의 pcap 관측(observed)."""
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
    """--keep은 epoch만 지킨다. space.yaml의 궤도·지상국을 고치면 scenario.json에도 반영된다(안 그러면 INET만 바뀐다)."""
    yml = tmp_path / "space.yaml"
    base = (REPO / "live_ot" / "space.yaml").read_text(encoding="utf-8")
    yml.write_text(base, encoding="utf-8")
    out = tmp_path / "scenario.json"

    def run(*args: str) -> str:   # space_scenario.py runtime → 찍힌 epoch
        cmd = [sys.executable, str(REPO / "tools/space/space_scenario.py"), "runtime", str(yml), str(out), *args]
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout.strip()

    e1 = run()
    yml.write_text(base.replace("altitude_km: 550", "altitude_km: 600"), encoding="utf-8")
    e2 = run("--keep")
    d = json.loads(out.read_text(encoding="utf-8"))
    assert e1 == e2 and abs(d["epoch"] - float(e1)) < 1e-3
    assert d["orbit"]["altitude_km"] == 600


def _frame(src, dst, dport, frag=0):
    """이더넷 + IPv4 + UDP 프레임 하나(frag: 조각 위치 칸)."""
    ip = bytes([0x45, 0, 0, 28, 0, 1]) + struct.pack("!H", frag) + bytes([64, 17, 0, 0]) + bytes(src) + bytes(dst)
    return b"\0" * 12 + b"\x08\x00" + ip + struct.pack("!HHHH", 5000, dport, 8, 0) + b"\0" * 8


def _record(frame):
    """pcap 기록 하나(기록 머리 16 B + 프레임)."""
    return struct.pack("<IIII", 0, 0, len(frame), len(frame)) + frame


def _pcap(path, frames):
    """pcap 파일(머리 + 기록)."""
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
    assert flows.observed(tmp_path, "x.pcap", "10.30.1.11", "10.30.10.12", 8011, mark) == 2   # 둘째 조각·다른 포트는 빼고
    assert flows.observed(tmp_path, "x.pcap", "10.30.1.11", "10.30.10.12", 8011, mark + 5) == 1   # 기록 중간이면 다음 기록부터


def test_flow_cmd_sends_udp_for_udp_flows_from_plain_containers():
    """일반 컨테이너(busybox nc)에서 나가는 UDP 흐름은 UDP로 보낸다. TCP로 시도하면 방화벽에 다른 프로토콜로 남는다."""
    f = {"id": "X1", "src": "atk-it", "dst": "jn-fep", "proto": "udp", "port": 8010}
    cmd, want = flows.flow_cmd("docker", f, "10.30.10.10")
    assert "nc -u" in cmd and "10.30.10.10 8010" in cmd
    assert want           # 답이 와야 닿았다고 본다. 빈 문자열이면 보내기만 해도 닿은 것이 된다


def test_flow_cmd_keeps_tcp_for_tcp_flows_from_plain_containers():
    f = {"id": "X2", "src": "atk-it", "dst": "jn-fep", "proto": "tcp", "port": 5100}
    cmd, want = flows.flow_cmd("docker", f, "10.30.10.10")
    assert cmd.startswith("nc -w") and " -u " not in cmd and want == "tcp-ok"


def test_in_drops_matches_the_protocol():
    """차단 기록의 proto 칸(IP 프로토콜 번호)이 흐름의 프로토콜과 같아야 그 흐름의 기록이다."""
    ip = {"atk-it": "10.10.40.11", "jn-fep": "10.30.10.10"}
    f = {"src": "atk-it", "dst": "jn-fep", "proto": "udp", "port": 8010}
    tcp_line = {"src": "10.10.40.11", "dst": "10.30.10.10", "proto": "6", "dport": "8010"}
    assert not flows.in_drops([tcp_line], ip, f)
    assert flows.in_drops([dict(tcp_line, proto="17")], ip, f)


def test_udp_reach_counts_any_reply_from_plain_containers():
    """평범한 컨테이너에서 보낸 UDP는 상대가 무엇이든 답하면 닿은 것이다(정해진 글자를 기다리지 않는다)."""
    f = {"id": "X3", "src": "atk-it", "dst": "jn-crypto", "proto": "udp", "port": 6010}
    cmd, want = flows.flow_cmd("docker", f, "10.30.10.12")
    assert "nc -u" in cmd and want == "udp-reply"
    assert '[ -n "$r" ]' in cmd          # 답이 비면 표시를 찍지 않는다: 차단된 시도가 닿은 것으로 보이지 않게

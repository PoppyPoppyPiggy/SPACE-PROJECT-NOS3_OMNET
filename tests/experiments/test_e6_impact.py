"""실험 E6 시나리오 영향 시험: 합성 실행 폴더(실제 NOS3 표본 프레임으로 만든 pcap)에서 시나리오 전·중·후 지표를 잰다.

시나리오 단계 하나가 시뮬레이션 시각 200~201초에 있고(정착 60초), 그동안 COSMOS가 텔레메트리를 못 받는데 지상국은
계속 받는다(지상 구간 끊김). 명령은 전 구간에서 위성에 17 ms에 닿고, 중 구간에서는 위성에 닿지 않는다.
"""
import csv
import importlib.util
import json
import socket
import struct
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SAMPLES = json.loads((REPO / "tests" / "pcap" / "data" / "nos3_samples.json").read_text())
EPOCH = 1_800_000_000.0
IP = {"jn-mcs": "10.30.20.10", "jn-gsw": "10.30.20.12", "jn-crypto": "10.30.10.12", "jn-nos3": "10.30.1.11"}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs_e6", REPO / "tools" / "runs.py")
e6 = _load("dt_e6", REPO / "experiments" / "e6_impact.py")


def payload(name, seq=None):
    p = bytearray.fromhex(SAMPLES[name]["udp_payload"])
    if seq is not None:                      # 우주 패킷 순서 번호(14비트)만 바꾼다
        p[2:4] = struct.pack("!H", (p[2] & 0xC0) << 8 | seq)
    return bytes(p)


NL = e6.nos3_link
TM_DATA = len(NL.ASM) + NL.TM_HEADER_LEN + NL.SDLS_SPI_LEN + NL.SDLS_IV_LEN   # 첫 패킷 위치가 0인 TM 프레임의 첫 패킷 자리
ETH = b"\x02\x00\x00\x00\x00\x02" + b"\x02\x00\x00\x00\x00\x01" + b"\x08\x00"


def tm_payload(seq=None, mc=1):
    """표본 TM 프레임(1790 B). seq를 주면 실린 패킷의 순서 번호를 바꾸고, 안 주면 채움만 실린 프레임으로 만든다."""
    p = bytearray.fromhex(SAMPLES["tm_frame"]["udp_payload"])
    p[len(NL.ASM) + 2] = mc                                   # 마스터 채널 프레임 수
    if seq is None:
        status = struct.unpack_from("!H", p, len(NL.ASM) + 4)[0]
        struct.pack_into("!H", p, len(NL.ASM) + 4, (status & ~0x7FF) | (NL.NO_PACKET_START - 1))
    else:
        p[TM_DATA + 2:TM_DATA + 4] = struct.pack("!H", (p[TM_DATA + 2] & 0xC0) << 8 | seq)
    return bytes(p)


IPID = iter(range(1, 60_000))


def udp(src, dst, sport, dport, data, ipid=None):
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 28 + len(data), ipid or next(IPID), 0, 64, 17, 0,
                     socket.inet_aton(IP[src]), socket.inet_aton(IP[dst]))
    return ETH + ip + struct.pack("!HHHH", sport, dport, 8 + len(data), 0) + data


def frags(src, dst, sport, dport, data, ipid, size=1480):
    """UDP 하나를 IP 조각들로 나눈다(조각마다 이더넷 프레임 하나). 지상국 RF가 보는 TM 프레임이 이렇게 온다."""
    body = struct.pack("!HHHH", sport, dport, 8 + len(data), 0) + data
    out = []
    for off in range(0, len(body), size):
        chunk, more = body[off:off + size], off + size < len(body)
        ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(chunk), ipid, (0x2000 if more else 0) | off // 8, 64, 17, 0,
                         socket.inet_aton(IP[src]), socket.inet_aton(IP[dst]))
        out.append(ETH + ip + chunk)
    return out


def write_pcap(path, records):
    with path.open("wb") as fh:
        fh.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for t, frame in sorted(records):
            sec = int(t)
            fh.write(struct.pack("<IIII", sec, round((t - sec) * 1e6), len(frame), len(frame)) + frame)


def utc(sim_t):
    return datetime.fromtimestamp(EPOCH + sim_t, tz=timezone.utc).isoformat()


def write_base(run_dir):
    (run_dir / "scenario.json").write_text(json.dumps({"epoch": EPOCH}))
    (run_dir / "sim.log").write_text("DtOrbitMobility: 실행 시작 — 궤도 시각 0 s부터(epoch …)\n")


def make_run(tmp_path, with_scenario=True):
    ctl, gs, sat = [], [], []
    cmd = lambda t: ctl.append((t, udp("jn-gsw", "jn-crypto", 40000, 6010, payload("cmd_fc2"))))
    tc = lambda where, t: where.append((t, udp("jn-crypto", "jn-nos3", 40001, 8010, payload("tc_frame"))))
    tm = lambda where, t, s=None: where.append((t, udp("jn-nos3", "jn-crypto", 40002, 8011, tm_payload(s))))
    tlm = lambda t, s: ctl.append((t, udp("jn-crypto", "jn-gsw", 40003, 6011, payload("tlm_0871", s))))
    # 전(0~200 s): 명령 하나가 17 ms에 위성에 닿는다. TM 프레임 6개가 패킷(순서 1·2·4·5·6·7)을 하나씩 싣고 지상국에 닿고
    # COSMOS는 그중 다섯을 1초 간격으로 받는다(3은 위성이 안 보냈고 7은 지상 구간에서 잃었다). 채움만 실린 프레임도 넷 있다
    cmd(100.000), tc(gs, 100.005), tc(sat, 100.017)
    ctl.append((100.0002, ctl[-1][1]))     # 방화벽이 같은 패킷을 받을 때와 보낼 때 두 번 기록한다
    for k, s in zip(range(100, 106), (1, 2, 4, 5, 6, 7)):
        tm(sat, k + 0.001, s), tm(gs, k + 0.002, s)
    for k in range(110, 114):
        tm(sat, k + 0.001), tm(gs, k + 0.002)
    for k, s in zip(range(100, 105), (1, 2, 4, 5, 6)):
        tlm(k + 0.003, s)
    # 중(200~261 s): 명령은 지상국까지만 가고 위성에 닿지 않는다. 지상국은 TM을 받지만 COSMOS는 205~240초에 못 받는다
    cmd(210.000), tc(gs, 210.005)
    for k in range(200, 250):
        tm(sat, k + 0.001, 100 + k), tm(gs, k + 0.002, 100 + k)
    for k in (200, 201, 202, 203, 204, 205, 240, 241, 242):
        tlm(k + 0.003, 100 + k)
    # 후(261 s~): 다시 1초 간격. 304~399초는 패스 사이(위성은 보내고 지상국은 못 받음), 380~390초에 지상국만 잠깐 받는다
    for k in range(300, 304):
        tm(gs, k + 0.002, 500 + k), tlm(k + 0.003, 500 + k)
    for k in range(300, 402):
        tm(sat, k + 0.001, 500 + k)
    for k in list(range(380, 391)) + [400, 401]:
        tm(gs, k + 0.002, 500 + k)
    for k in (400, 401):
        tlm(k + 0.003, 500 + k)
    write_pcap(tmp_path / "jn_fw_ctl.pcap", ctl)
    write_pcap(tmp_path / "jn_gs_rf.pcap", gs)
    write_pcap(tmp_path / "jn_sat_rf.pcap", sat)
    write_pcap(tmp_path / "jn_sup_sw.pcap", [])
    write_base(tmp_path)
    with (tmp_path / "jn_fw_ctl-drops.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["simtime", "firewall", "in_zone", "out_zone", "src", "dst", "proto", "sport", "dport", "reason"])
        w.writerow(["50.0", "jn_fw_ctl", "a", "b", "1.1.1.1", "2.2.2.2", "6", "1", "2", "허용 규칙 없음"])
        w.writerow(["205.0", "jn_fw_ctl", "a", "b", "1.1.1.1", "2.2.2.2", "6", "1", "2", "허용 규칙 없음"])
    if with_scenario:
        (tmp_path / "scenario-SC9.json").write_text(json.dumps({
            "scenario": "SC9", "steps": [{"n": 1, "started_utc": utc(200.0), "ended_utc": utc(201.0)}]}))
    return tmp_path


def window(s, name):
    return next(w for w in s["windows"] if w["name"] == name)


def test_windows_follow_the_scenario_steps(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    assert [w["name"] for w in s["windows"]] == ["baseline", "during", "after"]
    assert window(s, "baseline")["t1"] == 200.0 and window(s, "during")["t1"] == 261.0
    assert s["scenarios"] == ["SC9"]


def test_commands_latency_and_delivery_per_window(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    base, during = window(s, "baseline")["commands"], window(s, "during")["commands"]
    assert base["issued"] == 1 and base["delivered"] == 1 and base["latency_ms"]["median"] == 17
    assert during["issued"] == 1 and during["delivered"] == 0 and during["latency_ms"] is None


def test_telemetry_gap_is_placed_on_the_ground_segment(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    gaps = window(s, "during")["telemetry"]["gaps"]
    assert gaps["ground"]["count"] == 1 and round(gaps["ground"]["seconds"]) == 35
    base = window(s, "baseline")["telemetry"]
    assert base["packets"] == 5 and base["lost_by_seq"] == 1
    assert base["jitter_s"] == 0.0 and base["interval_s"]["median"] == 1.0


def test_hop_counts_delivery_and_drops(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    during = window(s, "during")
    assert during["hops"]["S4@space"]["count"] == 50 and during["hops"]["C2@jn_ctl"]["count"] == 9
    assert during["delivery"]["downlink_ground"] == round(9 / 50, 3)
    assert during["delivery"]["uplink_space"] == 0.0           # 지상국까지 간 TC가 위성에 하나도 안 닿음
    assert during["drops"] == {"total": 1, "by_firewall": {"jn_fw_ctl": 1}}


def test_without_scenario_reports_the_whole_run_is_one_window(tmp_path):
    s = e6.summarize(make_run(tmp_path, with_scenario=False), runs.load_sot(), IP)
    assert [w["name"] for w in s["windows"]] == ["run"]
    assert s["windows"][0]["commands"]["issued"] == 2


def test_cli_writes_json_and_markdown(tmp_path):
    (tmp_path / "run").mkdir()
    run_dir = make_run(tmp_path / "run")
    bindings = tmp_path / "bindings.json"
    bindings.write_text(json.dumps({"endpoints": [{"node": k, "ip": v} for k, v in IP.items()]}))
    r = subprocess.run([sys.executable, "experiments/e6_impact.py", "--run-dir", str(run_dir), "--bindings", str(bindings)],
                       cwd=REPO, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    rep = json.loads((run_dir / "experiments" / "e6_impact.json").read_text())
    assert [w["name"] for w in rep["windows"]] == ["baseline", "during", "after"]
    md = (run_dir / "experiments" / "e6_impact.md").read_text()
    assert "지상 구간" in md and "SC9" in md


def test_same_packet_seen_twice_at_one_capture_point_counts_once(tmp_path):
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    base = window(s, "baseline")
    assert base["hops"]["C1@jn_ctl"]["count"] == 1 and base["commands"]["issued"] == 1


def test_a_gap_between_passes_is_split_by_where_it_happened(tmp_path):
    """COSMOS가 303~400초에 못 받았다. 그 사이 대부분은 패스 밖(우주 링크)이고, 지상국이 받던 380~390초만 지상 구간이다."""
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    gaps = window(s, "after")["telemetry"]["gaps"]
    assert gaps["space_link"]["count"] == 1 and gaps["ground"]["count"] == 0
    assert abs(gaps["ground"]["seconds"] - 10) <= 0.5 and abs(gaps["space_link"]["seconds"] - 87) <= 0.5
    assert gaps["source"]["seconds"] == 0


def test_ground_delivery_counts_packets_not_frames(tmp_path):
    """전 구간: 지상국이 프레임 10개를 받았지만 넷은 채움만 실었다. 실린 패킷 6개 가운데 5개가 COSMOS에 왔다."""
    s = e6.summarize(make_run(tmp_path), runs.load_sot(), IP, gap_s=3.0, settle_s=60.0)
    base = window(s, "baseline")
    assert base["hops"]["S4@space"]["count"] == 10 and base["hops"]["S4@space"]["packets"] == 6
    assert base["delivery"]["downlink_ground"] == round(5 / 6, 3)
    assert base["telemetry"]["lost_ground"] == 1


def test_a_frame_that_lost_an_ip_fragment_was_not_received(tmp_path):
    """TM 프레임은 IP 조각 둘로 온다. 셋째 프레임은 둘째 조각을 우주 링크에서 잃어 지상국이 받은 프레임이 아니다.
    지상국 RF는 둘째 프레임의 조각을 두 번씩 기록했다(받을 때와 보낼 때)."""
    gs, sat, ctl = [], [], []
    for n in range(1, 5):
        parts = frags("jn-nos3", "jn-crypto", 40002, 8011, tm_payload(10 + n, mc=n), ipid=500 + n)
        sat += [(10 + n + 0.0001 * i, f) for i, f in enumerate(parts)]
        gs += [(10 + n + 0.002 + 0.0001 * i, f) for i, f in enumerate(parts[:1] if n == 3 else parts)]
        if n == 2:
            gs += [(12.003 + 0.0001 * i, f) for i, f in enumerate(parts)]
        if n != 3:
            ctl.append((10 + n + 0.005, udp("jn-crypto", "jn-gsw", 40003, 6011, payload("tlm_0871", 10 + n))))
    write_pcap(tmp_path / "jn_gs_rf.pcap", gs)
    write_pcap(tmp_path / "jn_sat_rf.pcap", sat)
    write_pcap(tmp_path / "jn_fw_ctl.pcap", ctl)
    write_base(tmp_path)
    w = e6.summarize(tmp_path, runs.load_sot(), IP)["windows"][0]
    assert w["hops"]["S4@space"]["count"] == 3
    assert w["hops"]["S4@space"]["packets"] == 3 and w["hops"]["S4@sat"]["count"] == 4
    assert w["telemetry"]["frames_lost_space"] == 1 and w["delivery"]["downlink_space_in_pass"] == 0.75
    assert w["delivery"]["downlink_ground"] == 1.0 and w["telemetry"]["lost_ground"] == 0


def make_fill_run(tmp_path):
    """10~13초와 30~33초에는 패킷이 실린 프레임이 오고, 14~29초에는 위성이 채움만 실은 프레임을 보낸다(지상국도 그것만 받는다)."""
    gs, sat, ctl = [], [], []
    for k in range(10, 34):
        s = 10 + k if k <= 13 or k >= 30 else None
        sat.append((k + 0.001, udp("jn-nos3", "jn-crypto", 40002, 8011, tm_payload(s))))
        gs.append((k + 0.002, udp("jn-nos3", "jn-crypto", 40002, 8011, tm_payload(s))))
        if s is not None:
            ctl.append((k + 0.003, udp("jn-crypto", "jn-gsw", 40003, 6011, payload("tlm_0871", s))))
    write_pcap(tmp_path / "jn_gs_rf.pcap", gs)
    write_pcap(tmp_path / "jn_sat_rf.pcap", sat)
    write_pcap(tmp_path / "jn_fw_ctl.pcap", ctl)
    write_base(tmp_path)
    return tmp_path


def test_a_gap_while_the_satellite_sends_only_fill_is_not_a_ground_gap(tmp_path):
    gaps = e6.summarize(make_fill_run(tmp_path), runs.load_sot(), IP)["windows"][0]["telemetry"]["gaps"]
    assert gaps["source"]["count"] == 1 and gaps["ground"]["count"] == 0


def test_gap_edges_do_not_borrow_time_from_the_arrivals_around_them(tmp_path):
    """COSMOS가 13~30초에 못 받은 17초는 모두 위성 송신 멈춤이다. 끊김 양 끝의 도착이 지상 구간 시간을 빌려 오지 않는다."""
    gaps = e6.summarize(make_fill_run(tmp_path), runs.load_sot(), IP)["windows"][0]["telemetry"]["gaps"]
    assert gaps["ground"]["seconds"] < 0.01 and abs(gaps["source"]["seconds"] - 17) < 0.01


def test_time_base_uses_clock0_after_orbit_time_jump(tmp_path):
    """실행 중 '다음 교신으로'로 epoch가 옮겨져도, 벽시계 → 시뮬레이션 시각은 clock0_unix 기준이라 그대로다."""
    run = tmp_path / "run"
    run.mkdir()
    (run / "scenario.json").write_text(json.dumps({"epoch": EPOCH - 3000.0, "clock0_unix": EPOCH}))
    (run / "sim.log").write_text("DtOrbitMobility: 실행 시작 — 궤도 시각 0 s부터(epoch …)\n")
    tb = e6.time_base(run)
    assert abs(e6.to_sim(utc(50.0), tb) - 50.0) < 1e-6

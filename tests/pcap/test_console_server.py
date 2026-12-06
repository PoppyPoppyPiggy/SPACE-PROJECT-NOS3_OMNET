"""웹 콘솔 서버 시험: 시뮬레이션 시작 요청 값을 명령에 그대로 넣지 않는다."""
import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import server  # noqa: E402


class FakeRequest:
    def __init__(self, body):
        self.match_info = {"action": "start"}
        self.can_read_body = True
        self._body = body

    async def json(self):
        return self._body


def make_app(live: Path) -> server.App:
    app = server.App.__new__(server.App)   # 원본·pcap을 읽는 __init__은 건너뛴다
    app.args = SimpleNamespace(live="test-live")
    app.live = live
    app.model = SimpleNamespace(bindings={}, label=lambda n: n)   # 묶음이 없으면 켤 수 없는 까닭도 없다
    return app


def test_sim_start_rejects_values_outside_allowlist(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(server, "run_cmd", lambda argv: (1, ""))          # 실행 중인 시뮬레이션 없음
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: started.append(a))
    app = make_app(tmp_path)   # 400은 Popen 앞에서 나므로 자식을 기다리지 않는다
    for ui in ["Qtenv; touch /tmp/x", "$(id)", ["Qtenv"], "cmdenv"]:
        resp = asyncio.run(app.sim_ctl(FakeRequest({"ui": ui})))
        assert resp.status == 400, ui
    assert started == []


def test_sim_start_runs_run_sh_without_shell(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(server, "run_cmd", lambda argv: (1, ""))
    monkeypatch.setattr(server.subprocess, "Popen", lambda argv, **k: started.append(argv) or LiveProc())
    monkeypatch.setattr(server, "SIM_START_WAIT_S", 0.05)
    resp = asyncio.run(make_app(tmp_path).sim_ctl(FakeRequest({"ui": "Qtenv"})))
    assert resp.status == 200
    assert started == [[str(tmp_path / "scripts" / "run.sh"), "sim", "Qtenv"]]   # 셸 문자열이 아니라 인자 목록
    assert (tmp_path / "logs" / "sim-web-qtenv.log").exists()


class LiveProc:
    """시작 스크립트가 계속 도는 자식."""
    def poll(self):
        return None


class ExitedProc:
    """로그에 두 줄 쓰고 바로 비정상 종료한 자식."""
    def __init__(self, log, rc=1):
        self.rc = rc
        log.write("net-up.sh를 먼저 실행한다\n\n두번째 줄: tc 리다이렉트가 없다\n\n")
        log.flush()

    def poll(self):
        return self.rc


NODES = {"jn-gsw": {"tap": "tap1", "veth_host": "vh1"}, "jn-mcs": {"tap": "tap2", "veth_host": "vh2"}}
LABELS = {"jn-gsw": "NOS3 ground SW (COSMOS)", "jn-mcs": "Operator PC"}


def make_sim_app(tmp_path, monkeypatch, states, wired):
    """docker·tc 응답을 가짜로 둔 앱. 시뮬레이션은 돌지 않는다."""
    monkeypatch.setattr(server, "run_cmd", lambda argv, timeout=10: (1, ""))
    monkeypatch.setattr(server, "docker_states", lambda: states)
    monkeypatch.setattr(server, "tc_wired", lambda b: wired[b["tap"]])
    monkeypatch.setattr(server, "SIM_START_WAIT_S", 0.05)
    app = make_app(tmp_path)
    app.model = SimpleNamespace(bindings=NODES, label=LABELS.get)
    return app


UP = {"jn-gsw": "Up 3 hours", "jn-mcs": "Up 3 hours"}
WIRED = {"tap1": True, "tap2": True}


def test_sim_start_refused_when_container_exited(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: started.append(a))
    app = make_sim_app(tmp_path, monkeypatch, dict(UP, **{"jn-gsw": "Exited (0) 31 hours ago"}), WIRED)
    resp = asyncio.run(app.sim_ctl(FakeRequest({"ui": "Qtenv"})))
    assert resp.status == 409
    assert json.loads(resp.body)["error"] == ("Cannot start: these containers are stopped: NOS3 ground SW (COSMOS). "
                                              "Restart the containers, run the network connection (sudo net-up) again, then start again.")
    assert started == []


def test_sim_start_refused_when_container_missing(tmp_path, monkeypatch):
    app = make_sim_app(tmp_path, monkeypatch, {"jn-mcs": "Up 1 hour"}, WIRED)
    assert "these containers are stopped: NOS3 ground SW (COSMOS)." in app.sim_block_reason(server.docker_states())


def test_sim_start_refused_when_not_wired(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: started.append(a))
    app = make_sim_app(tmp_path, monkeypatch, UP, {"tap1": True, "tap2": False})
    resp = asyncio.run(app.sim_ctl(FakeRequest({"ui": "Qtenv"})))
    assert resp.status == 409
    assert json.loads(resp.body)["error"] == ("Cannot start: these containers are not connected to the network twin: Operator PC. "
                                              "Run the network connection (sudo net-up) again, then start again.")
    assert started == []


def test_sim_start_reports_script_that_stopped_early(tmp_path, monkeypatch):
    app = make_sim_app(tmp_path, monkeypatch, UP, WIRED)
    monkeypatch.setattr(server.subprocess, "Popen", lambda argv, stdout=None, **k: ExitedProc(stdout))
    resp = asyncio.run(app.sim_ctl(FakeRequest({"ui": "Qtenv"})))
    assert resp.status == 409
    assert json.loads(resp.body)["error"] == "Could not start. The start script stopped: 두번째 줄: tc 리다이렉트가 없다"


def test_sim_start_ok_when_script_still_running_after_wait(tmp_path, monkeypatch):
    app = make_sim_app(tmp_path, monkeypatch, UP, WIRED)
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: LiveProc())
    resp = asyncio.run(app.sim_ctl(FakeRequest({"ui": "Qtenv"})))
    assert resp.status == 200
    assert json.loads(resp.body) == {"started": "Qtenv"}


def test_status_carries_sim_block(tmp_path, monkeypatch):
    for states, wired, want in [(UP, WIRED, None),
                                (dict(UP, **{"jn-gsw": "Exited (0) 1 hour ago"}), WIRED, "these containers are stopped")]:
        app = make_sim_app(tmp_path, monkeypatch, states, wired)
        app.sim_ui = lambda: None
        app.hub = SimpleNamespace(latest=lambda: None, last_record_wall=0, traffic=SimpleNamespace(nodes={}),
                                  next_id=1, drop_counts={}, latest_t=0.0)
        app.loop_state, app.flow_results, app.sim_limit = {}, {}, None
        body = json.loads(asyncio.run(app.status(None)).body)
        assert "sim_block" in body
        assert (body["sim_block"] is None) if want is None else (want in body["sim_block"])


def test_tc_wired_needs_both_directions(monkeypatch):
    b = {"tap": "tap1", "veth_host": "vh1"}
    outs = {"tap1": "filter ... action mirred Egress Redirect to device vh1", "vh1": ""}
    monkeypatch.setattr(server, "run_cmd", lambda argv, timeout=10: (0, outs[argv[4]]))
    assert server.tc_wired(b) is False   # 한쪽만 있으면 run.sh가 거절하는 상태다
    outs["vh1"] = "filter ... action mirred Egress Redirect to device tap1"
    assert server.tc_wired(b) is True


# ---------------------------------------------------------------- NOS3 연계

def make_nos3_app(tmp_path: Path) -> server.App:
    script = tmp_path / "nos3.sh"
    script.write_text('#!/bin/sh\necho "Warning: overwriting previous environment for x"\necho "args: $*"\n')
    script.chmod(0o755)
    app = make_app(tmp_path)
    app.nos3_script = script
    return app


def test_nos3_action_rejects_values_outside_allowlist(tmp_path):
    app = make_nos3_app(tmp_path)
    for action in ["rm -rf /", ["noop"], None, "status; id"]:
        resp = asyncio.run(app.nos3_action(FakeRequest({"action": action})))
        assert resp.status == 400, action


def test_nos3_action_runs_fixed_arguments_and_hides_env_warnings(tmp_path):
    import json
    resp = asyncio.run(make_nos3_app(tmp_path).nos3_action(FakeRequest({"action": "noop"})))
    body = json.loads(resp.text)
    assert body == {"ok": True, "output": "args: send CFS_RADIO TO_NOOP"}


class FakeModel:
    """PacketHub이 쓰는 것만: IP → 노드, (출발, 도착, 포트) → 흐름."""
    NODES = {"10.30.20.12": "jn-gsw", "10.30.10.12": "jn-crypto", "10.30.1.11": "jn-nos3"}
    FLOWS = {6010: "C1", 8010: "S3", 8011: "S4", 6011: "C2"}

    def node_of(self, ip):
        return self.NODES.get(ip, ip)

    def flow(self, src, dst, sport, dport):
        return self.FLOWS.get(dport)

    def path_links(self, a, b):
        return []


def test_packet_hub_counts_nos3_hops_and_node_traffic(tmp_path):
    import json
    samples = json.loads((Path(__file__).parent / "data" / "nos3_samples.json").read_text())
    frame = {k: bytes.fromhex(v["first_frame"]) for k, v in samples.items()}
    spec = {"up": [{"flow": "C1", "site": "ctl"}, {"flow": "S3", "site": "gs"}, {"flow": "S3", "site": "sat"}],
            "down": [{"flow": "S4", "site": "sat"}, {"flow": "S4", "site": "gs"}, {"flow": "C2", "site": "ctl"}]}
    hub = server.PacketHub(FakeModel(), tmp_path, None, server.nos3_link.LinkMonitor(spec))

    async def feed():
        await hub.add("ctl", 10.0, frame["cmd_fc2"])
        await hub.add("ctl", 10.0, frame["cmd_fc2"])        # 같은 관측점에서 다시 기록된 같은 패킷은 한 번만
        await hub.add("gs", 10.1, frame["tc_frame"])
        await hub.add("sat", 10.2, frame["tc_frame"])       # 같은 프레임이 위성 쪽 관측점도 지났다
        await hub.add("sat", 11.0, frame["tm_frame"])
        await hub.add("gs", 11.1, frame["tm_frame"])
        await hub.add("ctl", 11.2, frame["tlm_0871"])
    asyncio.run(feed())
    snap = hub.link.snapshot()
    assert [h["count"] for h in snap["up"]] == [1, 1, 1]
    assert [h["count"] for h in snap["down"]] == [1, 1, 1]
    assert snap["commands"][0]["delivered"] is True
    assert snap["telemetry"][0]["count"] == 1
    gsw = hub.traffic.snapshot("jn-gsw")
    assert gsw["sent"]["nos3"][0] == 1 and gsw["recv"]["nos3"][0] == 1
    assert {p["node"] for p in gsw["peers"]} == {"jn-crypto"}


def test_idle_telemetry_frames_are_marked(tmp_path):
    """채움 TM 프레임(실린 텔레메트리 없음)을 표시해, 패킷 목록이 기본으로 숨길 수 있게 한다.
    지상국이 받는 TM 프레임의 대부분이고, 교신이 없어도 위성 쪽 관측점에 계속 찍혀 목록을 덮었다(2026-11-25)."""
    import json
    samples = json.loads((Path(__file__).parent / "data" / "nos3_samples.json").read_text())
    hub = server.PacketHub(FakeModel(), tmp_path, None, None)
    asyncio.run(hub.add("gs", 5.0, bytes.fromhex(samples["tm_idle"]["first_frame"])))
    asyncio.run(hub.add("gs", 6.0, bytes.fromhex(samples["tm_frame"]["first_frame"])))
    idle, full = list(hub.ring)
    assert idle.get("idle") is True and not full.get("idle")


def acu_reply_frame(text: bytes) -> bytes:
    """ACU(10.30.10.11:5200)가 비행역학(10.30.20.11)에 보낸 응답 한 줄."""
    import struct
    tcp = struct.pack("!HHIIBBHHH", 5200, 51656, 1, 1, 5 << 4, 0x18, 65535, 0, 0) + text
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0, 20 + len(tcp), 9, 0, 64, 6, 0, bytes([10, 30, 10, 11]), bytes([10, 30, 20, 11]))
    return bytes.fromhex("0aaa0000000c" "02000a1e0a0b" "0800") + ip + tcp


def test_packet_hub_keeps_the_latest_antenna_reply(tmp_path):
    hub = server.PacketHub(FakeModel(), tmp_path, None, None)
    asyncio.run(hub.add("jn_ctl", 50.0, acu_reply_frame(b"ACU TRACK az=123.40 el=45.60 err=0.12\n")))
    hub.site_t["jn_ctl"] = 52.0
    assert hub.antenna_state() == {"state": "TRACK", "az": 123.4, "el": 45.6, "err": 0.12, "age": 2.0}
    hub.new_run()
    assert hub.antenna_state() is None


# ---------------------------------------------------------------- 흐름 판정의 우주·NOS3 처리, 시뮬레이션 시각 한도

def test_sim_time_limit_from_ini(tmp_path):
    ini = tmp_path / "omnetpp.ini"
    ini.write_text('[General]\nnetwork = X\nsim-time-limit = 7200s\n')
    assert server.sim_time_limit(ini) == 7200.0
    assert server.sim_time_limit(tmp_path / "없음.ini") is None


class FakeHub:
    def __init__(self, link=None):
        self.link = link
        self.sent = []

    async def broadcast(self, msg):
        self.sent.append(msg)


def flow_app(tmp_path, elevation, link=None):
    app = make_app(tmp_path)
    app.flow_results = {}
    app.hub = FakeHub(link)
    app.satellite_elevation = lambda: elevation   # (앙각, 차폐각)
    return app


def test_space_flow_is_skipped_when_satellite_is_below_horizon(tmp_path):
    app = flow_app(tmp_path, (-40.0, 5.0))
    r = asyncio.run(app.run_flow({"id": "S1", "src": "jn-fep", "dst": "jn-sat", "port": 8010, "expect": "allow",
                                  "scope": "space-pass"}))
    assert r["status"] == "SKIP" and "elevation -40.0°" in r["output"]
    assert app.hub.sent[0]["result"]["id"] == "S1"


def test_nos3_flow_is_judged_from_link_observations(tmp_path):
    link = server.nos3_link.LinkMonitor({"up": [{"flow": "C1", "site": "ctl", "label": "COSMOS → CryptoLib"}],
                                         "down": []})
    link.observe("C1", "ctl", {"kind": "cmd", "packets": [], "frame": {}}, t=100.0)
    flow = {"id": "C1", "src": "jn-gsw", "dst": "jn-crypto", "port": 6010, "expect": "allow", "scope": "nos3"}
    assert asyncio.run(flow_app(tmp_path, (30.0, 5.0), link).run_flow(flow))["status"] == "PASS"
    link.observe("C2", "ctl", {"kind": "tlm", "packets": [], "frame": {}}, t=400.0)   # 시각만 흐른다
    assert asyncio.run(flow_app(tmp_path, (30.0, 5.0), link).run_flow(flow))["status"] == "FAIL"
    assert asyncio.run(flow_app(tmp_path, (-30.0, 5.0), link).run_flow(flow))["status"] == "SKIP"


def test_model_json_has_zone_info():
    """그래프 배치에 쓰는 구역 메타(사이트·Purdue 수준)."""
    info = server.Model(REPO / "sot/ot_target", REPO / "live_ot").as_json()["zone_info"]
    assert info["gn-dmz"] == {"site": "gn", "site_name": "OT&E cluster", "level": 3.5, "transit": False}
    assert info["wan"]["site"] is None and info["wan"]["transit"] is True


# ---------------------------------------------------------------- 다음 교신으로(교신 공백 건너뛰기)

def skip_app(tmp_path: Path, tt_now: float):
    """지금의 시나리오 시각이 tt_now인 runtime 폴더(첫 패스 약 90–670 s)를 가진 콘솔."""
    import importlib.util
    import json
    import time
    app = make_app(tmp_path)
    app.runtime = tmp_path
    spec = importlib.util.spec_from_file_location("pass_skip_t", REPO / "tools" / "space" / "pass_skip.py")
    app.pass_skip = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app.pass_skip)
    sc = {"epoch": time.time() - tt_now, "epoch_utc": "x", "horizon_mask_deg": 5, "clock0_unix": time.time() - 60,
          "site": {"name": "Ground station", "latitude_deg": 34.43, "longitude_deg": 127.53},
          "orbit": {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}}
    (tmp_path / "scenario.json").write_text(json.dumps(sc))
    return app, sc


def test_next_pass_moves_the_orbit_clock_when_no_contact(tmp_path):
    import json
    app, sc = skip_app(tmp_path, 1000.0)
    resp = asyncio.run(app.space_skip(FakeRequest({})))
    body = json.loads(resp.text)
    assert resp.status == 200 and body["ok"] and body["skipped_s"] > 600 and body["aos_in_s"] == 90
    assert json.loads((tmp_path / "scenario.json").read_text())["epoch"] < sc["epoch"]


def test_next_pass_refused_during_contact(tmp_path):
    import json
    app, sc = skip_app(tmp_path, 300.0)
    resp = asyncio.run(app.space_skip(FakeRequest({})))
    assert resp.status == 409 and "교신 중" in json.loads(resp.text)["error"]
    assert json.loads((tmp_path / "scenario.json").read_text())["epoch"] == sc["epoch"]


def test_next_pass_refused_while_a_judgment_test_runs(tmp_path):
    # F-I4: 판정 시험이 도는 동안 궤도 시각을 또 옮기면 기준과 같은 하늘 길이라는 전제가 깨진다
    import json
    app, sc = skip_app(tmp_path, 1000.0)                      # 교신이 없어 평소라면 건너뛴다
    server.bundle.write_active(app.runtime, {"test": "T-0117", "run": "x", "pid": os.getpid()})
    resp = asyncio.run(app.space_skip(FakeRequest({})))
    assert resp.status == 409
    assert json.loads(resp.text)["error"] == "Cannot skip to the next pass while a judgment test is running"
    assert json.loads((tmp_path / "scenario.json").read_text())["epoch"] == sc["epoch"]
    server.bundle.write_active(app.runtime, {"test": "T-0117", "run": "x", "pid": 2 ** 22 + 12345})   # 멈춘 표시
    assert asyncio.run(app.space_skip(FakeRequest({}))).status == 200


# ---------------------------------------------------------------- 관측점 읽기가 멈추지 않는다

class QuietClient:
    def __init__(self):
        self.got = []

    async def send_str(self, text):
        self.got.append(text)


class JoiningClient(QuietClient):
    """받는 동안 새 브라우저 탭이 붙는다(콘솔을 새로 고칠 때처럼 hub.clients가 바뀐다)."""
    def __init__(self, hub):
        super().__init__()
        self.hub = hub

    async def send_str(self, text):
        await super().send_str(text)
        self.hub.clients.add(QuietClient())
        await asyncio.sleep(0)


def test_broadcast_survives_client_joining_mid_send(tmp_path):
    """2026-11-25: 콘솔을 새로 고치는 순간 패킷을 보내던 관측점 읽기 작업이 'Set changed size during iteration'으로
    죽어, 어제 실행을 따라잡던 임무 운용 관측점 넷이 멈췄다(노드 표의 임무 운용 장비가 모두 0)."""
    hub = server.PacketHub(FakeModel(), tmp_path, None, None)
    a, b = JoiningClient(hub), JoiningClient(hub)
    hub.clients.update({a, b})
    asyncio.run(hub.broadcast({"type": "pkt"}))
    assert a.got and b.got


def test_tail_sends_only_new_packets_to_the_browser(tmp_path, monkeypatch):
    """콘솔을 실행 도중에 열면 pcap에 이미 쌓인 것은 집계만 하고 화면에 하나씩 보내지 않는다.
    2026-11-25: 실행 80분 만에 위성 RF pcap이 813 MB였고, 이것을 패킷마다 보내자 브라우저가 1분 넘게 멈췄다."""
    import struct
    run = tmp_path / "run"
    run.mkdir()
    pcap = run / "x.pcap"

    def write(ks, mode):
        with open(pcap, mode) as f:
            if mode == "wb":
                f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
            for k in ks:
                fr = bytearray(acu_reply_frame(f"ACU TRACK az={k}.00 el=2.00 rx=NONE\n".encode()))
                fr[18:20] = struct.pack("!H", 100 + k)   # IP ID가 다르면 다른 패킷이다
                f.write(struct.pack("<IIII", 10 + k, 0, len(fr), len(fr)) + bytes(fr))
    write(range(3), "wb")                              # 콘솔을 열기 전에 쌓인 것
    (tmp_path / "LATEST").write_text(str(run))
    monkeypatch.setitem(server.SITES, "x", "x.pcap")
    hub = server.PacketHub(FakeModel(), tmp_path, None, None)
    sent = []

    async def record(msg):
        sent.append(msg)
    monkeypatch.setattr(hub, "broadcast", record)

    async def scenario():
        task = asyncio.create_task(hub.tail("x"))
        for want in (3, 5):
            for _ in range(100):
                await asyncio.sleep(0.02)
                if len(hub.ring) == want:
                    break
            if want == 3:
                write(range(3, 5), "ab")               # 연 뒤에 새로 온 것
        task.cancel()
    asyncio.run(scenario())
    assert len(hub.ring) == 5                          # 집계(최근 패킷 목록)에는 다 들어간다
    assert [m["pkt"]["t"] for m in sent if m["type"] == "pkt"] == [13.0, 14.0]


def test_tail_keeps_reading_after_a_packet_fails(tmp_path, monkeypatch):
    """패킷 하나를 처리하다 예외가 나도 그 관측점 읽기는 이어진다(예외는 기록만 한다)."""
    import struct
    run = tmp_path / "run"
    run.mkdir()
    frame = acu_reply_frame(b"ACU TRACK az=1.00 el=2.00 err=0.10\n")
    with open(run / "x.pcap", "wb") as f:
        f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
        for k in range(3):
            f.write(struct.pack("<IIII", 10 + k, 0, len(frame), len(frame)) + frame)
    (tmp_path / "LATEST").write_text(str(run))
    monkeypatch.setitem(server.SITES, "x", "x.pcap")
    hub = server.PacketHub(FakeModel(), tmp_path, None, None)
    seen = []

    async def flaky_add(site, t, data, live=True):
        seen.append(t)
        if len(seen) == 2:
            raise ValueError("처리 실패")
    monkeypatch.setattr(hub, "add", flaky_add)

    async def run_tail():
        task = asyncio.create_task(hub.tail("x"))
        for _ in range(100):
            await asyncio.sleep(0.02)
            if len(seen) == 3:
                break
        task.cancel()
    asyncio.run(run_tail())
    assert seen == [10.0, 11.0, 12.0]


def test_static_files_are_always_revalidated(tmp_path):
    # Cache-Control이 없으면 브라우저가 Last-Modified로 신선도를 추측해 며칠 묵은 JS를 몇 시간씩
    # 그냥 쓴다 — 고친 화면이 새로고침해도 안 보였다(2026-11-28, graph.js 11/23판·app.js 11/25판이 남음).
    # 정적 파일은 매번 서버에 물어보게(no-cache: ETag가 같으면 304) 한다.
    app = make_app(tmp_path)

    async def handler(request):
        return server.web.Response(text="console.log(1)")

    resp = asyncio.run(app.auth(SimpleNamespace(path="/static/app.js"), handler))
    assert resp.headers.get("Cache-Control") == "no-cache"


# ---------------------------------------------------------------- 시나리오 탭(/api/ivv)

class Req:
    def __init__(self, match=None, query=None):
        self.match_info, self.query = match or {}, query or {}


def ivv_app(tmp_path):
    app = make_app(tmp_path)
    app.ivv_dir = tmp_path / "ivv"
    app.ivv_dir.mkdir()
    for n in ("T-0116", "T-0117"):
        (app.ivv_dir / f"{n}.yaml").write_text((REPO / f"ivv/tests/{n}.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    app.runtime = tmp_path / "runtime"
    app.run_starts = {}
    app.hub = SimpleNamespace(run_dir=None, link=None, results=tmp_path / "results")
    app.ledger_reads = []                                              # 시험은 실제 업무 DB를 읽지 않는다

    def read(approved):
        app.ledger_reads.append(dict(approved))
        return LEDGER_DT, LEDGER_PROFILE
    app.ivv_ledger_read = read
    return app


LEDGER_DT = {"label": "일치", "note": None, "rows": [
    {"point": "approval", "what": "승인한 파일", "ref": "h1", "seen": None, "role": "baseline"},
    {"point": "ops", "what": "배포 목록", "ref": "m1", "seen": "m1"}]}
LEDGER_PROFILE = {"pointing_bias_deg": 0.0, "tm_enable_el_deg": 8.0}


def test_ivv_state_reads_the_ledger_in_the_background_and_reuses_it(tmp_path):
    app = ivv_app(tmp_path)
    (app.runtime / "ivv").mkdir(parents=True)
    (app.runtime / "ivv" / "settings.json").write_text(json.dumps({"read_unix": 5.0, "pointing_bias_deg": 3.0}), encoding="utf-8")

    async def polls():
        out = []
        for _ in range(3):
            out.append(json.loads((await app.ivv_state(Req({}, {"test": "T-0117", "view": "analyst"}))).text)["mismatch"])
            await asyncio.sleep(0.05)                                  # 뒤에서 읽기가 끝날 틈
        return out
    first, second, third = asyncio.run(polls())
    assert first["dt"] == {"label": "확인 안 됨", "rows": [], "note": "Not read yet"}     # 처음 물을 때는 아직 읽는 중이다
    assert first["ot"]["label"] == "확인 안 됨" and first["ot"]["rows"][0]["ref"] is None
    assert second["dt"] == LEDGER_DT and third["dt"] == LEDGER_DT
    assert second["ot"]["label"] == "불일치" and second["ot"]["rows"][0]["ref"] == 0.0     # 승인 프로파일을 읽은 뒤에는 대조한다
    assert app.ledger_reads == [{"release": "REL-0117", "approval": "APR-0117", "configuration": "CFG-0117", "profile": "PRF-0117"}]


def test_ivv_ledger_is_read_again_after_its_lifetime_and_after_seeding(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server.dbview, "seed", lambda node, sql: (True, ""))
    app.db_nodes = lambda: []

    async def poll():
        await app.ivv_state(Req({}, {"test": "T-0117"}))
        await asyncio.sleep(0.05)
    asyncio.run(poll())
    asyncio.run(poll())
    assert len(app.ledger_reads) == 1
    for entry in app.ivv_ledger_cache.values():                         # 읽은 지 오래된 것으로 만든다(시계는 건드리지 않는다)
        entry["at"] -= server.LEDGER_TTL_S + 1
    asyncio.run(poll())
    assert len(app.ledger_reads) == 2

    async def seed_then_poll():
        await app.db_seed(Req())
        await poll()
    asyncio.run(seed_then_poll())
    assert len(app.ledger_reads) == 3                                   # 예시 데이터를 넣으면 바로 다시 읽는다


def test_ivv_ledger_read_failure_leaves_the_boxes_unread(tmp_path):
    app = ivv_app(tmp_path)

    def boom(approved):
        raise OSError("docker 없음")
    app.ivv_ledger_read = boom

    async def polls():
        await app.ivv_state(Req({}, {"test": "T-0117"}))
        await asyncio.sleep(0.05)
        return json.loads((await app.ivv_state(Req({}, {"test": "T-0117"}))).text)["mismatch"]
    got = asyncio.run(polls())
    assert got["dt"]["note"] == "Not read yet" and got["ot"]["note"] == "Pre-pass settings not read yet"


def test_ivv_run_rejects_unknown_test(tmp_path, monkeypatch):
    started = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: started.append(a))
    resp = asyncio.run(ivv_app(tmp_path).ivv_run(Req({"test": "T-9999"})))
    assert resp.status == 400 and started == []


def test_ivv_run_refuses_while_another_test_runs(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "IVV_RUNNER", tmp_path / "run.py")
    (tmp_path / "run.py").write_text("")
    server.bundle.write_active(app.runtime, {"test": "T-0116", "run": "x", "pid": os.getpid()})
    resp = asyncio.run(app.ivv_run(Req({"test": "T-0117"})))
    assert resp.status == 409 and "Another judgment test is running" in resp.text


def test_ivv_run_without_runner_file_is_503(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "IVV_RUNNER", tmp_path / "없음.py")
    assert asyncio.run(ivv_app(tmp_path).ivv_run(Req({"test": "T-0116"}))).status == 503


def test_ivv_run_starts_runner_without_shell(tmp_path, monkeypatch):
    # M8: 콘솔이 보는 실행 폴더와 runtime을 실행기에 그대로 넘긴다(다른 실행의 궤도·지향 방위를 건드리지 않게)
    started, envs = [], []
    monkeypatch.setattr(server, "IVV_RUNNER", tmp_path / "run.py")
    (tmp_path / "run.py").write_text("")
    monkeypatch.setattr(server.subprocess, "Popen", lambda argv, **k: started.append(argv) or envs.append(k.get("env")))
    app = ivv_app(tmp_path)
    resp = asyncio.run(app.ivv_run(Req({"test": "T-0116"})))
    assert resp.status == 200
    assert started == [[server.sys.executable, str(tmp_path / "run.py"), "T-0116", "--live", str(app.live)]]
    assert envs[0]["LIVE_RUNTIME"] == str(app.runtime) and envs[0].get("PATH") == os.environ.get("PATH")


def test_ivv_state_rejects_unknown_view_and_defaults_to_operator(tmp_path):
    app = ivv_app(tmp_path)
    assert asyncio.run(app.ivv_state(Req(query={"view": "god"}))).status == 400
    body = json.loads(asyncio.run(app.ivv_state(Req())).text)
    assert body["view"] == "operator" and body["test"] == "T-0116" and body["source"] == "none"


def test_ivv_state_with_no_definitions(tmp_path):
    app = ivv_app(tmp_path)
    for f in app.ivv_dir.glob("*.yaml"):
        f.unlink()
    body = json.loads(asyncio.run(app.ivv_state(Req())).text)
    assert body["tests"] == [] and body["source"] == "none" and body["message"] == "No test definitions (ivv/tests)."


def test_ivv_state_reports_broken_definitions_without_crashing(tmp_path):
    app = ivv_app(tmp_path)
    (app.ivv_dir / "T-1.yaml").write_text("id: T-1\n", encoding="utf-8")
    body = json.loads(asyncio.run(app.ivv_state(Req())).text)
    assert "T-1.yaml" in body["error"] and body["tests"] == []


def test_ivv_state_from_bundle_of_an_earlier_run_says_so(tmp_path):
    app = ivv_app(tmp_path)
    td = server.testdef.load(app.ivv_dir / "T-0116.yaml")
    server.bundle.write(app.hub.results / "old", td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    app.hub.run_dir = app.hub.results / "now"
    body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"}))).text)
    assert body["source"] == "bundle" and body["message"] == "Result of the earlier run old."
    assert [t["id"] for t in body["tests"]] == ["T-0116", "T-0117"]
    assert [t["has_bundle"] for t in body["tests"]] == [True, False]


def test_ivv_state_clock0_is_wall_time_of_sim_second_zero_for_the_shown_run(tmp_path):
    app = ivv_app(tmp_path)
    td = server.testdef.load(app.ivv_dir / "T-0116.yaml")
    old = app.hub.results / "old"
    server.bundle.write(old, td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    app.hub.run_dir = app.hub.results / "now"
    get = lambda: json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"}))).text)["clock0"]
    assert get() is None                                              # 시나리오 기록이 없다
    (old / "scenario.json").write_text(json.dumps({"epoch": 1000.0}), encoding="utf-8")
    assert get() is None                                              # clock0_unix도, 실행 시작 시각도 없다
    (old / "scenario.json").write_text(json.dumps({"epoch": 1000.0, "clock0_unix": 1795600000.25}), encoding="utf-8")
    assert get() == 1795600000.25


def test_ivv_state_clock0_falls_back_to_epoch_plus_run_start(tmp_path):
    app = ivv_app(tmp_path)
    td = server.testdef.load(app.ivv_dir / "T-0116.yaml")
    old = app.hub.results / "old"
    server.bundle.write(old, td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    app.hub.run_dir = app.hub.results / "now"
    (old / "scenario.json").write_text(json.dumps({"epoch": 1000.0}), encoding="utf-8")
    (old / "sim.log").write_text("DtOrbitMobility: 실행 시작 — 궤도 시각 25.5 s부터\n", encoding="utf-8")
    body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"}))).text)
    assert body["clock0"] == 1025.5 and app.run_starts[old] == 25.5


def test_bundle_clock0_prefers_the_manifest_then_the_runtime_scenario_of_the_current_run(tmp_path):
    # F-I3: 지금 실행의 묶음은 실행 폴더에 시나리오 기록이 아직 없다(run.sh가 실행이 끝날 때 남긴다)
    app = ivv_app(tmp_path)
    td = server.testdef.load(app.ivv_dir / "T-0116.yaml")
    now = app.hub.results / "now"
    app.hub.run_dir = now
    get = lambda: json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"}))).text)["clock0"]
    server.bundle.write(now, td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    app.runtime.mkdir(parents=True)
    (app.runtime / "scenario.json").write_text(json.dumps({"epoch": 5.0, "clock0_unix": 1795600100.5}), encoding="utf-8")
    assert get() == 1795600100.5                                       # 지금 실행: runtime 시나리오
    (now / "scenario.json").write_text(json.dumps({"epoch": 1.0, "clock0_unix": 1.0}), encoding="utf-8")
    server.bundle.write(now, td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0, "clock0_unix": 1795600200.25})
    assert get() == 1795600200.25                                      # 묶음에 적힌 값이 먼저
    old = app.hub.results / "old"                                      # 지난 실행: 실행 폴더의 규칙 그대로
    server.bundle.write(old, td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 9.0})
    (old / "scenario.json").write_text(json.dumps({"epoch": 1.0, "clock0_unix": 1795500000.0}), encoding="utf-8")
    app.hub.run_dir = app.hub.results / "later"
    assert get() == 1795500000.0


def test_bundle_mode_uses_the_baseline_run_recorded_in_the_manifest(tmp_path):
    # M3: 묶음의 판정을 낸 기준 묶음을 보인다(그 뒤에 더 새 기준이 생겼어도)
    app = ivv_app(tmp_path)
    base_td = server.testdef.load(app.ivv_dir / "T-0116.yaml")
    td = server.testdef.load(app.ivv_dir / "T-0117.yaml")
    for run, fin, n in (("r0", 1.0, 2), ("r9", 9.0, 5)):
        server.bundle.write(app.hub.results / run, base_td, "", {"chains": [], "tm": None,
                            "classes": {"auto": [{"t": float(i)} for i in range(n)], "unplanned": []}}, {},
                            {"finished_unix": fin})
    app.hub.run_dir = app.hub.results / "r5"
    server.bundle.write(app.hub.run_dir, td, "", {"chains": [], "tm": None}, {},
                        {"finished_unix": 5.0, "baseline_run": "r0"})
    body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0117"}))).text)
    assert body["source"] == "bundle" and body["baseline"]["run"] == "r0" and body["baseline_auto"] == 2
    server.bundle.write(app.hub.run_dir, td, "", {"chains": [], "tm": None}, {},
                        {"finished_unix": 5.0, "baseline_run": "없는-실행"})
    body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0117"}))).text)
    assert body["baseline"]["run"] == "r9"                             # 그 묶음이 없으면 가장 새 것


def test_ivv_state_carries_the_last_run(tmp_path):
    # F-I2: 실행기가 끝날 때 남긴 한 줄(runtime/ivv/last.json)
    app = ivv_app(tmp_path)
    get = lambda: json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"}))).text)["last"]
    assert get() is None
    last = {"test": "T-0116", "finished_unix": 5.0, "outcome": "refused", "message": "시작하지 않았다: x"}
    server.bundle.write_last(app.runtime, last)
    assert get() == last
    (app.runtime / "ivv" / "last.json").write_text("{깨짐", encoding="utf-8")
    assert get() is None


def test_ivv_state_live_counts_tm_up_to_the_link_clock(tmp_path):
    # F-C1: 교신 중에는 지금(링크 시각)까지 센다. 구간이 끝나기 전에는 상태를 판정하지 않는다
    app = ivv_app(tmp_path)
    app.hub.run_dir = app.hub.results / "now"
    app.hub.link = SimpleNamespace(tm_log=[], command_chains=lambda: [], now=1300.0)
    server.bundle.write_active(app.runtime, {"test": "T-0116", "run": "now", "pid": os.getpid(), "aos_sim": 1000.0,
                                             "los_sim": 1578.0, "tm_on_sim": 1030.0, "max_el": 64.2, "length_s": 578.0})
    body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"}))).text)
    assert body["source"] == "live" and body["tm"]["upto"] == 1300.0 and body["tm"]["expected"] == 270
    assert body["verdicts"]["state"]["label"] == "기다리는 중"


def test_live_monitor_keeps_its_command_log_size_across_runs(tmp_path):
    # M2: 콘솔의 실시간 집계는 명령을 500개까지 기억한다. 새 실행으로 바꿔도 그대로다
    spec = {"up": [{"flow": "C1", "site": "ctl"}], "down": [{"flow": "C2", "site": "ctl"}]}
    hub = server.PacketHub(FakeModel(), tmp_path, None,
                           server.nos3_link.LinkMonitor(spec, command_log=server.LIVE_COMMAND_LOG))
    assert server.LIVE_COMMAND_LOG == 500 and hub.link.commands.maxlen == 500
    hub.new_run()
    assert hub.link.commands.maxlen == 500 and hub.link.operator.maxlen == 500
    src = (REPO / "console" / "server.py").read_text(encoding="utf-8")
    assert "nos3_link.LinkMonitor(nos3_spec, command_log=LIVE_COMMAND_LOG)" in src


def test_ivv_state_live_marker_without_link_falls_back(tmp_path):
    app = ivv_app(tmp_path)
    app.hub.run_dir = app.hub.results / "now"
    server.bundle.write_active(app.runtime, {"test": "T-0116", "run": "now", "pid": os.getpid()})
    body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"}))).text)
    assert body["source"] == "none" and body["active"] is False


def test_ivv_state_survives_corrupt_baseline_bundle(tmp_path):
    app = ivv_app(tmp_path)
    base_td = server.testdef.load(app.ivv_dir / "T-0116.yaml")
    folder = server.bundle.write(app.hub.results / "old", base_td, "", {"chains": [], "tm": None}, {}, {"finished_unix": 1.0})
    (folder / "record.json").write_text("{not json", encoding="utf-8")        # manifest는 멀쩡하다
    body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0117"}))).text)
    assert body["test"] == "T-0117" and body["baseline"]["run"] is None


def test_ivv_state_live_marker_with_malformed_values_falls_back(tmp_path):
    app = ivv_app(tmp_path)
    app.hub.run_dir = app.hub.results / "now"
    app.hub.link = SimpleNamespace(tm_log=[], command_chains=lambda: [], now=5.0)
    server.bundle.write_active(app.runtime, {"test": "T-0116", "run": "now", "aos_sim": "abc", "los_sim": 2, "tm_on_sim": 1,
                                             "pid": os.getpid()})
    resp = asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"})))
    body = json.loads(resp.text)
    assert resp.status == 200 and body["source"] == "none" and body["active"] is False


class FakeProc:
    def __init__(self, alive):
        self.alive = alive

    def poll(self):
        return None if self.alive else 0


def test_ivv_run_refuses_double_start_while_process_alive(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "IVV_RUNNER", tmp_path / "run.py")
    (tmp_path / "run.py").write_text("")
    procs = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda argv, **k: procs.append(FakeProc(True)) or procs[-1])
    assert asyncio.run(app.ivv_run(Req({"test": "T-0116"}))).status == 200
    resp = asyncio.run(app.ivv_run(Req({"test": "T-0117"})))
    assert resp.status == 409 and "Another judgment test is running" in resp.text and len(procs) == 1
    procs[0].alive = False                                                     # 끝난 뒤에는 다시 띄운다
    assert asyncio.run(app.ivv_run(Req({"test": "T-0117"}))).status == 200 and len(procs) == 2


def test_seat_is_none_for_nodes_without_one(tmp_path):
    app = make_app(tmp_path)
    app.model = SimpleNamespace(bindings={"dev-db": {"ip": "10.10.30.10"}}, explain={"seats": {}})
    resp = asyncio.run(app.node_seat(SimpleNamespace(match_info={"node": "dev-db"})))
    assert json.loads(resp.text) == {"seat": None}
    assert asyncio.run(app.node_seat(SimpleNamespace(match_info={"node": "없음"}))).status == 404


def test_seat_card_carries_paths_and_last_result(tmp_path):
    import yaml
    ex = yaml.safe_load((REPO / "sot" / "ot_target" / "explain.yaml").read_text(encoding="utf-8"))
    app = make_app(tmp_path)
    flows = [{"id": "N16", "src": "atk-it", "dst": "rel-gw", "proto": "tcp", "port": 443}]
    app.model = SimpleNamespace(bindings={"atk-it": {"ip": "10.30.99.5"}, "rel-gw": {"ip": "10.30.35.10"}},
                                explain=ex, policy={"flows": flows})
    app.banner = SimpleNamespace(commands=lambda node: [])
    app.container_tools = lambda node: {"nc"}
    fields = {"outcome": "차단", "flow_id": "N16"}
    app.conn_rows = lambda node: [{"fields": fields}]
    seat = json.loads(asyncio.run(app.node_seat(SimpleNamespace(match_info={"node": "atk-it"}))).text)["seat"]
    assert len(seat["paths"]) == 5
    n16 = next(p for p in seat["paths"] if p["flow"] == "N16")
    assert n16["last"] == fields
    app.banner = None   # 배너 모듈이 없어도 깨지지 않는다
    assert asyncio.run(app.node_seat(SimpleNamespace(match_info={"node": "atk-it"}))).status == 200


# ---------------------------------------------------------------- [설정 읽기]·남은 진행 표시(P13 Task 5)

STALE_SENTENCE = server.bundle.STALE_TEXT
DEAD_PID = 2 ** 22 + 12345


def test_read_settings_writes_what_the_fds_reports(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "run_cmd", lambda argv: (0, "3.0\n"))
    body = json.loads(asyncio.run(app.ivv_read_settings(Req())).text)
    assert body["pointing_bias_deg"] == 3.0
    assert json.loads((app.runtime / "ivv" / "settings.json").read_text())["pointing_bias_deg"] == 3.0


def test_read_settings_unreadable_is_null_not_zero(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "run_cmd", lambda argv: (1, "no such container"))
    body = json.loads(asyncio.run(app.ivv_read_settings(Req())).text)
    assert body["pointing_bias_deg"] is None and isinstance(body["read_unix"], float)
    assert json.loads((app.runtime / "ivv" / "settings.json").read_text())["pointing_bias_deg"] is None


def test_read_settings_is_not_blocked_by_a_running_test(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    server.bundle.write_active(app.runtime, {"test": "T-0116", "run": "x", "pid": os.getpid()})
    app.ivv_proc = FakeProc(True)
    monkeypatch.setattr(server, "run_cmd", lambda argv: (0, "0\n"))
    resp = asyncio.run(app.ivv_read_settings(Req()))
    assert resp.status == 200 and json.loads(resp.text)["pointing_bias_deg"] == 0.0


def test_read_settings_route_is_registered_on_the_token_guarded_app():
    src = (REPO / "console" / "server.py").read_text(encoding="utf-8")
    assert 'web.post("/api/ivv/read-settings", app_state.ivv_read_settings)' in src
    assert "web.Application(middlewares=[app_state.auth]" in src           # 모든 길이 같은 토큰 검사를 거친다(client_max_size 등 다른 인자는 와도 된다)


def test_state_offers_read_settings_and_fills_ot_box_from_last_reading(tmp_path):
    app = ivv_app(tmp_path)
    (app.runtime / "ivv").mkdir(parents=True)
    (app.runtime / "ivv" / "settings.json").write_text(
        json.dumps({"read_unix": 5.0, "pointing_bias_deg": 3.0}), encoding="utf-8")
    app.ivv_ledger_read = lambda approved: (LEDGER_DT, None)            # DB에 승인 임무 프로파일이 없다

    async def polls():
        first = json.loads((await app.ivv_state(Req({}, {"test": "T-0117"}))).text)
        await asyncio.sleep(0.05)
        return first, json.loads((await app.ivv_state(Req({}, {"test": "T-0117"}))).text)
    first, second = asyncio.run(polls())
    assert first["can_read_settings"] is True
    ot = first["mismatch"]["ot"]                                       # DB를 읽기 전: 없다고 말하지 않는다
    assert ot["label"] == "확인 안 됨" and ot["note"] == "Approved mission profile not read yet"
    assert (ot["rows"][0]["ref"], ot["rows"][0]["seen"]) == (None, 3.0)
    ot = second["mismatch"]["ot"]                                      # 읽었는데 없다
    assert ot["label"] == "확인 안 됨" and ot["note"] == "No approved mission profile in the DB"
    app.ivv_ledger_read = lambda approved: (LEDGER_DT, LEDGER_PROFILE)
    app.ivv_ledger_cache.clear()
    assert asyncio.run(polls())[1]["mismatch"]["ot"]["label"] == "불일치"


def test_run_refuses_over_a_stale_marker_with_dead_pid(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "IVV_RUNNER", tmp_path / "run.py")
    started = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: started.append(a))
    server.bundle.write_active(app.runtime, {"test": "T-0116", "run": "x", "pid": DEAD_PID})
    resp = asyncio.run(app.ivv_run(Req({"test": "T-0117"})))
    assert resp.status == 409 and started == []
    assert json.loads(resp.text)["error"] == STALE_SENTENCE.format(test="T-0116")


def test_run_refuses_over_an_empty_marker_naming_unknown(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "IVV_RUNNER", tmp_path / "run.py")
    (app.runtime / "ivv").mkdir(parents=True)
    (app.runtime / "ivv" / "active.json").write_text("", encoding="utf-8")
    resp = asyncio.run(app.ivv_run(Req({"test": "T-0117"})))
    assert resp.status == 409 and json.loads(resp.text)["error"] == STALE_SENTENCE.format(test="unknown")


def test_run_says_another_test_runs_for_a_live_marker(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "IVV_RUNNER", tmp_path / "run.py")
    server.bundle.write_active(app.runtime, {"test": "T-0116", "run": "x", "pid": os.getpid()})
    resp = asyncio.run(app.ivv_run(Req({"test": "T-0117"})))
    assert resp.status == 409 and json.loads(resp.text)["error"] == "Another judgment test is running"


def test_state_with_stale_marker_is_never_live(tmp_path):
    app = ivv_app(tmp_path)
    app.hub.run_dir = app.hub.results / "now"
    app.hub.link = SimpleNamespace(tm_log=[], command_chains=lambda: [], now=5.0)
    server.bundle.write_active(app.runtime, {"test": "T-0116", "run": "now", "pid": DEAD_PID,
                                             "aos_sim": 1.0, "los_sim": 2.0, "tm_on_sim": 1.0})
    body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0116"}))).text)
    assert body["source"] != "live" and body["active"] is False
    assert body["message"] == STALE_SENTENCE.format(test="T-0116")


def test_run_reaps_its_own_runner_before_looking_at_the_marker(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "IVV_RUNNER", tmp_path / "run.py")
    order = []

    class Proc:
        def poll(self):
            order.append("poll")
            return 0

    real = server.bundle.marker_status
    monkeypatch.setattr(server.bundle, "marker_status", lambda rt: order.append("marker") or real(rt))
    app.ivv_proc = Proc()
    asyncio.run(app.ivv_run(Req({"test": "T-0117"})))
    assert order[:2] == ["poll", "marker"]


def test_read_settings_write_failure_is_500_and_leaves_no_temp(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    monkeypatch.setattr(server, "run_cmd", lambda argv: (0, "1.0\n"))
    real = os.replace
    monkeypatch.setattr(server.os, "replace", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    resp = asyncio.run(app.ivv_read_settings(Req()))
    monkeypatch.setattr(server.os, "replace", real)
    assert resp.status == 500 and json.loads(resp.text) == {"error": "Could not save the settings record"}
    assert list((app.runtime / "ivv").iterdir()) == []


# ---------------------------------------------------------------- 끝난 실행기(좀비)는 도는 시험이 아니다

def _marker_poll_order(app, monkeypatch):
    order = []

    class Proc:
        def poll(self):
            order.append("poll")
            return 0

    real = server.bundle.marker_status
    monkeypatch.setattr(server.bundle, "marker_status", lambda rt: order.append("marker") or real(rt))
    app.ivv_proc = Proc()
    return order


def test_state_reaps_its_own_runner_before_looking_at_the_marker(tmp_path, monkeypatch):
    app = ivv_app(tmp_path)
    order = _marker_poll_order(app, monkeypatch)
    asyncio.run(app.ivv_state(Req({}, {"test": "T-0117"})))
    assert order[:2] == ["poll", "marker"]


def test_skip_reaps_its_own_runner_before_looking_at_the_marker(tmp_path, monkeypatch):
    app, _ = skip_app(tmp_path, 1000.0)
    order = _marker_poll_order(app, monkeypatch)
    asyncio.run(app.space_skip(FakeRequest({})))
    assert order[:2] == ["poll", "marker"]


def test_a_finished_runner_zombie_shows_the_bias_warning_not_a_live_test(tmp_path):
    import subprocess
    app = ivv_app(tmp_path)
    app.hub.run_dir = app.hub.results / "now"
    app.hub.link = SimpleNamespace(tm_log=[], command_chains=lambda: [], now=5.0)
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        os.waitid(os.P_PID, p.pid, os.WEXITED | os.WNOWAIT)     # 좀비
        app.ivv_proc = p
        server.bundle.write_active(app.runtime, {"test": "T-0117", "run": "now", "pid": p.pid, "bias_uncleared": True,
                                                 "aos_sim": 1.0, "los_sim": 2.0, "tm_on_sim": 1.0})
        body = json.loads(asyncio.run(app.ivv_state(Req({}, {"test": "T-0117"}))).text)
        assert body["active"] is False and body["message"] == STALE_SENTENCE.format(test="T-0117")
    finally:
        p.wait()


def test_a_finished_runner_zombie_does_not_block_the_next_pass_skip(tmp_path):
    import subprocess
    skip, sc = skip_app(tmp_path, 1000.0)
    q = subprocess.Popen([sys.executable, "-c", "pass"])
    try:
        os.waitid(os.P_PID, q.pid, os.WEXITED | os.WNOWAIT)     # 새 좀비: 아직 아무도 거두지 않았다
        server.bundle.write_active(skip.runtime, {"test": "T-0117", "run": "now", "pid": q.pid, "bias_uncleared": True})
        skip.ivv_proc = q
        resp = asyncio.run(skip.space_skip(FakeRequest({})))
        assert resp.status == 200 and json.loads(resp.text)["ok"] is True
        assert json.loads((tmp_path / "scenario.json").read_text())["epoch"] < sc["epoch"]
    finally:
        q.wait()


def test_skip_is_refused_while_the_console_own_runner_still_runs(tmp_path):
    skip, sc = skip_app(tmp_path, 1000.0)
    skip.ivv_proc = FakeProc(True)                              # 진행 표시를 쓰기 전의 틈
    resp = asyncio.run(skip.space_skip(FakeRequest({})))
    assert resp.status == 409
    assert json.loads(resp.text) == {"ok": False, "error": "Cannot skip to the next pass while a judgment test is running"}
    assert json.loads((tmp_path / "scenario.json").read_text())["epoch"] == sc["epoch"]


def test_status_and_start_precheck_run_docker_and_tc_off_the_event_loop(tmp_path, monkeypatch):
    import threading
    seen = []

    def fake_run_cmd(argv, timeout=10):
        if argv[0] in ("docker", "tc"):
            seen.append(threading.current_thread())
        if argv[0] == "docker":
            return 0, "jn-gsw\tUp 1 hour\njn-mcs\tUp 1 hour"
        if argv[0] != "tc":
            return 1, ""   # pgrep: 도는 시뮬레이션 없음
        return 0, "Redirect to device " + ("vh1" if argv[4] == "tap1" else "vh2" if argv[4] == "tap2" else
                                           "tap1" if argv[4] == "vh1" else "tap2")

    monkeypatch.setattr(server, "run_cmd", fake_run_cmd)
    monkeypatch.setattr(server, "SIM_START_WAIT_S", 0.05)
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: LiveProc())
    app = make_app(tmp_path)
    app.model = SimpleNamespace(bindings=NODES, label=LABELS.get)
    app.sim_ui = lambda: None
    app.hub = SimpleNamespace(latest=lambda: None, last_record_wall=0, traffic=SimpleNamespace(nodes={}),
                              next_id=1, drop_counts={}, latest_t=0.0)
    app.loop_state, app.flow_results, app.sim_limit = {}, {}, None
    loop_thread = []

    async def go():
        loop_thread.append(threading.current_thread())
        await app.status(None)
        await app.sim_ctl(FakeRequest({"ui": "Qtenv"}))

    asyncio.run(go())
    assert seen and loop_thread[0] not in seen


# ---------------------------------------------------------------- 최종 검토 수정(F2·F4·F7)

def test_banner_commands_carry_no_flow_codes_on_screen():
    """F2: 화면에 가는 빠른 명령 설명에는 정책 흐름 번호가 없고, 번호는 flows에 있다. 명령 글자는 그대로."""
    import re
    code = re.compile(r"(?<![A-Za-z0-9])[FNOSC][0-9]{1,2}[a-e]?(?![A-Za-z0-9])")
    banner = server.load_module(REPO / "live_ot" / "tools" / "node_banner.py", "node_banner_fw")
    _, _, bindings = banner._load()
    seen = 0
    for node in bindings:
        raw = banner.commands(node)
        shown = server.netcmds.screen_commands(raw)
        assert [c["cmd"] for c in shown] == [c["cmd"] for c in raw]
        for r, c in zip(raw, shown):
            assert not code.search(c["why"]), (node, c["why"])
            assert c["flows"] == code.findall(r["why"])
            seen += bool(c["flows"])
    assert seen > 10
    row = server.netcmds.screen_commands([{"cmd": "x", "why": "관제가 위성에 직접(막혀야 함, N11)", "kind": "flow"}])[0]
    assert row["why"] == "관제가 위성에 직접(막혀야 함)" and row["flows"] == ["N11"]
    row = server.netcmds.screen_commands([{"cmd": "x", "why": "관제망 → 우주 링크, O7)", "kind": "flow"}])[0]
    assert row["why"] == "관제망 → 우주 링크)" and row["flows"] == ["O7"]
    row = server.netcmds.screen_commands([{"cmd": "x", "why": "F0a → dev-api", "kind": "flow"}])[0]
    assert row["why"] == "→ dev-api" and row["flows"] == ["F0a"]


def test_sim_start_twice_at_once_launches_once(tmp_path, monkeypatch):
    """F4: 거의 동시에 두 번 눌러도 시뮬레이션은 한 번만 뜬다."""
    app = make_sim_app(tmp_path, monkeypatch, UP, WIRED)
    started = []
    monkeypatch.setattr(server.subprocess, "Popen", lambda *a, **k: started.append(a) or LiveProc())

    async def go():
        return await asyncio.gather(app.sim_ctl(FakeRequest({"ui": "Qtenv"})), app.sim_ctl(FakeRequest({"ui": "Qtenv"})))

    resps = asyncio.run(go())
    assert sorted(r.status for r in resps) == [200, 409]
    bad = next(r for r in resps if r.status == 409)
    assert json.loads(bad.body) == {"error": "Already starting"}
    assert len(started) == 1
    assert not app.sim_starting   # 끝나면 풀린다


def test_sim_block_reason_names_at_most_three_labels(tmp_path, monkeypatch):
    """F7: 꺼진 컨테이너가 많아도 세 개만 부르고 나머지는 개수로."""
    app = make_sim_app(tmp_path, monkeypatch, {}, WIRED)
    names = {f"n{i}": {"tap": f"t{i}", "veth_host": f"v{i}"} for i in range(25)}
    app.model = SimpleNamespace(bindings=names, label=lambda n: n.upper())
    msg = app.sim_block_reason({})
    assert msg.startswith("Cannot start: these containers are stopped: N0, N1, N2 and 22 more. ")
    two = {k: names[k] for k in ("n0", "n1")}
    app.model = SimpleNamespace(bindings=two, label=lambda n: n.upper())
    assert app.sim_block_reason({}).startswith("Cannot start: these containers are stopped: N0, N1.")


def test_sim_block_reason_when_docker_unreadable(tmp_path, monkeypatch):
    """F7: docker 조회가 실패하면 컨테이너가 꺼졌다고 하지 않고 docker를 확인하라고 한다."""
    app = make_sim_app(tmp_path, monkeypatch, UP, WIRED)
    monkeypatch.undo()
    monkeypatch.setattr(server, "run_cmd", lambda argv, timeout=10: (1, "daemon down"))
    assert server.docker_states() is None
    assert app.sim_block_reason(None) == "Cannot start: could not read the container states from docker. Check that docker is running, then start again."


# ---------------------------------------------------------------- 작업 미리보기(--dev)

def test_dev_mode_adds_the_reload_script_to_the_page_and_only_then(tmp_path):
    app = make_app(tmp_path)
    plain = asyncio.run(app.index(FakeRequest({})))
    assert isinstance(plain, server.web.FileResponse), "평소에는 파일을 그대로 낸다"
    app.dev = True
    resp = asyncio.run(app.index(FakeRequest({})))
    tag = '<script type="module" src="/static/dev_reload.js"></script>'
    assert resp.content_type == "text/html" and resp.text.count(tag) == 1
    assert resp.text.index(tag) < resp.text.index("</body>") and resp.text.index("/static/app.js") < resp.text.index(tag)


def test_the_static_stamp_changes_when_a_screen_file_changes_or_disappears(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.js").write_text("1")
    (tmp_path / "sub" / "b.css").write_text("1")
    first = server.static_stamp(tmp_path)
    assert server.static_stamp(tmp_path) == first
    os.utime(tmp_path / "sub" / "b.css", ns=(1, 2_000_000_000_000_000_000))
    second = server.static_stamp(tmp_path)
    assert second != first
    (tmp_path / "a.js").unlink()
    assert server.static_stamp(tmp_path) != second


def test_the_token_can_come_from_the_environment_but_the_option_wins():
    assert server.pick_token("abc", {"CONSOLE_TOKEN": "env"}) == "abc"
    assert server.pick_token(None, {"CONSOLE_TOKEN": "env"}) == "env"
    made = server.pick_token(None, {})
    assert len(made) >= 20 and made != server.pick_token(None, {}), "주지 않으면 실행할 때마다 새로 만든다"

"""우주 구간 시험(Docker 없이 INET 안에서): 궤도·조향 안테나·지구 가림·S밴드 링크.

model/test/space의 시험망(FEP 역할 — 지상국 ~ S밴드 ~ 위성 탑재체 — 위성 본체 역할)을 Cmdenv로 돌린다.
- Track: 이상 추적이면 고도 5° 이상인 동안(약 83–663 s)만, 그리고 끊김 없이 비컨을 받는다
- Bias: 방위 15° 오차면 최고 고도 부근(실제 지향 오차가 빔 안으로 줄어드는 때)에만 잠깐 받는다
- Stow: 천정 고정이면 하나도 못 받는다
- Burst: 1 ms 간격 몰아 보내기도 잃지 않는다
- 파이썬 궤도 식(ot_sim.py)과 C++ 궤도 식(OrbitMath.h)이 같은 앙각을 낸다
- Frag·FragRecede: IP 조각(1,500 B + 338 B를 연달아)도 위성이 다가올 때·멀어질 때 모두 지나고, 방화벽은 첫 조각으로 판정한다
- WallStart: 벽시계 궤도는 실행을 시작할 때 runStartTime부터 돌고, 컨테이너용 scenario.json의 epoch를 고쳐 쓴다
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
    """구성 하나를 돌려 스칼라 찾기 함수, FEP 수신 시각들, 표준 출력을 돌려준다. extra는 따옴표로 감싸 명령줄에 붙인다."""
    p = run_cmdenv(TEST, "-c", config, f"--result-dir={out}", *(f"'{a}'" for a in extra), timeout=600)
    scalar = scalar_reader((out / f"{config}-#0.sca").read_text(), "SpaceLinkTest")
    vec_file = out / f"{config}-#0.vec"
    vec = vec_file.read_text() if vec_file.exists() else ""   # 받은 패킷이 없으면 벡터 파일이 생기지 않는다
    # fep.app[1](UdpSink) 수신 벡터의 시각들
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
    assert len(t) > 560, len(t)                      # 약 580 s 동안 1초마다
    assert 75 <= t[0] <= 95 and 650 <= t[-1] <= 670, (t[0], t[-1])
    # 지평선 근처(하향 SNR 약 8.6 dB)에서는 비트 오류로 비컨이 가끔 빠진다. 높이 뜬 동안에는 끊김이 없다
    gaps = [(a, b) for a, b in zip(t, t[1:]) if b - a > 1.5]
    assert len(gaps) <= 5, gaps
    assert all(a < t[0] + 60 or a > t[-1] - 60 for a, _ in gaps), gaps
    assert r["scalar"]("obc.app[1]", "packetReceived:count") > 280   # 상향 TC
    assert r["scalar"]("gs.mount", "pointingError:max") < 1.0
    assert r["scalar"]("sat.orbit", "satElevation:max") == pytest.approx(64.26, abs=0.1)


def test_pointing_bias_only_near_peak(results):
    t = results["Bias"]["times"]
    assert 0 < len(t) < 80, len(t)
    assert all(330 <= x <= 410 for x in t), (t[0], t[-1])   # 최고 고도(370 s) 부근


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
    """ot_sim.orbit_azel(파이썬)와 DtOrbitMobility(C++)의 최고 고도·시각이 같다."""
    ot = load_ot_sim()
    sc = {"epoch": 0, "site": {"latitude_deg": 34.43, "longitude_deg": 127.53},
          "orbit": {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}}
    els = [(ot.orbit_azel(sc, t)[1], t) for t in range(0, 720)]
    peak, at = max(els)
    assert peak == pytest.approx(results["Track"]["scalar"]("sat.orbit", "satElevation:max"), abs=0.05)
    assert 360 <= at <= 380


def test_large_frames_cross_space_link(results):
    """NOS3 cFS 텔레메트리 크기(약 1,500 B 프레임)도 지난다. INET 기본 최대 전송 시간(10 ms)이면 시뮬레이션이 멈춘다."""
    r = results["Large"]["scalar"]
    assert r("obc.app[1]", "packetReceived:count") >= 25      # 200–260 s, 2초마다 1,400 B TC
    assert r("fep.app[1]", "packetReceived:count") >= 55      # 1초마다 1,400 B 비컨


def test_wall_clock_starts_when_run_starts(tmp_path):
    """Qtenv를 띄워 두고 한참 뒤에 ▶▶를 눌러도 패스가 지나가 버리지 않는다(2026-11-11 실제로 겪음).
    epoch가 10시간 전인 scenario.json으로 시작해도, 궤도는 실행 시작 때 runStartTime(200 s)부터 돌고
    scenario.json의 epoch·epoch_utc만 그에 맞게 바뀐다(컨테이너 FDS가 같은 시계를 쓰게)."""
    orbit = {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}
    site = {"name": "시험", "latitude_deg": 34.43, "longitude_deg": 127.53}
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
    assert "궤도 시각 200 s부터" in r["stdout"]
    # 시뮬레이션 3 s 동안 위성은 200 s 무렵 자리에 있다(10시간 전 epoch 그대로면 지평선 아래)
    ot = load_ot_sim()
    el = r["scalar"]("sat.orbit", "satElevation:max")
    expect = ot.orbit_azel({"epoch": 0, "site": site, "orbit": orbit}, 200 + (t1 - t0))[1]
    assert el == pytest.approx(expect, abs=2.0), (el, expect)
    assert el > 5


@pytest.mark.parametrize("config", ["Frag", "FragRecede"])
def test_fragmented_datagrams_cross_space_link(results, config):
    """NOS3 cFS 텔레메트리 모양(1,790 B → 1,500 B + 338 B 조각이 연달아)도 지난다.
    DtSpaceLinkMac 간격이 없으면 위성이 다가오는 동안(Frag) 앞 조각은 비트 오류, 뒤 조각은 수신 불가로 하나도 못 받았다.
    지상국 방화벽이 둘째 조각에서 UDP 헤더를 읽으려다 멈추던 것(FragRecede)도 막는다."""
    r = results[config]["scalar"]
    sent = r("obc.app[0]", "packetSent:count")
    assert sent > 50
    assert r("fep.app[1]", "packetReceived:count") >= sent - 1          # 마지막 하나는 끝날 때 아직 가는 중일 수 있다
    assert r("gs.wlan[0].mac", "packetDropIncorrectlyReceived:count") == 0
    assert r("sat.wlan[0].mac", "interFrameGapsInserted") > 0
    assert r("gs.acl", "fragmentsAccepted") >= sent - 1
    # 허용하지 않은 포트(9999): 첫 조각은 규칙 없음으로 막혀 기록되고, 둘째 조각은 기록 없이 버린다(주인 없는 조각)
    denied = r("obc.app[2]", "packetSent:count")
    assert denied > 0
    assert r("gs.acl", "dropped") == denied
    assert r("gs.acl", "orphanFragmentsDropped") == denied


def test_orbit_follows_epoch_moved_while_running(tmp_path):
    """'다음 교신으로'(tools/space/pass_skip.py)가 실행 중에 scenario.json의 epoch를 옮기면 INET 궤도가 1–2 s 안에 따라간다.
    시뮬레이션 시각 0의 벽시계(clock0_unix)는 실행 시작 때 한 번 쓰고 그대로 둔다."""
    import os
    import subprocess
    from toolchain import cmdenv_command
    orbit = {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}
    site = {"name": "시험", "latitude_deg": 34.43, "longitude_deg": 127.53}
    sc = tmp_path / "scenario.json"
    sc.write_text(json.dumps({"epoch": time.time() - 36000, "epoch_utc": "stale", "site": site, "orbit": orbit,
                              "horizon_mask_deg": 5}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    cmd = cmdenv_command(TEST, "-c", "WallJump", f"--result-dir={tmp_path}", f"'--**.orbit.scenarioFile=\"{sc}\"'")
    p = subprocess.Popen(["bash", "-c", cmd], cwd=TEST, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    started = {}
    deadline = time.time() + 120
    while time.time() < deadline and "clock0_unix" not in started:   # 실행을 시작하면 INET이 clock0_unix를 쓴다
        time.sleep(0.2)
        started = json.loads(sc.read_text(encoding="utf-8"))
    assert "clock0_unix" in started, "실행 시작 때 clock0_unix를 쓰지 않았다"
    moved = dict(started, epoch=started["epoch"] - 1000)           # 궤도 시각 1000 s 앞으로: 위성이 지평선 아래로
    tmp = tmp_path / "scenario.json.new"
    tmp.write_text(json.dumps(moved, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, sc)
    out, _ = p.communicate(timeout=120)
    assert p.returncode == 0, out[-2000:]
    assert "궤도 시각을 1000 s 옮김" in out
    final = json.loads(sc.read_text(encoding="utf-8"))
    assert final["epoch"] == pytest.approx(moved["epoch"]) and final["clock0_unix"] == pytest.approx(started["clock0_unix"])
    scalar = scalar_reader((tmp_path / "WallJump-#0.sca").read_text(), "SpaceLinkTest")
    assert scalar("sat.orbit", "satElevation:max") > 5        # 옮기기 전: 200 s 무렵 떠 있다
    assert scalar("sat.orbit", "satElevation:min") < 0        # 옮긴 뒤: 1200 s 무렵 지평선 아래

"""'다음 교신으로': 교신이 없는 동안 궤도 시각을 다음 교신 직전으로 옮긴다(실험 관리 영역의 조작). docker·OMNeT++ 없이 돈다."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pass_skip", REPO / "tools" / "space" / "pass_skip.py")
pass_skip = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pass_skip)
ot_sim = pass_skip.ot_sim

NOW = 1795454010.0
ORBIT = {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12}
SITE = {"name": "Ground station", "latitude_deg": 34.43, "longitude_deg": 127.53}


def sc_at(tt_now: float) -> dict:
    """지금(NOW)의 시나리오 시각이 tt_now인 시나리오. 첫 패스는 약 90–670 s다."""
    return {"epoch": NOW - tt_now, "epoch_utc": "x", "site": SITE, "orbit": ORBIT, "horizon_mask_deg": 5,
            "clock0_unix": NOW - tt_now}


def elevation(sc: dict, wall: float) -> float:
    return ot_sim.orbit_azel(sc, wall - sc["epoch"])[1]


def test_skip_puts_next_rise_lead_seconds_ahead():
    sc = sc_at(1000.0)                       # 첫 패스가 지난 뒤(교신 없음)
    plan = pass_skip.plan_skip(sc, NOW, lead=90.0)
    assert plan["ok"] and plan["skipped_s"] > 600
    moved = dict(sc, epoch=plan["epoch"])
    assert elevation(moved, NOW) < 5                          # 아직 지평선 차폐각 아래
    assert abs(elevation(moved, NOW + 90.0) - 5) < 0.3        # 90 s 뒤 차폐각을 넘는다
    assert plan["epoch"] == pytest.approx(sc["epoch"] - plan["skipped_s"])


def test_skip_goes_past_low_passes():
    """최고 앙각이 낮은 교신은 건너뛴다. NOS3 텔레메트리는 8°를 넘어야 켜므로 그런 교신으로 옮겨 봐야 쓸 수 없다
    (2026-11-25 화면: 다음 교신 최고 6.4°)."""
    mask = 5
    for tt in range(700, 400000, 300):                 # 다음 교신이 낮은 때를 찾는다
        sc = sc_at(float(tt))
        rise = pass_skip.next_rise(sc, float(tt), mask) if elevation(sc, NOW) < mask else None
        if rise and pass_skip.pass_peak(sc, rise, mask)[0] < pass_skip.MIN_PEAK_EL:
            break
    else:
        pytest.fail("다음 교신이 낮은 때를 찾지 못했다")
    plan = pass_skip.plan_skip(sc, NOW)
    moved = dict(sc, epoch=plan["epoch"])
    rise_moved = NOW + plan["aos_in_s"] - moved["epoch"]
    assert plan["ok"] and pass_skip.pass_peak(moved, rise_moved, mask)[0] >= pass_skip.MIN_PEAK_EL


def test_refuses_when_the_running_simulation_cannot_follow():
    """clock0_unix가 없으면 지금 도는 INET이 예전 모델이다(실행 중 epoch를 받아들이지 못한다). 옮기면 컨테이너·NOS3만
    옮겨 가 시뮬레이션과 어긋나므로 옮기지 않는다."""
    sc = sc_at(1000.0)
    del sc["clock0_unix"]
    plan = pass_skip.plan_skip(sc, NOW)
    assert not plan["ok"] and "다시 빌드" in plan["reason"]


def test_refuses_during_a_pass():
    plan = pass_skip.plan_skip(sc_at(300.0), NOW)
    assert not plan["ok"] and "교신 중" in plan["reason"]


def test_refuses_when_the_next_pass_is_close():
    plan = pass_skip.plan_skip(sc_at(30.0), NOW, lead=90.0)   # 약 60 s 뒤에 뜬다
    assert not plan["ok"] and "곧" in plan["reason"]


def test_apply_changes_only_the_orbit_clock_and_records_the_jump(tmp_path):
    path = tmp_path / "scenario.json"
    sc = sc_at(1000.0)
    path.write_text(json.dumps(sc, ensure_ascii=False))
    first = pass_skip.apply_skip(path, now=NOW)
    second_now = NOW + 2000.0
    saved = json.loads(path.read_text())
    assert first["ok"] and saved["epoch"] == pytest.approx(first["epoch"])
    assert saved["epoch_utc"] != "x" and saved["clock0_unix"] == sc["clock0_unix"]   # 시뮬레이션 시각 기준은 그대로
    assert saved["site"] == SITE and saved["orbit"] == ORBIT
    assert saved["jumps"] == [{"at_unix": NOW, "skipped_s": pytest.approx(first["skipped_s"]),
                               "epoch_before": sc["epoch"], "epoch_after": pytest.approx(first["epoch"])}]
    pass_skip.apply_skip(path, now=second_now)
    assert len(json.loads(path.read_text())["jumps"]) == 2


def test_apply_leaves_the_file_alone_when_refused(tmp_path):
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(sc_at(300.0)))
    before = path.read_text()
    assert not pass_skip.apply_skip(path, now=NOW)["ok"]
    assert path.read_text() == before


def test_cli_exit_codes(tmp_path):
    import time
    path = tmp_path / "scenario.json"
    path.write_text(json.dumps(dict(sc_at(300.0), epoch=time.time() - 300.0)))   # 명령줄은 지금 벽시계를 쓴다: 지금 교신 중
    run = lambda p: subprocess.run([sys.executable, str(REPO / "tools/space/pass_skip.py"), str(p)],
                                   capture_output=True, text=True)
    refused = run(path)
    assert refused.returncode == 1 and "교신 중" in refused.stdout
    assert run(tmp_path / "없음.json").returncode == 2

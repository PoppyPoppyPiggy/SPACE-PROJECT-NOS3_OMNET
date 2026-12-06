"""웹 콘솔 우주 구간 상태(console/space.py) 시험: 컨테이너 FDS와 같은 궤도 식으로 패스를 찾는다."""
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import space  # noqa: E402

spec = importlib.util.spec_from_file_location("ot_sim", REPO / "live_ot" / "services" / "ot_sim.py")
ot_sim = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ot_sim)

SC = {"epoch": 1_000_000.0, "site": {"name": "Ground station", "latitude_deg": 34.43, "longitude_deg": 127.53},
      "orbit": {"altitude_km": 550, "inclination_deg": 97.6, "raan_deg": 137, "arg_latitude0_deg": 12},
      "horizon_mask_deg": 5}


def test_pass_edges_match_fds_next_aos():
    # FDS next_aos(10 s 간격)와 콘솔 패스 시작(이분법)이 10 s 안에서 같다
    aos_fds, _ = ot_sim.next_aos(SC, 0.0, 5)
    first = space.passes(ot_sim.orbit_azel, SC, 0.0, 3 * 3600, 5)[0]
    assert abs(first["aos"] - aos_fds) <= 10
    assert first["los"] > first["aos"] and first["max_el"] >= 5
    # 끝점에서 앙각이 정말 mask를 지난다
    assert abs(ot_sim.orbit_azel(SC, first["aos"])[1] - 5) < 0.1
    assert abs(ot_sim.orbit_azel(SC, first["los"])[1] - 5) < 0.1


def test_state_relative_times_and_current_pass():
    p = space.passes(ot_sim.orbit_azel, SC, 0.0, 3 * 3600, 5)[0]
    mid = (p["aos"] + p["los"]) / 2
    st = space.state(ot_sim.orbit_azel, SC, SC["epoch"] + mid,
                     nos3={"offset": 0.03, "delta": 0.38, "epoch": SC["epoch"]}, follow=True)
    assert st["visible"] and st["pass"] is not None
    assert st["pass"]["aos"] < 0 < st["pass"]["los"]                  # 지금 기준 상대 초
    assert st["next"] is None or st["next"]["aos"] > st["pass"]["los"]
    assert st["track"][0][0] == -space.BEFORE_S and st["track"][-1][0] == space.AFTER_S
    assert st["nos3"] == {"offset": 0.03, "delta": 0.38, "follow": True, "synced_epoch": True}


def test_state_before_pass_has_next():
    p = space.passes(ot_sim.orbit_azel, SC, 0.0, 3 * 3600, 5)[0]
    st = space.state(ot_sim.orbit_azel, SC, SC["epoch"] + p["aos"] - 120)
    assert not st["visible"] and st["pass"] is None
    assert 119 <= st["next"]["aos"] <= 121 and "nos3" not in st


def test_gps_vs_twin_distance_at_the_same_moment():
    # 궤도 시각 = 시뮬레이션 시각 + 실행 시작 궤도 시각(run_start). 같은 순간의 트윈 직하점과 GPS 위치를 견준다
    trail = [[t, *ot_sim.subpoint(SC, t + 200.0)] for t in (10.0, 20.0, 30.0)]
    same = space.gps_vs_twin(trail, SC, ot_sim.subpoint, run_start=200.0)
    assert same["n"] == 3 and same["median_km"] == 0.0 and same["last_km"] == 0.0
    north = [[t, lat + 1.0, lon] for t, lat, lon in trail]                # 위도 1° ≈ 111 km
    assert 110 < space.gps_vs_twin(north, SC, ot_sim.subpoint, 200.0)["median_km"] < 112
    assert space.gps_vs_twin([], SC, ot_sim.subpoint, 200.0) is None


def test_run_start_is_read_from_the_sim_log(tmp_path):
    (tmp_path / "sim.log").write_text("Setting up Qtenv...\n"
                                      "DtOrbitMobility: 실행 시작 — 궤도 시각 200 s부터(epoch 2026-11-19T02:20:42Z)\n",
                                      encoding="utf-8")
    assert space.run_start(tmp_path) == 200.0
    (tmp_path / "sim.log").write_text("Setting up Qtenv...\n", encoding="utf-8")   # 아직 ▶▶ 전
    assert space.run_start(tmp_path) is None
    assert space.run_start(tmp_path / "없는 폴더") is None


def test_follow_running_rejects_reused_pid(tmp_path):
    pf = tmp_path / "follow.pid"
    pf.write_text("1\n")                         # PID 1은 nos3.sh follow가 아니다
    assert not space.follow_running(pf)
    assert not space.follow_running(tmp_path / "none.pid")


def test_scenario_time_follows_orbit_time_jumps():
    """'다음 교신으로'로 실행 중 epoch를 옮긴 뒤에도, 시뮬레이션 시각 → 궤도 시각이 그때그때의 epoch로 맞다."""
    clock0, before, after = 1000.0, 900.0, 900.0 - 3000.0      # 1100 s(벽시계)에 궤도 시각을 3000 s 옮겼다
    sc = {"epoch": after, "clock0_unix": clock0,
          "jumps": [{"at_unix": 1100.0, "skipped_s": 3000.0, "epoch_before": before, "epoch_after": after}]}
    assert space.scenario_time_at(sc, 0.0, 50.0) == 1050.0 - before     # 옮기기 전: 옛 epoch
    assert space.scenario_time_at(sc, 0.0, 150.0) == 1150.0 - after     # 옮긴 뒤: 새 epoch
    old = {"epoch": 500.0}                                              # 예전 실행(clock0·jumps 없음)
    assert space.scenario_time_at(old, 200.0, 30.0) == 230.0


def _gap_pass(min_gap_s):
    """앞 교신과 min_gap_s 넘게 떨어진 교신 하나: (앞 교신, 그 교신)."""
    ps = space.passes(ot_sim.orbit_azel, SC, 0.0, 48 * 3600, 5)
    for a, b in zip(ps, ps[1:]):
        if b["aos"] - a["los"] > min_gap_s:
            return a, b
    raise AssertionError("48시간 안에 그런 교신 간격이 없다")


def test_far_track_when_next_pass_starts_after_the_near_window():
    _, b = _gap_pass(space.NEAR_S + 600)
    now_tt = b["aos"] - (space.NEAR_S + 300)        # 다음 교신이 2시간 30분 밖, 3시간 안
    st = space.state(ot_sim.orbit_azel, SC, SC["epoch"] + now_tt)
    nxt = st["next"]
    assert nxt is not None and nxt["los"] > space.NEAR_S
    ft = st["far_track"]
    assert abs(ft[0][0] - (nxt["aos"] - space.FAR_PAD_S)) <= space.FAR_TRACK_STEP_S
    assert abs(ft[-1][0] - (nxt["los"] + space.FAR_PAD_S)) <= space.FAR_TRACK_STEP_S
    assert all(q[0] - p[0] == space.FAR_TRACK_STEP_S for p, q in zip(ft, ft[1:]))
    t, e = ft[len(ft) // 2]
    assert abs(e - ot_sim.orbit_azel(SC, now_tt + t)[1]) < 0.1


def test_far_track_follows_next_far_beyond_three_hours():
    _, b = _gap_pass(space.AFTER_S + 3600)
    st = space.state(ot_sim.orbit_azel, SC, SC["epoch"] + b["aos"] - (space.AFTER_S + 1800))
    assert st["next"] is None and "next_far" in st
    assert abs(st["far_track"][0][0] - (st["next_far"]["aos"] - space.FAR_PAD_S)) <= space.FAR_TRACK_STEP_S


def test_no_far_track_when_next_pass_is_inside_the_near_window():
    p = space.passes(ot_sim.orbit_azel, SC, 0.0, 3 * 3600, 5)[0]
    st = space.state(ot_sim.orbit_azel, SC, SC["epoch"] + p["aos"] - 120)
    assert "far_track" not in st


def test_next_far_is_found_during_a_pass_with_nothing_after_it():
    a, _ = _gap_pass(space.AFTER_S + 3600)
    st = space.state(ot_sim.orbit_azel, SC, SC["epoch"] + (a["aos"] + a["los"]) / 2)
    assert st["pass"] is not None and st["next"] is None
    assert "next_far" in st and "far_track" in st


def test_no_far_track_when_no_pass_within_36_hours():
    polar = dict(SC, site={"name": "극점", "latitude_deg": 89.0, "longitude_deg": 0.0},
                 orbit=dict(SC["orbit"], inclination_deg=10.0))
    st = space.state(ot_sim.orbit_azel, polar, polar["epoch"])
    assert st["next"] is None and "next_far" not in st and "far_track" not in st


def test_site_label_prefers_the_current_space_yaml_over_the_runs_copy():
    """실행을 시작할 때 만든 scenario.json에는 그때의 이름이 남는다. 화면 이름은 원본(space.yaml)을 따른다."""
    sc = {"site": {"name": "옛 이름 지상국", "latitude_deg": 34.43, "longitude_deg": 127.53}}
    assert space.site_label({"site": {"name": "Ground station (assumed location)"}}, sc) == "Ground station (assumed location)"
    for cfg in (None, {}, {"site": {}}, {"site": {"name": "  "}}, {"site": "x"}):
        assert space.site_label(cfg, sc) == "옛 이름 지상국"
    assert space.site_label(None, {"site": {}}) == ""

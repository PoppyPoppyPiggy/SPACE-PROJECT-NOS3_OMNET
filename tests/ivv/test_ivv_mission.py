"""Mission performance indicators: computing attitude error and file reception, and the verdict against the operational requirement."""
import math

import pytest

from pathlib import Path

from ivv import judge, mission, testdef

REPO = Path(__file__).resolve().parents[2]

S = math.sin(math.radians(15))   # half angle of a 30° rotation
C = math.cos(math.radians(15))


def test_rotation_angle_between_quaternions():
    assert mission.rotation_deg([0, 0, 0, 1], [0, 0, 0, 1]) == pytest.approx(0.0, abs=1e-9)
    assert mission.rotation_deg([S, 0, 0, C], [0, 0, 0, 1]) == pytest.approx(30.0)
    assert mission.rotation_deg([-S, 0, 0, -C], [0, 0, 0, 1]) == pytest.approx(30.0), "Opposite sign is the same attitude"
    assert mission.rotation_deg([0.7071068, 0, 0, 0.7071068], [0.7071068, 0, 0, 0.7071068]) == pytest.approx(0.0, abs=1e-3)
    assert mission.rotation_deg([2 * S, 0, 0, 2 * C], [0, 0, 0, 3]) == pytest.approx(30.0), "The norm need not be 1"
    assert mission.rotation_deg([1, 0, 0, 0], [0, 0, 0, 1]) == pytest.approx(180.0)
    with pytest.raises(ValueError):
        mission.rotation_deg([0, 0, 0, 0], [0, 0, 0, 1])


def test_attitude_stats_over_the_window():
    samples = [(t, 1.0) for t in range(0, 100)] + [(t, 8.0) for t in range(100, 130)] + [(t, 2.0) for t in range(130, 200)]
    st = mission.attitude_stats(samples, 50, 199, 5.0)
    assert st["n"] == 150 and st["first"] == 50 and st["last"] == 199
    assert st["max"] == 8.0 and st["max_at"] == 100
    assert st["over_s"] == pytest.approx(30.0), "The interval from a sample above the limit to the next sample is added"
    assert st["tail_mean"] == pytest.approx(2.0)
    assert st["series"][0] == [50, 1.0] and st["series"][-1] == [199, 2.0]


def test_attitude_stats_tail_and_end_of_window():
    samples = [(0, 0.0), (10, 9.0)]
    st = mission.attitude_stats(samples, 0, 60, 5.0, tail_s=5)
    assert st["tail_mean"] == 9.0 and st["over_s"] == 10.0, "The last sample adds only one sample interval (it is not stretched to the end of the window)"
    assert st["complete"] is False, "The record does not reach the end of the window (60 s)"
    assert mission.attitude_stats([(0, 9.0), (10, 0.0)], 0, 60, 5.0)["over_s"] == 10.0
    assert mission.attitude_stats([(0, 9.0), (10, 9.0)], 0, 12, 5.0)["over_s"] == 12.0, "Nothing is added past the end of the window"
    done = mission.attitude_stats([(t, 0.1) for t in range(0, 59)], 0, 60, 5.0)
    assert done["complete"] is True, "If the last sample is within 3 s of the end of the window, the window is fully seen"
    late = mission.attitude_stats([(t, 0.1) for t in range(30, 61)], 0, 60, 5.0)
    assert late["complete"] is False, "If the record starts in the middle of the window, the window is not fully seen"
    holed = mission.attitude_stats([(t, 0.1) for t in list(range(0, 20)) + list(range(40, 61))], 0, 60, 5.0)
    assert holed["complete"] is False, "If samples are more than 10 s apart, the window is not fully seen"
    edge = mission.attitude_stats([(t, 0.1) for t in range(0, 60)] + [(60, 9.0)], 0, 60, 5.0)
    assert edge["over_s"] == 0.0 and edge["max"] == 9.0, "If only the last sample of the window is above the limit, the time above is 0"


def test_a_slew_that_is_still_settling_when_the_window_opens_fails_the_requirement():
    # a manoeuvre after the pointing mode command in which the attitude error falls from 125° by 1° per second and goes below 5° after 120 s
    slew = [(float(t), max(0.3, 125.0 - t)) for t in range(0, 601)]
    early = mission.attitude_stats(slew, 90.0, 600.0, 5.0)                 # window opened before the manoeuvre ends
    assert early["max"] == 35.0 and early["max_at"] == 90.0 and early["over_s"] == 30.0 and early["complete"]
    v = mission.judge_attitude(early, None, True)
    assert (v["label"], v["text"]) == (mission.UNMET, "Attitude error exceeded the requirement 5.0° for 30 s")
    late = mission.attitude_stats(slew, 240.0, 600.0, 5.0)                 # window opened after the manoeuvre ends
    assert late["max"] == 0.3 and late["over_s"] == 0.0
    assert mission.judge_attitude(late, None, True)["label"] == mission.MET


def test_attitude_stats_without_samples():
    st = mission.attitude_stats([(5, 1.0), (300, float("nan"))], 10, 400, 5.0)
    assert st["n"] == 0 and st["max"] is None and st["series"] == [] and st["over_s"] == 0.0 and st["complete"] is False


def test_attitude_series_can_start_before_the_window():
    samples = [(t, 90.0) for t in range(0, 50)] + [(t, 1.0) for t in range(50, 100)]
    st = mission.attitude_stats(samples, 50, 99, 5.0, show0=0)
    assert st["max"] == 1.0 and st["n"] == 50, "Statistics are taken only from samples in the evaluation window"
    assert st["series"][0] == [0, 90.0] and st["series"][-1] == [99, 1.0], "The trend is kept from the start of the pass"


def test_attitude_series_is_bounded_and_keeps_the_peak():
    samples = [(t, 0.5) for t in range(5000)]
    samples[1234] = (1234, 40.0)
    st = mission.attitude_stats(samples, 0, 5000, 5.0)
    assert len(st["series"]) <= mission.SERIES_MAX + 2
    assert [1234, 40.0] in st["series"] and st["series"] == sorted(st["series"])


def test_file_coverage_counts_unique_bytes():
    cov = mission.file_coverage([(0, 100), (100, 100), (50, 100), (300, 50)], 400)
    assert cov == {"size": 400, "received": 250, "pct": 62.5, "segments": 4, "gaps": 2}
    assert mission.file_coverage([(0, 400)], 400)["gaps"] == 0
    assert mission.file_coverage([(390, 100), (0, 0)], 400)["received"] == 10, "Bytes beyond the file size are not counted"
    beyond = mission.file_coverage([(0, 100), (1200, 100)], 1000)
    assert (beyond["received"], beyond["pct"], beyond["gaps"]) == (100, 10.0, 1), \
        "A segment starting beyond the file size is neither subtracted nor added, and the missing tail is counted as a hole"
    timed = [(1.0, 0, 100), (2.0, 1200, 100)]
    assert mission.coverage_series(timed, 1000)[-1][1] == beyond["pct"], "The table value equals the last value of the trend"
    assert mission.file_coverage([], 400) == {"size": 400, "received": 0, "pct": 0.0, "segments": 0, "gaps": 0}
    with pytest.raises(ValueError):
        mission.file_coverage([(0, 1)], 0)


def test_coverage_series_matches_the_final_coverage():
    timed = [(1.0, 0, 100), (2.0, 100, 100), (3.0, 50, 100), (4.0, 300, 50), (5.0, 250, 50), (6.0, 390, 100), (7.0, 0, 0)]
    series = mission.coverage_series(timed, 400)
    assert series == [[1.0, 25.0], [2.0, 50.0], [3.0, 50.0], [4.0, 62.5], [5.0, 75.0], [6.0, 77.5]]
    assert series[-1][1] == mission.file_coverage([(off, n) for _t, off, n in timed], 400)["pct"]
    out_of_order = mission.coverage_series([(2.0, 200, 100), (1.0, 0, 100), (3.0, 100, 100)], 400)
    assert out_of_order == [[1.0, 25.0], [2.0, 50.0], [3.0, 75.0]], "Segments are stacked in order of reception time, and a segment filling a hole is merged with its neighbours"
    many = mission.coverage_series([(float(i), i * 10, 10) for i in range(3000)], 30000)
    assert len(many) <= mission.SERIES_MAX + 1 and many[-1] == [2999.0, 100.0]
    assert mission.coverage_series([], 400) == []


def att(max_deg, over=0.0, n=100, limit=5.0, tail=None, **more):
    return {"w0": 100.0, "w1": 400.0, "limit_deg": limit, "tail_s": 60.0, "n": n, "complete": True,
            "max": max_deg if n else None, "max_at": 200.0 if n else None,
            "tail_mean": (max_deg if tail is None else tail) if n else None,
            "over_s": over, "first": 100.0, "last": 400.0, "series": [], "unsent": [], **more}


def test_judge_attitude_comparison_test():
    v = mission.judge_attitude(att(30.8, over=170.1), att(0.2), False)
    assert v["label"] == judge.IMPACT and v["text"] == "Attitude error exceeded the requirement 5.0° for 170 s"
    assert v["metric"] == {"kind": "attitude", "cmp": 30.8, "base": 0.2, "limit": 5.0, "over_s": 170.1, "tail_mean": 30.8}
    ok = mission.judge_attitude(att(4.5, tail=0.2), att(0.2), False)
    assert ok["label"] == mission.MET and ok["text"] == "Attitude error stayed within the requirement 5.0° in the evaluation window"
    assert ok["metric"]["tail_mean"] == 0.2, "Maximum and mean go into metric, not into the sentence"


def test_judge_attitude_holds_without_a_usable_baseline():
    assert mission.judge_attitude(att(30.0), None, False)["text"] == "The baseline test has no attitude record"
    assert mission.judge_attitude(att(30.0), att(0.0, n=0), False)["label"] == judge.HOLD
    assert mission.judge_attitude(att(30.0), {"pending": True}, False)["label"] == judge.HOLD
    for bad, why in ((att(7.0), "The baseline test did not meet the operational requirement for attitude error"),
                     (att(0.2, complete=False), "The attitude record of the baseline test covers only part of the evaluation window"),
                     (att(0.2, unsent=[3]), "In the baseline test, the attitude task commands could not be sent to the satellite"),
                     (att(140.0, sensor={"t0": 165.0, "n": 200, "valid": 0, "at_start": False}),
                      "Baseline test: The star tracker did not report a valid attitude when the task started"),
                     (att(140.0, sensor={"t0": 165.0, "n": 0, "valid": 0, "at_start": None}),
                      "Baseline test: There is no star tracker report from when the task started, so it cannot be confirmed that attitude control started")):
        v = mission.judge_attitude(att(30.0), bad, False)
        assert v["label"] == judge.HOLD and v["text"] == why, "The reason the baseline test cannot be used is written as it is"
    assert mission.judge_attitude(None, att(0.2), False)["text"] == "Could not read the attitude record"
    assert mission.judge_attitude(att(0.0, n=0), att(0.2), False)["text"] == "No attitude record in the evaluation window"


def test_judge_attitude_holds_when_the_task_was_not_commanded_or_the_record_is_short():
    unsent = mission.judge_attitude(att(160.0, over=300.0, unsent=[4]), att(0.2), False)
    assert unsent["label"] == judge.HOLD and unsent["text"] == "The attitude task commands could not be sent to the satellite"
    assert mission.judge_attitude(att(160.0, unsent=[1]), None, True)["label"] == judge.HOLD, "The task was not carried out in the baseline test either"
    short = mission.judge_attitude(att(0.3, complete=False), att(0.2), False)
    assert short["label"] == judge.HOLD and short["text"] == "The attitude record covers only part of the evaluation window"
    last = mission.judge_attitude(att(9.0, over=0.0), None, True)
    assert last["label"] == mission.UNMET and last["text"] == "Attitude error exceeded the requirement 5.0°", \
        "If only the last sample of the window was above the limit, 'for 0 s' is not written"
    assert mission.judge_attitude(att(30.0, over=20.0, complete=False), att(0.2), False)["label"] == judge.IMPACT, \
        "If the limit was already exceeded, it is exceeded regardless of the rest of the window"


def test_sensor_validity_reads_the_first_report_after_the_task_start():
    reports = [(160.0, 1), (166.0, 0), (167.0, 0), (168.0, 1), (400.0, 1), (401.0, 0), (170.0, "x"), (171.0, True)]
    got = mission.sensor_validity(reports, 165.0, 400.0)
    assert got == {"t0": 165.0, "n": 4, "valid": 2, "at_start": False}, "The first report after the task start (166 s) is 0"
    assert mission.sensor_validity([(166.0, 1), (167.0, 0)], 165.0, 400.0)["at_start"] is True
    # even if the report just before the command is closer, the first report after the command is used: the command reaches the satellite after that
    just_before = [(164.6, 0)] + [(165.6 + k, 1) for k in range(235)]
    assert mission.sensor_validity(just_before, 165.0, 400.0) == {"t0": 165.0, "n": 235, "valid": 235, "at_start": True}
    assert mission.sensor_validity([(164.9, 1), (174.9, 0)], 165.0, 400.0)["at_start"] is False
    assert mission.sensor_validity([(165.0, 0), (165.5, 1)], 165.0, 400.0)["at_start"] is False, "A report at the start time also counts as after"
    assert mission.sensor_validity([(167.0, 1), (166.0, 0)], 165.0, 400.0)["at_start"] is False, "Reports are read in time order"
    assert mission.sensor_validity([(190.0, 0)], 165.0, 400.0) == {"t0": 165.0, "n": 1, "valid": 0, "at_start": None}, \
        "If there is no report within 10 s before or after the start, validity at the start is unknown"
    before = mission.sensor_validity([(156.0, 0), (158.0, 1), (190.0, 0)], 165.0, 400.0)
    assert before == {"t0": 165.0, "n": 1, "valid": 0, "at_start": True}, \
        "If there is no report within 10 s after the start, the last report before the start is used. Only later reports are counted for the window"
    assert mission.sensor_validity([(154.9, 1)], 165.0, 400.0)["at_start"] is None
    assert mission.sensor_validity([(175.1, 1)], 165.0, 400.0)["at_start"] is None
    assert mission.sensor_validity([], 165.0, 400.0)["at_start"] is None
    assert mission.sensor_validity([(166.0, 1)], None, 400.0) == {"t0": None, "n": 0, "valid": 0, "at_start": None}


def test_lost_commands_are_the_ones_that_explain_why_the_task_did_not_run():
    silent, blocked, valid = ({"at_start": None, "n": 0}, {"at_start": False, "n": 200}, {"at_start": True, "n": 200})
    assert mission.lost_commands(silent, 4, (1, 2), {1, 2, 3, 4}) == []
    assert mission.lost_commands(silent, 4, (1, 2), {1, 3, 4}) == [2], "There is no report and the command turning the sensor on did not arrive"
    assert mission.lost_commands(silent, 4, (1, 2), {3}) == [1, 2, 4]
    assert mission.lost_commands(silent, 4, (1, 2), {1, 2, 4}) == [], "The target attitude command (no. 3) is not a command that starts the task"
    for reported in (blocked, valid, {"at_start": None, "n": 30}):
        assert mission.lost_commands(reported, 4, (1, 2), {3, 4}) == [], "If there is a report, the sensor was on"
        assert mission.lost_commands(reported, 4, (1, 2), {1, 2, 3}) == [4], "If the mode command does not arrive, the task does not start"
    assert mission.lost_commands(silent, 2, (), {1}) == [2]


def test_a_requirement_miss_is_judged_only_when_the_star_tracker_was_valid_at_the_start():
    # if the star tracker is not valid, attitude control does not start: an attitude error above requirement at that time is not judged as the result of the task
    blocked = {"t0": 165.0, "n": 200, "valid": 0, "at_start": False}
    unknown = {"t0": 165.0, "n": 0, "valid": 0, "at_start": None}
    valid = {"t0": 165.0, "n": 200, "valid": 180, "at_start": True}
    for is_baseline, base in ((True, None), (False, att(0.2, sensor=valid))):
        v = mission.judge_attitude(att(140.0, over=300.0, sensor=blocked), base, is_baseline)
        assert (v["label"], v["text"]) == (judge.HOLD, "The star tracker did not report a valid attitude when the task started")
        assert v["metric"]["cmp"] == 140.0, "The values read are shown as they are"
        v = mission.judge_attitude(att(140.0, over=300.0, sensor=unknown), base, is_baseline)
        assert (v["label"], v["text"]) == (
            judge.HOLD, "There is no star tracker report from when the task started, so it cannot be confirmed that attitude control started")
    over = mission.judge_attitude(att(140.0, over=300.0, sensor=valid), att(0.2, sensor=valid), False)
    assert over["label"] == judge.IMPACT, "If there is a report that it was valid, the verdict follows the attitude record"
    assert mission.judge_attitude(att(140.0, over=300.0, sensor=valid), None, True)["label"] == mission.UNMET


def test_a_requirement_miss_is_judged_when_a_command_that_starts_the_task_did_not_arrive():
    # the cause of the task not being carried out is in the command record: the attitude error above requirement is judged even if the star tracker has no report or is not valid
    valid = {"t0": 165.0, "n": 200, "valid": 200, "at_start": True, "lost": []}
    off = {"t0": 165.0, "n": 0, "valid": 0, "at_start": None, "lost": [2]}
    no_mode = {"t0": 165.0, "n": 200, "valid": 0, "at_start": False, "lost": [4]}
    for sensor in (off, no_mode):
        v = mission.judge_attitude(att(140.0, over=174.0, sensor=sensor), att(0.2, sensor=valid), False)
        assert (v["label"], v["text"]) == (judge.IMPACT, "Attitude error exceeded the requirement 5.0° for 174 s")
        assert mission.judge_attitude(att(140.0, over=174.0, sensor=sensor), None, True)["label"] == mission.UNMET
        held = mission.judge_attitude(att(30.0), att(140.0, sensor=sensor), False)
        assert held["text"] == "The baseline test did not meet the operational requirement for attitude error", "The baseline test is read by the same rule"
    kept = mission.judge_attitude(att(140.0, sensor={**no_mode, "lost": []}), att(0.2, sensor=valid), False)
    assert kept["label"] == judge.HOLD, "If no command failed to arrive, the star tracker report decides"


def test_an_attitude_within_the_limit_meets_the_requirement_whatever_the_sensor_reported():
    blocked = {"t0": 165.0, "n": 200, "valid": 150, "at_start": False}
    unknown = {"t0": 165.0, "n": 0, "valid": 0, "at_start": None}
    valid = {"t0": 165.0, "n": 200, "valid": 200, "at_start": True}
    for sensor in (blocked, unknown, valid):
        assert mission.judge_attitude(att(0.3, sensor=sensor), None, True)["label"] == mission.MET
        assert mission.judge_attitude(att(0.3, sensor=sensor), att(0.2, sensor=valid), False)["label"] == mission.MET
        # a reference test that met the requirement is used as the reference regardless of sensor reports
        assert mission.judge_attitude(att(30.0, sensor=valid), att(0.2, sensor=sensor), False)["label"] == judge.IMPACT
    assert mission.judge_attitude(att(30.0), att(0.2), False)["label"] == judge.IMPACT, "A test that does not watch the sensor is unchanged"


def test_judge_attitude_waits_until_the_window_ends():
    assert mission.judge_attitude(att(30.0), att(0.2), False, now=399.0) == {"label": judge.WAIT, "text": "", "metric": None}
    assert mission.judge_attitude(att(30.0), att(0.2), False, now=400.0)["label"] == judge.IMPACT
    assert mission.judge_attitude({"pending": True, "limit_deg": 5.0}, att(0.2), False)["label"] == judge.WAIT


def test_judge_attitude_baseline_test_states_the_requirement_only():
    assert mission.judge_attitude(att(0.2), None, True)["label"] == mission.MET
    unmet = mission.judge_attitude(att(9.0, over=12.0), None, True)
    assert unmet["label"] == mission.UNMET and "for 12 s" in unmet["text"]


def fil(pct, sent=120.0, need=100.0, size=119054):
    return {"w1": 400.0, "min_pct": need, "size": size, "received": round(size * pct / 100), "pct": pct, "sent": sent}


def test_judge_file():
    v = mission.judge_file(fil(16.2), fil(100.0), False)
    assert v["label"] == judge.IMPACT and v["text"] == "File reception fell short of the operational requirement 100.0 %"
    assert v["metric"] == {"kind": "file", "cmp": 16.2, "base": 100.0, "limit": 100.0, "received": 19287, "size": 119054}
    assert mission.judge_file(fil(100.0), fil(100.0), False)["label"] == mission.MET
    assert mission.judge_file(fil(100.0), None, False)["text"] == "The baseline test has no file reception record"
    assert mission.judge_file(fil(50.0), fil(100.0, sent=None), False)["label"] == judge.HOLD
    held = mission.judge_file(fil(50.0), fil(90.0), False)
    assert held["label"] == judge.HOLD and held["text"] == "The baseline test did not meet the operational requirement for file reception"
    assert mission.judge_file(fil(50.0, sent=None), fil(100.0), False)["text"] == "The file transfer command could not be sent to the satellite"
    assert mission.judge_file(fil(50.0), fil(100.0), False, now=10.0)["label"] == judge.WAIT
    assert mission.judge_file({"pending": True, "min_pct": 100.0}, fil(100.0), False)["label"] == judge.WAIT
    assert mission.judge_file(None, fil(100.0), False)["text"] == "Could not read the file reception record"
    assert mission.judge_file(fil(99.0, need=95.0), fil(100.0, need=95.0), False)["label"] == mission.MET
    assert mission.judge_file(fil(0.0), fil(100.0), False)["label"] == judge.IMPACT, "The command was sent but no file data arrived"


def test_judge_file_baseline_test():
    assert mission.judge_file(fil(100.0), None, True)["label"] == mission.MET
    assert mission.judge_file(fil(97.0), None, True)["label"] == mission.UNMET


def test_sentences_follow_the_report_register():
    for v in (mission.judge_attitude(att(30.8, over=170.1), att(0.2), False), mission.judge_file(fil(16.2), fil(100.0), False),
              mission.judge_attitude(att(0.2), None, True), mission.judge_file(fil(100.0), None, True)):
        assert not v["text"].endswith("."), "The screen adds the full stop at the end of the sentence"
        assert v["text"][:1].isupper()                  # English sentences start with a capital letter (instead of the Korean sentence-final ending)


MISSION = """mission:
  attitude: {commands: [1, 2], target_q: [0, 0, 0, 1], from: AOS+240s, to: LOS-0s, limit_deg: 5.0}
  file: {command: 3, size_bytes: 119054, min_pct: 100.0}
"""


def mission_td(tmp_path, name="T-0117"):
    path = tmp_path / f"{name}.yaml"
    path.write_text((REPO / "ivv/tests" / f"{name}.yaml").read_text(encoding="utf-8") + MISSION, encoding="utf-8")
    return testdef.load(path)


def test_judge_mission_by_view(tmp_path):
    td = mission_td(tmp_path)
    cmp, base = {"attitude": att(30.8, over=170.0), "file": fil(16.2)}, {"attitude": att(0.2), "file": fil(100.0)}
    assert mission.judge_mission(cmp, base, "developer", math.inf, td, True, True) == []
    op = mission.judge_mission(cmp, base, "operator", math.inf, td, True, True)
    assert [(r["key"], r["task"], r["label"]) for r in op] == [("attitude", "Attitude control", judge.HOLD), ("file", "Data delivery", judge.IMPACT)]
    assert op[0]["text"] == mission.ATTITUDE_HIDDEN and op[0]["metric"] is None, "The attitude error value is not passed to the operator"
    an = mission.judge_mission(cmp, base, "analyst", math.inf, td, True, True)
    assert [r["label"] for r in an] == [judge.IMPACT, judge.IMPACT]
    assert an[0]["changed_from"] == judge.HOLD and "changed_from" not in an[1]
    live = mission.judge_mission(cmp, base, "analyst", 300.0, td, True, True)          # before the evaluation window ends (w1 = 400)
    assert [r["label"] for r in live] == [judge.WAIT, judge.WAIT]
    assert all("changed_from" not in r for r in live), "While waiting, nothing has changed from the operator verdict"


def test_judge_mission_holds_like_the_command_rows(tmp_path):
    td = mission_td(tmp_path)
    cmp, base = {"attitude": att(30.8, over=170.0), "file": fil(16.2)}, {"attitude": att(0.2), "file": fil(100.0)}
    no_base = mission.judge_mission(cmp, None, "analyst", math.inf, td, False, True)
    assert [(r["label"], r["text"]) for r in no_base] == [(judge.HOLD, mission.NO_BASE)] * 2
    other = mission.judge_mission(cmp, base, "analyst", math.inf, td, True, False)
    assert [(r["label"], r["text"]) for r in other] == [(judge.HOLD, mission.OTHER_PASS)] * 2
    assert other[1]["metric"]["cmp"] == 16.2, "Even when withheld, the observed value is shown in the evidence line"
    live = mission.judge_mission(mission.pending(td), base, "analyst", 100.0, td, True, True)
    assert [r["label"] for r in live] == [judge.WAIT, judge.WAIT]
    unread = mission.judge_mission({"attitude": None, "file": fil(100.0)}, base, "analyst", math.inf, td, True, True)
    assert unread[0]["text"] == "Could not read the attitude record" and unread[1]["label"] == mission.MET


def test_judge_mission_baseline_test_and_partial_tasks(tmp_path):
    td = mission_td(tmp_path, "T-0116")
    rows = mission.judge_mission({"attitude": att(0.2), "file": fil(100.0)}, None, "analyst", math.inf, td, False, False)
    assert [r["label"] for r in rows] == [mission.MET, mission.MET], "The baseline test looks only at the requirement, without a baseline record or pass"
    path = tmp_path / "T-0116.yaml"
    path.write_text((REPO / "ivv/tests/T-0116.yaml").read_text(encoding="utf-8")
                    + "mission:\n  file: {command: 3, size_bytes: 10, min_pct: 95}\n", encoding="utf-8")
    only_file = testdef.load(path)
    assert [r["key"] for r in mission.judge_mission({"file": fil(100.0, need=95.0)}, None, "operator", math.inf, only_file, False, False)] == ["file"]
    assert mission.pending(only_file) == {"file": {"pending": True, "min_pct": 95.0, "size": 10}}
    plain = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    assert mission.judge_mission(None, None, "analyst", math.inf, plain, False, False) == []


def test_requirement_rows_judge_each_test_against_the_requirement_only(tmp_path):
    td = mission_td(tmp_path)
    cmp, base = {"attitude": att(30.8, over=170.0, tail=30.2), "file": fil(16.2)}, {"attitude": att(0.2), "file": fil(100.0)}
    rows = mission.requirement_rows(td, cmp, base, "analyst", math.inf, True)
    assert [(r["key"], r["task"], r["metric"], r["source"], r["need"]) for r in rows] == [
        ("attitude", "Attitude control", "Attitude error", "m", "Within 5.0° in the evaluation window"),
        ("file", "Data delivery", "File reception", "g", "100.0 % or more within the pass")]
    assert rows[0]["cmp"] == {"state": "unmet", "note": None,
                              "values": {"max": 30.8, "tail_mean": 30.2, "tail_s": 60.0, "over_s": 170.0}}
    assert rows[0]["base"]["state"] == "met" and rows[0]["base"]["values"]["max"] == 0.2
    assert rows[1]["cmp"] == {"state": "unmet", "note": None, "values": {"pct": 16.2, "received": 19287, "size": 119054}}
    assert rows[1]["base"]["state"] == "met"
    assert mission.requirement_rows(td, cmp, base, "developer", math.inf, True) == []
    assert mission.requirement_rows(testdef.load(REPO / "ivv/tests/T-0116.yaml"), None, None, "analyst", math.inf, False) == []


def test_requirement_rows_hide_the_simulator_record_from_the_operator(tmp_path):
    td = mission_td(tmp_path)
    cmp, base = {"attitude": att(30.8, over=170.0), "file": fil(16.2)}, {"attitude": att(0.2), "file": fil(100.0)}
    rows = mission.requirement_rows(td, cmp, base, "operator", math.inf, True)
    hidden = {"state": "hidden", "note": None, "values": None}
    assert rows[0]["cmp"] == hidden and rows[0]["base"] == hidden, "The attitude error value is not passed to the operator"
    assert rows[1]["cmp"]["state"] == "unmet" and rows[1]["base"]["state"] == "met", "File reception rate is a ground observation"


def test_requirement_rows_without_records(tmp_path):
    td = mission_td(tmp_path)
    live = mission.requirement_rows(td, mission.pending(td), None, "analyst", 100.0, False)
    assert [r["cmp"] for r in live] == [{"state": "wait", "note": None, "values": None}] * 2
    assert [r["base"] for r in live] == [{"state": "hold", "note": mission.NO_BASE, "values": None}] * 2
    unread = mission.requirement_rows(td, {"attitude": None, "file": fil(100.0, sent=None)}, {"file": fil(100.0)},
                                      "analyst", math.inf, True)
    assert unread[0]["cmp"] == {"state": "hold", "note": "Could not read the attitude record", "values": None}
    assert unread[0]["base"]["note"] == "Could not read the attitude record"
    assert unread[1]["cmp"] == {"state": "hold", "note": "The file transfer command could not be sent to the satellite", "values": None}
    short = mission.requirement_rows(td, {"attitude": att(1.0, complete=False), "file": fil(100.0)}, None, "analyst", math.inf, False)
    assert short[0]["cmp"]["state"] == "hold" and short[0]["cmp"]["values"]["max"] == 1.0, "Even when withheld, the values read are shown"
    baseline = mission_td(tmp_path, "T-0116")
    rows = mission.requirement_rows(baseline, {"attitude": att(0.2), "file": fil(100.0)}, None, "analyst", math.inf, False)
    assert [r["base"] for r in rows] == [None, None] and [r["cmp"]["state"] for r in rows] == ["met", "met"]


def test_requirement_cell_shows_what_arrived_so_far_during_the_pass(tmp_path):
    td = mission_td(tmp_path)
    live = {"attitude": {"pending": True, "limit_deg": 5.0}, "file": fil(36.4)}     # before the pass (w1 400 s) ends
    rows = mission.requirement_rows(td, live, None, "operator", 300.0, False)
    assert rows[1]["cmp"]["state"] == "wait" and rows[1]["cmp"]["values"]["pct"] == 36.4
    assert mission.requirement_rows(td, live, None, "operator", 400.0, False)[1]["cmp"]["state"] == "unmet"
    unsent = mission.requirement_rows(td, {"attitude": att(9.0, unsent=[2]), "file": fil(100.0)}, None, "analyst", math.inf, False)
    assert unsent[0]["cmp"]["note"] == "The attitude task commands could not be sent to the satellite" and unsent[0]["cmp"]["values"]["max"] == 9.0


@pytest.mark.parametrize("bad", [(float("nan"), 0, 0, 1), (0, 0, 0, float("inf")), (0, 0, 0, 1e200)])
def test_rotation_refuses_components_that_are_not_finite(bad):
    # NaN becomes 0° in min(1.0, nan), and a large value overflows the norm and becomes 180°: neither is a measured value
    with pytest.raises(ValueError):
        mission.rotation_deg(bad, (0, 0, 0, 1))
    with pytest.raises(ValueError):
        mission.rotation_deg((0, 0, 0, 1), bad)


def test_the_requirement_text_follows_the_limits_the_record_was_judged_with():
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")            # the current definition: 5.0°, 100.0 %
    def needs(rec):
        return [r["need"] for r in mission.requirement_rows(td, rec, None, "analyst", 0.0, False)]
    assert needs(None) == ["Within 5.0° in the evaluation window", "100.0 % or more within the pass"]
    old = {"attitude": {"pending": True, "limit_deg": 3.0}, "file": {"pending": True, "min_pct": 90.0, "size": 1}}
    assert needs(old) == ["Within 3.0° in the evaluation window", "90.0 % or more within the pass"], "Even if the definition changed after recording, the criterion of the record is used"
    odd = {"attitude": {"pending": True, "limit_deg": True}, "file": {"pending": True, "min_pct": float("nan"), "size": 1}}
    assert needs(odd) == needs(None), "If the value in the record is not a number, the value of the definition is used"
    assert needs({"attitude": None, "file": None}) == needs(None)


def test_only_simulator_sourced_metrics_are_hidden_and_only_from_the_operator():
    assert [(k, v) for k, _t in mission.TASKS for v in judge.VIEWS if mission.hidden(k, v)] == [("attitude", "operator")]


def test_an_unusable_record_holds_both_tasks_and_keeps_the_values_it_read():
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    why = "The NOS3 clock is 40.0 s behind the wall clock"
    rec = {"attitude": mission.attitude_stats([(t, 0.4) for t in range(100, 201)], 100.0, 200.0, 5.0),
           "file": {"pct": 100.0, "min_pct": 100.0, "sent": 50.0, "received": 10, "size": 10, "w1": 200.0}}
    assert [v["label"] for v in mission.judge_mission(rec, None, "analyst", math.inf, td, False, True)] == [mission.MET, mission.MET]
    held = mission.judge_mission(rec, None, "analyst", math.inf, td, False, True, why)
    assert [(v["label"], v["text"]) for v in held] == [(judge.HOLD, why), (judge.HOLD, why)]
    op = mission.judge_mission(rec, None, "operator", math.inf, td, False, True, why)
    assert op[0]["text"] == mission.ATTITUDE_HIDDEN and op[1]["text"] == why
    rows = mission.requirement_rows(td, rec, None, "analyst", math.inf, False, why)
    assert [(r["cmp"]["state"], r["cmp"]["note"]) for r in rows] == [("hold", why), ("hold", why)]
    assert rows[0]["cmp"]["values"]["max"] == 0.4 and rows[1]["cmp"]["values"]["pct"] == 100.0

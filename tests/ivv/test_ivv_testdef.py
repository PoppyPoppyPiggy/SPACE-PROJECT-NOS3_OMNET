"""Reading and checking test definitions."""
import dataclasses
import hashlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from ivv import testdef  # noqa: E402


def test_example_tests_load_and_pair():
    tds = testdef.load_all(REPO / "ivv" / "tests")
    b, c = tds["T-0116"], tds["T-0117"]
    assert b.baseline is None and c.baseline == "T-0116"
    assert c.condition == {"kind": "ot", "item": "pointing_bias_deg", "value": 3.0}
    assert testdef.schedule_key(b) == testdef.schedule_key(c)
    assert [p.confirm.period_s for p in b.schedule] == [1, 4, 5]
    assert [p.tail for p in b.schedule] == ["CF_NOOP", "CFE_ES_NOOP", "GENERIC_EPS_NOOP_CC"]
    assert b.criteria.deadline_s == 10 and b.pass_aos_tt == 82


def test_planned_time_reads_aos_and_los_offsets():
    assert testdef.planned_time("AOS+120s", 1000.0, 1600.0) == 1120.0
    assert testdef.planned_time("LOS-9s", 1000.0, 1600.0) == 1591.0
    with pytest.raises(testdef.TestDefError, match="Cannot read the time 'AOS 120'"):
        testdef.planned_time("AOS 120", 0.0, 1.0)


def test_deadline_shorter_than_report_period_is_refused(tmp_path):
    y = (REPO / "ivv/tests/T-0116.yaml").read_text(encoding="utf-8").replace("deadline_s: 10", "deadline_s: 5")
    (tmp_path / "T-9.yaml").write_text(y.replace("T-0116", "T-9"), encoding="utf-8")
    with pytest.raises(testdef.TestDefError, match=r"#2: the verdict deadline 5 s is shorter than the report period 4 s \+ 2 s, so the command cannot be confirmed"):
        testdef.load(tmp_path / "T-9.yaml")


def test_the_nos3_clock_tolerance_is_a_criterion_with_a_default(tmp_path):
    # the time reference for using satellite-side records in the verdict. Set before the test and written in the test definition; if not written, the default is used
    src = (REPO / "ivv/tests/T-0116.yaml").read_text(encoding="utf-8")
    assert testdef.load(REPO / "ivv/tests/T-0116.yaml").criteria.nos3_clock_tol_s == 2.0
    (tmp_path / "T-0116.yaml").write_text(src.replace("criteria: {", "criteria: {nos3_clock_tol_s: 0.5, "), encoding="utf-8")
    assert testdef.load(tmp_path / "T-0116.yaml").criteria.nos3_clock_tol_s == 0.5
    for bad in ("0", "-1", ".nan", "'2'"):
        (tmp_path / "T-0116.yaml").write_text(src.replace("criteria: {", f"criteria: {{nos3_clock_tol_s: {bad}, "),
                                              encoding="utf-8")
        with pytest.raises(testdef.TestDefError, match="criteria.nos3_clock_tol_s"):
            testdef.load(tmp_path / "T-0116.yaml")


def test_unknown_condition_is_refused(tmp_path):
    y = (REPO / "ivv/tests/T-0117.yaml").read_text(encoding="utf-8").replace("kind: ot", "kind: dt")
    (tmp_path / "T-9.yaml").write_text(y, encoding="utf-8")
    with pytest.raises(testdef.TestDefError, match="cannot be applied yet"):
        testdef.load(tmp_path / "T-9.yaml")


def test_broken_file_is_named(tmp_path):
    (tmp_path / "T-1.yaml").write_text("id: T-1\n", encoding="utf-8")
    with pytest.raises(testdef.TestDefError, match="T-1.yaml"):
        testdef.load_all(tmp_path)


def test_baseline_with_other_schedule_is_refused(tmp_path):
    for n in ("T-0116", "T-0117"):
        (tmp_path / f"{n}.yaml").write_text((REPO / f"ivv/tests/{n}.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    p = tmp_path / "T-0117.yaml"
    p.write_text(p.read_text(encoding="utf-8").replace("AOS+120s", "AOS+130s"), encoding="utf-8")
    with pytest.raises(testdef.TestDefError, match="differ in approved baseline, pass or command schedule"):
        testdef.load_all(tmp_path)


def _write(tmp_path, name, text):
    (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path / name


def _src(name):
    return (REPO / f"ivv/tests/{name}.yaml").read_text(encoding="utf-8")


def test_comparison_without_condition_is_refused(tmp_path):
    y = _src("T-0117").replace("condition: {kind: ot, item: pointing_bias_deg, value: 3.0}", "condition: null")
    p = _write(tmp_path, "T-9.yaml", y)
    with pytest.raises(testdef.TestDefError, match=r"T-9.yaml: A comparison test needs a changed condition \(for a baseline test, leave baseline empty\)"):
        testdef.load(p)


def test_baseline_with_condition_is_refused(tmp_path):
    y = _src("T-0116").replace("condition: null", "condition: {kind: ot, item: pointing_bias_deg, value: 3.0}")
    p = _write(tmp_path, "T-9.yaml", y)
    with pytest.raises(testdef.TestDefError, match=r"A baseline test has no changed condition \(for a comparison test, set baseline\)"):
        testdef.load(p)


def test_condition_with_extra_key_is_refused(tmp_path):
    y = _src("T-0117").replace("value: 3.0}", "value: 3.0, extra: 1}")
    p = _write(tmp_path, "T-9.yaml", y)
    with pytest.raises(testdef.TestDefError, match="condition is missing or malformed"):
        testdef.load(p)


@pytest.mark.parametrize("old,new,col", [
    ("period_s: 1}}", "period_s: 0}}", "period_s"),
    ("deadline_s: 10", "deadline_s: -1", "deadline_s"),
    ("deadline_s: 10", "deadline_s: .inf", "deadline_s"),
    ("tm_period_s: 1}", "tm_period_s: 1, rtt_tol_rel: -0.1}", "rtt_tol_rel"),
])
def test_non_positive_or_non_finite_numbers_are_refused(tmp_path, old, new, col):
    p = _write(tmp_path, "T-9.yaml", _src("T-0116").replace(old, new, 1))
    with pytest.raises(testdef.TestDefError, match=f"T-9.yaml: .*{col} is missing or malformed"):
        testdef.load(p)


def test_duplicate_id_names_both_files(tmp_path):
    _write(tmp_path, "a.yaml", _src("T-0116"))
    _write(tmp_path, "b.yaml", _src("T-0116"))
    with pytest.raises(testdef.TestDefError, match=r"Test number T-0116 appears in both a.yaml and b.yaml"):
        testdef.load_all(tmp_path)


def test_non_utf8_file_is_named(tmp_path):
    (tmp_path / "T-8.yaml").write_bytes(b"id: \xff\xfe\n")
    with pytest.raises(testdef.TestDefError, match="T-8.yaml"):
        testdef.load(tmp_path / "T-8.yaml")


@pytest.mark.parametrize("bad", ["T-12", "T-01161", "../x", "T-0116/../../x", "t-0116", "T-0116 ", "0116"])
def test_id_must_be_t_and_four_digits(tmp_path, bad):
    # triage #40: id becomes the evidence bundle folder name. Anything not in the format is refused
    y = _src("T-0116").replace("id: T-0116", f"id: '{bad}'")
    p = _write(tmp_path, "T-9.yaml", y)
    with pytest.raises(testdef.TestDefError, match=r"^T-9.yaml: id is missing or malformed$"):
        testdef.load(p)


def test_missing_id_is_refused_the_same_way(tmp_path):
    p = _write(tmp_path, "T-9.yaml", _src("T-0116").replace("id: T-0116\n", ""))
    with pytest.raises(testdef.TestDefError, match=r"^T-9.yaml: id is missing or malformed$"):
        testdef.load(p)


MISSION = """mission:
  attitude: {commands: [2, 3], target_q: [0.7071068, 0.0, 0.0, 0.7071068], from: AOS+120s, to: LOS-0s, limit_deg: 5.0}
  file: {command: 1, size_bytes: 119054, min_pct: 100.0}
"""


def test_mission_section_is_optional_and_keeps_old_keys():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    assert td.mission is None
    # keys of tests without a mission task use the same form as before: evidence bundles already recorded must still be found
    body = {"approved": td.approved, "pass_aos_tt": td.pass_aos_tt, "schedule": [dataclasses.asdict(p) for p in td.schedule]}
    old_key = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()
    assert testdef.schedule_key(td) == old_key


def test_mission_section_loads(tmp_path):
    td = testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + MISSION))
    att, fil = td.mission.attitude, td.mission.file
    assert att == testdef.AttitudeTask((2, 3), (0.7071068, 0.0, 0.0, 0.7071068), "AOS+120s", "LOS-0s", 5.0)
    assert fil == testdef.FileTask(1, 119054, 100.0)
    only_file = testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + "mission:\n  file: {command: 3, size_bytes: 10, min_pct: 95}\n"))
    assert only_file.mission.attitude is None and only_file.mission.file.min_pct == 95.0


def test_mission_is_part_of_the_pairing_key(tmp_path):
    plain = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    with_mission = testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + MISSION))
    assert testdef.schedule_key(plain) != testdef.schedule_key(with_mission)
    _write(tmp_path, "T-0117.yaml", _src("T-0117"))        # the comparison test has no mission task
    with pytest.raises(testdef.TestDefError, match="differ in approved baseline, pass or command schedule"):
        testdef.load_all(tmp_path)
    _write(tmp_path, "T-0117.yaml", _src("T-0117") + MISSION)
    assert set(testdef.load_all(tmp_path)) == {"T-0116", "T-0117"}
    _write(tmp_path, "T-0117.yaml", _src("T-0117") + MISSION.replace("limit_deg: 5.0", "limit_deg: 6.0"))
    with pytest.raises(testdef.TestDefError, match="differ in approved baseline, pass or command schedule"):
        testdef.load_all(tmp_path)


@pytest.mark.parametrize("old, new, why", [
    ("commands: [2, 3]", "commands: [2, 2]", "mission.attitude.commands"),
    ("commands: [2, 3]", "commands: 2", "mission.attitude.commands"),
    ("commands: [2, 3]", "commands: []", "mission.attitude.commands"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: STAR_TRACKER_IS_VALID", "mission.attitude.sensor"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B}", "mission.attitude.sensor"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: F, min: 1}", "mission.attitude.sensor"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: '', field: F}", "mission.attitude.sensor.packet"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: 3}", "mission.attitude.sensor.field"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: F, commands: [3]}", "attitude task commands other than the last one"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: F, commands: [1]}", "attitude task commands other than the last one"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: F, commands: 2}", "attitude task commands other than the last one"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: F, commands: [2, 2]}", "attitude task commands other than the last one"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: F, commands: [true]}", "attitude task commands other than the last one"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: F, commands: [2.0]}", "attitude task commands other than the last one"),
    ("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: A B, field: F, commands: [[2]]}", "attitude task commands other than the last one"),
    ("commands: [2, 3]", "commands: [0]", "is not a command number in the schedule"),
    ("commands: [2, 3]", "commands: [true]", "is not a command number in the schedule"),
    ("commands: [2, 3], ", "", "mission.attitude"),
    ("target_q: [0.7071068, 0.0, 0.0, 0.7071068]", "target_q: [0, 0, 0, 0]", "mission.attitude.target_q"),
    ("target_q: [0.7071068, 0.0, 0.0, 0.7071068]", "target_q: [0, 0, 1]", "mission.attitude.target_q"),
    ("from: AOS+120s", "from: 120", "mission.attitude.from"),
    ("to: LOS-0s", "to: END", "mission.attitude.to"),
    ("limit_deg: 5.0", "limit_deg: 0", "mission.attitude.limit_deg"),
    ("limit_deg: 5.0", "limit_deg: 5.0, tail_s: 60", "mission.attitude"),
    ("command: 1", "command: 4", "is not a command number in the schedule"),
    ("command: 1", "command: 0", "is not a command number in the schedule"),
    ("size_bytes: 119054", "size_bytes: 0", "mission.file.size_bytes"),
    ("size_bytes: 119054", "size_bytes: 1.5", "mission.file.size_bytes"),
    ("min_pct: 100.0", "min_pct: 101", "mission.file.min_pct"),
    ("min_pct: 100.0", "min_pct: 0", "mission.file.min_pct"),
    ("  file:", "  files:", "mission"),
])
def test_bad_mission_values_are_refused(tmp_path, old, new, why):
    assert old in MISSION
    with pytest.raises(testdef.TestDefError, match=why):
        testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + MISSION.replace(old, new)))


def test_attitude_sensor_is_optional_and_part_of_the_pairing_key(tmp_path):
    with_sensor = MISSION.replace("limit_deg: 5.0", "limit_deg: 5.0, sensor: {packet: ST ST_DATA_TLM, field: IS_VALID}")
    plain = testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + MISSION))
    td = testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + with_sensor))
    assert plain.mission.attitude.sensor is None
    assert td.mission.attitude.sensor == testdef.Sensor("ST ST_DATA_TLM", "IS_VALID")
    assert testdef.schedule_key(plain) != testdef.schedule_key(td), "A test that watches the sensor and one that does not are not a pair"
    # sensor on commands: the attitude task's commands (2, 3) except the last one, which starts the task
    on = testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + with_sensor.replace("IS_VALID}", "IS_VALID, commands: [2]}")))
    assert on.mission.attitude.sensor == testdef.Sensor("ST ST_DATA_TLM", "IS_VALID", (2,))
    assert testdef.schedule_key(on) != testdef.schedule_key(td)


def test_empty_mission_is_refused(tmp_path):
    with pytest.raises(testdef.TestDefError, match="mission"):
        testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + "mission: {}\n"))


QUAT_ARGS = "GNC_INER_QUAT1 0.0, GNC_INER_QUAT2 0.0, GNC_INER_QUAT3 0.0, GNC_INER_QUAT4 1.0"


@pytest.mark.parametrize("old,new", [
    ("target_q: [0.0, 0.0, 0.0, 1.0]", "target_q: [0.0, 0.0, 1.0, 0.0]"),                 # only the measurement reference changed
    (QUAT_ARGS, QUAT_ARGS.replace("QUAT3 0.0", "QUAT3 0.5")),                              # only the command changed
    (QUAT_ARGS, QUAT_ARGS.replace("QUAT4 1.0", "QUAT4 one")),                              # unreadable argument
])
def test_the_commanded_target_must_be_the_target_the_error_is_measured_against(tmp_path, old, new):
    # the attitude target is written in two places, the schedule command and mission.attitude.target_q. If they differ, the attitude the satellite points to and the attitude error reference differ
    text = (REPO / "ivv/tests/T-0120.yaml").read_text(encoding="utf-8")
    assert text.count(old) == 1
    with pytest.raises(testdef.TestDefError, match="#3: the target quaternion of the command differs from mission.attitude.target_q"):
        testdef.load(_write(tmp_path, "T-0120.yaml", text.replace(old, new)))


def test_the_target_check_reads_only_the_commands_of_the_attitude_task(tmp_path):
    text = (REPO / "ivv/tests/T-0120.yaml").read_text(encoding="utf-8")
    both = text.replace("target_q: [0.0, 0.0, 0.0, 1.0]", "target_q: [0.5, -0.5, 0.5, -0.5]").replace(
        QUAT_ARGS, "GNC_INER_QUAT1 0.5, GNC_INER_QUAT2 -0.5, GNC_INER_QUAT3 0.5, GNC_INER_QUAT4 -0.5")
    assert testdef.load(_write(tmp_path, "T-0120.yaml", both)).mission.attitude.target_q == (0.5, -0.5, 0.5, -0.5)
    # a quaternion command that is not an attitude task command is not compared (which command carries the target is not known here)
    td = testdef.load(_write(tmp_path, "T-0116.yaml", _src("T-0116") + MISSION))
    assert td.mission.attitude.target_q is not None


CF_CONFIRM = "confirm: {app: CF, packet: CF CF_HKPACKET, field: CMDCOUNTER, change: 1, reject_field: ERRCOUNTER, period_s: 1}"


def test_a_command_ground_reports_cannot_confirm_names_no_method_and_no_field(tmp_path):
    src = _src("T-0116")
    assert src.count(CF_CONFIRM) == 1
    blind = testdef.load(_write(tmp_path, "T-0116.yaml", src.replace(CF_CONFIRM, "confirm: {app: CF, packet: CF CF_HKPACKET, period_s: 1}")))
    c = blind.schedule[0].confirm
    assert (c.observable, c.field, c.change, c.equals, c.reject_field) == (False, None, None, None, None)
    assert [p.confirm.observable for p in blind.schedule[1:]] == [True, True]
    # distinguishes it from a missing change: if there is no way to confirm, no field name is written either
    for half in ("confirm: {app: CF, packet: CF CF_HKPACKET, field: CMDCOUNTER, period_s: 1}",
                 "confirm: {app: CF, packet: CF CF_HKPACKET, reject_field: ERRCOUNTER, period_s: 1}"):
        with pytest.raises(testdef.TestDefError, match="without a confirmation method .*, field and reject_field are not written either"):
            testdef.load(_write(tmp_path, "T-0116.yaml", src.replace(CF_CONFIRM, half)))
    with pytest.raises(testdef.TestDefError, match="use only one confirmation method, change or equals"):
        testdef.load(_write(tmp_path, "T-0116.yaml", src.replace("change: 1, reject_field: ERRCOUNTER, period_s: 1}",
                                                                 "change: 1, equals: 2, period_s: 1}", 1)))

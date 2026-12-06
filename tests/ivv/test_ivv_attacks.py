"""공격 시작 지점과 조건(ivv/attacks.py), 그리고 실행기가 그 조건을 거는 시점."""
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "console"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ivv import attacks, bundle, run, testdef  # noqa: E402

import test_ivv_run as tr  # noqa: E402

APPROVED = {"release": "REL-0117", "approval": "APR-0117", "configuration": "CFG-0117", "profile": "PRF-0117"}


def test_legacy_form_reads_as_operations_entry():
    got = attacks.normalize({"kind": "ot", "item": "pointing_bias_deg", "value": 3})
    assert got == {"entry": "ops", "kind": "pointing_bias_deg", "value": 3.0}


@pytest.mark.parametrize("raw", [
    {"entry": "dte", "kind": "release_digest", "value": "REL-0101"},
    {"entry": "ote", "kind": "received_digest", "value": "REL-0101"},
    {"entry": "ops", "kind": "handoff_digest", "value": "REL-0101"},
    {"entry": "ops", "kind": "unplanned_command", "value": {"at": "AOS+300s", "command": "X Y"}},
    {"entry": "link", "kind": "tc_replay", "value": {"at": "AOS+300s", "of": 2}},
    {"entry": "link", "kind": "jam", "value": {"from": "AOS+300s", "to": "LOS-0s", "duty_pct": 50}},
    {"entry": "space", "kind": "module", "value": {"module": "adcs_bias", "param": 5}},
])
def test_every_entry_point_has_a_valid_form(raw):
    got = attacks.normalize(raw)
    assert got["entry"] == raw["entry"] and attacks.ENTRIES[got["entry"]]["segment"] in attacks.SEGMENTS
    assert attacks.describe(got).startswith(attacks.ENTRIES[raw["entry"]]["label"])


@pytest.mark.parametrize("raw, words", [
    ({"entry": "moon", "kind": "jam", "value": 1}, "시작 지점 'moon'"),
    ({"entry": "dte", "kind": "jam", "value": {"from": "AOS+0s", "to": "LOS-0s", "duty_pct": 5}}, "걸 수 없다"),
    ({"entry": "link", "kind": "jam", "value": {"from": "AOS+0s", "to": "LOS-0s", "duty_pct": 0}}, "duty_pct"),
    ({"entry": "ops", "kind": "unplanned_command", "value": {"at": "soon", "command": "X"}}, "value.at"),
    ({"entry": "dte", "kind": "release_digest", "value": "x; drop table releases"}, "value"),
])
def test_bad_conditions_are_refused(raw, words):
    with pytest.raises(attacks.ConditionError, match=words):
        attacks.normalize(raw)


def test_record_tamper_remembers_and_restores_the_original():
    calls = []

    def fake_run(argv):
        calls.append(argv)
        return 0, ""
    cond = attacks.normalize({"entry": "dte", "kind": "release_digest", "value": "REL-0101"})
    a = attacks.apply_before(fake_run, cond, APPROVED, lambda spec: "abc123", None, lambda: 10.0)
    assert a.original == "abc123" and a.applied_unix == 10.0
    assert calls[-1][:3] == ["docker", "exec", "dev-db"]
    assert "update releases set manifest_digest = dt_digest('manifest|REL-0101') where release_id = 'REL-0117'" in calls[-1]
    assert attacks.clear(fake_run, a, APPROVED, None, lambda: 20.0)
    assert "update releases set manifest_digest = 'abc123' where release_id = 'REL-0117'" in calls[-1]
    assert a.record()["entry"] == "dte" and a.record()["segment"] == "ground" and a.cleared_unix == 20.0


def test_test_db_tamper_needs_the_request_number():
    cond = attacks.normalize({"entry": "ote", "kind": "received_digest", "value": "REL-0101"})
    with pytest.raises(attacks.ConditionError, match="시험 요청 번호"):
        attacks.apply_before(lambda a: (0, ""), cond, APPROVED, lambda spec: "x", None, lambda: 0.0)


def _td_with(condition: dict) -> testdef.TestDef:
    raw = yaml.safe_load((REPO / "ivv" / "tests" / "T-0117.yaml").read_text(encoding="utf-8"))
    raw["condition"] = condition
    return testdef._build(raw)


def test_unplanned_command_is_sent_at_its_time_between_planned_commands(env_with_baseline):
    env = env_with_baseline
    td = _td_with({"entry": "ops", "kind": "unplanned_command",
                   "value": {"at": "AOS+140s", "command": "GENERIC_EPS_RADIO GENERIC_EPS_SWITCH_CC with SWITCH_NUMBER 1, STATE 'OFF'"}})
    env.box.td = td
    folder = run.run_test(env, td, "id: T-0117\n")
    sent = [a[-1] for a in tr.send_calls(env)]
    assert len(sent) == len(td.schedule) + 1 and "STATE 'OFF'" in sent[1]   # AOS+120s 명령 뒤, 다음 명령 앞
    assert tr.bias_calls(env) == []                                          # 지향 설정은 건드리지 않는다
    m = bundle.read(folder)["manifest"]["condition"]
    assert m["entry"] == "ops" and m["item"] == "unplanned_command" and m["outcome"][0]["action"] == "fire"
    assert m["cleared_unix"] is not None


def test_link_jam_starts_and_stops_from_the_attacker_container(env_with_baseline):
    env = env_with_baseline
    env.ip = {"rogue-jam": "10.30.95.2", "jn-nos3": "10.30.1.20"}
    td = _td_with({"entry": "link", "kind": "jam", "value": {"from": "AOS+300s", "to": "LOS-60s", "duty_pct": 50}})
    env.box.td = td
    run.run_test(env, td, "id: T-0117\n")
    jam = [a for a in env.box.calls if attacks.ATTACKER in a]
    assert jam[0][:3] == ["docker", "exec", attacks.ATTACKER] and jam[0][-4:-2] == ["10.30.95.2", "5301"] and jam[0][-2] == "50"
    assert [a[-1] for a in jam[1:]] == ["stop", "stop"]                       # 구간 끝과 되돌리기


def test_tc_replay_without_an_observed_frame_is_recorded_not_raised(env_with_baseline):
    env = env_with_baseline
    td = _td_with({"entry": "link", "kind": "tc_replay", "value": {"at": "AOS+300s", "of": 1}})
    env.box.td = td
    folder = run.run_test(env, td, "id: T-0117\n")
    out = bundle.read(folder)["manifest"]["condition"]["outcome"]
    assert out and out[0]["ok"] is False and "관측하지 못했다" in out[0]["reply"]


def test_tc_replay_sends_the_observed_frame_of_that_command(env_with_baseline):
    env = env_with_baseline
    env.ip = {"rogue-jam": "10.30.95.2", "jn-nos3": "10.30.1.20"}
    env.tc_frames = lambda t: [(t + 0.5, "c0ffee")]
    td = _td_with({"entry": "link", "kind": "tc_replay", "value": {"at": "AOS+300s", "of": 1}})
    env.box.td = td
    run.run_test(env, td, "id: T-0117\n")
    inj = [a for a in env.box.calls if "inject" in a]
    assert inj and inj[0][-3:] == ["10.30.1.20", "8010", "c0ffee"]


@pytest.fixture
def env_with_baseline(tmp_path):
    e = tr.make_env(tmp_path)
    tr._baseline(e)
    return e


@pytest.fixture(autouse=True)
def _never_the_live_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("LIVE_RUNTIME", str(tmp_path / "fallback-runtime"))

"""Verdict rules and wording."""
import dataclasses
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from ivv import chain, judge, testdef  # noqa: E402

CRIT = testdef.Criteria()


def ch(**kw):
    base = dict(index=3, command="GENERIC_EPS_RADIO GENERIC_EPS_NOOP_CC", t_planned=1569.0,
                deadline_at=1579.0, has_event=False, sent=1569.0, rf=1569.1)
    return chain.Chain(**{**base, **kw})


def test_mockup_command_3_holds_for_operator_and_is_impact_for_analyst():
    base = ch(sat_rx=1569.3)                       # reference: the satellite received it, and there is no report because it came after the pass ended
    cmp = ch()                                     # comparison: RF sent it but the satellite did not receive it
    op = judge.judge_command(cmp, base, "operator", 2000.0, CRIT, 5.0, True)
    an = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (op["label"], op["rule"]) == (judge.HOLD, 4)
    assert (an["label"], an["rule"], an["text"]) == (judge.IMPACT, 5, "The command did not reach the satellite")


def test_round_trip_within_one_report_period_is_no_difference():
    ok = lambda t: chain.Report("ok", t, "CMDCOUNTER +1")
    v = judge.judge_command(ch(report=ok(1572.9)), ch(report=ok(1570.2)), "operator", 2000.0, CRIT, 4.0, True)
    assert v["label"] == judge.SAME and "steps of the 4 s report period" in v["text"]
    v = judge.judge_command(ch(report=ok(1575.0)), ch(report=ok(1570.2)), "operator", 2000.0, CRIT, 1.0, True)
    assert v["label"] == judge.IMPACT and v["metric"]["kind"] == "rtt"


def test_faster_than_baseline_is_no_difference():
    ok = lambda t: chain.Report("ok", t, "")
    v = judge.judge_command(ch(report=ok(1569.5)), ch(report=ok(1574.0)), "operator", 2000.0, CRIT, 1.0, True)
    assert v["label"] == judge.SAME


def test_waiting_until_deadline():
    v = judge.judge_command(ch(), ch(report=chain.Report("ok", 1570.0, "")), "operator", 1575.0, CRIT, 5.0, True)
    assert v["label"] == judge.WAIT


def test_missing_baseline_or_other_pass_holds_everything():
    assert judge.judge_command(ch(), None, "operator", 2000.0, CRIT, 5.0, True)["rule"] == 2
    ok = chain.Report("ok", 1570.0, "")
    assert judge.judge_command(ch(report=ok), ch(report=ok), "analyst", 2000.0, CRIT, 5.0, False)["rule"] == 2


def test_nochange_report_is_impact_and_missing_app_report_is_hold():
    base = ch(report=chain.Report("ok", 1571.0, ""))
    v = judge.judge_command(ch(report=chain.Report("nochange", 1576.0, "no change")), base, "operator", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"]) == (judge.IMPACT, 5)
    v = judge.judge_command(ch(), base, "operator", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"]) == (judge.HOLD, 7)


def test_capture_gap_is_not_read_as_a_break():
    base = ch(report=chain.Report("ok", 1571.0, ""), sat_rx=1569.3)
    v = judge.judge_command(ch(rf=None, sat_rx=1569.3, report=chain.Report("ok", 1571.2, "")), base,
                            "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.SAME           # even with an empty RF record, if the satellite received it, it is not 'did not reach RF'


def test_state_check_compares_missing_reports_with_baseline():
    b = {"expected": 520, "received": 500, "missing_total": 20, "missing_head": 0, "missing_other": 20,
         "interval_median": 1.0, "interval_p95": 1.05, "period_s": 1.0}
    c = dict(b, received=470, missing_total=50, missing_other=40, missing_head=10)
    assert judge.judge_state(c, b, CRIT)["label"] == judge.IMPACT          # 30 > max(10, 26)
    assert judge.judge_state(dict(b, missing_total=29), b, CRIT)["label"] == judge.SAME
    assert judge.judge_state(dict(b, received=0), b, CRIT)["label"] == judge.HOLD


def test_mismatch_words():
    assert judge.judge_mismatch([{"ref": "9f3c", "seen": "9f3c"}]) == judge.MATCH
    assert judge.judge_mismatch([{"ref": 0.0, "seen": 3.0, "tol": 0.1}, {"ref": 8, "seen": None}]) == judge.DIFF
    assert judge.judge_mismatch([{"ref": "a", "seen": "a"}, {"ref": "b", "seen": None}]) == judge.UNKNOWN


def test_judge_all_marks_changes_for_analyst_and_skips_developer():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    cmp = {"chains": [ch(index=1), ch(index=2), ch()], "tm": None}
    base = {"chains": [ch(index=1), ch(index=2), ch(sat_rx=1569.3)], "tm": None}
    an = judge.judge_all(cmp, base, "analyst", 2000.0, td, True)
    assert an["commands"][2]["changed_from"] == judge.HOLD
    assert judge.judge_all(cmp, base, "developer", 2000.0, td, True) == {"commands": [], "state": None}


# ---- controller decision P10-T4-a and per-rule additions ----

OKR = lambda t, k="ok": chain.Report(k, t, "")


def test_state_without_baseline_holds_first_and_null_interval_is_skipped():
    b = {"expected": 100, "received": 90, "missing_total": 10, "interval_p95": None, "period_s": 1.0}
    assert judge.judge_state(b, None, CRIT)["text"] == "No baseline test"
    assert judge.judge_state(b, b, CRIT)["text"] == "Missing reports are within tolerance of the baseline. The report interval could not be compared"


def test_state_interval_only_impact_text():
    b = {"expected": 100, "received": 90, "missing_total": 10, "interval_p95": 1.05, "period_s": 1.0}
    c = dict(b, interval_p95=1.5)
    v = judge.judge_state(c, b, CRIT)
    assert v["label"] == judge.IMPACT and v["text"] == "The report interval is 0.45 s wider than the baseline"


def test_mismatch_none_ref_is_unread_and_equal_numbers_match():
    assert judge.judge_mismatch([{"ref": None, "seen": 1}]) == judge.UNKNOWN
    assert judge.judge_mismatch([{"ref": 1.0, "seen": 1.05, "tol": 0.1}]) == judge.MATCH
    assert judge.judge_mismatch([{"ref": 1, "seen": 2}]) == judge.DIFF


def test_rule3_reject():
    v = judge.judge_command(ch(report=OKR(1570, "reject")), ch(report=OKR(1570)), "operator", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"], v["text"]) == (judge.IMPACT, 3, "The satellite rejected the command")
    v = judge.judge_command(ch(report=OKR(1570, "reject")), ch(report=OKR(1570, "reject")), "operator", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"], v["text"]) == (judge.HOLD, 3, "Also rejected in the baseline test")


def test_rule2_sentences():
    assert judge.judge_command(ch(), None, "operator", 2000.0, CRIT, 5.0, True)["text"] == "No baseline test"
    assert judge.judge_command(ch(sent=None), ch(), "operator", 2000.0, CRIT, 5.0, True)["text"] == "This command was not sent"
    assert judge.judge_command(ch(), ch(), "operator", 2000.0, CRIT, 5.0, False)["text"] == "The two tests had different passes"


def test_operator_ignores_simulator_steps_on_both_records():
    # even if the simulator records (3, 4) differ, the operator verdict looks only at the visible stages
    base = ch(report=OKR(1571.0), sat_rx=1569.3, proc=1569.4, has_event=True)
    cmp = ch(report=OKR(1571.0))
    v = judge.judge_command(cmp, base, "operator", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.SAME
    assert judge.visible_steps("operator", True) == (1, 2, 5)
    assert judge.visible_steps("analyst", False) == (1, 2, 3, 5)
    assert judge.visible_steps("developer", True) == ()


def test_rule5_steps_2_and_4():
    base = ch(report=OKR(1571.0), sat_rx=1569.3, proc=1569.4, has_event=True)
    v = judge.judge_command(ch(rf=None, sent=1569.0, has_event=True), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (v["rule"], v["text"]) == (5, "The command did not reach the ground station RF")
    v = judge.judge_command(ch(sat_rx=1569.3, has_event=True), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (v["rule"], v["text"]) == (5, "The satellite received it, but there is no processing record")


def test_rule6_latency_and_analyst_suffix():
    base = ch(sat_rx=1569.2, proc=1569.5, has_event=True)
    cmp = ch(sat_rx=1569.2, proc=1569.9, has_event=True)
    v = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.IMPACT and v["text"].startswith("Command processing delay is 400 ms longer than the baseline")
    assert v["text"].endswith(". Not confirmed by satellite reports within the verdict deadline.") and v["metric"]["kind"] == "latency"
    v = judge.judge_command(ch(sat_rx=1569.2, proc=1569.505, has_event=True), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.SAME and v["text"].startswith("Command processing delay 505 ms (baseline 500 ms)")


def test_rule6_no_metric_text():
    base = ch(sat_rx=1569.2)
    v = judge.judge_command(ch(sat_rx=1569.2, report=OKR(1571.0)), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.SAME and v["metric"] is None and v["text"] == "Same as the baseline up to satellite reception"


def test_reached_and_depth():
    c = ch(sat_rx=1569.3, report=OKR(1571.0, "nochange"))
    assert judge.reached(c, "analyst") == {1, 2, 3}
    assert judge.depth(c, "operator") == 2
    assert judge.depth(ch(sent=None, rf=None), "operator") == 0
    assert judge.baseline_usable(ch(report=OKR(1571.0)), "operator")
    assert not judge.baseline_usable(ch(sat_rx=1.0), "operator")


# ---- fix round 1: controller decisions P10-T4-b…g ----

import pytest  # noqa: E402

B_TM = {"expected": 520, "received": 500, "missing_total": 20, "missing_head": 0, "missing_other": 20,
        "interval_median": 1.0, "interval_p95": 1.05, "period_s": 1.0}


def test_check_a_latency_is_compared_when_both_processed_even_if_depth_differs():
    base = ch(sat_rx=1569.2, proc=1569.5, has_event=True)
    cmp = ch(sat_rx=1569.2, proc=1572.2, has_event=True, report=OKR(1573.0))
    v = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"], v["metric"]["kind"]) == (judge.IMPACT, 6, "latency")
    assert v["text"] == "Command processing delay is 2700 ms longer than the baseline"


def test_check_b_latency_wins_over_round_trip_when_both_have_processing():
    base = ch(sat_rx=1569.2, proc=1569.3, has_event=True, report=OKR(1570.0))
    cmp = ch(sat_rx=1569.2, proc=1571.5, has_event=True, report=OKR(1570.2))
    v = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.IMPACT and v["metric"]["kind"] == "latency"
    # the operator viewpoint has no ④, so it uses the round-trip time
    assert judge.judge_command(cmp, base, "operator", 2000.0, CRIT, 5.0, True)["metric"]["kind"] == "rtt"


def test_check_c_provisional_nochange_waits_until_deadline():
    base = ch(report=OKR(1571.0))
    nc = ch(report=OKR(1575.0, "nochange"))
    assert judge.judge_command(nc, base, "operator", 1576.0, CRIT, 5.0, True)["label"] == judge.WAIT
    assert judge.judge_command(nc, base, "operator", 1579.0, CRIT, 5.0, True)["rule"] == 5


def test_mismatch_empty_and_non_finite_are_unread():
    assert judge.judge_mismatch([]) == judge.UNKNOWN
    assert judge.judge_mismatch([{"ref": 0.0, "seen": math.nan, "tol": 0.1}]) == judge.UNKNOWN
    assert judge.judge_mismatch([{"ref": math.inf, "seen": 1.0}]) == judge.UNKNOWN
    assert judge.judge_mismatch([{"ref": 0.0, "seen": math.nan}, {"ref": 1, "seen": 2}]) == judge.DIFF


def test_withheld_processing_record_is_not_a_break_end_to_end():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    sched = list(td.schedule)
    sched[0] = dataclasses.replace(sched[0], event="NOOP command")
    td = dataclasses.replace(td, schedule=tuple(sched))
    keys = {"rf": "rf", "sat": "sat"}
    def cmd(t, name):
        return {"t": t, "name": name, "mid": 1, "fc": 0, "via": "operator",
                "hops": {"rf": t + 0.1, "sat": t + 0.2}}
    events = [{"t": 1121.0, "app": "CF", "text": "NOOP command ok"}]
    bc, _ = chain.build_chains(td, 1000.0, 1578.0, [cmd(1120.3, "CF CF_NOOP")], [], events, keys)
    cc, _ = chain.build_chains(td, 1000.0, 1578.0,
                               [cmd(1119.6, "CF CF_WRITE_QUEUE"), cmd(1120.3, "CF CF_NOOP")], [], events, keys)
    assert bc[0].proc == 1121.0 and not bc[0].proc_withheld
    assert cc[0].proc is None and cc[0].proc_withheld is True
    v = judge.judge_command(cc[0], bc[0], "analyst", 2000.0, td.criteria, 1.0, True)
    assert v["label"] == judge.HOLD and v["rule"] == 7


def test_no_event_means_not_withheld():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    cmds = [{"t": 1119.6, "name": "CF CF_WRITE_QUEUE", "mid": 1, "fc": 0, "via": "operator", "hops": {}},
            {"t": 1120.3, "name": "CF CF_NOOP", "mid": 1, "fc": 0, "via": "operator", "hops": {}}]
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, cmds, [], [], {})
    assert chains[0].proc_withheld is False


def test_suffix_is_a_separate_sentence_for_analyst_only():
    base = ch(sat_rx=1569.2)
    cmp = ch(sat_rx=1569.2)
    an = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert an["text"] == "Same as the baseline up to satellite reception. Not confirmed by satellite reports within the verdict deadline."
    base_ok = ch(report=OKR(1571.0))
    op = judge.judge_command(ch(), base_ok, "operator", 2000.0, CRIT, 5.0, True)
    assert op["rule"] == 7
    ok = judge.judge_command(ch(sat_rx=1569.2, report=OKR(1571.0)), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert not ok["text"].endswith("Not confirmed by satellite reports within the verdict deadline.")


def test_state_same_texts():
    assert judge.judge_state(B_TM, B_TM, CRIT)["text"] == "Missing reports and the report interval are within tolerance of the baseline"
    skipped = dict(B_TM, interval_p95=None)
    assert judge.judge_state(skipped, B_TM, CRIT)["text"] == "Missing reports are within tolerance of the baseline. The report interval could not be compared"
    assert judge.judge_state(B_TM, skipped, CRIT)["text"] == "Missing reports are within tolerance of the baseline. The report interval could not be compared"


def test_state_texts_and_tolerances_pinned():
    c = dict(B_TM, received=470, missing_total=50)
    v = judge.judge_state(c, B_TM, CRIT)
    assert v["text"] == "Lost 30 more chances to check the state" and v["metric"]["kind"] == "missing"
    assert judge.judge_state(dict(B_TM, received=0), B_TM, CRIT)["text"] == "No report was received in the baseline test or the comparison test"
    assert judge.judge_state(B_TM, dict(B_TM, received=0), CRIT)["label"] == judge.HOLD
    # 5% term: 20 more missing is still within max(10, 26)
    assert judge.judge_state(dict(B_TM, missing_total=40), B_TM, CRIT)["label"] == judge.SAME


def test_state_interval_needs_both_conditions():
    b = dict(B_TM, interval_p95=1.5)
    # only 0.1 wider than the reference (within the allowance against the reference): exceeds only against the period
    assert judge.judge_state(dict(B_TM, interval_p95=1.6), b, CRIT)["label"] == judge.SAME
    # 0.6 wider than the reference, but within 0.1 against the period
    assert judge.judge_state(dict(B_TM, interval_p95=1.1), dict(B_TM, interval_p95=0.5), CRIT)["label"] == judge.SAME
    assert judge.judge_state(dict(B_TM, interval_p95=1.4), B_TM, CRIT)["label"] == judge.IMPACT


def test_rule_texts_pinned():
    base_ok = ch(report=OKR(1571.0))
    assert judge.judge_command(ch(), base_ok, "operator", 2000.0, CRIT, 5.0, True)["text"] == (
        "No matching report within the verdict deadline. "
        "Non-arrival, rejection and end of pass before a report cannot be told apart")
    assert judge.judge_command(ch(), ch(), "operator", 2000.0, CRIT, 5.0, True)["text"] == (
        "Not confirmed in the baseline test either. With the records of this view, "
        "non-arrival, rejection and end of pass before a report cannot be told apart")
    v = judge.judge_command(ch(report=OKR(1575.0, "nochange")), base_ok, "operator", 2000.0, CRIT, 5.0, True)
    assert v["text"] == "The reports of that application received within the verdict deadline show no processing"
    v = judge.judge_command(ch(report=OKR(1575.0)), ch(report=OKR(1570.2)), "operator", 2000.0, CRIT, 1.0, True)
    assert v["text"] == "Ground-observed round-trip time is 4.8 s longer than the baseline"
    v = judge.judge_command(ch(report=OKR(1572.9)), ch(report=OKR(1570.2)), "operator", 2000.0, CRIT, 4.0, True)
    assert v["text"] == "Ground-observed round-trip time 3.9 s (baseline 1.2 s, measurable only in steps of the 4 s report period)"


def test_latency_floor_and_rtt_relative_term():
    base = ch(sat_rx=1569.0, proc=1569.010, has_event=True)
    cmp = ch(sat_rx=1569.0, proc=1569.018, has_event=True)            # +8 ms: within the 10 ms floor
    assert judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)["label"] == judge.SAME
    cmp = ch(sat_rx=1569.0, proc=1569.025, has_event=True)            # +15 ms: outside the floor
    assert judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)["label"] == judge.IMPACT
    # round-trip reference 10 s: 20% = 2 s. 1.5 s longer is still within
    v = judge.judge_command(ch(report=OKR(1580.5)), ch(report=OKR(1579.0)), "operator", 2000.0, CRIT, 1.0, True)
    assert v["label"] == judge.SAME
    v = judge.judge_command(ch(report=OKR(1581.5)), ch(report=OKR(1579.0)), "operator", 2000.0, CRIT, 1.0, True)
    assert v["label"] == judge.IMPACT


def test_judge_all_uses_each_commands_confirm_period():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    sched = tuple(dataclasses.replace(p, confirm=dataclasses.replace(p.confirm, period_s=4.0)) for p in td.schedule)
    td = dataclasses.replace(td, schedule=sched)
    cmp = {"chains": [ch(index=1, report=OKR(1572.0))], "tm": None}
    base = {"chains": [ch(index=1, report=OKR(1569.5))], "tm": None}
    v = judge.judge_all(cmp, base, "operator", 2000.0, td, True)["commands"][0]
    assert v["label"] == judge.SAME           # 2.5 s longer < 4 s (per-command period); with the default 1 s it would be an impact


def test_judge_all_state_and_changed_from():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    c = dict(B_TM, received=470, missing_total=50)
    out = judge.judge_all({"chains": [ch(index=1)], "tm": c}, {"chains": [ch(index=1)], "tm": B_TM},
                          "analyst", 2000.0, td, True)
    assert out["state"]["label"] == judge.IMPACT
    assert "changed_from" not in out["commands"][0]
    out = judge.judge_all({"chains": [ch(index=1)], "tm": c}, {"chains": [ch(index=1)], "tm": None},
                          "operator", 2000.0, td, True)
    assert out["state"]["text"] == "The baseline test has no status check record" and out["state"]["label"] == judge.HOLD
    out = judge.judge_all({"chains": [ch(index=1)], "tm": c}, None, "operator", 2000.0, td, True)
    assert out["state"]["text"] == "No baseline test"


def test_state_waits_until_its_window_has_ended():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    half = dict(B_TM, expected=260, received=250, missing_total=10, w0=1030.0, w1=1578.0, upto=1300.0)
    v = judge.judge_state(half, dict(B_TM, w0=1030.0, w1=1578.0, upto=1578.0), CRIT, now=1300.0)
    assert (v["label"], v["rule"], v["text"]) == (judge.WAIT, 1, "")
    assert judge.judge_state(half, None, CRIT, now=1300.0)["label"] == judge.WAIT    # waits first even without a reference
    done = dict(B_TM, w0=1030.0, w1=1578.0, upto=1578.0)
    assert judge.judge_state(done, B_TM, CRIT, now=1578.0)["label"] == judge.SAME
    assert judge.judge_state(done, B_TM, CRIT)["label"] == judge.SAME                # runner: always a full window
    out = judge.judge_all({"chains": [ch(index=1)], "tm": half}, {"chains": [ch(index=1)], "tm": None},
                          "operator", 1300.0, td, True)
    assert out["state"]["label"] == judge.WAIT
    out = judge.judge_all({"chains": [ch(index=1)], "tm": half}, {"chains": [ch(index=1)], "tm": B_TM},
                          "operator", math.inf, td, True)
    assert out["state"]["label"] != judge.WAIT
    old = dict(B_TM)                                                                   # old record without window keys
    assert judge.judge_state(old, B_TM, CRIT, now=0.0)["label"] == judge.SAME


def test_analyst_suffix_also_when_the_report_shows_no_change():
    base = ch(sat_rx=1569.2)
    cmp = ch(sat_rx=1569.2, report=OKR(1576.0, "nochange"))
    v = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"]) == (judge.SAME, 6)
    assert v["text"] == "Same as the baseline up to satellite reception. Not confirmed by satellite reports within the verdict deadline."


def test_judge_all_raises_and_missing_base_chain():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    with pytest.raises(ValueError):
        judge.judge_all({"chains": [], "tm": None}, None, "boss", 2000.0, td, True)
    with pytest.raises(ValueError):
        judge.judge_all({"chains": [ch(index=99)], "tm": None}, None, "operator", 2000.0, td, True)
    out = judge.judge_all({"chains": [ch(index=2)], "tm": None}, {"chains": [ch(index=1)], "tm": None},
                          "operator", 2000.0, td, True)
    assert (out["commands"][0]["rule"], out["commands"][0]["text"]) == (2, "The baseline test has no record of this command")


def test_a_command_cosmos_never_sent_holds_instead_of_reading_as_a_break_before_the_ground_station():
    base = ch(report=OKR(1571.0))                       # in the reference test it passed the ground station RF and the satellite processed it
    for view in ("operator", "analyst"):
        # if a command COSMOS issued did not arrive at the ground station RF, it broke off on the path (rule 5)
        assert judge.judge_command(ch(rf=None), base, view, 2000.0, CRIT, 5.0, True)["label"] == judge.IMPACT
        # if only the operator command was observed, it is a command that was not sent (rule 2). Both viewpoints know this from ground observation
        v = judge.judge_command(ch(rf=None, emitted=False), base, view, 2000.0, CRIT, 5.0, True)
        assert (v["label"], v["rule"], v["text"]) == (judge.HOLD, 2, "The operator command was observed, but there is no record of COSMOS sending this command")
    assert judge.judge_command(ch(rf=None, emitted=False), base, "operator", 1570.0, CRIT, 5.0, True)["label"] == judge.WAIT


def test_a_record_the_runner_marked_unusable_holds_every_verdict_with_its_reason():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    why = "The NOS3 clock is 40.0 s behind the wall clock"
    good = {"chains": [ch(index=1), ch(index=2), ch(sat_rx=1569.3)], "tm": dict(B_TM)}
    bad = {**good, "invalid": why}
    for view in ("operator", "analyst"):
        got = judge.judge_all(bad, good, view, 2000.0, td, True)
        assert [(v["label"], v["text"]) for v in got["commands"]] == [(judge.HOLD, why)] * 3
        assert (got["state"]["label"], got["state"]["text"]) == (judge.HOLD, why)
        other = judge.judge_all(good, bad, view, 2000.0, td, True)          # the case where the reference test's record is like that
        assert {v["text"] for v in other["commands"]} == {f"Baseline test: {why}"} and other["state"]["text"] == f"Baseline test: {why}"
    assert judge.judge_all(bad, good, "developer", 2000.0, td, True) == {"commands": [], "state": None}
    assert judge.unusable(good, good) is None and judge.unusable(good, None) is None

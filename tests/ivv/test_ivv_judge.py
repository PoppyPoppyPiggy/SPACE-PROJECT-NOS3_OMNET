"""판정 규칙과 말."""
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
    base = ch(sat_rx=1569.3)                       # 기준: 위성이 받았고, 보고는 교신 끝 뒤라 없다
    cmp = ch()                                     # 비교: RF는 보냈는데 위성이 못 받았다
    op = judge.judge_command(cmp, base, "operator", 2000.0, CRIT, 5.0, True)
    an = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (op["label"], op["rule"]) == (judge.HOLD, 4)
    assert (an["label"], an["rule"], an["text"]) == (judge.IMPACT, 5, "명령이 위성에 도달하지 않았다")


def test_round_trip_within_one_report_period_is_no_difference():
    ok = lambda t: chain.Report("ok", t, "CMDCOUNTER +1")
    v = judge.judge_command(ch(report=ok(1572.9)), ch(report=ok(1570.2)), "operator", 2000.0, CRIT, 4.0, True)
    assert v["label"] == judge.SAME and "보고 주기 4초 단위" in v["text"]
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
    v = judge.judge_command(ch(report=chain.Report("nochange", 1576.0, "변화 없음")), base, "operator", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"]) == (judge.IMPACT, 5)
    v = judge.judge_command(ch(), base, "operator", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"]) == (judge.HOLD, 7)


def test_capture_gap_is_not_read_as_a_break():
    base = ch(report=chain.Report("ok", 1571.0, ""), sat_rx=1569.3)
    v = judge.judge_command(ch(rf=None, sat_rx=1569.3, report=chain.Report("ok", 1571.2, "")), base,
                            "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.SAME           # RF 기록이 비어도 위성이 받았으면 'RF까지 못 갔다'가 아니다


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


# ---- 통제관 판단 P10-T4-a와 규칙 줄별 보강 ----

OKR = lambda t, k="ok": chain.Report(k, t, "")


def test_state_without_baseline_holds_first_and_null_interval_is_skipped():
    b = {"expected": 100, "received": 90, "missing_total": 10, "interval_p95": None, "period_s": 1.0}
    assert judge.judge_state(b, None, CRIT)["text"] == "기준 시험이 없다"
    assert judge.judge_state(b, b, CRIT)["text"] == "누락이 기준 대비 허용 범위 안이다. 보고 간격은 비교하지 못했다"


def test_state_interval_only_impact_text():
    b = {"expected": 100, "received": 90, "missing_total": 10, "interval_p95": 1.05, "period_s": 1.0}
    c = dict(b, interval_p95=1.5)
    v = judge.judge_state(c, b, CRIT)
    assert v["label"] == judge.IMPACT and v["text"] == "보고 간격이 기준보다 0.45초 벌어졌다"


def test_mismatch_none_ref_is_unread_and_equal_numbers_match():
    assert judge.judge_mismatch([{"ref": None, "seen": 1}]) == judge.UNKNOWN
    assert judge.judge_mismatch([{"ref": 1.0, "seen": 1.05, "tol": 0.1}]) == judge.MATCH
    assert judge.judge_mismatch([{"ref": 1, "seen": 2}]) == judge.DIFF


def test_rule3_reject():
    v = judge.judge_command(ch(report=OKR(1570, "reject")), ch(report=OKR(1570)), "operator", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"], v["text"]) == (judge.IMPACT, 3, "위성이 명령을 거부했다")
    v = judge.judge_command(ch(report=OKR(1570, "reject")), ch(report=OKR(1570, "reject")), "operator", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"], v["text"]) == (judge.HOLD, 3, "기준 시험에서도 거부됐다")


def test_rule2_sentences():
    assert judge.judge_command(ch(), None, "operator", 2000.0, CRIT, 5.0, True)["text"] == "기준 시험이 없다"
    assert judge.judge_command(ch(sent=None), ch(), "operator", 2000.0, CRIT, 5.0, True)["text"] == "이 명령을 송신하지 않았다"
    assert judge.judge_command(ch(), ch(), "operator", 2000.0, CRIT, 5.0, False)["text"] == "두 시험의 교신 구간이 다르다"


def test_operator_ignores_simulator_steps_on_both_records():
    # 시뮬레이터 기록(3, 4)이 달라도 운용자 판정은 보이는 단계만 본다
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
    assert (v["rule"], v["text"]) == (5, "명령이 지상국 RF에 도달하지 못했다")
    v = judge.judge_command(ch(sat_rx=1569.3, has_event=True), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (v["rule"], v["text"]) == (5, "위성이 수신했지만 처리 기록이 없다")


def test_rule6_latency_and_analyst_suffix():
    base = ch(sat_rx=1569.2, proc=1569.5, has_event=True)
    cmp = ch(sat_rx=1569.2, proc=1569.9, has_event=True)
    v = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.IMPACT and v["text"].startswith("명령 처리 지연이 기준보다 400 ms 길다")
    assert v["text"].endswith(". 판정 시한 안의 위성 보고로는 확인되지 않았다.") and v["metric"]["kind"] == "latency"
    v = judge.judge_command(ch(sat_rx=1569.2, proc=1569.505, has_event=True), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.SAME and v["text"].startswith("명령 처리 지연 505 ms(기준 500 ms)")


def test_rule6_no_metric_text():
    base = ch(sat_rx=1569.2)
    v = judge.judge_command(ch(sat_rx=1569.2, report=OKR(1571.0)), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.SAME and v["metric"] is None and v["text"] == "위성 수신까지 기준과 같았다"


def test_reached_and_depth():
    c = ch(sat_rx=1569.3, report=OKR(1571.0, "nochange"))
    assert judge.reached(c, "analyst") == {1, 2, 3}
    assert judge.depth(c, "operator") == 2
    assert judge.depth(ch(sent=None, rf=None), "operator") == 0
    assert judge.baseline_usable(ch(report=OKR(1571.0)), "operator")
    assert not judge.baseline_usable(ch(sat_rx=1.0), "operator")


# ---- 수정 1차: 통제관 판단 P10-T4-b…g ----

import pytest  # noqa: E402

B_TM = {"expected": 520, "received": 500, "missing_total": 20, "missing_head": 0, "missing_other": 20,
        "interval_median": 1.0, "interval_p95": 1.05, "period_s": 1.0}


def test_check_a_latency_is_compared_when_both_processed_even_if_depth_differs():
    base = ch(sat_rx=1569.2, proc=1569.5, has_event=True)
    cmp = ch(sat_rx=1569.2, proc=1572.2, has_event=True, report=OKR(1573.0))
    v = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"], v["metric"]["kind"]) == (judge.IMPACT, 6, "latency")
    assert v["text"] == "명령 처리 지연이 기준보다 2700 ms 길다"


def test_check_b_latency_wins_over_round_trip_when_both_have_processing():
    base = ch(sat_rx=1569.2, proc=1569.3, has_event=True, report=OKR(1570.0))
    cmp = ch(sat_rx=1569.2, proc=1571.5, has_event=True, report=OKR(1570.2))
    v = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert v["label"] == judge.IMPACT and v["metric"]["kind"] == "latency"
    # 운용자 관점에는 ④가 없으므로 왕복시간으로 본다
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
    assert an["text"] == "위성 수신까지 기준과 같았다. 판정 시한 안의 위성 보고로는 확인되지 않았다."
    base_ok = ch(report=OKR(1571.0))
    op = judge.judge_command(ch(), base_ok, "operator", 2000.0, CRIT, 5.0, True)
    assert op["rule"] == 7
    ok = judge.judge_command(ch(sat_rx=1569.2, report=OKR(1571.0)), base, "analyst", 2000.0, CRIT, 5.0, True)
    assert not ok["text"].endswith("않았다.")


def test_state_same_texts():
    assert judge.judge_state(B_TM, B_TM, CRIT)["text"] == "누락과 보고 간격이 기준 대비 허용 범위 안이다"
    skipped = dict(B_TM, interval_p95=None)
    assert judge.judge_state(skipped, B_TM, CRIT)["text"] == "누락이 기준 대비 허용 범위 안이다. 보고 간격은 비교하지 못했다"
    assert judge.judge_state(B_TM, skipped, CRIT)["text"] == "누락이 기준 대비 허용 범위 안이다. 보고 간격은 비교하지 못했다"


def test_state_texts_and_tolerances_pinned():
    c = dict(B_TM, received=470, missing_total=50)
    v = judge.judge_state(c, B_TM, CRIT)
    assert v["text"] == "상태를 확인할 기회를 30번 더 잃었다" and v["metric"]["kind"] == "missing"
    assert judge.judge_state(dict(B_TM, received=0), B_TM, CRIT)["text"] == "기준 시험 또는 비교 시험에서 보고를 하나도 수신하지 못했다"
    assert judge.judge_state(B_TM, dict(B_TM, received=0), CRIT)["label"] == judge.HOLD
    # 5% 항: 누락 20건 늘어도 max(10, 26) 안이다
    assert judge.judge_state(dict(B_TM, missing_total=40), B_TM, CRIT)["label"] == judge.SAME


def test_state_interval_needs_both_conditions():
    b = dict(B_TM, interval_p95=1.5)
    # 기준보다는 0.1 넓을 뿐(기준 대비 허용폭 안): 주기 대비만 넘는다
    assert judge.judge_state(dict(B_TM, interval_p95=1.6), b, CRIT)["label"] == judge.SAME
    # 기준보다 0.6 넓지만 주기 대비는 0.1 이내
    assert judge.judge_state(dict(B_TM, interval_p95=1.1), dict(B_TM, interval_p95=0.5), CRIT)["label"] == judge.SAME
    assert judge.judge_state(dict(B_TM, interval_p95=1.4), B_TM, CRIT)["label"] == judge.IMPACT


def test_rule_texts_pinned():
    base_ok = ch(report=OKR(1571.0))
    assert judge.judge_command(ch(), base_ok, "operator", 2000.0, CRIT, 5.0, True)["text"] == \
        "판정 시한 안에 대응 보고가 없다. 미도달·거부·보고 전 교신 종료를 구분할 수 없다"
    assert judge.judge_command(ch(), ch(), "operator", 2000.0, CRIT, 5.0, True)["text"] == \
        "기준 시험에서도 확인되지 않았다. 이 관점의 기록으로는 미도달·거부·보고 전 교신 종료를 구분할 수 없다"
    v = judge.judge_command(ch(report=OKR(1575.0, "nochange")), base_ok, "operator", 2000.0, CRIT, 5.0, True)
    assert v["text"] == "판정 시한 안에 수신한 해당 응용의 보고에 처리 기록이 없다"
    v = judge.judge_command(ch(report=OKR(1575.0)), ch(report=OKR(1570.2)), "operator", 2000.0, CRIT, 1.0, True)
    assert v["text"] == "지상 관측 왕복시간이 기준보다 4.8초 길다"
    v = judge.judge_command(ch(report=OKR(1572.9)), ch(report=OKR(1570.2)), "operator", 2000.0, CRIT, 4.0, True)
    assert v["text"] == "지상 관측 왕복시간 3.9초(기준 1.2초, 보고 주기 4초 단위로만 측정할 수 있다)"


def test_latency_floor_and_rtt_relative_term():
    base = ch(sat_rx=1569.0, proc=1569.010, has_event=True)
    cmp = ch(sat_rx=1569.0, proc=1569.018, has_event=True)            # +8 ms: 10 ms 바닥 안
    assert judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)["label"] == judge.SAME
    cmp = ch(sat_rx=1569.0, proc=1569.025, has_event=True)            # +15 ms: 바닥 밖
    assert judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)["label"] == judge.IMPACT
    # 왕복시간 기준 10초: 20% = 2초. 1.5초 늘어도 안이다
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
    assert v["label"] == judge.SAME           # 늘어난 2.5초 < 4초(명령별 주기), 기본 1초라면 영향


def test_judge_all_state_and_changed_from():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    c = dict(B_TM, received=470, missing_total=50)
    out = judge.judge_all({"chains": [ch(index=1)], "tm": c}, {"chains": [ch(index=1)], "tm": B_TM},
                          "analyst", 2000.0, td, True)
    assert out["state"]["label"] == judge.IMPACT
    assert "changed_from" not in out["commands"][0]
    out = judge.judge_all({"chains": [ch(index=1)], "tm": c}, {"chains": [ch(index=1)], "tm": None},
                          "operator", 2000.0, td, True)
    assert out["state"]["text"] == "기준 시험의 상태 확인 기록이 없다" and out["state"]["label"] == judge.HOLD
    out = judge.judge_all({"chains": [ch(index=1)], "tm": c}, None, "operator", 2000.0, td, True)
    assert out["state"]["text"] == "기준 시험이 없다"


def test_state_waits_until_its_window_has_ended():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    half = dict(B_TM, expected=260, received=250, missing_total=10, w0=1030.0, w1=1578.0, upto=1300.0)
    v = judge.judge_state(half, dict(B_TM, w0=1030.0, w1=1578.0, upto=1578.0), CRIT, now=1300.0)
    assert (v["label"], v["rule"], v["text"]) == (judge.WAIT, 1, "")
    assert judge.judge_state(half, None, CRIT, now=1300.0)["label"] == judge.WAIT    # 기준이 없어도 먼저 기다린다
    done = dict(B_TM, w0=1030.0, w1=1578.0, upto=1578.0)
    assert judge.judge_state(done, B_TM, CRIT, now=1578.0)["label"] == judge.SAME
    assert judge.judge_state(done, B_TM, CRIT)["label"] == judge.SAME                # 실행기: 언제나 다 찬 구간
    out = judge.judge_all({"chains": [ch(index=1)], "tm": half}, {"chains": [ch(index=1)], "tm": None},
                          "operator", 1300.0, td, True)
    assert out["state"]["label"] == judge.WAIT
    out = judge.judge_all({"chains": [ch(index=1)], "tm": half}, {"chains": [ch(index=1)], "tm": B_TM},
                          "operator", math.inf, td, True)
    assert out["state"]["label"] != judge.WAIT
    old = dict(B_TM)                                                                   # 창 열쇠가 없는 옛 기록
    assert judge.judge_state(old, B_TM, CRIT, now=0.0)["label"] == judge.SAME


def test_analyst_suffix_also_when_the_report_shows_no_change():
    base = ch(sat_rx=1569.2)
    cmp = ch(sat_rx=1569.2, report=OKR(1576.0, "nochange"))
    v = judge.judge_command(cmp, base, "analyst", 2000.0, CRIT, 5.0, True)
    assert (v["label"], v["rule"]) == (judge.SAME, 6)
    assert v["text"] == "위성 수신까지 기준과 같았다. 판정 시한 안의 위성 보고로는 확인되지 않았다."


def test_judge_all_raises_and_missing_base_chain():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    with pytest.raises(ValueError):
        judge.judge_all({"chains": [], "tm": None}, None, "boss", 2000.0, td, True)
    with pytest.raises(ValueError):
        judge.judge_all({"chains": [ch(index=99)], "tm": None}, None, "operator", 2000.0, td, True)
    out = judge.judge_all({"chains": [ch(index=2)], "tm": None}, {"chains": [ch(index=1)], "tm": None},
                          "operator", 2000.0, td, True)
    assert (out["commands"][0]["rule"], out["commands"][0]["text"]) == (2, "기준 시험에 이 명령의 기록이 없다")


def test_a_command_cosmos_never_sent_holds_instead_of_reading_as_a_break_before_the_ground_station():
    base = ch(report=OKR(1571.0))                       # 기준 시험에서는 지상국 RF를 지나 위성이 처리했다
    for view in ("operator", "analyst"):
        # COSMOS가 낸 명령이 지상국 RF에 도달하지 못했으면 경로에서 끊긴 것이다(규칙 5)
        assert judge.judge_command(ch(rf=None), base, view, 2000.0, CRIT, 5.0, True)["label"] == judge.IMPACT
        # 운용자 명령만 관측됐으면 보내지 않은 명령이다(규칙 2). 두 관점 모두 지상 관측으로 안다
        v = judge.judge_command(ch(rf=None, emitted=False), base, view, 2000.0, CRIT, 5.0, True)
        assert (v["label"], v["rule"], v["text"]) == (judge.HOLD, 2, "운용자 명령은 관측됐지만 COSMOS가 이 명령을 송신한 기록이 없다")
    assert judge.judge_command(ch(rf=None, emitted=False), base, "operator", 1570.0, CRIT, 5.0, True)["label"] == judge.WAIT


def test_a_record_the_runner_marked_unusable_holds_every_verdict_with_its_reason():
    td = testdef.load(REPO / "ivv/tests/T-0117.yaml")
    why = "NOS3 시각이 벽시계보다 40.0초 뒤처졌다"
    good = {"chains": [ch(index=1), ch(index=2), ch(sat_rx=1569.3)], "tm": dict(B_TM)}
    bad = {**good, "invalid": why}
    for view in ("operator", "analyst"):
        got = judge.judge_all(bad, good, view, 2000.0, td, True)
        assert [(v["label"], v["text"]) for v in got["commands"]] == [(judge.HOLD, why)] * 3
        assert (got["state"]["label"], got["state"]["text"]) == (judge.HOLD, why)
        other = judge.judge_all(good, bad, view, 2000.0, td, True)          # 기준 시험의 기록이 그런 경우
        assert {v["text"] for v in other["commands"]} == {f"기준 시험에서 {why}"} and other["state"]["text"] == f"기준 시험에서 {why}"
    assert judge.judge_all(bad, good, "developer", 2000.0, td, True) == {"commands": [], "state": None}
    assert judge.unusable(good, good) is None and judge.unusable(good, None) is None

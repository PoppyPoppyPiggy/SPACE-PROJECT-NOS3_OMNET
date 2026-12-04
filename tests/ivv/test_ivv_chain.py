"""기록 → 명령 사슬."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "console"))
import nos3_link as nos3  # noqa: E402

import dataclasses  # noqa: E402

from ivv import chain, testdef  # noqa: E402

CF_HK = '''
TELEMETRY CF CF_HKPACKET LITTLE_ENDIAN "CF housekeeping"
  APPEND_ID_ITEM CCSDS_STREAMID 16 UINT 0x08B0 "" BIG_ENDIAN
  APPEND_ITEM CCSDS_SEQUENCE 16 UINT "" BIG_ENDIAN
  APPEND_ITEM CCSDS_LENGTH 16 UINT "" BIG_ENDIAN
  APPEND_ITEM CCSDS_SECONDS 32 UINT "" BIG_ENDIAN
  APPEND_ITEM CCSDS_SUBSECS 16 UINT "" BIG_ENDIAN
  APPEND_ITEM CCSDS_SPARE 16 UINT "" BIG_ENDIAN
  APPEND_ITEM CMDCOUNTER 16 UINT ""
  APPEND_ITEM ERRCOUNTER 16 UINT ""
'''


def test_decode_reports_reads_counters_and_sequence():
    d = nos3.Dictionary.from_texts([CF_HK])
    # 머리 6바이트(순서 번호 7, 상위 두 비트는 플래그) + 시각·여분 8바이트, 그 뒤 CMDCOUNTER 5, ERRCOUNTER 0
    data = bytes([0x08, 0xB0, 0xC0, 0x07, 0x00, 0x09]) + bytes(8) + (5).to_bytes(2, "little") + (0).to_bytes(2, "little")
    tm_log = [(1, 0x08B0, "CF CF_HKPACKET", 3.0, data), (2, 0x0800, "CFS CFE_ES_HKPACKET", 3.5, b"")]
    assert chain.decode_reports(tm_log, d, {"CF CF_HKPACKET"}) == [
        {"t": 3.0, "packet": "CF CF_HKPACKET", "seq": 7, "values": {"CMDCOUNTER": 5, "ERRCOUNTER": 0}}]


# ---- Task 3: 사슬 잇기 ----

def rep(t, v, e=0, seq=0, packet="CF CF_HKPACKET"):
    return {"t": t, "packet": packet, "seq": seq, "values": {"CMDCOUNTER": v, "ERRCOUNTER": e}}


CF = testdef.Confirm("CF", "CF CF_HKPACKET", "CMDCOUNTER", 1, None, "ERRCOUNTER", 1.0)
DEV = testdef.Confirm("DEV", "DEV HK", "STATE", None, 3, None, 1.0)


def dev(t, state):
    return {"t": t, "packet": "DEV HK", "seq": 0, "values": {"STATE": state}}


def test_report_ok_when_counter_moves_by_one():
    r = chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4), rep(101.2, 5)], others=[])
    assert (r.kind, r.t, r.text) == ("ok", 101.2, "CMDCOUNTER +1")


def test_other_command_to_same_app_is_subtracted():
    r = chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4), rep(101.2, 6)], others=[100.5])
    assert r.kind == "ok"


def test_other_command_outside_base_and_report_is_not_subtracted():
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4), rep(101.2, 6)], others=[99.0]) is None
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4), rep(101.2, 6)], others=[102.0]) is None


def test_jump_that_cannot_be_explained_is_not_a_confirmation():
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4), rep(101.2, 9)], others=[]) is None
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4), rep(101.2, 0)], others=[]) is None


def test_unexplained_report_stops_even_if_a_later_one_looks_fine():
    reps = [rep(99.5, 4), rep(101.2, 9), rep(102.2, 5)]
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[]) is None


def test_reject_counter():
    r = chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4, e=0), rep(101.2, 4, e=1)], others=[])
    assert r.kind == "reject" and r.text == "ERRCOUNTER +1"


def test_nochange_needs_a_report_after_one_full_period():
    early = [rep(99.5, 4), rep(100.6, 4)]                      # 보낸 뒤 0.6초: 명령이 닿기 전일 수 있다
    assert chain.find_report(CF, 100.0, 110.0, early, others=[]) is None
    late = early + [rep(102.5, 4)]                              # 보낸 때 + 주기 1초 + 1초 뒤
    assert chain.find_report(CF, 100.0, 110.0, late, others=[]).kind == "nochange"


def test_nochange_then_late_ok_is_ok_and_late_jump_is_none():
    base = [rep(99.5, 4), rep(102.5, 4)]
    assert chain.find_report(CF, 100.0, 110.0, base + [rep(103.5, 5)], others=[]).kind == "ok"
    assert chain.find_report(CF, 100.0, 110.0, base + [rep(103.5, 9)], others=[]) is None


def test_report_after_deadline_is_not_used():
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4), rep(110.5, 5)], others=[]) is None


def test_other_app_command_does_not_count_and_second_same_app_command_does():
    # R1: CFE_ES 명령은 CF의 others가 아니다. 같은 CF의 두 번째 명령은 뺀다.
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    def cmd(t, name):
        return {"t": t, "name": name, "mid": 1, "fc": 0, "via": "operator", "hops": {}}
    reps = [rep(1119.0, 4), rep(1123.0, 6)]
    cmds = [cmd(1120.3, "CF CF_NOOP"), cmd(1121.0, "CFE_ES CFE_ES_NOOP")]
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, cmds, reps, [], {})
    assert chains[0].report is None                              # 6-4=2, CFE_ES는 빼지 않는다
    cmds = [cmd(1120.3, "CF CF_NOOP"), cmd(1121.0, "CF CF_WRITE_QUEUE")]
    chains, classes = chain.build_chains(td, 1000.0, 1578.0, cmds, reps, [], {})
    assert chains[0].report.kind == "ok"                         # 둘째 CF 명령 하나를 뺀다
    assert [c["t"] for c in classes["unplanned"]] == [1121.0]


def test_no_report_before_sent_gives_none():
    # R2: 기준값이 없다
    assert chain.find_report(CF, 100.0, 110.0, [rep(101.2, 5)], others=[]) is None
    assert chain.find_report(DEV, 100.0, 110.0, [dev(101.2, 3)], others=[]) is None


def test_other_packet_reports_are_ignored():
    reps = [rep(99.5, 4), rep(101.2, 5, packet="CFS CFE_ES_HKPACKET")]
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[]) is None


def test_equals_mode():
    ok = chain.find_report(DEV, 100.0, 110.0, [dev(99.5, 1), dev(101.0, 3)], others=[])
    assert ok.kind == "ok"
    # 같은 응용으로 간 다른 명령이 사이에 있으면 어느 쪽 효과인지 갈라낼 수 없다
    assert chain.find_report(DEV, 100.0, 110.0, [dev(99.5, 1), dev(101.0, 3)], others=[100.5]) is None
    assert chain.find_report(DEV, 100.0, 110.0, [dev(99.5, 1), dev(102.2, 1)], others=[100.5]) is None
    assert chain.find_report(DEV, 100.0, 110.0, [dev(99.5, 3), dev(101.0, 3)], others=[]) is None
    assert chain.find_report(DEV, 100.0, 110.0, [dev(99.5, 1), dev(101.0, 2)], others=[]) is None
    assert chain.find_report(DEV, 100.0, 110.0, [dev(99.5, 1), dev(100.5, 1)], others=[]) is None
    nc = chain.find_report(DEV, 100.0, 110.0, [dev(99.5, 1), dev(102.2, 1)], others=[])
    assert nc.kind == "nochange" and nc.t == 102.2


def test_non_integer_value_gives_none():
    reps = [rep(99.5, 4), rep(101.2, "x")]
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[]) is None


def test_build_chains_matches_schedule_and_sorts_out_auto_and_unplanned():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    aos, los = 1000.0, 1578.0
    def cmd(t, name, via="operator", rf=None, sat=None):
        return {"t": t, "name": name, "mid": 1, "fc": 0, "via": via,
                "hops": {"O7@jn_sup": t if via == "operator" else None, "C1@jn_ctl": t + 0.1,
                         "S3@space": rf, "S3@sat": sat}}
    cmds = [cmd(1040.0, "TO TO_ENABLE_OUTPUT", via="management"),
            cmd(1120.3, "CF CF_NOOP", rf=1120.5, sat=1120.6),
            cmd(1300.0, "CF CF_NOOP")]                           # 일정에 없는 두 번째 NOOP
    chains, classes = chain.build_chains(td, aos, los, cmds, [rep(1119.0, 4), rep(1121.4, 5)], [],
                                         {"rf": "S3@space", "sat": "S3@sat"})
    c1 = chains[0]
    assert (c1.index, c1.sent, c1.rf, c1.sat_rx, c1.report.kind) == (1, 1120.3, 1120.5, 1120.6, "ok")
    assert c1.deadline_at == 1130.3 and c1.has_event is False and c1.proc is None
    assert chains[2].sent is None and chains[2].t_planned == 1569.0
    assert [c["name"] for c in classes["auto"]] == ["TO TO_ENABLE_OUTPUT"]
    assert [c["t"] for c in classes["unplanned"]] == [1300.0]


def test_build_chains_window_one_to_one_and_unmatched_chain_is_bare():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    def cmd(t, name, via="operator"):
        return {"t": t, "name": name, "mid": 1, "fc": 0, "via": via, "hops": {}}
    # 계획 1120: 1117.9(2.1초 이르다)·1150.1(30.1초 늦다)는 짝이 못 된다, 1118.0은 된다
    cmds = [cmd(1117.9, "CF CF_NOOP"), cmd(1118.0, "CF CF_NOOP"), cmd(1150.1, "CF CF_NOOP")]
    chains, classes = chain.build_chains(td, 1000.0, 1578.0, cmds, [], [], {})
    assert chains[0].sent == 1118.0
    assert [c["t"] for c in classes["unplanned"]] == [1117.9, 1150.1]
    # 짝이 없는 일정 칸은 보낸 때·보고 없이 계획 시각 기준 시한만 갖는다
    assert chains[1].sent is None and chains[1].report is None and chains[1].deadline_at == 1180.0 + 10.0


def test_build_chains_non_management_auto_tail_is_unplanned():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    cmds = [{"t": 1040.0, "name": "TO TO_ENABLE_OUTPUT", "mid": 1, "fc": 0, "via": "operator", "hops": {}}]
    _, classes = chain.build_chains(td, 1000.0, 1578.0, cmds, [], [], {})
    assert classes["auto"] == [] and len(classes["unplanned"]) == 1


def test_build_chains_matches_commands_that_carry_arguments():
    """일정의 명령은 인자까지 든 한 줄이다. COSMOS가 낸 명령(이름만)과도, COSMOS에 닿지 못한 운용자 줄과도 짝을 짓는다."""
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    def cmd(t, name):
        return {"t": t, "name": name, "mid": 1, "fc": 2, "via": "operator", "hops": {}}
    cmds = [cmd(1120.2, "GENERIC_EPS GENERIC_EPS_SWITCH_CC"),
            cmd(1135.2, "GENERIC_STAR_TRACKER GENERIC_STAR_TRACKER_ENABLE_CC"),
            cmd(1150.2, "GENERIC_ADCS GENERIC_ADCS_INERTIAL_QUATERNION_CC"),
            cmd(1165.2, "GENERIC_ADCS_RADIO GENERIC_ADCS_SET_MODE_CC with GNC_MODE 'INERTIAL_MODE'"),   # 운용자 줄 그대로
            cmd(1180.2, "CF CF_TX_FILE"),
            cmd(1230.0, "GENERIC_ADCS GENERIC_ADCS_SET_MODE_CC")]                                       # 일정에 없다
    chains, classes = chain.build_chains(td, 1000.0, 1578.0, cmds, [], [], {})
    assert [c.sent for c in chains] == [1120.2, 1135.2, 1150.2, 1165.2, 1180.2]
    assert [c["t"] for c in classes["unplanned"]] == [1230.0]


def test_build_chains_proc_event():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    sched = list(td.schedule)
    sched[0] = dataclasses.replace(sched[0], event="NOOP command")
    td = dataclasses.replace(td, schedule=tuple(sched))
    cmds = [{"t": 1120.3, "name": "CF CF_NOOP", "mid": 1, "fc": 0, "via": "operator", "hops": {}}]
    events = [{"t": 1120.0, "app": "CF", "text": "NOOP command"},        # 보내기 전
              {"t": 1120.8, "app": "CFE_ES", "text": "NOOP command"},    # 다른 응용
              {"t": 1121.0, "app": "CF", "text": "NOOP command ok"},
              {"t": 1122.0, "app": "CF", "text": "NOOP command ok"}]
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, cmds, [], events, {})
    assert chains[0].has_event is True and chains[0].proc == 1121.0
    assert chains[1].has_event is False


def test_tm_stats_counts_late_start_and_mid_stream_loss():
    reps = [rep(100.0 + i, 0, seq=i) for i in range(10, 60) if i not in (30, 31)]   # 10초 늦게 시작, 둘 빠짐
    s = chain.tm_stats(reps, "CF CF_HKPACKET", 1.0, 100.0, 160.0, auto=[])
    assert (s["expected"], s["received"], s["missing_head"]) == (60, 48, 10)
    assert s["missing_total"] == 12 and s["missing_other"] == 2
    assert s["interval_median"] == 1.0
    assert s["auto_count"] == 0 and s["auto_last_t"] is None and s["period_s"] == 1.0


def test_tm_stats_no_reports_auto_and_sequence_wrap():
    s = chain.tm_stats([], "CF CF_HKPACKET", 1.0, 100.0, 160.0, auto=[{"t": 99.0}, {"t": 120.0}, {"t": 130.0}])
    assert (s["expected"], s["received"], s["missing_total"], s["missing_head"], s["missing_other"]) == (60, 0, 60, 60, 0)
    assert s["interval_median"] is None and s["interval_p95"] is None
    assert (s["auto_count"], s["auto_last_t"]) == (2, 130.0)
    reps = [rep(100.0, 0, seq=16383), rep(101.0, 0, seq=0), rep(105.0, 0, seq=5),
            rep(106.0, 0, seq=1, packet="OTHER")]
    s = chain.tm_stats(reps, "CF CF_HKPACKET", 1.0, 100.0, 110.0, auto=[])
    assert s["received"] == 3 and s["interval_median"] == 1.0 and s["interval_p95"] == 1.0


# ---- 고침 1: 갈라낼 수 없으면 확인으로 쓰지 않는다 ----

def test_nochange_and_reject_with_other_commands_are_not_claimed():
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4), rep(102.5, 5)], others=[100.5]) is None
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4, e=0), rep(101.2, 5, e=1)], others=[100.5]) is None


def test_error_counter_must_move_by_exactly_one_for_reject():
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4, e=0), rep(101.2, 4, e=2)], others=[]) is None
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4, e=0), rep(101.2, 5, e=1)], others=[]) is None
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4, e=3), rep(101.2, 4, e=1)], others=[]) is None
    assert chain.find_report(CF, 100.0, 110.0, [rep(99.5, 4, e=0), rep(101.2, 5, e=0)], others=[]).kind == "ok"


def test_ambiguous_report_is_skipped_but_a_later_ok_wins():
    reps = [rep(99.5, 4), rep(101.0, 5), rep(103.0, 6)]
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[100.5]) .kind == "ok"


def test_other_near_or_at_base_edge_blocks_attribution():
    reps = [rep(99.5, 4), rep(101.2, 5)]
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[99.5]) is None     # 기준 시각 그대로
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[98.0]) is None     # 여유(주기 1 + 1초) 안
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[97.0]).kind == "ok"  # 여유 밖은 막지 않는다
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[99.45]) is None


def test_other_exactly_at_report_time_is_not_counted_in_it():
    reps = [rep(99.5, 4), rep(101.2, 5)]
    assert chain.find_report(CF, 100.0, 110.0, reps, others=[101.2]).kind == "ok"


def test_report_exactly_at_sent_is_the_base():
    assert chain.find_report(CF, 100.0, 110.0, [rep(100.0, 4), rep(101.2, 5)], others=[]).kind == "ok"


def test_proc_is_withheld_when_another_same_app_command_is_near():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    sched = list(td.schedule)
    sched[0] = dataclasses.replace(sched[0], event="NOOP command")
    td = dataclasses.replace(td, schedule=tuple(sched))
    def cmd(t, name):
        return {"t": t, "name": name, "mid": 1, "fc": 0, "via": "operator", "hops": {}}
    events = [{"t": 1121.0, "app": "CF", "text": "NOOP command"}]
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, [cmd(1120.3, "CF CF_NOOP"), cmd(1125.3, "CF CF_NOOP")],
                                   [], events, {})
    assert chains[0].proc is None
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, [cmd(1120.3, "CF CF_NOOP"), cmd(1119.5, "CF CF_WRITE_QUEUE")],
                                   [], events, {})
    assert chains[0].proc is None                                # 1초 전 명령도 막는다
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, [cmd(1120.3, "CF CF_NOOP"), cmd(1100.0, "CF CF_WRITE_QUEUE")],
                                   [], events, {})
    assert chains[0].proc == 1121.0


def test_commands_outside_the_pass_are_not_matched_or_classified_but_still_block():
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    def cmd(t, name):
        return {"t": t, "name": name, "mid": 1, "fc": 0, "via": "operator", "hops": {}}
    cmds = [cmd(990.0, "CF CF_NOOP"), cmd(997.9, "CF CF_NOOP"), cmd(1120.3, "CF CF_NOOP"),
            cmd(1578.5, "CF CF_NOOP")]
    chains, classes = chain.build_chains(td, 1000.0, 1578.0, cmds, [], [], {})
    assert classes["unplanned"] == [] and chains[0].sent == 1120.3      # 교신 구간(aos−2.0~los) 밖은 뺀다
    assert chains[0].report is None
    # 구간 밖 명령(990.0)이 기준 보고 뒤에 있으면 어느 효과인지 갈라낼 수 없어 확인으로 쓰지 않는다
    cmds = [cmd(990.0, "CF CF_NOOP"), cmd(1120.3, "CF CF_NOOP")]
    chains, classes = chain.build_chains(td, 1000.0, 1578.0, cmds, [rep(989.5, 4), rep(1121.4, 5)], [], {})
    assert classes["unplanned"] == [] and chains[0].sent == 1120.3 and chains[0].report is None
    # 구간 밖이지만 기준 시각 훨씬 앞이면 막지 않는다
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, cmds, [rep(1119.0, 4), rep(1121.4, 5)], [], {})
    assert chains[0].report.kind == "ok"


# ---- 최종 검토 고침(F-C1·F-C2): 다 차지 않은 구간, 읽지 못한 탑재 처리 기록 ----

def test_tm_stats_carries_its_window_and_counts_only_up_to_now():
    reps = [rep(100.0 + i, 0, seq=i) for i in range(60)]
    full = chain.tm_stats(reps, "CF CF_HKPACKET", 1.0, 100.0, 160.0, auto=[])
    assert (full["w0"], full["w1"], full["upto"]) == (100.0, 160.0, 160.0) and full["expected"] == 60
    mid = chain.tm_stats(reps, "CF CF_HKPACKET", 1.0, 100.0, 160.0, auto=[{"t": 140.0}], upto=130.0)
    assert (mid["w0"], mid["w1"], mid["upto"]) == (100.0, 160.0, 130.0)
    assert (mid["expected"], mid["received"], mid["missing_total"]) == (30, 30, 0)   # 기대 수도 지난 만큼만
    assert mid["auto_count"] == 0                                    # 아직 오지 않은 때의 명령은 세지 않는다
    early = chain.tm_stats(reps, "CF CF_HKPACKET", 1.0, 100.0, 160.0, auto=[], upto=90.0)
    assert (early["upto"], early["expected"], early["received"], early["missing_total"]) == (100.0, 0, 0, 0)
    late = chain.tm_stats(reps, "CF CF_HKPACKET", 1.0, 100.0, 160.0, auto=[], upto=500.0)
    assert late["upto"] == 160.0 and late["expected"] == 60


def _event_td(index=1):
    td = testdef.load(REPO / "ivv/tests/T-0116.yaml")
    sched = list(td.schedule)
    sched[index - 1] = dataclasses.replace(sched[index - 1], event="NOOP command")
    return dataclasses.replace(td, schedule=tuple(sched))


def test_unread_events_withhold_processing_of_every_chain_that_looks_for_one():
    td = _event_td()
    cmds = [{"t": 1120.3, "name": "CF CF_NOOP", "mid": 1, "fc": 0, "via": "operator", "hops": {}},
            {"t": 1180.3, "name": "CFE_ES CFE_ES_NOOP", "mid": 2, "fc": 0, "via": "operator", "hops": {}}]
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, cmds, [], None, {})
    assert (chains[0].proc, chains[0].proc_withheld, chains[0].proc_cause) == (None, True, "unread")
    assert (chains[1].proc_withheld, chains[1].proc_cause) == (False, None)          # 찾을 사건이 없는 명령
    assert (chains[2].sent, chains[2].proc_withheld, chains[2].proc_cause) == (None, False, None)   # 보내지 않은 명령
    read, _ = chain.build_chains(td, 1000.0, 1578.0, cmds, [], [], {})                # 읽었는데 없다: 빼지 않는다
    assert (read[0].proc, read[0].proc_withheld, read[0].proc_cause) == (None, False, None)


def test_near_guard_names_its_cause():
    td = _event_td()
    def cmd(t, name):
        return {"t": t, "name": name, "mid": 1, "fc": 0, "via": "operator", "hops": {}}
    events = [{"t": 1121.0, "app": "CF", "text": "NOOP command"}]
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, [cmd(1120.3, "CF CF_NOOP"), cmd(1125.3, "CF CF_NOOP")],
                                   [], events, {})
    assert (chains[0].proc, chains[0].proc_withheld, chains[0].proc_cause) == (None, True, "near")
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, [cmd(1120.3, "CF CF_NOOP")], [], events, {})
    assert (chains[0].proc, chains[0].proc_cause) == (1121.0, None)


def test_an_operator_line_seen_twice_does_not_take_the_slot_from_the_command_it_became():
    """운용자 줄이 두 번 관측되고 뒤의 것만 COSMOS 명령과 짝지어졌다(TCP 재전송): 짝지어진 쪽이 일정 칸에 든다.
    앞의 줄이 들면 위성까지 간 명령이 지상국 RF에 도달하지 못한 것으로 읽힌다."""
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    keys = {"rf": "S3@space", "sat": "S3@sat"}
    dup = {"t": 1165.05, "name": td.schedule[3].command, "mid": None, "fc": None, "via": "operator",
           "hops": {"S3@space": None, "S3@sat": None}}
    real = {"t": 1165.3, "name": "GENERIC_ADCS GENERIC_ADCS_SET_MODE_CC", "mid": 0x1940, "fc": 3, "via": "operator",
            "hops": {"S3@space": 1165.35, "S3@sat": 1165.4}}
    chains, classes = chain.build_chains(td, 1000.0, 1578.0, [dup, real], [], [], keys)
    assert (chains[3].sent, chains[3].rf, chains[3].sat_rx) == (1165.3, 1165.35, 1165.4)
    assert [c["t"] for c in classes["unplanned"]] == [1165.05], "다시 관측된 줄은 계획 밖 명령으로 남는다"
    # 뒤따르는 짝지어진 명령이 없으면(중계가 거부한 줄) 그 줄이 칸에 든다
    chains, classes = chain.build_chains(td, 1000.0, 1578.0, [dup], [], [], keys)
    assert (chains[3].sent, chains[3].rf) == (1165.05, None) and classes["unplanned"] == []
    # SAME_SEND_S보다 늦은 짝지어진 명령은 다른 송신이다: 앞의 줄이 칸에 들고 뒤의 명령은 계획 밖이다
    late = {**real, "t": 1165.05 + chain.SAME_SEND_S + 0.1}
    chains, classes = chain.build_chains(td, 1000.0, 1578.0, [dup, late], [], [], keys)
    assert chains[3].sent == 1165.05 and [c["t"] for c in classes["unplanned"]] == [late["t"]]


def test_a_command_is_not_sent_when_only_the_operator_command_was_observed():
    """송신 여부는 지상 관측으로 정한다: 운용자 명령만 관측되고 COSMOS가 낸 명령 기록(mid)이 없으면 위성으로 송신되지 않은
    명령이다. 실행기가 받은 응답은 판정에 쓰지 않는다."""
    td = testdef.load(REPO / "ivv/tests/T-0120.yaml")
    keys = {"rf": "S3@space", "sat": "S3@sat"}
    line = {"t": 1165.05, "name": td.schedule[3].command, "mid": None, "fc": None, "via": "operator",
            "hops": {"S3@space": None, "S3@sat": None}}
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, [line], [], [], keys)
    assert (chains[3].sent, chains[3].emitted, chains[3].send_failed, chains[3].sent_to_sat) == (1165.05, False, True, None)
    real = {**line, "name": "GENERIC_ADCS GENERIC_ADCS_SET_MODE_CC", "mid": 0x1940, "fc": 3}
    chains, _ = chain.build_chains(td, 1000.0, 1578.0, [real], [], [], keys)
    assert (chains[3].emitted, chains[3].send_failed, chains[3].sent_to_sat) == (True, False, 1165.05), \
        "COSMOS가 낸 명령은 지상국 RF에 도달하지 못해도 송신한 명령이다(경로에서 끊긴 것이다)"
    assert (chains[0].sent, chains[0].send_failed) == (None, False), "관측되지 않은 명령은 송신하지 않은 명령으로 따로 읽는다"


def test_a_record_after_the_ground_send_means_the_command_was_sent():
    def c(index, **kw):
        return chain.Chain(index, "X Y", 0.0, 10.0, False, sent=1.0, emitted=False, **kw)
    chains = [c(1), c(2, rf=1.1), c(3, sat_rx=1.2), c(4, proc=1.3), c(5, report=chain.Report("ok", 2.0, "")),
              c(6, report=chain.Report("reject", 2.0, "")), c(7, report=chain.Report("nochange", 2.0, ""))]
    assert [x.index for x in chains if x.send_failed] == [1, 7], "뒤 단계의 기록이 하나라도 있으면 송신된 것이다(변화 없음은 기록이 아니다)"
    assert (chains[0].sent, chains[0].sent_to_sat, chains[1].sent_to_sat) == (1.0, None, 1.0), "운용자 명령의 시각은 남지만 송신한 명령은 아니다"
    assert not chain.Chain(8, "X Y", 0.0, 10.0, False, sent=1.0).send_failed, "COSMOS 송신 여부를 적지 않은 사슬은 송신된 것으로 읽는다"


def test_a_command_without_a_confirm_method_never_has_a_report():
    # 보고마다 5씩 저절로 느는 계수(탑재 스케줄러의 요청)에 지상 명령 하나가 더해졌다: +6
    reports = [rep(9.0, 220, seq=1), rep(10.5, 226, seq=2), rep(11.5, 231, seq=3)]
    assert chain.find_report(CF, 10.0, 20.0, reports, []) is None, "+1을 찾는 확인은 이런 계수에서 성립하지 않는다"
    blind = testdef.Confirm("CF", "CF CF_HKPACKET", None, None, None, None, 1.0)
    assert chain.find_report(blind, 10.0, 20.0, reports, []) is None
    assert chain.find_report(blind, 10.0, 20.0, [rep(9.0, 4), rep(10.5, 5)], []) is None, "값을 읽지 않는다"

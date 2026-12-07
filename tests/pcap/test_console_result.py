"""Result field assembly (console/result.py): adds policy context on top of the evidence-only conns to build five fields."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "console"))
import result  # noqa: E402


def test_outcome_maps_each_conns_result():
    passed = ["connected", "answered", "reached", "refused"]
    blocked = ["blocked"]
    unknown_state = ["no-reply", "waiting", "hops", "unreachable"]
    for r in passed:
        assert result.outcome(r) == "통과", r
    for r in blocked:
        assert result.outcome(r) == "차단", r
    for r in unknown_state:
        assert result.outcome(r) == "확인 안 됨", r


def test_blocked_row_fills_five_fields():
    row = {"dst_ip": "10.20.0.9", "l4": "tcp", "port": 443,
           "result": "blocked", "fw": "dj-fw", "reason": "no matching rule", "sites": []}
    flow = {"id": "N15", "src_label": "공격자 PC", "dst_label": "AIT 시험 DMZ 중계", "port": 443,
            "kind": "block", "meaning": "승인 우회 금지"}
    labels = {"fw": {"dj-fw": "개발 경계 방화벽"}, "ip": {}}
    f = result.result_fields(row, flow, labels)
    assert f["outcome"] == "차단"
    assert f["where"] == "개발 경계 방화벽"
    assert f["flow"].startswith("N15 · 공격자 PC → AIT 시험 DMZ 중계")
    assert "no matching rule" in f["evidence"]
    assert f["meaning"] == "승인 우회 금지"   # principle carried by the flow


def test_no_matching_flow_shows_endpoints_and_no_meaning():
    row = {"dst_ip": "10.10.0.5", "l4": "tcp", "port": 22, "result": "connected",
           "fw": None, "reason": None, "sites": ["ops-sw"]}
    f = result.result_fields(row, None, {"fw": {}, "ip": {"10.10.0.5": "운용 업무 서버"}})
    assert f["outcome"] == "통과"
    assert "운용 업무 서버" in f["flow"]
    assert f["meaning"] is None


def test_pass_evidence_names_capture_points_by_label():
    row = {"dst_ip": "10.30.30.10", "l4": "tcp", "port": 443, "result": "connected",
           "fw": None, "reason": None, "sites": ["jn_sup", "jn_ctl"]}
    labels = {"fw": {}, "ip": {}, "site": {"jn_sup": "Mission operations control-room switch"}}
    f = result.result_fields(row, None, labels)
    assert f["evidence"] == "Observed at Mission operations control-room switch, jn_ctl"       # keys with unknown names stay as they are
    assert result.result_fields(row, None, {"fw": {}, "ip": {}})["evidence"] == "Observed at jn_sup, jn_ctl"


def test_no_reply_is_inconclusive_not_blocked():
    row = {"dst_ip": "10.10.0.5", "l4": "tcp", "port": 443, "result": "no-reply",
           "fw": None, "reason": None, "sites": []}
    f = result.result_fields(row, None, {"fw": {}, "ip": {}})
    assert f["outcome"] == "확인 안 됨"
    assert f["where"] is None
    assert "drop" not in (f["evidence"] or "").lower() and "block" not in (f["evidence"] or "").lower()


def test_blocked_fw_without_label_falls_back_to_id():
    row = {"dst_ip": "10.20.0.9", "l4": "tcp", "port": 443,
           "result": "blocked", "fw": "gn-fw-x", "reason": "deny", "sites": []}
    f = result.result_fields(row, None, {"fw": {}, "ip": {}})
    assert f["where"] == "gn-fw-x"


def test_match_flow_by_dst_proto_port():
    flows = [{"id": "N15", "dst": "test-gw", "proto": "tcp", "port": 443, "kind": "block",
              "src_label": "공격자 PC", "dst_label": "AIT 시험 DMZ 중계"}]
    bindings = {"test-gw": "10.20.0.9"}
    row = {"dst_ip": "10.20.0.9", "l4": "tcp", "port": 443}
    assert result.match_flow(row, flows, bindings)["id"] == "N15"
    assert result.match_flow({"dst_ip": "10.20.0.9", "l4": "tcp", "port": 22}, flows, bindings) is None


def test_attach_fields_adds_fields_to_each_row():
    rows = [{"dst_ip": "10.20.0.9", "l4": "tcp", "port": 443,
             "result": "blocked", "fw": "dj-fw", "reason": "deny", "sites": []}]
    flows = [{"id": "N15", "dst": "test-gw", "proto": "tcp", "port": 443, "kind": "block",
              "src_label": "공격자 PC", "dst_label": "AIT 시험 DMZ 중계"}]
    out = result.attach_fields(rows, flows, {"fw": {"dj-fw": "개발 경계 방화벽"}, "ip": {}},
                               {"test-gw": "10.20.0.9"})
    assert out[0]["fields"]["outcome"] == "차단"
    assert out[0]["dst_ip"] == "10.20.0.9"   # existing fields kept


def test_match_flow_prefers_kind_matching_outcome():
    # An allow (F1) and a drop (N15) share the same destination and port. A connection has no src_ip,
    # so the right flow is picked from the result (blocked/passed) — otherwise a blocked connection gets the meaning of an allowed flow.
    flows = [
        {"id": "F1", "dst": "test-gw", "proto": "tcp", "port": 443, "kind": "allow",
         "src_label": "개발 업무 서버", "dst_label": "시험 DMZ 중계"},
        {"id": "N15", "dst": "test-gw", "proto": "tcp", "port": 443, "kind": "block",
         "src_label": "공격자 PC", "dst_label": "시험 DMZ 중계"},
    ]
    bindings = {"test-gw": "10.20.0.9"}
    base = {"dst_ip": "10.20.0.9", "l4": "tcp", "port": 443}
    assert result.match_flow({**base, "result": "blocked"}, flows, bindings)["id"] == "N15"
    assert result.match_flow({**base, "result": "connected"}, flows, bindings)["id"] == "F1"
    # if the result is unclear (not checked), the first candidate is used.
    assert result.match_flow({**base, "result": "no-reply"}, flows, bindings)["id"] == "F1"


def test_match_flow_uses_src_when_known():
    # Two blocked flows (N5·N15) block the same destination and port. The viewing node (src) picks the right one.
    flows = [
        {"id": "N5", "src": "workload-driver", "dst": "test-gw", "proto": "tcp", "port": 443,
         "kind": "block", "src_label": "업무 요청 단말", "dst_label": "시험 DMZ 중계"},
        {"id": "N15", "src": "atk-it", "dst": "test-gw", "proto": "tcp", "port": 443,
         "kind": "block", "src_label": "공격자 PC", "dst_label": "시험 DMZ 중계"},
    ]
    bindings = {"test-gw": "10.20.0.9"}
    base = {"dst_ip": "10.20.0.9", "l4": "tcp", "port": 443, "result": "blocked"}
    assert result.match_flow({**base, "src": "atk-it"}, flows, bindings)["id"] == "N15"
    assert result.match_flow({**base, "src": "workload-driver"}, flows, bindings)["id"] == "N5"
    # without src, split only by result (first blocked candidate).
    assert result.match_flow(base, flows, bindings)["id"] == "N5"


def test_flow_meaning_block_leads_with_principle_name():
    # real explain shape: flows.<id> = {stage, p, why}, principles.<p> = {name, plain}
    principles = {"5": {"name": "승인 우회 금지", "plain": "…"}}
    info = {"stage": "intake", "p": "5", "why": "침해된 PC가 위조 요청을 보낸다"}
    # blocked flows lead with the principle name
    assert result.flow_meaning(info, principles, True) == "승인 우회 금지"
    # without a principle reference it falls back to why (no crash)
    assert result.flow_meaning({"why": "그냥 이유"}, principles, True) == "그냥 이유"
    # allowed flows: why
    assert result.flow_meaning({"p": "5", "why": "업무 설명"}, principles, False) == "업무 설명"
    # None when there is no information
    assert result.flow_meaning(None, principles, True) is None


def test_match_flow_no_flow_for_this_src_returns_none():
    # the viewing node (src) sent to a destination not in the policy (manual probe). Flows of other sources are not borrowed.
    flows = [{"id": "N6", "src": "test-gw", "dst": "gn-ccs", "proto": "tcp", "port": 443,
              "kind": "block", "src_label": "시험 DMZ 중계", "dst_label": "위성 시험 관제(CCS)"}]
    bindings = {"gn-ccs": "10.20.0.5"}
    row = {"dst_ip": "10.20.0.5", "l4": "tcp", "port": 443, "result": "blocked", "src": "atk-it"}
    assert result.match_flow(row, flows, bindings) is None   # no atk-it flow → no flow
    assert result.match_flow({**row, "src": "test-gw"}, flows, bindings)["id"] == "N6"   # found when src matches


def test_fields_carry_the_matched_flow_id():
    row = {"dst_ip": "10.30.35.10", "l4": "tcp", "port": 443, "result": "blocked", "fw": "dj-fw", "sites": []}
    labels = {"fw": {"dj-fw": "경계 방화벽"}, "ip": {}}
    flow = {"id": "N16", "src_label": "공격자 PC", "dst_label": "릴리스 창구"}
    assert result.result_fields(row, flow, labels)["flow_id"] == "N16"
    assert result.result_fields(row, None, labels)["flow_id"] is None

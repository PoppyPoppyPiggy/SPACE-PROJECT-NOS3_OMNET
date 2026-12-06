"""결과 칸 조립(console/result.py): 증거만 아는 conns 위에 정책 맥락을 더해 다섯 칸을 만든다."""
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
    assert f["meaning"] == "승인 우회 금지"   # 흐름이 담아 온 원칙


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
    assert f["evidence"] == "Observed at Mission operations control-room switch, jn_ctl"       # 이름을 모르는 키는 그대로 둔다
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
    assert out[0]["dst_ip"] == "10.20.0.9"   # 기존 칸 보존


def test_match_flow_prefers_kind_matching_outcome():
    # 같은 도착·포트에 허용(F1)과 차단(N15)이 함께 있다. 연결에는 src_ip가 없으므로,
    # 결과(차단/통과)로 올바른 흐름을 고른다 — 아니면 차단된 연결에 허용 흐름 의미가 붙는다.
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
    # 결과가 모호하면(확인 안 됨) 첫 후보로 둔다.
    assert result.match_flow({**base, "result": "no-reply"}, flows, bindings)["id"] == "F1"


def test_match_flow_uses_src_when_known():
    # 같은 도착·포트를 막는 차단 흐름이 둘(N5·N15). 보는 노드(src)로 올바른 쪽을 고른다.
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
    # src를 모르면 결과로만 가른다(첫 차단 후보).
    assert result.match_flow(base, flows, bindings)["id"] == "N5"


def test_flow_meaning_block_leads_with_principle_name():
    # 실제 explain 모양: flows.<id> = {stage, p, why}, principles.<p> = {name, plain}
    principles = {"5": {"name": "승인 우회 금지", "plain": "…"}}
    info = {"stage": "intake", "p": "5", "why": "침해된 PC가 위조 요청을 보낸다"}
    # 차단 흐름은 원칙 이름을 앞세운다
    assert result.flow_meaning(info, principles, True) == "승인 우회 금지"
    # 원칙 참조가 없으면 why로 떨어진다(안 터짐)
    assert result.flow_meaning({"why": "그냥 이유"}, principles, True) == "그냥 이유"
    # 허용 흐름은 why
    assert result.flow_meaning({"p": "5", "why": "업무 설명"}, principles, False) == "업무 설명"
    # 아무 정보 없으면 None
    assert result.flow_meaning(None, principles, True) is None


def test_match_flow_no_flow_for_this_src_returns_none():
    # 보는 노드(src)가 정책에 없는 목적지로 보냈다(수동 탐침). 다른 출발지의 흐름을 빌리지 않는다.
    flows = [{"id": "N6", "src": "test-gw", "dst": "gn-ccs", "proto": "tcp", "port": 443,
              "kind": "block", "src_label": "시험 DMZ 중계", "dst_label": "위성 시험 관제(CCS)"}]
    bindings = {"gn-ccs": "10.20.0.5"}
    row = {"dst_ip": "10.20.0.5", "l4": "tcp", "port": 443, "result": "blocked", "src": "atk-it"}
    assert result.match_flow(row, flows, bindings) is None   # atk-it의 흐름이 없다 → 흐름 없음
    assert result.match_flow({**row, "src": "test-gw"}, flows, bindings)["id"] == "N6"   # src 맞으면 찾는다


def test_fields_carry_the_matched_flow_id():
    row = {"dst_ip": "10.30.35.10", "l4": "tcp", "port": 443, "result": "blocked", "fw": "dj-fw", "sites": []}
    labels = {"fw": {"dj-fw": "경계 방화벽"}, "ip": {}}
    flow = {"id": "N16", "src_label": "공격자 PC", "dst_label": "릴리스 창구"}
    assert result.result_fields(row, flow, labels)["flow_id"] == "N16"
    assert result.result_fields(row, None, labels)["flow_id"] is None

"""시나리오 탭의 Attack Flow: 빌더 파일(.afb)을 상자와 연결로 읽는다(console/attackflow.py)."""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import attackflow  # noqa: E402


def block(kind, inst, props, anchors):
    return {"id": kind, "instance": inst, "properties": props, "anchors": anchors}


def doc():
    """행위 → 조건(참) → 행위, 그리고 선이 한쪽만 붙은 것 하나."""
    return {"schema": "attack_flow_v2", "layout": {"a1": [0, 0], "c1": [0, 300]}, "objects": [
        {"id": "flow", "instance": "f", "properties": [["name", "흐름"], ["author", [["name", "작성자"]]], ["scope", "other"]], "objects": []},
        block("action", "a1", [["name", "공급망"], ["ttp", [["tactic", "ST0003 초기 접근"], ["technique", "IA-0001.02 Software Supply Chain"]]],
                               ["description", "설명"]], {"270": "a1-270"}),
        block("condition", "c1", [["description", "탑재된다"]], {"90": "c1-90", "branch:True": "c1-t"}),
        block("action", "a2", [["name", "옛 형식"], ["tactic_id", "TA0001"], ["technique_id", "T1133"]], {"90": "a2-90"}),
        block("OR_operator", "o1", [["operator", "OR"]], {}),
        {"id": "vertical_anchor", "instance": "a1-270", "latches": ["l1s"]},
        {"id": "vertical_anchor", "instance": "c1-90", "latches": ["l1t"]},
        {"id": "vertical_anchor", "instance": "c1-t", "latches": ["l2s", "l3s"]},
        {"id": "vertical_anchor", "instance": "a2-90", "latches": ["l2t"]},
        {"id": "dynamic_line", "instance": "L1", "source": "l1s", "target": "l1t", "handles": []},
        {"id": "dynamic_line", "instance": "L2", "source": "l2s", "target": "l2t", "handles": []},
        {"id": "dynamic_line", "instance": "L3", "source": "l3s", "target": "nowhere", "handles": []},
    ]}


def test_lines_resolve_to_the_blocks_at_both_ends():
    flow = attackflow.parse(doc())
    assert flow["name"] == "흐름" and flow["author"] == "작성자"
    assert flow["links"] == [{"src": "a1", "dst": "c1"}, {"src": "c1", "dst": "a2", "branch": "True"}]   # 한쪽만 붙은 선은 뺀다
    by = {n["id"]: n for n in flow["nodes"]}
    assert (by["a1"]["tactic_id"], by["a1"]["tactic"], by["a1"]["technique_id"]) == ("ST0003", "초기 접근", "IA-0001.02")
    assert (by["a2"]["tactic_id"], by["a2"]["technique_id"]) == ("TA0001", "T1133")   # 옛 속성 이름도 읽는다
    assert by["c1"]["name"] == "탑재된다" and (by["c1"]["x"], by["c1"]["y"]) == (0, 300)
    assert by["o1"]["kind"] == "operator" and by["o1"]["name"] == "OR"


def test_only_flow_files_inside_the_folder_are_served(tmp_path):
    (tmp_path / "one.afb").write_text(json.dumps(doc()), encoding="utf-8")
    (tmp_path / "one.png").write_bytes(b"png")
    (tmp_path / "broken.afb").write_text("{", encoding="utf-8")
    (tmp_path / "notes.md").write_text("x", encoding="utf-8")
    flows = attackflow.list_flows(tmp_path)
    assert [f["id"] for f in flows] == ["broken", "one"]
    assert flows[0]["nodes"] == [] and flows[0]["error"]          # 읽지 못한 파일은 까닭을 담고 목록에 남는다
    assert flows[1]["files"] == {"afb": "one.afb", "png": "one.png"}
    assert attackflow.file_path(tmp_path, "one.afb") == tmp_path / "one.afb"
    for bad in ("../one.afb", "notes.md", "missing.afb", "", "one.afb/x"):
        assert attackflow.file_path(tmp_path, bad) is None

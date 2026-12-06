"""쉬운 설명 원천(sot/ot_target/explain.yaml): 모든 노드·구역 수준에 풀이가 있고, 화면이 쓰는 칸이 다 있다."""
import re
from pathlib import Path

import yaml

from test_no_region_names import REGIONS   # 지역 이름 목록은 그 가드 시험 한 곳에만 둔다

REPO = Path(__file__).resolve().parents[2]
SOT = REPO / "sot" / "ot_target"
EX = yaml.safe_load((SOT / "explain.yaml").read_text(encoding="utf-8"))
TOPO = yaml.safe_load((SOT / "topology.yaml").read_text(encoding="utf-8"))
FIELDS = ("what", "does", "normal", "watch")


def test_every_node_has_a_plain_explanation():
    missing = [n["id"] for n in TOPO["nodes"] if n["id"] not in EX["systems"] and n["role"] not in EX["roles"]]
    assert missing == []


def test_every_explanation_has_all_four_fields():
    for key, e in {**EX["systems"], **EX["roles"]}.items():
        assert all(isinstance(e.get(f), str) and e[f].strip() for f in FIELDS), key


def test_systems_only_name_real_nodes():
    ids = {n["id"] for n in TOPO["nodes"]}
    assert set(EX["systems"]) <= ids


def test_every_zone_level_is_explained():
    levels = {f"{float(z['level']):g}" for z in TOPO["zones"]}
    assert levels <= set(EX["levels"])


def test_nos3_steps_match_console_spec():
    spec = yaml.safe_load((REPO / "live_ot" / "console.yaml").read_text(encoding="utf-8"))["nos3"]
    keys = {f"{h['flow']}@{h['site']}" for h in spec["up"] + spec["down"]}
    assert keys == set(EX["nos3_steps"])


def test_glossary_entries_are_complete():
    assert len(EX["glossary"]) >= 20
    assert all(g["term"] and g["plain"] for g in EX["glossary"])


def test_plain_name_adds_something_beyond_the_label():
    """툴팁·카드에 같은 말이 두 번 나오지 않게 한다."""
    labels = {n["id"]: n.get("label") for n in TOPO["nodes"]}
    assert [k for k, v in EX["systems"].items() if v["what"] == labels.get(k)] == []


def test_glossary_terms_are_text():
    assert all(isinstance(g["term"], str) for g in EX["glossary"])


POLICY = yaml.safe_load((SOT / "policy.yaml").read_text(encoding="utf-8"))


def test_every_policy_flow_has_a_supply_chain_reason():
    ids = [f["id"] for f in POLICY["flows"]]
    assert sorted(EX["flows"]) == sorted(ids)
    stages = {s["key"] for s in EX["stages"]}
    for f in POLICY["flows"]:
        e = EX["flows"][f["id"]]
        assert e["stage"] in stages and e["why"]
        if f["expect"] == "deny":
            assert e["p"] in EX["principles"], f["id"]


def test_workflow_steps_and_db_links_name_real_flows():
    ids = {f["id"] for f in POLICY["flows"]}
    assert all(set(v) <= ids for v in EX["workflow_steps"].values())
    assert all(link["flow"] in ids for link in EX["db_links"])


def test_sparta_maps_every_deny_flow_to_known_techniques():
    sp = EX["sparta"]
    deny = {f["id"] for f in POLICY["flows"] if f["expect"] == "deny"}
    assert set(sp["flows"]) == deny
    for flow, techs in sp["flows"].items():
        assert techs and all(t in sp["techniques"] for t in techs), flow
    for tid, t in sp["techniques"].items():
        assert tid.split("-")[0] in sp["tactics"] and t["en"] and t["ko"], tid
    assert "{id}" in sp["url"]


def test_sparta_attack_steps_are_the_attackers_deny_flows():
    sp = EX["sparta"]
    by_id = {f["id"]: f for f in POLICY["flows"]}
    gated = [s for s in sp["attacks"] if s.get("flow")]
    assert gated and all(s["technique"] in sp["techniques"] for s in sp["attacks"])
    for s in gated:
        f = by_id[s["flow"]]
        assert f["src"] == sp["attacker"] and f["expect"] == "deny", s["flow"]
        assert s["technique"] in sp["flows"][s["flow"]]
    # 공격자가 시작하는 차단 흐름은 모두 단계로 보인다
    assert {f["id"] for f in POLICY["flows"] if f["src"] == sp["attacker"]} == {s["flow"] for s in gated}


def test_no_text_is_cut_at_a_comma():
    """흐름 매핑({…}) 안의 따옴표 없는 글은 쉼표에서 끊기고, 나머지가 값 없는 키가 된다. 쉼표를 쓴 글은 따옴표로 감싼다."""
    cut = []

    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items():
                if v is None:
                    cut.append(f"{path}/{k}")
                walk(v, f"{path}/{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, f"{path}[{i}]")
    walk(EX, "")
    assert cut == []


def test_seats_point_at_real_nodes_and_blocked_paths():
    ids = {n["id"] for n in TOPO["nodes"]}
    flows = {f["id"]: f for f in POLICY["flows"]}
    assert set(EX["seats"]) <= ids
    atk = EX["seats"]["atk-it"]
    attack_flows = {a["flow"] for a in EX["sparta"]["attacks"] if "flow" in a}
    assert {p["flow"] for p in atk["paths"]} == attack_flows
    assert all(flows[p["flow"]]["src"] == "atk-it" and flows[p["flow"]]["expect"] == "deny" for p in atk["paths"])
    assert {p["touches"] for p in atk["paths"]} <= set(atk["meaning"]) == {"dt", "impact", "none"}
    assert all(set(m) == {"차단", "차단 실패"} for m in atk["meaning"].values())


def test_every_blocked_path_has_an_impact_line():
    deny = {f["id"] for f in POLICY["flows"] if f["expect"] == "deny"}
    for fid in deny:
        e = EX["flows"][fid]
        assert isinstance(e.get("impact"), str) and e["impact"].strip(), fid
    # 영향 칸은 막아야 할 경로에만 붙는다
    allow = {f["id"] for f in POLICY["flows"] if f["expect"] != "deny"}
    assert [fid for fid in allow if "impact" in EX["flows"][fid]] == []


FLOW_CODE = re.compile(r"(?<![A-Za-z0-9])[FNOSC][0-9]{1,2}[a-e]?(?![A-Za-z0-9])")


def test_impact_lines_name_roles_not_regions_or_codes():
    """영향 문구는 지역 이름(목록은 test_no_region_names.py) 대신 역할을 쓰고 흐름 번호를 내지 않는다.
    역할 낱말은 화면의 다른 글(까닭·원칙·셸 자리)과 같게 쓴다: manufacturing and test organisation(test organisation만 쓰지 않음),
    business network PC(office network PC 아님).
    수신 서버가 자리표시자인 두 경로(N15·N16)는 연결 여부만 확인한다고 밝힌다."""
    lines = {fid: e["impact"] for fid, e in EX["flows"].items() if "impact" in e}
    assert [fid for fid, t in lines.items() if REGIONS.search(t)] == []
    assert [fid for fid, t in lines.items() if FLOW_CODE.search(t)] == []
    other_words = re.compile(r"(?<!manufacturing and )test organi[sz]ation|office network", re.I)
    assert [fid for fid, t in lines.items() if other_words.search(t)] == []
    assert [fid for fid in ("N15", "N16") if "checks only whether the connection is made" not in lines[fid]] == []


def test_policy_section_principles_show_no_flow_codes():
    """원칙 목록은 망 정책 표 안에 글자로 보인다. 흐름 번호는 화면에 내지 않는다(툴팁에만)."""
    assert [k for k, p in EX["principles"].items() if FLOW_CODE.search(p["name"] + p["plain"])] == []


CODE = re.compile(r"(?<![A-Za-z0-9])[FNOSC][0-9]{1,2}[a-e]?(?![A-Za-z0-9])")


def _strings(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from _strings(v, f"{path}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from _strings(v, f"{path}[{i}]")
    elif isinstance(x, str):
        yield path, x


def test_no_flow_code_inside_visible_explain_text():
    """정책 흐름 코드(F0a·N5…)는 문장 속에 오지 않는다. 값이 코드 하나뿐인 칸은 데이터 참조라 괜찮다."""
    bad = [p for p, s in _strings(EX) if CODE.search(s) and not CODE.fullmatch(s.strip())]
    assert bad == []


def test_acceptance_points_reference_real_flows_and_digest_links():
    """인수 점검은 실제 정책 흐름과, db_links에 있는 해시값 쌍만 가리킨다."""
    policy = yaml.safe_load((SOT / "policy.yaml").read_text(encoding="utf-8"))
    flows = {f["id"] for f in policy["flows"]}
    links = {(l["from"], l["to"]): l["flow"] for l in EX["db_links"]}
    stages = {s["key"] for s in EX["stages"]}
    assert EX["acceptance"]
    for a in EX["acceptance"]:
        assert a["flow"] in flows and a["stage"] in stages and a["point"].strip() and a["plain"].strip()
        assert links.get((a["left"], a["right"])) == a["flow"], a


def test_every_route_to_block_says_where_a_failed_block_is_checked():
    """막아야 할 경로마다 touches(dt · impact · none)가 있고, 공격자 자리 카드의 값과 같다."""
    policy = yaml.safe_load((SOT / "policy.yaml").read_text(encoding="utf-8"))
    deny = [f["id"] for f in policy["flows"] if f["expect"] == "deny"]
    got = {i: EX["flows"][i].get("touches") for i in deny}
    assert set(got.values()) == {"dt", "impact", "none"} and all(got.values()), got
    assert all("touches" not in EX["flows"][f["id"]] for f in policy["flows"] if f["expect"] != "deny")
    for path in EX["seats"]["atk-it"]["paths"]:
        assert got[path["flow"]] == path["touches"], path

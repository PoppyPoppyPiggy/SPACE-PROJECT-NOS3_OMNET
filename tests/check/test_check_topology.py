"""Tests for check_topology.py.

Build a small baseline SoT (one site, L4·L3.5·L3·L2), break one rule on purpose in each test,
and check that exactly that rule is caught. The two real SoTs (current_02, ot_target) are checked
separately against the figures and expected results in document 02. Expected values come from the design document and hand calculation, not from the checker code.
"""
import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "check"))
import check_topology as ct  # noqa: E402


def base_sot() -> dict:
    topology = {
        "meta": {"name": "fixture", "status": "proposal", "source": "test", "profile": "ot"},
        "sites": [{"id": "a", "name": "A", "role": "test"}],
        "zones": [
            {"id": "a-ent", "site": "a", "level": 4, "transit": False, "sl_t": 2},
            {"id": "a-dmz", "site": "a", "level": 3.5, "transit": False, "sl_t": 2},
            {"id": "a-ops", "site": "a", "level": 3, "transit": False, "sl_t": 2},
            {"id": "a-sup", "site": "a", "level": 2, "transit": False, "sl_t": 3},
        ],
        "nodes": [
            {"id": "fw1", "role": "firewall"},
            {"id": "fw2", "role": "firewall"},
            {"id": "ent-sw", "role": "switch", "zone": "a-ent"},
            {"id": "dmz-sw", "role": "switch", "zone": "a-dmz"},
            {"id": "ops-sw", "role": "switch", "zone": "a-ops"},
            {"id": "sup-sw", "role": "switch", "zone": "a-sup"},
            {"id": "e1", "role": "server", "zone": "a-ent"},
            {"id": "d1", "role": "server", "zone": "a-dmz"},
            {"id": "o1", "role": "server", "zone": "a-ops"},
            {"id": "s1", "role": "host", "zone": "a-sup"},
        ],
        "links": [
            {"id": "L1", "a": "fw1.eth0", "b": "ent-sw.p0"},
            {"id": "L2", "a": "fw1.eth1", "b": "dmz-sw.p0"},
            {"id": "L3", "a": "fw1.eth2", "b": "ops-sw.p0"},
            {"id": "L4", "a": "ops-sw.p2", "b": "fw2.eth0"},
            {"id": "L5", "a": "fw2.eth1", "b": "sup-sw.p0"},
            {"id": "L6", "a": "ent-sw.p1", "b": "e1.eth0"},
            {"id": "L7", "a": "dmz-sw.p1", "b": "d1.eth0"},
            {"id": "L8", "a": "ops-sw.p1", "b": "o1.eth0"},
            {"id": "L9", "a": "sup-sw.p1", "b": "s1.eth0"},
        ],
    }
    for link in topology["links"]:
        link.update(channel="Eth1G", length_m=30, length_source="assumed")
    ipam = {
        "subnets": [
            {"id": "ent", "prefix": "10.1.40.0/24"},
            {"id": "dmz", "prefix": "10.1.35.0/24"},
            {"id": "ops", "prefix": "10.1.30.0/24"},
            {"id": "sup", "prefix": "10.1.20.0/24"},
        ],
        "interfaces": [
            {"if": "fw1.eth0", "addr": "10.1.40.1/24"},
            {"if": "fw1.eth1", "addr": "10.1.35.1/24"},
            {"if": "fw1.eth2", "addr": "10.1.30.1/24"},
            {"if": "fw2.eth0", "addr": "10.1.30.2/24"},
            {"if": "fw2.eth1", "addr": "10.1.20.1/24"},
            {"if": "e1.eth0", "addr": "10.1.40.10/24"},
            {"if": "d1.eth0", "addr": "10.1.35.10/24"},
            {"if": "o1.eth0", "addr": "10.1.30.10/24"},
            {"if": "s1.eth0", "addr": "10.1.20.10/24"},
        ],
        "endpoints": [
            {"node": "e1", "gateway": "10.1.40.1"},
            {"node": "d1", "gateway": "10.1.35.1"},
            {"node": "o1", "gateway": "10.1.30.1", "routes": [{"prefix": "10.1.20.0/24", "via": "10.1.30.2"}]},
            {"node": "s1", "gateway": "10.1.20.1"},
        ],
    }
    policy = {
        "conduits": [
            {"id": "c-ent-dmz", "device": "fw1", "zones": ["a-ent", "a-dmz"],
             "rules": [{"in": "a-ent", "out": "a-dmz", "src": "e1", "dst": "d1", "proto": "tcp", "port": 443}]},
            {"id": "c-dmz-ops", "device": "fw1", "zones": ["a-dmz", "a-ops"],
             "rules": [{"in": "a-ops", "out": "a-dmz", "src": "o1", "dst": "d1", "proto": "tcp", "port": 443}]},
            {"id": "c-ops-sup", "device": "fw2", "zones": ["a-ops", "a-sup"],
             "rules": [{"in": "a-sup", "out": "a-ops", "src": "s1", "dst": "o1", "proto": "tcp", "port": 443}]},
        ],
        "flows": [
            {"id": "A1", "src": "e1", "dst": "d1", "proto": "tcp", "port": 443, "expect": "allow"},
            {"id": "A2", "src": "o1", "dst": "d1", "proto": "tcp", "port": 443, "expect": "allow"},
            {"id": "A3", "src": "s1", "dst": "o1", "proto": "tcp", "port": 443, "expect": "allow"},
            {"id": "N1", "src": "e1", "dst": "o1", "proto": "tcp", "port": 443, "expect": "deny"},
            {"id": "N2", "src": "d1", "dst": "o1", "proto": "tcp", "port": 443, "expect": "deny"},
            {"id": "N3", "src": "e1", "dst": "s1", "proto": "tcp", "port": 443, "expect": "deny"},
        ],
    }
    return {"topology": topology, "ipam": ipam, "policy": policy}


def base_rules() -> dict:
    with (REPO / "sot" / "rules" / "ot.yaml").open(encoding="utf-8") as fh:
        rules = yaml.safe_load(fh)
    rules["redundancy"] = {"zone_internal_levels": [], "dual_homing_levels": [], "spof_requires_acceptance": False}
    return rules


def run(tmp_path: Path, sot: dict, rules: dict | None = None) -> ct.Report:
    d = tmp_path / "sot"
    d.mkdir(exist_ok=True)
    for part in ("topology", "ipam", "policy"):
        (d / f"{part}.yaml").write_text(yaml.safe_dump(sot[part], allow_unicode=True), encoding="utf-8")
    rules_path = tmp_path / "rules.yaml"
    rules_path.write_text(yaml.safe_dump(rules or base_rules(), allow_unicode=True), encoding="utf-8")
    return ct.run(d, rules_path)


def rules_hit(rep: ct.Report) -> set[str]:
    return {f.rule for f in rep.errors()}


def node(sot: dict, nid: str) -> dict:
    return next(n for n in sot["topology"]["nodes"] if n["id"] == nid)


def add_link(sot: dict, lid: str, a: str, b: str) -> None:
    sot["topology"]["links"].append(
        {"id": lid, "a": a, "b": b, "channel": "Eth1G", "length_m": 30, "length_source": "assumed"})


# ------------------------------------------------------------- baseline

def test_base_fixture_has_no_errors(tmp_path):
    rep = run(tmp_path, base_sot())
    assert rep.errors() == [], [f.message for f in rep.errors()]
    assert {e["id"]: e["result"] for e in rep.flows} == {k: "PASS" for k in ("A1", "A2", "A3", "N1", "N2", "N3")}


# ------------------------------------------------------------- schema·references·types

def test_schema_rejects_unknown_field(tmp_path):
    sot = base_sot()
    node(sot, "e1")["colour"] = "red"
    assert rules_hit(run(tmp_path, sot)) == {"S0"}


def test_unknown_zone_reference(tmp_path):
    sot = base_sot()
    node(sot, "e1")["zone"] = "nowhere"
    assert "G9" in rules_hit(run(tmp_path, sot))


def test_duplicate_node_id(tmp_path):
    sot = base_sot()
    sot["topology"]["nodes"].append({"id": "e1", "role": "server", "zone": "a-ent"})
    assert "G9" in rules_hit(run(tmp_path, sot))


def test_firewall_must_not_have_zone(tmp_path):
    sot = base_sot()
    node(sot, "fw1")["zone"] = "a-ent"
    assert "G9" in rules_hit(run(tmp_path, sot))


def test_type_must_match_role(tmp_path):
    sot = base_sot()
    node(sot, "ent-sw")["type"] = "DtRouter"
    assert rules_hit(run(tmp_path, sot)) == {"G10"}


# ------------------------------------------------------------- links·channels·L2

def test_server_cannot_attach_to_firewall(tmp_path):
    sot = base_sot()
    sot["topology"]["links"] = [l for l in sot["topology"]["links"] if l["id"] != "L6"]
    add_link(sot, "L6", "fw1.eth3", "e1.eth0")
    assert "G3" in rules_hit(run(tmp_path, sot))


def test_unknown_channel(tmp_path):
    sot = base_sot()
    sot["topology"]["links"][0]["channel"] = "Eth25G"
    assert rules_hit(run(tmp_path, sot)) == {"G7"}


def triangle(sot: dict, stp: str | None) -> None:
    for sid in ("sup-sw2", "sup-sw3"):
        sot["topology"]["nodes"].append({"id": sid, "role": "switch", "zone": "a-sup"})
    add_link(sot, "T1", "sup-sw.p2", "sup-sw2.p0")
    add_link(sot, "T2", "sup-sw2.p1", "sup-sw3.p0")
    add_link(sot, "T3", "sup-sw3.p1", "sup-sw.p3")
    if stp:
        for sid in ("sup-sw", "sup-sw2", "sup-sw3"):
            node(sot, sid)["stp"] = stp


def test_switch_loop_without_stp(tmp_path):
    sot = base_sot()
    triangle(sot, None)
    assert rules_hit(run(tmp_path, sot)) == {"G4"}


# ------------------------------------------------------------- zones·conduits

def test_uncontrolled_zone_boundary(tmp_path):
    sot = base_sot()
    add_link(sot, "X1", "ent-sw.p2", "dmz-sw.p2")
    hit = rules_hit(run(tmp_path, sot))
    assert "G8" in hit


def test_conduit_zone_without_physical_leg(tmp_path):
    sot = base_sot()
    sot["policy"]["conduits"].append(
        {"id": "c-ops-sup-bad", "device": "fw1", "zones": ["a-ops", "a-sup"], "rules": []})
    assert "G8" in rules_hit(run(tmp_path, sot))


def test_conduit_between_non_adjacent_levels(tmp_path):
    sot = base_sot()
    sot["policy"]["conduits"].append(
        {"id": "c-ent-ops", "device": "fw1", "zones": ["a-ent", "a-ops"], "rules": []})
    assert "G11" in rules_hit(run(tmp_path, sot))


def chain_rules_e1_to_s1(sot: dict) -> None:
    rule = {"src": "e1", "dst": "s1", "proto": "tcp", "port": 443}
    conduits = {c["id"]: c for c in sot["policy"]["conduits"]}
    conduits["c-ent-dmz"]["rules"].append({"in": "a-ent", "out": "a-dmz", **rule})
    conduits["c-dmz-ops"]["rules"].append({"in": "a-dmz", "out": "a-ops", **rule})
    conduits["c-ops-sup"]["rules"].append({"in": "a-ops", "out": "a-sup", **rule})


def set_transit(sot: dict, *zone_ids: str) -> None:
    for z in sot["topology"]["zones"]:
        if z["id"] in zone_ids:
            z["transit"] = True


def test_forbidden_reach_when_intermediate_zones_are_transit(tmp_path):
    # Chaining the adjacent-level rules (L4→L3.5→L3→L2) opens L4→L2.
    # If all middle zones are transit, nothing stops this.
    sot = base_sot()
    chain_rules_e1_to_s1(sot)
    set_transit(sot, "a-dmz", "a-ops")
    rep = run(tmp_path, sot)
    assert any(f.rule == "G11" and "e1" in f.message and "s1" in f.message for f in rep.errors())
    assert any(f.rule == "G1" and f.message.startswith("N3") for f in rep.errors())


def test_dmz_termination_alone_blocks_the_chain(tmp_path):
    # Even with L3 open as transit, the same rule chain is blocked when the DMZ has transit=false.
    sot = base_sot()
    chain_rules_e1_to_s1(sot)
    set_transit(sot, "a-ops")
    assert run(tmp_path, sot).errors() == []


# ------------------------------------------------------------- flows

def test_allow_flow_without_rule_fails(tmp_path):
    sot = base_sot()
    sot["policy"]["flows"].append({"id": "A9", "src": "e1", "dst": "o1", "proto": "tcp", "port": 443, "expect": "allow"})
    rep = run(tmp_path, sot)
    assert rules_hit(rep) == {"G1"}


def test_deny_flow_that_is_reachable_fails(tmp_path):
    sot = base_sot()
    sot["policy"]["conduits"][1]["rules"].append(
        {"in": "a-dmz", "out": "a-ops", "src": "d1", "dst": "o1", "proto": "tcp", "port": 443})
    rep = run(tmp_path, sot)
    assert any(f.rule == "G1" and f.message.startswith("N2") for f in rep.errors())


def test_rule_port_must_match(tmp_path):
    sot = base_sot()
    sot["policy"]["conduits"][0]["rules"][0]["port"] = 8443
    rep = run(tmp_path, sot)
    assert any(f.rule == "G1" and f.message.startswith("A1") for f in rep.errors())


# ------------------------------------------------------------- redundancy

def test_redundant_zone_with_single_switch(tmp_path):
    rules = base_rules()
    rules["redundancy"]["zone_internal_levels"] = [2]
    rep = run(tmp_path, base_sot(), rules)
    assert any(f.rule == "G2" and "a-sup" in f.message for f in rep.errors())


def test_redundant_zone_chain_has_articulation_point(tmp_path):
    rules = base_rules()
    rules["redundancy"]["zone_internal_levels"] = [2]
    sot = base_sot()
    for sid in ("sup-sw2", "sup-sw3"):
        sot["topology"]["nodes"].append({"id": sid, "role": "switch", "zone": "a-sup"})
    add_link(sot, "T1", "sup-sw.p2", "sup-sw2.p0")
    add_link(sot, "T2", "sup-sw2.p1", "sup-sw3.p0")
    msgs = [f.message for f in run(tmp_path, sot, rules).errors("G2")]
    assert any("cut vertex sup-sw2" in m for m in msgs)
    assert any("bridge link" in m for m in msgs)


def test_redundant_zone_ring_passes(tmp_path):
    rules = base_rules()
    rules["redundancy"]["zone_internal_levels"] = [2]
    sot = base_sot()
    triangle(sot, "rstp")
    assert run(tmp_path, sot, rules).errors() == []


def test_spof_needs_acceptance(tmp_path):
    rules = base_rules()
    rules["redundancy"]["spof_requires_acceptance"] = True
    sot = base_sot()
    msgs = [f.message for f in run(tmp_path, sot, rules).errors("G2")]
    spofs = {re.match(r"single point of failure (\S+) has ", m).group(1) for m in msgs}
    # Hand calculation: fw1 (splits the site in three), ops-sw (between fw1 and fw2), fw2 (cuts off sup)
    assert spofs == {"fw1", "ops-sw", "fw2"}
    for nid in spofs:
        node(sot, nid)["spof_accepted"] = "Acceptance reason for the test"
    assert run(tmp_path, sot, rules).errors() == []


# ------------------------------------------------------------- addresses

def test_duplicate_address(tmp_path):
    sot = base_sot()
    sot["ipam"]["interfaces"][7]["addr"] = "10.1.30.1/24"  # fw1.eth2 address on o1
    assert any("duplicate address" in f.message for f in run(tmp_path, sot).errors("G5"))


def test_address_outside_segment_subnet(tmp_path):
    sot = base_sot()
    sot["ipam"]["interfaces"][7]["addr"] = "10.1.31.10/24"
    assert "G5" in rules_hit(run(tmp_path, sot))


def test_gateway_must_be_router_on_same_segment(tmp_path):
    sot = base_sot()
    sot["ipam"]["endpoints"][0]["gateway"] = "10.1.40.99"
    assert rules_hit(run(tmp_path, sot)) == {"G5"}


def test_route_via_l1_firewall_address_is_rejected(tmp_path):
    sot = base_sot()
    sot["ipam"]["endpoints"][0]["routes"] = [{"prefix": "10.1.20.0/24", "via": "10.1.30.2"}]
    assert rules_hit(run(tmp_path, sot)) == {"G5"}


def test_overlapping_subnets(tmp_path):
    sot = base_sot()
    sot["ipam"]["subnets"].append({"id": "wide", "prefix": "10.1.0.0/16"})
    assert any("overlap" in f.message for f in run(tmp_path, sot).errors("G5"))


def test_router_with_two_interfaces_on_one_segment(tmp_path):
    sot = base_sot()
    add_link(sot, "X2", "fw1.eth3", "ent-sw.p3")
    sot["ipam"]["interfaces"].append({"if": "fw1.eth3", "addr": "10.1.40.2/24"})
    assert any("same L2 segment" in f.message for f in run(tmp_path, sot).errors("G5"))


def test_public_address_outside_allowed_range(tmp_path):
    sot = base_sot()
    sot["ipam"]["subnets"][0]["prefix"] = "192.0.2.0/24"
    for item in sot["ipam"]["interfaces"]:
        item["addr"] = item["addr"].replace("10.1.40.", "192.0.2.")
    sot["ipam"]["endpoints"][0]["gateway"] = "192.0.2.1"
    assert rules_hit(run(tmp_path, sot)) == {"G12"}


# ------------------------------------------------------------- real SoT

def test_current_02_counts_match_design_document():
    # Document 02 §3: 24 nodes, 23 links, 13 subnets, 29 L3 interfaces, 46 ports
    rep = ct.run(REPO / "sot" / "current_02")
    s = rep.stats
    assert (s["nodes"], s["links"], s["subnets_used"], s["l3_interfaces"], s["ports"]) == (24, 23, 13, 29, 46)


def test_current_02_fails_exactly_the_gaps_it_declares():
    # Document 02 §1: a single core tree does not meet G2; no firewall at the organisation boundary, so G8 does not apply
    rep = ct.run(REPO / "sot" / "current_02")
    assert rules_hit(rep) == {"G2", "G8"}


def test_ot_target_passes_all_rules():
    rep = ct.run(REPO / "sot" / "ot_target")
    assert rep.errors() == [], [f.message for f in rep.errors()]
    assert rep.warnings() == [], [f.message for f in rep.warnings()]


def test_ot_target_blocks_original_02_call_directions():
    rep = ct.run(REPO / "sot" / "ot_target")
    results = {e["id"]: (e["expect"], e["result"]) for e in rep.flows}
    for fid in ("N1", "N2", "N3", "N4"):
        assert results[fid] == ("deny", "PASS")


def test_warns_when_static_route_prefers_firewall_without_rule(tmp_path):
    # fw3 is 10G, so it is shorter by the configurator weight, but it has no allow rule. A policy path (fw1) exists,
    # so the flow itself passes, and a warning must say that the static route can pick the blocked side.
    sot = base_sot()
    sot["topology"]["nodes"].append({"id": "fw3", "role": "firewall"})
    add_link(sot, "P1", "ent-sw.p4", "fw3.eth0")
    add_link(sot, "P2", "fw3.eth1", "dmz-sw.p4")
    for link in sot["topology"]["links"]:
        if link["id"] in ("P1", "P2"):
            link["channel"] = "Eth10G"
    sot["ipam"]["interfaces"] += [{"if": "fw3.eth0", "addr": "10.1.40.3/24"},
                                  {"if": "fw3.eth1", "addr": "10.1.35.3/24"}]
    sot["policy"]["conduits"].append({"id": "c3", "device": "fw3", "zones": ["a-ent", "a-dmz"], "rules": []})
    rep = run(tmp_path, sot)
    assert rep.errors() == [], [f.message for f in rep.errors()]
    assert any(f.message.startswith("A1: shortest physical path") and "fw3" in f.message for f in rep.warnings("G1"))

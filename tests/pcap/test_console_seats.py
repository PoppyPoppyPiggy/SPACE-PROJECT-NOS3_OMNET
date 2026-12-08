"""Shell seat card: adds real commands and the last result per path to the seat content."""
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "console"))
import seats  # noqa: E402

EX = yaml.safe_load((REPO / "sot" / "ot_target" / "explain.yaml").read_text(encoding="utf-8"))

FLOWS = [{"id": "N16", "src": "atk-it", "dst": "rel-gw", "proto": "tcp", "port": 443},
         {"id": "N99", "src": "atk-it", "dst": "jn-fep", "proto": "udp", "port": 5100}]   # N99: fake path to look at the UDP branch
BIND = {"rel-gw": {"ip": "10.30.35.10"}, "jn-fep": {"ip": "10.30.40.12"}}


def test_attacker_paths_get_commands_impacts_and_last_results():
    seat = {"role": "Attacker", "note": "Compromise premise", "lede": "", "can_see": "", "meaning": {},
            "paths": [{"flow": "N16", "name": "Reach the operations organisation release gateway", "touches": "dt"},
                      {"flow": "N99", "name": "Reach the UDP gateway", "touches": "impact"}]}
    ex_flows = {"N16": {"why": "Forged release", "impact": "The operations acceptance fingerprint changes"}, "N99": {"why": "Command injection"}}
    conns = [{"fields": {"outcome": "Blocked", "flow_id": "N16", "where": "DT&E boundary firewall"}},
             {"fields": {"outcome": "Pass", "flow_id": "F0a"}}]
    v = seats.seat_view("atk-it", seat, FLOWS, ex_flows, BIND, {"nc"}, [], conns)
    n16, n99 = v["paths"]
    assert n16["cmd"].startswith("nc -w 3 10.30.35.10 443") and n16["impact"] == "The operations acceptance fingerprint changes"
    assert n16["last"]["outcome"] == "Blocked"
    assert n99["cmd"] is None and n99["impact"] == "Command injection" and n99["last"] is None
    unbound = seats.seat_view("atk-it", seat, FLOWS, ex_flows, {}, {"nc"}, [], [])   # receiver address unknown
    assert [p["cmd"] for p in unbound["paths"]] == [None, None]


def test_operator_buttons_resolve_to_node_commands_and_drop_missing_ones():
    seat = EX["seats"]["jn-mcs"]
    banner = [{"cmd": "python3 /sim/ot_sim.py nos3 10.30.20.12 7701 'CFS_RADIO TO_NOOP'", "why": "", "kind": "tool"}]
    v = seats.seat_view("jn-mcs", seat, [], {}, {}, set(), banner, [])
    buttons = v["steps"][1]["buttons"]
    assert buttons == [{"label": "Send NOOP command", "cmd": banner[0]["cmd"]}]     # there is no line for turning telemetry sending on, so it is left out
    assert v["steps"][0]["action"] == "read_settings"

"""Shell banner and quick commands: they show only the connections a node normally makes. The user finds the connections that should be blocked."""
import importlib.util
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("node_banner", REPO / "live_ot" / "tools" / "node_banner.py")
nb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nb)

POLICY = {"flows": [
    {"id": "N18", "src": "atk-it", "dst": "jn-fep", "proto": "tcp", "port": 5100, "expect": "deny"},
    {"id": "F1", "src": "atk-it", "dst": "dev-api", "proto": "tcp", "port": 443, "expect": "allow"},
]}
IP = {"atk-it": "10.10.40.11", "jn-fep": "10.30.10.10", "dev-api": "10.10.40.20"}


def test_flow_pairs_list_only_connections_the_policy_allows():
    pairs = nb.flow_pairs("atk-it", POLICY, IP)
    assert [why.split(" ")[0] for _, why in pairs] == ["F1"]
    assert not any("10.30.10.10" in cmd for cmd, _ in pairs)
    assert not any("blocked" in why for _, why in pairs)


def test_no_node_is_handed_a_connection_the_policy_blocks():
    """With the real policy and addresses: the source node of a connection that should be blocked gets the receiver's address and port neither in the quick commands nor in the shell banner."""
    _, policy, bindings = nb._load()
    ip = {k: v["ip"] for k, v in bindings.items()}
    checked = 0
    for f in policy["flows"]:
        if f["expect"] != "deny" or f["src"] not in ip or f["dst"] not in ip:
            continue
        target = re.compile(re.escape(ip[f["dst"]]) + r"[ :]" + str(f["port"]) + r"(?!\d)")
        shown = [c["cmd"] for c in nb.commands(f["src"])] + nb.banner(f["src"])
        assert not [s for s in shown if target.search(s)], f["id"]
        checked += 1
    assert checked >= 15

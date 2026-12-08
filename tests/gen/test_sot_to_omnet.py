"""Tests for the OMNeT++ input generator: the output matches the SoT and the host scripts keep the 02 §4 contract."""
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
GEN = REPO / "tools" / "gen" / "sot_to_omnet.py"


def gen(tmp_path, sot, network="Net", *extra):
    return subprocess.run([sys.executable, str(GEN), str(REPO / "sot" / sot), "--network", network, "-o", str(tmp_path),
                           *extra], capture_output=True, text=True)


def test_pilot_a_generation_matches_sot(tmp_path):
    assert gen(tmp_path, "pilot_a", "PilotA").returncode == 0
    ned = (tmp_path / "PilotA.ned").read_text()
    assert len(re.findall(r"^\s+\w+: (RealEndpoint|DtRouter|DtSwitch|DtHost) ", ned, re.M)) == 5
    assert len(re.findall(r"<-->", ned)) == 2 * 4
    assert "Eth100M { length = 100000m; }" in ned  # A3 bottleneck link
    b = json.loads((tmp_path / "bindings.json").read_text())["endpoints"]
    assert {e["node"] for e in b} == {"pa-client", "pa-server"}
    for e in b:
        assert all(len(e[k]) <= 15 for k in ("tap", "veth_host", "veth_ctr", "legacy_bridge"))  # IFNAMSIZ
        octets = [int(x) for x in e["ip"].split(".")]
        assert e["mac"] == "02:00:" + ":".join(f"{o:02x}" for o in octets)
    ini = (tmp_path / "generated.ini").read_text()
    for e in b:
        assert f'device = "{e["tap"]}"' in ini and f'address = "{e["mac"]}"' in ini


def test_host_scripts_follow_contract(tmp_path):
    assert gen(tmp_path, "pilot_a").returncode == 0
    up = (tmp_path / "net-up.sh").read_text()
    for f in ("net-up.sh", "net-down.sh"):
        assert subprocess.run(["bash", "-n", str(tmp_path / f)]).returncode == 0
    # 02 §4 (revised): veth and TAP are joined directly with tc. With a bridge, br_netfilter on the Docker host drops IPv4
    assert up.count('redirect {') == 0 and up.count("\nredirect ") == 4
    assert "type bridge" not in up
    assert up.count("check_no_ip") >= 3
    assert "ip addr add" not in up.replace('-n ip addr add', '')  # no address in the host namespace
    assert "network_mode none" in up


def test_net_down_succeeds_when_nothing_is_left(tmp_path):
    # If everything is removed (or nothing was there), it must end in success so that `sudo net-down.sh && run.sh down` reaches down.
    # Runs in an empty user and network namespace, so the real host interfaces are not touched.
    import pytest
    if subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode != 0:
        pytest.skip("cannot create a user namespace")
    assert gen(tmp_path, "pilot_a").returncode == 0
    r = subprocess.run(["unshare", "-rn", "bash", str(tmp_path / "net-down.sh")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_net_down_fails_when_a_tap_is_still_held(tmp_path):
    # If a running simulation holds the TAP (still visible after removal), it ends in failure and does not go on to the next step (down).
    # Fake ip: removal fails and only 'link show' succeeds = the TAP is still there.
    import os
    import pytest
    if subprocess.run(["unshare", "-r", "true"], capture_output=True).returncode != 0:
        pytest.skip("cannot create a user namespace")
    assert gen(tmp_path, "pilot_a").returncode == 0
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "ip").write_text('#!/bin/sh\ncase "$*" in "link show"*) exit 0;; *) exit 1;; esac\n')
    (fake / "ip").chmod(0o755)
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
    r = subprocess.run(["unshare", "-r", "bash", str(tmp_path / "net-down.sh")], capture_output=True, text=True, env=env)
    assert r.returncode == 1
    assert "could not be deleted" in r.stderr


def test_current_02_needs_explicit_acceptance_of_known_gaps(tmp_path):
    # The 02 structure states itself that it does not meet G2·G8 (02 §1). It is generated only when accepted explicitly, and this is kept in the output.
    assert gen(tmp_path / "a", "current_02").returncode != 0
    assert gen(tmp_path / "b", "current_02", "Net", "--accept", "G2").returncode != 0
    assert gen(tmp_path / "c", "current_02", "Net", "--accept", "G2,G8").returncode == 0
    assert "Known and accepted unmet rules: G2, G8" in (tmp_path / "c" / "Net.ned").read_text()


def test_ot_target_generates_firewall_acl_from_policy(tmp_path):
    assert gen(tmp_path, "ot_target", "LiveOt").returncode == 0
    ini = (tmp_path / "generated.ini").read_text()
    # OT&E cluster DMZ firewall: interface→zone; no rule from the DMZ into L3, only L3→DMZ (test-api→test-gw)
    assert '*.gn_fw_idmz.acl.zones = "eth0=gn-ent eth1=gn-dmz eth2=gn-ops eth3=gn-ops"' in ini
    rules = next(l for l in ini.splitlines() if l.startswith("*.gn_fw_idmz.acl.rules"))
    assert "gn-ops gn-dmz 10.20.30.10/32 10.20.35.10/32 tcp 443" in rules
    assert "gn-dmz gn-ops" not in rules
    assert ini.count(".acl.dropLog") == 8   # 7 firewalls + ground station antenna·RF (space link conduit)


def test_space_radio_link_generates_wireless_not_cable(tmp_path):
    """Space section: the S-band wireless link (J21) is generated as wlan0 + radioMedium, not as a NED cable connection."""
    assert gen(tmp_path, "ot_target", "LiveOt").returncode == 0
    ned = (tmp_path / "LiveOt.ned").read_text()
    ini = (tmp_path / "generated.ini").read_text()
    xml = (tmp_path / "ipv4config.xml").read_text()
    assert "radioMedium: ApskScalarRadioMedium" in ned
    assert "// J21" not in ned                                   # wireless has no connection line
    assert "jn_gs_rf: DtGroundStation" in ned and "jn_sat_rf: DtSatelliteRf" in ned
    assert 'hosts="jn_gs_rf" names="wlan0" address="10.30.2.1"' in xml
    assert '*.jn_gs_rf.acl.zones = "eth0=jn-ctl wlan0=jn-space"' in ini
    assert "jn-ctl jn-space 10.30.10.10/32 10.30.1.10/32 udp 8010" in ini
    assert '*.jn_gs_rf.mount.targetMobilityModule = "^.^.jn_sat_rf.orbit"' in ini


def test_ot_target_qtenv_shows_plain_explanations(tmp_path):
    """Qtenv node tooltips (tt), zone labels and the legend use the same wording source (explain.yaml) as the web console."""
    assert gen(tmp_path, "ot_target", "LiveOt").returncode == 0
    ned = (tmp_path / "LiveOt.ned").read_text()
    subs = re.findall(r'^\s+(\w+): \w+ \{ parameters: @display\("([^"]*)"\);', ned, re.M)
    assert subs and all("tt=" in d for _, d in subs)                       # an explanation for every device
    fds = dict(subs)["jn_fds"]
    assert "tt=Orbit determination and antenna pointing system — Computes the satellite position" in fds
    tt = re.search(r"tt=([^;]*)", fds).group(1)
    assert "," not in tt                                                  # a comma separates display string arguments
    assert "L3.5 DMZ — External connections are allowed only up to here" in ned                 # explanation after the zone label
    assert "Hover over a device to see its role and normal state" in ned                # legend


def test_ot_target_labels_use_cluster_names(tmp_path):
    """Site names are DT&E cluster · OT&E cluster · Mission operations. Only the names change; node IDs (dj-·gn-·jn-) stay the same.
    """
    assert gen(tmp_path, "ot_target", "LiveOt").returncode == 0
    ned = (tmp_path / "LiveOt.ned").read_text()
    ini = (tmp_path / "generated.ini").read_text()
    # the zone plate label carries the Purdue level as is after the site name
    assert "DT&E cluster · L4 Enterprise" in ned and "OT&E cluster · L3.5 DMZ" in ned and "Mission operations · L1 Basic control" in ned
    for module, label in (("dj_fw", "DT&E boundary firewall"), ("gn_fw_idmz", "OT&E DMZ firewall"),
                          ("jn_sup_sw", "Ops control-room switch")):
        assert f'*.{module}.display-name = "{label}"' in ini


def test_display_text_removes_display_string_separators():
    sys.path.insert(0, str(REPO / "tools" / "gen"))
    import sot_to_omnet
    assert sot_to_omnet.display_text('a, b;c=d"e\\f\ng') == "a · b.c＝d'e/f g"

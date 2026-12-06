"""OMNeT++ 입력 생성기 시험: 생성물이 SoT와 맞고, 호스트 스크립트가 02 §4 계약을 지키는지 본다."""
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
    assert "Eth100M { length = 100000m; }" in ned  # A3 병목 링크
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
    # 02 §4(개정): veth와 TAP을 tc로 직접 잇는다. bridge를 쓰면 Docker 호스트의 br_netfilter가 IPv4를 버린다
    assert up.count('redirect {') == 0 and up.count("\nredirect ") == 4
    assert "type bridge" not in up
    assert up.count("check_no_ip") >= 3
    assert "ip addr add" not in up.replace('-n ip addr add', '')  # 호스트 네임스페이스에는 주소를 넣지 않는다
    assert "network_mode none" in up


def test_net_down_succeeds_when_nothing_is_left(tmp_path):
    # 다 지웠으면(또는 처음부터 없으면) 성공으로 끝나야 `sudo net-down.sh && run.sh down`이 down까지 간다.
    # 빈 사용자·네트워크 네임스페이스에서 돌려 실제 호스트 인터페이스는 건드리지 않는다.
    import pytest
    if subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode != 0:
        pytest.skip("사용자 네임스페이스를 만들 수 없다")
    assert gen(tmp_path, "pilot_a").returncode == 0
    r = subprocess.run(["unshare", "-rn", "bash", str(tmp_path / "net-down.sh")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_net_down_fails_when_a_tap_is_still_held(tmp_path):
    # 실행 중인 시뮬레이션이 TAP을 쥐고 있으면(지운 뒤에도 보이면) 실패로 끝나 다음 단계(down)로 넘어가지 않는다.
    # 가짜 ip: 지우기는 실패하고 'link show'만 성공한다 = TAP이 남아 있다.
    import os
    import pytest
    if subprocess.run(["unshare", "-r", "true"], capture_output=True).returncode != 0:
        pytest.skip("사용자 네임스페이스를 만들 수 없다")
    assert gen(tmp_path, "pilot_a").returncode == 0
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "ip").write_text('#!/bin/sh\ncase "$*" in "link show"*) exit 0;; *) exit 1;; esac\n')
    (fake / "ip").chmod(0o755)
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
    r = subprocess.run(["unshare", "-r", "bash", str(tmp_path / "net-down.sh")], capture_output=True, text=True, env=env)
    assert r.returncode == 1
    assert "지우지 못했다" in r.stderr


def test_current_02_needs_explicit_acceptance_of_known_gaps(tmp_path):
    # 02 구조는 G2·G8 미충족을 스스로 밝힌다(02 §1). 명시적으로 수용해야만 생성하고, 생성물에 남긴다.
    assert gen(tmp_path / "a", "current_02").returncode != 0
    assert gen(tmp_path / "b", "current_02", "Net", "--accept", "G2").returncode != 0
    assert gen(tmp_path / "c", "current_02", "Net", "--accept", "G2,G8").returncode == 0
    assert "알고 수용한 미충족 규칙: G2, G8" in (tmp_path / "c" / "Net.ned").read_text()


def test_ot_target_generates_firewall_acl_from_policy(tmp_path):
    assert gen(tmp_path, "ot_target", "LiveOt").returncode == 0
    ini = (tmp_path / "generated.ini").read_text()
    # OT&E 클러스터 DMZ 방화벽: 인터페이스→구역, DMZ에서 L3로 들어오는 규칙은 없고 L3→DMZ(test-api→test-gw)만 있다
    assert '*.gn_fw_idmz.acl.zones = "eth0=gn-ent eth1=gn-dmz eth2=gn-ops eth3=gn-ops"' in ini
    rules = next(l for l in ini.splitlines() if l.startswith("*.gn_fw_idmz.acl.rules"))
    assert "gn-ops gn-dmz 10.20.30.10/32 10.20.35.10/32 tcp 443" in rules
    assert "gn-dmz gn-ops" not in rules
    assert ini.count(".acl.dropLog") == 8   # 방화벽 7대 + 지상국 안테나·RF(우주 링크 관로)


def test_space_radio_link_generates_wireless_not_cable(tmp_path):
    """우주 구간: S밴드 무선 링크(J21)는 NED 케이블 연결이 아니라 wlan0 + radioMedium으로 생성된다."""
    assert gen(tmp_path, "ot_target", "LiveOt").returncode == 0
    ned = (tmp_path / "LiveOt.ned").read_text()
    ini = (tmp_path / "generated.ini").read_text()
    xml = (tmp_path / "ipv4config.xml").read_text()
    assert "radioMedium: ApskScalarRadioMedium" in ned
    assert "// J21" not in ned                                   # 무선은 연결선이 없다
    assert "jn_gs_rf: DtGroundStation" in ned and "jn_sat_rf: DtSatelliteRf" in ned
    assert 'hosts="jn_gs_rf" names="wlan0" address="10.30.2.1"' in xml
    assert '*.jn_gs_rf.acl.zones = "eth0=jn-ctl wlan0=jn-space"' in ini
    assert "jn-ctl jn-space 10.30.10.10/32 10.30.1.10/32 udp 8010" in ini
    assert '*.jn_gs_rf.mount.targetMobilityModule = "^.^.jn_sat_rf.orbit"' in ini


def test_ot_target_qtenv_shows_plain_explanations(tmp_path):
    """Qtenv 노드 툴팁(tt)·구역 라벨·범례가 웹 콘솔과 같은 문구 원천(explain.yaml)을 쓴다."""
    assert gen(tmp_path, "ot_target", "LiveOt").returncode == 0
    ned = (tmp_path / "LiveOt.ned").read_text()
    subs = re.findall(r'^\s+(\w+): \w+ \{ parameters: @display\("([^"]*)"\);', ned, re.M)
    assert subs and all("tt=" in d for _, d in subs)                       # 모든 장비에 풀이
    fds = dict(subs)["jn_fds"]
    assert "tt=Orbit determination and antenna pointing system — Computes the satellite position" in fds
    tt = re.search(r"tt=([^;]*)", fds).group(1)
    assert "," not in tt                                                  # 쉼표는 display string 인자 구분이다
    assert "L3.5 DMZ — External connections are allowed only up to here" in ned                 # 구역 라벨 뒤 풀이
    assert "Hover over a device to see its role and normal state" in ned                # 범례


def test_ot_target_labels_use_cluster_names(tmp_path):
    """사이트 이름은 DT&E cluster · OT&E cluster · Mission operations이다. 이름만 바뀌고 노드 ID(dj-·gn-·jn-)는 그대로다.
    생성물에 지역 이름이 남지 않는지는 tests/pcap/test_no_region_names.py가 확인한다."""
    assert gen(tmp_path, "ot_target", "LiveOt").returncode == 0
    ned = (tmp_path / "LiveOt.ned").read_text()
    ini = (tmp_path / "generated.ini").read_text()
    # 구역 판 라벨은 사이트 이름 뒤에 Purdue 수준을 그대로 싣는다
    assert "DT&E cluster · L4 Enterprise" in ned and "OT&E cluster · L3.5 DMZ" in ned and "Mission operations · L1 Basic control" in ned
    for module, label in (("dj_fw", "DT&E boundary firewall"), ("gn_fw_idmz", "OT&E DMZ firewall"),
                          ("jn_sup_sw", "Ops control-room switch")):
        assert f'*.{module}.display-name = "{label}"' in ini


def test_display_text_removes_display_string_separators():
    sys.path.insert(0, str(REPO / "tools" / "gen"))
    import sot_to_omnet
    assert sot_to_omnet.display_text('a, b;c=d"e\\f\ng') == "a · b.c＝d'e/f g"

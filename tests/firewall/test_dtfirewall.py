"""DtFirewall unit test (inside INET, no Docker): allow, drop, connection tracking, same-zone pass.

Runs the test network in model/test/firewall with Cmdenv and checks the scalars and the drop log.
Skipped when libdtwin.so or the INET emulation build is missing.
"""
import re

import pytest

from toolchain import NO_DTWIN_BUILD, REPO, have_dtwin_build, read_sca_files, run_cmdenv, scalar_reader

TEST = REPO / "model" / "test" / "firewall"

pytestmark = pytest.mark.skipif(not have_dtwin_build(), reason=NO_DTWIN_BUILD)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = tmp_path_factory.mktemp("fw")
    run_cmdenv(TEST, f"--result-dir={out}", "--cmdenv-express-mode=true", timeout=300)
    scalar = scalar_reader(read_sca_files(out), "FirewallTest")
    return scalar, (out / "fw-drops.csv").read_text()


def test_allowed_tcp_passes_with_stateful_replies(run):
    scalar, _ = run
    assert scalar("hostB.app[0]", "packetReceived:sum(packetBytes)") == 100000  # a→b 80 all delivered


def test_port_without_rule_is_blocked_and_logged(run):
    scalar, log = run
    assert scalar("hostB.app[1]", "packetReceived:sum(packetBytes)") == 0      # a→b 22
    assert re.search(r",a,b,\S+,\S+,6,\d+,22,no allow rule", log)


def test_new_connection_from_reply_side_is_blocked(run):
    scalar, log = run
    assert scalar("hostA.app[2]", "packetReceived:sum(packetBytes)") == 0      # b→a 8080
    assert re.search(r",b,a,\S+,\S+,6,\d+,8080,", log)


def test_allowed_ping_and_intra_zone(run):
    scalar, _ = run
    assert scalar("hostA.app[3]", "pingRxSeq:count") == 5                     # a→b ping 5/5
    assert scalar("hostA2.app[0]", "packetReceived:sum(packetBytes)") == 5000  # same zone as a
    assert scalar("fw.acl", "intraZone") > 0

"""Qtenv drop display filter test: checks with INET classes that detailsFilter in the live_ot settings selects only firewall policy drops.

If queue overflows were drawn too, the drawings would grow to thousands when telemetry bunches up and Qtenv would lose real time (2026-11-11).
The visualiser runs only in Qtenv, so the pattern is matched directly with a small C++ program.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from toolchain import INET, INET_LIB, OMNET, REPO

SRC = Path(__file__).with_name("drop_filter_check.cc")

pytestmark = pytest.mark.skipif(not (INET_LIB.exists() and shutil.which("clang++")),
                                reason="no INET build or clang++")


@pytest.fixture(scope="module")
def checker(tmp_path_factory):
    exe = tmp_path_factory.mktemp("dropfilter") / "drop_filter_check"
    cmd = ["clang++", "-std=c++17", "-O0", "-DINET_IMPORT", f"-I{OMNET}/include", f"-I{INET}/src", str(SRC), "-o", str(exe),
           f"-L{OMNET}/lib", f"-L{INET}/src", "-lINET", "-loppsim", "-loppcommon",
           f"-Wl,-rpath,{OMNET}/lib:{INET}/src"]
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    assert p.returncode == 0, p.stderr[-2000:]

    def check(pattern: str) -> str:
        """Result line of matching one pattern ("acl=… queue=…" or "PARSE ERROR")"""
        return subprocess.run([str(exe), pattern], capture_output=True, text=True, timeout=30).stdout.strip()
    return check


def test_live_drop_filter_draws_only_firewall_drops(checker):
    ini = (REPO / "live_ot" / "simulations" / "omnetpp.ini").read_text(encoding="utf-8")
    m = re.search(r'^\*\.visualizer\.packetDropVisualizer\[0\]\.detailsFilter\s*=\s*"([^"]*)"', ini, re.M)
    assert m, "no detailsFilter in live_ot omnetpp.ini"
    assert checker(m.group(1)) == "acl=1 queue=0"


def test_exact_reason_name_does_not_match(checker):
    """The value has the form "-1 (OTHER_PACKET_DROP)", so the name alone selects nothing (the pattern first used)."""
    assert checker("reason =~ OTHER_PACKET_DROP") == "acl=0 queue=0"
    assert checker("reason(OTHER_PACKET_DROP)") == "PARSE ERROR"

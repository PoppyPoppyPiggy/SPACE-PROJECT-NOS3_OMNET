"""L1 ring RSTP regression test (inside INET, no Docker).

With fcsMode=computed as in the live run, BPDUs are serialised correctly (FCS matches), the ring converges,
and after convergence traffic reaches devices on the ring without loss. The original INET 4.5.4 does not write the BPDU body,
so the ring becomes a loop (broadcast storm). tools/inet-patches/0001-bpdu-cfg-serializer.patch fixes this.
"""
import re
import struct
import zlib
from pathlib import Path

import pytest

from toolchain import NO_DTWIN_BUILD, REPO, have_dtwin_build, read_sca_files, run_cmdenv, scalar_reader

TEST = REPO / "model" / "test" / "ring"
PCAP_FILE_HEADER = 24     # pcap file header length (bytes)
PCAP_RECORD_HEADER = 16   # record header length per frame (bytes). The 4 bytes at offset 8 (incl_len) are the stored length
STP_MULTICAST = bytes.fromhex("0180c2000000")   # BPDU destination MAC

pytestmark = pytest.mark.skipif(not have_dtwin_build(), reason=NO_DTWIN_BUILD)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    out = tmp_path_factory.mktemp("ring")
    # with a loop, events explode and the run never ends. The time limit exposes the failure
    p = run_cmdenv(TEST, f"--result-dir={out}", timeout=120)
    scalar = scalar_reader(read_sca_files(out), "RingTest")
    events = int(re.findall(r"event #(\d+)", p.stdout)[-1])
    return scalar, events, out / "sw1.pcap"


def frames(pcap: Path):
    """Yields the frame bytes of a pcap file in order."""
    data = pcap.read_bytes()[PCAP_FILE_HEADER:]
    while len(data) >= PCAP_RECORD_HEADER:
        captured_len = struct.unpack("<I", data[8:12])[0]
        yield data[PCAP_RECORD_HEADER:PCAP_RECORD_HEADER + captured_len]
        data = data[PCAP_RECORD_HEADER + captured_len:]


def test_bpdu_fcs_matches_serialized_bytes(run):
    _, _, pcap = run
    bpdus = [f for f in frames(pcap) if f[:6] == STP_MULTICAST]
    assert bpdus, "no BPDU was recorded"
    for f in bpdus:
        assert zlib.crc32(f[:-4]) & 0xFFFFFFFF == struct.unpack("<I", f[-4:])[0]
        assert f[14:17] == b"\x42\x42\x03" and f[20] == 0x00     # LLC STP, BPDU type CFG
        assert struct.unpack(">H", f[22:24])[0] == 32768          # the root priority was actually used


def test_ring_converges_without_storm(run):
    scalar, events, _ = run
    assert events < 50000, f"{events} events: ring loop (broadcast storm) suspected"
    for app in ("sup.app[0]", "sup.app[1]"):
        rx = scalar(app, "pingRxSeq:count")
        assert rx is not None and rx >= 39, f"{app}: {rx} replies"

"""Checks that the schedule commands of the judgment tests and the allow list of the COSMOS command relay (live_ot/nos3/gsw_relay.rb) agree.

The relay runs in Ruby inside the COSMOS container. Here the regex literals of ALLOWED are turned into Python regexes with the same reading the runner uses before the pass
(equip.relay_patterns) (\\z → \\Z, digits ASCII only, like Ruby's \\d)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from ivv import equip, testdef  # noqa: E402

RELAY = REPO / "live_ot/nos3/gsw_relay.rb"
PATTERNS = equip.relay_patterns(RELAY.read_text(encoding="utf-8"))


def allowed(command: str) -> bool:
    return any(p.search(command) for p in PATTERNS)     # searches like Ruby's match?. Both ends are bound by \A·\z in the regex


def test_reader_finds_every_pattern_and_each_is_anchored_at_both_ends():
    assert len(PATTERNS) == 8
    for p in PATTERNS:
        assert p.pattern.startswith("\\A") and p.pattern.endswith("\\Z"), p.pattern


def test_every_schedule_command_of_every_test_passes_the_relay():
    tests = testdef.load_all(REPO / "ivv/tests")
    assert {"T-0116", "T-0117", "T-0120", "T-0121"} <= set(tests)
    for td in tests.values():
        for entry in td.schedule:
            assert allowed(entry.command), f"{td.id}: {entry.command}"


@pytest.mark.parametrize("command", [
    "CFS_RADIO TO_NOOP",
    "GENERIC_ADCS_RADIO GENERIC_ADCS_NOOP_CC",
    "CFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011",
    "CFS_RADIO TO_PAUSE_OUTPUT",
    "GENERIC_ADCS_RADIO GENERIC_ADCS_SET_MODE_CC with GNC_MODE 'SUNSAFE_MODE'",
    "GENERIC_ADCS_RADIO GENERIC_ADCS_INERTIAL_QUATERNION_CC with GNC_INER_QUAT1 0.5, GNC_INER_QUAT2 -0.5, "
    "GNC_INER_QUAT3 0.5, GNC_INER_QUAT4 -1",
    "CFS_RADIO CF_TX_FILE with CLASS 0, KEEP 1, CHAN_NUM 0, PRIORITY 0, DEST_ID 21, SRCFILENAME '/data/hk/log_1.bin', "
    "DSTFILENAME '/tmp/nos3/data/log_1.bin'",
])
def test_commands_inside_the_allowed_range_pass(command):
    assert allowed(command)


QUAT = "GENERIC_ADCS_RADIO GENERIC_ADCS_INERTIAL_QUATERNION_CC with GNC_INER_QUAT1 {}, GNC_INER_QUAT2 0.0, " \
       "GNC_INER_QUAT3 0.0, GNC_INER_QUAT4 1.0"
TX = "CFS_RADIO CF_TX_FILE with CLASS {cls}, KEEP {keep}, CHAN_NUM {chan}, PRIORITY 0, DEST_ID {dest}, " \
     "SRCFILENAME '{src}', DSTFILENAME '{dst}'"
TX_OK = {"cls": 0, "keep": 1, "chan": 0, "dest": 21, "src": "/data/dummy.txt", "dst": "/tmp/nos3/data/dummy.txt"}


@pytest.mark.parametrize("command", [
    "CFS_RADIO CFE_ES_RESTART with RESTART_TYPE 1",                                        # command not in the list
    "GENERIC_ADCS GENERIC_ADCS_SET_MODE_CC with GNC_MODE 'INERTIAL_MODE'",                 # not a radio path target
    "GENERIC_ADCS_RADIO GENERIC_ADCS_SET_MODE_CC with GNC_MODE 'PASSIVE_MODE'",            # mode that turns control off
    "GENERIC_ADCS_RADIO GENERIC_ADCS_SET_MODE_CC with GNC_MODE 3",
    "GENERIC_EPS_RADIO GENERIC_EPS_SWITCH_CC with SWITCH_NUMBER 1, STATE 'OFF'",           # command that turns power off
    "GENERIC_EPS_RADIO GENERIC_EPS_SWITCH_CC with SWITCH_NUMBER 0, STATE 'ON'",            # another power switch
    "GENERIC_STAR_TRACKER_RADIO GENERIC_STAR_TRACKER_DISABLE_CC",
    QUAT.format("2.0"), QUAT.format("1.5"), QUAT.format("-1.000000001"), QUAT.format("1e3"), QUAT.format("NaN"),
    QUAT.format("0.0").rsplit(", ", 1)[0],                                                  # only three components
    QUAT.format("0.0").replace("QUAT4 1.0", "QUAT4 0.0"),                                   # all components are 0: not a rotation
    QUAT.format("-0").replace("QUAT2 0.0", "QUAT2 0").replace("QUAT4 1.0", "QUAT4 -0.000"),
    QUAT.format("0.0") + ", EXTRA 1",
    TX.format(**{**TX_OK, "cls": 1}),                                                       # acknowledged mode
    TX.format(**{**TX_OK, "keep": 0}),                                                      # deletes the original
    TX.format(**{**TX_OK, "chan": 1}),
    TX.format(**{**TX_OK, "dest": 1}),
    TX.format(**{**TX_OK, "src": "/cf/fm.so"}),                                             # file outside /data
    TX.format(**{**TX_OK, "src": "/data/../cf/fm.so"}),
    TX.format(**{**TX_OK, "src": "/data/a b.txt"}),
    TX.format(**{**TX_OK, "dst": "/tmp/nos3/data/../x"}),
    TX.format(**{**TX_OK, "dst": "/etc/passwd"}),
])
def test_commands_outside_the_allowed_range_are_refused(command):
    assert not allowed(command)


def test_the_relay_judges_only_the_first_line_of_a_connection():
    # the relay reads only the first line of the connection, strips leading and trailing whitespace and compares. The second line is not read, so it does not reach COSMOS
    text = RELAY.read_text(encoding="utf-8")
    assert "line = Timeout.timeout(5) { client.gets }" in text and "command = line.to_s.scrub('?').strip" in text
    two = "CFS_RADIO TO_NOOP\nCFS_RADIO CFE_ES_RESTART with RESTART_TYPE 1"
    assert allowed(two.split("\n", 1)[0].strip()), "The first line is accepted and sent"
    assert not allowed(two), "A string with a line break matches no regex (\\z is the end of the string)"

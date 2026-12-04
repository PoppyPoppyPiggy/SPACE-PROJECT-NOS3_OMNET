"""판정 시험의 일정 명령과 COSMOS 명령 중계(live_ot/nos3/gsw_relay.rb)의 허용 목록이 서로 맞는지 본다.

중계는 Ruby로 COSMOS 컨테이너 안에서 돈다. 여기서는 실행기가 교신 전에 쓰는 것과 같은 읽기(equip.relay_patterns)로
ALLOWED의 정규식 리터럴을 Python 정규식으로 옮겨 쓴다(\\z → \\Z, 숫자는 ASCII만: Ruby의 \\d와 같게 한다)."""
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
    return any(p.search(command) for p in PATTERNS)     # Ruby의 match?처럼 찾는다. 양 끝은 정규식의 \A·\z가 묶는다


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
    "CFS_RADIO CFE_ES_RESTART with RESTART_TYPE 1",                                        # 목록에 없는 명령
    "GENERIC_ADCS GENERIC_ADCS_SET_MODE_CC with GNC_MODE 'INERTIAL_MODE'",                 # 무선 경로 대상이 아니다
    "GENERIC_ADCS_RADIO GENERIC_ADCS_SET_MODE_CC with GNC_MODE 'PASSIVE_MODE'",            # 제어를 끄는 모드
    "GENERIC_ADCS_RADIO GENERIC_ADCS_SET_MODE_CC with GNC_MODE 3",
    "GENERIC_EPS_RADIO GENERIC_EPS_SWITCH_CC with SWITCH_NUMBER 1, STATE 'OFF'",           # 전원을 끄는 명령
    "GENERIC_EPS_RADIO GENERIC_EPS_SWITCH_CC with SWITCH_NUMBER 0, STATE 'ON'",            # 다른 전원 스위치
    "GENERIC_STAR_TRACKER_RADIO GENERIC_STAR_TRACKER_DISABLE_CC",
    QUAT.format("2.0"), QUAT.format("1.5"), QUAT.format("-1.000000001"), QUAT.format("1e3"), QUAT.format("NaN"),
    QUAT.format("0.0").rsplit(", ", 1)[0],                                                  # 성분이 셋뿐이다
    QUAT.format("0.0").replace("QUAT4 1.0", "QUAT4 0.0"),                                   # 성분이 모두 0이다: 회전이 아니다
    QUAT.format("-0").replace("QUAT2 0.0", "QUAT2 0").replace("QUAT4 1.0", "QUAT4 -0.000"),
    QUAT.format("0.0") + ", EXTRA 1",
    TX.format(**{**TX_OK, "cls": 1}),                                                       # 확인 모드
    TX.format(**{**TX_OK, "keep": 0}),                                                      # 원본을 지운다
    TX.format(**{**TX_OK, "chan": 1}),
    TX.format(**{**TX_OK, "dest": 1}),
    TX.format(**{**TX_OK, "src": "/cf/fm.so"}),                                             # /data 밖의 파일
    TX.format(**{**TX_OK, "src": "/data/../cf/fm.so"}),
    TX.format(**{**TX_OK, "src": "/data/a b.txt"}),
    TX.format(**{**TX_OK, "dst": "/tmp/nos3/data/../x"}),
    TX.format(**{**TX_OK, "dst": "/etc/passwd"}),
])
def test_commands_outside_the_allowed_range_are_refused(command):
    assert not allowed(command)


def test_the_relay_judges_only_the_first_line_of_a_connection():
    # 중계는 연결에서 첫 줄만 읽어 앞뒤 공백을 떼고 대조한다. 둘째 줄은 읽지 않으므로 COSMOS에 닿지 않는다
    text = RELAY.read_text(encoding="utf-8")
    assert "line = Timeout.timeout(5) { client.gets }" in text and "command = line.to_s.scrub('?').strip" in text
    two = "CFS_RADIO TO_NOOP\nCFS_RADIO CFE_ES_RESTART with RESTART_TYPE 1"
    assert allowed(two.split("\n", 1)[0].strip()), "첫 줄은 수락되어 송신된다"
    assert not allowed(two), "줄바꿈이 든 문자열은 어느 정규식에도 맞지 않는다(\\z는 문자열의 끝이다)"

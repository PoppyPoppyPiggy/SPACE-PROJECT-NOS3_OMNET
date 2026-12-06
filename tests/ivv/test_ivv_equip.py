"""조건 걸기·설정 읽기·명령 보내기와 운용 설정 불일치(B) 표. 바깥 일은 가짜 run으로만 시험한다."""
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from ivv import equip  # noqa: E402


class Run:
    def __init__(self, replies): self.calls, self.replies = [], replies
    def __call__(self, argv):
        self.calls.append(argv)
        return self.replies.pop(0) if self.replies else (0, "")


def test_set_and_read_bias_use_the_fds_container():
    r = Run([(0, ""), (0, "3.0\n")])
    assert equip.set_bias(r, 3.0) and equip.read_bias(r) == 3.0
    assert r.calls[0] == ["docker", "exec", "jn-fds", "python3", "/sim/ot_sim.py", "bias", "3"]
    assert r.calls[1][:4] == ["docker", "exec", "jn-fds", "python3"]


def test_set_bias_reports_failure():
    assert equip.set_bias(Run([(1, "boom")]), 0.0) is False


def test_unreadable_bias_is_none_not_zero():
    assert equip.read_bias(Run([(1, "Error: No such container: jn-fds")])) is None
    assert equip.read_bias(Run([(0, "oops")])) is None
    assert equip.read_bias(Run([(0, "nan")])) is None


def test_send_command_goes_through_the_operator_relay():
    r = Run([(0, "NOS3 운용자 명령 10.30.20.12:7701\n보냄 CFS_RADIO CF_NOOP\n")])
    assert equip.send_command(r, "10.30.20.12", "CFS_RADIO CF_NOOP") == (True, "보냄 CFS_RADIO CF_NOOP")
    assert r.calls == [["docker", "exec", "jn-mcs", "python3", "/sim/ot_sim.py", "nos3", "10.30.20.12", "7701", "CFS_RADIO CF_NOOP"]]


def test_send_command_reports_a_refusal_with_the_relays_last_line():
    # 운용자 줄은 중계가 답하기 전에 관제망에 실린다. 위성으로 송신됐는지는 반환 코드로만 안다
    refused = Run([(1, "NOS3 운용자 명령 10.30.20.12:7701\n\n거절됨: 허용 목록에 없는 명령\n\n")])
    assert equip.send_command(refused, "10.30.20.12", "A B") == (False, "거절됨: 허용 목록에 없는 명령")
    assert equip.send_command(Run([(124, "")]), "10.30.20.12", "A B") == (False, "")
    assert equip.send_command(Run([(1, None)]), "10.30.20.12", "A B") == (False, "")
    ok, why = equip.send_command(Run([(1, "가" * 500)]), "10.30.20.12", "A B")
    assert not ok and len(why) == equip.REPLY_MAX


OLD_RELAY = """ALLOWED = [
  /\\ACFS_RADIO (TO_NOOP|CF_NOOP)\\z/,
  /\\ACFS_RADIO TO_(ENABLE|PAUSE|RESUME)_OUTPUT\\z/,   # 주석의 / 는 리터럴 밖이다
].freeze
"""


def test_relay_patterns_reads_the_allow_list_as_python_regexes():
    pats = equip.relay_patterns(OLD_RELAY)
    assert [p.pattern for p in pats] == [r"\ACFS_RADIO (TO_NOOP|CF_NOOP)\Z", r"\ACFS_RADIO TO_(ENABLE|PAUSE|RESUME)_OUTPUT\Z"]
    assert pats[0].match("CFS_RADIO CF_NOOP") and not pats[0].match("CFS_RADIO CF_NOOP\n"), "\\z는 줄 끝 개행도 받지 않는다"
    digits = equip.relay_patterns("ALLOWED = [\n  /\\AX \\d+\\z/,\n].freeze\n")[0]
    assert digits.match("X 12") and not digits.match("X １２"), "Ruby의 \\d처럼 ASCII 숫자만 받는다"


@pytest.mark.parametrize("text", ["", "ALLOWED = [\n].freeze\n", "ALLOWED = [\n  /\\Aopen\n].freeze\n",
                                  "ALLOWED = [\n  /\\A(\\z/,\n].freeze\n"])
def test_relay_patterns_refuses_text_it_cannot_read(text):
    with pytest.raises(ValueError):
        equip.relay_patterns(text)


def test_relay_refuses_names_the_commands_the_running_copy_would_not_accept():
    r = Run([(0, OLD_RELAY)])
    assert equip.relay_refuses(r, ["CFS_RADIO CF_NOOP", "CFS_RADIO CF_TX_FILE with A 1", " CFS_RADIO TO_NOOP ", "X"]) == [2, 4]
    assert r.calls == [["docker", "exec", "jn-gsw", "cat", "/tmp/gsw_relay.rb"]]
    assert equip.relay_refuses(Run([(0, OLD_RELAY)]), ["CFS_RADIO TO_ENABLE_OUTPUT"]) == []


def test_relay_refuses_is_none_when_the_running_copy_cannot_be_read():
    assert equip.relay_refuses(Run([(1, "Error: No such container: jn-gsw")]), ["CFS_RADIO CF_NOOP"]) is None
    assert equip.relay_refuses(Run([(0, "")]), ["CFS_RADIO CF_NOOP"]) is None
    assert equip.relay_refuses(Run([(0, None)]), ["CFS_RADIO CF_NOOP"]) is None


def test_ot_box_words():
    prof = {"pointing_bias_deg": 0.0, "tm_enable_el_deg": 8.0}
    box = equip.ot_box(prof, 3.0, 5.0)
    assert box["label"] == "불일치" and box["rows"][0]["seen_text"] == "Azimuth +3.0°"
    assert equip.ot_box(prof, 0.0, 5.0)["label"] == "일치"
    assert equip.ot_box(prof, None, 5.0)["label"] == "확인 안 됨"
    assert equip.ot_box(None, 0.0, 5.0)["note"] == "No approved mission profile in the DB"


def test_ot_box_row_contract():
    prof = {"pointing_bias_deg": 0.0}
    box = equip.ot_box(prof, 3.0, 5.0)
    assert box["note"] is None
    assert box["rows"] == [{
        "item": "pointing_bias_deg", "name": "Pointing azimuth error", "ref": 0.0, "seen": 3.0,
        "tol": 0.1, "unit": "°", "ref_text": "As predicted by the orbit", "seen_text": "Azimuth +3.0°",
        "read_at": 5.0, "source": "Flight dynamics (jn-fds) setting"}]
    ok = equip.ot_box(prof, 0.05, 5.0)["rows"][0]
    assert ok["seen_text"] == "As predicted by the orbit"
    assert equip.ot_box(prof, None, None)["rows"][0]["seen_text"] is None


def test_ot_box_without_profile_still_shows_the_reading():
    # F-I1: 승인 프로파일이 장부에 없어도 읽은 값은 보인다. 기준이 없으니 확인 안 됨이다
    box = equip.ot_box(None, 3.0, 5.0)
    assert box["label"] == "확인 안 됨" and box["note"] == "No approved mission profile in the DB"
    assert box["rows"] == [{
        "item": "pointing_bias_deg", "name": "Pointing azimuth error", "ref": None, "seen": 3.0,
        "tol": 0.1, "unit": "°", "ref_text": None, "seen_text": "Azimuth +3.0°",
        "read_at": 5.0, "source": "Flight dynamics (jn-fds) setting"}]
    assert equip.ot_box(None, None, 5.0)["rows"][0]["seen"] is None


@pytest.mark.parametrize("rc,out,up", [(0, "16\n", True), (0, "16\n204\n", True), (1, "", False), (0, "", False),
                                       (124, "시간 초과: docker exec jn-gsw pgrep", False),
                                       (1, "Error response from daemon: container is not running", False)])
def test_relay_running_needs_rc_zero_and_a_process_number(rc, out, up):
    calls = []

    def run(argv):
        calls.append(argv)
        return rc, out
    assert equip.relay_running(run) is up
    assert calls == [["docker", "exec", "jn-gsw", "pgrep", "-f", r"ruby .*gsw_relay\.rb"]], "셸을 거치지 않고 pgrep만 실행한다"


def test_relay_refuses_strips_only_what_the_relay_strips():
    # 중계(Ruby의 strip)는 ASCII 공백과 NUL만 뗀다. 여기서 더 떼면 점검을 통과한 명령이 송신할 때 거부된다
    relay = (REPO / "live_ot/nos3/gsw_relay.rb").read_text(encoding="utf-8")
    commands = ["CFS_RADIO CF_NOOP", " CFS_RADIO CF_NOOP\r\n", "CFS_RADIO CF_NOOP\x00", "CFS_RADIO CF_NOOP\u00a0",
                "\u3000CFS_RADIO CF_NOOP", "CFS_RADIO CF_NOOP\x1f"]
    assert equip.relay_refuses(lambda argv: (0, relay), commands) == [4, 5, 6]

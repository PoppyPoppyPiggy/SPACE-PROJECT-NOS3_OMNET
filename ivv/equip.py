"""장비에 조건을 걸고 설정을 읽고 명령을 보낸다. 바깥 일은 모두 주입한 run(argv) -> (rc, 출력)으로 한다."""
from __future__ import annotations

import math
import re

from . import judge

READ_BIAS_PY = "import os; p = '/tmp/fds_bias'; print(open(p).read().strip() if os.path.exists(p) else '0')"
TOL_DEG = 0.1
SAME_TEXT = "As predicted by the orbit"
SOURCE = "Flight dynamics (jn-fds) setting"
RELAY_COPY = "/tmp/gsw_relay.rb"   # nos3.sh가 COSMOS 컨테이너(jn-gsw)에 두고 띄우는 명령 중계의 사본
RELAY_PROCESS = r"ruby .*gsw_relay\.rb"   # nos3.sh가 그 사본으로 띄운 중계 프로세스의 명령줄
REPLY_MAX = 200                    # 중계가 응답한 줄을 실행기 기록에 남길 때의 길이 상한
RUBY_STRIP = " \t\n\v\f\r\0"       # Ruby의 String#strip이 떼는 글자


def set_bias(run, deg: float) -> bool:
    rc, _ = run(["docker", "exec", "jn-fds", "python3", "/sim/ot_sim.py", "bias", f"{deg:g}"])
    return rc == 0


def read_bias(run) -> float | None:
    """못 읽으면 None이다. 0이 아니다."""
    rc, out = run(["docker", "exec", "jn-fds", "python3", "-c", READ_BIAS_PY])
    if rc != 0:
        return None
    try:
        v = float(out.strip())
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def send_command(run, gsw_ip: str, command: str) -> tuple[bool, str]:
    """운용자 자리와 같은 대역 내 명령 경로로 명령 한 줄을 보낸다: (COSMOS 명령 중계가 수락해 송신했는가, 답의 마지막 줄).

    운용자 명령은 중계가 답하기 전에 관제망에 실리므로, 거절된 명령도 관측점에는 운용자 명령으로 남는다.
    이 반환값은 실행기의 기록 문장에만 쓴다. 위성으로 송신됐는지는 관측 기록으로 정한다(`chain.Chain.send_failed`)."""
    rc, out = run(["docker", "exec", "jn-mcs", "python3", "/sim/ot_sim.py", "nos3", gsw_ip, "7701", command])
    lines = [ln.strip() for ln in (out or "").splitlines() if ln.strip()]
    return rc == 0, (lines[-1][:REPLY_MAX] if lines else "")


def relay_patterns(text: str) -> list[re.Pattern]:
    """COSMOS 명령 중계(live_ot/nos3/gsw_relay.rb)의 허용 목록 ALLOWED를 Python 정규식으로 옮긴다.

    Ruby 정규식 리터럴은 역슬래시로 가리지 않은 첫 '/'에서 끝난다. \\z는 \\Z로 바꾸고, 숫자는 Ruby의 \\d처럼 ASCII만 받는다.
    ALLOWED를 찾지 못하거나 정규식이 하나도 없으면 ValueError다."""
    try:
        block = text.split("ALLOWED = [", 1)[1].split("].freeze", 1)[0]
    except IndexError:
        raise ValueError("ALLOWED not found") from None
    sources = []
    for line in block.splitlines():
        line = line.strip()
        if not line.startswith("/"):
            continue
        i, body = 1, []
        while i < len(line) and line[i] != "/":
            step = 2 if line[i] == "\\" else 1
            body.append(line[i:i + step])
            i += step
        if i >= len(line):
            raise ValueError("Unclosed regular expression")
        sources.append("".join(body))
    if not sources:
        raise ValueError("The allow list is empty")
    try:
        return [re.compile(src.replace("\\z", "\\Z"), re.ASCII) for src in sources]
    except re.error as e:
        raise ValueError(f"Regular expression cannot be converted: {e}") from None


def relay_refuses(run, commands: list[str]) -> list[int] | None:
    """실행 중인 COSMOS 명령 중계의 사본이 수락하지 않을 명령의 차례(1부터). 사본을 읽지 못하면 None이다.

    중계는 COSMOS 컨테이너가 뜰 때와 `nos3.sh relay` 때만 저장소의 파일로 바뀐다. 시뮬레이션만 다시 시작하면
    옛 사본이 남는다. 그 사본이 받지 않을 명령을 교신 전에 찾아낸다."""
    rc, out = run(["docker", "exec", "jn-gsw", "cat", RELAY_COPY])
    if rc != 0:
        return None
    try:
        patterns = relay_patterns(out or "")
    except ValueError:
        return None
    # 중계처럼 앞뒤 공백을 뗀 한 줄을 찾는다(Ruby의 match?). 양 끝은 정규식의 \A·\z가 묶는다.
    # Ruby의 strip은 ASCII 공백과 NUL만 뗀다: Python의 strip()으로 떼면 줄 끝의 U+00A0 따위가 여기서만 사라진다
    return [i for i, c in enumerate(commands, 1) if not any(p.search(c.strip(RUBY_STRIP)) for p in patterns)]


def relay_running(run) -> bool:
    """COSMOS 컨테이너에서 명령 중계 프로세스가 실행 중인가.

    `nos3.sh relay`는 옛 중계를 끝내고 사본을 바꾼 뒤 새 중계를 띄운다. 새 중계가 뜨지 못하면 사본은 새것인데
    받는 프로세스가 없다. 셸을 거치지 않고 pgrep만 실행해, 찾는 글자가 든 다른 명령줄이 걸리지 않게 한다."""
    rc, out = run(["docker", "exec", "jn-gsw", "pgrep", "-f", RELAY_PROCESS])
    return rc == 0 and any(ln.strip().isdigit() for ln in (out or "").splitlines())


def ot_box(profile: dict | None, bias: float | None, read_unix: float | None) -> dict:
    """운용 설정 불일치(B) 표. 승인 프로파일이 DB에 없어도 읽은 값은 행에 남긴다(기준 칸은 비고, 판정은 확인 안 됨)."""
    if bias is None:
        seen_text = None
    elif abs(bias) <= TOL_DEG:
        seen_text = SAME_TEXT
    else:
        seen_text = f"Azimuth {bias:+.1f}°"
    rows = [{"item": "pointing_bias_deg", "name": "Pointing azimuth error",
             "ref": None if profile is None else profile["pointing_bias_deg"],
             "seen": bias, "tol": TOL_DEG, "unit": "°", "ref_text": None if profile is None else SAME_TEXT,
             "seen_text": seen_text, "read_at": read_unix, "source": SOURCE}]
    note = "No approved mission profile in the DB" if profile is None else None
    return {"label": judge.judge_mismatch(rows), "rows": rows, "note": note}

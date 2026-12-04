"""nos3.sh relay: 옛 중계를 끝내고, 새 중계가 포트를 열었을 때만 띄웠다고 알린다.

docker는 가짜로 바꿔 실제 컨테이너를 건드리지 않는다. 가짜는 받은 인자를 적어 두고, 폴더에 둔 상태 파일대로 답한다.
"""
import json
import os
import stat
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from ivv import equip  # noqa: E402

SCRIPT = REPO / "live_ot" / "nos3" / "nos3.sh"
OMNET = Path(os.environ.get("LIVE_OMNET_ROOT", Path.home() / "omnetpp-6.0.3"))
INET = Path(os.environ.get("LIVE_INET_EMU", Path.home() / "inet-4.5.4-emu"))
NEEDS = [OMNET / "setenv", INET / "setenv", INET / "src" / "libINET.so", REPO / "model" / "src" / "libdtwin.so"]
pytestmark = pytest.mark.skipif(not all(p.exists() for p in NEEDS), reason="live_ot 실행 환경(OMNeT++·INET 빌드)이 없다")

PROC = ["exec", "jn-gsw", "pgrep", "-f", equip.RELAY_PROCESS]
STARTED = "04:37:36 relay COSMOS 명령 중계 시작: TCP 7701\n"

FAKE_DOCKER = textwrap.dedent('''\
    #!/usr/bin/env python3
    import json, os, sys
    box, argv = os.environ["FAKE_DOCKER_BOX"], sys.argv[1:]

    def get(name, default=""):
        try:
            return open(os.path.join(box, name), encoding="utf-8").read()
        except OSError:
            return default

    def put(name, text):
        with open(os.path.join(box, name), "w", encoding="utf-8") as f:
            f.write(text)

    with open(os.path.join(box, "calls.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(argv, ensure_ascii=False) + "\\n")
    if argv[:3] == ["exec", "jn-gsw", "pgrep"]:
        left = get("ends_after")                    # 새 중계가 이만큼 확인된 뒤에 끝난다
        if get("started") == "1" and left:
            put("ends_after", str(int(left) - 1))
            if int(left) <= 0:
                put("running", "0")
        sys.exit(0 if get("running") == "1" else 1)
    if argv[:3] == ["exec", "jn-gsw", "pkill"]:
        if "-9" in argv or get("stubborn") != "1":   # stubborn: 끝내라는 신호만으로는 끝나지 않는 옛 중계
            put("running", "0")
        sys.exit(0)
    if argv[:2] == ["exec", "-d"]:                   # 새 중계를 띄운다
        if get("running") == "1":                    # 옛 중계가 아직 포트를 쥐고 있다: 새 중계는 뜨지 못한다
            sys.exit(0)
        mode = get("mode", "ok")
        put("started", "1")
        put("running", "0" if mode == "dies" else "1")
        put("log", get("line") if mode == "ok" else "")
        sys.exit(0)
    if argv[0] == "logs":
        sys.stdout.write(get("log"))
    sys.exit(0)
''')


@pytest.fixture
def box(tmp_path):
    bin_dir, state, nos3 = tmp_path / "bin", tmp_path / "state", tmp_path / "nos3"
    for d in (bin_dir, state, nos3 / "scripts"):
        d.mkdir(parents=True)
    fake = bin_dir / "docker"
    fake.write_text(FAKE_DOCKER, encoding="utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    (nos3 / "scripts" / "env.sh").write_text('DBOX="x"\n', encoding="utf-8")
    (state / "line").write_text(STARTED, encoding="utf-8")
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}", "FAKE_DOCKER_BOX": str(state),
           "NOS3_DIR": str(nos3), "LIVE_RUNTIME": str(tmp_path / "runtime"),
           "DOCKER_HOST": "unix:///nonexistent/docker.sock"}           # 진짜 docker가 불려도 닿을 곳이 없다
    return SimpleNamespace(dir=state, env=env)


def relay(box):
    p = subprocess.run(["bash", str(SCRIPT), "relay"], env=box.env, capture_output=True, text=True, timeout=60)
    calls = [json.loads(ln) for ln in (box.dir / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    return p, calls


def test_relay_reports_the_start_only_after_the_new_relay_opened_its_port(box):
    (box.dir / "running").write_text("1")                                   # 옛 중계가 실행 중이다
    p, calls = relay(box)
    assert p.returncode == 0 and p.stderr == ""
    assert p.stdout.strip() == "COSMOS 명령 중계를 띄웠다(TCP 7701, 로그: docker logs jn-gsw)"
    kinds = [c[2] if c[:2] == ["exec", "jn-gsw"] else c[0] if c[0] != "exec" else "start" for c in calls]
    assert kinds[0] == "pkill" and kinds.index("cp") < kinds.index("start") < kinds.index("logs")
    assert calls[0] == ["exec", "jn-gsw", "pkill", "-f", equip.RELAY_PROCESS]
    assert kinds.index("pgrep") < kinds.index("cp"), "옛 중계가 끝난 것을 확인한 뒤에 사본을 바꾼다"
    logs = next(c for c in calls if c[0] == "logs")
    assert logs[1] == "--since" and float(logs[2]) > 1e9 and logs[3] == "jn-gsw", "이번에 띄운 뒤의 기록만 본다"


def test_relay_looks_for_the_process_without_a_shell(box):
    # sh -c로 감싸면 그 셸의 명령줄에 찾는 글자가 있어 늘 찾은 것으로 나온다. 실행기(ivv/equip.py)와 같은 정규식을 쓴다
    _p, calls = relay(box)
    finds = [c for c in calls if "pgrep" in c or "pkill" in c]
    assert finds and all(c[:3] in (PROC[:3], ["exec", "jn-gsw", "pkill"]) for c in finds)
    assert all(c[-1] == equip.RELAY_PROCESS and "sh" not in c for c in finds)
    assert not any("pgrep" in " ".join(c) and "sh" in c for c in calls)


def test_relay_fails_when_the_new_relay_did_not_stay_up(box):
    (box.dir / "mode").write_text("dies")                                   # 문법 오류 따위로 바로 끝났다
    p, _calls = relay(box)
    assert p.returncode == 1 and p.stdout == ""
    assert p.stderr.strip() == "COSMOS 명령 중계가 뜨지 못했다. docker logs jn-gsw 에서 이유를 확인한다"


def test_relay_fails_when_the_relay_ends_before_it_opens_its_port(box):
    # 중계는 COSMOS를 읽어 들인 뒤에 포트를 연다: 그 전에 살아 있는 것만으로는 띄운 것이 아니다
    (box.dir / "mode").write_text("late")
    (box.dir / "ends_after").write_text("2")
    p, calls = relay(box)
    assert p.returncode == 1 and "뜨지 못했다" in p.stderr
    assert sum(1 for c in calls if c[0] == "logs") >= 2, "시작 기록이 나올 때까지 다시 본다"


def test_relay_does_not_take_an_older_start_record_for_this_start(box):
    # 가짜는 --since를 보지 않으므로, 새 중계가 기록을 남기지 않은 경우로 꾸민다: 옛 기록은 since보다 앞이라 docker가 내지 않는다
    (box.dir / "mode").write_text("late")
    (box.dir / "ends_after").write_text("0")
    (box.dir / "log").write_text("")
    p, _calls = relay(box)
    assert p.returncode == 1


def test_an_old_relay_that_ignores_the_first_signal_is_killed_before_the_new_one_starts(box):
    (box.dir / "running").write_text("1")
    (box.dir / "stubborn").write_text("1")
    p, calls = relay(box)
    assert p.returncode == 0, p.stderr
    kills = [c for c in calls if "pkill" in c]
    assert kills == [["exec", "jn-gsw", "pkill", "-f", equip.RELAY_PROCESS],
                     ["exec", "jn-gsw", "pkill", "-9", "-f", equip.RELAY_PROCESS]]
    start = next(i for i, c in enumerate(calls) if c[:2] == ["exec", "-d"])
    assert calls.index(kills[1]) < start

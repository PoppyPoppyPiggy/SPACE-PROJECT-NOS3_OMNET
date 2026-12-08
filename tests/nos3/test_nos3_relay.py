"""nos3.sh relay: stops the old relay and reports a start only when the new relay has opened its port.

docker is replaced by a fake, so no real container is touched. The fake writes down the arguments it got and answers from the state files in a folder.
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
pytestmark = pytest.mark.skipif(not all(p.exists() for p in NEEDS), reason="no live_ot run environment (OMNeT++ · INET build)")

PROC = ["exec", "jn-gsw", "pgrep", "-f", equip.RELAY_PROCESS]
STARTED = "04:37:36 relay COSMOS command relay started: TCP 7701\n"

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
        left = get("ends_after")                    # ends after the new relay has been checked this many times
        if get("started") == "1" and left:
            put("ends_after", str(int(left) - 1))
            if int(left) <= 0:
                put("running", "0")
        sys.exit(0 if get("running") == "1" else 1)
    if argv[:3] == ["exec", "jn-gsw", "pkill"]:
        if "-9" in argv or get("stubborn") != "1":   # stubborn: an old relay that does not end on the terminate signal alone
            put("running", "0")
        sys.exit(0)
    if argv[:2] == ["exec", "-d"]:                   # starts the new relay
        if get("running") == "1":                    # the old relay still holds the port: the new relay cannot start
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
           "DOCKER_HOST": "unix:///nonexistent/docker.sock"}           # if the real docker is called, it has nothing to reach
    return SimpleNamespace(dir=state, env=env)


def relay(box):
    p = subprocess.run(["bash", str(SCRIPT), "relay"], env=box.env, capture_output=True, text=True, timeout=60)
    calls = [json.loads(ln) for ln in (box.dir / "calls.jsonl").read_text(encoding="utf-8").splitlines()]
    return p, calls


def test_relay_reports_the_start_only_after_the_new_relay_opened_its_port(box):
    (box.dir / "running").write_text("1")                                   # the old relay is running
    p, calls = relay(box)
    assert p.returncode == 0 and p.stderr == ""
    assert p.stdout.strip() == "COSMOS command relay started (TCP 7701, log: docker logs jn-gsw)"
    kinds = [c[2] if c[:2] == ["exec", "jn-gsw"] else c[0] if c[0] != "exec" else "start" for c in calls]
    assert kinds[0] == "pkill" and kinds.index("cp") < kinds.index("start") < kinds.index("logs")
    assert calls[0] == ["exec", "jn-gsw", "pkill", "-f", equip.RELAY_PROCESS]
    assert kinds.index("pgrep") < kinds.index("cp"), "the copy is replaced only after the old relay is confirmed ended"
    logs = next(c for c in calls if c[0] == "logs")
    assert logs[1] == "--since" and float(logs[2]) > 1e9 and logs[3] == "jn-gsw", "only the records after this start are read"


def test_relay_looks_for_the_process_without_a_shell(box):
    # Wrapped in sh -c, that shell's command line holds the searched text, so it is always found. Uses the same regex as the runner (ivv/equip.py)
    _p, calls = relay(box)
    finds = [c for c in calls if "pgrep" in c or "pkill" in c]
    assert finds and all(c[:3] in (PROC[:3], ["exec", "jn-gsw", "pkill"]) for c in finds)
    assert all(c[-1] == equip.RELAY_PROCESS and "sh" not in c for c in finds)
    assert not any("pgrep" in " ".join(c) and "sh" in c for c in calls)


def test_relay_fails_when_the_new_relay_did_not_stay_up(box):
    (box.dir / "mode").write_text("dies")                                   # ended at once, e.g. from a syntax error
    p, _calls = relay(box)
    assert p.returncode == 1 and p.stdout == ""
    assert p.stderr.strip() == "COSMOS command relay did not start. Check docker logs jn-gsw for the reason"


def test_relay_fails_when_the_relay_ends_before_it_opens_its_port(box):
    # the relay opens its port after it has loaded COSMOS: being alive before that does not mean it started
    (box.dir / "mode").write_text("late")
    (box.dir / "ends_after").write_text("2")
    p, calls = relay(box)
    assert p.returncode == 1 and "did not start" in p.stderr
    assert sum(1 for c in calls if c[0] == "logs") >= 2, "reads again until the start record appears"


def test_relay_does_not_take_an_older_start_record_for_this_start(box):
    # the fake ignores --since, so this models the case where the new relay left no log: the old log is before since, so docker does not return it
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

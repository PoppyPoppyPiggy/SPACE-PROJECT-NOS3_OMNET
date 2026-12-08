"""console/run.sh one-step start: stops the old console on the same port, starts a new one, and opens the token address in the browser once the server answers.

A fake that prints the same kind of address line is used instead of the real server.py. A free port is picked, so the running console (8080) is not touched.
"""
import os
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

# like the real server.py, prints the address line (with token) first and only listens on that port a little later. The token used is kept in started.log
FAKE_SERVER = '''import http.server, os, secrets, sys, time
a = sys.argv[1:]
port = int(a[a.index("--port") + 1]) if "--port" in a else 8080
token = a[a.index("--token") + 1] if "--token" in a else os.environ.get("CONSOLE_TOKEN") or secrets.token_urlsafe(8)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "started.log"), "a") as f:
    f.write(f"{port} {token} {' '.join(a)}\\n")
print(f"Web console (fake): http://localhost:{port}/?token={token}", flush=True)
time.sleep(0.5)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(401)
        self.end_headers()
    def log_message(self, *x):
        pass
http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()
'''

# instead of a browser: records whether the server was already listening when called (up/down) and the address
FAKE_OPENER = '''#!/usr/bin/env bash
hp=${1#http://}; hp=${hp%%/*}
if (exec 3<>"/dev/tcp/127.0.0.1/${hp##*:}") 2>/dev/null; then s=up; else s=down; fi
echo "$s $1" >> "$(dirname "$0")/opened.log"
'''


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def listening(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_for(pred, timeout: float = 15) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.1)
    return False


@pytest.fixture
def tree(tmp_path):
    (tmp_path / "console").mkdir()
    shutil.copy(REPO / "console" / "run.sh", tmp_path / "console" / "run.sh")
    (tmp_path / "console" / "server.py").write_text(FAKE_SERVER)
    (tmp_path / "open.sh").write_text(FAKE_OPENER)
    (tmp_path / "open.sh").chmod(0o755)
    procs = []
    yield tmp_path, procs
    for p in procs:  # ends the whole session (including the server and line reader under run.sh)
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        p.wait(timeout=10)


def start_old(tree, procs, port):  # imitates an old console started in another window
    p = subprocess.Popen(["python3", "console/server.py", "--port", str(port)], cwd=tree,
                         stdout=subprocess.DEVNULL, start_new_session=True)
    procs.append(p)
    assert wait_for(lambda: listening(port))
    return p


def launch(tree, procs, *args):
    env = {**os.environ, "CONSOLE_OPEN_CMD": str(tree / "open.sh")}
    p = subprocess.Popen(["bash", str(tree / "console" / "run.sh"), *args], cwd=tree, env=env,
                         stdout=subprocess.DEVNULL, start_new_session=True)
    procs.append(p)
    return p


def test_replaces_older_console_on_same_port_and_opens_browser_when_ready(tree):
    root, procs = tree
    port, other = free_port(), free_port()
    old = start_old(root, procs, port)
    neighbour = start_old(root, procs, other)
    launch(root, procs, "--port", str(port))

    assert old.wait(timeout=15) is not None                # the old console on the same port is stopped
    assert wait_for(lambda: (root / "opened.log").exists())
    state, url = (root / "opened.log").read_text().split()
    new_token = (root / "console" / "started.log").read_text().splitlines()[-1].split()[1]
    assert url == f"http://localhost:{port}/?token={new_token}"   # the address the new server printed, as is
    assert state == "up"                                    # opens after the server has started listening
    assert neighbour.poll() is None                         # a console on another port is left alone


def test_given_token_is_what_opens(tree):
    root, procs = tree
    port = free_port()
    launch(root, procs, "--port", str(port), "--token", "abc123")
    assert wait_for(lambda: (root / "opened.log").exists())
    assert (root / "opened.log").read_text().split()[1] == f"http://localhost:{port}/?token=abc123"


# ---------------------------------------------------------------- console/preview.sh: work preview console

def launch_preview(tree, procs, *args):
    shutil.copy(REPO / "console" / "preview.sh", tree / "console" / "preview.sh")
    env = {**os.environ, "CONSOLE_OPEN_CMD": str(tree / "open.sh")}
    env.pop("CONSOLE_TOKEN", None)
    p = subprocess.Popen(["bash", str(tree / "console" / "preview.sh"), *args], cwd=tree, env=env,
                         stdout=subprocess.DEVNULL, start_new_session=True)
    procs.append(p)
    return p


def started(root):
    log = root / "console" / "started.log"
    return [ln.split() for ln in log.read_text().splitlines()] if log.exists() else []


def test_preview_starts_a_dev_console_and_keeps_its_token_when_started_again(tree):
    root, procs = tree
    port = free_port()
    launch_preview(root, procs, "--port", str(port))
    assert wait_for(lambda: (root / "opened.log").exists())
    first = started(root)[-1]
    assert first[0] == str(port) and "--dev" in first and "--token" not in first, "the token is not put on the command line"
    assert (root / "opened.log").read_text().split()[1] == f"http://localhost:{port}/?token={first[1]}"

    launch_preview(root, procs, "--port", str(port))     # restarts after a Python file is changed
    assert wait_for(lambda: len(started(root)) == 2 and listening(port))
    assert started(root)[-1][1] == first[1], "the token is carried over so the open screen continues"
    time.sleep(1.0)
    assert len((root / "opened.log").read_text().splitlines()) == 1, "a restart does not open the browser again"

    launch_preview(root, procs, "--port", str(port), "--open")   # when the tab was closed: reopens with the same token
    assert wait_for(lambda: len((root / "opened.log").read_text().splitlines()) == 2)
    assert (root / "opened.log").read_text().splitlines()[-1].split()[1] == f"http://localhost:{port}/?token={first[1]}"
    assert "--open" not in started(root)[-1], "--open is not passed to the server"


def test_preview_uses_its_own_port_and_refuses_the_operating_console_port(tree):
    root, procs = tree
    shutil.copy(REPO / "console" / "preview.sh", root / "console" / "preview.sh")
    p = subprocess.run(["bash", str(root / "console" / "preview.sh"), "--port", "8080"], cwd=root,
                       capture_output=True, text=True, timeout=20)
    assert p.returncode == 2 and "8080" in p.stderr and started(root) == []
    text = (REPO / "console" / "preview.sh").read_text(encoding="utf-8")
    assert "port=18081" in text, "without a port the preview port is used"

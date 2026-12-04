"""console/run.sh 한 번에 띄우기: 같은 포트의 옛 콘솔을 내리고, 새로 띄우고, 서버가 답하면 토큰 주소를 브라우저로 연다.

진짜 server.py 대신 같은 모양의 주소 줄을 찍는 가짜를 쓴다. 포트는 빈 포트를 골라, 떠 있는 콘솔(8080)은 건드리지 않는다.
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

# 진짜 server.py처럼 주소 줄(토큰 포함)을 먼저 찍고, 조금 뒤에야 그 포트에서 받는다. 쓴 토큰은 started.log에 남긴다
FAKE_SERVER = '''import http.server, os, secrets, sys, time
a = sys.argv[1:]
port = int(a[a.index("--port") + 1]) if "--port" in a else 8080
token = a[a.index("--token") + 1] if "--token" in a else os.environ.get("CONSOLE_TOKEN") or secrets.token_urlsafe(8)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "started.log"), "a") as f:
    f.write(f"{port} {token} {' '.join(a)}\\n")
print(f"웹 콘솔(가짜): http://localhost:{port}/?token={token}", flush=True)
time.sleep(0.5)
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(401)
        self.end_headers()
    def log_message(self, *x):
        pass
http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()
'''

# 브라우저 대신: 불렸을 때 서버가 이미 받고 있었는지(up/down)와 주소를 남긴다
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
    for p in procs:  # 세션째로 끝낸다(run.sh 아래의 서버·줄 읽기까지)
        try:
            os.killpg(p.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        p.wait(timeout=10)


def start_old(tree, procs, port):  # 다른 창에서 띄워 둔 옛 콘솔 흉내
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

    assert old.wait(timeout=15) is not None                # 같은 포트의 옛 콘솔은 내려간다
    assert wait_for(lambda: (root / "opened.log").exists())
    state, url = (root / "opened.log").read_text().split()
    new_token = (root / "console" / "started.log").read_text().splitlines()[-1].split()[1]
    assert url == f"http://localhost:{port}/?token={new_token}"   # 새 서버가 찍은 주소 그대로
    assert state == "up"                                    # 서버가 받기 시작한 뒤에 연다
    assert neighbour.poll() is None                         # 다른 포트의 콘솔은 그대로 둔다


def test_given_token_is_what_opens(tree):
    root, procs = tree
    port = free_port()
    launch(root, procs, "--port", str(port), "--token", "abc123")
    assert wait_for(lambda: (root / "opened.log").exists())
    assert (root / "opened.log").read_text().split()[1] == f"http://localhost:{port}/?token=abc123"


# ---------------------------------------------------------------- console/preview.sh: 작업 미리보기 콘솔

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
    assert first[0] == str(port) and "--dev" in first and "--token" not in first, "토큰은 명령줄에 싣지 않는다"
    assert (root / "opened.log").read_text().split()[1] == f"http://localhost:{port}/?token={first[1]}"

    launch_preview(root, procs, "--port", str(port))     # 파이썬 파일을 고친 뒤 다시 띄운다
    assert wait_for(lambda: len(started(root)) == 2 and listening(port))
    assert started(root)[-1][1] == first[1], "토큰을 이어받아 열려 있는 화면이 이어진다"
    time.sleep(1.0)
    assert len((root / "opened.log").read_text().splitlines()) == 1, "다시 띄울 때는 브라우저를 또 열지 않는다"

    launch_preview(root, procs, "--port", str(port), "--open")   # 탭을 닫았을 때: 같은 토큰으로 다시 연다
    assert wait_for(lambda: len((root / "opened.log").read_text().splitlines()) == 2)
    assert (root / "opened.log").read_text().splitlines()[-1].split()[1] == f"http://localhost:{port}/?token={first[1]}"
    assert "--open" not in started(root)[-1], "--open은 서버로 넘기지 않는다"


def test_preview_uses_its_own_port_and_refuses_the_operating_console_port(tree):
    root, procs = tree
    shutil.copy(REPO / "console" / "preview.sh", root / "console" / "preview.sh")
    p = subprocess.run(["bash", str(root / "console" / "preview.sh"), "--port", "8080"], cwd=root,
                       capture_output=True, text=True, timeout=20)
    assert p.returncode == 2 and "8080" in p.stderr and started(root) == []
    text = (REPO / "console" / "preview.sh").read_text(encoding="utf-8")
    assert "port=18081" in text, "주지 않으면 미리보기 포트를 쓴다"

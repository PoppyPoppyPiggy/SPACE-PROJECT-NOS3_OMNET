#!/usr/bin/env bash
# rehearse-userns.sh가 네임스페이스 안에서 실행한다. 직접 실행하지 않는다.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
GEN="$LIVE_ROOT/simulations/generated"
WORK="$(mktemp -d)"

# 끝날 때 이 스크립트가 띄운 프로세스와 그 자식(run.sh 아래 opp_run·tee)을 모두 멈춘다.
# pkill -f는 쓰지 않는다: PID 네임스페이스를 나누지 않았으므로 호스트의 실제 실행까지 죽일 수 있다.
kill_tree() {
    local child
    for child in $(ps -o pid= --ppid "$1" 2>/dev/null); do
        kill_tree "$child"
    done
    kill "$1" 2>/dev/null || true
}
trap 'for j in $(jobs -p); do kill_tree "$j"; done; wait 2>/dev/null; rm -rf "$WORK"' EXIT
ip link set lo up

# 컨테이너 대신: 노드마다 새 네트워크 네임스페이스에서 잠자는 프로세스
declare -A PID
for node in $(python3 -c 'import json,sys; [print(e["node"]) for e in json.load(open(sys.argv[1]))["endpoints"]]' "$GEN/bindings.json"); do
    unshare --net sleep 100000 &
    PID[$node]=$!
done
sleep 0.5

# net-up.sh가 부르는 docker inspect를 흉내 낸다: 마지막 인자(컨테이너 이름)에 맞는 PID를 출력한다
mkdir -p "$WORK/bin"
{
    echo '#!/usr/bin/env bash'
    echo 'case "${@: -1}" in'
    for n in "${!PID[@]}"; do echo "  $n) echo ${PID[$n]};;"; done
    echo '  *) echo 0;; esac'
} > "$WORK/bin/docker"
chmod +x "$WORK/bin/docker"
SUDO_USER=root PATH="$WORK/bin:$PATH" "$GEN/net-up.sh" | tail -2

# 임시 서비스: HTTP 443(모든 경로에 placeholder 응답), DB 자리에는 TCP 5432 수신기
cat > "$WORK/placeholder_http.py" <<'PY'
import http.server
import sys


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = f"placeholder {sys.argv[1]}".encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


http.server.ThreadingHTTPServer(("0.0.0.0", 443), Handler).serve_forever()
PY
cat > "$WORK/tcp_listener.py" <<'PY'
import socket

server = socket.socket()
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("0.0.0.0", 5432))
server.listen(16)
while True:
    conn, _ = server.accept()
    conn.close()
PY
for n in "${!PID[@]}"; do
    case "$n" in
    workload-driver) ;;
    *-db) nsenter -t "${PID[$n]}" -n python3 "$WORK/tcp_listener.py" & ;;
    *) nsenter -t "${PID[$n]}" -n python3 "$WORK/placeholder_http.py" "$n" & ;;
    esac
done

# 시뮬레이션(실시간, Cmdenv)
# 이전 실행을 가리키는 LATEST를 쓰지 않도록 지우고, 이번 리허설 실행이 만든 폴더만 기다린다
rm -f "$LIVE_ROOT/results/LATEST"
LIVE_RUN_SUFFIX=-rehearsal "$LIVE_ROOT/scripts/run.sh" sim Cmdenv Run > "$WORK/sim-console.log" 2>&1 &
SIM=$!
for _ in $(seq 1 60); do
    RUN_DIR="$(cat "$LIVE_ROOT/results/LATEST" 2>/dev/null || true)"
    [[ "$RUN_DIR" == *-rehearsal && -f "$RUN_DIR/sim.log" ]] && grep -q "Running simulation" "$RUN_DIR/sim.log" && break
    if ! kill -0 "$SIM" 2>/dev/null; then
        echo "시뮬레이션이 시작하지 못했다:"
        cat "$WORK/sim-console.log"
        exit 1
    fi
    sleep 1
done
sleep 3
echo "리허설 실행: $RUN_DIR"

# 판정: 실제 실행과 같은 flows.py를 netns 모드로 부른다
pids=()
for n in "${!PID[@]}"; do pids+=(--pid "$n=${PID[$n]}"); done
rc=0
python3 "$LIVE_ROOT/tools/flows.py" once --run-dir "$RUN_DIR" --mode netns "${pids[@]}" || rc=1
cp "$WORK/sim-console.log" "$RUN_DIR/console.log" 2>/dev/null || true
exit $rc

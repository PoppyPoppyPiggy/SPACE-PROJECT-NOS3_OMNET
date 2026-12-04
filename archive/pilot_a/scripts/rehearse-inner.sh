#!/usr/bin/env bash
# rehearse-userns.sh가 네임스페이스 안에서 실행한다. 직접 실행하지 않는다.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
GEN="$PILOT_ROOT/simulations/generated"
WORK="$(mktemp -d)"
BLOB_BYTES=$((20 * 1024 * 1024))   # check_pilot.py T8이 내려받는 20 MiB 파일

# 끝날 때 이 스크립트가 띄운 프로세스와 그 자식(run.sh 아래 opp_run·tee)을 모두 멈춘다.
# pkill -f는 쓰지 않는다: PID 네임스페이스를 나누지 않았으므로 호스트의 실제 파일럿 실행까지 죽일 수 있다.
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
SUDO_USER=root PATH="$WORK/bin:$PATH" "$GEN/net-up.sh"

# 서버: 20 MiB 파일과 작은 파일을 HTTP로 제공(호스트 python, 서버 네임스페이스 안)
mkdir -p "$WORK/www"
echo pilot-a-ok > "$WORK/www/index.html"
head -c "$BLOB_BYTES" /dev/urandom > "$WORK/www/blob"
nsenter -t "${PID[pa-server]}" -n python3 -m http.server 80 --bind 0.0.0.0 --directory "$WORK/www" >"$WORK/http.log" 2>&1 &

# 판정: 실제 실행과 같은 check_pilot.py를 netns 모드로 부른다. $1 실행 폴더, $2 시험
pids=()
for n in "${!PID[@]}"; do pids+=(--pid "$n=${PID[$n]}"); done
check() {
    python3 "$PILOT_ROOT/tools/check_pilot.py" --bindings "$GEN/bindings.json" --run-dir "$1" --test "$2" --mode netns "${pids[@]}"
}

# 시뮬레이션(실시간, Cmdenv)
# 이전 실행을 가리키는 LATEST를 쓰지 않도록 지우고, 이번 리허설 실행이 만든 폴더만 기다린다
rm -f "$PILOT_ROOT/results/LATEST"
PILOT_RUN_SUFFIX=-rehearsal "$PILOT_ROOT/scripts/run.sh" sim Cmdenv Run > "$WORK/sim-console.log" 2>&1 &
SIM=$!
for _ in $(seq 1 60); do
    RUN_DIR="$(cat "$PILOT_ROOT/results/LATEST" 2>/dev/null || true)"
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
rc=0
check "$RUN_DIR" basic || rc=1
check "$RUN_DIR" stop || rc=1
cp "$WORK/sim-console.log" "$RUN_DIR/console.log" 2>/dev/null || true

# 링크 단절 시험: LinkBreak 설정(40 s에 A3 링크를 끊음)으로 다시 시작한다. TAP은 그대로 쓴다.
if [[ "${REHEARSE_LINKBREAK:-1}" == 1 ]]; then
    rm -f "$PILOT_ROOT/results/LATEST"
    PILOT_RUN_SUFFIX=-rehearsal "$PILOT_ROOT/scripts/run.sh" sim Cmdenv LinkBreak > "$WORK/sim-lb.log" 2>&1 &
    for _ in $(seq 1 30); do
        LB_DIR="$(cat "$PILOT_ROOT/results/LATEST" 2>/dev/null || true)"
        if [[ "$LB_DIR" == *LinkBreak-rehearsal ]]; then break; fi
        sleep 1
    done
    if [[ "$LB_DIR" != *LinkBreak-rehearsal ]]; then
        echo "LinkBreak 리허설이 시작하지 못했다"
        cat "$WORK/sim-lb.log"
        exit 1
    fi
    echo "리허설 실행(LinkBreak): $LB_DIR"
    check "$LB_DIR" linkbreak || rc=1
fi
exit $rc

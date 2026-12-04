#!/usr/bin/env bash
# 파일럿 A 실행 도우미. 권한이 필요한 단계(net-up/net-down)는 이 스크립트가 하지 않는다.
#   run.sh gen                                 SoT 검사 → OMNeT++ 입력·접속 스크립트 생성
#   run.sh up                                  컨테이너 2개를 network none으로 시작
#   sudo simulations/generated/net-up.sh       (사용자가 직접 실행)
#   run.sh sim [Cmdenv|Qtenv] [Run|LinkBreak]  시뮬레이션 실행(실시간)
#   run.sh check [basic|stop|linkbreak]        판정(02 §11 A)
#   sudo simulations/generated/net-down.sh     (사용자가 직접 실행)
#   run.sh down                                컨테이너 정리
#   run.sh status                              컨테이너·호스트 인터페이스·시뮬레이션 상태
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
GEN="$PILOT_ROOT/simulations/generated"
cmd="${1:-status}"
shift || true

containers() {
    python3 -c 'import json,sys; [print(e["container"]) for e in json.load(open(sys.argv[1]))["endpoints"]]' "$GEN/bindings.json"
}

case "$cmd" in
gen)
    python3 "$PILOT_REPO/tools/check/check_topology.py" "$PILOT_REPO/sot/pilot_a" --check-host
    python3 "$PILOT_REPO/tools/gen/sot_to_omnet.py" "$PILOT_REPO/sot/pilot_a" --network PilotA -o "$GEN"
    ;;
up)
    # 파일럿 전용 역할: pa-client는 대기, pa-server는 busybox httpd(작은 파일 + 20 MiB 파일)
    docker run -d --name pa-client --hostname pa-client --network none "$PILOT_IMAGE" sleep 2147483647
    docker run -d --name pa-server --hostname pa-server --network none "$PILOT_IMAGE" sh -c \
        'mkdir -p /www && echo pilot-a-ok > /www/index.html && dd if=/dev/urandom of=/www/blob bs=1048576 count=20 2>/dev/null && exec httpd -f -p 80 -h /www'
    docker ps --filter name=pa- --format '{{.Names}} {{.Image}} {{.Status}}'
    echo "다음: sudo $GEN/net-up.sh"
    ;;
sim)
    ui="${1:-Cmdenv}"
    config="${2:-Run}"
    # opp_run에 cap_net_admin이 있으면 없는 TAP을 새로 만들어 버린다(2026-11-10 확인).
    # 그러면 시뮬레이션은 돌지만 컨테이너와 연결되지 않으므로, net-up.sh가 만든 TAP과 veth가 tc로 이어져 있는지 먼저 본다.
    python3 - "$GEN/bindings.json" <<'PY' || exit 1
import json, subprocess, sys
missing = []
for ep in json.load(open(sys.argv[1]))["endpoints"]:
    for src, dst in ((ep["tap"], ep["veth_host"]), (ep["veth_host"], ep["tap"])):
        out = subprocess.run(["tc", "filter", "show", "dev", src, "ingress"], capture_output=True, text=True).stdout
        if f"redirect to device {dst}" not in out.lower():  # tc 출력은 "Egress Redirect to device X"
            missing.append(f"{ep['node']}: {src} → {dst} tc 리다이렉트가 없다")
if missing:
    print("net-up.sh를 먼저 실행한다:\n  " + "\n  ".join(missing), file=sys.stderr)
    sys.exit(1)
PY
    run_dir="$PILOT_ROOT/results/$(date +%Y%m%d-%H%M%S)-$config${PILOT_RUN_SUFFIX:-}"
    mkdir -p "$run_dir"
    printf '%s\n' "$run_dir" > "$PILOT_ROOT/results/LATEST"
    gui=()
    if [[ "$ui" == Qtenv ]]; then
        gui=(-l "$PILOT_OMNET_ROOT/lib/oppqtenv")
    fi
    ned_exclusions="$(paste -sd ';' "$PILOT_INET_EMU/.nedexclusions")"
    command=(opp_run -u "$ui" "${gui[@]}" -l "$PILOT_INET_EMU/src/INET"
             -n "$PILOT_REPO/model/ned:$GEN:$PILOT_INET_EMU/src" -x "$ned_exclusions"
             -f "$PILOT_ROOT/simulations/omnetpp.ini" -c "$config" -r 0 --result-dir="$run_dir")
    python3 "$PILOT_ROOT/tools/write_manifest.py" --run-dir "$run_dir" --config "$config" --ui "$ui" -- "${command[@]}"
    echo "결과: $run_dir"
    cd "$PILOT_ROOT/simulations"
    "${command[@]}" 2>&1 | tee "$run_dir/sim.log"
    ;;
check)
    python3 "$PILOT_ROOT/tools/check_pilot.py" --bindings "$GEN/bindings.json" \
        --run-dir "$(cat "$PILOT_ROOT/results/LATEST")" --test "${1:-basic}" --mode docker
    ;;
down)
    for c in $(containers); do
        docker rm -f "$c" >/dev/null 2>&1 && echo "removed $c" || true
    done
    ;;
status)
    docker ps -a --filter name=pa- --format '{{.Names}} {{.Status}}' || true
    ip -br link | grep -E '^dt[tbh]' || echo "(dt* 호스트 인터페이스 없음)"
    # TAP(dtt*)과 호스트 쪽 veth(dth*)마다 tc 리다이렉트 대상을 보여 준다
    for dev in $(ip -br link | awk '/^dt[th]/{sub(/@.*/,"",$1); print $1}'); do
        # 리다이렉트가 없는 장치에서 grep이 실패해도(set -e·pipefail) 나머지 장치와 시뮬레이션 상태를 계속 보인다
        tc filter show dev "$dev" ingress | grep -io "redirect to device [a-z0-9]*" | sed "s/^/$dev: /" || true
    done
    pgrep -af 'opp_run.*PilotA|opp_run.*pilot_a' || echo "(시뮬레이션 실행 중 아님)"
    ;;
*)
    echo "알 수 없는 명령: $cmd" >&2
    exit 2
    ;;
esac

#!/usr/bin/env bash
# OT 구조(55노드, 실제 컨테이너 24개, 방화벽 7대, 지상국 안테나·RF, 우주 구간, NOS3) 실트래픽 실행 도우미.
# 권한이 필요한 net-up/net-down은 하지 않는다.
#   run.sh gen                 SoT(ot_target) → OMNeT++ 입력·방화벽 규칙·접속 스크립트 생성
#   run.sh up                  컨테이너 24개(업무 12 + OT·우주 장비 8 + 위성 본체 1 + NOS3 경계 3)와 NOS3 위성 안을 시작
#   sudo simulations/generated/net-up.sh      (사용자가 직접 실행)
#   run.sh sim [Qtenv|Cmdenv]  시뮬레이션 실행(실시간)
#   run.sh flows [once|loop]   흐름 판정(F·O 허용, N 차단) / 연속 트래픽
#   run.sh follow              NOS3 궤도 따라가기(nos3.sh follow)를 뒤에서 (다시) 띄운다. up이 알아서 띄운다
#   sudo simulations/generated/net-down.sh    (사용자가 직접 실행)
#   run.sh down | status
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
GEN="$LIVE_GEN"
RUNTIME="$LIVE_RUNTIME"   # 시나리오 파일(run.sh sim이 쓴다). OT 컨테이너에는 /run/dtwin으로 읽기 전용 마운트
cmd="${1:-status}"; shift || true

nodes() {  # 실제 단말(컨테이너) 이름, 한 줄에 하나
    endpoints | cut -d' ' -f1
}

# 업무 자리표시 HTTP 서버(443, TLS 없음). 첫 줄 #!/bin/sh가 없으면 musl의 nc -e가 실행하지 못한다
HTTP_SH='#!/bin/sh
read -r l; while read -r h; do h=$(printf %s "$h" | tr -d "\r"); [ -z "$h" ] && break; done
b="placeholder $NODE $(date -u +%H:%M:%S)"; printf "HTTP/1.0 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" "${#b}" "$b"'

ot() {  # OT·우주 장비 컨테이너 하나: ot 노드 역할 [이름=값 …](환경 변수)
    local n="$1" role="$2"; shift 2
    local envs=(-e NODE="$n" -e PYTHONUNBUFFERED=1) kv
    for kv in "$@"; do
        envs+=(-e "$kv")
    done
    docker run -d --name "$n" --hostname "$n" --network none "${envs[@]}" -v "$LIVE_ROOT/services:/sim:ro" -v "$RUNTIME:/run/dtwin:ro" \
        "$LIVE_OT_IMAGE" python3 /sim/ot_sim.py "$role" >/dev/null
}

FOLLOW_PID="$RUNTIME/nos3/follow.pid"
follow_stop() {  # 기록된 pid가 아직 nos3.sh follow일 때만 끝낸다(pid는 다른 프로세스에 다시 쓰였을 수 있다)
    local pid
    pid="$(cat "$FOLLOW_PID" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && { tr '\0' ' ' < "/proc/$pid/cmdline"; } 2>/dev/null | grep -q 'nos3.sh follow'; then
        kill "$pid" 2>/dev/null || true
    fi
    rm -f "$FOLLOW_PID"
}
follow_start() {  # nos3.sh follow를 뒤에서 하나만 돌린다(기록: logs/nos3-follow.log)
    follow_stop
    mkdir -p "$(dirname "$FOLLOW_PID")" "$LIVE_ROOT/logs"
    nohup "$LIVE_ROOT/nos3/nos3.sh" follow >> "$LIVE_ROOT/logs/nos3-follow.log" 2>&1 &
    echo $! > "$FOLLOW_PID"
    echo "NOS3 궤도 따라가기 시작(pid $!, 기록 logs/nos3-follow.log)"
}

case "$cmd" in
gen)
    python3 "$LIVE_REPO/tools/check/check_topology.py" "$LIVE_REPO/sot/ot_target" --check-host | tail -1
    python3 "$LIVE_REPO/tools/gen/sot_to_omnet.py" "$LIVE_REPO/sot/ot_target" --network LiveOt -o "$GEN"
    python3 "$LIVE_REPO/tools/space/space_scenario.py" ini "$LIVE_ROOT/space.yaml" "$GEN/space.ini"
    ;;
up)
    mkdir -p "$RUNTIME"
    # NOS3 연계: 위성 안(cFS·42·NOS Engine·장비 모의기)을 먼저 띄운다. 경계 노드(jn-gsw·jn-crypto·jn-nos3)는 아래에서
    if nodes | grep -qx jn-nos3; then "$LIVE_ROOT/nos3/nos3.sh" onboard-up; fi
    for n in $(nodes); do
        case "$n" in
        workload-driver|atk-it) docker run -d --name "$n" --hostname "$n" --network none "$LIVE_IMAGE" sleep 2147483647 >/dev/null ;;   # atk-it: 보안 시험용 공격자(쉼. docker exec로 공격)
        atk-link) docker run -d --name "$n" --hostname "$n" --network none -v "$LIVE_ROOT/services:/sim:ro" "$LIVE_OT_IMAGE" sleep 2147483647 >/dev/null ;;   # 링크 부문 시작 지점의 공격자(ot_sim.py inject·jam을 docker exec로)
        *-db) docker run -d --name "$n" --hostname "$n" --network none -e POSTGRES_HOST_AUTH_METHOD=trust "$LIVE_IMAGE" >/dev/null ;;
        gn-egse) ot "$n" egse ;;
        gn-tvac-plc) ot "$n" plc ;;
        jn-fep) ot "$n" fep SAT="$(ipof jn-sat)" ;;
        jn-acu) ot "$n" acu ANTENNA="$(sotip jn-gs-rf.eth0):5201" ;;
        jn-sat) ot "$n" sat FEP="$(ipof jn-fep)" ;;
        jn-gsw|jn-crypto|jn-nos3) "$LIVE_ROOT/nos3/nos3.sh" container "$n" ;;
        gn-ccs) ot "$n" ccs EGSE="$(ipof gn-egse)" TEST_API="$(ipof test-api)" PERIOD=3 ;;
        gn-scada) ot "$n" scada PLC="$(ipof gn-tvac-plc)" PERIOD=2 ;;
        jn-mcs) ot "$n" mcs FEP="$(ipof jn-fep)" OPS_API="$(ipof ops-api)" PERIOD=3 ;;
        jn-fds) ot "$n" fds ACU="$(ipof jn-acu)" PERIOD=1 ;;
        *) docker run -d --name "$n" --hostname "$n" --network none -e NODE="$n" -e HTTP_SH="$HTTP_SH" "$LIVE_IMAGE" \
               sh -c 'printf "%s\n" "$HTTP_SH" > /tmp/http.sh && chmod +x /tmp/http.sh && exec nc -lk -p 443 -e /tmp/http.sh' >/dev/null ;;
        esac
        echo "started $n"
    done
    # NOS3 연계 3단계: Qtenv ▶▶가 궤도 epoch를 정하면 42를 거기에 맞추고, 패스가 시작되면 무선 텔레메트리를 켠다
    if nodes | grep -qx jn-nos3; then follow_start; fi
    echo "다음: sudo $GEN/net-up.sh"
    ;;
follow)
    follow_start
    ;;
sim)
    ui="${1:-Qtenv}"; config="${2:-Run}"
    python3 - "$GEN/bindings.json" <<'PY' || exit 1
import json, subprocess, sys
bad = []
for e in json.load(open(sys.argv[1]))["endpoints"]:
    for a, b in ((e["tap"], e["veth_host"]), (e["veth_host"], e["tap"])):
        out = subprocess.run(["tc", "filter", "show", "dev", a, "ingress"], capture_output=True, text=True).stdout
        if f"redirect to device {b}" not in out.lower():
            bad.append(f"{e['node']}: {a} → {b} tc 리다이렉트가 없다")
if bad:
    print("net-up.sh를 먼저 실행한다:\n  " + "\n  ".join(bad), file=sys.stderr)
    sys.exit(1)
PY
    # 우주 구간 시각 기준(epoch) = 지금 − pass_offset. INET(명령줄)과 컨테이너(runtime/scenario.json)가 같은 값을 쓴다.
    # INET 궤도 시계는 실행 시작(Qtenv ▶▶)까지 멈춰 있다가 그때 epoch를 다시 정해 scenario.json을 고쳐 쓴다.
    # 그래서 파일이 이미 있으면 epoch를 그대로 둔다(--keep). 띄울 때마다 바꾸면 follow가 NOS3 42를 헛되이 다시 맞춘다
    epoch="$(python3 "$LIVE_REPO/tools/space/space_scenario.py" runtime "$LIVE_ROOT/space.yaml" "$RUNTIME/scenario.json" --keep \
             ${LIVE_PASS_OFFSET:+--offset "$LIVE_PASS_OFFSET"})"
    run_dir="$LIVE_ROOT/results/$(date +%Y%m%d-%H%M%S)-$config${LIVE_RUN_SUFFIX:-}"
    mkdir -p "$run_dir"
    printf '%s\n' "$run_dir" > "$LIVE_ROOT/results/LATEST"
    gui=()
    if [[ "$ui" == Qtenv ]]; then
        gui=(-l "$LIVE_OMNET_ROOT/lib/oppqtenv")
        # 아이콘 아래 이름을 한국어 표시 이름으로, 지난번에 열어 둔 검사 창은 닫힌 채로 시작한다
        python3 "$LIVE_REPO/tools/qtenv/qtenv_prefs.py" "$(sed -n 's/^network = //p' "$GEN/generated.ini")" \
            --local "$LIVE_ROOT/simulations/.qtenvrc"
    fi
    excl="$(paste -sd ';' "$LIVE_INET_EMU/.nedexclusions")"
    command=(opp_run -u "$ui" "${gui[@]}" -l "$LIVE_INET_EMU/src/INET" -l "$LIVE_REPO/model/src/dtwin"
             -n "$LIVE_REPO/model/ned:$GEN:$LIVE_INET_EMU/src" -x "$excl"
             -f "$LIVE_ROOT/simulations/omnetpp.ini" -c "$config" -r 0 --result-dir="$run_dir"
             "--**.orbit.epoch=$epoch" "--**.orbit.scenarioFile=\"$RUNTIME/scenario.json\""
             ${LIVE_PASS_OFFSET:+"--**.orbit.runStartTime=${LIVE_PASS_OFFSET}s"})
    cp "$RUNTIME/scenario.json" "$run_dir/scenario.json"   # 띄울 때의 epoch(실행이 끝나면 아래에서 덮어쓴다)
    python3 "$LIVE_ROOT/tools/write_manifest.py" --run-dir "$run_dir" --config "$config" --ui "$ui" -- "${command[@]}"
    echo "결과: $run_dir"
    cd "$LIVE_ROOT/simulations"
    "${command[@]}" 2>&1 | tee "$run_dir/sim.log"
    cp "$RUNTIME/scenario.json" "$run_dir/scenario.json"   # 실행 시작 때 고쳐 쓴 epoch
    ;;
flows)
    python3 "$LIVE_ROOT/tools/flows.py" "${1:-once}" --run-dir "$(cat "$LIVE_ROOT/results/LATEST")" --mode docker "${@:2}"
    ;;
down)
    follow_stop
    # shellcheck disable=SC2046
    docker rm -f $(nodes) 2>/dev/null | sed 's/^/removed /' || true   # 한 번에. docker는 지운 이름만 출력한다
    if nodes | grep -qx jn-nos3; then "$LIVE_ROOT/nos3/nos3.sh" onboard-down; fi
    ;;
status)
    st="$(docker ps -a --format '{{.Names}}\t{{.Status}}')"
    for n in $(nodes); do
        printf '%-16s %s\n' "$n" "$(awk -F'\t' -v n="$n" '$1 == n {print $2}' <<<"$st")"
    done
    pgrep -af '[o]pp_run.*live_ot' | cut -c1-80 || echo "(시뮬레이션 실행 중 아님)"
    ;;
*) echo "알 수 없는 명령: $cmd" >&2; exit 2;;
esac

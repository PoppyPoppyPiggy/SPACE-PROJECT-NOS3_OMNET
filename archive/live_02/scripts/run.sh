#!/usr/bin/env bash
# 02 구조(24노드, 실제 컨테이너 10개) 실트래픽 실행 도우미. 권한이 필요한 단계(net-up/net-down)는 하지 않는다.
#   run.sh gen                              SoT(current_02) → OMNeT++ 입력·접속 스크립트 생성(G2·G8 미충족은 알고 수용)
#   run.sh up                               컨테이너 10개를 network none으로 시작(역할별 임시 서비스)
#   sudo simulations/generated/net-up.sh    (사용자가 직접 실행)
#   run.sh sim [Cmdenv|Qtenv]               시뮬레이션 실행(실시간)
#   run.sh flows [once|loop]                업무 흐름 F0–F7 판정 / Qtenv용 연속 트래픽
#   sudo simulations/generated/net-down.sh  (사용자가 직접 실행)
#   run.sh down                             컨테이너 정리
#   run.sh status                           컨테이너·tc 연결·시뮬레이션 상태
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
GEN="$LIVE_ROOT/simulations/generated"
cmd="${1:-status}"
shift || true

nodes() {
    python3 -c 'import json,sys; [print(e["node"]) for e in json.load(open(sys.argv[1]))["endpoints"]]' "$GEN/bindings.json"
}

# 임시 HTTP 서버: busybox nc가 연결마다 이 스크립트를 실행한다. TLS 없는 HTTP를 443에서 받는다.
# 첫 줄 #!/bin/sh가 없으면 musl(alpine)의 nc -e가 스크립트를 실행하지 못하고 연결을 끊는다(2026-11-10 실측).
# 요청 줄과 헤더를 빈 줄까지 읽고, 노드 이름과 시각을 담은 본문으로 답한다.
HTTP_SH='#!/bin/sh
read -r request_line
while read -r header; do
    header=$(printf %s "$header" | tr -d "\r")
    [ -z "$header" ] && break
done
body="placeholder $NODE $(date -u +%H:%M:%S)"
printf "HTTP/1.0 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" "${#body}" "$body"'

case "$cmd" in
gen)
    python3 "$LIVE_REPO/tools/gen/sot_to_omnet.py" "$LIVE_REPO/sot/current_02" --network Live02 --accept G2,G8 -o "$GEN"
    ;;
up)
    for n in $(nodes); do
        case "$n" in
        workload-driver)
            docker run -d --name "$n" --hostname "$n" --network none "$LIVE_IMAGE" sleep 2147483647 >/dev/null ;;
        *-db)
            docker run -d --name "$n" --hostname "$n" --network none -e POSTGRES_HOST_AUTH_METHOD=trust "$LIVE_IMAGE" >/dev/null ;;
        *)
            docker run -d --name "$n" --hostname "$n" --network none -e NODE="$n" -e HTTP_SH="$HTTP_SH" "$LIVE_IMAGE" \
                sh -c 'printf "%s\n" "$HTTP_SH" > /tmp/http.sh && chmod +x /tmp/http.sh && exec nc -lk -p 443 -e /tmp/http.sh' >/dev/null ;;
        esac
        echo "started $n"
    done
    echo "다음: sudo $GEN/net-up.sh"
    ;;
sim)
    ui="${1:-Cmdenv}"
    config="${2:-Run}"
    # opp_run에 cap_net_admin이 있어 없는 TAP을 새로 만들어 버리므로, net-up.sh가 이어 둔 TAP인지 먼저 본다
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
    ned_exclusions="$(paste -sd ';' "$LIVE_INET_EMU/.nedexclusions")"
    command=(opp_run -u "$ui" "${gui[@]}" -l "$LIVE_INET_EMU/src/INET" -l "$LIVE_REPO/model/src/dtwin"
             -n "$LIVE_REPO/model/ned:$GEN:$LIVE_INET_EMU/src" -x "$ned_exclusions"
             -f "$LIVE_ROOT/simulations/omnetpp.ini" -c "$config" -r 0 --result-dir="$run_dir")
    python3 "$LIVE_ROOT/tools/write_manifest.py" --run-dir "$run_dir" --config "$config" --ui "$ui" -- "${command[@]}"
    echo "결과: $run_dir"
    cd "$LIVE_ROOT/simulations"
    "${command[@]}" 2>&1 | tee "$run_dir/sim.log"
    ;;
flows)
    python3 "$LIVE_ROOT/tools/flows.py" "${1:-once}" --run-dir "$(cat "$LIVE_ROOT/results/LATEST")" --mode docker "${@:2}"
    ;;
down)
    for n in $(nodes); do
        docker rm -f "$n" >/dev/null 2>&1 && echo "removed $n" || true
    done
    ;;
status)
    for n in $(nodes); do
        printf '%-16s %s\n' "$n" "$(docker ps -a --filter "name=^${n}$" --format '{{.Status}}')"
    done
    # TAP(dtt*) 가운데 tc 리다이렉트가 걸린 것의 수
    linked_taps=0
    for tap in $(ip -br link | awk '/^dtt/{print $1}'); do
        if tc filter show dev "$tap" ingress | grep -qi redirect; then
            linked_taps=$((linked_taps + 1))
        fi
    done
    echo "tc 연결: ${linked_taps}개 TAP"
    pgrep -af '[o]pp_run.*live_02' | cut -c1-80 || echo "(시뮬레이션 실행 중 아님)"
    ;;
*)
    echo "알 수 없는 명령: $cmd" >&2
    exit 2
    ;;
esac

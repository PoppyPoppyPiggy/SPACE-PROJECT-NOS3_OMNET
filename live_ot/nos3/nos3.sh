#!/usr/bin/env bash
# NASA NOS3(위성 비행 소프트웨어 cFS·42·NOS Engine·장비 모의기)를 live_ot 망에 잇는다. NOS3 원본은 고치지 않는다.
#
#   nos3.sh onboard-up      NOS3 "위성 안"을 띄운다(NOS3 내부망 nos3-core·nos3-sc01). NOS3 시각을 벽시계에 맞추고(시각 구동기를
#                           정한 UTC 순간에 띄운다), 42 궤도를 live_ot 우주 구간 궤도와 같게 둔다(3단계, tools/space/nos3_sync.py)
#   nos3.sh pass            지금 runtime/scenario.json(epoch)에 맞춰 NOS3 위성 안을 통째로 다시 띄운다(약 40 s, radio 모의기 프로세스 포함)
#   nos3.sh follow          scenario.json의 epoch가 바뀌면(Qtenv ▶▶) pass를 부르고, 패스가 시작되면 무선 텔레메트리를 켠다
#   nos3.sh sync            42(GPS 모의기 기록)와 우리 궤도(INET·FDS)의 시각 차·위치 차를 잰다
#   nos3.sh container NODE  live_ot 망에 붙는 NOS3 경계 컨테이너 하나를 띄운다:
#                             jn-gsw    COSMOS 4.5 지상 소프트웨어(network none → INET, GUI는 WSLg 화면에)
#                             jn-crypto CryptoLib standalone(network none → INET). INET 주소가 생긴 뒤 시작한다
#                             jn-nos3   generic radio 모의기(nos3-sc01 + INET 추가 접속). 수신을 0.0.0.0으로 바꾼 설정 사본을 쓴다.
#                                       컨테이너는 그대로 두고 모의기 프로세스만 다시 띄울 수 있게 한다(INET 접속 lab0이 남는다)
#   nos3.sh onboard-down    NOS3 "위성 안" 컨테이너와 내부망을 지운다(경계 컨테이너는 run.sh down이 지운다)
#   nos3.sh cmd 'CFS_RADIO TO_NOOP'   COSMOS로 명령 한 개를 보낸다(대역 외 관리 경로: COSMOS 컨테이너 안에서 실행. COSMOS부터 무선 경로)
#   nos3.sh send 'CFS_RADIO TO_NOOP'  대역 내 명령 경로로 보낸다: 위성 임무관제(jn-mcs) → OMNeT++ 관제망 → COSMOS 명령 중계(7701)
#                                     → CryptoLib → 우주 링크 → radio-sim → cFS. 시뮬레이션이 돌고 있어야 닿는다
#   nos3.sh send-tm-on      대역 내 명령 경로로 cFS 무선 텔레메트리 내려보내기를 켠다(명령 2개)
#   nos3.sh relay           COSMOS 명령 중계(gsw_relay.rb, TCP 7701)를 (다시) 띄운다. container jn-gsw가 함께 띄운다.
#                           새 중계가 포트를 열지 못하면 실패(1)로 끝난다
#   nos3.sh enable-radio-tm  cFS의 무선 텔레메트리 출력을 켠다(NOS3 기본은 꺼져 있다)
#   nos3.sh status          COSMOS가 우주 링크로 받은 것: RADIO 인터페이스 집계와 텔레메트리 패킷별 수·마지막 수신 시각
#   nos3.sh gui             COSMOS Launcher(명령 보내기·패킷 보기 등 도구 모음)를 연다
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/../scripts/env.sh"
NOS3_DIR="${NOS3_DIR:-$HOME/nos3}"
FSW_DIR="$NOS3_DIR/fsw/build/exe/cpu1"
SIM_DIR="$NOS3_DIR/sims/build"
SIM_BIN="$SIM_DIR/bin"
GSW_DIR="$NOS3_DIR/gsw/cosmos"
USER_NOS3_DIR="$HOME/.nos3"
DBOX="$(sed -n 's/^ *DBOX="\(.*\)"/\1/p' "$NOS3_DIR/scripts/env.sh" | head -1)"
COSMOS_IMAGE="ballaerospace/cosmos:4.5.0"
SC=sc01; SC_NET=nos3-sc01; CORE_NET=nos3-core
LOGOPT=(--log-driver json-file --log-opt max-size=5m --log-opt max-file=3)
RUNTIME="$LIVE_RUNTIME"
SYNC="$LIVE_REPO/tools/space/nos3_sync.py"
SIMCFG="$RUNTIME/nos3/nos3-simulator.xml"     # 장비 모의기 설정 사본(시작 시각, 42 접속 재시도, radio UDP판). 컨테이너에서는 /dtwin
TIMEJSON="$RUNTIME/nos3/time.json"            # NOS3 시각 기준: {"start": 시각 구동기 시작 UTC, "offset": NOS3 − 벽시계}
CWN="$RUNTIME/nos3/cwn42"                     # 42와 같은 지구 고정 ↔ 관성 회전(tools/space/cwn42.c)
SCENARIO="$RUNTIME/scenario.json"
GRAPHICS="${NOS3_42_GRAPHICS:-1}"             # 42 3D 창(42 Cam·Map·Unit Sphere). 0이면 끈다(42가 CPU 한 코어의 약 80%를 더 쓴다)
NOS3_DEFAULT_START=1760982200                 # NOS3 기본 시작 시각(absolute-start-time J2000 + 814254200 s = 2025-10-20 17:43:20 UTC)
# 42에 소켓으로 붙는 장비 모의기. 42는 소켓을 순서대로 하나씩 받아들이므로 하나라도 안 붙으면 42가 멈춘다
CLIENTS42=(generic-reactionwheel-sim0 generic-reactionwheel-sim1 generic-reactionwheel-sim2 generic-torquer-sim gps
           generic-css-sim generic-mag-sim generic-fss-sim generic-imu-sim generic-star-tracker-sim generic-eps-sim)
OTHERSIMS=(camsim sample-sim generic-thruster-sim)
# NOS3 "위성 안" 컨테이너 전부(시각 구동기·42·cFS·NOS Engine + 장비 모의기)
ONBOARD=(nos-time-driver ${SC}-fortytwo ${SC}_nos_fsw ${SC}-nos-engine-server "${CLIENTS42[@]/#/${SC}_}" "${OTHERSIMS[@]/#/${SC}_}")
jget() {  # JSON 파일의 값 하나: jget 파일 키 [기본값]. 파일을 못 읽거나, 기본값 없이 키가 없으면 실패
    python3 -c '
import json, sys
path, key, *default = sys.argv[1:]
with open(path) as f:
    d = json.load(f)
if default:
    print(d.get(key, default[0]))
else:
    print(d[key])' "$@" 2>/dev/null
}
need() { [[ -e "$1" ]] || { echo "NOS3 빌드가 없다: $1 (cd $NOS3_DIR && make)" >&2; exit 1; }; }

need_cwn() {
    [[ -x "$CWN" && "$CWN" -nt "$LIVE_REPO/tools/space/cwn42.c" ]] && return
    local k="$USER_NOS3_DIR/42/Kit"
    need "$k/Source/envkit.c"
    mkdir -p "$RUNTIME/nos3"
    gcc -O2 -w -I"$k/Include" "$LIVE_REPO/tools/space/cwn42.c" "$k"/Source/{envkit,timekit,mathkit,dcmkit,iokit}.c -lm -o "$CWN"
}

start_sim() {  # 장비 모의기 하나. 설정은 사본(/dtwin/nos3-simulator.xml)
    docker run -d --name "${SC}_$1" --network $SC_NET "${LOGOPT[@]}" -v "$SIM_DIR:$SIM_DIR" -v "$RUNTIME/nos3:/dtwin:ro" \
        -w "$SIM_BIN" "$DBOX" ./nos3-single-simulator -f /dtwin/nos3-simulator.xml "$1" >/dev/null
}

tcp_ports_42() {  # 42 컨테이너의 TCP 포트: 듣는(LISTEN) 포트는 "L 4278", 붙은(ESTABLISHED) 포트는 "E 4245" 줄
    docker exec ${SC}-fortytwo cat /proc/net/tcp 2>/dev/null | python3 -c '
import sys
TAG = {"0A": "L", "01": "E"}   # /proc/net/tcp 상태 칸: 0A LISTEN, 01 ESTABLISHED
for line in sys.stdin.read().splitlines()[1:]:
    fields = line.split()
    local_port = int(fields[1].split(":")[1], 16)
    if fields[3] in TAG:
        print(TAG[fields[3]], local_port)' | sort -u
}

established_42() {  # 인자로 준 포트 가운데 접속이 붙은 수
    tcp_ports_42 | awk -v want=" $* " '$1=="E" && index(want, " " $2 " ") {n++} END {print n+0}'
}

wait_42_ipc() {  # 42가 IPC 소켓을 다 받아들일 때까지(최대 $1 s). 붙은 수를 출력
    local ports n=0; read -ra ports <<<"$(python3 "$SYNC" ipc-ports "$USER_NOS3_DIR/42/NOS3InOut/Inp_IPC.txt")"
    for _ in $(seq 1 "$1"); do
        n="$(established_42 "${ports[@]}")"; (( n >= ${#ports[@]} )) && break; sleep 1
    done
    echo "$n/${#ports[@]}"
}

onboard_start() {
    # NOS3 "위성 안"을 통째로 (다시) 띄운다. 일부(42와 장비 모의기)만 다시 띄우면 NOS Engine 시각 구동기가 사라진 시각 수신자를
    # 기다리며 멈췄다(2026-11-11).
    # 시각 기준: NOS3 시각 = 시작 시각 + 틱 × 0.01 s. 틱은 시각 구동기가 (시각 수신자가 하나라도 붙은 뒤) 처음 틱을 보낸 때부터
    # 센다. 시각 구동기 컨테이너를 미리 띄워 두고, 그 안에서 정한 UTC 순간(시작 − delta)까지 잔 뒤 구동기를 실행한다.
    # delta는 실행 → 첫 틱 지연으로, 지난번에 잰 시각 차로 고쳐 간다(docker start 지연은 들쭉날쭉해서 쓰지 않는다)
    exec 9>"$RUNTIME/nos3/replan.lock"; flock 9
    local margin="${NOS3_START_MARGIN:-25}" delta start
    docker rm -f "${ONBOARD[@]}" >/dev/null 2>&1 || true   # 한 번에(없는 이름은 건너뛴다)
    need_cwn
    # 고친 NOS3 사본(UDP판 CryptoLib·radio-sim, 밀림 없는 시각 구동기)이 없으면 먼저 만든다
    [[ -f "$RUNTIME/nos3/lib/libnos_time_driver.so" ]] || "$LIVE_ROOT/nos3/build_udp.sh"
    [[ -f "$SCENARIO" ]] || python3 "$LIVE_REPO/tools/space/space_scenario.py" runtime "$LIVE_ROOT/space.yaml" "$SCENARIO" >/dev/null
    delta="$(jget "$TIMEJSON" delta 0.1 || echo 0.1)"
    start=$(( $(date +%s) + margin ))
    printf '{"start": %s, "offset": 0.0, "delta": %s}\n' "$start" "$delta" > "$TIMEJSON"
    python3 "$SYNC" sims-xml "$SIM_BIN/nos3-simulator.xml" "$SIMCFG" --start "$start"
    # 42 설정 사본을 만들고, 42를 맞춘 epoch를 time.json에 적는다(follow가 이 값과 같으면 다시 띄우지 않는다)
    local graphics=()
    if [[ "$GRAPHICS" == 1 ]]; then graphics=(--graphics); fi
    python3 "$SYNC" inout "$NOS3_DIR/cfg/build/InOut" "$USER_NOS3_DIR/42/NOS3InOut" \
        --scenario "$SCENARIO" --time "$TIMEJSON" --cwn "$CWN" "${graphics[@]}" >/dev/null
    docker run -dit --name ${SC}-nos-engine-server -h nos-engine-server --network $SC_NET --network-alias nos-engine-server "${LOGOPT[@]}" \
        -v "$SIM_DIR:$SIM_DIR" -w "$SIM_BIN" "$DBOX" /usr/bin/nos_engine_server_standalone -f "$SIM_BIN/nos_engine_server_config.json" >/dev/null
    docker create -it --name nos-time-driver --network $SC_NET --network-alias nos-time-driver "${LOGOPT[@]}" \
        -v "$SIM_DIR:$SIM_DIR" -v "$RUNTIME/nos3:/dtwin:ro" -w "$SIM_BIN" "$DBOX" \
        sh -c "python3 -c 'import time; time.sleep(max(0.0, $start - $delta - time.time()))'; exec ./nos3-single-simulator -f /dtwin/nos3-simulator.xml time" >/dev/null
    docker network connect $CORE_NET nos-time-driver
    docker start nos-time-driver >/dev/null
    # cFS 비행 소프트웨어
    docker run -dit --name ${SC}_nos_fsw -h nos-fsw --network $SC_NET --network-alias nos-fsw \
        -v "$NOS3_DIR:$NOS3_DIR" -e USER="$(whoami)" -e LD_LIBRARY_PATH="$FSW_DIR:/usr/lib:/usr/local/lib" \
        -w "$FSW_DIR" --sysctl fs.mqueue.msg_max=10000 --ulimit rtprio=99 --cap-add=sys_nice \
        "$DBOX" bash -c "exec ./core-cpu1 -R PO" >/dev/null
    # 42(궤도·자세 동역학). 첫 소켓을 열 때까지 기다린 뒤 장비 모의기를 띄운다(먼저 띄우면 접속을 몇 번 해 보고 포기한다)
    docker run -d --name ${SC}-fortytwo -h fortytwo --network $SC_NET --network-alias fortytwo "${LOGOPT[@]}" \
        -e DISPLAY="${DISPLAY:-}" -v "$USER_NOS3_DIR:$USER_NOS3_DIR" -v /tmp/.X11-unix:/tmp/.X11-unix:ro \
        -w "$USER_NOS3_DIR/42" "$DBOX" "$USER_NOS3_DIR/42/42" NOS3InOut >/dev/null
    local first; first="$(python3 "$SYNC" ipc-ports "$USER_NOS3_DIR/42/NOS3InOut/Inp_IPC.txt" | cut -d' ' -f1)"
    for _ in $(seq 1 120); do tcp_ports_42 | grep -qx "L $first" && break; sleep 0.5; done
    for sim in "${CLIENTS42[@]}" "${OTHERSIMS[@]}"; do start_sim "$sim"; done
    local ipc; ipc="$(wait_42_ipc 60)"
    python3 -c "import time; time.sleep(max(0.0, $start + 2 - time.time()))"   # 시각 구동기가 틱을 시작할 때까지
    # 경계 컨테이너 jn-nos3가 있으면 radio 모의기도 새 설정 사본(시작 시각)으로 다시 띄운다
    if docker inspect jn-nos3 >/dev/null 2>&1; then radio_start; fi
    echo "$(date -u +%T) NOS3 위성 안 ${#ONBOARD[@]}개를 띄웠다: 시각 기준 $(date -u -d @"$start" +%T) UTC, 42 소켓 $ipc"
    # 시각 차를 잰다(GPS 모의기 기록 = 42 진실값). 42가 시작 전에 쌓인 틱을 따라잡는 동안은 들쭉날쭉하므로 고르게 될 때까지 기다린다
    local m=""
    for _ in $(seq 1 30); do
        m="$(measure_sync)" || m=""   # 기록을 못 읽어도 pass가 끝나지 않게(set -e)
        grep -q '"steady": true' <<<"$m" && break
        sleep 1
    done
    # offset을 적고, 고르게 잰 값이면 delta(실행 → 첫 틱 지연)를 다음 번을 위해 고친다
    python3 "$SYNC" learn "$TIMEJSON" "$m" || true
}

RELAY_SRC="$(dirname -- "${BASH_SOURCE[0]}")/gsw_relay.rb"
RELAY_PORT=7701
# 중계 프로세스의 명령줄. sh -c로 감싸 찾으면 그 셸의 명령줄에도 같은 글자가 있어 늘 걸린다: pgrep·pkill을 셸 없이 실행한다
RELAY_PROC='ruby .*gsw_relay\.rb'
RELAY_STARTED='relay COSMOS 명령 중계 시작'   # 중계가 포트를 연 뒤에 남기는 기록(gsw_relay.rb)

relay_running() { docker exec jn-gsw pgrep -f "$RELAY_PROC" >/dev/null 2>&1; }

relay_start() {  # COSMOS 컨테이너 안에 명령 중계를 (다시) 띄운다. 로그는 docker logs jn-gsw
    docker exec jn-gsw pkill -f "$RELAY_PROC" >/dev/null 2>&1 || true
    for _ in $(seq 1 30); do relay_running || break; sleep 0.1; done   # 옛 중계가 끝나 포트를 놓을 때까지(최대 3초)
    if relay_running; then docker exec jn-gsw pkill -9 -f "$RELAY_PROC" >/dev/null 2>&1 || true; sleep 0.2; fi
    docker cp "$RELAY_SRC" jn-gsw:/tmp/gsw_relay.rb >/dev/null
    docker exec -d -e LANG=C.UTF-8 -e DT_RELAY_PORT=$RELAY_PORT -u "$(id -u):$(id -g)" -w "$GSW_DIR" jn-gsw \
        sh -c 'exec ruby /tmp/gsw_relay.rb >> /proc/1/fd/1 2>&1'
}

relay_wait() {  # 중계가 포트를 열었다는 기록이 $1(unix 초) 뒤에 나올 때까지 기다린다. 중계가 끝났거나 15초 안에 기록이 없으면 실패
    for _ in $(seq 1 30); do
        # 기록을 변수에 받아서 찾는다: grep -q로 이으면 먼저 끝난 grep 때문에 pipefail이 실패로 본다
        [[ "$(docker logs --since "$1" jn-gsw 2>&1)" == *"$RELAY_STARTED"* ]] && return 0
        relay_running || return 1
        sleep 0.5
    done
    return 1
}

mcs_send() {  # 대역 내 명령 경로: 위성 임무관제 셸에서 COSMOS 명령 중계로(OMNeT++ 망을 지난다)
    docker exec jn-mcs python3 /sim/ot_sim.py nos3 "$(ipof jn-gsw)" $RELAY_PORT "$1"
}

radio_start() {  # jn-nos3 안의 radio 모의기 프로세스만 (다시) 띄운다. 컨테이너와 INET 접속(lab0)은 그대로
    docker exec jn-nos3 sh -c 'for p in $(pgrep -f "nos3-single-simulator .*generic-radio-sim"); do kill $p; done; sleep 0.5' 2>/dev/null || true
    docker exec -d jn-nos3 sh -c 'exec ./nos3-single-simulator -f /dtwin/nos3-simulator.xml generic-radio-sim > /proc/1/fd/1 2>&1'
}

measure_sync() {  # GPS 모의기 기록(42 진실값)으로 시각 차·위치 차를 잰다 → JSON(--text면 한 줄)
    docker logs -t --since 6s ${SC}_gps 2>&1 | python3 "$SYNC" measure --scenario "$SCENARIO" "$@"
}

until_pass() {  # 앙각이 차폐각 + 3°를 넘을 때까지 남은 초(지금 넘으면 0, 3시간 안에 없으면 600). 계산 실패면 60
    python3 - "$SCENARIO" "$LIVE_ROOT/services" <<'PY' 2>/dev/null || echo 60
import json, sys
sys.path.insert(0, sys.argv[2])
import ot_sim
sc = json.load(open(sys.argv[1]))
mask = sc["horizon_mask_deg"] + 3
tt = ot_sim.scenario_time(sc)
if ot_sim.orbit_azel(sc, tt)[1] > mask:
    print(0)
else:
    nxt = ot_sim.next_aos(sc, tt, mask)
    print(int(nxt[0] - tt) if nxt else 600)
PY
}

# cFS 무선 텔레메트리 출력 켜기(COSMOS 명령 2개, 루비). NOS3 기본은 꺼져 있다
TM_ENABLE="cmd(\"CFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011\"); cmd('CFS_RADIO TO_RESUME_OUTPUT')"
# 받은 바이트 확인과 켜기를 COSMOS 루비 한 번에: ARGV[0](지난번 받은 바이트)보다 늘었으면 "ok 바이트", 아니면 켜고 "sent 바이트"
TM_CHECK_OR_ENABLE="rx = get_interface_info('RADIO')[5]
if ARGV[0].to_i >= 0 && rx > ARGV[0].to_i then puts \"ok #{rx}\" else $TM_ENABLE; puts \"sent #{rx}\" end"

cosmos_ruby() {  # COSMOS 스크립트 API로 실행(CmdTlmServer가 떠 있어야 한다). 나머지 인자는 루비 ARGV로 넘긴다
    local code="$1"; shift
    # --: 인자가 -로 시작해도(예: 받은 바이트 -1) 루비 옵션으로 읽지 않는다
    docker exec -e LANG=C.UTF-8 -u "$(id -u):$(id -g)" -w "$GSW_DIR" jn-gsw ruby -e "require 'cosmos'; require 'cosmos/script'; $code" -- "$@"
}

cosmos_quiet() {  # cosmos_ruby에서 COSMOS 경고 줄(W, …·warning)을 걸러 낸다. 실패해도 멈추지 않는다
    cosmos_ruby "$@" 2>&1 | grep -v "^W, \|warning" || true
}

scenario_stamp() {  # scenario.json의 inode와 수정 시각. 파일이 없으면 실패
    stat -c '%i %Y' "$SCENARIO" 2>/dev/null
}

case "${1:-}" in
onboard-up)
    need "$FSW_DIR/core-cpu1"
    need "$SIM_BIN/nos3-single-simulator"
    need "$NOS3_DIR/gsw/build/support/standalone"
    mkdir -p "$FSW_DIR"/data/{cam,evs,hk,inst} /tmp/nos3/data/{cam,evs,hk,inst} /tmp/nos3/uplink "$RUNTIME/nos3"
    docker network inspect $CORE_NET >/dev/null 2>&1 || docker network create --driver=bridge --subnet=192.168.41.0/24 --gateway=192.168.41.1 $CORE_NET >/dev/null
    docker network inspect $SC_NET >/dev/null 2>&1 || docker network create $SC_NET >/dev/null
    onboard_start
    ;;
pass)
    # 지금 scenario.json(epoch)에 맞춰 NOS3 위성 안을 다시 띄운다(약 40 s). cFS도 다시 켜지므로 무선 텔레메트리는 패스 때 다시 켠다(follow)
    onboard_start
    ;;
sync)
    measure_sync --text
    ;;
follow)
    echo "$(date -u +%T) NOS3 궤도 따라가기: $SCENARIO의 epoch가 바뀌면 42를 다시 맞추고, 패스가 시작되면 무선 텔레메트리를 켠다"
    last="$(jget "$TIMEJSON" epoch || true)"   # 42를 맞춘 epoch(time.json). 이 값과 같으면 다시 띄우지 않는다
    e=""          # scenario.json의 지금 epoch
    seen=""       # e를 읽었을 때 scenario.json의 inode·수정 시각
    retry_at=0    # 42 다시 맞추기가 실패했을 때 다시 해 볼 시각
    tm_epoch=""   # 무선 텔레메트리 수신을 확인한 epoch
    tm_next=0     # 다음에 패스·텔레메트리를 볼 시각
    tm_rx=-1      # 켜기 명령을 보낸 때의 COSMOS RADIO 받은 바이트(-1: 비교할 값 없음)
    while sleep 1; do
        # scenario.json은 고쳐 쓴 뒤에만 읽는다. 쓰는 쪽(run.sh·INET)은 임시 파일 + 이름 바꾸기라 쓸 때마다 inode가 바뀐다
        stamp="$(scenario_stamp)" || continue
        if [[ "$stamp" != "$seen" ]]; then
            e="$(jget "$SCENARIO" epoch)" || continue
            seen="$stamp"
        fi
        now=$EPOCHSECONDS
        if [[ "$e" != "$last" ]] && (( now >= retry_at )); then
            sleep 1
            [[ "$(scenario_stamp)" == "$seen" ]] || continue   # 고쳐 쓰는 중이면 다음 바퀴에
            echo "$(date -u +%T) epoch 바뀜 → 42 다시 맞춤"
            if "$0" pass; then
                last="$e"
                tm_epoch=""
                tm_next=0
            else
                retry_at=$(( EPOCHSECONDS + 30 ))
                echo "$(date -u +%T) 42 다시 맞추기 실패 → 30 s 뒤 다시"
            fi
            continue
        fi
        # 패스 중(앙각 > 차폐각 + 3°)이면 cFS 무선 텔레메트리를 켠다(cFS는 켤 때마다 꺼진 채로 시작한다). 패스 밖이면 다음 패스까지 잔다.
        # 명령 프레임이 낮은 고도에서 비트 오류로 사라질 수 있으므로, COSMOS RADIO 받은 바이트가 늘 때까지 20 s마다 다시 보낸다
        if [[ "$tm_epoch" != "$e" ]] && (( now >= tm_next )); then
            wait_s="$(until_pass)"
            if (( wait_s > 0 )); then
                tm_next=$(( now + wait_s ))
                continue
            fi
            out="$(cosmos_ruby "$TM_CHECK_OR_ENABLE" "$tm_rx" 2>&1 | tail -1)" || true   # 실패해도 루프는 산다(set -e)
            case "$out" in
            ok\ *)
                tm_epoch="$e"
                tm_rx=-1
                echo "$(date -u +%T) 텔레메트리 수신 확인(COSMOS RADIO 받은 바이트 ${out#ok })" ;;
            sent\ *)
                tm_rx="${out#sent }"
                tm_next=$(( now + 20 ))
                echo "$(date -u +%T) 패스 중 → radio TM enabled(받은 바이트 $tm_rx)" ;;
            *)
                tm_rx=-1
                tm_next=$(( now + 20 ))
                echo "$(date -u +%T) 패스 중 → COSMOS 응답 없음: $out" ;;
            esac
        fi
    done
    ;;
container)
    node="${2:?노드}"
    case "$node" in
    jn-gsw)
        mkdir -p "$RUNTIME"/cosmos-outputs/{dart,handbooks,logs,saved_config,sequences,tables,tmp}
        # DEBUG(cFS 직결, 지상 시험 때의 시험 케이블에 해당)는 이 구성에서 쓰지 않는다: nos-fsw를 127.0.0.1로 둔다. 명령은 RADIO(무선) 경로로만 간다
        docker run -d --init --name jn-gsw --hostname jn-gsw --network none -u "$(id -u):$(id -g)" \
            -v /etc/passwd:/etc/passwd:ro -v /etc/group:/etc/group:ro -v "$NOS3_DIR:$NOS3_DIR" \
            -v "$RUNTIME/cosmos-outputs:$GSW_DIR/outputs" -v /tmp/nos3:/tmp/nos3 -v /tmp/.X11-unix:/tmp/.X11-unix:ro \
            -e DISPLAY="${DISPLAY:-:0}" -e QT_X11_NO_MITSHM=1 -e PROCESSOR_ENDIANNESS=LITTLE_ENDIAN \
            --add-host cryptolib:"$(ipof jn-crypto)" --add-host nos-fsw:127.0.0.1 \
            -w "$GSW_DIR" "$COSMOS_IMAGE" ruby tools/CmdTlmServer >/dev/null
        relay_start
        ;;
    jn-crypto)
        [[ -x "$RUNTIME/nos3/standalone" && -f "$RUNTIME/nos3/lib/libgeneric_radio_sim.so" ]] || "$LIVE_ROOT/nos3/build_udp.sh"
        ip="$(ipof jn-crypto)"
        # 수신 소켓을 'cryptolib' 주소(= INET 주소)에 연다. net-up으로 그 주소가 생길 때까지 기다린 뒤 시작한다
        # UDP판 standalone(build_udp.sh). NOS3 기본 빌드는 TCP라 패스 밖에서 시작하면 접속 실패로 끝난다
        # -it: standalone은 대화형 프롬프트를 띄운다. 입력이 닫혀 있으면 프롬프트를 끝없이 되풀이한다(CPU 100%, 로그 수 GB)
        docker run -dit --name jn-crypto --hostname jn-crypto --network none "${LOGOPT[@]}" -v "$NOS3_DIR:$NOS3_DIR" -v "$RUNTIME/nos3:/dtwin:ro" \
            -w "$NOS3_DIR/gsw/build" --add-host cryptolib:"$ip" --add-host cosmos:"$(ipof jn-gsw)" --add-host radio-sim:"$(ipof jn-nos3)" \
            "$DBOX" sh -c "until python3 -c 'import socket; socket.socket(socket.AF_INET, socket.SOCK_DGRAM).bind((\"$ip\", 0))' 2>/dev/null; do sleep 1; done; echo 'INET 주소 $ip 확인, CryptoLib(UDP) 시작'; exec /dtwin/standalone" >/dev/null
        ;;
    jn-nos3)
        [[ -f "$RUNTIME/nos3/lib/libgeneric_radio_sim.so" ]] || "$LIVE_ROOT/nos3/build_udp.sh"
        # 설정 사본이 없으면(onboard-up 전) NOS3 기본 시작 시각으로 만든다. onboard-up이 시각 기준을 정하며 다시 쓴다
        [[ -f "$SIMCFG" ]] || python3 "$SYNC" sims-xml "$SIM_BIN/nos3-simulator.xml" "$SIMCFG" \
            --start "$(jget "$TIMEJSON" start || echo "$NOS3_DEFAULT_START")"
        # 컨테이너 본체는 잠만 잔다(--init). radio 모의기는 docker exec로 띄워, 모의기만 다시 띄워도 INET 접속(lab0)이 남게 한다
        docker run -d --init --name jn-nos3 -h radio-sim --network $SC_NET --network-alias radio-sim "${LOGOPT[@]}" \
            --add-host cryptolib:"$(ipof jn-crypto)" -v "$SIM_DIR:$SIM_DIR" -v "$RUNTIME/nos3:/dtwin:ro" -w "$SIM_BIN" \
            "$DBOX" sleep infinity >/dev/null
        radio_start
        ;;
    *) echo "NOS3 경계 노드가 아니다: $node" >&2; exit 2;;
    esac
    ;;
onboard-down)
    docker rm -f "${ONBOARD[@]}" >/dev/null 2>&1 || true
    docker network rm $SC_NET >/dev/null 2>&1 || true
    docker network rm $CORE_NET >/dev/null 2>&1 || true
    echo "NOS3 위성 안 정리"
    ;;
cmd)
    c="${2:?COSMOS 명령, 예: 'CFS_RADIO TO_NOOP'}"
    cosmos_quiet "cmd(ARGV[0]); puts 'sent: ' + ARGV[0]" "$c"
    ;;
send)
    mcs_send "${2:?COSMOS 명령, 예: 'CFS_RADIO TO_NOOP'}"
    ;;
send-tm-on)
    mcs_send "CFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011" && mcs_send 'CFS_RADIO TO_RESUME_OUTPUT'
    ;;
relay)
    since="$(date +%s.%N)"
    relay_start
    if relay_wait "$since"; then
        echo "COSMOS 명령 중계를 띄웠다(TCP $RELAY_PORT, 로그: docker logs jn-gsw)"
    else
        echo "COSMOS 명령 중계가 뜨지 못했다. docker logs jn-gsw 에서 이유를 확인한다" >&2
        exit 1
    fi
    ;;
enable-radio-tm)
    cosmos_ruby "$TM_ENABLE; puts 'radio TM enabled'"
    ;;
status)
    cosmos_quiet "
i = get_interface_info('RADIO')
puts 'COSMOS RADIO 인터페이스: %s · 보낸 바이트 %d · 받은 바이트 %d · 명령 %d개 · 텔레메트리 %d개' % [i[0], i[4], i[5], i[6], i[7]]
rows = []
get_target_list.select { |t| t.end_with?('RADIO') }.each { |t|
  begin
    get_tlm_list(t).each { |p, _| c = (get_tlm_cnt(t, p) rescue 0); rows << [c, t, p] if c > 0 }
  rescue StandardError
  end
}
puts '우주 링크로 받은 텔레메트리(많은 순):'
rows.sort.reverse.first(12).each { |c, t, p| puts '  %6d  %-28s %-26s 마지막 %s' % [c, t, p, tlm(t + ' ' + p + ' RECEIVED_TIMEFORMATTED')] }
"
    ;;
gui)
    docker exec -d -u "$(id -u):$(id -g)" -w "$GSW_DIR" jn-gsw ruby Launcher
    echo "COSMOS Launcher를 열었다(WSLg 창)"
    ;;
*) sed -n '2,18p' "$0"; exit 2;;
esac

#!/usr/bin/env bash
# Connects NASA NOS3 (satellite flight software cFS, 42, NOS Engine, device simulators) to the live_ot network. The NOS3 original is not modified.
#
#   nos3.sh onboard-up      Starts the NOS3 "inside the satellite" (NOS3 internal networks nos3-core, nos3-sc01). Sets the NOS3 clock to the wall clock (starts the time driver
#                           at a set UTC instant) and sets the 42 orbit equal to the live_ot space link orbit (phase 3, tools/space/nos3_sync.py)
#   nos3.sh pass            Restarts the whole NOS3 inside the satellite to match the current runtime/scenario.json (epoch) (about 40 s, radio simulator process included)
#   nos3.sh follow          Calls pass when the epoch in scenario.json changes (Qtenv ▶▶) and enables radio telemetry when a pass starts
#   nos3.sh sync            Measures the clock and position difference between 42 (GPS simulator log) and our orbit (INET, FDS)
#   nos3.sh container NODE  Starts one NOS3 boundary container attached to the live_ot network:
#                             jn-gsw    COSMOS 4.5 ground software (network none → INET, GUI on the WSLg screen)
#                             jn-crypto CryptoLib standalone (network none → INET). Starts after the INET address exists
#                             jn-nos3   generic radio simulator (nos3-sc01 + extra INET attachment). Uses a settings copy that receives on 0.0.0.0.
#                                       Only the simulator process can be restarted while the container stays (the INET attachment lab0 remains)
#   nos3.sh onboard-down    Removes the NOS3 "inside the satellite" containers and internal networks (run.sh down removes the boundary containers)
#   nos3.sh cmd 'CFS_RADIO TO_NOOP'   Sends one command through COSMOS (out-of-band management path: runs inside the COSMOS container; radio path from COSMOS on)
#   nos3.sh send 'CFS_RADIO TO_NOOP'  Sends over the in-band command path: satellite mission control (jn-mcs) → OMNeT++ control network → COSMOS command relay (7701)
#                                     → CryptoLib → space link → radio-sim → cFS. Arrives only while the simulation runs
#   nos3.sh send-tm-on      Enables cFS radio telemetry downlink over the in-band command path (2 commands)
#   nos3.sh relay           (Re)starts the COSMOS command relay (gsw_relay.rb, TCP 7701). container jn-gsw starts it too.
#                           Ends with failure (1) if the new relay cannot open the port
#   nos3.sh enable-radio-tm  Enables the cFS radio telemetry output (off by default in NOS3)
#   nos3.sh status          What COSMOS received over the space link: RADIO interface counts and per telemetry packet count and last receive time
#   nos3.sh gui             Opens the COSMOS Launcher (tool set for sending commands, viewing packets, etc.)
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
SIMCFG="$RUNTIME/nos3/nos3-simulator.xml"     # copy of the device simulator settings (start time, 42 connection retries, radio UDP version). /dtwin in the container
TIMEJSON="$RUNTIME/nos3/time.json"            # NOS3 time base: {"start": time driver start UTC, "offset": NOS3 − wall clock}
CWN="$RUNTIME/nos3/cwn42"                     # Earth-fixed ↔ inertial rotation same as 42 (tools/space/cwn42.c)
SCENARIO="$RUNTIME/scenario.json"
GRAPHICS="${NOS3_42_GRAPHICS:-1}"             # 42 3D windows (42 Cam, Map, Unit Sphere). 0 turns them off (42 uses about 80% more of one CPU core)
NOS3_DEFAULT_START=1760982200                 # NOS3 default start time (absolute-start-time J2000 + 814254200 s = 2025-10-20 17:43:20 UTC)
# Device simulators that connect to 42 over sockets. 42 accepts the sockets one by one in order, so 42 stops if any one fails to connect
CLIENTS42=(generic-reactionwheel-sim0 generic-reactionwheel-sim1 generic-reactionwheel-sim2 generic-torquer-sim gps
           generic-css-sim generic-mag-sim generic-fss-sim generic-imu-sim generic-star-tracker-sim generic-eps-sim)
OTHERSIMS=(camsim sample-sim generic-thruster-sim)
# All NOS3 "inside the satellite" containers (time driver, 42, cFS, NOS Engine + device simulators)
ONBOARD=(nos-time-driver ${SC}-fortytwo ${SC}_nos_fsw ${SC}-nos-engine-server "${CLIENTS42[@]/#/${SC}_}" "${OTHERSIMS[@]/#/${SC}_}")
jget() {  # One value from a JSON file: jget file key [default]. Fails if the file cannot be read, or if the key is missing and no default is given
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
need() { [[ -e "$1" ]] || { echo "No NOS3 build: $1 (cd $NOS3_DIR && make)" >&2; exit 1; }; }

need_cwn() {
    [[ -x "$CWN" && "$CWN" -nt "$LIVE_REPO/tools/space/cwn42.c" ]] && return
    local k="$USER_NOS3_DIR/42/Kit"
    need "$k/Source/envkit.c"
    mkdir -p "$RUNTIME/nos3"
    gcc -O2 -w -I"$k/Include" "$LIVE_REPO/tools/space/cwn42.c" "$k"/Source/{envkit,timekit,mathkit,dcmkit,iokit}.c -lm -o "$CWN"
}

start_sim() {  # One device simulator. Settings from the copy (/dtwin/nos3-simulator.xml)
    docker run -d --name "${SC}_$1" --network $SC_NET "${LOGOPT[@]}" -v "$SIM_DIR:$SIM_DIR" -v "$RUNTIME/nos3:/dtwin:ro" \
        -w "$SIM_BIN" "$DBOX" ./nos3-single-simulator -f /dtwin/nos3-simulator.xml "$1" >/dev/null
}

tcp_ports_42() {  # TCP ports of the 42 container: lines "L 4278" for listening (LISTEN) ports and "E 4245" for connected (ESTABLISHED) ports
    docker exec ${SC}-fortytwo cat /proc/net/tcp 2>/dev/null | python3 -c '
import sys
TAG = {"0A": "L", "01": "E"}   # state column of /proc/net/tcp: 0A LISTEN, 01 ESTABLISHED
for line in sys.stdin.read().splitlines()[1:]:
    fields = line.split()
    local_port = int(fields[1].split(":")[1], 16)
    if fields[3] in TAG:
        print(TAG[fields[3]], local_port)' | sort -u
}

established_42() {  # Number of the given ports that are connected
    tcp_ports_42 | awk -v want=" $* " '$1=="E" && index(want, " " $2 " ") {n++} END {print n+0}'
}

wait_42_ipc() {  # Until 42 has accepted all IPC sockets (at most $1 s). Prints the number connected
    local ports n=0; read -ra ports <<<"$(python3 "$SYNC" ipc-ports "$USER_NOS3_DIR/42/NOS3InOut/Inp_IPC.txt")"
    for _ in $(seq 1 "$1"); do
        n="$(established_42 "${ports[@]}")"; (( n >= ${#ports[@]} )) && break; sleep 1
    done
    echo "$n/${#ports[@]}"
}

onboard_start() {
    # (Re)starts the whole NOS3 inside the satellite. Restarting only part of it (42 and device simulators) made the NOS Engine time driver stop
    # while waiting for time clients that were gone (2026-11-11).
    # Time base: NOS3 time = start time + ticks × 0.01 s. Ticks count from the first tick the time driver sends (after at least one time client connects).
    # The time driver container is started beforehand, and inside it the driver sleeps until a set UTC instant (start − delta) and then runs.
    # delta is the delay from run to first tick, corrected from the last measured clock difference (docker start delay varies too much to use)
    exec 9>"$RUNTIME/nos3/replan.lock"; flock 9
    local margin="${NOS3_START_MARGIN:-25}" delta start
    docker rm -f "${ONBOARD[@]}" >/dev/null 2>&1 || true   # all at once (missing names are skipped)
    need_cwn
    # If the modified NOS3 copies (UDP CryptoLib and radio-sim, time driver without drift) are missing, build them first
    [[ -f "$RUNTIME/nos3/lib/libnos_time_driver.so" ]] || "$LIVE_ROOT/nos3/build_udp.sh"
    [[ -f "$SCENARIO" ]] || python3 "$LIVE_REPO/tools/space/space_scenario.py" runtime "$LIVE_ROOT/space.yaml" "$SCENARIO" >/dev/null
    delta="$(jget "$TIMEJSON" delta 0.1 || echo 0.1)"
    start=$(( $(date +%s) + margin ))
    printf '{"start": %s, "offset": 0.0, "delta": %s}\n' "$start" "$delta" > "$TIMEJSON"
    python3 "$SYNC" sims-xml "$SIM_BIN/nos3-simulator.xml" "$SIMCFG" --start "$start"
    # Make the 42 settings copy and write the epoch 42 was set to into time.json (follow does not restart if it equals this value)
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
    # cFS flight software
    docker run -dit --name ${SC}_nos_fsw -h nos-fsw --network $SC_NET --network-alias nos-fsw \
        -v "$NOS3_DIR:$NOS3_DIR" -e USER="$(whoami)" -e LD_LIBRARY_PATH="$FSW_DIR:/usr/lib:/usr/local/lib" \
        -w "$FSW_DIR" --sysctl fs.mqueue.msg_max=10000 --ulimit rtprio=99 --cap-add=sys_nice \
        "$DBOX" bash -c "exec ./core-cpu1 -R PO" >/dev/null
    # 42 (orbit and attitude dynamics). Wait until it opens the first socket, then start the device simulators (started earlier, they try to connect a few times and give up)
    docker run -d --name ${SC}-fortytwo -h fortytwo --network $SC_NET --network-alias fortytwo "${LOGOPT[@]}" \
        -e DISPLAY="${DISPLAY:-}" -v "$USER_NOS3_DIR:$USER_NOS3_DIR" -v /tmp/.X11-unix:/tmp/.X11-unix:ro \
        -w "$USER_NOS3_DIR/42" "$DBOX" "$USER_NOS3_DIR/42/42" NOS3InOut >/dev/null
    local first; first="$(python3 "$SYNC" ipc-ports "$USER_NOS3_DIR/42/NOS3InOut/Inp_IPC.txt" | cut -d' ' -f1)"
    for _ in $(seq 1 120); do tcp_ports_42 | grep -qx "L $first" && break; sleep 0.5; done
    for sim in "${CLIENTS42[@]}" "${OTHERSIMS[@]}"; do start_sim "$sim"; done
    local ipc; ipc="$(wait_42_ipc 60)"
    python3 -c "import time; time.sleep(max(0.0, $start + 2 - time.time()))"   # until the time driver starts ticking
    # If the boundary container jn-nos3 exists, also restart the radio simulator with the new settings copy (start time)
    if docker inspect jn-nos3 >/dev/null 2>&1; then radio_start; fi
    echo "$(date -u +%T) Started ${#ONBOARD[@]} NOS3 onboard containers: time base $(date -u -d @"$start" +%T) UTC, 42 socket $ipc"
    # Measure the clock difference (GPS simulator log = 42 truth). It is uneven while 42 catches up with ticks queued before start, so wait until it is steady
    local m=""
    for _ in $(seq 1 30); do
        m="$(measure_sync)" || m=""   # so that pass does not end even if the log cannot be read (set -e)
        grep -q '"steady": true' <<<"$m" && break
        sleep 1
    done
    # Write offset, and if the value is steady, correct delta (delay from run to first tick) for next time
    python3 "$SYNC" learn "$TIMEJSON" "$m" || true
}

RELAY_SRC="$(dirname -- "${BASH_SOURCE[0]}")/gsw_relay.rb"
RELAY_PORT=7701
# Command line of the relay process. Searching through sh -c always matches, because the shell command line holds the same text: run pgrep and pkill without a shell
RELAY_PROC='ruby .*gsw_relay\.rb'
RELAY_STARTED='relay COSMOS command relay started'   # record the relay writes after opening the port (gsw_relay.rb)

relay_running() { docker exec jn-gsw pgrep -f "$RELAY_PROC" >/dev/null 2>&1; }

relay_start() {  # (Re)starts the command relay inside the COSMOS container. Log: docker logs jn-gsw
    docker exec jn-gsw pkill -f "$RELAY_PROC" >/dev/null 2>&1 || true
    for _ in $(seq 1 30); do relay_running || break; sleep 0.1; done   # until the old relay ends and frees the port (at most 3 s)
    if relay_running; then docker exec jn-gsw pkill -9 -f "$RELAY_PROC" >/dev/null 2>&1 || true; sleep 0.2; fi
    docker cp "$RELAY_SRC" jn-gsw:/tmp/gsw_relay.rb >/dev/null
    docker exec -d -e LANG=C.UTF-8 -e DT_RELAY_PORT=$RELAY_PORT -u "$(id -u):$(id -g)" -w "$GSW_DIR" jn-gsw \
        sh -c 'exec ruby /tmp/gsw_relay.rb >> /proc/1/fd/1 2>&1'
}

relay_wait() {  # Waits for the record that the relay opened the port after $1 (unix seconds). Fails if the relay ended or no record appears within 15 s
    for _ in $(seq 1 30); do
        # Search the log after reading it into a variable: piping into grep -q makes pipefail treat the early exit of grep as a failure
        [[ "$(docker logs --since "$1" jn-gsw 2>&1)" == *"$RELAY_STARTED"* ]] && return 0
        relay_running || return 1
        sleep 0.5
    done
    return 1
}

mcs_send() {  # In-band command path: from the satellite mission control shell to the COSMOS command relay (through the OMNeT++ network)
    docker exec jn-mcs python3 /sim/ot_sim.py nos3 "$(ipof jn-gsw)" $RELAY_PORT "$1"
}

radio_start() {  # (Re)starts only the radio simulator process inside jn-nos3. The container and the INET attachment (lab0) stay
    docker exec jn-nos3 sh -c 'for p in $(pgrep -f "nos3-single-simulator .*generic-radio-sim"); do kill $p; done; sleep 0.5' 2>/dev/null || true
    docker exec -d jn-nos3 sh -c 'exec ./nos3-single-simulator -f /dtwin/nos3-simulator.xml generic-radio-sim > /proc/1/fd/1 2>&1'
}

measure_sync() {  # Measures the clock and position difference from the GPS simulator log (42 truth) → JSON (one line with --text)
    docker logs -t --since 6s ${SC}_gps 2>&1 | python3 "$SYNC" measure --scenario "$SCENARIO" "$@"
}

until_pass() {  # Seconds until elevation exceeds the mask angle + 3° (0 if above now, 600 if none within 3 hours). 60 if the calculation fails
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

# Enable cFS radio telemetry output (2 COSMOS commands, Ruby). Off by default in NOS3
TM_ENABLE="cmd(\"CFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011\"); cmd('CFS_RADIO TO_RESUME_OUTPUT')"
# Check of received bytes and enabling in one COSMOS Ruby run: "ok bytes" if more than ARGV[0] (bytes received last time), otherwise enable and "sent bytes"
TM_CHECK_OR_ENABLE="rx = get_interface_info('RADIO')[5]
if ARGV[0].to_i >= 0 && rx > ARGV[0].to_i then puts \"ok #{rx}\" else $TM_ENABLE; puts \"sent #{rx}\" end"

cosmos_ruby() {  # Runs through the COSMOS script API (CmdTlmServer must be up). Remaining arguments go to Ruby ARGV
    local code="$1"; shift
    # --: arguments starting with - (e.g. received bytes -1) are not read as Ruby options
    docker exec -e LANG=C.UTF-8 -u "$(id -u):$(id -g)" -w "$GSW_DIR" jn-gsw ruby -e "require 'cosmos'; require 'cosmos/script'; $code" -- "$@"
}

cosmos_quiet() {  # Filters COSMOS warning lines (W, …, warning) out of cosmos_ruby. Does not stop on failure
    cosmos_ruby "$@" 2>&1 | grep -v "^W, \|warning" || true
}

scenario_stamp() {  # inode and modification time of scenario.json. Fails if the file is missing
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
    # Restarts the NOS3 inside the satellite to match the current scenario.json (epoch) (about 40 s). cFS restarts too, so radio telemetry is enabled again at the pass (follow)
    onboard_start
    ;;
sync)
    measure_sync --text
    ;;
follow)
    echo "$(date -u +%T) NOS3 orbit follow: when the epoch of $SCENARIO changes, resync 42; when a pass starts, enable radio telemetry"
    last="$(jget "$TIMEJSON" epoch || true)"   # epoch 42 was set to (time.json). No restart if equal to this value
    e=""          # current epoch in scenario.json
    seen=""       # inode and modification time of scenario.json when e was read
    retry_at=0    # time to retry when re-setting 42 failed
    tm_epoch=""   # epoch for which radio telemetry reception was confirmed
    tm_next=0     # next time to look at the pass and telemetry
    tm_rx=-1      # COSMOS RADIO received bytes when the enable command was sent (-1: nothing to compare)
    while sleep 1; do
        # scenario.json is read only after it was rewritten. The writers (run.sh, INET) use a temporary file + rename, so the inode changes on every write
        stamp="$(scenario_stamp)" || continue
        if [[ "$stamp" != "$seen" ]]; then
            e="$(jget "$SCENARIO" epoch)" || continue
            seen="$stamp"
        fi
        now=$EPOCHSECONDS
        if [[ "$e" != "$last" ]] && (( now >= retry_at )); then
            sleep 1
            [[ "$(scenario_stamp)" == "$seen" ]] || continue   # if it is being rewritten, try on the next round
            echo "$(date -u +%T) epoch changed → resync 42"
            if "$0" pass; then
                last="$e"
                tm_epoch=""
                tm_next=0
            else
                retry_at=$(( EPOCHSECONDS + 30 ))
                echo "$(date -u +%T) 42 resync failed → retry in 30 s"
            fi
            continue
        fi
        # During a pass (elevation > mask angle + 3°), enable cFS radio telemetry (cFS starts with it off every time). Outside a pass, sleep until the next pass.
        # Command frames can be lost to bit errors at low elevation, so resend every 20 s until the COSMOS RADIO received bytes grow
        if [[ "$tm_epoch" != "$e" ]] && (( now >= tm_next )); then
            wait_s="$(until_pass)"
            if (( wait_s > 0 )); then
                tm_next=$(( now + wait_s ))
                continue
            fi
            out="$(cosmos_ruby "$TM_CHECK_OR_ENABLE" "$tm_rx" 2>&1 | tail -1)" || true   # the loop survives even on failure (set -e)
            case "$out" in
            ok\ *)
                tm_epoch="$e"
                tm_rx=-1
                echo "$(date -u +%T) telemetry reception confirmed (COSMOS RADIO bytes received ${out#ok })" ;;
            sent\ *)
                tm_rx="${out#sent }"
                tm_next=$(( now + 20 ))
                echo "$(date -u +%T) in pass → radio TM enabled (bytes received $tm_rx)" ;;
            *)
                tm_rx=-1
                tm_next=$(( now + 20 ))
                echo "$(date -u +%T) in pass → no COSMOS response: $out" ;;
            esac
        fi
    done
    ;;
container)
    node="${2:?node}"
    case "$node" in
    jn-gsw)
        mkdir -p "$RUNTIME"/cosmos-outputs/{dart,handbooks,logs,saved_config,sequences,tables,tmp}
        # DEBUG (direct cFS connection, the test cable of ground testing) is not used in this configuration: nos-fsw is set to 127.0.0.1. Commands go only over the RADIO path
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
        # Open the receive socket on the cryptolib address (= INET address). Wait until net-up creates that address, then start
        # UDP standalone (build_udp.sh). The default NOS3 build is TCP and exits with a connection failure if started outside a pass
        # -it: standalone shows an interactive prompt. With input closed it repeats the prompt forever (CPU 100%, logs of several GB)
        docker run -dit --name jn-crypto --hostname jn-crypto --network none "${LOGOPT[@]}" -v "$NOS3_DIR:$NOS3_DIR" -v "$RUNTIME/nos3:/dtwin:ro" \
            -w "$NOS3_DIR/gsw/build" --add-host cryptolib:"$ip" --add-host cosmos:"$(ipof jn-gsw)" --add-host radio-sim:"$(ipof jn-nos3)" \
            "$DBOX" sh -c "until python3 -c 'import socket; socket.socket(socket.AF_INET, socket.SOCK_DGRAM).bind((\"$ip\", 0))' 2>/dev/null; do sleep 1; done; echo 'INET address $ip confirmed, starting CryptoLib (UDP)'; exec /dtwin/standalone" >/dev/null
        ;;
    jn-nos3)
        [[ -f "$RUNTIME/nos3/lib/libgeneric_radio_sim.so" ]] || "$LIVE_ROOT/nos3/build_udp.sh"
        # If the settings copy is missing (before onboard-up), make it with the NOS3 default start time. onboard-up rewrites it when it sets the time base
        [[ -f "$SIMCFG" ]] || python3 "$SYNC" sims-xml "$SIM_BIN/nos3-simulator.xml" "$SIMCFG" \
            --start "$(jget "$TIMEJSON" start || echo "$NOS3_DEFAULT_START")"
        # The container itself only sleeps (--init). The radio simulator is started with docker exec, so the INET attachment (lab0) stays when only the simulator restarts
        docker run -d --init --name jn-nos3 -h radio-sim --network $SC_NET --network-alias radio-sim "${LOGOPT[@]}" \
            --add-host cryptolib:"$(ipof jn-crypto)" -v "$SIM_DIR:$SIM_DIR" -v "$RUNTIME/nos3:/dtwin:ro" -w "$SIM_BIN" \
            "$DBOX" sleep infinity >/dev/null
        radio_start
        ;;
    *) echo "Not a NOS3 boundary node: $node" >&2; exit 2;;
    esac
    ;;
onboard-down)
    docker rm -f "${ONBOARD[@]}" >/dev/null 2>&1 || true
    docker network rm $SC_NET >/dev/null 2>&1 || true
    docker network rm $CORE_NET >/dev/null 2>&1 || true
    echo "NOS3 onboard containers removed"
    ;;
cmd)
    c="${2:?COSMOS command, e.g. 'CFS_RADIO TO_NOOP'}"
    cosmos_quiet "cmd(ARGV[0]); puts 'sent: ' + ARGV[0]" "$c"
    ;;
send)
    mcs_send "${2:?COSMOS command, e.g. 'CFS_RADIO TO_NOOP'}"
    ;;
send-tm-on)
    mcs_send "CFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011" && mcs_send 'CFS_RADIO TO_RESUME_OUTPUT'
    ;;
relay)
    since="$(date +%s.%N)"
    relay_start
    if relay_wait "$since"; then
        echo "COSMOS command relay started (TCP $RELAY_PORT, log: docker logs jn-gsw)"
    else
        echo "COSMOS command relay did not start. Check docker logs jn-gsw for the reason" >&2
        exit 1
    fi
    ;;
enable-radio-tm)
    cosmos_ruby "$TM_ENABLE; puts 'radio TM enabled'"
    ;;
status)
    cosmos_quiet "
i = get_interface_info('RADIO')
puts 'COSMOS RADIO interface: %s · bytes sent %d · bytes received %d · commands %d · telemetry %d' % [i[0], i[4], i[5], i[6], i[7]]
rows = []
get_target_list.select { |t| t.end_with?('RADIO') }.each { |t|
  begin
    get_tlm_list(t).each { |p, _| c = (get_tlm_cnt(t, p) rescue 0); rows << [c, t, p] if c > 0 }
  rescue StandardError
  end
}
puts 'Telemetry received over the space link (most first):'
rows.sort.reverse.first(12).each { |c, t, p| puts '  %6d  %-28s %-26s last %s' % [c, t, p, tlm(t + ' ' + p + ' RECEIVED_TIMEFORMATTED')] }
"
    ;;
gui)
    docker exec -d -u "$(id -u):$(id -g)" -w "$GSW_DIR" jn-gsw ruby Launcher
    echo "Opened the COSMOS Launcher (WSLg window)"
    ;;
*) sed -n '2,18p' "$0"; exit 2;;
esac

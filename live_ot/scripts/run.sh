#!/usr/bin/env bash
# Live traffic run helper for the OT&E structure (55 nodes, 24 real containers, 7 firewalls, ground station antenna and RF, space link, NOS3).
# Does not run net-up/net-down, which need privileges.
#   run.sh gen                 SoT (ot_target) → OMNeT++ input, firewall rules, attachment scripts
#   run.sh up                  Starts 24 containers (12 business + 8 OT&E and space devices + 1 satellite bus + 3 NOS3 boundary) and the NOS3 inside the satellite
#   sudo simulations/generated/net-up.sh      (run by the user)
#   run.sh sim [Qtenv|Cmdenv]  Runs the simulation (real time)
#   run.sh flows [once|loop]   Flow verdicts (F and O allowed, N blocked) / continuous traffic
#   run.sh follow              (Re)starts NOS3 orbit following (nos3.sh follow) in the background. up starts it by itself
#   sudo simulations/generated/net-down.sh    (run by the user)
#   run.sh down | status
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
GEN="$LIVE_GEN"
RUNTIME="$LIVE_RUNTIME"   # scenario file (written by run.sh sim). Mounted read-only as /run/dtwin in the OT&E containers
cmd="${1:-status}"; shift || true

nodes() {  # Real terminal (container) names, one per line
    endpoints | cut -d' ' -f1
}

# Business placeholder HTTP server (443, no TLS). Without the first line #!/bin/sh, the musl nc -e cannot run it
HTTP_SH='#!/bin/sh
read -r l; while read -r h; do h=$(printf %s "$h" | tr -d "\r"); [ -z "$h" ] && break; done
b="placeholder $NODE $(date -u +%H:%M:%S)"; printf "HTTP/1.0 200 OK\r\nContent-Type: text/plain\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" "${#b}" "$b"'

ot() {  # One OT&E or space device container: ot node role [name=value …] (environment variables)
    local n="$1" role="$2"; shift 2
    local envs=(-e NODE="$n" -e PYTHONUNBUFFERED=1) kv
    for kv in "$@"; do
        envs+=(-e "$kv")
    done
    docker run -d --name "$n" --hostname "$n" --network none "${envs[@]}" -v "$LIVE_ROOT/services:/sim:ro" -v "$RUNTIME:/run/dtwin:ro" \
        "$LIVE_OT_IMAGE" python3 /sim/ot_sim.py "$role" >/dev/null
}

FOLLOW_PID="$RUNTIME/nos3/follow.pid"
follow_stop() {  # Ends the recorded pid only if it is still nos3.sh follow (the pid may have been reused by another process)
    local pid
    pid="$(cat "$FOLLOW_PID" 2>/dev/null || true)"
    if [[ -n "$pid" ]] && { tr '\0' ' ' < "/proc/$pid/cmdline"; } 2>/dev/null | grep -q 'nos3.sh follow'; then
        kill "$pid" 2>/dev/null || true
    fi
    rm -f "$FOLLOW_PID"
}
follow_start() {  # Runs only one nos3.sh follow in the background (log: logs/nos3-follow.log)
    follow_stop
    mkdir -p "$(dirname "$FOLLOW_PID")" "$LIVE_ROOT/logs"
    nohup "$LIVE_ROOT/nos3/nos3.sh" follow >> "$LIVE_ROOT/logs/nos3-follow.log" 2>&1 &
    echo $! > "$FOLLOW_PID"
    echo "NOS3 orbit follow started (pid $!, log logs/nos3-follow.log)"
}

case "$cmd" in
gen)
    python3 "$LIVE_REPO/tools/check/check_topology.py" "$LIVE_REPO/sot/ot_target" --check-host | tail -1
    python3 "$LIVE_REPO/tools/gen/sot_to_omnet.py" "$LIVE_REPO/sot/ot_target" --network LiveOt -o "$GEN"
    python3 "$LIVE_REPO/tools/space/space_scenario.py" ini "$LIVE_ROOT/space.yaml" "$GEN/space.ini"
    ;;
up)
    mkdir -p "$RUNTIME"
    # NOS3 link: start the inside of the satellite (cFS, 42, NOS Engine, device simulators) first. The boundary nodes (jn-gsw, jn-crypto, jn-nos3) below
    if nodes | grep -qx jn-nos3; then "$LIVE_ROOT/nos3/nos3.sh" onboard-up; fi
    for n in $(nodes); do
        case "$n" in
        workload-driver|atk-it) docker run -d --name "$n" --hostname "$n" --network none "$LIVE_IMAGE" sleep 2147483647 >/dev/null ;;   # atk-it: attacker for security tests (idle; attacks through docker exec)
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
    # NOS3 link phase 3: when Qtenv ▶▶ sets the orbit epoch, set 42 to it and enable radio telemetry when a pass starts
    if nodes | grep -qx jn-nos3; then follow_start; fi
    echo "Next: sudo $GEN/net-up.sh"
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
            bad.append(f"{e['node']}: {a} → {b} has no tc redirect")
if bad:
    print("Run net-up.sh first:\n  " + "\n  ".join(bad), file=sys.stderr)
    sys.exit(1)
PY
    # Space link time base (epoch) = now − pass_offset. INET (command line) and the containers (runtime/scenario.json) use the same value.
    # The INET orbit clock stays stopped until the run starts (Qtenv ▶▶), then sets the epoch again and rewrites scenario.json.
    # So if the file already exists the epoch is kept (--keep). Changing it on every start would make follow re-set NOS3 42 for nothing
    epoch="$(python3 "$LIVE_REPO/tools/space/space_scenario.py" runtime "$LIVE_ROOT/space.yaml" "$RUNTIME/scenario.json" --keep \
             ${LIVE_PASS_OFFSET:+--offset "$LIVE_PASS_OFFSET"})"
    run_dir="$LIVE_ROOT/results/$(date +%Y%m%d-%H%M%S)-$config${LIVE_RUN_SUFFIX:-}"
    mkdir -p "$run_dir"
    printf '%s\n' "$run_dir" > "$LIVE_ROOT/results/LATEST"
    gui=()
    if [[ "$ui" == Qtenv ]]; then
        gui=(-l "$LIVE_OMNET_ROOT/lib/oppqtenv")
        # Start with Korean display names under the icons and with the inspector windows left open last time closed
        python3 "$LIVE_REPO/tools/qtenv/qtenv_prefs.py" "$(sed -n 's/^network = //p' "$GEN/generated.ini")" \
            --local "$LIVE_ROOT/simulations/.qtenvrc"
    fi
    excl="$(paste -sd ';' "$LIVE_INET_EMU/.nedexclusions")"
    command=(opp_run -u "$ui" "${gui[@]}" -l "$LIVE_INET_EMU/src/INET" -l "$LIVE_REPO/model/src/dtwin"
             -n "$LIVE_REPO/model/ned:$GEN:$LIVE_INET_EMU/src" -x "$excl"
             -f "$LIVE_ROOT/simulations/omnetpp.ini" -c "$config" -r 0 --result-dir="$run_dir"
             "--**.orbit.epoch=$epoch" "--**.orbit.scenarioFile=\"$RUNTIME/scenario.json\""
             ${LIVE_PASS_OFFSET:+"--**.orbit.runStartTime=${LIVE_PASS_OFFSET}s"})
    cp "$RUNTIME/scenario.json" "$run_dir/scenario.json"   # epoch at start (overwritten below when the run ends)
    python3 "$LIVE_ROOT/tools/write_manifest.py" --run-dir "$run_dir" --config "$config" --ui "$ui" -- "${command[@]}"
    echo "Result: $run_dir"
    cd "$LIVE_ROOT/simulations"
    "${command[@]}" 2>&1 | tee "$run_dir/sim.log"
    cp "$RUNTIME/scenario.json" "$run_dir/scenario.json"   # epoch rewritten at run start
    ;;
flows)
    python3 "$LIVE_ROOT/tools/flows.py" "${1:-once}" --run-dir "$(cat "$LIVE_ROOT/results/LATEST")" --mode docker "${@:2}"
    ;;
down)
    follow_stop
    # shellcheck disable=SC2046
    docker rm -f $(nodes) 2>/dev/null | sed 's/^/removed /' || true   # all at once. docker prints only the names it removed
    if nodes | grep -qx jn-nos3; then "$LIVE_ROOT/nos3/nos3.sh" onboard-down; fi
    ;;
status)
    st="$(docker ps -a --format '{{.Names}}\t{{.Status}}')"
    for n in $(nodes); do
        printf '%-16s %s\n' "$n" "$(awk -F'\t' -v n="$n" '$1 == n {print $2}' <<<"$st")"
    done
    pgrep -af '[o]pp_run.*live_ot' | cut -c1-80 || echo "(simulation not running)"
    ;;
*) echo "Unknown command: $cmd" >&2; exit 2;;
esac

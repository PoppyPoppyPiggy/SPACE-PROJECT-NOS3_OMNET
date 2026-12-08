#!/usr/bin/env bash
# Rehearsal body called by rehearse-userns.sh inside user and network namespaces. Do not call directly.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
GEN="$LIVE_GEN"
SIM="$LIVE_ROOT/services/ot_sim.py"
WORK="$(mktemp -d)"

kill_tree() {  # the process and all its children
    local p
    for p in $(ps -o pid= --ppid "$1" 2>/dev/null); do
        kill_tree "$p"
    done
    kill "$1" 2>/dev/null || true
}
cleanup() {
    local j
    for j in $(jobs -p); do
        kill_tree "$j"
    done
    wait 2>/dev/null
    rm -rf "$WORK"
}
trap cleanup EXIT
ip link set lo up

# One network namespace per real terminal (held by a sleeping process)
declare -A PID IP
while read -r n a; do
    unshare --net sleep 100000 &
    PID[$n]=$!
    IP[$n]=$a
done < <(endpoints)
sleep 0.5

# net-up.sh asks for the container PID with docker inspect … NAME. A fake docker answers with the namespace PID for the name
mkdir -p "$WORK/bin"
{
    echo '#!/usr/bin/env bash'
    echo 'case "${@: -1}" in'
    for n in "${!PID[@]}"; do
        echo "  $n) echo ${PID[$n]};;"
    done
    echo '  *) echo 0;; esac'
} > "$WORK/bin/docker"
chmod +x "$WORK/bin/docker"
SUDO_USER=root PATH="$WORK/bin:$PATH" "$GEN/net-up.sh" | tail -1

# HTTP placeholder server (443) in place of the business services
cat > "$WORK/placeholder_http.py" <<'PY'
import http.server, sys
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        b = f"placeholder {sys.argv[1]}".encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
http.server.ThreadingHTTPServer(("0.0.0.0", 443), H).serve_forever()
PY

# The scenario goes in a rehearsal-only folder (does not touch live_ot/runtime, which running containers read)
export LIVE_RUNTIME="$WORK/runtime"
in_ns() {  # Starts a command in the background in the node namespace. Log: $WORK/node.log
    local n="$1"; shift
    nsenter -t "${PID[$n]}" -n env NODE="$n" SCENARIO="$LIVE_RUNTIME/scenario.json" "$@" > "$WORK/$n.log" 2>&1 &
}
GS_IP="$(sotip jn-gs-rf.eth0)"
# The rehearsal starts already in a pass (scenario time 200 s = elevation about 18°, visible until 670 s)
export LIVE_PASS_OFFSET="${LIVE_PASS_OFFSET:-200}"
mkdir -p "$LIVE_RUNTIME"
python3 "$LIVE_REPO/tools/space/space_scenario.py" runtime "$LIVE_ROOT/space.yaml" "$LIVE_RUNTIME/scenario.json" --offset "$LIVE_PASS_OFFSET" >/dev/null

# Roles and environment variables are the same as run.sh up
for n in "${!PID[@]}"; do
    case "$n" in
    workload-driver) ;;
    *-db) in_ns "$n" python3 -c 'import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); s.bind(("0.0.0.0",5432)); s.listen(16)
while True: c,_=s.accept(); c.close()' ;;
    gn-egse) in_ns "$n" python3 "$SIM" egse ;;
    gn-tvac-plc) in_ns "$n" python3 "$SIM" plc ;;
    jn-fep) in_ns "$n" env SAT="${IP[jn-sat]}" python3 "$SIM" fep ;;
    jn-acu) in_ns "$n" env ANTENNA="$GS_IP:5201" python3 "$SIM" acu ;;
    jn-sat) in_ns "$n" env FEP="${IP[jn-fep]}" python3 "$SIM" sat ;;
    jn-gsw|jn-crypto|jn-nos3) ;;   # NOS3 boundary nodes: no process in the rehearsal (NOS3 flows are skipped)
    gn-ccs) in_ns "$n" env EGSE="${IP[gn-egse]}" TEST_API="${IP[test-api]}" PERIOD=3 python3 "$SIM" ccs ;;
    gn-scada) in_ns "$n" env PLC="${IP[gn-tvac-plc]}" PERIOD=2 python3 "$SIM" scada ;;
    jn-mcs) in_ns "$n" env FEP="${IP[jn-fep]}" OPS_API="${IP[ops-api]}" PERIOD=3 python3 "$SIM" mcs ;;
    jn-fds) in_ns "$n" env ACU="${IP[jn-acu]}" PERIOD=1 python3 "$SIM" fds ;;
    *) in_ns "$n" python3 "$WORK/placeholder_http.py" "$n" ;;
    esac
done

# Start the simulation (Cmdenv) in the background and wait until "Running simulation" is printed (at most 60 s)
rm -f "$LIVE_ROOT/results/LATEST"
LIVE_RUN_SUFFIX=-rehearsal "$LIVE_ROOT/scripts/run.sh" sim Cmdenv Run > "$WORK/sim-console.log" 2>&1 &
SIMP=$!
for i in $(seq 1 60); do
    RUN_DIR="$(cat "$LIVE_ROOT/results/LATEST" 2>/dev/null || true)"
    [[ "$RUN_DIR" == *-rehearsal && -f "$RUN_DIR/sim.log" ]] && grep -q "Running simulation" "$RUN_DIR/sim.log" && break
    if ! kill -0 $SIMP 2>/dev/null; then
        echo "The simulation did not start:"
        grep -v '^Warning' "$WORK/sim-console.log" | tail -15
        exit 1
    fi
    sleep 1
done
# L1 ring RSTP convergence: migrateTime 3s + forwardDelay 6s × 2 = 15s. Before that the ring ports drop frames
sleep 20
echo "Rehearsal run: $RUN_DIR"

pids=()
for n in "${!PID[@]}"; do
    pids+=(--pid "$n=${PID[$n]}")
done
rc=0
python3 "$LIVE_ROOT/tools/flows.py" once --run-dir "$RUN_DIR" --mode netns "${pids[@]}" || rc=1
echo "--- OT equipment logs (last lines) ---"
for n in gn-ccs gn-scada jn-mcs jn-fds jn-fep jn-sat; do
    echo "$n: $(tail -1 "$WORK/$n.log" | cut -c1-150)"
done
mkdir -p "$RUN_DIR/devices" && cp "$WORK"/*.log "$RUN_DIR/devices/" 2>/dev/null || true   # all device logs (AOS/LOS, etc.)
cp "$WORK/sim-console.log" "$RUN_DIR/console.log" 2>/dev/null || true
exit $rc

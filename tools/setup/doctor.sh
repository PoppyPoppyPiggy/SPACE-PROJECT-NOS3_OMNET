#!/usr/bin/env bash
# Installation check: shows at once what is missing to run the testbed on this computer. Changes nothing.
#
#     tools/setup/doctor.sh
#
# Each line is one of [ok] / [missing] (required, with the fix) / [optional]. 0 if all required items are ready, otherwise 1.
# Locations are changed with the same environment variables as live_ot/scripts/env.sh: LIVE_OMNET_ROOT, LIVE_INET_EMU, NOS3_DIR, NOS3_42_KIT.
# Checks to the end even if one is missing (no set -e).
set -u
REPO="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
OMNET="${LIVE_OMNET_ROOT:-$HOME/omnetpp-6.0.3}"
INET="${LIVE_INET_EMU:-$HOME/inet-4.5.4-emu}"
NOS3="${NOS3_DIR:-$HOME/nos3}"
KIT42="${NOS3_42_KIT:-$HOME/.nos3/42/Kit}"
ENV_SH="$REPO/live_ot/scripts/env.sh"

NEED=0
READY=0
req() {   # req name state (0=ready) detail fix
    NEED=$((NEED + 1))
    if [[ "$2" == 0 ]]; then READY=$((READY + 1)); echo "[ok] $1 — $3"; else echo "[missing] $1 — $4"; fi
}
opt() {   # opt name state (0=present) detail note-when-missing
    if [[ "$2" == 0 ]]; then echo "[ok] $1 — $3"; else echo "[optional] $1 — $4"; fi
}
st() { "$@" >/dev/null 2>&1; echo $?; }   # only whether the command succeeded (0/1…)

# Network: TAP and veth, tc, namespace tools
req "TAP" "$(st test -c /dev/net/tun)" "/dev/net/tun" "/dev/net/tun is missing. The TUN device of a Linux or WSL2 kernel is needed"
missing=""
for c in ip tc unshare nsenter; do command -v "$c" >/dev/null 2>&1 || missing="$missing $c"; done
req "Network tools" "$([[ -z "$missing" ]]; echo $?)" "ip · tc · unshare · nsenter" "missing:$missing → install iproute2, util-linux"

# Containers
docker_ok=$(st docker info)
req "Docker" "$docker_ok" "$(docker version --format 'server {{.Server.Version}}' 2>/dev/null)" \
    "docker info failed. Install and start Docker, and make docker commands work for the current user"

# Python
req "Python" "$(st python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))')" "$(python3 --version 2>&1)" \
    "Python 3.10 or later is needed"
pkgs=$(python3 - 2>/dev/null <<'EOF'
import importlib.util
print(" ".join(p for p in ("yaml", "jsonschema", "networkx", "aiohttp", "pytest") if importlib.util.find_spec(p) is None))
EOF
)
req "Python packages" "$([[ -z "$pkgs" ]]; echo $?)" "PyYAML · jsonschema · networkx · aiohttp · pytest" \
    "missing: $pkgs → pip install -r requirements.txt"

# Simulators
req "OMNeT++" "$(st test -f "$OMNET/setenv")" "$(cat "$OMNET/Version" 2>/dev/null || echo version unknown) ($OMNET)" \
    "Not found in $OMNET. Install OMNeT++ 6.0.3 or set LIVE_OMNET_ROOT"
req "INET emulation build" "$([[ -f "$INET/setenv" && -f "$INET/src/libINET.so" ]]; echo $?)" "$INET" \
    "No build in $INET → tools/setup/build-inet-emu.sh"
req "Project model" "$(st test -f "$REPO/model/src/libdtwin.so")" "model/src/libdtwin.so" \
    "Source the OMNeT++ and INET environments, then make -C model/src MODE=release"

# Container images: the defaults live only in env.sh
img_default() { grep -oP "^$1=\"\\\$\{$1:-\K[^}]+" "$ENV_SH"; }
images=("${LIVE_IMAGE:-$(img_default LIVE_IMAGE)}" "${LIVE_OT_IMAGE:-$(img_default LIVE_OT_IMAGE)}")
absent=""
for img in "${images[@]}"; do
    [[ "$docker_ok" == 0 ]] && docker image inspect "$img" >/dev/null 2>&1 || absent="$absent $img"
done
req "Container images" "$([[ -z "$absent" ]]; echo $?)" "postgres:16-alpine · python:3.11-slim (digest pinned)" \
    "missing:$absent → docker pull"

# Optional items
opt "NOS3" "$(st test -d "$NOS3")" "$NOS3" "missing ($NOS3). Only the NOS3 link is left out. Set NOS3_DIR to change the location"
opt "42 source" "$(st test -d "$KIT42")" "$KIT42" "missing ($KIT42). The NOS3 time and orbit sync tests are skipped"
opt "sudo" "$(st command -v sudo)" "used only by the TAP attach scripts (net-up · net-down)" "missing. A way to run net-up and net-down with administrator rights is needed"

echo "${READY} of ${NEED} required items ready"
[[ "$READY" == "$NEED" ]]

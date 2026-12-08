#!/usr/bin/env bash
# Source only. Live traffic environment for the OT&E structure: the same isolated INET (emulation enabled) as pilot A and DtFirewall (model/src/libdtwin.so).
# Exported variables: LIVE_ROOT LIVE_REPO LIVE_GEN LIVE_RUNTIME LIVE_OMNET_ROOT LIVE_INET_EMU LIVE_DTWIN_LIB LIVE_IMAGE LIVE_OT_IMAGE
# Functions: ipof NODE (real terminal address), sotip IF (INET node interface address)

# Folders
LIVE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
LIVE_REPO="$(cd -- "$LIVE_ROOT/.." && pwd)"
LIVE_OMNET_ROOT="${LIVE_OMNET_ROOT:-$HOME/omnetpp-6.0.3}"
LIVE_INET_EMU="${LIVE_INET_EMU:-$HOME/inet-4.5.4-emu}"
LIVE_DTWIN_LIB="$LIVE_REPO/model/src/libdtwin.so"
LIVE_GEN="$LIVE_ROOT/simulations/generated"          # generated files (run.sh gen)
LIVE_RUNTIME="${LIVE_RUNTIME:-$LIVE_ROOT/runtime}"   # scenario files etc. Written by run.sh sim, read by the containers and NOS3

# Container images (pinned digest)
LIVE_IMAGE="${LIVE_IMAGE:-postgres@sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139}"        # postgres:16-alpine (business)
LIVE_OT_IMAGE="${LIVE_OT_IMAGE:-python@sha256:233de06753d30d120b1a3ce359d8d3be8bda78524cd8f520c99883bfe33964cf}"   # python:3.11-slim (OT&E and space device simulators)

# Installation and build check
for d in "$LIVE_OMNET_ROOT" "$LIVE_INET_EMU"; do
    [[ -f "$d/setenv" ]] || { echo "Not installed: $d (tools/setup/doctor.sh shows what is missing)" >&2; return 1; }
done
[[ -f "$LIVE_INET_EMU/src/libINET.so" ]] || { echo "No INET emulation build: tools/setup/build-inet-emu.sh" >&2; return 1; }
[[ -f "$LIVE_DTWIN_LIB" ]] || { echo "No DtFirewall build: cd model/src && make MODE=release" >&2; return 1; }

# OMNeT++ and INET environment. setenv reads undefined variables, so set -u is off meanwhile
set +u
source "$LIVE_OMNET_ROOT/setenv" -q
source "$LIVE_INET_EMU/setenv" -q
set -u
export LD_LIBRARY_PATH="$LIVE_OMNET_ROOT/lib:$LIVE_INET_EMU/src:${LD_LIBRARY_PATH:-}"
export OMNETPP_IMAGE_PATH="$LIVE_INET_EMU/images:${OMNETPP_IMAGE_PATH:-}"
export LIVE_ROOT LIVE_REPO LIVE_GEN LIVE_RUNTIME LIVE_OMNET_ROOT LIVE_INET_EMU LIVE_DTWIN_LIB LIVE_IMAGE LIVE_OT_IMAGE

# Address of a real terminal (container). Read from the generated bindings.json. e.g. ipof jn-sat
ipof() {
    python3 -c '
import json, sys
bindings, node = sys.argv[1:]
with open(bindings) as f:
    endpoints = json.load(f)["endpoints"]
print(next(e["ip"] for e in endpoints if e["node"] == node))' "$LIVE_GEN/bindings.json" "$1"
}

endpoints() {  # Real terminals (containers) as "name address", one per line (bindings.json)
    python3 -c '
import json, sys
with open(sys.argv[1]) as f:
    for e in json.load(f)["endpoints"]:
        print(e["node"], e["ip"])' "$LIVE_GEN/bindings.json"
}

# Interface address of an INET node that is not a real terminal. Read from the source ipam. e.g. sotip jn-gs-rf.eth0
sotip() {
    python3 -c '
import sys, yaml
ipam, ifname = sys.argv[1:]
with open(ipam) as f:
    interfaces = yaml.safe_load(f)["interfaces"]
print(next(i["addr"].split("/")[0] for i in interfaces if i["if"] == ifname))' "$LIVE_REPO/sot/ot_target/ipam.yaml" "$1"
}

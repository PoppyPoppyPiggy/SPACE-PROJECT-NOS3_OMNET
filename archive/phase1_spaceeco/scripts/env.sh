#!/usr/bin/env bash
# Source only. Installation paths can be overridden without editing this file.
SPACE_ECO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SPACE_ECO_OMNET_ROOT="${SPACE_ECO_OMNET_ROOT:-$HOME/omnetpp-6.0.3}"
SPACE_ECO_INET_ROOT="${SPACE_ECO_INET_ROOT:-$HOME/inet-4.5.4}"
for spaceeco_install in "$SPACE_ECO_OMNET_ROOT" "$SPACE_ECO_INET_ROOT"; do
    if [[ ! -f "$spaceeco_install/setenv" ]]; then
        printf 'Missing installation: %s\n' "$spaceeco_install" >&2
        return 1
    fi
done
# Vendor setenv scripts reference optional unset variables.
set +u
source "$SPACE_ECO_OMNET_ROOT/setenv" -q
source "$SPACE_ECO_INET_ROOT/setenv" -q
export LD_LIBRARY_PATH="$SPACE_ECO_OMNET_ROOT/lib:$SPACE_ECO_INET_ROOT/src:${LD_LIBRARY_PATH:-}"
export OMNETPP_IMAGE_PATH="$SPACE_ECO_INET_ROOT/images:$OMNETPP_IMAGE_PATH"
set -u
export SPACE_ECO_ROOT SPACE_ECO_OMNET_ROOT SPACE_ECO_INET_ROOT

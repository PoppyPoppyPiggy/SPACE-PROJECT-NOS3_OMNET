#!/usr/bin/env bash
# Rehearsal without sudo: runs the OT&E structure paths (24 real terminals, 7 firewalls, space link) in user and network namespaces.
# Namespace processes instead of containers, Python HTTP/TCP receivers instead of business services; OT&E devices use the same ot_sim.py.
# NOS3 is not started (the 3 NOS3 boundary nodes only hold their place; NOS3 flows are skipped).
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
exec unshare --user --map-root-user --net bash "$LIVE_ROOT/scripts/rehearse-inner.sh"

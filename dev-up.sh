#!/usr/bin/env bash
# dev-up.sh — one step after starting WSL:
#   clean up the previous run → SoT generation and model build → containers and NOS3 up → network attach → web console (background) → Qtenv
# To stop: close the Qtenv window, then
#   sudo ./live_ot/simulations/generated/net-down.sh && ./live_ot/scripts/run.sh down
set -u
cd "$(dirname "$(readlink -f "$0")")" || exit 1   # repository root that holds this script

if ! docker info >/dev/null 2>&1; then
    echo "Docker is not running yet. Start Docker Desktop (or the daemon) and run this again."
    exit 1
fi

echo "== Clean up the previous simulation =="
pkill -f 'opp_run.*live_ot' 2>/dev/null || true
sleep 3
sudo ./live_ot/simulations/generated/net-down.sh 2>/dev/null || true
./live_ot/scripts/run.sh down 2>/dev/null || true

echo "== Generate from the SoT · build the model =="
./live_ot/scripts/run.sh gen || exit 1
( source live_ot/scripts/env.sh && make -C model/src MODE=release ) || exit 1

echo "== 25 containers · NOS3 up (about 1 min) =="
./live_ot/scripts/run.sh up || exit 1
sudo ./live_ot/simulations/generated/net-up.sh || exit 1

echo "== Web console (background · opens the browser · log /tmp/dt-console.log) =="
nohup ./console/run.sh > /tmp/dt-console.log 2>&1 &

echo "== Qtenv (press ▶▶ when it opens) =="
./live_ot/scripts/run.sh sim Qtenv

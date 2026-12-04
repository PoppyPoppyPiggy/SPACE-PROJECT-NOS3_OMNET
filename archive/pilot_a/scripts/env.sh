#!/usr/bin/env bash
# source 전용. 파일럿 A는 격리 빌드한 INET(에뮬레이션 기능 켬)을 쓴다.
PILOT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PILOT_REPO="$(cd -- "$PILOT_ROOT/.." && pwd)"
PILOT_OMNET_ROOT="${PILOT_OMNET_ROOT:-$HOME/omnetpp-6.0.3}"
PILOT_INET_EMU="${PILOT_INET_EMU:-$HOME/inet-4.5.4-emu}"
PILOT_IMAGE="${PILOT_IMAGE:-busybox@sha256:fd8d9aa63ba2f0982b5304e1ee8d3b90a210bc1ffb5314d980eb6962f1a9715d}"
for d in "$PILOT_OMNET_ROOT" "$PILOT_INET_EMU"; do
    [[ -f "$d/setenv" ]] || { echo "설치 없음: $d (scripts/build-inet-emu.sh 먼저)" >&2; return 1; }
done
[[ -f "$PILOT_INET_EMU/src/libINET.so" ]] || { echo "INET 에뮬레이션 빌드 없음: scripts/build-inet-emu.sh" >&2; return 1; }
set +u
source "$PILOT_OMNET_ROOT/setenv" -q
source "$PILOT_INET_EMU/setenv" -q
set -u
export LD_LIBRARY_PATH="$PILOT_OMNET_ROOT/lib:$PILOT_INET_EMU/src:${LD_LIBRARY_PATH:-}"
export OMNETPP_IMAGE_PATH="$PILOT_INET_EMU/images:${OMNETPP_IMAGE_PATH:-}"
export PILOT_ROOT PILOT_REPO PILOT_OMNET_ROOT PILOT_INET_EMU PILOT_IMAGE

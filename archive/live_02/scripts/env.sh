#!/usr/bin/env bash
# source 전용. 02 구조 실트래픽 실행. 파일럿 A와 같은 격리 INET(에뮬레이션 기능 켬)을 쓴다.
LIVE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
LIVE_REPO="$(cd -- "$LIVE_ROOT/.." && pwd)"
LIVE_OMNET_ROOT="${LIVE_OMNET_ROOT:-$HOME/omnetpp-6.0.3}"
LIVE_INET_EMU="${LIVE_INET_EMU:-$HOME/inet-4.5.4-emu}"
LIVE_IMAGE="${LIVE_IMAGE:-postgres@sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139}"  # postgres:16-alpine
for d in "$LIVE_OMNET_ROOT" "$LIVE_INET_EMU"; do
    [[ -f "$d/setenv" ]] || { echo "설치 없음: $d (pilot_a/scripts/build-inet-emu.sh 먼저)" >&2; return 1; }
done
[[ -f "$LIVE_INET_EMU/src/libINET.so" ]] || { echo "INET 에뮬레이션 빌드 없음: pilot_a/scripts/build-inet-emu.sh" >&2; return 1; }
set +u
source "$LIVE_OMNET_ROOT/setenv" -q
source "$LIVE_INET_EMU/setenv" -q
set -u
export LD_LIBRARY_PATH="$LIVE_OMNET_ROOT/lib:$LIVE_INET_EMU/src:${LD_LIBRARY_PATH:-}"
export OMNETPP_IMAGE_PATH="$LIVE_INET_EMU/images:${OMNETPP_IMAGE_PATH:-}"
export LIVE_ROOT LIVE_REPO LIVE_OMNET_ROOT LIVE_INET_EMU LIVE_IMAGE

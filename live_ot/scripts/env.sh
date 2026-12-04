#!/usr/bin/env bash
# source 전용. OT 구조 실트래픽 실행 환경: 파일럿 A와 같은 격리 INET(에뮬레이션 기능 켬)과 DtFirewall(model/src/libdtwin.so).
# 내보내는 변수: LIVE_ROOT LIVE_REPO LIVE_GEN LIVE_RUNTIME LIVE_OMNET_ROOT LIVE_INET_EMU LIVE_DTWIN_LIB LIVE_IMAGE LIVE_OT_IMAGE
# 함수: ipof NODE(실제 단말 주소), sotip IF(INET 노드 인터페이스 주소)

# 폴더
LIVE_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
LIVE_REPO="$(cd -- "$LIVE_ROOT/.." && pwd)"
LIVE_OMNET_ROOT="${LIVE_OMNET_ROOT:-$HOME/omnetpp-6.0.3}"
LIVE_INET_EMU="${LIVE_INET_EMU:-$HOME/inet-4.5.4-emu}"
LIVE_DTWIN_LIB="$LIVE_REPO/model/src/libdtwin.so"
LIVE_GEN="$LIVE_ROOT/simulations/generated"          # 생성물(run.sh gen)
LIVE_RUNTIME="${LIVE_RUNTIME:-$LIVE_ROOT/runtime}"   # 시나리오 파일 등. run.sh sim이 쓰고 컨테이너·NOS3가 읽는다

# 컨테이너 이미지(digest 고정)
LIVE_IMAGE="${LIVE_IMAGE:-postgres@sha256:aa6cb33cf4c19c765cefcf48d96176258800870a9a1e930ad126200f9d825139}"        # postgres:16-alpine (업무)
LIVE_OT_IMAGE="${LIVE_OT_IMAGE:-python@sha256:233de06753d30d120b1a3ce359d8d3be8bda78524cd8f520c99883bfe33964cf}"   # python:3.11-slim (OT·우주 장비 모의기)

# 설치·빌드 확인
for d in "$LIVE_OMNET_ROOT" "$LIVE_INET_EMU"; do
    [[ -f "$d/setenv" ]] || { echo "설치 없음: $d (빠진 것은 tools/setup/doctor.sh가 보인다)" >&2; return 1; }
done
[[ -f "$LIVE_INET_EMU/src/libINET.so" ]] || { echo "INET 에뮬레이션 빌드 없음: tools/setup/build-inet-emu.sh" >&2; return 1; }
[[ -f "$LIVE_DTWIN_LIB" ]] || { echo "DtFirewall 빌드 없음: cd model/src && make MODE=release" >&2; return 1; }

# OMNeT++·INET 환경. setenv는 정의되지 않은 변수를 읽으므로 그동안만 set -u를 끈다
set +u
source "$LIVE_OMNET_ROOT/setenv" -q
source "$LIVE_INET_EMU/setenv" -q
set -u
export LD_LIBRARY_PATH="$LIVE_OMNET_ROOT/lib:$LIVE_INET_EMU/src:${LD_LIBRARY_PATH:-}"
export OMNETPP_IMAGE_PATH="$LIVE_INET_EMU/images:${OMNETPP_IMAGE_PATH:-}"
export LIVE_ROOT LIVE_REPO LIVE_GEN LIVE_RUNTIME LIVE_OMNET_ROOT LIVE_INET_EMU LIVE_DTWIN_LIB LIVE_IMAGE LIVE_OT_IMAGE

# 실제 단말(컨테이너) 주소. 생성물 bindings.json에서 읽는다. 예: ipof jn-sat
ipof() {
    python3 -c '
import json, sys
bindings, node = sys.argv[1:]
with open(bindings) as f:
    endpoints = json.load(f)["endpoints"]
print(next(e["ip"] for e in endpoints if e["node"] == node))' "$LIVE_GEN/bindings.json" "$1"
}

endpoints() {  # 실제 단말(컨테이너) "이름 주소", 한 줄에 하나(bindings.json)
    python3 -c '
import json, sys
with open(sys.argv[1]) as f:
    for e in json.load(f)["endpoints"]:
        print(e["node"], e["ip"])' "$LIVE_GEN/bindings.json"
}

# 실제 단말이 아닌 INET 노드의 인터페이스 주소. 원본 ipam에서 읽는다. 예: sotip jn-gs-rf.eth0
sotip() {
    python3 -c '
import sys, yaml
ipam, ifname = sys.argv[1:]
with open(ipam) as f:
    interfaces = yaml.safe_load(f)["interfaces"]
print(next(i["addr"].split("/")[0] for i in interfaces if i["if"] == ifname))' "$LIVE_REPO/sot/ot_target/ipam.yaml" "$1"
}

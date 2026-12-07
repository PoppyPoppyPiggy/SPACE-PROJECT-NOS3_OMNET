#!/usr/bin/env bash
# Installation check: shows at once what is missing to run the testbed on this computer. Changes nothing.
#
#     tools/setup/doctor.sh
#
# Each line is one of [ok] / [없음] (required, with the fix) / [선택] (optional). 0 if all required items are ready, otherwise 1.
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
    if [[ "$2" == 0 ]]; then READY=$((READY + 1)); echo "[ok] $1 — $3"; else echo "[없음] $1 — $4"; fi
}
opt() {   # opt name state (0=present) detail note-when-missing
    if [[ "$2" == 0 ]]; then echo "[ok] $1 — $3"; else echo "[선택] $1 — $4"; fi
}
st() { "$@" >/dev/null 2>&1; echo $?; }   # only whether the command succeeded (0/1…)

# Network: TAP and veth, tc, namespace tools
req "TAP" "$(st test -c /dev/net/tun)" "/dev/net/tun" "/dev/net/tun이 없다. Linux 또는 WSL2 커널의 TUN 장치가 필요하다"
missing=""
for c in ip tc unshare nsenter; do command -v "$c" >/dev/null 2>&1 || missing="$missing $c"; done
req "망 도구" "$([[ -z "$missing" ]]; echo $?)" "ip · tc · unshare · nsenter" "없음:$missing → iproute2, util-linux 설치"

# Containers
docker_ok=$(st docker info)
req "Docker" "$docker_ok" "$(docker version --format 'server {{.Server.Version}}' 2>/dev/null)" \
    "docker info 실패. Docker를 설치·실행하고 지금 사용자로 docker 명령이 되게 한다"

# Python
req "Python" "$(st python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))')" "$(python3 --version 2>&1)" \
    "Python 3.10 이상이 필요하다"
pkgs=$(python3 - 2>/dev/null <<'EOF'
import importlib.util
print(" ".join(p for p in ("yaml", "jsonschema", "networkx", "aiohttp", "pytest") if importlib.util.find_spec(p) is None))
EOF
)
req "Python 패키지" "$([[ -z "$pkgs" ]]; echo $?)" "PyYAML · jsonschema · networkx · aiohttp · pytest" \
    "없음: $pkgs → pip install -r requirements.txt"

# Simulators
req "OMNeT++" "$(st test -f "$OMNET/setenv")" "$(cat "$OMNET/Version" 2>/dev/null || echo 판 모름) ($OMNET)" \
    "$OMNET 에 없다. OMNeT++ 6.0.3을 설치하거나 LIVE_OMNET_ROOT를 지정한다"
req "INET 에뮬레이션 빌드" "$([[ -f "$INET/setenv" && -f "$INET/src/libINET.so" ]]; echo $?)" "$INET" \
    "$INET 에 빌드가 없다 → tools/setup/build-inet-emu.sh"
req "프로젝트 모델" "$(st test -f "$REPO/model/src/libdtwin.so")" "model/src/libdtwin.so" \
    "OMNeT++·INET 환경을 source한 뒤 make -C model/src MODE=release"

# Container images: the defaults live only in env.sh
img_default() { grep -oP "^$1=\"\\\$\{$1:-\K[^}]+" "$ENV_SH"; }
images=("${LIVE_IMAGE:-$(img_default LIVE_IMAGE)}" "${LIVE_OT_IMAGE:-$(img_default LIVE_OT_IMAGE)}")
absent=""
for img in "${images[@]}"; do
    [[ "$docker_ok" == 0 ]] && docker image inspect "$img" >/dev/null 2>&1 || absent="$absent $img"
done
req "컨테이너 이미지" "$([[ -z "$absent" ]]; echo $?)" "postgres:16-alpine · python:3.11-slim(digest 고정)" \
    "없음:$absent → docker pull"

# Optional items
opt "NOS3" "$(st test -d "$NOS3")" "$NOS3" "없음($NOS3). NOS3 연계만 빠진다. NOS3_DIR로 위치를 바꾼다"
opt "42 소스" "$(st test -d "$KIT42")" "$KIT42" "없음($KIT42). NOS3 시각·궤도 맞춤 시험을 건너뛴다"
opt "sudo" "$(st command -v sudo)" "TAP 접속 스크립트(net-up·net-down)에만 쓴다" "없음. net-up·net-down을 관리자 권한으로 돌릴 방법이 필요하다"

echo "필수 ${NEED}개 중 ${READY}개 준비됨"
[[ "$READY" == "$NEED" ]]

#!/usr/bin/env bash
# 격리 INET 에뮬레이션 빌드(live_ot가 쓴다): 설치본(~/inet-4.5.4)은 건드리지 않고, 사본에서 NetworkEmulationSupport를 켜고
# INET 수정 패치(tools/inet-patches)를 적용한다. 루트 권한이 필요 없다.
#
#     tools/setup/build-inet-emu.sh             사본을 만들고(또는 있는 사본을 쓰고) 빌드
#     tools/setup/build-inet-emu.sh --dry-run   쓸 폴더와 패치만 보이고 아무것도 바꾸지 않는다
#
# 위치는 LIVE_OMNET_ROOT · LIVE_INET_SRC · LIVE_INET_EMU · LIVE_BUILD_JOBS로 바꾼다(예전 이름 PILOT_*도 받는다).
set -euo pipefail
OMNET_ROOT="${LIVE_OMNET_ROOT:-${PILOT_OMNET_ROOT:-$HOME/omnetpp-6.0.3}}"
SRC="${LIVE_INET_SRC:-${PILOT_INET_SRC:-$HOME/inet-4.5.4}}"
DST="${LIVE_INET_EMU:-${PILOT_INET_EMU:-$HOME/inet-4.5.4-emu}}"
JOBS="${LIVE_BUILD_JOBS:-${PILOT_BUILD_JOBS:-24}}"
# INET 4.5.4 수정 패치(tools/inet-patches/*.patch)
PATCH_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../inet-patches" && pwd)"

case "${1:-}" in
    "") ;;
    --dry-run)
        echo "OMNeT++:   $OMNET_ROOT"
        echo "INET 원본: $SRC"
        echo "INET 사본: $DST"
        echo "패치 폴더: $PATCH_DIR"
        for patch_file in "$PATCH_DIR"/*.patch; do echo "패치:      $(basename "$patch_file")"; done
        exit 0 ;;
    *) echo "쓰는 법: $0 [--dry-run]" >&2; exit 2 ;;
esac

# 표지 파일 이름(.pilot-a-*)은 이미 만든 사본과 맞아야 하므로 그대로 둔다
if [[ -e "$DST/.pilot-a-copy" ]]; then
    echo "기존 사본을 사용한다: $DST"
elif [[ -e "$DST" ]]; then
    echo "$DST 가 있지만 이 스크립트가 만든 사본이 아니다. 경로를 바꾸려면 LIVE_INET_EMU를 지정한다." >&2
    exit 1
else
    rsync -a --exclude out/ --exclude '*.so' --exclude '*.a' --exclude '*.pch' --exclude '*.gch' "$SRC/" "$DST/"
    printf 'copied from %s at %s\n' "$SRC" "$(date -Is)" > "$DST/.pilot-a-copy"
fi

# 원본에서 넘어온 미리 컴파일된 헤더는 시스템 헤더가 바뀌면 빌드를 깨뜨린다(2026-11-10 확인). 항상 새로 만든다.
find "$DST/src" \( -name '*.pch' -o -name '*.gch' \) -delete

# 이미 적용된 패치는 건너뛴다
for patch_file in "$PATCH_DIR"/*.patch; do
    # 역방향 적용이 되면 이미 적용된 패치다
    if patch -d "$DST" -p1 -R -s -f --dry-run < "$patch_file" >/dev/null 2>&1; then
        echo "패치 적용됨(건너뜀): $(basename "$patch_file")"
    else
        patch -d "$DST" -p1 -N < "$patch_file"
        echo "패치 적용: $(basename "$patch_file")"
    fi
done
printf '%s\n' "$PATCH_DIR"/*.patch | xargs -n1 basename > "$DST/.pilot-a-patches"

set +u
source "$OMNET_ROOT/setenv" -q
cd "$DST"
source ./setenv -q
set -u
opp_featuretool enable NetworkEmulationSupport
opp_featuretool list -e | tee "$DST/.pilot-a-features"
make makefiles
make -j"$JOBS" MODE=release
ls -la "$DST/src/libINET.so"

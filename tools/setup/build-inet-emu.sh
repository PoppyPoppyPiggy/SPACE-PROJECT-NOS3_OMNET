#!/usr/bin/env bash
# Isolated INET emulation build (used by live_ot): leaves the installed copy (~/inet-4.5.4) alone, enables NetworkEmulationSupport in a copy
# and applies the INET fix patches (tools/inet-patches). No root privileges needed.
#
#     tools/setup/build-inet-emu.sh             makes a copy (or uses an existing one) and builds
#     tools/setup/build-inet-emu.sh --dry-run   only shows the folders and patches to use, changes nothing
#
# Locations are changed with LIVE_OMNET_ROOT · LIVE_INET_SRC · LIVE_INET_EMU · LIVE_BUILD_JOBS (the old names PILOT_* are accepted too).
set -euo pipefail
OMNET_ROOT="${LIVE_OMNET_ROOT:-${PILOT_OMNET_ROOT:-$HOME/omnetpp-6.0.3}}"
SRC="${LIVE_INET_SRC:-${PILOT_INET_SRC:-$HOME/inet-4.5.4}}"
DST="${LIVE_INET_EMU:-${PILOT_INET_EMU:-$HOME/inet-4.5.4-emu}}"
JOBS="${LIVE_BUILD_JOBS:-${PILOT_BUILD_JOBS:-24}}"
# INET 4.5.4 fix patches (tools/inet-patches/*.patch)
PATCH_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../inet-patches" && pwd)"

case "${1:-}" in
    "") ;;
    --dry-run)
        echo "OMNeT++:   $OMNET_ROOT"
        echo "INET source: $SRC"
        echo "INET copy:   $DST"
        echo "Patch folder: $PATCH_DIR"
        for patch_file in "$PATCH_DIR"/*.patch; do echo "Patch:       $(basename "$patch_file")"; done
        exit 0 ;;
    *) echo "Usage: $0 [--dry-run]" >&2; exit 2 ;;
esac

# The marker file names (.pilot-a-*) must match copies already made, so they stay as they are
if [[ -e "$DST/.pilot-a-copy" ]]; then
    echo "Using the existing copy: $DST"
elif [[ -e "$DST" ]]; then
    echo "$DST exists but is not a copy made by this script. To use another path, set LIVE_INET_EMU." >&2
    exit 1
else
    rsync -a --exclude out/ --exclude '*.so' --exclude '*.a' --exclude '*.pch' --exclude '*.gch' "$SRC/" "$DST/"
    printf 'copied from %s at %s\n' "$SRC" "$(date -Is)" > "$DST/.pilot-a-copy"
fi

# Precompiled headers carried over from the original break the build when system headers change (seen 2026-11-10). Always rebuilt.
find "$DST/src" \( -name '*.pch' -o -name '*.gch' \) -delete

# Patches already applied are skipped
for patch_file in "$PATCH_DIR"/*.patch; do
    # If it applies in reverse, the patch is already applied
    if patch -d "$DST" -p1 -R -s -f --dry-run < "$patch_file" >/dev/null 2>&1; then
        echo "Patch already applied (skipped): $(basename "$patch_file")"
    else
        patch -d "$DST" -p1 -N < "$patch_file"
        echo "Applying patch: $(basename "$patch_file")"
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

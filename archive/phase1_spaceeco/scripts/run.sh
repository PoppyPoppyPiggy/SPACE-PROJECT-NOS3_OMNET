#!/usr/bin/env bash
# 사용법: run.sh [Baseline|Scaled|Demo] [Cmdenv|Qtenv] [opp_run 추가 인자...]
set -eo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"

config="${1:-Baseline}"
ui="${2:-Cmdenv}"
# 앞의 두 인자(설정, UI)를 빼고 나머지는 opp_run에 그대로 넘긴다
if (( $# > 0 )); then shift; fi
if (( $# > 0 )); then shift; fi

case "$config" in
Baseline|Scaled|Demo) ;;
*)
    echo 'Config must be Baseline, Scaled, or Demo.' >&2
    exit 2
    ;;
esac
case "$ui" in
Cmdenv|Qtenv) ;;
*)
    echo 'UI must be Cmdenv or Qtenv.' >&2
    exit 2
    ;;
esac

if [[ ! -f "$SPACE_ECO_ROOT/src/libSpaceEco.so" ]]; then
    "$SPACE_ECO_ROOT/scripts/build.sh"
fi

cd "$SPACE_ECO_ROOT/simulations"
result_dir="${SPACE_ECO_RESULTS_DIR:-$SPACE_ECO_ROOT/results/$(date +%Y%m%d-%H%M%S)-$config-$$}"
mkdir -p "$result_dir"
result_dir="$(realpath "$result_dir")"

ned_exclusions="$(paste -sd ';' "$SPACE_ECO_INET_ROOT/.nedexclusions")"
gui_args=()
if [[ "$ui" == Qtenv ]]; then
    gui_args=(-l "$SPACE_ECO_OMNET_ROOT/lib/oppqtenv")
fi
command=(opp_run -u "$ui" "${gui_args[@]}"
         -l "$SPACE_ECO_INET_ROOT/src/INET" -l "$SPACE_ECO_ROOT/src/SpaceEco"
         -n "$SPACE_ECO_ROOT/ned:$SPACE_ECO_INET_ROOT/src" -x "$ned_exclusions"
         -f omnetpp.ini -c "$config" -r 0
         --result-dir="$result_dir" "$@")

python3 "$SPACE_ECO_ROOT/tools/write_manifest.py" \
    --results "$result_dir" --config "$config" --ui "$ui" -- "${command[@]}"
printf 'Results: %s\n' "$result_dir"
"${command[@]}" 2>&1 | tee "$result_dir/run.log"
if [[ "$ui" == Cmdenv ]]; then
    python3 "$SPACE_ECO_ROOT/tools/verify_results.py" --config "$config" --results "$result_dir"
fi

#!/usr/bin/env bash
# Working preview console. Keep it open while editing the screens. It does not touch the operating console (8080).
#   - when a file in console/static/ changes, the open page reloads itself within 1 s and returns to the same tab and position (server.py --dev)
#   - after editing Python files (console/, ivv/), run this script again. It takes over the previous token, so the open page
#     carries on and no new browser window opens
#   - if the preview tab was closed, run with --open: it opens the browser again with the same token
#   - the default port is 18081. Other options are passed to run.sh
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."

port=18081
given=0
reopen=0
args=()
for a in "$@"; do
    if [[ "$a" == --open ]]; then reopen=1; else args+=("$a"); fi
done
for ((i = 0; i < ${#args[@]}; i++)); do
    case "${args[i]}" in
    --port) port="${args[i + 1]:-$port}"; given=1 ;;
    --port=*) port="${args[i]#--port=}"; given=1 ;;
    esac
done
if [[ "$port" == 8080 ]]; then
    echo "The work preview does not use the port of the running console (8080). Give another port (default 18081)" >&2
    exit 2
fi
[[ $given == 1 ]] || args+=(--port "$port")

# take over the token of the preview already running on this port. Read from that process's environment, not left in a file or command line
token=""
for pid in $(ss -Hltnp "sport = :$port" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u); do
    token=$(tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | sed -n 's/^CONSOLE_TOKEN=//p' | head -n 1) || true
    [[ -n "$token" ]] && break
done
if [[ -n "$token" ]]; then
    # the open page reconnects by itself: no new browser window (opens one with --open)
    [[ $reopen == 1 ]] || export CONSOLE_OPEN_CMD=true
else
    token=$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')
fi
export CONSOLE_TOKEN="$token"
exec console/run.sh --dev "${args[@]}"

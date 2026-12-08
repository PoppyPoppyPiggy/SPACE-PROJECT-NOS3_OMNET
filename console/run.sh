#!/usr/bin/env bash
# Starts the web control console. Does everything in one go:
#   1) if an old console (including one started from another window) is running on the same port, stop it. Consoles on other ports are left alone
#   2) start a new one. Other options are passed to server.py (--live, --sot, --port, --token …)
#   3) when the server starts accepting, open the printed address (with token) in the default browser. On WSL, the Windows-side browser
#      to not open a browser, set CONSOLE_OPEN_CMD=true (any other command receives the address)
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."

port=8080
for ((i = 1; i <= $#; i++)); do
    case "${!i}" in
    --port) j=$((i + 1)); port="${!j:-$port}" ;;
    --port=*) port="${!i#--port=}" ;;
    esac
done

# 1) stop only the console/server.py holding this port (wait 10 s for a clean exit, then force it if still running)
is_console() { tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null | grep -q 'console/server\.py'; }
for pid in $(ss -Hltnp "sport = :$port" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u); do
    if is_console "$pid"; then
        echo "Stopping the old console on port $port (pid $pid)"
        kill "$pid" 2>/dev/null || true
        for _ in $(seq 100); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
        if is_console "$pid"; then kill -9 "$pid" 2>/dev/null || true; fi
    fi
done

open_when_ready() {  # open the browser when the server starts accepting on the address's port (waits at most 60 s)
    local url="$1" hp
    hp="${url#http://}"; hp="${hp%%/*}"
    for _ in $(seq 300); do
        if (exec 3<>"/dev/tcp/127.0.0.1/${hp##*:}") 2>/dev/null; then
            if [[ -n "${CONSOLE_OPEN_CMD:-}" ]]; then "$CONSOLE_OPEN_CMD" "$url"
            elif command -v cmd.exe >/dev/null; then (cd /mnt/c 2>/dev/null; cmd.exe /c start "" "$url")
            elif command -v xdg-open >/dev/null; then xdg-open "$url"
            fi >/dev/null 2>&1 || true
            return
        fi
        sleep 0.2
    done
}

# 2)·3) the token is read from the address line the server creates and prints (the token is not put on the command line)
export PYTHONUNBUFFERED=1   # output goes through a pipe, so make the address line and logs appear immediately
python3 console/server.py "$@" | {
    trap '' INT   # Ctrl+C is caught by the server, which cleans up. This line reader stays until the server output ends
    opened=""
    while IFS= read -r line; do
        printf '%s\n' "$line"
        if [[ -z "$opened" && "$line" =~ (http://[^[:space:]]+\?token=[^[:space:]]+) ]]; then
            opened=1
            open_when_ready "${BASH_REMATCH[1]}" &
        fi
    done
}

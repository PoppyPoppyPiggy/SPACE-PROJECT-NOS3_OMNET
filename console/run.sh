#!/usr/bin/env bash
# 웹 통제 콘솔 실행. 한 번에 다 한다:
#   1) 같은 포트에 옛 콘솔(다른 창에서 띄운 것 포함)이 떠 있으면 내린다. 다른 포트의 콘솔은 그대로 둔다
#   2) 새로 띄운다. 그 밖의 옵션은 server.py로 넘긴다(--live, --sot, --port, --token …)
#   3) 서버가 받기 시작하면 출력된 주소(토큰 포함)를 기본 브라우저로 연다. WSL이면 Windows 쪽 브라우저
#      브라우저를 열지 않으려면 CONSOLE_OPEN_CMD=true (다른 명령을 주면 그 명령에 주소를 넘긴다)
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."

port=8080
for ((i = 1; i <= $#; i++)); do
    case "${!i}" in
    --port) j=$((i + 1)); port="${!j:-$port}" ;;
    --port=*) port="${!i#--port=}" ;;
    esac
done

# 1) 이 포트를 쥔 console/server.py만 내린다(정상 종료를 10초 기다리고, 그래도 남으면 강제로)
is_console() { tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null | grep -q 'console/server\.py'; }
for pid in $(ss -Hltnp "sport = :$port" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u); do
    if is_console "$pid"; then
        echo "포트 $port의 옛 콘솔(pid $pid)을 내린다"
        kill "$pid" 2>/dev/null || true
        for _ in $(seq 100); do kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
        if is_console "$pid"; then kill -9 "$pid" 2>/dev/null || true; fi
    fi
done

open_when_ready() {  # 주소의 포트에서 서버가 받기 시작하면 브라우저로 연다(최대 60초 기다린다)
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

# 2)·3) 토큰은 서버가 만들어 출력하는 주소 줄에서 읽는다(명령줄에 토큰을 싣지 않는다)
export PYTHONUNBUFFERED=1   # 출력이 파이프를 지나므로, 주소 줄과 기록이 바로 보이게 한다
python3 console/server.py "$@" | {
    trap '' INT   # Ctrl+C는 서버가 받아 정리한다. 이 줄 읽기는 서버 출력이 끝날 때까지 남는다
    opened=""
    while IFS= read -r line; do
        printf '%s\n' "$line"
        if [[ -z "$opened" && "$line" =~ (http://[^[:space:]]+\?token=[^[:space:]]+) ]]; then
            opened=1
            open_when_ready "${BASH_REMATCH[1]}" &
        fi
    done
}

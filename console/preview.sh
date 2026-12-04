#!/usr/bin/env bash
# 작업 미리보기 콘솔. 화면을 고치는 동안 열어 두고 본다. 운용 중인 콘솔(8080)은 건드리지 않는다.
#   - console/static/ 의 파일을 고치면 열린 화면이 1초 안에 스스로 다시 읽고, 보던 탭과 위치로 돌아온다(server.py --dev)
#   - 파이썬 파일(console/, ivv/)을 고쳤으면 이 스크립트를 다시 실행한다. 앞의 토큰을 이어받으므로 열려 있는 화면이
#     그대로 이어지고, 브라우저를 또 열지 않는다
#   - 미리보기 탭을 닫았으면 --open 을 붙여 실행한다: 같은 토큰으로 브라우저를 다시 연다
#   - 포트는 기본 18081이다. 그 밖의 옵션은 run.sh로 넘긴다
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
    echo "작업 미리보기는 운용 중인 콘솔의 포트(8080)를 쓰지 않는다. 다른 포트를 준다(기본 18081)" >&2
    exit 2
fi
[[ $given == 1 ]] || args+=(--port "$port")

# 이 포트에 먼저 떠 있던 미리보기의 토큰을 이어받는다. 파일이나 명령줄에 남기지 않고 그 프로세스의 환경에서 읽는다
token=""
for pid in $(ss -Hltnp "sport = :$port" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2 | sort -u); do
    token=$(tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | sed -n 's/^CONSOLE_TOKEN=//p' | head -n 1) || true
    [[ -n "$token" ]] && break
done
if [[ -n "$token" ]]; then
    # 열려 있는 화면이 스스로 다시 붙는다: 브라우저를 또 열지 않는다(--open이면 연다)
    [[ $reopen == 1 ]] || export CONSOLE_OPEN_CMD=true
else
    token=$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')
fi
export CONSOLE_TOKEN="$token"
exec console/run.sh --dev "${args[@]}"

#!/usr/bin/env bash
# 콘솔 창 띄우기(Windows Terminal). 창 하나("dtwin")에 탭으로 연다. --window를 주면 탭 대신 새 창.
#   console.sh packets wan|dj|gn|jn [packet_console 옵션...]   패킷·데이터 콘솔(INET pcap 실시간 해석)
#   console.sh shell <노드>                                   컨테이너 셸(안내문·예시 명령 포함)
#   console.sh all                                            WAN + 3개 사이트 패킷 콘솔
#   console.sh print packets dj --port 5432                   창 없이 이 터미널에서 바로 실행
# 예: console.sh packets dj --port 5432    (대전 사이트의 PostgreSQL만)
#     console.sh packets wan --node test-api
set -euo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
REPO="$(cd -- "$ROOT/.." && pwd)"
LAUNCH="$ROOT/logs/consoles"   # 창마다 실행할 스크립트를 여기에 쓴다
mkdir -p "$LAUNCH"
WT="${WT:-/mnt/c/Users/$(cmd.exe /c 'echo %USERNAME%' 2>/dev/null | tr -d '\r')/AppData/Local/Microsoft/WindowsApps/wt.exe}"
[[ -x "$WT" ]] || WT="$(ls /mnt/c/Users/*/AppData/Local/Microsoft/WindowsApps/wt.exe 2>/dev/null | head -1)"
DISTRO="${WSL_DISTRO_NAME:-Ubuntu}"

window_target="dtwin"   # wt.exe -w: 이름 있는 창에 탭을 붙인다. "new"는 매번 새 창
if [[ "${1:-}" == "--window" ]]; then
    window_target="new"
    shift
fi
inplace=0
if [[ "${1:-}" == "print" ]]; then
    inplace=1
    shift
fi

# console.yaml의 pcaps와 같은 관측점
declare -A PCAP=([wan]=wan_core.pcap [dj]=dj_edge.pcap [gn]=gn_edge.pcap [jn]=jn_edge.pcap)
declare -A TITLE=([wan]="패킷 · WAN" [dj]="패킷 · 대전" [gn]="패킷 · 경남" [jn]="패킷 · 전남")

open_window() {  # $1 제목, $2 실행할 스크립트
    if [[ $inplace == 1 ]]; then exec bash "$2"; fi
    if [[ ! -x "$WT" ]]; then
        echo "Windows Terminal(wt.exe)을 찾지 못했다. 'console.sh print ...'로 이 터미널에서 실행한다" >&2
        exit 1
    fi
    # wt.exe는 인자 안의 ';'를 명령 구분자로 보므로, 실행 내용은 스크립트 파일로 넘긴다
    "$WT" -w "$window_target" new-tab --title "$1" wsl.exe -d "$DISTRO" --exec bash "$2" >/dev/null 2>&1 &
    disown || true
    echo "열림: $1"
}

packets() {
    local site="$1"; shift
    if [[ -z "${PCAP[$site]:-}" ]]; then
        echo "사이트는 wan|dj|gn|jn 중 하나" >&2
        exit 2
    fi
    local script="$LAUNCH/packets-$site.sh"
    cat > "$script" <<EOF
#!/usr/bin/env bash
cd "$REPO"
python3 tools/pcap/packet_console.py --run-root live_02/results --file ${PCAP[$site]} \\
    --sot sot/current_02 --bindings live_02/simulations/generated/bindings.json $(printf '%q ' "$@")
echo; read -rp "끝났다. Enter를 누르면 닫는다." _
EOF
    open_window "${TITLE[$site]}${*:+ ($*)}" "$script"
}

shell() {
    local node="$1"
    if ! docker inspect "$node" >/dev/null 2>&1; then
        echo "컨테이너 $node 가 없다" >&2
        exit 1
    fi
    local ip
    ip=$(python3 -c 'import json,sys; print(next(e["ip"] for e in json.load(open(sys.argv[1]))["endpoints"] if e["node"]==sys.argv[2]))' \
        "$ROOT/simulations/generated/bindings.json" "$node")
    local script="$LAUNCH/shell-$node.sh"
    cat > "$script" <<EOF
#!/usr/bin/env bash
python3 "$ROOT/tools/node_banner.py" "$node"
exec docker exec -it -e PS1='[$node $ip] \\w # ' "$node" sh
EOF
    open_window "셸 · $node" "$script"
}

case "${1:-}" in
packets) shift; packets "$@" ;;
shell) shell "$2" ;;
all) for site in wan dj gn jn; do packets "$site"; sleep 0.8; done ;;
*) sed -n '2,8p' "$0"; exit 2 ;;   # 머리 주석(사용법)만
esac

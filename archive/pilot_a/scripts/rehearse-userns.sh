#!/usr/bin/env bash
# sudo 없는 리허설: 사용자·네트워크 네임스페이스 안에서 파일럿 A 경로 전체를 돌려 본다.
# Docker 컨테이너 대신 네트워크 네임스페이스 프로세스를 쓰고, 생성된 net-up.sh를 그대로 실행한다.
# 확인하는 것: TAP PI 형식, MAC 수신, ARP, FCS/체크섬, MTU·오프로드, 양방향 TCP, 정적 경로, 정지 시 차단.
# 확인하지 못하는 것: Docker 자체, 호스트 네임스페이스의 br_netfilter/iptables(새 네임스페이스는 규칙이 비어 있다).
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
exec unshare --user --map-root-user --net bash "$PILOT_ROOT/scripts/rehearse-inner.sh"

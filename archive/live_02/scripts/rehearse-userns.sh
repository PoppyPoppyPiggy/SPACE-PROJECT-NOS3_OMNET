#!/usr/bin/env bash
# sudo 없는 리허설: 사용자·네트워크 네임스페이스에서 02 구조 24노드·실제 단말 10개 경로를 돌려 본다.
# Docker 대신 네임스페이스 프로세스, PostgreSQL 대신 TCP 수신기를 쓴다. 생성된 net-up.sh는 그대로 실행한다.
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/env.sh"
exec unshare --user --map-root-user --net bash "$LIVE_ROOT/scripts/rehearse-inner.sh"

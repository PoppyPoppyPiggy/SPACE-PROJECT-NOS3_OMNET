#!/usr/bin/env bash
# dev-up.sh — WSL 켠 뒤 한 번에:
#   이전 실행 정리 → SoT 생성·모델 빌드 → 컨테이너·NOS3 up → 망 접속 → 웹 콘솔(백그라운드) → Qtenv
# 멈출 때: Qtenv 창을 닫고
#   sudo ./live_ot/simulations/generated/net-down.sh && ./live_ot/scripts/run.sh down
set -u
cd ~/Digital_tiwn_by_omnet || { echo "저장소를 못 찾음: ~/Digital_tiwn_by_omnet"; exit 1; }

if ! docker info >/dev/null 2>&1; then
    echo "Docker가 아직 안 떴어. Docker Desktop(또는 데몬)을 켜고 다시 실행해."
    exit 1
fi

echo "== 이전 시뮬레이션 정리 =="
pkill -f 'opp_run.*live_ot' 2>/dev/null || true
sleep 3
sudo ./live_ot/simulations/generated/net-down.sh 2>/dev/null || true
./live_ot/scripts/run.sh down 2>/dev/null || true

echo "== SoT 생성 · 모델 빌드 =="
./live_ot/scripts/run.sh gen || exit 1
( source live_ot/scripts/env.sh && make -C model/src MODE=release ) || exit 1

echo "== 컨테이너 25개 · NOS3 up (약 1분) =="
./live_ot/scripts/run.sh up || exit 1
sudo ./live_ot/simulations/generated/net-up.sh || exit 1

echo "== 웹 콘솔 (백그라운드 · 브라우저 자동 · 로그 /tmp/dt-console.log) =="
nohup ./console/run.sh > /tmp/dt-console.log 2>&1 &

echo "== Qtenv (뜨면 ▶▶ 눌러 시작) =="
./live_ot/scripts/run.sh sim Qtenv

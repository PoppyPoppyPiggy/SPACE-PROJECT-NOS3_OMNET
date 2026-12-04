# 보관: 이전 단계

주 실행은 [live_ot](../live_ot/README.md)다. 여기에는 거기까지 오며 거친 단계를 그대로 둔다.
보관본은 고치지 않는다. 스크립트가 옛 위치를 기준으로 경로를 계산하므로 이 폴더에서는 실행되지 않을 수 있다. 기록은 git에 그대로 있다.

| 단계 | 확인한 것 | 결과 | 시기 |
| --- | --- | --- | --- |
| [phase1_spaceeco](phase1_spaceeco/README.md) | 합성 UDP 초안: 세 사이트의 기업 LAN을 INET 패킷이 지나는지 | Baseline 700 · Scaled 800 · Demo 24개 송수신과 IPv4 경로 검증 통과 | 설계 재검토 전 |
| [pilot_a](pilot_a/README.md) | 첫 실제 컨테이너 파일럿: 실제 Docker 트래픽이 INET 망(스위치 2 · 라우터 1)만 지나는지 | 17/17 통과(tc 연결 방식) | 2026-11-10 |
| [live_02](live_02/README.md) | 02 구조 실행: 24노드 · 실제 컨테이너 10개, 업무 흐름 F0–F7 | 흐름 14/14 통과 | 2026-11-10 |
| [live_ot](../live_ot/README.md) | OT/ICS 목표 구조, 우주 구간, NOS3 연계(주 실행) | 계속 | 2026-11-10부터 |

## 남긴 것

- 현재 구조 SoT [sot/current_02](../sot/current_02/)와 최소 SoT [sot/pilot_a](../sot/pilot_a/)는 `sot/`에 남는다. 구조도(현재 구조와 목표 구조 비교)와 검사기·생성기 시험이 쓴다.
- 격리 INET 빌드 스크립트는 [tools/setup/build-inet-emu.sh](../tools/setup/build-inet-emu.sh)로 옮겼다.
- 각 폴더의 실행 결과(results · logs)는 git이 추적하지 않으며 폴더와 함께 옮겼다.

# Software bus analysis
*This page is available in Korean only.*

*소프트웨어 버스 메시지와 탑재 트리거의 조건을 소스에서 확인한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 정찰 > 데이터 버스 분석

## 설명

ATTACK 앱의 부하 명령과 TRIGGER 앱의 발동 조건을 소스에서 확인한다. 여기서 확인한 텔레메트리 메시지 식별자와 탑재 명령 경로가 [텔레메트리 플러딩](Telemetry-Flooding.md)의 대상이다.

제공된 로컬 소스의 분석이다. SPARTA 정찰 전술(ST0001)의 [REC-0001.04](https://sparta.aerospace.org/technique/REC-0001/04/)(Gather Spacecraft Design Information: Data Bus)에 해당한다.

## 자원

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경
- 분석 대상: ATTACK, TRIGGER, CF/TO
- 도구: Bash, ripgrep

---

## 풀이

### 1단계. 버스 메시지와 트리거 확인

```bash
rg -n 'ATTACK_SET_LOAD_CC|IntervalTicks|Burst' /home/nos3/nos3/components/attack/fsw/cfs/src
rg -n 'ground_elevation_deg|minimum|CFE_SB_TransmitMsg' live_ot/scenarios/onboard_activation/onboard_trigger_app.c
```

확인 항목은 `interval_ticks=10`, 버스트 조건, 앙각 8°, MID `0x09F0`, 실제 탑재 명령 경로다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#software-bus-analysis)에 있다.

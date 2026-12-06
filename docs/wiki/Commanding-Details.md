# Commanding details
*This page is available in Korean only.*

*부하 시작 명령의 형식과 그 명령을 전달하는 소프트웨어 버스 경로를 소스에서 확인한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 정찰 > 명령 정보 수집

## 설명

부하 시작 명령의 function code와 payload, 그 명령을 전달하는 SB 경로를 소스에서 확인한다. 연구 환경의 로컬 코드 분석이다.

SPARTA [REC-0003.02](https://sparta.aerospace.org/technique/REC-0003/02/)(Gather Spacecraft Communications Information: Commanding Details)에 대응한다.

## 자원

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경
- 분석 대상: `attack_msg.h`, `attack_msgids.h`, `onboard_trigger_app.c`
- 도구: ripgrep
- SPARTA 기법: [REC-0003.02](https://sparta.aerospace.org/technique/REC-0003/02/) Gather Spacecraft Communications Information: Commanding Details

---

## 풀이

### 1단계. 명령 정의 확인

```bash
rg -n 'ATTACK_SET_LOAD_CC|ATTACK_CMD_MID|IntervalTicks|Burst' /home/nos3/nos3/components/attack/fsw/cfs
```

시작 명령은 `ATTACK_SET_LOAD_CC=5`이며 interval과 burst 값을 전달한다. 이 명령과 반복 발생하는 HK MID `0x09F0`은 서로 다르다.

---

### 2단계. 송신자 추적

```bash
rg -n 'ATTACK_SET_LOAD_CC|CFE_SB_TransmitMsg' live_ot/scenarios/onboard_activation/onboard_trigger_app.c
```

송신자는 탑재 TRIGGER다. NAV 조건을 충족하면 시작 명령을 한 번 송신하고, 이후의 부하는 ATTACK이 생성한다. 실제 송신·부하 로그는 [텔레메트리 플러딩](Telemetry-Flooding.md)에 있다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#commanding-details)에 있다.

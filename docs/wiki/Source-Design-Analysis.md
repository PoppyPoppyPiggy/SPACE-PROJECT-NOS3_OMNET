# Source design analysis
*This page is available in Korean only.*

*비행 소프트웨어 소스에서 ADCS의 변경 후보 지점과 모드 전환 조건을 확인한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 정찰 > 소스 설계 분석

## 설명

제공된 로컬 소스와 시험 설정을 분석해 ADCS의 변경 후보 지점, 모드 전환 조건, 감시 인터페이스를 확인한다. 이 정보가 이후 시나리오의 변경 대상과 발동 조건을 결정한다.

외부 시스템 탐색이나 계정 수집은 수행하지 않았다. SPARTA 정찰 전술(ST0001)의 [REC-0001.01](https://sparta.aerospace.org/technique/REC-0001/01/)(Gather Spacecraft Design Information: Software Design)에 해당한다.

## 자원

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경. 테스트베드와 NOS3 소스를 읽을 수 있는 연구 환경이다
- 분석 대상: `generic_adcs`, MGR/SC, 감시 앱
- 도구: Bash, ripgrep, Git

---

## 풀이

### 1단계. ADCS 소스 확인

호스트의 프로젝트 루트에서 실행하는 읽기 전용 분석 명령이다.

```bash
rg -n 'GENERIC_ADCS_ST_Z_BIAS_DEG|QxQ|qBiased' /home/nos3/nos3/components/generic_adcs/fsw/shared/generic_adcs_adac.c
rg -n 'science_active|science_ingest|ResearchScienceBiasActive' live_ot/scenarios/onboard_activation
```

편향 쿼터니언과 곱 순서, 원시 센서값과 제어용 추정값의 분리, MGR 상태의 유효 기간을 확인한다.

---

### 2단계. 감시 인터페이스 확인

```bash
rg -n 'threshold_deg|hold_s|max_gap_s' live_ot/scenarios/defense/adcs_guard_app.c
rg -n 'tg_limit|required_windows|burst_capacity' live_ot/scenarios/defense/to_guard.h
```

자세 감시 앱(`adcs_guard_app.c`)과 TO 출력 제한(`to_guard.h`)의 설정 항목을 확인한다.

이 문서의 명령은 소스 대조용이다. 공격자가 남긴 셸 기록이 아니다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#source-design-analysis)에 있다.

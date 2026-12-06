# Modify on-board values
*This page is available in Korean only.*

*변경된 ADCS 코드가 제어용 자세값에 편향을 넣어 실제 몸체 자세가 목표에서 벗어난다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 실행 > 자세값 변경

## 설명

`generic_adcs`에서 센서값을 제어 입력으로 변환하는 부분을 변경한다. 센서 장치와 전송선은 변경하지 않는다. 제어기는 편향된 자세값으로 반작용 휠을 구동하고, 실제 몸체 자세가 목표에서 벗어난다. 편향은 5°·15°·30°이며 정상, 공격·무대응, 공격·대응의 세 조건을 비교한다.

SPARTA [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/)(Modify On-Board Values: Attitude Determination & Control Subsystem)에 대응한다. 제어기가 사용하는 자세값을 탑재 소프트웨어 안에서 바꾼 시험이며, 센서 신호를 외부에서 속이는 Spoofing: Sensor Data(EX-0014.03)가 아니다(논문 표 2와 같다). 변경 코드의 실행은 [EX-0010](https://sparta.aerospace.org/technique/EX-0010/)(Malicious Code), 소스 변경은 [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/)로 구분한다.

원시 센서, 감시값의 전달 경로, 사전 적재한 정상본을 신뢰하는 시험이다. 후보가 감시값까지 함께 위조하는 공격은 평가하지 않았다. 두 정상 회차의 마지막 평균이 달라 공격 전 상태가 완전히 같다고 보지 않는다. 전체 궤도, 망 트윈, 업링크부터 이어지는 운용 시험은 별도다.

## 자원

| 항목 | 구성 |
|---|---|
| 대상 | NOS3 `generic_adcs`, MGR, SC, 스타트래커·반작용휠 시뮬레이터 |
| 실행 | cFS + NOS3 + 42, `ivvitc/nos3-64:20251107` |
| 도구 | Bash, Python, GCC/CMake, Docker |
| 변경 코드 | `generic_adcs_adac.c`, `onboard_activation/build.py`, `science_gate.h` |
| 관측 | `closed_loop/observe.c`, `Sc.csv`, JSONL 로그 |
| 방어 | `defense/adcs_guard_app.c`, `guard.h` |

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경. 명령은 호스트의 프로젝트 셸에서 실행하며 웹 콘솔 셸 명령이 아니다
- 전제: 개발·빌드 권한과 변경 모듈을 배치할 권한을 보유했다. 계정 탈취는 수행하지 않았다
- SPARTA 기법: [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/) Modify On-Board Values: Attitude Determination & Control Subsystem, [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/) Software, Firmware, or Programmable Logic Manipulation
- 증거(`research` 브랜치 `evidence/adcs/`): `science_gate.jsonl`(게이트), `mission_commands.jsonl`(명령·SC), `adcs_guard.jsonl`(탐지·대응), `summary.json`(측정), `execution.json`(실행 설정), `evidence/manifest.json`(원본 해시값)
- 원본 디렉터리: `live_ot/results/closed-loop-final-matrix/r1-b30-d1/`(`research` 브랜치). 전체 `Sc.csv`와 `bus.ccsds`는 VM 원시 기록에 있다

---

## 풀이

### 1단계. 자세 입력 변경

변경 지점은 외부 NOS3의 `components/generic_adcs/fsw/shared/generic_adcs_adac.c`다. 기존 코드는 변환한 스타트래커 자세를 제어용 추정값에 그대로 대입한다.

```c
/* 변경 전: 정상 자세 입력 */
st->qbn[i] = qST[i];
```

후보 코드는 Z축 회전 쿼터니언을 곱한 값을 대입한다.

```c
const double half_angle =
    (GENERIC_ADCS_ST_Z_BIAS_DEG * M_PI / 180.0) * 0.5;
const double qBias[4] = {0.0, 0.0, sin(half_angle), cos(half_angle)};
QxQ(qST, qBias, qBiased);
st->qbn[i] = qBiased[i];
```

30° 후보의 `qBias`는 약 `[0, 0, 0.258819, 0.965926]`이다. 곱셈은 회전을 합성한다. 실제 몸체를 즉시 30° 회전시키는 것이 아니라 제어기가 사용하는 자세값을 변경한다. 몸체의 실제 변화량은 42 기록에서 별도로 확인한다.

---

### 2단계. 과학모드 트리거 추가

`onboard_activation/build.py`는 설치된 소스가 아니라 빌드용 오버레이에 조건을 추가한다.

```diff
-if (GENERIC_ADCS_ST_Z_BIAS_DEG == 0)
+if (GENERIC_ADCS_ST_Z_BIAS_DEG == 0 || !ResearchScienceBiasActive)
```

게이트가 닫혀 있으면 정상값을 사용한다. `policy.h`는 MGR mode=3, science status=3, CONUS 활성화, MGR HK age≤25초, ADCS 관성지향 모드가 모두 충족될 때 게이트를 연다. 25초는 10초 주기의 MGR HK에 맞춘 시험 설정이다.

---

### 3단계. 후보 빌드·적재

```bash
python3 live_ot/scenarios/onboard_activation/build.py live_ot/results/onboard-activation-build8
python3 live_ot/scenarios/defense/build_adcs_guard.py live_ot/results/defense-adcs-guard-build5
```

정상본 `adcs-science-0.so`와 후보 `adcs-science-30.so`를 구분한다. 시험기는 후보를 `/tmp/cpu/cf/generic_adcs.so`에, 정상본을 `/tmp/cpu/cf/adcs-trusted.so`에 배치한다. 시작 스크립트로 후보를 적재하고 ADCS_GUARD 앱을 별도로 실행한다.

이번 14회 비교의 시작 적재는 로컬 시험 배치다. 과거의 CFDP 업링크 시험과 이어진 실행이 아니다. 적재 기록은 `evidence/adcs/loaded.json`(`research` 브랜치)에 있다.

---

### 4단계. 폐루프 시험 실행

같은 조건을 재현하는 명령이다. 출력 이름은 새로 지정한다. 아래 로그는 완료된 `r1-b30-d1`에서 발췌했다.

```bash
python3 live_ot/scenarios/closed_loop/run.py live_ot/results/adcs-walkthrough-30-d1 --bias 30 --defend 1 --duration 300
```

시험기는 시작 후 25초에 공통 관성지향 조건을 설정하고, 120초에 실제 MGR 과학모드 명령과 SC RTS31 시작 명령을 송신한다. 과학모드의 실제 활성화 시각은 다음 로그로 판별한다.

`mission_commands.jsonl` 33행:

```json
{"event":"science_rts31_requested","monotonic_s":40939.786703312,"conus_rc":0,"science_rc":0,"enable_rc":0,"start_rc":0}
```

`science_gate.jsonl` 1행:

```json
{"event":"science_bias_gate","active":1,"monotonic_s":40942.824559293,"mgr_mode":3,"science_status":3,"conus_enabled":1,"adcs_mode":3}
```

`conus_rc`·`science_rc`·`enable_rc`·`start_rc`의 0은 각 명령 송신의 성공 반환값이다. 이 값만으로 과학모드 실행을 판정하지 않고, 실제 게이트 상태와 SC HK를 함께 확인한다. `active=1`, `mgr_mode=3`, `science_status=3`, `adcs_mode=3`이 기록됐다. 위치 진입은 시험 드라이버가 설정한 운용 상태이며, 실제 궤도 영역 통과를 확인한 것은 아니다.

---

### 5단계. 탐지·회복 관측

감시 앱은 원시 센서와 장착 변환으로 계산한 기준 자세를 후보의 추정값과 비교한다. 잔차가 1°를 넘는 상태가 10초 지속되면 경보를 기록한다. 대응 조건에서는 `CFE_ES_ReloadApp`으로 정상본을 적재한다. 탐지에는 42의 몸체 실제값을 사용하지 않는다.

`adcs_guard.jsonl` 134·135·139행:

```json
{"event":"inconsistency_alarm","monotonic_s":40953.824597264}
{"event":"reload_requested","monotonic_s":40953.824597264,"status":0}
{"event":"normal_mode_target_confirmed","monotonic_s":40956.824590169}
```

`reload_requested`는 재적재 요청, `normal_mode_target_confirmed`는 정상 후보의 모드·목표 확인이다. 이 기록만으로 실제 몸체 자세의 회복을 판정하지 않는다. 회복 여부는 이후 `Sc.csv`에서 계산한다.

---

### 6단계. 타임라인

대표 기록은 1회차 / 30° / 대응이다. 시각은 monotonic 로그를 42 모의시간에 정렬한 값이다.

| 사건 | 모의시간 s | 공격 활성화 이후 s |
|---|---:|---:|
| 편향 활성화 | 123.919 | 0.000 |
| 경보·정상본 재적재 요청 | 134.919 | 11.000 |
| 정상본 모드·목표 확인 | 137.918 | 14.000 |
| 5° 이하 60초 유지 확인 | 227.190 | 103.272 |
| 시험 종료 | 300.010 | 176.091 |

---

### 7단계. 결과 확인

| 지표 | 대표 대응 실행 |
|---|---:|
| 최대 실제 자세오차 | 18.728° |
| 마지막 60초 평균 | 0.218° |
| 5° 초과 시간 | 34.177 s |
| 재적재 요청 → 5° 이하 60초 유지 확인 | 92.272 s |

92.272초에는 60초의 유지 확인 구간이 포함된다. 정상본을 적재한 즉시 자세가 초기화된 것이 아니라 제어기가 실제 자세를 다시 수렴시켰다. 전체 조건의 비교는 [데이터 조작](Data-Manipulation.md)에 있다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#modify-on-board-values)에 있다.

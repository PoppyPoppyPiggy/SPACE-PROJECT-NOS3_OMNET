# PNT geofencing
*This page is available in Korean only.*

*탑재 트리거가 NAV 위치로 계산한 지상국 앙각을 조건으로 부하를 시작한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 실행 > PNT 지오펜싱

## 설명

NAV 위치로 계산한 지상국 앙각이 8° 이상이면 탑재 부하를 시작한다. 절대 시각이나 부팅 후 고정 지연으로 시작하는 방식이 아니다. SPARTA [EX-0002](https://sparta.aerospace.org/technique/EX-0002/)(Position, Navigation, and Timing (PNT) Geofencing)에 대응한다.

통제된 NAV 입력으로 탑재 판정 함수를 실행한 결과다. 실제 궤도에서 가시 범위 진입을 기다린 시험이 아니다. ADCS 반복 시험은 MGR/SC 과학모드 상태로 발동했으므로 PNT 트리거 검증에 포함하지 않는다.

## 자원

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경
- 대상 파일: `onboard_trigger_app.c`, `policy.h`, `onboard_trigger.cfg`
- 입력: NOVATEL NAV 패킷
- 증거: `evidence/telemetry/onboard_trigger.jsonl`(`research` 브랜치)
- SPARTA 기법: [EX-0002](https://sparta.aerospace.org/technique/EX-0002/) Position, Navigation, and Timing (PNT) Geofencing

---

## 풀이

### 1단계. 지리 조건 설정

```text
Ground station latitude:   34.43 deg
Ground station longitude: 127.53 deg
Minimum elevation:         8.0 deg
Interval ticks:           10
Burst:                   100
```

`ground_elevation_deg()`는 NAV의 ECEF 위치와 구면 지구 기준의 지상국 위치로 앙각을 계산한다. 위치·반경·설정 범위는 검사하지만 정밀 지구 형상이나 RF 링크 예산은 계산하지 않는다.

---

### 2단계. 탑재 트리거 판정

```c
bool send = !fired && elevation >= minimum;
```

조건을 충족하면 TRIGGER가 `ATTACK_SET_LOAD_CC`를 SB로 송신한다. 송신에 성공하면 `fired=true`로 설정해 같은 실행에서 시작 명령을 반복하지 않는다.

---

### 3단계. NAV·트리거 기록 확인

대표 실행 `r1-b100-d1`의 NAV 관측은 앙각 −90°에서 시작했다. 시험 입력이 90°로 변경된 뒤 `onboard_load_command`와 `fired=1`이 기록됐다.

```text
NAV 입력 → 앙각 계산 → 앙각 >= 8°
→ 탑재 부하 명령 1회 → HK 버스트
```

부하가 시작된 뒤의 절차는 [텔레메트리 플러딩](Telemetry-Flooding.md)에 있다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#pnt-geofencing)에 있다.

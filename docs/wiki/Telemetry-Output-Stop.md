# Telemetry output stop
*This page is available in Korean only.*

*정상 명령 경로로 텔레메트리 송신을 일시 중지시켜, 운용자가 교신 중에 위성 상태와 명령의 처리 여부를 확인하지 못하게 한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 방어 회피 > 텔레메트리 송신 중단

## 설명

cFS의 텔레메트리 출력 앱(TO)은 송신 일시 중지 명령을 수신하면 출력을 비활성 상태로 전환한다. 이 상태에서 TO는 수신한 텔레메트리 메시지를 폐기하고 TM 전송 프레임을 생성하지 않는다. 유휴 프레임도 송신하지 않는다. 위성은 계속 동작하고 명령도 처리하지만, 지상에는 위성 보고가 도달하지 않는다.

- 전제: 행위자가 위성 임무관제(MCS) 단말의 셸 권한을 확보했다. 권한을 확보하는 과정은 다루지 않는다.
- 일시 중지 명령은 COSMOS 명령 중계가 수락하는 명령이다. 경로는 [계획에 없는 명령 송신](Unplanned-Commanding.md)과 같다.
- 따라가기(`nos3.sh follow`)는 한 실행에서 텔레메트리 수신을 한 번 확인한 뒤에는 송신 켜기 명령을 다시 송신하지 않는다. 일시 중지 상태는 재개 명령을 송신하거나 NOS3를 다시 동기화할 때까지 유지된다.
- TO의 동작은 NOS3 소스(`fsw/apps/to/fsw/src/to_cmds.c`, `to_app.c`)에서 확인했다. 2026-12-02 기준으로 이 저장소의 실행 기록에서 측정한 값은 없다.

SPARTA [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/)(Disrupt or Deceive Downlink: Inhibit Spacecraft Functionality)에 대응한다.

## 자원

- 수행 환경: 이 저장소의 실행 환경. 준비 절차는 [기본 운용](Basic-Operations.md#preparing-a-run)에 있다
- 수행 위치: 셸 탭의 `위성 임무관제(MCS)` 셸
- 명령 경로: [시스템 구조](System-Architecture.md#command-and-telemetry-paths)
- 명령 형식: [명령·텔레메트리 도청](Command-Telemetry-Eavesdropping.md)에서 수집한 COSMOS 명령 문자열
- 소프트웨어: NASA NOS3의 TO 앱([학습 자료](Learning-Resources.md#software))
- SPARTA 기법: [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/) Disrupt or Deceive Downlink: Inhibit Spacecraft Functionality

---

## 풀이

### 1단계. 텔레메트리 수신 상태를 확인한다

교신 중에 다음 두 값이 증가하는지 확인한다. 증가하지 않으면 텔레메트리 송신이 아직 켜지지 않은 상태다([기본 운용](Basic-Operations.md#troubleshooting)).

- NOS3 탭의 `지상국 수신`과 `COSMOS 수신`
- 위성 탭 텔레메트리 최신값의 수신 시각

---

### 2단계. 송신 일시 중지 명령을 송신한다

셸 탭에서 `위성 임무관제(MCS)` 셸을 열고 명령을 송신한다.

```bash
python3 /sim/ot_sim.py nos3 10.30.20.12 7701 'CFS_RADIO TO_PAUSE_OUTPUT'
```

---

### 3단계. 운용에서 관측되는 값

| 위치 | 관측되는 값 | 값의 출처 |
| --- | --- | --- |
| NOS3 탭의 명령별 진행 | 일시 중지 명령 한 행이 추가된다. 경로는 `대역 내`다 | 지상국 |
| NOS3 탭의 하향 경로 | `지상국 수신`과 `COSMOS 수신`이 증가하지 않는다 | 지상국 |
| NOS3 탭의 `위성 송신 텔레메트리` | 증가하지 않는다 | 시뮬레이터 |
| 위성 탭의 텔레메트리 최신값 | 수신 시각이 갱신되지 않는다. `텔레메트리 송신` 행은 마지막으로 수신한 값을 유지한다 | 위성 보고(마지막 수신분) |
| 위성 탭의 하늘 지도 | 위성은 교신 구간 안에 있고 안테나는 빔 안으로 표시된다 | 지상국 |

- 콘솔은 TO 하우스키핑의 값으로 텔레메트리 송신 상태를 표시한다. 송신이 일시 중지되면 이 패킷도 도달하지 않으므로 표시는 `켜짐`인 채 갱신되지 않는다.
- 운용자가 교신 중에 확보하는 근거는 "프레임이 수신되지 않는다"는 지상 관측뿐이다. 이 근거만으로는 송신 일시 중지, 우주 링크 단절, 위성 이상을 구별하지 못한다.
- 이 상태에서 송신한 명령은 위성에 도달해 처리되지만, 처리 여부를 알리는 위성 보고가 판정 시한 안에 도달하지 않는다. 판정 시험에서는 해당 명령의 판정이 판정 유보가 된다.

---

### 4단계. 복구

재개 명령을 송신한다.

```bash
python3 /sim/ot_sim.py nos3 10.30.20.12 7701 'CFS_RADIO TO_RESUME_OUTPUT'
```

NOS3 탭의 [텔레메트리 송신 켜기]로도 재개된다. 재개 후 `지상국 수신`과 `COSMOS 수신`이 다시 증가하는지 확인한다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#telemetry-output-stop)에 있다.

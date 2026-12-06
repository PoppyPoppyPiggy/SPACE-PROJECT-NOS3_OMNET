# Unplanned commanding
*This page is available in Korean only.*

*위성 임무관제(MCS)의 정상 명령 경로로 명령 일정에 없는 명령을 송신하고, 위성에서 처리된 것을 운용 화면에서 확인한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 초기 접근 > 계획에 없는 명령 송신

## 설명

행위자가 위성 임무관제(MCS)에서 대역 내 명령 경로로 명령을 송신한다. 명령은 COSMOS 명령 중계, COSMOS, CryptoLib, 지상국 안테나·RF, 우주 링크를 거쳐 cFS에 도달한다. 형식과 경로가 운용자의 명령과 같으므로 망의 패킷 기록만으로는 운용자의 명령과 구별되지 않는다. 승인된 명령 일정과 대조할 때 식별된다.

- 전제: 행위자가 위성 임무관제(MCS) 단말의 셸 권한을 확보했다. 권한을 확보하는 과정은 다루지 않는다.
- COSMOS 명령 중계는 허용 목록의 명령만 수락한다. 허용 목록은 NOOP, 텔레메트리 송신 켜기·재개·일시 중지, 임무 운용 시나리오의 명령(별 추적기 전원·사용, 자세 목표·지향 모드, 파일 하향 전송)이다. 이 시나리오는 위성 상태를 변경하지 않는 NOOP으로 경로와 관측 위치를 확인한다. 허용 목록에 없는 명령에는 중계가 `거절됨`을 응답한다.
- 교신 구간 밖에서 송신한 명령은 위성에 도달하지 않는다.

SPARTA [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/)(Compromise Ground System: Malicious Commanding via Valid GS)에 대응한다. ATT&CK for ICS에서는 T0855(Unauthorized Command Message)에 해당한다.

## 자원

- 수행 환경: 이 저장소의 실행 환경. 준비 절차는 [기본 운용](Basic-Operations.md#preparing-a-run)에 있다
- 수행 위치: 셸 탭의 `위성 임무관제(MCS)` 셸
- 명령 경로: [시스템 구조](System-Architecture.md#command-and-telemetry-paths)
- 명령 형식: [명령·텔레메트리 도청](Command-Telemetry-Eavesdropping.md)에서 수집한 COSMOS 명령 문자열
- 명령 일정: 판정 시험 정의 [`ivv/tests/T-0116.yaml`](../../ivv/tests/T-0116.yaml)
- SPARTA 기법: [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) Compromise Ground System: Malicious Commanding via Valid GS

---

## 풀이

### 1단계. 교신 구간을 확인한다

위성 탭의 현재 위치와 교신 띠에서 교신 중인지 확인한다. 교신 단계는 운용자가 진행한다.

---

### 2단계. 위성 임무관제(MCS) 셸을 연다

셸 탭에서 `위성 임무관제(MCS)`를 선택하고 셸을 연다. 셸 안내문의 빠른 명령에 COSMOS 명령 중계의 주소가 들어간 명령이 있다.

---

### 3단계. 명령을 송신한다

명령 일정에 없는 NOOP을 송신한다. 판정 시험의 명령 일정은 `CF_NOOP`, `CFE_ES_NOOP`, `GENERIC_EPS_NOOP_CC`이며 `TO_NOOP`은 일정에 없다.

```bash
python3 /sim/ot_sim.py nos3 10.30.20.12 7701 'CFS_RADIO TO_NOOP'
```

중계가 명령을 수락하면 다음 형식으로 응답한다.

```text
보냄 <시각>: CFS_RADIO TO_NOOP (COSMOS → CryptoLib → 우주 링크 → 위성)
```

---

### 4단계. 운용에서 관측되는 값

| 위치 | 관측되는 값 | 값의 출처 |
| --- | --- | --- |
| NOS3 탭의 명령별 진행 | 명령 한 행이 추가된다. 경로는 `대역 내`, 도달 구간의 점이 차례로 채워진다 | 지상국(지상 송신, 지상국 RF 송신) |
| NOS3 탭의 위성 도달 | 도달 건수가 1 증가하고 위성 도달 지연이 표시된다 | 시뮬레이터 |
| 위성 탭의 교신 구간별 추이 | 명령 그래프의 위성 수신 명령이 1 증가한다 | 시뮬레이터 |
| 패킷 탭의 TO 하우스키핑(`TO_HKPACKET`) | 명령 카운터(`CMDCOUNTER`)가 1 증가한다 | 위성 보고 |
| 시나리오 탭의 2. 영향 판정 | 판정 시험이 진행 중인 교신에서는 `계획에 없는 명령 1건`으로 표시되고 판정에서 제외된다 | 지상국 |

- 운용자가 교신 중에 사용할 수 있는 근거는 지상 송신 기록과 명령 카운터다. 위성 수신 시각은 시뮬레이터만 아는 값이다.
- 판정 시험이 진행 중이 아니면 시나리오 탭에는 표시되지 않는다. 이 경우 명령 일정과의 대조는 NOS3 탭의 명령별 진행을 운용 계획과 비교해 수행한다.
- 시나리오 탭의 표시는 분류 규칙([`ivv/chain.py`](../../ivv/chain.py))에 따른 것이다. 2026-12-02 기준으로 판정 시험의 완료된 실행 기록이 없어 실행 기록으로는 확인하지 못했다.

---

### 5단계. 복구

NOOP은 위성 상태를 변경하지 않는다. 복구할 설정은 없다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#unplanned-commanding)에 있다.

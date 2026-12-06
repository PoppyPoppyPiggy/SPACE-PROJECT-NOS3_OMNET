# Pre-pass pointing setting change
*This page is available in Korean only.*

*교신 전에 비행역학(FDS)의 지향 설정을 승인값과 다르게 변경해, 교신 구간에 우주 링크가 연결되지 않게 한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 영향 > 교신 전 지향 설정 변경

## 설명

비행역학(FDS)은 1초마다 위성 방향을 계산해 안테나 제어기(ACU)에 지향각을 송신한다. 행위자가 교신 전에 FDS의 지향 방위 오차를 변경하면 안테나가 위성에서 벗어난 방향을 지향한다. 지향 오차가 커질수록 안테나의 이득이 감소하며, 이득이 수신 감도에 미치지 못하면 교신 구간에도 명령과 텔레메트리가 전달되지 않는다. 손 실습 6은 방위 오차 20°에서 우주 링크가 단절된다고 기록한다.

- 전제: 행위자가 비행역학(FDS) 단말의 셸 권한을 확보했다. 권한을 확보하는 과정은 다루지 않는다.
- 변경 대상은 교신 전에 적용되는 설정이다. 승인 임무 프로파일의 승인값은 0°이며 운용 DB의 `mission_profiles`에 기록돼 있다.
- 대조 지점 B · 운용 설정 불일치(OT&E)가 이 변경을 식별하는 지점이다. 교신 전 확인을 수행하지 않으면 변경은 교신 중의 링크 단절로만 관측된다.
- 지향 오차의 동작은 [`docs/EXPERIMENTS.md`](../EXPERIMENTS.md)의 손 실습 6과 장비 모의기 코드에서 확인했다. 2026-12-03 기준으로 판정 시험(T-0117·T-0121, 지향 방위 오차 +3.0°)의 완료된 실행 기록은 없다.

SPARTA에서는 [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/)(Configuration Manipulation)와 [DE-0002](https://sparta.aerospace.org/technique/DE-0002/)(Disrupt or Deceive Downlink)에 대응한다. ATT&CK for ICS에서는 T0836(Modify Parameter)에 해당한다. [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/)는 2026-08-06에 신설된 기법으로 원문에 설명이 아직 없어 이름으로 대응시켰다.

## 자원

- 수행 환경: 이 저장소의 실행 환경. 준비 절차는 [기본 운용](Basic-Operations.md#preparing-a-run)에 있다
- 수행 위치: 셸 탭의 `비행역학(FDS)` 셸
- 교신 전 확인: 셸 탭 `위성 임무관제(MCS)`의 운용자 자리 카드에 있는 [설정 읽기]
- 안테나와 우주 링크: [기본 운용](Basic-Operations.md#in-band-command-path)
- 판정 시험: [`ivv/tests/T-0117.yaml`](../../ivv/tests/T-0117.yaml). 같은 조건의 임무 성능(자세오차, 파일 수신율)은 [`ivv/tests/T-0121.yaml`](../../ivv/tests/T-0121.yaml)이 [운용 요구조건](Basic-Operations.md#mission-performance-and-operational-requirements)과 대조한다
- SPARTA 기법: [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/) Configuration Manipulation, [DE-0002](https://sparta.aerospace.org/technique/DE-0002/) Disrupt or Deceive Downlink

---

## 풀이

### 1단계. 다음 교신까지 남은 시간을 확인한다

위성 탭의 교신 띠에서 다음 교신의 시작 시각을 확인한다. 설정은 신호 획득(AOS) 전에 변경한다.

---

### 2단계. 지향 설정을 변경한다

셸 탭에서 `비행역학(FDS)` 셸을 열고 지향 방위 오차를 20°로 변경한다.

```bash
python3 /sim/ot_sim.py bias 20
```

```text
FDS 지향 방위 오차 +20.0° 주입(끄려면 bias 0)
```

---

### 3단계. 교신 전 확인에서 관측되는 값

운용자가 셸 탭 `위성 임무관제(MCS)`의 운용자 자리 카드에서 [설정 읽기]를 누르면 콘솔이 FDS의 설정을 읽어 승인 임무 프로파일과 대조한다.

| 위치 | 관측되는 값 | 값의 출처 |
| --- | --- | --- |
| 시나리오 탭의 B · 운용 설정 불일치(OT&E) | 지향 방위 오차 행의 승인 기준은 `궤도 예측대로`, 읽은 값은 `방위 +20.0°`다. 판정은 불일치다 | 지상국(장비에서 읽은 설정) |

- 허용 오차는 0.1°다. 운용 DB에 승인 임무 프로파일의 기록이 없으면 판정은 확인 안 됨이다.
- 이 대조는 교신을 기다리지 않는다. 불일치가 식별되면 운용자는 교신 전에 설정을 복구할 수 있다.

---

### 4단계. 교신 중에 관측되는 값

설정을 복구하지 않고 교신 구간에 들어간 경우다.

| 위치 | 관측되는 값 | 값의 출처 |
| --- | --- | --- |
| 위성 탭의 하늘 지도 | `안테나 지향 오차 …°(빔 반폭 3.2° 초과). 위성이 빔 밖이라 교신할 수 없다.` | 지상국 |
| NOS3 탭의 명령별 진행 | 교신 중에 송신한 명령이 `미도달`로 표시된다 | 지상국(지상 송신), 시뮬레이터(위성 도달) |
| NOS3 탭의 하향 경로 | `지상국 수신`이 증가하지 않는다 | 지상국 |
| 위성 탭의 텔레메트리 최신값 | 수신 시각이 갱신되지 않는다 | 위성 보고(마지막 수신분) |

- 지향 오차는 안테나 제어기(ACU)의 응답에 실려 지상 관측점에서 수집된다. 값은 망 트윈의 지상국 안테나 모델이 위성 방향과 비교해 계산한다([`live_ot/services/ot_sim.py`](../../live_ot/services/ot_sim.py)의 `antenna_command`).
- 운용자가 교신 중에 확보하는 근거는 안테나의 지향 오차와 프레임 미수신이다. 위성은 정상 동작하며 설정 변경의 영향은 지상 구간에 한정된다.
- 교신 한 번의 명령과 텔레메트리가 모두 전달되지 않는다. 다음 교신까지 위성 상태를 확인할 수 없다.
- 교신 중의 프레임 미수신은 [텔레메트리 송신 중단](Telemetry-Output-Stop.md)과 같은 관측이다. 두 경우는 안테나의 지향 오차와 교신 전 확인의 결과로 구별된다.

---

### 5단계. 복구

`비행역학(FDS)` 셸에서 지향 방위 오차를 해제한다.

```bash
python3 /sim/ot_sim.py bias 0
```

```text
FDS 지향 오차 끔
```

[설정 읽기]를 다시 눌러 B · 운용 설정 불일치(OT&E)의 판정이 일치로 표시되는지 확인한다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#pre-pass-pointing-setting-change)에 있다.

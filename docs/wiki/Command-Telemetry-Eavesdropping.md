# Command and telemetry eavesdropping
*This page is available in Korean only.*

*관제망과 우주 링크의 관측점에서 명령과 텔레메트리를 수집해 평문으로 읽는다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 정찰 > 명령·텔레메트리 도청

## 설명

운용자의 명령은 관제망에서 COSMOS 명령 문자열로, 우주 링크에서 TC 전송 프레임으로 전달된다. 위성의 텔레메트리는 TM 전송 프레임으로 지상에 도달한다. NOS3 CryptoLib의 기본 보안 연계는 평문이며 인증을 적용하지 않는다. 따라서 세 구간 가운데 한 곳의 패킷을 수집하면 명령의 이름·기능 코드·인자와 텔레메트리의 필드를 읽을 수 있다.

- 전제: 행위자가 임무 운용 관제망의 패킷 사본 또는 지상국 안테나의 빔 안에서 수신한 S밴드 신호를 확보했다. 그 위치를 확보하는 과정은 다루지 않는다.
- 테스트베드에서는 관측점의 패킷 기록이 행위자의 수집 결과에 해당한다.
- 수집한 명령 형식은 [계획에 없는 명령 송신](Unplanned-Commanding.md)과 [텔레메트리 송신 중단](Telemetry-Output-Stop.md)에서 사용된다.

SPARTA [REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/)(Eavesdropping: Uplink Intercept Eavesdropping)과 [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/)(Eavesdropping: Downlink Intercept)에 대응한다.

## 자원

- 수행 환경: 이 저장소의 실행 환경. 준비 절차는 [기본 운용](Basic-Operations.md#preparing-a-run)에 있다
- 관측점: 임무 운용 관제망 스위치, 임무 운용 제어망 방화벽, 지상국 안테나·RF, 위성 통신 탑재체([시스템 구조](System-Architecture.md#command-and-telemetry-paths))
- 도구: 웹 콘솔의 패킷 탭. Wireshark로 읽는 방법은 [`console/README.md`](../../console/README.md)의 Wireshark 연동에 있다
- 프로토콜: CCSDS TC·TM 전송 프레임, 우주 패킷, SDLS([학습 자료](Learning-Resources.md#protocols))
- SPARTA 기법: [REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/) Eavesdropping: Uplink Intercept Eavesdropping, [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/) Eavesdropping: Downlink Intercept

---

## 풀이

### 1단계. 교신 중 명령 한 건을 기다린다

교신 단계는 운용자가 진행한다. 교신 중에 운용자가 셸 탭의 운용자 자리에서 [NOOP 명령 송신]으로 명령을 송신한다. 혼자 수행할 때는 운용자 역할로 명령 한 건을 송신한다([기본 운용](Basic-Operations.md#operator-seat)).

---

### 2단계. 관제망에서 명령 문자열을 읽는다

패킷 탭의 관측점을 `임무 운용 관제망 스위치`로 선택하고, 내용이 `운용자 명령`으로 시작하는 행을 선택한다.

| 계층 | 읽을 수 있는 값 |
| --- | --- |
| 운용자 명령(COSMOS 중계) | COSMOS 명령 문자열 한 줄(대상, 명령 이름, 인자) |
| COSMOS 중계 응답 | 송신 또는 거부, 처리 시각 |

위성 임무관제(MCS)와 COSMOS 명령 중계 사이의 연결(TCP 7701)은 암호화하지 않는다. 명령 문자열은 COSMOS가 수락하는 형식 그대로다.

---

### 3단계. 상향 프레임에서 명령을 읽는다

관측점을 `지상국 안테나·RF`로 선택하고, 내용이 `TC 프레임`으로 시작하는 행을 선택한다.

| 계층 | 읽을 수 있는 값 |
| --- | --- |
| CCSDS TC 전송 프레임(상향) | 우주선 ID, 가상 채널, 프레임 순서, 프레임 길이 |
| SDLS 보안 헤더(CryptoLib) | SPI, IV 12바이트. IV가 모두 0이면 콘솔은 '평문 보안 연계'로 표시한다 |
| cFS 명령: 명령 이름 | MID, 순서, 기능 코드, 인자 |

SDLS 보안 헤더가 있으나 명령 우주 패킷은 평문이다. 같은 프레임이 `위성 통신 탑재체` 관측점에도 기록된다. 이 기록은 우주 링크를 통과해 위성에 도달한 프레임이다.

---

### 4단계. 하향 프레임에서 텔레메트리를 읽는다

관측점을 `지상국 안테나·RF`로 둔 채 내용이 `TM 프레임`으로 시작하는 행을 선택한다.

| 계층 | 읽을 수 있는 값 |
| --- | --- |
| CCSDS TM 전송 프레임(하향) | 우주선 ID, 가상 채널, 마스터·가상 채널 프레임 카운트, 첫 헤더 포인터 |
| cFS 텔레메트리: 패킷 이름 | MID, 순서, 우주선 시각, 패킷의 필드 값 |

- 하우스키핑 패킷에서 앱별 명령 카운터와 운용 모드를, GPS 패킷에서 위성의 위치를 읽을 수 있다.
- 텔레메트리가 없는 프레임은 `유휴 프레임(텔레메트리 없음)`으로 표시된다.

---

### 5단계. 운용에서 관측되는 값

수집은 패킷을 송신하지 않는다. 운용자의 화면에 관측되는 변화는 없다.

| 위치 | 관측되는 값 | 값의 출처 |
| --- | --- | --- |
| NOS3 탭의 명령별 진행 | 운용자가 송신한 명령만 표시된다. 수집으로 추가되는 행은 없다 | 지상국 |
| 시나리오 탭 | 변화 없음 | – |
| 방화벽의 차단 기록 | 기록 없음 | 지상국 |

수집 여부는 교신 중의 지상 관측과 위성 보고로 확인되지 않는다. 링크 보안(SDLS 인증·암호화)의 적용은 이 테스트베드의 이후 작업이다([보안 통제와 한계](Controls-and-Limits.md)).

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#command-and-telemetry-eavesdropping)에 있다.

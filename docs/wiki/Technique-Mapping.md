# SPARTA·ATT&CK 대응

[위키](Home.md) > SPARTA·ATT&CK 대응

[공격 시나리오](Attack-Scenarios.md) 16개를 SPARTA와 MITRE ATT&CK의 기법에 대응시킨다.

## 대응의 성격

- SPARTA는 The Aerospace Corporation이 작성한 우주 시스템 공격 전술·기법 체계다(<https://sparta.aerospace.org/>).
- 이 문서의 대응은 의미상 대응이며 SPARTA가 발행한 공식 대응표가 아니다.
- 대응은 수행한 행위에 대한 분석이다. 기법 번호만으로 계정 침해나 공격 전체의 성공을 입증하지 않는다.
- 운용 경로 시나리오는 행위자가 수행 위치를 이미 확보했다는 전제에서 시작한다. 그 위치를 확보하는 과정의 기법은 대응시키지 않았다.
- SPARTA와 ATT&CK for ICS 사이에 공식 교차표는 없다.

## 시나리오별 대응

SPARTA 기법 번호는 SPARTA 원문으로 연결된다. ATT&CK 열의 번호는 운용 경로 시나리오에서 ATT&CK for ICS, 비행 소프트웨어 시나리오에서 ATT&CK(Enterprise)다. 대조 지점 열은 [IV&V 관점](IVV-View.md)의 A(배포본 불일치)와 B(운용 설정 불일치)다. 대조 지점이 없는 시나리오는 '–'로 적는다.

| 전술 | 시나리오 | 수행 환경 | SPARTA | ATT&CK | 대조 지점 |
| --- | --- | --- | --- | --- | --- |
| 정찰 | [명령·텔레메트리 도청](Command-Telemetry-Eavesdropping.md) | 운용 경로 | [REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/), [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/) | T0842 | – |
| 정찰 | [소스 설계 분석](Source-Design-Analysis.md) | 비행 소프트웨어 | [REC-0001.01](https://sparta.aerospace.org/technique/REC-0001/01/) | – | – |
| 정찰 | [데이터 버스 분석](Data-Bus-Analysis.md) | 비행 소프트웨어 | [REC-0001.04](https://sparta.aerospace.org/technique/REC-0001/04/) | – | – |
| 정찰 | [명령 정보 수집](Commanding-Details.md) | 비행 소프트웨어 | [REC-0003.02](https://sparta.aerospace.org/technique/REC-0003/02/) | – | – |
| 자원 개발 | [ADCS 후보 준비](ADCS-Candidate-Preparation.md) | 비행 소프트웨어 | [RD-0003.01](https://sparta.aerospace.org/technique/RD-0003/01/) | – | A |
| 자원 개발 | [텔레메트리 후보 준비](Telemetry-Candidate-Preparation.md) | 비행 소프트웨어 | [RD-0003.01](https://sparta.aerospace.org/technique/RD-0003/01/) | – | A |
| 초기 접근 | [계획에 없는 명령 송신](Unplanned-Commanding.md) | 운용 경로 | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | T0855 | – |
| 초기 접근 | [소프트웨어 공급망](Software-Supply-Chain.md) | 비행 소프트웨어 | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | T1078, T1195.002 | A |
| 실행 | [자세값 변경](Attitude-Spoofing.md) | 비행 소프트웨어 | [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/), [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/) | T1565.003 | A |
| 실행 | [텔레메트리 플러딩](Telemetry-Flooding.md) | 비행 소프트웨어 | [EX-0013.01](https://sparta.aerospace.org/technique/EX-0013/01/) | – | A |
| 실행 | [악성 코드](Malicious-Code.md) | 비행 소프트웨어 | [EX-0010](https://sparta.aerospace.org/technique/EX-0010/) | – | A |
| 실행 | [PNT 지오펜싱](PNT-Geofencing.md) | 비행 소프트웨어 | [EX-0002](https://sparta.aerospace.org/technique/EX-0002/) | – | A |
| 방어 회피 | [텔레메트리 송신 중단](Telemetry-Output-Stop.md) | 운용 경로 | [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/) | T0815 | – |
| 영향 | [교신 전 지향 설정 변경](Pointing-Setting-Change.md) | 운용 경로 | [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/), [DE-0002](https://sparta.aerospace.org/technique/DE-0002/) | T0836 | B |
| 영향 | [데이터 조작](Data-Manipulation.md) | 비행 소프트웨어 | [IMP-0010](https://sparta.aerospace.org/technique/IMP-0010/) | – | A |
| 영향 | [자원 경합](Resource-Contention.md) | 비행 소프트웨어 | [IMP-0013](https://sparta.aerospace.org/technique/IMP-0013/) | – | A |

- SPARTA의 지속, 측면 이동, 유출 전술에 대응하는 시나리오는 없다.
- [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/)(Configuration Manipulation)는 2026-08-06에 신설된 기법이다. 원문에 설명과 대응책이 아직 없어 이름으로 대응시켰다.
- [DE-0002](https://sparta.aerospace.org/technique/DE-0002/)(Disrupt or Deceive Downlink)의 원문은 텔레메트리 사슬의 지상 수신 구간을 대상에 포함한다. 교신 전 지향 설정 변경은 이 구간에 해당한다.

## 기법별 색인

SPARTA 기법에서 시나리오 문서로 가는 색인이다. 기법 번호는 SPARTA 원문으로, 시나리오 이름은 이 위키의 문서로 연결된다.

| 전술 | 기법 | 이름 | 시나리오 |
| --- | --- | --- | --- |
| 정찰 | [REC-0003.02](https://sparta.aerospace.org/technique/REC-0003/02/) | Gather Spacecraft Communications Information: Commanding Details | [명령 정보 수집](Commanding-Details.md) |
| 정찰 | [REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/) | Eavesdropping: Uplink Intercept Eavesdropping | [명령·텔레메트리 도청](Command-Telemetry-Eavesdropping.md) |
| 정찰 | [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/) | Eavesdropping: Downlink Intercept | [명령·텔레메트리 도청](Command-Telemetry-Eavesdropping.md) |
| 초기 접근 | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | Compromise Supply Chain: Software Supply Chain | [소프트웨어 공급망](Software-Supply-Chain.md) |
| 초기 접근 | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | Compromise Ground System: Malicious Commanding via Valid GS | [계획에 없는 명령 송신](Unplanned-Commanding.md) |
| 실행 | [EX-0002](https://sparta.aerospace.org/technique/EX-0002/) | Position, Navigation, and Timing (PNT) Geofencing | [PNT 지오펜싱](PNT-Geofencing.md) |
| 실행 | [EX-0010](https://sparta.aerospace.org/technique/EX-0010/) | Malicious Code | [악성 코드](Malicious-Code.md) |
| 실행 | [EX-0013.01](https://sparta.aerospace.org/technique/EX-0013/01/) | Flooding: Valid Commands | [텔레메트리 플러딩](Telemetry-Flooding.md) |
| 실행 | [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/) | Modify On-Board Values: Attitude Determination & Control Subsystem | [자세값 변경](Attitude-Spoofing.md) |
| 방어 회피 | [DE-0002](https://sparta.aerospace.org/technique/DE-0002/) | Disrupt or Deceive Downlink | [교신 전 지향 설정 변경](Pointing-Setting-Change.md) |
| 방어 회피 | [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/) | Disrupt or Deceive Downlink: Inhibit Spacecraft Functionality | [텔레메트리 송신 중단](Telemetry-Output-Stop.md) |
| 영향 | [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/) | Configuration Manipulation | [교신 전 지향 설정 변경](Pointing-Setting-Change.md) |
| 영향 | [IMP-0010](https://sparta.aerospace.org/technique/IMP-0010/) | Data Manipulation | [데이터 조작](Data-Manipulation.md) |
| 영향 | [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/) | Software, Firmware, or Programmable Logic Manipulation | [자세값 변경](Attitude-Spoofing.md) |
| 영향 | [IMP-0013](https://sparta.aerospace.org/technique/IMP-0013/) | Resource Exhaustion or Contention | [자원 경합](Resource-Contention.md) |

- 악성 코드([EX-0010](https://sparta.aerospace.org/technique/EX-0010/))는 시나리오 1에서 과학 모드 진입 때 변경 코드가 활성화되는 단계다. 시나리오 2의 활성화는 지상국 앙각 조건이므로 PNT 지오펜싱(EX-0002)에 대응시킨다(논문 표 2와 같다).
- 망 트윈의 방화벽 정책에 대응시킨 기법은 [보안 통제와 한계](Controls-and-Limits.md#막아야-할-경로-19개)의 표에 있다. 그 경로는 시나리오의 대상이 아니다.

## 비행 소프트웨어 시나리오의 단계별 대응

### MITRE ATT&CK

| 단계 | ID | 적용 상태 |
|---|---|---|
| A0 개발·릴리스 권한 | [T1078](https://attack.mitre.org/techniques/T1078/) | 유효 권한 보유 전제. 탈취 절차 미실행 |
| A1 배포 후보 변경 | [T1195.002](https://attack.mitre.org/techniques/T1195/002/) | 공급망 소프트웨어 변경 모델 |
| A4 자세 계산 편향 | [T1565.003](https://attack.mitre.org/techniques/T1565/003/) | 실행 중 데이터 변경의 분석적 대응. 실제 관측은 내부 자세 계산 변조 |
| 센서 전송선로 주입 | T1565.002 | 이번 구현·결과에서 제외 |
| T3 버스트 자원 경합 | T1498 | 무선 대역폭 소진을 측정하지 않아 네트워크 DoS 대응에서 제외 |

### SPARTA

| 단계 | ID | 적용 상태 |
|---|---|---|
| A1 변경 후보 배포 모델 | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | Software Supply Chain |
| A1/A4 변경 코드 실행 | [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/) | Software, Firmware, or Programmable Logic Manipulation |
| A4 자세 데이터 무결성 | [IMP-0010](https://sparta.aerospace.org/technique/IMP-0010/) | Data Manipulation · 처리 자세값 변경의 보조 분류 |
| T3 자원 경합 | [IMP-0013](https://sparta.aerospace.org/technique/IMP-0013/) | Resource Exhaustion or Contention · SB/출력 경합의 분석적 대응 |
| 조건부 탑재 코드 실행 | [EX-0010](https://sparta.aerospace.org/technique/EX-0010/) | Malicious Code · 과학모드 또는 NAV 조건에서 실행 |
| 제어용 자세값 편향 | [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/) | Modify On-Board Values: ADCS · 탑재 소프트웨어 안에서 자세값을 바꾼다. 외부 센서 신호를 속이는 Spoofing: Sensor Data가 아니다 |
| 위치 기반 버스트 발동 | [EX-0002](https://sparta.aerospace.org/technique/EX-0002/) | PNT Geofencing · 통제 NAV 입력으로 조건을 시험 |
| HK 메시지 버스트 | [EX-0013.01](https://sparta.aerospace.org/technique/EX-0013/01/) | Flooding: Valid Commands · 정상 형식의 내부 버스/HK 메시지 과다 발생에 대응 |

### 공격 경로

```text
ADCS: 개발 권한 전제 → 후보 소스 변경 → 빌드 → 탑재 → 과학모드 활성화
      → 자세 입력 변조 → 실제 자세 이탈 → 잔차 탐지 → 정상본 전환 → 수렴
TM:   사전 탑재 전제 → NAV 수신 → 앙각 조건 충족 → SB 부하 명령
      → HK 버스트 → CF 파일과 자원 경합 → 수신 누락 → TO 제한 → 잔여 손실 측정
```

- 이번 결과의 탑재는 부분 시험의 시작 적재다. 앞선 통합 업링크와 한 실행으로 이어진 증거는 없다.
- [EX-0013.01](https://sparta.aerospace.org/technique/EX-0013/01/)에 대응시켰으나 부하 방식이 다르다. TRIGGER는 시작 명령을 한 번만 송신하고, 이후의 HK 메시지는 ATTACK이 반복 생성한다. 지상에서 원격명령을 반복 송신한 시험이 아니다.
- [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/)은 탑재 소프트웨어 안에서 자세 결정·제어 값을 바꾸는 기법이다. 처음에는 [EX-0014.03](https://sparta.aerospace.org/technique/EX-0014/03/)(Spoofing: Sensor Data)에 대응시켰으나, 센서 신호를 외부에서 속인 것이 아니므로 논문 표 2와 같이 EX-0012.08로 바꿨다. 변경 위치는 [자세값 변경](Attitude-Spoofing.md)에 있다.

## ATT&CK for ICS 번호

운용 경로 시나리오에 대응시킨 번호다. 이름은 2026-12-02에 원문에서 확인했다.

| 번호 | 이름 | 사용한 시나리오 |
| --- | --- | --- |
| T0842 | Network Sniffing | 명령·텔레메트리 도청 |
| T0855 | Unauthorized Command Message | 계획에 없는 명령 송신 |
| T0815 | Denial of View | 텔레메트리 송신 중단 |
| T0836 | Modify Parameter | 교신 전 지향 설정 변경 |

T0855의 주소는 현재 T1692.001(Unauthorized Message: Command Message)로 리다이렉트된다(2026-11-25 확인).

## 확인 기록

- 운용 경로 시나리오의 기법은 2026-12-02에 sparta.aerospace.org 원문에서 확인했다: [REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/), [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/), [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/), [DE-0002](https://sparta.aerospace.org/technique/DE-0002/), [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/), [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/).
- sparta.aerospace.org는 중간 인증서를 송신하지 않아 TLS 검증에 실패한다. DigiCert가 공개한 중간 인증서(DigiCert EV RSA CA G2)를 추가하고 검증을 켠 상태로 읽었다(2026-11-25, 2026-12-02).
- 영향 전술의 이전 기법 [IMP-0001](https://sparta.aerospace.org/technique/IMP-0001/)–[IMP-0006](https://sparta.aerospace.org/technique/IMP-0006/)은 모두 폐기됐고 새 기법은 [IMP-0007](https://sparta.aerospace.org/technique/IMP-0007/)–[IMP-0014](https://sparta.aerospace.org/technique/IMP-0014/)다. [IMP-0007](https://sparta.aerospace.org/technique/IMP-0007/)–[IMP-0011](https://sparta.aerospace.org/technique/IMP-0011/)은 2026-08-06에 신설됐으며 원문의 위험 점수는 'Under Review'다(2026-12-02 확인).
- 하위 기법(번호에 점이 있는 기법)의 원문 주소는 `/technique/IA-0001/02/` 형식이다. `/technique/IA-0001.02/` 형식은 SPARTA의 오류 페이지로 연결된다. 콘솔의 SPARTA 기법 링크와 이 위키의 원문 주소는 앞의 형식을 사용한다.
- 비행 소프트웨어 시나리오의 기법은 2026-12-01에 확인했다. [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/)와 [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/)의 명칭은 공식 검색 색인으로, [IMP-0010](https://sparta.aerospace.org/technique/IMP-0010/)과 [IMP-0013](https://sparta.aerospace.org/technique/IMP-0013/)의 명칭·범위는 공식 Impact 목록과 v4.0 변경 기록으로 대조했다. 개별 기법 상세 쪽의 전수 확인은 아니다.
- 참조: [SPARTA 기법 목록](https://sparta.aerospace.org/), [위험 점수 목록](https://sparta.aerospace.org/notional-risk-scores)

## SPARTA를 사용한 다른 테스트베드

관련 연구 조사에서 인용한다.

- Kim·Ryou, IEEE Access 2026(DOI 10.1109/ACCESS.2026.3707097). cFS와 OpenC3 COSMOS로 구성한 3노드 에뮬레이션이다. IT 지상 영역(ATT&CK)에서 우주 영역(SPARTA)으로 이어지는 경계 TTP 4개를 정의했다. 기관 망, 구역, 방화벽, 궤도에 따라 연결되는 링크는 없다.
- Collins 외, Merge/Space, SpaceSec 2024(DOI 10.14722/spacesec.2024.23074). 궤도 이벤트에 따라 링크를 연결·차단하는 망 에뮬레이션이다. DoS(SPARTA [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/)), 스캔, 유출을 시험했다. 실제 비행·지상 소프트웨어와 CCSDS는 없다.
- 이 테스트베드는 세 기관의 구역·관로, 궤도에 따라 연결되는 S밴드 링크, 실제 비행·지상 소프트웨어를 함께 갖춘다.

## 인용 시 유의 사항

- 저장소, 커밋, 확인 날짜를 함께 적는다.
- SPARTA 번호에는 확인 날짜를 함께 적는다. SPARTA는 기법을 개정하거나 폐기한다(예: [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/)).
- SPARTA와 ATT&CK for ICS 대응은 의미상 대응임을 밝힌다.

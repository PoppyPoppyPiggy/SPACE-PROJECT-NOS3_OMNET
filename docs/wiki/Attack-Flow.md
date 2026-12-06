# 시나리오별 Attack Flow

*비행 소프트웨어 시나리오 두 개의 행위·조건·자산을 시나리오마다 Attack Flow로 정리하고, 대조 지점 A와 OT&E 임무 영향 평가의 위치, 영향성 지표를 표시한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 시나리오별 Attack Flow

## 설명

비행 소프트웨어 시나리오 문서 12개는 임무 과업에 따라 두 시나리오로 수행했다. 시나리오 1은 자세 제어를, 시나리오 2는 데이터 전달을 대상으로 한다. 두 시나리오는 변경 모듈, 발동 조건, 영향성 지표가 다르고 따로 수행했으므로 흐름도 시나리오마다 하나다. 이 문서는 두 흐름을 [Attack Flow](https://center-for-threat-informed-defense.github.io/attack-flow/)(MITRE CTID)의 형식으로 정리한다. 행위는 이 위키의 시나리오 문서와 같고, 전술·기법 번호는 SPARTA다([SPARTA·ATT&CK 대응](Technique-Mapping.md)).

| 구분 | 시나리오 1: 자세 제어 | 시나리오 2: 데이터 전달 |
| --- | --- | --- |
| 변경 모듈 | 승인본과 다른 ADCS 모듈 | 승인본에 없는 부하 모듈과 트리거 |
| 발동 조건 | 위성이 과학모드에 있다 | 지상국 앙각이 8° 이상이다 |
| 훼손 자산 | 제어용 자세값 | 소프트웨어 버스(SB) · 텔레메트리 출력(TO) |
| 영향성 지표 | 자세오차 | 파일 수신율 |
| 운용 요구조건 | 5° 이하 | 정상 조건의 수신율 |
| 측정 기록 | 30° 편향에서 마지막 60초 평균 30.8°, 30.0° | 초당 약 1,000건에서 평균 16.2 %(정상 조건 100 %) |
| 행위 | 6개 | 8개 |

[소프트웨어 공급망](Software-Supply-Chain.md)과 [악성 코드](Malicious-Code.md)는 두 흐름에 모두 있다. 콘솔의 시나리오 탭은 같은 빌더 파일을 읽어, 선택한 시나리오의 흐름을 표시한다.

## 시나리오 1: 자세 제어

![시나리오 1: 자세 제어의 Attack Flow](attack-flow/scenario-1-attitude-control.png)

| 순서 | 전술 | 행위 | SPARTA |
| --- | --- | --- | --- |
| 1 | 정찰(ST0001) | [소스 설계 분석](Source-Design-Analysis.md) | – |
| 2 | 자원 개발(ST0002) | [ADCS 후보 준비](ADCS-Candidate-Preparation.md) | – |
| 3 | 초기 접근(ST0003) | [소프트웨어 공급망](Software-Supply-Chain.md) | IA-0001.02 |
| 4 | 실행(ST0004) | [악성 코드](Malicious-Code.md) | EX-0010 |
| 5 | 실행(ST0004) | [자세 스푸핑](Attitude-Spoofing.md) | EX-0014.03 |
| 6 | 영향(ST0009) | [데이터 조작](Data-Manipulation.md) | IMP-0010 |

- 조건 '승인본과 다른 모듈이 인계 지점을 통과해 비행 소프트웨어에 탑재된다'는 소프트웨어 공급망과 악성 코드 사이에 있다. 대조 지점 A는 이 조건을 인계 지점에서 식별한다.
- 발동 조건 '위성이 과학모드에 있다'는 악성 코드와 자세 스푸핑 사이에 있다.
- 조건 '자세오차가 허용 기준 5°를 넘은 상태로 유지된다'는 흐름의 끝에 있다. 임무 영향 평가(OT&E)는 자세오차를 운용 요구조건(5° 이하)과 비교한다.

## 시나리오 2: 데이터 전달

![시나리오 2: 데이터 전달의 Attack Flow](attack-flow/scenario-2-data-delivery.png)

| 순서 | 전술 | 행위 | SPARTA |
| --- | --- | --- | --- |
| 1 | 정찰(ST0001) | [데이터 버스 분석](Data-Bus-Analysis.md) | – |
| 2 | 정찰(ST0001) | [명령 정보 수집](Commanding-Details.md) | REC-0003.02 |
| 3 | 자원 개발(ST0002) | [텔레메트리 후보 준비](Telemetry-Candidate-Preparation.md) | – |
| 4 | 초기 접근(ST0003) | [소프트웨어 공급망](Software-Supply-Chain.md) | IA-0001.02 |
| 5 | 실행(ST0004) | [악성 코드](Malicious-Code.md) | EX-0010 |
| 6 | 실행(ST0004) | [PNT 지오펜싱](PNT-Geofencing.md) | EX-0002 |
| 7 | 실행(ST0004) | [텔레메트리 플러딩](Telemetry-Flooding.md) | EX-0013.01 |
| 8 | 영향(ST0009) | [자원 경합](Resource-Contention.md) | IMP-0013 |

- 조건 '승인본과 다른 모듈이 인계 지점을 통과해 비행 소프트웨어에 탑재된다'는 소프트웨어 공급망과 악성 코드 사이에 있다. 대조 지점 A는 이 조건을 인계 지점에서 식별한다.
- 발동 조건 '지상국 앙각이 8° 이상이다'는 PNT 지오펜싱과 텔레메트리 플러딩 사이에 있다.
- 조건 '파일 수신율이 정상 조건의 100 %에서 평균 16.2 %로 감소한다'는 흐름의 끝에 있다. 임무 영향 평가(OT&E)는 파일 수신율을 운용 요구조건(정상 조건의 수신율)과 비교한다.

## 구성

| 상자 | 시나리오 1 | 시나리오 2 | 내용 |
| --- | --- | --- | --- |
| 행위(action) | 6 | 8 | 시나리오 문서 하나가 행위 하나다. 전술(ST 번호)과 기법 번호는 SPARTA다 |
| 조건(condition) | 3 | 3 | 승인본과 다른 모듈의 탑재, 발동 조건, 영향성 지표가 운용 요구조건을 벗어난 상태 |
| 자산(asset) | 3 | 3 | 배포본, 비행 소프트웨어(cFS), 그리고 제어용 자세값(시나리오 1) 또는 소프트웨어 버스(SB) · 텔레메트리 출력(TO)(시나리오 2) |
| 대조·평가(detection) | 2 | 2 | 대조 지점 A · 배포본 불일치(DT&E), 임무 영향 평가(OT&E) |

행위 뒤에는 그 행위가 만든 상태를 조건으로 둔다. 두 흐름은 정찰에서 탑재까지 구조가 같고, 발동 조건과 훼손 자산, 영향성 지표가 다르다.

## 자원

- 빌더 파일: [scenario-1-attitude-control.afb](attack-flow/scenario-1-attitude-control.afb), [scenario-2-data-delivery.afb](attack-flow/scenario-2-data-delivery.afb). [Attack Flow Builder](https://center-for-threat-informed-defense.github.io/attack-flow/ui/)의 File › Open File로 연다.
- STIX 묶음: [scenario-1-attitude-control.stix.json](attack-flow/scenario-1-attitude-control.stix.json), [scenario-2-data-delivery.stix.json](attack-flow/scenario-2-data-delivery.stix.json). 빌더의 File › Export STIX File로 내보낸 Attack Flow STIX 2.1 묶음이다.
- 그림: 시나리오 1 [밝은 바탕](attack-flow/scenario-1-attitude-control.png), [어두운 바탕](attack-flow/scenario-1-attitude-control-dark.png). 시나리오 2 [밝은 바탕](attack-flow/scenario-2-data-delivery.png), [어두운 바탕](attack-flow/scenario-2-data-delivery-dark.png). 빌더의 File › Save as Image로 내보냈다.
- 생성 스크립트: [`tools/attack_flow/scenario_flows.py`](../../tools/attack_flow/scenario_flows.py). 행위의 이름과 설명을 시나리오 문서의 제목과 한 줄 요약에서 읽어 빌더 파일 두 개를 만든다.

## 수정

1. 빌더에서 해당 시나리오의 `.afb`를 열어 수정하고 File › Save로 저장한다.
2. 저장한 파일을 같은 이름으로 `docs/wiki/attack-flow/`에 둔다. 콘솔을 새로 고치면 시나리오 탭이 수정한 파일을 읽는다.
3. 그림과 STIX 묶음은 빌더의 메뉴로 다시 내보낸다.

생성 스크립트를 다시 실행하면 빌더에서 수정한 내용이 덮인다.

## 한계

- 두 흐름은 따로 수행한 NOS3 시험의 측정 기록에 대응한다. 한 실행에서 두 시나리오를 이어서 수행한 기록은 아니다.
- SPARTA 번호는 빌더의 전술·기법 칸에 글자로 적었다. 빌더가 제공하는 ATT&CK 목록과는 연결되지 않는다.
- 대조 지점 A와 임무 영향 평가는 빌더의 detection 상자다. Attack Flow 언어의 기본 객체(action, condition, operator, asset)가 아니며 STIX 묶음에는 `x-detection`으로 내보내진다.

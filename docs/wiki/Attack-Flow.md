# 대표 시나리오의 Attack Flow

*대표 시나리오의 행위·조건·자산을 Attack Flow로 정리하고, 대조 지점 A와 OT&E 임무 영향 평가의 위치를 표시한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 대표 시나리오의 Attack Flow

## 설명

대표 시나리오는 승인본과 다른 탑재 모듈이 공급망으로 비행 소프트웨어에 탑재되어 제어용 자세값과 텔레메트리 전송을 교란하는 시나리오다. 이 문서는 그 시나리오를 [Attack Flow](https://center-for-threat-informed-defense.github.io/attack-flow/)(MITRE CTID)의 형식으로 정리한다. 행위는 이 위키의 시나리오 문서와 같고, 전술·기법 번호는 SPARTA다([SPARTA·ATT&CK 대응](Technique-Mapping.md)).

![대표 시나리오의 Attack Flow](attack-flow/representative-scenario.png)

콘솔의 시나리오 탭은 같은 빌더 파일을 읽어 흐름을 표시한다.

## 구성

| 상자 | 수 | 내용 |
| --- | --- | --- |
| 행위(action) | 12 | 시나리오 문서 하나가 행위 하나다. 전술(ST 번호)과 기법 번호는 SPARTA다 |
| 조건(condition) | 5 | 승인본과 다른 모듈의 탑재, 과학모드, 지상국 앙각 8° 이상, 자세오차의 허용 기준 초과, 파일 수신율 감소 |
| 자산(asset) | 4 | 배포본, 비행 소프트웨어(cFS), 제어용 자세값, 소프트웨어 버스(SB) · 텔레메트리 출력(TO) |
| 연산자(OR) | 1 | ADCS 후보와 텔레메트리 후보 가운데 하나가 준비되면 공급망 단계로 진행한다 |
| 대조·평가(detection) | 2 | 대조 지점 A · 배포본 불일치(DT&E), 임무 영향 평가(OT&E) |

행위의 순서는 다음과 같다.

| 순서 | 전술 | 행위 | SPARTA |
| --- | --- | --- | --- |
| 1 | 정찰(ST0001) | [소스 설계 분석](Source-Design-Analysis.md) | – |
| 1 | 정찰(ST0001) | [데이터 버스 분석](Data-Bus-Analysis.md) → [명령 정보 수집](Commanding-Details.md) | REC-0003.02 |
| 2 | 자원 개발(ST0002) | [ADCS 후보 준비](ADCS-Candidate-Preparation.md), [텔레메트리 후보 준비](Telemetry-Candidate-Preparation.md) | – |
| 3 | 초기 접근(ST0003) | [소프트웨어 공급망](Software-Supply-Chain.md) | IA-0001.02 |
| 4 | 실행(ST0004) | [악성 코드](Malicious-Code.md) | EX-0010 |
| 5 | 실행(ST0004) | [자세 스푸핑](Attitude-Spoofing.md) | EX-0014.03 |
| 5 | 실행(ST0004) | [PNT 지오펜싱](PNT-Geofencing.md) → [텔레메트리 플러딩](Telemetry-Flooding.md) | EX-0002, EX-0013.01 |
| 6 | 영향(ST0009) | [데이터 조작](Data-Manipulation.md), [자원 경합](Resource-Contention.md) | IMP-0010, IMP-0013 |

- 행위 뒤에는 그 행위가 만든 상태를 조건으로 둔다. 조건 '승인본과 다른 모듈이 인계 지점을 통과해 비행 소프트웨어에 탑재된다'는 소프트웨어 공급망과 악성 코드 사이에 있다. 대조 지점 A는 이 조건을 인계 지점에서 식별한다.
- 악성 코드 뒤의 두 조건은 발동 조건이다. '위성이 과학모드에 있다'는 자세 스푸핑의 앞에, '지상국 앙각이 8° 이상이다'는 PNT 지오펜싱과 텔레메트리 플러딩 사이에 있다.
- 조건 '자세오차가 허용 기준 5°를 넘은 상태로 유지된다'와 '파일 수신율이 감소한다'는 흐름의 끝에 있다. 임무 영향 평가(OT&E)는 두 값을 운용 요구조건과 비교한다.

## 자원

- 빌더 파일: [representative-scenario.afb](attack-flow/representative-scenario.afb). [Attack Flow Builder](https://center-for-threat-informed-defense.github.io/attack-flow/ui/)의 File › Open File로 연다.
- STIX 묶음: [representative-scenario.stix.json](attack-flow/representative-scenario.stix.json). 빌더의 File › Export STIX File로 내보낸 Attack Flow STIX 2.1 묶음이다.
- 그림: [밝은 바탕](attack-flow/representative-scenario.png), [어두운 바탕](attack-flow/representative-scenario-dark.png). 빌더의 File › Save as Image로 내보냈다.
- 생성 스크립트: [`tools/attack_flow/representative_scenario.py`](../../tools/attack_flow/representative_scenario.py). 행위의 이름과 설명을 시나리오 문서의 제목과 한 줄 요약에서 읽어 빌더 파일을 만든다.

## 수정

1. 빌더에서 `representative-scenario.afb`를 열어 수정하고 File › Save로 저장한다.
2. 저장한 파일을 같은 이름으로 `docs/wiki/attack-flow/`에 둔다. 콘솔을 새로 고치면 시나리오 탭이 수정한 파일을 읽는다.
3. 그림과 STIX 묶음은 빌더의 메뉴로 다시 내보낸다.

생성 스크립트를 다시 실행하면 빌더에서 수정한 내용이 덮인다.

## 한계

- SPARTA 번호는 빌더의 전술·기법 칸에 글자로 적었다. 빌더가 제공하는 ATT&CK 목록과는 연결되지 않는다.
- 대조 지점 A와 임무 영향 평가는 빌더의 detection 상자다. Attack Flow 언어의 기본 객체(action, condition, operator, asset)가 아니며 STIX 묶음에는 `x-detection`으로 내보내진다.
- 측정값은 망 트윈과 분리한 NOS3 시험의 기록이다([데이터 조작](Data-Manipulation.md), [자원 경합](Resource-Contention.md)). 이 저장소의 실행 환경에서 관측한 값이 아니다.
- 상자 사이의 연결은 시나리오 문서의 내용을 정리한 것이다. 실행 기록에서 자동으로 만든 것이 아니다.

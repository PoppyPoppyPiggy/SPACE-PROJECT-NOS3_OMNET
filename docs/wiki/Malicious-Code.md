# Malicious code
*This page is available in Korean only.*

*탑재 소프트웨어에 조건부 동작을 추가하고, 그 코드가 비행 프로세스에서 실행됐는지 확인한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 실행 > 악성 코드

## 설명

위성에서 실행되는 코드에 조건부 동작을 추가한다. ADCS 후보는 과학모드에서 자세값을 변경하고, ATTACK·TRIGGER는 위치 조건에서 HK 버스트를 시작한다. 이 문서는 두 시나리오의 코드 실행 단계를 묶어 설명하며, 상세 절차는 [자세값 변경](Attitude-Spoofing.md)과 [텔레메트리 플러딩](Telemetry-Flooding.md)에 있다.

로더 취약점이나 프로세스 메모리 주입은 시험하지 않았다. SPARTA [EX-0010](https://sparta.aerospace.org/technique/EX-0010/)(Malicious Code)에 대응한다.

## 자원

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경
- 도구: cFE ES, `onboard_activation/build.py`, `closed_loop/run.py`, `run_tm_file.py`
- 증거 파일(`research` 브랜치): `evidence/adcs/loaded.json`, `evidence/telemetry/onboard_trigger.jsonl`, `evidence/telemetry/attack_load_stats.jsonl`
- SPARTA 기법: [EX-0010](https://sparta.aerospace.org/technique/EX-0010/) Malicious Code

---

## 풀이

### 1단계. 모듈 준비

정상본과 후보를 별도로 빌드한다. 변경 파일과 빌드 명령은 [ADCS 후보 준비](ADCS-Candidate-Preparation.md)와 [텔레메트리 후보 준비](Telemetry-Candidate-Preparation.md)에 있다. 빌드가 완료됐다고 해서 비행 프로세스에서 실행된 것은 아니다.

---

### 2단계. 모듈 적재

부분 시험 실행기는 모듈을 격리된 실행 디렉터리에 복사하고 cFE 시작 스크립트에 등록한다. 기존 CFDP 업링크 시험과 이번 부분 시험의 최초 적재는 경로가 다르다.

---

### 3단계. 실행 확인

- ADCS: `loaded.json`·maps 기록과 과학모드 게이트 로그로 확인한다.
- 텔레메트리: TRIGGER 로그와 `first_burst` 로그로 확인한다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#malicious-code)에 있다.

# Software supply chain
*This page is available in Korean only.*

*개발·릴리스 권한을 보유했다는 전제에서 변경 모듈이 탑재되는 경로와 시험 범위를 구분한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 초기 접근 > 소프트웨어 공급망

## 설명

변경 가능한 개발·릴리스 작업 공간과 모듈 탑재 권한을 보유했다는 전제에서 시작한다. 권한의 획득 방법은 다루지 않고, 세 경계에서 시험 범위를 구분한다. 이번 반복 시험에서 계정 탈취나 인증 우회는 수행하지 않았다.

SPARTA 초기 접근 전술(ST0003)에 해당하며, 변경 후보의 배포 모델은 [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/)(Compromise Supply Chain: Software Supply Chain)에 대응한다.

## 자원

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경
- 전제: ADCS 시험은 개발·릴리스 권한을 이미 보유한 상태에서, 텔레메트리 시험은 ATTACK·TRIGGER가 사전 탑재된 상태에서 시작한다. 연구자가 부여한 환경 조건이다
- 관련 도구: `run_adcs_cfdp_update.sh`, `run_adcs_mission_demo.py`
- 증거: 송신·수신 파일의 해시값, CFDP 보고서, 프로세스 maps
- SPARTA 기법: [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) Compromise Supply Chain: Software Supply Chain

---

## 풀이

### 1단계. 호스트 셸과 웹 셸의 구분

호스트의 프로젝트 셸은 소스를 읽고 빌드한다. 웹 콘솔의 `jn-mcs` 셸은 기존의 정상 관제 경로로 명령을 송신한다. 두 셸의 접근 권한은 같지 않다. `atk-it`에서 개발 파일을 변경했다는 증거는 없다.

---

### 2단계. 이번 반복 시험의 적재 경로

ADCS와 텔레메트리 시험기는 모듈을 격리된 실행 디렉터리에 복사하고 cFE 시작 스크립트로 적재한다. 이번 14회씩 측정의 최초 적재는 무선 CFDP 업링크가 아니다.

---

### 3단계. 별도의 통합 업링크 도구

`run_adcs_cfdp_update.sh`와 `run_adcs_mission_demo.py`에는 COSMOS CFDP Class 2 → 통신 경로 → 수신 파일 → ES reload 흐름이 있다. 과거의 업링크 기록과 이번 정량 결과는 별도 실행이다.

---

### 4단계. 증거 확인

송신·수신 파일의 해시값, CFDP 보고서, 프로세스 maps를 확인한다. 계정 획득 로그나 외부 침입 증거는 없다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#software-supply-chain)에 있다.

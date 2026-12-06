# Telemetry module preparation
*This page is available in Korean only.*

*탑재 부하 모듈과 트리거, 출력 제한 오버레이를 정상 조건과 구분해 빌드한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 자원 개발 > 텔레메트리 후보 준비

## 설명

텔레메트리 시험에 사용할 탑재 모듈을 정상 조건과 구분해 별도로 빌드한다. 대상은 부하를 발생시키는 ATTACK 앱, 위치 조건으로 부하를 시작하는 TRIGGER 앱, MID별 출력 제한을 적용한 TO다. 대응 적용 여부는 시험 시작 전에 정한다.

외부에서 공격 도구를 구매하거나 인프라를 확보하지 않았다. SPARTA 자원 개발 전술(ST0002)의 [RD-0003.01](https://sparta.aerospace.org/technique/RD-0003/01/)(Obtain Cyber Capabilities: Exploit/Payload)에 해당한다.

## 자원

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경
- 전제: NOS3 소스와 기존 빌드, Docker 이미지
- 도구: GCC/CMake, Python, Bash
- 증거: `build.log`, `manifest.json` 또는 `SHA256SUMS`, 후보 모듈, 실행 디렉터리의 `loaded.json`·maps 기록

---

## 풀이

### 1단계. 부하 모듈 준비

ATTACK 앱의 부하 시작·중지 명령과 HK 버스트 구현을 준비한다.

---

### 2단계. 트리거 준비

TRIGGER 앱이 NAV에서 앙각을 계산하고 SB로 부하 명령을 송신하게 한다.

---

### 3단계. 출력 제한 오버레이

TO에 MID별 출력 제한 오버레이를 추가한다.

---

### 4단계. 빌드

```bash
bash live_ot/scenarios/telemetry_delay/build_attack_update.sh live_ot/results/attack-research-build
python3 live_ot/scenarios/defense/build_to.py live_ot/results/to-research-build
```

이 명령은 새 빌드 절차다. 반복 시험 실행기는 별도의 고정 빌드 경로를 참조한다.

---

### 5단계. 기록

실행 모듈의 해시값, 설정값, 실제 발생량을 함께 기록한다. 해시값은 파일의 동일성만 보증한다. 승인·서명·안전성은 별도로 확인한다.

실행 절차는 [텔레메트리 플러딩](Telemetry-Flooding.md)에 있다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#telemetry-module-preparation)에 있다.

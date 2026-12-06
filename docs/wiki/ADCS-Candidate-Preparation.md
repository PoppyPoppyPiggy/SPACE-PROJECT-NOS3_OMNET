# ADCS module preparation
*This page is available in Korean only.*

*정상본과 구분되는 ADCS 변경 후보 모듈을 편향 크기별로 빌드한다.*

[위키](Home.md) > [공격 시나리오](Attack-Scenarios.md) > 자원 개발 > ADCS 후보 준비

## 설명

ADCS 변경 후보를 정상 조건과 구분해 별도로 빌드한다. 0° 정상본과 5°·15°·30° 후보를 서로 다른 모듈로 빌드하고, 빌드한 파일과 실행 시 적재한 파일이 같은지 해시값으로 대조한다.

외부에서 공격 도구를 구매하거나 인프라를 확보하지 않았다. SPARTA 자원 개발 전술(ST0002)의 [RD-0003.01](https://sparta.aerospace.org/technique/RD-0003/01/)(Obtain Cyber Capabilities: Exploit/Payload)에 해당한다. 기능 변경의 대응 기법과 빌드 행위의 구분은 [SPARTA·ATT&CK 대응](Technique-Mapping.md)에 있다.

## 자원

- 수행 환경: [시스템 구조](System-Architecture.md#flight-software-test-environment)의 비행 소프트웨어 시험 환경
- 전제: NOS3 소스와 기존 빌드, Docker 이미지
- 도구: GCC/CMake, Python
- 증거: `build.log`, `manifest.json` 또는 `SHA256SUMS`, 후보 모듈, 실행 디렉터리의 `loaded.json`·maps 기록

---

## 풀이

### 1단계. 편향 정의 적용

`generic_adcs`의 자세 변환 함수에 Z축 편향 정의를 적용한다. 변경 코드와 후보의 동작은 [자세값 변경](Attitude-Spoofing.md)에 있다.

---

### 2단계. 오버레이 구성

`build.py`가 MGR 과학모드 게이트와 감시용 발행 경로를 소스 오버레이로 추가한다.

---

### 3단계. 후보 빌드

0° 정상본과 5°·15°·30° 후보를 각각 다른 `.so`로 빌드한다.

```bash
python3 live_ot/scenarios/onboard_activation/build.py live_ot/results/onboard-activation-build8
```

출력 디렉터리가 없는 경로를 지정해 기존 측정 산출물을 덮어쓰지 않게 한다.

---

### 4단계. 해시값 대조

빌드 manifest의 해시값과 실행 시 적재한 파일의 해시값을 대조한다. 해시값은 파일의 동일성만 보증한다. 승인·서명·안전성은 별도로 확인한다.

---

이 시나리오의 운용 관측, 대조 지점, 근거는 [시나리오별 영향](Impact-By-Scenario.md#adcs-module-preparation)에 있다.

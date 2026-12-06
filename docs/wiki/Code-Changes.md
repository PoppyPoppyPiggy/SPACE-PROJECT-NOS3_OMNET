# Code changes
*This page is available in Korean only.*

[위키](Home.md) > 코드 변경·검증

비행 소프트웨어 시나리오에서 변경한 코드의 범위, 외부 NOS3 변경, 병합 순서, 검증 구조를 정리한다.

## 변경 범위

기준은 테스트베드 저장소의 `3040a04`, 작업 브랜치는 `research`다. 아래 명령은 그 브랜치에서 실행한다.

```bash
git diff --stat 3040a04..research
git diff 3040a04..research -- live_ot/scenarios console tests/live
```

| 경로 | 역할 |
|---|---|
| `live_ot/scenarios/onboard_activation/` | MGR 과학모드 게이트, NAV 탑재 트리거, 모듈 빌드 |
| `live_ot/scenarios/defense/` | 자세 잔차 감시·정상본 전환, TO 제한, 파일 재조립 |
| `live_ot/scenarios/closed_loop/` | 실제 cFS/NOS3/42 실행·동기 관측·지표·결과표 |
| `live_ot/scenarios/star_tracker/` | 센서 관측·후보 생성·검증 도구 |
| `live_ot/scenarios/telemetry_delay/` | ATTACK 모듈 빌드 |
| `live_ot/scripts/`, `live_ot/nos3/nos3.sh` | 시험 실행·업링크·명령 어댑터 |
| `console/` | 기존 웹 시나리오 표시와 운용 경로 수정 |
| `tests/live/` | 지표 계산·명령·정책 회귀검증 |
| `research/external/` | 저장소 외부 NOS3 변경 패치·소스 스냅샷 |

## 외부 NOS3 변경

`research/external/manifest.json`에 외부 기준 커밋과 파일 해시값을 기록했다. `generic_adcs` 패치의 기준은 외부 저장소의 HEAD이며 테스트베드의 `3040a04`와 다르다. 패치에는 기존 작업 트리의 수정 전체가 포함된다. 연구용 편향 함수 외에 앱의 기존 변경도 diff에 나타난다.

```bash
git -C /home/nos3/nos3/components/generic_adcs apply --check /home/nos3/SPACE-PROJECT-NOS3_OMNET/research/external/generic_adcs.patch
```

현재 VM에는 변경이 이미 적용돼 있다. 이 명령의 적용 대상은 변경 전의 기준 버전이다.

ATTACK은 로컬 submodule의 Git 메타데이터가 유효하지 않아 이전 커밋과의 diff를 생성하지 못했다. `attack/`에 현재 소스와 LICENSE를 보존하고, 기준이 확정되지 않았다는 사실을 manifest에 기록했다.

## 병합 순서

1. 외부 `generic_adcs`의 편향 정의·구현과 ATTACK의 명령·텔레메트리 구조를 일치시킨다.
2. `onboard_activation`과 `defense`의 빌더가 해당 소스에 오버레이를 적용한다. 생성된 `.so`를 소스 패치 대신 사용하지 않는다.
3. 실행기와 `tests/live`를 함께 병합한다. NOS3 이미지, 기존 빌드, 42 객체, 실행 설정은 외부 전제다.
4. 웹 파일은 같은 기준에서 Git으로 병합한다. 시나리오 시험 코드와 UI 변경은 별도 커밋으로 분리한다.

원본 실행 결과 디렉터리는 덮어쓰지 않는다. `matrix.py`는 고정 출력 디렉터리가 이미 있으면 중단한다. 반복 시험을 새로 수행하려면 실행마다 별도의 출력 경로를 지정한다.

## 저장소에 포함하지 않는 것

관리자 권한 위임 설치 스크립트, sudoers 설정, 대화 기록, 이전 전달용 보고서 생성기는 배포 범위에서 제외한다. 네트워크 구성에는 기존 프로젝트의 생성된 `net-up.sh`와 일반 권한 정책을 사용한다.

## 검증 구조

대상은 NOS3의 cFS 기반 자세제어 비행 소프트웨어와 텔레메트리 출력 경로다. V 모델은 개발 산출물과 대응 시험의 구조이며, IV&V는 검증·확인 활동과 그 독립성에 관한 관점이다. 연구자가 구현과 시험을 함께 수행했으므로 조직적으로 독립된 IV&V 인증을 받았다고 표현하지 않는다.

| 구분 | 내용 | 증거 | 남은 범위 |
| --- | --- | --- | --- |
| 단위 검증 | 쿼터니언 잔차, 과학모드 조건, 파일 중복 제거, 지표 산술 | `tests/live`와 C 정책 시험 | 임무에서 공인한 임계값이 아니다 |
| DT&E 성격의 부분 통합 | 실제 cFS·센서·구동기·42, CF·SB·TO 연결 | 시나리오별 14회 결과 | 지상망과 무선망 전체는 제외했다 |
| OT&E 성격의 운용 시나리오 | 과학모드와 지상국 접근 시의 발동 모델 | MGR/SC 실행 로그, 통제 NAV 트리거 | 실제 궤도와 업링크부터 이어지는 연속 실행이 필요하다 |

NASA-STD-8739.8B의 조항은 원문 대조 자료(`research` 브랜치 `IVV-reference-mapping.md`)에 쪽수·링크와 함께 있다. 아래 표는 이번 결과의 산출물을 조항에 연결한 것이다. 표준의 직접 인용이나 인증 판정이 아니다.

| 기존 참조 조항 | 이번 구체화 |
|---|---|
| §4.4.2.39 | 기준 커밋, 외부 소스 패치, 후보 해시값으로 변경 식별 |
| §4.4.2.40 | 실 센서 폐루프와 통제 NAV 파일 시험의 환경·범위 구분 |
| §4.4.2.41 | 소스 manifest → 적재 모듈 → 트리거 로그 → Sc.csv/UDP → 결과 CSV 연결 |
| §4.4.2.42–43 | 300초/60초 관측, 편향·부하·대응 조건, 지표 산식과 실제 결과 분리 |
| §4.4.2.47 | 업링크 후보 식별·적재 경로는 별도 기존 도구이며 이번 부분시험은 대체 증거가 아님 |

5°와 60초 유지, 탐지 잔차 1°와 10초, MID별 50 msg/s는 연구 설정이다. 임무 요구로 승인된 합격 기준이나 NASA가 지정한 수치가 아니다.

## 참고

- [Damn Vulnerable Drone — Attack Scenarios](https://github.com/nicholasaleks/Damn-Vulnerable-Drone/wiki/Attack-Scenarios): 전술별 색인과 시나리오 문서 구성(Description, Resources, Solution Guide)의 참조다. 드론의 코드와 결과는 사용하지 않았다.
- [SPARTA 기법 목록](https://sparta.aerospace.org/): 기법 명칭과 단계별 대응의 근거다.
- NASA-STD-8739.8B: 검증 활동의 참조 원문이다(`research` 브랜치 `references/`).
- 원시 증거: `research` 브랜치 `evidence/manifest.json`에 본문 로그의 원본 경로와 SHA-256 해시값이 있다.

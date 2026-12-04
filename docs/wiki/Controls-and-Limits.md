# 보안 통제와 한계

[위키](Home.md) > 보안 통제와 한계

망 트윈의 방화벽 정책, SPARTA 대응책과 대조한 결과, 테스트베드가 다루지 않는 범위를 참고 자료로 정리한다. [공격 시나리오](Attack-Scenarios.md)는 보안 통제의 차단 여부를 다루지 않는다.

## 시나리오와의 관계

- 운용 경로 시나리오는 정상 운용에 허용된 연결로 수행한다. 방화벽은 주소와 포트만 검사하므로 이 시나리오의 연결을 정상 운용과 구별하지 않는다.
- 공격자 호스트에서 시작하는 기관 간 연결은 현재 정책에서 DT&E 클러스터 경계 방화벽이 폐기한다. 이 경로는 시나리오로 다루지 않으며, 이 문서의 막아야 할 경로 표로만 남긴다.
- 통제와 시나리오의 연결은 이후 작업이다. 대상은 통제를 적용한 실행과 적용하지 않은 실행의 비교, 링크 보안(SDLS 인증·암호화)의 적용이다.

## 원칙 다섯 가지

막아야 할 경로마다 차단 근거인 원칙 번호가 있다(explain.yaml `principles`, `flows.<ID>.p`).

| 번호 | 이름 | 내용 |
| --- | --- | --- |
| 1 | 승인 우회 금지 | 개발 → 제조·시험 → 개발 승인 → 운용의 순서를 건너뛰는 연결을 차단한다 |
| 2 | DMZ 우회 금지 | 기관 간 전달은 DMZ를 경유한다. 외부나 DMZ는 내부로 연결을 시작할 수 없고(내부 서버가 DMZ에서 가져온다), 내부도 다른 기관으로 직접 연결하지 않는다 |
| 3 | IT → OT 침투 금지 | 업무망·운영 관리망(L4~L3)에서 감시·제어 장비(L2~L1)로 연결을 시작할 수 없다. 제어기가 외부로 나가는 연결도 차단한다 |
| 4 | 위성 명령은 보안 장치를 거친다 | 임무관제(MCS)는 위성에 직접 송신하지 않고, COSMOS는 CryptoLib을 우회하지 않는다 |
| 5 | 침해된 내부 호스트 가정 | 개발기관 업무망 PC(업무 요청 단말·공격자 호스트)가 침해됐다고 가정하고, 이 PC에서 다른 기관 DMZ로 가는 직접 연결을 차단한다 |

## 관로 규칙

- 정책은 기본 차단이다. 관로 규칙에 정의한 연결만 허용한다. 규칙은 연결을 시작하는 방향 기준이며, 응답 트래픽은 상태 기반 방화벽이 통과시킨다.
- DT&E 클러스터 업무망에서 외부로 나가는 관로 `dj-c-ent-wan`은 개발 업무 서버가 두 DMZ 중계(시험 DMZ 중계, 릴리스 DMZ 중계)로 시작하는 TCP 443만 허용한다.
- 공격자 호스트와 업무 요청 단말은 어느 관로 규칙에도 출발지로 정의돼 있지 않다. 이 둘이 시작하는 기관 간 연결은 모두 DT&E 클러스터 경계 방화벽에서 폐기된다.
- OT&E 클러스터와 임무 운용의 DMZ 방화벽에는 운영 관리망과 기업망 사이 관로가 없다. 운영 관리망은 DMZ로 나가는 연결만 허용한다(DMZ pull 방식).
- 시험 장비로 가는 관로 `gn-c-sup-ctl`은 위성 시험 관제(CCS) → 시험장비(EGSE)와 시설 SCADA → 열진공 챔버 PLC만 허용한다.
- 지상국 장비로 가는 관로 `jn-c-sup-ctl`은 위성 임무관제(MCS) → 지상국 전단처리기(FEP), 비행역학(FDS) → 안테나 제어기(ACU), COSMOS → CryptoLib만 허용한다.
- 우주 구간으로 가는 관로 `jn-c-ctl-space`(지상국 안테나·RF)는 FEP와 CryptoLib에서 시작하는 UDP 8010만 허용한다. 위성에 도달하는 경로는 이 둘뿐이다.
- 한 관로에서 차단에 실패해도 이후 경로의 관로가 남는다. 예를 들어 OT&E 클러스터 경계 방화벽의 `gn-c-wan-ent`는 외부에서 들어오는 연결 가운데 개발 업무 서버 → 시험 DMZ 중계(TCP 443)만 허용한다.

## 막아야 할 경로 19개

망 트윈의 정책 흐름 47개 가운데 기대값이 차단인 19개다. '최초 차단 방화벽'은 그 경로가 처음 통과해야 하는 관로를 통제하는 방화벽이다. SPARTA 열은 [`sot/ot_target/explain.yaml`](../../sot/ot_target/explain.yaml)의 `sparta`이며 웹 콘솔과 Qtenv가 같은 원천을 읽는다.

| 경로 | 출발 → 도착 | 포트 | 공급망 단계 | 원칙 | SPARTA | 최초 차단 방화벽 · 관로 |
| --- | --- | --- | --- | --- | --- | --- |
| N1 | 개발 업무 서버 → 시험 업무 서버 | TCP 443 | 시험 입고(개발 → 제조) | 2 DMZ 우회 금지 | [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N2 | 시험 업무 서버 → 개발 파일 저장소 | TCP 443 | 시험 입고(개발 → 제조) | 2 DMZ 우회 금지 | [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | OT&E 클러스터 DMZ 방화벽 · 운영 관리망과 기업망 사이 관로 없음 |
| N3 | 개발 업무 서버 → 시험 파일 저장소 | TCP 443 | 지상 시험(P1) | 1 승인 우회 금지 | [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/), [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N4 | 운용 업무 서버 → 개발 업무 서버 | TCP 443 | 배포(개발 → 운용) | 2 DMZ 우회 금지 | [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/) | 임무 운용 DMZ 방화벽 · 운영 관리망과 기업망 사이 관로 없음 |
| N5 | 업무 요청 단말 → 시험 DMZ 중계 | TCP 443 | 시험 입고(개발 → 제조) | 5 침해된 내부 호스트 가정 | [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N6 | 시험 DMZ 중계 → 위성 시험 관제(CCS) | TCP 443 | 지상 시험(P1) | 1 승인 우회 금지 | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | OT&E 클러스터 DMZ 방화벽 · `gn-c-dmz-ops`에 DMZ → 운영 관리망 규칙 없음 |
| N7 | 시험 업무 서버 → 열진공 챔버 PLC | TCP 502 | 지상 시험(P1) | 3 IT → OT 침투 금지 | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | OT&E 클러스터 제어망 방화벽 · 운영 관리망과 기본 제어망 사이 관로 없음 |
| N8 | 개발 업무 서버 → 지상국 전단처리기(FEP) | TCP 5100 | 위성 운용(P2–P4) | 3 IT → OT 침투 금지 | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N9 | 열진공 챔버 PLC → 개발 업무 서버 | TCP 443 | 지상 시험(P1) | 3 IT → OT 침투 금지 | [PER-0002](https://sparta.aerospace.org/technique/PER-0002/) | OT&E 클러스터 제어망 방화벽 · 기본 제어망과 운영 관리망 사이 관로 없음 |
| N10 | 시험 DMZ 중계 → 시험 업무 서버 | TCP 443 | 시험 입고(개발 → 제조) | 2 DMZ 우회 금지 | [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | OT&E 클러스터 DMZ 방화벽 · `gn-c-dmz-ops`에 DMZ → 운영 관리망 규칙 없음 |
| N11 | 위성 임무관제(MCS) → 위성 본체(OBC) | UDP 8010 | 위성 운용(P2–P4) | 4 위성 명령은 보안 장치를 거친다 | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | 임무 운용 제어망 방화벽 · `jn-c-sup-ctl`에 허용 규칙 없음 |
| N12 | NOS3 지상 SW(COSMOS) → NOS3 위성 무선(radio-sim) | UDP 8010 | 위성 운용(P2–P4) | 4 위성 명령은 보안 장치를 거친다 | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/), [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | 임무 운용 제어망 방화벽 · `jn-c-sup-ctl`에 허용 규칙 없음 |
| N13 | 개발 업무 서버 → 위성 시험장비 EGSE | TCP 5001 | 지상 시험(P1) | 1 승인 우회 금지 | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N14 | 시험 업무 서버 → 릴리스 DMZ 중계 | TCP 443 | 배포(개발 → 운용) | 1 승인 우회 금지 | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | OT&E 클러스터 DMZ 방화벽 · 운영 관리망과 기업망 사이 관로 없음 |
| N15 | 공격자(IT망 침해 호스트) → 시험 DMZ 중계 | TCP 443 | 시험 입고(개발 → 제조) | 5 침해된 내부 호스트 가정 | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/), [EX-0014](https://sparta.aerospace.org/technique/EX-0014/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N16 | 공격자(IT망 침해 호스트) → 릴리스 DMZ 중계 | TCP 443 | 배포(개발 → 운용) | 5 침해된 내부 호스트 가정 | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N17 | 공격자(IT망 침해 호스트) → NOS3 지상 SW(COSMOS) | TCP 7701 | 위성 운용(P2–P4) | 3 IT → OT 침투 금지 | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N18 | 공격자(IT망 침해 호스트) → 지상국 전단처리기(FEP) | TCP 5100 | 위성 운용(P2–P4) | 4 위성 명령은 보안 장치를 거친다 | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/), [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |
| N19 | 공격자(IT망 침해 호스트) → 열진공 챔버 PLC | TCP 502 | 지상 시험(P1) | 3 IT → OT 침투 금지 | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/), [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/) | DT&E 클러스터 경계 방화벽 · `dj-c-ent-wan`에 허용 규칙 없음 |

- 출발지가 공격자 호스트인 경로는 N15–N19다. N1–N14는 출발지가 공격자 호스트가 아니다.
- 기법 두 개가 대응된 경로는 다섯 개다: N3, N12, N15, N18, N19.
- 정상 운용 연결 28개에는 기법을 대응시키지 않았다. 정상 운용에 필요한 연결이기 때문이다.
- 공급망 단계 가운데 개발과 우주 링크에는 막아야 할 경로가 없다.
- 2026-11-18, 2026-11-19, 2026-11-25 세 실행의 차단 기록에서 19개 경로가 모두 표의 방화벽에 사유 '허용 규칙 없음'으로 기록된 것을 확인했다(2026-11-25). 실행 폴더는 저장소에 포함하지 않는다.

## 확인 방법

현재 정책의 차단은 콘솔에서 확인한다. 이 절차는 시나리오가 아니다.

| 방법 | 위치 | 확인되는 것 |
| --- | --- | --- |
| 공격자 호스트 셸 | 셸 탭의 `공격자 호스트` | 출발지가 공격자 호스트인 다섯 경로의 연결 결과 |
| 흐름 프로브 | 시나리오 탭 망 정책 표의 [보내 보기] | 출발지가 다른 경로를 포함한 19개 경로의 연결 결과 |
| 차단 기록 | 패킷 탭과 실행 폴더의 방화벽별 차단 기록 | 폐기한 방화벽, 사유, 시각 |
| 자동 수행 | [`scenarios/README.md`](../../scenarios/README.md)의 SC1, SC2 | 공격자 호스트 경로의 단계별 결과 |

## SPARTA 대응책 대조

원문 기법 페이지의 대응책 표를 테스트베드의 통제와 대조했다(2026-11-25 확인). 판단 기준은 다음과 같다.

- **있음**: 테스트베드가 그 통제를 갖추고 막아야 할 경로의 결과로 확인한다.
- **일부**: 유사한 통제가 있으나 대응책의 범위보다 좁다.
- **없음**: 테스트베드가 다루지 않는다.
- **설계안**: 설계 문서에만 있고 구현 전이다.

| 기법 | 대응책 | 판단 | 이 테스트베드 |
| --- | --- | --- | --- |
| [REC-0003](https://sparta.aerospace.org/technique/REC-0003/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | 일부 | 지상망을 기관·Purdue 수준별 구역으로 나누었으나, 같은 구역 안의 정찰은 차단하지 않는다. |
| [REC-0003](https://sparta.aerospace.org/technique/REC-0003/) | [CM0002](https://sparta.aerospace.org/countermeasures/CM0002) COMSEC | 없음 | CryptoLib이 NOS3 명령 경로에 있으나 기본 보안 연계(인증·암호화 미적용)로 동작한다. |
| [REC-0003](https://sparta.aerospace.org/technique/REC-0003/) | [CM0001](https://sparta.aerospace.org/countermeasures/CM0001) Protect Sensitive Information | 없음 | 문서·설계 자료의 보호는 다루지 않는다. |
| [REC-0008.04](https://sparta.aerospace.org/technique/REC-0008/04/) | [CM0001](https://sparta.aerospace.org/countermeasures/CM0001) Protect Sensitive Information | 없음 | 문서·계약 등 공급망 정보의 보호는 다루지 않는다. |
| [REC-0008.04](https://sparta.aerospace.org/technique/REC-0008/04/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | 일부 | 기관 간 연결을 DMZ까지로 제한했으나, 이 기법을 직접 시험하는 흐름은 없다. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | 있음 | 지상국을 관제망·기본 제어망·우주 구간으로 나눈 구역과 관로이며, 막아야 할 경로 5개로 확인한다. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0002](https://sparta.aerospace.org/countermeasures/CM0002) COMSEC | 일부 | CryptoLib이 NOS3 명령 경로에 있고 그 경로만 허용되나, 기본 보안 연계(인증·암호화 미적용)로 동작한다. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0033](https://sparta.aerospace.org/countermeasures/CM0033) Relay Protection | 없음 | 명령 인증이 없어 재전송을 식별하지 못한다. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0034](https://sparta.aerospace.org/countermeasures/CM0034) Monitor Critical Telemetry Points | 없음 | 위성 상태(명령 거부, 모드 변화)를 아직 측정하지 않는다. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0032](https://sparta.aerospace.org/countermeasures/CM0032) On-board Intrusion Detection & Prevention | 없음 | 탐지는 우회 공격 대응 단계 3의 범위다(계획). |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0052](https://sparta.aerospace.org/countermeasures/CM0052) Insider Threat Protection | 일부 | 원칙 5가 침해된 내부 호스트를 가정하나, 임무관제의 내부자는 다루지 않는다. |
| [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | [CM0038](https://sparta.aerospace.org/countermeasures/CM0038) Segmentation | 있음 | 원문이 요구하는 미허용 흐름의 기본 차단을 관로로 구현했으며, 막아야 할 경로 4개로 확인한다. |
| [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | [CM0039](https://sparta.aerospace.org/countermeasures/CM0039) Least Privilege | 일부 | 관로 규칙을 호스트·포트 단위로 제한했으나, 원문이 포함하는 프로세스·계정 권한은 다루지 않는다. |
| [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | 있음 | 기관마다 경계·DMZ 방화벽을 두었다. |
| [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | [CM0022](https://sparta.aerospace.org/countermeasures/CM0022) Criticality Analysis | 없음 | 다루지 않는다. |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | 있음 | 시험장 OT를 업무망과 분리한 구역·관로이며, 막아야 할 경로 6개로 확인한다. |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0037](https://sparta.aerospace.org/countermeasures/CM0037) Disable Physical Ports | 설계안 | 설계 05는 시험 케이블을 P1에서만 연결하고 P2–P4에서는 분리하며, 시험 케이블 연결점을 EGSE와 1:1로 연결한다(§7.4, §12). |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0028](https://sparta.aerospace.org/countermeasures/CM0028) Tamper Protection | 없음 | 수신한 파일과 등록한 파일의 해시값을 대조하는 절차가 아직 없다. |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0052](https://sparta.aerospace.org/countermeasures/CM0052) Insider Threat Protection | 일부 | 원칙 5가 침해된 내부 호스트를 가정해 그 호스트의 다른 기관 접근을 차단하나, 인적·절차적 통제는 다루지 않는다. |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0004](https://sparta.aerospace.org/countermeasures/CM0004) Development Environment Security | 없음 | DT&E 클러스터 업무망은 한 구역이며, 공격자 호스트와 개발 파일 저장소가 같은 구역에 있다. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0031](https://sparta.aerospace.org/countermeasures/CM0031) Authentication | 없음 | 원문은 명령의 암호 인증을 요구하나, CryptoLib은 기본 보안 연계(인증·암호화 미적용)로 동작한다. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0033](https://sparta.aerospace.org/countermeasures/CM0033) Relay Protection | 없음 | 원문은 순서 번호 등의 재사용 방지를 요구하나, 인증이 없어 재전송을 식별하지 못한다. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0002](https://sparta.aerospace.org/countermeasures/CM0002) COMSEC | 일부 | CryptoLib이 명령 경로에 있고 그 경로만 허용되나, 인증·암호화 설정은 꺼져 있다. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0034](https://sparta.aerospace.org/countermeasures/CM0034) Monitor Critical Telemetry Points | 없음 | 원문은 수락한 명령과 거부한 명령을 텔레메트리로 감시하라고 하나, 위성 상태(명령 거부, 모드 변화)는 아직 측정하지 않는다. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0032](https://sparta.aerospace.org/countermeasures/CM0032) On-board Intrusion Detection & Prevention | 없음 | 탐지는 우회 공격 대응 단계 3의 범위다(계획). |
| [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | 있음 | 운용기관 내부에서 외부로 나가는 관로를 두지 않았으며, N4로 확인한다. |
| [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/) | [CM0004](https://sparta.aerospace.org/countermeasures/CM0004) Development Environment Security | 없음 | DT&E 클러스터 업무망은 한 구역이며, 개발 환경 내부의 보호는 다루지 않는다. |
| [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/) | [CM0001](https://sparta.aerospace.org/countermeasures/CM0001) Protect Sensitive Information | 없음 | 자료의 분류와 보호는 다루지 않는다. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0038](https://sparta.aerospace.org/countermeasures/CM0038) Segmentation | 있음 | 허용하지 않은 흐름은 기본 차단이고 운영 관리망과 기업망 사이에 관로가 없으며, N2로 확인한다. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0039](https://sparta.aerospace.org/countermeasures/CM0039) Least Privilege | 일부 | 운영 관리망에서 DMZ로 가는 연결은 시험 업무 서버의 TCP 443만 허용하나, 프로세스·계정 권한은 다루지 않는다. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | 있음 | 기관마다 경계·DMZ 방화벽을 두었다. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0052](https://sparta.aerospace.org/countermeasures/CM0052) Insider Threat Protection | 없음 | 협력기관 내부의 내부자는 다루지 않는다. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0001](https://sparta.aerospace.org/countermeasures/CM0001) Protect Sensitive Information | 없음 | 자료의 분류와 보호는 다루지 않는다. |

표에 없는 기법은 다음과 같다.

- [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/): 원문의 대응책 18개는 모두 소프트웨어 내용, 개발 과정, 관리에 관한 것이다(예: CM0021 Software Digital Signature, CM0023 Configuration Management, CM0004 Development Environment Security). 이 테스트베드는 그 가운데 어느 것도 시험하지 않는다. 테스트베드의 통제(구역, 관로, DMZ pull 방식)는 이 목록에 없는 망 수준 통제다.
- [PER-0002](https://sparta.aerospace.org/technique/PER-0002/): 원문의 대응책 26개는 개발, 공급망, 위성 탑재 영역에 관한 것이다(예: CM0043 Backdoor Commands, CM0032 On-board Intrusion Detection & Prevention, CM0021 Software Digital Signature). 이 테스트베드는 그 가운데 어느 것도 시험하지 않는다. 제어기의 외부 연결 차단은 이 목록에 없는 망 수준 통제다.
- [EX-0014](https://sparta.aerospace.org/technique/EX-0014/): 원문의 대응책 7개는 모두 위성과 링크에 관한 것이다. 테스트베드가 적용한 통제(관로 차단)는 이 목록에 없어 대조하지 않았다.
- [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/): 폐기된 기법이며 원문 페이지에 대응책이 없다. 대조하려면 새 영향 기법을 먼저 선택해야 한다.

원문에 있으나 대조하지 않은 대응책은 다음과 같다.

- [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/): CM0035, CM0050, CM0053, CM0054, CM0055, CM0070, CM0073
- [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/): CM0029 TRANSEC, CM0036 Session Termination, CM0055 Secure Command Mode(s), CM0073 Traffic Flow Analysis Defense
- [IA-0012](https://sparta.aerospace.org/technique/IA-0012/): CM0023 Configuration Management
- [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/): CM0030 Crypto Key Management, CM0035 Protect Authenticators, CM0053 Physical Security Controls
- [REC-0003](https://sparta.aerospace.org/technique/REC-0003/): CM0029 TRANSEC, CM0030 Crypto Key Management, CM0035 Protect Authenticators

운용 경로 시나리오의 기법([REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/), [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/), [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/), [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/))은 대응책과 대조하지 않았다. 비행 소프트웨어 시나리오의 대응(자세 잔차 감시와 정상본 전환, TO 출력 제한)도 SPARTA 대응책과 대조하지 않았다. 그 설정값은 연구 설정이다([코드 변경·검증](Code-Changes.md)).

## 막아야 할 경로의 기법 확인 기록

- explain.yaml의 기법 번호와 이름은 2026-11-18에 MITRE D3FEND의 SPARTA 재게시본으로 확인하고, 2026-11-25에 sparta.aerospace.org 원문으로 다시 확인했다.
- [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/)(Denial)의 원문 제목은 "[DEPRECATED] Denial"이며 최종 수정일은 2026-08-06이다. explain.yaml과 SC1 시나리오 파일은 아직 [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/)을 사용한다. 대체할 기법은 정하지 않았다.
- [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/)의 원문 제목 끝에는 "(academia, international, etc.)"가 있다. explain.yaml도 원문 제목으로 수정했다.
- [REC-0008.04](https://sparta.aerospace.org/technique/REC-0008/04/)는 explain.yaml에 이름만 정의돼 있다. 대응하는 경로가 없다.
- 출발지가 공격자 호스트인 경로에 대응시킨 ATT&CK for ICS 번호는 T0862(Supply Chain Compromise), T0886(Remote Services), T0855(Unauthorized Command Message), T0864(Transient Cyber Asset), T0836(Modify Parameter)이다.

## 다루지 않는 범위

아래 항목은 테스트베드가 다루지 않는다. 연구에 사용할 때는 이 한계를 함께 밝힌다.

1. **같은 구역 안의 위조.** DT&E 클러스터 업무망은 한 구역이다. 방화벽은 같은 구역 안의 트래픽을 규칙 검사 없이 통과시킨다(`model/src/DtFirewallAcl.cc`). 공격자 호스트 → 개발 파일 저장소 연결은 차단되지 않고 차단 기록도 남지 않는다. 이 패킷은 DT&E 클러스터 경계 방화벽 관측점(`dj_fw.pcap`)에는 기록된다. 파일 해시값(SHA-256)을 대조하면 탐지할 수 있으나 그 대조 절차가 아직 없다.
2. **허용 경로의 악용.** 방화벽은 주소와 포트만 검사한다. 침해된 신뢰 호스트가 허용된 연결로 수행하는 공격은 차단하지 못한다. 운용 경로 시나리오 4개가 이 경우이며, 위성 임무관제(MCS)와 비행역학(FDS)만 다룬다. 개발 업무 서버와 시설 SCADA에서 시작하는 시나리오는 없다([테스트베드 계획](../design/04_testbed_plan.md) §7).
3. **배포본과 요청의 내용.** 업무 서버 8대는 자리표시자다. 배포본과 시험 요청의 위조 여부는 망을 경유하지 않는다. 판정은 연결 수준이다([시나리오 안내](../../scenarios/README.md)).
4. **링크 암호.** CryptoLib은 기본 보안 연계(인증·암호화 미적용)로 동작한다([`console/nos3_link.py`](../../console/nos3_link.py)). SDLS 인증·암호화는 별도 설계로 미뤘다([설계 05](../design/05_mission_phases_and_planes.md) §3). 암호에 관한 주장은 'CryptoLib을 경유하는 경로만 허용된다'는 경로 주장에 한정한다. FEP ↔ 위성 본체(OBC) 구간은 평문이다.
5. **명령 재전송.** 재전송 자체는 재현하지 않는다. 위성의 재전송 명령 수락 여부는 측정하지 않는다.
6. **명령 허용 목록.** COSMOS 명령 중계는 NOOP, 텔레메트리 송신 켜기·재개·일시 중지, 임무 운용 시나리오의 명령(별 추적기 전원·사용, 자세 목표·지향 모드, 파일 하향 전송)만 수락한다. 임무 운용 시나리오의 명령은 위성 상태를 변경하며, 중계가 인자의 범위를 제한한다. 운용 경로 시나리오 4개는 위성 상태를 변경하는 명령을 다루지 않는다. 컨테이너에 직접 접근하는 대역 외 관리 경로는 방화벽 규칙, 관측점, 명령 허용 목록의 적용을 받지 않는다.
7. **우주 링크 공격.** 위성에 송신할 수 있는 장치는 지상국 안테나·RF 하나뿐이다. SPARTA의 링크 공격 기법(예: [DE-0002.02](https://sparta.aerospace.org/technique/DE-0002/02/) Jam Link Signal)에 대응하는 시나리오는 없다. 도청 시나리오의 전파 수신 위치는 관측점의 패킷 기록으로 대신한다.
8. **망 트윈의 위성 내부.** 운용 경로 시나리오는 위성 내부의 코드를 변경하지 않는다. SPARTA의 측면 이동 기법(예: [LM-0002](https://sparta.aerospace.org/technique/LM-0002/) Exploit Lack of Bus Segregation)에 대응하는 시나리오는 없다. 위성 내부의 코드 변경은 비행 소프트웨어 시나리오가 별도 환경에서 다룬다.
9. **같은 상위 기법의 다른 하위 기법.** [IA-0001.01](https://sparta.aerospace.org/technique/IA-0001/01/)(Software Dependencies & Development Tools), [IA-0001.03](https://sparta.aerospace.org/technique/IA-0001/03/)(Hardware Supply Chain), [IA-0007.01](https://sparta.aerospace.org/technique/IA-0007/01/)(Compromise On-Orbit Update), [EX-0001.02](https://sparta.aerospace.org/technique/EX-0001/02/)(Bus Traffic Replay)에 대응하는 시나리오는 없다.
10. **시험 시설의 물리적 영향.** EGSE와 열진공 챔버 PLC는 프로토콜 모의기다. EGSE는 시험 대상 위성과 연결되지 않고 수식으로 생성한 값을 응답한다. 시험 조건 변경의 영향은 측정하지 않는다. Modbus/TCP에는 인증이 없으며, 시험장에 반입되는 장비(일시 접속 자산)는 모델에 없다.
11. **통제 미적용 시와의 비교.** 공격자 호스트는 DT&E 클러스터 업무망 한 곳에만 있으며, 이 호스트에서 시작하는 경로는 모든 시도의 결과가 차단이다. 출발지가 다른 경로는 흐름 프로브로만 확인한다. 통제를 적용하지 않은 실행과의 비교(E4b)는 예정 작업이다.
12. **탐지.** 같은 구역 안의 정찰을 탐지하는 수단이 없다. 침입 탐지(IDS)는 계획만 있다(테스트베드 계획 §2). 망 외부에서 수집하는 정보(공개 자료, 전파 관측, 계약)는 망 트윈에 나타나지 않는다.
13. **운용 단계.** P1–P4는 설계 05의 안이다. 현재 실행은 교신 운용 한 가지뿐이다.
14. **운용 경로 시나리오의 측정.** 운용 경로 시나리오의 관측 항목은 코드와 손 실습 문서에서 확인한 동작이다. 실행 기록에서 측정한 값과 판정 시험의 완료된 기록은 아직 없다(2026-12-02 기준).

비행 소프트웨어 시나리오의 한계는 각 시나리오 문서의 설명과 [코드 변경·검증](Code-Changes.md)에 있다.

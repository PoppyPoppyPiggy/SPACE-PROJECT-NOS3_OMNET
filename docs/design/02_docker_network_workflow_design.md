# 실제 Docker 서비스와 OMNeT++ 네트워크 통합 설계

작성일: 2026-11-09 · 상태: **설계 제안 / 실연동 동작 검증 전**

이 문서는 개발·제조/시험·운용 사이의 실제 파일, 업무 요청, DB 기록이 OMNeT++의 Ethernet/IP 네트워크를 거치도록 만드는 첫 구현의 기준이다. 지금은 설계와 화면 검토만 수행한다. Docker 배치, 호스트 네트워크 변경, 새 시뮬레이션 모델 구현은 수행하지 않았다.

사용자가 결정한 범위는 **처음부터 Docker의 실제 DB·업무 서비스까지 포함**하는 것이다. `01_reference_architecture.md`의 조사 내용은 유지하되, 이 문서는 그 문서의 ‘실연동은 후속 선택 사항’과 ‘먼저 최신 버전으로 이행’이라는 착수 순서를 대체한다. 필요한 기능을 현재 설치 버전의 격리된 빌드에서 먼저 검증하고, 업그레이드는 구체적인 기능·정확성 문제를 근거로 판단한다.

## 1. 완성될 동작과 범위

첫 검수 업무는 다음 한 건이다.

> 개발기관이 버전과 해시가 고정된 시험 입력을 등록한다. 시험기관이 실제 바이트를 받아 검증·저장한 후 정해진 시험 도구를 실행한다. 보고서와 판정을 DB에 저장하고 개발기관에 반환한다. 명시적인 승인 기록이 있는 릴리스만 운용기관이 내려받아 저장·등록한다. 마지막 인수 기록까지 하나의 업무 ID로 추적한다.

이 업무에서 API, 파일 저장, PostgreSQL, TCP/IP 스택은 실제 컨테이너 프로세스다. 스위치, 라우터, 링크, 큐와 전파 지연은 INET 모델이다. Docker 프로세스의 CPU·디스크 처리시간은 WSL에서 실제 소요된 시간이며, OMNeT++가 모델링한 서버 처리시간이라고 부르지 않는다.

| 첫 구현에 포함 | 확장 과제로 분리 |
|---|---|
| 실제 HTTPS 요청·파일 이동·SQL·영속 볼륨 | 실제 기업 Git/CI/PLM/MES 제품 연동 |
| 알려진 JSON 시험 입력과 고정 시험 도구의 실제 실행 | 임의 사용자 바이너리 실행, 실제 위성 장비/SIL/HIL |
| 제조·시험기관의 입력 형상 확인, 시험, 결과 반환 | 부품 제조, 조립 공정, 재고·물류의 실제 실행 |
| 릴리스 승인 기록과 운용기관 인수 | 궤도·RF·지상국·위성 업링크·실위성 텔레메트리 |
| 명시적 단일 경로, TCP 재전송·업무 재시도 관찰 | 이중 회선, 동적 라우팅, VLAN·방화벽 정책 검증 |
| 모든 장비가 보이는 Qtenv 개요와 흐름별 증거 | 화면 장식용 3D 지도, 별도 웹 대시보드 |

지역명은 대전=개발, 경남=제조·시험, 전남=운용이라는 실험 역할이다. 실제 기업·통신사업자 망을 복제했다고 주장하지 않는다. 현 단계의 단일 core 트리는 참조 설계의 이중화 조건 G2를 충족하지 않으며, 조직 경계에 방화벽이 없는 만큼 G8도 적용 완료로 표시하지 않는다. 길이·대역폭은 출처와 `assumed` 상태를 가진 실험 입력으로 두고 실측치와 구분한다.

## 2. 현재 확인한 것

| 항목 | 확인 결과 | 의미 |
|---|---|---|
| 작업 위치 | `~/Digital_tiwn_by_omnet` | WSL Linux 파일시스템. WSL 가상디스크는 현재 C드라이브에 있음 |
| 도구 | OMNeT++ 6.0.3, INET 4.5.4 | 이 설치 버전의 실제 소스를 기준으로 Ext/Qtenv 설계 검토 |
| Docker | client/server 29.7.2, WSL native daemon | 실행 가능성의 전제만 확인. 프로젝트 컨테이너 미배치 |
| TAP | `/dev/net/tun` 존재 | TAP 데이터 경로 동작은 미검증 |
| INET 에뮬레이션 | 설치본은 NetworkEmulationSupport 비활성. 격리 사본 `~/inet-4.5.4-emu`에서 켜고 빌드함(2026-11-10) | **파일럿 A 통과**: 실제 Docker 컨테이너 17/17(basic·stop·linkbreak), tc 연결 방식, 2026-11-10([archive/pilot_a/README.md](../../archive/pilot_a/README.md)) |
| 기존 연결 초안 | Baseline 700, Scaled 800, Demo 24개 합성 UDP 경로 검증 | 실제 DB·업무·Docker 성공 근거로 사용하지 않음 |
| 기존 화면 | WAN/지역부터 내부 LAN을 여러 번 열어야 함 | 이번 개요 화면 설계의 수정 대상 |

기존 `phase1_spaceeco`는 연결 시험 자료로 보존한다. 그 `TestResult`는 정해진 시각의 독립 전송이며 시험 완료에 따른 응답이 아니다. 기존 레코더는 IPv4와 UdpSink 관측으로, 스위치 포트·실제 DB 커밋까지 기록한 것이 아니다.

## 3. 물리 네트워크와 실제 서비스 배치

상시 컨테이너는 9개다. API와 worker는 지역별 하나의 컨테이너에서 실행하고, 파일 저장소와 DB는 별도 컨테이너·NIC·볼륨으로 분리한다. 사용자 요청을 보내는 `workload-driver`는 실험 중 사용하는 임시 10번째 endpoint다.

| 지역 / LAN | 실제 컨테이너 | 기능 | 제안 IPv4 | 수신 서비스 |
|---|---|---|---|---|
| 대전 / User | workload-driver | 입력 등록·시험 요청·명시적 승인 명령 | 10.10.10.10/24 | 없음 |
| 대전 / App | dev-api | 개발 업무, 결과 등록, 승인·릴리스 | 10.10.20.10/24 | HTTPS 443 |
| 대전 / Data | dev-objects | 입력·보고서 복제본·릴리스 객체 | 10.10.30.10/24 | HTTPS 443 |
| 대전 / Data | dev-db | 개발 업무 PostgreSQL | 10.10.30.20/24 | PostgreSQL/TLS 5432 |
| 경남 / App | test-api | 입력 수신 검증·시험 worker·결과 통지 | 10.20.20.10/24 | HTTPS 443 |
| 경남 / Data | test-objects | 수신 입력·시험 증거·보고서 | 10.20.30.10/24 | HTTPS 443 |
| 경남 / Data | test-db | 시험 업무 PostgreSQL | 10.20.30.20/24 | PostgreSQL/TLS 5432 |
| 전남 / App | ops-api | 승인 릴리스 인수·형상 등록 | 10.30.20.10/24 | HTTPS 443 |
| 전남 / Data | ops-objects | 인수한 릴리스·보고서 | 10.30.30.10/24 | HTTPS 443 |
| 전남 / Data | ops-db | 운용 인수 PostgreSQL | 10.30.30.20/24 | PostgreSQL/TLS 5432 |

주소는 **아직 할당하지 않은 제안**이다. WSL·VPN·기존 Docker 대역과의 충돌 검사를 거쳐 확정한다. 각 LAN 게이트웨이는 같은 /24의 `.1`이다. 모든 실험 NIC의 초기 MTU 후보는 1500B다. MAC은 IPAM에서 유일하게 배정한다. 이미지·DB major·라이브러리 버전과 이미지 digest는 실연동 파일럿 전에 고정하며 `latest` 태그를 실행 기준으로 삼지 않는다.

```mermaid
flowchart TB
  W[WAN core · simulated router]
  subgraph D[대전 · 개발기관]
    DR[지역 router] --> DE[기업 edge router]
    DE --> DU[User switch]
    DE --> DA[App switch]
    DE --> DD[Data switch]
    DU --> Driver[workload-driver · real]
    DA --> Dev[dev-api · real]
    DD --> DO[dev-objects · real]
    DD --> DB[dev-db · real PostgreSQL]
  end
  subgraph G[경남 · 제조·시험기관]
    GR[지역 router] --> GE[기업 edge router]
    GE --> GA[App switch]
    GE --> GD[Data switch]
    GA --> Test[test-api · real]
    GD --> GO[test-objects · real]
    GD --> GB[test-db · real PostgreSQL]
  end
  subgraph J[전남 · 운용기관]
    JR[지역 router] --> JE[기업 edge router]
    JE --> JA[App switch]
    JE --> JD[Data switch]
    JA --> Ops[ops-api · real]
    JD --> JO[ops-objects · real]
    JD --> JB[ops-db · real PostgreSQL]
  end
  W --- DR
  W --- GR
  W --- JR
```

위 연결은 모두 양방향 Ethernet이다. 화살표는 도식 배치용이며 단방향 링크를 뜻하지 않는다. 라우터 7 + 스위치 7 + 실 endpoint 10 = **24개 네트워크 노드**, 물리 링크 **23개**다. endpoint의 INET proxy와 실제 컨테이너는 하나의 접속 노드로 표시하며 중복 집계하지 않는다. driver를 제거하면 해당 endpoint/link도 사라지고 23노드·22링크가 된다.

WAN core ↔ 지역: `10.0.1.0/30`, `10.0.2.0/30`, `10.0.3.0/30`에서 core `.1`, 지역 `.2`. 지역 ↔ edge: `10.10.0.0/30`, `10.20.0.0/30`, `10.30.0.0/30`에서 지역 `.1`, edge `.2`. 총 **13개 subnet, 29개 L3 인터페이스, 46개 링크 끝 포트**가 있다(driver 포함). 스위치의 17개 물리 포트에 관리 IP를 꾸며 넣지 않는다.

> 포트 검산: core 3 + 지역 6 + edge 10 = 라우터 19; User switch 2 + App switch 6 + Data switch 9 = 스위치 17; endpoint 10. 합계 46. L3 인터페이스는 라우터 19 + endpoint 10 = **29**. 이 값이 생성기·런타임 그래프의 독립 기대값이다.

## 4. Docker ↔ INET 접속 계약

각 endpoint는 다음 하나의 경로를 갖는다.

```text
실제 API / PostgreSQL / 객체 파일 서비스
 → 컨테이너 labNIC (실제 TCP/IP, 고정 IP·MAC)
 → 전용 veth
 → tc mirred 리다이렉트 (veth ⇄ TAP 직접 연결, bridge·netfilter 거치지 않음)
 → TAP (host namespace, IP 없음)
 → INET ExtUpperEthernetInterface
 → INET Ethernet MAC / queue / 링크 / switch / router
 → 상대 endpoint의 역방향 경로
```

**개정(2026-11-10, 파일럿 A 실측).** 처음 설계는 veth와 TAP을 endpoint 전용 Linux bridge로 잇는 것이었다. 실제 Docker 호스트에서 이 방식으로 돌려 보니 ARP만 통과하고 IPv4는 버려졌다. 측정값은 veth 수신 +5, TAP 송신 +0이었다.

- **원인**: Docker가 `net.bridge.bridge-nf-call-iptables=1`을 전역으로 켠다. 그래서 bridge를 지나는 IPv4가 iptables FORWARD(Docker 기본 DROP)를 지난다. bridge별 `nf_call_iptables 0`은 이 전역 값을 끄지 못한다.
- **조치**: veth와 TAP을 tc mirred 리다이렉트(clsact ingress → egress redirect)로 직접 잇는다. 호스트 방화벽 규칙은 바꾸지 않는다.

`network_mode: none`으로 시작해 실험 NIC 하나만 붙인다. 서로 다른 endpoint는 같은 L2 장치를 공유하지 않는다. 리다이렉트는 endpoint마다 자기 veth와 자기 TAP 사이에만 둔다. 이 조건 때문에 같은 회사의 app→DB도 INET App switch→edge→Data switch를 통과한다. 측정 대상 host port publishing, 기본 Docker bridge, 별도 관리 NIC, host networking, 지역 간 공유 볼륨을 사용하지 않는다. 주소 이름은 SoT에서 hosts/SAN 목록으로 생성하고 외부 DNS를 위해 우회 망을 추가하지 않는다. IPv6·proxy ARP·NAT 등 실험 인터페이스의 대체 경로도 실제 목록을 검사한다.

Docker exec를 이용한 시작·로그 회수·독립 DB 확인은 **측정 외 관리/검증 경로**로 기록한다. 업무 입력·파일 전달·DB write를 이 경로로 대신 수행하면 시험 무효다. PostgreSQL 초기 스키마·시험 데이터 준비는 측정 창 이전에 완료하고 초기 상태 해시를 남긴다.

설치 INET 4.5.4에는 `ExtUpperEthernetHost`라는 타입이 없다. `StandardHost.eth[0].typename="ExtUpperEthernetInterface"` 구성이 실제 예제에 있다. 얇은 `RealEndpoint` 타입을 만든다면 이는 **새로 만들 프로젝트 타입**이다. 앱은 0개로 두며 실 Docker TCP/IP가 유일한 업무 스택이다. 컨테이너 IP는 컨테이너만 실제 소유한다. INET의 shadow 주소는 정적 라우트 계산과 표시 메타데이터이며 별도 송신자로 동작해서는 안 된다.

host TAP에 IP가 없으므로 `copyConfiguration=""`를 사용하고 MAC·MTU·shadow 주소를 명시한다. `copyFromExt`로 TAP의 빈 주소를 복사하거나 `copyToExt`로 host TAP에 서비스 IP를 복제하지 않는다. INET MAC은 컨테이너 MAC으로 향한 프레임을 수신해야 한다. `ExtLowerEthernetInterface`는 경계 방향이 달라 이 용도로 치환하지 않는다.

이 구성은 아직 작동을 검증하지 않았다. 2-endpoint 파일럿에서 TAP PI 형식, MAC 필터링, ARP, CRC/FCS, MTU/offload, 양방향 TCP, 정적 라우팅을 증명해야 한다. 파일럿이 실패하면 원인을 해결하거나 접속 방식을 다시 설계하고, 합성 UDP로 조용히 대체하지 않는다.

## 5. 전체 업무와 개별 통신

```mermaid
sequenceDiagram
  participant U as workload-driver
  participant D as dev-api
  participant DO as dev-objects / dev-db
  participant G as test-api + worker
  participant GO as test-objects / test-db
  participant J as ops-api
  participant JO as ops-objects / ops-db
  U->>D: 입력 등록 + 시험 요청
  D->>DO: 실제 객체 저장 + 메타데이터 COMMIT
  D->>G: TestRequest (입력 digest, 계획 버전)
  G->>DO: dev-objects에서 입력 GET
  G->>GO: 수신 객체 PUT + 검증 후 입력 수락 COMMIT
  G->>G: 고정 시험 도구 실제 실행
  G->>GO: 보고서 PUT + 판정/통지 outbox COMMIT
  G->>D: ResultAvailable (재시도 가능)
  D->>GO: 보고서 GET
  D->>DO: 보고서 복제본 + 결과 등록 COMMIT
  U->>D: 정확한 입력·결과 조합 승인
  D->>DO: 불변 release manifest 객체 PUT·검증
  D->>DO: 승인·릴리스·인계 outbox COMMIT
  D->>J: ReleaseOffer
  J->>DO: 승인 릴리스/보고서 GET
  J->>JO: 객체 저장 + 인수·통지 outbox COMMIT
  J->>D: HandoffAccepted (멱등 POST, 재시도 가능)
  D->>DO: 인계 완료·receipt COMMIT
  D-->>J: 커밋 후 2xx
```

그룹화된 `objects / db`는 그림을 위한 묶음이며 실제 컨테이너와 연결은 각각 별개다. GET의 **요청 방향**과 대용량 파일 **응답 방향**을 구분한다. 예를 들어 G→D GET 요청에서 아티팩트 바이트는 D→G로 흐른다.

| 흐름 ID | 호출자 → 수신자 | 요청/응답 의미 | 완료 근거 |
|---|---|---|---|
| F0 | driver → dev-api → dev-objects/dev-db | 입력 등록, 시험 요청 시작 | 파일 digest + 개발 DB 등록 |
| F1 | dev-api → test-api | 시험 명령과 입력 참조 | 시험 요청 행 커밋 후 202; 시험 완료와 별개 |
| F2 | test-api → dev-objects, test-objects, test-db | 입력 GET, 지역 복제 PUT, 수락 | 전체 길이·해시 일치 + INPUT_ACCEPTED 커밋 |
| F3 | test worker → test-objects/test-db | 실제 시험, 보고서 저장, 판정 | 프로세스 종료 결과 + 보고서 객체 + RESULT_COMMITTED |
| F4 | test-api → dev-api, dev-api → test-objects | 통지, 보고서 GET·개발지역 복제 | 개발 DB RESULT_REGISTERED + 중복 방지 기록 |
| F5 | driver → dev-api | 승인/반려, 정확한 버전 지정 | 승인자 유형·근거·입력/결과 digest가 있는 승인 기록 |
| F6 | dev-api → ops-api, ops-api → dev-objects | 인계 제안, 승인 패키지 GET | 운용 파일·형상 검증 + HANDOFF_ACCEPTED 커밋 |
| F7 | ops-api → dev-api | POST `/v1/handoffs/{handoffId}/receipts` | ops 인수+outbox 동시 커밋 → dev 인계+멱등 receipt 커밋 → 2xx |
| DB-D/G/J | 해당 api → 해당 db | TLS SQL, 트랜잭션, 커밋 응답 | 커밋 후 별도 연결 SELECT로 확인 |

첫 시험 도구는 버전이 고정된 JSON fixture 검증기다. manifest/schema, 필수 형상 필드, 숫자 범위·불변조건과 hash를 실제로 검사하고 case별 입력·판정·도구 버전을 남긴다. 손상된 입력은 실제로 실패해야 한다. 타이머가 만료됐다는 이유로 PASS를 만들지 않는다. 보고서에는 `fixture validation`이라는 시험 종류를 표시한다.

driver의 승인 명령은 실험상 명시적 결정이다. 자동 실험이면 `actor_type=scenario`를 남겨 실제 사람의 서명과 구분한다. 시험 PASS가 자동으로 사람의 승인이나 위성 운용 활성화를 뜻하지 않는다. FAIL/미완료/입력 digest 불일치 결과에는 승인 릴리스를 만들지 않는다.

## 6. 저장소·테이블·API 계약

파일 서비스는 HTTPS로 불변 객체를 PUT/GET하는 작은 실제 서비스로 시작한다. 각 지역의 private volume에 저장하며 MinIO·메시지 브로커·별도 시계열 DB를 첫 필수 의존성으로 추가하지 않는다. 메타데이터와 작은 시험 측정은 PostgreSQL 테이블로 관리하고 패킷 PCAP·OMNeT 결과는 실험 결과 폴더에 보관한다.

| 소유 DB | 최소 테이블/기록 | 주요 관계와 제약 |
|---|---|---|
| dev-db | artifacts, workflows, received_results, approvals, releases, handoffs, handoff_receipts | release는 정확한 artifact/result/approval을 참조. digest와 버전 불변 |
| test-db | test_requests, test_jobs, test_results, test_samples | job→수락한 입력 객체 참조→result. 입력 수락 전 실행 금지 |
| ops-db | handoffs, configurations | 인계된 release와 승인 근거, 실제 인수한 digest 연결 |
| 각 DB | object_refs, commands, outbox, jobs, workflow_events, transfers, schema_version | `(producer_id, command_type, idempotency_key)` UNIQUE; outbox는 업무 변경과 같은 트랜잭션. test_jobs와 공통 jobs의 실행 상태는 한쪽만 원본으로 유지 |

다른 DB의 레코드는 외부 ID·버전·digest로 참조한다. DB 사이 외래키나 분산 원자 트랜잭션이 존재한다고 가정하지 않는다. 예를 들어 `test_result.input_digest`는 개발의 불변 artifact와 비교하는 키이고 로컬 DB FK가 아니다. 각 DB 안에서는 PK/FK/UNIQUE/CHECK를 사용해 가능한 제약을 강제한다. 자세한 행·상태 계약은 [데이터·업무 검토](reviews/data-workflow-review.md)를 따른다.

객체는 임시 파일에 쓰고 전체 길이·digest를 검증한 뒤 파일 fsync→동일 filesystem atomic rename→디렉터리 fsync를 거친다. 그 다음 DB에서 replica와 업무 상태를 함께 커밋한다. DB 실패 시 미등록 파일은 재시도로 등록하거나 나중에 정리하며, 아직 INPUT_ACCEPTED로 표시하지 않는다. API의 커밋 응답만으로 디스크·호스트 장애의 모든 내구성을 보증하지 않는다. 볼륨·PostgreSQL 설정과 재시작 후 독립 조회로 이 실험의 영속 범위를 검증한다.

API는 표준 HTTP 요청/스트리밍을 사용한다. 프로젝트 전용 TCP framing, 청크 세션/부분 재개 프로토콜은 필요성이 입증될 때까지 만들지 않는다. 첫 파일 크기 상한·요청 timeout·총 deadline·최대 attempt·backoff는 설정 계약에 넣고 파일럿 전에 수치와 근거를 고정한다. 무한 재시도는 없다. 연결이 끊기면 상한 내 전체 객체를 재전송하며 동일 digest PUT은 중복 객체를 만들지 않는다.

공통 요청 필드는 `schemaVersion, runId, workflowId, requestId, attemptId, causationId, idempotencyKey`와 업무 payload다. `requestId`는 논리 명령/통지 ID이고 업무 레코드인 시험 요청의 키 `testRequestId`와 구분한다. workflowId가 전체 상관 ID이므로 correlationId 필드를 중복 직렬화하지 않는다. messageId라는 별도 명칭도 사용하지 않는다. 같은 논리 명령의 재시도는 requestId/key를 유지하고 attemptId를 바꾼다. 같은 key에 다른 payload hash가 오면 409 충돌이다. 202는 큐/DB 등록 수락, 4xx는 명시적 거절, timeout은 결과 미확정이다. 커밋 후 응답이 유실되면 상태 조회/동일 키 재시도로 기존 결과를 반환한다.

중복 명령은 새 job/시험을 생성하지 않는다. 다만 worker 장애 복구는 동일 testRunId의 `executionAttempt`를 증가시켜 실제 시험 프로세스를 다시 실행할 수 있다. lease 획득 시 generation을 증가시키고 상태 변경·최종 결과 쓰기에 generation을 검사해 이전 worker의 늦은 완료를 거부한다. 최종 결과는 testRunId 기준 UNIQUE이며, 중단된 시도 기록은 보존한다. 이 계약은 허용된 fixture 검증의 재실행을 다루며 비가역 외부 장비 명령의 exactly-once 실행을 보장하지 않는다.

## 7. 패킷·업무·DB를 연결하는 관측

| 계층 | 기록할 항목 | 이 기록만으로 알 수 없는 것 |
|---|---|---|
| 실제 TAP PCAP | 캡처 지점/방향, Ethernet·IP, 5-tuple, TCP seq/ack 범위, 길이, 시각 | TLS 내부 업무 의미, DB 커밋 |
| INET L2/L3 | node/interface ID, ingress/egress, eventSeq/simTime, queue/drop, 내부 packet 키 | 실제 프로세스가 성공했는지 |
| 업무 이벤트 | run/workflow/request/attempt, 원인, 상태, 입력·보고서 digest, wallUTC/monotonic | 모든 물리 홉의 통과 |
| DB 증거 | transaction 시도, commit 응답 관찰, 독립 SELECT, schema version | 응답이 반드시 클라이언트에 도착했는지 |

TCP segment 1개는 업무 1건이 아니다. 재전송·ACK·연결 풀·분할을 포함한다. `tcp.stream` 번호는 PCAP 파일 안에서만 유효하고 `treeId`는 시뮬레이션 실행 안의 보조 키다. 서로 다른 캡처에서 같은 번호라는 이유로 합치지 않는다. TLS payload에서 SQL/HTTP 의미를 읽었다고 하지 않는다. 서비스 관측에는 5-tuple, 연결 생성/종료와 connection generation, 요청 시작/종료, requestId와 DB 세션 사용 구간을 남긴다. 첫 파일럿에서 실제로 얻을 수 있는 상관 정밀도를 확인한다. TLS record/연결 풀 때문에 바이트 범위와 요청의 대응이 모호하면 **연결 단위 연관 / 요청별 패킷 대응 미확인**으로 표시한다. trace 근거 없이 특정 패킷이 특정 업무 요청의 바이트라고 승인하지 않는다.

이벤트 공통 스키마는 `schemaVersion, runId, sourceId, sourceKind, eventSeq, eventType, wallUTC?, monotonicNs?, clockDomain?, bootId?, simTime?, workflowId?, requestId?, attemptId?, interfaceId?, connectionKey?, payload`다. 존재하지 않는 simTime을 실제 서비스가 지어내지 않는다. DB transaction timestamp를 실제 commit 시각으로 부르지 않는다. 서비스의 commit 응답 관찰과 독립 조회 시각을 구분한다.

완료는 `패킷 수신`, `객체 저장`, `업무 완료`, `DB 커밋 확인`, `상대 등록`을 별도 상태로 표시한다. 출처가 없으면 `미계측`, 실패하면 `조회 실패`, 오래됐으면 `마지막 성공 시각`을 표시한다. 수집 중단을 성공 0건으로 숨기지 않는다.

## 8. Qtenv 화면과 탐색 설계

**처음 열었을 때 24개 노드, 23개 링크, 7개 LAN, 9개 상시 서비스와 임시 driver가 보인다.** 기본 흐름 목록도 항상 보인다. 지역/기업 compound module은 실제 모델 재사용 단위로 유지하고, 최상위 cCanvas는 그 안의 실제 객체를 참조하여 전체를 펼친다. 표시용으로 패킷을 주고받는 두 번째 가짜 모델을 만들지 않는다.

```text
┌ 실행 이름 · Live/기록 보기 · 관측 상태 · sim time / wall time / lag ┐
│ WAN core ─ 지역 3개 (각 지역 router → edge → LAN → 모든 endpoint) │
│ 각 endpoint: 이름 / 역할 / 실제 컨테이너 여부 / IP / 관측 상태      │
│ 물리 링크: port anchor, 링크 ID; 선택 흐름은 방향·ID와 함께 강조    │
├ 흐름 목록 ─ F0…F7 / API / 파일 / DB ─ 출발·도착 / 프로토콜 / 상태 ┤
│ 선택: 같은 요청의 인터페이스 표 | 패킷 | 업무 사건 | DB 확인        │
└ 선택한 run/request ID · 증거 출처 · 마지막 확인 시각              ┘
```

한 번의 흐름 선택으로 전체 경로와 양 끝 IP/port, 관련 DB, 업무 단계가 함께 바뀐다. 노드를 한 번 선택하면 포트·IP/MAC·연결 상대·원본 모듈 경로를 읽는다. 더블클릭은 선택적인 내부 구현 탐색에만 필요하다. 라우터의 여러 IP를 모두 그림에 겹쳐 쓰지 않고 선택 인터페이스 표에 제공한다. 모든 단말 역할과 DB 존재는 클릭 전에 보인다.

링크의 예정 경로는 점선, 실제 관측 부분은 실선으로 구분하고 텍스트 범례를 둔다. 아직 통과하지 않은 구간까지 완료 색으로 칠하지 않는다. 회사 경계는 조직 소속이며 보안 경계라고 표시하지 않는다. 장식용 지구·구름·지도를 배치해 실제 장비가 작아지지 않게 한다. OMNeT 기본 장비 이미지와 읽을 수 있는 이름을 재사용하고 큰 이미지가 정보 면적을 대신하지 않게 한다.

| 재사용하는 native 기능 | 필요한 프로젝트 구현 |
|---|---|
| Qtenv 모듈/패킷/객체 inspector, 줌·레이어·원본 로그 | 모든 중첩 노드의 좌표를 변환하는 전체 cCanvas 투영 |
| INET 상세 화면의 interface/route/queue 표시 | canonical ID ↔ 실제 module/gate/container NIC 바인딩 |
| cFigure associatedObject·tooltip·tags | 관측 경로를 전체 캔버스에 연결하는 표시 어댑터 |
| 기록된 이벤트를 이용한 분석 | 흐름 선택과 패킷·업무·DB 상세를 동기화하는 작은 Qtenv Inspector |

기본 visualizer는 직접 자식 중심이며 전역에 하나를 추가하는 것만으로 이 화면이 완성되지 않는다. 임의 cCanvas 도형에 웹 버튼과 같은 callback이 있다고 가정하지 않는다. 사용자 정의 Inspector는 Qtenv 내부 API/Qt 버전에 결합되므로 별도 GUI 라이브러리로 격리하고 작은 기술 검증을 먼저 한다. `refreshDisplay()`는 모델·DB를 바꾸거나 동기 I/O로 실시간 실행을 막지 않는다.

1920×1080에서 전체와 흐름·상세를 함께, 1366×768에서는 전체와 흐름 요약을 유지하며 선택 상세를 탭으로 제공한다. 기본 전체 파악에 더블클릭 0회, 흐름 확인에 선택 1회가 수용 기준이다. 의미 없는 정상 KPI나 관측되지 않은 지연/저장 건수를 채워 넣지 않는다. 상세 검수는 [Qtenv·품질 검토](reviews/qtenv-quality-review.md)에 있다.

정보 배치와 선택 동작을 검토한 시안: [전체 네트워크 이미지](assets/proposed-network-overview.png), [F2 입력 전송 이미지](assets/proposed-artifact-flow.png). 이는 브라우저에서 확인한 화면 설계 이미지이며 실제 Qtenv 캡처가 아니다. 시안의 24노드·23링크, 10개 흐름 선택, DB 경로 강조와 1024/736/320px 표시를 확인했다. native Qtenv의 두 해상도·실제 객체 연결·실시간 부하 수용 검사는 후속 구현에서 수행한다.

## 9. 실시간 실행과 기록 탐색

Live는 `inet::RealTimeScheduler`로 실제 프로세스 시간과 맞춰 실행한다. scheduler lag, collector lag, 캡처 누락을 기록하고 사전에 고정한 파일럿 기준을 넘으면 해당 run의 성능 결과를 유효하게 취급하지 않는다. 문서에 근거 없는 허용 ms 값을 먼저 박아 넣지 않는다.

**Qtenv pause는 Docker의 TCP timer·worker·DB를 멈추지 않는다.** Live에서 pause/step 또는 절전·호스트 정지가 발생하면 시계 불연속을 기록하고 측정을 중단/무효 처리한다. 완료된 PCAP·업무 로그·DB 확인 결과를 재생하는 기록 보기는 별도 모드다. 재생은 실제 DB에 다시 쓰지 않으며, 기존 실험을 같은 속도로 재실행한다고 보장하지 않는다. 느린 패킷 애니메이션은 기록 보기에서 제공한다.

이 통합 기록 보기는 Qtenv 기본 기능이 아니다. 불변 inventory와 보관 이벤트를 읽는 전용 read-only Inspector/scene 및 데이터 로더를 구현한다. 원래 Ext 모델을 초기화하지 않고 TAP·컨테이너·실제 DB 연결을 시작하지 않는다. 재생용 view clock은 실험 simTime/wallUTC와 분리하고 속도·정지는 화면에만 적용한다. 보관 이벤트가 없는 구간은 `미관측`으로 남기며 추정한 중간 홉을 관측 애니메이션으로 채우지 않는다.

Qtenv 표시에 따른 부하가 허용 범위를 넘으면 같은 네트워크·업무를 Cmdenv에서 측정하고 Qtenv에서 기록을 조사한다. 화면 필터를 바꾸는 행위와 실험의 중단을 구분한다. 실컨테이너가 포함된 실행은 같은 seed만으로 시간까지 완전히 결정적이라고 주장하지 않는다.

## 10. 단일 원천, 코드 책임, 품질 기준

원천은 `organization/site`, `node/interface/link/subnet`, `service/deployment`, `workflow/scenario`, `view`를 분리한다. 화면 좌표나 모듈 경로를 업무 식별자로 쓰지 않는다. 작은 입력 스키마에서 NED·INI·주소 XML·Docker 배치·hosts·binding inventory를 생성하고, 실행 후 실제 graph/route/NIC와 대조한다. 생성물이 서로 같다는 이유만으로 런타임이 맞다고 결론내리지 않는다.

후속 코드의 경계는 다음과 같다. 이는 아직 생성하지 않은 제안 구조다.

```text
model/             INET node composition, Ext endpoint, 관측 adapter
services/          dev/test/ops API + worker, 공통 HTTP/ID 계약, objects
db/                지역별 migration, 제약, 읽기 검증
scenario/          topology, IPAM, workload, 버전·가정·실험 조건
tools/             생성·사전 검증·기동·정리·결과 대조
ui/                읽기 전용 Qtenv 개요/Inspector (model과 별도 build)
results/<runId>/   manifest, graph/NIC dump, PCAP, 사건, DB 증거, 판정
```

AI 생성 코드의 추상화·꾸밈이 늘어나는 것을 다음 검수로 막는다.

- 새 클래스/설정/의존성마다 실제 요구와 책임을 명시한다. 범용 플러그인 시스템, 임의 메시지 버스, 전략 계층을 필요 없이 만들지 않는다.
- 존재하는 INET 타입·시그널을 소스에서 확인한다. 이름이 그럴듯하다는 이유로 타입이나 API를 발명하지 않는다.
- 관찰기는 패킷을 소유/변경하지 않는다. 이벤트·객체 수명과 unsubscribe, 버퍼 상한·수집 누락을 처리한다. 실패를 빈 catch나 성공 기본값으로 숨기지 않는다.
- 데이터 모델·네트워크 기동·UI를 한 거대한 클래스에 넣지 않는다. 공통 코드는 의미가 같을 때만 추출하며 지역 이름만 바뀌는 중복 구현을 만들지 않는다.
- 실행 전 의존성 기반 빌드/빌드 입력 검증을 수행한다. 파일이 있다는 이유로 오래된 `.so`를 실행하지 않는다. manifest에는 source와 binary의 연결 근거·feature flags·image digest를 남긴다.
- 작은 수작업 기대 경로, 실제 PCAP, 별도 DB 연결과 실패 주입을 독립 근거로 사용한다. 구현과 같은 공식을 복사한 테스트만 통과시켜 완료하지 않는다.
- 현재 환경에 OMNeT++/C++ 전용 품질 스킬은 없었다. 설치하지 않은 스킬을 사용했다고 주장하지 않는다. 네트워크·DB/업무·Qtenv/품질 세 에이전트가 별도 검토하고 주설계의 모순을 다시 교차 확인한다.

## 11. 구현 단계와 통과 조건

| 순서 | 결과물 | 넘어가기 위한 실제 증거 |
|---|---|---|
| A. 접속 파일럿 | 격리 INET 에뮬레이션 빌드, 2 endpoint·sim switch/router | TCP 왕복, MAC/ARP/CRC/MTU, 링크 단절/OMNeT 정지 시 새 요청 실패, 우회 없음, lag 측정 |
| B. 최소 실제 업무 | 먼저 한 지역 API/objects/DB, 이어 3지역 9+1 배치와 인과 상태 | 객체 검증→DB→시험→보고서→승인→인수까지 실제 수행; DB 재시작 후 데이터 유지 |
| C. Qtenv 개요 | 전체 투영과 작은 Inspector, 기록 보기 | 24/23 객체 대조, 0회 더블클릭 파악·1회 흐름 선택, 두 해상도 판독, UI가 결과를 바꾸지 않음 |
| D. 장애·성능 검증 | 재시도/장애 시나리오와 증거 묶음 | 아래 실패 조건·측정 조건 충족, 독립 리뷰로 근거 대조 |

설계 시안은 C의 정보 구조를 구현 전에 검토하기 위한 것이며 native Qtenv 동작 성공을 뜻하지 않는다. A부터 D까지 각각 근거를 남기고 다음 단계로 간다.

**OT 구조 이행(2026-11-10 결정)**: A·B는 이 문서의 구조(24노드·23링크, `sot/current_02`)로 수행한다. B를 통과하면 C에 들어가기 전에 [OT/ICS 구조](03_ot_ics_structure.md)로 옮긴다. OT 구조는 48노드에 DMZ 중계·방화벽이 있다. 따라서 순서는 A → B → OT 이행 → C → D다. A·B 동안 지킬 구현 제약과 이행 조건은 03 문서 §8.1을 따른다. 이행 후에는 §5의 사이트 간 흐름(F1/F2/F4/F6/F7)과 §8의 24/23 기준이 03 문서 기준으로 바뀐다.

필수 실패 주입은 다음과 같다.

1. **우회**: app→DB 링크 단절/시뮬레이터 정지 뒤 새 ID·새 연결 요청이 성공하면 불합격. 이미 완료된 캐시/재조회 결과와 구별한다.
2. **데이터**: 파일 digest 불일치에서 시험 실행·릴리스가 발생하면 불합격.
3. **DB**: DB 중단 시 수신한 파일만으로 INPUT_ACCEPTED/완료를 표시하면 불합격. 복구 후 같은 key로 재시도한다.
4. **응답 유실**: 커밋 후 응답을 잃고 재시도해도 업무·시험·승인 행이 중복되지 않아야 한다.
5. **worker 재시작**: 입력 수락/시험 실행/보고서 저장 각 중단 지점에서 완료를 꾸미지 않고 복구 상태를 설명할 수 있어야 한다.
6. **관측 누락**: PCAP·collector 중단 시 전체 경로를 관측 완료로 표시하면 불합격.
7. **시간**: pause·lag 초과를 숨긴 지연 수치, 네트워크 지연과 DB처리 포함 전체시간의 혼동은 불합격.
8. **영속성**: commit 확인 행·객체가 정상 컨테이너 재시작 뒤 사라지면 불합격. 호스트 전원 장애까지 검증했다고 확장 해석하지 않는다.

파일럿에서 결정해야 할 미확정값은 링크 길이/대역폭 가정, 파일 크기 상한·deadline/retry 수치, clock/lag 허용 범위, 이미지 digest와 PostgreSQL major, Qt Inspector 호환성이다. 실제 기업의 업무·시험 규격과 실측 망 자료는 아직 없으므로 입력을 받기 전까지 실험 fixture·가정으로 명시한다.

## 12. 검토 근거

- [네트워크·Ext 접속 검토](reviews/network-architecture-review.md): 설치 소스의 정확한 타입, TAP 방향, 화면 투영, IP/port 계약.
- [데이터·업무 검토](reviews/data-workflow-review.md): 실제 서비스·DB 소유권, 최소 상태·API·인과관계.
- [Qtenv·검증 품질 검토](reviews/qtenv-quality-review.md): 현재 UI 문제, native 기능 경계, 실패 주입과 수용 기준.
- [Docker none 네트워크](https://docs.docker.com/engine/network/drivers/none/), [Docker bridge 동작](https://docs.docker.com/engine/network/drivers/bridge/): 초기 격리와 우회 위험 검토.
- [PostgreSQL 비동기 커밋 문서](https://www.postgresql.org/docs/current/wal-async-commit.html): commit 성공 응답과 WAL 영속 설정의 의미. 실행 DB 버전에 맞는 문서·설정은 배치 시 고정한다.
- [Qtenv 사용자 안내](https://docs.omnetpp.org/userguide/qtenv), 로컬 INET 4.5.4 emulation·visualizer 소스: 기능 가능 범위. 다른 버전 문서의 파라미터를 설치 버전에 그대로 복사하지 않는다.

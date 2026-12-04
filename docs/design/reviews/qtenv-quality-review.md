# Qtenv 화면·실서비스 증거·검증 품질 검토

검토일: 2026-11-09, Asia/Seoul. 상태: **설계 검토만 수행**. 이 문서는 구현 완료 보고서가 아니다. 기존 화면, 프로젝트 소스, 설치된 OMNeT++ 6.0.3 / INET 4.5.4 소스와 보관된 결과를 읽었다. Docker 버전·데몬 정보·TUN 장치 존재를 조회했다. 컨테이너, TAP, 브리지, 네임스페이스를 생성하지 않았고 운영 소스도 수정하지 않았다.

## 1. 설계 결론

시작 화면에서 기업의 실제 단말·스위치·라우터·서비스·DB와 인터페이스 경계를 보여야 한다. 지역 구름을 세 번 열어야 단말이 나타나는 현재 화면으로는 요구를 충족하지 못한다. 계층형 NED 모델은 유지하되 전체 모델을 투영하는 개요 화면을 별도로 설계한다.

초기 실서비스 설계에는 **Docker에서 동작하는 업무 서비스와 실제 영속 DB**가 포함되어야 한다. `UdpSink`에 DB 아이콘을 붙이거나 일정 시간이 지나면 완료 카운터를 늘리는 방식은 허용하지 않는다. 네트워크 관측, 업무 이벤트, DB 커밋 증거를 같은 `runId/requestId`로 연결하고 각각의 시각·출처·관측 범위를 분리한다.

Qtenv의 기본 기능만으로 가능한 부분과 추가 개발이 필요한 부분을 구분한다. cCanvas의 사각형은 웹 버튼이 아니다. 전체 경로와 내부 구성의 상시 표시는 cCanvas 투영으로 가능하지만, 한 번 클릭으로 흐름·패킷·DB 상세를 함께 바꾸는 상호작용은 작은 전용 Qtenv Inspector가 필요한 설계다. 이 기능을 기본 Qtenv 설정만으로 된다고 약속하지 않는다.

## 2. 현재 자료에서 확인한 구체적인 문제

| 우선순위 | 확인된 문제 | 사용자에게 나타나는 결과 | 설계에서 막을 방법 |
|---|---|---|---|
| P1 | [전체 화면 NED](../../../archive/phase1_spaceeco/ned/spaceeco/SpaceEcoNetwork.ned#L15)가 큰 제목·구름 3개·WAN만 표시한다. [보관 화면](assets/phase1-01-wan.png)에서 단말·IP·앱·수신 상태가 보이지 않는다. | 열기 전에는 내부 구성을 알 수 없다. 넓은 화면 대부분이 빈 배경이다. | 전체 단말 지도와 실제 흐름 표를 첫 화면의 주요 콘텐츠로 사용한다. 제목 높이는 40 px 이내로 제한한다. |
| P1 | [SpaceCompany](../../../archive/phase1_spaceeco/ned/spaceeco/SpaceCompany.ned#L15), [CompanyLan](../../../archive/phase1_spaceeco/ned/spaceeco/CompanyLan.ned#L15)에 들어가도 이름이 일반적인 `SATELLITE COMPANY`, `COMPANY LAN`이다. | 현재 지역·기업·업무망을 놓치기 쉽다. | 모든 화면에 `대전 / 개발기업 A / 개발망`, 선택 객체의 실제 모듈 경로, 전체로 돌아가기 동작을 고정 표시한다. |
| P1 | [PacketPathRecorder](../../../archive/phase1_spaceeco/src/PacketPathRecorder.cc#L126)는 IPv4 수신과 UdpSink 수신만 기록한다. | 스위치 통과, 실제 NIC, 드롭 원인, 큐, 실제 서비스 응답 또는 DB 커밋을 증명하지 못한다. | 현재 증거는 `시뮬레이션 IPv4 경로`라고 표시한다. 실서비스·L2·DB 증거는 별도 수집 계약을 갖춘다. |
| P1 | [이름 필터](../../../archive/phase1_spaceeco/src/PacketPathRecorder.cc#L46)가 4개 합성 UDP 접두어만 허용하며 클래스 이름도 정확한 문자열로 비교한다. | 실제 TCP·외부 TAP 패킷이나 파생 모듈을 조용히 빠뜨릴 수 있다. | 실서비스 관측을 이 레코더의 성공 개수로 승인하지 않는다. 캡처 범위·제외 트래픽·지원 프로토콜을 명시하고 누락을 표시한다. |
| P1 | [run.sh](../../../archive/phase1_spaceeco/scripts/run.sh#L26)는 라이브러리 파일이 없을 때만 빌드한다. | 소스를 수정해도 예전 바이너리로 실행될 수 있다. | 이후 구현에서 의존성 기반 증분 빌드 또는 빌드 입력 해시 검증을 수행한다. 소스·바이너리 해시를 각각 기록하는 것만으로 대응 관계가 증명되지는 않는다. |
| P1 | 기존 모델은 합성 UDP이며 NetworkEmulationSupport가 비활성이다. | Docker 데몬이 있다는 이유만으로 실서비스 패킷이 OMNeT++를 지난다고 할 수 없다. | 에뮬레이션 준비·우회 차단·실패 주입 시험을 통과하기 전에는 `실연동 준비 미완료`로 표시하고 실행을 중단한다. 합성 대체 실행은 금지한다. |
| P2 | [verify_results.py](../../../archive/phase1_spaceeco/tools/verify_results.py#L71)의 개수·경로·출발 시각은 세 합성 시나리오에 고정되어 있다. | 실제 TCP 재전송, 업무 지연, 연결 재사용, 다른 설정에는 적용할 수 없다. | 기존 검증기를 보존하되 `합성 UDP 회귀 검증`으로 범위를 제한한다. 실서비스 검증은 요청·TCP 바이트 범위·DB 결과를 기준으로 별도 설계한다. |
| P2 | CSV에는 runId, 이벤트 순번, 인터페이스, wall time, 업무 ID가 없다. 파일명만으로 scalar와 연결된다. | 다른 실행의 CSV와 결과를 섞었을 때 출처를 확정할 수 없고 동일 시각 이벤트의 원인을 추적하기 어렵다. | 버전 있는 이벤트 스키마, runId, 단조 증가 이벤트 순번, 원본 캡처 해시를 사용한다. |

기존 Baseline 700 / Demo 24 / Scaled 800 패킷 검증은 해당 합성 실험의 근거로 유효하다. 이것을 실제 빌드·시험·DB 서비스의 성공 근거로 재사용하지 않는다.

## 3. 첫 화면의 구체적인 구성

### 3.1 전체 지도

지역 3개를 경계가 있는 영역으로 표시하고 각 영역 안에 서비스·데이터 망과 실제 서비스 endpoint를 처음부터 펼쳐 둔다. 대전에는 별도 workload driver가 있는 사용자 망을 추가한다. WAN은 세 지역을 연결하는 공통 경로로 배치한다. 기존 Office/Work/Test라는 빈 템플릿을 새 설계의 첫 화면에 유지하지 않는다. 서비스가 아직 생성되지 않았다면 역할은 보여주되 `예정 / 미구현`으로 표시한다.

초기 상세 설계의 고정 목록은 다음과 같다. PostgreSQL은 실제 영속 DB이며 object 서비스는 HTTP로 접근하는 영속 파일 서비스다.

| 지역 | API/worker | 아티팩트·결과 파일 | 영속 DB |
|---|---|---|---|
| 대전 | dev-api · 10.10.20.10/24 | dev-objects · 10.10.30.10/24 | dev-db · 10.10.30.20/24 |
| 경남 | test-api · 10.20.20.10/24 | test-objects · 10.20.30.10/24 | test-db · 10.20.30.20/24 |
| 전남 | ops-api · 10.30.20.10/24 | ops-objects · 10.30.30.10/24 | ops-db · 10.30.30.20/24 |

위 9개는 실제 Docker endpoint로 구현할 대상이다. 주소는 현재 배치 결과가 아닌 **주소계획**이다. 측정용 workload driver는 대전 user LAN의 10번째 endpoint 후보(10.10.10.10/24)다. driver를 포함한 설계는 **시뮬레이션 라우터 7 + 스위치 7 + 외부 서비스 endpoint 표현 10 = 노드 24, 시뮬레이션 링크 23**이다. 스위치는 대전 user/app/data, 경남 app/data, 전남 app/data에 대응한다. 이것은 아직 구축되지 않은 설계의 기대값이다. TAP·브리지·veth는 경계 상세에서 별도 OS 객체로 표시하고 24개 시뮬레이션 노드와 중복 합산하지 않는다.

각 노드는 적어도 `역할 / 짧은 이름 / 주요 인터페이스와 IP / 관측 상태`를 가진다. 설계 화면의 예는 `개발 API · dev-api · 계획 10.10.20.10/24 · 미구현`이다. 실제 실행 이후에는 해당 컨테이너 NIC·TAP·INET 인터페이스에서 조회한 주소와 상태로 바꾼다. 기존 합성 [주소 덤프](assets/phase1-Baseline-ipv4-config.xml#L14)의 10.10.2.10 같은 주소를 새 Docker 주소로 재사용했다고 표시하지 않는다.

실서비스가 연결되면 다음 경계를 생략하지 않는다.

`업무 프로세스/DB → 컨테이너 ethX → 전용 veth → IP 없는 전용 2포트 브리지 → TAP → INET Ext 인터페이스 → 시뮬레이션 스위치/라우터`

컨테이너·프로세스·NIC는 서로 다른 객체다. 서비스 카드의 호스트 배치와 실제 네트워크 접속을 구분한다. DB 카드에는 엔진, 데이터 볼륨 상태, 연결 가능 여부, 최근 검증 시각을 표시한다. 저장 건수는 DB 조회에 성공한 경우에만 표시하고, 미연결 상태는 0건이 아니라 `미관측`이다.

상위 화면에 모델 내부 구조를 복제한 가짜 네트워크를 추가하지 않는다. 지도는 실제 NED 객체·게이트와 OS 네트워크 목록을 읽어 그리는 투영이다. 노드에는 안정적인 객체 ID를 연결하고 실제 모듈/인터페이스를 바로 검사할 수 있어야 한다.

참고로 보존할 기존 합성 prototype의 기대값은 Baseline **34 노드/33 링크**, Scaled **64 노드/63 링크**다. 이는 신규 실서비스 설계의 개수가 아니다. 모든 기대값은 테스트용이며 live UI에 넣을 상수가 아니다. UI 개수는 런타임 객체를 집계한다. 설계 화면에서는 `계획 24 / 실연동 미구현`처럼 실제 상태와 구분한다.

### 3.2 흐름 목록과 선택 상세

전체 흐름 목록은 시작부터 보인다. 한 행은 `업무 종류 / 출발 서비스 / 목적 서비스 / 프로토콜·포트 / 요청·응답 / DB 상태 / 근거 상태`를 가진다. driver→dev-api, 지역 간 API 요청, 각 API→objects HTTP, 각 API→해당 PostgreSQL SQL을 모두 명시한다. 지역 간 API만 보여주고 같은 기업 내부 SQL/object 흐름을 숨기지 않는다. 구체적인 업무 순서는 통합 설계의 계약을 따른다. 아직 없는 업무를 정상 흐름으로 미리 표시하지 않는다.

API는 app LAN, objects와 PostgreSQL은 data LAN에 배치한다. 따라서 같은 기업의 API→objects HTTP와 API→DB SQL도 `appSwitch → edgeRouter → dataSwitch`를 지난다. objects↔DB 직접 연결은 현재 업무 요구가 없으므로 가짜 활성 흐름을 만들지 않는다. 같은 data LAN endpoint끼리 통신하는 시험을 추가하더라도 독립 TAP 경계를 지나 시뮬레이션 dataSwitch를 거쳐야 한다.

흐름을 한 번 선택하면 다음 내용을 같은 화면에서 갱신하는 것이 목표다.

1. 전체 지도에 선택 경로를 강조하고 다른 흐름은 약하게 표시한다. 전체 지도 범위는 유지한다.
2. 출발·도착 IP/포트, 실제 ingress/egress 인터페이스, 다음 홉, 프로토콜을 보여준다. 라우터의 모든 인터페이스를 지도 위에 겹쳐 쓰지 않고 선택 상세의 표로 제공한다.
3. 최근 패킷/요청 목록과 세 타임라인이 같은 requestId를 따라간다.
4. 선택 요청의 DB 조회 결과, 키, 상태, 관련 아티팩트 해시를 표시한다. 변경/삭제 기능은 이 보기의 범위에 넣지 않는다.

예정 경로는 점선, 관측된 경로는 실선, 실패 지점은 아이콘과 원인 텍스트로 표시한다. 아직 한 번도 도착하지 않은 패킷의 전체 경로를 `관측 완료`로 그리지 않는다. 기본 INET 경로선은 최근 완료된 경로를 표시할 수 있으므로 `현재 이 링크 위에 있음`과 혼동하지 않도록 한다.

현재 레코더만 이용할 경우 PC→스위치→Edge→지역→WAN→지역→Edge→스위치→서버의 9개 물리 노드 중 스위치 2개는 관측 이벤트가 없다. 이때 전체 물리선은 `구성에서 확인`, IPv4 노드 통과는 `관측에서 확인`으로 구분한다. 스위치 계측이 추가된 후에만 전체 L2 통과를 관측했다고 표시한다.

### 3.3 출처와 상태를 숨기지 않는 표시 규칙

| 표시 | 뜻 | 화면 예시 |
|---|---|---|
| 실제 서비스 | Docker의 실행 프로세스/실제 DB와 연결된 관측 | `실제 DB · 조회 14:32:10 · 0.4초 전` |
| 시뮬레이션 | OMNeT++ 객체·채널·이벤트의 관측 | `시뮬레이션 WAN · t=12.340s` |
| 모의 | 별도로 선택한 테스트 대역 | `모의 시험기 · 실험 합격 근거 제외` |
| 미계측 | 존재하지만 해당 상태를 읽을 계측이 없음 | `스위치 큐: 미계측` |
| 미연결/오래됨 | 관측 실패 또는 유효 기간 초과 | 마지막 성공 시각과 실패 원인을 함께 표시 |
| 예정 | 설계에는 있으나 생성·배치되지 않음 | `운용 DB · 예정` |

실측 데이터가 끊기면 마지막 값을 고정한 채 정상 초록색으로 남기지 않는다. 수치의 단위를 모두 표기한다. `요청 1건`, `TCP 세그먼트 8개`, `DB 행 1개`는 서로 다른 집계다.

## 4. 세 타임라인과 인과관계

### 4.1 네트워크

수집 단위는 실제 PCAP의 캡처 지점, 방향, 5-tuple, TCP sequence/ack 범위, 길이, 캡처 시각, OMNeT++ 이벤트 시각/번호다. 각 TAP의 프레임과 시뮬레이션 내부의 패킷을 연결한다. INET treeId는 시뮬레이터 내부 추적 키이며 Docker 요청이나 DB 트랜잭션 ID로 간주하지 않는다.

PCAP의 `tcp.stream` 번호는 캡처 파일별로 정해진다. 서로 다른 TAP 파일의 stream 번호가 같다는 이유로 같은 연결이라고 연결하지 않는다. TCP 재전송·분할·병합·ACK-only 프레임 때문에 패킷 수와 업무 요청 수를 1:1로 검증해서도 안 된다. 방향별 TCP 바이트 범위와 애플리케이션 경계를 사용한다. TLS 또는 HTTP 다중화로 L7 경계를 확인할 수 없다면 관련 trace/log 근거가 확보되기 전까지 `요청과 패킷의 직접 대응 미확인`으로 표시한다.

### 4.2 업무

모든 업무 요청은 runId, requestId, attemptId, 원인 이벤트 ID를 가진다. 수신·작업 시작·실제 작업 종료·DB 요청·응답 전송은 해당 서비스 코드의 실제 지점에서 기록한다. 최초 검증에 사용할 작업도 실제 입력 검사/해시 검증/시험 명령처럼 관측 가능한 작업이어야 한다. 타이머 종료가 업무 성공을 대신하지 않는다.

동일 요청을 재시도하면 requestId를 유지하고 attemptId를 바꾼다. 한 TCP 연결에 여러 요청이 있을 수 있으므로 연결 ID만으로 업무를 합치지 않는다. 응답이 유실된 경우 `클라이언트 timeout`과 `서버 작업 완료/DB 커밋됨`이 동시에 참일 수 있다.

### 4.3 DB

DB 상태의 근거는 실제 엔진에서 커밋된 행을 독립적인 연결로 다시 읽은 결과다. 최소 검증 키는 requestId의 유일성, 업무 상태, 산출물 해시, 버전/이벤트 순번, 저장 값이다. 서비스가 `commit requested` 로그를 썼다는 사실만으로 성공 처리하지 않는다. 트랜잭션 시작 시각을 반환하는 DB 시간 함수 값도 정확한 커밋 시각으로 해석하지 않는다.

DB 세션의 SQL/프로토콜 패킷은 업무 API 패킷과 별도 연결이며, 연결 풀은 여러 업무를 공유할 수 있다. requestId를 포함한 서비스의 DB 실행 기록과 커밋 후 조회를 연결한다. DB 관리자 조회나 Docker exec를 이용한 검증은 `측정 외 검증 경로`라고 표시하고 실험 업무 트래픽에 합산하지 않는다.

### 4.4 시간 기준

화면에 wall time, sim time, real-time lag를 구분한다. 서비스 내부 지연은 각 프로세스의 monotonic clock으로 측정하고 서로 다른 프로세스의 순서는 인과관계 ID와 시계 오차 범위를 함께 사용한다. 보기 좋은 타임라인을 위해 모순되는 로그 시각을 조용히 정렬·수정하지 않는다.

**Qtenv 일시정지는 Docker의 시간을 정지시키지 않는다.** live 모드에서는 pause/step으로 생기는 시계 불연속과 서비스 timeout을 보여주고 해당 측정 구간을 유효한 지연 측정에서 제외하거나 제어된 중단으로 처리한다. 저장된 PCAP·업무 로그·DB 검증 결과를 이용한 replay 모드에서 자세한 단계별 탐색을 제공한다. real-time 모드와 replay 모드를 같은 상태 표시로 혼용하지 않는다.

## 5. Qtenv/INET에서 실제 제공하는 기능과 추가 작업

| 기능 | 설치된 소스에서 확인된 범위 | 설계 판단 |
|---|---|---|
| 계층 탐색, 뒤로/위로, 줌, 레이어 | [ModuleInspector](https://github.com/omnetpp/omnetpp/blob/omnetpp-6.0.3/src/qtenv/moduleinspector.cc#L185) | 기본 기능을 재사용한다. 상세 조사에 쓰되 첫 화면 이해의 전제조건으로 만들지 않는다. |
| 노드/파라미터/패킷/객체 검사 | [GenericObjectInspector](https://github.com/omnetpp/omnetpp/blob/omnetpp-6.0.3/src/qtenv/genericobjectinspector.h#L39) | 기술 상세의 원본 확인에 사용한다. 업무·DB 뷰를 자동 제공하지는 않는다. |
| 실제 서비스의 시뮬레이션 경계 | [ExtUpperEthernetInterface](https://github.com/inet-framework/inet/blob/v4.5.4/src/inet/emulation/linklayer/ethernet/ExtUpperEthernetInterface.ned#L21) | 설치된 실제 타입은 StandardHost의 Ethernet 인터페이스를 ExtUpperEthernetInterface로 구성하는 방식이다. 존재하지 않는 `ExtUpperEthernetHost` 타입을 문서·생성기에 넣지 않는다. 실서비스 대신 StandardHost의 합성 앱을 실행하지 않는다. |
| 인터페이스 이름·MAC·IP·상태 표기 | [InterfaceTableVisualizerBase](https://github.com/inet-framework/inet/blob/v4.5.4/src/inet/visualizer/base/InterfaceTableVisualizerBase.ned#L17)에 `%N`, `%m`, `%4`, `%l`, `%t` 지원 | 각 계층의 네이티브 상세 화면에 활용한다. 긴 라벨을 전역에서 모두 켜면 겹침을 일으킬 수 있다. |
| 최근 패킷의 IPv4 경로선 | [PathVisualizerBase](https://github.com/inet-framework/inet/blob/v4.5.4/src/inet/visualizer/base/PathVisualizerBase.ned#L12), [NetworkRouteCanvasVisualizer](https://github.com/inet-framework/inet/blob/v4.5.4/src/inet/visualizer/canvas/networklayer/NetworkRouteCanvasVisualizer.ned#L14) | 관측 경로 보조 자료로 재사용한다. 도착한 경로·사라지는 표시이며 업무 완료나 DB 커밋 표시가 아니다. |
| PacketFlowVisualizer | [PacketFlowCanvasVisualizer](https://github.com/inet-framework/inet/blob/v4.5.4/src/inet/visualizer/canvas/flow/PacketFlowCanvasVisualizer.ned#L13)의 `packetFlowStarted/Ended` 사용 | 모든 기존 UDP/TCP 앱에서 자동 발생한다고 가정하지 않는다. 실제 발신 모듈·태그를 확인해야 한다. |
| 하위 노드를 전역에 자동 펼치기 | [NetworkNodeCanvasVisualizer](https://github.com/inet-framework/inet/blob/v4.5.4/src/inet/visualizer/canvas/scene/NetworkNodeCanvasVisualizer.cc#L35)는 초기 직접 자식만 열거한다. Qtenv의 일반 모듈 지도도 직접 자식 중심이다. | root에 기본 visualizer를 추가하는 것만으로 요구가 해결되지 않는다. 전체 투영을 별도 구현해야 한다. |
| cCanvas 그림과 실제 객체 연결 | [cFigure associatedObject](https://github.com/omnetpp/omnetpp/blob/omnetpp-6.0.3/include/omnetpp/ccanvas.h#L523), [클릭 처리](https://github.com/omnetpp/omnetpp/blob/omnetpp-6.0.3/src/qtenv/moduleinspector.cc#L599) | 중첩된 실제 노드/인터페이스를 root의 도형에 연결할 수 있다. 한 번 클릭하면 기본 객체 inspector가 선택된다. 수명이 끝난 객체 포인터를 남기지 않는다. |
| 흐름 한 번 선택 → 경로·패킷·DB 패널 동기화 | 일반 cCanvas에 임의 버튼 callback을 제공하는 API는 위 소스에서 확인되지 않는다. [InspectorFactory](https://github.com/omnetpp/omnetpp/blob/omnetpp-6.0.3/src/qtenv/inspectorfactory.h#L31) 확장 지점은 있다. | 별도 작은 Qtenv Inspector로 명시한다. 버전에 결합된 Qt/Inspector 인터페이스 호환성 검증을 선행하고 별도 GUI 라이브러리로 격리한다. |
| 화면 갱신 | [refreshDisplay 계약](https://github.com/omnetpp/omnetpp/blob/omnetpp-6.0.3/include/omnetpp/ccomponent.h#L312)상 모델 상태를 바꾸면 안 되며 Cmdenv는 호출하지 않는다. | UI가 패킷 생성·DB write·업무 상태 전이를 수행하지 않는다. Docker/DB 조회를 UI 갱신 함수에서 동기 호출하지 않는다. |

추천 경계는 `실제 모델/서비스 → 관측 저장소 → 표시 전용 snapshot → Qtenv view`다. 계층 모델, 경로 관측, 업무 계약, DB 상태를 하나의 거대한 UI 모듈에 넣지 않는다. 외부 상태 수집은 Qtenv 이벤트 루프를 막지 않는 제한된 collector로 분리하고 관측 지연·버퍼 초과를 표시한다. 실제 업무 트래픽과 관측 통신의 경로도 분리해 기록한다.

기본 Qtenv만 사용하는 대안은 전체 투영에 모든 흐름 요약을 상시 표시하고 native inspector로 상세를 읽는 것이다. 다만 필터 파라미터를 여러 번 열어 바꾸는 조작은 아래의 `흐름 선택 1회` 합격 기준을 만족하지 못한다. 이를 구현 완료로 처리하지 않는다.

새 웹앱, Electron, React, Graphviz 서버, 3D 엔진은 이 요구에 필요하지 않다. 현재 Qt 5/Qtenv를 우선 사용한다. OMNeT++ 전체를 재설치·재빌드할 근거는 현재 없다. 다만 실서비스에 필요한 INET 에뮬레이션 기능은 현재 비활성이므로 이후 승인된 구현 단계에서 별도 INET 빌드/환경으로 활성화하고 기존 동작 환경을 보존해야 한다. 이 필수 작업을 불필요한 재빌드와 혼동하지 않는다.

## 6. 해상도별 화면 합격 조건

아래 수치는 구현 전 설계 목표다. 실제 Qtenv 창, 운영체제 배율 100%, 메뉴·도구모음·상태줄을 포함한 화면에서 검사한다. 캔버스만 잘라서 1920×1080이라고 주장하지 않는다. 125% 배율은 별도 회귀 확인 대상이다.

| 항목 | 1920×1080 | 1366×768 |
|---|---|---|
| 기준 구성 | 전체 지도와 흐름·상태 목록을 동시에 표시. 선택 상세와 세 타임라인은 아래/옆 영역. | 전체 지도를 유지하고 좁은 상세 영역은 탭으로 전환. 전체 지도와 선택 경로 요약은 사라지지 않음. |
| 초기 화면 | 실서비스 기본 설계의 24개 노드·7개 LAN 구성, 9개 서비스/DB와 driver, 실제↔시뮬레이션 경계가 보임. | 같은 기본 설계의 모든 노드와 역할이 보임. 모든 세부 IP를 작게 압축하지 않고 선택 상세로 제공. |
| 최소 글자 | 역할·노드 이름 13 px, 본문·선택 상세 14 px 이상. 제목은 22 px 이내. | 역할·노드 이름 12 px, 선택 상세 13 px 이상. 작은 라벨로 전체 지도 유지 조건을 맞추지 않음. |
| 이름과 IP | 모든 단말의 주요 IP를 표시하고 라우터 전체 NIC는 상세 표로 제공. | 선택 경로 단말의 IP/인터페이스를 즉시 표시. 나머지는 1회 선택으로 읽음. |
| 경로 탐색 | 주요 흐름 전체가 목록에 있고 한 번 선택하면 양 끝 단말·전 홉·인터페이스·세 타임라인의 같은 요청이 연결됨. | 동일. 상세 표의 세로 스크롤은 허용하되 핵심 경로 확인에 지도 가로 스크롤을 요구하지 않음. |
| 회사 확장 | 별도 확장 fixture에서도 지역·회사별 내부 구성 미리보기를 유지. | 확대 모드로 최소 글자 크기를 지키고 전체 지도 미니맵에 현재 범위를 고정 표시. 확대 없이 모든 확장 노드의 IP를 읽을 수 있다고 약속하지 않음. |

구체적인 수동/자동 수용 절차:

1. 새 실행을 열고 **더블클릭 0회** 상태에서 지역·기업·LAN·단말·서비스/DB를 설명할 수 있어야 한다. 아이콘만 있고 역할이 없으면 실패다.
2. 흐름 선택 **1회**로 출발·도착, 실제/시뮬레이션 경계, 전체 경로, 양쪽 IP/포트, 업무·DB 상태가 보인다. 패킷 선택을 더해도 선택 요청 ID는 유지된다.
3. 노드/인터페이스 선택 **1회**로 실제 이름, IP/마스크, MAC, up/down, 연결 상대, 근거 시각을 읽을 수 있다. 원본 inspector 열기는 별도의 선택적 동작이다.
4. 지역·기업 이름이 같은 단말 이름을 구별한다. `server`라는 라벨만 반복되면 실패다. 긴 이름은 중요 구별부를 보존하고 전체 경로를 상세/tooltip으로 제공한다.
5. 선은 실제 포트 앵커에서 시작·끝난다. 관계없는 노드 위로 지나가서 연결처럼 보이면 실패다. 불가피한 교차에는 bridge-over/gap을 쓰며 접합점 표시를 붙이지 않는다. 선 색만으로 물리선·흐름선을 구분하지 않는다.
6. 기본 화면과 선택 화면을 두 해상도에서 각각 캡처한다. 텍스트 bounds 교차, 노드 bounds 교차, 비인접 노드와 선의 교차를 검사하고 실제 화면에서 판독한다. 픽셀 동일성 테스트만으로 가독성을 승인하지 않는다.
7. 실행 시작 전 송신·수신·DB 처리량이 증가하지 않는다. 미조회 DB를 `0건 정상`으로 표시하지 않는다. 클릭·필터 변경·창 크기 변경이 원본 시뮬레이션/DB 결과를 바꾸면 실패다.
8. 서비스 종료, DB 중단, 캡처 중단 때 해당 계측의 실패·마지막 성공 시각·미확인 범위가 드러난다. 오류가 대시보드 밖 로그에만 있으면 실패다.

## 7. 실제 Docker 경로와 준비 상태

이번 읽기 전용 조회에서는 Docker client/server 29.7.2, native WSL Ubuntu 데몬, `/var/lib/docker`, `/dev/net/tun`을 확인했다. 이 정보는 에뮬레이션 경로의 동작 시험을 대신하지 않는다. INET의 [기능 상태](https://github.com/inet-framework/inet/blob/v4.5.4/.oppfeaturestate#L49)는 NetworkEmulationSupport/Examples/Showcases가 false다.

설계 후보는 endpoint마다 **독립적인 IP 없는 2포트 Linux 브리지 + TAP + 컨테이너 veth**를 두는 구조다. 서로 다른 측정 endpoint를 같은 Linux/Docker 브리지에 연결하지 않는다. 그 사이의 스위칭·라우팅은 시뮬레이션에서 수행한다. 컨테이너의 다른 NIC, Docker 기본 경로, published port, localhost 주소, 공용 DNS 이름이 우회 경로를 만들지 않도록 실제 라우팅/리스닝 주소를 검증한다.

INET의 [videostreaming 설명](https://github.com/inet-framework/inet/blob/v4.5.4/showcases/emulation/videostreaming/doc/index.rst#L59)에도 동일 호스트의 두 주소 사이 패킷이 loopback으로 우회하는 문제가 명시되어 있다. 예제의 NAT를 그대로 복사하는 대신 이 프로젝트의 namespace·경로 설계에서 우회가 없는지 확인한다.

필수 준비 게이트:

- 고정한 INET 빌드에서 실제 Ext 모듈과 RealTimeScheduler를 로딩할 수 있어야 한다. [ExtEthernetTapDevice](https://github.com/inet-framework/inet/blob/v4.5.4/src/inet/emulation/linklayer/ethernet/ExtEthernetTapDevice.ned#L21)의 device/namespace를 실제 TAP에 대응시킨다.
- 필요한 권한, 장치 소유, MTU, 주소·route·ARP 정책, offload/체크섬 처리를 확인한다. 설치된 [실연동 예제](https://github.com/inet-framework/inet/blob/v4.5.4/showcases/emulation/videostreaming/omnetpp.ini#L1)는 RealTimeScheduler와 computed CRC/FCS를 사용한다.
- 컨테이너의 업무 리스너·DB 리스너는 정해진 데이터 경로로만 접근되어야 한다. 관리용 Docker exec는 생성·초기화·검증 용도로만 사용하고 측정 업무 수행에 쓰지 않는다.
- 양쪽 TAP와 주요 시뮬레이션 구간에서 같은 TCP 연결의 양방향 증거를 수집한다. real-time lag 허용값은 측정 목적에 맞게 먼저 정하고 초과 구간을 표시한다.
- **시뮬레이터를 멈추거나 지정 링크를 차단했을 때 새로운 측정 요청이 성공하면 실패**다. 연결 재사용·이미 커밋된 요청·캐시 응답을 제외하기 위해 새 requestId와 새 연결도 사용한다.
- 준비 실패 시 real 모드를 실패로 종료한다. mock/합성 UDP로 자동 대체하지 않는다. 별도 mock 모드가 필요하면 사용자가 구분하여 선택하고 보고서도 분리한다.

## 8. 소스·생성기·검증 설계

### 8.1 책임과 자료 구조

선언하는 토폴로지/서비스 배치와 관측된 실행 상태를 구분한다. 선언 입력에는 안정적인 노드 ID, 역할, 회사/지역, 연결 양 끝, 주소 계획, 서비스 배치, 측정 대상 흐름, 업무 계약만 둔다. 실행 후에는 실제 NED 객체·OS NIC·컨테이너 ID·서비스 버전·DB 스키마 버전을 연결한 inventory를 생성한다.

생성기가 필요하다면 이 선언에서 NED 배치·주소 구성·Docker 배치·지도상의 객체 ID 매핑을 일관되게 산출한다. Python 표준 라이브러리 수준으로 충분한 일을 별도 프레임워크로 만들지 않는다. 알 수 없는 역할을 일반 서버 아이콘으로 조용히 대체하거나, 누락 IP를 임의로 채우지 않는다. 입력 검증에서 구체적인 위치와 이유를 보고한다.

관측 이벤트는 `schemaVersion, runId, eventSeq, sourceKind, sourceId, observationTime, simTime?, wallTime?, requestId?, attemptId?, connectionKey?, packetKey?, interfaceId?, eventType, payload`처럼 선택 필드의 의미가 정해진 계약을 가진다. SQL 비밀번호·인증 토큰·민감 요청 내용은 UI/manifest에 넣지 않는다. raw packet/로그의 보관·필터링 범위는 실험 데이터 요구에 맞게 명시한다.

같은 생성기가 만든 `expected.json`과 `actual.json`의 동일성만 확인하는 테스트는 독립 검증이 아니다. 검증기는 실제 NED gate graph·OS route·PCAP·서비스 로그·DB SELECT를 읽는다. 소규모 hand-reviewed 기대 경로와 그래프 불변조건을 별도로 유지한다.

### 8.2 반드시 실패시켜야 하는 시험

| 상황 | 관측해야 할 사실 | 실패 기준 |
|---|---|---|
| 시뮬레이션 링크 절단/OMNeT++ 정지 | 새 TCP 요청이 timeout/실패하고 신규 업무·DB 쓰기가 진행되지 않음 | 새 requestId가 DB에 성공 저장되면 우회로 간주 |
| 지연 주입 | 실제 요청 왕복과 해당 TCP 교환의 지연이 주입 구간에 대응하여 증가 | UI 시간만 바뀌거나 실제 앱 응답 시간이 변하지 않음 |
| 손실/재전송 | PCAP에서 재전송을 보고 동일 업무의 재시도/결과를 구분 | TCP 패킷 개수만큼 업무/DB 행이 늘어남 |
| 응답 유실 후 재시도 | 같은 requestId의 유일한 업무 결과와 DB 레코드, attemptId 증가 | 중복 커밋·중복 시험 수행 또는 성공 응답만 보고 판단 |
| DB 트랜잭션 rollback | 별도 SELECT에서 미커밋/롤백 데이터가 보이지 않음 | 앱 로그의 저장 시도만으로 `저장 완료` 표시 |
| 커밋 후 서비스 crash | 재시작 후 해당 행이 남고 동일 요청은 중복 변경하지 않음 | UI 메모리 초기화와 함께 DB 상태가 사라짐/증가 |
| DB 컨테이너 재시작 | 명명된 볼륨의 데이터가 남고 실제 재조회로 복원됨 | 프로세스가 다시 떠 있다는 사실만으로 영속성 통과 |
| 캡처/로그 수집 중단 | 근거가 불완전하다는 상태와 누락 구간 | 조용히 마지막 정상 경로·카운터를 최신으로 표시 |
| 오래된 바이너리/다른 run 파일 혼합 | 입력·빌드·실행 ID 불일치 검출 | 패킷 수가 맞는다는 이유로 승인 |
| 이름 중복/회사 수 증가/주소 중복 | 안정 ID·충돌 검출, 실제 인스턴스 기반 목록 | company[0]에만 고정된 지도 또는 중복 IP를 정상 표시 |
| 창 확대·필터·Qtenv/Cmdenv 비교 | 표시 선택이 네트워크·업무·DB 결과를 바꾸지 않음 | UI refresh에서 이벤트/상태 전이가 발생 |

실서비스 시험은 실제 컨테이너·실제 TCP·실제 DB를 사용한다. 순수 파서·레이아웃·상태 집계 단위 시험은 작은 fixture로 가능하지만 통합 통과를 대신하지 않는다. 실패 데이터 fixture는 실제 관측에서 한 근거를 제거/중복/오염시킨 경우를 포함하고 기대 실패 이유를 검사한다.

### 8.3 구체적인 코드 품질 검토 목록

- [ ] 시작 화면에서 제목·설명문 대신 실제 내부 구성과 측정 데이터를 볼 수 있는가? 숨긴 정보 때문에 다단계 더블클릭을 요구하지 않는가?
- [ ] 카드에 적힌 DB·빌드·시험 역할에 대응하는 실제 프로세스와 확인 가능한 결과가 있는가? UdpSink/타이머를 서비스라고 이름만 바꾸지 않았는가?
- [ ] 선택한 모든 노드·선·포트가 실제 객체/게이트/OS 인터페이스 ID로 역추적되는가? 고정 좌표 그림이 연결 관계의 원본이 되지 않는가?
- [ ] 현재 PacketPathRecorder의 합성 접두어·정확한 클래스 문자열 비교를 실서비스 범용 수집기처럼 재사용하지 않았는가?
- [ ] `sent - received`를 즉시 `lost`라고 표시하지 않는가? 진행 중, timeout, 관측 누락, 확정 drop을 구분하는가?
- [ ] UI에 하드코딩한 500/100/100, 임의 지연, DB 건수, 정상 초록색 fallback이 없는가?
- [ ] 초 단위 sleep 이후 `COMPLETED`로 바꾸거나 테스트 성공 전에 DB 결과를 미리 쓰지 않는가?
- [ ] 실패한 DB 조회·없는 라우트·수집기 정지를 0/빈 목록/정상 기본값으로 숨기지 않는가?
- [ ] source 변경 후 사용되는 바이너리의 빌드 대응 관계가 확인되는가? 매 실행 전체 OMNeT++ 재빌드로 이를 우회하지 않는가?
- [ ] watcher/listener 해제와 figure associatedObject 수명, 모델 재시작 시 ID/포인터 갱신을 처리하는가?
- [ ] UI 갱신에 동기 Docker/DB 호출, 무제한 파일 읽기, 무제한 패킷 누적이 없는가? 표시는 최근 구간으로 제한하고 원본은 별도 보관하는가?
- [ ] 테스트가 코드와 같은 상수를 복제하거나 자기 생성 결과만 비교하지 않는가? 우회·rollback·재시도·영속성 실패를 실제로 검출하는가?
- [ ] 기존 기능·프레임워크를 복제하기 전에 설치된 Qtenv/INET 기능으로 해결되는지 확인했는가? 추가 Inspector의 필요성과 버전 결합 범위를 설명할 수 있는가?
- [ ] 문서의 `완료/실제/검증됨` 표현마다 실행 ID·로그·PCAP·SELECT 또는 화면 근거가 있는가? 설계 목표와 이미 구현된 사실을 섞지 않았는가?

## 9. 아직 검증되지 않은 설계 가정

- 전용 Inspector를 동적 GUI 라이브러리로 등록하는 방안은 설치 소스의 확장 지점에 근거한 설계다. Qt/Qtenv ABI, 초기 표시 방법, native 패널과의 결합은 아직 빌드·실행으로 검증하지 않았다.
- 1366×768에서 실서비스 기본 설계의 24개 노드와 경계를 판독 가능하게 배치할 수 있다는 것은 수용 목표다. 실제 서비스 수가 늘면 정확한 화면 밀도를 다시 검토해야 한다. 글자를 줄여 목표를 충족했다고 하지 않는다.
- 독립 TAP/브리지/namespace 후보의 권한·라우팅·직렬화·부하 성능은 실제 연결 시험 전이다. Docker 접근 가능성과 TUN 존재는 준비의 일부다.
- live 업무의 목표 지연·허용 clock lag·재시도 정책·DB 스키마·구체 업무 명령은 통합 설계에서 고정해야 한다. 이 문서는 임의의 성능 수치나 실측 업무 시간을 채우지 않는다.
- 기존 합성 모델의 성공 결과는 독립 회귀 자료로 보존한다. 실제 서비스 모드의 불완전한 구현을 합성 결과로 대체하지 않는다.

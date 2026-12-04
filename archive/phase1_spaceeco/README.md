# 위성산업 디지털 트윈: WSL 1단계 네트워크 모델

이 폴더는 설계 재검토 전에 만든 **연결 확인용 초안**입니다. 대전·경남·전남의 기업 LAN을 연결하고, INET의 Ethernet·IPv4·UDP로 생성한 패킷이 시뮬레이션 라우터를 거쳐 목적지 애플리케이션에 도착하는지 검증합니다. Baseline 700개, Scaled 800개, Demo 24개의 송수신 및 전체 IPv4 경로 자동 검증을 통과했습니다. 실제 Docker·DB·시험 업무는 포함하지 않습니다.

이후 작업은 [실제 Docker·네트워크·업무 통합 설계](../../docs/design/02_docker_network_workflow_design.md)로 이어졌고, 현재 주 실행은 [live_ot](../../live_ot/README.md)입니다. 이 초안의 구현·화면 개선은 멈추고, 실제 DB와 클릭 전에 내부 구성이 보이는 Qtenv 개요를 먼저 설계했습니다. 아래 계층 탐색법은 보존한 초안의 사용법이며 새 화면의 수용 기준을 충족한 결과가 아닙니다.

## 실행 환경과 위치

| 항목 | 기본 설정 |
|---|---|
| 실행 환경 | WSL Ubuntu, OMNeT++ 6.0.3, INET 4.5.4 |
| 모델 폴더 | 저장소의 `phase1_spaceeco/` |
| OMNeT++ | `~/omnetpp-6.0.3` (`SPACE_ECO_OMNET_ROOT`) |
| INET | `~/inet-4.5.4` (`SPACE_ECO_INET_ROOT`, 에뮬레이션 빌드가 아닌 설치본) |
| 실행 시간 / 시드 | 시뮬레이션 30초 / `seed-set = 0` |

WSL 터미널에서 저장소 루트를 기준으로 다음과 같이 실행합니다. 기존 OMNeT++·INET 설치가 빌드되어 있어야 합니다.

```bash
cd phase1_spaceeco
./scripts/build.sh
./scripts/run.sh Baseline Cmdenv
./scripts/run.sh Scaled Cmdenv
./scripts/run.sh Demo Cmdenv
```

`build.sh`는 패킷 경로 기록기 라이브러리를 빌드합니다. `run.sh`는 환경 설정, 실행별 결과 폴더 생성, 입력 manifest 저장, 시뮬레이션 실행을 수행하며, `Cmdenv` 실행이 정상 종료되면 자동 검증까지 실행합니다. C++ 코드를 수정한 뒤에는 `build.sh`를 다시 실행하세요. 결과 폴더는 기본적으로 `results/날짜-시각-설정명-프로세스번호/`에 생성됩니다.

설치 경로나 저장 위치를 바꾸려면 `SPACE_ECO_OMNET_ROOT`, `SPACE_ECO_INET_ROOT`, `SPACE_ECO_RESULTS_DIR`를 지정할 수 있습니다. 빌드 병렬 수는 `SPACE_ECO_BUILD_JOBS`이며 기본값은 2입니다. 결과 폴더를 직접 지정할 때는 실행마다 새 경로를 사용하세요. `run.sh`는 `simulations/`로 이동한 뒤 이 경로를 만들므로 상대 경로 대신 절대 경로를 지정합니다.

```bash
SPACE_ECO_RESULTS_DIR="$PWD/results/my-baseline" \
    ./scripts/run.sh Baseline Cmdenv
```

## Qtenv로 네트워크 보기

WSL GUI가 표시되는 환경에서 실행합니다.

```bash
cd phase1_spaceeco
./scripts/run.sh Demo Qtenv
```

1. 최상위 화면에서 `daejeon`, `gyeongnam`, `jeonnam` 중 하나를 더블클릭합니다.
2. `company[0]`을 더블클릭하면 기업 라우터와 `office`, `work`, `test` LAN이 보입니다.
3. `work` 등을 더블클릭하면 `lanSwitch`, `workstation`, `server`를 확인할 수 있습니다.
4. **Run(F5)**으로 패킷 애니메이션을 실행합니다. 이 단축키는 설치된 OMNeT++ 6.0.3의 Qtenv 설정에서 확인했습니다. 초기 10초는 트래픽 시작 전의 관찰 구간입니다.

`Demo`는 Baseline과 같은 경로에서 전송 간격을 늘린 표시용 설정입니다. 화면에서 실행을 중단하면 완료된 검증 결과가 생기지 않을 수 있습니다. `Qtenv` 실행 후에는 검증기가 자동 실행되지 않으므로, 시뮬레이션을 끝까지 실행한 뒤 출력된 결과 폴더로 직접 검증할 수 있습니다.

```bash
python3 tools/verify_results.py --config Demo --results results/<출력된-결과-폴더>
```

## 구성과 트래픽

각 지역은 `regionalRouter`와 기업 배열 `company[]`를 갖습니다. 기업 하나에는 `edgeRouter`와 세 LAN(`office`, `work`, `test`)이 있고, LAN마다 Ethernet 스위치 1개와 호스트 2개가 있습니다. Baseline은 지역별 1개 기업, 총 **라우터 7개·스위치 9개·호스트 18개**입니다. Scaled는 지역별 2개 기업, 총 **6개 기업·라우터 10개·스위치 18개·호스트 36개**입니다.

| 설정 | Artifact | TestResult | Telemetry | ScaledArtifact | 합계 |
|---|---:|---:|---:|---:|---:|
| Baseline | 500 | 100 | 100 | 0 | 700 |
| Scaled | 500 | 100 | 100 | 100 | 800 |
| Demo | 10 | 4 | 10 | 0 | 24 |

| 흐름 | 송신 애플리케이션 → 수신 애플리케이션 | 페이로드 |
|---|---|---:|
| Artifact | `daejeon.company[0].work.workstation.app[0]` → `gyeongnam.company[0].test.server.app[0]` | 1200 B |
| TestResult | `gyeongnam.company[0].test.server.app[1]` → `daejeon.company[0].work.workstation.app[1]` | 256 B |
| Telemetry | `jeonnam.company[0].work.workstation.app[0]` → `daejeon.company[0].office.server.app[0]` | 256 B |
| ScaledArtifact | `daejeon.company[1].work.workstation.app[0]` → `gyeongnam.company[1].test.server.app[0]` | 1200 B |

Artifact의 실제 IPv4 경로는 아래와 같습니다. TestResult는 역방향이며, Telemetry는 전남 업무 호스트에서 대전 사무 서버로 이동합니다.

```text
daejeon.company[0].work.workstation
  → daejeon.company[0].edgeRouter
  → daejeon.regionalRouter
  → wanCore
  → gyeongnam.regionalRouter
  → gyeongnam.company[0].edgeRouter
  → gyeongnam.company[0].test.server
```

주소는 `simulations/addressing.xml`에 고정합니다. 대전은 `10.10.*.*`, 경남은 `10.20.*.*`, 전남은 `10.30.*.*`를 사용합니다. `company[0]`의 office/work/test 서브넷은 각각 세 번째 자리 1/2/3, `company[1]`은 11/12/13입니다. 각 /24 LAN에서 게이트웨이는 `.1`, workstation은 `.10`, server는 `.20`입니다. 예를 들어 Artifact의 양 끝은 `10.10.2.10 → 10.20.3.20`입니다. WAN은 `10.0.1.0/30`, `10.0.2.0/30`, `10.0.3.0/30`을 사용하며, 기업 상향 연결도 별도 /30으로 나눕니다. INET configurator가 정적 경로를 구성합니다.

링크는 1 Gb/s Ethernet입니다. WAN 길이 100/200/250 km, 지역–기업 10 km 등은 시나리오 가정이며 실제 통신망의 측정값이 아닙니다. `companyCount`를 늘릴 수 있는 재사용 구조지만, 고정 주소와 자동 검증 시나리오는 현재 지역별 1개 및 2개 기업 구성을 대상으로 합니다.

## 입력과 검증 결과

| 파일/폴더 | 역할 |
|---|---|
| `ned/spaceeco/` | 전체 네트워크·지역·기업·LAN 계층과 기록기 선언 |
| `simulations/omnetpp.ini` | Baseline/Scaled/Demo 트래픽, 기록 설정 |
| `simulations/addressing.xml` | 고정 IPv4 주소 |
| `src/PacketPathRecorder.cc` | 패킷을 변경하지 않는 수동 관찰 기록기 |
| `scripts/` | WSL 환경, 빌드, 실행 |
| `tools/write_manifest.py` | 입력 및 모델 라이브러리 SHA-256, 설치 버전·리비전 기록 |
| `tools/verify_results.py` | 설정별 패킷 수·전체 경로·도착·지연 검사 |

검증에 사용한 완료 결과는 `results/baseline-validation/`, `results/scaled-validation/`, `results/demo-validation/`에 있습니다. 각 폴더의 `summary.md`가 사람이 읽는 결과이고 `verification.json`이 구조화된 검사 결과입니다.

| 출력 | 내용 |
|---|---|
| `manifest.json` | 설정명, 시드, 환경, 입력 파일과 라이브러리 해시 |
| `run.log` | 실행 로그 |
| `<설정>-paths.csv` | 실제 관찰한 패킷별 IPv4 경로와 애플리케이션 도착 |
| `<설정>-0.sca` | 송수신 수 등 스칼라 통계 |
| `<설정>-0.vec`, `.vci` | 기록을 활성화한 시계열 통계와 인덱스 |
| `<설정>-ipv4-config.xml` | configurator가 구성한 주소·경로 |
| `verification.json`, `summary.md` | 자동 검증 결과, 흐름별 패킷 수·경로·지연 |

CSV 열은 `time,event,node,module,packet,bytes,treeId`입니다. `ipv4Origin`은 송신 호스트의 IPv4 진입, `ipv4Receive`는 이후 라우터와 수신 호스트의 IPv4 진입, `appReceived`는 목적지 `UdpSink` 수신입니다. `node`는 네트워크 루트 아래 실제 호스트·라우터 경로이고, `treeId`로 같은 메시지를 연결합니다. `bytes`는 관찰 계층의 현재 길이이므로 IPv4 계층과 애플리케이션 계층에서 다를 수 있습니다. 투명한 Ethernet 스위치는 IPv4 홉에 나타나지 않습니다.

검증기는 모든 패킷에 대해 예상 송수신 수, 이름과 메시지 트리의 일관성, 전체 IPv4 노드 순서, 송신 시각, 양수의 네트워크 지연, 수신 페이로드 길이, 정확히 한 번의 목적지 도착을 검사합니다. CSV와 애플리케이션 스칼라 수신 수도 대조합니다. 결과의 지연은 이 고정된 합성 시나리오의 값이며, 실제 시스템의 성능 보장이나 통계적 추정으로 해석하지 않습니다.

## 현재 모델의 범위와 다음 단계

현재 완료 범위는 **계층형 네트워크 구성, 실제 INET 패킷 송수신, 기업 수 확장 예제, 재현 가능한 실행 기록과 시나리오별 검증**입니다. 개발·제조·시험·운용은 지역·LAN·트래픽의 역할 이름으로 표현합니다.

`TestResult`는 정해진 시간에 독립적으로 전송됩니다. Artifact 수신이나 실제 시험 완료로 발생하는 응답은 아직 구현하지 않았습니다. 실기업 데이터, 외부 장비의 실시간 상태, 제조·시험 서비스, Docker 연동 에뮬레이션, 위성 궤도·무선 채널, VLAN·ACL도 후속 단계입니다. office/work/test는 서로 다른 라우팅 서브넷이며 접근 제어 정책을 구현한 보안 구역은 아닙니다.

원 설계의 단일 기준 데이터(SoT) 기반 생성기와 범용 검증 프레임워크는 다음 단계입니다. 현재 입력은 NED·INI·XML로 관리하고 검증기는 위 세 가지 고정 시나리오를 확인합니다. 다음 확장에서는 기업·서비스 정의를 기준 데이터로 통합하고, 실제 작업 완료와 응답의 인과관계 및 외부 시스템 연동을 추가할 수 있습니다.

위 후속 단계 가운데 SoT 기반 생성기, 실제 컨테이너 연동, 방화벽 ACL, 위성 궤도·S밴드 링크는 이후 단계([pilot_a](../pilot_a/README.md), [live_02](../live_02/README.md), [live_ot](../../live_ot/README.md))에서 구현했습니다. 이 초안 자체는 그대로 보존합니다.

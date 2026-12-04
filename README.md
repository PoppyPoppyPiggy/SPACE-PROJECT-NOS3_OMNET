# 위성산업 OT/ICS 네트워크 디지털 트윈 · OMNeT++ × NASA NOS3

위성 개발, 제작·시험(AIT), 지상국 운용을 수행하는 세 기관의 망을 OMNeT++ 6 / INET 4.5로 재현한 네트워크 디지털 트윈이다. 구성 요소는 세 가지다.

- **망 트윈**: YAML 단일 원천(SoT)에서 생성한 OMNeT++ 모델이다. 라우터, 방화벽 7대, RSTP 링, S밴드 우주 링크로 구성된다.
- **실제 Docker 컨테이너 25개**: 망 트윈을 경유해 실제 패킷을 송수신한다.
- **NASA NOS3 위성(cFS·42)**: 지상국 COSMOS가 송신한 명령이 망 트윈과 우주 링크를 거쳐 비행 소프트웨어(cFS)에 도달하고, 텔레메트리는 같은 경로로 COSMOS에 수신된다.

모든 패킷은 Qtenv와 웹 콘솔에서 계층별로 확인한다.

![Qtenv에 표시한 OT/ICS 구조. 노드 위 글자 = 실시간 허용·차단 수, 지상국 안테나 지향각, 위성 앙각](docs/images/qtenv_live_ot.png)

<sub>Qtenv 실시간 화면(교신 중). 녹색 점 = 실제 Docker 컨테이너, 보라 화살표 = OT·우주 트래픽, 방화벽 위 글자 = 허용·차단 수, 지상국 글자 = 안테나 지향각과 위성 앙각.</sub>

## 처음 15분

실행 한 번의 결과는 실행 폴더 하나에 저장되고, 웹 콘솔·시나리오·실험이 그 폴더를 읽는다.

처리 순서: `sot/ot_target`(YAML) → `run.sh gen` → `live_ot/simulations/generated/` → Qtenv(`model/`) ⇄ 컨테이너·NOS3 → `live_ot/results/<실행>/` → 콘솔 · 시나리오 · 실험

| 폴더 | 내용 | 시작 |
| --- | --- | --- |
| [`sot/ot_target/`](sot/ot_target/) | 현재 실행하는 구조의 단일 원천: `topology`(장비·링크) · `ipam`(주소) · `policy`(관로·정책 흐름) · `explain`(화면 문구·SPARTA 대응) · `view`(구조도 배치) | 수정 후 `./live_ot/scripts/run.sh gen` |
| [`sot/`](sot/) | 그 밖의 단일 원천: `current_02`(이전 02 구조, 비교 기준선), `pilot_a`(최소 구조, 생성기 시험), 스키마, OT 규칙 | – |
| [`live_ot/`](live_ot/README.md) | 주 실행: OT 구조 56노드, 실제 컨테이너, 우주 구간, NOS3 연계, Qtenv | [빠르게 시작](#빠르게-시작) |
| [`model/`](model/) | 프로젝트 OMNeT++ 모델(`libdtwin.so`): 상태 기반 방화벽, 실시간 스케줄러, 궤도·안테나·지구 차폐·열잡음·우주 링크 MAC | `make -C model/src MODE=release` |
| [`tools/`](tools/) | 설치 점검·INET 빌드(`setup/`), 생성기, 구조 검사기(G1–G12), 실행 폴더 읽기(`runs.py`), 패킷 콘솔(CLI), Qtenv 설정, 우주 구간·NOS3 동기화, INET 패치 | `./tools/setup/doctor.sh` |
| [`console/`](console/README.md) | 웹 콘솔(aiohttp + 순수 JS) | `./console/run.sh` |
| [`scenarios/`](scenarios/README.md) | 공격 시나리오(파일 하나에 시나리오 하나)와 실행·판정기 | `python3 scenarios/run.py <파일>` |
| [`experiments/`](experiments/README.md) | 실험(E1·E4·E6): 실행 폴더의 기록에서 수치와 보고를 산출한다 | `python3 experiments/e4_controls.py` |
| `live_ot/results/<실행>/` | 실행 폴더: pcap, 차단 기록, 판정, 보고 | [저장 항목](experiments/README.md#실행-폴더의-저장-항목) |
| [`tests/`](tests/) | 시험(pytest). 기본 실행은 느린 묶음을 뺀다. 느린 묶음은 `-m slow`, 전부는 `-m "slow or not slow"` | `python3 -m pytest -q` |
| [`docs/`](docs/) | 실험 안내서(손 실습 1–12), 설계·검토·조사 문서, 논문 초안, 구조도, 화면 캡처 | [테스트베드 계획 §3](docs/design/04_testbed_plan.md) |
| [`archive/`](archive/README.md) | 이전 단계(합성 UDP 초안, 첫 실제 컨테이너 파일럿, 02 구조 실행). 보관용이며 실행·수정하지 않는다 | 열람만 |

**목적별 읽는 순서**

- **시나리오 작성**: [scenarios/README.md](scenarios/README.md)의 점검표 → [용어집](GLOSSARY.md) → `sot/ot_target/policy.yaml`과 `explain.yaml`
- **구조 검토**: [테스트베드 계획](docs/design/04_testbed_plan.md) §3(구조, 실제 구성요소와 모의 구성요소의 구분) → [실행 폴더의 저장 항목](experiments/README.md#실행-폴더의-저장-항목)
- **첫 실행**: [사용설명서](docs/wiki/User-Guide.md)가 설치 점검부터 종료까지를 사용 순서대로 안내한다(콘솔의 위키 탭에서도 읽는다). 요약은 [설치 요건](#설치-요건) → [빠르게 시작](#빠르게-시작)이다. 설치 상태는 `./tools/setup/doctor.sh`로 먼저 점검한다

## 주요 화면

| | |
| --- | --- |
| ![웹 콘솔 NOS3 탭](docs/images/console_nos3.png) | ![시나리오 탭의 망 정책 표: 막아야 할 경로 카드](docs/images/console_flows.png) |
| **NOS3 탭.** 상향(운용자 명령 → 위성)과 하향(위성 텔레메트리 → COSMOS) 경로의 구간별 패킷 수. 구간마다 누적·초당·이전 구간 대비·손실·최근 관측을 표시한다 | **시나리오 탭의 망 정책 표.** 막아야 할 경로 카드 = 차단 실패 시 영향, 원칙과 SPARTA 기법, 경로, 결과와 근거. 이 표는 망 경계 통과 여부만 확인하며, 운용 영향은 영향 판정에서 다룬다 |
| ![NOS3 텔레메트리 패킷 상세](docs/images/console_packet_nos3.png) | ![SQL 질의 해석](docs/images/console_packet_sql.png) |
| **패킷 상세.** TM 전송 프레임, SDLS 보안 헤더, cFS 텔레메트리 필드(42가 계산한 GPS 위치·속도)의 계층별 해석 | **업무 DB 트래픽.** 개발 업무 서버 → 개발 DB의 실제 SQL 질의가 망 트윈을 경유한다 |
| ![셸 탭의 운용자 자리 카드](docs/images/console_shell.png) | ![컨테이너별 트래픽](docs/images/console_node_traffic.png) |
| **셸 탭.** 자리 카드 = 이 자리의 목표, 단계별 작업, 사용할 수 있는 근거. [셸 열기]는 컨테이너 내부의 실제 셸을 열고, 빠른 명령(정상 운용 연결, 네트워크 점검, 장비 명령·직접 송신)을 선택하면 셸에 입력된다 | **노드 탭.** 컨테이너 상태, 송신·수신 패킷 수, 종류별 트래픽, 통신 상대. 망 정책 표를 펴면 그 노드의 정책 흐름도 표시한다 |
| ![NOS3 42 지도](docs/images/nos3_42_map.png) | ![COSMOS 명령·텔레메트리 서버](docs/images/nos3_cosmos.png) |
| **NOS3 42.** 망 트윈과 같은 궤도의 위성과 고흥 지상국(Goheung GS) | **COSMOS.** RADIO 인터페이스(우주 링크)의 수신 바이트 수 |

NOS3 탭 화면의 수치: 지상국 수신은 위성 송신 TM 프레임의 9.2%다. 위성은 교신 구간 밖에서도 송신하므로 이 값은 손실률이 아니다. COSMOS 수신의 17%도 패킷 수를 프레임 수로 나눈 값이므로 손실률이 아니다(프레임의 대부분은 유휴 프레임이다). 구간별 전달률은 실험 E6가 패킷 단위로 대조해 계산한다.

![웹 콘솔 전체 화면: 네트워크 그래프, 교신 띠, 패킷 탭](docs/images/console_full.png)

## 재현 범위

- **단일 원천(SoT) 기반 생성.** 장비·링크·주소·구역·정책 흐름을 [`sot/ot_target/`](sot/ot_target/)의 YAML에서 정의한다. 생성기가 NED, 주소 구성, 방화벽 규칙, TAP 접속 스크립트, 구조도를 생성하고, 검사기가 구조 불변식(G1–G12)을 확인한다.
- **실제 컨테이너 ↔ 망 트윈.** 업무 서버·DB, OT·우주 장비 프로토콜 모의기, NOS3 경계 노드가 veth–TAP으로 INET에 연결된다. 정책 흐름 47개(정상 운용 연결 28, 막아야 할 경로 19)의 결과를 실제 연결 시도(흐름 프로브)로 확인한다.
- **OT/ICS 구조.** Purdue 수준(L0–L4), IEC 62443 구역·관로, DMZ, 상태 기반 방화벽(ACL·연결 추적·IP 단편 추적·차단 기록), L1 RSTP 링 2개.
- **우주 구간.** 550 km 태양동기궤도 위성, 지상국 조향 안테나, 지구 차폐, 열잡음, S밴드 링크. 우주 링크는 위성 앙각이 차폐각(5°)보다 높은 교신 구간에서만 연결된다.
- **NASA NOS3 연계.** 명령은 COSMOS → CryptoLib(SDLS) → S밴드 → radio-sim → cFS 순서로 전달되고, 텔레메트리는 역방향으로 전달된다. 42(궤도 동역학)의 시각과 궤도를 망 트윈의 궤도에 동기화한다(시각 차 0.1 s 이내, 위치 차 약 1 km). NOS3 시각 구동기는 시각 드리프트를 제거한 사본을 사용하므로 시간이 지나도 시각 차가 커지지 않는다.
- **웹 콘솔.**
  - 시뮬레이션 시계(실행 중·멈춤·종료, 시간 한도)
  - 패킷의 계층별 해석(HTTP, PostgreSQL, CCSDS, Modbus, ACU, NOS3 프레임)
  - 방화벽 차단 기록
  - 정책 흐름의 결과와 근거(망 정책 표), 시나리오 탭의 두 판정
  - 컨테이너 셸과 빠른 명령
  - pcap 내려받기(패킷 탭의 [pcap 받기])와 Wireshark 실시간 스트림(명령은 `console/README.md`)
  - 교신 띠
  - NOS3 구간별 집계

## 구성

```mermaid
flowchart LR
  subgraph SOT["단일 원천 sot/ot_target"]
    TOPO["topology.yaml<br>장비·링크"]
    IPAM["ipam.yaml<br>주소"]
    POL["policy.yaml<br>관로·규칙·흐름"]
  end
  GEN["생성기 tools/gen<br>NED · 주소 구성 · 방화벽 규칙<br>net-up/down"]
  subgraph SIM["INET 시뮬레이션 · Qtenv 실시간"]
    NET["라우터 · 방화벽 7대 · RSTP 링"]
    RF["지상국 안테나·RF ⇄ S밴드 ⇄ 위성 RF"]
  end
  subgraph DOCKER["실제 Docker 컨테이너 25개"]
    BIZ["업무 서버·DB 12"]
    OT["OT·우주 장비 9"]
    EDGE["NOS3 경계 3<br>COSMOS · CryptoLib · radio-sim"]
    ATK["공격자 호스트 1<br>보안 시험용"]
  end
  subgraph NOS3["NOS3 위성 내부 18개"]
    FSW["cFS 비행 SW"]
    S42["42 궤도·자세"]
    SIMS["장치 시뮬레이터 14"]
  end
  CON["웹 콘솔 console/<br>패킷 · 판정 · 셸 · NOS3"]
  SOT --> GEN --> SIM
  DOCKER <-->|"veth ⇄ TAP"| SIM
  EDGE <-->|"NOS3 내부망"| NOS3
  SIM -->|"pcap · 차단 기록"| CON
  CON -->|"docker exec · nos3.sh"| DOCKER
```

## 망 구조

![OT/ICS 목표 구조](docs/diagrams/ot_target.png)

세 기관의 망과 우주 구간으로 구성되며, 기관 간 연결은 사업자 WAN을 경유한다. 바닥판 색 = Purdue 수준.

| 기관 | 구역(Purdue 수준) | 실제 컨테이너 |
| --- | --- | --- |
| DT&E 클러스터 · 개발기관 | 기업 업무(L4) | 업무 요청 단말, 개발 업무 서버, 개발 파일 저장소, 개발 DB, 공격자 호스트(보안 시험용, 침해 가정) |
| OT&E 클러스터 · 제조·시험기관 | DMZ(L3.5), 운영관리(L3), 감시·제어(L2), 기본 제어(L1) | 시험 DMZ 중계, 시험 업무 서버·파일 저장소·DB, 위성 시험 관제(CCS), 시설 SCADA, 위성 시험장비 EGSE, 열진공 챔버 PLC |
| 임무 운용 · 운용기관 | DMZ(L3.5), 운영관리(L3), 감시·제어(L2), 기본 제어(L1) | 릴리스 DMZ 중계, 운용 업무 서버·파일 저장소·DB, 위성 임무관제(MCS), 비행역학(FDS), COSMOS, 지상국 전단처리기(FEP), 안테나 제어기(ACU), CryptoLib |
| 우주 구간 | 위성(L0) | 위성 본체(OBC), NOS3 위성 무선(radio-sim) |

기관의 위치는 대전(개발기관)·경남(제조·시험기관)·전남(운용기관)으로 가정하며(위치 가정), 노드 ID의 접두사 `dj-`·`gn-`·`jn-`은 이 가정에서 왔다.

컨테이너 이름과 주소는 [실험 안내서](docs/EXPERIMENTS.md#컨테이너와-주소)에 있다.

## 데이터 흐름

### 업무·OT·우주 장비

```mermaid
flowchart LR
  subgraph DJ["DT&E 클러스터 L4"]
    DAPI["개발 업무 서버<br>dev-api"] -->|"F0c SQL 5432"| DDB[("개발 DB")]
    DAPI -->|"F0b HTTP 443"| DOBJ["개발 파일 저장소"]
  end
  subgraph GN["OT&E 클러스터 AIT"]
    CCS["위성 시험 관제 CCS"] -->|"O2 CCSDS TC/TM 5001"| EGSE["위성 시험장비 EGSE"]
    SCADA["시설 SCADA"] -->|"O3 Modbus/TCP 502"| PLC["열진공 챔버 PLC"]
  end
  subgraph JN["임무 운용 지상국"]
    MCS["위성 임무관제 MCS"] -->|"O5 CCSDS 5100"| FEP["지상국 전단처리기 FEP"]
    FDS["비행역학 FDS"] -->|"O6 지향 명령 5200"| ACU["안테나 제어기 ACU"]
  end
  FEP -->|"S1 UDP 8010 · 교신 중에만"| SAT["위성 본체 OBC"]
  SAT -->|"S2 UDP 8011 TM·비컨"| FEP
  DAPI -->|"F1 HTTP 443 · WAN"| TGW["시험 DMZ 중계"]
```

정책이 허용하지 않은 연결은 모두 차단된다. 예를 들어 시험 업무 서버가 개발 DB에 직접 연결을 시도하면 OT&E 클러스터 DMZ 방화벽이 패킷을 폐기하고 차단 기록을 남긴다([손 실습 2](docs/EXPERIMENTS.md#손-실습-2-다른-기관-db-직접-접속차단)).

### NOS3 명령·텔레메트리

```mermaid
sequenceDiagram
  autonumber
  participant G as COSMOS<br>(jn-gsw)
  participant F as 임무 운용 제어망<br>방화벽
  participant C as CryptoLib<br>(jn-crypto)
  participant R as 지상국 안테나·RF
  participant S as 위성 RF
  participant N as radio-sim<br>(jn-nos3)
  participant W as cFS<br>(NOS3 위성 내부)
  G->>F: C1 cFS 명령 우주 패킷 UDP 6010
  F->>C: 규칙 jn-gsw → jn-crypto:6010
  C->>R: S3 TC 전송 프레임 + SDLS 헤더 UDP 8010
  R-->>S: S밴드(교신 구간에서만)
  S->>N: TC 프레임
  N->>W: 명령(NOS Engine)
  W->>N: 텔레메트리
  N->>S: S4 TM 전송 프레임 UDP 8011(1790 B, IP 단편 2개)
  S-->>R: S밴드
  R->>C: TM 프레임
  C->>F: C2 텔레메트리 우주 패킷 UDP 6011
  F->>G: 규칙 jn-crypto → jn-gsw:6011
```

관측점은 임무 운용 제어망 방화벽(C1·C2), 지상국 안테나·RF(S3 송신·S4 수신), 위성 통신 탑재체(S3 수신·S4 송신)의 pcap이다.
웹 콘솔 NOS3 탭은 관측점별 패킷 수를 집계해 손실 구간을 표시한다. Qtenv에서 ▶▶를 누르면 NOS3 42의 궤도와 시각이 망 트윈의 궤도에 다시 동기화된다.

## 설치 요건

- Linux 또는 WSL2(사용자 네임스페이스·TAP·tc), Docker, sudo(망 연결 스크립트에만 사용)
- [OMNeT++ 6.0.3](https://omnetpp.org/)(기본 위치 `~/omnetpp-6.0.3`)
- INET 4.5.4 에뮬레이션 빌드(기본 위치 `~/inet-4.5.4-emu`): INET 4.5.4 소스(`~/inet-4.5.4`)에서 [`tools/setup/build-inet-emu.sh`](tools/setup/build-inet-emu.sh)로 빌드한다. [INET 패치](tools/inet-patches/README.md)는 자동으로 적용된다
- Python 3.10 이상: `pip install -r requirements.txt`
- [NASA NOS3](https://github.com/nasa/nos3) v1.07(기본 위치 `~/nos3`, 빌드 완료 상태). `run.sh up`은 NOS3 위성 내부 구성요소를 항상 시작하므로 NOS3가 없으면 `up`이 중단된다

설치 위치는 환경 변수 `LIVE_OMNET_ROOT`, `LIVE_INET_EMU`, `NOS3_DIR`로 변경한다.

## 빠르게 시작

저장소 루트에서 실행한다.

```bash
./tools/setup/doctor.sh                   # 빠진 설치를 먼저 확인
source ~/omnetpp-6.0.3/setenv -q && source ~/inet-4.5.4-emu/setenv -q
make -C model/src MODE=release            # 프로젝트 모델(libdtwin.so), 처음 한 번
./live_ot/scripts/run.sh gen              # SoT → 시뮬레이션 입력·접속 스크립트
./live_ot/scripts/run.sh up               # 컨테이너 25개, NOS3 위성 측, 궤도 따라가기(약 1분)
sudo ./live_ot/simulations/generated/net-up.sh    # TAP·veth 접속
./live_ot/scripts/run.sh sim Qtenv        # Qtenv가 뜨면 ▶▶(Fast)
```

다른 터미널에서 웹 콘솔을 실행한다. `run.sh`는 같은 포트에서 실행 중인 이전 콘솔을 종료하고, 서버가 준비되면 기본 브라우저로 `http://localhost:8080/?token=…`을 연다.

```bash
./console/run.sh
```

▶▶를 누르고 약 90초 뒤부터 10분 동안 위성이 지상국의 가시 범위를 통과한다(웹 콘솔의 교신 띠에 표시된다). 이 교신 구간에서 정책 흐름 전체를 흐름 프로브로 확인한다.

```bash
./live_ot/scripts/run.sh flows once
```

종료할 때는 Qtenv를 닫은 뒤 다음을 실행한다.

```bash
sudo ./live_ot/simulations/generated/net-down.sh && ./live_ot/scripts/run.sh down
```

### 재실행: WSL 창별 한 줄 명령

창 1(시뮬레이션): 실행 중인 Qtenv를 종료하고 망 연결·컨테이너·NOS3를 다시 시작하며, 모델을 빌드한 뒤 Qtenv를 연다. 도중에 sudo 암호를 입력한다. 진행 중인 실행이 있으면 결과 파일(.sca)이 완결되지 않으므로 실행이 끝난 뒤에 사용한다.

```bash
cd ~/Digital_tiwn_by_omnet && pkill -f 'opp_run.*live_ot'; sleep 3; sudo ./live_ot/simulations/generated/net-down.sh; ./live_ot/scripts/run.sh down && ./live_ot/scripts/run.sh gen && (source live_ot/scripts/env.sh && make -C model/src MODE=release) && ./live_ot/scripts/run.sh up && sudo ./live_ot/simulations/generated/net-up.sh && ./live_ot/scripts/run.sh sim Qtenv
```

창 2(웹 콘솔): 실행 시점에 제약이 없다. 새 실행이 시작되면 콘솔이 그 실행 폴더로 전환한다.

```bash
~/Digital_tiwn_by_omnet/console/run.sh
```

## 손 실습

[**실험 안내서**](docs/EXPERIMENTS.md)에 컨테이너 안에서 직접 수행하는 손 실습 12가지와 확인 위치가 있다. 모든 명령은 실제 실행에서 확인했다.

| 손 실습 | 수행 내용 | 확인 위치 |
| --- | --- | --- |
| [1. 업무 DB 쓰고 읽기](docs/EXPERIMENTS.md#손-실습-1-업무-db-쓰고-읽기) | 개발 업무 서버에서 개발 DB에 테이블을 생성하고 행을 삽입·조회한다 | 웹 콘솔 패킷 탭의 SQL 해석 |
| [2. 다른 기관 DB 직접 접속(차단)](docs/EXPERIMENTS.md#손-실습-2-다른-기관-db-직접-접속차단) | 시험 업무 서버가 개발 DB에 직접 연결을 시도한다 | 패킷 탭의 차단 행(빨강), 방화벽 차단 기록 |
| [3. 파일 저장소·DMZ 경유](docs/EXPERIMENTS.md#손-실습-3-파일-저장소와-dmz-경유-요청) | HTTP 요청이 WAN과 DMZ를 경유한다 | 패킷 경로, 정책 흐름 번호(툴팁) |
| [4. 챔버 PLC 읽기(Modbus)](docs/EXPERIMENTS.md#손-실습-4-열진공-챔버-plc-읽기modbustcp) | 시설 SCADA가 열진공 챔버 PLC의 레지스터를 읽는다 | Modbus 해석(압력·온도) |
| [5. 위성 시험 명령(CCSDS)](docs/EXPERIMENTS.md#손-실습-5-위성-시험-명령ccsds-tctm) | CCS → EGSE, MCS → FEP로 명령을 송신한다 | CCSDS TC·TM 해석 |
| [6. 안테나 지향 오차](docs/EXPERIMENTS.md#손-실습-6-안테나-지향-오차-주입) | FDS에 지향 오차를 주입해 우주 링크 단절을 확인한다 | Qtenv 지상국 표시, LOS 응답 |
| [7. 우주 링크](docs/EXPERIMENTS.md#손-실습-7-우주-링크교신-구간-안과-밖) | 교신 구간 안과 밖에서 위성에 TC를 송신한다 | 위성 응답, 교신 띠 |
| [8. NOS3 명령 송신](docs/EXPERIMENTS.md#손-실습-8-nos3-명령-송신인가된-경로) | COSMOS에서 cFS로 명령을 송신한다 | NOS3 탭의 위성 도달 |
| [9. NOS3 명령 주입(차단)](docs/EXPERIMENTS.md#손-실습-9-다른-컨테이너에서-nos3-명령-주입차단) | 다른 컨테이너에서 같은 명령 바이트를 송신한다 | 방화벽 차단 기록 |
| [10. NOS3 텔레메트리](docs/EXPERIMENTS.md#손-실습-10-nos3-텔레메트리-따라가기) | 교신 중 텔레메트리 송신을 켜고 손실 구간을 확인한다 | NOS3 탭의 하향 구간, COSMOS |
| [11. Wireshark](docs/EXPERIMENTS.md#손-실습-11-wireshark로-실시간-보기) | 관측점 pcap을 실시간 스트림으로 수신한다 | Wireshark |
| [12. 노드 추가](docs/EXPERIMENTS.md#손-실습-12-내-컨테이너-노드-더하기) | SoT에 컨테이너 노드를 추가한다 | Qtenv, 웹 콘솔 |

## 시나리오와 실험

공격 시나리오는 [scenarios/](scenarios/README.md), 실험 모듈은 [experiments/](experiments/README.md)에 있다. 목적과 근거는 [테스트베드 계획](docs/design/04_testbed_plan.md)에 있다.

```bash
python3 scenarios/run.py scenarios/sc01_supply_chain.yaml scenarios/sc02_ground_command.yaml
```

```bash
python3 experiments/e1_baseline.py && python3 experiments/e4_controls.py
```

```bash
python3 experiments/e6_impact.py
```

시나리오는 Qtenv에서 ▶▶로 시뮬레이션을 실행하는 동안 실행한다. 보고는 최근 실행 폴더(`live_ot/results/LATEST`)에 저장된다: `scenario-<id>.md`, `experiments/e1_baseline.md`, `experiments/e4_controls.md`, `experiments/e6_impact.md`(시나리오 전·중·후의 명령 지연·지터, 텔레메트리 전달률·끊김).

## 시험

```bash
python3 -m pytest -q
```

기본 실행은 느린 묶음(시뮬레이션을 돌리거나 프로세스를 띄워 기다리는 시험, `tests/conftest.py`의 `SLOW`)을 뺀다. 느린 묶음만 돌릴 때는 `python3 -m pytest -q -m slow`, 전부 돌릴 때는 `python3 -m pytest -q -m "slow or not slow"`다.

시험 대상은 구조 검사기, 생성기, 패킷 해석기(NOS3 프레임 포함), 방화벽, RSTP 링, 실시간 스케줄러, 우주 링크, Qtenv 차단 표시 필터, NOS3 시각·궤도 동기화, 웹 콘솔 서버다. OMNeT++·INET 빌드나 42 소스가 없으면 해당 시험을 건너뛴다.

## 문서

| 문서 | 내용 |
| --- | --- |
| [사용설명서](docs/wiki/User-Guide.md) | 테스트베드 개요, 용어, 설치와 실행, 웹 콘솔, 사용 방법, 문제 해결을 사용 순서대로 정리. 위키 문서이며 콘솔의 위키 탭에서도 읽는다 |
| [용어집](GLOSSARY.md) | 코드·문서·논문에서 쓰는 용어, 쓰지 않는 표현, 혼동하기 쉬운 이름 |
| [테스트베드 계획](docs/design/04_testbed_plan.md) | 우회 공격 대응 단계와 현재 단계(1~2단계), 구조, 시나리오, 실험 E1~E6, 제약, 후속 순서 |
| [실험 안내서](docs/EXPERIMENTS.md) | 컨테이너 안에서 수행하는 손 실습 12가지, DB 사용법, NOS3 조작 |
| [OT/ICS 구조](docs/design/03_ot_ics_structure.md) | (설계 당시 기록) Purdue 수준·IEC 62443 구역·관로, DMZ 종단, 우주 구간, 검사 결과 |
| [Docker·네트워크·업무 통합 설계](docs/design/02_docker_network_workflow_design.md) | (설계 당시 기록) 실제 Docker·DB·네트워크, 흐름, Qtenv 인터페이스, 검수 기준 |
| [참조 설계](docs/design/01_reference_architecture.md) | (설계 당시 기록) 타당성, NDT 아키텍처 대응, 구성요소, 개발환경 |
| [설계 검토](docs/design/reviews/) | 네트워크·데이터 흐름·Qtenv 품질 검토 |
| [조사](docs/research/) | OMNeT++/INET 툴체인, NDT 표준·문헌, 위성 지상국·AIT의 OT 근거 |
| [구조도](docs/diagrams/README.md) | SoT에서 생성한 draw.io 구조도와 PNG |

테스트베드 계획은 우회 공격 대응 단계를, 논문 초안은 충실도 단계를 쓴다. 공식 용어는 아직 정하지 않았다.

## 라이선스 주의

OMNeT++는 Academic Public License다. 정부 재원 과제는 상업적 사용으로 분류되므로 [참조 설계](docs/design/01_reference_architecture.md) §5.0을 먼저 확인한다.
INET은 LGPL, NASA NOS3는 NASA Open Source Agreement다. `console/static/vendor/`의 xterm.js는 MIT 라이선스다(LICENSE-xterm).

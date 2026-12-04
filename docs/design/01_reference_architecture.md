# OMNeT++/INET 기반 네트워크 디지털 트윈: 참조 설계 (초안 v0.1)

- 작성일: 2026-11-04
- 상태: 초안. 대상 네트워크 도메인이 아직 정해지지 않아 도메인 중립으로 썼다. 도메인이 정해지면 §3.2 불변식 세트와 §3.4 노드 타입을 확정한다. **착수 전 라이선스 확인이 필요하다(§5.0).**
- 근거 자료: [01_omnetpp_inet_toolchain.md](../research/01_omnetpp_inet_toolchain.md)(툴체인 사실), [02_concepts_standards_literature.md](../research/02_concepts_standards_literature.md)(개념·표준·문헌)
- 로컬 확인 환경: OMNeT++ 6.0.3, INET 4.5.4(`clang-release` 빌드), Ubuntu 24.04 / WSL2, clang 18.1.3, gcc 13.3, Python 3.12, 32코어, 30 GB RAM

## 0. 요약

NED 파일을 손으로 그리는 방식은 쓰지 않는다. 대신 다음 세 가지를 파이프라인으로 강제한다.

1. **단일 원천(Source of Truth, SoT)**: 토폴로지, 주소, 정책, 트래픽을 정형 스키마로 한 곳에만 둔다. NED, ini, 주소 설정 XML은 모두 여기서 **생성**한다.
2. **구조 불변식과 V&V 게이트**: 생성하기 전에 그래프 불변식을 검사하고, 생성한 뒤에는 검증(verification), 타당성 확인(validation), 통계 기준을 통과해야 결과로 인정한다.
3. **추적 가능한 공급망**: 툴체인 버전·해시, SBOM, 실행별 manifest를 남겨 어떤 결과든 "어떤 모델 + 어떤 툴체인 + 어떤 시드"로 만들어졌는지 되짚을 수 있게 한다.

## 1. "구조적으로 타당하다"를 여섯 층위로 정의한다

"타당하다"는 한 가지 성질이 아니다. 층위마다 따로 판정하고, 층위마다 근거 문헌과 기계적으로 확인할 수단을 하나씩 붙인다.

| 층위 | 질문 | 주 근거 | 확인 수단 |
| --- | --- | --- | --- |
| **V1 망 구조** | 모델링하는 토폴로지가 공학적으로 설계된 망인가 | 계층 설계(Oppenheimer), Clos/leaf-spine(Al-Fares 2008, RFC 7938), 무작위 생성기 비판(Li et al. 2004), 구역·관로(IEC 62443-3-2) | SoT 스키마 검증과 그래프 불변식 검사기(§3.2) |
| **V2 모델 정합** | NED/ini가 SoT를 빠짐없이, 정확히 반영하는가 | Sargent 2013(computerized model verification) | 결정적 생성기, 생성물 해시, 역변환 비교(§3.3) |
| **V3 동작 타당성** | 모델이 실제 망처럼 동작하는가 | Sargent 2013(operational validity), Kurkowski 2005 | 해석해 대조 시험, 참조망 측정치와 보정(§3.6) |
| **V4 실험 신뢰성** | 결과가 통계적으로 믿을 만하고 재현되는가 | Pawlikowski 2002, Law, Welch | warm-up 판정, 독립 반복과 신뢰구간, fingerprint 회귀(§3.5) |
| **V5 트윈 성립** | "digital twin"이라 부를 자격이 있는가 | Kritzinger 2018, IRTF NMRG NDT, ITU-T Y.3090 | 데이터 흐름 자동화 수준, NDT 4요소 충족 여부(§6) |
| **V6 공급망·운용** | 툴체인과 산출물을 추적하고 재현할 수 있는가 | SLSA, NIST SSDF, SPDX/CycloneDX | lock 파일, SBOM, 실행 manifest(§5) |

V1이 사용자가 말한 "구조적 타당성"의 핵심이다. 다만 V1만 만족한 모델은 "그럴듯한 그림"에 그친다. V2 이상을 통과해야 그 구조에서 나온 수치를 근거로 쓸 수 있다.

## 2. 참조 아키텍처

기준 표준은 둘이다. 상태가 다르므로 인용할 때 구분한다([02 문서 §1](../research/02_concepts_standards_literature.md)).

- **ITU-T Y.3090 (02/2022)**: 발효된 권고다. **규범 근거로는 이것을 쓴다.** 네 가지 특성(data, mapping, model, interface)과 "3계층·3도메인·이중 폐루프" 구조를 정의한다. 후속 권고 Y.3091–Y.3094(능력 수준, 데이터 도메인, 모델 도메인 등)도 발효 중이다.
- **IRTF NMRG draft-irtf-nmrg-network-digital-twin-arch-13 (2026-07-01)**: 아직 RFC가 아닌 초안이다. 2026-09-24부터 IRTF Chair 검토를 기다리고 있다. 요소를 다섯 개(Data, Models, Mapping, Interfaces, Logic)로 늘렸고, 구성요소로 Data Repository, Service Mapping Models(Basic/Functional), NDT Management를 둔다. 명명된 계층 구조는 -13에서 빠졌다.
- **3GPP TS 28.561 (v20.2.0)**: "NDT modelling relies on simulation, emulation or other modelling technologies"라고 명시한다. NDT function과 개별 NDT job의 수명주기를 따로 관리한다. 이 설계는 이를 따라 **빌드된 모델과 SoT 버전을 function, 시나리오 실행 하나하나를 job**으로 본다.

아래 그림은 구성요소를 이 요소들에 대응시킨 것이다.

```mermaid
flowchart LR
  subgraph PHY["물리망 또는 참조망"]
    P1["실장비 또는 containerlab + FRR 참조망"]
  end
  subgraph DATA["데이터"]
    C["수집기<br/>NETCONF/YANG · gNMI · IPFIX · SNMP"]
    SOT[("Source of Truth<br/>topology · ipam · policy · traffic<br/>RFC 8345 정렬")]
    TEL[("측정 KPI 저장소")]
  end
  subgraph MODEL["모델"]
    CHK["구조 불변식 검사기"]
    GEN["생성기<br/>SoT → NED · ini · XML"]
    SIM["OMNeT++ + INET<br/>Cmdenv 배치 실행"]
  end
  subgraph ANA["분석·검증"]
    RES[("결과 DB<br/>+ 실행 manifest")]
    VAL["V&V<br/>신뢰구간 · 보정 · 드리프트"]
    WHAT["What-if 보고"]
  end
  P1 --> C --> SOT
  C --> TEL
  SOT --> CHK --> GEN --> SIM --> RES --> VAL
  TEL --> VAL
  VAL --> WHAT
  WHAT -. "사람 승인 후 반영" .-> P1
```

| Y.3090 특성 (IRTF -13 요소) | 이 설계의 구성요소 | 모듈 경계 |
| --- | --- | --- |
| Data (Data Repository) | SoT(구성 상태, RFC 8345 계열), 측정 KPI 저장소(동작 상태) | `sot/`, KPI 저장소 |
| Model (Basic / Functional) | Basic: INET 노드·채널 타입과 생성된 토폴로지. Functional: 시나리오, 트래픽 프로파일, what-if 질의 | `src/dtwin/`, `simulations/` |
| Mapping | 실장비 ID ↔ OMNeT++ 모듈 경로 대응표, 수집기 → SoT 변환, 결과 → KPI 대조 | `tools/gen/` (대응표도 생성물로 만든다) |
| Interface | 남향: NETCONF/YANG-Push, gNMI, IPFIX, sFlow 수집 어댑터. 북향: what-if 요청과 보고 REST API | `collectors/`, `api/` |
| (Logic) / NDT Management | job 스케줄링, 결과 manifest, 드리프트 판정, 승인 게이트 | `ops/` |

**매핑을 독립 모듈로 두는 이유**: 실장비 인터페이스 이름(`GigabitEthernet0/1`)과 시뮬레이션 모듈 경로(`Net.dist1.eth[0]`)의 대응이 문서 속에만 있으면, 측정과 시뮬레이션을 대조하는 순간 근거가 끊긴다. 대응표를 생성기가 함께 내보내고 결과 분석이 그것을 읽게 한다.

## 3. 구성요소 설계

### 3.1 Source of Truth

- **형식**: 사람이 편집하는 YAML에 JSON Schema 검증을 붙인다. 개념 구조(network, node, termination-point, link)는 RFC 8345, L3 속성은 RFC 8346, L2 속성은 RFC 8944에 맞춘다. 그래야 단계 1(§6)에서 실망의 YANG 데이터를 거의 변환 없이 SoT에 채울 수 있다.
- **설계값과 실측값 분리**: NMDA(RFC 8342)의 intended와 operational 구분을 SoT에도 둔다. 사람이 정한 설계 상태(`intended`)와 수집기가 가져온 실측 상태(`learned`)를 별도 데이터셋으로 두면, 둘의 차이가 곧 구성 드리프트가 된다.
- **파일 구성**
  - `sot/topology.yaml`: 노드(역할, 계층, 구역, 타입), 인터페이스, 링크(채널 등급, 물리 길이)
  - `sot/ipam.yaml`: 서브넷, 인터페이스 주소, AS 번호. 공개 산출물(논문, 예제)에는 문서용 대역만 쓴다. IPv4는 RFC 5737, IPv6는 RFC 3849와 RFC 9637(2001:db8::/32, 3fff::/20), ASN은 RFC 5398이다. 내부 시나리오에는 RFC 1918 주소와 RFC 6996 사설 ASN을 쓴다.
  - `sot/policy.yaml`: 구역 간 허용 흐름(관로, conduit)과 라우팅 정책
  - `sot/traffic.yaml`: 트래픽 행렬과 애플리케이션 프로파일
- **규칙**: 생성된 NED/ini/XML은 손으로 고치지 않는다. 생성물 머리에 SoT 해시를 기록하고, CI에서 SoT와 생성물이 어긋나면 실패시킨다.

```yaml
# sot/topology.yaml (예시)
nodes:
  - id: core1
    role: core            # core | distribution | access | firewall | server | host
    type: DtRouter
    zone: it-core
  - id: dist1
    role: distribution
    type: DtRouter
    zone: it-core
links:
  - a: core1.eth0
    b: dist1.eth0
    channel: Eth10G        # INET inet.node.ethernet.Eth10G
    length_m: 120          # 지연은 길이에서 유도한다 (§3.3)
```

### 3.2 구조 불변식 검사기 (V1)

Python과 networkx로 구현하고, 위반하면 CI가 실패한다. 임계값은 하드코딩하지 않고 `sot/rules.yaml`에 두며, 값마다 출처를 주석으로 단다.

| ID | 불변식 | 근거 |
| --- | --- | --- |
| G1 | 정책상 허용된 노드 쌍은 모두 L3로 도달할 수 있다 | 정책 정의 |
| G2 | 기반 계층(core, distribution, spine)에는 단절점(articulation point)이 없다. 즉 2-연결이다 | 계층 설계의 중복성 원칙, Clos의 다중 경로 |
| G3 | 링크는 허용된 계층 쌍만 잇는다(access–distribution, distribution–core, leaf–spine 등) | 계층 설계, RFC 7938 |
| G4 | 스위치끼리 사이클이 있으면 STP/RSTP를 켜거나 그 경계를 L3로 끊는다 | IEEE 802.1D/802.1Q |
| G5 | 서브넷이 겹치지 않고, 모든 인터페이스 주소는 자기 링크의 서브넷 안에 있으며, 허용 대역 안에 있다 | RFC 1918, RFC 5737, RFC 6890 |
| G6 | 상향 링크의 과가입(oversubscription) 비율이 계층별 기준 이하다 | 기준값은 도메인 확정 후 출처와 함께 정함 |
| G7 | 링크 지연은 물리 길이에서 유도한다. 임의 지연값은 금지하고, 예외는 SoT에 사유를 적는다 | INET `EthernetLink` 정의(§3.3) |
| G8 | 서로 다른 보안 구역을 잇는 모든 경로가 관로(방화벽 노드)를 지난다 | IEC 62443-3-2 zones & conduits |
| G9 | 노드·인터페이스 ID가 유일하고 명명 규칙을 지킨다 | 생성기 결정성의 전제 |
| G10 | 노드 역할과 NED 타입의 대응이 스키마에 정의된 대로다 | V2 정합의 전제 |
| G11 | (OT) 연결은 인접한 Purdue 수준·구역 사이에만 허용한다. Level 4에서 Level 0–2로 가는 직접 경로는 없다 | NIST SP 800-82r3 §5.2.3.1 "only permit connections between adjacent levels, tiers, or zones" |
| G12 | 주소와 ASN이 RFC 6890 특수목적 레지스트리와 충돌하지 않는다 | RFC 6890, RFC 8190 |

G2, G3, G8, G11이 "무작위로 이은 그래프"와 "설계된 망"을 가르는 불변식이다. Li et al.(2004)은 차수 분포가 같은 그래프끼리도 처리량이 약 100배 차이 날 수 있음을 보였다(HOT 설계 1130 Gbps, preferential attachment 11.9 Gbps). 즉 차수 분포를 맞췄다는 사실은 현실성의 근거가 되지 못한다. 그래서 토폴로지는 무작위 생성기로 만들지 않는다. 공학 원형(§3.4)에서 출발하거나, 실망 또는 Topology Zoo 같은 실측 자료에서 가져온다.

NIST SP 800-82 Rev. 4는 아직 초안이다(의견 마감 2026-11-30). 그래서 G11의 규범 근거는 Rev. 3로 둔다.

### 3.3 생성기 (V2)

- **구현**: Python과 Jinja2 템플릿으로 `simulations/generated/` 아래에 `<net>.ned`, `<net>.ini`, `ipv4config.xml`을 만든다.
- **결정성**: 키를 정렬하고 타임스탬프를 넣지 않는다. 같은 SoT를 넣으면 바이트 단위로 같은 결과가 나와야 한다. 생성물 해시는 manifest에 남긴다.
- **주소와 라우팅**: INET `Ipv4NetworkConfigurator`에 IPAM에서 뽑은 `<interface>` 항목을 명시적으로 넘겨, 주소를 자동 배정에 맡기지 않는다. 동적 라우팅(OSPF 등)을 쓰는 망에서는 `addStaticRoutes=false`로 둔다. 기본값이 `true`이고, 그대로 두면 구성기가 정적 경로를 전부 채워 넣어 라우팅 프로토콜의 동작을 가린다. 관련 파라미터는 `~/inet-4.5.4/src/inet/networklayer/configurator/ipv4/Ipv4NetworkConfigurator.ned`의 403–416행에서 확인했다. `dumpConfig`로 계산된 구성을 저장해 두면 큰 망에서 다음 실행이 빨라진다.
- **지연**: INET 4.5.4의 `EthernetLink`는 `delay = length / 2e8`(m/s)로 정의되어 있다(`src/inet/node/ethernet/EthernetLink.ned`). 그래서 SoT에는 지연값 대신 **물리 길이**를 적고, `Eth1G`/`Eth10G` 같은 INET 채널을 그대로 쓴다(G7).

### 3.4 NED 모델 계층

```
src/dtwin/
  node/       DtRouter, DtSwitch, DtHost, DtFirewall   # INET 노드 확장. 파라미터 기본값만 둔다
  apps/       트래픽 프로파일 (가능하면 INET 앱 재사용)
  scenario/   장애·변경 시나리오 (INET ScenarioManager 스크립트)
simulations/
  omnetpp.ini       # [General] 공통 설정
  generated/        # 생성물. 손으로 고치지 않는다
```

- **INET 우선**: 프로토콜과 노드는 INET 것을 재사용한다. 커스텀 C++은 INET에 없는 기능에만 쓴다.
- **확인된 공백: 방화벽.** INET 4.5.4 소스에는 방화벽(ACL) 모듈이 없다. `Firewall`을 검색해도 NED가 나오지 않는다. G8의 관로를 모델링하려면 `DtFirewall`을 만들어야 한다. INET의 `INetfilter` 훅 인터페이스(`networklayer/contract/INetfilter.h`의 `datagramPreRoutingHook`, `datagramForwardHook`, `registerHook`)에 ACL을 거는 방식이 INET 구조에 가장 잘 맞는다.
- **토폴로지 원형**: 원형은 도메인 확정 후 하나를 고른다. 원형마다 G3 허용 계층 쌍과 G6 기준이 다르다.
  - 기업·캠퍼스: core–distribution–access 3계층(Oppenheimer). distribution은 이중 귀속한다.
  - 데이터센터: k-ary fat-tree(Al-Fares 2008, 호스트 k³/4대)에 RFC 7938 규칙을 적용한다. Tier 1–3으로 나누고, EBGP만 쓰고, 사설 ASN 64512–65534를 쓰고, 경로 다양성은 ECMP로 얻는다.
  - OT/ICS: Purdue 수준(L0–L5, ISA-95 = IEC 62264)과 IEC 62443-3-2 구역·관로를 쓴다. 구역마다 목표 보안 수준(SL-T)을 속성으로 두고, 구역 경계마다 `DtFirewall`을 둔다.
  - 광역망: Topology Zoo(Knight et al. 2011) 실측 토폴로지를 가져온다. 자료가 PoP 수준이므로 PoP 내부 구조는 가정으로 보완하고, 그 가정을 문서에 적는다.
- **가져오기 경로**: OMNeT++ IDE의 GraphML 위저드나 FNSS(`parse_topology_zoo`, `to_omnetpp`)는 NED를 바로 만든다. 이 설계에서는 그 출력을 NED로 쓰지 않고 **SoT로 변환하는 데만** 쓴다. NED로 바로 가면 불변식 검사(§3.2)를 건너뛰게 되기 때문이다.

### 3.5 실험 설계와 실행 (V4)

- **ini 구조**: `[General]`에 공통 항목(`sim-time-limit`, `warmup-period`, 결과 기록 범위)을 두고, `[Config Baseline]` 아래에 `[Config WhatIf_*] extends = Baseline` 형태로 변형을 쌓는다. 하나의 what-if는 기준선과 정확히 한 가지만 달라야 한다.
- **지표 유형 구분**: 지표마다 종료형(terminating, 예: 장애 후 재수렴 시간)인지 정상 상태형(steady-state, 예: 평균 지연)인지 먼저 정한다. 종료형은 관찰 구간을, 정상 상태형은 warm-up 처리를 명시한다(Pawlikowski 2002, Law 2024).
- **warm-up**: 정상 상태 지표는 파일럿 실행에서 Welch 그래프 방법으로 정상 상태 진입 시점을 정하고, 그 값을 `warmup-period`로 고정한다. 근거 그림은 저장소에 남긴다.
- **반복과 구간 추정**: 기본 방법은 독립 반복과 replication/deletion이다(`repeat = N`). 평균과 95% 신뢰구간을 보고하고, 점추정 하나만 보고하지 않는다. 반복은 목표 상대 정밀도(예: 반폭 ≤ 평균의 5%)에 이를 때까지 늘린다(순차 중단 규칙). batch means는 단일 장기 실행이 불가피할 때만, 그 이유를 남기고 쓴다(Alexopoulos & Goldsman 2004).
- **병렬 실행**: 32코어에서는 독립 반복을 프로세스 단위로 병렬 실행하는 편이 가장 단순하고 효율도 좋다. 병렬 분산 시뮬레이션(PDES)은 단일 실행이 메모리나 시간 한계를 넘을 때만 검토한다.
- **난수**: 기본 RNG는 `cMersenneTwister`다. 시드는 `seedSet*numRngs + rngId`로 정해지고, `seed-set`의 기본값은 `${runnumber}`다. 그래서 `num-rngs`를 연구 도중에 바꾸면 같은 run 번호라도 시드가 달라진다. **`num-rngs`는 연구 전체에서 고정**하고, 트래픽·장애·이동성처럼 서로 독립이어야 하는 확률 요소는 `rng-N` 매핑으로 각자의 난수열에 둔다. 그래야 한 요소를 바꿔도 다른 요소의 난수열이 흔들리지 않는다.
- **결과 형식**: SQLite 출력이나 17자리 정밀도를 쓴다. 6.5.0부터는 17자리가 기본이다.
- **결과와 manifest**: 실행마다 다음을 자동으로 기록한다.
  - 모델 git 커밋, SoT 해시, 생성물 해시, 입력 스냅샷의 시각과 출처
  - OMNeT++/INET 버전, 활성 INET 기능, 툴체인 lock 해시, OS, 컴파일 모드
  - config 이름, 실행 번호, RNG 종류, `num-rngs`, 시드 집합
  - 지표 유형, warm-up 값, 반복 수, 신뢰구간

  이 항목들은 사람이 잊지 않게 하려고 자동화한다. Kurkowski et al.(2005)이 MobiHoc 논문 114편을 조사했을 때 PRNG를 밝힌 논문과 코드 공개를 밝힌 논문은 0편이었고, 시뮬레이터 버전을 밝힌 논문은 12.1%였다. Pawlikowski et al.(2002)의 조사에서는 약 76%가 통계적 오차를 다루지 않았다.

### 3.6 V&V 계층 (V3)

Sargent(2013)의 구분을 따라 네 단계로 나눈다. Sargent가 요구하는 대로 **요구 정확도와 검증 기법은 개발을 시작하기 전에 합의**하고, 트윈은 운용 중에도 주기적으로 다시 검증한다(§6).

1. **개념 모델 문서**: 무엇을 추상화했는지 적는다. 예: 라우터 제어평면 CPU 지연은 모델링하지 않음, 버퍼 크기는 장비 사양값을 씀. 결론이 이 가정에 민감하면 민감도 분석을 붙인다.
2. **검증(verification)**
   - 해석해 대조: 단일 링크·단일 큐를 M/D/1 등 닫힌 해와 비교한다. 이더넷 처리량은 payload/(payload + 헤더 + preamble + IFG) 공식과 비교한다.
   - fingerprint 회귀: 모델이나 툴체인이 바뀌었을 때 의도하지 않은 동작 변화를 잡는다.
   - 통계 시험은 두 종류를 따로 둔다. INET이 말하는 "statistical test"는 저장된 `.sca` 스칼라와 **정확히 일치**하는지 보는 회귀 시험이다. 가설검정이 아니다. 모델을 일부러 바꾼 뒤 결과가 통계적으로 같은지 따지려면, OMNeT++ 매뉴얼 §15.7.2가 설명하는 다중 시드 t-test/F-test를 별도로 돌려야 한다.
3. **타당성 확인(validation)**: Sargent가 열거한 기법 중 degenerate test, extreme-condition test, trace 비교, historical/predictive validation을 기본 집합으로 쓴다. 실망이 있으면 실망에서, 없으면 참조망에서 같은 시나리오로 지연, 처리량, 손실, 수렴 시간을 측정하고 시뮬레이션과 비교한다. 각 시나리오가 연구 대상 기능을 실제로 자극하는지도 확인한다. 예를 들어 장애 시나리오에서 정말로 재수렴이 일어나는지 본다(Kurkowski 2005). 허용오차는 실험 전에 정한다. 참조망은 containerlab과 FRR(라우팅), iperf3/ping(측정)으로 꾸린다. 참조망도 리눅스 veth와 CPU 스케줄링이 만드는 인공물이 있는 에뮬레이션이다. 따라서 기준이 되는 실제값이 아니라 "독립된 두 번째 구현"으로 취급하고, 두 값이 크게 다르면 양쪽을 다 의심한다.
4. **보정 기록**: 어떤 파라미터를 어떤 측정에 맞춰 조정했는지 남긴다. 보정에 쓴 데이터와 검증에 쓴 데이터는 분리한다.

### 3.7 실시간 연동 (단계 2 이후, 선택)

INET 에뮬레이션 기능을 쓰면 시뮬레이션 안의 망과 실제 장비·컨테이너가 패킷을 주고받게 할 수 있다(HIL). 전제와 한계는 다음과 같다([01 문서 §6](../research/01_omnetpp_inet_toolchain.md)).

- **기능 켜기**: INET의 `NetworkEmulationSupport` 기능이 로컬에서는 꺼져 있다. 켜고 다시 빌드해야 하고, `inet::RealTimeScheduler`와 `Ext*` 인터페이스, `fcsMode=computed`가 필요하다.
- **권한**: `cap_net_raw,cap_net_admin`이 필요하고, network namespace를 쓰면 `cap_sys_admin`도 필요하다. 권한은 에뮬레이션 전용 바이너리에만 `setcap`으로 준다. 일반 실행 바이너리에는 주지 않는다.
- **실시간 한계**: 커널 스케줄러와 INET 실시간 스케줄러 모두 실시간보다 뒤처져도 보정하지 않는다. INET 쪽은 trace 로그만 남긴다. 그래서 "시뮬레이션이 실시간보다 충분히 빠를 것(simsec/sec ≫ 1)"을 성능 예산으로 요구사항에 넣고, 지연(lag)을 감시한다. WSL2에서의 지터는 아직 측정하지 않았다.

오프라인 what-if와 실시간 연동은 요구 사항이 충돌한다. 앞은 통계적 반복이 필요하고 뒤는 벽시계와 동기해야 한다. 그래서 둘을 다른 실행 모드(별도 ini 프로파일과 별도 바이너리)로 분리한다.

## 4. 개발환경

### 4.1 버전: OMNeT++ 6.5.0과 INET 4.7.0으로 올리고, 둘은 한 단위로 움직인다

| 조합 | 상태 | 용도 |
| --- | --- | --- |
| OMNeT++ 6.5.0 (2026-10-29) + INET 4.7.0 (2026-07-07) | 최신. INET 4.7.0은 OMNeT++ 6.4 이상을 요구 | **목표 조합** |
| OMNeT++ 6.4.x + INET 4.7.0 | 6.5.0의 결과 정정 효과를 따로 떼어 보는 비교용 | 이행 기간에만 |
| OMNeT++ 6.0.3 + INET 4.5.4 (현재 설치본) | opp_env DB에서 inet-4.5.4는 OMNeT++ 6.0–6.3과만 짝지어진다 | 과거 기준선 재현용 |

출처는 [01 문서 §1](../research/01_omnetpp_inet_toolchain.md)이다. 트윈에서 업그레이드가 필요한 이유는 기능 추가보다 **결과 정확성 수정**에 있다.

- time-weighted 필터가 마지막 구간을 빠뜨리던 문제
- 동적으로 추가된 통계가 warm-up을 무시하던 문제
- BGP와 IPv6의 node shutdown/crash/restart(lifecycle) 지원
- STP/RSTP 정확성 수정
- `L2NetworkConfigurator`가 첫 포트만 설정하던 문제

단, 파라미터와 모듈 이름이 많이 바뀌었다(`crcMode`→`fcsMode`, Ethernet `*MacPhy`, STP/RSTP 파라미터). 그래서 업그레이드는 fingerprint와 통계 기준선을 **새로 잡는 작업**으로 계획한다.

### 4.2 툴체인 고정: opp_env

- opp_env는 OMNeT++ 버전마다 고정된 NixOS 릴리스를 묶어 의존성 전체를 고정한다(6.0.x는 NixOS 23.05, 6.4 이후는 26.05). CI에는 공식 컨테이너 `ghcr.io/omnetpp/opp_env`를 쓴다. Docker Hub의 `omnetpp/*` 이미지는 2022년 이후 갱신되지 않았으므로 쓰지 않는다.
- **개발과 CI가 같은 환경을 써야 한다.** opp_env 빌드는 로컬 빌드와 활성 기능이 다르다. Z3 gate scheduling, VoipStream, lwIP TCP가 켜지고 parallel simulation이 컴파일된다. 기능 집합이 다르면 fingerprint가 달라질 수 있다. 따라서 "내 PC에서는 통과" 같은 상황을 막으려면 로컬 개발도 opp_env 워크스페이스에서 한다. 현재 `~/omnetpp-6.0.3`, `~/inet-4.5.4` 설치본은 참고용으로만 남긴다.
- `toolchain.lock`에는 opp_env 버전, OMNeT++/INET 버전, 활성 INET 기능 목록(`opp_featuretool` 출력), 컨테이너 digest를 적는다.

### 4.3 작업 환경

- **위치**: WSL2에서는 저장소를 Linux 파일시스템(`/home/...`)에 둔다. `/mnt/c`에 두면 빌드가 크게 느려진다.
- **빌드**: 이 프로젝트는 INET을 참조하는 별도 OMNeT++ 프로젝트로 만든다. `opp_makemake`로 INET의 include와 라이브러리를 참조하게 하고, 개발 중에는 `MODE=debug`, 대량 실행에는 `MODE=release`를 쓴다. 현재 로컬 INET은 release로만 빌드되어 있다.
- **IDE**: OMNeT++ IDE(Eclipse 기반)를 기본으로 한다. IDE에는 "Import Topology from GraphML" 위저드가 내장되어 있다. 공식 VS Code 확장은 확인되지 않았다. VS Code를 쓰려면 clangd와 `compile_commands.json`을 범용으로 구성해야 한다.
- **로컬 빌드의 꺼진 기능**: Qtenv(GUI), OSG, parallel simulation이 `Makefile.inc`에서 꺼져 있고, MPI도 설치되어 있지 않다. GUI 디버깅이 필요하면 opp_env 환경에서 Qtenv를 켜고 WSLg로 띄운다.

### 4.4 CI 파이프라인

```
① SoT 스키마 + 구조 불변식(G1–G10)
② 생성기 실행 → 생성물이 저장소 내용과 같은지 확인
③ 빌드 (debug, release)
④ ini 검사: unused-entry-check = error (OMNeT++ 6.5.0)
⑤ fingerprint 회귀: tplx;~tNl;~tND
⑥ 해석해 대조 시험 + 통계 회귀
⑦ 짧은 타당성 확인 실행 (참조망 측정치 대조)
⑧ SBOM 생성, 출처 증명 첨부
```

- ④는 철자가 틀렸거나 이름이 바뀌어 아무 효과가 없는 ini 항목을 오류로 잡는다. 4.1의 대량 개명 때문에 꼭 필요하다.
- ⑤의 fingerprint 조합은 INET 관례를 따른다. `~`는 서로 다른 노드 사이를 오간 패킷만 해시하므로 노드 내부 리팩터링에는 흔들리지 않는다. `D`는 직렬화된 실제 패킷 바이트를 해시한다. INET 마스터 CI는 `opp_repl` 패키지의 `opp_run_fingerprint_tests`를 쓰므로 같은 도구를 쓴다.

## 5. 공급망

### 5.0 먼저 확인할 것: 라이선스

> **OMNeT++는 Academic Public License v1.1이다.** 이 라이선스는 정부·EU 재원 과제와 군사 과제를 **상업적 사용**으로 분류한다. 해당하면 상용판인 OMNEST 라이선스가 필요하다.
>
> 근거는 로컬 `~/omnetpp-6.0.3/doc/License` 16–21행과 73–79행이다. 6.5.0의 라이선스 파일도 같다. 원문은 다음과 같다. "…when an entity uses OMNeT++ to participate in government-funded, EU-funded, military or similar research projects, then you need to obtain a commercial license (OMNEST)."
>
> INET은 LGPL-3.0이지만, INET이 OMNeT++ 위에서 돌기 때문에 이 요구는 그대로 남는다. 이 프로젝트가 KINAC 과제처럼 정부 재원 과제의 일부라면 **착수 전에 기관 법무 또는 OMNEST에 확인**한다. 라이선스가 걸리면 툴체인 결정 자체가 달라질 수 있다.

### 5.1 구성요소 목록

| 구성요소 | 역할 | 확인할 것 |
| --- | --- | --- |
| OMNeT++ | 시뮬레이션 커널, Cmdenv/Qtenv, 결과 도구 | APL v1.1과 OMNEST 중 무엇으로 쓸지(§5.0), 버전, 배포 해시 |
| INET | 프로토콜·노드 모델 | LGPL-3.0, 버전 태그와 커밋, OMNeT++ 호환 범위(4.7.0은 6.4 이상) |
| opp_env, Nix | 환경 고정 | opp_env 버전, NixOS 릴리스, 컨테이너 digest |
| 컴파일러, 표준 라이브러리 | 빌드 | 버전 고정(컨테이너 이미지 digest) |
| Qt 등 GUI 의존성 | Qtenv | CI에서는 Cmdenv만 쓰도록 분리 |
| Python 패키지 | 생성기, 검사기, 분석 | 해시를 포함한 lock 파일 |
| 베이스 OS 이미지 | 실행 환경 | digest 고정, 취약점 스캔 |

### 5.2 통제

현재(2026-11-04) 기준 판은 다음과 같다. 출처는 [02 문서 §5](../research/02_concepts_standards_literature.md)다.

- SLSA v1.2(2025-11-24): Source Track 추가
- NIST SSDF: 최종판은 SP 800-218 v1.1. v1.2(SP 800-218r1)는 2025-12-17 초안이다.
- NIST SP 800-161r1 Update 1(2024-11-01)
- SPDX: ISO/IEC 5962:2021은 SPDX 2.2.1이고, 최신 릴리스는 3.0.1이다.
- CycloneDX: ECMA-424 2판(2025-12)이 CycloneDX 1.7이다.
- SBOM 최소 요소: NTIA(2021)가 기준이다. CISA의 2025 개정안은 아직 초안이다.

1. **고정**: tarball sha256, git 커밋, 이미지 digest, Python 해시 lock으로 모든 입력을 고정한다. 빌드 환경은 opp_env/Nix로 고정한다(§4.2). 목표는 Reproducible Builds 정의의 비트 단위 재현이다.
2. **SBOM**: 실행 환경 이미지와 릴리스마다 NTIA 최소 요소를 만족하는 SBOM을 SPDX 2.3/3.0.1이나 CycloneDX 1.7 형식으로 첨부한다.
3. **출처 증명(provenance)**: hosted CI에서 서명된 provenance를 만들어 **SLSA Build L2 이상**을 맞춘다. 서명은 Sigstore keyless 방식으로 하고 Rekor에 기록한다.
4. **개발 실천과 공급자 관리**: 개발 실천은 SSDF v1.1을, 외부 구성요소 관리는 SP 800-161r1을 기준으로 삼는다. 저장소 위생은 OpenSSF Scorecard로 추적한다.
5. **취약점과 라이선스 점검**: 이미지와 Python 의존성을 정기적으로 스캔한다.
6. **업그레이드 절차**: 버전을 올리는 일 자체를 변경 요청으로 다룬다. 올리기 전후로 fingerprint 차이와 검증 묶음 결과를 비교하고, 수용 결정은 ADR로 남긴다.
7. **결과물도 공급망 산출물로 취급**: 실행 manifest(§3.5)가 결과의 SBOM 역할을 한다. 논문용 아티팩트는 아카이브 DOI로 공개하고, ACM Artifact Badging의 Available·Functional·Reusable 수준을 목표로 한다.
8. **규제**: EU Cyber Resilience Act(Regulation (EU) 2024/2847)는 보고 의무가 2026-09-11부터, 주 의무가 2027-12-11부터 적용된다. 비상업 연구 소프트웨어가 적용 대상인지는 확인하지 못했다. 배포 형태가 정해지면 다시 검토한다.

## 6. 운용: 성숙도 단계

Kritzinger et al.(2018)은 물리 대상과 디지털 대상 사이의 데이터 흐름이 얼마나 자동화되었는지로 셋을 구분한다. 양방향 모두 수동이면 digital model, 물리→디지털만 자동이면 digital shadow, 양방향 모두 자동이면 digital twin이다. 이 기준을 그대로 단계 목표로 쓴다.

| 단계 | 이름 | 데이터 흐름 | 할 일 |
| --- | --- | --- | --- |
| 0 | Digital model | 양방향 수동 | SoT를 손으로 작성, 오프라인 what-if, V1–V4 게이트 구축 |
| 1 | Digital shadow | 실망→모델 자동 | 수집기(NETCONF/YANG, gNMI, IPFIX)로 SoT와 KPI를 주기적으로 갱신, 재생성과 재실행, 드리프트 경보 |
| 2 | Digital twin(승인형) | 모델→실망은 제안과 사람 승인 | what-if 결과를 변경 제안으로 내보내고 사람이 승인하면 반영 |

단계 2에서도 모델→실망 방향은 운영 안전 때문에 사람 승인 게이트를 둔다. Kritzinger의 엄밀한 정의(양방향 자동)와는 다르므로, 보고서에서는 "승인형 트윈"이라고 명시한다. 남향 쓰기 경로(NETCONF edit-config, gNMI Set)는 NIST IR 8356이 꼽은 원격 제어 위험에 해당한다. 그래서 기본값을 꺼 두고, 켤 때는 다단계 승인을 거친다.

**용어를 어떻게 쓸지**: 두 표준의 입장이 다르다. Y.3090은 실시간 상호작용 매핑을 "DTN이 네트워크 시뮬레이션 시스템과 다른 가장 전형적인 특징"으로 본다. 반면 IRTF -13은 실시간 상호작용을 "not always mandatory"로 두고, NDT가 "isolated simulation platform"으로 동작할 수 있다고 쓴다. 따라서 단계 0의 산출물을 "디지털 트윈"이라고 부르려면 IRTF -13을 근거로 "실시간 상호작용을 끈 NDT"라고 명시해야 한다. 엄밀하게 쓰려면 Kritzinger 용어대로 "digital model"이라고 부른다.

**동기화 주기**: 단계 1에서는 데이터 종류별 목표 갱신 주기를 Y.3090 §7.1.4.1의 속도 등급(분, 10초, 초, 실시간)에서 골라 숫자로 정한다. §7.2.8의 "acceptable time delay range"도 숫자로 정한다. 예를 들어 토폴로지·구성은 분 단위, 링크 카운터는 10초 단위로 잡을 수 있다. 실제 값은 대상 망이 정해진 뒤에 정한다.

**드리프트 운용**: 단계 1부터는 시뮬레이션 KPI와 측정 KPI의 차이를 계속 추적한다. 차이가 허용오차를 넘으면 재검증 job을 띄우고 원인을 둘로 나눠 본다. 구성이 바뀌었으면(intended와 learned의 차이) SoT를 갱신하고, 모델이 틀렸으면 재보정한다. 어느 쪽이었는지 기록한다. Sargent가 말하는 주기적 재검증을 이 방식으로 자동화한다.

**선행 사례**: 이 구조와 가까운 OMNeT++ 기반 연구들이 있다. 출처는 [01 문서 §11.2](../research/01_omnetpp_inet_toolchain.md)와 [02 문서 §1.3](../research/02_concepts_standards_literature.md)이다.

- Nardini & Stea(2022, 2024): Simu5G를 이동통신망 트윈으로 쓰는 lockstep/branching what-if 개념을 제시했다.
- Zalat et al.(2026, IEEE TNSM): 재사용 가능한 NDT 아키텍처를 OMNeT++ 토폴로지로 시험했다.
- Morato et al.(2020): INET 확장으로 Profinet 트윈을 만들고 실망과 비교했다.
- Almasan et al.(2022): OMNeT++를 기준값(ground truth)으로 썼다. 다만 토폴로지를 power-law 생성기로 만들었으므로, 인용할 때는 그 한계를 함께 적는다(§3.2).

## 7. 저장소 구조 (제안)

```
Digital_tiwn_by_omnet/
  README.md
  toolchain.lock            # OMNeT++/INET 버전·해시, 이미지 digest
  env/                      # 컨테이너 정의 또는 opp_env 설정
  sot/                      # 단일 원천(intended / learned) + JSON Schema + rules.yaml
  tools/gen/                # SoT → NED/ini/XML + 실장비↔모듈 대응표 생성기
  tools/check/              # 구조 불변식 검사기
  collectors/               # (단계 1) 남향 수집 어댑터
  api/                      # (단계 1~) 북향 what-if 요청·보고
  ops/                      # job 관리, 드리프트 판정, 승인 게이트
  src/dtwin/                # 커스텀 NED/C++ (DtFirewall 등)
  simulations/              # omnetpp.ini, generated/
  tests/                    # fingerprint, 해석해 대조, 스모크
  validation/               # 참조망 정의, 측정 스크립트, 허용오차
  analysis/                 # 결과 처리 스크립트
  results/                  # git 제외, 실행별 manifest 포함
  docs/research/  docs/design/  docs/adr/
  .github/workflows/        # CI
```

## 8. 결정 기록(ADR) 후보

| ADR | 결정 | 기본 제안 |
| --- | --- | --- |
| 001 | 토폴로지는 SoT에서 생성하고 NED는 손으로 고치지 않는다 | 채택 |
| 002 | SoT 개념 스키마를 RFC 8345/8346에 맞춘다 | 채택 |
| 003 | 주소는 명시적 IPAM에서 받고, 동적 라우팅 망에서는 `addStaticRoutes=false`로 둔다 | 채택 |
| 004 | 링크 지연은 물리 길이에서 유도한다 | 채택 |
| 005 | 통계 보고는 독립 반복과 신뢰구간으로 한다. warm-up은 Welch 방법으로 정한다 | 채택 |
| 006 | 툴체인은 opp_env로 고정하고, 개발과 CI가 같은 환경을 쓴다 | 채택 제안 |
| 007 | OMNeT++ 6.5.0 + INET 4.7.0을 목표로 한다. 6.0.3 + 4.5.4는 과거 기준선 재현용으로만 둔다 | 채택 제안 |
| 008 | 타당성 확인 기준(실망 또는 containerlab 참조망) | 데이터 접근성 확인 후 결정 |
| 009 | 병렬화는 독립 run 단위로 한다. PDES는 필요가 입증될 때만 쓴다 | 채택 제안 |
| 010 | 라이선스는 APL과 OMNEST 중 하나로 정한다 | **사용자 확인 필요**(§5.0) |
| 011 | 단계 0 산출물은 "digital model" 또는 "실시간 상호작용을 끈 NDT(IRTF -13)"로 부른다 | 채택 제안 |

## 9. 사용자가 정해야 할 것

1. **사용 맥락과 라이선스**: 정부·EU 재원 과제나 군사 과제인가, 순수 학술 연구인가. 앞의 경우라면 OMNeT++ APL이 상업적 사용으로 분류해 OMNEST가 필요하다(§5.0). 툴체인 결정 전체가 여기에 달려 있으므로 가장 먼저 정한다.
2. **대상 도메인**: 기업·캠퍼스, 데이터센터, OT/ICS(원자력시설 포함), 무선(FANET 등) 중 무엇인가. 토폴로지 원형과 불변식 세트(G3, G6, G8, G11)가 여기서 갈린다.
3. **실망 데이터 접근**: 실망의 구성·텔레메트리를 받을 수 있는가. 받을 수 없으면 타당성 확인은 참조망으로 하고, 단계 1은 참조망을 대상으로 시연한다.
4. **버전 업그레이드 승인**: 6.5.0 + 4.7.0으로 올리기를 권한다(§4.1). 올리면 기존 기준선을 새로 잡아야 한다.

## 참고문헌 (핵심만)

전체 목록과 확인 수준([원문 확인], [2차 확인], 미확인)은 [01 문서](../research/01_omnetpp_inet_toolchain.md)와 [02 문서](../research/02_concepts_standards_literature.md)에 있다. DOI는 조사 과정에서 Crossref로 확인했다.

**도구**
- A. Varga, R. Hornig, "An Overview of the OMNeT++ Simulation Environment," SIMUTools 2008. https://doi.org/10.4108/icst.simutools2008.3027
- L. Mészáros, A. Varga, M. Kirsche, "INET Framework," in *Recent Advances in Network Simulation*, Springer, 2019, pp. 55–106. https://doi.org/10.1007/978-3-030-12842-5_2
- OMNeT++ Academic Public License v1.1 (`~/omnetpp-6.0.3/doc/License`); OMNEST licensing FAQ. https://omnest.com/licensingfaq
- opp_env. https://github.com/omnetpp/opp_env

**NDT 정의·아키텍처**
- ITU-T Y.3090 (02/2022), "Digital twin network – Requirements and architecture." https://www.itu.int/rec/T-REC-Y.3090
- C. Zhou et al., draft-irtf-nmrg-network-digital-twin-arch-13, 2026-07-01 (work in progress). https://datatracker.ietf.org/doc/draft-irtf-nmrg-network-digital-twin-arch/
- 3GPP TS 28.561 v20.2.0. https://portal.3gpp.org/desktopmodules/Specifications/SpecificationDetails.aspx?specificationId=4384
- P. Almasan et al., IEEE Commun. Mag. 60(11):22–27, 2022. https://doi.org/10.1109/MCOM.001.2200012
- W. Kritzinger et al., IFAC-PapersOnLine 51(11):1016–1022, 2018. https://doi.org/10.1016/j.ifacol.2018.08.474
- J. Voas et al., NIST IR 8356, 2025. https://doi.org/10.6028/NIST.IR.8356

**OMNeT++ 기반 트윈 선행 연구**
- G. Nardini, G. Stea, IEEE WoWMoM 2022, pp. 584–589. https://doi.org/10.1109/WoWMoM54355.2022.00091
- G. Nardini, G. Stea, Computer Communications 213:33–48, 2024. https://doi.org/10.1016/j.comcom.2023.10.017
- Zalat et al., IEEE TNSM 23:8111–8124, 2026. https://doi.org/10.1109/TNSM.2026.3737654
- Morato et al., IEEE ETFA 2020, pp. 1099–1102. https://doi.org/10.1109/ETFA46521.2020.9212017

**신뢰성·V&V**
- K. Pawlikowski, H.-D. J. Jeong, J.-S. R. Lee, IEEE Commun. Mag. 40(1):132–139, 2002. https://doi.org/10.1109/35.978060
- S. Kurkowski, T. Camp, M. Colagrosso, ACM MC2R 9(4):50–61, 2005. https://doi.org/10.1145/1096166.1096174
- R. G. Sargent, J. of Simulation 7(1):12–24, 2013. https://doi.org/10.1057/jos.2012.20
- A. M. Law, *Simulation Modeling and Analysis*, 6th ed., McGraw-Hill, 2024.
- C. Alexopoulos, D. Goldsman, ACM TOMACS 14(1):76–114, 2004. https://doi.org/10.1145/974734.974738
- N. Handigol et al., CoNEXT 2012, pp. 253–264. https://doi.org/10.1145/2413176.2413206

**토폴로지·분할·주소**
- P. Oppenheimer, *Top-Down Network Design*, 3rd ed., Cisco Press.
- M. Al-Fares, A. Loukissas, A. Vahdat, SIGCOMM 2008, pp. 63–74. https://doi.org/10.1145/1402958.1402967 ; RFC 7938
- L. Li, D. Alderson, W. Willinger, J. Doyle, SIGCOMM 2004, pp. 3–14. https://doi.org/10.1145/1015467.1015470
- S. Knight et al., IEEE JSAC 29(9):1765–1775, 2011. https://doi.org/10.1109/JSAC.2011.111002
- IEC 62443-3-2:2020; IEC 62264-1:2013; NIST SP 800-82 Rev. 3. https://doi.org/10.6028/NIST.SP.800-82r3
- RFC 8345, 8346, 8944, 8342 (토폴로지·NMDA); RFC 1918, 5737, 3849, 9637, 5398, 6996, 6890 (주소·ASN)

**공급망·운용**
- SLSA v1.2. https://slsa.dev/spec/v1.2/ ; NIST SP 800-218 (SSDF v1.1). https://doi.org/10.6028/NIST.SP.800-218 ; NIST SP 800-161r1-upd1. https://doi.org/10.6028/NIST.SP.800-161r1-upd1
- SPDX https://spdx.dev/use/specifications/ ; CycloneDX ECMA-424 https://ecma-international.org/publications-and-standards/standards/ecma-424/ ; NTIA SBOM Minimum Elements (2021)
- RFC 9232 (telemetry framework), 6241 (NETCONF), 8040 (RESTCONF), 7950 (YANG 1.1), 8639/8641 (YANG-Push), 7011 (IPFIX); OpenConfig gNMI v0.10.0; sFlow v5
- A. Fogel et al., "A General Approach to Network Configuration Analysis" (Batfish), NSDI '15, pp. 469–483.

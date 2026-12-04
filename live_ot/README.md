# OT 구조 실트래픽 실행 (56노드, 실제 컨테이너 25개, 방화벽 7대 + 우주 구간 + NOS3)

[03 설계](../docs/design/03_ot_ics_structure.md)의 OT/ICS 목표 구조를 단일 원천 [sot/ot_target](../sot/ot_target/)에서 생성한 실행 환경이다. 정책 흐름(업무 F, OT O, 막아야 할 경로 N)을 실제 컨테이너 트래픽으로 송신한다.

컨테이너 안에서 직접 수행하는 손 실습(DB, 방화벽 차단, Modbus·CCSDS, 안테나 지향 오차, 우주 링크, NOS3 명령·명령 주입 차단·텔레메트리)은 [실험 안내서](../docs/EXPERIMENTS.md)에 있다.

| 구분 | 내용 |
| --- | --- |
| 망 | WAN 코어 2대(이중 접속) · 기관 경계 방화벽 3대 · DMZ 방화벽 2대 · 제어망 방화벽 2대 · L1 RSTP 링 2개(스위치 3대씩) |
| 업무 컨테이너 12개 | `postgres:16-alpine`(digest 고정). `*-db`는 실제 PostgreSQL, `*-api`·`*-objects`·`*-gw`는 443 HTTP 자리표시자(TLS 없음) |
| 우주·OT 장비 컨테이너 9개(장비 8 + 위성 본체 1) | `python:3.11-slim`(digest 고정) + [services/ot_sim.py](services/ot_sim.py) |
| 공격자 호스트 컨테이너 1개 | `atk-it`(보안 시험용, 침해 가정). 업무 컨테이너와 같은 이미지이며 서비스 없이 대기한다 |
| NOS3 경계 컨테이너 3개 | COSMOS `jn-gsw`, CryptoLib `jn-crypto`, NOS3 위성 무선(radio-sim) `jn-nos3`. NOS3 위성 내부 구성요소(cFS·42·NOS Engine·시각 구동기와 장치 시뮬레이터 14개, 컨테이너 18개)는 NOS3 내부망에서 따로 실행한다([NOS3 연계](#nos3-연계-cosmos--cryptolib--s밴드--radio-sim--cfs-2026-11-11-2단계)) |
| 방화벽 | [DtFirewall](../model/src/DtFirewallAcl.cc): INET Router + `INetfilter` ACL + 연결 추적. 규칙은 `policy.yaml`의 관로에서 생성한다. 차단 기록은 `results/<실행>/<방화벽>-drops.csv`에 남는다 |

### 우주 구간: 지상국 ↔ S밴드 RF ↔ 위성 (2026-11-10 추가, NOS3 연계 1단계)

```
관제(MCS, L2) ─TCP 5100─ 지상국 전단처리기(FEP, L1) ─UDP 8010/8011─ 지상국 안테나·RF(INET)
                                                                      ≈ S밴드 무선 ≈
                       위성 본체(OBC, 실제 컨테이너) ─ 탑재 버스 ─ 위성 통신 탑재체(INET, 궤도 이동)
비행역학(FDS) ─TCP 5200─ 안테나 제어기(ACU) ─UDP 5201─ 지상국 안테나 방향(INET)
```

| 요소 | 구현 | 값(가정) |
| --- | --- | --- |
| 궤도 | `DtOrbitMobility`(원궤도, 구형 지구, 섭동 없음). 비행역학(FDS)과 위성 본체(`ot_sim.py`)도 같은 식을 쓴다 | 고도 550 km, 경사각 97.6°, 지상국 고흥(가정 위치, 34.43°N, 127.53°E) |
| 교신 구간 | 실행 시작 90 s에 앙각 5°에서 AOS(방위 159°), 370 s에 최고 앙각 64°(거리 605 km), 670 s에 LOS | `space.yaml`의 `pass_offset_s`로 시작 시점을 조정한다 |
| 지구 차폐 | `DtEarthObstacleLoss`: 지상국에서 본 위성 앙각이 차폐각보다 낮으면 수신 신호를 0으로 한다 | 차폐각 5°(지형·건물 가정) |
| 지상국 안테나 | INET `ParabolicAntenna` + `DtAntennaMount`(방향 = ACU 명령) | 29 dBi, 반전력 빔폭 6.4°(지름 1.5 m급) |
| 무선 | INET `ApskScalarRadio`, 주파수 분할 | 상향 TC 2.05 GHz 1 Mbps 10 W, 하향 TM 2.25 GHz 4 Mbps 10 W(위성 안테나는 무지향성) |
| 잡음 | `DtThermalNoise`: −174 dBm/Hz + 10·log10(수신 대역폭) + 잡음지수 2 dB | 상향(1 MHz) −112 dBm, 하향(4 MHz) −106 dBm |
| 링크 예산 | 자유공간 손실(지평선 근처 2,270 km에서 166 dB) | 지평선 근처 하향 SNR 약 8.6 dB(저앙각에서는 큰 프레임이 비트 오류로 간헐적으로 손실된다), 상향 약 15 dB. 지향 오차 6.4°에서 −12 dB |
| MAC | INET `AckingMac`(확인 응답 없음) + `DtSpaceLinkMac`: 연속 송신하는 프레임 사이에 10 µs 간격을 둔다 | 프레임 최대 전송 시간 100 ms(INET 기본값 10 ms에서는 1,500 B 프레임을 전송할 때 시뮬레이션이 중단된다) |
| 위성 본체 | `ot_sim.py sat`: TC(UDP 8010)에 TM으로 응답하고, 1초마다 비컨을 FEP:8011로 송신한다 | CCSDS 우주 패킷(1차 헤더 + JSON) |
| FEP | 임무관제(MCS)의 TC를 우주 링크로 중계한다. 비컨 수신 여부로 AOS/LOS를 판정한다. 위성 TM을 수신하지 못하면 `{"link": "LOS"}`를 응답한다 | 비컨을 3초 동안 수신하지 못하면 LOS |
| ACU·FDS | FDS가 궤도에서 지향각을 계산해 1초마다 ACU에 송신하고, ACU가 INET 안테나를 구동한다. 위성이 지평선 아래에 있으면 다음 AOS 방향에서 대기한다 | FDS 셸에서 `python3 /sim/ot_sim.py bias 15`로 지향 오차를 주입한다 |

INET 시뮬레이션 시각과 컨테이너 시계를 일치시키기 위해 궤도 시각을 `실제 시각 − epoch`로 계산한다(`useWallClock`). 궤도 시계는 **실행을 시작할 때(Qtenv ▶▶) 시작한다.** 이때 INET이 epoch를 정해 `runtime/scenario.json`(컨테이너에서는 `/run/dtwin/scenario.json`)에 기록하고, FDS·FEP·위성 본체가 같은 epoch로 다시 계산한다(`DtOrbitMobility`의 `runStartTime`·`scenarioFile`). 따라서 Qtenv를 열어 둔 뒤 언제 ▶▶를 눌러도 약 90초 뒤에 교신이 시작된다. 실행 중에 일시정지했다가 재개해도 위성 위치와 FDS의 예측은 일치한다(둘 다 실제 시각 기준이다).

> 2026-11-11: 처음에는 Qtenv를 시작할 때 epoch를 정했다. 밤에 Qtenv를 시작하고 아침에 ▶▶를 누르자 교신 구간이 이미 지나 있었고 다음 교신은 74분 뒤였다. 그래서 궤도 시계가 실행 시작 시점에 시작하도록 변경했다([tests/space](../tests/space/test_space_link.py) `test_wall_clock_starts_when_run_starts`).

한계: INET은 RF를 신호 세기·SNIR에서 패킷 오류를 산출하는 수준으로 모델링한다. CCSDS 물리 계층(변조·채널 부호·랜덤화), 도플러, 대기·강우 감쇠, 편파는 모델링하지 않는다. 도플러에 의한 시간축 압축도 없으므로, 접근하는 위성과 주고받는 연속 프레임이 수신기에서 수십 ns 겹친다. `DtSpaceLinkMac`의 프레임 간격이 이 겹침을 방지한다(아래 '2단계에서 확인한 문제'). 실제 우주 링크는 전송 프레임을 RF에 직접 싣지만, 여기서는 UDP에 싣는다(NOS3의 CryptoLib ↔ radio-sim과 같은 방식).

### NOS3 연계: COSMOS ↔ CryptoLib ↔ S밴드 ↔ radio-sim ↔ cFS (2026-11-11, 2단계)

NASA [NOS3](https://github.com/nasa/nos3)의 지상 SW와 비행 SW를 망 트윈에 연계했다. NOS3의 기본 위치는 `~/nos3`이고, 다른 위치는 `NOS3_DIR`로 지정한다. NOS3 원본은 수정하지 않는다.

| 구성 | 버전 |
| --- | --- |
| NOS3 | v1.07.04(태그 `v1_07_04`, 커밋 4428de56) |
| 42(NOS3에 포함) | 커밋 4ab8422(2025-07-08) |
| cFS | cFE v7.0.0-rc4+dev370(Draco), OSAL v6.0.0-rc4, PSP v1.6.0-rc4 |
| 지상 SW | COSMOS 4.5.0(`ballaerospace/cosmos:4.5.0`) |
| NOS3 이미지 | `ivvitc/nos3-64:20251107` |

COSMOS 명령은 방화벽과 S밴드 무선 구간을 거쳐 비행 SW(cFS)에 도달하고, cFS 텔레메트리는 같은 경로로 COSMOS에 전달된다.

```
NOS3 지상 SW(COSMOS, jn-gsw, L2) ─UDP 6010/6011─ 임무 운용 제어망 방화벽 ─ CCSDS 프레임·보안(CryptoLib, jn-crypto, L1)
   ─UDP 8010/8011─ 지상국 안테나·RF(INET) ≈ S밴드 ≈ 위성 통신 탑재체(INET) ─ 탑재 버스
   ─ NOS3 위성 무선(radio-sim, jn-nos3) ─NOS3 내부망─ 비행 SW cFS ─ 42 궤도·자세, NOS Engine, 장치 시뮬레이터 14개
```

| 요소 | 구현 |
| --- | --- |
| `jn-gsw` | COSMOS 4.5 CmdTlmServer(`ballaerospace/cosmos:4.5.0`). `--network none`으로 시작해 INET에만 연결한다. 화면은 WSLg 창에 표시한다 |
| `jn-crypto` | CryptoLib standalone. TC: COSMOS 6010 → TC 전송 프레임(SCID 3) + SDLS → 위성 8010. TM: 위성 8011 → COSMOS 6011 |
| `jn-nos3` | NOS3 위성 무선(radio-sim): NOS3의 generic radio 모의기다. NOS3 내부망(`nos3-sc01`)에 있고 INET용 인터페이스를 하나 더 연결한다(`attach: extra`: Docker 기본 경로는 유지하고 INET 경로만 추가한다) |
| NOS3 위성 내부 구성요소 | `run.sh up`이 `nos3/nos3.sh onboard-up`으로 시작한다: cFS(`core-cpu1`), 42, NOS Engine, 시각 구동기, 장치 시뮬레이터(자세·GPS·전력·반작용 휠 등). 시각과 42 궤도를 우주 구간에 동기화한다(아래 3단계) |
| 정책 흐름 | C1 COSMOS → CryptoLib 6010, C2 CryptoLib → COSMOS 6011, S3 CryptoLib → radio-sim 8010, S4 radio-sim → CryptoLib 8011. 막아야 할 경로 N12: COSMOS → radio-sim 직접 연결 |

- **UDP 재빌드**([nos3/build_udp.sh](nos3/build_udp.sh)). NOS3 원본은 CryptoLib ↔ radio-sim 구간을 TCP로 빌드한다. 우주 링크는 교신 구간에서만 연결되므로, 시작할 때 접속하지 못한 CryptoLib이 종료됐다. 그래서 같은 컴파일 옵션에서 TCP 플래그만 0으로 바꾼 사본을 `runtime/nos3/`에 빌드한다.
- **그 밖의 조정**(모두 `nos3.sh`에 있다).
  - radio-sim 설정 사본을 쓴다(수신 주소 0.0.0.0).
  - CryptoLib은 표준 입력을 열어 둔다(`-dit`). 표준 입력이 닫히면 CPU 97%, 로그 2.6 GB까지 폭주했다.
  - COSMOS에 `--init`을 주고 출력 폴더를 별도로 마운트한다.
  - `jn-nos3` 컨테이너는 `--init sleep infinity`로 대기하고, radio-sim 프로세스는 `docker exec`로 시작한다. 따라서 NOS3를 다시 시작해도 INET 연결(`lab0`)이 유지되어 net-up을 다시 실행할 필요가 없다.
- **무선 텔레메트리 송신.** NOS3의 기본 설정에서는 cFS의 무선 텔레메트리 송신이 꺼져 있다. `nos3.sh enable-radio-tm`으로 켠다. `nos3.sh follow`(아래 3단계)는 교신이 시작되면 자동으로 켜고, `run.sh flows`도 시작할 때 이 명령을 한 번 호출한다.
- **하향링크 속도.** 하향 텔레메트리는 고정 길이 CCSDS 전송 프레임(약 1,800 B, ASM 포함)을 초당 약 100개 연속 송신하며, 그중 87%가 유휴 프레임(idle frame)이다. 그래서 하향링크 속도를 4 Mbps로 정했다(1 Mbps에서는 큐가 넘쳐 ARP까지 폐기됐다).

**2단계에서 확인한 문제**
- *도플러 겹침*: 텔레메트리 데이터그램(약 1,790 B)은 유선 MTU 1,500에서 IP 단편 2개(1,500 B + 338 B)로 나뉘어 큐에서 연속 송신된다. INET에는 도플러 시간 압축이 없으므로, 위성이 접근하는 동안 둘째 단편이 첫 단편의 끝보다 약 70 ns 먼저 도착한다. 수신기는 첫 단편을 비트 오류로 폐기했고 둘째 단편은 수신하지 못했다(시험망: 접근 시 0/31, 이탈 시 정상). `DtSpaceLinkMac`이 연속 프레임 사이에 10 µs 간격을 둔다(4 Mbps에서 40비트).
- *방화벽과 IP 단편*: 둘째 단편부터는 UDP 헤더가 없는데 방화벽이 포트를 읽으려 했다(시험망에서는 실행이 중단됐고, 실제 바이트에서는 잘못된 포트 값으로 차단했다). 현재는 첫 단편으로 허용 여부를 결정하고, 같은 데이터그램(출발·도착·프로토콜·식별 번호)의 나머지 단편에는 그 결정을 적용한다. 첫 단편을 허용한 기록이 없는 단편은 차단 기록 없이 폐기하고 `orphanFragmentsDropped`로만 계수한다.
- *Qtenv의 실시간 지연*: AOS 직후 텔레메트리가 집중되자 Qtenv의 처리 속도가 초당 3천 이벤트로 떨어졌다(화면 없이 실행하면 초당 1만 이벤트로 실시간을 유지한다). gdb로 스택을 표본 조사한 결과 72%가 캔버스 그리기였다. 차단 표시기가 큐 넘침을 포함한 모든 폐기 패킷을 그려 표시가 수천 개로 늘었고, 그리기 → 지연 → 프레임 집중 → 폐기 증가가 반복됐다. 현재는 방화벽의 정책 차단만 그린다. 같은 4,000개 집중 조건에서 이전에는 멈췄고(실제 시각 8초 동안 시뮬레이션 0.13초), 현재는 실시간을 유지한다.
- *흐름 확인의 시각 기준*: pcap 시각은 시뮬레이션 시각인데 NOS3 정책 흐름 확인이 이를 실제 시각과 비교해 항상 0개로 계수했다. 현재는 확인 직전의 pcap 크기를 기록하고 그 뒤에 추가된 기록만 계수한다.

한계: COSMOS의 다른 인터페이스(DEBUG, CFDP, 42 실제값, 시뮬레이터 제어 채널)는 망 트윈 외부의 주소를 조회하려고 DNS 질의를 송신하고, 이 질의는 방화벽에서 차단된다. 허용된 UDP 연결에 대한 ICMP 오류(IP 단편 재조립 시간 초과 등)는 `연결 상태 없음` 사유로 차단된다(netfilter의 RELATED 처리가 없다).

### NOS3 42 궤도·시각 동기화 (2026-11-11, 3단계)

NOS3의 42(궤도·자세 동역학)는 INET 위성(`DtOrbitMobility`)·비행역학(FDS)과 같은 궤도를 같은 시각 기준으로 계산한다. 따라서 cFS가 우주 링크로 송신하는 GPS 위치는 INET에서 신호를 송수신하는 위성 위치와 일치한다. 동기화는 [tools/space/nos3_sync.py](../tools/space/nos3_sync.py)가 수행한다.

**시각**
- NOS3 시각 = 시작 시각 + 틱 × 0.01 s. 틱은 시각 구동기가 첫 틱을 송신한 시점부터 계수한다.
- 시각 구동기 컨테이너를 미리 시작해 두고, 그 안에서 지정한 UTC 시각까지 대기한 뒤 구동기를 실행한다. 이렇게 해서 첫 틱을 시작 시각에 맞춘다.
- 실행에서 첫 틱까지의 지연(약 0.38 s)은 GPS 시뮬레이터 기록으로 측정해 다음 실행에서 보정한다(`runtime/nos3/time.json`).

**궤도**
- 망 트윈의 궤도(지구 고정 좌표로 정의)를 42 시작 시각의 관성 좌표 위치·속도(J2000)로 변환해 42 궤도 파일에 RV로 입력한다.
- 지구 고정 좌표 ↔ 관성 좌표 회전은 42의 코드(GMST + 세차·장동, [tools/space/cwn42.c](../tools/space/cwn42.c))로 계산한다. 세차·장동을 생략하면 수십 km 어긋난다.
- 42는 섭동이 없는 2체 운동으로 계산하므로 그 뒤에도 두 궤도가 일치한다.

**▶▶마다 재동기화**
- `nos3.sh follow`(`run.sh up`이 시작한다)는 `runtime/scenario.json`의 epoch가 바뀌면(Qtenv ▶▶) NOS3 위성 내부 구성요소 전체를 다시 시작한다(약 45 s, AOS는 ▶▶ 약 85 s 뒤다).
- 교신이 시작되면 무선 텔레메트리 송신을 켠다.
- 기록은 `logs/nos3-follow.log`에 남는다.

확인(2026-11-11): NOS3 시각 − 실제 시각은 +0.014 s였다. NOS3 시각 기준으로 42와 망 트윈 궤도의 위치 차는 반경 방향 1 m, 궤도면 수직 방향 1 m였다. COSMOS가 우주 링크로 수신한 GPS 위치(21.454°N, 133.347°E)와 같은 시각의 INET 위성 위치(21.447°N, 133.353°E)는 1.06 km 차이였다(COSMOS 값은 1 km 단위다). 이때 지상국에서 본 위성은 방위 157°, 앙각 11.7°, 거리 1,706 km였다. GPS 시각부터 COSMOS 수신까지는 0.5 s였다.

**3단계에서 확인한 문제**
- *42의 시작 단계 정지(GPS 값 0의 원인)*: 42는 IPC 소켓 17개를 순서대로 하나씩 수락한다. 장치 시뮬레이터는 접속을 5회(5 s 간격) 시도한 뒤 포기한다. 42를 장치 시뮬레이터보다 늦게 다시 시작하자 42가 첫 소켓에서 13시간 동안 대기했다(CPU 시간 0초). 현재는 42가 첫 소켓을 연 뒤에 장치 시뮬레이터를 시작하고, 재시도를 180회(1 s 간격)로 늘린 설정 사본을 쓴다.
- *부분 재시작 시 시각 정지*: 42와 장치 시뮬레이터만 다시 시작하자 NOS Engine 시각 구동기가 틱 송신을 멈췄다(종료된 시각 수신자를 기다렸다). 그래서 NOS3의 시작 순서(`scripts/ci_launch.sh`)대로 NOS3 위성 내부 구성요소 전체를 다시 시작한다.
- *42가 자신이 송신한 메시지를 다시 읽어 궤도가 이전 상태로 되돌아간 문제*:
  - 반작용 휠 시뮬레이터의 명령(`SC[0].Whl[i].Tcmd`)에는 종료 표시 `[ENDMSG]`가 없다.
  - 42의 `ReadFromSocket`은 수신한 바이트 뒤의 버퍼(초기화하지 않은 스택 배열)까지 읽는다.
  - 이 버퍼에는 42가 한 스텝 전에 송신한 EPS 메시지(`SC[0].qn`·`PosR`·`Orb[0].PosN`)가 남아 있어, 42가 상태를 갱신하면서 기준 궤도를 한 스텝 전 위치로 다시 계산했다.
  - cFS가 휠 명령을 송신하기 시작하는 약 20 s부터 5분 동안 7 km(이심률 0.0015)까지 어긋났다. 휠 명령이 없는 단독 실행 42는 정상이었다.
  - NOS3 원본은 수정하지 않고 42 IPC 설정 사본으로 회피했다. EPS 소켓을 추력기 뒤로 옮겨 마지막 송신이 별 추적기가 되게 하고, 전체 상태를 송신하는 실제값 소켓과 분석 파일 기록을 껐다.
  - 그 뒤 궤도 반지름은 6,928.137 km로 유지된다.
- *시각 구동기를 먼저 시작할 때의 틱 지연*: 시각 수신자(cFS 등)가 접속하기 전에는 틱을 계수하지 않았다(1 s 지연). 그래서 수신자를 먼저 시작하고 구동기는 지정한 시각에 실행한다.

NOS3 원본 시각 구동기는 10 ms가 지나면 틱을 송신하고 기준 시각을 '현재 시각'으로 다시 설정한다. 틱마다 초과한 수 µs가 누적되어 실제 시각보다 느려진다(2026-11-16: 36분 동안 0.78 s, 42 위치 차 6 km). 그래서 기준 시각을 '예정 시각 + 간격'으로 설정하는 사본(`nos3/build_udp.sh`가 빌드한다, `runtime/nos3/lib/libnos_time_driver.so`)을 쓴다. 수정 후 10분 동안 시각 차는 +0.097 s에서 변하지 않았다. 남은 0.1 s는 시작 시점의 동기화 오차이며 ▶▶마다 다시 동기화한다.

한계: NOS3를 다시 시작하면 cFS도 재부팅된다(텔레메트리 출력 설정 등 cFS 상태가 초기화된다). 42 실제값 소켓을 껐으므로 COSMOS는 실제값(SIM_42_TRUTH)을 수신하지 않는다(이 구성에서는 원래 운용 링크로 송신하지 않았다).

### 우주·OT 장비 프로토콜 모의기

프로토콜 모의기는 실제 프로토콜 바이트를 송수신한다. 값(위성 버스 전압, 궤도, 챔버 압력 등)은 모의값이다.

| 장비 | 구역 | 역할 | 프로토콜·포트 |
| --- | --- | --- | --- |
| 위성 시험 관제(CCS) `gn-ccs` | OT&E 클러스터 L2 | EGSE에 TC를 송신하고 TM을 수신한다. 시험 업무 서버에 결과를 전송한다(O1) | CCSDS 우주 패킷 → 5001 |
| 시설 SCADA `gn-scada` | OT&E 클러스터 L2 | 챔버 PLC의 레지스터를 읽는다 | Modbus/TCP 기능 3 → 502 |
| 위성 시험장비 EGSE `gn-egse` | OT&E 클러스터 L1 | TC에 TM(버스 전압·배터리·온도·모드)으로 응답한다 | CCSDS 5001 |
| 열진공 챔버 PLC `gn-tvac-plc` | OT&E 클러스터 L1 | 압력(로그 눈금)·온도·펌프 단계 레지스터를 제공한다 | Modbus 502 |
| 위성 임무관제(MCS) `jn-mcs` | 임무 운용 L2 | FEP에 TC를 송신하고 운용 업무 서버에 보고한다(O4). 위성이 가시 범위 밖이면 "위성 링크 없음(LOS)"을 출력한다 | CCSDS → 5100 |
| 비행역학(FDS) `jn-fds` | 임무 운용 L2 | 안테나 지향 명령을 송신한다 | ACU 텍스트 명령(줄 단위) → 5200 |
| 지상국 전단처리기(FEP) `jn-fep` | 임무 운용 L1 | 임무관제의 TC를 우주 링크로 위성에 중계하고 위성 TM을 반환한다. 비컨으로 AOS/LOS를 판정한다 | CCSDS 5100 · UDP 8010/8011 |
| 안테나 제어기(ACU) `jn-acu` | 임무 운용 L1 | `POINT az el`을 수신하면 INET 지상국 안테나를 구동하고 `ACU TRACK … err=<위성 방향 오차>`를 응답한다 | 5200 · UDP 5201 |
| 위성 본체(OBC) `jn-sat` | 임무 운용 L0 | TC에 TM으로 응답하고 1초마다 비컨(직하점 위도·경도)을 송신한다 | UDP 8010 |

CCSDS 형식은 1차 헤더 6바이트(버전·형식·APID·순서번호·길이) + JSON 데이터 필드다. 실제 위성 지상 시스템의 2차 헤더·PUS 서비스는 구현하지 않았다.

## 결과 (2026-11-10 ~ 11)

| 실행 | 결과 |
| --- | --- |
| sudo 없는 리허설(`scripts/rehearse-userns.sh`) | **31/31 통과, 차단 흐름 10개를 모두 방화벽 차단 기록으로 확인**(`results/20261110-181004-Run-rehearsal`, 표시 이름 반영 후 재확인 `results/20261110-182437-Run-rehearsal`) |
| 실제 컨테이너 | **31/31 통과, 차단 흐름 10개를 모두 방화벽 차단 기록으로 확인**(`results/20261110-183200-Run`, Qtenv Fast). DB 흐름은 실제 `psql`, OT 흐름은 실제 CCSDS·Modbus·ACU 바이트다. 차단 기록: DT&E 클러스터 경계 24, OT&E 클러스터 DMZ 18, OT&E 클러스터 제어망 13, 임무 운용 DMZ 6. 화면: `qtenv-fast.png` |
| 실제 컨테이너 + DtRealTimeScheduler | **31/31 통과, 차단 10/10 방화벽 차단 기록 확인**(`results/20261110-191451-Run`, Qtenv Fast). 차단 기록 수는 위와 같다 |
| 우주 구간 추가 후 리허설 | **34/34 통과, 차단 11/11 방화벽 차단 기록 확인**. S1(FEP→위성 TC)·S2(위성→FEP)가 S밴드 무선 구간을 통과했고, FEP가 AOS 후 10초 동안 비컨 10개를 수신했다. 임무관제의 O5 응답에 실제 위성 직하점이 포함된다 |
| 실제 컨테이너 + 우주 구간 | **34/34 통과, 차단 11/11 방화벽 차단 기록 확인**(`results/20261110-204803-Run`, Qtenv Fast). FEP가 위성 앙각 약 8°에서 AOS를 판정했다. 지향 오차 0.00–0.01°, 10초 동안 비컨 10개. 화면: `qtenv-space.png` |
| NOS3 연계, 화면 없이(Cmdenv) | **39/39 통과, 차단 12/12 방화벽 차단 기록 확인**(`results/20261111-084546-Run-cmdenv-perf`). 실시간을 유지했다(초당 약 1만 이벤트). COSMOS RADIO 인터페이스가 텔레메트리를 초당 약 18개 수신했다: ADCS, 자력계, 반작용 휠, IMU, 태양 센서, GPS, 시각 HK |
| NOS3 연계, Qtenv Fast | **39/39 통과, 차단 12/12 방화벽 차단 기록 확인**(`results/20261111-090417-Run`). AOS 이후에도 실시간을 유지했다(초당 약 1만 이벤트, simsec/sec 1.00). NOS3 컨테이너에서 4,000개를 연속 송신해도 실시간을 유지했다. C1 4개, C2 236개, S3 2개, S4 645개를 관측했다 |
| NOS3 3단계(42 궤도·시각 동기화), Qtenv Fast | **39/39 통과, 차단 12/12 방화벽 차단 기록 확인**(`results/20261111-110919-Run`). ▶▶ 31 s 뒤 follow가 NOS3를 동기화했고, 82 s 뒤 AOS, 그 36 s 뒤 무선 텔레메트리 송신이 자동으로 켜졌다. COSMOS GPS ↔ INET 위성 1.06 km. 실시간을 유지했다(simsec/sec 1.00) |
| 우주 링크 순수 시뮬레이션(`tests/space`) | 이상적 추적: 앙각 5° 이상인 동안(약 83–663 s)만 수신하고, 손실은 지평선 근처에서만 발생한다. 방위 15° 오차: 최고 앙각 부근에서만 수신한다. 천정 고정: 0개. 1 ms 간격 연속 송신: 1000/1000. 그 밖의 시험 항목: 1,400 B 프레임, IP 단편(접근 시·이탈 시), 실행 시작 시 궤도 시계 시작 |

**우주 구간 리허설에서 확인한 문제**
- ACU 지향 명령이 모두 "알 수 없는 명령"으로 처리됐다. `Packet::peekAllAsBytes()`가 이미 제거한 헤더(프리앰블·MAC·IP·UDP)까지 반환했기 때문이다. 데이터 부분만 반환하는 `peekDataAsBytes()`로 수정했다.
- S1이 매번 실패했다. 직전의 O6 흐름 프로브가 ACU에 고정 지향각(120°/30°)을 송신해 안테나가 위성 방향에서 15–20° 벗어났고, FDS가 1초 안에 보정하기 전에 S1의 TC가 빔 밖으로 송신됐다. O6 흐름 프로브가 현재 위성 방향을 지향하도록 수정했다. 흐름 프로브도 운용 장비의 상태를 바꾼다는 점을 보여 주는 사례다.

리허설은 컨테이너 대신 네트워크 네임스페이스 프로세스를 사용한다. OT 장비는 같은 `ot_sim.py`를, 업무 서비스는 파이썬 HTTP·TCP 수신기를 쓴다. TAP·tc·INET·방화벽 경로는 실제 실행과 같다.

### 처음 리허설이 26/31이었던 원인: INET 4.5.4 BPDU 직렬화 버그

L1 링을 지나는 정책 흐름(O2·O3·O5·O6)과 그 뒤의 정책 흐름이 모두 시간 초과였다. 임무 운용 제어망 방화벽의 pcap에는 15초 동안 ARP 브로드캐스트 85만 개가 기록됐다(링 루프).

- live 실행은 실제 커널과 프레임을 송수신하므로 FCS를 실제 값으로 계산한다(`**.fcsMode = "computed"`).
- INET 4.5.4 `Ieee8021dBpduSerializer.cc`는 `case BPDU_CFG:` 바로 뒤에 `break;`가 있어 BPDU 본문 31바이트를 직렬화하지 않는다. 버퍼의 초기화되지 않은 바이트가 송신되고, 수신 스위치는 FCS 오류로 BPDU를 폐기한다.
- 그 결과 RSTP가 이웃 스위치를 인식하지 못했고, 포워딩 지연(약 15초) 뒤 링의 모든 포트가 포워딩 상태가 되어 루프가 발생했다. 시뮬레이션 시각은 15.7초에서 멈췄고(CPU 포화), 그 뒤의 정책 흐름은 처리되지 않았다. 차단 기록이 비어 있던 것도 같은 원인이다.
- `fcsMode = "declared"`(INET 기본값)에서는 바이트를 계산하지 않으므로 이 버그가 드러나지 않는다.

수정: [tools/inet-patches/0001-bpdu-cfg-serializer.patch](../tools/inet-patches/0001-bpdu-cfg-serializer.patch)를 격리 INET 빌드에 적용한다([tools/setup/build-inet-emu.sh](../tools/setup/build-inet-emu.sh)가 자동으로 적용한다). 회귀 시험은 [tests/ring/test_rstp_ring.py](../tests/ring/test_rstp_ring.py)다. 링 재현망에서 BPDU의 FCS가 직렬화 바이트와 일치하는지, 수렴 후 손실이 없는지 확인한다.

**링 수렴 시간**: INET RSTP는 제안·합의 절차가 없어 migrateTime 3 s + forwardDelay 6 s × 2 ≈ 15 s 뒤에 포워딩한다. 시뮬레이션 시작 후 약 15초 동안은 L1 장비(EGSE, PLC, FEP, ACU)에 도달할 수 없다. OT 장비 로그의 처음 몇 줄에 나오는 "통신 실패: timed out"은 이 때문이다.

## 실행

저장소 루트에서 시작한다. 첫 명령에서 `live_ot` 폴더로 이동하며, 이후 명령은 이 폴더 기준이다.

먼저 컨테이너와 NOS3를 시작한다. NOS3 UDP 사본이 없으면 `run.sh up`이 처음 한 번 빌드한다(1분 이내). 미리 빌드하려면 `./nos3/build_udp.sh`를 실행한다.

```bash
cd live_ot
./scripts/run.sh up
```

```bash
sudo simulations/generated/net-up.sh
```

```bash
./scripts/run.sh sim Qtenv
```

Qtenv에서는 **Fast(▶▶, F6)**로 실행하고, 툴바에서 ▶▶가 선택된 상태인지 확인한다. 일반 Run(▶, F5)은 패킷마다 애니메이션을 그리므로 실시간보다 지연되고, 그 결과 TCP 시간 초과가 발생할 수 있다.

> 2026-11-10 실제 실행에서 Run 모드로 실행했을 때 컨테이너에 "No route to host"가 출력됐다. 원인은 INET 실시간 스케줄러였다. 이 스케줄러는 시뮬레이션이 지연된 동안 TAP을 읽지 않아, 컨테이너가 송신한 프레임 약 200개 중 10개만 읽었다. 현재는 [DtRealTimeScheduler](../model/src/DtRealTimeScheduler.h)로 보완했다. 지연 중에도 1 ms마다 TAP을 읽으며, 과부하 시험망에서 원본은 0/200, 보완본은 200/200을 읽었다([tests/realtime](../tests/realtime/test_realtime_scheduler.py)). Run 모드에서도 프레임은 읽지만 실시간보다 지연되는 것은 같으므로 Fast를 쓴다.

웹 콘솔은 다른 터미널에서 저장소 루트 기준으로 실행한다(기본 대상이 live_ot다).

```bash
./console/run.sh
```

`run.sh up`은 NOS3 따라가기(`nos3.sh follow`)도 시작한다. 따로 시작하거나 다시 시작하려면 `./scripts/run.sh follow`를 실행한다.

정책 흐름 확인(흐름 프로브)은 시뮬레이션 시작 20초 이후에 `live_ot` 폴더에서 실행한다. 교신 구간(시작 후 약 90–670 s) 밖에서는 우주 링크·NOS3 정책 흐름을 건너뛴다.

```bash
./scripts/run.sh flows once
```

종료할 때는 Qtenv를 먼저 닫고 `live_ot` 폴더에서 다음을 실행한다.

```bash
sudo simulations/generated/net-down.sh
```

```bash
./scripts/run.sh down
```

## 손으로 패킷 보내기

웹 콘솔 셸 탭에서 컨테이너를 선택해 셸을 연다. 셸에서 송신한 모든 패킷은 망 트윈과 방화벽을 경유한다. 결과는 Qtenv의 링크 화살표, 방화벽 집계, 웹 콘솔 패킷 탭에 즉시 표시된다. 아래 명령은 2026-11-10 실제 실행에서 확인했다.

### 주소

| 기관 | 구역 | 노드(주소) |
| --- | --- | --- |
| DT&E 클러스터 | L4 기업 업무 | 업무 요청 단말 `10.10.40.10` · 개발 업무 서버 `10.10.41.10` · 개발 파일 저장소 `10.10.42.10` · 개발 DB `10.10.42.20` |
| OT&E 클러스터 | L3.5 DMZ | 시험 DMZ 중계 `10.20.35.10` |
| OT&E 클러스터 | L3 운영관리 | 시험 업무 서버 `10.20.30.10` · 시험 파일 저장소 `10.20.31.10` · 시험 DB `10.20.31.20` |
| OT&E 클러스터 | L2 감시·제어 | 위성 시험 관제(CCS) `10.20.20.10` · 시설 SCADA `10.20.20.11` |
| OT&E 클러스터 | L1 기본 제어 | 위성 시험장비 EGSE `10.20.10.10`(5001) · 열진공 챔버 PLC `10.20.10.11`(502) |
| 임무 운용 | L3.5 DMZ | 릴리스 DMZ 중계 `10.30.35.10` |
| 임무 운용 | L3 운영관리 | 운용 업무 서버 `10.30.30.10` · 운용 파일 저장소 `10.30.31.10` · 운용 DB `10.30.31.20` |
| 임무 운용 | L2 감시·제어 | 위성 임무관제(MCS) `10.30.20.10` · 비행역학(FDS) `10.30.20.11` |
| 임무 운용 | L1 기본 제어 | 지상국 전단처리기(FEP) `10.30.10.10`(5100) · 안테나 제어기(ACU) `10.30.10.11`(5200) · 지상국 안테나·RF(INET) `10.30.10.5`(지향 명령 UDP 5201) |
| 임무 운용 | L0 우주 구간 | 위성 본체(OBC) `10.30.1.10`(UDP 8010). FEP만 지상국 안테나·RF를 거쳐 도달한다 |

각 구역의 게이트웨이는 `.1`(그 구역 방화벽의 주소)이다. 업무 서버·파일 저장소·DMZ 중계는 443에서 HTTP로 응답하고, DB는 5432(PostgreSQL)에서 응답한다.

### 업무 컨테이너(DT&E 클러스터·DMZ·L3): busybox 도구와 psql

| 목적 | 명령(개발 업무 서버 셸 기준) | 확인한 결과 |
| --- | --- | --- |
| 게이트웨이 응답 | `ping -c 3 10.10.41.1` | 3/3, 왕복 2–11 ms |
| 같은 구역 다른 서브넷 | `ping -c 3 10.10.42.20` | 3/3. 방화벽을 경유하지만 같은 구역이므로 통과한다 |
| 경유 홉 | `traceroute -n 10.10.42.20` | `10.10.41.1` → `10.10.42.20` |
| 다른 구역으로 ping | `ping -c 2 -W 2 10.20.35.10` | 0/2. DT&E 클러스터 경계 방화벽이 ICMP를 차단한다(차단 기록에 남는다) |
| 허용된 HTTP | `wget -q -O - http://10.20.35.10:443/hello` | `placeholder test-gw …` (F1) |
| 정책상 차단되는 HTTP | `wget -q -T 4 -O - http://10.20.30.10:443/` | `download timed out` (N1, 방화벽 차단) |
| 원시 HTTP 바이트 | `printf 'GET /raw HTTP/1.0\r\n\r\n' \| nc -w 3 10.10.42.10 443` | 응답 헤더와 본문을 그대로 출력한다 |
| 실제 SQL | `psql -h 10.10.42.20 -U postgres -c "create table if not exists memo(id serial, msg text); insert into memo(msg) values ('INET 경유 ' \|\| now()); select * from memo order by id desc limit 3;"` | 삽입한 행이 조회된다. 웹 콘솔 패킷 상세에 SQL 문장이 표시된다 |
| 게이트웨이 MAC | `arping -c 2 -I lab0 10.10.41.1` | INET 방화벽 인터페이스 MAC(`0a:aa:…`) |
| 대량 전송 | 수신 측(개발 파일 저장소 셸): `nc -lk -p 9000 > /dev/null`<br>송신 측: `time sh -c "dd if=/dev/zero bs=1024 count=2000 \| nc -w 2 10.10.42.10 9000"` | 2 MB 전송에 약 3.5 s(`-w 2` 대기 포함). Qtenv에서 해당 링크의 화살표가 계속 표시된다 |

- 같은 구역 안에서는 모든 포트가 통과한다. 방화벽 규칙은 구역 간 트래픽에만 적용된다.
- 구역 간에는 정책(`sot/ot_target/policy.yaml`)이 허용한 TCP 포트만 통과한다. 그 밖의 포트, ping, traceroute(UDP)는 방화벽이 차단한다.

### OT·우주 장비 컨테이너(L1·L2): python3 전용

`python3 /sim/ot_sim.py <명령>`을 사용한다. 이 컨테이너에는 ping과 nc가 없다.

| 목적 | 명령(출발 노드 셸) | 확인한 결과 |
| --- | --- | --- |
| 위성 시험장비에 TC 송신 | CCS: `python3 /sim/ot_sim.py tc 10.20.10.10 5001 HK_REQ PWR_ON` | `TC HK_REQ → TM {"bus_v": 27.96, "batt_soc": 66.2, …}` |
| 위성(지상국 경유)에 TC 송신 | MCS: `python3 /sim/ot_sim.py tc 10.30.10.10 5100 PING ADCS_STATUS` | 궤도·전력 TM |
| 챔버 PLC 레지스터 읽기 | SCADA: `python3 /sim/ot_sim.py regs 10.20.10.11` | `챔버 압력 1.00e-05 mbar`, 온도, 펌프 단계 |
| 안테나 지향 | FDS: `python3 /sim/ot_sim.py point 10.30.10.11 135 45` | `ACU TRACK az=135.00 el=45.00` |
| L2 → L3 보고 | CCS: `python3 /sim/ot_sim.py http 10.20.30.10 /my-report` | `placeholder test-api …` (O1) |
| 정책상 차단되는 TC | OT&E 클러스터의 CCS에서 임무 운용의 FEP로: `python3 /sim/ot_sim.py tc 10.30.10.10 5100 PING` | `실패: timed out` (방화벽 차단) |
| 임의 포트로 문자열 송신 | 수신 측(EGSE 셸): `python3 /sim/ot_sim.py listen 7000`<br>송신 측(같은 L1의 챔버 PLC 셸): `python3 /sim/ot_sim.py send 10.20.10.10 7000 챔버 경보 테스트` | `보냄 24 B · 받음 6 B: 'ok 24'` |
| 같은 포트로 다른 구역에서 송신 | CCS에서: `python3 /sim/ot_sim.py send 10.20.10.10 7000 hello` | `실패: timed out` (L2→L1은 5001만 허용) |

### 우주 구간(위성)

| 목적 | 명령(출발 노드 셸) | 출력 |
| --- | --- | --- |
| 위성의 현재 위치 | FDS: `python3 /sim/ot_sim.py pass` | 앙각·방위·거리·직하점. 가시 범위 밖이면 다음 AOS까지 남은 시간(초) |
| 우주 링크로 TC 송신 | FEP: `python3 /sim/ot_sim.py udptc 10.30.1.10 8010 PING` | 위성이 가시 범위에 있고 안테나가 위성을 지향하면 TM(위성 위치). 아니면 `timed out` |
| 링크 상태 | FEP: `python3 /sim/ot_sim.py tc 127.0.0.1 5100 LINK_STATUS` | `{"link": "AOS", "beacons_10s": 10, …}` |
| 임무관제에서 위성까지 | MCS: `python3 /sim/ot_sim.py tc 10.30.10.10 5100 PING` | FEP가 중계한 위성 TM, 또는 `{"link": "LOS"}` |
| 지향 오차 주입 | FDS: `python3 /sim/ot_sim.py bias 15` (해제: `bias 0`) | Qtenv의 지상국 표시가 빨강으로 바뀐다(오차 > 3.2°). 앙각이 높은 구간을 제외하면 FEP가 LOS를 판정한다. 실제 지향 오차는 방위 15° × cos(앙각)이다 |
| 임무관제에서 위성으로 직접 송신 | MCS: `python3 /sim/ot_sim.py udptc 10.30.1.10 8010 X` | `timed out`(N11, 임무 운용 제어망 방화벽이 차단) |
| 장비 로그 | 호스트에서 `docker logs -f jn-fep` | `AOS: 위성 신호 획득`, `LOS: 위성 신호 상실` |

### NOS3(COSMOS·cFS)

호스트 터미널에서 `live_ot` 폴더 기준으로 실행한다. 명령과 텔레메트리는 교신 구간에서만 전달된다.

| 목적 | 명령 | 출력 |
| --- | --- | --- |
| COSMOS의 우주 링크 수신 집계 | `./nos3/nos3.sh status` | RADIO 인터페이스의 바이트·패킷 수, 텔레메트리 패킷별 수와 최근 수신 시각 |
| cFS에 명령 송신 | `./nos3/nos3.sh cmd 'CFS_RADIO TO_NOOP'` | `sent: …`. 웹 콘솔 패킷 탭에 COSMOS → CryptoLib 6010, 우주 링크 8010 패킷이 표시된다 |
| 무선 텔레메트리 송신 켜기 | `./nos3/nos3.sh enable-radio-tm` | `radio TM enabled`. 이후 S4·C2 트래픽이 계속된다 |
| COSMOS 도구 모음 | `./nos3/nos3.sh gui` | COSMOS Launcher 창(명령 송신·패킷 조회) |
| 42와 INET 궤도의 일치 여부 | `./nos3/nos3.sh sync` | `NOS3 시각 − 벽시계 +0.010 s · 42 ↔ 우리 궤도(INET·FDS) 위치 차 0.45 km`(GPS 0.25 s 표본과 기록 지연 포함) |
| NOS3를 현재 궤도 시각에 재동기화 | `./nos3/nos3.sh pass` | 약 45 s 걸린다. 평소에는 follow가 ▶▶ 때 자동으로 실행한다 |
| 42 3D 화면 | 기본으로 켜져 있다(42 Cam·42 Map·42 Unit Sphere Viewer 창) | 42 Map에 고흥 지상국(`Goheung GS`)과 위성 지상 궤적이 표시된다. 끄려면 `NOS3_42_GRAPHICS=0 ./scripts/run.sh follow` 실행 후 `NOS3_42_GRAPHICS=0 ./nos3/nos3.sh pass`를 실행한다(42 화면은 CPU 한 코어의 약 80%를 추가로 사용한다) |
| cFS 로그 | `docker logs -f sc01_nos_fsw` | 명령을 수신한 앱의 이벤트(예: `TO 3: Recvd ENABLE_OUTPUT cmd`) |

### 확인 위치

- **Qtenv**: 패킷이 통과한 링크에 화살표를 2초 동안 표시한다(색은 아래 'Qtenv 화면'). 방화벽이 정책으로 차단한 패킷은 빨간 패킷 표시로 4초 동안 표시하고, 방화벽 위의 `차단` 수가 증가한다.
- **웹 콘솔 패킷 탭**: 행을 선택하면 계층별 필드를 표시한다(SQL 문장, CCSDS TC/TM, Modbus 레지스터 값 포함). 차단된 시도를 빨간 행(방화벽·구역·사유)으로 표시한다. 노드 탭의 [패킷]은 그 노드의 패킷만 표시한다.
- **Wireshark**: 웹 콘솔 패킷 탭의 [pcap 받기]로 pcap을 내려받거나, 관측점별 실시간 스트림을 Wireshark에 연결한다([console/README.md](../console/README.md)).

## 대역 내 명령 경로(망 트윈을 경유한 NOS3 명령)

위성 임무관제(MCS) 셸에서 송신한 명령은 망 트윈을 경유해 위성에 도달한다.

```
jn-mcs 셸 ──TCP 7701(O7, 임무 운용 관제망)──▶ COSMOS 명령 중계(gsw_relay.rb) ──▶ COSMOS ──UDP 6010(C1)──▶ CryptoLib
  ──UDP 8010(S3)──▶ 지상국 RF ⟿ 우주 링크 ⟿ 위성 RF ──▶ NOS3 radio-sim ──▶ cFS
```

- MCS 셸: `python3 /sim/ot_sim.py nos3 10.30.20.12 7701 'CFS_RADIO TO_NOOP'` (웹 콘솔 셸 탭의 빠른 명령에 있다)
- 호스트: `./live_ot/nos3/nos3.sh send 'CFS_RADIO TO_NOOP'`, `./live_ot/nos3/nos3.sh send-tm-on`
- COSMOS 명령 중계는 허용 목록의 명령만 수락한다. 위성 상태를 변경하지 않는 명령은 무선 경로 대상(`*_RADIO`)의 NOOP, 텔레메트리 송신 켜기·재개·일시 중지다. 위성 상태를 변경하는 명령은 임무 운용 시나리오(판정 시험 T-0120·T-0121)의 다섯 가지이며 인자의 범위를 제한한다: 전원 스위치 1 켜기(별 추적기 전원), 별 추적기 사용, 자세 목표(관성 기준 쿼터니언), 지향 모드(태양 지향·관성 지향), 파일 하향 전송(CFDP 비확인 모드, `/data` 아래의 파일). 중계는 `nos3.sh container jn-gsw`가 함께 시작하고, `nos3.sh relay`로 다시 시작한다. 로그는 `docker logs jn-gsw`로 확인한다
- 관측점 `jn_sup_sw.pcap`(임무 운용 관제망 스위치, 수신 프레임만 기록)을 추가해 MCS ↔ COSMOS 구간을 웹 콘솔 패킷 탭과 그래프에 표시한다. 이 pcap은 새 실행부터 생성된다
- 정책: O7(MCS → COSMOS 7701, 허용), N17(공격자 호스트 → COSMOS 7701, 차단). 정책 흐름은 현재 47개다(막아야 할 경로 N1–N19 포함)
- `nos3.sh cmd`(대역 외 관리 경로, COSMOS 컨테이너 안에서 실행)와 `nos3.sh follow`의 자동 텔레메트리 송신 켜기는 변경하지 않았다. 웹 콘솔 NOS3 탭은 두 경로를 `대역 내`·`대역 외`로 구분해 표시한다

## Qtenv 화면

- 아이콘 아래 이름은 SoT의 한국어 이름(`display-name`)이다. 예: `"임무 운용 제어망 방화벽"`, `"위성 임무관제(MCS)"`. `run.sh sim Qtenv`는 Qtenv의 이름 형식을 "표시 이름"으로 설정하고, 이전 실행에서 열어 둔 검사 창을 닫는다([tools/qtenv/qtenv_prefs.py](../tools/qtenv/qtenv_prefs.py)).
- 장비에 포인터를 올리면 장비의 종류와 기능을 툴팁으로 표시한다(예: "궤도 결정·안테나 지향 계산 시스템 — 위성 위치를 계산해 안테나 지향 방향(방위·앙각)을 산출한다"). 문장은 생성기가 [sot/ot_target/explain.yaml](../sot/ot_target/explain.yaml)에서 읽어 넣으며, 웹 콘솔도 같은 문장을 쓴다.
- 구역 바닥판 색 = Purdue 수준. 바닥판 이름 뒤에 그 수준의 설명(`explain.yaml`의 `levels.hint`)을 붙인다. 예: `OT&E 클러스터 · L1 기본 제어 — 장비를 직접 제어하는 제어기`, `임무 운용 · L3.5 DMZ — 외부 연결은 여기까지만 허용`. 왼쪽 위 범례도 `explain.yaml`(`qtenv_legend`)에서 읽는다.
- 방화벽 위의 `허용 N · 차단 M · 연결 K` = 실시간 집계. 차단 표시는 정책 차단만 그리고 큐 넘침·ARP 실패는 그리지 않는다(이유는 위 '2단계에서 확인한 문제', 필터 시험: [tests/visual](../tests/visual/test_drop_filter.py)).
- 링크 화살표 색: 파랑 = HTTP 443, 초록 = PostgreSQL 5432, 보라 = CCSDS·Modbus·ACU, 주황 = 우주 링크(UDP 8010/8011), 회색 = 그 밖(ARP·ping 등).
- 위성 통신 탑재체의 표시 = 교신 가능 여부와 위성의 방향·앙각·거리(예: `위성 보임 · 교신 가능` / `남동쪽 하늘 20.3° 높이 · 1301 km`, 지평선 아래에서는 `위성 지평선 아래 · 교신 불가`).
- 지상국의 표시 = 안테나 지향 방향과 위성 방향에 대한 지향 오차(예: `안테나: 남동쪽 150° · 높이 20° · 위성과 0.2° 어긋남`). 지향 오차가 허용치를 넘으면 빨강으로 바뀌고 "(빔 밖)"을 붙인다. ▶▶를 누르기 전에는 "궤도 시계 대기 중"을 표시한다.
- 모듈 이름(`jn_fw_ctl` 등)을 표시하려면 캔버스에서 오른쪽 클릭 → Submodule Name Format으로 변경한다.

## 시뮬레이션과 컨테이너의 동기화

- 컨테이너의 네트워크 경로는 INET 하나뿐이다. 컨테이너는 `--network none`으로 시작하고, `lab0` 인터페이스는 tc로 TAP에 연결되어 INET에 접속한다.
- 실시간 스케줄러(`dtwin::DtRealTimeScheduler`, INET `RealTimeScheduler` 기반)가 시뮬레이션 시각을 실제 시각에 동기화한다. Qtenv를 일시정지하면 컨테이너 간 통신도 멈춘다.
- NOS3(cFS·42·장치 시뮬레이터)는 자체 시각(NOS Engine 틱)으로 실행된다. 이 시각은 실제 시각에 동기화했다(3단계, 차이 약 0.01 s). INET이 지연되면 NOS3와의 시각도 어긋난다.
- 컨테이너의 CPU 시간(서비스 처리, DB 질의)은 시뮬레이션되지 않는 실제 시간이다. 시뮬레이션이 실제 시각보다 지연되면(예: 위의 링 루프, Qtenv Run 모드) 지연이 실제보다 커진다. 지연 중에도 컨테이너 프레임은 1 ms마다 읽는다(DtRealTimeScheduler). 지연이 있었으면 실행 종료 시 `DtRealTimeScheduler: 뒤처진 동안 외부 입력 읽기 N회 …`가 `sim.log`에 기록된다.

## 파일

| 경로 | 내용 |
| --- | --- |
| `scripts/run.sh` | gen, up, follow, sim, flows, down, status |
| `scripts/env.sh` | 공용 환경(다른 스크립트가 source한다): OMNeT++·INET 경로, 이미지, 폴더, `ipof`·`sotip` |
| `scripts/rehearse-userns.sh`, `scripts/rehearse-inner.sh` | sudo 없는 리허설. 전자가 네임스페이스를 만들고 그 안에서 후자(본체)를 실행한다 |
| `services/ot_sim.py` | 우주·OT 장비 프로토콜 모의기(서버·클라이언트·흐름 프로브·수동 명령). 위성 본체(sat), FEP 우주 링크 중계, 궤도 식을 포함한다 |
| `nos3/nos3.sh` | NOS3 연계: onboard-up/down, pass, follow, sync, 경계 컨테이너(container), cmd, enable-radio-tm, status, gui |
| `../tools/space/nos3_sync.py`, `../tools/space/cwn42.c` | NOS3 시각·42 궤도 동기화: 장치 시뮬레이터 설정 사본, 42 입력 사본(시작 시각, 궤도 RV, IPC 순서), 시각 차·위치 차 측정. 시험은 `tests/nos3` |
| `nos3/build_udp.sh` | CryptoLib standalone과 radio-sim 플러그인의 UDP 사본을 `runtime/nos3/`에 빌드한다 |
| `runtime/` | 실행 중 생성되는 파일: `scenario.json`(궤도 epoch, 컨테이너가 읽는다), NOS3 UDP 사본, COSMOS 출력 |
| `space.yaml` | 우주 구간 시나리오: 지상국 위치, 궤도, 차폐각, 잡음. INET(`generated/space.ini`)과 컨테이너(`runtime/scenario.json`)가 함께 쓴다 |
| `tools/flows.py` | 정책 흐름 확인(흐름 프로브). 허용 흐름은 연결 성공, 차단 흐름은 연결 실패와 방화벽 차단 기록의 일치를 확인한다 |
| `tools/node_banner.py` | 웹 콘솔 셸의 시작 안내문 |
| `tools/write_manifest.py` | 실행마다 `results/<실행>/manifest.json`을 기록한다: 입력·생성물·INET 빌드의 해시값, 컨테이너 이미지 |
| `console.yaml` | 웹 콘솔 설정: 관측점 pcap 10개(WAN 코어 2, 방화벽 5, 임무 운용 관제망 스위치, 지상국·위성 RF 2), 차단 기록 |
| `simulations/omnetpp.ini` | 실시간 스케줄러(`dtwin::DtRealTimeScheduler`), pcap 관측점, 시각화 |
| `simulations/generated/` | 생성물(직접 수정하지 않는다): NED, 구성기 XML, 방화벽 규칙, 표시 이름, TAP 바인딩, net-up/down |

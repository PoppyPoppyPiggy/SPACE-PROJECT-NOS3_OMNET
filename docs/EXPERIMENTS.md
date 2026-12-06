# 실험 안내서

실행 중인 live_ot(컨테이너 25개 + Qtenv)에서 사용자가 직접 수행하는 손 실습 안내서다. 명령은 저장소 루트에서 실행하고, 결과는 세 곳에서 확인한다.

- **웹 콘솔**(`./console/run.sh`가 출력한 주소): 패킷 탭(계층별 해석), NOS3 탭, 노드 탭의 노드 상세
- **Qtenv**: 링크 위 화살표, 방화벽 위 허용·차단 수, 지상국 안테나 지향각·위성 앙각
- **방화벽 차단 기록**: `live_ot/results/<실행>/*-drops.csv`(가장 최근 실행은 `live_ot/results/LATEST`)

준비는 [README의 빠르게 시작](../README.md#빠르게-시작)을 따른다. 결과 예시는 2026-11-16 실행의 출력을 그대로 옮긴 것이다.

## 컨테이너와 주소

| 컨테이너 | 주소 | 구역 | 역할 |
| --- | --- | --- | --- |
| `workload-driver` | 10.10.40.10 | DT&E 클러스터 L4 | 업무 요청 단말 |
| `atk-it` | 10.10.40.11 | DT&E 클러스터 L4 | 공격자 호스트(보안 시험용, 침해 가정) |
| `dev-api` | 10.10.41.10 | DT&E 클러스터 L4 | 개발 업무 서버 |
| `dev-objects` | 10.10.42.10 | DT&E 클러스터 L4 | 개발 파일 저장소(HTTP 443) |
| `dev-db` | 10.10.42.20 | DT&E 클러스터 L4 | 개발 DB(PostgreSQL 5432) |
| `test-gw` | 10.20.35.10 | OT&E 클러스터 L3.5 DMZ | 시험 DMZ 중계 |
| `test-api` | 10.20.30.10 | OT&E 클러스터 L3 | 시험 업무 서버 |
| `test-objects` | 10.20.31.10 | OT&E 클러스터 L3 | 시험 파일 저장소 |
| `test-db` | 10.20.31.20 | OT&E 클러스터 L3 | 시험 DB |
| `gn-ccs` | 10.20.20.10 | OT&E 클러스터 L2 | 위성 시험 관제(CCS) |
| `gn-scada` | 10.20.20.11 | OT&E 클러스터 L2 | 시설 SCADA |
| `gn-egse` | 10.20.10.10 | OT&E 클러스터 L1 | 위성 시험장비 EGSE(CCSDS 5001) |
| `gn-tvac-plc` | 10.20.10.11 | OT&E 클러스터 L1 | 열진공 챔버 PLC(Modbus 502) |
| `rel-gw` | 10.30.35.10 | 임무 운용 L3.5 DMZ | 릴리스 DMZ 중계 |
| `ops-api` | 10.30.30.10 | 임무 운용 L3 | 운용 업무 서버 |
| `ops-objects` | 10.30.31.10 | 임무 운용 L3 | 운용 파일 저장소 |
| `ops-db` | 10.30.31.20 | 임무 운용 L3 | 운용 DB |
| `jn-mcs` | 10.30.20.10 | 임무 운용 L2 | 위성 임무관제(MCS) |
| `jn-fds` | 10.30.20.11 | 임무 운용 L2 | 비행역학(FDS) |
| `jn-gsw` | 10.30.20.12 | 임무 운용 L2 | NOS3 지상 SW(COSMOS) |
| `jn-fep` | 10.30.10.10 | 임무 운용 L1 | 지상국 전단처리기(FEP, CCSDS 5100) |
| `jn-acu` | 10.30.10.11 | 임무 운용 L1 | 안테나 제어기(ACU 5200) |
| `jn-crypto` | 10.30.10.12 | 임무 운용 L1 | CCSDS 프레임·보안(CryptoLib) |
| `jn-sat` | 10.30.1.10 | 우주 구간 L0 | 위성 본체(OBC, UDP 8010) |
| `jn-nos3` | 10.30.1.11 | 우주 구간 L0 | NOS3 위성 무선(radio-sim) |

컨테이너 셸은 웹 콘솔 셸 탭에서 열거나 `docker exec -it <컨테이너> sh`로 연다. 셸에서 송신한 트래픽도 모두 망 트윈을 경유한다.
OT·우주 장비 컨테이너에는 수동 명령 도구가 있다: `python3 /sim/ot_sim.py`(인자 없이 실행하면 사용법을 출력한다).

## DB 사용법

세 기관에 PostgreSQL 16이 하나씩 있다. 사용자는 `postgres`이고 비밀번호는 없다(실험용 trust 인증). 정책이 허용한 연결은 같은 기관의 업무 서버 → DB뿐이다.

| DB | 주소 | 허용 연결(정책 흐름) |
| --- | --- | --- |
| `dev-db` | 10.10.42.20 | `dev-api` → `dev-db` (F0c) |
| `test-db` | 10.20.31.20 | `test-api` → `test-db` (F3b) |
| `ops-db` | 10.30.31.20 | `ops-api` → `ops-db` (F6e) |

```bash
docker exec -it dev-api psql -h 10.10.42.20 -U postgres          # 망 트윈을 경유하는 연결
```

```bash
docker exec -it dev-db psql -U postgres                           # DB 컨테이너 안에서 바로(망을 지나지 않는다)
```

## 손 실습 1. 업무 DB 쓰고 읽기

개발 업무 서버에서 개발 DB에 테이블을 생성하고 행을 삽입한 뒤 조회한다(흐름 F0c).

```bash
docker exec dev-api psql -h 10.10.42.20 -U postgres \
  -c "create table if not exists satellite_tests(id serial primary key, item text, result text, at timestamptz default now());" \
  -c "insert into satellite_tests(item, result) values ('열진공 시험 1차', '통과') returning id, item, result;" \
  -c "select item, result from satellite_tests order by id desc limit 3;"
```

- **확인:** 콘솔 패킷 탭 검색창에 `satellite_tests`를 입력한다. 행을 선택하면 PostgreSQL 계층에 실제 SQL을 표시한다(화면: [console_packet_sql.png](images/console_packet_sql.png)).
- **같은 방식:** `test-api` → `test-db`(10.20.31.20), `ops-api` → `ops-db`(10.30.31.20).

## 손 실습 2. 다른 기관 DB 직접 접속(차단)

시험 업무 서버(OT&E 클러스터)가 개발 DB(DT&E 클러스터)에 직접 접속을 시도한다. 정책에 없는 연결이므로 OT&E 클러스터 DMZ 방화벽이 패킷을 폐기한다.

```bash
docker exec test-api sh -c 'PGCONNECT_TIMEOUT=5 psql -h 10.10.42.20 -U postgres -c "select 1"'
```

```bash
grep -h '10.20.30.10,10.10.42.20' "$(cat live_ot/results/LATEST)"/*-drops.csv | tail -2
```

결과 예시:

```
psql: error: connection to server at "10.10.42.20", port 5432 failed: timeout expired
6518.88873192,gn_fw_idmz,gn-ops,gn-ent,10.20.30.10,10.10.42.20,6,48056,5432,허용 규칙 없음
```

- **확인:** 콘솔 패킷 탭에 빨간 차단 행(방화벽, 입력·출력 구역, 사유)이 함께 표시된다. Qtenv에서 OT&E 클러스터 DMZ 방화벽 위의 차단 수가 증가한다.
- **추가 실습:** 정책의 차단 흐름 N1–N19(`sot/ot_target/policy.yaml`)를 하나씩 시도한다. 콘솔 시나리오 탭의 망 정책 표에서 [보내 보기]로 흐름별로 실행할 수도 있다.

## 손 실습 3. 파일 저장소와 DMZ 경유 요청

```bash
docker exec dev-api wget -qO- -T 6 http://10.10.42.10:443/hello       # 같은 기관의 파일 저장소(F0b)
```

```bash
docker exec dev-api wget -qO- -T 6 http://10.20.35.10:443/report      # DT&E 클러스터 → WAN → OT&E 클러스터의 시험 DMZ 중계(F1)
```

- 443은 TLS를 적용하지 않은 임시 HTTP다. 응답(`placeholder dev-objects …`)과 요청 줄은 패킷 상세에 평문으로 표시된다.
- **확인:** 콘솔 네트워크 그래프(전체 보기)에서 경로 링크가 파란색으로 강조된다. 패킷 행의 툴팁에 정책 흐름 번호(`F0b`, `F1`)를 표시한다.

## 손 실습 4. 열진공 챔버 PLC 읽기(Modbus/TCP)

```bash
docker exec gn-scada python3 /sim/ot_sim.py regs 10.20.10.11
```

결과 예시(레지스터 값을 압력·온도로 변환해 출력한다):

```
[2] 슈라우드 온도     686 → -31.4 °C
[3] 진공 펌프         2 → 고진공
```

- **확인:** 콘솔 패킷 탭의 Modbus 해석(`레지스터 응답 · 챔버 압력 …`).
- **차단 확인:** OT&E 클러스터 L3(`test-api`)에서 PLC에 접속하면 차단된다(흐름 N7): `docker exec test-api nc -w 5 10.20.10.11 502 </dev/null`.

## 손 실습 5. 위성 시험 명령(CCSDS TC/TM)

```bash
docker exec gn-ccs python3 /sim/ot_sim.py tc 10.20.10.10 5001 HK_REQ      # 위성 시험 관제 → EGSE(O2)
```

```bash
docker exec jn-mcs python3 /sim/ot_sim.py tc 10.30.10.10 5100 HK_REQ      # 임무관제 → FEP → 위성(O5)
```

결과 예시:

```
TC HK_REQ → TM {"bus_v": 28.29, "batt_soc": 85.4, "obc_temp_c": 24.5, "mode": "TEST", "ack": "HK_REQ", "tc_seq": 0}
TC HK_REQ → TM {"link": "LOS", "ack": "HK_REQ", "tc_seq": 0}
```

- FEP는 수신한 TC를 우주 링크(UDP 8010)로 위성에 중계한다. 위성이 지평선 아래에 있으면 `{"link": "LOS"}`를 응답한다. 교신 중에는 위성의 TM(위치·전력)을 수신한다.
- **확인:** 콘솔 패킷 상세의 CCSDS 계층(APID, 순서 번호, 데이터).

## 손 실습 6. 안테나 지향 오차 주입

비행역학(FDS)은 1초마다 위성 방향을 계산해 안테나 제어기(ACU)에 송신한다. 지향 방위에 오차를 주입하면 안테나가 위성을 벗어나 교신 중에도 링크가 끊긴다.

```bash
docker exec jn-fds python3 /sim/ot_sim.py bias 20     # 방위 오차 20°
```

```bash
docker exec jn-fds python3 /sim/ot_sim.py bias 0      # 원래대로("FDS 지향 오차 끔")
```

- **확인(교신 중):** Qtenv 지상국 글자의 지향 오차가 커지고, 손 실습 5의 FEP 명령이 `LOS`를 응답한다. 콘솔 NOS3 탭에서 지상국 수신 TM 프레임 수가 더 증가하지 않는다.
- **직접 지향:** `docker exec jn-fds python3 /sim/ot_sim.py point 10.30.10.11 180 30` → `ACU TRACK az=180.00 el=30.00 err=…`. FDS가 1초 뒤 다시 덮어쓴다.

## 손 실습 7. 우주 링크(교신 구간 안과 밖)

```bash
docker exec jn-fep python3 /sim/ot_sim.py pass                      # 지금 위성 앙각·방위·거리
```

```bash
docker exec jn-fep python3 /sim/ot_sim.py udptc 10.30.1.10 8010 PING   # FEP → 위성 UDP TC
```

- **교신 구간 밖:** `실패: timed out`(지구에 가려 신호가 도달하지 않는다).
- **교신 중:** 위성의 TM 응답을 수신한다. 콘솔 상단의 위성 교신 시계가 다음 교신까지 남은 시간을, 그래프 아래의 교신 띠가 최고 앙각을 표시한다.
- 교신 구간은 Qtenv ▶▶ 후 약 90초에 시작해 약 10분간 이어진다. 시나리오는 `live_ot/space.yaml`(궤도, 지상국 위치, 차폐각)에서 변경한다.

## 손 실습 8. NOS3 명령 송신(인가된 경로)

COSMOS에서 cFS로 명령을 송신한다. 명령은 COSMOS → 방화벽 → CryptoLib → 지상국 안테나 → S밴드 → radio-sim → cFS 순서로 전달된다.

- **웹 콘솔:** NOS3 탭의 [NOOP 명령 송신]
- **명령줄:**

```bash
./live_ot/nos3/nos3.sh cmd 'CFS_RADIO TO_NOOP'
```

- **COSMOS 화면:** `./live_ot/nos3/nos3.sh gui`로 COSMOS Launcher를 열고, Command Sender에서 `CFS_RADIO`의 명령을 선택한다.

NOS3 탭의 '상향: 운용자 명령 → 위성'과 '명령별 진행' 표에서 확인한다. 아래는 2026-11-16 실행에서 위성이 지평선 아래에 있을 때 송신한 결과다.

| 구간 | 수 |
| --- | --- |
| COSMOS → CryptoLib 명령 | 5 |
| 지상국 RF 송신 TC 프레임 | 5 |
| 위성 수신 TC 프레임 | 4(마지막 NOOP은 우주 링크에서 손실돼 '미도달') |

교신 중에 송신하면 위성 수신 TC 프레임 수가 증가하고 명령이 '도달'로 표시된다. 패킷 상세에는 TC 전송 프레임(우주선 ID, 가상 채널, 프레임 순서), SDLS 보안 헤더(SPI, IV), cFS 명령(이름, 기능 코드, 인자)을 표시한다.

## 손 실습 9. 다른 컨테이너에서 NOS3 명령 주입(차단)

같은 cFS 명령 바이트(TO_NOOP, 8 B)를 COSMOS가 아닌 위성 임무관제(`jn-mcs`)에서 CryptoLib으로 송신한다. 방화벽 규칙은 `jn-gsw` → `jn-crypto:6010`만 허용한다.

```bash
docker exec jn-mcs python3 -c "
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.sendto(bytes.fromhex('1880c00000010000'), ('10.30.10.12', 6010))
print('보냄: TO_NOOP 8 B → 10.30.10.12:6010')"
```

```bash
grep -h '10.30.20.10,10.30.10.12' "$(cat live_ot/results/LATEST)"/*-drops.csv | tail -1
```

결과 예시:

```
6547.875934463,jn_fw_ctl,jn-sup,jn-ctl,10.30.20.10,10.30.10.12,17,42194,6010,허용 규칙 없음
```

- 명령은 임무 운용 제어망 방화벽에서 폐기돼 CryptoLib에 도달하지 않는다. NOS3 탭의 명령 수도 증가하지 않는다.
- **바이트 구성:** `1880`(MID 0x1880, Telemetry Output(TO) 앱 명령) `c000`(순서 플래그, 순서 0) `0001`(데이터 길이 − 1) `00`(기능 코드 0 = NOOP) `00`(체크섬).
- **추가 실습:** 다른 구역(예: OT&E 클러스터의 `gn-ccs`)에서 송신한다. 경로에 방화벽이 여러 대 있으며 첫 방화벽에서 차단된다.

## 손 실습 10. NOS3 텔레메트리 따라가기

cFS의 무선 텔레메트리 송신은 cFS를 시작할 때마다 꺼진 상태다. `run.sh up`이 시작한 따라가기(`nos3.sh follow`)가 교신 중 앙각이 8°(차폐각 + 3°)를 넘으면 자동으로 켠다. 수동으로 켜려면 다음 중 하나를 사용한다.

- **웹 콘솔:** NOS3 탭의 [텔레메트리 송신 켜기]
- **명령줄:**

```bash
./live_ot/nos3/nos3.sh enable-radio-tm
```

```bash
./live_ot/nos3/nos3.sh status       # COSMOS가 우주 링크로 받은 텔레메트리: 패킷별 수·마지막 수신 시각
```

```bash
./live_ot/nos3/nos3.sh sync         # NOS3(42)와 시뮬레이션 궤도의 시각 차·위치 차
```

**NOS3 탭의 '하향: 위성 텔레메트리(TM) → COSMOS'** 는 위성 송신 TM 프레임, 지상국 수신 TM 프레임, COSMOS에 도착한 텔레메트리의 수를 집계한다. 아래는 2026-11-16 실행의 예다.

| 구간 | 수 | 이전 구간 대비 |
| --- | --- | --- |
| 위성 송신 TM 프레임 | 535,291 | |
| 지상국 수신 TM 프레임 | 14,716 | 2.7%(위성은 교신 구간 밖에서도 송신한다) |
| CryptoLib → COSMOS 텔레메트리 | 2,535 | 17%(패킷 수 / 프레임 수이며 손실률이 아니다) |

- 지상국에 도달한 프레임 가운데 약 1.5%는 둘째 IP 단편이 우주 링크에서 손실됐다. IP 단편이 손실된 프레임은 CryptoLib도 처리하지 못한다.
- 나머지 차이는 손실이 아니다. TM 프레임 대부분은 송신할 텔레메트리가 없는 유휴 프레임이고, 마지막 행은 프레임이 아니라 패킷 수다. 지상국이 수신한 패킷 가운데 COSMOS에 도달한 수는 실험 E6(`python3 experiments/e6_impact.py`)가 MID·순서 번호를 대조해 계산한다. 2026-11-24 실행에서는 10,854개가 모두 도달했다.
- 저앙각 교신일수록 비트 오류로 손실되는 프레임(마스터 채널 프레임 카운트가 건너뛴 수)이 많다.
- **패킷 상세:** TM 프레임 안의 cFS 텔레메트리 필드까지 해석한다. 예를 들어 `NOVATEL_OEM615_DATA_TLM`에는 42가 계산한 GPS 위치(ECEF·위경도·고도)가 들어 있다(화면: [console_packet_nos3.png](images/console_packet_nos3.png)).
- **NOS3 창:** 42 3D 창(Cam·Map, 화면: [nos3_42_cam.png](images/nos3_42_cam.png), [nos3_42_map.png](images/nos3_42_map.png))과 COSMOS 창이 WSLg 화면에 표시된다. 42 지도에서 위성이 지상국(Ground station) 상공을 지나는 시각은 Qtenv의 교신 구간과 같다.

## 손 실습 11. Wireshark로 실시간 보기

실시간 스트림 명령의 형식은 [웹 콘솔 README의 Wireshark 연동](../console/README.md#wireshark-연동)에 있다. 그 명령을 Windows에서 실행하면 실행한 시점부터 관측되는 프레임이 Wireshark에 표시된다. 실행이 끝난 pcap은 패킷 탭의 [pcap 받기]로 내려받는다. 예:

```
curl.exe -sN "http://localhost:8080/pcap/jn_ctl/live?token=…" | & "C:\Program Files\Wireshark\Wireshark.exe" -k -i -
```

- 502는 Wireshark가 Modbus/TCP로 해석한다.
- 443은 분석 → Decode As…에서 HTTP로 지정한다(`console/static/wireshark/decode_as_entries`).
- NOS3 UDP 6010/6011/8010/8011은 Wireshark에서 데이터로만 표시된다. 계층별 해석은 웹 콘솔 패킷 상세에서 확인한다.

## 손 실습 12. 내 컨테이너 노드 더하기

망은 모두 `sot/ot_target/`에서 생성한다. 컨테이너 노드를 더하는 순서는 다음과 같다.

1. `topology.yaml`의 `nodes`에 노드를 더한다(`realization: docker`, 구역 `zone`, 역할 `role: host`). `links`에 접속할 스위치와의 링크를 더한다.
2. `ipam.yaml`에 그 노드의 인터페이스 주소와 게이트웨이를 더한다.
3. 다른 구역과 통신하려면 `policy.yaml`의 관로에 규칙을, `flows`에 판정할 흐름을 더한다(기본은 전부 차단이다).
4. 검사와 생성: `python3 tools/check/check_topology.py sot/ot_target --check-host`, `./live_ot/scripts/run.sh gen`
5. Qtenv를 닫고 망을 다시 연결한다: `sudo …/net-down.sh` → `./live_ot/scripts/run.sh down` → `up` → `sudo …/net-up.sh` → `sim Qtenv`

`run.sh up`은 역할을 정하지 않은 새 컨테이너를 443 포트의 자리표시자 HTTP 서버로 실행한다. 다른 이미지를 쓰려면 `live_ot/scripts/run.sh`의 `up` 부분에 그 노드를 더한다.
검사기는 구역 규칙(OT 규칙 `sot/rules/ot.yaml`) 위반을 보고한다.

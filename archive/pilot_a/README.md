# 파일럿 A: 실제 Docker 트래픽이 INET 망을 지나는지 확인

[02 설계](../../docs/design/02_docker_network_workflow_design.md) §11의 A 단계다. 실제 컨테이너 두 개(busybox)가 INET 시뮬레이션 망(스위치 2·라우터 1)을 통해서만 통신하는지, 그 사실을 증거로 남길 수 있는지 확인한다.

```text
pa-client(실제 컨테이너) lab0 10.99.1.10
  → veth ⇄(tc mirred) TAP(IP 없음)
  → INET RealEndpoint(ExtUpperEthernetInterface) → pa_sw1 → pa_r1(라우터) → [A3: 100 Mb/s, 100 km] → pa_sw2
  → INET RealEndpoint → TAP ⇄(tc) veth → pa-server(실제 컨테이너) lab0 10.99.2.20 (busybox httpd)
```

- 토폴로지·주소: [sot/pilot_a](../../sot/pilot_a/). 구조 검사기를 통과한다(오류 0).
- NED, 구성기 XML, TAP 이름, 호스트 스크립트는 `tools/gen/sot_to_omnet.py`가 생성한다. 생성물은 `simulations/generated/`에 있다.
- A3 링크는 일부러 100 Mb/s·100 km로 두었다. 트래픽이 INET을 지났다면 두 가지가 관측되어야 한다.
  - 최소 왕복 지연이 전파 지연(경로 100.16 km × 2 / 2e8 m/s ≈ 1.0 ms) 이상이다.
  - 처리량이 100 Mb/s 미만이다.

  호스트 veth로 우회하면 수십 µs, 수 Gb/s가 나온다.

## 준비 상태 (2026-11-10)

| 항목 | 상태 |
| --- | --- |
| 격리 INET 빌드 | `~/inet-4.5.4-emu`. 설치본 `~/inet-4.5.4`의 사본이며, NetworkEmulationSupport를 켜고 [INET 수정 패치](../../tools/inet-patches/)(BPDU 직렬화)를 적용했다. [build-inet-emu.sh](../../tools/setup/build-inet-emu.sh)(지금은 `tools/setup`) |
| 프로젝트 NED 타입 | [model/ned/dtwin/node](../../model/ned/dtwin/node/): DtRouter, DtSwitch, DtHost, RealEndpoint |
| sudo 없는 리허설 | **17/17 통과**: basic 12, stop 3, linkbreak 2. 아래 표 참고 |
| 실제 Docker 실행 | **17/17 통과**(2026-11-10 15:51, tc 연결 방식). 첫 시도(bridge 방식)는 7/12였다. 아래 "실제 실행 결과" 참고 |

### 리허설 결과

[scripts/rehearse-userns.sh](scripts/rehearse-userns.sh)는 Docker 대신 사용자·네트워크 네임스페이스 안의 프로세스를 컨테이너로 쓴다. 생성된 `net-up.sh`를 수정 없이 그대로 실행하고, 시뮬레이션과 판정도 실제 실행과 같은 스크립트로 돌린다. 세 번 돌렸고 세 번 모두 같은 판정이었다.

| ID | 확인한 것 | 관측(3회 범위) |
| --- | --- | --- |
| T1·T2 | 컨테이너 NIC는 lo, lab0뿐. MAC·MTU·경로가 원본과 일치 | 일치 |
| T3 | 호스트 TAP·bridge·veth에 IP 없음 | 없음 |
| T4·T5 | 게이트웨이(INET 라우터) ping, ARP로 INET 라우터 MAC 학습 | 3/3, `0a:aa:00:00:00:03` |
| T6 | 상대 컨테이너 ping 최소 RTT ≥ 1.001 ms | 1.43–2.03 ms, 10/10 |
| T7 | 실제 TCP HTTP 왕복 | 성공 |
| T8 | 20 MiB 처리량 < 100 Mb/s | 18.4–24.4 Mb/s |
| T9 | INET 라우터 pcap에 실제 TCP·ICMP·ARP, 최대 프레임 1518 B(MTU+헤더+FCS) | TCP 약 45,500 프레임 |
| T10 | 실시간 지연(경과 − 시뮬레이션 시각) 증가 < 1 s | 증가 −0.001 s, simsec/sec ≈ 1.000 |
| S1·S2 | 시뮬레이션 정지 뒤 ping 0 응답, 새 HTTP 실패(우회 없음) | 0/3, 타임아웃 |
| L1·L2 | LinkBreak: 40 s에 A3 링크를 끊기 전 HTTP 성공, 끊은 뒤 새 HTTP 실패 | 성공 / 실패 |

**리허설이 알려 준 것**

1. **처리량은 INET 링크가 아니라 에뮬레이션 경로에서 묶인다.** 100 Mb/s 링크에서 18–24 Mb/s가 나왔다. 실시간 지연은 늘지 않았으므로 시뮬레이션이 뒤처진 것은 아니다. TAP 읽기·쓰기와 스케줄러 콜백 경로의 한계로 보이지만 원인은 아직 확인하지 않았다. 02의 D 단계(성능 검증)에서 측정 수치를 해석할 때 이 상한을 먼저 확인해야 한다.
2. **게이트웨이 ping에도 0.7–1.0 ms가 든다.** 라우터까지는 130 m라 전파 지연이 거의 0이다. 따라서 이 값은 에뮬레이션 경로의 왕복 처리 시간이다.
3. **INET pcap에는 FCS 4 B가 포함된다.** 최대 프레임은 1514가 아니라 1518 B다.

**리허설로 확인하지 못한 것**

- Docker 자체: `network_mode none` 컨테이너와 busybox 도구.
- 호스트 네임스페이스의 br_netfilter와 Docker iptables(FORWARD 기본 DROP). 새 네임스페이스에는 규칙이 비어 있다. 실제로 이 차이 때문에 1차 실제 실행이 실패했다(위 결과 참고).
- 호스트 쪽 실제 TAP 캡처.

## 실제 실행 결과 (2026-11-10)

| 실행 | 연결 방식 | 결과 | 폴더 |
| --- | --- | --- | --- |
| 1차 15:26 | 단말 전용 bridge | basic 7/12. ARP만 통과하고 IPv4는 버려졌다 | `results/20261110-152622-Run` (판정 파일은 덮어써짐, `NOTE.md` 참고) |
| 2차 15:51 | tc mirred 리다이렉트 | **basic 12/12, stop 3/3** | `results/20261110-155123-Run` |
| 2차 15:52 | tc mirred 리다이렉트 | **linkbreak 2/2** | `results/20261110-155210-LinkBreak` |

**1차 실패 원인**

- 측정값: 컨테이너가 ping을 보내는 동안 호스트 veth 수신은 +5인데 TAP 송신은 +0이었다.
- 원인: Docker가 `net.bridge.bridge-nf-call-iptables=1`을 전역으로 켠다. 그래서 bridge를 지나는 IPv4가 iptables FORWARD(Docker 기본 DROP)를 지난다. bridge별 `nf_call_iptables 0`은 이 전역 값을 끄지 못한다.
- 조치: veth와 TAP을 tc mirred로 직접 이었다(02 §4 개정). 호스트 방화벽은 바꾸지 않았다.

**2차 관측값** (실제 busybox 컨테이너, busybox ping·wget·httpd)

- 게이트웨이 RTT: 최소 0.76 ms
- 상대 컨테이너 RTT: 최소 1.51 ms. 기대 하한은 1.00 ms다.
- 20 MiB 처리량: 21.0 Mb/s
- INET 라우터 pcap: 실제 TCP 45,824 프레임, 최대 1518 B
- 실시간 지연 증가: 0 s
- 시뮬레이션을 멈춘 뒤: ping 0/3, HTTP 실패
- 링크를 끊은 뒤: 새 HTTP 실패

리허설과 같은 범위의 값이다.

## 실제 Docker로 실행하는 절차

명령은 모두 `pilot_a/` 폴더에서 실행한다.

```bash
cd pilot_a
./scripts/run.sh gen      # 원본 검사 → 생성(이미 되어 있으면 같은 결과)
./scripts/run.sh up       # pa-client, pa-server를 network none으로 시작
```

```bash
sudo ./simulations/generated/net-up.sh
```

`net-up.sh`는 실제 단말마다 다음 일을 한다. 실행 전에 내용을 확인한다.

1. 사용자 소유 TAP과 veth를 하나씩 만들고, 둘을 tc mirred 리다이렉트로 양방향으로 잇는다.
2. veth 한쪽을 컨테이너에 `lab0`으로 넣고, 원본의 IP, MAC, MTU 1500, 기본 경로를 설정한다.
3. 오프로드와 IPv6를 끈다.
4. 호스트 쪽 인터페이스에 주소가 없는지 확인한다.

예전 설정이 남아 있으면 `net-down.sh`를 먼저 실행한다. 예전 bridge 방식의 잔여물도 지운다.

다른 Docker 망이나 호스트 주소는 건드리지 않는다.

시뮬레이션은 터미널 하나에서 실행한다(실시간, Ctrl+C로 끝냄).

```bash
./scripts/run.sh sim Cmdenv Run
```

판정은 다른 터미널에서 실행한다. `stop`은 시뮬레이션을 끝내므로 마지막에 돌린다.

```bash
./scripts/run.sh check basic
```

```bash
./scripts/run.sh check stop
```

링크 단절 시험은 시뮬레이션을 LinkBreak 설정으로 다시 시작한 직후 실행한다. 약 50초가 걸린다.

```bash
./scripts/run.sh sim Cmdenv LinkBreak
```

```bash
./scripts/run.sh check linkbreak
```

정리는 다음 두 명령으로 한다.

```bash
sudo ./simulations/generated/net-down.sh
```

```bash
./scripts/run.sh down
```

화면으로 보려면 `./scripts/run.sh sim Qtenv Run`으로 실행한다. Qtenv에서 일시정지해도 컨테이너의 TCP 타이머는 멈추지 않으므로, 그 실행의 지연 수치는 쓰지 않는다(02 §9).

결과는 `results/<시각>-<설정>/`에 남는다.

- `manifest.json`: 원본·생성물·libINET 해시, 이미지 digest
- `sim.log`
- `pa_r1.pcap`
- `check-*.md`, `check-*.json`

## Qtenv 창이 Windows에 안 보일 때 (WSLg)

2026-11-10 15:04부터 WSLg 로그(`/mnt/wslg/weston.log`)에 `rdp_allocate_shared_memory: Failed ... Input/output error`가 반복되었다. 이 상태에서는 리눅스 쪽에 Qtenv 창이 떠 있어도 Windows 화면에 나타나지 않는다. 창 존재 여부는 `xwininfo -root -tree | grep Qtenv`로 확인한다. 작업표시줄 아이콘만 남고 창이 멈춘 것처럼 보인다. Qtenv나 메모리 문제가 아니다.

**복구 방법**: Windows PowerShell에서 `wsl --shutdown`을 실행하고 Ubuntu를 다시 연다. WSL 전체가 재시작되므로 컨테이너와 TAP·veth 연결이 모두 사라진다. 아래 순서로 다시 띄운다.

```bash
cd <저장소>/pilot_a   # 새 셸은 홈 폴더에서 시작한다
./scripts/run.sh down     # 멈춘 컨테이너 제거
./scripts/run.sh up       # 새 컨테이너
```

```bash
sudo ./simulations/generated/net-up.sh
```

```bash
./scripts/run.sh sim Qtenv Run     # 창이 뜨면 Run(F5)
```

## 주의: opp_run에 이미 네트워크 권한이 있다

`~/omnetpp-6.0.3/bin/opp_run`과 `opp_run_release`에 `cap_net_admin,cap_net_raw=eip` 파일 권한이 붙어 있다. 2026-11-10에 확인했고, 파일 시각은 7월 27일이다. 이 저장소에서 붙인 것은 아니다.

- **사용자의 모든 OMNeT++ 실행이 이 권한을 가진다.** 이 사용자로 실행하는 OMNeT++ 시뮬레이션은 어느 것이든 호스트 인터페이스를 만들고 바꿀 수 있다. 조사 01 §6은 권한을 전용 바이너리에만 주라고 권한다.
- **TAP이 없으면 시뮬레이션이 새로 만들어 버린다.** 그러면 시뮬레이션은 돌지만 컨테이너와 연결되지 않는다. 그래서 `run.sh sim`은 net-up.sh가 만든 TAP과 veth가 tc 리다이렉트로 이어져 있는지 먼저 확인하고, 아니면 시작하지 않는다.
- **드라이런에서 실제로 이 일이 있었다.** 이 동작을 확인하던 드라이런 한 번이 호스트에 임시 TAP 두 개를 만들었다. 프로세스가 끝나면서 TAP도 사라졌고, 남은 것은 없다.
- 권한을 지울지(`sudo setcap -r`)는 다른 프로젝트가 이 권한에 기대는지 확인한 뒤 정한다.

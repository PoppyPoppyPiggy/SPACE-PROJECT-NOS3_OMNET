# 02 구조 실트래픽 실행 (24노드, 실제 컨테이너 10개)

[02 설계](../../docs/design/02_docker_network_workflow_design.md)의 3개 사이트를 원본 [sot/current_02](../../sot/current_02/)에서 생성했다. 업무 흐름 F0–F7을 실제 컨테이너 트래픽으로 보낸다.

- 02 구조의 G2(단일 WAN core)와 G8(경계 방화벽 없음) 미충족은 알고 수용한 상태로 생성했다(`--accept G2,G8`, 02 §1).
- 서비스는 **임시**다. 실제 업무 서비스는 파일럿 B 범위다.
  - `*-db`: 실제 PostgreSQL 16
  - `*-api`, `*-objects`: 443 포트의 HTTP 자리표시 서버(TLS 없음)
  - 이미지: `postgres:16-alpine`(digest 고정)
- 연결 방식은 파일럿 A와 같다. veth와 TAP을 tc mirred로 잇는다.

## 결과 (2026-11-10)

| 실행 | 결과 |
| --- | --- |
| sudo 없는 리허설(`scripts/rehearse-userns.sh`) | 흐름 14/14 통과. 사이트 간 7개 모두 WAN core pcap에서 관측 |
| 실제 컨테이너 | **흐름 14/14 통과**(`results/20261110-171402-Run/flows-once.md`). DB 흐름은 실제 `psql` 질의. 사이트 간 7개 모두 WAN core pcap에서 관측 |
| Qtenv | 사이트 바닥판, 역할 아이콘, Docker 표시를 넣었다. 링크 화살표는 HTTP 파랑, PostgreSQL 초록, 그 밖의 프레임 회색이다. Fast(F6)에서 두 색 모두 그려지는 것을 화면 캡처로 확인했다 |

처음 실제 실행은 3/14였다. 임시 HTTP 스크립트에 `#!/bin/sh`가 없어서, musl의 `nc -e`가 스크립트를 실행하지 못하고 연결을 끊었다. 고친 뒤 14/14가 나왔다.

## 실행

명령은 모두 `live_02/` 폴더에서 실행한다. [live_ot](../../live_ot/README.md)와 노드 이름(dev-api 등)이 같아 컨테이너 이름과 호스트 인터페이스 이름(TAP·veth)이 겹치므로, live_ot가 떠 있으면 먼저 내린다.

```bash
cd live_02
./scripts/run.sh gen      # 원본 → simulations/generated/ 생성
./scripts/run.sh up
```

```bash
sudo ./simulations/generated/net-up.sh
```

```bash
./scripts/run.sh sim Qtenv          # 창이 뜨면 Fast(F6)
```

```bash
./scripts/run.sh flows loop --minutes 30 --interval 1.5   # 연속 트래픽
```

```bash
./scripts/run.sh flows once         # 14개 흐름 판정
```

## 콘솔 창 (Windows Terminal)

| 명령 | 창 |
| --- | --- |
| `./scripts/console.sh all` | 패킷 콘솔 4개를 탭으로 연다(WAN, 대전, 경남, 전남) |
| `./scripts/console.sh packets dj --port 5432` | 대전 사이트의 PostgreSQL만 본다. SQL 문, 행 데이터, 완료 메시지가 보인다 |
| `./scripts/console.sh packets wan --node test-api` | WAN에서 test-api가 주고받는 패킷만 본다 |
| `./scripts/console.sh shell dev-api` | dev-api 컨테이너 셸을 연다. 역할, 주소, 그 노드가 시작하는 흐름의 예시 명령이 안내된다 |
| `./scripts/console.sh print packets gn` | 창을 따로 띄우지 않고 지금 터미널에서 본다 |

**패킷 콘솔이 읽는 것**: INET 라우터가 기록하는 pcap이다. WAN core와 사이트별 경계 라우터 세 곳의 pcap을 실시간으로 따라간다. 시뮬레이션을 다시 시작하면 새 실행의 pcap으로 자동으로 옮겨 간다.

**보이는 것**

- 주소 대신 노드 이름이 보인다.
- 정책의 흐름 ID가 붙는다. 예: `[F2a]`. 응답 방향에는 `↩`가 붙는다.
- TCP 플래그
- HTTP 요청·응답 줄과 본문
- PostgreSQL 메시지: 시작, SQL, 열, 행, 완료, 오류
- ARP와 ping

**한계**

- 라우터 pcap은 같은 패킷을 받을 때와 보낼 때 두 번 기록한다. 콘솔은 같은 IP 패킷을 한 번만 보여 준다.
- TLS를 켜면 데이터 내용은 보이지 않는다. 콘솔에는 "TLS 암호화 데이터"로만 표시된다.

## 정리

Qtenv 창을 먼저 닫은 뒤 아래를 실행한다.

```bash
sudo ./simulations/generated/net-down.sh
```

```bash
./scripts/run.sh down
```

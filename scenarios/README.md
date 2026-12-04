# 공격 시나리오

침해를 가정한 공격자 호스트(`atk-it`, DT&E 클러스터 업무망)가 단계를 순서대로 수행하는 우회 공격이다. 파일 하나가 시나리오 하나다.
실행기는 공격자 컨테이너 안에서 각 단계를 실제로 시도하고, 차단 여부와 방화벽 차단 기록에 **이번 시도의 새 줄이 남았는지**를 확인한다.
배경과 단계별 계획은 [테스트베드 계획](../docs/design/04_testbed_plan.md) §2·§4에 있다.

| 파일 | 시나리오 | 단계 |
| --- | --- | --- |
| [sc01_supply_chain.yaml](sc01_supply_chain.yaml) | SC1 공급망 우회 | 정찰 → 위조 시험 요청(N15) → 위조 배포본(N16) → 열진공 챔버 PLC 조작(N19) |
| [sc02_ground_command.yaml](sc02_ground_command.yaml) | SC2 지상 명령 우회 | COSMOS 명령 중계 접속(N17) → FEP 원격명령 주입(N18) |

## 실행

Qtenv에서 ▶▶로 시뮬레이션을 실행하는 동안 저장소 루트에서 실행한다. 시뮬레이션이 멈춰 있으면 패킷이 방화벽에 도달하지 않아 결과가 '미도달 · 차단 기록 없음'(FAIL)이 된다. 실패한 단계의 출력은 보고에 함께 기록된다.

```bash
python3 scenarios/run.py scenarios/sc01_supply_chain.yaml scenarios/sc02_ground_command.yaml
```

- 보고는 마지막 실행 폴더(`live_ot/results/LATEST`)에 `scenario-<id>.json`과 `scenario-<id>.md`로 기록한다. 다른 폴더는 `--run-dir`로 지정한다.
- 종료 코드는 모든 단계가 기대와 같으면 0, 하나라도 다르면 1, 시나리오 파일이나 입력에 오류가 있으면 2다.
- 우회 공격 대응 단계 2(현재)의 기대 결과: 정찰은 **연결됨**이다(같은 구역 안이므로 방화벽을 지나지 않는다). 나머지 단계는 **차단·기록됨**이다.

## 시나리오 파일

| 필드 | 내용 |
| --- | --- |
| `id`, `title` | 시나리오 번호와 이름 |
| `target` | 대상 구조(`sot/` 아래 폴더) |
| `attacker` | 단계를 수행하는 노드(흐름 단계는 모두 이 노드에서 시작해야 한다) |
| `level` | 이 시나리오가 시험하는 우회 공격 대응 단계(1~5) |
| `assumption`, `refs` | 가정과 근거 사례(실제 발생했거나 입증된 공격) |
| `steps` | 단계 목록(단계마다 `flow`(정책 흐름 번호) 또는 `cmd`(셸 명령) 중 하나, `sparta`(SPARTA 기법), `attack_ics`(ATT&CK for ICS 기법), `expect`(`blocked` 또는 `reach`)) |

단계 제목과 기법 이름은 시나리오 파일에 적지 않는다. 실행기가 [explain.yaml](../sot/ot_target/explain.yaml)의 `sparta`에서 읽는다(콘솔·Qtenv와 같은 문구).

## 새 시나리오 만들기

용어는 [GLOSSARY.md](../GLOSSARY.md)를 따른다. 논문 초안의 "시나리오 1·2"(신뢰 경로 공급망 공격)는 기존 SC1·SC2와 번호가 겹치지 않도록 SC3·SC4로 작성한다.

### 점검표

1. **공격 종류를 정한다.**
   - 우회 시도(정책이 차단하는 경로): 단계마다 `expect: blocked`를 쓴다. 흐름은 `policy.yaml`에 공격자가 시작하는 차단 흐름(N…)으로 정의돼 있어야 한다.
   - 신뢰 경로 공격(정책이 허용하는 경로의 악용): `attacker`를 침해를 가정한 신뢰 노드(예: `dev-api`)로 두고, 허용 흐름(F…, O…) 단계를 `expect: reach`로 쓴다.
2. **새 흐름이 필요하면 `sot/ot_target/policy.yaml`의 `flows`에 추가한다**(출발·도착·프로토콜·포트·기대). 흐름마다 `sot/ot_target/explain.yaml`도 수정한다. `tests/pcap/test_console_explain.py`가 이 규칙을 확인한다.
   - `flows.<ID>`: 공급망 단계(`stage`: dev, intake, ground_test, release, operations, space_link)와 이유(`why`). 차단 흐름은 그 흐름의 대상 단계에 두고 원칙(`p`)과 차단 실패 시 영향(`impact`)을 적는다.
   - 차단 흐름이면 `sparta.flows.<ID>`: 그 흐름에 대응하는 SPARTA 기법.
   - 공격자 호스트(`atk-it`)가 시작하는 차단 흐름이면 `sparta.attacks`에도 단계 하나를 추가한다(`run.py`가 시나리오 단계 제목으로 쓴다).
   - 처음 쓰는 기법이면 `sparta.techniques.<ID>`: 영어·한국어 이름.
3. **시나리오 파일을 작성한다**('시나리오 파일' 절의 표). 차단 단계의 `sparta`는 `explain.yaml`의 `sparta.flows`와 같아야 하고, 허용 흐름 단계의 `sparta`는 `sparta.techniques`에 있는 기법이면 된다.
4. **파일만 검사한다**: `python3 scenarios/run.py scenarios/새파일.yaml --check`
5. **시험을 실행한다**: `python3 -m pytest -q tests`. 흐름 수를 고정한 시험은 없다. 흐름을 추가해도 정책과 설명이 일치하면 통과한다.
6. **망에 반영할 필요가 있는지 확인한다.**
   - 차단 흐름만 추가했으면 방화벽 규칙은 그대로(기본 차단)이므로 다시 생성하지 않고 바로 시도한다.
   - 허용 흐름 때문에 관로 규칙(`policy.yaml`의 `conduits`)을 변경했거나 노드를 추가했으면 `./live_ot/scripts/run.sh gen`을 실행한 뒤 시뮬레이션을 새로 시작한다. 방화벽 규칙은 생성물에 포함된다.
7. **Qtenv ▶▶ 실행 중에 시나리오를 실행하고** 실행 폴더의 `scenario-<id>.md`를 확인한다. 실행 폴더의 경로는 `live_ot/results/LATEST`(폴더가 아니라 경로를 적은 파일)에 있다.
8. **영향을 측정한다**: `python3 experiments/e6_impact.py`. 보고에 기록된 단계 시각으로 실행을 시나리오 전·중·후로 나눠 명령 도달·지연·지터와 텔레메트리 전달률·끊김을 산출한다([실험](../experiments/README.md)).

### 현재 제약

- 단계는 모두 `attacker` 노드 안에서 실행한다. 단계마다 출발 노드가 다른 시나리오는 아직 작성할 수 없다.
- 판정은 연결 수준이다. 업무 서버 8대는 자리표시자이므로 배포본의 내용(위조 여부)은 망을 지나지 않는다.
- UDP 단계는 UDP로 송신한다(BusyBox `nc -u`). 응답하지 않는 상대에는 도달 여부를 확인할 수 없어 `reach` 판정이 실패할 수 있다. 차단 단계는 프로토콜까지 일치하는 차단 기록으로 판정한다.
- 영향은 시나리오 단위(전·중·후)로 측정한다(실험 E6). 단계별로 나누지 않으며, 위성 상태(명령 거부, 모드 변화)는 아직 측정하지 않는다.
- `level`(1–5)은 [테스트베드 계획](../docs/design/04_testbed_plan.md) §2의 우회 공격 대응 단계다. 논문 초안의 충실도 단계와는 다르다.

### 파일 검사

```bash
python3 scenarios/run.py scenarios/새파일.yaml --check
```

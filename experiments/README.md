# 실험

실행 폴더(`live_ot/results/<실행>`)의 기록에서 수치를 다시 산출한다. 실험 하나가 모듈 하나다.
측정 항목과 이유는 [테스트베드 계획](../docs/design/04_testbed_plan.md) §5에 있다.

| 실험 | 측정 항목 | 모듈 | 상태 |
| --- | --- | --- | --- |
| E1 기본 성능·제약 | 규모, 실행 환경, 관측 자료 크기, 흐름 판정 | [e1_baseline.py](e1_baseline.py) | 구현 |
| E2 정상 상태 망 품질 | 흐름 종류별 지연·손실, 크기별 처리량 | – | 예정 |
| E3 저궤도 링크·스트레스 | 앙각별 SNIR·손실, 한계 부하 | – | 예정 |
| E4 통제 효과성 | 차단·기록됨 비율, 방화벽별·SPARTA 기법별 차단·기록된 흐름 수, 암호 경로, 시나리오 | [e4_controls.py](e4_controls.py) | 구현 |
| E4b 통제 끔/켬 비교 | 통제 미적용 시와 적용 시의 공격 단계 성공 수 | – | 예정 |
| E5 시나리오 SC1·SC2 | 공격 단계별 차단·기록 여부 | [scenarios/run.py](../scenarios/run.py) | 구현 |
| E6 시나리오 영향 | 시나리오 전·중·후의 명령 도달·지연·지터, 텔레메트리 전달률(교신 중 우주 링크, 지상 구간)과 끊김(위치별) | [e6_impact.py](e6_impact.py) | 구현 |

## 실행

저장소 루트에서 실행한다. 실행 폴더를 지정하지 않으면 마지막 실행(`live_ot/results/LATEST`)을 읽는다.

```bash
python3 experiments/e1_baseline.py
```

```bash
python3 experiments/e4_controls.py
```

```bash
python3 experiments/e4_controls.py --run-dir live_ot/results/20261116-133105-Run
```

```bash
python3 experiments/e6_impact.py
```

- 보고는 `<실행 폴더>/experiments/`에 `<실험>.json`과 `<실험>.md`로 기록한다. 위치는 `--out`으로 변경한다.
- E1은 판정 기록이 없어도 실행된다(흐름 판정 항목만 "기록 없음"으로 표시한다).
- E4는 판정 기록이 필요하다(`./live_ot/scripts/run.sh flows once` 또는 `scenarios/run.py`). 없으면 이유를 출력하고 종료 코드 2로 끝난다.
- E6는 NOS3 관측점 pcap만 있으면 실행된다. 시나리오 보고(`scenario-*.json`)에 단계별 시작·끝 시각이 있으면 실행을 시나리오 전·중·후로 나눈다. '중'은 첫 단계 시작부터 마지막 단계 종료 후 정착 시간(기본 60초, `--settle`)까지다. 단계 시각이 없으면 실행 전체를 한 창으로 측정한다. 2026-11-24 이전에 생성한 시나리오 보고에는 단계 시각이 없다.
- E6의 창은 시나리오 단위다. 단계 하나는 수 초로 끊김 기준(기본 3초, `--gap`)보다 짧아 단계별로 나누지 않는다.
- E6는 NOS3 관측점 pcap 4개를 처음부터 끝까지 한 번 읽는다(전체를 메모리에 적재하지 않는다). 79 MB 실행에 약 12초가 걸렸다.
- 지상 구간 전달률은 TM 패킷을 MID·순서 번호로 대조해 계산한다. TM 프레임은 대부분 유휴 프레임이므로 COSMOS의 패킷 수를 지상국의 프레임 수로 나눈 값은 전달률이 아니다.

## 실행 폴더의 저장 항목

실행 하나(Qtenv ▶▶부터 정지까지)마다 `live_ot/results/<날짜-시각>-Run/` 폴더 하나가 생성된다. `live_ot/results/LATEST`는 폴더가 아니라 마지막 실행 폴더의 경로를 적은 파일이다.

| 파일 | 생성 주체 | 내용 |
| --- | --- | --- |
| `<장비>.pcap` (10개) | 망 트윈의 관측점 | 그 장비를 통과한 패킷. 예: `dj_fw.pcap`(DT&E 클러스터 경계 방화벽), `jn_gs_rf.pcap`(지상국 안테나·RF, 지상국 시점), `jn_sat_rf.pcap`(위성 통신 탑재체, 시뮬레이터 시점) |
| `<방화벽>-drops.csv` | 상태 기반 방화벽(지상국 안테나·RF 포함) | 폐기한 패킷마다 한 줄: 시뮬레이션 시각, 구역, 출발·도착, 프로토콜(번호: 6 TCP, 17 UDP), 포트, 사유 |
| `Run-#0.sca` · `.vec` · `.vci` | OMNeT++ | 통계(스칼라·벡터): 앙각, SNIR, 실시간 스케줄러 읽기 등 |
| `sim.log` | OMNeT++ | 시뮬레이션 출력(앞부분에 실행 시작 궤도 시각) |
| `manifest.json` | `run.sh sim` | 입력·생성물·빌드 해시값, 컨테이너 이미지 |
| `scenario.json` | `run.sh sim` | 궤도 epoch와 지상국 위치(시나리오 보고가 아니다) |
| `flows-once.json` | `run.sh flows once` | 정책 흐름 판정 |
| `scenario-<id>.json` · `.md` | `scenarios/run.py` | 시나리오 보고(단계별 결과, 차단한 방화벽, 시작·끝 시각) |
| `experiments/<실험>.json` · `.md` | `experiments/*.py` | 실험 보고 |

pcap과 `.vec`는 수 GB가 될 수 있다. 전체를 읽지 말고 필요한 부분만 읽는다.

## 새 실험 더하기

- 모듈 하나(`eN_이름.py`)에 `summarize(run_dir, sot, …) -> dict`, `to_markdown(…) -> str`, CLI(`--run-dir`, `--out`)를 둔다.
- 실행 폴더·SoT·주소표·흐름 판정 도구는 [tools/runs.py](../tools/runs.py)의 `resolve_run_dir`, `load_sot`, `bindings_ip`, `flows_tool`로 읽는다.
- 시험은 `tests/experiments/`에 임시 실행 폴더 픽스처로 작성한다. docker·OMNeT++ 없이 실행된다.

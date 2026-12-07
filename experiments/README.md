# Experiments

Recomputes figures from the records of a run folder (`live_ot/results/<run>`). Each experiment is one module.

| Experiment | Measured items | Module | Status |
| --- | --- | --- | --- |
| E1 baseline performance and limits | scale, run environment, observation data size, flow verdicts | [e1_baseline.py](e1_baseline.py) | implemented |
| E2 steady-state network quality | latency and loss per flow type, throughput per size | – | planned |
| E3 LEO link and stress | SNIR and loss per elevation, load limit | – | planned |
| E4 control effectiveness | blocked and recorded ratio, blocked and recorded flows per firewall and per SPARTA technique, encrypted path, scenarios | [e4_controls.py](e4_controls.py) | implemented |
| E4b controls off/on comparison | number of successful attack steps without and with controls | – | planned |
| E5 scenarios SC1·SC2 | blocked and recorded or not, per attack step | [scenarios/run.py](../scenarios/run.py) | implemented |
| E6 scenario impact | command delivery, latency and jitter before, during and after the scenario; telemetry delivery ratio (space link during the pass, ground segment) and outages (by location) | [e6_impact.py](e6_impact.py) | implemented |

## Running

Run from the repository root. If no run folder is given, the last run (`live_ot/results/LATEST`) is read.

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

- Reports are written to `<run folder>/experiments/` as `<experiment>.json` and `<experiment>.md`. Change the location with `--out`.
- E1 runs even without verdict records (only the flow verdict items are shown as "no record").
- E4 needs verdict records (`./live_ot/scripts/run.sh flows once` or `scenarios/run.py`). Without them it prints the reason and ends with exit code 2.
- E6 runs as long as the NOS3 observation point pcaps exist. If the scenario reports (`scenario-*.json`) have start and end times per step, the run is split into before, during and after the scenario. "During" lasts from the start of the first step to the end of the last step plus the settling time (default 60 s, `--settle`). Without step times the whole run is measured as one window. Scenario reports created before 2026-11-24 have no step times.
- E6 windows are per scenario. One step lasts a few seconds, shorter than the outage threshold (default 3 s, `--gap`), so the run is not split per step.
- E6 reads the four NOS3 observation point pcaps once from start to end (it does not load them whole into memory). A 79 MB run took about 12 s.
- The ground segment delivery ratio is computed by comparing TM packets by MID and sequence count. Most TM frames are idle frames, so COSMOS packet count divided by ground station frame count is not a delivery ratio.

## Contents of a run folder

Each run (from Qtenv ▶▶ until stop) creates one folder `live_ot/results/<date-time>-Run/`. `live_ot/results/LATEST` is not a folder but a file holding the path of the last run folder.

| File | Created by | Content |
| --- | --- | --- |
| `<device>.pcap` (10) | observation points of the network model | packets that passed that device. Examples: `dj_fw.pcap` (DT&E cluster boundary firewall), `jn_gs_rf.pcap` (ground station antenna and RF, ground station side), `jn_sat_rf.pcap` (satellite communication payload, simulator side) |
| `<firewall>-drops.csv` | stateful firewalls (including the ground station antenna and RF) | one line per dropped packet: simulation time, zone, source and destination, protocol (number: 6 TCP, 17 UDP), port, reason |
| `Run-#0.sca` · `.vec` · `.vci` | OMNeT++ | statistics (scalars and vectors): elevation, SNIR, real-time scheduler reads and so on |
| `sim.log` | OMNeT++ | simulation output (run start orbit time near the top) |
| `manifest.json` | `run.sh sim` | hashes of inputs, generated files and builds, container images |
| `scenario.json` | `run.sh sim` | orbit epoch and ground station position (not a scenario report) |
| `flows-once.json` | `run.sh flows once` | policy flow verdicts |
| `scenario-<id>.json` · `.md` | `scenarios/run.py` | scenario report (result per step, firewall that blocked, start and end times) |
| `experiments/<experiment>.json` · `.md` | `experiments/*.py` | experiment report |

pcap and `.vec` files can be several GB. Do not read them whole; read only the part you need.

## Adding an experiment

- Put `summarize(run_dir, sot, …) -> dict`, `to_markdown(…) -> str` and a CLI (`--run-dir`, `--out`) in one module (`eN_name.py`).
- Read the run folder, SoT, address table and flow verdict tool with `resolve_run_dir`, `load_sot`, `bindings_ip` and `flows_tool` in [tools/runs.py](../tools/runs.py).
- Write tests in `tests/experiments/` with temporary run folder fixtures. They run without docker or OMNeT++.

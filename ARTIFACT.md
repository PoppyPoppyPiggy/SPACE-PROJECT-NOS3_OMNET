# SOS testbed — anonymized artifact

This archive accompanies the paper "SOS: A Satellite Operations Security Testbed for Assessing the Mission Impact of Cyber Threats" (under double-blind review).

## Start here

The wiki in [`docs/wiki/`](docs/wiki/Home.md) is the main documentation and is also shown in the console's **Wiki** tab:

| Page | Content |
| --- | --- |
| [Home](docs/wiki/Home.md) | Entry point and page index |
| [System architecture](docs/wiki/System-Architecture.md) | Organizations and zones, command and telemetry paths |
| [User guide](docs/wiki/User-Guide.md) | Installation check, running, web console, troubleshooting |
| [Attack scenarios](docs/wiki/Attack-Scenarios.md) and [Technique mapping](docs/wiki/Technique-Mapping.md) | Scenario steps and their SPARTA techniques (one page per technique) |
| [Impact assessment](docs/wiki/Impact-Assessment.md) and [IV&V view](docs/wiki/IVV-View.md) | Mission metrics, check points A and B, and the judgments of a test |

## Layout

| Path | Content |
| --- | --- |
| `sot/ot_target/` | Single source of truth (YAML) for the ground and link segments: topology, addressing, policy flows, and the text shown in the console |
| `tools/gen/`, `tools/check/` | Generator from the source of truth to OMNeT++ (NED, ini, network scripts) and the structure checker |
| `model/` | Project OMNeT++ 6 / INET 4.5 model: stateful firewall, real-time scheduler, orbit, ground antenna tracking, Earth blockage, thermal noise, space-link MAC |
| `live_ot/` | Main run: Docker containers attached to the network model, NOS3 coupling, run scripts |
| `ivv/` | Test runner for the operational path: test definitions (`ivv/tests/*.yaml`), condition application, command schedule, record collection, mismatch and impact judgment |
| `scenarios/` | SPARTA-based attack scenario definitions and their checker |
| `console/` | Web console (traffic, contact window, layer-by-layer packet decoding, judgments) |
| `experiments/` | Scripts that compute figures and reports from a run folder |
| `results/` | Per-run records behind the tables and figures of the paper (below) |
| `tests/` | pytest suite (`python3 -m pytest -q tests`) |

## Results used in the paper

| Paper item | File |
| --- | --- |
| Fig. 4, Table III (Scenario 1, attitude error) | `results/scenario1_attitude/fig4_s1_attitude_error_{5,15,30}deg_bias.csv` (0.1 s grid, −20…175 s after science mode entry), `table3_s1.csv` (per-run metrics), `table_s1_thresholds.csv` (excess area at tolerances of 1–5°) |
| Table IV (Scenario 2, file delivery) | `results/scenario2_data_delivery/fig5_s2_file_reception_points.csv` (per run: measured rate, reception, missing bytes, completion time), `fig5_s2_file_reception_means.csv` |
| Table V (operational path) | `results/operational_path/summary.csv` (first run of the normal condition and of pointing errors of 1, 2, 3, 5 and 10°); test definitions in `ivv/tests/` |

Rows labelled "Attack / response" in the scenario files are runs with an on-board response that the paper does not report.

## Requirements and run

Linux or WSL2 with Docker, OMNeT++ 6.0.3, INET 4.5.4 (emulation build via `tools/setup/build-inet-emu.sh`), Python 3.10+, and NASA NOS3 v1.07. `tools/setup/doctor.sh` checks the installation.

```bash
source ~/omnetpp-6.0.3/setenv -q && source ~/inet-4.5.4-emu/setenv -q
make -C model/src MODE=release
./live_ot/scripts/run.sh gen && ./live_ot/scripts/run.sh up
sudo ./live_ot/simulations/generated/net-up.sh
./live_ot/scripts/run.sh sim Qtenv
./console/run.sh            # web console; IV&V tests are started from the console
```

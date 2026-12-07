<div align="center">

# SOS — Satellite Operations Security Testbed

**Assessing the mission impact of cyber threats in the OT&E of satellite development**

![NASA NOS3](https://img.shields.io/badge/NASA_NOS3-v1.07-1f3864)
![OMNeT++](https://img.shields.io/badge/OMNeT++-6.0.3-1f3864)
![INET](https://img.shields.io/badge/INET-4.5.4-1f3864)
![Python](https://img.shields.io/badge/Python-3.10+-1f3864)
![Platform](https://img.shields.io/badge/Linux_·_WSL2-Docker-1f3864)

[Overview](#overview) · [Architecture](#architecture) · [Check points](#check-points-and-judgments) · [Scenarios](#threat-scenarios) · [Paper items](#paper-items-and-records) · [Quick start](#quick-start) · [Wiki](#wiki)

</div>

> **Anonymized artifact for double-blind review.** [ARTIFACT.md](ARTIFACT.md) maps each table and figure of the paper to the files in this repository.

## Overview

Component-level security testing shows that a compromise is possible, but not what that compromise does to the mission once it passes through the command and telemetry flow. SOS couples the command and telemetry flows of the **space, link, and ground segments** with the behavior of the satellite in one modeling and simulation environment, so that a threat can be followed from the point where it enters to the point where a mission metric changes.

For each run on the operational path, the testbed provides three functions:

| Function | What it does |
| --- | --- |
| **Reproduction** | Runs a mission operation scenario through the ground segment, the S-band link and the NOS3 flight software in one contact window |
| **Observation** | Records packet captures, firewall drop logs, telemetry, and the true attitude of the 42 dynamics simulator in one run folder |
| **Judgment** | *Mismatch judgment* at check points A and B, and *impact judgment* of mission metrics against operational requirements |

## Architecture

<p align="center"><img src="docs/images/sos-architecture.svg" alt="SOS architecture: space segment (NOS3), link segment (S-band link module), ground segment (development, manufacturing and test, and operations organisations), check points A and B" width="900"></p>

| Segment | Implementation |
| --- | --- |
| **Space** | NASA NOS3 v1.07 kept unchanged: cFS flight software, device simulators over NOS Engine, and the 42 dynamics simulator in a closed loop. Commands, device data, and telemetry all pass through the cFE Software Bus, and telemetry leaves through Telemetry Output (TO). |
| **Link** | A replaceable S-band RF link module (uplink 2.05 GHz at 1 Mbps, downlink 2.25 GHz at 4 Mbps) carrying CCSDS TC and TM transfer frames with SDLS (CryptoLib). A 550 km circular orbit, a steerable ground antenna, Earth blockage, and thermal noise are modeled; the link opens only when the satellite elevation is at least 5° and the antenna points at it. 42 uses the same orbit and time (within 0.1 s, about 1 km). |
| **Ground** | Networks of the development, manufacturing and test, and operations organisations, connected only through a carrier wide-area network with firewall boundaries (56 nodes, 61 links, 13 zones, 7 stateful firewalls). 25 Docker containers — business servers and databases, ground equipment simulators, and COSMOS mission control — exchange real packets through the modeled network. |

The ground and link segments are generated from a single YAML source of truth (`sot/ot_target/`). A structure checker validates the source, and the generator produces the OMNeT++ network, the simulation settings, and the scripts that attach the containers through TAP and veth interfaces.

## Check points and judgments

Releases, test inputs, and applied configurations move only along defined paths between a sending and a receiving organisation, so a change introduced in the supply chain can be traced to the organisation through which it reached the satellite. Two check points on the satellite software V-model confirm that what reaches the satellite is what was approved.

| | Where | Compared |
| --- | --- | --- |
| **Check point A** | DT&E | Identifier and hash of the release recorded by the development, test, and operations organisations, against the approved baseline |
| **Check point B** | OT&E, before contact | Configuration applied before contact (in the experiments, the antenna pointing setting), against the approved mission profile |
| **Impact judgment** | OT&E operational evaluation | Mission metrics — attitude error and file reception rate — against operational requirements |

A change installed without passing the comparison is still revealed by impact judgment when the mission metrics fall outside the requirements.

## Threat scenarios

Threat scenarios place [SPARTA](https://sparta.aerospace.org/) tactics and techniques on mission operation scenarios. The two representative scenarios assume that an on-board module altered in the supply chain is installed without being compared with the approved baseline and acts only when its trigger condition is met.

| | Scenario 1 — attitude control | Scenario 2 — data delivery |
| --- | --- | --- |
| Property compromised | Integrity of the attitude values used for control | Availability of file delivery |
| Mission metric | Attitude error (true attitude from 42) | File reception rate, transfer completion time |
| Operational requirement | Tolerance of 5° (set in this study) | 100% reception under the normal condition |
| Tactic and technique flow | [Attack flow](docs/wiki/Attack-Flow.md) | [Attack flow](docs/wiki/Attack-Flow.md) |

<table>
<tr>
<td width="50%" valign="top"><img src="docs/wiki/attack-flow/scenario-1-attitude-control.png" alt="SPARTA tactic and technique flow of scenario 1"></td>
<td width="50%" valign="top"><img src="docs/wiki/attack-flow/scenario-2-data-delivery.png" alt="SPARTA tactic and technique flow of scenario 2"></td>
</tr>
</table>

## Operational path test

An operational path test is written as one test definition in `ivv/tests/` (normal condition: [`T-0120`](ivv/tests/T-0120.yaml); 3° pointing error: [`T-0121`](ivv/tests/T-0121.yaml)). A definition names the approved baseline, the changed condition, the command schedule relative to the start of contact (AOS), the telemetry that confirms each command, and the mission requirements.

The runner in `ivv/` then

1. synchronizes the NOS3 clock with the network model and applies the condition before contact,
2. records the results of check points A and B,
3. sends each command at its scheduled time and confirms delivery from the command counters in housekeeping telemetry,
4. collects the attitude and file records of the contact window and judges them against the requirements,
5. restores the condition and writes the check point results and mission judgments to the run folder.

## Paper items and records

| Paper item | Records in this repository |
| --- | --- |
| Fig. 4, Table III — attitude error by bias size | [`results/scenario1_attitude/`](results/scenario1_attitude/) |
| Table IV — file delivery under telemetry load | [`results/scenario2_data_delivery/`](results/scenario2_data_delivery/) |
| Table V — check point judgments and mission impact on the operational path | [`results/operational_path/summary.csv`](results/operational_path/summary.csv), test definitions in [`ivv/tests/`](ivv/tests/) |
| Algorithm 1, Listing 1 | [`ivv/`](ivv/), [`ivv/tests/T-0121.yaml`](ivv/tests/T-0121.yaml) |
| Table VI — components | this README and [System architecture](docs/wiki/System-Architecture.md) |

File-level details (columns, time grids, which runs each file holds) are in [ARTIFACT.md](ARTIFACT.md).

## Web console

The web console reads the run folder and the live simulation.

| View | Shows |
| --- | --- |
| **Network** | Topology with per-link traffic, allowed and blocked counts at each firewall, and the contact window strip |
| **Packets** | Layer-by-layer decoding from transfer frames to cFS telemetry fields (HTTP, PostgreSQL, CCSDS, Modbus, NOS3 frames), pcap download |
| **NOS3** | Packet counts and losses along the uplink and downlink legs |
| **Scenario** | The SPARTA flow of each scenario and the mismatch and impact judgments of each test |
| **Data** | Records of the three organisations arranged by V-model phase, with the values compared at check points A and B |
| **Shell** | The tasks of each container and a shell inside it |
| **Wiki** | The repository wiki, read beside the live views |

## Quick start

**Requirements.** Linux or WSL2 (user namespaces, TAP, tc), Docker, and sudo for the network attachment scripts; [OMNeT++ 6.0.3](https://omnetpp.org/) in `~/omnetpp-6.0.3`; the INET 4.5.4 emulation build in `~/inet-4.5.4-emu`, built from the INET 4.5.4 source with [`tools/setup/build-inet-emu.sh`](tools/setup/build-inet-emu.sh) (the [INET patches](tools/inet-patches/README.md) are applied automatically); Python 3.10+ with `pip install -r requirements.txt`; [NASA NOS3](https://github.com/nasa/nos3) v1.07 built in `~/nos3`. Install locations can be changed with `LIVE_OMNET_ROOT`, `LIVE_INET_EMU`, and `NOS3_DIR`.

```bash
./tools/setup/doctor.sh                            # check the installation first
source ~/omnetpp-6.0.3/setenv -q && source ~/inet-4.5.4-emu/setenv -q
make -C model/src MODE=release                     # project model (libdtwin.so), first time only
./live_ot/scripts/run.sh gen                       # source of truth → simulation input and attachment scripts
./live_ot/scripts/run.sh up                        # 25 containers and the NOS3 space segment (about 1 min)
sudo ./live_ot/simulations/generated/net-up.sh     # attach containers through TAP and veth
./live_ot/scripts/run.sh sim Qtenv                 # press ▶▶ (Fast) when Qtenv opens
```

In a second terminal, start the web console. It opens `http://localhost:8080/?token=…` once the server is ready; operational path tests are started from the console.

```bash
./console/run.sh
```

About 90 s after ▶▶, the satellite enters a contact window of about 10 minutes, shown on the console's contact window strip. To shut down, close Qtenv and run:

```bash
sudo ./live_ot/simulations/generated/net-down.sh && ./live_ot/scripts/run.sh down
```

<details>
<summary><b>Restart in one line</b></summary>

Stops Qtenv, re-attaches the network, restarts the containers and NOS3, rebuilds the model, and opens Qtenv. Use it after a run has ended; an interrupted run does not complete its result file.

```bash
pkill -f 'opp_run.*live_ot'; sleep 3; sudo ./live_ot/simulations/generated/net-down.sh; ./live_ot/scripts/run.sh down && ./live_ot/scripts/run.sh gen && (source live_ot/scripts/env.sh && make -C model/src MODE=release) && ./live_ot/scripts/run.sh up && sudo ./live_ot/simulations/generated/net-up.sh && ./live_ot/scripts/run.sh sim Qtenv
```

</details>

<details>
<summary><b>Hands-on exercises</b> (12 exercises inside the containers, in <a href="docs/EXPERIMENTS.md">docs/EXPERIMENTS.md</a>)</summary>

| Exercise | What you do | Where to check |
| --- | --- | --- |
| 1. Business database | Create, write, and read a table in the development database | SQL decoding on the Packets view |
| 2. Cross-organisation database access | The test business server connects directly to the development database and is blocked | Blocked rows, firewall drop log |
| 3. File store through the DMZ | An HTTP request crosses the wide-area network and the DMZ | Packet path |
| 4. Chamber PLC (Modbus) | Facility SCADA reads the thermal vacuum chamber registers | Modbus decoding |
| 5. Satellite test commands (CCSDS) | CCS → EGSE and MCS → FEP commands | TC and TM decoding |
| 6. Antenna pointing error | Add a pointing error in flight dynamics and watch the link drop | Qtenv ground station, contact window strip |
| 7. Space link | Send a TC inside and outside the contact window | Satellite response |
| 8. NOS3 command | Send a command from COSMOS to cFS | NOS3 view |
| 9. Command from another container | Send the same command bytes from another container and see it blocked | Firewall drop log |
| 10. NOS3 telemetry | Turn on telemetry output during contact and find where loss occurs | NOS3 view, COSMOS |
| 11. Wireshark | Stream an observation point as a live pcap | Wireshark |
| 12. Add a node | Add a container node to the source of truth | Qtenv, web console |

</details>

## Repository layout

Processing order: `sot/ot_target/` (YAML) → `run.sh gen` → `live_ot/simulations/generated/` → Qtenv (`model/`) ⇄ containers and NOS3 → `live_ot/results/<run>/` → console, `ivv/`, `experiments/`

| Path | Content |
| --- | --- |
| [`sot/ot_target/`](sot/ot_target/) | Source of truth for the ground and link segments: topology, addressing, policy flows, console text |
| [`tools/`](tools/) | Generator, structure checker, installation check, INET build and patches, NOS3 synchronization |
| [`model/`](model/) | OMNeT++ 6 / INET 4.5 project model: stateful firewall, real-time scheduler, orbit, antenna tracking, Earth blockage, thermal noise, space-link MAC |
| [`live_ot/`](live_ot/README.md) | Main run: containers attached to the network model, NOS3 coupling, run scripts |
| [`ivv/`](ivv/) | Operational path test runner and test definitions |
| [`scenarios/`](scenarios/) | SPARTA-based scenario definitions and their checker |
| [`console/`](console/README.md) | Web console (aiohttp server, plain JavaScript client) |
| [`experiments/`](experiments/) | Scripts that compute figures and reports from a run folder |
| [`results/`](results/) | Per-run records behind the paper's tables and figures |
| [`tests/`](tests/) | pytest suite |
| [`docs/`](docs/) | Wiki, experiment guide, diagrams ([`network.drawio`](docs/diagrams/network.drawio)) |

## Wiki

The wiki starts at [docs/wiki/Home.md](docs/wiki/Home.md); the console's **Wiki** tab shows the same pages with the same sidebar.

| Page | Content |
| --- | --- |
| [Home](docs/wiki/Home.md) | Purpose, order of use, scope |
| [User guide](docs/wiki/User-Guide.md) | Installation check, running, web console, troubleshooting |
| [Basic operations](docs/wiki/Basic-Operations.md) | Steps of one contact window, command path, operational path tests |
| [System architecture](docs/wiki/System-Architecture.md) | Organisations and zones, command and telemetry paths |
| [Attack scenarios](docs/wiki/Attack-Scenarios.md) · [Attack flow](docs/wiki/Attack-Flow.md) | Scenarios by SPARTA tactic and the flow of each scenario |
| [Impact assessment](docs/wiki/Impact-Assessment.md) · [IV&V view](docs/wiki/IVV-View.md) | Mission metrics, check points A and B, judgments of a test |
| [Technique mapping](docs/wiki/Technique-Mapping.md) · [Controls and limits](docs/wiki/Controls-and-Limits.md) | SPARTA and ATT&CK mapping, controls and their limits |
| [Glossary](GLOSSARY.md) · [Experiment guide](docs/EXPERIMENTS.md) | Terms, hands-on exercises, database and NOS3 operation |

## Current limitations

- The testbed connects the three segments and the three organisations, but the paper exercises them in separate experiments rather than in one run from handover to mission impact. The scenario results come from the space segment alone, with the altered modules installed through a test deployment, so the link and ground segments did not contribute to those numbers.
- Check point A compares hashes recorded in the organisations' databases because the business servers are placeholders; no run has yet handed an altered module over through check point A.
- Each scenario condition was run twice and most operational path conditions once. The 5° tolerance was set in this study, and the crowding-out of file data on the Software Bus is an interpretation not yet confirmed with bus drop counters.
- In development: linking the approval and handover records of one release, the version installed on board, and the mission measurements during operations in a single run record; further entry points; more repetitions; and CFDP Class 2 delivery.

## Tests

```bash
python3 -m pytest -q                       # default set
python3 -m pytest -q -m "slow or not slow" # including tests that run a simulation
```

The tests cover the structure checker, generators, packet decoders, firewall, RSTP rings, real-time scheduler, space link, NOS3 time and orbit synchronization, the operational path runner, and the web console server. Tests that need an OMNeT++/INET build or the 42 source are skipped when it is missing.

## Licence notes

OMNeT++ is under the Academic Public License; government-funded projects count as commercial use, so check its terms before use. INET is under the LGPL, NASA NOS3 under the NASA Open Source Agreement, and xterm.js in `console/static/vendor/` under the MIT License.

# Satellite industry OT/ICS network digital twin · OMNeT++ × NASA NOS3

Korean version (한국어판): [`main` branch](https://github.com/PoppyPoppyPiggy/SPACE-PROJECT-NOS3_OMNET/tree/main). Some wiki pages are available in Korean only.

A network digital twin that reproduces, with OMNeT++ 6 / INET 4.5, the networks of three organisations that carry out satellite development, manufacturing and test (AIT), and ground station operations. It has three components.

- **Network twin**: an OMNeT++ model generated from a YAML source of truth (SoT). It consists of routers, 7 firewalls, RSTP rings and an S-band space link.
- **25 real Docker containers**: they send and receive real packets through the network twin.
- **NASA NOS3 satellite (cFS, 42)**: commands sent by the ground station's COSMOS reach the flight software (cFS) through the network twin and the space link, and telemetry is received at COSMOS over the same path.

Every packet can be inspected layer by layer in Qtenv and the web console.

![OT/ICS structure shown in Qtenv. Text above nodes = live allowed and blocked counts, ground-station antenna pointing angle, satellite elevation](docs/images/qtenv_live_ot.png)

<sub>Qtenv live view (during a pass). Green dots = real Docker containers, purple arrows = OT and space traffic, text above firewalls = allowed and blocked counts, ground-station text = antenna pointing angle and satellite elevation.</sub>

## First 15 minutes

The results of one run are stored in one run folder, and the web console, scenarios and experiments read that folder.

Processing order: `sot/ot_target` (YAML) → `run.sh gen` → `live_ot/simulations/generated/` → Qtenv (`model/`) ⇄ containers and NOS3 → `live_ot/results/<run>/` → console · scenarios · experiments

| Folder | Content | Start |
| --- | --- | --- |
| [`sot/ot_target/`](sot/ot_target/) | Source of truth for the structure currently run: `topology` (equipment, links) · `ipam` (addresses) · `policy` (conduits, policy flows) · `explain` (screen text, SPARTA mapping) · `view` (diagram layout) | After editing, `./live_ot/scripts/run.sh gen` |
| [`sot/`](sot/) | Other sources of truth: `current_02` (earlier 02 structure, comparison baseline), `pilot_a` (minimal structure, generator test), schemas, OT rules | – |
| [`live_ot/`](live_ot/README.md) | Main run: OT structure with 56 nodes, real containers, space segment, NOS3 integration, Qtenv | [Quick start](#quick-start) |
| [`model/`](model/) | Project OMNeT++ model (`libdtwin.so`): stateful firewall, real-time scheduler, orbit, antenna, Earth occlusion, thermal noise, space link MAC | `make -C model/src MODE=release` |
| [`tools/`](tools/) | Installation check and INET build (`setup/`), generators, structure checker (G1–G12), run folder reader (`runs.py`), packet console (CLI), Qtenv settings, space segment and NOS3 synchronisation, INET patches | `./tools/setup/doctor.sh` |
| [`console/`](console/README.md) | Web console (aiohttp + plain JS) | `./console/run.sh` |
| [`scenarios/`](scenarios/README.md) | Attack scenarios (one scenario per file) and the runner and judge | `python3 scenarios/run.py <file>` |
| [`experiments/`](experiments/README.md) | Experiments (E1, E4, E6): compute figures and reports from the records in a run folder | `python3 experiments/e4_controls.py` |
| `live_ot/results/<run>/` | Run folder: pcap, drop logs, verdicts, reports | [Stored items](experiments/README.md#실행-폴더의-저장-항목) |
| [`tests/`](tests/) | Tests (pytest). The default run leaves out the slow set. Slow set: `-m slow`; everything: `-m "slow or not slow"` | `python3 -m pytest -q` |
| [`docs/`](docs/) | Wiki (user guide, scenarios, impact assessment; read by the console's Wiki tab), experiment guide (hands-on exercises 1–12), diagrams, screenshots | [User guide](docs/wiki/User-Guide.md) |

**Reading order by purpose**

- **Writing scenarios**: the checklist in [scenarios/README.md](scenarios/README.md) → [Glossary](GLOSSARY.md) → `sot/ot_target/policy.yaml` and `explain.yaml`
- **Reviewing the structure**: [System architecture](docs/wiki/System-Architecture.md) (organisations and zones, command and telemetry paths) → [What a run folder stores](experiments/README.md#실행-폴더의-저장-항목)
- **First run**: the [User guide](docs/wiki/User-Guide.md) covers everything from the installation check to shutdown in the order of use (it can also be read in the console's Wiki tab). In short: [Installation requirements](#installation-requirements) → [Quick start](#quick-start). Check the installation first with `./tools/setup/doctor.sh`

## Main screens

| | |
| --- | --- |
| ![Web console NOS3 tab](docs/images/console_nos3.png) | ![Network policy table on the Scenarios tab: path-to-block cards](docs/images/console_flows.png) |
| **NOS3 tab.** Packet counts per leg on the uplink (operator command → satellite) and downlink (satellite telemetry → COSMOS) paths. Each leg shows the cumulative count, per second, ratio to the previous leg, loss and latest observation | **Network policy table on the Scenarios tab.** Path-to-block card = impact if blocking fails, principle and SPARTA technique, path, outcome and evidence. This table checks only whether traffic passes the network boundary; operational impact is handled in the impact verdict |
| ![NOS3 telemetry packet detail](docs/images/console_packet_nos3.png) | ![SQL query decoding](docs/images/console_packet_sql.png) |
| **Packet detail.** Layer-by-layer decoding of the TM transfer frame, SDLS security header and cFS telemetry fields (GPS position and velocity computed by 42) | **Business DB traffic.** Real SQL queries from the development business server to the development DB go through the network twin |
| ![Operator seat card on the Shell tab](docs/images/console_shell.png) | ![Traffic per container](docs/images/console_node_traffic.png) |
| **Shell tab.** Seat card = this seat's goal, tasks per stage, evidence available. [Open shell] opens a real shell inside the container; choosing a quick command (allowed connection, network check, equipment command or direct send) types it into the shell | **Nodes tab.** Container state, sent and received packet counts, traffic by type, peers. Expanding the network policy table also shows that node's policy flows |
| ![NOS3 42 map](docs/images/nos3_42_map.png) | ![COSMOS command and telemetry server](docs/images/nos3_cosmos.png) |
| **NOS3 42.** The satellite on the same orbit as the network twin, and the ground station (`Ground station` on the 42 map) | **COSMOS.** Bytes received on the RADIO interface (space link) |

Figures in the NOS3 tab screenshot: ground-station reception is 9.2% of the TM frames sent by the satellite. The satellite also sends outside the pass, so this is not a loss rate. The 17% for COSMOS reception is likewise packets divided by frames, so it is not a loss rate either (most frames are idle frames). Experiment E6 computes the delivery rate per leg by matching packet by packet.

![Web console full screen: network graph, pass strip, Packets tab](docs/images/console_full.png)

## Reproduction scope

- **Generation from a source of truth (SoT).** Equipment, links, addresses, zones and policy flows are defined in YAML in [`sot/ot_target/`](sot/ot_target/). Generators produce the NED, address configuration, firewall rules, TAP connection scripts and diagrams, and the checker verifies the structural invariants (G1–G12).
- **Real containers ↔ network twin.** Business servers and DBs, OT and space equipment protocol emulators and NOS3 boundary nodes connect to INET through veth–TAP. The outcomes of the 47 policy flows (28 allowed connections, 19 paths to block) are checked with real connection attempts (flow probes).
- **OT/ICS structure.** Purdue levels (L0–L4), IEC 62443 zones and conduits, DMZ, stateful firewalls (ACL, connection tracking, IP fragment tracking, drop log), two L1 RSTP rings.
- **Space segment.** A satellite in a 550 km sun-synchronous orbit, a steerable ground-station antenna, Earth occlusion, thermal noise, S-band link. The space link is up only during a pass, when the satellite elevation is above the mask angle (5°).
- **NASA NOS3 integration.** Commands travel COSMOS → CryptoLib (SDLS) → S-band → radio-sim → cFS, and telemetry travels in the reverse direction. The time and orbit of 42 (orbital dynamics) are synchronised to the network twin's orbit (time difference within 0.1 s, position difference about 1 km). The NOS3 time driver uses a copy with the clock drift removed, so the time difference does not grow over time.
- **Web console.**
  - Simulation clock (running, paused, ended; time limit)
  - Layer-by-layer packet decoding (HTTP, PostgreSQL, CCSDS, Modbus, ACU, NOS3 frames)
  - Firewall drop logs
  - Policy flow outcomes and evidence (network policy table), the two verdicts on the Scenarios tab
  - Container shells and quick commands
  - pcap download ([Download pcap] on the Packets tab) and Wireshark live stream (commands in `console/README.md`)
  - Pass strip
  - NOS3 per-leg counts

## Architecture

```mermaid
flowchart LR
  subgraph SOT["Source of truth sot/ot_target"]
    TOPO["topology.yaml<br>equipment, links"]
    IPAM["ipam.yaml<br>addresses"]
    POL["policy.yaml<br>conduits, rules, flows"]
  end
  GEN["Generator tools/gen<br>NED · address configuration · firewall rules<br>net-up/down"]
  subgraph SIM["INET simulation · Qtenv real time"]
    NET["Routers · 7 firewalls · RSTP rings"]
    RF["Ground-station antenna/RF ⇄ S-band ⇄ satellite RF"]
  end
  subgraph DOCKER["25 real Docker containers"]
    BIZ["12 business servers and DBs"]
    OT["9 OT and space devices"]
    EDGE["3 NOS3 boundary nodes<br>COSMOS · CryptoLib · radio-sim"]
    ATK["1 attacker host<br>for security tests"]
  end
  subgraph NOS3["18 NOS3 satellite internal components"]
    FSW["cFS flight SW"]
    S42["42 orbit and attitude"]
    SIMS["14 device simulators"]
  end
  CON["Web console console/<br>packets · verdicts · shell · NOS3"]
  SOT --> GEN --> SIM
  DOCKER <-->|"veth ⇄ TAP"| SIM
  EDGE <-->|"NOS3 internal network"| NOS3
  SIM -->|"pcap · drop logs"| CON
  CON -->|"docker exec · nos3.sh"| DOCKER
```

## Network structure

![OT/ICS target structure](docs/diagrams/ot_target.png)

It consists of the networks of the three organisations and the space segment; connections between organisations go through the carrier WAN. Panel colour = Purdue level.

| Organisation | Zones (Purdue level) | Real containers |
| --- | --- | --- |
| DT&E cluster · development organisation | Enterprise business (L4) | Business request terminal, development business server, development file store, development DB, attacker host (for security tests, assumed compromised) |
| OT&E cluster · manufacturing and test (AIT) organisation | DMZ (L3.5), operations management (L3), supervisory control (L2), basic control (L1) | Test DMZ relay, test business server, file store and DB, satellite test control (CCS), facility SCADA, satellite test equipment EGSE, thermal vacuum chamber PLC |
| Mission operations · operations organisation | DMZ (L3.5), operations management (L3), supervisory control (L2), basic control (L1) | Release DMZ relay, operations business server, file store and DB, satellite mission control (MCS), flight dynamics (FDS), COSMOS, ground-station front-end processor (FEP), antenna control unit (ACU), CryptoLib |
| Space segment | Satellite (L0) | Satellite bus (OBC), NOS3 satellite radio (radio-sim) |

The node ID prefixes `dj-`, `gn-` and `jn-` stand for the three organisations (development, manufacturing and test, and operations).

Container names and addresses are in the [Experiment guide](docs/EXPERIMENTS.md#컨테이너와-주소).

## Data flows

### Business, OT and space equipment

```mermaid
flowchart LR
  subgraph DJ["DT&E cluster L4"]
    DAPI["Development business server<br>dev-api"] -->|"F0c SQL 5432"| DDB[("Development DB")]
    DAPI -->|"F0b HTTP 443"| DOBJ["Development file store"]
  end
  subgraph GN["OT&E cluster AIT"]
    CCS["Satellite test control CCS"] -->|"O2 CCSDS TC/TM 5001"| EGSE["Satellite test equipment EGSE"]
    SCADA["Facility SCADA"] -->|"O3 Modbus/TCP 502"| PLC["Thermal vacuum chamber PLC"]
  end
  subgraph JN["Mission operations ground station"]
    MCS["Satellite mission control MCS"] -->|"O5 CCSDS 5100"| FEP["Ground-station front-end processor FEP"]
    FDS["Flight dynamics FDS"] -->|"O6 pointing command 5200"| ACU["Antenna control unit ACU"]
  end
  FEP -->|"S1 UDP 8010 · only during a pass"| SAT["Satellite bus OBC"]
  SAT -->|"S2 UDP 8011 TM · beacon"| FEP
  DAPI -->|"F1 HTTP 443 · WAN"| TGW["Test DMZ relay"]
```

Every connection the policy does not allow is blocked. For example, if the test business server tries to connect directly to the development DB, the OT&E cluster DMZ firewall drops the packet and writes a drop log entry ([Hands-on exercise 2](docs/EXPERIMENTS.md#손-실습-2-다른-기관-db-직접-접속차단)).

### NOS3 commands and telemetry

```mermaid
sequenceDiagram
  autonumber
  participant G as COSMOS<br>(jn-gsw)
  participant F as Mission operations<br>control network firewall
  participant C as CryptoLib<br>(jn-crypto)
  participant R as Ground-station antenna/RF
  participant S as Satellite RF
  participant N as radio-sim<br>(jn-nos3)
  participant W as cFS<br>(NOS3 satellite internals)
  G->>F: C1 cFS command space packet UDP 6010
  F->>C: rule jn-gsw → jn-crypto:6010
  C->>R: S3 TC transfer frame + SDLS header UDP 8010
  R-->>S: S-band (only during a pass)
  S->>N: TC frame
  N->>W: command (NOS Engine)
  W->>N: telemetry
  N->>S: S4 TM transfer frame UDP 8011 (1790 B, 2 IP fragments)
  S-->>R: S-band
  R->>C: TM frame
  C->>F: C2 telemetry space packet UDP 6011
  F->>G: rule jn-crypto → jn-gsw:6011
```

The observation points are the pcaps of the mission operations control network firewall (C1, C2), the ground-station antenna/RF (S3 sent, S4 received) and the satellite communication payload (S3 received, S4 sent).
The web console's NOS3 tab counts packets per observation point and shows the leg where loss occurs. Pressing ▶▶ in Qtenv synchronises the orbit and time of NOS3 42 to the network twin's orbit again.

## Installation requirements

- Linux or WSL2 (user namespaces, TAP, tc), Docker, sudo (used only for the network connection scripts)
- [OMNeT++ 6.0.3](https://omnetpp.org/) (default location `~/omnetpp-6.0.3`)
- INET 4.5.4 emulation build (default location `~/inet-4.5.4-emu`): build it from the INET 4.5.4 source (`~/inet-4.5.4`) with [`tools/setup/build-inet-emu.sh`](tools/setup/build-inet-emu.sh). The [INET patches](tools/inet-patches/README.md) are applied automatically
- Python 3.10 or later: `pip install -r requirements.txt`
- [NASA NOS3](https://github.com/nasa/nos3) v1.07 (default location `~/nos3`, already built). `run.sh up` always starts the NOS3 satellite internal components, so `up` stops if NOS3 is missing

Install locations can be changed with the environment variables `LIVE_OMNET_ROOT`, `LIVE_INET_EMU` and `NOS3_DIR`.

## Quick start

Run from the repository root.

```bash
./tools/setup/doctor.sh                   # check for missing installs first
source ~/omnetpp-6.0.3/setenv -q && source ~/inet-4.5.4-emu/setenv -q
make -C model/src MODE=release            # project model (libdtwin.so), first time only
./live_ot/scripts/run.sh gen              # SoT → simulation input and connection scripts
./live_ot/scripts/run.sh up               # 25 containers, NOS3 satellite side, orbit following (about 1 min)
sudo ./live_ot/simulations/generated/net-up.sh    # TAP and veth connection
./live_ot/scripts/run.sh sim Qtenv        # when Qtenv opens, press ▶▶ (Fast)
```

Start the web console in another terminal. `run.sh` stops any earlier console running on the same port and, once the server is ready, opens `http://localhost:8080/?token=…` in the default browser.

```bash
./console/run.sh
```

From about 90 s after pressing ▶▶, the satellite passes through the ground station's visibility for 10 minutes (shown on the pass strip in the web console). During this pass, check all policy flows with flow probes.

```bash
./live_ot/scripts/run.sh flows once
```

To shut down, close Qtenv and then run the following.

```bash
sudo ./live_ot/simulations/generated/net-down.sh && ./live_ot/scripts/run.sh down
```

### Restart: one-line commands per WSL window

Window 1 (simulation): stops the running Qtenv, restarts the network connection, containers and NOS3, builds the model and opens Qtenv. Enter the sudo password when asked. If a run is in progress, its result file (.sca) is not completed, so use this after the run has ended.

```bash
cd ~/Digital_tiwn_by_omnet && pkill -f 'opp_run.*live_ot'; sleep 3; sudo ./live_ot/simulations/generated/net-down.sh; ./live_ot/scripts/run.sh down && ./live_ot/scripts/run.sh gen && (source live_ot/scripts/env.sh && make -C model/src MODE=release) && ./live_ot/scripts/run.sh up && sudo ./live_ot/simulations/generated/net-up.sh && ./live_ot/scripts/run.sh sim Qtenv
```

Window 2 (web console): can be started at any time. When a new run starts, the console switches to that run folder.

```bash
~/Digital_tiwn_by_omnet/console/run.sh
```

## Hands-on exercises

The [**Experiment guide**](docs/EXPERIMENTS.md) has 12 hands-on exercises carried out directly inside the containers, with where to check each result. Every command was checked in a real run.

| Hands-on exercise | What you do | Where to check |
| --- | --- | --- |
| [1. Write and read the business DB](docs/EXPERIMENTS.md#손-실습-1-업무-db-쓰고-읽기) | Create a table in the development DB from the development business server, then insert and query rows | SQL decoding on the web console's Packets tab |
| [2. Direct connection to another organisation's DB (blocked)](docs/EXPERIMENTS.md#손-실습-2-다른-기관-db-직접-접속차단) | The test business server tries to connect directly to the development DB | Blocked rows (red) on the Packets tab, firewall drop log |
| [3. File store and DMZ path](docs/EXPERIMENTS.md#손-실습-3-파일-저장소와-dmz-경유-요청) | An HTTP request goes through the WAN and the DMZ | Packet path, policy flow number (tooltip) |
| [4. Read the chamber PLC (Modbus)](docs/EXPERIMENTS.md#손-실습-4-열진공-챔버-plc-읽기modbustcp) | Facility SCADA reads the registers of the thermal vacuum chamber PLC | Modbus decoding (pressure, temperature) |
| [5. Satellite test commands (CCSDS)](docs/EXPERIMENTS.md#손-실습-5-위성-시험-명령ccsds-tctm) | Send commands CCS → EGSE and MCS → FEP | CCSDS TC and TM decoding |
| [6. Antenna pointing error](docs/EXPERIMENTS.md#손-실습-6-안테나-지향-오차-주입) | Inject a pointing error into the FDS and confirm that the space link drops | Qtenv ground-station display, LOS response |
| [7. Space link](docs/EXPERIMENTS.md#손-실습-7-우주-링크교신-구간-안과-밖) | Send a TC to the satellite inside and outside the pass | Satellite response, pass strip |
| [8. Send a NOS3 command](docs/EXPERIMENTS.md#손-실습-8-nos3-명령-송신인가된-경로) | Send a command from COSMOS to cFS | Satellite arrival on the NOS3 tab |
| [9. NOS3 command injection (blocked)](docs/EXPERIMENTS.md#손-실습-9-다른-컨테이너에서-nos3-명령-주입차단) | Send the same command bytes from another container | Firewall drop log |
| [10. NOS3 telemetry](docs/EXPERIMENTS.md#손-실습-10-nos3-텔레메트리-따라가기) | Turn on telemetry output during the pass and find the leg where loss occurs | Downlink legs on the NOS3 tab, COSMOS |
| [11. Wireshark](docs/EXPERIMENTS.md#손-실습-11-wireshark로-실시간-보기) | Receive an observation point pcap as a live stream | Wireshark |
| [12. Add a node](docs/EXPERIMENTS.md#손-실습-12-내-컨테이너-노드-더하기) | Add a container node to the SoT | Qtenv, web console |

## Scenarios and experiments

Attack scenarios are in [scenarios/](scenarios/README.md), and experiment modules are in [experiments/](experiments/README.md).

```bash
python3 scenarios/run.py scenarios/sc01_supply_chain.yaml scenarios/sc02_ground_command.yaml
```

```bash
python3 experiments/e1_baseline.py && python3 experiments/e4_controls.py
```

```bash
python3 experiments/e6_impact.py
```

Run the scenarios while the simulation is running in Qtenv with ▶▶. Reports are saved in the latest run folder (`live_ot/results/LATEST`): `scenario-<id>.md`, `experiments/e1_baseline.md`, `experiments/e4_controls.md`, `experiments/e6_impact.md` (command latency and jitter, telemetry delivery rate and gaps before, during and after the scenario).

## Tests

```bash
python3 -m pytest -q
```

The default run leaves out the slow set (tests that run a simulation or start a process and wait; `SLOW` in `tests/conftest.py`). To run only the slow set, use `python3 -m pytest -q -m slow`; to run everything, use `python3 -m pytest -q -m "slow or not slow"`.

The tests cover the structure checker, generators, packet decoders (including NOS3 frames), firewall, RSTP rings, real-time scheduler, space link, the Qtenv block display filter, NOS3 time and orbit synchronisation, and the web console server. Tests are skipped when the OMNeT++/INET build or the 42 source they need is missing.

## Documentation

| Document | Content |
| --- | --- |
| [User guide](docs/wiki/User-Guide.md) | Testbed overview, terms, installation and running, web console, usage and troubleshooting, in the order of use. A wiki page, also readable in the console's Wiki tab |
| [Glossary](GLOSSARY.md) | Terms used in the code, documents and paper, expressions not to use, and names that are easily confused |
| [Experiment guide](docs/EXPERIMENTS.md) | 12 hands-on exercises inside the containers, DB usage, NOS3 operation |
| [Diagrams](docs/diagrams/README.md) | draw.io diagrams and PNGs generated from the SoT |

## Licence notes

OMNeT++ is under the Academic Public License. Government-funded projects are classed as commercial use, so check the licence terms before use.
INET is under the LGPL, and NASA NOS3 is under the NASA Open Source Agreement. xterm.js in `console/static/vendor/` is under the MIT License (LICENSE-xterm).

# User guide

*Covers the installation check, running the testbed, using the web console and shutting down, in the order of use.*

[Wiki](Home.md) > User guide

This page puts the use of the testbed in one document that someone running it for the first time can follow. The steps of a pass are covered in detail in [Basic operations](Basic-Operations.md), the components and paths in [System architecture](System-Architecture.md), and the scenarios in [Attack scenarios](Attack-Scenarios.md). This page covers what you need before reading those pages, and how to run the testbed.

## Testbed overview

The testbed reproduces how a satellite goes through development, manufacturing and test, and operations to be operated in orbit, together with the networks used in that process. The ground network is a simulation; the servers, DBs and control equipment connected to it are programs that actually run; and the satellite is NASA's satellite simulator NOS3. Commands the operator sends from the ground reach the satellite's flight software through the network and the space link, and the satellite's telemetry reaches the ground along the same path in the opposite direction. You observe and operate this process from a single screen in a web browser.

### Components

| Component | Implementation | What it does |
| --- | --- | --- |
| Network twin | OMNeT++ 6 / INET 4.5 | Simulates the networks of the three organisations, seven firewalls, the carrier WAN and the space link in real time. The containers' real packets pass through this network |
| 25 real containers | Docker | 12 business servers and DBs, 9 protocol simulators for space and OT equipment, 3 NOS3 boundary nodes (COSMOS, CryptoLib, satellite radio), 1 attacker host |
| Satellite | NASA NOS3 (cFS flight software, 42 orbit and attitude dynamics) | Processes commands and sends telemetry. Orbit and time are synchronised with the network twin |
| Web console | `console/` | Shows packets, verdicts, container shells, satellite state and documents in the browser |
| M&S window | OMNeT++ Qtenv | Runs the simulation and shows the network's behaviour graphically |

### Network structure

There are three organisations. Connections between organisations go through the carrier WAN. Each organisation's network is divided into zones with different security levels, and seven firewalls allow or block connections between zones according to policy. Between the operations organisation's ground station antenna and the satellite is an S-band space link, which is up only during a pass.

| Zone (Purdue level) | Development organisation<br>Screen name: DT&E cluster | Manufacturing and test (AIT) organisation<br>Screen name: OT&E cluster | Operations organisation<br>Screen name: Mission operations |
| --- | --- | --- | --- |
| Business network (L4) | Work request terminal, development business server, development file store, development DB, attacker host (for security tests) | Organisation boundary (relay only) | Organisation boundary (relay only) |
| DMZ (L3.5) | None | Test DMZ relay | Release DMZ relay |
| Operations management network (L3) | None | Test business server, test file store, test DB | Operations business server, operations file store, operations DB |
| Supervisory control network (L2) | None | Satellite test control (CCS), facility SCADA | Satellite mission control (MCS), flight dynamics (FDS), COSMOS |
| Basic control network (L1) | None | Satellite test equipment (EGSE), thermal vacuum chamber PLC | Ground station front-end processor (FEP), antenna control unit (ACU), CryptoLib, ground station antenna and RF |
| Space segment (L0) | None | None | Satellite bus (OBC), NOS3 satellite radio (radio-sim) |

The lower the level number, the closer to the equipment. Incoming connections from outside are allowed only as far as the DMZ, and internal servers fetch data from the DMZ. The console's network graph uses the same layout as this table: the carrier WAN at the top, the three organisations side by side below it from the left, and the zones of each organisation from top to bottom. The firewalls sit between the zones.

Two points to note when reading the names:

- DT&E is developmental test and evaluation, OT&E is operational test and evaluation. DT or OT on their own would clash with digital twin (DT) and operational technology (OT), so the screens and documents always write DT&E and OT&E.
- 'OT&E cluster' on screen is the name of the manufacturing and test organisation's network. Check point B (OT&E), which compares the operational configuration, is performed in the pre-pass check of mission operations. The names are similar, so keep them apart when reading.

### What you do with this testbed

1. **Operations observation.** Observe, section by section, how commands and telemetry are delivered during one pass.
2. **Judgment tests.** Give separate verdicts on whether what is actually used matches the approved baseline (mismatch verdict) and, if it differs, whether operations were affected (impact verdict).
3. **Attack scenarios and impact assessment.** Carry out scenarios and check how their impact is observed in operations.
4. **Hands-on exercises.** Work directly with DB queries, firewall blocking, equipment protocols and the space link from container shells.

## Terms

Only words that appear often on the screens and in the documents are listed here. The full list, and the expressions that are not used, are in [`GLOSSARY.md`](../../GLOSSARY.md). In the console, open the explanations with the [Terms] button or the `?` key.

### Structure

| Term | Meaning |
| --- | --- |
| Network twin | The network simulated by OMNeT++/INET. Short for network digital twin |
| Real container | A Docker container connected to the network twin that sends and receives real packets |
| Protocol simulator | A program that sends and receives the same protocol messages in place of real equipment. The messages have the real format; the values are simulated |
| Placeholder | A business server that accepts connections and returns only fixed responses |
| Single source of truth (SoT) | The set of YAML files that define equipment, links, addresses and policy (`sot/ot_target/`). Simulation inputs and firewall rules are generated from it |
| Zone, Purdue level | A group of devices with the same security requirements, and its level: L4 business network, L3.5 DMZ, L3 operations management network, L2 supervisory control network, L1 basic control network, L0 space segment |
| Policy flow | One connection (source, destination, protocol, port) that the firewall policy sets to allow or block. Allowed ones are called normal operations connections; those set to be blocked are called paths to block |
| Observation point | A point in the network twin that records the packets passing through. There are 10 |
| Drop record | The record a firewall writes for each packet it drops (source, destination, protocol, port, reason) |
| Run, run folder | One simulation from start to stop, and the folder where its records are stored (`live_ot/results/<date-time>-Run/`) |

### Satellite contact

| Term | Meaning |
| --- | --- |
| Pass | The time during which the satellite is visible from the ground station. The space link is up only during this time. The start is called acquisition of signal (AOS), the end loss of signal (LOS) |
| Elevation, mask angle | The angle looking up from the horizon to the satellite, and the angle below which contact is considered impossible (5°) |
| Telecommand (TC), telemetry (TM) | Commands sent from the ground to the satellite, and the state and measurement data the satellite sends to the ground |
| In-band command path | The path by which operator commands go to the satellite through the network twin. It passes the firewall rules and observation points |
| Out-of-band management path | A path that accesses a container directly without going through the network twin (`docker exec`). The console uses it to read DBs and equipment settings |

### Tests and verdicts

| Term | Meaning |
| --- | --- |
| Check points A, B | The two points where what is actually used is compared with the approved baseline. At A it is the release hash (DT&E); at B, the operational configuration read from the equipment before a pass (OT&E) |
| Mismatch verdict | The result of the comparison at a check point: match, mismatch, not checked |
| Impact verdict | The result of the comparison with the baseline test: impact confirmed, no difference in observed range, verdict withheld |
| Baseline test, comparison test | A test that uses the approved baseline as is, and a test with only one condition changed |
| Evidence bundle | The records of one test (commands, telemetry, verdicts) collected and stored in the run folder |
| Source of a value (viewpoint) | The badge on each value. `Ground station` is a value observed or computed on the ground, `Satellite report` a value the satellite reported in telemetry, `Simulator` a true value only the simulator knows. The values the operator can use during a pass are the first two |
| View | The range of evidence used for a verdict: developer, operator (during a pass), post-hoc analyst |
| Seat | The word for one container on the Shell tab. Each seat shows that system's state, stage, check points and send/receive records |

### Equipment and software names

| Name | What it does |
| --- | --- |
| Satellite mission control (MCS) | The mission control system in which the operator plans satellite commands and sends them to the ground station equipment |
| Flight dynamics (FDS) | Computes the satellite position and derives the antenna pointing direction (azimuth and elevation) |
| Ground station front-end processor (FEP) | Converts mission control commands into transmit frames, and receives and recovers satellite signals |
| Antenna control unit (ACU) | Points the ground station antenna in the direction derived by flight dynamics |
| COSMOS | The ground control software included in NOS3. Sends commands to the satellite and displays received telemetry |
| CryptoLib | Puts commands into CCSDS transfer frames with a security header (SDLS), and passes received frames to COSMOS |
| cFS | NASA's flight software. Processes commands and produces telemetry on the NOS3 satellite |
| 42 | The orbit and attitude dynamics simulator included in NOS3 |
| NOS3 satellite radio (radio-sim) | The radio simulator that connects the NOS3 satellite (cFS) to the space link |
| Satellite test control (CCS) | Sends check commands to the satellite under test during ground tests and monitors its state |
| Satellite test equipment (EGSE) | Electrical ground support equipment connected directly to the satellite under test that passes CCS commands to the satellite |
| Facility SCADA, thermal vacuum chamber PLC | The test facility's monitoring system, and the controller of the chamber that creates the vacuum and cryogenic environment |
| DMZ relay | A server that holds the requests and releases exchanged between organisations. Internal servers fetch them from here |

## Installation

- Linux or WSL2, Docker, sudo rights (used only for the network connection scripts)
- OMNeT++ 6.0.3 (default location `~/omnetpp-6.0.3`)
- INET 4.5.4 emulation build (default location `~/inet-4.5.4-emu`). Build it with `tools/setup/build-inet-emu.sh`; the required patches are applied automatically
- Python 3.10 or later and the packages in `requirements.txt`
- NASA NOS3 v1.07 (default location `~/nos3`, already built)

If the install locations differ, set them with the environment variables `LIVE_OMNET_ROOT`, `LIVE_INET_EMU` and `NOS3_DIR`. Check for missing items with the installation check script. The script changes nothing; for each item it prints whether it is ready and how to fix it.

```bash
./tools/setup/doctor.sh
```

## Running

Run all commands from the repository root. Use two terminals: one for the simulation, the other for the web console.

### Step 1. Build the project model

Load the OMNeT++ and INET environments and build the model. Build only the first time and after changing `model/`.

```bash
source ~/omnetpp-6.0.3/setenv -q && source ~/inet-4.5.4-emu/setenv -q
make -C model/src MODE=release
```

### Step 2. Generate the simulation inputs

Generate the simulation inputs and the network connection scripts from the single source of truth. Do this only the first time and after changing `sot/ot_target/`.

```bash
./live_ot/scripts/run.sh gen
```

### Step 3. Start the containers and the NOS3 satellite

Start the 25 containers and the NOS3 satellite. This takes about 1 minute.

```bash
./live_ot/scripts/run.sh up
```

### Step 4. Connect the containers to the network twin

Enter the sudo password.

```bash
sudo ./live_ot/simulations/generated/net-up.sh
```

### Step 5. Start the simulation

When the M&S window opens, press ▶▶ (Fast, F6) on its toolbar.

```bash
./live_ot/scripts/run.sh sim Qtenv
```

- Run with ▶▶ (Fast). ▶ (Run) draws an animation for each packet and falls behind real time, which can cause connection timeouts.
- Once steps 3 and 4 are done, you can use the buttons at the top of the console instead of this step. [Start M&S simulation] opens the M&S window; the simulation starts when you press ▶▶ in the window. [Start without window] starts it right away without a window.

### Step 6. Start the web console

Run it in the other terminal. When the server is ready, the default browser opens the console address.

```bash
./console/run.sh
```

The console address contains an access token. The console accepts connections only from this computer (`127.0.0.1`) and creates a new token each time it starts. Do not pass the address on to others.

### Step 7. Insert sample business data

If you have started the containers afresh, press [Insert sample data] once on the console's Data tab. Business records and the approved mission profile are written to the business DBs of the three organisations, which gives check points A and B their reference values. Pressing it again gives the same result.

### Points to know after starting

- **The first pass starts after about 90 s.** About 90 s after you press ▶▶, the satellite comes into view of the ground station, and the pass lasts about 10 minutes. The maximum elevation is 64°.
- **For about 15 s after the start, the basic control network (L1) equipment cannot be reached.** This is the time the L1 ring takes to settle its paths. The communication failures in the first few lines of the equipment logs are due to this.
- **The simulation ends at 7200 s (2 hours).** When `Simulation ended` appears at the top of the console, restart the simulation.

### Shutdown

Close the M&S window first, then run the following two commands in order.

```bash
sudo ./live_ot/simulations/generated/net-down.sh
```

```bash
./live_ot/scripts/run.sh down
```

### Restarting

- **Restart only the simulation.** If the containers and network connections are still in place, close the M&S window and repeat step 5, or use the console's start buttons. A new run folder is created and the console switches to it.
- **Restart everything.** If the containers are down, carry out the shutdown procedure and start again from step 3. `run.sh up` cannot start while containers of the same name remain, so run `run.sh down` first. If you changed the configuration (`sot/ot_target/`), start again from step 2.

Check the state of the 25 containers with the following command. The console's Nodes tab shows the same state.

```bash
./live_ot/scripts/run.sh status
```

## Web console

### Screen layout

| Area | What it shows |
| --- | --- |
| Top bar | Run folder name, simulation state and time, time left until the next pass, [Terms] · [Light] · [Graph] · [Start business traffic] |
| Status board | One line with the latest event, and five status tiles: M&S network, Boundary control, Check points, Satellite link (NOS3), Business traffic. Each tile has a state word and one sentence of evidence. When you fold the tiles with the three-line button on the left, only the state words remain next to the event line |
| Network graph | Organisations, zones, equipment, links. Links that packets have passed are shown in the protocol's colour, and firewalls show their drop counts. Selecting a node opens the node details |
| Pass strip | Elevation over time, passes, current satellite position, sky map |
| 8 tabs | Table below |

State colours are green (normal), blue (observed), yellow (caution), red (danger) and grey (off or unconfirmed). A firewall drop is a record of the control working, so it is blue; red appears only when blocking a path to block has failed.

### Tabs

| Tab (shortcut) | Purpose |
| --- | --- |
| Packets (`1`) | List of packets recorded at the observation points. Selecting a row shows the fields by layer (HTTP, SQL, CCSDS, Modbus, NOS3 frames) and the raw bytes. [Download pcap] downloads the file |
| Scenarios (`2`) | The attack flow (a chart that links actions and conditions in order in one row per tactic and shows the final condition as the resulting state. The Check boxes on the right are check point A of DT&E with its current verdict, and the mission impact assessment of OT&E with its verdict. Selecting an action opens its wiki page) of the scenario chosen in the scenario bar at the top (Scenario 1 · 2), and that scenario's mission impact assessment (measured records of the impact indicators. Attitude error is shown as a round instrument whose centre is the target attitude and whose radius is the error, file reception as a ring where one full turn is 100 %. It can be switched to the measured values, values by strength and requirement check of results uploaded with [Import results workbook]), selection and running of judgment tests, mismatch verdicts (check points A and B), impact verdicts, network policy table |
| Nodes (`3`) | Container state and the numbers of packets sent and received. [Details] shows the equipment description, addresses, outgoing connections and peers |
| Satellite (`4`) | Satellite operating mode, current position, ground track, ground station sky map, latest telemetry, trend by pass |
| NOS3 (`5`) | Packet counts per section of the command (uplink) and telemetry (downlink) paths, progress by command, [Send NOOP command] · [Turn on telemetry output] |
| Data (`6`) | The business DBs of the three organisations. The V-model and records by stage (hash handover for check point A, the configuration for B, operational requirements and measured records, progress by work item), how work was passed between organisations (process flow), DB structure, table contents |
| Shell (`7`) | A seat screen for each container and the real shell inside the container |
| Wiki (`8`) | The pages of this wiki |

Other shortcuts are `g` (toggle graph), `?` (term explanations), `/` (packet search), Space (pause packets) and `Esc` (close term explanations and node details). Details for each screen are in [`console/README.md`](../../console/README.md).

## How to use

### Run one pass

The operator runs a pass in the following order. Where to check the values of each step in the console is in [Operations steps in Basic operations](Basic-Operations.md#operations-steps).

1. **Pre-pass check.** Check the time and maximum elevation of the next pass. Read the equipment configuration with [Read settings] on the operator seat of the Shell tab and compare it with the approved mission profile.
2. **Acquisition of signal (AOS).** When the satellite rises above the 5° mask angle, the space link comes up. Telemetry output turns on automatically at elevations of 8° or more.
3. **Command sending.** [Send NOOP command] on the operator seat of the Shell tab types one command line into the shell; press Enter to send it.
4. **Satellite report check.** Check from telemetry whether the command was processed and what state the satellite is in.
5. **Loss of signal (LOS).** The pass ends. No commands or telemetry are delivered until the next pass.
6. **Operations evaluation.** On the Scenarios tab, give separate verdicts on mismatch and impact.

- Commands sent outside a pass do not reach the satellite.
- If the next pass is more than 2 minutes away, move the orbit time with [To next pass] on the pass strip. NOS3 resynchronises for about 40 s.
- The order in which commands are delivered and the commands the COSMOS command relay accepts are in [In-band command path in Basic operations](Basic-Operations.md#in-band-command-path).

### Try it in the shell

Selecting a seat on the Shell tab shows that system's seat screen, and [Open shell] opens the real shell inside the container. All packets sent from the shell go through the network twin and the firewalls, and the results appear in the link display of the M&S window, on the console's Packets tab and in the outgoing connections below the shell.

- **Compromise assumptions.** Selecting one of the four buttons at the top (DT&E compromise, OT&E compromise, mission operations compromise, satellite compromise) shows a card that assumes the attacker already holds that area. The card has the premise and goal, the seats in that area, the scenario pages carried out under that assumption, and the check points that identify it. On the graph, that area is marked with a red dotted line. DT&E compromise assumes an attacker with development and release rights, and is the starting point of scenarios 1 · 2.
- **Seat screen.** Shows the name and container state, one sentence on its function, the seat's stage in the V-model with check points A and B, the check point values the seat holds, the scenarios carried out from the seat, and the packets sent and received. The attacker seat shows scenarios 1 · 2 per scenario (the same attack flow chart as on the Scenarios tab, measured records), and below that the wiki's attack scenario index by tactic.
- **Quick commands.** When you open a shell, the commands available in that container are shown with real addresses, by type (normal operations connections, network checks, equipment commands and direct sending). Selecting a command types it into the shell; press Enter to run it.
- **Tools.** Business containers have `ping`, `wget`, `nc` and `psql`. Space and OT equipment containers have only `python3 /sim/ot_sim.py`. Run without arguments, it prints its usage.

| Seat | Command | Result |
| --- | --- | --- |
| Flight dynamics (FDS) | `python3 /sim/ot_sim.py pass` | Satellite elevation, azimuth and range. If out of view, the time left until the next acquisition of signal |
| Satellite mission control (MCS) | `python3 /sim/ot_sim.py tc 10.30.10.10 5100 PING` | The telemetry with which the satellite replied via the ground station. Outside a pass, `{"link": "LOS"}` |
| Satellite mission control (MCS) | `python3 /sim/ot_sim.py nos3 10.30.20.12 7701 'CFS_RADIO TO_NOOP'` | Sends a NOOP command to the NOS3 satellite over the in-band command path |
| Facility SCADA | `python3 /sim/ot_sim.py regs 10.20.10.11` | Pressure, temperature and pump stage of the thermal vacuum chamber PLC |
| Satellite test control (CCS) | `python3 /sim/ot_sim.py tc 10.20.10.10 5001 HK_REQ PWR_ON` | Voltage, battery and temperature returned by the satellite test equipment (EGSE) |
| Development business server | `psql -h 10.10.42.20 -U postgres -c "select now()"` | The development DB's reply. Check the SQL statement on the Packets tab |

All connections within a zone pass; connections between zones pass only on the ports the policy allows. The firewall drops connections that are not allowed and writes a drop record. The 12 step-by-step exercises are in [`docs/EXPERIMENTS.md`](../EXPERIMENTS.md).

### Run a judgment test

A judgment test runs a fixed command schedule in one pass and gives separate verdicts on mismatch and impact. The command schedules, verdict criteria and operational requirements of the four tests are in [Judgment tests in Basic operations](Basic-Operations.md#judgment-tests).

1. Check that the simulation is running (`Simulation running` at the top of the console).
2. On the Scenarios tab, select a test and press [Start test]. The runner sets the orbit time to the test's pass and sends the commands on schedule. One test takes about 13 minutes.
3. Run the baseline test first, then the comparison test right after it in the same time window. For the comparison test, the runner sets the condition and clears it when the test ends.
4. Read the verdicts while switching views (developer, operator · during pass, post-hoc analyst). The operator view uses only ground observations and satellite reports; the post-hoc analyst view also uses the simulator records.

- Even when a mismatch is confirmed, impact is judged on separate evidence. The absence of a reply during a pass is not by itself taken as a change in satellite state.
- As of 2026-12-03 there is no completed run record for the four tests. Some verdict criteria are provisional values.
- 'Mission impact assessment (measured record)' on the Scenarios tab is not an observation from this run. It is a record measured in NOS3 tests separated from the network twin.
- If you have a results workbook (xlsx), upload it with [Import results workbook] in the 'Mission impact assessment' panel. The console reads the workbook, replaces the instruments and the values by strength with its measured values, and also shows the requirement check (whether conditions, repetitions, stability before entry, on-board estimated attitude error, star tracker validity, load ratio, burst period and SB counters are met). [Back to stored record] returns to the stored values. It only reads the workbook and does not run any attack.

### Carry out attack scenarios and assess the impact

The 4 operations path scenarios are carried out on this testbed during one pass. The 12 flight software scenarios are measured records from NOS3 tests on the `research` branch, and are read as documents.

1. Choose a scenario in [Attack scenarios](Attack-Scenarios.md). In the tactic index table, the scenarios carried out on this testbed are marked. The order in which the flight software scenarios follow one another in scenarios 1 · 2 is in the flow on the Scenarios tab and in [Attack flow by scenario](Attack-Flow.md).
2. Read the page's description and resources. Pressing [Open this seat] on the 'Where to carry out' line of the resources takes you to that seat on the Shell tab.
3. Within a pass, carry it out following the page's walkthrough. The walkthrough is folded; click it to unfold the steps.
4. Observe the impact. [Impact by scenario](Impact-By-Scenario.md) shows, for each scenario, the values observed in this run. The assessment method is in [Impact assessment](Impact-Assessment.md).
5. Restore the settings following the last step of the walkthrough. Set the pointing azimuth error back to 0 and resume any telemetry output that was stopped.

- The seat screens on the Shell tab have only the scenario titles and links. Procedures and commands are only in the scenario pages.
- The 19 connections that the network policy sets to block are not treated as scenarios. They are kept as reference material in [Controls and limits](Controls-and-Limits.md) and in the network policy table on the Scenarios tab.
- All scenarios target only this testbed's network twin and simulated satellite. Do not use the scenarios' commands or modified code on real satellites, ground stations or organisation networks.

## Where records are stored

Each simulation run creates one `live_ot/results/<date-time>-Run/` folder. `live_ot/results/LATEST` is a file holding the path of the last run folder.

| File | Contents |
| --- | --- |
| `<device>.pcap` (10) | Packets that passed the observation points |
| `<firewall>-drops.csv` | Firewall drop records |
| `sim.log` | Simulation output |
| `manifest.json` | Hashes of the inputs, generated files and builds, and the container images |
| `evidence/<test ID>/` | Evidence bundles of the judgment tests |

pcap files can grow to several GB. Download them with [Download pcap] on the console's Packets tab, or connect the live stream of each observation point to Wireshark. How to do this is under Wireshark integration in [`console/README.md`](../../console/README.md).

## Troubleshooting

| Symptom | Check and action |
| --- | --- |
| `Simulation off` appears at the top of the console | The simulation is not running. Press [Start M&S simulation] and then ▶▶ in the M&S window, or press [Start without window] |
| The start buttons do not respond and 'container is down' appears | The container shown is down. Carry out the shutdown procedure, then start again from step 3 of Running |
| The start buttons do not respond and 'not connected to the network twin' appears | Run `sudo ./live_ot/simulations/generated/net-up.sh` again |
| `Simulation stalled` appears | No new packet record for over 10 s. If the M&S window is paused, run it again with ▶▶ |
| `Simulation ended` appears | The time limit of 7200 s was reached. Restart the simulation |
| Connections now and then fail with timeouts | Check whether the M&S window is running with ▶ (Run), and switch to ▶▶ (Fast) |
| A command is shown as 'not delivered' | It is outside a pass or the simulation is halted. Check the pass strip and the simulation state at the top |
| No telemetry is received during a pass | Telemetry output is off. Turn it on with [Turn on telemetry output] on the NOS3 tab. In a pass whose maximum elevation does not exceed 8°, it is not turned on automatically |
| The pointing mark on the sky map is a red dotted line | The pointing error exceeds 3.2°. Clear the pointing azimuth error with `python3 /sim/ot_sim.py bias 0` in the flight dynamics (FDS) shell |
| The next pass is a long way off | Press [To next pass] on the pass strip |
| The Satellite and NOS3 tabs are missing | There is no orbit time record of the space segment or no NOS3 yet. Check that `run.sh up` has finished and that the simulation has been started once |
| Check point A or B is `Not checked` | There are no records in the business DB, or the configuration has not been read yet. Press [Insert sample data] on the Data tab; for B, read it with [Read settings] on the operator seat of the Shell tab |
| A judgment test does not start, citing the 'command relay' | The command relay in the COSMOS container is an old copy or is not running. Restart it with `./live_ot/nos3/nos3.sh relay`. Restarting the simulation does not replace the relay |
| A judgment test does not start, citing the 'simulation time limit' | The remaining simulation time is shorter than the test time. Restart the simulation, then start the test |
| The browser is refused access to the console (401) | You connected to an address without the token. Use the address opened by `./console/run.sh`. Restarting the console changes the token |

Other reasons for a judgment test to stop, and the conditions for withholding a verdict, are in [Troubleshooting in Basic operations](Basic-Operations.md#troubleshooting).

## Limits and cautions

- **Simulation scope.** The network and the radio sections are simulated. The radio model derives packet errors from signal strength and signal-to-noise ratio; modulation, channel coding, Doppler and atmospheric attenuation are not modelled.
- **Business servers.** The business servers are placeholders. They do not transfer files, so check point A compares the hashes recorded in the business DB.
- **Equipment values.** The protocol simulators send and receive messages in the real format, but values such as voltage and pressure are simulated.
- **Source of the measured records.** The 12 flight software scenarios and the figures in the mission impact assessment are records measured on the `research` branch, separately from the network twin.
- **Judgment tests.** There is no completed run record for the four tests yet, and some verdict criteria are provisional values.
- **Scope of use.** For research and education. Do not use the scenarios' commands or modified code on real systems.
- **Licence.** OMNeT++ is under the Academic Public License. Check the licence notice in [`README.md`](../../README.md) first for the terms of use.

## Related documents

- [Basic operations](Basic-Operations.md): operations steps, in-band command path, operator seat, judgment tests
- [System architecture](System-Architecture.md): components, command and telemetry paths, observation points
- [Attack scenarios](Attack-Scenarios.md): index by tactic and the scenario procedures
- [Impact assessment](Impact-Assessment.md): operational observations, mission performance and operational requirements
- [`README.md`](../../README.md), [`live_ot/README.md`](../../live_ot/README.md): overall overview and implementation, commands per device
- [`console/README.md`](../../console/README.md): all items of the screens and tabs, Wireshark integration, access restrictions
- [`docs/EXPERIMENTS.md`](../EXPERIMENTS.md): the 12 hands-on exercises, DB usage, NOS3 operation

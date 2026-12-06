# Home

This wiki explains how to carry out attack scenarios on a testbed that reproduces a satellite ground station together with a satellite in orbit, and how to observe their impact during operations. It is written for researchers and educators who want to reuse or cite this testbed. The page structure and reading order follow the [Damn Vulnerable Drone wiki](https://github.com/nicholasaleks/Damn-Vulnerable-Drone/wiki).

## Testbed

- It reproduces how a satellite goes through development → manufacturing and test → operations and is operated in orbit, together with the networks involved.
- The ground network is a network twin built with OMNeT++/INET. The business servers, DBs, OT device simulators, COSMOS and CryptoLib are real containers, and the containers' real packets pass through the network twin.
- The satellite is NASA NOS3. The cFS flight software processes commands and 42 computes the orbit and attitude.
- Commands sent by the operator reach the satellite through the network twin and the space link. The satellite's telemetry passes through the same sections in the opposite direction to reach the ground. The space link is up only during a pass.

## Purpose

- The aim is to check how a verification failure in the test and evaluation stages is observed in operations. Two cases are covered: a release that differs from the approved baseline is loaded on board, and a configuration applied before a pass differs from the approved mission profile.
- Scenarios are carried out with the attack already established, and the values the operator can check during a pass are recorded separately from the values that can only be checked afterwards.
- The focus is the operations (OT&E) flow. The pre-pass check, the commands and satellite reports during a pass, and the post-pass verdict are where scenarios are carried out and where they are observed. The developmental test and evaluation (DT&E) stage is not carried out; it is covered as explanation only.

## Order of use

Installation and running, the console screens and the terms are in the [User guide](User-Guide.md). Read it first if you are running the testbed for the first time.

### Step 1. Read Basic operations

[Basic operations](Basic-Operations.md) sets out the steps of one pass and where to observe them in the console. The operator moves the pass through its steps. The actor in a scenario does not move the steps forward; it intervenes in the ongoing operation.

### Step 2. Check the System architecture

[System architecture](System-Architecture.md) sets out the components, the command and telemetry paths, and the observation points. The network twin runner, the container runtime and the console server are not scenario targets.

### Step 3. Check the protocol and software documents

The official documents for CCSDS telecommand and telemetry, cFS, COSMOS and CryptoLib are collected in [Learning resources](Learning-Resources.md).

### Step 4. Carry out the attack scenarios

[Attack scenarios](Attack-Scenarios.md) is an index by tactic. Start with Reconnaissance and proceed in column order. The 4 operations path scenarios are carried out in the run environment of this repository. The 12 flight software scenarios are measured records from runs on the `research` branch.

### Step 5. Assess the impact

[Impact assessment](Impact-Assessment.md) sets out how a scenario that was carried out is observed in operations, and how mission performance is compared with the operational requirements. The operational observations, check points and evidence for each scenario are in [Impact by scenario](Impact-By-Scenario.md).

## Tips

1. **Work within a pass.** Commands sent outside a pass do not reach the satellite. If the next pass is more than 2 minutes away, move the orbit time with [To next pass] on the pass strip.
2. **Restore the settings afterwards.** Set the pointing azimuth error back to 0 and resume any telemetry output that was stopped. The restore commands are in the last step of each scenario.
3. **Try it yourself before reading the walkthrough.** Carry it out using only the description and resources in the scenario page, then compare with the walkthrough.
4. **Tell the value sources apart.** The console shows a `Ground station`, `Satellite report` or `Simulator` badge on each value. The values the operator can know during a pass are the first two.

## Scope and safety

- All scenarios target only this testbed's network twin and simulated satellite (NOS3 · cFS · 42). Do not use the scenarios' commands or modified code on real satellites, ground stations or organisation networks.
- This wiki is a record for research and education. It records the attacks that the testbed reproduces on purpose at the level of commands, code and procedures.
- The console's operation screens (Scenarios tab, shell notes, quick commands, seat cards) contain no attack procedures, commands or payloads. This wiki, and the console's Wiki tab that displays it, are the exception (decision of 2026-12-01).
- Scenarios do not deal with whether security controls block them. Linking the network twin's firewall policy to the scenarios is future work. The current policy is kept as reference material under 'Controls and limits' in the page list.

## Page list

| Page | Contents |
| --- | --- |
| [User guide](User-Guide.md) | Testbed overview, terms, installation and running, web console, how to use, troubleshooting |
| [Basic operations](Basic-Operations.md) | Operations steps, preparing a run, operator seat, judgment tests, troubleshooting |
| [System architecture](System-Architecture.md) | Components, command and telemetry paths and observation points, DT&E stage, flight software test environment |
| [Learning resources](Learning-Resources.md) | Official documents for protocols, software and technique frameworks |
| [Attack scenarios](Attack-Scenarios.md) | Index by tactic. Links to the 16 scenario pages |
| [Attack flow by scenario](Attack-Flow.md) | Actions, conditions and assets of scenario 1 (attitude control) and scenario 2 (data delivery), position of the check points, impact indicators. The Attack Flow Builder files are kept with it |
| [Impact assessment](Impact-Assessment.md) | Assessment items, observations of the operations path scenarios, measured records |
| [Impact by scenario](Impact-By-Scenario.md) | Operational observations, check points and evidence for the 16 scenarios |
| [IV&V view](IVV-View.md) | Sources of operational observations and evidence, check points A and B, verdicts |
| [SPARTA and ATT&CK mapping](Technique-Mapping.md) | Technique mapping of the scenarios, index by technique, check record |
| [Controls and limits](Controls-and-Limits.md) | Firewall policy and the 19 paths to block (reference material), what is out of scope |
| [Code changes](Code-Changes.md) | Scope of changes and verification structure of the flight software scenarios |

Each scenario page consists of a one-line summary, path, description, resources and walkthrough, in that order. The last step of the walkthrough is a value observed in operations. Operational observations, check points and evidence are kept separately in [Impact by scenario](Impact-By-Scenario.md).

## Terms

The reference is [`GLOSSARY.md`](../../GLOSSARY.md). Only the terms needed to read this wiki are copied here.

| Term | Definition |
| --- | --- |
| Pass | The time during which the satellite is above the ground station's mask angle and the space link is up. It starts at AOS and ends at LOS |
| Telecommand (TC) · telemetry (TM) | Commands sent from the ground to the satellite, and status reports sent from the satellite to the ground |
| HK | Status telemetry that on-board apps report periodically. It contains the command counters |
| In-band command path | The command path from satellite mission control (MCS) through the network twin's mission control network to COSMOS. It passes the firewall rules and observation points |
| Out-of-band management path | A path that accesses a container directly without going through the network twin. Firewall rules and observation points do not apply to it |
| Observation point | A point in the network twin where packets are recorded |
| Ground observation · satellite report · simulator internal record | The three sources of evidence. The distinction is in [IV&V view](IVV-View.md) |
| Approved mission profile | The approved values of the configuration to be applied before a pass. Recorded in the operations DB |
| Check points A · B | A identifies a release mismatch (DT&E), B an operational configuration mismatch (OT&E) |
| Zone · Purdue level | A group of devices with the same security requirements, and its level (L4 business network, L3.5 DMZ, L3 operations management network, L2 supervisory control network, L1 basic control network, L0 space segment) |
| Policy flow | One connection defined by source, destination, protocol and port, with its expected outcome (allow or block) |

## Source files

The content of this wiki is based on the files below. When a file changes, update the wiki too.

| File | Content cited |
| --- | --- |
| [`live_ot/README.md`](../../live_ot/README.md) | Run procedure, in-band command path, device behaviour |
| [`docs/EXPERIMENTS.md`](../EXPERIMENTS.md) | Commands and check items of the hands-on exercises (pointing error injection, NOS3 commands, telemetry) |
| [`console/README.md`](../../console/README.md) | Items shown in the console tabs and the sources of values |
| [`live_ot/services/ot_sim.py`](../../live_ot/services/ot_sim.py), [`live_ot/nos3/gsw_relay.rb`](../../live_ot/nos3/gsw_relay.rb) | Manual commands of the device simulator, commands accepted by the COSMOS command relay |
| [`ivv/tests/T-0116.yaml`](../../ivv/tests/T-0116.yaml), [`ivv/tests/T-0117.yaml`](../../ivv/tests/T-0117.yaml), [`ivv/tests/T-0120.yaml`](../../ivv/tests/T-0120.yaml), [`ivv/tests/T-0121.yaml`](../../ivv/tests/T-0121.yaml) | Command schedules and verdict criteria of the judgment tests, operational requirements for mission performance |
| [`live_ot/space.yaml`](../../live_ot/space.yaml) | Orbit, ground station location, mask angle |
| [`sot/ot_target/explain.yaml`](../../sot/ot_target/explain.yaml), [`sot/ot_target/policy.yaml`](../../sot/ot_target/policy.yaml), [`sot/ot_target/topology.yaml`](../../sot/ot_target/topology.yaml) | Device names, zones, policy flows, SPARTA techniques |
| [`GLOSSARY.md`](../../GLOSSARY.md) | Terms |

The source for the code, logs and measured values of the flight software scenarios is the results directory on the `research` branch.

## Notes for moving to the GitHub wiki

- The file name becomes the page name. [`_Sidebar.md`](_Sidebar.md) is the GitHub wiki sidebar.
- Links between pages are relative paths within the same folder (for example `Attack-Scenarios.md`). If a link does not open in the wiki, delete the trailing `.md`.
- Links to repository files (`../../sot/...`) do not open in the wiki. Change them to repository URLs when moving to the wiki.

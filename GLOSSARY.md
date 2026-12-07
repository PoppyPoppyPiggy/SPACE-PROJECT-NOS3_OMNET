# SOS testbed glossary

Glossary of the testbed that reproduces the supply process a satellite goes through, from the development, manufacturing, test and operations organisations to orbit, and the networks involved. It exists so that code, documents and the paper call the same thing by the same name. Each entry gives the Korean term in parentheses, because server values, DB step names and some screens still use it. The term explanations for the console and Qtenv screens are in `sot/ot_target/explain.yaml`.

## Supply chain and organisations

**Organisation (기관)**:
A body involved from satellite development to operations. There are the development organisation, the manufacturing and test organisation and the operations organisation.
_Avoid_: company, site (use only for the site key in code)

**Development organisation (개발기관)**:
The organisation that develops flight and ground software and approves the release after developmental test and evaluation. In the testbed it is the DT&E cluster.

**Manufacturing and test (AIT) organisation (제조·시험기관)**:
The organisation that assembles, integrates and tests (AIT) the satellite and carries out operational test and evaluation. In the testbed it is the OT&E cluster.
_Avoid_: manufacturer, test site (use only for a single facility)

**Operations organisation (운용기관)**:
The organisation that owns the ground station and controls the satellite. In the testbed it is mission operations.

**Cluster (클러스터)**:
A set that reproduces the network and services of one organisation that carries out tests. There are the DT&E cluster and the OT&E cluster.
_Avoid_: site, region names

**Mission operations (임무 운용)**:
The part where the operations organisation takes over the approved release and operates the satellite. It includes the ground station, mission control and the space segment, and is not a cluster. It is where the effect of a mismatch not found in DT&E or OT&E shows.
_Avoid_: operations cluster, mission operations cluster

**Space segment (우주 구간)**:
The low Earth orbit satellite and the S-band link between the ground station and the satellite.

**Release (배포본)**:
The software set that the development organisation approves and delivers to the operations organisation.
_Avoid_: package, build

**Trusted release path (신뢰 배포 경로)**:
The path on which a release is delivered development → test → approval → operations → satellite using only policy flows the policy allows.
_Avoid_: normal path, supply chain path

**Developmental test and evaluation, DT&E (개발시험평가)**:
The test that checks whether satellite software under development meets its requirements. The development organisation (DT&E cluster) carries it out.
_Avoid_: DT on its own, development testing

**Operational test and evaluation, OT&E (운용시험평가)**:
The test that checks whether the software can carry out the mission under the same conditions as real operations. The manufacturing and test organisation (OT&E cluster) carries it out with the satellite under test and the test equipment.
_Avoid_: OT on its own, operations testing

## Network structure

**Purdue level (Purdue 수준)**:
A reference model that divides the network into levels from the provider WAN (L5) to the space segment (L0).
_Avoid_: tier, layer

**Zone (구역)**:
A set of devices with the same security requirements. One Purdue level of one organisation is one zone.
_Avoid_: segment, subnet

**Conduit (관로)**:
An allowed communication channel between two zones. One firewall controls one or more conduits.
_Avoid_: link (use only for a physical connection)

**Stateful firewall (상태 기반 방화벽)**:
A device that passes only connections that match an allow rule on a conduit, drops the rest and leaves a drop log.
_Avoid_: ACL device

**DMZ pull (DMZ pull 방식)**:
For transfers between organisations, the internal server opens the connection to the DMZ and fetches the data. The outside cannot open a connection to the inside.
_Avoid_: fetch-in, relay (use only for the role of the DMZ server)

**Policy flow (정책 흐름)**:
One connection defined by source, destination, protocol and port, with its expected value (allow or block). The first letter of the number means F business, O OT, S space link, C COSMOS ↔ CryptoLib, N path to block.
_Avoid_: rule, flow on its own

**Normal operations connection (정상 운용 연결)**:
A policy flow that the policy allows. A connection needed for business and satellite operations.
_Avoid_: allowed flow (use only for the expected value in the policy file)

**Path to block (막아야 할 경로)**:
A policy flow the policy says to block (N1–N19). The screen shows, in order, the effect if blocking fails, the reason for blocking (principle), the path, and the result and evidence.
_Avoid_: blocked flow (use only for the expected value in the policy file), experiment (use only for E1–E6)

**Principle (원칙)**:
The five security principles that are the reason for blocking a path to block: no approval bypass, no DMZ bypass, no IT → OT intrusion, satellite commands go through the security device, assume a compromised internal host. The names are the same as in the console's network policy table (principles in `explain.yaml`).
_Avoid_: no push-in (former name of no DMZ bypass)

**Network policy table (망 정책 표)**:
The console table that shows the policy flows step by step, split into normal operations connections and paths to block. It covers only whether traffic passes the network boundary. Operational impact is handled separately in the verdict.
_Avoid_: policy sheet

## Model

**Source of truth, SoT (단일 원천)**:
The set of YAML files that defines devices, links, addresses, zones, policy flows and screen wording. The simulation input and firewall rules are all generated from it.
_Avoid_: config file, a single YAML

**Network model (망 트윈)**:
The organisation networks and the space link that OMNeT++/INET simulates in real time.
_Avoid_: simulated network, virtual network

**Real container (실제 컨테이너)**:
A Docker container that sends and receives real packets through the network model.
_Avoid_: node (use only for a device in the network model)

**Protocol emulator (프로토콜 모의기)**:
A container that sends and receives real protocol messages (CCSDS, Modbus/TCP, antenna pointing) but simplifies the device behaviour.
_Avoid_: simulator, dummy

**Placeholder (자리표시자)**:
A business server that accepts connections and returns only a fixed response.
_Avoid_: mock-up, fake server

**NOS3 boundary node (NOS3 경계 노드)**:
The three NOS3 components connected to the network model: COSMOS (ground software), CryptoLib (frame security), radio-sim (satellite radio simulation). The other NOS3 components run on the NOS3 network itself.

**Layer (층)**:
The three layers of Figure 1: the real world, the network model, and the real processes (containers and NOS3).
_Avoid_: tier, level

**Fidelity level (충실도 단계)**:
Levels by how closely the testbed reproduces the real environment. Used in the paper draft.
_Avoid_: maturity

**Defense maturity level (우회 공격 대응 단계)**:
Levels by the bypass attacks addressed and the defences in place. Used in the testbed plan.
_Avoid_: maturity

**Plane (영역)**:
The three groups of testbed components by function. The experiment management plane controls runs and judges results. The operational system plane is the ground systems and the satellite flight software that are the target of attacks. The simulator plane simulates orbit, physics and satellite equipment and holds the ground truth.
_Avoid_: flat plane, layer (use only for the three layers of Figure 1)

**Ground truth (실제값)**:
The actual state that only the simulator plane holds, for example the actual position and attitude of the satellite. It is used only for judgment. The operational systems use only telemetry and estimates. On screen it is shown with the viewpoint 'Simulator'.
_Avoid_: true value, correct answer, measured value

**Simulator-only channel (시뮬레이터 전용 채널)**:
A channel that exists only in the simulator and not in the real system. There are the 42 ground truth channel, the simulator control channel and the direct flight software channel (DEBUG).
_Avoid_: simulator-only passage or connection, back door (confused with a malicious backdoor)

**Mission phase (운용 단계)**:
A period of satellite operations taken from the satellite operations procedure: ground test, early operations, normal operations, contingency operations. The channels available and the operator tasks differ by phase.
_Avoid_: mission stage, flight phase (a drone term), "phase" transliterated

**In-band command path (대역 내 명령 경로)**:
The command path from satellite mission control (MCS) through the control network of the network model to COSMOS. It is the path real operators use, so it passes firewall rules and observation points.
_Avoid_: operator path, control room path

**Out-of-band management path (대역 외 관리 경로)**:
A path that reaches a container directly without going through the network model, such as docker exec. Short form: management path. Firewall rules and observation points do not apply to it.

**Simulator control channel (시뮬레이터 제어 채널)**:
The out-of-band channel through which the experiment management plane directly controls satellite equipment in the simulator plane. It corresponds to SIM_CMDBUS_BRIDGE in the NOS3 COSMOS configuration and is used only to cause faults.
_Avoid_: command bridge, emulator command bridge

**Fault (장애)**:
A stop of satellite equipment (EPS, star tracker and so on). The fault step of a scenario causes it through the simulator control channel. Inside the simulation it is a real fault. Mission control notices the fault only through telemetry and recovers by power cycling.
_Avoid_: fault injection, simulated failure, equipment failure

**Umbilical (시험 케이블)**:
The cable that connects the test equipment (EGSE) directly to the satellite in ground tests. Also called umbilical. It is not used after launch.
_Avoid_: umbilical cord

## Observation and experiments

**Observation point (관측점)**:
A point in the network model where packets are recorded. There are 10.
_Avoid_: tap, sensor, probe (a probe is a flow probe that tries a connection itself)

**Viewpoint (시점)**:
The split by who can know a value in real operations: ground station, satellite report (telemetry), simulator. It corresponds to 'ground observation, satellite report, emulator internal record' in the paper.
_Avoid_: emulator (means the protocol emulator)

**Drop log (차단 기록)**:
One record line left for each packet a firewall drops (source, destination, protocol, port, reason).
_Avoid_: log on its own

**Flow probe (흐름 프로브)**:
One connection actually tried from the source container to check whether a policy flow matches its expected value. The console's [Send] runs it.
_Avoid_: sounding probe, judgment probe, flow check request

**Verdict (판정)**:
The two conclusions for one test unit: the mismatch verdict (match, mismatch, not checked) and the impact verdict (impact confirmed, no difference in observed range, verdict withheld). The two verdicts are given separately and do not go beyond what the evidence supports.
_Avoid_: result

**Outcome (결과)**:
The result of one flow probe. One connection is shown as pass, blocked or not checked. The network policy table compares it with the expected value and shows paths to block as blocked or block failed, and normal operations connections as connected or connection failed. Other values are before result, skipped and not checked.
_Avoid_: verdict, held or broken through (former names of blocked and block failed)

**Test unit (시험 단위)**:
One acceptance criterion, one run configuration, and one pass with the same command schedule. The Scenarios tab calls it 'test' for short.
_Avoid_: scenario (a set of attack steps), experiment (E1–E6), run (one ▶▶)

**Baseline test / comparison test (기준 시험 / 비교 시험)**:
A test with no changed condition / a test with only one condition changed. The initial state, orbit, command schedule and other inputs are the same.

**Release mismatch (배포본 불일치)**:
The mismatch of developmental test and evaluation. The hash of the approved release differs from the hash checked at another point.

**Operational configuration mismatch (운용 설정 불일치)**:
The mismatch of operational test and evaluation. The approved mission profile differs from the setting read from the equipment before the pass.

**Operational configuration (운용 형상)**:
The record of the software version and settings approved for satellite operations.

**Approved mission profile (승인 임무 프로파일)**:
The set of approved setting values to apply to a pass, part of the operational configuration.
_Avoid_: plan document

**Judgment deadline (판정 시한)**:
The time within which the matching satellite report must be received after a command is sent.
_Avoid_: timeout

**Command processing delay (명령 처리 지연)**:
On-board processing time minus ground send time. It can be measured only when there is a simulator record.

**Ground-observed round trip (지상 관측 왕복시간)**:
Ground reception time of the matching satellite report minus ground send time.

**Perspective (관점)**:
The range of evidence used for judgment: developer, operator (during a pass), post-run analyst. Each perspective has a fixed set of viewpoints it can use.
_Avoid_: viewpoint (refers to the source of a value), role (node role)

**Run (실행)**:
One simulation from ▶▶ in Qtenv until it stops. Its records are stored in one run folder.
_Avoid_: session

**Pass (교신 구간)**:
The time the satellite takes to cross the visibility range of the ground station once. The space link is connected only during it. It starts at AOS (acquisition of signal) and ends at LOS (loss of signal).
_Avoid_: "pass" transliterated (use only in code and file names)

**Telecommand / telemetry (원격명령 / 텔레메트리)**:
A command sent from the ground to the satellite / status and measurement data the satellite sends to the ground.
_Avoid_: "command" transliterated, status message, status value

**Idle frame (유휴 프레임)**:
A TM frame the satellite sends with idle data only when there is no telemetry to send. Most TM frames received by the ground station are idle frames.
_Avoid_: fill frame, empty frame

**Ground leg (지상 구간)**:
The leg over which telemetry goes from the ground station RF to COSMOS. It goes through CryptoLib.
_Avoid_: ground segment (use only for the whole ground station and control facilities)

**Telemetry gap (끊김)**:
A gap in which COSMOS received no telemetry for longer than the gap threshold. It is split by location: ground leg (the ground station receives and COSMOS does not), space link (only the satellite sends, including outside the pass), satellite output stopped (the satellite does not send either).
_Avoid_: blank, loss (use only for a count of lost packets)

**Scenario (시나리오)**:
A set of attack steps one attacker carries out in order. There are currently SC1 (supply chain bypass) and SC2 (ground command bypass).
_Avoid_: attack case

**Bypass attempt (우회 시도)**:
A scenario step that tries to reach another zone or organisation over a path the policy does not allow.

**Experiment (실험)**:
The modules E1–E6 that recompute figures from the records in a run folder.
_Avoid_: hands-on exercise (next entry)

**Window (창)**:
The time spans into which experiment E6 divides one run: before the scenario, during the scenario (from the first step until the effect after the last step ends), after the scenario. Without a scenario, the whole run is one window.
_Avoid_: segment (use only for part of a network path)

**Hands-on exercise (손 실습)**:
The exercises 1–12 in the experiment guide that the user carries out inside containers.
_Avoid_: experiment

## Names that are easy to confuse

- **Maturity**: in §2 of the testbed plan and `level` in `scenarios/*.yaml` it means the defense maturity level. In the paper draft it means the fidelity level. No official term has been chosen yet. Until then, use the two names above.
- **S1–S4 and scenarios 1·2**: S1–S4 are the numbers of the space link and NOS3 policy flows. The paper draft's "scenarios 1·2" (supply chain attacks on the trusted path) have no files yet. Calling them SC3·SC4 when the files are made avoids overlap with the existing SC1·SC2 and the flow numbers.
- **scenario.json**: `scenario.json` in a run folder is the orbit epoch file, and `scenario-SC1.json` is the scenario report. They are different files.
- **sc01**: `scenarios/sc01_*.yaml` is a scenario file, and `sc01_` in NOS3 container names is the NOS3 satellite number.
- **Experiment**: E1–E6 are experiments, and 1–12 in the experiment guide are hands-on exercises.
- **Frames and packets**: one TM frame carries several telemetry packets or none (idle frame). The ratio between the count of frames received by the ground station and the count of packets received by COSMOS is not a delivery rate.
- **Layer**: Purdue has levels, the three rows of Figure 1 are layers, and ①–④ in the proposed model chapter are still called tiers. Align them to layers when the proposed model chapter is revised.
- **Level**: fidelity level (L1–L5), defense maturity level (`level` in `scenarios/*.yaml`) and mission phase (P1–P4) are different. Do not drop the qualifier and write 'level' alone.
- **Plane and zone**: a plane (experiment management, operational system, simulator) divides components by function. A zone is a set of network devices with the same security requirements. Do not mix them.
- **Contingency operations and FDIR**: contingency operations (P4) is a mission phase carried out by mission control. It is different from the fault handling the satellite does on its own (FDIR).
- **In-band and out-of-band**: the in-band command path goes through the network model, so it passes firewall rules and observation points. Out-of-band (management path, simulator control channel) does not go through the network model.
- **Observation point and flow probe**: an observation point only records passing packets (passive). A flow probe tries a connection itself (active).
- **Pass and connected**: pass is the observation that one connection was not blocked (observation point record or response received). Connected means a normal operations connection passed as expected. When a path to block passes, it is block failed.
- **DT·OT**: in code identifiers (libdtwin, dtwin), DT is digital twin, the project's earlier working name, and OT is operational technology. DT·OT in satellite software IV&V means developmental test and evaluation (DT&E) and operational test and evaluation (OT&E). For the tests, write DT&E·OT&E or the full names, never DT·OT alone. The check point cards in the Scenarios tab are also named 'A · Release mismatch (DT&E)' and 'B · Operational configuration mismatch (OT&E)'. The paper shortens them to DT and OT, but the screens and documents in this repository write DT&E·OT&E to keep them apart from operational technology (OT) and digital twin (DT).
- **Mission operations and operational test and evaluation**: mission operations (operations organisation) is not a test. Operational test and evaluation (OT&E) is carried out in the OT&E cluster (manufacturing and test organisation). Do not read 'operations test' as mission operations.

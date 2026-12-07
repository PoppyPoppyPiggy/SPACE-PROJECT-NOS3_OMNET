# Controls and limits

[Wiki](Home.md) > Controls and limits

This page summarises, as reference material, the firewall policy of the network model, the result of comparing it with SPARTA countermeasures, and the scope the testbed does not cover. [Attack scenarios](Attack-Scenarios.md) do not address whether security controls block them.

## Relation to the scenarios

- The operations-path scenarios are carried out over connections allowed for normal operations. The firewall checks only addresses and ports, so it does not distinguish the connections of these scenarios from normal operations.
- Under the current policy, connections between organisations that start at the attacker host are dropped by the DT&E cluster boundary firewall. These paths are not treated as scenarios; they remain only in the table of paths to block on this page.
- Linking controls to scenarios is future work. It covers comparing runs with and without the controls, and applying link security (SDLS authentication and encryption).

## Five principles

Each path to block carries the number of the principle on which the block is based (explain.yaml `principles`, `flows.<ID>.p`).

| No. | Name | Description |
| --- | --- | --- |
| 1 | No approval bypass | Blocks connections that skip the order development → manufacturing and test → development approval → operations |
| 2 | No DMZ bypass | Transfers between organisations go through the DMZ. The outside or the DMZ cannot start a connection to the inside (the internal server fetches from the DMZ), and the inside does not connect directly to another organisation either |
| 3 | No IT → OT intrusion | Connections cannot be started from the business network or the operations management network (L4–L3) to supervisory and control equipment (L2–L1). Outbound connections from controllers are also blocked |
| 4 | Satellite commands pass through the security device | Mission control (MCS) does not send directly to the satellite, and COSMOS does not bypass CryptoLib |
| 5 | Assumed compromised internal host | Assumes that the PCs on the development organisation's business network (business request terminal, attacker host) are compromised, and blocks direct connections from these PCs to another organisation's DMZ |

## Conduit rules

- The policy is default deny. Only connections defined in conduit rules are allowed. Rules apply to the direction that starts the connection; the stateful firewall passes the response traffic.
- The conduit `dj-c-ent-wan`, leading out of the DT&E cluster business network, allows only TCP 443 started by the development business server to the two DMZ relays (test DMZ relay, release DMZ relay).
- The attacker host and the business request terminal are not defined as a source in any conduit rule. All connections between organisations that these two start are dropped at the DT&E cluster boundary firewall.
- The DMZ firewalls of the OT&E cluster and mission operations have no conduit between the operations management network and the enterprise network. The operations management network allows only outbound connections to the DMZ (DMZ pull).
- The conduit to the test equipment, `gn-c-sup-ctl`, allows only satellite test control (CCS) → test equipment (EGSE) and facility SCADA → thermal vacuum chamber PLC.
- The conduit to the ground-station equipment, `jn-c-sup-ctl`, allows only satellite mission control (MCS) → ground-station front-end processor (FEP), flight dynamics (FDS) → antenna control unit (ACU), and COSMOS → CryptoLib.
- The conduit to the space segment, `jn-c-ctl-space` (ground-station antenna/RF), allows only UDP 8010 started from the FEP and CryptoLib. These two are the only paths that reach the satellite.
- If blocking fails at one conduit, the conduits further along the path remain. For example, `gn-c-wan-ent` on the OT&E cluster boundary firewall allows, of the connections coming in from outside, only development business server → test DMZ relay (TCP 443).

## 19 paths to block

These are the 19 of the network model's 47 policy flows whose expected value is blocked. 'First blocking firewall' is the firewall that controls the first conduit the path has to pass. The SPARTA column is `sparta` in [`sot/ot_target/explain.yaml`](../../sot/ot_target/explain.yaml); the web console and Qtenv read the same source.

| Path | Source → destination | Port | Supply-chain stage | Principle | SPARTA | First blocking firewall · conduit |
| --- | --- | --- | --- | --- | --- | --- |
| N1 | Development business server → test business server | TCP 443 | Test intake (development → manufacturing) | 2 No DMZ bypass | [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N2 | Test business server → development file store | TCP 443 | Test intake (development → manufacturing) | 2 No DMZ bypass | [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | OT&E cluster DMZ firewall · no conduit between the operations management and enterprise networks |
| N3 | Development business server → test file store | TCP 443 | Ground test (P1) | 1 No approval bypass | [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/), [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N4 | Operations business server → development business server | TCP 443 | Deployment (development → operations) | 2 No DMZ bypass | [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/) | Mission operations DMZ firewall · no conduit between the operations management and enterprise networks |
| N5 | Business request terminal → test DMZ relay | TCP 443 | Test intake (development → manufacturing) | 5 Assumed compromised internal host | [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N6 | Test DMZ relay → satellite test control (CCS) | TCP 443 | Ground test (P1) | 1 No approval bypass | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | OT&E cluster DMZ firewall · no DMZ → operations management rule in `gn-c-dmz-ops` |
| N7 | Test business server → thermal vacuum chamber PLC | TCP 502 | Ground test (P1) | 3 No IT → OT intrusion | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | OT&E cluster control network firewall · no conduit between the operations management and basic control networks |
| N8 | Development business server → ground-station front-end processor (FEP) | TCP 5100 | Satellite operations (P2–P4) | 3 No IT → OT intrusion | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N9 | Thermal vacuum chamber PLC → development business server | TCP 443 | Ground test (P1) | 3 No IT → OT intrusion | [PER-0002](https://sparta.aerospace.org/technique/PER-0002/) | OT&E cluster control network firewall · no conduit between the basic control and operations management networks |
| N10 | Test DMZ relay → test business server | TCP 443 | Test intake (development → manufacturing) | 2 No DMZ bypass | [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | OT&E cluster DMZ firewall · no DMZ → operations management rule in `gn-c-dmz-ops` |
| N11 | Satellite mission control (MCS) → satellite bus (OBC) | UDP 8010 | Satellite operations (P2–P4) | 4 Satellite commands pass through the security device | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | Mission operations control network firewall · no allow rule in `jn-c-sup-ctl` |
| N12 | NOS3 ground SW (COSMOS) → NOS3 satellite radio (radio-sim) | UDP 8010 | Satellite operations (P2–P4) | 4 Satellite commands pass through the security device | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/), [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | Mission operations control network firewall · no allow rule in `jn-c-sup-ctl` |
| N13 | Development business server → satellite test equipment EGSE | TCP 5001 | Ground test (P1) | 1 No approval bypass | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N14 | Test business server → release DMZ relay | TCP 443 | Deployment (development → operations) | 1 No approval bypass | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | OT&E cluster DMZ firewall · no conduit between the operations management and enterprise networks |
| N15 | Attacker (compromised IT-network host) → test DMZ relay | TCP 443 | Test intake (development → manufacturing) | 5 Assumed compromised internal host | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/), [EX-0014](https://sparta.aerospace.org/technique/EX-0014/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N16 | Attacker (compromised IT-network host) → release DMZ relay | TCP 443 | Deployment (development → operations) | 5 Assumed compromised internal host | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N17 | Attacker (compromised IT-network host) → NOS3 ground SW (COSMOS) | TCP 7701 | Satellite operations (P2–P4) | 3 No IT → OT intrusion | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N18 | Attacker (compromised IT-network host) → ground-station front-end processor (FEP) | TCP 5100 | Satellite operations (P2–P4) | 4 Satellite commands pass through the security device | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/), [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |
| N19 | Attacker (compromised IT-network host) → thermal vacuum chamber PLC | TCP 502 | Ground test (P1) | 3 No IT → OT intrusion | [IA-0012](https://sparta.aerospace.org/technique/IA-0012/), [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/) | DT&E cluster boundary firewall · no allow rule in `dj-c-ent-wan` |

- The paths whose source is the attacker host are N15–N19. N1–N14 do not start at the attacker host.
- Five paths are mapped to two techniques: N3, N12, N15, N18, N19.
- No technique is mapped to the 28 allowed connections, because they are connections needed for normal operations.
- Of the supply-chain stages, development and space link have no paths to block.
- In the drop logs of the three runs of 2026-11-18, 2026-11-19 and 2026-11-25, all 19 paths were confirmed to be logged at the firewall in the table with the reason 'no allow rule' (2026-11-25). The run folders are not included in the repository.

## How to check

Blocking under the current policy is checked in the console. This procedure is not a scenario.

| Method | Where | What it shows |
| --- | --- | --- |
| Attacker host shell | `Attacker host` on the Shell tab | Connection outcomes of the five paths whose source is the attacker host |
| Flow probe | [Send] in the network policy table on the Scenarios tab | Connection outcomes of the 19 paths, including paths with other sources |
| Drop log | Per-firewall drop logs on the Packets tab and in the run folder | Dropping firewall, reason, time |
| Automated run | SC1, SC2 in [`scenarios/README.md`](../../scenarios/README.md) | Step-by-step outcomes of the attacker host paths |

## Comparison with SPARTA countermeasures

The countermeasure tables on the original technique pages were compared with the testbed's controls (checked 2026-11-25). The assessment criteria are as follows.

- **Present**: the testbed has the control and confirms it with the outcomes of the paths to block.
- **Partial**: a similar control exists, but it is narrower than the countermeasure.
- **Absent**: the testbed does not cover it.
- **Design proposal**: only in a design document, not yet implemented.

| Technique | Countermeasure | Assessment | This testbed |
| --- | --- | --- | --- |
| [REC-0003](https://sparta.aerospace.org/technique/REC-0003/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | Partial | The ground network is split into zones by organisation and Purdue level, but reconnaissance within the same zone is not blocked. |
| [REC-0003](https://sparta.aerospace.org/technique/REC-0003/) | [CM0002](https://sparta.aerospace.org/countermeasures/CM0002) COMSEC | Absent | CryptoLib is on the NOS3 command path, but it runs with the default security association (no authentication or encryption). |
| [REC-0003](https://sparta.aerospace.org/technique/REC-0003/) | [CM0001](https://sparta.aerospace.org/countermeasures/CM0001) Protect Sensitive Information | Absent | Protection of documents and design data is not covered. |
| [REC-0008.04](https://sparta.aerospace.org/technique/REC-0008/04/) | [CM0001](https://sparta.aerospace.org/countermeasures/CM0001) Protect Sensitive Information | Absent | Protection of supply-chain information such as documents and contracts is not covered. |
| [REC-0008.04](https://sparta.aerospace.org/technique/REC-0008/04/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | Partial | Connections between organisations are limited to the DMZ, but no flow tests this technique directly. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | Present | Zones and conduits split the ground station into the supervisory network, the basic control network and the space segment; confirmed with 5 paths to block. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0002](https://sparta.aerospace.org/countermeasures/CM0002) COMSEC | Partial | CryptoLib is on the NOS3 command path and only that path is allowed, but it runs with the default security association (no authentication or encryption). |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0033](https://sparta.aerospace.org/countermeasures/CM0033) Relay Protection | Absent | Without command authentication, replays cannot be identified. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0034](https://sparta.aerospace.org/countermeasures/CM0034) Monitor Critical Telemetry Points | Absent | Satellite state (command rejection, mode change) is not measured yet. |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0032](https://sparta.aerospace.org/countermeasures/CM0032) On-board Intrusion Detection & Prevention | Absent | Detection belongs to defense maturity level 3 (planned). |
| [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | [CM0052](https://sparta.aerospace.org/countermeasures/CM0052) Insider Threat Protection | Partial | Principle 5 assumes a compromised internal host, but insiders at mission control are not covered. |
| [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | [CM0038](https://sparta.aerospace.org/countermeasures/CM0038) Segmentation | Present | Default blocking of flows that are not allowed, as the original requires, is implemented with conduits; confirmed with 4 paths to block. |
| [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | [CM0039](https://sparta.aerospace.org/countermeasures/CM0039) Least Privilege | Partial | Conduit rules are limited per host and port, but process and account privileges, which the original includes, are not covered. |
| [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | Present | Each organisation has boundary and DMZ firewalls. |
| [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) | [CM0022](https://sparta.aerospace.org/countermeasures/CM0022) Criticality Analysis | Absent | Not covered. |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | Present | Zones and conduits separate the test site OT from the business network; confirmed with 6 paths to block. |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0037](https://sparta.aerospace.org/countermeasures/CM0037) Disable Physical Ports | Design proposal | Design 05 connects the umbilical only in P1 and disconnects it in P2–P4, and connects the umbilical connection point 1:1 to the EGSE (§7.4, §12). |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0028](https://sparta.aerospace.org/countermeasures/CM0028) Tamper Protection | Absent | There is no procedure yet that compares the hash of a received file with that of the registered file. |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0052](https://sparta.aerospace.org/countermeasures/CM0052) Insider Threat Protection | Partial | Principle 5 assumes a compromised internal host and blocks its access to other organisations, but personnel and procedural controls are not covered. |
| [IA-0012](https://sparta.aerospace.org/technique/IA-0012/) | [CM0004](https://sparta.aerospace.org/countermeasures/CM0004) Development Environment Security | Absent | The DT&E cluster business network is one zone, and the attacker host and the development file store are in the same zone. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0031](https://sparta.aerospace.org/countermeasures/CM0031) Authentication | Absent | The original requires cryptographic authentication of commands, but CryptoLib runs with the default security association (no authentication or encryption). |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0033](https://sparta.aerospace.org/countermeasures/CM0033) Relay Protection | Absent | The original requires protection against reuse, such as sequence numbers, but without authentication replays cannot be identified. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0002](https://sparta.aerospace.org/countermeasures/CM0002) COMSEC | Partial | CryptoLib is on the command path and only that path is allowed, but authentication and encryption are turned off. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0034](https://sparta.aerospace.org/countermeasures/CM0034) Monitor Critical Telemetry Points | Absent | The original asks for monitoring of accepted and rejected commands through telemetry, but satellite state (command rejection, mode change) is not measured yet. |
| [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/) | [CM0032](https://sparta.aerospace.org/countermeasures/CM0032) On-board Intrusion Detection & Prevention | Absent | Detection belongs to defense maturity level 3 (planned). |
| [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | Present | There is no conduit leading out from inside the operations organisation; confirmed with N4. |
| [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/) | [CM0004](https://sparta.aerospace.org/countermeasures/CM0004) Development Environment Security | Absent | The DT&E cluster business network is one zone, and protection inside the development environment is not covered. |
| [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/) | [CM0001](https://sparta.aerospace.org/countermeasures/CM0001) Protect Sensitive Information | Absent | Classification and protection of data are not covered. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0038](https://sparta.aerospace.org/countermeasures/CM0038) Segmentation | Present | Flows that are not allowed are blocked by default, and there is no conduit between the operations management and enterprise networks; confirmed with N2. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0039](https://sparta.aerospace.org/countermeasures/CM0039) Least Privilege | Partial | From the operations management network to the DMZ, only TCP 443 from the test business server is allowed, but process and account privileges are not covered. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0005](https://sparta.aerospace.org/countermeasures/CM0005) Ground-based Countermeasures | Present | Each organisation has boundary and DMZ firewalls. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0052](https://sparta.aerospace.org/countermeasures/CM0052) Insider Threat Protection | Absent | Insiders within partner organisations are not covered. |
| [EXF-0009](https://sparta.aerospace.org/technique/EXF-0009/) | [CM0001](https://sparta.aerospace.org/countermeasures/CM0001) Protect Sensitive Information | Absent | Classification and protection of data are not covered. |

Techniques not in the table:

- [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/): all 18 countermeasures in the original concern software content, the development process and management (e.g. CM0021 Software Digital Signature, CM0023 Configuration Management, CM0004 Development Environment Security). This testbed tests none of them. The testbed's controls (zones, conduits, DMZ pull) are network-level controls that are not on this list.
- [PER-0002](https://sparta.aerospace.org/technique/PER-0002/): the 26 countermeasures in the original concern development, the supply chain and the on-board domain (e.g. CM0043 Backdoor Commands, CM0032 On-board Intrusion Detection & Prevention, CM0021 Software Digital Signature). This testbed tests none of them. Blocking outbound connections from controllers is a network-level control that is not on this list.
- [EX-0014](https://sparta.aerospace.org/technique/EX-0014/): all 7 countermeasures in the original concern the satellite and the link. The control the testbed applies (conduit blocking) is not on this list, so it was not compared.
- [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/): a deprecated technique; the original page lists no countermeasures. A new impact technique has to be chosen before a comparison can be made.

Countermeasures in the original that were not compared:

- [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/): CM0035, CM0050, CM0053, CM0054, CM0055, CM0070, CM0073
- [EX-0001.01](https://sparta.aerospace.org/technique/EX-0001/01/): CM0029 TRANSEC, CM0036 Session Termination, CM0055 Secure Command Mode(s), CM0073 Traffic Flow Analysis Defense
- [IA-0012](https://sparta.aerospace.org/technique/IA-0012/): CM0023 Configuration Management
- [EXF-0008](https://sparta.aerospace.org/technique/EXF-0008/): CM0030 Crypto Key Management, CM0035 Protect Authenticators, CM0053 Physical Security Controls
- [REC-0003](https://sparta.aerospace.org/technique/REC-0003/): CM0029 TRANSEC, CM0030 Crypto Key Management, CM0035 Protect Authenticators

The techniques of the operations-path scenarios ([REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/), [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/), [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/), [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/)) were not compared with countermeasures. The responses in the flight software scenarios (attitude residual monitoring with a switch to the nominal build, TO output limiting) were not compared with SPARTA countermeasures either. Their settings are research settings ([Code changes](Code-Changes.md)).

## Technique check record for the paths to block

- The technique numbers and names in explain.yaml were checked on 2026-11-18 against the SPARTA republication in MITRE D3FEND, and checked again on 2026-11-25 against the original at sparta.aerospace.org.
- The original title of [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/) (Denial) is "[DEPRECATED] Denial", last modified on 2026-08-06. explain.yaml and the SC1 scenario file still use [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/). No replacement technique has been chosen.
- The original title of [IA-0009.01](https://sparta.aerospace.org/technique/IA-0009/01/) ends with "(academia, international, etc.)". explain.yaml was also corrected to the original title.
- [REC-0008.04](https://sparta.aerospace.org/technique/REC-0008/04/) is only defined by name in explain.yaml. No path is mapped to it.
- The ATT&CK for ICS IDs mapped to the paths whose source is the attacker host are T0862 (Supply Chain Compromise), T0886 (Remote Services), T0855 (Unauthorized Command Message), T0864 (Transient Cyber Asset) and T0836 (Modify Parameter).

## Out of scope

The testbed does not cover the items below. State these limits when using it in research.

1. **Forgery within the same zone.** The DT&E cluster business network is one zone. The firewall passes traffic within the same zone without rule checks (`model/src/DtFirewallAcl.cc`). An attacker host → development file store connection is not blocked and leaves no drop log entry. These packets are recorded at the DT&E cluster boundary firewall observation point (`dj_fw.pcap`). Comparing file hashes (SHA-256) could detect it, but that comparison procedure does not exist yet.
2. **Abuse of allowed paths.** The firewall checks only addresses and ports. It cannot block an attack that a compromised trusted host carries out over an allowed connection. The four operations-path scenarios are this case, and they cover only satellite mission control (MCS) and flight dynamics (FDS). There are no scenarios that start at the development business server or facility SCADA.
3. **Content of releases and requests.** The eight business servers are placeholders. Whether releases and test requests are forged is not carried over the network. Verdicts are at the connection level ([Scenario guide](../../scenarios/README.md)).
4. **Link cryptography.** CryptoLib runs with the default security association (no authentication or encryption) ([`console/nos3_link.py`](../../console/nos3_link.py)). SDLS authentication and encryption are deferred to a separate design. Claims about cryptography are limited to the path claim 'only paths through CryptoLib are allowed'. The FEP ↔ satellite bus (OBC) leg is plaintext.
5. **Command replay.** Replay itself is not reproduced. Whether the satellite accepts replayed commands is not measured.
6. **Command allow list.** The COSMOS command relay accepts only NOOP, telemetry output on, resume and pause, and the commands of the mission operations scenario (star tracker power and use, attitude target and pointing mode, file downlink). The mission operations scenario commands change the satellite state, and the relay limits the range of their arguments. The four operations-path scenarios do not use commands that change the satellite state. The out-of-band management path, which accesses containers directly, is not subject to the firewall rules, the observation points or the command allow list.
7. **Space link attacks.** The only device that can send to the satellite is the ground-station antenna/RF. No scenario corresponds to SPARTA link attack techniques (e.g. [DE-0002.02](https://sparta.aerospace.org/technique/DE-0002/02/) Jam Link Signal). In the eavesdropping scenario, the packet records of the observation points stand in for a radio receiving position.
8. **Satellite internals in the network model.** The operations-path scenarios do not change code inside the satellite. No scenario corresponds to SPARTA lateral movement techniques (e.g. [LM-0002](https://sparta.aerospace.org/technique/LM-0002/) Exploit Lack of Bus Segregation). Code changes inside the satellite are covered by the flight software scenarios in a separate environment.
9. **Other sub-techniques of the same parent technique.** No scenario corresponds to [IA-0001.01](https://sparta.aerospace.org/technique/IA-0001/01/) (Software Dependencies & Development Tools), [IA-0001.03](https://sparta.aerospace.org/technique/IA-0001/03/) (Hardware Supply Chain), [IA-0007.01](https://sparta.aerospace.org/technique/IA-0007/01/) (Compromise On-Orbit Update) or [EX-0001.02](https://sparta.aerospace.org/technique/EX-0001/02/) (Bus Traffic Replay).
10. **Physical effects at the test facility.** The EGSE and the thermal vacuum chamber PLC are protocol emulators. The EGSE is not connected to a satellite under test and responds with values generated from formulas. The effect of changed test conditions is not measured. Modbus/TCP has no authentication, and equipment brought into the test site (transient cyber assets) is not in the model.
11. **Comparison with no controls applied.** The attacker host is in only one place, the DT&E cluster business network, and every attempt on the paths that start at this host ends blocked. Paths with other sources are checked only with flow probes. Comparison with a run without the controls (E4b) is planned work.
12. **Detection.** There is no means of detecting reconnaissance within the same zone. Intrusion detection (IDS) exists only as a plan (testbed plan §2). Information gathered outside the network (public sources, radio observation, contracts) does not appear in the network model.
13. **Mission phases.** P1–P4 are a proposal in design 05. The current run covers only one phase, pass operations.
14. **Measurements for the operations-path scenarios.** The observation items of the operations-path scenarios are behaviour confirmed from the code and the hands-on exercise documents. There are no values measured from run records and no completed judgment test records yet (as of 2026-12-02).

The limits of the flight software scenarios are in the description on each scenario page and in [Code changes](Code-Changes.md).

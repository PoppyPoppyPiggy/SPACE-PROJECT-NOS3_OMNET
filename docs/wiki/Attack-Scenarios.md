# Attack scenarios

[Wiki](Home.md) > Attack scenarios

This page arranges the attack scenarios of this testbed by tactic. Start from Reconnaissance and go through the columns in order. Scenarios are carried out with the attack already established, and the last step of each walkthrough is a value observed in operations.

| Reconnaissance | Resource development | Initial access | Execution | Defense evasion | Impact |
| --- | --- | --- | --- | --- | --- |
| [Command and telemetry eavesdropping](Command-Telemetry-Eavesdropping.md) | [ADCS module preparation](ADCS-Candidate-Preparation.md) | [Unplanned commanding](Unplanned-Commanding.md) | [Modify on-board values](Attitude-Spoofing.md) | [Telemetry output stop](Telemetry-Output-Stop.md) | [Pre-pass pointing setting change](Pointing-Setting-Change.md) |
| [Source design analysis](Source-Design-Analysis.md) | [Telemetry module preparation](Telemetry-Candidate-Preparation.md) | [Software supply chain](Software-Supply-Chain.md) | [Telemetry flooding](Telemetry-Flooding.md) | | [Data manipulation](Data-Manipulation.md) |
| [Software bus analysis](Data-Bus-Analysis.md) | | | [Malicious code](Malicious-Code.md) | | [Resource contention](Resource-Contention.md) |
| [Commanding details](Commanding-Details.md) | | | [PNT geofencing](PNT-Geofencing.md) | | |

- Columns = SPARTA tactics. Scenarios in the same row do not follow one another in one run.
- The 12 flight software scenarios were carried out as scenario 1 (attitude control) and scenario 2 (data delivery). The order within each scenario is in [Attack flow by scenario](Attack-Flow.md).
- Each scenario page has, in order, a one-line summary, path, description, resources and walkthrough. Operational observations and measured results are covered separately in [Impact assessment](Impact-Assessment.md).

## Environments

| Environment | How it is carried out | Scenarios |
| --- | --- | --- |
| Operations path | Carried out during one pass in the run environment of this repository. The positions used are the shells of satellite mission control (MCS) and flight dynamics (FDS) and the packet records at the observation points | Command and telemetry eavesdropping, Unplanned commanding, Telemetry output stop, Pre-pass pointing setting change |
| Flight software | Measured records from the NOS3 partial integration tests on the `research` branch | The remaining 12 |

- Operations path scenarios use only connections allowed in normal operations. They are carried out without changing the network twin's firewall policy.
- Flight software scenarios measure the effect of modified code on the premise that development and loading rights are held. The environment is described in [System architecture](System-Architecture.md#flight-software-test-environment).

## Compromise assumptions

Scenarios start from the premise that the attacker already holds one area. There are four premises; selecting an assumption in the console's Shell tab shows the seats and scenarios of that area.

| Compromise assumption | Premise | Scenarios | Identification |
| --- | --- | --- | --- |
| DT&E compromise (development organisation) | Holds rights in the development and release workspace | Source design analysis, Software bus analysis, Commanding details, ADCS module preparation, Telemetry module preparation, Software supply chain | Check point A |
| OT&E compromise (manufacturing and test organisation) | Holds a business server of the manufacturing and test (AIT) organisation or the test DMZ relay | No documented scenario | Check point A (AIT test input) |
| Mission operations compromise (operations organisation and ground station) | Holds an operations seat in mission operations | Command and telemetry eavesdropping, Unplanned commanding, Telemetry output stop, Pre-pass pointing setting change | Check point B, impact verdict |
| Satellite compromise (on-board software) | A module that differs from the approved baseline has been loaded into the flight software | Malicious code, PNT geofencing, Modify on-board values, Telemetry flooding, Data manipulation, Resource contention | Check point A (before loading), mission impact assessment |

- How the premise is obtained is not part of the scenarios.
- The connections from each area that the network policy blocks are listed in [Controls and limits](Controls-and-Limits.md).

## Scope

All scenarios target only the network twin and the simulated satellite (NOS3 · cFS · 42) of this testbed. They are not applied to real satellites, ground stations or organisation networks. The scenarios do not deal with whether security controls block them. The network twin's firewall policy is kept in [Controls and limits](Controls-and-Limits.md) as reference material.

## Related pages

- [Basic operations](Basic-Operations.md): operations steps and where to observe them in the console
- [System architecture](System-Architecture.md): command and telemetry paths, observation points, flight software test environment
- [Impact assessment](Impact-Assessment.md): operational observations by scenario, mission performance and operational requirements, measured records
- [IV&V view](IVV-View.md): operational observations and the sources of evidence, check points A and B
- [SPARTA and ATT&CK mapping](Technique-Mapping.md): technique mapping of the scenarios and index by technique
- [Code changes](Code-Changes.md): scope of the changes and verification structure of the flight software scenarios

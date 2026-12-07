# SPARTA and ATT&CK mapping

[Wiki](Home.md) > SPARTA and ATT&CK mapping

This page maps the 16 [attack scenarios](Attack-Scenarios.md) to SPARTA and MITRE ATT&CK techniques.

## Nature of the mapping

- SPARTA is a framework of attack tactics and techniques against space systems, written by The Aerospace Corporation (<https://sparta.aerospace.org/>).
- The mapping on this page is a semantic mapping, not an official mapping table published by SPARTA.
- The mapping is an analysis of the actions carried out. A technique number alone does not prove an account compromise or the success of the whole attack.
- Operations path scenarios start from the premise that the actor already holds the position from which the action is carried out. Techniques for gaining that position are not mapped.
- There is no official crosswalk between SPARTA and ATT&CK for ICS.

## Mapping by scenario

SPARTA technique numbers link to the SPARTA source pages. Numbers in the ATT&CK column are ATT&CK for ICS for the operations path scenarios and ATT&CK (Enterprise) for the flight software scenarios. The check point column gives A (release mismatch) and B (operational configuration mismatch) from the [IV&V view](IVV-View.md). Scenarios without a check point are marked '–'.

| Tactic | Scenario | Environment | SPARTA | ATT&CK | Check point |
| --- | --- | --- | --- | --- | --- |
| Reconnaissance | [Command and telemetry eavesdropping](Command-Telemetry-Eavesdropping.md) | Operations path | [REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/), [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/) | T0842 | – |
| Reconnaissance | [Source design analysis](Source-Design-Analysis.md) | Flight software | [REC-0001.01](https://sparta.aerospace.org/technique/REC-0001/01/) | – | – |
| Reconnaissance | [Software bus analysis](Data-Bus-Analysis.md) | Flight software | [REC-0001.04](https://sparta.aerospace.org/technique/REC-0001/04/) | – | – |
| Reconnaissance | [Commanding details](Commanding-Details.md) | Flight software | [REC-0003.02](https://sparta.aerospace.org/technique/REC-0003/02/) | – | – |
| Resource development | [ADCS module preparation](ADCS-Candidate-Preparation.md) | Flight software | [RD-0003.01](https://sparta.aerospace.org/technique/RD-0003/01/) | – | A |
| Resource development | [Telemetry module preparation](Telemetry-Candidate-Preparation.md) | Flight software | [RD-0003.01](https://sparta.aerospace.org/technique/RD-0003/01/) | – | A |
| Initial access | [Unplanned commanding](Unplanned-Commanding.md) | Operations path | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | T0855 | – |
| Initial access | [Software supply chain](Software-Supply-Chain.md) | Flight software | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | T1078, T1195.002 | A |
| Execution | [Modify on-board values](Attitude-Spoofing.md) | Flight software | [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/), [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/) | T1565.003 | A |
| Execution | [Telemetry flooding](Telemetry-Flooding.md) | Flight software | [EX-0013.01](https://sparta.aerospace.org/technique/EX-0013/01/) | – | A |
| Execution | [Malicious code](Malicious-Code.md) | Flight software | [EX-0010](https://sparta.aerospace.org/technique/EX-0010/) | – | A |
| Execution | [PNT geofencing](PNT-Geofencing.md) | Flight software | [EX-0002](https://sparta.aerospace.org/technique/EX-0002/) | – | A |
| Defense evasion | [Telemetry output stop](Telemetry-Output-Stop.md) | Operations path | [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/) | T0815 | – |
| Impact | [Pre-pass pointing setting change](Pointing-Setting-Change.md) | Operations path | [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/), [DE-0002](https://sparta.aerospace.org/technique/DE-0002/) | T0836 | B |
| Impact | [Data manipulation](Data-Manipulation.md) | Flight software | [IMP-0010](https://sparta.aerospace.org/technique/IMP-0010/) | – | A |
| Impact | [Resource contention](Resource-Contention.md) | Flight software | [IMP-0013](https://sparta.aerospace.org/technique/IMP-0013/) | – | A |

- No scenario maps to the SPARTA tactics Persistence, Lateral movement or Exfiltration.
- [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/) (Configuration Manipulation) is a technique added on 2026-08-06. Its source page has no description or countermeasures yet, so it was mapped by its name.
- The source page of [DE-0002](https://sparta.aerospace.org/technique/DE-0002/) (Disrupt or Deceive Downlink) includes the ground reception part of the telemetry chain in its scope. Pre-pass pointing setting change falls in this part.

## Index by technique

An index from SPARTA techniques to scenario pages. Technique numbers link to the SPARTA source pages, scenario names to the pages of this wiki.

| Tactic | Technique | Name | Scenario |
| --- | --- | --- | --- |
| Reconnaissance | [REC-0003.02](https://sparta.aerospace.org/technique/REC-0003/02/) | Gather Spacecraft Communications Information: Commanding Details | [Commanding details](Commanding-Details.md) |
| Reconnaissance | [REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/) | Eavesdropping: Uplink Intercept Eavesdropping | [Command and telemetry eavesdropping](Command-Telemetry-Eavesdropping.md) |
| Reconnaissance | [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/) | Eavesdropping: Downlink Intercept | [Command and telemetry eavesdropping](Command-Telemetry-Eavesdropping.md) |
| Initial access | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | Compromise Supply Chain: Software Supply Chain | [Software supply chain](Software-Supply-Chain.md) |
| Initial access | [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/) | Compromise Ground System: Malicious Commanding via Valid GS | [Unplanned commanding](Unplanned-Commanding.md) |
| Execution | [EX-0002](https://sparta.aerospace.org/technique/EX-0002/) | Position, Navigation, and Timing (PNT) Geofencing | [PNT geofencing](PNT-Geofencing.md) |
| Execution | [EX-0010](https://sparta.aerospace.org/technique/EX-0010/) | Malicious Code | [Malicious code](Malicious-Code.md) |
| Execution | [EX-0013.01](https://sparta.aerospace.org/technique/EX-0013/01/) | Flooding: Valid Commands | [Telemetry flooding](Telemetry-Flooding.md) |
| Execution | [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/) | Modify On-Board Values: Attitude Determination & Control Subsystem | [Modify on-board values](Attitude-Spoofing.md) |
| Defense evasion | [DE-0002](https://sparta.aerospace.org/technique/DE-0002/) | Disrupt or Deceive Downlink | [Pre-pass pointing setting change](Pointing-Setting-Change.md) |
| Defense evasion | [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/) | Disrupt or Deceive Downlink: Inhibit Spacecraft Functionality | [Telemetry output stop](Telemetry-Output-Stop.md) |
| Impact | [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/) | Configuration Manipulation | [Pre-pass pointing setting change](Pointing-Setting-Change.md) |
| Impact | [IMP-0010](https://sparta.aerospace.org/technique/IMP-0010/) | Data Manipulation | [Data manipulation](Data-Manipulation.md) |
| Impact | [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/) | Software, Firmware, or Programmable Logic Manipulation | [Modify on-board values](Attitude-Spoofing.md) |
| Impact | [IMP-0013](https://sparta.aerospace.org/technique/IMP-0013/) | Resource Exhaustion or Contention | [Resource contention](Resource-Contention.md) |

- Malicious code ([EX-0010](https://sparta.aerospace.org/technique/EX-0010/)) is the step in scenario 1 where the modified code activates at science-mode entry. In scenario 2 the activation is the ground-station elevation condition, so it is mapped to PNT geofencing (EX-0002), as in Table 2 of the paper.
- The techniques mapped to the network model's firewall policy are in the table in [Controls and limits](Controls-and-Limits.md#19-paths-to-block). Those paths are not targets of the scenarios.

## Mapping by step for the flight software scenarios

### MITRE ATT&CK

| Step | ID | Status |
|---|---|---|
| A0 development and release rights | [T1078](https://attack.mitre.org/techniques/T1078/) | Premise that valid rights are held. No procedure for obtaining them was run |
| A1 release candidate change | [T1195.002](https://attack.mitre.org/techniques/T1195/002/) | Model of a supply-chain software change |
| A4 attitude computation bias | [T1565.003](https://attack.mitre.org/techniques/T1565/003/) | Analytical mapping to runtime data manipulation. What was actually observed is tampering with the internal attitude computation |
| Injection on the sensor transmission line | T1565.002 | Excluded from this implementation and these results |
| T3 burst resource contention | T1498 | Excluded from the network DoS mapping because radio bandwidth exhaustion was not measured |

### SPARTA

| Step | ID | Status |
|---|---|---|
| A1 release model for a modified candidate | [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) | Software Supply Chain |
| A1/A4 modified code execution | [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/) | Software, Firmware, or Programmable Logic Manipulation |
| A4 attitude data integrity | [IMP-0010](https://sparta.aerospace.org/technique/IMP-0010/) | Data Manipulation · secondary classification for the change to the processed attitude value |
| T3 resource contention | [IMP-0013](https://sparta.aerospace.org/technique/IMP-0013/) | Resource Exhaustion or Contention · analytical mapping of SB/output contention |
| Conditional execution of on-board code | [EX-0010](https://sparta.aerospace.org/technique/EX-0010/) | Malicious Code · runs under the science mode or NAV condition |
| Control attitude value bias | [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/) | Modify On-Board Values: ADCS · the attitude value is changed inside the on-board software; not Spoofing: Sensor Data of an external sensor signal |
| Position-based burst trigger | [EX-0002](https://sparta.aerospace.org/technique/EX-0002/) | PNT Geofencing · the condition is tested with controlled NAV input |
| HK message burst | [EX-0013.01](https://sparta.aerospace.org/technique/EX-0013/01/) | Flooding: Valid Commands · mapped to an excess of valid-format internal bus/HK messages |

### Attack path

```text
ADCS: development access premise → module source change → build → on-board load → science mode on
      → attitude input changed → actual attitude departs → residual detected → switch to approved baseline → converges
TM:   pre-loaded premise → NAV received → elevation condition met → SB load command
      → HK burst → resource contention with CF file → reception gaps → TO limit → residual loss measured
```

- In these results, loading means start-up loading in a partial test. There is no evidence that it followed an earlier integrated uplink within the same run.
- Mapped to [EX-0013.01](https://sparta.aerospace.org/technique/EX-0013/01/), but the load method differs. TRIGGER sends the start command once, and ATTACK then generates the HK messages repeatedly. It was not a test in which telecommands were sent repeatedly from the ground.
- [EX-0012.08](https://sparta.aerospace.org/technique/EX-0012/08/) changes attitude determination and control values inside the on-board software. It was first mapped to [EX-0014.03](https://sparta.aerospace.org/technique/EX-0014/03/) (Spoofing: Sensor Data), but no sensor signal is spoofed from outside, so it is EX-0012.08 as in Table 2 of the paper. The change is described in [Modify on-board values](Attitude-Spoofing.md).

## ATT&CK for ICS numbers

The numbers mapped to the operations path scenarios. The names were checked against the source on 2026-12-02.

| Number | Name | Scenario where used |
| --- | --- | --- |
| T0842 | Network Sniffing | Command and telemetry eavesdropping |
| T0855 | Unauthorized Command Message | Unplanned commanding |
| T0815 | Denial of View | Telemetry output stop |
| T0836 | Modify Parameter | Pre-pass pointing setting change |

The T0855 URL now redirects to T1692.001 (Unauthorized Message: Command Message) (checked 2026-11-25).

## Record of checks

- The techniques of the operations path scenarios were checked against the source on sparta.aerospace.org on 2026-12-02: [REC-0005.01](https://sparta.aerospace.org/technique/REC-0005/01/), [REC-0005.02](https://sparta.aerospace.org/technique/REC-0005/02/), [IA-0007.02](https://sparta.aerospace.org/technique/IA-0007/02/), [DE-0002](https://sparta.aerospace.org/technique/DE-0002/), [DE-0002.03](https://sparta.aerospace.org/technique/DE-0002/03/), [IMP-0009](https://sparta.aerospace.org/technique/IMP-0009/).
- sparta.aerospace.org does not send its intermediate certificate, so TLS verification fails. The pages were read with the intermediate certificate published by DigiCert (DigiCert EV RSA CA G2) added and verification turned on (2026-11-25, 2026-12-02).
- The earlier techniques of the Impact tactic, [IMP-0001](https://sparta.aerospace.org/technique/IMP-0001/)–[IMP-0006](https://sparta.aerospace.org/technique/IMP-0006/), have all been retired; the new techniques are [IMP-0007](https://sparta.aerospace.org/technique/IMP-0007/)–[IMP-0014](https://sparta.aerospace.org/technique/IMP-0014/). [IMP-0007](https://sparta.aerospace.org/technique/IMP-0007/)–[IMP-0011](https://sparta.aerospace.org/technique/IMP-0011/) were added on 2026-08-06, and their risk score on the source is 'Under Review' (checked 2026-12-02).
- The source URLs of sub-techniques (techniques with a dot in the number) take the form `/technique/IA-0001/02/`. The form `/technique/IA-0001.02/` leads to a SPARTA error page. The console's SPARTA technique links and the source URLs in this wiki use the first form.
- The techniques of the flight software scenarios were checked on 2026-12-01. The names of [IA-0001.02](https://sparta.aerospace.org/technique/IA-0001/02/) and [IMP-0012](https://sparta.aerospace.org/technique/IMP-0012/) were compared with the official search index, and the names and scope of [IMP-0010](https://sparta.aerospace.org/technique/IMP-0010/) and [IMP-0013](https://sparta.aerospace.org/technique/IMP-0013/) with the official Impact list and the v4.0 change log. This is not a full check of every technique detail page.
- References: [SPARTA technique list](https://sparta.aerospace.org/), [risk score list](https://sparta.aerospace.org/notional-risk-scores)

## Other testbeds that use SPARTA

Cited from the related-work survey.

- Kim and Ryou, IEEE Access 2026 (DOI 10.1109/ACCESS.2026.3707097). A 3-node emulation built with cFS and OpenC3 COSMOS. It defines 4 boundary TTPs leading from the IT ground domain (ATT&CK) to the space domain (SPARTA). It has no organisation networks, zones, firewalls or links that connect according to the orbit.
- Collins et al., Merge/Space, SpaceSec 2024 (DOI 10.14722/spacesec.2024.23074). A network emulation that connects and cuts links according to orbital events. It tested DoS (SPARTA [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/)), scanning and exfiltration. It has no real flight or ground software and no CCSDS.
- This testbed combines the zones and conduits of three organisations, an S-band link that connects according to the orbit, and real flight and ground software.

## Notes on citing

- Give the repository, the commit and the check date.
- Give a check date with SPARTA numbers. SPARTA revises or retires techniques (e.g. [IMP-0003](https://sparta.aerospace.org/technique/IMP-0003/)).
- State that the SPARTA and ATT&CK for ICS mappings are semantic mappings.

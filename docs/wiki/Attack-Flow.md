# Attack flow by scenario

*Sets out the actions, conditions and assets of the two flight software scenarios as one Attack Flow per scenario, and marks the positions of check point A and the OT&E mission impact assessment and the impact indicators.*

[Wiki](Home.md) > [Attack scenarios](Attack-Scenarios.md) > Attack flow by scenario

## Description

The 12 flight software scenario pages were carried out as two scenarios, divided by mission task. Scenario 1 targets attitude control and scenario 2 targets data delivery. The two scenarios differ in modified module, trigger condition and impact indicator and were carried out separately, so there is also one flow per scenario. This page sets out the two flows in the [Attack Flow](https://center-for-threat-informed-defense.github.io/attack-flow/) (MITRE CTID) format. The actions are the same as the scenario pages of this wiki, and the tactic and technique numbers are SPARTA's ([SPARTA and ATT&CK mapping](Technique-Mapping.md)).

| Item | Scenario 1: attitude control | Scenario 2: data delivery |
| --- | --- | --- |
| Modified module | ADCS module that differs from the approved baseline | Load module and trigger not in the approved baseline |
| Trigger condition | Spacecraft in science mode | Ground-station elevation of 8° or higher |
| Impaired asset | Attitude value used for control | Software bus (SB) · telemetry output (TO) |
| Impact indicator | Attitude error | File reception |
| Operational requirement | 5° or less | Reception under normal conditions |
| Measured record | Last-60 s mean 30.8° and 30.0° at a 30° bias | Mean 16.2 % at about 1,000 msg/s (100 % under normal conditions) |
| Actions | 6 | 8 |

[Software supply chain](Software-Supply-Chain.md) and [Malicious code](Malicious-Code.md) are in both flows. The console's Scenario tab reads the same builder files and shows the flow of the selected scenario.

## Scenario 1: attitude control

![Attack Flow of Scenario 1: attitude control](attack-flow/scenario-1-attitude-control.png) (Korean labels)

| Order | Tactic | Action | SPARTA |
| --- | --- | --- | --- |
| 1 | Reconnaissance (ST0001) | [Source design analysis](Source-Design-Analysis.md) | – |
| 2 | Resource development (ST0002) | [ADCS module preparation](ADCS-Candidate-Preparation.md) | – |
| 3 | Initial access (ST0003) | [Software supply chain](Software-Supply-Chain.md) | IA-0001.02 |
| 4 | Execution (ST0004) | [Malicious code](Malicious-Code.md) | EX-0010 |
| 5 | Execution (ST0004) | [Attitude spoofing](Attitude-Spoofing.md) | EX-0014.03 |
| 6 | Impact (ST0009) | [Data manipulation](Data-Manipulation.md) | IMP-0010 |

- The condition 'Modified module loaded without comparison against the approved baseline' sits between Software supply chain and Malicious code. Check point A identifies this condition at the handover point.
- The trigger condition 'Spacecraft in science mode' sits between Malicious code and Attitude spoofing.
- The condition 'Attitude error above 5°' is at the end of the flow. The mission impact assessment (OT&E) compares the attitude error with the operational requirement (5° or less).

## Scenario 2: data delivery

![Attack Flow of Scenario 2: data delivery](attack-flow/scenario-2-data-delivery.png) (Korean labels)

| Order | Tactic | Action | SPARTA |
| --- | --- | --- | --- |
| 1 | Reconnaissance (ST0001) | [Software bus analysis](Data-Bus-Analysis.md) | – |
| 2 | Reconnaissance (ST0001) | [Commanding details](Commanding-Details.md) | REC-0003.02 |
| 3 | Resource development (ST0002) | [Telemetry module preparation](Telemetry-Candidate-Preparation.md) | – |
| 4 | Initial access (ST0003) | [Software supply chain](Software-Supply-Chain.md) | IA-0001.02 |
| 5 | Execution (ST0004) | [Malicious code](Malicious-Code.md) | EX-0010 |
| 6 | Execution (ST0004) | [PNT geofencing](PNT-Geofencing.md) | EX-0002 |
| 7 | Execution (ST0004) | [Telemetry flooding](Telemetry-Flooding.md) | EX-0013.01 |
| 8 | Impact (ST0009) | [Resource contention](Resource-Contention.md) | IMP-0013 |

- The condition 'Modified module loaded without comparison against the approved baseline' sits between Software supply chain and Malicious code. Check point A identifies this condition at the handover point.
- The trigger condition 'Ground-station elevation of 8° or higher' sits between PNT geofencing and Telemetry flooding.
- The condition 'File reception 16.2 % on average' is at the end of the flow. The mission impact assessment (OT&E) compares the file reception with the operational requirement (reception under normal conditions).

## Composition

| Box | Scenario 1 | Scenario 2 | Content |
| --- | --- | --- | --- |
| Action | 6 | 8 | Each scenario page is one action. The tactic (ST number) and technique number are SPARTA's |
| Condition | 3 | 3 | Loading of a module that differs from the approved baseline, the trigger condition, and the state in which the impact indicator is outside the operational requirement |
| Asset | 3 | 3 | Release, flight software (cFS), and the attitude value used for control (scenario 1) or the software bus (SB) · telemetry output (TO) (scenario 2) |
| Comparison and assessment (detection) | 2 | 2 | Check point A · release mismatch (DT&E), mission impact assessment (OT&E) |

Each action is followed by a condition for the state that the action produces. The two flows have the same structure from reconnaissance to loading on board and differ in trigger condition, impaired asset and impact indicator.

## Resources

- Builder files: [scenario-1-attitude-control.afb](attack-flow/scenario-1-attitude-control.afb), [scenario-2-data-delivery.afb](attack-flow/scenario-2-data-delivery.afb). Open them in the [Attack Flow Builder](https://center-for-threat-informed-defense.github.io/attack-flow/ui/) with File › Open File.
- STIX bundles: [scenario-1-attitude-control.stix.json](attack-flow/scenario-1-attitude-control.stix.json), [scenario-2-data-delivery.stix.json](attack-flow/scenario-2-data-delivery.stix.json). Attack Flow STIX 2.1 bundles exported with the builder's File › Export STIX File (Korean labels).
- Images: scenario 1 [light background](attack-flow/scenario-1-attitude-control.png) (Korean labels), [dark background](attack-flow/scenario-1-attitude-control-dark.png) (Korean labels). Scenario 2 [light background](attack-flow/scenario-2-data-delivery.png) (Korean labels), [dark background](attack-flow/scenario-2-data-delivery-dark.png) (Korean labels). Exported with the builder's File › Save as Image.
- Generator script: [`tools/attack_flow/scenario_flows.py`](../../tools/attack_flow/scenario_flows.py). It reads each action's name and description from the title and one-line summary of the scenario page and writes the two builder files.

## Editing

1. Open the scenario's `.afb` in the builder, edit it and save it with File › Save.
2. Put the saved file in `docs/wiki/attack-flow/` under the same name. When the console is refreshed, the Scenario tab reads the edited file.
3. Export the images and STIX bundles again from the builder's menu.

Running the generator script again overwrites the edits made in the builder.

## Limitations

- The two flows correspond to the measured records of separate NOS3 tests. They are not a record of the two scenarios carried out one after the other in one run.
- SPARTA numbers are written as text in the builder's tactic and technique fields. They are not linked to the ATT&CK list that the builder provides.
- Check point A and the mission impact assessment are detection boxes in the builder. They are not core objects of the Attack Flow language (action, condition, operator, asset) and are exported to the STIX bundles as `x-detection`.

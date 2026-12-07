# IV&V view

[Wiki](Home.md) > [Impact assessment](Impact-Assessment.md) > IV&V view

This page sets out how to read the [Attack scenarios](Attack-Scenarios.md) from the independent verification and validation (IV&V) point of view. Verification evaluates whether a product meets the stated criteria, and validation whether it is fit for the mission under the intended operating conditions, both on evidence independent of the development organisation. The 'IV&V view' tables on the scenario pages follow the operational observation, check points and evidence classification on this page.

## Operational observation

The operational (OT&E) flow consists of the pre-pass check, commands and satellite reports during the pass, and the post-pass verdict. The impact of a scenario is observed through the values the operator obtains in this flow.

| Operational stage | Values the operator obtains | Source of the value | Where in the console |
| --- | --- | --- | --- |
| Pre-pass check | Configuration read from the equipment, approved mission profile | Ground observation | B · Operational configuration mismatch (OT&E) on the Scenarios tab |
| During the pass | Ground send times, frames sent and received at the ground-station antenna/RF, antenna pointing error | Ground observation | NOS3 tab, sky map on the Satellite tab |
| During the pass | Command counters, operating mode, status telemetry | Satellite report | Latest telemetry values on the Satellite tab |
| After the pass | Satellite receive times, on-board processing records, true attitude | Simulator internal record | 2. Impact verdict (analyst view) on the Scenarios tab |

- The 'Operational observation (OT&E)' rows in [Impact by scenario](Impact-By-Scenario.md) list only the values the operator obtains before and during the pass.
- The antenna pointing error is carried in the antenna control unit (ACU) response and collected at a ground observation point, but the value is computed by the ground-station antenna model of the network model.
- Scenarios whose operational observation is 'None' are not identified through ground observation and satellite reports during the pass. In that case, the means of identification are the comparison at the check points and the simulator internal records afterwards.

## Sources of evidence

| Source | Content | When used |
| --- | --- | --- |
| Ground observation | Records the operator obtains before and during the pass. This wiki also classifies observation point packet records, configuration read from the equipment and files received on the ground as ground observation | Before the pass, during the pass |
| Satellite report | Telemetry and on-board application event records that reached the ground within the pass | During the pass |
| Simulator internal record | Device state and dynamics records. The console labels them 'Simulator' | Post-hoc cause analysis |

This classification separates what the operator could know at the time from what was established afterwards.

## Check points

The approved baseline and what is actually used are compared at two points. B corresponds to validation in operational test and evaluation (OT&E) and is performed in the pre-pass check of the operational flow. A corresponds to verification in developmental test and evaluation (DT&E). This wiki does not carry out the DT&E stages; it describes them in [System architecture](System-Architecture.md#dte-stages).

| Item | A · Release mismatch (DT&E) | B · Operational configuration mismatch (OT&E) |
| --- | --- | --- |
| IV&V question | Verification: is the accepted build the build approved in test? | Validation: can the mission state be checked in time with the applied configuration? |
| Risk | The handed-over build differs from the build that passed the test | The configuration applied before the pass differs from the approved mission profile |
| Approved baseline | Identifier and hash of the test-approved release | Approved mission profile |
| What is actually used | The accepted and integrated build | Applied configuration read from the control and radio equipment |
| Where compared | Approval of the release in DT&E, operational acceptance in mission operations | Pre-pass check in OT&E |
| Evidence for the impact verdict | On-board processing records and satellite reports of that build | Ground send and receive times, state reported by the satellite and its generation time |

## Test flow

1. **Set the baseline.** Before the test, record the identifier and hash of the approved release, the approved mission profile, the allowed pass, the expected on-board state and the judgment deadline. Use approval records kept separately from the test item as the baseline.
2. **Compare.** Compare the approved baseline with what is actually used at A and B.
3. **Match records.** After aligning the test identifier and the pass, match ground send, on-board processing, satellite report and ground receipt by command identifier and time.
4. **Verdict.** Give the mismatch verdict and the impact verdict separately.

## Verdicts

- **Mismatch verdict.** Based on the comparison result. The outcome is 'match', 'mismatch' or 'not checked'.
- **Impact verdict.** Made by comparison with the baseline test that uses the approved baseline unchanged. If there is evidence of departure from the mission criteria, the verdict is 'impact confirmed'; if sufficient observation shows no difference, 'no difference in observed range'; if the matched records are insufficient, 'verdict withheld'.
- **Mission performance.** The judgment tests of the mission operations scenario (T-0120, T-0121) compare the indicators of the attitude control and data delivery tasks with the operational requirements. If the baseline test meets the requirements and the comparison test does not, the verdict is 'impact confirmed'. If the baseline test did not meet the requirements, the verdict is 'verdict withheld'. The indicators and requirements are in [Basic operations](Basic-Operations.md#mission-performance-and-operational-requirements).
- Even when a mismatch is confirmed, impact is judged on separate evidence. The absence of a response during the pass alone is not grounds for judging that the satellite state changed or that an attack occurred.

## Operational observation and check points by scenario

| Tactic | Scenario | Operational observation (OT&E) | Check point | Evidence for the impact verdict |
| --- | --- | --- | --- | --- |
| Reconnaissance | [Command and telemetry eavesdropping](Command-Telemetry-Eavesdropping.md) | None. Collection sends no packets, and ground observation and satellite reports do not change. | – | None. Collection leaves no trace in operational records. |
| Reconnaissance | [Source design analysis](Source-Design-Analysis.md) | None. Analysis of local source code is not observed during operations. | – | None. Analysis of local source code leaves no trace in test records. |
| Reconnaissance | [Software bus analysis](Data-Bus-Analysis.md) | None. Analysis of local source code is not observed during operations. | – | None. Analysis of local source code leaves no trace in test records. |
| Reconnaissance | [Commanding details](Commanding-Details.md) | None. Analysis of local source code is not observed during operations. | – | None. Analysis of local source code leaves no trace in test records. |
| Resource development | [ADCS module preparation](ADCS-Candidate-Preparation.md) | None. Building the candidate module is not observed during operations. | A | This step has no mission impact. Impact is judged in Modify on-board values and Data manipulation. |
| Resource development | [Telemetry module preparation](Telemetry-Candidate-Preparation.md) | None. Building the candidate module is not observed during operations. | A | This step has no mission impact. Impact is judged in Telemetry flooding and Resource contention. |
| Initial access | [Unplanned commanding](Unplanned-Commanding.md) | Observed during the pass through the per-command progress on the NOS3 tab (ground observation) and the command counter of the target app (satellite report). Format and path are the same as the operator's commands, so it is identified only by comparison with the command schedule. | – | Ground send records and records at the ground-station antenna/RF observation point (ground observation), change in the command counter (satellite report), satellite receive time (simulator internal record). |
| Initial access | [Software supply chain](Software-Supply-Chain.md) | The loading in this measurement was a test placement and did not go through the operational path. In an integrated uplink, the CFDP report and the hash of the received file are ground observations. | A | Hashes of the sent and received files and the CFDP report (ground observation), process maps (simulator internal record). |
| Execution | [Modify on-board values](Attitude-Spoofing.md) | The monitoring app's alarm is the evidence the satellite reports. The true attitude error is computed only from simulator internal records, and the operator cannot check it during the pass. | A | True attitude error (simulator internal record). The monitoring app's alarm is the evidence the satellite reports. |
| Execution | [Telemetry flooding](Telemetry-Flooding.md) | File reception drop (ground observation). The receive path in the test was local UDP inside the container and did not go through the space link. | A | File reception (ground observation), TO limiting records (simulator internal record). |
| Execution | [Malicious code](Malicious-Code.md) | None. The load records and trigger records are simulator internal records. | A | Load records and trigger records (simulator internal record). |
| Execution | [PNT geofencing](PNT-Geofencing.md) | None. The NAV input and trigger records are simulator internal records. The activation condition is a ground-station elevation of 8° or more, so the load starts within the pass. | A | NAV input and trigger records (simulator internal record). |
| Defense evasion | [Telemetry output stop](Telemetry-Output-Stop.md) | During the pass, frames received at the ground station and telemetry received at COSMOS do not increase (ground observation). Because no satellite reports arrive, the operator cannot tell an output pause from a space link loss or a satellite anomaly. | – | Ground send records and frame counts at the ground-station antenna/RF observation point (ground observation). Satellite receive times and on-board processing records are simulator internal records and can only be checked afterwards. |
| Impact | [Pre-pass pointing setting change](Pointing-Setting-Change.md) | In the pre-pass check, the verdict at B shows mismatch (ground observation). Without the check, it is observed during the pass as antenna pointing error and frames not received. | B | Configuration read from the equipment, antenna pointing error, number of frames received at the ground station (ground observation). Whether the satellite received is a simulator internal record. |
| Impact | [Data manipulation](Data-Manipulation.md) | None. The true attitude error on which the verdict is based is a simulator internal record. | A | True attitude error (simulator internal record). Bias 5°, 15° and 30° are all impact confirmed. |
| Impact | [Resource contention](Resource-Contention.md) | File reception (ground observation). | A | File reception (ground observation). Impact confirmed at about 1,000 msg/s; no difference in observed range at about 50 and 200 msg/s. |

- The four operations-path scenarios are carried out over connections allowed for normal operations. In the network packet records they cannot be distinguished from normal operations.
- Unplanned commanding and telemetry output stop do not change the release or the pre-pass configuration. They are found in the impact verdict, which compares the commands sent during the pass with the approved command schedule.
- The pre-pass pointing setting change is identified at B. If the pre-pass check is not performed, it is observed only as frames not received during the pass, which is the same observation as for telemetry output stop.
- The flight software scenarios fall under A. They measured the impact when a release mismatch is not identified at the handover point and is loaded on board.
- A and B compare whether products and configurations are identical. The reconnaissance scenarios have nothing to compare.

## Verdicts for the applied cases

These are the two flight software scenarios with measured values. They cover the case where a release mismatch is not identified at the handover point (A) and reaches on-board loading.

| Scenario | Attack level | Mismatch verdict (A) | Impact verdict | Evidence for the impact verdict |
| --- | --- | --- | --- | --- |
| [Modify on-board values](Attitude-Spoofing.md) | Bias 5°, 15°, 30° | Hash mismatch | Impact confirmed | Last-60 s mean attitude error 5.2–30.8° (simulator internal record) |
| [Telemetry flooding](Telemetry-Flooding.md) | About 50 and 200 msg/s | Hash mismatch | No difference in observed range | File reception 100% (ground observation) |
| [Telemetry flooding](Telemetry-Flooding.md) | About 1,000 msg/s | Hash mismatch | Impact confirmed | File reception 26.7% and 5.7% (ground observation) |

- The two attack modules use only messages in the normal format, so format checks do not distinguish them. The nominal build and the candidate are separately built modules, so their hashes differ.
- There are conditions in which a mismatch exists but no impact is observed. An observation of no impact is not used as evidence that there was no verification failure.
- Attitude error is computed only from simulator internal records. Making the same judgment during operations requires evidence the satellite reports, such as the monitoring app's alarm.
- Measured values per condition are in [Data manipulation](Data-Manipulation.md) and [Resource contention](Resource-Contention.md).
- There are no verdict records for the operations-path scenarios yet, because there are no completed run records of the judgment tests (T-0116, T-0117, T-0120, T-0121) (as of 2026-12-03).

## The console's Scenarios tab and implementation scope

- The two cards in '1. Mismatch verdict' on the Scenarios tab are A · Release mismatch (DT&E) and B · Operational configuration mismatch (OT&E). Each card shows the risk, the comparison (a table of the values read) and the evidence. '2. Impact verdict' matches ground send, satellite receipt, on-board processing, satellite report and ground receipt for each command, and shows the source of evidence in each cell.
- B reads one item, the pointing azimuth error, from the flight dynamics (FDS) configuration and compares it with the approved mission profile in the operations DB. If there is no profile record, the verdict is not checked.
- A compares the hashes recorded in the business DBs. It compares the build server and the AIT test input against the hash of the approved baseline, and operational acceptance against the hash in the development organisation's release list. Because the business servers are placeholders, the files themselves are not compared.
- Two pairs of judgment tests are defined, each a baseline test and a comparison test (pointing azimuth error +3.0°). T-0116 and T-0117 are a NOOP command schedule; T-0120 and T-0121 are the mission operations scenario (attitude task, file downlink). The judgment test runner reads the equipment configuration without going through the network model.
- The mission operations scenario tests show mission performance in '2. Impact verdict' on the Scenarios tab. Attitude error is computed from simulator internal records (the attitude record of 42), so it is judged only from the analyst view; file reception is computed from ground observation (file data that reached COSMOS).
- The hashes and measured values of the flight software scenarios come from standalone NOS3 runs (`results/`). They are not linked to the console's verdicts.

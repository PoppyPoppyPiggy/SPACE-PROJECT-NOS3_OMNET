# Impact assessment

*Assesses the changes in mission operations when an attack scenario succeeds, through operational observation and mission performance.*

[Wiki](Home.md) > Impact assessment

The [Attack scenarios](Attack-Scenarios.md) pages cover only the procedures. Their results are assessed separately in this group. The assessment items are the change in the values the operator obtains (operational observation) and the result of comparing mission performance with the operational requirements. The assessment follows the [Test flow](IVV-View.md#test-flow).

## Assessment items

| Item | Description | Page |
| --- | --- | --- |
| Operational observation | Change in the values the operator obtains in the pre-pass check, in commands and satellite reports during the pass, and in the post-pass verdict | [Impact by scenario](Impact-By-Scenario.md) |
| Mission performance | Result of comparing attitude error and file reception with the operational requirements | [Mission performance and operational requirements](Basic-Operations.md#mission-performance-and-operational-requirements) |
| Evidence | Sources of values, check points A and B, verdicts | [IV&V view](IVV-View.md) |

## Observation of the operations-path scenarios

How the operations-path scenarios are observed in the operational (OT&E) flow. The operational stages are in [Basic operations](Basic-Operations.md#operations-steps).

| Tactic | Scenario | Operational observation (OT&E) |
| --- | --- | --- |
| Reconnaissance | [Command and telemetry eavesdropping](Command-Telemetry-Eavesdropping.md) | None. Collection sends no packets, and ground observation and satellite reports do not change. |
| Initial access | [Unplanned commanding](Unplanned-Commanding.md) | Observed during the pass through the per-command progress on the NOS3 tab (ground observation) and the command counter of the target app (satellite report). Format and path are the same as the operator's commands, so it is identified only by comparison with the command schedule. |
| Defense evasion | [Telemetry output stop](Telemetry-Output-Stop.md) | During the pass, frames received at the ground station and telemetry received at COSMOS do not increase (ground observation). Because no satellite reports arrive, the operator cannot tell an output pause from a space link loss or a satellite anomaly. |
| Impact | [Pre-pass pointing setting change](Pointing-Setting-Change.md) | In the pre-pass check, the verdict at B shows mismatch (ground observation). Without the check, it is observed during the pass as antenna pointing error and frames not received. |

- Only the pre-pass pointing setting change is identified before the pass. The others are either observed through ground observation and satellite reports during the pass, or not observed.
- The observation items of the operations-path scenarios are behaviour confirmed from the code and the hands-on exercise documents. As of 2026-12-02, there are no values measured from run records.
- Check points and evidence per scenario are in [Impact by scenario](Impact-By-Scenario.md).

## Measured records

The flight software scenarios are records measured in the NOS3 partial integration test on the `research` branch, not observations from this run. The result tables are in [Data manipulation](Data-Manipulation.md) and [Resource contention](Resource-Contention.md). The console shows the per-condition values of the scenarios that have measured values under the corresponding scenario in [Impact by scenario](Impact-By-Scenario.md).

## Related pages

- [Attack scenarios](Attack-Scenarios.md): index by tactic and the scenario procedures
- [Basic operations](Basic-Operations.md#judgment-tests): running the judgment tests
- [IV&V view](IVV-View.md): operational observation and sources of evidence, check points A and B, verdicts

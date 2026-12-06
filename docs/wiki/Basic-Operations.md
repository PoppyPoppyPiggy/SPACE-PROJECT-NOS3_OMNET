# Basic operations

[Wiki](Home.md) > Basic operations

This page sets out the steps of one pass and where in the console to check the values of each step. The [attack scenarios](Attack-Scenarios.md) intervene in an operation running through these steps, and their impact is observed in the same places.

## Operations steps

The operator moves the pass through its steps. The actor in a scenario does not move the steps forward.

| Step | Content | Where to observe in the console |
| --- | --- | --- |
| 1. Pre-pass check | Check the time and maximum elevation of the next pass. Compare the approved mission profile with the configuration read from the equipment | Current position on the Satellite tab, pass strip, B · operational configuration mismatch (OT&E) on the Scenarios tab |
| 2. Acquisition of signal (AOS) | When the satellite rises above the 5° mask angle, the space link comes up. Telemetry output is turned on at elevations of 8° or more | Ground station sky map on the Satellite tab, downlink path on the NOS3 tab |
| 3. Command sending | Send the planned commands over the in-band command path | Operator seat on the Shell tab, progress by command on the NOS3 tab |
| 4. Satellite report check | Check from telemetry whether the commands were processed and what state the satellite is in | Latest telemetry and trend by pass on the Satellite tab |
| 5. Loss of signal (LOS) | The pass ends. No commands or telemetry are delivered until the next pass | Pass strip |
| 6. Operations evaluation | Give separate verdicts on mismatch and impact | 1. Mismatch verdict and 2. Impact verdict on the Scenarios tab |

## Preparing a run

1. Bring up the network and the containers, and run the simulation with ▶▶ in Qtenv. The procedure is in [`live_ot/README.md`](../../live_ot/README.md).
2. Start the web console.

```bash
./console/run.sh
```

- While the simulation is halted, no packets are delivered. The orbit time keeps advancing with real time.
- When you first press ▶▶ in a new run, a pass starts after about 90 s. This pass lasts about 10 minutes, with a maximum elevation of 64°.
- In a pass whose maximum elevation does not exceed 8°, telemetry output is not turned on.

## In-band command path

Operator commands are delivered in the following order. Telemetry is delivered in the opposite direction, from the satellite to COSMOS.

```text
Satellite mission control (MCS) → COSMOS command relay → COSMOS → CryptoLib → Ground station antenna and RF
  ⟿ Space link ⟿ Satellite communication payload → NOS3 satellite radio (radio-sim) → cFS
```

- The COSMOS command relay accepts only commands on its allow list. The allow list is NOOP, telemetry output on, resume and pause, and the commands of the mission operations scenario (star tracker power and use, attitude target and pointing mode, file downlink). Any other command gets the reply `rejected`.
- Flight dynamics (FDS) computes the satellite direction every second and sends the pointing angles to the antenna control unit (ACU). The larger the pointing error, the lower the gain of the ground station antenna. The console shows the pointing as outside the beam when the error exceeds the beam half-width of 3.2°, and the space link drops when the gain falls below the receiver sensitivity.
- Telemetry output of cFS is off each time cFS starts. Follow mode (`nos3.sh follow`) turns it on during a pass at elevations of 8° or more.

## Operator seat

When you open the Shell tab, `Satellite mission control (MCS)` is selected and the operator seat card is shown above the shell. Selecting another seat shows that system's stage, check points, scenarios and send/receive records.

| Step | Action | Where the result is shown |
| --- | --- | --- |
| Before the pass | [Read settings]. The console reads the pointing azimuth error of flight dynamics (FDS) | B · operational configuration mismatch (OT&E) on the Scenarios tab |
| During the pass | [Send NOOP command], [Turn on telemetry output]. One command line is typed into the shell; press Enter to send it | Progress by command on the NOS3 tab. The send time becomes 'Ground send' on the Scenarios tab |
| During the pass | Check from satellite reports whether the command was processed | Trend by pass on the Satellite tab, 2. Impact verdict on the Scenarios tab |

## Judgment tests

A judgment test runs a fixed command schedule in one pass and compares the result with the baseline test. The definitions are in [`ivv/tests/`](../../ivv/tests/T-0116.yaml).

| Test | Condition | Command schedule | Verdict criteria |
| --- | --- | --- | --- |
| T-0116 baseline test | Approved baseline as is | AOS+120 s `CFS_RADIO CF_NOOP`, AOS+180 s `CFS_RADIO CFE_ES_NOOP`, LOS−9 s `GENERIC_EPS_RADIO GENERIC_EPS_NOOP_CC` | For each command, the HK command counter increases by 1 within the verdict deadline of 10 s |
| T-0117 comparison test | Pointing azimuth error +3.0° | Same as the baseline test | Same as the baseline test |
| T-0120 baseline test (mission operations scenario) | Approved baseline as is | AOS+120 s star tracker power on, +135 s star tracker use, +150 s attitude target, +165 s inertial pointing mode, +180 s file downlink | Command verdicts as in T-0116. Mission performance is compared with the operational requirements below |
| T-0121 comparison test (mission operations scenario) | Pointing azimuth error +3.0° | Same as T-0120 | Same as T-0120 |

- The four tests use the same pass (starting at orbit time 82 s, maximum elevation 64.3°, about 9 min 38 s).
- Judgment tests are started from the Scenarios tab. The runner sends commands over the same in-band command path as the operator seat.
- Before moving the orbit time, the runner checks three things and does not start the test if any of them is not met: that the command relay is running in the COSMOS container and its copy accepts all commands in the schedule, that the test will finish within the simulation time limit (7200 s), and that the observation point capture file has a record from the last 10 s. The last item checks that simulation time is advancing. One test needs about 13 minutes.
- When NOS3 restarts at the new orbit time, the runner measures the offset between NOS3 time and the wall clock again (the same method as `nos3.sh sync`) and waits until its difference from the value measured at start-up is within the tolerance. If it is not within the tolerance by 30 s before the pass starts, the runner stops without applying the condition.
- Once the pass starts, the runner measures the offset again every 10 s until it collects the records, and right after sending each command. It does not measure from 5 s before a scheduled command, so command send times do not shift. The measured values are stored in `nos3_clock.csv` in the evidence bundle, and the largest offset and the tolerance are written to `notes` in one sentence.
- The tolerance for the time offset is set before the test in `criteria.nos3_clock_tol_s` of the test definition. The default is 2 s. 2 s is a provisional value, to be adjusted using `nos3_clock.csv` from the first baseline test.
- If observation point capture stops during the pass (simulation halted), the runner stops without a verdict and does not record an evidence bundle.
- As of 2026-12-03 there is no completed run record for the four tests.

### Mission performance and operational requirements

T-0120 and T-0121 run the mission operations scenario. In addition to the command verdicts, two mission performance indicators are compared with the operational requirements after the pass ends.

| Task | Indicator | Computation | Evidence source | Operational requirement |
| --- | --- | --- | --- | --- |
| Attitude control | Attitude error | Rotation angle between the body quaternion recorded by 42 and the target quaternion `[0, 0, 0, 1]` | Simulator | Within 5.0° over the evaluation window (AOS+405 s to LOS) |
| Data delivery | File reception | Unique bytes of CFDP file data delivered to COSMOS ÷ file size (`/data/dummy.txt`, 1,048,576 bytes) | Ground station | 100 % within the pass |

- The baseline test shows `Requirement met` or `Requirement not met`. The comparison test is judged only if the baseline test met the requirement; if the comparison test does not meet the requirement, the verdict is `Impact confirmed`.
- Attitude error is computed from simulator records, so in the operator view it is `Verdict withheld`; it is judged in the post-hoc analyst view.
- The evaluation window starts 240 s after the inertial pointing mode command (AOS+165 s), so that the attitude after the slew is what is compared with the requirement. The 240 s and the requirement of 5.0° are provisional values, to be adjusted with the records of the first baseline test.
- File reception is computed from the bytes delivered within the pass. Data delivered after the pass ends is not counted. Whether the received content matches the original is not compared.
- The attitude target is written with the same value in the schedule's quaternion command and in `mission.attitude.target_q`. If the two values differ, the runner does not load the test definition.
- Whether the attitude target (#3) and the pointing mode change (#4) were processed cannot be confirmed from reports received on the ground. The only report the attitude determination and control (ADCS) app sends down is housekeeping, and its command count also increases with every report because of requests from the on-board scheduler. In the operator view the two commands are `Verdict withheld`; in the post-hoc analyst view they are judged from the satellite's receive records.
- The runner also stores the attitude record (`attitude.csv`) and the received file data pieces (`file_pdus.csv`) in the evidence bundle. If a test is run again in the same run folder, the evidence bundle is replaced with the new record and the files of the earlier run are not kept.

In the following cases the indicator of the task concerned is not judged and is left as `Verdict withheld`. The runner also records this in the evidence bundle's `manifest.json` (`notes`).

| Case | Reason for not judging |
| --- | --- |
| For a task command there is only the observation record of the operator command, with no record of COSMOS sending it and no record from the ground station RF onward (refusal by the COSMOS command relay, COSMOS error) | The command was not sent to the satellite, so the task did not start. The command verdict of that command is also `Verdict withheld`. Whether it was sent is decided from ground observations. The reply the runner received is recorded only in `notes` |
| The attitude error is above the requirement, but the star tracker report right after the inertial pointing mode command was sent is not valid, or there is no report within 10 s either side of the send time | If the star tracker attitude is not valid, attitude control does not start. An attitude error above the requirement in that case cannot be told apart from one caused by occlusion of the star tracker's field of view |
| The attitude record covers only part of the evaluation window | The attitude error in the part without records is unknown |
| Any of the NOS3 time offsets measured from the start of the pass until the records are collected exceeds the tolerance, or the value just before collecting the records cannot be measured | The records of 42 and the flight software are placed on simulation time using the offset measured at start-up. If that offset changes, the satellite-side records cannot be matched in time with the ground observations. The same applies if it went out during the pass and came back at the end. In this case not only the mission tasks but also all commands and states are `Verdict withheld` |

If a command that starts the task did not reach the satellite, an attitude error above the requirement is judged, not withheld. This covers the case where the inertial pointing mode command did not arrive, and the case where the commands that turn on the star tracker (power, use) did not arrive so that there is no star tracker report during the task. The reason the task was not carried out is recorded in the command verdict. If the star tracker reports invalid after the task has started, the verdict is not withheld either; the runner records the number of such reports in `notes`.

Whether the star tracker is valid depends on when the test is run. When the runner moves the orbit time, NOS3 restarts, and 42's date is that start-up time (wall clock). Even for the same pass, the directions of the Earth, Sun and Moon differ with the start-up time, and the star tracker's field of view can be occluded. Run the baseline test and the comparison test back to back in the same time window.

## Source of values

For each value the console shows, as a badge, who can know that value. `Ground station` is a value observed or computed on the ground, `Satellite report` a value the satellite reported in telemetry, and `Simulator` a true value only the simulator knows. The values the operator can use during a pass are the first two. The distinction as evidence is in [IV&V view](IVV-View.md).

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| A command is shown as 'not delivered' | It is outside a pass or the simulation is halted. Check the current position on the Satellite tab and the simulation state at the top |
| No telemetry is received | Telemetry output is off. Turn it on during a pass with [Turn on telemetry output] on the NOS3 tab |
| The pointing mark on the sky map is a red dotted line | The pointing error exceeds 3.2°. Check the pointing azimuth error of flight dynamics (FDS) and clear it with `python3 /sim/ot_sim.py bias 0` |
| The Satellite and NOS3 tabs are missing | The space segment scenario or NOS3 is not running |
| A judgment test does not start, with 'the COSMOS command relay does not accept N commands of this test' | The command relay in the COSMOS container is an old copy. The relay is replaced with the repository file only when the COSMOS container starts and when `live_ot/nos3/nos3.sh relay` is run. Restarting the simulation does not replace it |
| A judgment test does not start, with 'could not find the command relay process' | The command relay is not running in the COSMOS container. Restart it with `live_ot/nos3/nos3.sh relay`; if it does not start, check the relay's log with `docker logs jn-gsw` |
| A judgment test does not start, citing the 'simulation time limit' | The simulation ends at 7200 s. Restart the simulation, then start the test |
| A judgment test does not start, with 'no new record in the observation point capture file for N s' | Simulation time is not advancing. If the simulation is stopped in Qtenv, run it again with ▶▶ |
| Attitude control is `Verdict withheld` with the reason 'the star tracker did not report a valid attitude' | In the NOS3 started at that time, the star tracker's field of view was occluded when the task started. Run the baseline test and the comparison test again, back to back, in a different time window |
| Attitude control is `Verdict withheld` with the reason 'no star tracker report, so it cannot be confirmed whether attitude control started' | The commands that start the task reached the satellite, but no star tracker report was received when the task started. In the command table, check whether the star tracker power and use commands were processed and whether received reports are missing |
| The Scenarios tab shows 'the test definition changed after this evidence bundle was recorded' | The record shown was judged with the definition before the change, and the operational requirement column also follows that record. Run the test again with the changed definition |
| The Scenarios tab shows 'the baseline test's evidence bundle was recorded again after this verdict' | After the comparison test was judged, the baseline test was run again in the same run folder. The baseline test column is not the record used for the verdict. Run the comparison test again |
| A judgment test stops with 'NOS3 time is N s behind the wall clock' or 'cannot measure NOS3 time', or all verdicts are `Verdict withheld` with 'during the test NOS3 time was up to N s behind the wall clock' | NOS3 could not run in real time. Check in `nos3_clock.csv` of the evidence bundle when the offset went out of range, reduce the host load, then run the baseline test and the comparison test again. Check the offset before starting with `live_ot/nos3/nos3.sh sync` |
| The next pass is a long way off | Move the orbit time with [To next pass] on the pass strip. NOS3 resynchronises for about 40 s |

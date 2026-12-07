# Web console

Observe and control, on one browser screen, how the traffic of real Docker containers goes through the network model. The default target is [live_ot](../live_ot/README.md) (OT structure, 56 nodes). Choose another target with `--live <folder>`.

```bash
./console/run.sh   # from the repository root
```

- `run.sh` prints `Web console (live_ot, sot/ot_target): http://localhost:8080/?token=…` and, once the server starts taking requests, opens this address in the default browser (on WSL, the Windows browser).
- An earlier console on the same port is stopped first, even if it was started from another terminal.
- To not open a browser, run `CONSOLE_OPEN_CMD=true ./console/run.sh`.
- `console.yaml` in the `--live` folder names the source of truth (`sot`), the title, the observation point pcaps (`pcaps`) and the firewall drop logs (`drops`).
- The default theme is dark. Switch with [Light]·[Dark]. Colours and status display follow the conventions of space operations software (dark navy background, six status colours).
- When the window is 1200 px wide or more, the network graph and the panel are shown together. When narrower, the graph is hidden and the console works as a panel (packets, verdicts, shell) next to the M&S window. Switch with [Graph] or `g`, or set it in the address with `?view=full`·`?view=panel`.
- The theme and graph choices are stored in the browser.

### Previewing screen changes

```bash
./console/preview.sh
```

- Runs a work preview console on port 18081 and opens it in the browser. The operational console (8080) is left as it is.
- When you change a file in `console/static/`, the open screen reloads itself within one second and returns to the tab, test, perspective and scroll position you were on.
- The bottom left of the screen shows `Work preview · updated hh:mm:ss`. The time is when the screen last reloaded.
- If you changed a Python file (`console/`, `ivv/`), run `./console/preview.sh` again. It takes over the earlier token, so the open screen carries on and the browser is not opened again.
- If you closed the preview tab, run `./console/preview.sh --open`. It opens the browser again with the same token.
- The token is passed in the environment variable `CONSOLE_TOKEN` and is not left on the command line or in files.

## Screen

| Area | Contents |
| --- | --- |
| [Mission status bar](#mission-status-bar) | Title and run folder name, simulation clock, satellite pass clock, action buttons |
| [Status board](#status-board) | One line with the latest event, and five status tiles |
| [Space segment](#space-segment) | Pass summary, pass band (elevation over time), sky map |
| [Network graph](#network-graph) | Zones, nodes and links, live traffic, event list |
| [Packets tab](#packets-tab) | List of packets recorded at observation points, and decoding by layer |
| [Scenarios tab](#scenarios-tab) | Attack flow by scenario (Attack Flow), mission impact assessment (measured record), the two verdicts of judgment tests (mismatch verdict, impact verdict), network policy table |
| [Nodes tab](#nodes-tab) | List of real containers and node details |
| [Satellite tab](#satellite-tab) | Operating mode, current position, latest telemetry values, trend by pass |
| [NOS3 tab](#nos3-tab) | Counts by segment on the uplink and downlink paths, progress by command |
| [Data tab](#data-tab) | Business DBs of the three organisations: V-model and records by stage, workflow, DB structure (ERD), contents by DB |
| [Shell tab](#shell-tab) | Seat screen for each container (V-model stage, check points, scenarios, packets sent and received), container shell, quick commands, outgoing connections |
| [Wiki tab](#wiki-tab) | `docs/wiki` pages, and the values observed in this run for the paths in scenario pages |

### Mission status bar

- **Title and run folder name.** The title from `console.yaml` and the name of the current run folder (`live_ot/results/<run>`).
- **Simulation clock.**
  - State: `Simulation running` · `Simulation stalled` · `Simulation ended` · `Simulation off`.
  - Simulation time, and progress up to the time limit (`sim-time-limit` in `omnetpp.ini`).
  - [Start M&S simulation]: opens the M&S window. Press ▶▶ in the window to run.
  - [Start without window]: runs straight away without a window.
  - [Stop]: stops the running simulation.
  - One line telling what to do in the current state.
- **How the state is decided.** Even while the process is running, the state is `Simulation stalled` when there is no new packet record for more than 10 seconds, and `Simulation ended` when the time limit is reached.
- **When it cannot start.** If containers are stopped or not attached to the network model, both start buttons are disabled and the reason is shown next to them (`sim_block` in `/api/status`). The line telling what to do is then not shown. If the start script stops within 3 seconds after starting, the last line of its log is shown in the same place.
- **Satellite pass clock.** During a pass, the time until the pass ends. Otherwise, the time until the next pass.
- **Action buttons.** [Terms], [Light]·[Dark], [Graph], [Start business traffic]. [Start business traffic] sends the normal operations connections repeatedly every 1.5 seconds. It does not send paths to block.

### Status board

Five tiles are shown under one line with the latest event (`Just now`). Tile = marker (status colour), name, state word, one sentence of evidence. The check point tile shows a marker and a verdict word for A and B separately. Selecting the three-line button (hamburger) on the left or the `Just now` line collapses or expands the tiles. When collapsed, only the status light and state word of each tile remain to the right of the `Just now` line.

| Tile | State word | Sentence |
| --- | --- | --- |
| M&S network | `Real packets passing` · `Simulation off` · `Simulation stalled` · `Not connected: N` · `Packet feed lost` | Number of containers attached to the network model, number of observation points recording packets, packets per second. Graph on the right = packets per second over the last 60 seconds |
| Boundary control | `Blocked N` · `Block failed: N` · `No block records` | Number of firewalls that blocked, and the latest block (time, firewall, source → destination). Selecting it makes the Packets tab show only blocked packets |
| Check points | The two mismatch verdicts, such as `A Match · B Not checked` | Approved baseline of the selected test (release, mission profile). Selecting it opens the Scenarios tab |
| Satellite link (NOS3) | `Synced` · `Check clock offset` · `42 orbit resyncing` · `42 orbit mismatch` | NOS3 clock offset, 42 orbit sync state, whether the follower is running, number of packets the ground station antenna/RF did not forward because they were outside the pass |
| Business traffic | `Sending` · `Off` | Number of successes and failures |

- Colour = state: green normal, blue observed, yellow caution, red danger, grey off or not checked.
- A firewall block is a record that the control worked, so it is shown in blue (observed). Red is only for a path to block whose blocking failed.
- Packets not forwarded by the ground station antenna/RF are packets outside the pass and are not counted as firewall blocks.

### Space segment

Shown under the network graph. It appears only when the `--live` folder has a scenario (`runtime/scenario.json`). The orbit equations are those of `live_ot/services/ot_sim.py`, the same as the flight dynamics (FDS) container.

![Pass band of the space segment (during a pass)](../docs/diagrams/console_pass_strip.png)

- **Pass summary (left).** Ground station name, maximum elevation, azimuth change (AOS → maximum elevation → LOS), AOS and LOS times, current elevation. When the current elevation is below the horizon or below the mask angle, that is noted too.
- **Pass band (centre).**
  - Top = sky, bottom = ground. The horizon (0°) and the mask angle (5°) are drawn as lines.
  - Above the horizon the scale is square root, so low-elevation parts are shown wider.
  - Whole elevation track = faint dotted line. Above the mask angle (pass) = teal line and shading.
  - Each pass shows its AOS time and "max X°", and a satellite marker sits at the current position.
  - The range shown is current time −30 minutes to +2 hours 30 minutes. If the next pass is outside the range, the band is cut and, after "N h M min skipped", the 15 minutes before and after that pass are shown.
  - If there is no pass within 3 hours, the search goes up to 36 hours ahead.
- **Sky map (right).** The satellite track of the current pass (or the next one if there is none) in azimuth and elevation. Concentric circles = elevation 0°·30°·60°, circle = AOS point, arrow = LOS direction.
- **[Next pass].** Moves the orbit time to about 90 seconds before the next pass (maximum elevation 15° or more). Shown only while the simulation is running, not during a pass, and with more than 2 minutes to the next pass. It is hidden while a judgment test is running, and the server also refuses the request.
- **Ground station antenna – satellite link in the graph.** Shows the same state. During a pass, a moving dashed line and "in contact, elevation N°". Otherwise, a still dashed line and "below the horizon". The state text sits to the right of the ground station antenna/RF.

### Network graph

- **Layout.** The provider WAN is at the top. Under it, the organisations sit side by side from the left: DT&E cluster, OT&E cluster, mission operations. A row inside an organisation = the number of firewalls passed from the WAN, and firewalls sit between rows. Transit zones with no end devices (enterprise backbone) get no row of their own. Their switch sits on the same line as the next firewall.
- **Display.** Zone = solid box (name inside at the top left), end device = chip stacked in one column inside the zone, switch = small square to the left of the zone (a stem connects it to the chips attached to it). Chip dot colour = container state (running · not connected · off). Organisation labels are drawn above the links.
- **Text size.** Laid out so device names can be read in the fit-all view. With a 1400×900 window it is about 9 px, with 1920×1000 about 12 px. In smaller windows, zoom in with the wheel to read.
- **Links.** WAN devices and the organisations' boundary firewalls are connected along the horizontal line under the WAN box. Switches and firewalls are connected by vertical lines in the gap left of the zone. When packets pass, the link takes the protocol colour and a dot moves along the path. The more recent traffic, the thicker. The 14 links with the most traffic show packets per second, updated every second.
- **Space link.** The thick dashed line between the ground station antenna/RF (antenna marker) and the space segment (L0). Its current state (`below the horizon`, `in contact, elevation …°`) is written next to it. During a pass, the line and the border of the space segment turn sky blue. The space segment has a sky background to set it apart from the ground zones.
- **Firewalls.** Show a block count badge and a red ring at the moment of a block.
- **Failure marking.** The nodes at both ends of a policy flow whose result is block failed or connection failed get a red border.
- **Pointer.** Hovering over a node highlights only its neighbour nodes and links and shows the device type and function. Hovering over a zone shows the Purdue level description. Hovering over a policy flow line or a packet row shows its path (policy flows in the result colour).
- **Selection.** Selecting a node opens its details in the Nodes tab.
- **Controls.** Wheel = zoom, drag = pan, [Fit] or double-click on empty space = fit all. [Fit]·[+]·[−] are at the top right of the graph.
- **Event list (bottom left).** Firewall blocks (grouped per firewall in 5 seconds), simulation state changes, satellite pass start (AOS) and end (LOS), block failed and connection failed, in-band and out-of-band commands and their arrival delay at the satellite, verdict changes.

### Packets tab

- **Filters.** Observation point, node, search text.
- **Type toggles.** HTTP, PostgreSQL, OT equipment, NOS3, NOS3 idle frames, firewall blocks, other TCP, other UDP/IP, ICMP, ARP. The number on a toggle is the packet count the browser holds. NOS3 idle frames and ARP are off by default.
- **Row (two lines).** Source → destination, path-to-block marker, content. The policy flow number is shown only in the tooltip. Firewall blocks are red rows.
- **[Pause].** The button shows the number of packets received while paused.
- **[Download pcap].** Downloads the packets of all observation points as one pcap file.
- **Packet details.** Selecting a row shows the fields by layer and the raw bytes (hex). It also shows the SPARTA technique that matches the packet's policy flow.
- **Layers decoded.** Ethernet, ARP, IPv4 (including second and later IP fragments), ICMP, TCP, UDP, HTTP, PostgreSQL, **CCSDS** (OT equipment), **Modbus/TCP** (register values converted to pressure and temperature), **ACU commands**, **NOS3** (cFS commands and telemetry, TC and TM transfer frames, SDLS security header, fields decoded with the COSMOS definitions).

### Scenarios tab

From top to bottom it shows the scenario group (scenario bar, the attack flow of the chosen scenario, the mission impact assessment of that scenario), judgment tests, and the network policy table. Until 2026-12-04 it was named the Verdict tab.

**Scenario group (splits scenarios 1 · 2)**

- Choose a scenario in the scenario bar at the top (scenario 1: attitude control, scenario 2: data delivery). The attack flow and mission impact assessment below show only the chosen scenario. The chosen scenario is remembered in the browser.
- The bar stays at the top of the tab while you read this group. When you change the scenario while reading the mission impact assessment, the scroll is adjusted so the head of that section stays in place (the height of the flow chart differs by scenario).
- If the flows are not received (no scenario bar), the mission impact assessment shows both scenarios.
- When scenarios are shown separately, the mission impact assessment items have no head (scenario name and verdict marker). The scenario name is in the bar, and the verdict marker is on the OT&E check box of the flow chart.

**Attack flow by scenario (Attack Flow)**

- There is one flow per scenario (scenario 1: attitude control, scenario 2: data delivery). The flow of the scenario chosen in the scenario bar is shown.
- The server reads the Attack Flow Builder files (`.afb`) in `docs/wiki/attack-flow/` (`attackflow.py`, `/api/attack-flow`), and the console draws them in the format of the paper figure (`chart` in `attackflow.js`). On 2026-12-06 the image exported by the builder was replaced with this chart (the images remain in the wiki pages).
  - Each tactic (SPARTA ST number) gets a horizontal lane. In the middle column, actions and conditions are connected with solid arrows in the order of their links. A condition sits in the lane of the action before it.
  - Action box = light accent background with the name and SPARTA technique number. If there is a wiki page, clicking it opens that scenario page in the Wiki tab. Condition box = card background. The end condition of the flow = resulting state (red border, the measured value in the closing parentheses on a second line).
  - Right column = the box that checks that condition (the builder's check box, dashed arrow). For check point A (DT&E), the corner diamond marker and word follow the current mismatch verdict, and clicking it goes to the check point card below. Mission impact assessment (OT&E) carries the verdict marker of that scenario's measured record.
  - Asset boxes are left out (as in the paper figure). All text in the boxes comes from the builder file.
- Under the chart there is a legend (Action, Condition, Resulting state, Check, Check of a condition) and file links. [Builder file (.afb)] downloads the file. [Open Attack Flow Builder] is an external site. If you put a file edited in the builder in the same place, the chart follows when the console is reloaded.
- The file layout and how to edit it are in [`docs/wiki/Attack-Flow.md`](../docs/wiki/Attack-Flow.md).

**Judgment tests**

Shows the two verdicts of one test with their evidence, by perspective.

**Test selection and running**

- The test list and [Start test] are at the top. [Start test] starts the judgment test runner (`ivv/run.py`).
- The runner moves the orbit time of the running simulation to the pass of the test and sends commands on schedule.
- For a comparison test, the runner sets the pointing azimuth error and clears it when it ends. If it cannot clear it, it leaves a progress marker that blocks the next test and tells you to check the flight dynamics (FDS) setting.
- While running, the button changes to `Running` and is disabled. When it ends, one line such as "Last test T-0117: …" is shown under it.
- Perspective choice: developer / operator · during pass / post-run analyst. The developer perspective shows only release mismatch (A). Operational configuration mismatch (B) and the command and satellite report records are shown in the other two perspectives.
- Test unit items: approved baseline, changed condition, pass, verdict criteria.

**1. Mismatch verdict**

The two check points are shown as cards. Card = title and mismatch verdict (match · mismatch · not checked), risk, comparison (table of values read), evidence (records used for the impact verdict). The test unit items and these two cards are shown even when no test has been judged. The comparison uses values read from the business DBs and the equipment, so it needs no pass record.

- `A · Release mismatch (DT&E)`: with the hash of the approved baseline as reference, compares the hashes of the build server and the AIT test input. For the operations handover, it compares the release list hash with the development organisation's value.
  - The values are read from the business DBs (`acceptance` in `explain.yaml`, `console/acceptance.py`, `ivv/ledger.py`). The business servers are placeholders, so the hashes recorded in the DB are compared instead of files.
  - If there is no test record, the console reads the DB again every 15 seconds. A running test and past tests show the table that test recorded.
- `B · Operational configuration mismatch (OT&E)`: compares the approved mission profile (`mission_profiles` in the operations DB) with the pointing azimuth error read before the pass. The verdict uses the last value read.
  - Insert the approved mission profile into the operations DB with [Insert sample data] in the Data tab. Without that record, the reference cell is empty and the verdict is not checked.

**2. Impact verdict**

- Judged separately from the mismatch verdict.
- Columns of the command table: ground send · satellite receive · on-board processing · satellite report · ground receive. In the operator perspective, the simulator-viewpoint cells (satellite receive, on-board processing) show "Not observable in contact".
- The evidence line under the table gives the command processing delay, the ground-observed round trip, and the number of status check reports received and missed.
- Verdict line = badge, item, sentence. The sentence states only what the evidence supports. When changing the perspective changes a verdict, the line shows the previous verdict, as in "changed from Verdict withheld".
- A baseline test shows `Baseline usable` / `Baseline not usable` per command instead of an impact verdict.
- Tests with a defined mission task (T-0120, T-0121) show `Mission performance` under the command table.
  - Operational requirement table: indicator by task (attitude control, data delivery), operational requirement, the value of the baseline test and the value of this test. Values that do not meet the requirement are in red.
  - Trend graphs: attitude error (evaluation window, requirement line) and file reception (cumulative, requirement line, send times of the transfer commands). The horizontal axis is time from the start of the pass, and the baseline test trend is shown with it.
  - `Attitude control` and `Data delivery` are added to the verdict lines. The baseline test shows `Requirement met` / `Requirement not met`, and the comparison test shows the impact verdict.
  - Attitude error is computed from the simulator (42) attitude record. In the operator perspective the value shows "Not observable in contact" and the verdict is withheld. The server does not include this value in the operator perspective response.
  - File reception is a ground observation, so the value so far is shown even during the pass. Attitude error is shown after the pass ends and the runner has collected the records.
  - If a task did not start, its verdict is withheld and the reason is written in the verdict sentence. This happens when the task's command was not sent to the satellite, and when the attitude error went above the requirement but there is no satellite report that the star tracker was valid when the task started. If there is a record that the command starting the task did not arrive at the satellite, the verdict is given, not withheld. The conditions are in [Basic operations](../docs/wiki/Basic-Operations.md#mission-performance-and-operational-requirements).
  - Table values are shown to one decimal place, rounded in the direction that cannot seem to contradict the verdict. Attitude error is rounded up (5.04° → 5.1°), file reception rounded down (99.98 % → 99.9 %).
- During a pass, live records are shown. The status check is judged after the pass ends. Once the runner records the evidence bundle, that bundle is shown.
- The post-run analyst perspective has "Raw evidence for this verdict" (test runner record, packet capture reference, files of the evidence bundle), collapsed.

**Mission impact assessment (measured record)**

- The change in mission performance measured in the flight software scenarios (`console/static/scenarios.js`). These are records of NOS3 tests separated from the network model, not observations of this run.
- Each item shows a round instrument, a state, values by condition (normal, attack, attack with response, runs 1 and 2) and one sentence. The value of a condition outside the operational requirement is written large.
- In the attitude error instrument, the centre is the target attitude and the radius is the error. Each circle is one run, the yellow dashed circle is the requirement, and the light red background is the area above the requirement. A needle is drawn from the centre to the circle of the attack condition.
- In the file reception instrument, one full turn is 100 %. An arc is drawn clockwise from 12 o'clock for the reception, one arc per run.
- The instrument values are the same as the tables in the result pages (`docs/wiki/Data-Manipulation.md`, `docs/wiki/Resource-Contention.md`).
- Only the items of the chosen scenario are shown. The requirement check also shows only that scenario's items and counts what is met for that scenario.
- Uploading a measured results workbook (xlsx) with [Import results workbook] replaces the values with those measurements (`console/results_import.py` reads it; nothing is run). For each scenario it shows the instruments, the table of measured values by strength, and the requirement check (whether condition, repetition, inclusion rule, on-board estimate, star tracker, load ratio, burst period and SB counter are met). [Back to stored record] returns to the stored values. The uploaded result stays in `runtime/impact_import.json` and carries on when the screen is opened again (the original workbook is not kept).
- [View wiki page] and [View all attack scenarios] open the page in the Wiki tab.

**Network policy table**

- At the bottom of the Scenarios tab, collapsed. The title shows the number of normal operations connections and paths to block, and the expanded state is stored in the browser.
- It checks only whether traffic crosses network boundaries. Operational impact is handled in the impact verdict.
- Expand it to compare with what the user tried directly in a shell.
- Summary sentences (at the top):
  - First sentence: of the paths to block, the number that become comparison targets of release mismatch (A) if blocking fails, the number checked in the impact verdict, and the number checked only by block records (`flows.<ID>.touches` in `explain.yaml`).
  - If no path was tested, the number of blocks the firewalls recorded in this run, per firewall.
  - If there is a block failure, that path (source → destination and N more).
  - If there is no block failure, the fact that all tested paths were blocked and the number of paths not checked.
  - If a normal operations connection failed, that connection.
- [Send all]: actually sends the 47 policy flows from their source containers and produces the results. Connections sent from the attacker host also remain in that node's outgoing connections.
- [Resend failed]: resends, one by one, only the policy flows whose result is block failed or connection failed. While one of the two buttons is running, the other is disabled.
- Stage chips: filter the list by supply chain stage (development, test intake, ground test, release, satellite operations, space link). The chips show the number of policy flows and of block failed and connection failed.
- **Normal operations connections** (one line each): source → destination and port, reason, result (connected · connection failed · before result · skipped), [Send].
- **Paths to block** (cards):
  1. One sentence on the effect if blocking fails (`impact` in flows of `explain.yaml`).
  2. Principle (no approval bypass, no DMZ bypass, no IT → OT intrusion, satellite commands go through the security device, assume a compromised internal host) and the matching **SPARTA** technique (tactic · number, linked to the SPARTA technique page).
  3. Source → destination and port.
  4. Result (blocked · block failed · before result · skipped) and evidence, [Send].
- The wording comes from flows, principles and sparta in `explain.yaml`.
- Evidence line: always shown on cards. For normal operations connections it is shown only for connection failed and skipped. For connected it is in the tooltip of the result chip.
  - It gives the send time and duration. Block failed = "the receiver replied", connection failed = "not delivered", skipped = "could not send" (only the result time instead of the send time).
  - NOS3 policy flows cannot send a flow probe, so the result comes from observation point records within the last 120 seconds. The evidence is "seen"·"not seen in observation point records", and for skipped "not checked".
  - The raw command output and the policy flow number are shown only in tooltips.
- [Send]: while sending, the graph shows that path. When the result comes back, it is shown in the result colour for about 2 seconds and then cleared. A card that changes to block failed is highlighted in red once (not with the reduced motion setting). If it cannot be sent because of a server error, it is not recorded as a result and is left in the event list.
- Space link policy flows are skipped when the satellite is out of view.
- Block count per firewall: selecting it shows the packets that firewall blocked in the Packets tab.
- If the simulation is not running, a warning line is shown. Connections cannot cross the network model then, so the results are not valid.

### Nodes tab

- **Real container table.** Grouped by organisation: container, zone, address, state, packets sent and received, and [Details]·[Shell]·[Packets]. State = running · not connected · off · no container. Docker's original status string is in the tooltip.
- **Node details.** Opens from [Details] or by selecting a node in the graph. Select switches and firewalls in the graph.
  - Device card: device type, `Function`, `Purdue level`. `Normal state` and `Check when abnormal` are shown only when the network policy table is expanded, because they tell in advance what is blocked. The source is `sot/ot_target/explain.yaml`, with the same sentences as the Qtenv tooltips.
  - Address, MAC, gateway, TAP.
  - Shell commands (real containers only): the same list as the quick commands in the Shell tab.
  - Outgoing connections.
  - Packets and bytes sent and received, by type.
  - Peers (including addresses outside the model).
  - Only when the network policy table is expanded: the policy flows with this node as source or destination, and [Send].
  - DB nodes have [View DB content].
- **Outgoing connections.**
  - Connections the node opened, grouped by destination address, L4 and port, with their result.
  - Result = `Pass` · `Blocked` · `Not checked`. Items = location (the firewall that blocked), flow, evidence, meaning.
  - Evidence: for blocked, the reason in the drop log; for pass, the observation point that saw it or a response received; for not checked, no response · waiting for response · unreachable · a device on the path answered (traceroute).
  - A connection the receiver refused with TCP RST or ICMP was not blocked by a firewall, so it is pass.
  - For a newly tried connection, the response is awaited for up to 3 seconds of simulation time. Meanwhile the result of the previous attempt is kept (for example flight dynamics (FDS) → antenna control unit (ACU), which connects anew every second). Without a previous result it is "waiting for response".
  - The result is decided only from observation point pcaps and firewall drop logs (`console/conns.py`). The flow and meaning items come from the network policy (`console/result.py`).
  - Elapsed time is in simulation time.

### Satellite tab

Shown only for `--live` folders with a space segment.

- **Satellite status line.** NOS3 operating mode (▲ safe mode / ● mission), on-board computer boot count and abnormal reboot count. When telemetry output is off, that is shown.
- **Current position.** The satellite azimuth and elevation and whether contact is possible, and the time, maximum elevation and azimuth change of the next pass, as sentences. Sunlight is computed from the network model orbit and the sun position.
- **Ground track.**
  - Shows the ground track, satellite, ground station, contact range, night area, GPS reported position and earlier reports (every 10 seconds).
  - Shows the distance between the GPS reported position and the network model computed position at the same time (median and maximum, `space.gps_vs_twin`).
  - Switch the range with [Whole Earth] / [Around ground station].
- **Ground station sky map.**
  - Centre = zenith, outer circle = horizon, dashed line = mask angle.
  - Line = satellite track of the current or next pass, dots = 1-minute intervals. AOS and LOS times are shown.
  - While the simulation is running, the antenna (ACU) pointing direction (cross) and the pointing error (`err` in the ACU response) are shown. When the pointing error exceeds the beam half-width of 3.2°, the cross becomes a red dashed line and a warning sentence is shown.
- **Latest telemetry values.** The NOS3 telemetry values last received by the ground station, in physical units (battery voltage and temperature, solar array voltage, power bus voltage, GPS position, altitude and velocity, angular rate, sunlight, reaction wheels, rejected command count, mission elapsed time). Unit conversion follows READ_CONVERSION in the COSMOS definitions (`console/satstatus.py`).
- **Trend by pass.**
  - Select a span of continuously received telemetry (a pass) to show it as graphs. Each graph has one vertical axis.
  - Commands: commands received by the satellite and rejected commands (cumulative).
  - Power: battery and solar array voltage (V).
  - Temperature: battery and EPS temperature (°C).
  - The command graph is expanded and the power and temperature graphs are collapsed by default. Collapsed lines still show the last value. Hovering shows the value at that time.
  - The accepted command count is not shown. The attitude determination and control (ADCS) app also counts commands sent by the on-board scheduler, so its value goes up with every HK and cannot be told apart from ground commands.

### Viewpoint badges

Each value carries a badge for who can know it in real operations.

| Badge | Meaning |
| --- | --- |
| `Ground station` | Values that can be observed or computed at the ground station and ground observation points (azimuth, elevation, next pass, ground packets) |
| `Simulator` | Ground truth only the simulator knows (actual satellite position, on-board observation points) |
| `Satellite report` | Values the satellite reported in telemetry, as of when the ground station received them |

The pass band of the space segment is in the ground station viewpoint, and its times are real time.

### NOS3 tab

- **Summary figures.** Commands (recent) and counts by path, arrival at the satellite and mean delay, telemetry sent by the satellite, received by the ground station, received by COSMOS, frame loss.
- **Uplink and downlink paths.** Nodes and segments shown in order, in traceroute style.
  - Uplink: satellite mission control (MCS) → COSMOS → CryptoLib → ground station antenna/RF ⟿ space link ⟿ satellite communication payload → NOS3 satellite radio (radio-sim).
  - Downlink: NOS3 satellite radio (radio-sim) → satellite communication payload ⟿ space link ⟿ ground station antenna/RF → CryptoLib → COSMOS.
  - Each segment shows cumulative · per second · against the previous segment · loss · last observation, and the viewpoint of the observation point (`Ground station`·`Simulator`).
  - Selecting a segment opens its details: packets per second over time (last 3 minutes), recent packets at that observation point, [Show path on graph], [Show only this segment's packets].
- **Progress by command.** For each command: path (`In-band` · `Out-of-band`), segment reached (pass order number 1, 2, 3 …, segment name in the tooltip), arrival delay at the satellite (ms).
  - In-band: mission control (MCS) shell or console → network model control network → COSMOS relay.
  - Out-of-band: run in the COSMOS container with docker exec (outside the network model).
- **Buttons.**
  - [Send NOOP command] and [Turn on telemetry output] send over the in-band command path (`nos3.sh send`·`send-tm-on`).
  - [COSMOS reception count] counts the telemetry COSMOS received, by type.
  - [Measure clock and orbit offset] measures the clock and orbit difference between the NOS3 satellite and the network model.

### Data tab

Shows the business DBs of the three organisations (`dev-db`·`test-db`·`ops-db`) read-only. The DBs are queried directly with `docker exec … psql`, so they are shown even when the simulation is stopped.

- **V-model and records by stage.** The V-model of Figure 2 of the paper (`static/vmodel.js`). The left side goes down from mission objectives to component design, and the right side goes up from build and configuration to mission validation.
  - Check point A is at the integration test and B at mission validation. The marker colour is the current mismatch verdict, and selecting it moves to the check point card in the Scenarios tab.
  - Dashed box = a stage with no record in this testbed (security requirements, interface design, component design, component test).
  - The line under a box = the testbed stage that matches the box and the number of workflows recorded up to that stage.
  - Release mismatch (A): connects the hashes of the four handover points (approved baseline → build server → AIT test input → operations handover) and the comparison results from left to right. The hashes are the same values as in table A of the Scenarios tab.
  - Operational configuration mismatch (B): the approved mission profile and the setting read from the equipment before the pass.
  - Operational requirements and measured record: the operational requirements of the mission objectives and the measured values of scenarios 1 · 2 (normal condition, attack condition).
  - Progress by workflow: for each workflow, the number of steps recorded in build and configuration · integration test · system verification · mission validation. A rejected workflow is marked `Rejection` at that stage. Selecting a row expands that workflow in the workflow view.
  - Mapping of testbed stages to V-model boxes: development → build and configuration, test intake → integration test, ground test and release → system verification, satellite operations and space link → mission validation (`STAGE_BOX` in `vmodel.js`).
  - Selecting a box highlights only the workflow steps of that stage in the workflow view.

- **Workflow.** For each workflow number, connects `workflow_events` of the three DBs in time order and shows, top to bottom, how it was passed from the development organisation → manufacturing and test organisation → operations organisation.
  - Circle = step, circle and line colour = the organisation that performed it. The organisation name is shown where the performing organisation changes.
  - Each step lists what was recorded in the DB and the packet flow of that step (source → destination, protocol and port, what the connection does). Hovering over a packet flow shows its path on the graph.
  - `Check point A` marker = steps that compare the hashes of release mismatch (A) (input file verification, release, release verification).
  - Marker next to the step name = the V-model stage the workflow step belongs to (`STEP_BOX` in `datatab.js`).
- **DB structure (ERD) and references between DBs.**
  - Tables of the three DBs (in the order test · development · operations) = boxes, foreign keys inside one DB = solid lines, columns that correspond by number or hash to another organisation's DB = dashed lines.
  - Number on a dashed line = the policy flow that carries the value. The policy flow number is shown in the tooltip.
  - Boxes show only the primary key, foreign key and cross-DB reference columns. Selecting a box expands all columns.
- **Contents by DB.** DB card → table (Korean description, row count) → rows. Column names use the Korean COMMENT, and time, hash and state values are shown in a readable format.
- **[Insert sample data].** Writes `live_ot/services/db/<DB>.sql` (tables from section 7 of design data-workflow-review, three workflows). Running it again gives the same result.

### Shell tab

One container is one seat. Selecting a seat shows the seat screen of that system, and [Open shell] opens a real shell inside the container (xterm.js). Shells open as tabs per node.

- **Compromise assumption.** The four buttons at the top (DT&E compromise · OT&E compromise · mission operations compromise · satellite compromise) are the area the attacker is assumed to have already taken (`COMPROMISES` in `static/scenarios.js`). The premise of DT&E compromise (attacker seat atk-it) is the attacker of section 3.6 of the paper: with development and release access, a changed module goes into the release without being compared with the approved baseline and is loaded on the satellite. This is the starting point of scenarios 1 · 2, and identification is by check point A and mission impact assessment (OT&E). Selecting one shows the assumption card (premise, goal, seats in that area, wiki scenario pages carried out under that assumption, the check point and mission impact assessment that identify it) above the seat card, draws a red dashed border around the zones of that area in the graph, and moves to the default seat of the assumption if the current seat is outside the area. Paths to block that start in that area are only counted and linked to the network policy table. Pressing the same button again turns it off.
- **Seat selection.** Choose from the list grouped by cluster. At first, the operator seat (satellite mission control) is selected. The selected seat is shown on the network graph. The shell on screen belongs to the same seat as the seat card. Open shells of other seats are reached with the buttons on the shell tab row.
- **Seat screen.** Shown in the same order for every container.
  - Seat card (above the shell): name, container state (same words as the Nodes tab), zone and address, one sentence on its function (`systems` in `explain.yaml`).
  - V-model: the same figure as in the Data tab, small and with names only. The box of the stage this seat belongs to is filled. The stage is the stage of the normal operations connections that start or end at this seat (`flows` in `explain.yaml`), mapped to V-model boxes. Markers A·B are the check points and their colour is the current mismatch verdict. A check point for which this seat holds values has a filled marker. Selecting a marker moves to that check point card in the Scenarios tab. The stage name is written on one line below.
  - Check points (below the shell): shown only for seats that hold values. The development, test and operations DBs show their row of A · Release mismatch (DT&E). The operations DB and flight dynamics (FDS) show B · Operational configuration mismatch (OT&E). They use the same sentences (risk · comparison) and table as the check point cards in the Scenarios tab, and show the scenarios that check point identifies, read from the 'check point' row of the Impact by scenario page (`Impact-By-Scenario.md`).
  - Scenarios (below the shell): the operations path scenarios carried out at this seat (tactic, title, impact assessment link). The NOS3 satellite radio seat shows the measured record of the flight software scenarios (scenarios 1 · 2: small round instruments and values by condition) and a link to the flow in the Scenarios tab. The attacker seat first shows 'scenarios 1 · 2': choosing a scenario with the buttons changes the attack flow chart of that scenario (the same chart as in the Scenarios tab: actions and conditions in tactic lanes, current verdict of check point A, verdict of the mission impact assessment) and the measured record of the impact indicator (round instrument and values by condition, or the imported values if there are any). The scenario choice is shared with the Scenarios tab. Below that, the wiki's attack scenario index is shown by tactic: selecting a title opens the wiki page, a dot marks an action in the attack flow of scenarios 1 · 2, the letters A·B are the check points that identify the scenario, and the seat name buttons are where it is carried out. The locations are in `OPS_SCENARIOS` in `static/scenarios.js`. Procedures and commands are not included.
  - Packets sent and received (below the shell): counts sent and received per peer, and recent packets. Consecutive identical content is folded into one line with a count. It updates as packets arrive.
  - When the tab is wide (graph collapsed), the seat card, check points and scenarios are on the left, and the shell and observations on the right.

- **Quick commands.**
  - Grouped by type: normal operations connections · network check · equipment commands and direct sending.
  - Each line has [Copy], the command with real addresses, and a description. Selecting a command types it into the shell. Press Enter to run it.
  - Network check commands: address, route and neighbours (ip/arp), initial TTL, gateway round-trip time (ping), hop trace (traceroute, TTL increased by 1), port reachability (nc). Built only from tools that are actually in that container.
  - For nodes with no normal operations connection (for example the attacker host), the check commands use the address of a real container in the same zone.
  - The shell start banner (`live_ot/tools/node_banner.py`) and quick commands do not include peers or connections the policy blocks. The user finds the block locations by trying.
- **Outgoing connections.** Under the shell, the node's outgoing connections (the same list as in node details), updated every 1.5 seconds.
- **Operator and attacker seats.** The seat cards of the operator (`jn-mcs`) and the attacker (`atk-it`) also have the role, a one-sentence summary, steps (operator) or paths (attacker), and one line on the evidence available (source: `seats` in `explain.yaml`).
  - Operator step 1, before the pass, [Read settings]: the console reads the pointing azimuth error of flight dynamics (FDS). It works even with the shell closed, and the result is shown under operational configuration mismatch (B) in the Scenarios tab.
  - Operator step 2, during the pass, [Send NOOP command]·[Turn on telemetry output]: the command is only typed into the shell.
  - Operator step 3: check from the satellite report whether the command was processed.
  - While a test is running, the operator card shows the send time and state of each command (confirmed · rejected · no processing record · no response · waiting).
  - Attacker paths: reference material, folded as 'Paths to block: N (reference)'. Expanded, each path to block that starts at `atk-it` shows a [Try] button (it types only one reachability check command into the shell), the effect if blocking fails, the item to check in the Scenarios tab (mismatch verdict · impact verdict · none), and a result badge (blocked · block failed · not checked · before result). If a path failed to be blocked, the count is shown even when folded.
- **'Just now' card (below the shell).**
  - Operator: ground send → satellite report → ground receive of the last command and the verdict badge (for a baseline test, whether the baseline is usable), [View this command in the Scenarios tab].
  - Attacker: send → block record (the firewall that blocked) → not delivered, and the result badge, [Raw block record].

### Wiki tab

- Shows the pages of `docs/wiki` inside the console (`console/wiki.py`, `/api/wiki`). When first opened, it shows Home (`Home.md`).
- In wide view (default), the network graph is collapsed and three columns are shown: page list, body, sections of this page. The page list uses the tree of `docs/wiki/_Sidebar.md` as it is (entry pages, attack scenarios and scenarios by tactic, impact assessment, reference). Pressing [With graph] returns to the side panel, where the page is chosen from a select box. The chosen mode is remembered.
- In the page list, the sections of the page being read open as sub-items under it. Section links indented under a page line in `_Sidebar.md` (page name followed by `#section`) become sub-items, shaped like the side list of the DVD wiki. Clicking one goes to that section.
- There is [Back]. Links between pages move inside the tab. Links to other files in the repository are not opened; only the path is shown as a tooltip.
- The first table of the attack scenarios page (tactic index) is shown as vertical columns per tactic, and the operations path scenarios carried out in this environment are marked. The walkthrough of a scenario page is folded, and clicking it opens the steps.
- [View wiki page] in 'Mission impact assessment (measured record)' of the Scenarios tab goes to that scenario on the 'Impact by scenario' page. In the seat screen of the Shell tab, the scenario title opens the scenario page and [Impact assessment] opens that scenario on the 'Impact by scenario' page. [Open this seat] on the 'location' line of an operations path scenario page goes to that seat in the Shell tab.
- **Observation section.** On the 'Impact by scenario' page (`Impact-By-Scenario.md`), 'observations in this run' is shown under the titles of the operations path scenarios (command and telemetry eavesdropping, unplanned commanding, telemetry output stop, pre-pass pointing setting change). The scenario pages themselves hold only the procedure (description, resources, walkthrough).
  - Each item shows a state, one sentence and a badge for the value's source. The items are pass, antenna pointing, operational configuration (B), in-band command, satellite output, ground station reception, command schedule comparison and observation point collection. Each page shows only the items that apply (`OPS_SCENARIOS` in `console/static/scenarios.js`).
  - Values are read from state the console already receives: pass and antenna response (`/api/space`), NOS3 segment counts (`/api/nos3`), verdict state (`/api/ivv`). The time since the last frame is computed from the console's simulation time.
  - The console sends no command from this section. [Read settings] for operational configuration (B) only reads the pointing azimuth error of flight dynamics (FDS). Commands are sent by the user in the Shell tab, following the walkthrough on the page.
  - Flight software scenarios have no network model observations, so under the titles of the two scenarios with measured values (modify on-board values, telemetry flooding) only a summary of the measured results, a round instrument and values by condition are shown.

### Keyboard shortcuts

| Key | Action |
| --- | --- |
| `1`–`8` | Switch tab (Packets · Scenarios · Nodes · Satellite · NOS3 · Data · Shell · Wiki) |
| `g` | Toggle the graph |
| `?` | Terms |
| `/` | Search packets |
| Space | Pause packets |
| `Esc` | Close terms and node details |

Shortcuts do not work inside input fields and the shell.

### Terms

- Open with [Terms] or `?`. The source is `glossary` in `explain.yaml` (elevation, azimuth, mask angle, pass, AOS/LOS, TC/TM, CCSDS, CryptoLib, cFS, COSMOS, TTL, DMZ, Purdue level and others).
- Hovering over a term with a dotted underline on screen also shows its explanation.

## Wireshark integration

- **Download**: download a pcap that combines all observation points with [Download pcap] in the Packets tab and open it in Wireshark.
  - The format is pcap (LINKTYPE_ETHERNET).
  - The observation points are `pcaps` in `console.yaml`. live_ot has 10: 2 WAN cores, 5 firewalls (DT&E cluster boundary, DMZ and control network of the OT&E cluster and of mission operations), the mission operations control network switch, and 2 in the space segment (the wired side of the ground station antenna/RF and of the satellite communication payload).
  - The satellite communication payload pcap records only uplink TC that crossed the radio segment, and the ground station antenna/RF pcap records only downlink TM that crossed the radio segment.
  - OT ports: Wireshark decodes 502 as Modbus/TCP. CCSDS (5001·5100) and ACU (5200) show as TCP data. The CCSDS data field is a JSON string, so it can be read in the bytes pane. To decode the headers, use the packet details of the web console.
- **Live**: install Wireshark on Windows and run a command of the following form in PowerShell (put an observation point key from `console.yaml` in place of `wan1`). `curl.exe -sN "http://localhost:8080/pcap/wan1/live?token=…" | & "C:\Program Files\Wireshark\Wireshark.exe" -k -i -`
- **Decoding 443**: 443 in this testbed is placeholder HTTP without TLS. Set TCP 443 to HTTP in Analyze → Decode As…, or copy [decode_as_entries](static/wireshark/decode_as_entries) into the configuration profile folder.
- **FCS**: INET pcaps include the 4-byte FCS. If needed, turn on "Assume packets have FCS" in the Ethernet settings.

## Security

The web console provides container shells, so access is limited in three ways.

- It listens only on `127.0.0.1`.
- A new token is generated on every start. Requests without the token are refused with 401. The token is passed in the address (`?token=`), a cookie or the `X-DT-Token` header. The first page response sets the token as an httponly cookie.
- WebSockets are allowed only when the Origin is `http://localhost:<port>` or `http://127.0.0.1:<port>`. Other Origins are refused with 403. This stops other web pages open in the browser from connecting to the shell on localhost.

## Files

| File | Role |
| --- | --- |
| `run.sh` | Start script. Stops an earlier console on the same port, runs `server.py` from the repository root (passing arguments through), and opens the printed address in the browser |
| `preview.sh` | Work preview start script. Runs `run.sh --dev` on port 18081 and takes over the earlier token when run again |
| `static/dev_reload.js` | Script loaded only in the work preview. Reloads the screen when a screen file changes or the server restarts |
| `server.py` | aiohttp server |
| `space.py` | Space segment state (`/api/space`): elevation samples, passes (AOS and LOS by bisection to 0.5 s), NOS3 sync state, last ACU response (antenna pointing). Orbit time at run start (`sim.log`) and NOS3 GPS – network model orbit distance |
| `satstatus.py` | Physical unit conversion of satellite telemetry (status in `/api/nos3`) and trend by pass (`/api/nos3/trends`; `Trends` reads `LinkMonitor.tm_log`·`tc_log` once each) |
| `nos3_link.py` | NOS3 decoding and counting (`/api/nos3`): space packets, TC and TM transfer frames (ASM, SDLS header, idle packets), packet names and fields read from the COSMOS definitions (`cmd_tlm/*.txt` in `$NOS3_DIR/gsw/cosmos`), counts and ratios by segment, command arrival, telemetry gaps |
| `dissect.py` | Layer decoder. Uses no external library. The CLI packet console (`tools/pcap/packet_console.py`) also uses this code for OT decoding |
| `ivv_view.py` | Scenarios tab screen data (`/api/ivv`): choice of evidence source (live record during the pass, evidence bundle, none), filtering by perspective, assembling the body. The verdict rules and record formats are in the `ivv/` package. [Start test] is `/api/ivv/run/{test}`, [Read settings] is `/api/ivv/read-settings` |
| `seats.py` | Shell seat cards (`/api/node/{node}/seat`): combines `seats` in `explain.yaml` with the real quick commands and the last result per path |
| `attackflow.py` | Attack Flow in the Scenarios tab (`/api/attack-flow`): reads the builder files (`.afb`) in `docs/wiki/attack-flow/` as boxes and links. `/api/attack-flow/{file}` serves the builder file, image and STIX bundle as they are |
| `results_import.py` | The [Import results workbook] button of the mission impact assessment (`/api/impact/import`): reads a measured results workbook (xlsx) uploaded by the user and turns it into measured values by scenario, tables by strength and the requirement check. It only reads and runs nothing. `/api/impact` is the uploaded result, `/api/impact/clear` returns to the stored record. The column name convention is the same as `docs/paper/figures/pptx/check_results.py` |
| `static/` | Screen (index.html, app.js, app.css). Scenarios tab in judge.js (mission performance table and trend graphs in mission.js), Shell tab seat screen in seat.js, round instruments and values by condition of the mission impact assessment in impact.js, Attack Flow of the Scenarios tab in attackflow.js, V-model in vmodel.js |
| `static/vendor/` | xterm.js 5.5.0, addon-fit 0.10.0, Pretendard font 1.3.9. Fetched from npm and pinned, with sha256 in [VERSIONS.md](static/vendor/VERSIONS.md). The browser does not connect to a CDN |

## Check results (2026-11-10)

live_ot (checked with the rehearsal results):

- **Model:** showed all nodes and policy flows of the SoT (currently 56 nodes, 47 flows). Node names are the Korean names in the SoT, and zone names are the same as the Qtenv plate names.
- **Packets:** decoded CCSDS, Modbus and ACU. Examples: `Register response · Chamber pressure 8.36e+02 mbar, Chamber temperature 25.9 °C`, `TC HK_REQ (APID 0x081, seq 160)`.
- **Blocks:** showed 70 block records (DT&E cluster boundary 28, OT&E cluster DMZ 21, OT&E cluster control network 14, mission operations DMZ 7) as red rows with the policy flow ID (N1 and so on).
- **Screen:** rendered the Packets, Flows and Nodes tabs in headless Chromium with 0 JS errors (the Flows tab of that time is now the network policy table of the Scenarios tab).

live_02 (earlier stage, removed from the repository):

- **Flows:** started the simulation through the console API, and 14/14 flows passed. All 121 continuous traffic requests succeeded.
- **Packet stream:** decoded real SQL. Example: `dev-api → dev-db [F0c] SQL select 'flow-F0c'`
- **Shell:** checked the response to a request through INET in the WebSocket shell.
- **Security:** requests without the token were refused with 401, and requests from another Origin with 403.
- **Screen:** rendered in headless Chromium with 0 JS errors.

Tests: `python3 -m pytest -q tests/pcap` (space segment: `tests/pcap/test_console_space.py`)

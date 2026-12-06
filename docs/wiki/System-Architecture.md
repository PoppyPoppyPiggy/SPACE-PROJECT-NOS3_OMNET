# System architecture

[Wiki](Home.md) > System architecture

This page describes the components of the testbed, the paths of commands and telemetry, and the observation points. The operating sequence is in [Basic operations](Basic-Operations.md).

## Components

| Component | Implementation | Role |
| --- | --- | --- |
| Network twin | OMNeT++/INET | Zones, firewalls, carrier WAN and space link of the three organisations. The containers' real packets pass through it |
| Business servers · DBs | Real containers (placeholder HTTP servers, PostgreSQL) | Business records of development, test and operations |
| OT equipment emulators | Real containers (`ot_sim.py`) | Satellite mission control (MCS), flight dynamics (FDS), ground-station front-end processor (FEP), antenna control unit (ACU), test equipment |
| Ground software | COSMOS, CryptoLib (NOS3 image) | Command generation, link security processing, telemetry reception |
| Satellite | NOS3: cFS flight software, 42 dynamics, radio-sim | Command processing, telemetry sending, orbit and attitude calculation |
| Web console | `console/` | Packets, Scenarios, Nodes, Satellite, NOS3, Data, Shell and Wiki tabs |

## Organisations and zones

- There are three organisations: the development organisation (DT&E cluster), the manufacturing and test (AIT) organisation (OT&E cluster) and the operations organisation (mission operations). The space segment (a low Earth orbit satellite and the S-band link) is added to these.
- Size: 56 nodes, 61 links, 13 zones, 7 stateful firewalls, 10 observation points, 47 policy flows.
- The operations-path scenarios take place in the supervisory control network (L2) and the basic control network (L1) of mission operations, and in the space segment (L0).
- The console zone name 'OT&E cluster' is the network of the manufacturing and test organisation. The operational (OT&E) flow in this wiki refers to the pre-pass check and the observation during the pass carried out in the mission operations zones.

## Command and telemetry paths

```text
Uplink    Satellite mission control (MCS) ─TCP 7701─▶ COSMOS command relay ─▶ COSMOS ─UDP 6010─▶ CryptoLib ─UDP 8010─▶ ground-station antenna/RF
          ⟿ space link ⟿ satellite communication payload ─▶ NOS3 satellite radio (radio-sim) ─▶ cFS
Downlink  cFS ─▶ NOS3 satellite radio (radio-sim) ─▶ satellite communication payload ⟿ space link ⟿ ground-station antenna/RF
          ─UDP 8011─▶ CryptoLib ─UDP 6011─▶ COSMOS
```

| Leg | What is carried | Observation point | Source of the value |
| --- | --- | --- | --- |
| Satellite mission control (MCS) → COSMOS command relay | One line of COSMOS command string | Mission operations supervisory network switch | Ground station |
| COSMOS → CryptoLib | cFS command space packet (TC) | Mission operations control network firewall | Ground station |
| CryptoLib → ground-station antenna/RF | TC transfer frame | Ground-station antenna/RF | Ground station |
| Space link → satellite | TC transfer frame | Satellite communication payload | Simulator |
| Satellite → space link | TM transfer frame | Satellite communication payload | Simulator |
| Ground-station antenna/RF → CryptoLib → COSMOS | TM transfer frame, cFS telemetry space packet (TM) | Ground-station antenna/RF, mission operations control network firewall | Ground station |

- The space link is up only when the satellite's elevation is at or above the 5° mask angle and the ground-station antenna points at the satellite. The orbit is circular at 550 km altitude.
- The default security association of NOS3 CryptoLib is plaintext and applies no authentication. TC and TM transfer frames carry an SDLS security header (SPI, IV), but commands and telemetry are carried in plaintext ([`console/nos3_link.py`](../../console/nos3_link.py)).
- Most TM transfer frames are idle frames with no telemetry to send. Once telemetry output is turned on, the satellite sends frames even outside the pass. While output is off or paused, it does not send idle frames either.
- The out-of-band management path (`docker exec`, `nos3.sh cmd`) does not go through the network twin. Scenarios use only the in-band command path.

## DT&E stages

The developmental test and evaluation (DT&E) stages are not carried out in the scenarios. This section covers only what is needed to explain the cause of impacts observed in operations.

| Stage | Description |
| --- | --- |
| Development | The development organisation develops the flight and ground software and approves the release |
| Test intake | The release before approval is passed to the test DMZ, and the test business server fetches it from the DMZ |
| Ground test | Satellite test control (CCS) commands the satellite under test through the test equipment (EGSE) and operates the thermal vacuum chamber |
| Deployment | The approved release is passed to the release DMZ, and the operations business server fetches and accepts it |

- Check point A · Release mismatch (DT&E) compares the identifier and hash of the release with the approved baseline at the handover points. The comparisons are made at test intake and operational acceptance.
- The console compares the hashes recorded in the business DBs. Because the business servers are placeholders, the files themselves are not transferred. The result is shown in A · Release mismatch (DT&E) on the Scenarios tab and in the process flow on the Data tab.
- The impact after a release that differs from the approved baseline is loaded on board without being identified in the comparison is measured by the flight software scenarios ([Modify on-board values](Attitude-Spoofing.md), [Telemetry flooding](Telemetry-Flooding.md)).

## Flight software test environment

The flight software scenarios were carried out on the NOS3 host of the `research` branch, separate from the network twin.

| Item | Setup |
| --- | --- |
| Target | NOS3 cFS-based flight software `generic_adcs`, ATTACK, CF, TO, MGR, SC |
| Development shell | Ubuntu host `/home/nos3/SPACE-PROJECT-NOS3_OMNET` |
| External sources | `/home/nos3/nos3`. 42 is in `/home/nos3/.nos3/42` |
| Tools | Bash, Python 3, GCC/CMake, Docker, cFE ES/SB, SHA-256 |
| Runtime image | `ivvitc/nos3-64:20251107` |
| Threat premise | Already holds development and release authority, or authority to pre-load a modified module |
| Excluded from the premise | Account takeover, authentication bypass, exploitation of CFDP vulnerabilities |
| Web shell | The control command path of `jn-mcs`. It is not treated as having the same file access as the development host shell |

### Where commands are run

Build and run commands are run from the project root on the host.

```bash
cd /home/nos3/SPACE-PROJECT-NOS3_OMNET
```

The format of a NOOP command sent over the normal control path from the `jn-mcs` shell in the web console is as follows. No source was changed or built in the web shell.

```bash
python3 /sim/ot_sim.py nos3 10.30.20.12 7701 'CFS_RADIO TO_NOOP'
```

### Test scope

- The ADCS test is a closed loop of real sensors, controllers and actuators with 42 dynamics. The test driver sets the starting conditions by commanding the real MGR/SC.
- The telemetry test actually runs the on-board TRIGGER, ATTACK, CF and TO, and uses test packets in which only the NAV input is controlled.
- Both tests run isolated with Docker `--network none`. They do not go through the radio path of the network twin.
- Source analysis was done in the provided local environment. Development and on-board loading authority were taken as a test premise.

### Where records are kept

- Logs and evidence files are in the results directory of the `research` branch. They are not included in this repository.
- The logs on the scenario pages were copied unchanged from completed representative runs.
- The scope of changes and the verification structure are in [Code changes](Code-Changes.md).

## Not targeted by the scenarios

- The network twin runner (OMNeT++ process), the container runtime, the console server
- The out-of-band management path. It is used only for experiment management
- Application functions of the business servers. The business servers are placeholders

# OT structure live traffic run (56 nodes, 25 real containers, 7 firewalls + space segment + NOS3)

A run environment generated from the OT/ICS target structure in the single source [sot/ot_target](../sot/ot_target/). It sends the policy flows (business F, OT O, paths to block N) as real container traffic.

Hands-on exercises carried out directly inside containers (DB, firewall blocks, Modbus and CCSDS, antenna pointing error, space link, NOS3 commands, blocked command injection, telemetry) are in the [experiment guide](../docs/EXPERIMENTS.md).

| Item | Contents |
| --- | --- |
| Network | 2 WAN cores (dual-homed) · 3 organisation boundary firewalls · 2 DMZ firewalls · 2 control network firewalls · 2 L1 RSTP rings (3 switches each) |
| 12 business containers | `postgres:16-alpine` (digest pinned). `*-db` are real PostgreSQL, `*-api`·`*-objects`·`*-gw` are 443 HTTP placeholders (no TLS) |
| 9 space and OT equipment containers (8 devices + 1 satellite body) | `python:3.11-slim` (digest pinned) + [services/ot_sim.py](services/ot_sim.py) |
| 1 attacker host container | `atk-it` (for security tests, compromise assumption). Same image as the business containers, waits with no service |
| 3 NOS3 boundary containers | COSMOS `jn-gsw`, CryptoLib `jn-crypto`, NOS3 satellite radio (radio-sim) `jn-nos3`. The NOS3 satellite internal components (cFS, 42, NOS Engine, time driver and 14 device simulators, 18 containers) run separately on the NOS3 internal network ([NOS3 integration](#nos3-integration-cosmos--cryptolib--s-band--radio-sim--cfs-2026-11-11-phase-2)) |
| Firewalls | [DtFirewall](../model/src/DtFirewallAcl.cc): INET Router + `INetfilter` ACL + connection tracking. Rules are generated from the conduits in `policy.yaml`. Drop logs are written to `results/<run>/<firewall>-drops.csv` |

### Space segment: ground station ↔ S-band RF ↔ satellite (added 2026-11-10, NOS3 integration phase 1)

```
Mission control (MCS, L2) ─TCP 5100─ ground station front-end processor (FEP, L1) ─UDP 8010/8011─ ground station antenna/RF (INET)
                                                                      ≈ S-band radio ≈
                       satellite body (OBC, real container) ─ on-board bus ─ satellite communication payload (INET, moves in orbit)
Flight dynamics (FDS) ─TCP 5200─ antenna control unit (ACU) ─UDP 5201─ ground station antenna direction (INET)
```

| Element | Implementation | Value (assumed) |
| --- | --- | --- |
| Orbit | `DtOrbitMobility` (circular orbit, spherical Earth, no perturbation). Flight dynamics (FDS) and the satellite body (`ot_sim.py`) use the same equations | Altitude 550 km, inclination 97.6°, ground station (assumed position, 34.43°N, 127.53°E) |
| Pass | AOS at elevation 5° at 90 s into the run (azimuth 159°), maximum elevation 64° at 370 s (range 605 km), LOS at 670 s | Adjust the start with `pass_offset_s` in `space.yaml` |
| Earth occlusion | `DtEarthObstacleLoss`: sets the received signal to 0 when the satellite elevation seen from the ground station is below the mask angle | Mask angle 5° (assumed terrain and buildings) |
| Ground station antenna | INET `ParabolicAntenna` + `DtAntennaMount` (direction = ACU command) | 29 dBi, half-power beamwidth 6.4° (1.5 m class diameter) |
| Radio | INET `ApskScalarRadio`, frequency division | Uplink TC 2.05 GHz 1 Mbps 10 W, downlink TM 2.25 GHz 4 Mbps 10 W (satellite antenna omnidirectional) |
| Noise | `DtThermalNoise`: −174 dBm/Hz + 10·log10(receiver bandwidth) + noise figure 2 dB | Uplink (1 MHz) −112 dBm, downlink (4 MHz) −106 dBm |
| Link budget | Free space loss (166 dB at 2,270 km near the horizon) | Downlink SNR about 8.6 dB near the horizon (at low elevation, large frames are lost now and then to bit errors), uplink about 15 dB. −12 dB at a pointing error of 6.4° |
| MAC | INET `AckingMac` (no acknowledgement) + `DtSpaceLinkMac`: 10 µs gap between frames sent back to back | Maximum frame transmission time 100 ms (with the INET default of 10 ms, the simulation stops when a 1,500 B frame is sent) |
| Satellite body | `ot_sim.py sat`: answers TC (UDP 8010) with TM and sends a beacon to FEP:8011 every second | CCSDS space packet (primary header + JSON) |
| FEP | Relays mission control (MCS) TC over the space link. Decides AOS/LOS from beacon reception. Answers `{"link": "LOS"}` when it receives no satellite TM | LOS when no beacon is received for 3 seconds |
| ACU and FDS | FDS computes the pointing angle from the orbit and sends it to the ACU every second, and the ACU drives the INET antenna. When the satellite is below the horizon, it waits at the next AOS direction | A pointing error is set from the FDS shell with `python3 /sim/ot_sim.py bias 15` |

To keep INET simulation time and the container clocks the same, orbit time is computed as `real time − epoch` (`useWallClock`). The orbit clock **starts when the run starts (Qtenv ▶▶).** INET then sets the epoch and writes it to `runtime/scenario.json` (`/run/dtwin/scenario.json` in containers), and FDS, FEP and the satellite body recompute with the same epoch (`runStartTime`·`scenarioFile` of `DtOrbitMobility`). So whenever ▶▶ is pressed after opening Qtenv, the pass starts about 90 seconds later. Pausing and resuming during a run keeps the satellite position and the FDS prediction in agreement (both use real time).

> 2026-11-11: at first, the epoch was set when Qtenv started. Qtenv was started in the evening and ▶▶ pressed the next morning, and the pass had already gone by, with the next one 74 minutes later. So the orbit clock was changed to start at run start ([tests/space](../tests/space/test_space_link.py) `test_wall_clock_starts_when_run_starts`).

Limits: INET models RF down to computing packet errors from signal strength and SNIR. The CCSDS physical layer (modulation, channel coding, randomisation), Doppler, atmospheric and rain attenuation and polarisation are not modelled. There is also no Doppler time compression, so back-to-back frames exchanged with an approaching satellite overlap at the receiver by tens of ns. The frame gap of `DtSpaceLinkMac` prevents this overlap (see 'Problems found in phase 2' below). A real space link carries transfer frames directly on RF, but here they are carried on UDP (the same way as CryptoLib ↔ radio-sim in NOS3).

### NOS3 integration: COSMOS ↔ CryptoLib ↔ S-band ↔ radio-sim ↔ cFS (2026-11-11, phase 2)

The ground software and flight software of NASA [NOS3](https://github.com/nasa/nos3) are connected to the network model. The default NOS3 location is `~/nos3`. Set another location with `NOS3_DIR`. The NOS3 source is not modified.

| Component | Version |
| --- | --- |
| NOS3 | v1.07.04 (tag `v1_07_04`, commit 4428de56) |
| 42 (included in NOS3) | commit 4ab8422 (2025-07-08) |
| cFS | cFE v7.0.0-rc4+dev370 (Draco), OSAL v6.0.0-rc4, PSP v1.6.0-rc4 |
| Ground software | COSMOS 4.5.0 (`ballaerospace/cosmos:4.5.0`) |
| NOS3 image | `ivvitc/nos3-64:20251107` |

COSMOS commands reach the flight software (cFS) through the firewall and the S-band radio segment, and cFS telemetry reaches COSMOS over the same path.

```
NOS3 ground SW (COSMOS, jn-gsw, L2) ─UDP 6010/6011─ mission operations control network firewall ─ CCSDS framing and security (CryptoLib, jn-crypto, L1)
   ─UDP 8010/8011─ ground station antenna/RF (INET) ≈ S-band ≈ satellite communication payload (INET) ─ on-board bus
   ─ NOS3 satellite radio (radio-sim, jn-nos3) ─NOS3 internal network─ flight SW cFS ─ 42 orbit and attitude, NOS Engine, 14 device simulators
```

| Element | Implementation |
| --- | --- |
| `jn-gsw` | COSMOS 4.5 CmdTlmServer (`ballaerospace/cosmos:4.5.0`). Started with `--network none` and connected only to INET. The screen is shown in a WSLg window |
| `jn-crypto` | CryptoLib standalone. TC: COSMOS 6010 → TC transfer frame (SCID 3) + SDLS → satellite 8010. TM: satellite 8011 → COSMOS 6011 |
| `jn-nos3` | NOS3 satellite radio (radio-sim): the NOS3 generic radio simulator. It is on the NOS3 internal network (`nos3-sc01`) and gets one more interface for INET (`attach: extra`: the Docker default route is kept and only the INET route is added) |
| NOS3 satellite internal components | `run.sh up` starts them with `nos3/nos3.sh onboard-up`: cFS (`core-cpu1`), 42, NOS Engine, time driver, device simulators (attitude, GPS, power, reaction wheels and so on). The clock and the 42 orbit are synchronised to the space segment (phase 3 below) |
| Policy flows | C1 COSMOS → CryptoLib 6010, C2 CryptoLib → COSMOS 6011, S3 CryptoLib → radio-sim 8010, S4 radio-sim → CryptoLib 8011. Path to block N12: COSMOS → radio-sim direct connection |

- **UDP rebuild** ([nos3/build_udp.sh](nos3/build_udp.sh)). The NOS3 source builds the CryptoLib ↔ radio-sim leg with TCP. The space link is connected only during a pass, so a CryptoLib that could not connect at start exited. So a copy with only the TCP flag set to 0, under the same compile options, is built in `runtime/nos3/`.
- **Other adjustments** (all in `nos3.sh`).
  - A copy of the radio-sim configuration is used (listen address 0.0.0.0).
  - CryptoLib keeps standard input open (`-dit`). When standard input was closed, it ran away to 97% CPU and 2.6 GB of logs.
  - COSMOS gets `--init` and its output folder is mounted separately.
  - The `jn-nos3` container waits with `--init sleep infinity`, and the radio-sim process is started with `docker exec`. So restarting NOS3 keeps the INET connection (`lab0`), and net-up does not need to run again.
- **Radio telemetry output.** In the NOS3 default configuration, cFS radio telemetry output is off. Turn it on with `nos3.sh enable-radio-tm`. `nos3.sh follow` (phase 3 below) turns it on automatically when a pass starts, and `run.sh flows` also calls this command once at start.
- **Downlink rate.** Downlink telemetry sends fixed-length CCSDS transfer frames (about 1,800 B including ASM) back to back at about 100 per second, and 87% of them are idle frames. So the downlink rate was set to 4 Mbps (at 1 Mbps the queue overflowed and even ARP was dropped).

**Problems found in phase 2**
- *Doppler overlap*: a telemetry datagram (about 1,790 B) is split into 2 IP fragments (1,500 B + 338 B) at the wired MTU of 1,500 and sent back to back from the queue. INET has no Doppler time compression, so while the satellite approaches, the second fragment arrives about 70 ns before the end of the first. The receiver dropped the first fragment as a bit error and did not receive the second (test network: 0/31 while approaching, normal while receding). `DtSpaceLinkMac` puts a 10 µs gap between back-to-back frames (40 bits at 4 Mbps).
- *Firewall and IP fragments*: from the second fragment on there is no UDP header, but the firewall tried to read the port (in the test network the run stopped, and with real bytes it blocked on a wrong port value). Now the first fragment decides whether to allow, and that decision applies to the other fragments of the same datagram (source, destination, protocol, identification). Fragments with no record of their first fragment being allowed are dropped without a drop log and only counted in `orphanFragmentsDropped`.
- *Real-time lag in Qtenv*: when telemetry bunched up right after AOS, Qtenv processing fell to 3,000 events per second (without the GUI, it keeps real time at 10,000 events per second). Sampling the stack with gdb showed 72% in canvas drawing. The drop indicator drew every dropped packet, including queue overflows, so the markers grew to thousands, and drawing → lag → frame bunching → more drops repeated. Now only the firewall's policy drops are drawn. Under the same 4,000-packet burst it used to stall (0.13 s of simulation in 8 s of real time) and now keeps real time.
- *Time base of the flow check*: pcap times are simulation time, but the NOS3 policy flow check compared them with real time and always counted 0. Now it records the pcap size right before the check and counts only records added after that.

Limits: the other COSMOS interfaces (DEBUG, CFDP, 42 ground truth, simulator control channel) send DNS queries to look up addresses outside the network model, and the firewall blocks these queries. ICMP errors for allowed UDP connections (IP fragment reassembly timeout and so on) are blocked with the reason `연결 상태 없음` (no connection state), because there is no netfilter RELATED handling.

### NOS3 42 orbit and clock synchronisation (2026-11-11, phase 3)

The NOS3 42 (orbit and attitude dynamics) computes the same orbit on the same time base as the INET satellite (`DtOrbitMobility`) and flight dynamics (FDS). So the GPS position cFS sends over the space link matches the position of the satellite that sends and receives signals in INET. [tools/space/nos3_sync.py](../tools/space/nos3_sync.py) does the synchronisation.

**Clock**
- NOS3 time = start time + ticks × 0.01 s. Ticks are counted from when the time driver sends its first tick.
- The time driver container is started in advance, waits inside until a given UTC time, and then runs the driver. This lines the first tick up with the start time.
- The delay from launch to the first tick (about 0.38 s) is measured from the GPS simulator record and corrected in the next run (`runtime/nos3/time.json`).

**Orbit**
- The network model orbit (defined in Earth-fixed coordinates) is converted to the inertial position and velocity (J2000) at the 42 start time and entered as RV in the 42 orbit file.
- The Earth-fixed ↔ inertial rotation is computed with 42's own code (GMST + precession and nutation, [tools/space/cwn42.c](../tools/space/cwn42.c)). Leaving out precession and nutation gives tens of km of offset.
- 42 computes unperturbed two-body motion, so the two orbits stay in agreement afterwards.

**Resync on every ▶▶**
- `nos3.sh follow` (started by `run.sh up`) restarts all NOS3 satellite internal components when the epoch in `runtime/scenario.json` changes (Qtenv ▶▶) (about 45 s; AOS is about 85 s after ▶▶).
- When the pass starts, it turns on radio telemetry output.
- Its log is `logs/nos3-follow.log`.

Check (2026-11-11): NOS3 time − real time was +0.014 s. On the NOS3 time base, the position difference between 42 and the network model orbit was 1 m radial and 1 m cross-track. The GPS position COSMOS received over the space link (21.454°N, 133.347°E) and the INET satellite position at the same time (21.447°N, 133.353°E) differed by 1.06 km (COSMOS values are in 1 km steps). The satellite, seen from the ground station, was then at azimuth 157°, elevation 11.7°, range 1,706 km. From GPS time to COSMOS reception took 0.5 s.

**Problems found in phase 3**
- *42 stuck at start-up (cause of GPS values of 0)*: 42 accepts its 17 IPC sockets one at a time, in order. The device simulators try to connect 5 times (5 s apart) and then give up. When 42 was restarted later than the device simulators, it waited on the first socket for 13 hours (0 s of CPU time). Now the device simulators start after 42 opens its first socket, and a configuration copy with retries raised to 180 (1 s apart) is used.
- *Clock stop on partial restart*: when only 42 and the device simulators were restarted, the NOS Engine time driver stopped sending ticks (it waited for a time receiver that had exited). So all NOS3 satellite internal components are restarted in the NOS3 start order (`scripts/ci_launch.sh`).
- *42 re-reading its own sent message, so the orbit went back to an earlier state*:
  - The reaction wheel simulator command (`SC[0].Whl[i].Tcmd`) has no end marker `[ENDMSG]`.
  - 42's `ReadFromSocket` reads past the received bytes into the buffer (an uninitialised stack array).
  - That buffer still held the EPS message 42 had sent one step earlier (`SC[0].qn`·`PosR`·`Orb[0].PosN`), so while updating its state 42 recomputed the reference orbit at the position one step earlier.
  - From about 20 s, when cFS starts sending wheel commands, the offset grew to 7 km (eccentricity 0.0015) in 5 minutes. 42 run alone, without wheel commands, was normal.
  - Worked around with a copy of the 42 IPC configuration, without modifying the NOS3 source. The EPS socket was moved after the thrusters so the last send is the star tracker, and the ground truth socket that sends the full state and the analysis file output were turned off.
  - After that the orbit radius stays at 6,928.137 km.
- *Tick delay when the time driver starts first*: before a time receiver (cFS and others) connected, ticks were not counted (1 s delay). So the receivers start first and the driver runs at the given time.

The original NOS3 time driver sends a tick when 10 ms have passed and resets its reference time to 'now'. The few µs overrun per tick add up, and it falls behind real time (2026-11-16: 0.78 s in 36 minutes, 6 km of 42 position offset). So a copy that sets the reference time to 'scheduled time + interval' is used (built by `nos3/build_udp.sh`, `runtime/nos3/lib/libnos_time_driver.so`). After the fix, the clock offset stayed at +0.097 s for 10 minutes. The remaining 0.1 s is the synchronisation error at start, and it is synchronised again on every ▶▶.

Limits: restarting NOS3 also reboots cFS (cFS state such as the telemetry output setting is reset). The 42 ground truth socket is off, so COSMOS does not receive the ground truth (SIM_42_TRUTH) (in this configuration it was never sent over the operational link).

### Space and OT equipment protocol emulators

The protocol emulators send and receive real protocol bytes. The values (satellite bus voltage, orbit, chamber pressure and so on) are simulated.

| Device | Zone | Role | Protocol and port |
| --- | --- | --- | --- |
| Satellite test control (CCS) `gn-ccs` | OT&E cluster L2 | Sends TC to the EGSE and receives TM. Sends results to the test business server (O1) | CCSDS space packet → 5001 |
| Facility SCADA `gn-scada` | OT&E cluster L2 | Reads the chamber PLC registers | Modbus/TCP function 3 → 502 |
| Satellite test equipment EGSE `gn-egse` | OT&E cluster L1 | Answers TC with TM (bus voltage, battery, temperature, mode) | CCSDS 5001 |
| Thermal vacuum chamber PLC `gn-tvac-plc` | OT&E cluster L1 | Provides pressure (log scale), temperature and pump stage registers | Modbus 502 |
| Satellite mission control (MCS) `jn-mcs` | Mission operations L2 | Sends TC to the FEP and reports to the operations business server (O4). When the satellite is out of view it prints "위성 링크 없음(LOS)" (no satellite link) | CCSDS → 5100 |
| Flight dynamics (FDS) `jn-fds` | Mission operations L2 | Sends antenna pointing commands | ACU text commands (line based) → 5200 |
| Ground station front-end processor (FEP) `jn-fep` | Mission operations L1 | Relays mission control TC to the satellite over the space link and returns the satellite TM. Decides AOS/LOS from the beacon | CCSDS 5100 · UDP 8010/8011 |
| Antenna control unit (ACU) `jn-acu` | Mission operations L1 | On receiving `POINT az el`, drives the INET ground station antenna and answers `ACU TRACK … err=<satellite direction error>` | 5200 · UDP 5201 |
| Satellite body (OBC) `jn-sat` | Mission operations L0 | Answers TC with TM and sends a beacon (sub-satellite latitude and longitude) every second | UDP 8010 |

The CCSDS format is a 6-byte primary header (version, type, APID, sequence number, length) + JSON data field. The secondary header and PUS services of real satellite ground systems are not implemented.

## Results (2026-11-10 to 11)

| Run | Result |
| --- | --- |
| Rehearsal without sudo (`scripts/rehearse-userns.sh`) | **31/31 passed, all 10 blocked flows confirmed by firewall drop logs** (`results/20261110-181004-Run-rehearsal`, rechecked after the display names were applied: `results/20261110-182437-Run-rehearsal`) |
| Real containers | **31/31 passed, all 10 blocked flows confirmed by firewall drop logs** (`results/20261110-183200-Run`, Qtenv Fast). DB flows are real `psql`, OT flows are real CCSDS, Modbus and ACU bytes. Drop logs: DT&E cluster boundary 24, OT&E cluster DMZ 18, OT&E cluster control network 13, mission operations DMZ 6. Screen: `qtenv-fast.png` |
| Real containers + DtRealTimeScheduler | **31/31 passed, 10/10 blocks confirmed by firewall drop logs** (`results/20261110-191451-Run`, Qtenv Fast). The drop log counts are the same as above |
| Rehearsal after adding the space segment | **34/34 passed, 11/11 blocks confirmed by firewall drop logs**. S1 (FEP → satellite TC) and S2 (satellite → FEP) crossed the S-band radio segment, and the FEP received 10 beacons in the 10 seconds after AOS. The O5 response of mission control includes the real sub-satellite point |
| Real containers + space segment | **34/34 passed, 11/11 blocks confirmed by firewall drop logs** (`results/20261110-204803-Run`, Qtenv Fast). The FEP decided AOS at a satellite elevation of about 8°. Pointing error 0.00–0.01°, 10 beacons in 10 seconds. Screen: `qtenv-space.png` |
| NOS3 integration, no GUI (Cmdenv) | **39/39 passed, 12/12 blocks confirmed by firewall drop logs** (`results/20261111-084546-Run-cmdenv-perf`). Kept real time (about 10,000 events per second). The COSMOS RADIO interface received about 18 telemetry packets per second: ADCS, magnetometer, reaction wheels, IMU, sun sensor, GPS, time HK |
| NOS3 integration, Qtenv Fast | **39/39 passed, 12/12 blocks confirmed by firewall drop logs** (`results/20261111-090417-Run`). Kept real time after AOS too (about 10,000 events per second, simsec/sec 1.00). Kept real time even when 4,000 packets were sent back to back from a NOS3 container. Observed C1 4, C2 236, S3 2, S4 645 |
| NOS3 phase 3 (42 orbit and clock sync), Qtenv Fast | **39/39 passed, 12/12 blocks confirmed by firewall drop logs** (`results/20261111-110919-Run`). 31 s after ▶▶ the follower synchronised NOS3, AOS came 82 s after ▶▶, and 36 s after that radio telemetry output turned on automatically. COSMOS GPS ↔ INET satellite 1.06 km. Kept real time (simsec/sec 1.00) |
| Pure simulation of the space link (`tests/space`) | Ideal tracking: received only while elevation is 5° or more (about 83–663 s), with loss only near the horizon. 15° azimuth error: received only near maximum elevation. Fixed at zenith: 0. Back-to-back sending at 1 ms intervals: 1000/1000. Other test items: 1,400 B frames, IP fragments (approaching and receding), orbit clock starting at run start |

**Problems found in the space segment rehearsal**
- All ACU pointing commands were handled as "알 수 없는 명령" (unknown command). `Packet::peekAllAsBytes()` also returned the headers that had already been removed (preamble, MAC, IP, UDP). Fixed with `peekDataAsBytes()`, which returns only the data part.
- S1 failed every time. The O6 flow probe just before it sent a fixed pointing angle (120°/30°) to the ACU, so the antenna moved 15–20° away from the satellite, and the S1 TC was sent outside the beam before FDS corrected it within a second. The O6 flow probe was changed to point at the current satellite direction. This shows that flow probes also change the state of operational equipment.

The rehearsal uses network namespace processes instead of containers. The OT equipment uses the same `ot_sim.py`, and the business services use Python HTTP and TCP listeners. The TAP, tc, INET and firewall paths are the same as in a real run.

### Why the first rehearsal was 26/31: INET 4.5.4 BPDU serialization bug

The policy flows crossing the L1 ring (O2, O3, O5, O6) and every policy flow after them timed out. The pcap of the mission operations control network firewall recorded 850,000 ARP broadcasts in 15 seconds (ring loop).

- A live run exchanges frames with the real kernel, so the FCS is computed for real (`**.fcsMode = "computed"`).
- In INET 4.5.4 `Ieee8021dBpduSerializer.cc` there is a `break;` right after `case BPDU_CFG:`, so the 31-byte BPDU body is not serialised. Uninitialised bytes of the buffer are sent, and the receiving switch drops the BPDU for an FCS error.
- As a result RSTP did not see its neighbour switches, and after the forwarding delay (about 15 seconds) all ports of the ring went to forwarding and a loop formed. Simulation time stopped at 15.7 seconds (CPU saturated), and the policy flows after that were not processed. The empty drop logs had the same cause.
- With `fcsMode = "declared"` (INET default) the bytes are not computed, so this bug does not show.

Fix: [tools/inet-patches/0001-bpdu-cfg-serializer.patch](../tools/inet-patches/0001-bpdu-cfg-serializer.patch) is applied to the isolated INET build ([tools/setup/build-inet-emu.sh](../tools/setup/build-inet-emu.sh) applies it automatically). The regression test is [tests/ring/test_rstp_ring.py](../tests/ring/test_rstp_ring.py). On a network that reproduces the ring, it checks that the BPDU FCS matches the serialised bytes and that there is no loss after convergence.

**Ring convergence time**: INET RSTP has no proposal/agreement handshake, so it forwards after migrateTime 3 s + forwardDelay 6 s × 2 ≈ 15 s. For about 15 seconds after the simulation starts, the L1 devices (EGSE, PLC, FEP, ACU) cannot be reached. That is why "통신 실패: timed out" (communication failed) appears in the first lines of the OT equipment logs.

## Running

Start from the repository root. The first command moves into the `live_ot` folder, and the commands after it are relative to this folder.

First start the containers and NOS3. If there is no NOS3 UDP copy, `run.sh up` builds it once the first time (within a minute). To build it in advance, run `./nos3/build_udp.sh`.

```bash
cd live_ot
./scripts/run.sh up
```

```bash
sudo simulations/generated/net-up.sh
```

```bash
./scripts/run.sh sim Qtenv
```

In Qtenv, run with **Fast (▶▶, F6)** and check that ▶▶ is selected in the toolbar. Normal Run (▶, F5) draws an animation for every packet, so it falls behind real time, and TCP timeouts can follow.

> In the real run on 2026-11-10, running in Run mode made the containers print "No route to host". The cause was the INET real-time scheduler. While the simulation was behind, it did not read the TAP, so of about 200 frames sent by a container only 10 were read. This is now fixed with [DtRealTimeScheduler](../model/src/DtRealTimeScheduler.h). It reads the TAP every 1 ms even while behind. On an overloaded test network, the original read 0/200 and the fixed version 200/200 ([tests/realtime](../tests/realtime/test_realtime_scheduler.py)). Run mode also reads the frames now, but it still falls behind real time, so use Fast.

Run the web console from another terminal at the repository root (its default target is live_ot).

```bash
./console/run.sh
```

`run.sh up` also starts the NOS3 follower (`nos3.sh follow`). To start or restart it separately, run `./scripts/run.sh follow`.

Run the policy flow check (flow probes) from the `live_ot` folder at least 20 seconds after the simulation starts. Outside the pass (about 90–670 s after start), the space link and NOS3 policy flows are skipped.

```bash
./scripts/run.sh flows once
```

To stop, close Qtenv first and run the following from the `live_ot` folder.

```bash
sudo simulations/generated/net-down.sh
```

```bash
./scripts/run.sh down
```

## Sending packets by hand

Choose a container in the Shell tab of the web console and open a shell. Every packet sent from the shell goes through the network model and the firewalls. The results show at once in the Qtenv link arrows, the firewall counts and the Packets tab of the web console. The commands below were checked in the real run on 2026-11-10.

### Addresses

| Organisation | Zone | Nodes (addresses) |
| --- | --- | --- |
| DT&E cluster | L4 Enterprise business network | business request client `10.10.40.10` · development business server `10.10.41.10` · development file store `10.10.42.10` · development DB `10.10.42.20` |
| OT&E cluster | L3.5 DMZ | test DMZ relay `10.20.35.10` |
| OT&E cluster | L3 Operations management network | test business server `10.20.30.10` · test file store `10.20.31.10` · test DB `10.20.31.20` |
| OT&E cluster | L2 Supervisory control network | satellite test control (CCS) `10.20.20.10` · facility SCADA `10.20.20.11` |
| OT&E cluster | L1 Basic control network | satellite test equipment EGSE `10.20.10.10` (5001) · thermal vacuum chamber PLC `10.20.10.11` (502) |
| Mission operations | L3.5 DMZ | release DMZ relay `10.30.35.10` |
| Mission operations | L3 Operations management network | operations business server `10.30.30.10` · operations file store `10.30.31.10` · operations DB `10.30.31.20` |
| Mission operations | L2 Supervisory control network | satellite mission control (MCS) `10.30.20.10` · flight dynamics (FDS) `10.30.20.11` |
| Mission operations | L1 Basic control network | ground station front-end processor (FEP) `10.30.10.10` (5100) · antenna control unit (ACU) `10.30.10.11` (5200) · ground station antenna/RF (INET) `10.30.10.5` (pointing commands UDP 5201) |
| Mission operations | L0 Space segment | satellite body (OBC) `10.30.1.10` (UDP 8010). Only the FEP reaches it, through the ground station antenna/RF |

The gateway of each zone is `.1` (the address of that zone's firewall). Business servers, file stores and DMZ relays answer HTTP on 443, and DBs answer on 5432 (PostgreSQL).

### Business containers (DT&E cluster, DMZ, L3): busybox tools and psql

| Purpose | Command (from the development business server shell) | Result checked |
| --- | --- | --- |
| Gateway response | `ping -c 3 10.10.41.1` | 3/3, round trip 2–11 ms |
| Other subnet in the same zone | `ping -c 3 10.10.42.20` | 3/3. It goes through the firewall but passes because it is the same zone |
| Hops on the way | `traceroute -n 10.10.42.20` | `10.10.41.1` → `10.10.42.20` |
| ping to another zone | `ping -c 2 -W 2 10.20.35.10` | 0/2. The DT&E cluster boundary firewall blocks ICMP (left in the drop log) |
| Allowed HTTP | `wget -q -O - http://10.20.35.10:443/hello` | `placeholder test-gw …` (F1) |
| HTTP blocked by policy | `wget -q -T 4 -O - http://10.20.30.10:443/` | `download timed out` (N1, firewall block) |
| Raw HTTP bytes | `printf 'GET /raw HTTP/1.0\r\n\r\n' \| nc -w 3 10.10.42.10 443` | Prints the response headers and body as they are |
| Real SQL | `psql -h 10.10.42.20 -U postgres -c "create table if not exists memo(id serial, msg text); insert into memo(msg) values ('INET 경유 ' \|\| now()); select * from memo order by id desc limit 3;"` | The inserted rows are returned. The packet details of the web console show the SQL statement |
| Gateway MAC | `arping -c 2 -I lab0 10.10.41.1` | INET firewall interface MAC (`0a:aa:…`) |
| Bulk transfer | Receiver (development file store shell): `nc -lk -p 9000 > /dev/null`<br>Sender: `time sh -c "dd if=/dev/zero bs=1024 count=2000 \| nc -w 2 10.10.42.10 9000"` | About 3.5 s for 2 MB (including the `-w 2` wait). In Qtenv the arrow on that link stays visible |

- Inside one zone every port passes. Firewall rules apply only to traffic between zones.
- Between zones only the TCP ports the policy (`sot/ot_target/policy.yaml`) allows pass. Other ports, ping and traceroute (UDP) are blocked by the firewall.

### OT and space equipment containers (L1, L2): python3 only

Use `python3 /sim/ot_sim.py <command>`. These containers have no ping or nc.

| Purpose | Command (shell of the source node) | Result checked |
| --- | --- | --- |
| Send TC to the satellite test equipment | CCS: `python3 /sim/ot_sim.py tc 10.20.10.10 5001 HK_REQ PWR_ON` | `TC HK_REQ → TM {"bus_v": 27.96, "batt_soc": 66.2, …}` |
| Send TC to the satellite (through the ground station) | MCS: `python3 /sim/ot_sim.py tc 10.30.10.10 5100 PING ADCS_STATUS` | Orbit and power TM |
| Read chamber PLC registers | SCADA: `python3 /sim/ot_sim.py regs 10.20.10.11` | `챔버 압력 1.00e-05 mbar` (chamber pressure), temperature, pump stage |
| Antenna pointing | FDS: `python3 /sim/ot_sim.py point 10.30.10.11 135 45` | `ACU TRACK az=135.00 el=45.00` |
| L2 → L3 report | CCS: `python3 /sim/ot_sim.py http 10.20.30.10 /my-report` | `placeholder test-api …` (O1) |
| TC blocked by policy | From the CCS in the OT&E cluster to the FEP in mission operations: `python3 /sim/ot_sim.py tc 10.30.10.10 5100 PING` | `실패: timed out` (failed; firewall block) |
| Send a string to any port | Receiver (EGSE shell): `python3 /sim/ot_sim.py listen 7000`<br>Sender (chamber PLC shell in the same L1): `python3 /sim/ot_sim.py send 10.20.10.10 7000 챔버 경보 테스트` | `보냄 24 B · 받음 6 B: 'ok 24'` (sent 24 B · received 6 B) |
| Send to the same port from another zone | From the CCS: `python3 /sim/ot_sim.py send 10.20.10.10 7000 hello` | `실패: timed out` (failed; L2 → L1 allows only 5001) |

### Space segment (satellite)

| Purpose | Command (shell of the source node) | Output |
| --- | --- | --- |
| Current satellite position | FDS: `python3 /sim/ot_sim.py pass` | Elevation, azimuth, range, sub-satellite point. When out of view, the time to the next AOS (seconds) |
| Send TC over the space link | FEP: `python3 /sim/ot_sim.py udptc 10.30.1.10 8010 PING` | When the satellite is in view and the antenna points at it, TM (satellite position). Otherwise `timed out` |
| Link state | FEP: `python3 /sim/ot_sim.py tc 127.0.0.1 5100 LINK_STATUS` | `{"link": "AOS", "beacons_10s": 10, …}` |
| From mission control to the satellite | MCS: `python3 /sim/ot_sim.py tc 10.30.10.10 5100 PING` | Satellite TM relayed by the FEP, or `{"link": "LOS"}` |
| Pointing error injection | FDS: `python3 /sim/ot_sim.py bias 15` (clear: `bias 0`) | The ground station label in Qtenv turns red (error > 3.2°). Except at high elevation, the FEP decides LOS. The actual pointing error is azimuth 15° × cos(elevation) |
| Send from mission control directly to the satellite | MCS: `python3 /sim/ot_sim.py udptc 10.30.1.10 8010 X` | `timed out` (N11, blocked by the mission operations control network firewall) |
| Device logs | On the host: `docker logs -f jn-fep` | `AOS: 위성 신호 획득` (satellite signal acquired), `LOS: 위성 신호 상실` (satellite signal lost) |

### NOS3 (COSMOS, cFS)

Run from a host terminal, relative to the `live_ot` folder. Commands and telemetry are delivered only during a pass.

| Purpose | Command | Output |
| --- | --- | --- |
| COSMOS reception count over the space link | `./nos3/nos3.sh status` | Byte and packet counts of the RADIO interface, count and last reception time per telemetry packet |
| Send a command to cFS | `./nos3/nos3.sh cmd 'CFS_RADIO TO_NOOP'` | `sent: …`. The Packets tab of the web console shows COSMOS → CryptoLib 6010 and space link 8010 packets |
| Turn on radio telemetry output | `./nos3/nos3.sh enable-radio-tm` | `radio TM enabled`. S4 and C2 traffic continues after that |
| COSMOS tool set | `./nos3/nos3.sh gui` | COSMOS Launcher window (command sending, packet viewing) |
| Whether the 42 and INET orbits agree | `./nos3/nos3.sh sync` | `NOS3 시각 − 벽시계 +0.010 s · 42 ↔ 우리 궤도(INET·FDS) 위치 차 0.45 km` (NOS3 time − wall clock, position difference between 42 and our orbit (INET, FDS); includes the 0.25 s GPS sample and recording delay) |
| Resync NOS3 to the current orbit time | `./nos3/nos3.sh pass` | Takes about 45 s. Normally the follower runs it automatically on ▶▶ |
| 42 3D screens | On by default (42 Cam, 42 Map, 42 Unit Sphere Viewer windows) | 42 Map shows the ground station (`Ground station`) and the satellite ground track. To turn them off, run `NOS3_42_GRAPHICS=0 ./scripts/run.sh follow` and then `NOS3_42_GRAPHICS=0 ./nos3/nos3.sh pass` (the 42 screens use about 80% of one more CPU core) |
| cFS log | `docker logs -f sc01_nos_fsw` | Events of the app that received the command (for example `TO 3: Recvd ENABLE_OUTPUT cmd`) |

### Where to check

- **Qtenv**: shows an arrow for 2 seconds on each link a packet crossed (colours in 'Qtenv screen' below). Packets a firewall dropped by policy are shown as a red packet marker for 4 seconds, and the `차단` (blocked) count above the firewall goes up.
- **Web console Packets tab**: selecting a row shows the fields by layer (including SQL statements, CCSDS TC/TM and Modbus register values). Blocked attempts are shown as red rows (firewall, zone, reason). [Packets] in the Nodes tab shows only that node's packets.
- **Wireshark**: download a pcap with [Download pcap] in the Packets tab of the web console, or connect a live stream per observation point to Wireshark ([console/README.md](../console/README.md)).

## In-band command path (NOS3 commands through the network model)

Commands sent from the satellite mission control (MCS) shell reach the satellite through the network model.

```
jn-mcs shell ──TCP 7701 (O7, mission operations control network)──▶ COSMOS command relay (gsw_relay.rb) ──▶ COSMOS ──UDP 6010 (C1)──▶ CryptoLib
  ──UDP 8010 (S3)──▶ ground station RF ⟿ space link ⟿ satellite RF ──▶ NOS3 radio-sim ──▶ cFS
```

- MCS shell: `python3 /sim/ot_sim.py nos3 10.30.20.12 7701 'CFS_RADIO TO_NOOP'` (in the quick commands of the Shell tab of the web console)
- Host: `./live_ot/nos3/nos3.sh send 'CFS_RADIO TO_NOOP'`, `./live_ot/nos3/nos3.sh send-tm-on`
- The COSMOS command relay accepts only commands on its allow list. Commands that do not change the satellite state are NOOP to radio path targets (`*_RADIO`) and telemetry output on, resume and pause. Commands that change the satellite state are the five of the mission operations scenario (judgment tests T-0120·T-0121), with limited argument ranges: power switch 1 on (star tracker power), star tracker use, attitude target (inertial quaternion), pointing mode (sun pointing, inertial pointing), file downlink (CFDP unacknowledged mode, files under `/data`). The relay is started together by `nos3.sh container jn-gsw` and restarted with `nos3.sh relay`. Check its log with `docker logs jn-gsw`
- The observation point `jn_sup_sw.pcap` (mission operations control network switch, received frames only) was added so the MCS ↔ COSMOS leg is shown in the Packets tab and graph of the web console. This pcap is created from new runs on
- Policy: O7 (MCS → COSMOS 7701, allowed), N17 (attacker host → COSMOS 7701, blocked). There are currently 47 policy flows (including the paths to block N1–N19)
- `nos3.sh cmd` (out-of-band management path, run inside the COSMOS container) and the automatic telemetry output turn-on of `nos3.sh follow` were not changed. The NOS3 tab of the web console shows the two paths separately as `In-band`·`Out-of-band`

## Qtenv screen

- The name under an icon is the SoT name (`display-name`). Examples: `"Ops control firewall"`, `"Mission control (MCS)"`. `run.sh sim Qtenv` sets the Qtenv name format to "display name" and closes inspector windows left open from the previous run ([tools/qtenv/qtenv_prefs.py](../tools/qtenv/qtenv_prefs.py)).
- Hovering over a device shows its type and function as a tooltip (for example "Orbit determination and antenna pointing system — Computes the satellite position and derives the antenna pointing direction (azimuth and elevation)"). The generator reads the sentences from [sot/ot_target/explain.yaml](../sot/ot_target/explain.yaml), and the web console uses the same sentences.
- Zone plate colour = Purdue level. The plate name is followed by the description of that level (`levels.hint` in `explain.yaml`). Examples: `OT&E cluster · L1 Basic control network — Controllers that control the equipment directly`, `Mission operations · L3.5 DMZ — External connections are allowed only up to here`. The legend at the top left is also read from `explain.yaml` (`qtenv_legend`).
- `허용 N · 차단 M · 연결 K` (allowed · blocked · connections) above a firewall = live counts. The block markers draw only policy drops, not queue overflows or ARP failures (the reason is in 'Problems found in phase 2' above; filter test: [tests/visual](../tests/visual/test_drop_filter.py)).
- Link arrow colours: blue = HTTP 443, green = PostgreSQL 5432, purple = CCSDS, Modbus and ACU, orange = space link (UDP 8010/8011), grey = other (ARP, ping and so on).
- The label of the satellite communication payload = whether contact is possible, and the satellite direction, elevation and range (for example `위성 보임 · 교신 가능` / `남동쪽 하늘 20.3° 높이 · 1301 km`, that is satellite visible · contact possible / south-east sky at 20.3° · 1301 km; below the horizon `위성 지평선 아래 · 교신 불가`, satellite below the horizon · no contact).
- The label of the ground station = antenna pointing direction and the pointing error against the satellite direction (for example `안테나: 남동쪽 150° · 높이 20° · 위성과 0.2° 어긋남`, antenna: south-east 150° · elevation 20° · 0.2° off the satellite). When the pointing error exceeds the tolerance, it turns red and "(빔 밖)" (out of beam) is added. Before ▶▶ is pressed, it shows "궤도 시계 대기 중" (orbit clock waiting).
- To show module names (`jn_fw_ctl` and so on), right-click on the canvas → Submodule Name Format.

## Synchronisation between the simulation and the containers

- The only network path of a container is INET. Containers are started with `--network none`, and the `lab0` interface is connected to a TAP with tc to reach INET.
- The real-time scheduler (`dtwin::DtRealTimeScheduler`, based on INET `RealTimeScheduler`) synchronises simulation time to real time. Pausing Qtenv also stops communication between containers.
- NOS3 (cFS, 42, device simulators) runs on its own clock (NOS Engine ticks). This clock is synchronised to real time (phase 3, offset about 0.01 s). If INET falls behind, the clock relative to NOS3 drifts too.
- The CPU time of containers (service processing, DB queries) is real time that is not simulated. If the simulation falls behind real time (for example the ring loop above, Qtenv Run mode), delays get larger than in reality. Even while behind, container frames are read every 1 ms (DtRealTimeScheduler). If there was lag, `DtRealTimeScheduler: 뒤처진 동안 외부 입력 읽기 N회 …` (external input reads while behind: N) is written to `sim.log` at the end of the run.

## Files

| Path | Contents |
| --- | --- |
| `scripts/run.sh` | gen, up, follow, sim, flows, down, status |
| `scripts/env.sh` | Shared environment (sourced by the other scripts): OMNeT++ and INET paths, images, folders, `ipof`·`sotip` |
| `scripts/rehearse-userns.sh`, `scripts/rehearse-inner.sh` | Rehearsal without sudo. The first creates the namespaces and runs the second (the main part) inside them |
| `services/ot_sim.py` | Space and OT equipment protocol emulator (servers, clients, flow probes, manual commands). Includes the satellite body (sat), the FEP space link relay and the orbit equations |
| `nos3/nos3.sh` | NOS3 integration: onboard-up/down, pass, follow, sync, boundary containers (container), cmd, enable-radio-tm, status, gui |
| `../tools/space/nos3_sync.py`, `../tools/space/cwn42.c` | NOS3 clock and 42 orbit sync: device simulator configuration copies, 42 input copies (start time, orbit RV, IPC order), clock and position offset measurement. Tests in `tests/nos3` |
| `nos3/build_udp.sh` | Builds UDP copies of CryptoLib standalone and the radio-sim plugin in `runtime/nos3/` |
| `runtime/` | Files created during a run: `scenario.json` (orbit epoch, read by containers), NOS3 UDP copies, COSMOS output |
| `space.yaml` | Space segment scenario: ground station position, orbit, mask angle, noise. Used by both INET (`generated/space.ini`) and the containers (`runtime/scenario.json`) |
| `tools/flows.py` | Policy flow check (flow probes). For allowed flows it checks connection success; for blocked flows it checks that connection failure and the firewall drop log agree |
| `tools/node_banner.py` | Start banner of the web console shell |
| `tools/write_manifest.py` | Writes `results/<run>/manifest.json` for every run: hashes of inputs, generated files and the INET build, container images |
| `console.yaml` | Web console settings: 10 observation point pcaps (2 WAN cores, 5 firewalls, mission operations control network switch, 2 ground station and satellite RF), drop logs |
| `simulations/omnetpp.ini` | Real-time scheduler (`dtwin::DtRealTimeScheduler`), pcap observation points, visualisation |
| `simulations/generated/` | Generated files (do not edit by hand): NED, configurator XML, firewall rules, display names, TAP bindings, net-up/down |

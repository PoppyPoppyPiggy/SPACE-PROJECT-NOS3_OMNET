# Experiment guide

A guide to hands-on exercises the user performs on a running live_ot (25 containers + Qtenv). Run the commands from the repository root. Check the results in three places.

- **Web console** (the address printed by `./console/run.sh`): Packets tab (decoding by layer), NOS3 tab, node details in the Nodes tab
- **Qtenv**: arrows on links, allow and block counts on firewalls, ground station antenna pointing angle and satellite elevation
- **Firewall block records**: `live_ot/results/<run>/*-drops.csv` (the latest run is `live_ot/results/LATEST`)

For preparation, follow [Quick start in the README](../README.md#quick-start). The example results are copied unchanged from the output of the 2026-11-16 run.

## Containers and addresses

| Container | Address | Zone | Role |
| --- | --- | --- | --- |
| `workload-driver` | 10.10.40.10 | DT&E cluster L4 | Business request client |
| `atk-it` | 10.10.40.11 | DT&E cluster L4 | Attacker host (for security tests, compromise assumption) |
| `dev-api` | 10.10.41.10 | DT&E cluster L4 | Development business server |
| `dev-objects` | 10.10.42.10 | DT&E cluster L4 | Development file store (HTTP 443) |
| `dev-db` | 10.10.42.20 | DT&E cluster L4 | Development DB (PostgreSQL 5432) |
| `test-gw` | 10.20.35.10 | OT&E cluster L3.5 DMZ | Test DMZ relay |
| `test-api` | 10.20.30.10 | OT&E cluster L3 | Test business server |
| `test-objects` | 10.20.31.10 | OT&E cluster L3 | Test file store |
| `test-db` | 10.20.31.20 | OT&E cluster L3 | Test DB |
| `gn-ccs` | 10.20.20.10 | OT&E cluster L2 | Satellite test control (CCS) |
| `gn-scada` | 10.20.20.11 | OT&E cluster L2 | Facility SCADA |
| `gn-egse` | 10.20.10.10 | OT&E cluster L1 | Satellite test equipment EGSE (CCSDS 5001) |
| `gn-tvac-plc` | 10.20.10.11 | OT&E cluster L1 | Thermal vacuum chamber PLC (Modbus 502) |
| `rel-gw` | 10.30.35.10 | Mission operations L3.5 DMZ | Release DMZ relay |
| `ops-api` | 10.30.30.10 | Mission operations L3 | Operations business server |
| `ops-objects` | 10.30.31.10 | Mission operations L3 | Operations file store |
| `ops-db` | 10.30.31.20 | Mission operations L3 | Operations DB |
| `jn-mcs` | 10.30.20.10 | Mission operations L2 | Satellite mission control (MCS) |
| `jn-fds` | 10.30.20.11 | Mission operations L2 | Flight dynamics (FDS) |
| `jn-gsw` | 10.30.20.12 | Mission operations L2 | NOS3 ground software (COSMOS) |
| `jn-fep` | 10.30.10.10 | Mission operations L1 | Ground station front-end processor (FEP, CCSDS 5100) |
| `jn-acu` | 10.30.10.11 | Mission operations L1 | Antenna control unit (ACU 5200) |
| `jn-crypto` | 10.30.10.12 | Mission operations L1 | CCSDS framing and security (CryptoLib) |
| `jn-sat` | 10.30.1.10 | Space segment L0 | Satellite body (OBC, UDP 8010) |
| `jn-nos3` | 10.30.1.11 | Space segment L0 | NOS3 satellite radio (radio-sim) |

Open a container shell in the Shell tab of the web console, or with `docker exec -it <container> sh`. All traffic sent from a shell also goes through the network model.
The OT and space equipment containers have a manual command tool: `python3 /sim/ot_sim.py` (run without arguments, it prints its usage).

## Using the DBs

Each of the three organisations has one PostgreSQL 16. The user is `postgres` with no password (trust authentication for the experiment). The only connections the policy allows are business server → DB within the same organisation.

| DB | Address | Allowed connection (policy flow) |
| --- | --- | --- |
| `dev-db` | 10.10.42.20 | `dev-api` → `dev-db` (F0c) |
| `test-db` | 10.20.31.20 | `test-api` → `test-db` (F3b) |
| `ops-db` | 10.30.31.20 | `ops-api` → `ops-db` (F6e) |

```bash
docker exec -it dev-api psql -h 10.10.42.20 -U postgres          # connection through the network model
```

```bash
docker exec -it dev-db psql -U postgres                           # directly inside the DB container (does not cross the network)
```

## Hands-on 1. Write and read the business DB

From the development business server, create a table in the development DB, insert a row and query it (flow F0c).

```bash
docker exec dev-api psql -h 10.10.42.20 -U postgres \
  -c "create table if not exists satellite_tests(id serial primary key, item text, result text, at timestamptz default now());" \
  -c "insert into satellite_tests(item, result) values ('열진공 시험 1차', '통과') returning id, item, result;" \
  -c "select item, result from satellite_tests order by id desc limit 3;"
```

- **Check:** type `satellite_tests` in the search box of the console Packets tab. When you select a row, the PostgreSQL layer shows the actual SQL.
- **Same way:** `test-api` → `test-db` (10.20.31.20), `ops-api` → `ops-db` (10.30.31.20).

## Hands-on 2. Direct connection to another organisation's DB (blocked)

The test business server (OT&E cluster) tries to connect directly to the development DB (DT&E cluster). The connection is not in the policy, so the OT&E cluster DMZ firewall drops the packets.

```bash
docker exec test-api sh -c 'PGCONNECT_TIMEOUT=5 psql -h 10.10.42.20 -U postgres -c "select 1"'
```

```bash
grep -h '10.20.30.10,10.10.42.20' "$(cat live_ot/results/LATEST)"/*-drops.csv | tail -2
```

Example result (the last field `허용 규칙 없음` means "no allow rule"):

```
psql: error: connection to server at "10.10.42.20", port 5432 failed: timeout expired
6518.88873192,gn_fw_idmz,gn-ops,gn-ent,10.20.30.10,10.10.42.20,6,48056,5432,허용 규칙 없음
```

- **Check:** the console Packets tab also shows a red block row (firewall, ingress and egress zones, reason). In Qtenv, the block count on the OT&E cluster DMZ firewall goes up.
- **More:** try the blocked flows N1–N19 of the policy (`sot/ot_target/policy.yaml`) one by one. You can also run them flow by flow with [Send] in the Network policy table of the console Scenarios tab.

## Hands-on 3. File store and requests through the DMZ

```bash
docker exec dev-api wget -qO- -T 6 http://10.10.42.10:443/hello       # file store in the same organisation (F0b)
```

```bash
docker exec dev-api wget -qO- -T 6 http://10.20.35.10:443/report      # DT&E cluster → WAN → test DMZ relay of the OT&E cluster (F1)
```

- 443 is temporary HTTP without TLS. The response (`placeholder dev-objects …`) and the request line are shown in plain text in the packet details.
- **Check:** in the console network graph (full view), the links on the path are highlighted in blue. The tooltip of the packet row shows the policy flow number (`F0b`, `F1`).

## Hands-on 4. Read the thermal vacuum chamber PLC (Modbus/TCP)

```bash
docker exec gn-scada python3 /sim/ot_sim.py regs 10.20.10.11
```

Example result (register values are converted to pressure and temperature; the tool prints Korean labels, here shroud temperature and vacuum pump = high vacuum):

```
[2] 슈라우드 온도     686 → -31.4 °C
[3] 진공 펌프         2 → 고진공
```

- **Check:** the Modbus decoding in the console Packets tab (`Register response · Chamber pressure …`).
- **Block check:** connecting to the PLC from OT&E cluster L3 (`test-api`) is blocked (flow N7): `docker exec test-api nc -w 5 10.20.10.11 502 </dev/null`.

## Hands-on 5. Satellite test commands (CCSDS TC/TM)

```bash
docker exec gn-ccs python3 /sim/ot_sim.py tc 10.20.10.10 5001 HK_REQ      # satellite test control → EGSE (O2)
```

```bash
docker exec jn-mcs python3 /sim/ot_sim.py tc 10.30.10.10 5100 HK_REQ      # mission control → FEP → satellite (O5)
```

Example result:

```
TC HK_REQ → TM {"bus_v": 28.29, "batt_soc": 85.4, "obc_temp_c": 24.5, "mode": "TEST", "ack": "HK_REQ", "tc_seq": 0}
TC HK_REQ → TM {"link": "LOS", "ack": "HK_REQ", "tc_seq": 0}
```

- The FEP relays the received TC to the satellite over the space link (UDP 8010). When the satellite is below the horizon, it answers `{"link": "LOS"}`. During a pass, it receives the satellite's TM (position, power).
- **Check:** the CCSDS layer in the console packet details (APID, sequence number, data).

## Hands-on 6. Antenna pointing error injection

Flight dynamics (FDS) computes the satellite direction every second and sends it to the antenna control unit (ACU). With an error added to the pointing azimuth, the antenna points away from the satellite and the link drops even during a pass.

```bash
docker exec jn-fds python3 /sim/ot_sim.py bias 20     # azimuth error 20°
```

```bash
docker exec jn-fds python3 /sim/ot_sim.py bias 0      # back to normal ("FDS 지향 오차 끔", FDS pointing error off)
```

- **Check (during a pass):** the pointing error in the Qtenv ground station text grows, and the FEP command of hands-on 5 answers `LOS`. In the console NOS3 tab, the count of TM frames received by the ground station stops going up.
- **Direct pointing:** `docker exec jn-fds python3 /sim/ot_sim.py point 10.30.10.11 180 30` → `ACU TRACK az=180.00 el=30.00 err=…`. FDS overwrites it again one second later.

## Hands-on 7. Space link (inside and outside the pass)

```bash
docker exec jn-fep python3 /sim/ot_sim.py pass                      # current satellite elevation, azimuth and range
```

```bash
docker exec jn-fep python3 /sim/ot_sim.py udptc 10.30.1.10 8010 PING   # FEP → satellite UDP TC
```

- **Outside the pass:** `실패: timed out` (failed: the Earth blocks the signal, so it does not arrive).
- **During a pass:** the satellite's TM response is received. The satellite pass clock at the top of the console shows the time to the next pass, and the pass band under the graph shows the maximum elevation.
- The pass starts about 90 seconds after Qtenv ▶▶ and lasts about 10 minutes. Change the scenario in `live_ot/space.yaml` (orbit, ground station position, mask angle).

## Hands-on 8. Send a NOS3 command (authorised path)

Send a command from COSMOS to cFS. The command goes COSMOS → firewall → CryptoLib → ground station antenna → S-band → radio-sim → cFS.

- **Web console:** [Send NOOP command] in the NOS3 tab
- **Command line:**

```bash
./live_ot/nos3/nos3.sh cmd 'CFS_RADIO TO_NOOP'
```

- **COSMOS screen:** open the COSMOS Launcher with `./live_ot/nos3/nos3.sh gui`, and choose a `CFS_RADIO` command in Command Sender.

Check it in the 'Uplink: operator command → satellite' and 'Progress by command' tables of the NOS3 tab. Below is the result of commands sent while the satellite was below the horizon in the 2026-11-16 run.

| Segment | Count |
| --- | --- |
| COSMOS → CryptoLib commands | 5 |
| TC frames sent by the ground station RF | 5 |
| TC frames received by the satellite | 4 (the last NOOP was lost on the space link and shows as not delivered) |

When sent during a pass, the count of TC frames received by the satellite goes up and the command shows as delivered. The packet details show the TC transfer frame (spacecraft ID, virtual channel, frame sequence), the SDLS security header (SPI, IV) and the cFS command (name, function code, arguments).

## Hands-on 9. NOS3 command injection from another container (blocked)

The same cFS command bytes (TO_NOOP, 8 B) are sent to CryptoLib from satellite mission control (`jn-mcs`) instead of COSMOS. The firewall rule allows only `jn-gsw` → `jn-crypto:6010`.

```bash
docker exec jn-mcs python3 -c "
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.sendto(bytes.fromhex('1880c00000010000'), ('10.30.10.12', 6010))
print('보냄: TO_NOOP 8 B → 10.30.10.12:6010')"
```

```bash
grep -h '10.30.20.10,10.30.10.12' "$(cat live_ot/results/LATEST)"/*-drops.csv | tail -1
```

Example result:

```
6547.875934463,jn_fw_ctl,jn-sup,jn-ctl,10.30.20.10,10.30.10.12,17,42194,6010,허용 규칙 없음
```

- The command is dropped at the mission operations control network firewall and does not arrive at CryptoLib. The command count in the NOS3 tab does not go up either.
- **Byte layout:** `1880` (MID 0x1880, Telemetry Output (TO) app command) `c000` (sequence flags, sequence 0) `0001` (data length − 1) `00` (function code 0 = NOOP) `00` (checksum).
- **More:** send from another zone (for example `gn-ccs` in the OT&E cluster). There are several firewalls on the path, and the first one blocks it.

## Hands-on 10. Follow NOS3 telemetry

cFS radio telemetry output is off each time cFS starts. The follower started by `run.sh up` (`nos3.sh follow`) turns it on automatically when the elevation exceeds 8° (mask angle + 3°) during a pass. To turn it on by hand, use one of the following.

- **Web console:** [Turn on telemetry output] in the NOS3 tab
- **Command line:**

```bash
./live_ot/nos3/nos3.sh enable-radio-tm
```

```bash
./live_ot/nos3/nos3.sh status       # telemetry COSMOS received over the space link: count and last reception time per packet
```

```bash
./live_ot/nos3/nos3.sh sync         # clock and position difference between NOS3 (42) and the simulation orbit
```

**'Downlink: satellite telemetry (TM) → COSMOS' in the NOS3 tab** counts the TM frames sent by the satellite, the TM frames received by the ground station, and the telemetry that arrived at COSMOS. Below is an example from the 2026-11-16 run.

| Segment | Count | Against the previous segment |
| --- | --- | --- |
| TM frames sent by the satellite | 535,291 | |
| TM frames received by the ground station | 14,716 | 2.7% (the satellite also sends outside the pass) |
| CryptoLib → COSMOS telemetry | 2,535 | 17% (packet count / frame count, not a loss rate) |

- Of the frames that arrived at the ground station, about 1.5% lost their second IP fragment on the space link. CryptoLib cannot process a frame whose IP fragment was lost either.
- The rest of the difference is not loss. Most TM frames are idle frames with no telemetry to send, and the last row is a packet count, not a frame count. Experiment E6 (`python3 experiments/e6_impact.py`) compares MID and sequence numbers to count how many of the packets received by the ground station arrived at COSMOS. In the 2026-11-24 run, all 10,854 arrived.
- The lower the pass elevation, the more frames are lost to bit errors (counted by skips in the master channel frame count).
- **Packet details:** decoding goes down to the cFS telemetry fields inside the TM frame. For example, `NOVATEL_OEM615_DATA_TLM` holds the GPS position computed by 42 (ECEF, latitude and longitude, altitude).
- **NOS3 windows:** the 42 3D windows (Cam, Map) and the COSMOS window appear on the WSLg desktop. On the 42 map, the time the satellite passes over the ground station (Ground station) is the same as the pass in Qtenv.

## Hands-on 11. Live view in Wireshark

The live stream command format is in [Wireshark integration in the web console README](../console/README.md#wireshark-integration). Run that command on Windows and Wireshark shows the frames observed from that moment on. Download the pcap of a finished run with [Download pcap] in the Packets tab. Example:

```
curl.exe -sN "http://localhost:8080/pcap/jn_ctl/live?token=…" | & "C:\Program Files\Wireshark\Wireshark.exe" -k -i -
```

- Wireshark decodes 502 as Modbus/TCP.
- For 443, set HTTP in Analyze → Decode As… (`console/static/wireshark/decode_as_entries`).
- NOS3 UDP 6010/6011/8010/8011 show only as data in Wireshark. See the decoding by layer in the packet details of the web console.

## Hands-on 12. Add your own container node

The whole network is generated from `sot/ot_target/`. The steps to add a container node are as follows.

1. Add the node to `nodes` in `topology.yaml` (`realization: docker`, zone `zone`, role `role: host`). Add its link to the switch it connects to in `links`.
2. Add the node's interface address and gateway to `ipam.yaml`.
3. To talk to another zone, add a rule to the conduit in `policy.yaml` and the flow to be judged to `flows` (the default is to block everything).
4. Check and generate: `python3 tools/check/check_topology.py sot/ot_target --check-host`, `./live_ot/scripts/run.sh gen`
5. Close Qtenv and reattach the network: `sudo …/net-down.sh` → `./live_ot/scripts/run.sh down` → `up` → `sudo …/net-up.sh` → `sim Qtenv`

`run.sh up` runs a new container with no assigned role as a placeholder HTTP server on port 443. To use another image, add the node to the `up` part of `live_ot/scripts/run.sh`.
The checker reports violations of the zone rules (OT rules `sot/rules/ot.yaml`).

# Learning resources

[Wiki](Home.md) > Learning resources

This page lists the official documents on the protocols, software and technique frameworks to check before carrying out the scenarios. The links were confirmed reachable on 2026-12-02.

## Protocols

| Document | Relevant part in this testbed |
| --- | --- |
| [CCSDS 232.0-B-4 TC Space Data Link Protocol](https://ccsds.org/Pubs/232x0b4e1c1.pdf) | Uplink TC transfer frames (spacecraft ID, virtual channel, frame sequence) |
| [CCSDS 132.0-B-3 TM Space Data Link Protocol](https://ccsds.org/Pubs/132x0b3.pdf) | Downlink TM transfer frames (master and virtual channel frame counts, idle frames) |
| [CCSDS 133.0-B-2 Space Packet Protocol](https://ccsds.org/Pubs/133x0b2e2.pdf) | cFS command and telemetry space packets (APID, sequence count) |
| [CCSDS 355.0-B-2 Space Data Link Security Protocol](https://ccsds.org/Pubs/355x0b2.pdf) | The SDLS security header that CryptoLib adds to frames (SPI, IV) |
| [CCSDS 727.0-B-5 CCSDS File Delivery Protocol (CFDP)](https://ccsds.org/Pubs/727x0b5e1.pdf) | File transfer in the flight software scenarios |
| [CCSDS 350.0-G-3 The Application of Security to CCSDS Protocols](https://ccsds.org/Pubs/350x0g3.pdf) | Background on applying link security |

The full list of CCSDS standards is in [CCSDS Blue Books](https://ccsds.org/publications/bluebooks/).

## Software

| Software | Documentation | Role in this testbed |
| --- | --- | --- |
| NASA cFS | <https://github.com/nasa/cFS> | Flight software. Processes commands and sends telemetry |
| NASA NOS3 | <https://github.com/nasa/nos3>, <https://nos3.readthedocs.io/> | Satellite simulator. Runs cFS, component simulators and 42 together |
| COSMOS 4.5 | <https://github.com/BallAerospace/COSMOS> | Ground software. Builds commands and receives telemetry |
| CryptoLib | <https://github.com/nasa/CryptoLib> | Link security processing. SDLS on TC and TM transfer frames |
| 42 | <https://github.com/ericstoneking/42> | Orbit and attitude dynamics |
| cFS CF | <https://github.com/nasa/CF> | CFDP file transfer app |
| OMNeT++ | <https://omnetpp.org/documentation/> | Simulation engine of the network model |
| INET | <https://inet.omnetpp.org/docs/> | Protocol and radio models of the network model |
| Wireshark | <https://www.wireshark.org/docs/> | Viewing the packet records of the observation points |

## Technique frameworks

| Framework | Documentation | Use in this wiki |
| --- | --- | --- |
| SPARTA | <https://sparta.aerospace.org/> | Tactics and technique IDs of the scenarios |
| MITRE ATT&CK for ICS | <https://attack.mitre.org/matrices/ics/> | Technique IDs for ground equipment |
| Damn Vulnerable Drone wiki | <https://github.com/nicholasaleks/Damn-Vulnerable-Drone/wiki> | Page structure and reading order of this wiki |

- sparta.aerospace.org does not send its intermediate certificate, so TLS verification fails in some tools. How it was checked is in [SPARTA and ATT&CK mapping](Technique-Mapping.md#record-of-checks).

## Documents in this repository

| Document | Contents |
| --- | --- |
| [`GLOSSARY.md`](../../GLOSSARY.md) | Terms |
| [`live_ot/README.md`](../../live_ot/README.md) | Run procedure and device behaviour |
| [`docs/EXPERIMENTS.md`](../EXPERIMENTS.md) | 12 hands-on exercises (DB, test equipment, pointing error, space link, NOS3 commands and telemetry) |
| [`console/README.md`](../../console/README.md) | Items shown in the console tabs, Wireshark integration |

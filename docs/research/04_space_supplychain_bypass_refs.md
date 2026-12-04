# 04. 우주 공급망·지상 구간 우회 공격의 1차 출처

- 조사 기준일: 2026-11-23
- 쓰임: [테스트베드 계획](../design/04_testbed_plan.md) §4(공격의 정의와 시나리오), 논문의 관련 연구
- 요약:
  - 테스트베드가 재현하는 우회 공격 네 가지(위조 패키지 주입, 사무망 → COSMOS 명령 중계, FEP 명령 주입·재전송, 시험장 PLC Modbus 조작)마다 실제 사례나 입증된 공격, SPARTA 기법, ATT&CK for ICS 기법을 붙였다.
  - 우주 쪽 근거는 Viasat KA-SAT(2022)와 Willbold 외 "Space Odyssey"(IEEE S&P 2023)다. SolarWinds·Stuxnet·TRITON·Modbus 재전송(CISA ICSA-17-101-01)은 같은 구축 수준의 ICS·공급망 유사 사례다.
  - SPARTA 원문은 TLS 인증서 문제로 검색 요약을 거쳐 확인했다. 제출 전에 원문 문구를 다시 본다. SPARTA와 ATT&CK for ICS의 대응은 공식 교차표가 아니라 의미 대응이다.
- 본문은 원문 인용을 살리려고 영어로 둔다.

---

*Space Supply-Chain & Ground-Segment Bypass — Related-Work References*

Primary-source reference set for the four bypass attack classes reproduced in the OMNeT++/NOS3 digital-twin testbed (all currently blocked by default-deny firewall + CryptoLib/SDLS). Each class is matched to the testbed's build level with (a) a real/documented or demonstrably-feasible reference, (b) SPARTA technique ID(s), and (c) MITRE ATT&CK for ICS technique ID(s).

**Source policy:** primary/first-party only — SPARTA (sparta.aerospace.org, The Aerospace Corporation), MITRE ATT&CK for ICS (attack.mitre.org), government advisories (CISA, NIST), first-party incident reporting (Viasat), and peer-reviewed/vendor primary analyses (Symantec, Mandiant/FireEye, IEEE S&P). Each claim is followed to its owning source. Mappings SPARTA↔ATT&CK-ICS are the author's crosswalk by technique semantics; both IDs are given so reviewers can check each independently.

**Framework anchors**
- SPARTA = Space Attack Research & Tactic Analysis, The Aerospace Corporation: https://aerospace.org/sparta and matrix at https://sparta.aerospace.org/
- MITRE ATT&CK for ICS: https://attack.mitre.org/matrices/ics/
- SPARTA Impact tactic (ST0009; ST0010 in v1.0): IMP-0002 Disruption, IMP-0003 Denial, IMP-0004 Degradation, IMP-0005 Destruction — https://sparta.aerospace.org/technique/IMP-0003 / https://sparta.aerospace.org/technique/IMP-0004 / https://sparta.aerospace.org/technique/IMP-0005
- Note: ATT&CK v16+ reorganized some ICS command techniques (e.g. T0855 now also appears as T1692.001 "Unauthorized Message: Command Message", https://attack.mitre.org/techniques/T1692/001/). The legacy ICS IDs (T08xx) remain the canonical, widely-cited identifiers and are used below.

---

## Class 1 — Forged software/release-package injection (manufacturer intake AND operator intake)

**Testbed behavior:** forged flight-/ground-software release package injected at the manufacturer's build/intake and at the operator's software intake (software supply chain).

**SPARTA technique(s)**
- **IA-0001.02 — Compromise Supply Chain: Software Supply Chain** — https://sparta.aerospace.org/technique/IA-0001/02 — "altering source before build, swapping signed binaries at distribution edges, subverting update metadata, or using stolen signing" (parent IA-0001 "Compromise Supply Chain": https://sparta.aerospace.org/technique/IA-0001). Sibling IA-0001.01 (Software Dependencies & Development Tools, https://sparta.aerospace.org/technique/IA-0001/01) covers the build-toolchain/dependency variant.
- **IA-0012 — Assembly, Test, and Launch Operation (ATLO) Compromise** — https://sparta.aerospace.org/technique/IA-0012 — for the manufacturer-intake/integration path: "a single well-placed change can yield first execution on multiple devices and persist into LEOP"; v1.6 cites "test equipment (i.e., transient cyber asset) … brought in for testing."
- Downstream Impact: IMP-0003 Denial / IMP-0004 Degradation / IMP-0005 Destruction.

**MITRE ATT&CK for ICS technique(s)**
- **T0862 — Supply Chain Compromise** (Initial Access) — https://attack.mitre.org/techniques/T0862/ — "Adversaries may perform supply chain compromise to gain control systems environment access" via tampered products, development tools, and distribution channels.
- **T0873 — Project File Infection** (Persistence) — https://attack.mitre.org/techniques/T0873/ — malicious code inserted into engineering/project files that are then downloaded to controllers; directly models a "forged release package" propagating into the target.

**Documented / demonstrated references**
- **SolarWinds / SUNBURST (2020)** — canonical software-supply-chain-to-customer analogue (operator-intake path): trojanized, validly-signed Orion updates distributed to ~18,000 customers. First-party/gov: FireEye-Mandiant disclosure (via CISA supply-chain page https://www.cisa.gov/supply-chain-compromise), CISA **Emergency Directive 21-01** https://www.cisa.gov/emergency-directive-21-01, CISA Alert **AA20-352A** https://us-cert.cisa.gov/ncas/alerts/aa20-352a.
- **Stuxnet (2010)** — supply-chain/project-file injection into Siemens STEP 7 projects (maps to T0873): Symantec *W32.Stuxnet Dossier* (Falliere, O'Murchu, Chien) https://www.security.com/threat-intelligence/stuxnet-dossier-espionage ; CISA/ICS-CERT **ICSA-10-272-01** https://us-cert.cisa.gov/ics/advisories/ICSA-10-272-01.
- **ICS supply-chain field cases** cited inside T0862: Havex/Backdoor.Oldrea (S0093) and Dragonfly (G0035) trojanized vendor installers on legitimate ICS-vendor download sites; TEMP.Veles (G0088) targeting ICS vendors — https://attack.mitre.org/techniques/T0862/.

---

## Class 2 — Enterprise/office host reaching the COSMOS ground-software command relay

**Testbed behavior:** an enterprise/office IT host pivots across network boundaries to reach the COSMOS (OpenC3/Ball Aerospace) ground-software command relay — an IT→OT lateral move into the commanding chain.

**SPARTA technique(s)**
- **IA-0007 — Compromise Ground System** — https://sparta.aerospace.org/technique/IA-0007 — "Threat actors may initially compromise the ground system in order to access the target SV."
- **IA-0007.02 — Malicious Commanding via Valid GS** — https://sparta.aerospace.org/technique/IA-0007/02 — "adversaries may use a compromised, mission-owned ground system to transmit legitimate-looking commands to the target spacecraft." (Related infrastructure technique: RD-0002.01 Mission-Operated Ground System, https://sparta.aerospace.org/technique/RD-0002/01.)

**MITRE ATT&CK for ICS technique(s)**
- **T0886 — Remote Services** (Initial Access / Lateral Movement) — https://attack.mitre.org/techniques/T0886/ — "Adversaries may leverage remote services to move between assets and network segments," including channels "designed to transfer data and/or allow access between corporate and ICS networks" (the IT→OT pivot).
- Supporting: **T0822 — External Remote Services** https://attack.mitre.org/techniques/T0822/ and **T0859 — Valid Accounts** https://attack.mitre.org/techniques/T0859/.

**Documented / demonstrated reference**
- **Viasat / KA-SAT (24 Feb 2022)** — the authoritative real case of an enterprise/management-network foothold pivoting into the operational commanding path. Viasat's own account: initial access via "a misconfiguration in a VPN appliance" granting "remote access to the trusted management segment of the KA-SAT network"; the actor then "moved laterally … to a specific network segment used to manage and operate the network" and executed "legitimate, targeted management commands on a large number of residential modems simultaneously." First-party: https://www.viasat.com/perspectives/corporate/2022/ka-sat-network-cyber-attack-overview/ . Corroborating malware analysis (AcidRain): SentinelLabs https://www.sentinelone.com/labs/acidrain-a-modem-wiper-rains-down-on-europe/ .
- SolarWinds (above) is the IT-host-compromise analogue for the enterprise-foothold stage.

---

## Class 3 — Command injection/replay at the ground-station FEP (bypassing MCS + CryptoLib)

**Testbed behavior:** forged/replayed telecommands injected at the ground-station front-end processor (FEP), bypassing the mission-control system (MCS) and the CryptoLib/SDLS command-authentication layer.

**SPARTA technique(s)**
- **EX-0001.01 — Replay: Command Packets** — https://sparta.aerospace.org/technique/EX-0001/01 — "Threat actors may resend authentic-looking telecommands that were previously accepted by the spacecraft"; captures may be "whole command PDUs with framing, CRC/MAC, counters, and timetags intact." Countermeasures listed: CM0031 (cryptographic bidirectional authentication) and CM0033 (relay/replay-resistant authentication) — i.e. exactly the CryptoLib/SDLS control the testbed exercises.
- **IA-0007.02 — Malicious Commanding via Valid GS** (above) — the forged-command variant.

**MITRE ATT&CK for ICS technique(s)**
- **T0855 — Unauthorized Command Message** (Impair Process Control / Execution) — https://attack.mitre.org/techniques/T0855/ — "Adversaries may send unauthorized command messages to instruct control system assets to perform actions outside of their intended functionality." Documented procedure examples: Maroochy Shire (analog-radio false instructions), Industroyer/Industroyer2 (RTU commands), 2015 Ukraine grid (Sandworm breaker commands), TRITON (Triconex).

**Documented / demonstrated references**
- **Viasat / KA-SAT (2022)** — demonstrates injection of *legitimate-looking commands* through the operational command path once authentication/segmentation was bypassed (same first-party source as Class 2).
- **Willbold et al., "Space Odyssey: An Experimental Software Security Analysis of Satellites," IEEE S&P 2023** (Distinguished Paper; DOI 10.1109/SP46215.2023.00131) — https://ieeexplore.ieee.org/document/10351029 ; Black Hat USA 2023 materials https://i.blackhat.com/BH-US-23/Presentations/US-23-Willbold-HoustonWehaveaProblem.pdf . Demonstrated taking control of real satellite firmware and cutting off ground control; surveyed operators report few use command encryption/authentication ("security by obscurity") — establishing feasibility of command-injection where SDLS-type auth is absent/optional.
- **NASA CryptoLib / CCSDS SDLS context** — CryptoLib is NASA's open-source CCSDS Space Data Link Security (SDLS/SDLS-EP) implementation; authentication is a configurable option and a standalone module exists "for generic coupling with Ground Systems that lack SDLS support" (i.e. the uplink can run unauthenticated) — https://github.com/nasa/CryptoLib . Motivating requirement: NASA-STD-1006 command-link protection. This is the precise control the FEP bypass targets.
- **Protocol analogue (capture-replay auth bypass):** CISA **ICSA-17-101-01** (Schneider Electric Modicon) documents "Authentication Bypass by Capture-Replay" allowing replay of run/stop/upload/download commands, CVSS v3 10.0 — https://www.cisa.gov/ics/advisories/ICSA-17-101-01 (demonstrates the replay primitive against an unauthenticated command channel).

---

## Class 4 — Direct Modbus manipulation of a thermal-vacuum (TVAC) test PLC

**Testbed behavior:** direct Modbus writes to the PLC controlling a thermal-vacuum (TVAC) test chamber — an attack on ground test/manufacturing OT during assembly & test.

**SPARTA technique(s)**
- **IA-0012 — Assembly, Test, and Launch Operation (ATLO) Compromise** — https://sparta.aerospace.org/technique/IA-0012 — explicitly scopes test-floor OT: "test equipment (i.e., transient cyber asset) is often brought in for testing elements of the spacecraft"; "the ATLO environment should be considered a viable attack vector." A TVAC test PLC is exactly this ATLO/test-equipment asset.
- Impact: IMP-0004 Degradation / IMP-0005 Destruction (physical damage to the article under test).

**MITRE ATT&CK for ICS technique(s)**
- **T0864 — Transient Cyber Asset** (Initial Access) — https://attack.mitre.org/techniques/T0864/ — "Adversaries may target devices that are transient across ICS networks," brought in by authorized personnel (shared vocabulary with SPARTA IA-0012).
- **T0855 — Unauthorized Command Message** — https://attack.mitre.org/techniques/T0855/ — the Modbus write itself.
- **T0836 — Modify Parameter** — https://attack.mitre.org/techniques/T0836/ — altering setpoints (e.g. chamber temperature/pressure).
- **T0831 — Manipulation of Control** (Impact) — https://attack.mitre.org/techniques/T0831/ .
- Supporting: **T0843 — Program Download** https://attack.mitre.org/techniques/T0843/ , **T0830 — Adversary-in-the-Middle** https://attack.mitre.org/techniques/T0830/ (Modbus is cleartext, unauthenticated).

**Documented / demonstrated references**
- **CISA ICSA-17-101-01 (Schneider Electric Modicon Modbus)** — primary, demonstrably-feasible: capture-replay authentication bypass over Modbus permitting remote replay of run/stop/upload/download, CVSS 10.0 — https://www.cisa.gov/ics/advisories/ICSA-17-101-01 . Directly supports "direct Modbus manipulation of a PLC."
- **Stuxnet (2010)** — real-world manipulation of a PLC's physical process via engineering tooling/project files (Siemens S7): Symantec dossier https://www.security.com/threat-intelligence/stuxnet-dossier-espionage ; CISA ICSA-10-272-01 https://us-cert.cisa.gov/ics/advisories/ICSA-10-272-01 .
- **TRITON / TRISIS / "HatMan" (2017)** — first malware to directly target a safety PLC (Schneider Triconex); CISA notes the TriStation protocol "does not require any authentication or encryption" — CISA **MAR-17-352-01** https://www.cisa.gov/sites/default/files/documents/MAR-17-352-01%20HatMan%E2%80%94Safety%20System%20Targeted%20Malware_S508C.pdf ; Mandiant/FireEye and Dragos first-party analyses (named TRITON/TRISIS).
- **PIPEDREAM / INCONTROLLER (2022)** — purpose-built ICS tooling for Modbus/CODESYS/OPC-UA/Schneider & Omron PLCs: CISA/DOE/NSA/FBI **AA22-103A** https://www.cisa.gov/ncas/alerts/aa22-103a (demonstrates adversary capability to send unauthorized Modbus commands at scale).

---

## Cross-cutting primary sources (space-sector framing for Related Work)

- **NIST IR 8401 (Dec 2022), "Satellite Ground Segment: Applying the Cybersecurity Framework to Satellite Command and Control"** — https://nvlpubs.nist.gov/nistpubs/ir/2022/NIST.IR.8401.pdf — authoritative U.S. gov treatment of ground-segment C2 cyber risk (covers Classes 2–3).
- **Pavur & Martinovic, "Building a launchpad for satellite cyber-security research: lessons from 60 years of spaceflight," Journal of Cybersecurity 8(1), tyac008, 2022** (DOI 10.1093/cybsec/tyac008; preprint "SoK: Building a Launchpad for Impactful Satellite Cyber-Security Research," arXiv 2010.10872, not published at IEEE S&P; corrected 2026-11-24, see note 07 A13) — https://arxiv.org/abs/2010.10872 — SoK over 100+ satellite-hacking incidents across radio-link, space-hardware, ground-station, and mission/operational sub-domains.
- **Willbold et al., "Space Odyssey," IEEE S&P 2023** — https://ieeexplore.ieee.org/document/10351029 (Classes 1 & 3).
- **The Aerospace Corporation, SPARTA** — matrix & techniques https://sparta.aerospace.org/ ; overview https://aerospace.org/sparta ; DEF CON 2024 brief (rogue/compromised ground + compromised supply chain rated high-risk to SV) https://sparta.aerospace.org/resources/OTR-2024-00993_SPARTA_DefCon2024.pdf .
- **NASA CryptoLib (CCSDS SDLS reference implementation)** — https://github.com/nasa/CryptoLib .

---

## Summary mapping table

| # | Bypass class (testbed) | Documented/demonstrated reference | SPARTA ID(s) | ATT&CK-ICS ID(s) |
|---|---|---|---|---|
| 1 | Forged software/release-package injection — manufacturer + operator intake | SolarWinds/SUNBURST (CISA ED 21-01, AA20-352A); Stuxnet STEP7 (Symantec dossier, ICSA-10-272-01); Havex/Dragonfly | IA-0001.02 (+ IA-0001.01, IA-0012) | T0862, T0873 |
| 2 | Enterprise/office host → COSMOS command relay (IT→OT pivot) | Viasat/KA-SAT 2022 (first-party overview + AcidRain) | IA-0007, IA-0007.02 (RD-0002.01) | T0886 (+ T0822, T0859) |
| 3 | Command injection/replay at FEP, bypassing MCS + CryptoLib | Viasat/KA-SAT 2022; Willbold "Space Odyssey" 2023; NASA CryptoLib/SDLS-optional-auth; ICSA-17-101-01 capture-replay | EX-0001.01, IA-0007.02 | T0855 |
| 4 | Direct Modbus manipulation of TVAC test PLC | CISA ICSA-17-101-01 (Modbus capture-replay, CVSS 10); Stuxnet; TRITON/TRISIS (MAR-17-352-01); PIPEDREAM/INCONTROLLER (AA22-103A) | IA-0012 (+ IMP-0004/0005) | T0864, T0855, T0836, T0831 (+ T0843, T0830) |

---

## Caveats / verification notes
- SPARTA pages were read via server-side search summaries because sparta.aerospace.org serves an incomplete TLS chain (missing intermediate) that broke direct fetch; technique IDs/titles were cross-checked across multiple SPARTA result URLs and are consistent. Canonical SPARTA URLs are cited; confirm exact wording against the live page before final submission.
- SPARTA↔ATT&CK-ICS crosswalks are by technique semantics (SPARTA does not publish an official ICS crosswalk). Present both IDs so reviewers can validate independently.
- SolarWinds/Stuxnet/TRITON/Modbus are cited as **documented ICS/supply-chain analogues** at the testbed's build level, not as space-specific incidents; Viasat/KA-SAT and Willbold "Space Odyssey" are the space-specific documented/demonstrated anchors. Make that framing explicit in the paper text.
- CISA advisory URLs may redirect between us-cert.cisa.gov and cisa.gov forms; both resolve to the same primary content.

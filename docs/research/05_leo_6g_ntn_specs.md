# 05. 저궤도 위성과 6G 비지상망(NTN) 사양의 1차 출처

- 조사 기준일: 2026-11-23
- 쓰임: [테스트베드 계획](../design/04_testbed_plan.md) §6(저궤도 위성의 정의와 사양), 실험 E3
- 요약:
  - 저궤도는 고도 약 2,000 km 이하(ITU-R S.673-2)이고, 3GPP는 500~2,000 km로 적는다(TR 38.811).
  - 이 테스트베드의 550 km 태양동기궤도, 경사 97.6°, S밴드 2.05/2.25 GHz는 고도·주기·경사·주파수·도플러·지연에서 기준 사양과 맞는다.
  - 다른 점 세 가지는 논문에 적는다: 3GPP NTN 연구 하한(600 km)보다 50 km 낮다, 주파수는 3GPP MSS 대역이 아니라 우주 운용(TT&C) 대역이다, 1/4 Mbps는 TT&C급 속도다.
  - 6G 틀(ITU-R M.2160)은 "AI와 통신" 시나리오에서 디지털 트윈을 명시한다.
- 본문은 표·조항 번호를 원문과 맞추려고 영어로 둔다.

---

*LEO Satellites & the LEO→6G‑NTN Convergence — Primary‑Source Specifications*

*Prepared for the space‑cyber digital‑twin paper. Every number below is traced to a
primary 3GPP / ITU‑R document (document number + version/date + the exact table or
clause). Where a value is not stated verbatim in a spec it is marked **[derived]** and the
governing equation and cited inputs are given so it remains reproducible and citable.*

**Our twin, for reference:** 550 km Sun‑synchronous orbit, inclination 97.6°, S‑band
**2.05 GHz uplink / 2.25 GHz downlink**, **1 Mbps up / 4 Mbps down** ("1/4 Mbps").

---

## 1. The authoritative LEO definition

**Altitude band.**
- **ITU‑R S.673‑2 (2002), "Terms and definitions relating to space radiocommunications":**
  LEO = *"Low‑altitude Earth orbit, with an altitude below about 2 000 km above sea
  level."* MEO = *"Medium‑altitude Earth orbit, with an altitude of about 10 000 km above
  sea level."* (This is the ITU glossary definition — a lower bound is deliberately not
  fixed.)
- **3GPP TR 38.811 V15.1.0 (2019‑06), §3.1 (Definitions):** *"Low Earth Orbit: Orbit
  around the Earth with an altitude between 500 kilometres (orbital period of about 88
  minutes), and 2 000 kilometres (orbital period of about 127 minutes)."* GEO is defined
  in the same clause as a *"Circular orbit at 35 786 km above the Earth's equator."*

**Orbital period.**
- LEO period band **≈ 88 min (500 km) → 127 min (2 000 km)** — 3GPP TR 38.811 V15.1.0 §3.1
  (quoted above).
- Non‑geostationary satellites (LEO + MEO) have a period *"that varies approximately
  between 1.5 hour and 10 hours"* — 3GPP TR 38.811 V15.1.0 §3.1 and 3GPP TR 38.821
  V16.1.0 §3.1 (identical wording).

**Typical inclinations.** 3GPP's NTN reference scenarios are inclination‑agnostic but note
that *"appropriate orbit inclination"* with enough beams/ISLs is needed for polar coverage
(TR 38.821 V16.1.0 §4.1). Real LEO regimes in practice: near‑polar **Sun‑synchronous
(SSO) ≈ 96.6°–99°** for Earth‑observation (physics below), ~53° for broadband mega‑
constellations (e.g. Starlink shell), ~86.4° for Iridium. The SSO inclination is fixed by
J₂ nodal precession matched to the mean solar rate (0.9856°/day); for our 550 km orbit the
required value is **97.59°** **[derived]** (see Appendix A), confirming the twin's 97.6°.

**3GPP NTN reference altitudes used for study:** LEO **600 km** and **1 200 km**, MEO
10 000 km, GEO 35 786 km (TR 38.811 Table 4.2‑1 / "Non‑GEO down to 600 km"; TR 38.821
Table 4.2‑2). **TR 38.821 explicitly scopes its results to circular orbits ≥ 600 km:**
*"The NTN study results apply to GEO scenarios as well as all NGSO scenarios with circular
orbit at altitude greater than or equal to 600 km"* (TR 38.821 V16.1.0 §4.2).

---

## 2. LEO link / latency / Doppler specifications (S‑band, 600 km reference)

All 3GPP reference numbers below are for the **LEO‑600 km** scenario, S‑band service link
(**<6 GHz, "e.g. 2 GHz"**, max channel bandwidth 30 MHz — TR 38.821 Table 4.2‑2), minimum
elevation **10°** for both service and feeder links. Satellite orbital speed at 600 km is
**7.5622 km/s** (TR 38.811 V15.1.0 §5.3.4.3).

### 2a. One‑way propagation delay
Source: **3GPP TR 38.811 V15.1.0, Table 5.3.4.1‑1** ("Propagation delays for different NGSO
satellites"):

| Path (LEO‑600) | Distance | Delay |
|---|---|---|
| Satellite→UE at **90° (zenith)** | 600 km | **2.0 ms** |
| Satellite→UE at **10° elevation** | 1 932.24 km | **6.44 ms** |
| Bent‑pipe **one‑way** (GW→sat→UE) | 4 261.2 km | **14.20 ms** |
| Bent‑pipe **round‑trip** | 8 522.5 km | **28.41 ms** |
| Regenerative one‑way (sat→UE) | 1 932.24 km | **6.44 ms** |
| Regenerative round‑trip (sat→UE→sat) | 3 864.5 km | **12.88 ms** |

**One‑way service‑link delay range for LEO‑600 ≈ 2.0 ms (overhead) → 6.44 ms (10°).**
Confirmed by **TR 38.821 Table 4.2‑2**: *Max round‑trip delay (propagation only)* =
**25.77 ms** transparent (service+feeder) and **12.89 ms** regenerative (service only) at
600 km (41.77 / 20.89 ms at 1 200 km). Max differential delay within a cell = **3.12 ms**
(600 km). For contrast, GEO one‑way is 270.73 ms / RTT 541.46 ms (TR 38.821 Table 4.2‑2).

### 2b. Doppler shift at S‑band
Source: **3GPP TR 38.811 V15.1.0, Table 5.3.4.3.2‑7** ("Summary of Doppler shift and shift
variation for different altitudes"):

| Carrier | LEO‑600 max Doppler | Relative | Max Doppler‑rate |
|---|---|---|---|
| **2 GHz (S‑band)** | **± 48 kHz** | 0.0024 % (**24 ppm**) | **−544 Hz/s** |
| 20 GHz (Ka DL) | ± 480 kHz | 0.0024 % | −5.44 kHz/s |
| 30 GHz (Ka UL) | ± 720 kHz | 0.0024 % | −8.16 kHz/s |

Corroborated by **3GPP TR 38.821 V16.1.0, Table 4.2‑2 / Table 6.1.1.1‑8**: *Max Doppler
shift (earth‑fixed UE)* = **24 ppm (600 km)** / 21 ppm (1 200 km); *Max Doppler‑shift
variation* = **0.27 ppm/s (600 km)** / 0.13 ppm/s (1 200 km). (0.27 ppm/s × 2 GHz =
540 Hz/s, matching the −544 Hz/s above.)

**So at S‑band a 600 km LEO gives ≈ ±48 kHz Doppler and ≈ 0.27 ppm/s drift at 2 GHz.**

### 2c. Pass / contact duration for a ground station
3GPP does **not** publish a horizon‑to‑horizon "pass duration"; it gives the related
**beam/cell dwell** time: a UE in a LEO‑600 cell of 50 km / 1 000 km diameter stays
connected a **maximum of 6.61 s / 132.38 s** due to satellite motion (TR 38.821 V16.1.0
§7.3.x). The full ground‑station pass is obtained from orbital geometry (Appendix A) using
the spec's 10° elevation mask:

| Elevation mask | Max (overhead) pass, 550 km | **[derived]** |
|---|---|---|
| 10° (TR 38.821 min elevation) | **≈ 8.0 min** | |
| 5° | ≈ 9.8 min | |
| 0° (horizon‑to‑horizon) | ≈ 12.2 min | |

Non‑overhead passes are shorter, so a working figure is **≈ 5–10 min per usable pass**,
consistent with the 5–15 min/pass range reported in the LEO literature (e.g. arXiv:2406.14107
reports ~4 min visibility at a 30° mask and ~13 min at 0° for a 600 km orbit).

---

## 3. How 3GPP frames NTN, and the 6G‑NTN / AI‑native direction

### 3a. 3GPP's NTN framing (5G NR)
- **Definition (TR 38.811 V15.1.0 §3.1):** NTN = *"Networks, or segments of networks, using
  an airborne or space‑borne vehicle to embark a transmission equipment relay node or base
  station."*
- **Two studies, then normative work:** TR 38.811 (Rel‑15 study — *channel models & NTN
  deployment scenarios*) → **TR 38.821 (Rel‑16 study — "Solutions for NR to support
  Non‑Terrestrial Networks"**, defining the reference scenarios, delay/Doppler budgets and
  architecture) → **Rel‑17** first *normative* NR‑NTN (and IoT‑NTN) in the standard
  (timing advance, long‑delay HARQ, feeder‑link switching, GNSS‑based UE pre‑compensation)
  → **Rel‑18** NTN enhancements (coverage, mobility, above‑10 GHz / Ka) within 5G‑Advanced.
- **Payload types** (TR 38.821 Table 4.2‑2): *Transparent* (bent‑pipe) vs *Regenerative*
  (on‑board gNB functions); *earth‑fixed* (steerable beams) vs *earth‑moving* beams —
  Scenarios A/B (GEO) and C1/C2/D1/D2 (LEO).
- The long delays and large Doppler drive concrete NR changes documented in TR 38.821 §7:
  modified timing‑advance, HARQ (RTT "much longer … several ms to hundreds of ms"),
  `ra‑ResponseWindow`, DRX and RLC/PDCP timers.

### 3b. The 6G‑NTN direction and where the AI‑native air interface enters
- **ITU‑R M.2160‑0 (11/2023), "Framework and overall objectives of the future development
  of IMT for 2030 and beyond"** is the authoritative 6G (IMT‑2030) framework. It defines
  **six usage scenarios** (M.2160‑0 §3): *Immersive Communication, Hyper Reliable and
  Low‑Latency Communication, Massive Communication* (extensions of 5G's eMBB/URLLC/mMTC),
  plus three new ones — **Ubiquitous Connectivity, Artificial Intelligence and
  Communication, Integrated Sensing and Communication.**
  - **NTN is the backbone of "Ubiquitous Connectivity"**: *"intended to … bridge the
    digital divide … address presently uncovered or scarcely covered areas"* via
    *"interworking with other systems"* (M.2160‑0 §3). The framework calls for *"close
    interworking with non‑terrestrial network implementations"* (M.2160‑0 §2.2) — i.e. NTN
    is a Day‑1, native part of the 6G architecture rather than an add‑on.
  - **AI‑native air interface — the direct citation (M.2160‑0 §2.3.1):** *"IMT‑2030 is
    expected to consider an appropriate **AI‑native new air interface** that uses to the
    extent practicable … actionable AI to enhance the performance of radio interface
    functions such as **symbol detection/decoding, channel estimation** etc."*
  - **Directly relevant to this paper:** the *"Artificial Intelligence and Communication"*
    usage scenario explicitly lists *"**creation of and prediction with digital twins**"*
    as a typical 6G use case (M.2160‑0 §3) — i.e. ITU‑R names the digital‑twin workload as a
    first‑class 6G scenario.
  - Underlying trends report **ITU‑R M.2516 (2022)** lists *native AI (AI‑enabled air
    interface + radio‑network‑for‑AI)*, *integrated sensing and communication*, and
    *non‑terrestrial networks* as the key 6G technology trends.
- **3GPP's path to the AI‑native air interface:**
  - **Rel‑18: TR 38.843, "Study on AI/ML for NR air interface"** (RAN1‑led) — the **first**
    3GPP air‑interface AI study. Three use cases: **CSI feedback enhancement, beam
    management, positioning accuracy**. (Earlier AI/ML work — Rel‑17 TR 37.817 — was
    network‑automation/RAN‑intelligence, not the air interface.)
  - **Rel‑19:** TR 38.843 outcomes converted to **normative** support via the
    `NR_AIML_air` Work Item (CSI, beam management, positioning; two‑sided‑model groundwork),
    completed in 5G‑Advanced (RAN#19 content, 2025), alongside further NR‑NTN enhancements.
  - **Rel‑20 (the 6G *study* phase, started 2025):** 6G scenarios study **TR 38.914**;
    design drivers include *terrestrial–non‑terrestrial integration, GNSS‑free NTN
    operation, AI‑native networking and joint communication & sensing*; AI‑air‑interface
    work targets CSI compression with **two‑sided models** and standardized device data
    collection; the NR‑NTN study assesses **operation without GNSS** for initial/connected
    access.
  - **Rel‑21:** first 6G *normative* Release (first 6G Work Items), feeding the ITU‑R
    **IMT‑2030 Radio Interface Technology (RIT)** submissions (ITU‑R timeline: candidate
    RIT proposals ~2027, spec maturity ~2028–2029, commercial ~2030).
  - **Maturity ladder** (industry framing of the 3GPP releases): *AI‑assisted* (Rel‑18/19)
    → *AI‑substituted functions* (Rel‑20/21) → *end‑to‑end AI‑native* (Rel‑21+).

---

## 4. Our twin vs. the cited specs — MATCH / DIVERGE

| # | Twin parameter | Cited spec value (primary) | Verdict |
|---|---|---|---|
| 1 | **Altitude 550 km** | LEO band = below 2 000 km (ITU‑R S.673‑2); 500–2 000 km (TR 38.811 §3.1) | **MATCH** — a valid LEO |
| 2 | 550 km vs 3GPP NTN reference | 3GPP NTN results scoped to circular orbits **≥ 600 km**; references are 600 / 1 200 km (TR 38.821 §4.2, Table 4.2‑2) | **DIVERGE (minor)** — 50 km below the 3GPP floor; use **LEO‑600** as nearest reference |
| 3 | **Orbital period ≈ 95.6 min** [derived, App. A] | LEO 88–127 min (TR 38.811 §3.1) | **MATCH** |
| 4 | **Inclination 97.6°** | SSO physics → **97.59°** at 550 km (J₂ precession = 0.9856°/day) [derived, App. A] | **MATCH** (physically exact) — note: inclination is a domain/SSO choice; 3GPP NTN scenarios don't fix one |
| 5 | **Uplink 2.05 GHz** | ITU space‑operation **Earth‑to‑space 2 025–2 110 MHz** (ITU‑R SA.2169‑0; RR Art. 5) | **MATCH** |
| 6 | **Downlink 2.25 GHz** | ITU space‑operation **space‑to‑Earth 2 200–2 290 MHz** (ITU‑R SA.2169‑0 / SA.2155‑0) | **MATCH** |
| 7 | S‑band as a class | 3GPP NTN Set‑1 service link **<6 GHz, "e.g. 2 GHz"**, 30 MHz max BW (TR 38.821 Table 4.2‑2) | **MATCH (band class)** — *caveat:* 3GPP MSS "2 GHz/n256" sub‑band is 1 980–2 010 / 2 170–2 200 MHz, **different** from our TT&C‑style 2 025–2 110 / 2 200–2 290 MHz allocation |
| 8 | Doppler magnitude | 24 ppm @600 km → **±49.2 kHz @2.05 GHz, ±54.0 kHz @2.25 GHz** (TR 38.821 T4.2‑2; TR 38.811 ±48 kHz@2 GHz). Geom for 550 km ≈ **22.9 ppm** [App. A] | **MATCH** — our orbit's Doppler ≈ the 600 km reference (marginally higher: lower/faster orbit) |
| 9 | Doppler rate | 0.27 ppm/s @600 km = −544 Hz/s @2 GHz (TR 38.821 / TR 38.811) | **MATCH (reference)** |
| 10 | One‑way delay | service‑link 2.0 ms(zenith)–6.44 ms(10°) @600 km (TR 38.811 T5.3.4.1‑1); twin 550 km = **1.83–6.06 ms** [App. A] | **MATCH** (slightly lower, as expected) |
| 11 | Pass duration | ≈ 8 min(10°)–12 min(horizon) [App. A]; lit. 5–15 min/pass | **reference** — not a 3GPP/ITU spec quantity |
| 12 | **Data rate 1/4 Mbps** | S‑band 2 200–2 290 MHz *"traditionally used for TT&C and relatively low data‑rate payload transmission"* (ITU‑R SA.2155‑0); 3GPP NR‑NTN S‑band supports up to 30 MHz channels (≫ Mbps) | **MATCH for a TT&C‑class link**; **DIVERGE from 3GPP NR‑NTN throughput** — the 1/4 Mbps is a modeling simplification far below NR‑NTN channel capacity |

**Bottom line for the twin:** altitude, period, SSO inclination, S‑band up/down
frequencies, Doppler magnitude/rate and propagation delay all **MATCH** the primary specs
(with 550 km's values ≈ the nearest 3GPP LEO‑600 reference). Two things to state explicitly
in the paper: (a) 550 km sits **just below 3GPP's ≥600 km NTN study floor**, so cite LEO‑600
as the reference scenario; and (b) the 2 025–2 110 / 2 200–2 290 MHz band and the 1/4 Mbps
rate are the **space‑operation/TT&C** S‑band regime (ITU‑R SA.2169/SA.2155), which is the
correct allocation for an Earth‑observation SSO satellite but is **not** the 3GPP MSS "2 GHz"
NR‑NTN sub‑band — a deliberate, defensible modeling choice worth one sentence.

---

## Appendix A — Derivation of the twin's [derived] numbers (reproducible)

Constants: μ = 398 600.4418 km³/s², Rₑ = 6 378.137 km, J₂ = 1.082627×10⁻³,
c = 299 792.458 km/s, a = Rₑ + 550 = 6 928.137 km.

- **Period** T = 2π√(a³/μ) = 5 739 s = **95.65 min**. **Velocity** v = √(μ/a) = **7.585 km/s**.
- **SSO inclination:** set J₂ nodal‑precession rate Ω̇ = −1.5·n·J₂·(Rₑ/a)²·cos i equal to the
  mean solar rate 2π/365.242 d = 0.98565°/day ⟹ cos i = −0.1321 ⟹ **i = 97.59°**.
- **Pass duration (overhead):** central half‑angle λ(ε) = arccos[(Rₑ/a)·cos ε] − ε; pass
  time = (2λ/2π)·T ⟹ **7.95 min (ε=10°)**, 9.83 min (5°), 12.21 min (0°).
- **Max Doppler (overhead, min elevation):** range‑rate = v·Rₑ·sin λ / d with slant range
  d = Rₑ[√((a/Rₑ)²−cos²ε) − sin ε]; at ε=10° ⟹ **22.9 ppm** → ±47 kHz @2.05 GHz, ±51.6 kHz
  @2.25 GHz (vs the 3GPP 24 ppm/±49–54 kHz reference — consistent, slightly higher orbit‑speed).
- **One‑way delay:** zenith 550/c = **1.83 ms**; at 10° (d = 1 816 km) **6.06 ms**.

*Method: standard two‑body + J₂ orbital mechanics (e.g. Vallado, "Fundamentals of
Astrodynamics and Applications"); geometry inputs (10° elevation mask, S‑band) taken from
3GPP TR 38.821 V16.1.0 Table 4.2‑2.*

## Appendix B — Primary sources cited

1. **3GPP TR 38.811 V15.1.0 (2019‑06)** — *Study on New Radio (NR) to support non‑terrestrial
   networks (NTN)*. §3.1 (defs), Table 5.3.4.1‑1 (delay), Table 5.3.4.3.2‑7 (Doppler).
2. **3GPP TR 38.821 V16.1.0 (2021‑05)** — *Solutions for NR to support Non‑Terrestrial
   Networks (NTN)*. Table 4.2‑1/4.2‑2 (reference scenarios & parameters), §4.2 (≥600 km
   scope), Table 6.1.1.1‑1/‑2 (S‑ vs Ka‑band sets), §7 (delay/Doppler‑driven NR changes).
3. **3GPP TR 38.843 (Rel‑18, 2023–24)** — *Study on AI/ML for NR air interface* (CSI, beam
   management, positioning). Rel‑19 `NR_AIML_air` Work Item (normative).
4. **3GPP TR 38.914 (Rel‑20, 2025)** — 6G scenarios study (terrestrial–NTN integration,
   GNSS‑free NTN, AI‑native, JCAS). Rel‑20 = 6G study; Rel‑21 = first 6G normative.
5. **ITU‑R S.673‑2 (2002)** — *Terms and definitions relating to space radiocommunications*
   (LEO <2 000 km; MEO ≈10 000 km).
6. **ITU‑R M.2160‑0 (11/2023)** — *Framework and overall objectives of the future development
   of IMT for 2030 and beyond* (IMT‑2030/6G): six usage scenarios; §2.3.1 AI‑native air
   interface; "AI and Communication" scenario names digital twins; Ubiquitous Connectivity =
   NTN interworking.
7. **ITU‑R M.2516 (2022)** — *Future technology trends of terrestrial IMT systems towards
   2030 and beyond* (native AI, ISAC, NTN).
8. **ITU‑R SA.2169‑0 (2025)** & **ITU‑R SA.2155‑0 (2022)** — S‑band space‑operation
   allocations: 2 025–2 110 MHz (Earth‑to‑space) and 2 200–2 290 MHz (space‑to‑Earth);
   TT&C / low‑rate payload use. (Underlying: ITU Radio Regulations Art. 5, 2024 ed.)

*Note on access: the 3GPP TRs and ITU‑R recommendations above were retrieved as the official
documents and their text/tables extracted locally; citations are to the canonical 3GPP/ITU‑R
document, version and clause/table, which is what the paper should reference.*

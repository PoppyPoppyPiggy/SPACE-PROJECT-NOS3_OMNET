# 06. MITRE ATLAS와 저궤도·6G 위 AI 서비스 공격의 1차 출처

- 조사 기준일: 2026-11-23
- 쓰임: [테스트베드 계획](../design/04_testbed_plan.md) §4.4(다음 시나리오)와 5단계, 논문의 향후 연구
- 요약:
  - ATLAS v2026.10은 전술 16개, 기법 221개, 사례 77개다. ATT&CK에 없는 AI 전용 전술 두 개를 더한다.
  - 저궤도 링크로 AI 추론·콘텐츠가 오가면 공격면은 적대적 입력(AML.T0043·T0015), 학습 데이터 오염(T0020), 모델 복제·추출(T0005·T0044·T0024), ML 공급망(T0010)이다.
  - ATLAS 사례 77개 중 위성·NTN 사례는 없다. 디지털 트윈이 첫 사례를 만들 수 있는 자리다. ITU-T Y.3090(디지털 트윈 네트워크)이 트윈을 사이버 레인지로 쓰는 근거다.
  - 3GPP의 AI 무선 접속(TR 38.843)과 NTN(TR 38.811·38.821)은 아직 따로 간다. AI-for-NTN 전용 작업 항목은 없다.
- 본문은 ATLAS 원문 이름을 살리려고 영어로 둔다.

---

*MITRE ATLAS & Adversarial ML for AI Services over LEO / 6G Non-Terrestrial Networks*

*Forward-looking source notes for the FUTURE-WORK section of a space-cyber digital-twin paper (SpaceSec workshop).*
*Primary sources only. ATLAS content = release **v2026.10** (format 6.1.0, modified 2026-10-28), accessed 2026-11-23 from the MITRE ATLAS data repository. Every claim links to the source that owns it.*

---

## 1. ATLAS structure and its relationship to MITRE ATT&CK

**What ATLAS is.** MITRE ATLAS (Adversarial Threat Landscape for Artificial-Intelligence Systems) is "a public knowledge base of adversary tactics, techniques and case studies for AI systems" curated as machine-readable YAML. Canonical site: <https://atlas.mitre.org/>. Authoritative data + schema: <https://github.com/mitre-atlas/atlas-data>.

**Object model** (from the `AtlasExport` schema, <https://github.com/mitre-atlas/atlas-data>): top-level objects are `tactics`, `techniques` (with sub-techniques), `mitigations`, `case-studies`, `entities`, `software`, and typed `relationships`. Each technique carries `platforms` (`Predictive AI`, `Generative AI`, `Agentic AI`, `Enterprise`) and a `maturity` value — `Feasible`, `Demonstrated`, or `Realized`. Techniques map to tactics via `achieves` relationships; sub-techniques map to parents via `specializes`; case studies document procedures via `employs` steps.

**Tactics = adversary goals (the matrix columns).** The v2026.10 matrix has **16 tactics** (parsed from the release YAML):

| ID | Tactic | ID | Tactic |
|----|--------|----|--------|
| AML.TA0002 | Reconnaissance | AML.TA0008 | Discovery |
| AML.TA0003 | Resource Development | AML.TA0009 | Collection |
| AML.TA0004 | Initial Access | AML.TA0001 | AI Attack Adaptation *(AI-specific staging)* |
| AML.TA0000 | AI Model Access *(AI-specific)* | AML.TA0010 | Exfiltration |
| AML.TA0005 | Execution | AML.TA0011 | Impact |
| AML.TA0006 | Persistence | AML.TA0012 | Privilege Escalation |
| AML.TA0007 | Defense Evasion | AML.TA0013 | Credential Access |
| AML.TA0014 | Command and Control | AML.TA0015 | Lateral Movement |

Under these sit **221 techniques/sub-techniques** (v2026.10 count). Technique *categories* span the full lifecycle: recon of AI artifacts, resource development (acquiring public AI artifacts, adversarial-attack tooling), model-access acquisition (API vs. full white-box), AI-specific attack staging (crafting adversarial data, replicating model behaviour, verifying attacks), and impact (evasion, integrity erosion, external harms). Source for IDs/names/maturity: `dist/v6/ATLAS-2026.10.yaml` in <https://github.com/mitre-atlas/atlas-data>.

**Relationship to ATT&CK.** ATLAS is deliberately built on the ATT&CK model and extends it into the AI domain:
- Twelve of the sixteen ATLAS tactics reuse ATT&CK tactic names (Reconnaissance … Lateral Movement); ATLAS adds two **AI-specific** tactics — *AI Model Access* (AML.TA0000) and *AI Attack Adaptation* (AML.TA0001) — that have no ATT&CK equivalent. (Matrix parsed from the release YAML.)
- ATLAS technique objects carry an `attack-reference` field, and techniques that reuse ATT&CK behaviour point back to it explicitly — e.g. *Exfiltration via Cyber Means* (AML.T0025) states "See the ATT&CK Exfiltration tactic for more information" with a link to <https://attack.mitre.org/tactics/TA0010/>. Tooling in the repo (`atlas-to-stix --include-attack`, ATLAS Navigator layers built on the ATT&CK Navigator) confirms the shared lineage. Source: <https://github.com/mitre-atlas/atlas-data>.
- Net framing for the paper: **ATLAS is to AI systems what ATT&CK is to enterprise IT** — a shared TTP taxonomy — and it is explicitly cross-referenced to ATT&CK so AI-specific and conventional-cyber steps can be chained in one kill-chain.

---

## 2. ATLAS techniques plausibly relevant when AI inference/content runs over a satellite link

All rows below are real v2026.10 techniques with their `achieves` tactic(s) and `maturity`, parsed from `dist/v6/ATLAS-2026.10.yaml`. Technique pages follow `https://atlas.mitre.org/techniques/<ID>`.

### 2a. Model evasion (adversarial examples at inference)
- **AML.T0043 Craft Adversarial Data** → *AI Attack Adaptation*; maturity **Realized**. Inputs modified to cause misclassification / missed detection / max energy use. Sub-techniques: `.000` White-Box Optimization, `.001` Black-Box Optimization (via inference-API access), `.002` **Black-Box Transfer** (uses a proxy model), `.003` Manual Modification, `.004` Insert Backdoor Trigger. <https://atlas.mitre.org/techniques/AML.T0043>
- **AML.T0015 Evade AI Model** → *Initial Access / Defense Evasion / Impact*; **Realized**. The realized act of evading a deployed model with crafted inputs. <https://atlas.mitre.org/techniques/AML.T0015>
- **AML.T0031 Erode AI Model Integrity** → *Impact*; **Realized**. Degrading model performance over time with adversarial inputs to erode operator trust. <https://atlas.mitre.org/techniques/AML.T0031>
- ATLAS case studies that are direct analogues for an edge/sensor classifier on a satellite: **AML.CS0011 "Microsoft Edge AI Evasion"** (Azure Red Team continuously manipulated images to force misclassification by an *edge* AI workload — ATLAS is itself the primary record, <https://atlas.mitre.org/studies/AML.CS0011>); **AML.CS0012 "Face Identification System Evasion via Physical Countermeasures"** (physical-domain evasion, <https://atlas.mitre.org/studies/AML.CS0012>); **AML.CS0000 "Evasion of Deep Learning Detector…"** (black-box-transfer evasion via a proxy model, <https://atlas.mitre.org/studies/AML.CS0000>; target-model paper arXiv:1802.03162).

### 2b. Data poisoning
- **AML.T0020 Training Data Poisoning** → *Persistence*; **Realized**. Add/remove/relabel training or fine-tuning data to cause targeted errors, bias, degradation, or backdoors that persist after the poison is gone; applies to `Predictive AI`, `Generative AI`, `Agentic AI`. <https://atlas.mitre.org/techniques/AML.T0020>
- Case study for data delivered/collected at scale: **AML.CS0025 "Web-Scale Data Poisoning: Split-View Attack"** (<https://atlas.mitre.org/studies/AML.CS0025>; primary paper "Poisoning Web-Scale Training Datasets is Practical", arXiv:2302.10149). Relevant because distributed sensors / continual-learning pipelines feeding a satellite model are a split-view / expired-resource poisoning target.

### 2c. Model extraction / stealing at the edge
- **AML.T0005 Replicate AI Model Behavior** → *AI Attack Adaptation / Resource Development*; **Realized**. Sub-techniques: `.000` from gathered artifacts, `.001` **Replicate Behavior from Model Outputs** (query-based stealing/distillation, **Realized**), `.002` adapt an existing model. <https://atlas.mitre.org/techniques/AML.T0005>
- **AML.T0044 Full AI Model Access** → *AI Model Access*; **Demonstrated**. White-box access (architecture + parameters) — the outcome an adversary gets by reversing a model shipped to an exposed edge/user terminal. <https://atlas.mitre.org/techniques/AML.T0044>
- **AML.T0137 Training-Data Information from AI Models** → *Collection*; **Demonstrated**. Privacy-inference family: `.000` Infer Membership, `.001` Infer Properties, `.002` Invert AI Model, `.003` Extract Memorized Data. <https://atlas.mitre.org/techniques/AML.T0137>
- **AML.T0024 Exfiltration via AI Inference API** → *Exfiltration*; **Realized**. The inference-API response itself is the exfiltration channel (predictions, embeddings, generated content). <https://atlas.mitre.org/techniques/AML.T0024>
- Edge-extraction case study (direct analogue for a model shipped to a space/user edge node): **AML.CS0058 "Google Photos AI Model Extraction"** — researchers recovered TFLite models from a shipped mobile app via static RE + Frida (<https://atlas.mitre.org/studies/AML.CS0058>; primary write-up <https://skyld.io/google-photos-model-extraction>). Query-based stealing at service scale: **AML.CS0056 "Model Distillation Campaigns Targeting Anthropic Claude"** (<https://atlas.mitre.org/studies/AML.CS0056>; <https://www.anthropic.com/news/detecting-and-preventing-distillation-attacks>).

### 2d. ML supply-chain compromise
- **AML.T0010 Supply Chain Compromise** → *Initial Access*; **Realized**. Sub-techniques: `.000` **Hardware** (GPUs/TPUs/embedded accelerators — the space-hardware supply chain), `.001` Software (DL frameworks / MLOps), `.002` **Data Repository**, `.003` **Model Repository**, `.004` Container Registry, `.005` AI Agent Tool. <https://atlas.mitre.org/techniques/AML.T0010>
- Supporting access/execution techniques the above chains into: **AML.T0002 Acquire Public AI Artifacts** (<https://atlas.mitre.org/techniques/AML.T0002>), **AML.T0040 AI Model Inference API Access** (<https://atlas.mitre.org/techniques/AML.T0040>), **AML.T0011 User Execution** of unsafe bundled model artifacts (<https://atlas.mitre.org/techniques/AML.T0011>), and **AML.T0018 Manipulate AI Model** (tampering weights/architecture so malice triggers only on selected inputs, <https://atlas.mitre.org/techniques/AML.T0018>). Repository/dependency case studies: PoisonGPT (AML.CS0019), Compromised PyTorch Dependency Chain (AML.CS0015), Malicious Models on Hugging Face (AML.CS0031) — all at `https://atlas.mitre.org/studies/<ID>`.

---

## 3. How a space / 6G-NTN scenario creates adversarial-ML attack surface a ground-OT→space digital twin could exercise

**Why AI now rides the satellite link (standards framing).**
- ITU-R **Recommendation M.2160 (IMT-2030 framework, approved RA-23, Nov 2023)** elevates **"Artificial Intelligence and Communication"** and **"Ubiquitous Connectivity"** (coverage for rural/remote/sparsely-populated areas — the role served by satellite/NTN) to first-class 6G usage scenarios. Announcement + scenario names: <https://www.itu.int/en/mediacentre/Pages/PR-2023-12-01-IMT-2030-for-6G-mobile-technologies.aspx>; recommendation PDF: <https://www.itu.int/dms_pubrec/itu-r/rec/m/R-REC-M.2160-0-202311-I!!PDF-E.pdf>. So 6G couples "AI as a service" and "satellite-delivered ubiquitous access" by design.
- 3GPP NTN specs establish that satellites now carry NR/5G functions, increasingly with onboard (regenerative) processing: **TR 38.811** (Rel-15 study, <https://www.3gpp.org/DynaReport/38811.htm>), **TR 38.821** (Rel-16 solutions, <https://www.3gpp.org/DynaReport/38821.htm>), overview <https://www.3gpp.org/technologies/ntn-overview>.
- 3GPP is making the **air interface itself AI-native**: **TR 38.843 "Study on AI/ML for the NR air interface" (Rel-18)** covers CSI-feedback, beam-management and positioning ML models (models left to implementation). <https://www.3gpp.org/DynaReport/38843.htm>, <https://www.3gpp.org/technologies/ai-ml-nr>. **Gap worth citing:** 3GPP's AI/ML-air-interface track (38.843) and its NTN track (38.811/38.821) are still largely *separate*; onboard/edge AI *over* NTN is the emerging convergence — exactly the under-specified, under-tested region a digital twin should probe.

**The resulting adversarial-ML attack surface (each mapped to §2 ATLAS techniques):**
1. **Onboard Earth-observation / sensing inference → evasion.** LEO payloads increasingly run onboard classifiers/segmenters on imagery. Remote-sensing models are demonstrably vulnerable to adversarial examples: Czaja et al., "Adversarial Examples in Remote Sensing" (first AE study for satellite imagery, arXiv:1805.10997, <https://arxiv.org/abs/1805.10997>); Xu & Ghamisi, "Universal Adversarial Examples in Remote Sensing" (IEEE TGRS 2022 — **black-box, transferable** universal perturbations crafted "without any knowledge from the victim model", plus the UAE-RS benchmark, arXiv:2202.07054, <https://arxiv.org/abs/2202.07054>). → ATLAS **AML.T0043 / AML.T0015**, with black-box-transfer (`AML.T0043.002`) directly matching the no-victim-access threat model.
2. **AI-native air interface → evasion/poisoning over a shared RF medium.** ML for CSI/beam/positioning (TR 38.843) runs over a broadcast wireless channel an attacker can observe and perturb. Sagduyu, Erpek & Shi, "Adversarial Machine Learning for 5G Communications Security" (arXiv:2101.02656, <https://arxiv.org/abs/2101.02656>) and Sagduyu, "Adversarial Machine Learning and Defense Game for NextG Signal Classification" (arXiv:2212.11778, <https://arxiv.org/abs/2212.11778>) establish the attack surface for over-the-air ML (signal classification, spectrum/slicing decisions). → ATLAS **AML.T0043, AML.T0020, AML.T0031**.
3. **Exposed space/user edge nodes → model extraction & white-box reversing.** Satellites and user terminals are physically/remotely exposed devices hosting model artifacts and reachable inference APIs over the link. → ATLAS **AML.T0005 (.001 query stealing), AML.T0044, AML.T0137, AML.T0024**; edge analogue **AML.CS0058**.
4. **Model/data delivery over constrained NTN links → supply-chain compromise.** Model and dataset *updates* pushed to satellites/terminals over intermittent, high-latency links widen the window for tampered model/data-repo artifacts, container images, and the space-hardware/accelerator supply chain. → ATLAS **AML.T0010 (.000/.002/.003/.004)**, **AML.T0018**.
5. **Distributed-sensor / continual-learning pipelines → poisoning.** Models retrained on telemetry from many distributed (and spoofable) sensors invite split-view / feedback poisoning. → ATLAS **AML.T0020**; analogue **AML.CS0025** (arXiv:2302.10149).

**Why a ground-OT→space digital twin is the right instrument (and the open gap).**
- ITU-T **Recommendation Y.3090 "Digital twin network – Requirements and architecture" (in force, 2022)** defines a digital-twin network as a virtual counterpart of a physical network for *analysing, diagnosing, emulating and controlling* it from data/model/interface — the formal basis for using a twin as a cyber range. <https://www.itu.int/rec/T-REC-Y.3090> (summary: <https://www.itu.int/dms_pubrec/itu-t/rec/y/T-REC-Y.3090-202202-I!!SUM-HTM-E.htm>).
- A twin that already models the ground-OT↔space segments (e.g. OMNeT++ + NASA NOS3) can be extended with emulated **edge-AI inference endpoints** and the **LEO/NTN link**, then made to *replay ATLAS procedures* — crafted-input evasion (T0043/T0015), poisoned model/data pushes (T0020/T0010), query-based extraction (T0005/T0024), and supply-chain-tampered updates (T0010/T0018) — under realistic latency, Doppler, handover and intermittent-connectivity conditions, measuring detectability and mission impact **before flight**.
- **Concrete future-work hook:** ATLAS v2026.10 holds **77 case studies, none satellite/NTN-specific** (verified against the release YAML — closest analogues are edge/physical/air-interface cases CS0011, CS0012, CS0000, CS0025, CS0058). That empty cell in the matrix is precisely the contribution a space-cyber digital twin can start to fill: generating the first NTN-contextualised ATLAS-style case studies.

---

## Consolidated primary sources (URLs)

**MITRE ATLAS (owning source for all ATLAS IDs above)**
- Site: <https://atlas.mitre.org/> · Data + schema repo: <https://github.com/mitre-atlas/atlas-data> · Release parsed: `dist/v6/ATLAS-2026.10.yaml`
- Technique/tactic/study pages: `https://atlas.mitre.org/techniques/<ID>`, `/tactics/<ID>`, `/studies/<ID>`
- MITRE ATT&CK (cross-referenced framework): <https://attack.mitre.org/>

**Standards (3GPP / ITU)**
- ITU-R M.2160 IMT-2030 framework: <https://www.itu.int/dms_pubrec/itu-r/rec/m/R-REC-M.2160-0-202311-I!!PDF-E.pdf> · announcement <https://www.itu.int/en/mediacentre/Pages/PR-2023-12-01-IMT-2030-for-6G-mobile-technologies.aspx>
- 3GPP TR 38.811 (NTN study): <https://www.3gpp.org/DynaReport/38811.htm> · TR 38.821 (NTN solutions): <https://www.3gpp.org/DynaReport/38821.htm> · NTN overview: <https://www.3gpp.org/technologies/ntn-overview>
- 3GPP TR 38.843 (AI/ML for NR air interface, Rel-18): <https://www.3gpp.org/DynaReport/38843.htm> · <https://www.3gpp.org/technologies/ai-ml-nr>
- ITU-T Y.3090 (Digital Twin Network): <https://www.itu.int/rec/T-REC-Y.3090>

**Primary academic papers**
- Czaja et al., Adversarial Examples in Remote Sensing (2018): <https://arxiv.org/abs/1805.10997>
- Xu & Ghamisi, Universal Adversarial Examples in Remote Sensing, IEEE TGRS 2022: <https://arxiv.org/abs/2202.07054>
- Sagduyu, Erpek & Shi, Adversarial ML for 5G Communications Security (2021): <https://arxiv.org/abs/2101.02656>
- Sagduyu, Adversarial ML & Defense Game for NextG Signal Classification (2022): <https://arxiv.org/abs/2212.11778>
- Carlini et al., Poisoning Web-Scale Training Datasets is Practical (2023): <https://arxiv.org/abs/2302.10149>

*Note on method:* ATLAS structure, technique→tactic mappings, maturity, sub-techniques, and the "77 case studies, none NTN-specific" figure were parsed directly from the release YAML in the atlas-data repo (the owning primary source), not from any third-party summary. ATLAS red-team exercises (CS0011, CS0012) are documented only within ATLAS, so ATLAS is cited as their primary source; where a case study has an external primary write-up (CS0000, CS0025, CS0058, CS0056) that URL is given too.

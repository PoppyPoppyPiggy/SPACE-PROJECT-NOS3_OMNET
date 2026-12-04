# 07. 관련 연구 참고문헌 확인과 우주 보안 테스트베드 비교 대상

## 상태표

상태 표기: 확인 = 1차 출처와 맞음(쪽·DOI 등 보탬 포함), 수정 = 서지나 주장 문구를 바꿔야 함, 미확인 = 1차 출처를 찾지 못함.

| # | 키(초안) | 항목 | 상태 | 한 줄 메모 |
| --- | --- | --- | --- | --- |
| A1 | Holm15 | Holm 외, ICS 테스트베드 조사 | 확인 | LNCS 9417이 맞다. 쪽 11–26, DOI를 더한다 |
| A2 | Conti21 | Conti 외, IEEE COMST | 확인 | 23(4):2248–2294, DOI를 더한다 |
| A3 | Mathur16 | SWaT, CySWater 2016 | 확인 | 쪽 31–36, 2016-04-11 빈 |
| A4 | Antonioli15 | MiniCPS, CPS-SPC 2015 | 확인 | 쪽 91–100, 2015-10-16 덴버 |
| A5 | Queiroz11 | SCADASim | 확인 | 2(4):589–597. OMNeT++ 기반은 본문에서 확인(초록에는 없음) |
| A6 | Yamin20 | 사이버 레인지 조사 | 확인 | 논문 번호 101636. ScienceDirect가 막혀 Crossref로 확인 |
| A7 | Glaessgen12 | 디지털 트윈 패러다임 | 확인 | AIAA Paper 2012-1818, 53rd SDM(호놀룰루, 2012-04-23~26) |
| A8 | Eckhart19 | CPS 보안용 디지털 트윈 | 확인 | 쪽 383–412, 엮은이 4명 |
| A9 | Dietz20 | ICS 보안용 디지털 트윈 | 확인 | 쪽 20–27, 2020년 7–8월호 |
| A10 | NASA7009 | NASA-STD-7009 | 수정 | 현행은 B판(2024-03-05). "CAS"라는 이름은 없고, 능력 5인자·결과 6인자를 0–4 다섯 단계로 매긴다 |
| A11 | NOS3 | NOS3 인용 논문 | 확인 | 논문이 있다: Geletko 외, JoSS 7(3):789–800, 2018. 2023 SmallSat 논문도 있다 |
| A12 | Williams94 | Purdue 참조 구조 | 확인 | 24(2–3):141–158, 1994-09. ScienceDirect가 막혀 Crossref로 확인 |
| A13 | Pavur22 | Pavur·Martinovic SoK | 수정 | arXiv SoK는 게재되지 않은 프리프린트. 최종본은 J. Cybersecurity 8(1) tyac008(2022), 제목이 다르다. 조사 04의 "IEEE S&P 2020"은 틀렸다 |
| A14 | Falco19 | 우주 시스템 사이버보안 원칙 | 확인 | 16(2):61–70, 2019-02 |
| A15 | (새 키) | Manulis 외, New Space | 수정 | 부제가 빠졌다. 20(3):287–311, 2020-05 온라인 선공개 |
| A16 | Ladisa23 | 오픈소스 공급망 공격 SoK | 확인 | 쪽 1509–1526 |
| A17 | TorresArias19 | in-toto | 확인 | 저자 5명, 쪽 1393–1410 |
| A18 | SPD5 | Space Policy Directive-5 | 확인 | 서명 2020-09-04, 85 FR 56155. 공급망은 Sec. 4(b)(vi), 기능 나열 문장은 Sec. 1 |
| A19 | 3GPP-NTN | Rel-17 NTN 인용 문서 | 확인 | 규범 문서: TS 38.300 V17.0.0 §16.14. 요약: TR 21.917 V17.0.1 §5.1.2 |
| A20 | cFS, 42sim, COSMOS, (CryptoLib) | 공식 출처 | 수정 | 이 트윈이 돌리는 것은 OpenC3가 아니라 Ball Aerospace COSMOS 4.5.0이다 |
| B21 | Enercon22 | KA-SAT 뒤 풍력 5,800기 | 수정 | "독일"이 아니라 "중부 유럽" 5,800기(11 GW). 원 보도자료는 사이트 개편으로 사라져 보관본으로 확인 |
| B22 | SolarWinds8K | Orion 18,000 고객 | 수정 | 원문은 설치했을 수 있는 고객이 "fewer than 18,000"이라는 추정이다 |
| B23 | HAS | Hack-A-Sat | 확인 | 2020–2023년 네 차례. 공군부(AFRL)+우주군 SSC, 2020년은 DDS 공동. HAS1·2 플랫샛, HAS3 디지털 트윈, HAS4 Moonlighter |
| B24 | Moonlighter | Moonlighter | 확인 | Aerospace Corp.가 SSC·AFRL과 개발, ISS National Lab 발사. 2023-06-05 CRS-28, 2023-07-05 사출 |
| B25 | OPSSAT | OPS-SAT와 Thales 시연 | 확인 | 2019-12-18 발사, 2024-05-22/23 종료. 2023-04 CYSAT, ESA가 통제를 유지 |
| C | — | 비교 대상 연구 | 10편 + 추가 | 가장 가까운 셋: Urbano 외(3S 2025), Kim·Ryou(IEEE Access 2026), Castanon Remy 외(SpaceSec 2025) |

- 조사 기준일: 2026-11-24
- 쓰임: [논문 초안](../paper/03_paper_draft.md) 2장(관련 연구), 표 1, 참고문헌 표. [초록·서론](../paper/01_abstract_introduction.md) §5의 `[verify]` 항목
- 요약:
  - A 20건 중 확인 16건, 수정 4건(NASA-STD-7009, Pavur, Manulis, COSMOS), 미확인 0건이다.
  - B 5건 중 확인 3건, 수정 2건이다. Enercon은 "중부 유럽"으로, SolarWinds는 "fewer than 18,000 … may have"로 고친다.
  - C는 SpaceSec 2023–2026 프로그램에 실린 39편을 모두 훑고 다른 학회를 더했다. 가장 가까운 선행 연구는 Urbano 외(NOS3 기반 성좌 모의기와 사이버 레인지), Kim·Ryou(cFS와 OpenC3 COSMOS로 만든 ATT&CK–SPARTA 공격 연쇄), Castanon Remy 외(우주 보안 테스트베드 충실도 틀)다. 셋 다 기관 망과 방화벽, 궤도로 열리는 링크를 함께 재현하지는 않는다. C1·C2는 RF 링크를 뺀 것을 한계로 직접 밝혔고, C3는 실험실 RF를 쓰지만 기관 망이 없다(§4.2).
  - 초안 2.5절의 "None of these grades a security testbed by how much of the operational environment it reproduces"는 Castanon Remy 외(2025)의 충실도 틀과 부딪힌다. 고쳐 써야 한다(§5).
  - 막힌 1차 출처: ScienceDirect(CAPTCHA, 풀지 않음), ACM DL 일부, aerospace.org 보도 페이지(봇 확인), AIAA PDF. 대신 쓴 출처는 각 항목에 적었다(§6).
- 본문은 한국어로 쓰고, 서지와 인용은 원문 그대로 둔다. 인용은 짧게 줄였다. 미국 정부 문서(SPD-5, NASA 표준, AFRL)는 문장 전체를 옮겼다.

---

## 1. 확인 방법

- 서지는 출판사 페이지(IEEE Xplore, Springer Nature Link, ACM DL, AIAA ARC, OUP, USENIX)를 먼저 봤다. 자동 요청을 막는 곳은 브라우저로 열었다. CAPTCHA가 뜨는 곳은 풀지 않고 넘어갔다.
- 출판사 페이지가 막히면 Crossref에 출판사가 등록한 DOI 메타데이터(`https://api.crossref.org/works/<DOI>`)로 권·호·쪽을 확인했다.
- NASA 문서는 standards.nasa.gov와 NTRS(`ntrs.nasa.gov`), 미국 정부 문서는 Federal Register와 govinfo, 3GPP 문서는 3GPP FTP의 원본 zip, 기업 공시는 SEC EDGAR 원문을 봤다.
- Part C는 NDSS 사이트의 SpaceSec 프로그램 페이지(2023–2026)에서 논문 목록과 PDF를 받아 본문을 읽었다. 다른 학회 논문은 출판사 페이지와 저자 PDF, arXiv를 봤다.

---

## 2. A. 서지 확인

### A1. Holm15 — 확인

- 서지: H. Holm, M. Karresand, A. Vidström, E. Westring, "A Survey of Industrial Control System Testbeds," in *Secure IT Systems (NordSec 2015)*, Stockholm, Sweden, Oct. 19–21, 2015, S. Buchegger, M. Dam (eds.), Lecture Notes in Computer Science, vol. 9417, Springer, Cham, 2015, pp. 11–26. DOI: 10.1007/978-3-319-26502-5_2
- 바뀐 점: 없음. LNCS 9417이 맞다. 쪽과 DOI를 더한다.
- 출처: 장 페이지 https://link.springer.com/chapter/10.1007/978-3-319-26502-5_2 (pp 11–26, volume 9417), 책 페이지 https://link.springer.com/book/10.1007/978-3-319-26502-5 (NordSec 2015, Stockholm, October 19–21, 2015, LNCS volume 9417, 엮은이 Buchegger·Dam), Crossref https://api.crossref.org/works/10.1007/978-3-319-26502-5_2
- 덧붙임: 초록이 "Testbed fidelity is rarely addressed, and at best briefly discussed."라고 쓴다. 서론 ¶4의 "Testbeds rarely state how close they are to the operational environment"를 받쳐 주는 문장이다(위 장 페이지).

### A2. Conti21 — 확인

- 서지: M. Conti, D. Donadel, F. Turrin, "A Survey on Industrial Control System Testbeds and Datasets for Security Research," *IEEE Communications Surveys & Tutorials*, vol. 23, no. 4, pp. 2248–2294, Fourth Quarter 2021. DOI: 10.1109/COMST.2021.3094360
- 바뀐 점: 없음. 쪽과 DOI를 더한다.
- 출처: https://ieeexplore.ieee.org/document/9471765 , Crossref https://api.crossref.org/works/10.1109/COMST.2021.3094360
- 덧붙임: 본문은 테스트베드를 세 범주(physical, virtualized, hybrid)로 나누고 fidelity를 설계 과제로 다룬다. 초안 2.4절의 "classify them by implementation … and by fidelity"는 "구현 방식으로 나누고 충실도는 거의 다루지 않는다고 지적한다"로 쓰는 편이 두 조사 모두에 맞다(위 IEEE 페이지 본문, A1 초록).

### A3. Mathur16 — 확인

- 서지: A. P. Mathur, N. O. Tippenhauer, "SWaT: a water treatment testbed for research and training on ICS security," in *2016 International Workshop on Cyber-physical Systems for Smart Water Networks (CySWater)*, Vienna, Austria, Apr. 11, 2016, pp. 31–36. DOI: 10.1109/CySWater.2016.7469060
- 출처: https://ieeexplore.ieee.org/document/7469060 , Crossref https://api.crossref.org/works/10.1109/CySWater.2016.7469060

### A4. Antonioli15 — 확인

- 서지: D. Antonioli, N. O. Tippenhauer, "MiniCPS: A Toolkit for Security Research on CPS Networks," in *Proc. First ACM Workshop on Cyber-Physical Systems-Security and/or PrivaCy (CPS-SPC '15)*, Denver, CO, USA, Oct. 16, 2015, pp. 91–100. DOI: 10.1145/2808705.2808715
- 덧붙임: CCS 2015와 함께 열린 워크숍이다.
- 출처: https://dl.acm.org/doi/10.1145/2808705.2808715 (Pages 91–100, Published 16 October 2015), Crossref https://api.crossref.org/works/10.1145/2808705.2808715

### A5. Queiroz11 — 확인 (OMNeT++ 기반 확인)

- 서지: C. Queiroz, A. Mahmood, Z. Tari, "SCADASim—A Framework for Building SCADA Simulations," *IEEE Transactions on Smart Grid*, vol. 2, no. 4, pp. 589–597, Dec. 2011. DOI: 10.1109/TSG.2011.2162432
- OMNeT++: 초록과 키워드에는 OMNeT++가 없다. 본문(SCADASim 설명 절)에 "SCADASim is built on top of OMNET++ [22], a discrete event simulation engine."이라고 쓰여 있다. 초안 2.4절의 "built on OMNeT++"는 맞다.
- 출처: https://ieeexplore.ieee.org/document/6009221 (서지·초록·본문), Crossref https://api.crossref.org/works/10.1109/TSG.2011.2162432

### A6. Yamin20 — 확인

- 서지: M. M. Yamin, B. Katt, V. Gkioulos, "Cyber ranges and security testbeds: Scenarios, functions, tools and architecture," *Computers & Security*, vol. 88, Art. no. 101636, Jan. 2020. DOI: 10.1016/j.cose.2019.101636
- 바뀐 점: 쪽 대신 논문 번호 101636을 쓴다.
- 출처: Crossref https://api.crossref.org/works/10.1016/j.cose.2019.101636 . ScienceDirect 페이지(https://www.sciencedirect.com/science/article/pii/S0167404819301804)는 CAPTCHA가 떠서 읽지 않았다.

### A7. Glaessgen12 — 확인 (논문 번호 확인)

- 서지: E. Glaessgen, D. Stargel, "The Digital Twin Paradigm for Future NASA and U.S. Air Force Vehicles," in *53rd AIAA/ASME/ASCE/AHS/ASC Structures, Structural Dynamics and Materials Conference*, Honolulu, HI, USA, Apr. 23–26, 2012, AIAA Paper 2012-1818. DOI: 10.2514/6.2012-1818
- 덧붙임: AIAA 페이지에는 가운데 이름 머리글자가 없다. NTRS는 이 논문이 학회의 "Special Session on the Digital Twin"에 실렸다고 적는다. AIAA 온라인 공개일은 2012-06-14다.
- 출처: https://arc.aiaa.org/doi/10.2514/6.2012-1818 , NTRS https://ntrs.nasa.gov/citations/20120008178 ("AIAA Paper 2012-1818")

### A8. Eckhart19 — 확인

- 서지: M. Eckhart, A. Ekelhart, "Digital Twins for Cyber-Physical Systems Security: State of the Art and Outlook," in S. Biffl, M. Eckhart, A. Lüder, E. Weippl (eds.), *Security and Quality in Cyber-Physical Systems Engineering*, Springer, Cham, 2019, pp. 383–412. DOI: 10.1007/978-3-030-25312-7_14
- 출처: https://link.springer.com/chapter/10.1007/978-3-030-25312-7_14 (pp 383–412, First Online 10 November 2019), 책 Crossref https://api.crossref.org/works/10.1007/978-3-030-25312-7 (엮은이 4명)

### A9. Dietz20 — 확인

- 서지: M. Dietz, G. Pernul, "Unleashing the Digital Twin's Potential for ICS Security," *IEEE Security & Privacy*, vol. 18, no. 4, pp. 20–27, Jul.–Aug. 2020. DOI: 10.1109/MSEC.2019.2961650
- 출처: https://ieeexplore.ieee.org/document/8966454

### A10. NASA7009 — 수정 (B판, 2024-03-05)

- 서지: NASA, *Standard for Models and Simulations*, NASA-STD-7009B, Office of the NASA Chief Engineer, approved Mar. 5, 2024 (supersedes NASA-STD-7009A w/Change 1).
- 판 이력(표지의 Document History Log): 기준판 2008-07-11, A판 2016-07-13, A판 Change 1 2016-12-07, B판 2024-03-05. standards.nasa.gov는 B판을 ACTIVE로 표시한다.
- B판의 핵심 변경: "splitting the M&S Results Credibility Assessment into M&S Capability and M&S Results Assessments."
- 신뢰도 척도:
  - B판 본문에는 "Credibility Assessment Scale(CAS)"라는 이름이 없다.
  - 부록 E(지침)가 두 평가를 나눠 정의한다. M&S 능력 평가는 5인자(Data Pedigree, Verification, Validation, Development Technical Review, Development Process/Product Management)다. M&S 결과 평가는 6인자(Use Assessment, Input Pedigree, Uncertainty Characterization, Results Robustness, Use/Analysis Technical Review, Use Process/Product Management)다.
  - 단계 수는 다섯이다: "Reporting factor level assessment is recommended using a 5-tier labeling system … An ordinal indexing system of assessment labels (e.g., 0-4) is utilized for illustration." 각 표의 0단계는 "Insufficient evidence"다.
  - 표준은 도달 수준을 요구하지 않는다: "This Standard levies no requirements with respect to what levels to achieve (the sufficiency threshold levels), merely that the levels be determined and reported."
  - 인자를 합치지 말라고 한다: "comparison between or combining of factor assessments and thresholds is not intended and should be avoided in all labeling approaches."
  - CAS라는 이름은 2008년 기준판을 만들 때 나왔다(Blattnig 외, 10th AIAA Non-Deterministic Approaches Conference, 2008, NTRS 초록: "interest within NASA to include a Credibility Assessment Scale in development of a NASA standard").
- 짝 문서: NASA-HDBK-7009B, *NASA Handbook for Models and Simulations: An Implementation Guide for NASA-STD-7009B*, 문서일 2026-02-03(ACTIVE).
- 출처: https://standards.nasa.gov/standard/NASA/NASA-STD-7009 , 원문 PDF https://standards.nasa.gov/sites/default/files/standards/NASA/B/1/NASA-STD-7009B-Final-3-5-2024.pdf (표지, §4.3.6, 부록 E.2·E.3·E.4), 핸드북 https://standards.nasa.gov/standard/nasa/nasa-hdbk-7009 , Blattnig 외 https://ntrs.nasa.gov/citations/20080015742

### A11. NOS3 — 확인 (인용할 논문이 있다)

- 주 인용: D. M. Geletko, M. D. Grubb, J. P. Lucas, J. R. Morris, M. Spolaor, M. D. Suder, S. C. Yokum, S. A. Zemerick, "NASA Operational Simulator for Small Satellites (NOS3): The STF-1 CubeSat Case Study," *Journal of Small Satellites (JoSS)*, vol. 7, no. 3, pp. 789–800, 2018. 프리프린트 arXiv:1901.07583.
  - PDF 첫 쪽: "Geletko, D. M. et al. (2018): JoSS, Vol. 7, No. 3, pp. 789–800", Publication History "Submitted – 03/27/18; Revision Accepted – 12/12/18; Published – 01/08/19". 저자 소속은 NASA IV&V ITC, JSTAR이다.
  - 초록은 NOS3가 42, cFS, COSMOS를 함께 묶는다고 적는다.
- 최신 인용(이 트윈과 더 가깝다): J. P. Lucas, M. D. Grubb, J. R. Morris, M. D. Suder, S. A. Zemerick, "NASA Operational Simulator for SmallSats (NOS3): Design Reference Mission," *37th Annual Small Satellite Conference*, Logan, UT, Aug. 2023, SSC23-XIII-06. DOI: 10.26077/2qce-kk75
  - CryptoLib 1.2.2가 NOS3 1.6.1에 들어갔다고 적는다(비행 SW와 지상 통신 사슬의 독립 인터페이스 양쪽).
  - NOS3를 "providing an open-source digital twin"이라고 부른다. 초안 표 1의 NOS3 행과 2.5절을 쓸 때 참고한다.
- 공식 페이지: GitHub https://github.com/nasa/nos3 (README: "NOS3 is a suite of tools developed by NASA's Katherine Johnson Independent Verification and Validation (IV&V) Facility", NOSA 1.3). 문서 https://nos3.readthedocs.io/ . NASA 소프트웨어 카탈로그 GSC-17737-1 https://software.nasa.gov/software/GSC-17737-1 . NASA SmallSat Institute 도구 목록 https://www.nasa.gov/smallsat-institute/space-mission-design-tools/ (IV&V 개발, GitHub 링크). IV&V 단독 소개 페이지는 찾지 못했다.
- 이 트윈의 판: NOS3 v1.07.04(태그 `v1_07_04`), cFE v7.0.0-rc4+dev370(Draco), COSMOS 4.5.0([live_ot/README.md](../../live_ot/README.md)). 논문에 판을 적는다.
- 출처: JoSS PDF https://jossonline.com/storage/2021/08/Final-Spolaor-NASA-Operational-Simulator-for-Small-Satellites-NOS3-The-STF-1-CubeSat-Case-Study.pdf , arXiv https://arxiv.org/abs/1901.07583 , SSC23 https://ntrs.nasa.gov/citations/20230010613 , https://digitalcommons.usu.edu/smallsat/2023/all2023/128/

### A12. Williams94 — 확인

- 서지: T. J. Williams, "The Purdue enterprise reference architecture," *Computers in Industry*, vol. 24, no. 2–3, pp. 141–158, Sep. 1994. DOI: 10.1016/0166-3615(94)90017-5
- 출처: Crossref https://api.crossref.org/works/10.1016/0166-3615(94)90017-5 . ScienceDirect는 CAPTCHA로 막혀 읽지 않았다.

### A13. Pavur22 — 수정 (최종본은 Journal of Cybersecurity 2022)

- 최종 서지: J. Pavur, I. Martinovic, "Building a launchpad for satellite cyber-security research: lessons from 60 years of spaceflight," *Journal of Cybersecurity*, vol. 8, no. 1, Art. no. tyac008, 2022. DOI: 10.1093/cybsec/tyac008
  - OUP 페이지: Received 19 March 2021, Revised 14 February 2022, Accepted 05 April 2022, Published 20 June 2022.
- arXiv:2010.10872("SOK: Building a Launchpad for Impactful Satellite Cyber-Security Research")는 v1(2020-10-21) 하나뿐이고 Journal-ref가 없다. 학회에 실리지 않은 프리프린트다.
- 둘이 같은 연구라는 근거: Pavur의 옥스퍼드 박사 논문(2021, CC BY) §1.4가 "Building a Launchpad for Satellite Cyber-Security Research: Lessons from 60 Years of Spaceflight. (Under Review). Comprises Chapter 2."라고 적는다. 2장은 기존 지식을 체계화한 장이다. 학술지 본문은 arXiv 판을 언급하지 않는다.
- 조사 04의 오류: [조사 04](04_space_supplychain_bypass_refs.md) 110행은 이 SoK를 "IEEE S&P 2020"이라고 적었다. 틀렸다. IEEE S&P 2020에 실린 Pavur 논문은 "A Tale of Sea and Sky: On the Security of Maritime VSAT Communications"다(옥스퍼드 학과 서지 목록, 박사 논문 §1.4). 조사 04는 이번에 고치지 않았다.
- 출처: https://doi.org/10.1093/cybsec/tyac008 , https://academic.oup.com/cybersecurity/article/8/1/tyac008/6608218 , Crossref https://api.crossref.org/works/10.1093/cybsec/tyac008 , https://arxiv.org/abs/2010.10872 , 박사 논문 https://ora.ox.ac.uk/objects/uuid:11e1b32a-8117-46b1-a0ce-9c485221d112 (DOI 10.5287/ora-xvaqn86ky), 학과 서지 https://www.cs.ox.ac.uk/people/publications/bibtex/James.Pavur.bib

### A14. Falco19 — 확인

- 서지: G. Falco, "Cybersecurity Principles for Space Systems," *Journal of Aerospace Information Systems*, vol. 16, no. 2, pp. 61–70, Feb. 2019. DOI: 10.2514/1.I010693 (온라인 2018-12-11)
- 출처: https://arc.aiaa.org/doi/10.2514/1.I010693 , Crossref https://api.crossref.org/works/10.2514/1.I010693

### A15. Manulis 외 — 수정 (부제, 호, 쪽)

- 서지: M. Manulis, C. P. Bridges, R. Harrison, V. Sekar, A. Davis, "Cyber security in New Space: Analysis of threats, key enabling technologies and challenges," *International Journal of Information Security*, vol. 20, no. 3, pp. 287–311, 2021. DOI: 10.1007/s10207-020-00503-w
- 바뀐 점: 부제 "Analysis of threats, key enabling technologies and challenges"를 넣는다. 20권 3호 287–311쪽이다. 온라인 공개는 2020-05-12이고 인쇄판은 2021-06이다. 오픈 액세스다.
- 출처: https://link.springer.com/article/10.1007/s10207-020-00503-w ("Published: 12 May 2020", "Volume 20, pages 287–311 (2021)"), Crossref https://api.crossref.org/works/10.1007/s10207-020-00503-w

### A16. Ladisa23 — 확인

- 서지: P. Ladisa, H. Plate, M. Martinez, O. Barais, "SoK: Taxonomy of Attacks on Open-Source Software Supply Chains," in *2023 IEEE Symposium on Security and Privacy (SP)*, San Francisco, CA, USA, May 2023, pp. 1509–1526. DOI: 10.1109/SP46215.2023.10179304
- 출처: https://ieeexplore.ieee.org/document/10179304

### A17. TorresArias19 — 확인

- 서지: S. Torres-Arias, H. Afzali, T. K. Kuppusamy, R. Curtmola, J. Cappos, "in-toto: Providing farm-to-table guarantees for bits and bytes," in *28th USENIX Security Symposium (USENIX Security 19)*, Santa Clara, CA, USA, Aug. 2019, pp. 1393–1410. ISBN 978-1-939133-06-9
- 출처: https://www.usenix.org/conference/usenixsecurity19/presentation/torres-arias

### A18. SPD5 — 확인

- 서지: The White House, "Space Policy Directive-5 of September 4, 2020: Cybersecurity Principles for Space Systems," *Federal Register*, vol. 85, no. 176, pp. 56155–56158, Sep. 10, 2020 (FR Doc. 2020-20150).
- 날짜: 서명 2020-09-04, 관보 게재 2020-09-10.
- 우주 시스템이 하는 일(Sec. 1 Background, p. 56155). 논문 첫 문장에 쓸 원문이다:
  > "Space systems enable key functions such as global communications; positioning, navigation, and timing; scientific observation; exploration; weather monitoring; and multiple vital national security applications."
- 공급망(Sec. 4 Principles, (b)(vi), p. 56157). 소유자·운영자가 사이버보안 계획에 넣기를 "consider"할 항목으로 적었다:
  > "(vi) Management of supply chain risks that affect cybersecurity of space systems through tracking manufactured products; requiring sourcing from trusted suppliers; identifying counterfeit, fraudulent, and malicious equipment; and assessing other available risk mitigation measures."
- 함께 쓸 만한 문장:
  - Sec. 1(p. 56155): "Space systems are reliant on information systems and networks from design conceptualization through launch and flight operations." 공급망 각 단계의 망을 다루는 이 논문의 동기와 맞는다.
  - Sec. 4(b)(iv)(p. 56157): "Protection of ground systems, operational technology, and information processing systems through the adoption of deliberate cybersecurity best practices." 이어지는 문장들이 NIST CSF에 맞춘 관행으로 "logical or physical segregation" 등을 든다.
- 출처: https://www.federalregister.gov/documents/2020/09/10/2020-20150/cybersecurity-principles-for-space-systems , 관보 PDF https://www.govinfo.gov/content/pkg/FR-2020-09-10/pdf/2020-20150.pdf , 전문 텍스트 https://www.federalregister.gov/documents/full_text/text/2020/09/10/2020-20150.txt

### A19. 3GPP-NTN — 확인 (인용 문서 특정)

- "NTN이 Rel-17에서 규범이 됐다"의 인용으로는 TS(규범 문서)를 쓴다:
  - 3GPP TS 38.300 V17.0.0 (2022-03), "NR; NR and NG-RAN Overall Description; Stage 2 (Release 17)", clause 16.14 "Non-Terrestrial Networks".
  - 16.14.1 Overview는 NTN payload, NTN Gateway, service link와 feeder link 구성을 정의한다. V17.0.0이 16.14를 처음 담은 Rel-17 판이다.
  - FTP의 Rel-17 판은 V17.0.0(파일 2022-04-13)부터 V17.17.0(파일 2026-07-01)까지 있다. 첫 판을 쓰거나 최신 Rel-17 판을 쓰되 판 번호를 밝힌다.
- 릴리스 요약은 보조로 쓴다(TR이라 규범은 아니다):
  - 3GPP TR 21.917 V17.0.1 (2023-01), "Release 17 Description; Summary of Rel-17 Work Items".
  - clause 5 "Integration of satellite components in the 5G architecture", 5.1.2 RAN aspects.
  - 작업 항목은 "Solutions for NR to support non-terrestrial networks (NTN)"(NR_NTN_solutions, UID 860046, WID RP-221169)다. 이 작업 항목이 NTN 지원을 "into the NR protocol and NG-RAN architecture"에 넣었다고 적는다.
  - IoT NTN은 5.2(NB-IoT/eMTC support for Non-Terrestrial Networks)에 있다.
- 출처: TS 38.300 V17.0.0 원본 https://www.3gpp.org/ftp/Specs/archive/38_series/38.300/38300-h00.zip , 판 목록 https://www.3gpp.org/ftp/Specs/archive/38_series/38.300/ , TR 21.917 V17.0.1 원본 https://www.3gpp.org/ftp/Specs/archive/21_series/21.917/21917-h01.zip

### A20. cFS, 42, COSMOS, CryptoLib — 수정 (COSMOS 판)

- cFS:
  - 공식 페이지 https://etd.gsfc.nasa.gov/capabilities/core-flight-system/ (cfs.gsfc.nasa.gov가 이리로 넘어간다). 저장소 https://github.com/nasa/cFS
  - 논문: D. McComas, J. Wilmot, A. Cudmore, "The Core Flight System (cFS) Community: Providing Low Cost Solutions for Small Spacecraft," *30th Annual AIAA/USU Conference on Small Satellites*, 2016, SSC16-IV-1. NTRS https://ntrs.nasa.gov/citations/20160010300
- 42:
  - 저장소 https://github.com/ericstoneking/42 (README: "42 is a comprehensive general-purpose simulation of spacecraft attitude and orbit dynamics.")
  - NASA 소프트웨어 카탈로그 GSC-16720-1 https://software.nasa.gov/software/GSC-16720-1 ("42: A Comprehensive General-Purpose Simulation of Attitude and Trajectory Dynamics and Control of Multiple Spacecraft Composed of Multiple Rigid or Flexible Bodies", Open Source)
  - 저자 자료: E. Stoneking, "42: An Open-Source Simulation Tool for Study and Design of Spacecraft Attitude Control Systems," 강연, NASA GSFC, 2018. NTRS https://ntrs.nasa.gov/citations/20180000954 (초록: "publicly available as open source since 2014"). 동료 심사 논문은 찾지 못했다. 카탈로그와 저장소를 인용한다.
- COSMOS:
  - 이 트윈이 돌리는 것은 Ball Aerospace COSMOS 4.5.0이다(`ballaerospace/cosmos:4.5.0`, [live_ot/README.md](../../live_ot/README.md)).
  - 인용: Ball Aerospace, *COSMOS*, v4.5.0, 2020-11-06. https://github.com/BallAerospace/COSMOS , https://github.com/BallAerospace/COSMOS/releases/tag/v4.5.0 . README에 따르면 Ball은 개발을 멈췄다.
  - 후속은 OpenC3 COSMOS다(https://openc3.com/ , https://github.com/OpenC3/cosmos , https://docs.openc3.com/). README는 COSMOS를 Ryan Melton·Jason Thomas가 처음 만들었고 지금은 OpenC3, Inc.가 만든다고 적는다.
  - 초안 참고문헌 표의 "COSMOS | OpenC3 COSMOS"는 실제 판과 다르다. "Ball Aerospace COSMOS 4.5.0 (now continued as OpenC3 COSMOS)"로 고친다.
  - 이름이 같은 다른 소프트웨어가 있다. Castanon Remy 외(C3)가 쓴 COSMOS는 Hawaii Space Flight Laboratory의 "Comprehensive Open-architecture Solution for Mission Operations Systems"다(그 논문 참고문헌 [11]). 비교표에서 섞지 않는다.
- CryptoLib:
  - 저장소 https://github.com/nasa/CryptoLib (README: "Provide a software-only solution using the CCSDS Space Data Link Security Protocol - Extended Procedures (SDLS-EP)", cFS 위성과 지상국 사이의 통신 보호)
  - 논문: D. C. Cutright, S. A. Zemerick, R. J. Brown, J. P. Lucas, "The State of CryptoLib – The Open-Source Satellite Cryptography Library," Ground System Architectures Workshop (GSAW), 2024. NTRS https://ntrs.nasa.gov/citations/20230015937
  - 개발 주체: NOS3 SSC23 논문에 "CryptoLib was originally developed by the JSTAR team to support interoperability testing between the ESA and NASA"라고 적혀 있다(A11 출처).

---

## 3. B. 사실 주장 확인

### B21. Enercon22 — 수정 ("독일" → "중부 유럽")

- 1차 출처: Enercon 보도자료 세 건. enercon.de 개편으로 원래 주소가 사라졌고(현재 사이트 검색 결과 없음), Internet Archive 보관본으로 읽었다.
  - 2022-03-01 "Disruption of satellite link to wind energy converters": "a total of 5,800 WECs in central Europe … have been affected by the outage of the link." 같은 글은 총 출력을 11 gigawatts라고 적는다. 원격 감시·제어는 "only possible to a limited extent"였고, 발전기는 자동 운전을 계속했으며, 계통 운영자의 접근은 유지됐다.
  - 2022-04-01 "Over 85 per cent of WECs back online…"과 2022-04-19 "Over 95 per cent of WECs back online…": 원인을 "a cyberattack on the KA-SAT satellite"로 적는다. 숫자는 "5,800 ENERCON WECs in central Europe with a total installed power of more than 10 gigawatts"로 바뀌었다.
- 정부 자료: 독일 BSI 『The State of IT Security in Germany in 2022』 p. 49 사건 상자가 "around 5,800 wind turbines could no longer be maintained via remote maintenance"라고 쓴다. 다만 이 숫자의 각주는 Der Spiegel 기사다.
- 권장 문구: "About 5,800 Enercon wind turbines in central Europe (11 GW) lost satellite-based remote monitoring and control; the turbines kept running in automatic mode [Enercon22]." 독일만이라고 쓰지 않는다. "lost"를 쓰려면 "satellite-based"를 붙인다.
- 출처:
  - 2022-03-01 보관본 http://web.archive.org/web/20220301145326/https://www.enercon.de/en/news/news-detail/cc_news/show/News/disruption-of-satellite-link-to-wind-energy-converters/
  - 2022-04-01 보관본 http://web.archive.org/web/20220404131021/https://www.enercon.de/en/news/news-detail/cc_news/show/News/over-50-per-cent-of-wecs-back-online-following-disruption-to-satellite-communication/
  - 2022-04-19 보관본 http://web.archive.org/web/20220427193657/https://www.enercon.de/en/news/news-detail/cc_news/show/News/over-95-per-cent-of-wecs-back-online-following-disruption-to-satellite-communication/
  - BSI https://www.bsi.bund.de/SharedDocs/Downloads/EN/BSI/Publications/Securitysituation/IT-Security-Situation-in-Germany-2022.pdf?__blob=publicationFile

### B22. SolarWinds8K — 수정 (문구)

- 1차 출처: SolarWinds Corporation, Form 8-K, Date of Report December 14, 2020, Item 8.01 Other Events (accession 0001628280-20-017451).
- 원문: SolarWinds는 약 33,000 Orion 유지보수 고객에게 연락했다. 그리고 실제 수는 "…may have had an installation of the Orion products that contained this vulnerability to be fewer than 18,000."이라고 적었다. 취약 업데이트는 "released between March and June 2020"이다.
- 권장 문구: "SolarWinds stated that fewer than 18,000 customers may have installed the trojanized Orion updates [SolarWinds8K]." "up to about 18,000 installed"는 확정처럼 읽힌다. 원문은 상한 추정("fewer than", "may have")이다.
- 출처: https://www.sec.gov/Archives/edgar/data/1739942/000162828020017451/swi-20201214.htm (EDGAR는 자동 요청을 거부해 브라우저로 읽었다)

### B23. HAS — 확인

- 횟수와 해: 공식 사이트에는 HAS1–HAS4 네 차례만 있다(2026-11 확인). https://hackasat.com/
  - HAS1(2020): 예선 2020년 봄, 결선 2020-08-07~09 DEF CON Safe Mode(가상). 결선 8팀.
  - HAS2(2021): 예선 2021-06, 결선 2021-12-11~12, 24시간 가상 공격·방어전.
  - HAS3(2022): 예선 2022-05-21~22, 결선 2022-10-22~23.
  - HAS4(2023): 예선 2023-04-01~02, 결선 2023-08-11~13 DEF CON 31 Aerospace Village.
  - 각 회의 페이지: https://hackasat.com/hackasat1/ , /hackasat2/ , /hackasat3/ , /hackasat4/
- 주최:
  - 2020: "the Department of the Air Force and DOD's Defense Digital Service"(af.mil, 2020-08-03).
  - 2021: 공군부가 발표했고, AFRL 공보실 글이 우주군 SSC 사이트에 실렸다(2021-12-13).
  - 2023: AFRL 2023-07-19 기사가 "Sponsored by AFRL and SSC, Hack-A-Sat is an opportunity for a global community of security researchers…"라고 쓴다. AFRL 사실표는 "The Department of the Air Force presents Hack-A-Sat"이라고 쓴다. Aerospace Corp. 사실표는 "hosted jointly by the U.S. Air Force and U.S. Space Force"라고 쓴다.
  - 정리하면 "AFRL과 미 우주군(SSC)"이 맞다. 2020년에는 DDS가 공동 주최였다.
- 플랫샛:
  - AFRL 사실표(AFRL-2023-0850, 2023-02): "Hack-Sat 1: Flatsat based competition with one indirect On-Orbit challenge." "Hack-A-Sat 2: 1st ever attack/defend competition on flatsats with digital twins to emulate commands for all competitors." "Hack-A-Sat 3: Attack/defend style competition on Moonlighter-based digital twin."
  - SSC 2021 기사 사진 설명: HAS2 결선 8팀 모두가 "physical satellite hardware called a flat-sat and digital twin software"를 받았다.
  - 운영사(Cromulence)가 공개한 결선 저장소에 따르면 플랫샛은 cFS(OpenSatKit)와 COSMOS를 돌렸다. HAS2에는 42도 들어갔다.
  - 따라서 "결선에 플랫샛을 썼다"는 HAS1·HAS2에 맞다. HAS3은 디지털 트윈이었다.
- HAS4와 Moonlighter: hackasat.com HAS4 페이지가 "Five Finalist Teams competed on Moonlighter, an orbiting satellite."라고 쓴다. AFRL 기사는 HAS4 결선이 "the first on-orbit Capture the Flag" 대회라고 쓴다.
- 출처:
  - af.mil 2020 https://www.af.mil/News/Article-Display/Article/2297917/us-defense-air-force-departments-invite-hackers-to-re-imagine-how-space-systems/
  - SSC 2021 https://www.ssc.spaceforce.mil/Newsroom/Article/2871574/daf-declares-hack-a-sat-challenge-winners-aims-to-reduce-space-vulnerability
  - AFRL 사실표 https://afresearchlab.com/wp-content/uploads/2022/09/AFRL_Hack-A-Sat-4_FS-0223.pdf
  - AFRL 2023-03-29 "Hack-A-Sat competition highlights on-orbit hacking" https://afresearchlab.com/?p=9659
  - AFRL 2023-07-19 https://afresearchlab.com/news/hack-a-sats-moonlighter-satellite-deploys-to-low-earth-orbit-after-last-months-successful-launch/
  - Cromulence 저장소 https://github.com/cromulencellc/hackasat-final-2020 , https://github.com/cromulencellc/hackasat-final-2021 , https://github.com/cromulencellc/hackasat-finals-2022 , https://github.com/cromulencellc/hackasat-finals-2023

### B24. Moonlighter — 확인

- 기관: The Aerospace Corporation이 위성과 지상 구간을 만들었다. 사실표 원문은 "Moonlighter is a cyber test platform developed in partnership with Space Systems Command (SSC) and the Air Force Research Laboratory (AFRL)."이다. AFRL 기사는 ISS National Laboratory를 발사 협력 기관으로 더한다.
- 발사: AFRL 기사 원문은 "The 3U CubeSat left Earth's atmosphere aboard SpaceX CRS-28 June 5 at 11:47 a.m. ET, arriving at the ISS on June 6 at 5:54 a.m. EST. After about a month on the ISS, Moonlighter was deployed into low earth orbit on July 5 at 6:05 a.m. EST."이다. 같은 글에 "launched Moonlighter on June 6"이라는 문장도 있다. 발사 시각을 적은 문장을 따라 2023-06-05로 쓴다.
- "해킹 샌드박스": Aerospace 사실표가 "Moonlighter is the world's first and only hacking sandbox in space"라고 쓴다. AFRL 사실표도 "the world's 1st hacking sandbox in space"라고 쓴다.
- 덧붙임: 사실표에 따르면 지상 구간은 클라우드 기반이다. 초안 표 1의 "Real ground software: Yes" 칸에 참고한다.
- 출처: Aerospace 사실표 https://aerospace.org/sites/default/files/2023-04/AK23_114_Fact%20Sheet_Moonlighter_REVB.pdf , AFRL 2023-07-19 기사(B23 링크). aerospace.org 보도 페이지는 봇 확인에 막혀 읽지 않았다.

### B25. OPSSAT — 확인

- 임무 기간: "Launched on 18 December 2019", "came to an end during the night of 22—23 May 2024 (CEST)"(ESA, 2024-06-04).
- Thales 시연(보도자료 2023-04-25):
  - 행사: CYSAT 3회, 2023-04-26~27, 파리 Station F.
  - 내용: ESA가 OPS-SAT 장악을 흉내 낼 위성 시험대를 마련했다. Thales 공격 보안팀(연구원 4명, 그룹 ITSEF와 함께)이 위성 탑재 시스템에 들어가 응용 환경을 장악했다. 표준 접근 권한을 썼다.
  - 그 뒤 여러 취약점을 이용해 악성 코드를 넣었다. GPS, 자세 제어, 탑재 카메라를 다루는 시스템을 장악했다. 지상으로 보내는 영상을 바꾸고 일부 지역을 가렸다.
  - ESA 통제: "ESA had access to the satellite's systems to retain control and ensure a return to normal operation."
- ESA 쪽 기술(2023-05-04): ESA는 "supervised the tests and retained control throughout the demonstration"라고 쓴다. 시연 뒤 ESA 팀이 위성을 이전의 안전한 소프트웨어 상태로 되돌렸다.
- 주의: ESA 글은 수행 팀을 "Thales Alenia Space" 전문가로 적는다. Thales 보도자료는 "Thales's offensive cybersecurity team"으로 적는다. 논문에는 "Thales"로 쓰고 두 출처를 함께 단다.
- 출처: https://www.esa.int/Enabling_Support/Operations/Mission_complete_for_ESA_s_OPS-SAT_flying_laboratory , https://www.esa.int/Enabling_Support/Operations/ESA_oversees_in-orbit_cybersecurity_demonstration , https://www.thalesgroup.com/en/news-centre/press-releases/thales-seizes-control-esa-demonstration-satellite-first-cybersecurity

---

## 4. C. 비교 대상: 우주·위성 보안 테스트베드, 모의기, 디지털 트윈 (2020–2026)

찾은 범위: SpaceSec 2023–2026 프로그램 39편 전부(§4.4), NDSS 본회의, IEEE Access, IEEE Aerospace, AIAA ASCEND·SciTech, ESA 3S 2025, ECCWS, ACM REP, IEEE SCC, USENIX ATC, arXiv 프리프린트.

### 4.1 요약표

○ 재현, △ 일부·단순화, × 없음. "기관 망"은 여러 조직의 망과 그 사이 보안 통제다.

| # | 연구 | 위성 | 지상 | RF 링크 | 기관 망 | 공급망 | 실제 FSW·GSW | 충실도 진술 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| C1 | Urbano 외, 3S 2025 | ○ NOS3 기반, 성좌·ISL | ○ COSMOS MCS, Front End | × UDP로 대체, 정적 라우팅 | △ 사이버 레인지(CITEF)에 VM으로 올림 | △ 위협으로만 언급 | ○ cFS, CryptoLib, 42, OpenC3 COSMOS | △ 검증은 다음 단계라고 밝힘 |
| C2 | Kim·Ryou, IEEE Access 2026 | ○ cFS v6.7 | ○ OpenC3 COSMOS, CCSDS TC 검증 모뎀 | × 전파·도플러·비트 오류 제외 | × 단일 호스트 3노드 | × | ○ cFS, OpenC3 COSMOS | ○ 한계 절에 명시 |
| C3 | Castanon Remy 외, SpaceSec 2025 | ○ 실물 CubeSat | ○ 지상국, 사용자 단말 | ○ SDR 실제 RF | × | × | ○ cFS, HSFL COSMOS(다른 COSMOS) | ○ 7속성 충실도 틀 |
| C4 | Idan 외, SpaceSec 2025 / Peled 외, REP 2025 | ○ 실물 1U와 환경 모사 | ○ 무선·Wi-Fi 지상국 | ○ 실험실 무선 | × | △ 사전 설치 악성 코드로 가정 | △ 지상만(COSMOS 4) | △ 환경 모사와 데이터셋, 등급 없음 |
| C5 | Collins 외, SpaceSec 2024 | △ Ubuntu VM | △ VM | △ STK 궤도 사건으로 연결·대역·지연 | △ 공격·방어 망 | × | × | ○ 타당성 한계 명시 |
| C6 | Finke 외, ASCEND 2023 | ○ 상용 CubeSat(2차 기술) | △ 제어 컴퓨터 | × 케이블 CSP(2차 기술) | × | × | 미확인 | 미확인 |
| C7 | López-Morales 외, NDSS 2026 | ○ 모의 위성과 실제 비행 SW | ○ MCS, Gpredict, YAMCS | △ 무선 모의기, 궤도 위성과 HIL | × 인터넷 노출 허니팟 | × | ○ SUCHAI FS, RACCOON OS, YAMCS | ○ 운용자 설문, 실제 공격 22건 |
| C8 | Vanlyssel 외, IEEE Aero 2026 (+SpyChain) | ○ NOS3 | ○ COSMOS(NOS3) | × 언급 없음 | × | ○ 부품 공급망 임플란트 | ○ cFS, COSMOS | × |
| C9 | McAmis 외, SpaceSec 2026 | ○ cFS와 Basilisk 폐루프 | × | × | × | ○ 침해된 주변장치 | ○ cFS | △ 소프트웨어 전용 에뮬레이션이라고만 |
| C10 | Chan 외, ECCWS 2026 (HADES) | ○ NOS3, cFS | ○ Open MCT | 미확인 | △ T-Pot 허니팟 | × | ○ cFS | × 초록 기준 |
| 본 논문 | — | ○ NOS3(cFS, 42) | ○ COSMOS 4.5, CryptoLib | ○ 궤도로 열리는 S밴드 모델 | ○ 3기관, 구역 13, 방화벽 7 | ○ 배포 경로 시나리오(결과 대기) | ○ | ○ 자체 단계(L3) |

### 4.2 연구별 메모

#### C1. Urbano 외 — NOS3 기반 성좌 모의기와 사이버 레인지 (가장 가까운 기술 구성)

- 서지: S. Urbano, V. Nicomette, L. Lolive, J. Girard, P. Bacquet, P. Hebrard, G. Auriol, L. Cintrat, B. Deporte, J. Airaud, M. Merialdo, "A Satellite Constellation Simulator for Space Systems Cybersecurity Research and Development," *Security for Space Systems (3S) 2025*, ESA ESTEC, Noordwijk, Nov. 4–6, 2025.
  - 논문 PDF는 ESA Indico에 있다. 2026-11-24 현재 IEEE Xplore에서 이 제목은 검색되지 않는다. 같은 학회의 다른 논문(C 추가 목록의 Santorsola 외)은 IEEE Xplore에 있으므로 제출 전에 다시 찾는다.
  - 소속: IRT Saint-Exupéry, LAAS-CNRS, Thales Alenia Space, Starion, CNES 등.
- 재현:
  - NOS3 v1.6.2(cFS, CryptoLib, 42, OpenC3 COSMOS)를 위성별 VM, MCS별 VM, 42 VM으로 나눴다.
  - 성좌용 ISL·라우팅 장치(ISL/RM)와 지상 Front End를 더했다. CCSDS TC/TM transfer frame 계층을 되살렸다.
  - 공격 입력 생성기와 공격 라이브러리, 탑재 IDS, 지상 탐지기 HIL(Gatewatcher), CITEF 사이버 레인지 연동을 더했다.
- 한계(원문):
  - "The physical layer (RF link) is not simulated in NOS3. CCSDS TF are passed over UDP to represent the RF link."
  - 라우팅은 정적이다. 위성 위치와 가시성에 따른 동적 라우팅은 "will be considered in further releases"다.
  - 개발 중이라 "we will focus more on methods instead of performance and validation"이라고 밝힌다.
- 공급망은 위협 서술에만 나온다(위성에 넣기 전 소프트웨어 침해).
- 같은 팀의 관련 출판(서지 메타데이터만 확인):
  - "A Novel Simulation Platform for Space Systems Cybersecurity R&D," 58th IAA Symposium on Safety, Quality and Knowledge Management in Space Activities, pp. 364–378, 2025, DOI 10.52202/083095-0031
  - Lolive 외, "Attack Scenarios and Embedded Intrusion Detection for Space Systems," 2026 21st European Dependable Computing Conference (EDCC), pp. 63–71, DOI 10.23919/EDCCCPS00001.2026.00021
- 본 논문과의 차이: 위성 쪽 구성(NOS3, cFS, CryptoLib, COSMOS)은 거의 같다. 그러나 RF 링크를 UDP로 대신하고 라우팅이 정적이다. 위성 공급망의 기관 망과 방화벽도 없다. 본 논문은 이 둘(궤도로 열리는 링크, 3기관 망)을 더한 것으로 자리 잡는다.
- 출처: https://indico.esa.int/event/571/attachments/7211/13615/A%20Satellite%20Constellation%20Simulator%20for%20Space.pdf , 행사 https://indico.esa.int/event/571/ , https://doi.org/10.52202/083095-0031 , https://doi.org/10.23919/EDCCCPS00001.2026.00021

#### C2. Kim·Ryou — cFS와 OpenC3 COSMOS로 만든 ATT&CK–SPARTA 공격 연쇄 (가장 가까운 공격 연쇄)

- 서지: K.-H. Kim, J.-C. Ryou, "Integrated ATT&CK–SPARTA Threat Modeling and Security Validation for NewSpace Systems: An Emulation-Based Testbed Approach," *IEEE Access*, vol. 14, pp. 99227–99239, 2026. DOI: 10.1109/ACCESS.2026.3707097
- 재현: 3노드 에뮬레이션이다. 노드는 NASA cFS v6.7 CubeSat 모의기, 7단계 CCSDS TC 검증 파이프라인을 가진 Python 지상국 모뎀, OpenC3 COSMOS 지상국이다.
- 공격: IT 지상 영역(ATT&CK)에서 우주 영역(SPARTA)으로 넘어가는 경계 TTP 4개(PIVOT-01~04)를 정의했다.
- 방어: 탑재 교차상관 IDPS(SEC_APP)를 만들고 5개 시나리오를 300회 돌려 탐지율을 쟀다.
- 한계(원문):
  - L1 Emulation Fidelity: "RF propagation delays, Doppler shifts, and radiation-induced bit errors are excluded."
  - L3: 단일 호스트 구조라 분산 지상국 운용과 다중 홉 라우팅은 다루지 않는다.
  - 본문에 공급망, 방화벽, Docker라는 말은 없다(브라우저 본문 검색).
- 본 논문과의 차이: 지상에서 위성으로 가는 연쇄를 실제 cFS와 COSMOS로 돌린다는 점은 같다. 그러나 기관 망, 구역, 방화벽, 궤도로 열리는 링크가 없고, 공급망 대신 지상 IT 침투에서 출발한다.
- 출처: https://ieeexplore.ieee.org/document/11578957 , Crossref https://api.crossref.org/works/10.1109/ACCESS.2026.3707097

#### C3. Castanon Remy 외 — 우주 보안 테스트베드 충실도 틀 (2.5절과 직접 겹침)

- 서지: J. L. Castanon Remy, C. Chang, E. Ear, S. Xu, "Space Cybersecurity Testbed: Fidelity Framework, Example Implementation, and Characterization," in *Proc. Workshop on Security of Space and Satellite Systems (SpaceSec) 2025*, San Diego, CA, USA, 2025. DOI: 10.14722/spacesec.2025.23042 (arXiv:2507.11763)
- 충실도 틀: 초록은 "a framework for characterizing the fidelity of space cybersecurity testbeds"라고 쓴다. 속성은 7개다. 시스템 모델이 Hardware, Firmware & Software, Data Collection, Mission이고, 위협 모델이 Threat Model, Mission-based Attack이고, 방어가 Defense Capability다.
- 재현: 실물 4구간이다.
  - 우주: CubeSat 한 기. Pi5에서 cFS와 GNU Radio가 돈다.
  - 지상: 지상국 한 곳. HSFL COSMOS와 GNU Radio를 쓴다.
  - 사용자: 단말 둘.
  - 링크: SDR로 실제 RF를 쓴다.
  - 논문은 "our testbed does not use any simulated segment but rather uses real systems and channels"라고 쓴다.
- 관련 연구 그림: 저자들은 문헌의 우주 테스트베드를 셋(Finke 외 2023, Merge/Space 2024, Costin 외 2023)으로 본다.
- 본 논문과의 차이: 이 틀은 테스트베드가 무엇을 수용하는지를 속성별로 서술한다. 운용 환경과의 유사도를 누적 단계로 매기지 않고, 매개변수 출처와 동기화도 다루지 않는다. 기관 망과 공급망도 없다. 본 논문의 단계(L1–L5)는 이 틀과 겹치는 부분을 인정하고 차이를 밝혀야 한다(§5).
- 출처: https://www.ndss-symposium.org/ndss-paper/auto-draft-618/ , PDF https://www.ndss-symposium.org/wp-content/uploads/spacesec25-final42.pdf

#### C4. AegisSat — 실물 CubeSat과 우주 환경 모사

- 서지:
  - R. Idan, R. Peled, A. Ben Siman Tov, E. Markus, B. Zadov, O. Chodeda, Y. Fadida, O. Holschke, J. Plachy, Y. Elovici, A. Shabtai, "AegisSat: A Satellite Cybersecurity Testbed," SpaceSec 2025. DOI: 10.14722/spacesec.2025.23069
  - 확장판: R. Peled, R. Idan, T. Galor, O. Chodeda, E. Marcus, A. Shabtai, Y. Elovici, "A Reproducible and Open-Source Testbed for Satellite Cybersecurity," in *Proc. 3rd ACM Conference on Reproducibility and Replicability (ACM REP '25)*, Vancouver, 2025, pp. 51–61. DOI: 10.1145/3736731.3746144 (Crossref 메타데이터만 확인, ACM DL은 막힘)
- 재현:
  - 위성: 교육용 1U 나노위성에 Raspberry Pi Zero 2W를 붙였다. 본문은 위성 이름을 "EAST"로 적고, 교육용 나노위성 논문(Sánchez 외, INTED2021, 참고문헌 [22])을 단다.
  - 환경 모사: 3축 헬름홀츠 코일, 태양광 LED, 지구 영상 화면.
  - 지상: 무선·Wi-Fi 지상국과 Ball COSMOS v4 관제.
  - 그 밖에 공격 관리자, 라벨을 붙인 텔레메트리 데이터셋.
- 공급망: "pre-installed malware injected via a supply chain attack"을 명령으로 깨우는 시나리오가 있다. 침투 경로는 재현하지 않고 이미 설치된 것으로 둔다.
- 후속 사용: LighTellite(SpaceSec 2026)가 AegisSat에서 58회 궤도 모의로 평가했다.
- 출처: https://www.ndss-symposium.org/wp-content/uploads/spacesec25-final69.pdf , https://doi.org/10.1145/3736731.3746144 , LighTellite https://www.ndss-symposium.org/wp-content/uploads/spacesec26-13.pdf

#### C5. Merge/Space — 궤도 사건으로 구동하는 망 에뮬레이션 (가장 가까운 망 쪽 방법)

- 서지: M. P. Collins, A. Hussain, J. P. Walters, C. Ardi, C. Tran, S. Schwab, "Merge/Space: A Security Testbed for Satellite Systems," SpaceSec 2024. DOI: 10.14722/spacesec.2024.23074
- 재현:
  - USC-ISI Merge 망 테스트베드(Moa 링크 에뮬레이션) 위에 STK 궤도 자료를 "orbital events file"로 바꿔 넣는다. 위성과 지상국 사이 연결, 대역, 지연을 시간에 따라 켜고 끈다.
  - 위성은 Ubuntu VM("Reasonably Exploitable Image")이다.
  - DoS(SPARTA IMP-0003), 스캔, 유출을 시험한다.
- 충실도(원문): "the goal at this time was security compliance rather than deep fidelity to current satellite implementation." 결론에서 "significant validity challenges"를 인정한다. 다음 단계로 RTOS 이미지와 CCSDS 프로토콜을 꼽는다.
- 본 논문과의 차이: 궤도로 링크를 여닫는 망 에뮬레이션이라는 발상은 같다. 그러나 실제 비행·지상 SW, CCSDS, 기관 망 구조가 없다.
- 출처: https://www.ndss-symposium.org/wp-content/uploads/spacesec2024-74-paper.pdf

#### C6. Finke 외 — MITRE Commercial Space Cybersecurity Research Lab

- 서지: J. Finke, R. Thummala, R. Elbasheer, P. Hansen, W. Henry, D. Mamula, A. M. Noor, T. York, K. Zheng, G. Falco, "Satellite Cybersecurity Testbed to Improve Commercial Space Security," in *ASCEND 2023*, Las Vegas, NV, Oct. 23–25, 2023, AIAA 2023-4768. DOI: 10.2514/6.2023-4768 (CC BY 4.0)
- 초록: MITRE의 Commercial Space Cybersecurity Research Lab(CSCRL)을 소개한다. NIST CSF를 상용 우주 시스템에 적용하는 연구를 다룬다.
- 구성(2차 기술): C3는 "Commercial CubeSat, NUC control computer, Cable-based CSP"로, AegisSat은 비우주 등급 상용 부품을 쓰고 위성을 블랙박스로 다룬다고 요약한다.
- 본문 PDF는 받지 못했다(AIAA 403). 구성과 충실도 칸은 1차 확인이 아니다.
- 출처: https://arc.aiaa.org/doi/10.2514/6.2023-4768 , Crossref https://api.crossref.org/works/10.2514/6.2023-4768

#### C7. HoneySat — 지상과 위성을 함께 모사하는 고상호작용 허니팟

- 서지: E. López-Morales, U. Planta, G. Marra, C. González, J. Hopkins, M. Garoosi, E. Obreque, C. Rubio-Medrano, A. Abbasi, "HoneySat: A Network-based Satellite Honeypot Framework," in *Proc. Network and Distributed System Security Symposium (NDSS) 2026*. DOI: 10.14722/ndss.2026.240537
- 재현:
  - 지상: SUCHAI MCS, Gpredict, VNC. CCSDS 판은 YAMCS.
  - 위성: 실제 비행 SW(SUCHAI FS, libCSP 생태계. CCSDS 판은 RACCOON OS)와 Satellite Simulator(물리 과정·센서·서브시스템).
- 현실성 주장: 운용자 10명 설문에서 90%가 현실적이라고 답했다. 인터넷에 배치해 실제 공격 상호작용 22건을 모았다. 궤도 위의 운용 SmallSat과 HIL로 통신했다.
- 본 논문과의 차이: 허니팟이라 목적이 공격자 관찰이다. 기관 망, 공급망, 링크 조건은 다루지 않는다. Kim·Ryou(C2)는 HoneySat을 "the closest work to ours in technical fidelity"라고 불렀다.
- 출처: https://www.ndss-symposium.org/wp-content/uploads/2026-f537-paper.pdf

#### C8. Vanlyssel 외 — NOS3 안의 공급망 임플란트

- 서지:
  - J. Vanlyssel, G.-C. Roman, A. Anwar, "Silent Subversion: Sensor Spoofing Attacks via Supply Chain Implants in Satellite Systems," in *2026 IEEE Aerospace Conference*, Mar. 2026, pp. 1–10. DOI: 10.1109/AERO66936.2026.11519913
  - 앞선 프리프린트: J. Vanlyssel, E. Sobrados, R. Anwar, G.-C. Roman, A. Anwar, "SpyChain: Multi-Vector Supply Chain Attacks on Small Satellite Systems," arXiv:2510.06535, v2 2025-10-14. Journal-ref 없음.
- 재현:
  - Silent Subversion: NOS3에서 판매사 공급 부품으로 위장한 악성 cFS 앱이 통합을 통과했다. 그 앱의 위조 텔레메트리를 COSMOS가 정상으로 받았다.
  - SpyChain: 독립·공모형 하드웨어 공급망 위협 5단계를 NOS3에서 시연했다. 저자들은 NOS3 팀이 결과를 확인했다고 적는다.
- 본 논문과의 차이: 공급망을 NOS3에서 다룬 가장 가까운 연구다. 그러나 위협이 위성 안 부품에 머문다. 개발·AIT·운용 기관 사이의 배포 경로와 망은 없다.
- 출처: https://ieeexplore.ieee.org/document/11519913 , https://arxiv.org/abs/2510.06535

#### C9. McAmis 외 — cFS와 Basilisk로 본 침해 주변장치

- 서지: R. McAmis, C. Willison, R. Skowyra, S. Mergendahl, "The Compromised Satellite Peripheral Dilemma," SpaceSec 2026. DOI: 10.14722/spacesec.2026.23045
- 재현: 소프트웨어 전용 시험 하네스다. Linux 위 cFS가 탑재 컴퓨터 역할을 하고, Basilisk가 저궤도 강체 동역학을 계산한다. 별 추적기, ADCS, 반작용 휠 앱이 1 Hz 폐루프를 이룬다.
- 공격: 공급망으로 침해된 별 추적기가 값이나 시각을 조작한다. 저자들은 기존 위성 SW와 신뢰성 기법(예: cFS Limit Checker)으로는 악의적 주변장치를 다루기 어려워 설계자가 딜레마에 놓인다고 보였고, 완화책 두 가지를 구현해 평가했다.
- 본 논문과의 차이: 실제 cFS와 동역학 폐루프는 같은 수준이다. 지상, 링크, 망은 없다.
- 출처: https://www.ndss-symposium.org/wp-content/uploads/spacesec26-45.pdf

#### C10. HADES — NOS3, cFS, Open MCT, T-Pot

- 서지: A. Chan, S. Seo, A. James, "Defending the Cosmos: Honeypot-based Adversary Detection and Emulation System (HADES)," in *Proc. 25th European Conference on Cyber Warfare and Security (ECCWS)*, vol. 25, no. 1, pp. 166–175, 2026. DOI: 10.34190/eccws.25.1.4647
- 재현: 지상에 놓는 CubeSat 규모 허니팟 테스트베드다. NOS3, cFS, Open MCT, T-Pot을 묶었다. 초록은 "emulates telemetry and command functions of real satellite subsystems"라고 쓴다.
- 충실도: 초록에 명시적인 충실도·검증 진술이 없다. 본문은 읽지 못했다.
- 출처: https://papers.academic-conferences.org/index.php/eccws/article/view/4647

### 4.3 그 밖에 찾은 것

비교표에 넣을지는 쓰임에 따라 정한다. 모두 출판사·저자 페이지나 DOI 메타데이터로 확인했다. 본문을 읽지 못한 것은 따로 적었다.

- NOS3를 쓴 보안 연구:
  - M. G. Sahakian, S. Musuvathy, J. Thorpe, S. Verzi, E. Vugrin, M. Dykstra, "Threat Data Generation for Space Systems," *2021 IEEE Space Computing Conference (SCC)*, pp. 100–109, DOI 10.1109/SCC49971.2021.00018. 샌디아 연구다. NOS3 사례에서 GAN, VAE 등으로 위협 데이터를 만들었다. https://ieeexplore.ieee.org/document/9546288
  - Y. Fayyaz, S. N. Afrasiabi, L. Yang, K. El-Khatib, "CubeSat cybersecurity dataset for intrusion detection (CuCD-ID): Labelled NOS3/cFS telemetry (raw + augmented) with COSMOS reproduction scripts," *Data in Brief*, vol. 65, Art. 112598, Apr. 2026, DOI 10.1016/j.dib.2026.112598. Crossref 메타데이터만 확인했다(ScienceDirect 막힘). https://api.crossref.org/works/10.1016/j.dib.2026.112598
- Hack-A-Sat 결선 공개 자료(Cromulence): HAS1·HAS2 플랫샛 SW와 cFS(OpenSatKit)·COSMOS 배치, HAS2의 42 수정판, HAS3 디지털 트윈용 cFS·COSMOS다. 실제 비행·지상 SW를 쓴 경연 환경의 1차 자료다(B23 링크).
- 실물·실 링크 기반:
  - A. D. Santangelo, G. Falco, A. Viswanathan, "The LinkStar Cybersecurity 'Sandbox', a platform to test small satellite vulnerabilities within the Community – Updates and Lessons Learned," *AIAA SCITECH 2022 Forum*, DOI 10.2514/6.2022-0239. 지상에 둔 실제 CubeSat과 운용 중인 우주 통신망으로 세 구간을 다 시험한다. 앞선 판은 ASCEND 2021(DOI 10.2514/6.2021-4052)이다. https://arc.aiaa.org/doi/10.2514/6.2022-0239
  - A. Costin, H. Turtiainen, S. Khandker, T. Hämäläinen, "Towards a Unified Cybersecurity Testing Lab for Satellite, Aerospace, Avionics, Maritime, Drone (SAAMD) technologies and communications," SpaceSec 2023, DOI 10.14722/spacesec.2023.239280. 실습실 모듈로 ADS-B, AIS, ACARS, EFB, EPIRB/COSPAS-SARSAT를 공격·분석했다. CCSDS 지원은 개발 중이라고 적는다.
  - J. Huwyler, J. Pavur, G. Tresoldi, M. Strohmeier, "QPEP in the Real World: A Testbed for Secure Satellite Communication Performance," SpaceSec 2023, DOI 10.14722/spacesec.2023.239792. 실제 Ka·Ku 정지궤도 링크에서 QPEP 성능을 쟀다.
- 지상국·링크 시험대:
  - Y. W. Law, J. Slay, "SIEM4GS: Security Information and Event Management for a Virtual Ground Station Testbed," *Proc. 21st ECCWS*, pp. 150–159, 2022, DOI 10.34190/eccws.21.1.228. 가상 지상국(GSaaS)의 설계와 구현 계획이다. 블록은 MATLAB 위성 통신 툴박스로 만든 궤도·링크 모의기, REDHAWK로 만든 VITA 49 신호 합성기, CCSDS XTCE 관제, Elastic Stack SIEM이다. 본문은 이것이 "expanding our existing low-Earth-orbit satellite digital twin (Ormrod et al., 2021)"이라고 쓴다. 그 Ormrod 논문의 DOI(10.34190/IWS.21.044)는 풀리지 않았다. 저자 PDF https://ywlaw.github.io/pub/law2022siem4gs.pdf
  - M. Wallum, D. Fischer, J. Nowotnik, Ł. Pieczonka, M. Tkaczyk, "SEC_LAB: A Secure Communications Testbed for Space Missions," in *Space Operations: Beyond Boundaries to Human Endeavours*, Springer Aerospace Technology, 2022, pp. 447–469, DOI 10.1007/978-3-030-94628-9_20. ESA 보안 통신 시험대다. Crossref로 확인했고 본문은 읽지 않았다.
  - A. Santorsola, D. Mammone, S. Longari, F. Topputo, M. Mergè, "An End-to-End GEO Satellite Links Simulation Framework for Cyber Range Applications," *2025 Security for Space Systems (3S)*, Noordwijk, pp. 1–11. https://ieeexplore.ieee.org/document/11389406 (DOI 미표시)
  - M. Ciccaglione, L. Bracciale, P. Loreti, A. Miraval Zanon, "Cyber Range for Space Systems: Training Scenarios for Satellite Cybersecurity Preparedness," IS-EUD 2025 Workshops, CEUR-WS Vol-3978, 2025. OpenSatRange 훈련 시나리오다. https://ceur-ws.org/Vol-3978/
- 망 모의: G. Giuliari, T. Ciussani, A. Perrig, A. Singla, "ICARUS: Attacking low Earth orbit satellite networks," *USENIX ATC 21*, pp. 317–331. Starlink 형 성좌를 자체 Python 모의기(약 5,000줄)로 돌려 링크 범람 공격을 분석했다. https://www.usenix.org/conference/atc21/presentation/giuliari
- cFS 보안 구조(테스트베드는 아님):
  - S. Jero 외, "Securing the Satellite Software Stack," SpaceSec 2024, DOI 10.14722/spacesec.2024.23057. 위협과 과제를 정리한 위치 논문이다.
  - J. Furgala, S. Jero, A. Lin, R. Skowyra, "Porting NASA's core Flight System to the Formally Verified seL4 Microkernel," SpaceSec 2026, DOI 10.14722/spacesec.2026.23003.
- 범위 밖이지만 심사자가 떠올릴 선례: B. Bailey, "NASA IV&V's Cyber Range for Space Systems," GSAW 2019 발표, NTRS https://ntrs.nasa.gov/citations/20190001085 . 초록에 따르면 VM 70대가 넘는 가상 환경으로 NASA 강수 위성 기반 시설을 흉내 냈다. 레드·블루 연습의 목표는 "the simulated spacecraft that utilizes real NASA flight software"였다. 기관 IT망과 실제 비행 SW를 함께 둔 점에서 본 논문과 가깝다. 다만 동료 심사 논문이 아니다.
- 최신 프리프린트: N. Vinayaga-Sureshkanth, A. H. M. N. Sakib, M. B. Akram, D. R. Silva, M. Jadliwala, "MimicSat: A Reconfigurable Cyber-Physical Testbed For Small Satellite Systems and Cybersecurity Research," arXiv:2609.28228, 2026-09-23. 하드웨어와 소프트웨어 실행 환경이 같은 임무를 나눠 맡는다. NASA-STD-7009B를 따라 충실도를 "evaluated relative to the intended use of a configured mission run"으로 정의한다. 관련 연구 절이 위 목록 대부분을 정리해 둬서 교차 확인에 썼다. https://arxiv.org/abs/2609.28228

### 4.4 SpaceSec 2023–2026 전수 목록

NDSS 프로그램 페이지에 링크된 논문이다. ★는 테스트베드, 모의기, 에뮬레이션, 실제 비행 SW 실험과 관련된 것이다.

- 2023 (11): Securing the Cosmos(Pavur), COSPAS-SARSAT/EPIRB 위협, 센서 스푸핑 위치 논문, Death By A Thousand COTS, CLExtract, Firefly, 행성간 인터넷, ★위성 펌웨어 퍼징 사례(리호스팅), 수명 끝난 위성 공격, ★SAAMD 실습실, ★QPEP 실환경 테스트베드. https://www.ndss-symposium.org/ndss-program/spacesec-2023/
- 2024 (12): 저궤도 성좌 복원 라우팅, TT&C 키 관리, Sticky Fingers, ★Securing the Satellite Software Stack, 저궤도 위성 인터넷 웹사이트 지문, 위성 기반 항공 관제 보안, ★CubeSat 앱 샌드박스, 우주 AI 위험 분석, ★Merge/Space, COSPAS MAC, 지상 기반 시설 공격 회고(Hamill-Stewart·Rashid, 2.1절 후보), EPIRB PKI. https://www.ndss-symposium.org/ndss-program/spacesec-2024/
- 2025 (7): ★LeoCommon 지상국 관측망, ★Space Cybersecurity Testbed(C3), ★AegisSat(C4), Galileo TESLA 형식 검증, ★우주 통신 프로토콜 퍼징(ESA), Logical Maneuvers, OrbID. https://www.ndss-symposium.org/ndss-program/spacesec-2025/
- 2026 (9): SPARTA 기반 자동 위협 모델링(고려대), 위성 시간적 위험, 위성 ML 응용 위험, Orbital Escalation, ★Compromised Satellite Peripheral(C9), ★cFS의 seL4 이식, OTA 패치, ★LighTellite(AegisSat 사용), LEO 핸드오버의 PQC 비용. https://www.ndss-symposium.org/ndss-program/spacesec-2026/

---

## 5. 논문에 반영할 점

1. 2.5절 끝 문장 "None of these grades a security testbed by how much of the operational environment it reproduces"는 그대로 쓸 수 없다.
   - Castanon Remy 외(C3)가 우주 보안 테스트베드의 충실도를 7속성으로 서술하는 틀을 이미 냈다.
   - 차이로 내세울 점은 셋이다. (a) 본 논문 단계는 운용 환경과의 유사도를 누적 단계로 매긴다. (b) 매개변수 출처와 동기화(Kritzinger)를 축으로 둔다. (c) 기관 망과 공급망 구간까지 같은 단계로 잰다.
   - MimicSat(2026, 프리프린트)은 7009B를 따라 의도한 용도에 맞춘 충실도를 쓴다. 덧붙여 인용할 수 있다.
2. 2.3절 `[Part C …]` 자리에는 C1–C10을 넣는다. 묶는 방법은 둘이다.
   - NOS3·cFS 기반 보안 플랫폼: C1, C2, C8, C9, C10, Sahakian, CuCD-ID.
   - 실물·HIL 테스트베드: C3, C4, C6, LinkStar, HoneySat HIL.
   - 각 묶음의 한계는 저자들이 직접 쓴 문장(C1 RF·정적 라우팅, C2 L1·L3, C5 validity)으로 받친다.
3. 표 1에 행을 더한다.
   - "NOS3/cFS-based security platforms [Urbano25, KimRyou26, Vanlyssel26]": 실제 FSW·GSW ○, 링크 ×(UDP 또는 제외), 기관 망 ×
   - "Satellite cybersecurity testbeds [CastanonRemy25, Idan25, Finke23]": 실물 위성 ○, RF는 실험실 무선, 기관 망 ×, 충실도는 C3만 ○
4. 참고문헌 표:
   - 고칠 것: Pavur22(A13), Manulis(A15, 새 키 필요), NASA7009 → NASA-STD-7009B(A10), COSMOS → Ball COSMOS 4.5.0(A20), 3GPP-NTN → TS 38.300 V17.0.0 §16.14(A19)
   - NOS3 키에 Geletko 외 2018과 Lucas 외 2023을 단다.
   - 새 키: 42sim(GSC-16720-1), cFS(McComas 2016), CryptoLib(Cutright 외 2024)
5. 문구:
   - Enercon은 "central Europe", "satellite-based remote monitoring and control"로 쓴다.
   - SolarWinds는 "fewer than 18,000 … may have installed"로 쓴다.
   - HAS는 "AFRL and U.S. Space Force (SSC)"로 쓴다. 2020년은 Defense Digital Service 공동이다.
   - OPS-SAT 시연은 "under ESA control"로 쓴다(B25 인용 둘).
6. 3.2절 "NASA-STD-7009 rates how well a model has been verified, validated and used"는 7009B 구조(능력 평가 = 개발 단계의 검증·확인, 결과 평가 = 사용 단계)와 맞다. 덧붙이면 좋은 점: 7009B는 인자 평가를 하나로 합치지 말라고 한다. 그러니 단일 단계인 본 논문 척도는 신뢰도(credibility) 합산이 아니라 충실도라는 문장을 유지한다.
7. 서론 첫 문장의 근거로 SPD-5 Sec. 1 문장(A18)을 쓴다. "rarely state how close they are"의 근거로 Holm 외 초록 문장(A1)을 쓴다.
8. 조사 04 110행의 Pavur 게재처 오류는 별도로 고친다(이번 작업 범위 밖이라 손대지 않았다).

---

## 6. 막힌 출처와 남은 확인

- ScienceDirect: Yamin20, Williams94, CuCD-ID가 CAPTCHA로 막혔다. 풀지 않고 Crossref(출판사가 등록한 DOI 메타데이터)로 서지를 확인했다. 제출 전에 기관 접속으로 쪽 번호를 한 번 더 본다.
- ACM DL: REP '25(AegisSat 확장판) 페이지가 대기 화면으로 막혀 Crossref만 봤다. MiniCPS 페이지는 열렸다.
- aerospace.org 보도 페이지: 봇 확인에 막혔다. 같은 내용을 Aerospace 사실표 PDF와 AFRL 기사로 확인했다.
- AIAA PDF: Finke 외 2023 본문은 403이라 초록만 봤다. C6의 구성 칸은 C3·AegisSat의 2차 기술이다.
- Enercon: 원 보도자료가 사이트에서 사라졌다. Internet Archive 보관본(2022-03-01, 2022-04-04, 2022-04-27 수집)으로 읽었다. 논문에는 원래 주소와 보관본 주소를 함께 적는다.
- SEC EDGAR, af.mil, spaceforce.mil: 자동 요청을 막아 브라우저로 원문을 읽었다.
- Urbano 외(C1): 3S 2025 정식 출판(IEEE Xplore) 항목을 찾지 못했다. 제출 전에 다시 찾는다.
- 확인하지 않은 단서(MimicSat 관련 연구 절에서 봄): ESA Space Cyber Range, ESA Cybersecurity Laboratory, JPL Cyber Defense Laboratory, GMV CyberCUBE, Virginia Tech SmallSat 사이버보안 환경. 기관 소개 페이지라서 열어 보지 않았다. 인용하려면 따로 확인한다.

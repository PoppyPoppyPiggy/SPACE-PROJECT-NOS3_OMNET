# 학습 자료

[위키](Home.md) > 학습 자료

시나리오를 수행하기 전에 확인할 프로토콜, 소프트웨어, 기법 체계의 공식 문서다. 링크는 2026-12-02에 접속을 확인했다.

## 프로토콜

| 문서 | 이 테스트베드에서 해당하는 부분 |
| --- | --- |
| [CCSDS 232.0-B-4 TC Space Data Link Protocol](https://ccsds.org/Pubs/232x0b4e1c1.pdf) | 상향 TC 전송 프레임(우주선 ID, 가상 채널, 프레임 순서) |
| [CCSDS 132.0-B-3 TM Space Data Link Protocol](https://ccsds.org/Pubs/132x0b3.pdf) | 하향 TM 전송 프레임(마스터·가상 채널 프레임 카운트, 유휴 프레임) |
| [CCSDS 133.0-B-2 Space Packet Protocol](https://ccsds.org/Pubs/133x0b2e2.pdf) | cFS 명령·텔레메트리 우주 패킷(APID, 순서 번호) |
| [CCSDS 355.0-B-2 Space Data Link Security Protocol](https://ccsds.org/Pubs/355x0b2.pdf) | CryptoLib이 프레임에 붙이는 SDLS 보안 헤더(SPI, IV) |
| [CCSDS 727.0-B-5 CCSDS File Delivery Protocol (CFDP)](https://ccsds.org/Pubs/727x0b5e1.pdf) | 비행 소프트웨어 시나리오의 파일 전송 |
| [CCSDS 350.0-G-3 The Application of Security to CCSDS Protocols](https://ccsds.org/Pubs/350x0g3.pdf) | 링크 보안 적용의 배경 |

CCSDS 표준 문서의 전체 목록은 [CCSDS Blue Books](https://ccsds.org/publications/bluebooks/)에 있다.

## 소프트웨어

| 소프트웨어 | 문서 | 이 테스트베드에서의 역할 |
| --- | --- | --- |
| NASA cFS | <https://github.com/nasa/cFS> | 비행 소프트웨어. 명령 처리와 텔레메트리 송신 |
| NASA NOS3 | <https://github.com/nasa/nos3>, <https://nos3.readthedocs.io/> | 위성 시뮬레이터. cFS, 부품 모의기, 42를 함께 실행한다 |
| COSMOS 4.5 | <https://github.com/BallAerospace/COSMOS> | 지상 소프트웨어. 명령 생성과 텔레메트리 수신 |
| CryptoLib | <https://github.com/nasa/CryptoLib> | 링크 보안 처리. TC·TM 전송 프레임의 SDLS |
| 42 | <https://github.com/ericstoneking/42> | 궤도와 자세의 동역학 계산 |
| cFS CF | <https://github.com/nasa/CF> | CFDP 파일 전송 앱 |
| OMNeT++ | <https://omnetpp.org/documentation/> | 망 트윈의 시뮬레이션 엔진 |
| INET | <https://inet.omnetpp.org/docs/> | 망 트윈의 프로토콜·무선 모델 |
| Wireshark | <https://www.wireshark.org/docs/> | 관측점의 패킷 기록 열람 |

## 기법 체계

| 체계 | 문서 | 이 위키에서의 사용 |
| --- | --- | --- |
| SPARTA | <https://sparta.aerospace.org/> | 시나리오의 전술과 기법 번호 |
| MITRE ATT&CK for ICS | <https://attack.mitre.org/matrices/ics/> | 지상 장비에 대한 기법 번호 |
| Damn Vulnerable Drone 위키 | <https://github.com/nicholasaleks/Damn-Vulnerable-Drone/wiki> | 이 위키의 문서 구성과 읽는 순서 |

- sparta.aerospace.org는 중간 인증서를 송신하지 않아 일부 도구에서 TLS 검증에 실패한다. 확인 방법은 [SPARTA·ATT&CK 대응](Technique-Mapping.md#확인-기록)에 있다.

## 이 저장소의 문서

| 문서 | 내용 |
| --- | --- |
| [`GLOSSARY.md`](../../GLOSSARY.md) | 용어 |
| [`live_ot/README.md`](../../live_ot/README.md) | 실행 절차와 장비의 동작 |
| [`docs/EXPERIMENTS.md`](../EXPERIMENTS.md) | 손 실습 12개(DB, 시험 장비, 지향 오차, 우주 링크, NOS3 명령과 텔레메트리) |
| [`console/README.md`](../../console/README.md) | 콘솔 탭의 표시 항목, Wireshark 연동 |
| [`docs/design/05_mission_phases_and_planes.md`](../design/05_mission_phases_and_planes.md) | 운용 단계와 세 영역 |

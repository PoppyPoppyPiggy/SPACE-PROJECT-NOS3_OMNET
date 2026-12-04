# 네트워크 구조도

| 파일 | 내용 |
| --- | --- |
| [network.drawio](network.drawio) | draw.io 파일. 페이지 2개: ① 파일럿 A·B 구조(02 설계, 24노드) ② OT/ICS 목표 구조 v0(56노드·61링크, 실제 컨테이너 25) |
| [pilot_02.png](pilot_02.png) | ① 미리보기 |
| [ot_target.png](ot_target.png) | ② 미리보기 |

**생성물이다. 그림을 직접 수정하지 않는다.** 장비, 링크, 주소, 구역, 흐름은 `sot/<이름>/`의 topology·ipam·policy에서 생성한다. 화면 배치만 `sot/<이름>/view.yaml`에 있다. 수정할 내용은 원본에 반영하고 다시 생성한다. 생성기는 장비 수와 링크 수가 원본과 같은지 확인하고, 구역 바닥판이 겹치면 경고한다.

```bash
python3 tools/gen/sot_to_drawio.py sot/current_02 sot/ot_target -o docs/diagrams/network.drawio
python3 tools/gen/render_drawio.py docs/diagrams/network.drawio --page 0 -o docs/diagrams/pilot_02.png --scale 2
python3 tools/gen/render_drawio.py docs/diagrams/network.drawio --page 1 -o docs/diagrams/ot_target.png --scale 2
python3 -m pytest -q tests/gen
```

## 범례

- **아이콘**: draw.io의 Citrix(legacy) 라이브러리 아이콘을 쓴다. draw.io 기본 Network 라이브러리 아이콘은 평면형이어서 참고 이미지와 같은 입체 표현이 되지 않는다.
- **구역 바닥판 색** = Purdue 수준. L5 회색, L4 파랑, DMZ 주황, L3 초록, L2 노랑, L1 빨강.
- **단말 라벨**
  - `● Docker` = 실제 컨테이너. 업무 TCP 트래픽이 망 트윈을 경유한다.
  - `○ INET 시뮬레이션` = 트래픽 모델을 정하기 전까지 구조 검증에만 쓰는 단말.
- **점선 화살표** = 허용 업무 흐름. 화살표 방향은 연결을 시작하는 방향이고, 라벨은 원본의 흐름 ID다.
  - 파랑 = 기관 간
  - 청록 = 기관 내부 구역 간
  - 보라 = OT 내부(확장 범위)
- **회색 점선과 L0 아이콘** = 모델 밖 맥락(위성 본체, 챔버, 안테나).

## 레이어

draw.io에서 `보기 → 레이어`(Ctrl+Shift+L)로 켜고 끈다.

| 레이어 | 기본 |
| --- | --- |
| 구역 바닥판(Purdue 수준) | 켜짐 |
| 링크 | 켜짐 |
| 장비 | 켜짐 |
| 허용 업무 흐름 | 켜짐 |
| 차단 확인(N 흐름) | **꺼짐**. 켜면 차단 흐름(N1–N19)을 빨간 ✕로 표시한다 |
| 제목·범례·모델 밖 맥락 | 켜짐 |

## 열기

draw.io 데스크톱이나 app.diagrams.net에서 `network.drawio`를 연다. 미리보기 PNG는 `render_drawio.py`가 헤드리스 Chromium과 draw.io 공식 뷰어(viewer.diagrams.net)로 생성한다. 따라서 다시 렌더링하려면 인터넷 연결이 필요하다.

## 한계

이 그림은 **설계 구조**이며 실제 관측 트래픽이 아니다. 파일럿 A·B에서 실제 Docker 트래픽을 캡처하면 관측한 경로를 이 그림에 겹쳐 표시할 수 있다. 그때는 02 §8의 원칙에 따라 예정 경로는 점선, 관측한 구간은 실선으로 구분한다.

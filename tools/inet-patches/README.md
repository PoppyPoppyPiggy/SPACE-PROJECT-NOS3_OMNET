# INET 4.5.4 수정 패치

격리 INET 빌드(기본 `~/inet-4.5.4-emu`, `LIVE_INET_EMU`로 바꿀 수 있다)에 적용한다. [tools/setup/build-inet-emu.sh](../setup/build-inet-emu.sh)가 빌드 전에 자동으로 적용하고, 이미 적용된 패치는 건너뛴다. 설치본 `~/inet-4.5.4`는 건드리지 않는다.

| 패치 | 결함 | 영향 | 시험 |
| --- | --- | --- | --- |
| [0001-bpdu-cfg-serializer.patch](0001-bpdu-cfg-serializer.patch) | `Ieee8021dBpduSerializer::serialize`가 `case BPDU_CFG:` 바로 뒤의 `break;` 때문에 설정 BPDU 본문(31바이트)을 쓰지 않는다 | `fcsMode = "computed"`(실제 커널과 프레임을 주고받는 live 실행)에서 BPDU의 FCS가 맞지 않아 받는 스위치가 버린다. RSTP가 동작하지 않아 링이 루프가 된다. 기본값 `declared`에서는 드러나지 않는다 | [tests/ring/test_rstp_ring.py](../../tests/ring/test_rstp_ring.py) |

찾은 경위는 [live_ot/README.md](../../live_ot/README.md)의 "처음 리허설이 26/31이었던 원인"에 있다. INET 상위 버전에서 고쳐졌는지는 확인하지 않았다.

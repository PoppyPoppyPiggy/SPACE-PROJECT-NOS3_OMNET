#!/usr/bin/env python3
"""노드 셸 콘솔 안내문(OT 구조): 한국어 이름·역할, 주소, 이 노드가 시작하는 흐름의 예시 명령.

    node_banner.py NODE      (웹 콘솔이 셸을 열 때 부른다)
"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SOT = ROOT.parent / "sot" / "ot_target"
sys.path.insert(0, str(ROOT / "tools"))
from flows import OT_NODES, flow_cmd  # noqa: E402

NOS3_NODES = ("jn-gsw", "jn-crypto", "jn-nos3")
SIM = "python3 /sim/ot_sim.py"
RAW_HTTP = r"printf 'GET /hi HTTP/1.0\r\n\r\n' | nc -w 3 <IP> 443"


def tip(cmd: str, why: str) -> str:
    """예시 명령 한 줄: 명령을 70칸에 맞추고 # 뒤에 설명."""
    return f"    {cmd:<70} # {why}"


def nos3_tips(node: str) -> list[str]:
    return ["  NOS3 경계 컨테이너(NASA NOS3 이미지)다. 명령은 호스트 셸에서 송신한다:",
            "    live_ot/nos3/nos3.sh cmd 'CFS_RADIO TO_NOOP'          # COSMOS → CryptoLib → 우주 링크 → cFS",
            "    live_ot/nos3/nos3.sh enable-radio-tm                  # cFS 무선 텔레메트리 송신 활성화",
            "    live_ot/nos3/nos3.sh gui                              # COSMOS 도구(명령 송신·패킷 조회)",
            f"  로그: 호스트 셸에서 docker logs -f {node}"]


def ot_pairs(node: str, ip: dict) -> list[tuple[str, str]]:
    """OT·우주 장비 컨테이너(python3만 있다)의 ot_sim.py 손 명령: (명령, 설명).
    flow_pairs와 같이 막혀야 하는 연결은 넣지 않는다."""
    pairs = []
    direct = {"gn-ccs": f"{SIM} tc {ip['gn-egse']} 5001 HK_REQ PWR_ON",
              "jn-mcs": f"{SIM} tc {ip['jn-fep']} 5100 PING ADCS_STATUS",
              "gn-scada": f"{SIM} regs {ip['gn-tvac-plc']}",
              "jn-fds": f"{SIM} point {ip['jn-acu']} 135 45"}
    if node in direct:
        pairs.append((direct[node], "장비에 직접 명령"))
    space = {"jn-fep": [(f"{SIM} udptc {ip['jn-sat']} 8010 PING", "우주 링크로 위성에 TC 송신(위성이 가시 범위일 때만 응답)"),
                        (f"{SIM} tc 127.0.0.1 5100 LINK_STATUS", "링크 상태(AOS/LOS, 최근 비컨 수)")],
             "jn-fds": [(f"{SIM} pass", "현재 위성 앙각·방위각·거리, 다음 AOS"),
                        (f"{SIM} bias 15", "지향 방위각에 15° 오차 주입(bias 0으로 해제). 링크가 끊긴다")],
             "jn-sat": [(f"{SIM} udpping {ip['jn-fep']} 8011 hi", "하향 링크로 지상국 전단처리기(FEP)에 PING")],
             "jn-mcs": [(f"{SIM} nos3 {ip['jn-gsw']} 7701 'CFS_RADIO TO_NOOP'",
                         "NOS3 위성에 NOOP 명령 송신(관제망 → COSMOS → CryptoLib → 우주 링크, O7)"),
                        (f"{SIM} nos3 {ip['jn-gsw']} 7701 \"CFS_RADIO TO_ENABLE_OUTPUT with DEST_IP 'radio-sim', DEST_PORT 5011\"",
                         "NOS3 위성 텔레메트리 송신 켜기"),
                        (f"{SIM} nos3 {ip['jn-gsw']} 7701 'CFS_RADIO TO_RESUME_OUTPUT'", "NOS3 텔레메트리 송신 재개")]}
    pairs += space.get(node, [])
    pairs += [(f"{SIM} send <IP> <포트> <문자열>", "임의 TCP 포트로 문자열 송신"),
              (f"{SIM} listen 7000", "이 장비에서 수신 대기(같은 구역 장비가 send로 송신)")]
    return pairs


def ot_tips(node: str, ip: dict) -> list[str]:
    return [tip(cmd, why) for cmd, why in ot_pairs(node, ip)] + [
        "  이 컨테이너에는 ping·nc가 없다(python3만 설치됨). 장비 로그: 호스트 셸에서 docker logs -f " + node]


def business_pairs(gateway: str) -> list[tuple[str, str]]:
    """업무 컨테이너(busybox 도구가 있다)의 손 명령: (명령, 설명).
    ping·traceroute 같은 망 점검은 웹 콘솔이 netcmds로 실제 주소를 넣어 따로 보인다. 여기는 데이터를 보내는 것만 둔다."""
    return [(RAW_HTTP, "원시 HTTP 요청"),
            ("nc -lk -p 9000 > /dev/null", "수신 대기(같은 구역 컨테이너)"),
            ("dd if=/dev/zero bs=1k count=1000 | nc -w 2 <IP> 9000", "1 MB 대량 전송")]


def business_tips(gateway: str) -> list[str]:
    return [tip(cmd, why) for cmd, why in business_pairs(gateway)]


def flow_pairs(node: str, policy: dict, ip: dict) -> list[tuple[str, str]]:
    """이 노드가 평소에 하는 연결(허용 흐름)의 명령. 막혀야 하는 연결은 알려 주지 않는다:
    무엇이 어디서 막히는지는 사용자가 셸에서 직접 해 보고 알아낸다(웹 콘솔 셸 아래 '발신 연결').
    NOS3 흐름은 실제 트래픽 관측으로 판정하므로 뺀다."""
    pairs = []
    for f in policy["flows"]:
        if f["src"] != node or f.get("scope") == "nos3" or f["expect"] != "allow":
            continue
        cmd, _ = flow_cmd("docker", f, ip[f["dst"]])
        pairs.append((cmd, f"{f['id']} → {f['dst']}"))
    return pairs


def _load() -> tuple[dict, dict, dict]:
    topo = yaml.safe_load((SOT / "topology.yaml").read_text(encoding="utf-8"))
    policy = yaml.safe_load((SOT / "policy.yaml").read_text(encoding="utf-8"))
    endpoints = json.loads((ROOT / "simulations" / "generated" / "bindings.json").read_text())["endpoints"]
    return topo, policy, {e["node"]: e for e in endpoints}


def commands(node: str) -> list[dict]:
    """웹 콘솔 셸의 빠른 명령: 이 노드가 시작하는 흐름과 장비 손 명령. NOS3 경계 노드는 호스트에서 보내므로 없다."""
    _, policy, bindings = _load()
    if node not in bindings or node in NOS3_NODES:
        return []
    ip = {k: v["ip"] for k, v in bindings.items()}
    if node in OT_NODES:
        tools = ot_pairs(node, ip)
    else:
        tools = business_pairs(bindings[node]["gateway"])
    return ([{"cmd": c, "why": w, "kind": "flow"} for c, w in flow_pairs(node, policy, ip)]
            + [{"cmd": c, "why": w, "kind": "tool"} for c, w in tools])


def banner(node: str) -> list[str]:
    topo, policy, bindings = _load()
    ip = {k: v["ip"] for k, v in bindings.items()}
    info = next(x for x in topo["nodes"] if x["id"] == node)
    zone = next(z for z in topo["zones"] if z["id"] == info["zone"])
    me = bindings[node]
    lines = [f"■ {info.get('label', node)} ({node}) · {zone.get('note', zone['id'])}",
             f"  {info.get('function', '')}",
             f"  lab0 {me['ip']}/{me['prefixlen']}  게이트웨이 {me['gateway']}  · Purdue L{zone['level']}",
             "  이 셸에서 송신한 패킷은 망 트윈(OMNeT++)과 방화벽을 경유한다. 결과는 웹 콘솔 셸 탭의 '발신 연결'에 표시한다.", ""]

    outgoing = flow_pairs(node, policy, ip)
    if outgoing:
        lines.append("  이 노드의 정상 운용 연결(복사해서 실행):")
        lines += [tip(cmd, why) for cmd, why in outgoing]
    incoming = [f for f in policy["flows"] if f["dst"] == node and f["expect"] == "allow"]
    if incoming:
        lines.append("  들어오는 흐름: " + ", ".join(f"{f['id']}←{f['src']}" for f in incoming))

    lines.append("  직접 송신(추가 예시: live_ot/README.md \"손으로 패킷 보내기\"):")
    if node in NOS3_NODES:
        lines += nos3_tips(node)
    elif node in OT_NODES:
        lines += ot_tips(node, ip)
    else:
        lines += business_tips(me["gateway"])
    return lines + ["", ""]


if __name__ == "__main__":
    print("\n".join(banner(sys.argv[1])))

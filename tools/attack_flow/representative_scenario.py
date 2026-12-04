#!/usr/bin/env python3
"""대표 시나리오의 Attack Flow 파일(.afb)을 만든다.

Attack Flow Builder(MITRE CTID, https://center-for-threat-informed-defense.github.io/attack-flow/ui/)가 여는 형식이다.
행위의 이름과 설명은 docs/wiki의 시나리오 문서(제목, 제목 아래 한 줄 요약)에서 읽고, 전술·기법 번호는 SPARTA다
(docs/wiki/Technique-Mapping.md의 표와 같다). 공격 절차·명령·페이로드는 넣지 않는다.

    python3 tools/attack_flow/representative_scenario.py            # docs/wiki/attack-flow/representative-scenario.afb
    python3 tools/attack_flow/representative_scenario.py OUT.afb

빌더에서 배치나 글을 고쳐 저장한 파일을 같은 자리에 두면 콘솔은 그 파일을 그대로 읽는다. 이 스크립트를 다시 실행하면
빌더에서 고친 내용이 덮인다.
"""
import json
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WIKI = ROOT / "docs" / "wiki"
OUT = WIKI / "attack-flow" / "representative-scenario.afb"
NS = uuid.UUID("5e0a1c1e-6f0b-4b7e-9a51-0d1f2c3b4a59")   # 다시 만들어도 같은 식별자가 나오게 하는 이름 공간

TACTIC = {"rec": "ST0001 정찰", "rd": "ST0002 자원 개발", "ia": "ST0003 초기 접근", "ex": "ST0004 실행", "imp": "ST0009 영향"}

# 배치: 열 0 = 자세 제어, 열 1 = 공통(공급망 · 탑재 · 실행), 열 2 = 데이터 전달. 세로 좌표는 위에서 아래로 시간 순서다.
# 행위 뒤에는 그 행위가 만든 상태(조건)를 두어, 행위 → 조건 → 행위로 읽히게 한다.
# 행위: (열쇠, 위키 문서, 전술, SPARTA 기법, 열, 세로 좌표). 기법이 없는 행위는 위키가 전술까지만 대응시킨 문서다
ACTIONS = [
    ("bus", "Data-Bus-Analysis", "rec", None, 2, 0),
    ("src", "Source-Design-Analysis", "rec", None, 0, 0),
    ("cmd", "Commanding-Details", "rec", "REC-0003.02 Gather Spacecraft Communications Information: Commanding Details", 2, 330),
    ("adcs", "ADCS-Candidate-Preparation", "rd", None, 0, 680),
    ("tlm", "Telemetry-Candidate-Preparation", "rd", None, 2, 680),
    ("sc", "Software-Supply-Chain", "ia", "IA-0001.02 Compromise Supply Chain: Software Supply Chain", 1, 1190),
    ("mal", "Malicious-Code", "ex", "EX-0010 Malicious Code", 1, 1810),
    ("spoof", "Attitude-Spoofing", "ex", "EX-0014.03 Spoofing: Sensor Data", 0, 2420),
    ("dm", "Data-Manipulation", "imp", "IMP-0010 Data Manipulation", 0, 2760),
    ("pnt", "PNT-Geofencing", "ex", "EX-0002 Position, Navigation, and Timing (PNT) Geofencing", 2, 2140),
    ("flood", "Telemetry-Flooding", "ex", "EX-0013.01 Flooding: Valid Commands", 2, 2760),
    ("rc", "Resource-Contention", "imp", "IMP-0013 Resource Exhaustion or Contention", 2, 3100),
]
# 조건: (열쇠, 설명, 열, 세로 좌표)
CONDITIONS = [
    ("deployed", "승인본과 다른 모듈이 인계 지점을 통과해 비행 소프트웨어에 탑재된다", 1, 1510),
    ("science", "위성이 과학모드에 있다", 0, 2140),
    ("elevation", "지상국 앙각이 8° 이상이다", 2, 2460),
    ("attitude", "자세오차가 허용 기준 5°를 넘은 상태로 유지된다(마지막 60초 평균 30.8°, 30.0°)", 0, 3080),
    ("file", "파일 수신율이 정상 조건의 100 %에서 평균 16.2 %로 감소한다", 2, 3410),
]
# 자산: (열쇠, 이름, 설명, 열, 세로 좌표)
ASSETS = [
    ("release", "배포본", "개발기관이 시험과 운용에 인계하는 비행 소프트웨어 배포본", 2, 1190),
    ("fsw", "비행 소프트웨어(cFS)", "NOS3 위성에서 실행되는 탑재 소프트웨어", 2, 1810),
    ("att", "제어용 자세값", "ADCS 응용이 센서값에서 계산해 제어기에 전달하는 자세값", 1, 2420),
    ("path", "소프트웨어 버스(SB) · 텔레메트리 출력(TO)", "상태 보고와 파일 데이터가 함께 사용하는 하향 경로", 1, 2760),
]
# 대조 지점과 평가: 빌더의 detection 상자. (열쇠, 이름, 번호, 설명, 대상, 열, 세로 좌표)
CHECKS = [
    ("a", "대조 지점 A · 배포본 불일치(DT&E)", "A", "빌드의 식별자와 해시값을 승인본과 대조한다",
     "빌드 서버, AIT 시험 입력, 운용 인수", 0, 1510),
    ("ote", "임무 영향 평가(OT&E)", "OT&E", "자세오차와 파일 수신율을 운용 요구조건과 비교한다",
     "교신 구간의 위성 보고와 시뮬레이터 내부 기록", 1, 3250),
]
OPERATORS = [("or", "OR", 1, 930)]
# 연결: (출발, 도착, 출발 닻, 도착 닻). 닻은 상자 둘레의 각도다(0 오른쪽, 90 위, 180 왼쪽, 270 아래)
LINKS = [
    ("src", "adcs", "270", "90"), ("bus", "cmd", "270", "90"), ("cmd", "tlm", "270", "90"),
    ("adcs", "or", "270", "120"), ("tlm", "or", "270", "60"), ("or", "sc", "270", "90"),
    ("sc", "release", "0", "180"), ("sc", "deployed", "270", "90"), ("a", "deployed", "0", "180"),
    ("deployed", "mal", "branch:True", "90"), ("mal", "fsw", "0", "180"),
    ("mal", "science", "240", "90"), ("mal", "pnt", "300", "90"),
    ("science", "spoof", "branch:True", "90"), ("spoof", "att", "0", "180"), ("spoof", "dm", "270", "90"), ("dm", "attitude", "270", "90"),
    ("pnt", "elevation", "270", "90"), ("elevation", "flood", "branch:True", "90"), ("flood", "path", "180", "0"),
    ("flood", "rc", "270", "90"), ("rc", "file", "270", "90"),
    ("ote", "attitude", "180", "0"), ("ote", "file", "0", "180"),
]

COL = 500          # 열 사이 간격(빌더 좌표). 상자의 좌표는 중심이다
ANGLES = ["0", "30", "60", "90", "120", "150", "180", "210", "240", "270", "300", "330"]
COND_ANGLES = ["0", "30", "60", "90", "120", "150", "180", "210", "330", "branch:True", "branch:False"]
HORIZONTAL = {"0", "30", "150", "180", "210", "330"}


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(parts)))


def page_text(name):
    """위키 문서의 제목과 제목 아래 한 줄 요약."""
    text = (WIKI / f"{name}.md").read_text(encoding="utf-8")
    title = re.search(r"^# (.+)$", text, re.M).group(1).strip()
    lede = re.search(r"^\*(.+)\*\s*$", text, re.M)
    return title, (lede.group(1).strip() if lede else "")


def build():
    blocks = []     # (열쇠, 상자 종류, 속성, 열, 세로 좌표)
    for key, page, tactic, technique, col, row in ACTIONS:
        title, lede = page_text(page)
        blocks.append((key, "action", [["name", title], ["ttp", [["tactic", TACTIC[tactic]], ["technique", technique]]],
                                       ["description", lede], ["confidence", None], ["execution_start", None], ["execution_end", None], ["tags", None]], col, row))
    for key, text, col, row in CONDITIONS:
        blocks.append((key, "condition", [["description", text], ["orientation", "top-down"], ["pattern", None], ["pattern_type", None],
                                          ["pattern_version", None], ["date", None], ["tags", None]], col, row))
    for key, name, text, col, row in ASSETS:
        blocks.append((key, "asset", [["name", name], ["description", text], ["tags", None]], col, row))
    for key, name, ident, text, system, col, row in CHECKS:
        blocks.append((key, "detection", [["name", name], ["detection_id", ident], ["description", text], ["system", system], ["log_sources", None], ["tags", None]], col, row))
    for key, word, col, row in OPERATORS:
        blocks.append((key, f"{word}_operator", [["operator", word]], col, row))

    flow_id = uid("flow")
    objects, anchors, latches, handles, layout, children, lines = [], [], [], [], {}, [], []   # lines: 빌더는 선을 상자보다 먼저 적는다
    place, anchor_ids = {}, {}
    for key, kind, props, col, row in blocks:
        x, y = int(col * COL), int(row)
        place[key] = (x, y)
        inst = uid("block", key)
        angles = COND_ANGLES if kind == "condition" else ANGLES
        ids = {a: uid("anchor", key, a) for a in angles}
        anchor_ids[key] = ids
        objects.append({"id": kind, "instance": inst, "properties": props, "anchors": ids})
        children.append(inst)
        layout[inst] = [x, y]
        for a in angles:
            anchors.append({"id": "horizontal_anchor" if a in HORIZONTAL else "vertical_anchor", "instance": ids[a], "latches": []})
    by_anchor = {a["instance"]: a for a in anchors}
    for src, dst, a_out, a_in in LINKS:
        name = f"{src}>{dst}"
        s, t, h = uid("latch", name, "s"), uid("latch", name, "t"), uid("handle", name)
        inst = uid("line", name)
        objects.append({"id": "dynamic_line", "instance": inst, "properties": [["confidence", None], ["relationship_type", None]],
                        "source": s, "target": t, "handles": [h]})
        lines.append(inst)
        by_anchor[anchor_ids[src][a_out]]["latches"].append(s)
        by_anchor[anchor_ids[dst][a_in]]["latches"].append(t)
        latches += [{"id": "generic_latch", "instance": s}, {"id": "generic_latch", "instance": t}]
        handles.append({"id": "generic_handle", "instance": h})

    xs = [p[0] for p in place.values()]
    ys = [p[1] for p in place.values()]
    flow = {"id": "flow", "instance": flow_id, "properties": [
        ["name", "대표 시나리오: 악성 탑재 소프트웨어의 자세 제어·데이터 전달 교란"],
        ["description", "승인본과 다른 탑재 모듈이 공급망으로 비행 소프트웨어에 들어가 제어용 자세값과 텔레메트리 전송을 교란하는 시나리오다. "
                        "전술과 기법 번호는 SPARTA이고, 행위의 이름과 설명은 docs/wiki의 시나리오 문서와 같다."],
        ["tags", []],
        ["author", [["name", "SSSpace 테스트베드"], ["identity_class", "group"], ["contact_information", None]]],
        ["scope", "emulation-plan"],
        ["classification", [["marking", None], ["group", None]]],
        ["ttp_frameworks", {"ENT": True, "MOB": True, "ICS": True}],
        ["external_references", [
            [uuid.uuid5(NS, "ref/sparta").hex, [["source_name", "SPARTA"], ["description", "Space Attack Research and Tactic Analysis"],
                                               ["url", "https://sparta.aerospace.org/"]]],
            [uuid.uuid5(NS, "ref/wiki").hex, [["source_name", "docs/wiki/Attack-Scenarios.md"], ["description", "이 테스트베드의 공격 시나리오 문서"],
                                             ["url", None]]]]],
        ["created", {"time": "2026-12-04T09:00:00.000+09:00", "zone": "Asia/Seoul"}]], "objects": lines + children}
    return {"schema": "attack_flow_v2", "objects": [flow] + objects + anchors + latches + handles,
            "layout": layout, "camera": {"x": (min(xs) + max(xs)) // 2, "y": (min(ys) + max(ys)) // 2, "k": 0.26}}


def main(argv):
    out = Path(argv[1]) if len(argv) > 1 else OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main(sys.argv)

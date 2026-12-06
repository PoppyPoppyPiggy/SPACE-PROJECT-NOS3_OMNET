#!/usr/bin/env python3
"""시나리오별 Attack Flow 파일(.afb)을 만든다.

Attack Flow Builder(MITRE CTID, https://center-for-threat-informed-defense.github.io/attack-flow/ui/)가 여는 형식이다.
실험은 임무 과업에 따라 두 시나리오로 수행했으므로 흐름도 둘이다: 시나리오 1(자세 제어), 시나리오 2(데이터 전달).
국문판은 콘솔과 위키가 쓴다. 행위의 이름과 설명은 docs/wiki의 시나리오 문서(제목, 제목 아래 한 줄 요약)에서 읽고,
전술·기법 번호는 SPARTA다(docs/wiki/Technique-Mapping.md의 표와 같다). 영문판은 논문 그림용이며 행위의 이름은 시나리오 문서의
영문 이름이다(SPARTA 기법이 있는 행위는 그 기법의 이름).
공격 절차·명령·페이로드는 넣지 않는다.

    python3 tools/attack_flow/scenario_flows.py                # docs/wiki/attack-flow/<시나리오>.afb 두 개
    python3 tools/attack_flow/scenario_flows.py OUTDIR         # 국문판을 OUTDIR에
    python3 tools/attack_flow/scenario_flows.py --lang en OUTDIR   # 영문판 <시나리오>-en.afb 두 개

빌더에서 배치나 글을 고쳐 저장한 파일을 같은 자리에 두면 콘솔은 그 파일을 그대로 읽는다. 이 스크립트를 다시 실행하면
빌더에서 고친 내용이 덮인다. 그림(.png)과 STIX 묶음은 빌더의 File 메뉴로 내보낸다.
"""
import json
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WIKI = ROOT / "docs" / "wiki"
OUT = WIKI / "attack-flow"
NS = uuid.UUID("5e0a1c1e-6f0b-4b7e-9a51-0d1f2c3b4a59")   # 다시 만들어도 같은 식별자가 나오게 하는 이름 공간

TACTIC = {
    "ko": {"rec": "ST0001 정찰", "rd": "ST0002 자원 개발", "ia": "ST0003 초기 접근", "ex": "ST0004 실행", "imp": "ST0009 영향"},
    "en": {"rec": "ST0001 Reconnaissance", "rd": "ST0002 Resource Development", "ia": "ST0003 Initial Access",
           "ex": "ST0004 Execution", "imp": "ST0009 Impact"},
}
# 행위: 열쇠 → (위키 문서, 전술, SPARTA 기법). 기법이 없는 행위는 위키가 전술까지만 대응시킨 문서다
ACTION = {
    "src": ("Source-Design-Analysis", "rec", "REC-0001.01 Gather Spacecraft Design Information: Software Design"),
    "adcs": ("ADCS-Candidate-Preparation", "rd", "RD-0003.01 Obtain Cyber Capabilities: Exploit/Payload"),
    "bus": ("Data-Bus-Analysis", "rec", "REC-0001.04 Gather Spacecraft Design Information: Data Bus"),
    "cmd": ("Commanding-Details", "rec", "REC-0003.02 Gather Spacecraft Communications Information: Commanding Details"),
    "tlm": ("Telemetry-Candidate-Preparation", "rd", "RD-0003.01 Obtain Cyber Capabilities: Exploit/Payload"),
    "sc": ("Software-Supply-Chain", "ia", "IA-0001.02 Compromise Supply Chain: Software Supply Chain"),
    "mal": ("Malicious-Code", "ex", "EX-0010 Malicious Code"),
    "spoof": ("Attitude-Spoofing", "ex", "EX-0012.08 Modify On-Board Values: Attitude Determination & Control Subsystem"),
    "dm": ("Data-Manipulation", "imp", "IMP-0010 Data Manipulation"),
    "pnt": ("PNT-Geofencing", "ex", "EX-0002 Position, Navigation, and Timing (PNT) Geofencing"),
    "flood": ("Telemetry-Flooding", "ex", "EX-0013.01 Flooding: Valid Commands"),
    "rc": ("Resource-Contention", "imp", "IMP-0013 Resource Exhaustion or Contention"),
}
# 조건 · 자산 · 대조 지점의 글(국문판). 영문판은 EN에 있다
KO = {
    "condition": {
        "deployed": "승인본과 다른 모듈이 인계 지점을 통과해 비행 소프트웨어에 탑재된다",
        "science": "위성이 과학모드에 있다",
        "elevation": "지상국 앙각이 8° 이상이다",
        "attitude": "자세오차가 허용 기준 5°를 넘은 상태로 유지된다(30° 편향에서 마지막 60초 평균 30.8°, 30.0°)",
        "file": "파일 수신율이 정상 조건의 100 %에서 평균 16.2 %로 감소한다(초당 약 1,000건)",
    },
    "asset": {
        "release": ("배포본", "개발기관이 시험과 운용에 인계하는 비행 소프트웨어 배포본"),
        "fsw": ("비행 소프트웨어(cFS)", "NOS3 위성에서 실행되는 탑재 소프트웨어"),
        "att": ("제어용 자세값", "ADCS 응용이 센서값에서 계산해 제어기에 전달하는 자세값"),
        "path": ("소프트웨어 버스(SB) · 텔레메트리 출력(TO)", "상태 보고와 파일 데이터가 함께 사용하는 하향 경로"),
    },
    "check": {
        "a": ("대조 지점 A · 배포본 불일치(DT&E)", "A", "빌드의 식별자와 해시값을 승인본과 대조한다", "빌드 서버, AIT 시험 입력, 운용 인수"),
        "b1": ("임무 영향 평가(OT&E)", "OT&E", "자세오차를 운용 요구조건(5° 이하)과 비교한다", "시뮬레이터 내부 기록의 실제 몸체 자세"),
        "b2": ("임무 영향 평가(OT&E)", "OT&E", "파일 수신율을 운용 요구조건(정상 조건의 수신율)과 비교한다", "지상 수신 기록"),
    },
    "author": "SSSpace 테스트베드",
    "ref": "이 테스트베드의 공격 시나리오 문서",
}
EN = {
    "action": {
        "src": ("Source design analysis", "Identify the change points and mode-transition conditions of the ADCS application from the flight software source."),
        "bus": ("Software bus analysis", "Identify the software bus messages and the on-board trigger condition from the source."),
        "cmd": ("Commanding details", "Identify the load-start command format and the software bus route that delivers it."),
        "adcs": ("ADCS module preparation", "Build modified ADCS modules that bias the attitude value by 5, 15 and 30 degrees."),
        "tlm": ("Telemetry module preparation", "Build the on-board load and trigger modules."),
        "sc": ("Software supply chain", "With development and release privileges, the modified module is placed in the release that is handed over."),
        "mal": ("Malicious code", "The modified code runs in the flight process and waits for its trigger condition."),
        "spoof": ("Modify on-board values", "The modified ADCS code adds a bias to the attitude value used for control."),
        "dm": ("Data manipulation", "The body attitude departs from the target by the bias. The impact is measured as the attitude error."),
        "pnt": ("PNT geofencing", "The on-board trigger starts the load from the ground-station elevation computed with navigation data."),
        "flood": ("Telemetry flooding", "Valid-format housekeeping messages are emitted about 1,000 times per second."),
        "rc": ("Resource contention", "File data sharing the software bus and telemetry output path is lost. The impact is measured as the file reception."),
    },
    "condition": {
        "deployed": "Modified module loaded without comparison against the approved baseline",
        "science": "Spacecraft in science mode",
        "elevation": "Ground-station elevation of 8° or higher",
        "attitude": "Attitude error above 5° (last-60 s mean 30.8° and 30.0° at 30° bias)",
        "file": "File reception 16.2 % on average (normal 100 %, about 1,000 messages per second)",
    },
    "asset": {
        "release": ("Flight software release", "Release handed over from development to test and operations"),
        "fsw": ("Flight software (cFS)", "On-board software running on the NOS3 spacecraft"),
        "att": ("Attitude value used for control", "Attitude computed from sensor data and passed to the controller"),
        "path": ("Software Bus and Telemetry Output", "Downlink path shared by housekeeping telemetry and file data"),
    },
    "check": {
        "a": ("Check point A: release mismatch (DT&E)", "A", "Compare the build identifier and hash with the approved baseline",
              "Integration test: build server, AIT test input, release acceptance"),
        "b1": ("Check point B: mission validation (OT&E)", "B", "Compare the attitude error with the operational requirement (5 degrees or less)",
               "Actual body attitude recorded by the simulator"),
        "b2": ("Check point B: mission validation (OT&E)", "B", "Compare the file reception with the operational requirement (reception under the normal condition)",
               "Data received on the ground"),
    },
    "author": "SOS testbed",
    "ref": "Scenario documents of this testbed",
}

# 시나리오: 가운데 열(x = 0)에 행위와 조건을 위에서 아래로 놓고, 오른쪽 열(x = SIDE)에 그 행의 자산과 대조 지점을 놓는다.
#   main: (종류, 열쇠, 세로 좌표). 차례대로 잇는다(조건 뒤는 참 가지). side: (종류, 열쇠, 붙는 상자). 자산은 행위 → 자산,
#   대조 지점은 대조 지점 → 조건으로 잇는다.
SCENARIOS = [
    {"id": "scenario-1-attitude-control",
     "name": {"ko": "시나리오 1: 자세 제어", "en": "Scenario 1: attitude control"},
     "description": {
         "ko": "승인본과 다른 ADCS 모듈이 공급망으로 비행 소프트웨어에 들어가 과학모드에서 제어용 자세값에 편향을 넣는 시나리오다. "
               "영향성 지표는 자세오차다. 전술과 기법 번호는 SPARTA이고, 행위의 이름과 설명은 docs/wiki의 시나리오 문서와 같다.",
         "en": "A modified ADCS module enters the flight software through the supply chain and biases the attitude value used for control "
               "in science mode. The impact indicator is the attitude error. Tactic and technique identifiers are SPARTA."},
     "main": [("action", "src", 0), ("action", "adcs", 330), ("action", "sc", 680), ("condition", "deployed", 1000), ("action", "mal", 1300),
              ("condition", "science", 1590), ("action", "spoof", 1870), ("action", "dm", 2210), ("condition", "attitude", 2530)],
     "side": [("asset", "release", "sc"), ("check", "a", "deployed"), ("asset", "fsw", "mal"), ("asset", "att", "spoof"), ("check", "b1", "attitude")]},
    {"id": "scenario-2-data-delivery",
     "name": {"ko": "시나리오 2: 데이터 전달", "en": "Scenario 2: data delivery"},
     "description": {
         "ko": "승인본에 없는 부하·트리거 모듈이 공급망으로 비행 소프트웨어에 들어가 지상국 앙각 조건에서 하우스키핑 텔레메트리를 반복 생성하는 시나리오다. "
               "영향성 지표는 파일 수신율이다. 전술과 기법 번호는 SPARTA이고, 행위의 이름과 설명은 docs/wiki의 시나리오 문서와 같다.",
         "en": "Load and trigger modules that are not in the approved release enter the flight software through the supply chain and generate "
               "housekeeping telemetry repeatedly once the ground-station elevation condition holds. The impact indicator is the file reception. "
               "Tactic and technique identifiers are SPARTA."},
     "main": [("action", "bus", 0), ("action", "cmd", 330), ("action", "tlm", 690), ("action", "sc", 1020), ("condition", "deployed", 1340),
              ("action", "pnt", 1640), ("condition", "elevation", 1960), ("action", "flood", 2250), ("action", "rc", 2600),
              ("condition", "file", 2920)],
     # 논문 표 2와 같이 시나리오 2의 실행은 EX-0002(지상국 앙각 조건 발동)와 EX-0013.01이다(EX-0010은 시나리오 1의 활성화에만 둔다)
     "side": [("asset", "release", "sc"), ("check", "a", "deployed"), ("asset", "fsw", "pnt"), ("asset", "path", "flood"), ("check", "b2", "file")]},
]

SIDE = 520         # 오른쪽 열의 가로 좌표(빌더 좌표). 상자의 좌표는 중심이다
ANGLES = ["0", "30", "60", "90", "120", "150", "180", "210", "240", "270", "300", "330"]
COND_ANGLES = ["0", "30", "60", "90", "120", "150", "180", "210", "330", "branch:True", "branch:False"]
HORIZONTAL = {"0", "30", "150", "180", "210", "330"}


def page_text(name):
    """위키 문서의 제목과 제목 아래 한 줄 요약."""
    text = (WIKI / f"{name}.md").read_text(encoding="utf-8")
    title = re.search(r"^# (.+)$", text, re.M).group(1).strip()
    lede = re.search(r"^\*(.+)\*\s*$", text, re.M)
    return title, (lede.group(1).strip() if lede else "")


def block_props(kind, key, lang):
    """상자 하나의 빌더 틀 이름과 속성(빌더가 저장하는 순서와 빈 칸까지 같게)."""
    words = EN if lang == "en" else KO
    if kind == "action":
        page, tactic, technique = ACTION[key]
        name, text = EN["action"][key] if lang == "en" else page_text(page)
        return "action", [["name", name], ["ttp", [["tactic", TACTIC[lang][tactic]], ["technique", technique]]], ["description", text],
                          ["confidence", None], ["execution_start", None], ["execution_end", None], ["tags", None]]
    if kind == "condition":
        return "condition", [["description", words["condition"][key]], ["orientation", "top-down"], ["pattern", None], ["pattern_type", None],
                             ["pattern_version", None], ["date", None], ["tags", None]]
    if kind == "asset":
        name, text = words["asset"][key]
        return "asset", [["name", name], ["description", text], ["tags", None]]
    name, ident, text, system = words["check"][key]
    return "detection", [["name", name], ["detection_id", ident], ["description", text], ["system", system], ["log_sources", None], ["tags", None]]


def build(scn, lang="ko"):
    sid = scn["id"]
    uid = lambda *parts: str(uuid.uuid5(NS, "/".join((sid,) + parts)))
    y_of = {key: y for _, key, y in scn["main"]}
    placed = [(kind, key, 0, y) for kind, key, y in scn["main"]] + [(kind, key, SIDE, y_of[at]) for kind, key, at in scn["side"]]
    # 연결: 가운데 열은 차례대로(조건에서 나갈 때는 참 가지), 자산은 행위의 오른쪽에서, 대조 지점은 왼쪽으로 조건에
    links = []
    for (kind, a, _), (_, b, _) in zip(scn["main"], scn["main"][1:]):
        links.append((a, b, "branch:True" if kind == "condition" else "270", "90"))
    for kind, key, at in scn["side"]:
        links.append((at, key, "0", "180") if kind == "asset" else (key, at, "180", "0"))

    blocks, anchors, latches, handles, layout, children, lines, anchor_ids = [], [], [], [], {}, [], [], {}   # lines: 빌더는 선을 상자보다 먼저 적는다
    for kind, key, x, y in placed:
        template, props = block_props(kind, key, lang)
        inst = uid("block", key)
        angles = COND_ANGLES if template == "condition" else ANGLES
        ids = {a: uid("anchor", key, a) for a in angles}
        anchor_ids[key] = ids
        blocks.append({"id": template, "instance": inst, "properties": props, "anchors": ids})
        children.append(inst)
        layout[inst] = [x, y]
        for a in angles:
            anchors.append({"id": "horizontal_anchor" if a in HORIZONTAL else "vertical_anchor", "instance": ids[a], "latches": []})
    by_anchor = {a["instance"]: a for a in anchors}
    for src, dst, a_out, a_in in links:
        name = f"{src}>{dst}"
        s, t, h = uid("latch", name, "s"), uid("latch", name, "t"), uid("handle", name)
        inst = uid("line", name)
        blocks.append({"id": "dynamic_line", "instance": inst, "properties": [["confidence", None], ["relationship_type", None]],
                       "source": s, "target": t, "handles": [h]})
        lines.append(inst)
        by_anchor[anchor_ids[src][a_out]]["latches"].append(s)
        by_anchor[anchor_ids[dst][a_in]]["latches"].append(t)
        latches += [{"id": "generic_latch", "instance": s}, {"id": "generic_latch", "instance": t}]
        handles.append({"id": "generic_handle", "instance": h})

    words = EN if lang == "en" else KO
    ys = [y for _, _, _, y in placed]
    flow = {"id": "flow", "instance": uid("flow"), "properties": [
        ["name", scn["name"][lang]],
        ["description", scn["description"][lang]],
        ["tags", []],
        ["author", [["name", words["author"]], ["identity_class", "group"], ["contact_information", None]]],
        ["scope", "emulation-plan"],
        ["classification", [["marking", None], ["group", None]]],
        ["ttp_frameworks", {"ENT": True, "MOB": True, "ICS": True}],
        ["external_references", [
            [uuid.uuid5(NS, "ref/sparta").hex, [["source_name", "SPARTA"], ["description", "Space Attack Research and Tactic Analysis"],
                                               ["url", "https://sparta.aerospace.org/"]]],
            [uuid.uuid5(NS, "ref/wiki").hex, [["source_name", "docs/wiki/Attack-Scenarios.md"], ["description", words["ref"]], ["url", None]]]]],
        ["created", {"time": "2026-12-04T09:00:00.000+09:00", "zone": "Asia/Seoul"}]], "objects": lines + children}
    return {"schema": "attack_flow_v2", "objects": [flow] + blocks + anchors + latches + handles,
            "layout": layout, "camera": {"x": SIDE // 2, "y": (min(ys) + max(ys)) // 2, "k": 0.28}}


def main(argv):
    lang = "en" if "--lang=en" in argv or argv[1:3] == ["--lang", "en"] else "ko"
    args = [a for a in argv[1:] if not a.startswith("--") and a != "en"]
    if lang == "en" and not args:
        raise SystemExit("영문판은 출력 폴더를 지정한다: scenario_flows.py --lang en OUTDIR")
    out = Path(args[0]) if args else OUT
    out.mkdir(parents=True, exist_ok=True)
    for scn in SCENARIOS:
        path = out / f"{scn['id']}{'-en' if lang == 'en' else ''}.afb"
        path.write_text(json.dumps(build(scn, lang), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main(sys.argv)

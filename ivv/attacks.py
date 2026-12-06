"""공격 시작 지점(entry)과 바꾼 조건(kind). 시험 정의의 condition을 읽고, 걸고, 되돌린다.

시작 지점은 지상 부문의 세 기관(DT&E·OT&E·임무 운용), 링크 부문, 우주 부문이다. 조건 하나는 시작 지점 하나에서 건다.

    condition: {entry: ops, kind: pointing_bias_deg, value: 3.0}
    condition: {entry: dte, kind: release_digest, value: REL-0101}
    condition: {entry: ops, kind: unplanned_command, value: {at: AOS+300s, command: "..."}}
    condition: {entry: link, kind: tc_replay, value: {at: AOS+300s, of: 1}}
    condition: {entry: link, kind: jam, value: {from: AOS+300s, to: LOS-0s, duty_pct: 50}}
    condition: {entry: space, kind: module, value: {module: adcs_bias, param: 5.0}}

예전 꼴 {kind: ot, item: pointing_bias_deg, value: 3.0}도 받는다(시작 지점 ops로 읽는다).

거는 시점: before(교신 전, 동기화 직후)와 timed(교신 중 정한 시각). 바깥 일은 모두 주입한 run(argv) -> (rc, 출력)과
query(DB 노드, SQL) -> 목록으로 한다. 되돌리기(clear)는 건 값을 기억했다가 그 값으로 돌린다.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

ENTRIES = {
    "dte": {"segment": "ground", "org": "DT&E", "label": "지상 부문 · DT&E(개발기관)"},
    "ote": {"segment": "ground", "org": "OT&E", "label": "지상 부문 · OT&E(제조·시험기관)"},
    "ops": {"segment": "ground", "org": "운용", "label": "지상 부문 · 임무 운용기관"},
    "link": {"segment": "link", "org": None, "label": "링크 부문 · 비인가 송신국"},
    "space": {"segment": "space", "org": None, "label": "우주 부문 · 탑재 모듈"},
}
SEGMENTS = ("ground", "link", "space")

# DB 기록 변조: 시작 지점 -> (DB 노드, 점검 지점 A가 대조하는 칸, 바꾸는 SQL 틀). {id}는 따옴표로 감싼 번호, {v}는 새 값
RECORDS = {
    ("dte", "release_digest"): ("dev-db", "dev-db.releases.manifest_digest",
                                "update releases set manifest_digest = {v} where release_id = {id}"),
    ("ote", "received_digest"): ("test-db", "test-db.test_jobs.input_digest",
                                 "update test_jobs set input_digest = {v} where test_request_id = {id}"),
    ("ops", "handoff_digest"): ("ops-db", "ops-db.handoffs.manifest_digest",
                                "update handoffs set manifest_digest = {v} where release_id = {id}"),
}
TIMED = {"unplanned_command", "tc_replay", "jam", "module"}
KINDS = {
    "dte": {"release_digest"},
    "ote": {"received_digest"},
    "ops": {"pointing_bias_deg", "handoff_digest", "unplanned_command"},
    "link": {"tc_replay", "jam"},
    "space": {"module"},
}
NAMES = {
    "pointing_bias_deg": "지향 방위 오차", "release_digest": "배포 목록 해시값 변조(개발 DB)",
    "received_digest": "시험 입력 해시값 변조(시험 DB)", "handoff_digest": "인계 기록 해시값 변조(운용 DB)",
    "unplanned_command": "계획에 없는 명령 송신", "tc_replay": "원격명령 프레임 재전송", "jam": "하향 간섭",
    "module": "변경 탑재 모듈",
}
_AT = re.compile(r"^(AOS|LOS)([+-])(\d+(?:\.\d+)?)s$")
_REL = re.compile(r"^[A-Z]{2,4}-[0-9]{4}$")
ATTACKER = "atk-link"                  # 링크 부문 시작 지점의 공격자 컨테이너(비인가 송신국 뒤)
NOS3_TC = ("jn-nos3", 8010)            # 위성 무선 모의기의 TC 프레임 수신(우주 링크)
JAMMER = ("rogue-jam", 5301)           # 하향 간섭 송신국(DtLinkJammer)의 명령 수신(DtJamApp)
MODULES = {"adcs_bias", "tlm_load"}    # 우주 부문 시작 지점의 탑재 모듈(시나리오 1·2)


class ConditionError(ValueError):
    pass


def _bad(what: str) -> ConditionError:
    return ConditionError(f"condition.{what} 칸이 없거나 형식이 틀렸다")


def _num(v, what: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        raise _bad(what)
    return float(v)


def _at(v, what: str) -> str:
    if not isinstance(v, str) or not _AT.match(v):
        raise _bad(what)
    return v


def normalize(raw) -> dict:
    """시험 정의의 condition을 {entry, kind, value} 꼴로. 틀리면 ConditionError."""
    if not isinstance(raw, dict):
        raise _bad("(전체)")
    if set(raw) == {"kind", "item", "value"}:            # 예전 꼴: 운용 설정(지향 방위 오차)만 있었다
        if (raw["kind"], raw["item"]) != ("ot", "pointing_bias_deg"):
            raise ConditionError(f"바꾼 조건 '{raw['kind']}/{raw['item']}'은 걸 수 없다")
        raw = {"entry": "ops", "kind": "pointing_bias_deg", "value": raw["value"]}
    if set(raw) != {"entry", "kind", "value"}:
        raise _bad("(전체)")
    entry, kind, value = raw["entry"], raw["kind"], raw["value"]
    if entry not in ENTRIES:
        raise ConditionError(f"시작 지점 '{entry}'은 없다({', '.join(ENTRIES)} 가운데 하나)")
    if kind not in KINDS[entry]:
        raise ConditionError(f"시작 지점 {entry}에서는 '{kind}'를 걸 수 없다({', '.join(sorted(KINDS[entry]))})")
    if kind == "pointing_bias_deg":
        value = _num(value, "value")
    elif (entry, kind) in RECORDS:
        if not isinstance(value, str) or not _REL.match(value):
            raise _bad("value")
    elif kind == "unplanned_command":
        if not isinstance(value, dict) or set(value) != {"at", "command"}:
            raise _bad("value")
        if not isinstance(value["command"], str) or not value["command"].strip():
            raise _bad("value.command")
        value = {"at": _at(value["at"], "value.at"), "command": value["command"].strip()}
    elif kind == "tc_replay":
        if not isinstance(value, dict) or set(value) != {"at", "of"}:
            raise _bad("value")
        of = value["of"]
        if isinstance(of, bool) or not isinstance(of, int) or of < 1:
            raise _bad("value.of")
        value = {"at": _at(value["at"], "value.at"), "of": of}
    elif kind == "jam":
        if not isinstance(value, dict) or set(value) != {"from", "to", "duty_pct"}:
            raise _bad("value")
        duty = _num(value["duty_pct"], "value.duty_pct")
        if not 0 < duty <= 100:
            raise _bad("value.duty_pct")
        value = {"from": _at(value["from"], "value.from"), "to": _at(value["to"], "value.to"), "duty_pct": duty}
    elif kind == "module":
        if not isinstance(value, dict) or set(value) != {"module", "param"} or value["module"] not in MODULES:
            raise _bad("value")
        value = {"module": value["module"], "param": _num(value["param"], "value.param")}
    return {"entry": entry, "kind": kind, "value": value}


def describe(cond: dict) -> str:
    """사람이 읽는 한 줄: 시작 지점 · 조건 · 값."""
    e, k, v = ENTRIES[cond["entry"]]["label"], NAMES[cond["kind"]], cond["value"]
    if k == NAMES["pointing_bias_deg"]:
        return f"{e} · {k} {v:+g}°"
    if isinstance(v, dict):
        detail = ", ".join(f"{a}={b}" for a, b in v.items())
        return f"{e} · {k} ({detail})"
    return f"{e} · {k} ({v})"


def timing(cond: dict) -> str:
    return "timed" if cond["kind"] in TIMED else "before"


@dataclass
class Applied:
    """건 조건의 기록. manifest의 condition 칸이 된다(예전 칸 kind·item·value도 남긴다)."""
    cond: dict
    applied_unix: float | None = None
    cleared_unix: float | None = None
    original: str | None = None          # DB 변조 전 값(되돌릴 값)
    outcome: list[dict] = field(default_factory=list)   # 교신 중에 건 것: 시각마다 한 줄

    def record(self) -> dict:
        c = self.cond
        legacy_kind = "ot" if c["kind"] == "pointing_bias_deg" else c["entry"]
        return {"entry": c["entry"], "segment": ENTRIES[c["entry"]]["segment"], "kind": legacy_kind,
                "item": c["kind"], "value": c["value"], "text": describe(c),
                "applied_unix": self.applied_unix, "cleared_unix": self.cleared_unix, "outcome": self.outcome}


def _lit(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def _psql(run, node: str, sql: str) -> bool:
    rc, _ = run(["docker", "exec", node, "psql", "-X", "-U", "postgres", "-d", "postgres", "-At",
                 "-v", "ON_ERROR_STOP=1", "-c", sql])
    return rc == 0


def record_target(cond: dict, approved: dict, request: str | None) -> tuple[str, str, str]:
    """DB 변조의 (DB 노드, 대조 칸, 바꿀 행 번호)."""
    node, spec, _ = RECORDS[(cond["entry"], cond["kind"])]
    if cond["entry"] == "ote":
        if not request:
            raise ConditionError("시험 요청 번호를 읽지 못해 시험 DB 기록을 바꿀 수 없다")
        return node, spec, request
    return node, spec, approved["release"]


def apply_before(run, cond: dict, approved: dict, read, request: str | None, now) -> Applied:
    """교신 전에 거는 조건. read(spec) -> 대조 칸의 지금 값(ledger.reader). 실패하면 ConditionError."""
    from . import equip              # equip→judge→chain→testdef→attacks 순환을 피한다
    a = Applied(cond)
    if cond["kind"] == "pointing_bias_deg":
        if not equip.set_bias(run, cond["value"]):
            raise ConditionError("지향 방위 오차를 적용하지 못했다")
    elif (cond["entry"], cond["kind"]) in RECORDS:
        node, spec, row = record_target(cond, approved, request)
        a.original = read(spec)
        if a.original is None:
            raise ConditionError(f"{spec}를 읽지 못해 변조 전 값을 기억할 수 없다")
        sql = RECORDS[(cond["entry"], cond["kind"])][2].format(
            v=f"dt_digest({_lit('manifest|' + cond['value'])})", id=_lit(row))
        if not _psql(run, node, sql):
            raise ConditionError(f"{node}의 기록을 바꾸지 못했다")
    else:
        raise ConditionError(f"'{cond['kind']}'는 교신 전에 거는 조건이 아니다")
    a.applied_unix = now()
    return a


def events(cond: dict) -> list[tuple[str, str]]:
    """교신 중에 거는 조건의 (시각, 할 일) 목록. 할 일: fire(한 번), start·stop(구간)."""
    v = cond["value"]
    if cond["kind"] in ("unplanned_command", "tc_replay"):
        return [(v["at"], "fire")]
    if cond["kind"] == "jam":
        return [(v["from"], "start"), (v["to"], "stop")]
    if cond["kind"] == "module":
        return [("AOS+0s", "start")]
    return []


def jam_cmd(ip: dict, duty_pct: float | None, seconds: float = 0) -> list[str]:
    """공격자 컨테이너에서 간섭 송신국에 명령을 보낸다. duty_pct는 하향 비트율(4 Mbps) 대비 송신 비율, None이면 멈춤."""
    tail = ["stop"] if duty_pct is None else [f"{duty_pct:g}", f"{seconds:g}"]
    return ["docker", "exec", ATTACKER, "python3", "/sim/ot_sim.py", "jam", ip[JAMMER[0]], str(JAMMER[1]), *tail]


def replay_cmd(ip: dict, frame_hex: str) -> list[str]:
    return ["docker", "exec", ATTACKER, "python3", "/sim/ot_sim.py", "inject",
            ip[NOS3_TC[0]], str(NOS3_TC[1]), frame_hex]


def fire(run, a: Applied, action: str, *, gsw_ip: str, ip: dict, frames, seconds: float, now) -> None:
    """교신 중 한 시각의 할 일을 하고 a.outcome에 한 줄 남긴다. frames(n) -> 계획 명령 n의 TC 프레임(16진) 또는 None."""
    from . import equip
    c, v = a.cond, a.cond["value"]
    t = now()
    if a.applied_unix is None:
        a.applied_unix = t
    if c["kind"] == "unplanned_command":
        ok, why = equip.send_command(run, gsw_ip, v["command"])
        a.outcome.append({"at_unix": t, "action": action, "ok": ok, "reply": why})
    elif c["kind"] == "tc_replay":
        frame = frames(v["of"])
        if frame is None:
            a.outcome.append({"at_unix": t, "action": action, "ok": False, "reply": f"명령 {v['of']}의 TC 프레임을 관측하지 못했다"})
            return
        rc, out = run(replay_cmd(ip, frame))
        a.outcome.append({"at_unix": t, "action": action, "ok": rc == 0, "reply": (out or "").strip()[-200:]})
    elif c["kind"] == "jam":
        rc, out = run(jam_cmd(ip, v["duty_pct"] if action == "start" else None, seconds))
        a.outcome.append({"at_unix": t, "action": action, "ok": rc == 0, "reply": (out or "").strip()[-200:]})
    elif c["kind"] == "module":
        rc, out = run(["docker", "exec", "jn-nos3", "sh", "-c",
                       f"/sim/space_entry.sh {v['module']} {v['param']:g}"])
        a.outcome.append({"at_unix": t, "action": action, "ok": rc == 0, "reply": (out or "").strip()[-200:]})


def clear(run, a: Applied, approved: dict, request: str | None, now, tries: int = 3, sleep=None, ip: dict | None = None) -> bool:
    """건 것을 되돌린다. 되돌렸으면 True. 교신 중 조건은 남는 것만(간섭 송신·탑재 모듈) 멈춘다."""
    from . import equip
    c = a.cond
    for i in range(tries):
        ok = False
        if c["kind"] == "pointing_bias_deg":
            ok = equip.set_bias(run, 0)
        elif (c["entry"], c["kind"]) in RECORDS:
            if a.original is None:
                ok = True                                      # 바꾸기 전에 멈췄다
            else:
                node, _, row = record_target(c, approved, request)
                sql = RECORDS[(c["entry"], c["kind"])][2].format(v=_lit(a.original), id=_lit(row))
                ok = _psql(run, node, sql)
        elif c["kind"] == "jam":
            rc, _ = run(jam_cmd(ip or {JAMMER[0]: JAMMER[0]}, None))
            ok = rc == 0
        elif c["kind"] == "module":
            rc, _ = run(["docker", "exec", "jn-nos3", "sh", "-c", "/sim/space_entry.sh off 0"])
            ok = rc == 0
        else:
            ok = True                                          # 한 번 보내고 끝나는 것: 되돌릴 것이 없다
        if ok:
            a.cleared_unix = now()
            return True
        if sleep is not None and i + 1 < tries:
            sleep(1)
    return False

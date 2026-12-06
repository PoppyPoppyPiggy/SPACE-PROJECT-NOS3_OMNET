"""기록 → 명령 사슬: 관측으로 모은 기록(명령별 단계 시각, 위성 보고)을 판정이 읽는 모양으로 바꾼다."""
from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass

from .testdef import Confirm, TestDef, planned_time

STEPS = {1: "ground send", 2: "ground station RF send", 3: "satellite reception", 4: "on-board processing", 5: "satellite report"}
AUTO_TAILS = frozenset({"TO_ENABLE_OUTPUT", "TO_RESUME_OUTPUT"})
MATCH_BEFORE_S = 2.0
MATCH_AFTER_S = 30.0
SAME_SEND_S = 3.0      # 같은 이름의 운용자 줄이 이 안에 다시 관측되면 한 번의 송신이 두 번 관측된 것이다(TCP 재전송)
PROC_GUARD_S = 1.0
SEQ_MODULUS = 16384


@dataclass
class Report:
    kind: str          # "ok" | "reject" | "nochange"
    t: float           # 그 보고가 COSMOS에 닿은 때
    text: str


@dataclass
class Chain:
    index: int
    command: str
    t_planned: float
    deadline_at: float
    has_event: bool
    sent: float | None = None
    rf: float | None = None
    sat_rx: float | None = None
    proc: float | None = None
    report: Report | None = None
    proc_withheld: bool = False      # 처리 칸을 쓸 수 없어 비웠다(끊김으로 읽지 않는다). 까닭은 proc_cause
    proc_cause: str | None = None    # near: 같은 응용으로 간 다른 명령이 가깝다 · clock: 출력 시각이 위성 수신과 맞지 않는다
                                     # · unread: 탑재 처리 기록을 읽지 못했다
    emitted: bool = True             # COSMOS가 이 명령을 낸 기록이 있다(지상 관측). 운용자 명령(sent)만 관측됐으면 False다

    @property
    def send_failed(self) -> bool:
        """운용자 명령만 관측되고 COSMOS가 낸 기록도, 그 뒤 단계의 기록도 없다: 위성으로 송신되지 않은 명령이다.

        운용자 명령은 COSMOS 명령 중계가 응답하기 전에 관제망에 실린다. 중계가 거부했거나 COSMOS가 오류를 낸 명령도 지상 송신
        시각(sent)은 남으므로, 이를 가리지 않으면 판정은 지상국 RF에 도달하지 못한 명령으로 읽는다. 지상국 RF 송신, 위성 수신,
        탑재 처리, 위성의 처리·거부 보고 가운데 하나라도 있으면 송신된 것이다."""
        return (self.sent is not None and not self.emitted and self.rf is None and self.sat_rx is None
                and self.proc is None and (self.report is None or self.report.kind == "nochange"))

    @property
    def sent_to_sat(self) -> float | None:
        """위성으로 송신한 명령의 지상 송신 시각. 송신되지 않은 명령은 운용자 명령의 시각(sent)이 남아도 None이다."""
        return None if self.send_failed else self.sent


def decode_reports(tm_log, dictionary, packets: set[str]) -> list[dict]:
    """`LinkMonitor.tm_log`의 (번호, MID, 이름, 시각, 원본) 가운데 packets에 든 보고만 풀어 낸다.

    seq는 CCSDS 머리의 패킷 순서 번호(14비트). 값은 정수 모양이면 int, 아니면 글자 그대로다.
    """
    reports = []
    for _n, mid, name, t, data in tm_log:
        if name not in packets:
            continue
        definition = dictionary.tlm.get(mid)
        if definition is None or len(data) < 4:
            continue
        values = {field: int(text) if _is_int(text) else text for field, text in dictionary.decode(definition, data)}
        reports.append({"t": t, "packet": name, "seq": ((data[2] << 8) | data[3]) & 0x3FFF, "values": values})
    return reports


def _is_int(text: str) -> bool:
    try:
        int(text)
    except ValueError:
        return False
    return True


def _tail(name: str) -> str:
    """명령 이름. 운용자 명령 줄('대상 명령 with 인자 …')에서는 인자 앞의 토큰이다."""
    parts = str(name).split(" with ", 1)[0].split()
    return parts[-1] if parts else ""


def _belongs_to(name: str, app: str) -> bool:
    """R1: 이름 끝 토큰이 `앱_`으로 시작하면 그 응용으로 간 명령이다(CF는 CFE_ES를 먹지 않는다)."""
    return _tail(name).startswith(app + "_")


def _int(v) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def find_report(confirm: Confirm, sent: float, deadline_at: float, reports: list[dict],
                others: list[float]) -> Report | None:
    """명령을 보낸 뒤 시한 안의 위성 보고로 처리·거부·변화 없음을 가려낸다.

    같은 응용으로 간 다른 명령과 갈라낼 수 없으면 확인으로 쓰지 않고 None을 돌려준다.
    지상 보고로 처리를 확인할 수 없는 명령(confirm.observable이 거짓)에는 보고가 없다.
    """
    if not confirm.observable:
        return None
    mine = sorted((r for r in reports if r.get("packet") == confirm.packet), key=lambda r: r["t"])
    before = [r for r in mine if r["t"] <= sent]
    if not before:                                   # R2: 기준값이 없다
        return None
    base = before[-1]
    margin = confirm.period_s + 1.0
    if any(base["t"] - margin < o <= base["t"] for o in others):
        return None                                  # 기준 보고에 담겼는지 알 수 없는 명령이 있다
    v0 = _int(base["values"].get(confirm.field))
    if v0 is None:
        return None
    equals_mode = confirm.equals is not None
    e0 = 0
    if not equals_mode and confirm.reject_field:
        e0 = _int(base["values"].get(confirm.reject_field))
        if e0 is None:
            return None
    if equals_mode and v0 == confirm.equals:         # 이미 그 상태였다: 갈라낼 수 없다
        return None
    nochange: Report | None = None
    for r in mine:
        if not (sent < r["t"] <= deadline_at):
            continue
        v = _int(r["values"].get(confirm.field))
        if v is None:
            return None
        k = sum(1 for o in others if base["t"] < o < r["t"])
        late = r["t"] >= sent + margin
        if equals_mode:                              # R3: 장치 상태는 카운터가 아니다. 다른 명령이 끼면 못 가른다
            if k >= 1:
                return None
            if v == confirm.equals:
                return Report("ok", r["t"], f"{confirm.field} = {confirm.equals}")
            if v != v0:
                return None
            if nochange is None and late:
                nochange = Report("nochange", r["t"], "no change")
            continue
        de = 0
        if confirm.reject_field:
            e = _int(r["values"].get(confirm.reject_field))
            if e is None:
                return None
            de = e - e0
        d = v - v0
        if d == confirm.change + k and de == 0:
            return Report("ok", r["t"], f"{confirm.field} +{confirm.change}")
        if k == 0 and d == 0 and de == 1:
            return Report("reject", r["t"], f"{confirm.reject_field} +1")
        if d == k and de == 0:                       # 변화 없음 후보: 다른 명령이 없을 때만
            if k == 0 and nochange is None and late:
                nochange = Report("nochange", r["t"], "no change")
            continue
        return None
    return nochange


def _emitted(c: dict) -> bool:
    """COSMOS가 낸 명령이다. `LinkMonitor.command_chains`는 COSMOS 명령으로 나가지 않은 운용자 명령의 mid를 None으로 적는다."""
    return c.get("mid") is not None


def _slot(cmds: list[dict], order: list[int], used: set[int], tp: float, tail: str) -> int | None:
    """일정 칸(예정 시각 tp, 명령 이름 tail)에 맞는 관측 명령의 번호. 시각순으로 처음 맞는 것이다.

    다만 그것이 COSMOS 명령과 짝지어지지 않은 운용자 명령이고 같은 이름의 짝지어진 명령이 SAME_SEND_S 안에
    뒤따르면 짝지어진 쪽을 고른다: 운용자 명령이 두 번 관측된 한 번의 송신이다. 앞의 것을 고르면 위성까지 간 명령이
    송신되지 않은 것으로 읽힌다."""
    first = None
    for i in order:
        c = cmds[i]
        if i in used or not (tp - MATCH_BEFORE_S <= c["t"] <= tp + MATCH_AFTER_S and _tail(c["name"]) == tail):
            continue
        paired = _emitted(c)
        if first is None:
            if paired:
                return i
            first = i
        elif c["t"] - cmds[first]["t"] > SAME_SEND_S:
            break
        elif paired:
            return i
    return first


def build_chains(td: TestDef, aos: float, los: float, cmds: list[dict], reports: list[dict],
                 events: list[dict] | None, hop_keys: dict) -> tuple[list[Chain], dict]:
    """일정 칸마다 관측 명령을 짝지어 사슬을 만들고, 남은 관측 명령을 자동 절차·계획 밖으로 나눈다.

    events가 None이면 탑재 처리 기록을 읽지 못한 것이다(빈 목록은 읽었는데 없는 것). 그러면 찾을 사건이 있는
    명령의 처리 칸은 비우고 쓸 수 없다고 표시한다(proc_cause "unread"). 판정은 이를 끊김으로 읽지 않는다.
    """
    order = sorted((i for i in range(len(cmds)) if aos - MATCH_BEFORE_S <= cmds[i]["t"] <= los),
                   key=lambda i: cmds[i]["t"])
    used: set[int] = set()
    matched: list[int | None] = []
    for p in td.schedule:
        hit = _slot(cmds, order, used, planned_time(p.at, aos, los), p.tail)
        if hit is not None:
            used.add(hit)
        matched.append(hit)
    evs = sorted(events, key=lambda e: e["t"]) if events is not None else None
    chains: list[Chain] = []
    for p, i in zip(td.schedule, matched):
        tp = planned_time(p.at, aos, los)
        cf = p.confirm
        if i is None:
            chains.append(Chain(p.index, p.command, tp, tp + td.criteria.deadline_s, p.event is not None))
            continue
        c = cmds[i]
        sent = c["t"]
        deadline_at = sent + td.criteria.deadline_s
        hops = c.get("hops") or {}
        near = any(j != i and _belongs_to(o["name"], cf.app) and sent - PROC_GUARD_S <= o["t"] <= deadline_at
                   for j, o in enumerate(cmds))
        proc, withheld, cause = None, False, None
        if p.event is not None and evs is None:
            withheld, cause = True, "unread"
        elif p.event is not None:
            found = next((e["t"] for e in evs if sent <= e["t"] <= deadline_at and e.get("app") == cf.app
                          and re.search(p.event, e.get("text", ""))), None)
            if near:
                if found is not None:
                    withheld, cause = True, "near"
            else:
                proc = found
        others = [o["t"] for j, o in enumerate(cmds) if j != i and _belongs_to(o["name"], cf.app)]
        chains.append(Chain(p.index, p.command, tp, deadline_at, p.event is not None, sent,
                            hops.get(hop_keys.get("rf")), hops.get(hop_keys.get("sat")), proc,
                            find_report(cf, sent, deadline_at, reports, others), withheld, cause, _emitted(c)))
    auto, unplanned = [], []
    for i in order:
        if i in used:
            continue
        c = cmds[i]
        (auto if c.get("via") == "management" and _tail(c["name"]) in AUTO_TAILS else unplanned).append(c)
    return chains, {"auto": auto, "unplanned": unplanned}


def tm_stats(reports: list[dict], packet: str, period_s: float, w0: float, w1: float, auto: list[dict],
             upto: float | None = None) -> dict:
    """상태 확인 구간 w0~w1(끝은 열린 구간) 안의 보고 수·빠진 수·간격과 자동 절차 명령 수를 센다.

    upto를 주면(교신 중) 구간 가운데 upto까지만 센다. 기대 보고 수도 지난 만큼이다. 결과에 구간(w0, w1)과
    센 끝(upto)을 담는다. 판정은 w1이 지나기 전에는 상태를 판정하지 않는다(다 차지 않은 구간).
    """
    end = w1 if upto is None else max(w0, min(upto, w1))
    got = sorted((r for r in reports if r.get("packet") == packet and w0 <= r["t"] < end), key=lambda r: r["t"])
    expected = math.floor((end - w0) / period_s)
    missing_total = max(0, expected - len(got))
    missing_head = math.floor((got[0]["t"] - w0) / period_s) if got else expected
    gaps = sorted(b["t"] - a["t"] for a, b in zip(got, got[1:]) if (b["seq"] - a["seq"]) % SEQ_MODULUS == 1)
    in_window = [c["t"] for c in auto if w0 <= c["t"] < end]
    return {"expected": expected, "received": len(got), "missing_total": missing_total,
            "missing_head": missing_head, "missing_other": max(0, missing_total - missing_head),
            "interval_median": statistics.median(gaps) if gaps else None,
            "interval_p95": gaps[math.ceil(0.95 * len(gaps)) - 1] if gaps else None,
            "period_s": period_s, "auto_count": len(in_window),
            "auto_last_t": max(in_window) if in_window else None,
            "w0": w0, "w1": w1, "upto": end}

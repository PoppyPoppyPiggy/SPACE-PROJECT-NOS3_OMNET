"""Records → command chains: turns the records gathered by observation (stage times per command, satellite reports) into the shape the verdict reads."""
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
SAME_SEND_S = 3.0      # if an operator line with the same name is observed again within this time, one send was observed twice (TCP retransmission)
PROC_GUARD_S = 1.0
SEQ_MODULUS = 16384


@dataclass
class Report:
    kind: str          # "ok" | "reject" | "nochange"
    t: float           # when that report reached COSMOS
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
    proc_withheld: bool = False      # the processing slot was left empty because it cannot be used (not read as a break). The reason is in proc_cause
    proc_cause: str | None = None    # near: another command to the same application is close · clock: the output time does not match satellite receipt
                                     # · unread: the on-board processing record could not be read
    emitted: bool = True             # there is a record of COSMOS issuing this command (ground observation). False if only the operator command (sent) was observed

    @property
    def send_failed(self) -> bool:
        """Only the operator command was observed, with no record of COSMOS issuing it and no record of later stages: the command was not sent to the satellite.

        The operator command is put on the control network before the COSMOS command relay answers. A command the relay refused or that COSMOS
        failed still leaves a ground send time (sent); without this check the verdict would read it as a command that did not arrive at the ground station RF.
        If any of ground station RF send, satellite receipt, on-board processing, or the satellite's processed/rejected report exists, it was sent."""
        return (self.sent is not None and not self.emitted and self.rf is None and self.sat_rx is None
                and self.proc is None and (self.report is None or self.report.kind == "nochange"))

    @property
    def sent_to_sat(self) -> float | None:
        """Ground send time of a command sent to the satellite. For a command that was not sent this is None, even if the operator command time (sent) remains."""
        return None if self.send_failed else self.sent


def decode_reports(tm_log, dictionary, packets: set[str]) -> list[dict]:
    """Unpacks only the reports in packets from the (number, MID, name, time, raw) entries of `LinkMonitor.tm_log`.

    seq is the packet sequence count of the CCSDS header (14 bits). A value is an int if it looks like an integer, otherwise the text as is.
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
    """Command name. In an operator command line ('target command with args …') it is the token before the arguments."""
    parts = str(name).split(" with ", 1)[0].split()
    return parts[-1] if parts else ""


def _belongs_to(name: str, app: str) -> bool:
    """R1: if the last token of the name starts with `app_`, the command went to that application (CF does not match CFE_ES)."""
    return _tail(name).startswith(app + "_")


def _int(v) -> int | None:
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def find_report(confirm: Confirm, sent: float, deadline_at: float, reports: list[dict],
                others: list[float]) -> Report | None:
    """After a command is sent, tells processed, rejected or no change from satellite reports within the time limit.

    If it cannot be told apart from another command to the same application, it is not used as confirmation and None is returned.
    A command whose processing cannot be confirmed from ground reports (confirm.observable is false) has no report.
    """
    if not confirm.observable:
        return None
    mine = sorted((r for r in reports if r.get("packet") == confirm.packet), key=lambda r: r["t"])
    before = [r for r in mine if r["t"] <= sent]
    if not before:                                   # R2: no reference value
        return None
    base = before[-1]
    margin = confirm.period_s + 1.0
    if any(base["t"] - margin < o <= base["t"] for o in others):
        return None                                  # a command exists for which it is unknown whether it was included in the reference report
    v0 = _int(base["values"].get(confirm.field))
    if v0 is None:
        return None
    equals_mode = confirm.equals is not None
    e0 = 0
    if not equals_mode and confirm.reject_field:
        e0 = _int(base["values"].get(confirm.reject_field))
        if e0 is None:
            return None
    if equals_mode and v0 == confirm.equals:         # already in that state: cannot be told apart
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
        if equals_mode:                              # R3: a device state is not a counter. If another command intervenes it cannot be told apart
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
        if d == k and de == 0:                       # candidate for no change: only when there is no other command
            if k == 0 and nochange is None and late:
                nochange = Report("nochange", r["t"], "no change")
            continue
        return None
    return nochange


def _emitted(c: dict) -> bool:
    """The command was issued by COSMOS. `LinkMonitor.command_chains` writes mid as None for an operator command that did not go out as a COSMOS command."""
    return c.get("mid") is not None


def _slot(cmds: list[dict], order: list[int], used: set[int], tp: float, tail: str) -> int | None:
    """Index of the observed command that matches a schedule slot (planned time tp, command name tail). The first match in time order.

    But if that is an operator command not paired with a COSMOS command, and a paired command with the same name follows
    within SAME_SEND_S, the paired one is chosen: it is one send whose operator command was observed twice. Choosing the first would make a command that reached
    the satellite read as not sent."""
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
    """Pairs an observed command with each schedule slot to build chains, and splits the remaining observed commands into automatic procedure and unplanned.

    If events is None, the on-board processing record could not be read (an empty list means it was read and had nothing). Then for commands with an
    event to look for, the processing slot is left empty and marked unusable (proc_cause "unread"). The verdict does not read this as a break.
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
    """Counts reports, missing reports, gaps and automatic procedure commands inside the status check window w0–w1 (end open).

    If upto is given (during the pass), counts only up to upto within the window. The expected report count is also only what has elapsed. The result holds the window (w0, w1) and
    the counted end (upto). The verdict does not judge the status before w1 has passed (window not yet full).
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

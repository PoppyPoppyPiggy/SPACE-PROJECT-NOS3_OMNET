"""Verdict rules: judges commands, status and mismatches only from the evidence visible to each viewpoint. A verdict is never stronger than its evidence."""
from __future__ import annotations

import math

from .chain import STEPS, Chain
from .testdef import Criteria, TestDef

IMPACT = "Impact confirmed"
SAME = "No difference in observed range"
HOLD = "Verdict withheld"
WAIT = "Waiting"
MATCH = "Match"
DIFF = "Mismatch"
UNKNOWN = "Not checked"
VIEWS = ("developer", "operator", "analyst")
NO_BASE = "No baseline test"


def visible_steps(view: str, has_event: bool) -> tuple[int, ...]:
    """The operator sees only what was seen on the ground (1·2·5); the post-analyst also sees the simulator records (3·4)."""
    if view == "operator":
        return (1, 2, 5)
    if view == "analyst":
        return (1, 2, 3, 4, 5) if has_event else (1, 2, 3, 5)
    return ()


def reached(ch: Chain, view: str) -> set[int]:
    """Among the stages visible from this viewpoint, the ones this command reached. 5 only when there is a processing confirmation report."""
    got = set()
    if ch.sent is not None:
        got.add(1)
    if ch.rf is not None:
        got.add(2)
    if ch.sat_rx is not None:
        got.add(3)
    if ch.proc is not None:
        got.add(4)
    if ch.report is not None and ch.report.kind == "ok":
        got.add(5)
    return got & set(visible_steps(view, ch.has_event))


def depth(ch: Chain, view: str) -> int:
    got = reached(ch, view)
    return max(got) if got else 0


def baseline_usable(ch: Chain, view: str) -> bool:
    if view == "operator":
        return 5 in reached(ch, view)
    if view == "analyst":
        return depth(ch, view) >= 3
    return False


def _v(label: str, rule: int, text: str, metric: dict | None = None) -> dict:
    return {"label": label, "rule": rule, "text": text, "metric": metric}


def _ms(seconds: float) -> int:
    return int(round(seconds * 1000))


def judge_command(cmp: Chain, base: Chain | None, view: str, now: float, crit: Criteria,
                  period_s: float, same_pass: bool) -> dict:
    if (cmp.report is None or cmp.report.kind == "nochange") and now < cmp.deadline_at:   # 1 (nochange can turn into ok within the time limit)
        return _v(WAIT, 1, "")
    if base is None:                                                                   # 2
        return _v(HOLD, 2, NO_BASE)
    if cmp.sent is None:
        return _v(HOLD, 2, "This command was not sent")
    if cmp.send_failed:                     # a command that was not sent (ground observation): not read as a command that did not arrive at the ground station RF
        return _v(HOLD, 2, "The operator command was observed, but there is no record of COSMOS sending this command")
    if not same_pass:
        return _v(HOLD, 2, "The two tests had different passes")
    if cmp.report is not None and cmp.report.kind == "reject":                         # 3
        if base.report is not None and base.report.kind == "reject":
            return _v(HOLD, 3, "Also rejected in the baseline test")
        return _v(IMPACT, 3, "The satellite rejected the command")
    if not baseline_usable(base, view):                                                # 4
        return _v(HOLD, 4, "Not confirmed in the baseline test either. With the records of this view, "
                           "non-arrival, rejection and end of pass before a report cannot be told apart")
    b_set, c_set = reached(base, view), reached(cmp, view)                             # 5
    d_cmp, d_base = depth(cmp, view), depth(base, view)
    nochange = cmp.report is not None and cmp.report.kind == "nochange"
    for s in sorted(visible_steps(view, cmp.has_event)):
        if s in b_set and s not in c_set and s > d_cmp and (s != 5 or nochange) and not (s == 4 and cmp.proc_withheld):
            text = {2: "The command did not reach the ground station RF", 3: "The command did not reach the satellite",
                    4: "The satellite received it, but there is no processing record",
                    5: "The reports of that application received within the verdict deadline show no processing"}[s]
            return _v(IMPACT, 5, text)
    if d_cmp >= d_base:                                                                # 6
        return _same_or_slower(cmp, base, view, crit, period_s, d_base)
    return _v(HOLD, 7, "No matching report within the verdict deadline. Non-arrival, rejection and end of pass before a report cannot be told apart")   # 7


def _same_or_slower(cmp: Chain, base: Chain, view: str, crit: Criteria, period_s: float, d_base: int) -> dict:
    unconfirmed = cmp.report is None or cmp.report.kind == "nochange"     # no report, or no change
    suffix = ". Not confirmed by satellite reports within the verdict deadline." if view == "analyst" and unconfirmed else ""
    kind = c_val = b_val = tol = None
    both = reached(cmp, view) & reached(base, view)
    if 4 in both and cmp.sent is not None and base.sent is not None:
        kind, c_val, b_val = "latency", cmp.proc - cmp.sent, base.proc - base.sent
        tol = max(crit.latency_tol_ms / 1000, crit.latency_tol_rel * b_val)
    elif 5 in both and cmp.sent is not None and base.sent is not None:
        kind, c_val, b_val = "rtt", cmp.report.t - cmp.sent, base.report.t - base.sent
        tol = max(period_s, crit.rtt_tol_rel * b_val)
    if kind is None:
        return _v(SAME, 6, f"Same as the baseline up to {STEPS[d_base]}{suffix}")
    metric = {"kind": kind, "cmp": c_val, "base": b_val, "tol": tol}
    longer = c_val - b_val                       # getting shorter is not an impact
    if kind == "latency":
        if longer > tol:
            return _v(IMPACT, 6, f"Command processing delay is {_ms(longer)} ms longer than the baseline{suffix}", metric)
        return _v(SAME, 6, f"Command processing delay {_ms(c_val)} ms (baseline {_ms(b_val)} ms){suffix}", metric)
    if longer > tol:
        return _v(IMPACT, 6, f"Ground-observed round-trip time is {longer:.1f} s longer than the baseline{suffix}", metric)
    return _v(SAME, 6, f"Ground-observed round-trip time {c_val:.1f} s (baseline {b_val:.1f} s, "
                       f"measurable only in steps of the {period_s:g} s report period){suffix}", metric)


def _state_waits(tm: dict, now: float) -> bool:
    """The status check window has not ended yet (during the pass). No verdict is made from a window that is not full."""
    w1 = tm.get("w1")
    return isinstance(w1, (int, float)) and not isinstance(w1, bool) and now < w1


def judge_state(cmp: dict, base: dict | None, crit: Criteria, now: float = math.inf) -> dict:
    if _state_waits(cmp, now):                                                         # 1
        return _v(WAIT, 1, "")
    if base is None:
        return _v(HOLD, 0, NO_BASE)
    if not cmp.get("received") or not base.get("received"):
        return _v(HOLD, 0, "No report was received in the baseline test or the comparison test")
    lost = cmp["missing_total"] - base["missing_total"]
    miss_tol = max(crit.miss_tol, crit.miss_tol_rel * cmp["expected"])
    p_c, p_b = cmp.get("interval_p95"), base.get("interval_p95")
    gap = None
    if p_c is not None and p_b is not None:
        gap = p_c - p_b
        interval_hit = (p_c - cmp["period_s"]) > crit.interval_p95_tol_s and gap > crit.interval_p95_tol_s
    else:
        interval_hit = False
    if lost > miss_tol:
        return _v(IMPACT, 0, f"Lost {lost} more chances to check the state",
                  {"kind": "missing", "cmp": cmp["missing_total"], "base": base["missing_total"], "tol": miss_tol})
    if interval_hit:
        return _v(IMPACT, 0, f"The report interval is {gap:.2f} s wider than the baseline",
                  {"kind": "interval", "cmp": p_c, "base": p_b, "tol": crit.interval_p95_tol_s})
    text = ("Missing reports and the report interval are within tolerance of the baseline" if gap is not None
            else "Missing reports are within tolerance of the baseline. The report interval could not be compared")
    return _v(SAME, 0, text,
              {"kind": "missing", "cmp": cmp["missing_total"], "base": base["missing_total"], "tol": miss_tol})


def judge_mismatch(rows: list[dict]) -> str:
    if not rows:
        return UNKNOWN
    unread = False
    for r in rows:
        ref, seen = r.get("ref"), r.get("seen")
        if ref is None or seen is None or any(
                isinstance(x, float) and not math.isfinite(x) for x in (ref, seen)):
            unread = True
            continue
        numeric = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (ref, seen))
        tol = r.get("tol")
        differs = abs(seen - ref) > tol if numeric and tol is not None else seen != ref
        if differs:
            return DIFF
    return UNKNOWN if unread else MATCH


def unusable(cmp: dict | None, base: dict | None) -> str | None:
    """Why no verdict is made from this record. It is what the runner wrote in the record (record["invalid"]): when the whole satellite-side record
    cannot be used, as when the NOS3 clock drifted from the wall clock during the test. If the reference test's record is like that, no comparison is made either."""
    if cmp and cmp.get("invalid"):
        return cmp["invalid"]
    return f"Baseline test: {base['invalid']}" if base and base.get("invalid") else None


def judge_all(cmp: dict, base: dict | None, view: str, now: float, td: TestDef, same_pass: bool) -> dict:
    if view not in VIEWS:
        raise ValueError(f"Unknown view: {view}")
    periods = {p.index: p.confirm.period_s for p in td.schedule}
    for c in cmp["chains"]:
        if c.index not in periods:
            raise ValueError(f"Command number not in the test definition: {c.index}")
    void = unusable(cmp, base)
    extra = {}
    if td.mission is not None:                          # only tests with a mission task get a mission slot
        from . import mission                           # imported here because mission uses this module's verdict words
        extra["mission"] = mission.judge_mission(cmp.get("mission"), base.get("mission") if base else None, view, now,
                                                 td, base is not None, same_pass, void)
    if view == "developer":
        return {"commands": [], "state": None, **extra}
    if void:                                            # commands and status are not judged from this record either
        return {"commands": [_v(HOLD, 2, void) for _c in cmp["chains"]],
                "state": _v(HOLD, 0, void) if cmp.get("tm") is not None else None, **extra}
    by_index = {c.index: c for c in base["chains"]} if base else {}
    crit = td.criteria

    def one(c: Chain, v: str) -> dict:
        b = by_index.get(c.index)
        verdict = judge_command(c, b, v, now, crit, periods[c.index], same_pass)
        if base is not None and b is None and verdict["rule"] == 2 and verdict["text"] == NO_BASE:
            verdict["text"] = "The baseline test has no record of this command"
        return verdict

    commands = []
    for c in cmp["chains"]:
        verdict = one(c, view)
        if view == "analyst":
            op = one(c, "operator")
            if op["label"] != verdict["label"]:
                verdict["changed_from"] = op["label"]
        commands.append(verdict)
    state = None
    if cmp.get("tm") is not None:
        if base is not None and base.get("tm") is None and not _state_waits(cmp["tm"], now):
            state = _v(HOLD, 0, "The baseline test has no status check record")
        else:
            state = judge_state(cmp["tm"], base.get("tm") if base else None, crit, now)
    return {"commands": commands, "state": state, **extra}

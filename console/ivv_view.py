"""Builds the Scenario tab screen data: chooses the evidence source, filters by view, and builds the `/api/ivv` body.

Verdict rules and record shapes belong to the `ivv/` package. This module only connects them to the console state.
"""
from __future__ import annotations

import dataclasses
import math
from pathlib import Path

from ivv import bundle, chain, collect, equip, judge, mission, testdef

HOP_KEYS = {"rf": "S3@space", "sat": "S3@sat"}
_HIDDEN_FOR_OPERATOR = ["sat_rx", "proc"]
_EMPTY_VERDICTS = {"commands": [], "state": None}
_UNREAD = {"label": "Not checked", "rows": [], "note": "Not read yet"}
_UNREAD_OT = {"label": "Not checked", "rows": [], "note": "Pre-pass settings not read yet"}
_PROFILE_UNREAD = "Approved mission profile not read yet"
_ATTITUDE_FOR_OPERATOR = ("w0", "w1", "limit_deg", "pending")   # attitude task field left for the operator: evaluation window and requirement
_REDEFINED = "The test definition changed after this evidence bundle was recorded."
_REBASED = ("The evidence bundle of baseline test {test} was recorded again after this verdict. "
            "The baseline test column is not the record used for the verdict.")


def filter_chains(chains: list[chain.Chain], view: str) -> list[dict]:
    """Keep only the fields a view can see. The developer view does not see the command chain."""
    if view == "developer":
        return []
    out = []
    for c in chains:
        d = dataclasses.asdict(c)
        if view == "operator":
            d["sat_rx"] = d["proc"] = None
            d["proc_withheld"] = False
            d["proc_cause"] = None
            d["hidden"] = list(_HIDDEN_FOR_OPERATOR)
        else:
            d["hidden"] = []
        out.append(d)
    return out


def filter_classes(classes: dict, view: str) -> dict:
    """Filter the automatic procedure and unplanned command lists by view. The operator cannot see satellite receive times."""
    if view == "developer":
        return {"auto": [], "unplanned": []}
    if view != "operator":
        return classes
    out = {}
    for k, cmds in classes.items():
        masked = []
        for c in cmds:
            c = dict(c)
            if isinstance(c.get("hops"), dict):
                c["hops"] = {**c["hops"], HOP_KEYS["sat"]: None}
            masked.append(c)
        out[k] = masked
    return out


def filter_mission(rec, view: str) -> dict | None:
    """Filter the mission performance record (record["mission"]) by view. The developer view does not see it.

    The attitude record is a simulator record. The operator gets only the evaluation window and requirement, not the values and trend."""
    if not isinstance(rec, dict) or view == "developer":
        return None
    out = dict(rec)
    att = rec.get("attitude")
    if mission.hidden("attitude", view) and isinstance(att, dict):
        out["attitude"] = {**{k: att[k] for k in _ATTITUDE_FOR_OPERATOR if k in att}, "hidden": True}
    return out


def live_mission(td: testdef.TestDef, tm_log, chains: list[chain.Chain], aos: float, los: float) -> dict:
    """Mission performance record during a pass. Attitude error is computed from the simulator record after the pass ends, so only a placeholder is kept.
    File reception is a ground observation. What has been received since the transfer command was sent is counted with the same calculation as the runner.
    If COSMOS did not send the transfer command (send_failed), it is recorded as not sent, as the runner does."""
    out = {"aos": aos, "los": los, **mission.pending(td)}
    task = td.mission.file
    command = None if task is None else next((c for c in chains if c.index == task.command), None)
    if command is not None and command.sent is not None:
        out["file"], _timed = collect.file_record(tm_log, command.sent_to_sat, task.size_bytes, task.min_pct, los)
    return out


def same_pass(a: dict | None, b: dict | None, crit: testdef.Criteria) -> bool:
    keys = ("max_el", "length_s")
    if not a or not b or any(k not in a or k not in b for k in keys):
        return False
    return (abs(a["max_el"] - b["max_el"]) <= crit.pass_el_tol_deg
            and abs(a["length_s"] - b["length_s"]) <= crit.pass_len_tol_s)


def live_record(td: testdef.TestDef, link, decode, aos: float, los: float, tm_on: float,
                events: list | None = None, now: float | None = None) -> dict:
    """Builds the record so far from the observations of the `LinkMonitor` during a pass. Commands are passed on unfiltered.

    events None means the on-board processing record was not read (it is not read during a pass). If now is given, status reports
    are counted only up to now within the pass (evidence rows). The verdict does not judge the state before the pass ends.
    """
    packets = {p.confirm.packet for p in td.schedule} | {td.criteria.tm_packet}
    reports = decode(link.tm_log, packets)
    chains, classes = chain.build_chains(td, aos, los, link.command_chains(), reports,
                                         None if events is None else list(events), HOP_KEYS)
    tm = chain.tm_stats(reports, td.criteria.tm_packet, td.criteria.tm_period_s, tm_on, los, classes["auto"], upto=now)
    record = {"chains": chains, "tm": tm, "classes": classes}
    if td.mission is not None:
        record["mission"] = live_mission(td, link.tm_log, chains, aos, los)
    return record


def pick_source(test: str, run_dir: Path | None, results: Path, runtime: Path,
                td: testdef.TestDef) -> tuple[str, dict | None]:
    """("live", progress marker) | ("bundle", read bundle + "folder") | ("none", None)."""
    status, marker = bundle.marker_status(runtime)
    if status != "live":
        marker = None                                  # a stopped progress marker is not in a pass
    if run_dir is not None and marker and marker.get("test") == test and marker.get("run") == Path(run_dir).name:
        return "live", marker
    folders = []
    if run_dir is not None:
        folders.append(Path(run_dir) / "evidence" / test)
    folders.append(None)
    for folder in folders:
        if folder is None:
            folder = bundle.latest(results, test, testdef.schedule_key(td))
        elif not (folder / "manifest.json").exists():
            continue
        if folder is None:
            continue
        try:
            data = bundle.read(folder)
        except (OSError, ValueError, TypeError, KeyError):
            continue
        data["folder"] = folder
        return "bundle", data
    return "none", None


_PASS_KEYS = ("aos_sim", "los_sim", "tm_on_sim", "max_el", "length_s")


def _marker_pass(marker: dict) -> dict | None:
    """Pass of the progress marker. Uses the `pass` field if present, adding the pass keys found outside it."""
    p = marker.get("pass")
    got = dict(p) if isinstance(p, dict) else {}
    for k in _PASS_KEYS:
        if k in marker and k not in got:
            got[k] = marker[k]
    return got or None


def _settings_box(settings: dict | None, profile: dict | None) -> dict | None:
    """OT&E box built from the last [Read settings] (runtime/ivv/settings.json). None if there is no read record."""
    if not isinstance(settings, dict):
        return None
    bias = settings.get("pointing_bias_deg")
    if isinstance(bias, bool) or not isinstance(bias, (int, float)) or not math.isfinite(bias):
        bias = None   # a non-numeric value was not read
    return equip.ot_box(profile, bias, settings.get("read_unix"))


def _read_at(box: dict | None) -> float | None:
    """Latest read time in the box (unix seconds). None if no row was read."""
    times = [r.get("read_at") for r in ((box or {}).get("rows") or []) if isinstance(r, dict)]
    times = [t for t in times if isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t)]
    return max(times) if times else None


def payload(td: testdef.TestDef, view: str, source: str, data: dict | None, base: dict | None,
            now_sim: float, tests: list, run: str | None = None,
            settings: dict | None = None, profile: dict | None = None, last: dict | None = None,
            dt: dict | None = None, ledger_read: bool = True) -> dict:
    """dt is the release mismatch (DT&E) table the console last read from the business DB. Used only when there is no test record:
    a test in progress and bundles of past tests show the table that test recorded, unchanged.
    If ledger_read is false the business DB has not been read yet: do not say there is no approved profile."""
    if view not in judge.VIEWS:
        raise ValueError(f"Unknown view: {view}")
    record = (data or {}).get("record") if source in ("live", "bundle") else None
    record = record or {"chains": [], "tm": None}
    chains = record.get("chains") or []
    classes = {"auto": [], "unplanned": [], **(record.get("classes") or {})}
    message = None
    unit_pass = None
    mismatch = {"dt": dict(_UNREAD), "ot": dict(_UNREAD_OT)}
    verdicts = dict(_EMPTY_VERDICTS)
    evidence = None

    reading = _settings_box(settings, profile)
    if reading is not None and profile is None and not ledger_read:
        reading = {**reading, "note": _PROFILE_UNREAD, "profile_unread": True}
    if source == "live":
        marker = data["active"]
        unit_pass = _marker_pass(marker)
        mismatch = marker.get("mismatch") or mismatch
        seat_at = _read_at(reading)
        if seat_at is not None and (_read_at(mismatch.get("ot")) is None or seat_at > _read_at(mismatch.get("ot"))):
            mismatch = {**mismatch, "ot": reading}   # the verdict uses the last read: it is later than the runner's pre-pass read
        base_pass = (base["manifest"].get("pass") if base else None)
        verdicts = judge.judge_all(record, base["record"] if base else None, view, now_sim, td,
                                   same_pass(unit_pass, base_pass, td.criteria))
    elif source == "bundle":
        manifest = data["manifest"]
        unit_pass = manifest.get("pass")
        mismatch = manifest.get("mismatch") or mismatch
        verdicts = data["verdicts"].get(view) or dict(_EMPTY_VERDICTS)
        said = []
        if run is not None and manifest.get("run") != run:
            said.append(f"Result of the earlier run {manifest.get('run')}.")
        recorded = manifest.get("schedule_key")           # always present in a bundle written by the runner. If missing, do not say it changed
        if recorded is not None and recorded != testdef.schedule_key(td):
            said.append(_REDEFINED)                    # the approved baseline and command schedule on screen are the current definitions
        judged = manifest.get("baseline_finished_unix")   # old bundles without this field are not compared
        if base is not None and judged is not None and base["manifest"].get("finished_unix") != judged:
            said.append(_REBASED.format(test=td.baseline))
        message = " ".join(said) or None
        if view == "analyst":
            folder = data.get("folder")
            files = sorted(p.name for p in Path(folder).iterdir()) if folder else []
            notes = manifest.get("notes")
            evidence = {"pcaps": manifest.get("pcaps"), "files": files,
                        "notes": [n for n in notes if isinstance(n, str)] if isinstance(notes, list) else []}
    else:
        if reading is not None:   # with no test in progress, fill from the last read equipment settings and the approved profile
            mismatch = {**mismatch, "ot": reading}
        if dt is not None:        # and fill from the last hash comparison read from the business DB
            mismatch = {**mismatch, "dt": dt}
        message = "No test has been judged in this run."
        if td.baseline is not None and base is None:
            message += f" Run the baseline test {td.baseline} first."

    baseline = None
    if td.baseline is not None:
        baseline = {"id": td.baseline, "run": base["manifest"].get("run") if base else None}
    mission_rec = mission_base = None
    mission_req: list = []
    if td.mission is not None and source in ("live", "bundle"):
        base_rec = ((base or {}).get("record") or {}).get("mission")
        mission_rec, mission_base = filter_mission(record.get("mission"), view), filter_mission(base_rec, view)
        mission_req = mission.requirement_rows(td, record.get("mission"), base_rec, view,
                                               now_sim if source == "live" else math.inf, base is not None,
                                               record.get("invalid"), ((base or {}).get("record") or {}).get("invalid"))
    base_classes = ((base or {}).get("record") or {}).get("classes")
    baseline_auto = len(base_classes.get("auto") or []) if isinstance(base_classes, dict) else None
    usable = None
    if td.baseline is None:                        # a record not used for the verdict cannot be used as a baseline either
        usable = [judge.baseline_usable(c, view) and not record.get("invalid") for c in chains]
    return {
        "available": True, "tests": tests, "error": None,
        "test": td.id, "view": view, "source": source, "message": message,
        "unit": {"approved": td.approved, "condition": td.condition, "pass": unit_pass,
                 "criteria": dataclasses.asdict(td.criteria)},
        "mismatch": mismatch,
        "chains": filter_chains(chains, view),
        "verdicts": verdicts,
        "tm": record.get("tm"),
        "mission": mission_rec,
        "mission_base": mission_base,
        "mission_req": mission_req,
        "classes": filter_classes(classes, view),
        "baseline": baseline,
        "baseline_usable": usable,
        "baseline_auto": baseline_auto,
        "active": source == "live",
        "can_read_settings": True,
        "evidence": evidence,
        "last": last if isinstance(last, dict) else None,
    }

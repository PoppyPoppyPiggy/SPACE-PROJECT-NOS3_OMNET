"""시나리오 탭 화면 데이터 조립: 근거의 출처를 고르고, 관점으로 거르고, `/api/ivv` 본문을 만든다.

판정 규칙과 기록 모양은 `ivv/` 꾸러미가 맡는다. 여기는 그것을 콘솔 상태에 이어 주기만 한다.
"""
from __future__ import annotations

import dataclasses
import math
from pathlib import Path

from ivv import bundle, chain, collect, equip, judge, mission, testdef

HOP_KEYS = {"rf": "S3@space", "sat": "S3@sat"}
_HIDDEN_FOR_OPERATOR = ["sat_rx", "proc"]
_EMPTY_VERDICTS = {"commands": [], "state": None}
_UNREAD = {"label": "확인 안 됨", "rows": [], "note": "Not read yet"}
_UNREAD_OT = {"label": "확인 안 됨", "rows": [], "note": "Pre-pass settings not read yet"}
_PROFILE_UNREAD = "Approved mission profile not read yet"
_ATTITUDE_FOR_OPERATOR = ("w0", "w1", "limit_deg", "pending")   # 운용자에게 남기는 자세 과업 칸: 평가 구간과 허용 기준
_REDEFINED = "The test definition changed after this evidence bundle was recorded."
_REBASED = ("The evidence bundle of baseline test {test} was recorded again after this verdict. "
            "The baseline test column is not the record used for the verdict.")


def filter_chains(chains: list[chain.Chain], view: str) -> list[dict]:
    """관점이 볼 수 있는 칸만 남긴다. 개발 담당자는 명령 사슬을 보지 않는다."""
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
    """자동 절차·계획 밖 명령 목록을 관점으로 거른다. 운용자는 위성 수신 시각을 보지 못한다."""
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
    """임무 성능 기록(record["mission"])을 관점으로 거른다. 개발 담당자는 보지 않는다.

    자세 기록은 시뮬레이터 기록이다. 운용자에게는 평가 구간과 허용 기준만 남기고 값과 추이를 넘기지 않는다."""
    if not isinstance(rec, dict) or view == "developer":
        return None
    out = dict(rec)
    att = rec.get("attitude")
    if mission.hidden("attitude", view) and isinstance(att, dict):
        out["attitude"] = {**{k: att[k] for k in _ATTITUDE_FOR_OPERATOR if k in att}, "hidden": True}
    return out


def live_mission(td: testdef.TestDef, tm_log, chains: list[chain.Chain], aos: float, los: float) -> dict:
    """교신 중의 임무 성능 기록. 자세오차는 교신이 끝난 뒤 시뮬레이터 기록으로 구하므로 자리만 둔다.
    파일 수신율은 지상 관측이다. 전송 명령을 송신한 뒤로 지금까지 수신한 만큼을 실행기와 같은 계산으로 센다.
    COSMOS가 전송 명령을 내지 않았으면(send_failed) 실행기처럼 송신하지 못한 것으로 기록한다."""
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
    """교신 중인 `LinkMonitor`의 관측으로 지금까지의 기록을 만든다. 명령은 걸러내지 않고 모두 넘긴다.

    events가 None이면 탑재 처리 기록을 읽지 않은 것이다(교신 중에는 읽지 않는다). now를 주면 상태 확인 보고는
    교신 구간 가운데 now까지만 센다(근거 줄). 구간이 끝나기 전에는 판정이 상태를 판정하지 않는다.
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
    """("live", 진행 표시) | ("bundle", 읽은 묶음 + "folder") | ("none", None)."""
    status, marker = bundle.marker_status(runtime)
    if status != "live":
        marker = None                                  # 멈춘 진행 표시는 교신 중이 아니다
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
    """진행 표시의 교신 구간. `pass` 칸이 있으면 그것에, 바깥에 있는 구간 열쇠를 보탠다."""
    p = marker.get("pass")
    got = dict(p) if isinstance(p, dict) else {}
    for k in _PASS_KEYS:
        if k in marker and k not in got:
            got[k] = marker[k]
    return got or None


def _settings_box(settings: dict | None, profile: dict | None) -> dict | None:
    """마지막 [설정 읽기](runtime/ivv/settings.json)로 만든 OT&E 상자. 읽기 기록이 없으면 None."""
    if not isinstance(settings, dict):
        return None
    bias = settings.get("pointing_bias_deg")
    if isinstance(bias, bool) or not isinstance(bias, (int, float)) or not math.isfinite(bias):
        bias = None   # 숫자가 아닌 값은 읽지 못한 것이다
    return equip.ot_box(profile, bias, settings.get("read_unix"))


def _read_at(box: dict | None) -> float | None:
    """상자에서 가장 늦게 읽은 때(unix 초). 읽은 행이 없으면 None."""
    times = [r.get("read_at") for r in ((box or {}).get("rows") or []) if isinstance(r, dict)]
    times = [t for t in times if isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t)]
    return max(times) if times else None


def payload(td: testdef.TestDef, view: str, source: str, data: dict | None, base: dict | None,
            now_sim: float, tests: list, run: str | None = None,
            settings: dict | None = None, profile: dict | None = None, last: dict | None = None,
            dt: dict | None = None, ledger_read: bool = True) -> dict:
    """dt는 콘솔이 업무 DB에서 마지막으로 읽은 배포본 불일치(DT&E) 표다. 시험 기록이 없을 때만 쓴다:
    진행 중인 시험과 지난 시험의 묶음은 그 시험이 기록한 표를 그대로 보인다.
    ledger_read가 거짓이면 업무 DB를 아직 읽기 전이다: 승인 프로파일이 없다고 말하지 않는다."""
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
            mismatch = {**mismatch, "ot": reading}   # 판정에는 마지막 읽기를 쓴다: 실행기의 교신 전 읽기보다 나중이다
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
        recorded = manifest.get("schedule_key")           # 실행기가 쓴 묶음에는 늘 있다. 없으면 바뀌었다고 말하지 않는다
        if recorded is not None and recorded != testdef.schedule_key(td):
            said.append(_REDEFINED)                    # 화면의 승인 기준·명령 일정은 지금의 정의다
        judged = manifest.get("baseline_finished_unix")   # 이 칸이 없는 옛 묶음은 대조하지 않는다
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
        if reading is not None:   # 진행 중인 시험이 없으면 마지막으로 읽은 장비 설정과 승인 프로파일로 채운다
            mismatch = {**mismatch, "ot": reading}
        if dt is not None:        # 그리고 업무 DB에서 마지막으로 읽은 해시값 대조로 채운다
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
    if td.baseline is None:                        # 판정에 쓰지 않는 기록은 기준으로도 쓰지 못한다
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

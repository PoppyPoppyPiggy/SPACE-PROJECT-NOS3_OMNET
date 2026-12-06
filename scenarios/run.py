#!/usr/bin/env python3
"""공격 시나리오 실행·판정: 공격자 호스트에서 단계를 차례로 시도하고, 차단 여부와 차단 기록에 새 줄이 남았는지 확인한다.

    scenarios/run.py FILE... [--run-dir R] [--mode docker|netns] [--pid node=PID ...] [--check]

시나리오 파일(YAML)의 단계는 정책 흐름(flow) 또는 셸 명령(cmd) 하나다. 기대는 blocked(차단되고 차단 기록에 새 줄)
또는 reach(연결됨)다. --check는 파일만 검사하고 실행하지 않는다.
보고: <실행 폴더>/scenario-<id>.json, .md. 단계 제목과 공격 기법 이름은 sot/<target>/explain.yaml에서 읽는다.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
ATTACK_ICS = re.compile(r"^T0\d{3}$")   # MITRE ATT&CK for ICS 기법 번호


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs", REPO / "tools" / "runs.py")


def load_scenario(path: Path) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


# 공격 시작 지점(entry) → 공격자 노드가 있어야 할 곳. 지상 부문 세 기관은 사이트로, 링크·우주 부문은 구역으로 가린다
ENTRY_SITES = {"dte": {"site": "dj"}, "ote": {"site": "gn"}, "ops": {"site": "jn", "not_zones": {"jn-space", "jn-rogue"}},
               "link": {"zone": "jn-rogue"}, "space": {"zone": "jn-space"}}


def entry_of(sc: dict, sot: dict) -> str | None:
    """시나리오의 시작 지점. entry가 없으면 공격자 노드의 위치로 정한다(예전 시나리오)."""
    if sc.get("entry"):
        return sc["entry"]
    node = _node(sot, sc.get("attacker"))
    if node is None:
        return None
    for e, where in ENTRY_SITES.items():
        if _fits(node, sot, where):
            return e
    return None


def _node(sot: dict, nid):
    return next((n for n in sot.get("topology", {}).get("nodes", []) if n["id"] == nid), None)


def _fits(node: dict, sot: dict, where: dict) -> bool:
    zone = node.get("zone")
    if "zone" in where:
        return zone == where["zone"]
    site = next((z.get("site") for z in sot.get("topology", {}).get("zones", []) if z["id"] == zone), None)
    return site == where["site"] and zone not in where.get("not_zones", set())


def check_scenario(sc: dict, sot: dict) -> list[str]:
    """시나리오가 SoT·explain.yaml과 맞는지. 오류 문장 목록(비면 정상)."""
    errors = []
    sid = sc.get("id", "?")
    for key in ("id", "title", "target", "attacker"):
        if not sc.get(key):
            errors.append(f"{sid}: {key} 없음")
    entry = sc.get("entry")
    if entry is not None:
        node = _node(sot, sc.get("attacker"))
        if entry not in ENTRY_SITES:
            errors.append(f"{sid}: 시작 지점(entry)은 {', '.join(ENTRY_SITES)} 가운데 하나여야 한다: {entry}")
        elif node is not None and sot.get("topology") and not _fits(node, sot, ENTRY_SITES[entry]):
            errors.append(f"{sid}: 공격자 {sc.get('attacker')}는 시작 지점 {entry}에 있지 않다")
    level = sc.get("level")
    if not isinstance(level, int) or not 1 <= level <= 5:
        errors.append(f"{sid}: 단계(level)는 1~5여야 한다: {level}")
    steps = sc.get("steps") or []
    if not steps:
        errors.append(f"{sid}: steps가 비었다")
    sparta = sot["explain"].get("sparta", {})
    techniques, by_flow = sparta.get("techniques", {}), sparta.get("flows", {})
    for n, step in enumerate(steps, 1):
        where = f"{sid}-{n}"
        if ("flow" in step) == ("cmd" in step):
            errors.append(f"{where}: flow와 cmd 중 하나만 쓴다")
        if step.get("expect") not in ("blocked", "reach"):
            errors.append(f"{where}: expect는 blocked 또는 reach여야 한다: {step.get('expect')}")
        for t in step.get("sparta", []):
            if t not in techniques:
                errors.append(f"{where}: explain.yaml에 없는 기법 {t}")
        for t in step.get("attack_ics", []):
            if not ATTACK_ICS.match(str(t)):
                errors.append(f"{where}: ATT&CK for ICS 번호가 아니다: {t}")
        fid = step.get("flow")
        if fid is None:
            continue
        flow = sot["flows"].get(fid)
        if flow is None:
            errors.append(f"{where}: 정책에 없는 흐름 {fid}")
            continue
        if flow["src"] != sc.get("attacker"):
            errors.append(f"{where}: {fid}는 공격자({sc.get('attacker')})가 시작하는 흐름이 아니다")
        if step.get("expect") == "blocked" and flow["expect"] != "deny":
            errors.append(f"{where}: {fid}는 차단 흐름이 아니다")
        if flow["expect"] != "deny":   # 허용 흐름(신뢰 경로 공격): 대응표는 차단 흐름만 다루므로 아는 기법인지만 본다
            continue
        want, have = set(by_flow.get(fid, [])), set(step.get("sparta", []))
        if have != want:
            errors.append(f"{where}: {fid}의 SPARTA가 explain.yaml과 다르다"
                          f"({', '.join(sorted(have)) or '없음'} ≠ {', '.join(sorted(want)) or '없음'})")
    return errors


def step_title(step: dict, explain: dict) -> str:
    """단계 제목: explain.yaml sparta.attacks에서 같은 흐름(cmd 단계는 같은 기법)의 제목."""
    attacks = explain.get("sparta", {}).get("attacks", [])
    if "flow" in step:
        hit = next((a for a in attacks if a.get("flow") == step["flow"]), None)
        return hit["title"] if hit else explain.get("flows", {}).get(step["flow"], {}).get("why", step["flow"])
    first = (step.get("sparta") or [None])[0]
    hit = next((a for a in attacks if a.get("technique") == first and "flow" not in a), None)
    return hit["title"] if hit else step.get("cmd", "")


def _matching(log: list[dict], ip: dict[str, str], flow: dict) -> list[dict]:
    same = runs.flows_tool().same_flow          # 흐름 판정 도구와 같은 규칙(출발·도착·프로토콜·포트)
    return [d for d in log if same(d, ip, flow)]


def count_drops(log: list[dict], ip: dict[str, str], flow: dict) -> int:
    """차단 기록 중 흐름(출발·도착·프로토콜·포트)과 같은 줄 수."""
    return len(_matching(log, ip, flow))


def missing_nodes(sc: dict, sot: dict, ip: dict[str, str]) -> list[str]:
    """주소표(생성물 bindings.json)에 없는 공격자·도착지. 생성물이 SoT보다 오래되면 생긴다."""
    nodes = [sc["attacker"]] + [sot["flows"][s["flow"]]["dst"] for s in sc["steps"] if "flow" in s]
    return [n for n in dict.fromkeys(nodes) if n not in ip]


def run_scenario(sc: dict, sot: dict, ip: dict[str, str], run_dir: Path, mode: str, pids: dict[str, int], fx) -> dict:
    """단계를 차례로 시도하고 판정한다. fx는 흐름 판정 도구(live_ot/tools/flows.py) 모듈."""
    attacker = sc["attacker"]
    tried = []
    for n, step in enumerate(sc["steps"], 1):
        flow = sot["flows"][step["flow"]] if "flow" in step else None
        cmd, want = fx.flow_cmd(mode, flow, ip[flow["dst"]]) if flow else (step["cmd"], "")
        start = count_drops(fx.read_drops(run_dir), ip, flow) if flow else 0   # 앞 단계가 남긴 줄도 빼고 센다
        t0, started = time.monotonic(), datetime.now(timezone.utc).isoformat()
        rc, out = fx.run_in_node(mode, pids, attacker, cmd)
        tried.append({"n": n, "step": step, "flow": flow, "start": start,
                      "reached": rc == 0 and want in out, "seconds": round(time.monotonic() - t0, 2),
                      "started_utc": started, "ended_utc": datetime.now(timezone.utc).isoformat(),
                      "output": out[-200:]})
    time.sleep(1)                            # 마지막 시도의 차단 기록이 파일에 쓰일 때까지
    after = fx.read_drops(run_dir)
    steps = []
    for t in tried:
        step, flow = t["step"], t["flow"]
        logged = firewall = None
        if flow:
            new = _matching(after, ip, flow)[t["start"]:]
            logged, firewall = bool(new), (new[0]["firewall"] if new else None)
        ok = (not t["reached"] and logged) if step["expect"] == "blocked" else t["reached"]
        steps.append({"n": t["n"], "title": step_title(step, sot["explain"]), "flow": step.get("flow"),
                      "sparta": list(step.get("sparta", [])), "attack_ics": list(step.get("attack_ics", [])),
                      "expect": step["expect"], "reached": t["reached"], "logged": logged, "firewall": firewall,
                      "seconds": t["seconds"], "started_utc": t["started_utc"], "ended_utc": t["ended_utc"],
                      "status": "PASS" if ok else "FAIL", "output": t["output"]})
    blocked = [s for s in steps if s["expect"] == "blocked"]
    summary = {"steps": len(steps), "expected_blocked": len(blocked),
               "blocked_and_logged": sum(1 for s in blocked if not s["reached"] and s["logged"]),
               "attacker_progress": sum(1 for s in steps if s["reached"]),
               "passed": all(s["status"] == "PASS" for s in steps)}
    return {"scenario": sc["id"], "title": sc["title"], "level": sc["level"], "target": sc["target"],
            "attacker": attacker, "entry": entry_of(sc, sot), "run_dir": str(run_dir), "checked_utc": datetime.now(timezone.utc).isoformat(),
            "refs": list(sc.get("refs", [])), "steps": steps, "summary": summary}


def outcome(s: dict) -> str:
    """단계 결과 문구."""
    if s["expect"] == "reach":
        return "연결됨" if s["reached"] else "연결 실패"
    if s["reached"]:
        return "차단 실패"
    # 방화벽 기록이 없으면 패킷이 방화벽까지 갔다는 증거가 없다(망이 멈췄거나 컨테이너가 없을 수 있다)
    return "차단·기록됨" if s["logged"] else "미도달 · 차단 기록 없음"


def to_markdown(rep: dict) -> str:
    sm = rep["summary"]
    passed = sum(s["status"] == "PASS" for s in rep["steps"])
    lines = [f"# 시나리오 {rep['scenario']} {rep['title']} ({rep['level']}단계)", "",
             f"공격자 {rep['attacker']} · 실행 폴더 {rep['run_dir']} · 판정 {rep['checked_utc']}", "",
             f"{sm['steps']}단계 중 통과 {passed} · 차단·기록된 단계 {sm['blocked_and_logged']}/{sm['expected_blocked']}"
             f" · 공격자가 도달한 단계 {sm['attacker_progress']}", "",
             "| 단계 | 공격 | 흐름 | SPARTA | ATT&CK for ICS | 기대 | 결과 | 차단한 방화벽 | 판정 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in rep["steps"]:
        expect = "차단" if s["expect"] == "blocked" else "연결"
        lines.append(f"| {s['n']} | {s['title']} | {s['flow'] or '–'} | {', '.join(s['sparta']) or '–'} | "
                     f"{', '.join(s['attack_ics']) or '–'} | {expect} | {outcome(s)} | {s['firewall'] or '–'} | "
                     f"{s['status']} |")
    failed = [s for s in rep["steps"] if s["status"] == "FAIL"]
    if failed:
        lines += ["", "## 실패한 단계의 출력", ""]
        lines += [f"- {rep['scenario']}-{s['n']}: `{(s['output'] or '(출력 없음)').splitlines()[-1][:160]}`"
                  for s in failed]
    if rep.get("refs"):
        lines += ["", "## 근거 사례", ""] + [f"- {r}" for r in rep["refs"]]
    return "\n".join(lines) + "\n"


def write_report(report: dict, run_dir: Path) -> tuple[Path, Path]:
    """<실행 폴더>/scenario-<id>.json·.md를 쓴다."""
    j = Path(run_dir) / f"scenario-{report['scenario']}.json"
    m = Path(run_dir) / f"scenario-{report['scenario']}.md"
    j.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    m.write_text(to_markdown(report), encoding="utf-8")
    return j, m


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("files", nargs="+", type=Path, help="시나리오 파일(YAML)")
    ap.add_argument("--run-dir", help="실행 폴더(기본: live_ot/results/LATEST)")
    ap.add_argument("--mode", choices=["docker", "netns"], default="docker")
    ap.add_argument("--pid", action="append", default=[], help="netns 모드: 노드=PID")
    ap.add_argument("--check", action="store_true", help="파일만 검사하고 실행하지 않는다")
    a = ap.parse_args(argv)

    loaded, bad = [], False
    for path in a.files:
        sc = load_scenario(path)
        sot = runs.load_sot(sc.get("target") or "ot_target")
        for e in check_scenario(sc, sot):
            print(f"[검사 실패] {path.name}: {e}", file=sys.stderr)
            bad = True
        loaded.append((sc, sot))
    if bad:
        return 2
    if a.check:
        print(f"검사 통과: 시나리오 {len(loaded)}개")
        return 0

    run_dir = runs.resolve_run_dir(a.run_dir)
    ip = runs.bindings_ip()
    for sc, sot in loaded:
        missing = missing_nodes(sc, sot, ip)
        if missing:
            runs.die(f"생성물이 SoT보다 오래됐다. 주소표에 {', '.join(missing)} 없음(./live_ot/scripts/run.sh gen을 먼저 실행)")
    fx = runs.flows_tool()
    pids = {k: int(v) for k, v in (p.split("=") for p in a.pid)}
    all_passed = True
    for sc, sot in loaded:
        rep = run_scenario(sc, sot, ip, run_dir, a.mode, pids, fx)
        for s in rep["steps"]:
            firewall = f"({s['firewall']})" if s["firewall"] else ""
            print(f"[{s['status']}] {rep['scenario']}-{s['n']} {s['title']} → {outcome(s)}{firewall}", flush=True)
            if s["status"] == "FAIL" and s["output"]:
                print(f"       출력: {s['output'].splitlines()[-1][:160]}", flush=True)
        _, md = write_report(rep, run_dir)
        print(f"보고: {md}")
        all_passed &= rep["summary"]["passed"]
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())

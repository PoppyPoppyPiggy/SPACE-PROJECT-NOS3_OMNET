#!/usr/bin/env python3
"""Experiment E4 control effectiveness: whether paths to block are blocked, firewall drop records, the encrypted path (NOS3 SDLS) and attack scenario results on one sheet.

    experiments/e4_controls.py [--run-dir R] [--out DIR] [--bindings bindings.json]

Input (run folder): flows-once.json (run.sh flows once), scenario-*.json (scenarios/run.py), *-drops.csv (firewall drop records).
Output: DIR/e4_controls.json, .md (default DIR = <run folder>/experiments). Technique names and segment descriptions are read from explain.yaml.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
NOS3_PATH = ("C1", "C2", "S3", "S4")   # NOS3 segments through the encryptor (CryptoLib): must be observed
BYPASS = "N12"                          # path that bypasses CryptoLib: must be blocked


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs", REPO / "tools" / "runs.py")


def summarize(run_dir: Path, sot: dict, ip: dict[str, str]) -> dict:
    """Gathers the verdict records of the run folder into control effectiveness figures."""
    once_path = run_dir / "flows-once.json"
    once = json.loads(once_path.read_text(encoding="utf-8")) if once_path.exists() else {"results": []}
    reports = sorted(run_dir.glob("scenario-*.json"))
    results = {r["id"]: r for r in once["results"]}

    deny = [r for r in once["results"] if r["expect"] == "deny" and r["status"] != "SKIP"]
    blocked = [r for r in deny if r["status"] == "PASS"]            # no connection (rc ≠ 0). It also comes out this way when the network is down
    logged = [r for r in deny if r.get("firewall_logged")]
    blocked_logged = [r for r in blocked if r.get("firewall_logged")]   # evidence of blocking: connection failure + firewall record
    judged = len(deny)
    matches = runs.sot_match(run_dir)
    if matches is False:   # the policy changed after that run: the denominator is the number of paths to block that run judged
        total, total_source = sum(1 for r in once["results"] if r["expect"] == "deny"), "이 실행"
    else:
        total, total_source = sum(1 for f in sot["flows"].values() if f["expect"] == "deny"), "지금 SoT"

    drops = runs.flows_tool().read_drops(run_dir)
    same = runs.flows_tool().same_flow   # same rule as the flow verdict tool (source, destination, protocol, port)
    by_firewall: dict[str, int] = {}
    for r in blocked_logged:
        if r["src"] not in ip or r["dst"] not in ip:
            continue
        row = next((d for d in drops if same(d, ip, r)), None)
        if row:
            by_firewall[row["firewall"]] = by_firewall.get(row["firewall"], 0) + 1

    sparta: dict[str, dict] = {}
    for r in deny:
        for t in sot["explain"].get("sparta", {}).get("flows", {}).get(r["id"], []):
            entry = sparta.setdefault(t, {"flows": [], "blocked_logged": 0})
            entry["flows"].append(r["id"])
            entry["blocked_logged"] += r["status"] == "PASS" and bool(r.get("firewall_logged"))

    sdls = {fid: results.get(fid, {}).get("status", "판정 없음") for fid in (*NOS3_PATH, BYPASS)}
    sdls["bypass_logged"] = bool(results.get(BYPASS, {}).get("firewall_logged"))
    sdls["ok"] = all(sdls[fid] == "PASS" for fid in (*NOS3_PATH, BYPASS)) and sdls["bypass_logged"]

    scenarios = []
    for path in reports:
        rep = json.loads(path.read_text(encoding="utf-8"))
        sm = rep["summary"]
        scenarios.append({"id": rep["scenario"], "steps": sm["steps"], "blocked_and_logged": sm["blocked_and_logged"],
                          "attacker_progress": sm["attacker_progress"], "passed": sm["passed"]})

    return {"run_dir": str(run_dir), "sot_matches_run": matches,
            "sources": ([once_path.name] if once_path.exists() else []) + [p.name for p in reports],
            "deny": {"total": total, "total_source": total_source, "judged": judged,
                     "blocked": len(blocked), "logged": len(logged), "blocked_logged": len(blocked_logged),
                     "block_rate": len(blocked) / judged if judged else None,
                     "log_rate": len(logged) / judged if judged else None,
                     "blocked_logged_rate": len(blocked_logged) / judged if judged else None},
            "by_firewall": by_firewall, "sparta": sparta, "sdls": sdls, "scenarios": scenarios}


def sot_note(matches: bool | None) -> list[str]:
    """Line stating that the run is not on the current SoT baseline (empty list if it is)."""
    if matches is False:
        return ["이 실행은 지금과 다른 SoT(정책·주소) 기준이다. 차단 흐름 수는 그 실행이 판정한 수이고, "
                "SPARTA 대응과 구간 설명은 지금 explain.yaml 기준이다.", ""]
    if matches is None:
        return ["manifest.json이 없어 이 실행의 SoT를 확인하지 못했다. 차단 흐름 수는 지금 SoT 기준이다.", ""]
    return []


def pct(x: float | None) -> str:
    return "–" if x is None else f"{x * 100:.0f}%"


def to_markdown(s: dict, explain: dict) -> str:
    techniques = explain.get("sparta", {}).get("techniques", {})
    flows = explain.get("flows", {})
    d = s["deny"]
    label = "차단 흐름" if d["total_source"] == "지금 SoT" else "이 실행의 차단 흐름"
    lines = ["# E4 통제 효과성", "",
             f"실행 폴더 {s['run_dir']} · 읽은 판정 기록: {', '.join(s['sources']) or '없음'}", "",
             *sot_note(s["sot_matches_run"]),
             f"{label} {d['total']}개 중 판정 {d['judged']} · 차단·기록됨 {d['blocked_logged']}"
             f"({pct(d['blocked_logged_rate'])})", "",
             f"차단·기록됨은 연결에 실패하고 방화벽 차단 기록에도 남은 흐름이다. 연결 실패는 {d['blocked']}개, "
             f"차단 기록이 있는 흐름은 {d['logged']}개다.", "", "## 방화벽별", ""]
    if s["by_firewall"]:
        lines += ["| 방화벽 | 차단·기록된 흐름 |", "| --- | --- |"]
        lines += [f"| {fw} | {n} |" for fw, n in sorted(s["by_firewall"].items())]
    else:
        lines.append("기록된 차단 흐름이 없다.")

    lines += ["", "## SPARTA 기법별", ""]
    if s["sparta"]:
        lines += ["| 기법 | 설명 | 차단 흐름 | 차단·기록됨 |", "| --- | --- | --- | --- |"]
        for t, e in sorted(s["sparta"].items()):
            lines.append(f"| {t} | {techniques.get(t, {}).get('ko', '')} | {', '.join(e['flows'])} | "
                         f"{e['blocked_logged']}/{len(e['flows'])} |")
    else:
        lines.append("판정된 차단 흐름이 없다.")

    lines += ["", "## 암호 경로(NOS3 SDLS)", "", "| 구간 | 내용 | 판정 |", "| --- | --- | --- |"]
    lines += [f"| {fid} | {flows.get(fid, {}).get('why', '')} | {s['sdls'][fid]} |" for fid in NOS3_PATH]
    bypass_mark = "" if s["sdls"]["bypass_logged"] else " · 차단 기록 없음"
    lines.append(f"| {BYPASS} | {flows.get(BYPASS, {}).get('why', '')} | {s['sdls'][BYPASS]}{bypass_mark} |")
    lines += ["", "CryptoLib을 거치는 구간은 모두 통과했고, CryptoLib을 우회하는 경로는 차단·기록됐다." if s["sdls"]["ok"]
              else "암호 경로를 입증하지 못했다. 판정이 없거나 실패한 구간이 있거나, 우회 경로의 차단 기록이 없다."]

    lines += ["", "## 시나리오", ""]
    if s["scenarios"]:
        lines += ["| 시나리오 | 단계 | 차단·기록됨 | 공격자가 도달한 단계 | 판정 |", "| --- | --- | --- | --- | --- |"]
        lines += [f"| {x['id']} | {x['steps']} | {x['blocked_and_logged']} | {x['attacker_progress']} | "
                  f"{'통과' if x['passed'] else '실패'} |" for x in s["scenarios"]]
    else:
        lines.append("시나리오 보고 없음(scenarios/run.py로 생성).")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", help="실행 폴더(기본: live_ot/results/LATEST)")
    ap.add_argument("--out", help="보고를 쓸 폴더(기본: <실행 폴더>/experiments)")
    ap.add_argument("--bindings", type=Path, default=runs.BINDINGS, help="노드 주소표(기본: 생성물 bindings.json)")
    a = ap.parse_args(argv)

    run_dir = runs.resolve_run_dir(a.run_dir)
    if not (run_dir / "flows-once.json").exists() and not any(run_dir.glob("scenario-*.json")):
        runs.die("판정 기록 없음. ./live_ot/scripts/run.sh flows once 또는 scenarios/run.py를 먼저 실행한다")
    sot = runs.load_sot()
    s = summarize(run_dir, sot, runs.bindings_ip(a.bindings))
    out = Path(a.out) if a.out else run_dir / "experiments"
    out.mkdir(parents=True, exist_ok=True)
    (out / "e4_controls.json").write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = out / "e4_controls.md"
    md.write_text(to_markdown(s, sot["explain"]), encoding="utf-8")
    d = s["deny"]
    print(f"E4: 차단 흐름 판정 {d['judged']} · 차단 {d['blocked']} · 기록 {d['logged']} · "
          f"암호 경로 {'입증' if s['sdls']['ok'] else '미입증'}")
    print(f"보고: {md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

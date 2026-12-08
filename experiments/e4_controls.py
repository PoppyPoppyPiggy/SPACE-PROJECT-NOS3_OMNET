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
        total, total_source = sum(1 for r in once["results"] if r["expect"] == "deny"), "this run"
    else:
        total, total_source = sum(1 for f in sot["flows"].values() if f["expect"] == "deny"), "current SoT"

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

    sdls = {fid: results.get(fid, {}).get("status", "no verdict") for fid in (*NOS3_PATH, BYPASS)}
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
        return ["This run is based on a different SoT (policy and addresses) from the current one. The denied flow count is the number that run judged, "
                "and the SPARTA mapping and segment descriptions are based on the current explain.yaml.", ""]
    if matches is None:
        return ["There is no manifest.json, so the SoT of this run could not be checked. The denied flow count is based on the current SoT.", ""]
    return []


def pct(x: float | None) -> str:
    return "–" if x is None else f"{x * 100:.0f}%"


def to_markdown(s: dict, explain: dict) -> str:
    techniques = explain.get("sparta", {}).get("techniques", {})
    flows = explain.get("flows", {})
    d = s["deny"]
    label = "Denied flows" if d["total_source"] == "current SoT" else "Denied flows of this run"
    lines = ["# E4 control effectiveness", "",
             f"Run folder {s['run_dir']} · verdict records read: {', '.join(s['sources']) or 'none'}", "",
             *sot_note(s["sot_matches_run"]),
             f"{label}: {d['total']}, judged {d['judged']} · blocked and logged {d['blocked_logged']}"
             f" ({pct(d['blocked_logged_rate'])})", "",
             f"Blocked and logged means the connection failed and the flow is also in the firewall drop log. Connection failures: {d['blocked']}, "
             f"flows with a drop record: {d['logged']}.", "", "## By firewall", ""]
    if s["by_firewall"]:
        lines += ["| Firewall | Blocked and logged flows |", "| --- | --- |"]
        lines += [f"| {fw} | {n} |" for fw, n in sorted(s["by_firewall"].items())]
    else:
        lines.append("No blocked flow was logged.")

    lines += ["", "## By SPARTA technique", ""]
    if s["sparta"]:
        lines += ["| Technique | Description | Denied flows | Blocked and logged |", "| --- | --- | --- | --- |"]
        for t, e in sorted(s["sparta"].items()):
            lines.append(f"| {t} | {techniques.get(t, {}).get('ko', '')} | {', '.join(e['flows'])} | "
                         f"{e['blocked_logged']}/{len(e['flows'])} |")
    else:
        lines.append("No denied flow was judged.")

    lines += ["", "## Encrypted path (NOS3 SDLS)", "", "| Segment | Content | Verdict |", "| --- | --- | --- |"]
    lines += [f"| {fid} | {flows.get(fid, {}).get('why', '')} | {s['sdls'][fid]} |" for fid in NOS3_PATH]
    bypass_mark = "" if s["sdls"]["bypass_logged"] else " · no drop record"
    lines.append(f"| {BYPASS} | {flows.get(BYPASS, {}).get('why', '')} | {s['sdls'][BYPASS]}{bypass_mark} |")
    lines += ["", "All segments through CryptoLib passed, and the path that bypasses CryptoLib was blocked and logged." if s["sdls"]["ok"]
              else "The encrypted path was not shown. A segment has no verdict or failed, or the bypass path has no drop record."]

    lines += ["", "## Scenarios", ""]
    if s["scenarios"]:
        lines += ["| Scenario | Steps | Blocked and logged | Steps the attacker reached | Verdict |", "| --- | --- | --- | --- | --- |"]
        lines += [f"| {x['id']} | {x['steps']} | {x['blocked_and_logged']} | {x['attacker_progress']} | "
                  f"{'Pass' if x['passed'] else 'Fail'} |" for x in s["scenarios"]]
    else:
        lines.append("No scenario report (created by scenarios/run.py).")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", help="run folder (default: live_ot/results/LATEST)")
    ap.add_argument("--out", help="folder to write the report to (default: <run folder>/experiments)")
    ap.add_argument("--bindings", type=Path, default=runs.BINDINGS, help="node address table (default: generated bindings.json)")
    a = ap.parse_args(argv)

    run_dir = runs.resolve_run_dir(a.run_dir)
    if not (run_dir / "flows-once.json").exists() and not any(run_dir.glob("scenario-*.json")):
        runs.die("No verdict records. Run ./live_ot/scripts/run.sh flows once or scenarios/run.py first")
    sot = runs.load_sot()
    s = summarize(run_dir, sot, runs.bindings_ip(a.bindings))
    out = Path(a.out) if a.out else run_dir / "experiments"
    out.mkdir(parents=True, exist_ok=True)
    (out / "e4_controls.json").write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = out / "e4_controls.md"
    md.write_text(to_markdown(s, sot["explain"]), encoding="utf-8")
    d = s["deny"]
    print(f"E4: denied flows judged {d['judged']} · blocked {d['blocked']} · logged {d['logged']} · "
          f"encrypted path {'shown' if s['sdls']['ok'] else 'not shown'}")
    print(f"Report: {md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

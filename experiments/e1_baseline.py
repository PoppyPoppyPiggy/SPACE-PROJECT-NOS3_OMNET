#!/usr/bin/env python3
"""Experiment E1 testbed baseline performance: scale, run environment, simulation, observation data size and flow verdicts on one sheet.

    experiments/e1_baseline.py [--run-dir R] [--out DIR]

Input (run folder): manifest.json, *.sca, sim.log, *.pcap, *.vec, *-drops.csv, flows-once.json (if present).
pcap and .vec are several GB, so only their size is read. Output: DIR/e1_baseline.json, .md (default DIR = <run folder>/experiments).
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RT_LINE = re.compile(r"DtRealTimeScheduler: 뒤처진 동안 외부 입력 읽기 (\d+)회 시도, (\d+)회 프레임 읽음")
NONE = "기록 없음"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs", REPO / "tools" / "runs.py")


def _json(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _time_limit(run_dir: Path) -> str | None:
    """config sim-time-limit value in the .sca header. Stops reading when a scalar line appears."""
    sca = next(iter(sorted(run_dir.glob("*.sca"))), None)
    if sca is None:
        return None
    with sca.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if line.startswith("config sim-time-limit "):
                return line.split(maxsplit=2)[2].strip()
            if line.startswith(("scalar ", "statistic ")):
                break
    return None


def _rt_reads(run_dir: Path) -> dict | None:
    """Real-time scheduler lines in sim.log: number of attempts to read external input while lagging, and number of frames read."""
    log = run_dir / "sim.log"
    m = RT_LINE.search(log.read_text(encoding="utf-8", errors="replace")) if log.exists() else None
    return {"tried": int(m.group(1)), "frames": int(m.group(2))} if m else None


def summarize(run_dir: Path, sot: dict) -> dict:
    manifest = _json(run_dir / "manifest.json") or {}
    host, inet = manifest.get("host") or {}, manifest.get("inet_emu") or {}
    sha = inet.get("libINET_sha256")
    nodes = sot["topology"].get("nodes", [])
    expects = [f["expect"] for f in sot["flows"].values()]
    pcaps = sorted(((p.name, p.stat().st_size) for p in run_dir.glob("*.pcap")), key=lambda x: (-x[1], x[0]))
    vectors = [p.stat().st_size for p in run_dir.glob("*.vec")]
    once = _json(run_dir / "flows-once.json")
    return {
        "run_dir": str(run_dir),
        "sot_matches_run": runs.sot_match(run_dir),
        "scale": {"nodes": len(nodes), "links": len(sot["topology"].get("links", [])),
                  "by_type": dict(collections.Counter(n.get("type") for n in nodes)),
                  "containers": len(manifest["containers"]) if "containers" in manifest else None,
                  "flows": {"allow": expects.count("allow"), "deny": expects.count("deny")}},
        "run": {"started_utc": manifest.get("started_utc"), "ui": manifest.get("ui"),
                "platform": host.get("platform"), "inet_sha": sha[:12] if sha else None},
        "sim": {"time_limit": _time_limit(run_dir), "rt_reads": _rt_reads(run_dir)},
        "observation": {"pcap_files": len(pcaps), "pcap_bytes": sum(b for _, b in pcaps),
                        "largest": [list(x) for x in pcaps[:3]],
                        "vector_bytes": sum(vectors) if vectors else None,
                        "drop_rows": len(runs.flows_tool().read_drops(run_dir))},
        # older flows-once.json has no skipped field (around 2026-11-10). A missing field is None
        "flows": ({**{k: once.get(k) for k in ("passed", "total", "skipped", "deny_logged")},
                   "flows_in_run": len(once.get("results", []))} if once else None),
    }


def size(n: float | None) -> str:
    """Human-readable size."""
    if n is None:
        return NONE
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


def _v(x) -> str:
    return NONE if x is None else str(x)


def sot_note(matches: bool | None) -> list[str]:
    """Line stating that the run is not on the current SoT baseline (empty list if it is)."""
    if matches is False:
        return ["이 실행은 지금과 다른 SoT(정책·주소) 기준이다. 규모와 정책 흐름 수는 지금 SoT 기준이다.", ""]
    if matches is None:
        return ["manifest.json이 없어 이 실행의 SoT를 확인하지 못했다. 규모와 정책 흐름 수는 지금 SoT 기준이다.", ""]
    return []


def to_markdown(s: dict) -> str:
    sc, run, sim, ob, fl = s["scale"], s["run"], s["sim"], s["observation"], s["flows"]
    rt = sim["rt_reads"]
    largest = ", ".join(f"{name} {size(b)}" for name, b in ob["largest"]) or "없음"
    lines = ["# E1 테스트베드 기본 성능", "", f"실행 폴더 {s['run_dir']}", "", *sot_note(s["sot_matches_run"]),
             "## 규모", "",
             f"- 노드 {sc['nodes']} · 링크 {sc['links']}"
             f" ({' · '.join(f'{t} {n}' for t, n in sorted(sc['by_type'].items()))})",
             f"- 실제 컨테이너 {_v(sc['containers'])}",
             f"- 정책 흐름 {sc['flows']['allow'] + sc['flows']['deny']}"
             f"(허용 {sc['flows']['allow']}, 차단 {sc['flows']['deny']})",
             "", "## 실행", "",
             f"- 시작 {_v(run['started_utc'])} · 화면 {_v(run['ui'])}",
             f"- 플랫폼 {_v(run['platform'])}",
             f"- INET 빌드 {_v(run['inet_sha'])}",
             "", "## 시뮬레이션", "",
             f"- 시간 한도 {_v(sim['time_limit'])}",
             "- 실시간 스케줄러: " + (f"뒤처진 동안 외부 입력 읽기 {rt['tried']:,}회 시도, 프레임 {rt['frames']:,}개 읽음"
                                 if rt else NONE),
             "", "## 관측 자료", "",
             f"- pcap {ob['pcap_files']}개, 합계 {size(ob['pcap_bytes'])}. 가장 큰 파일: {largest}",
             f"- 벡터 기록(.vec) {size(ob['vector_bytes'])}",
             f"- 방화벽 차단 기록 {ob['drop_rows']}줄",
             "", "## 흐름 판정", "",
             (f"- {_v(fl['passed'])}/{_v(fl['total'])} 통과 · 건너뜀 {_v(fl['skipped'])} · "
              f"차단 흐름 방화벽 기록 {_v(fl['deny_logged'])} · 이 실행의 판정 대상 {fl['flows_in_run']}개"
              if fl else f"- {NONE}(./live_ot/scripts/run.sh flows once로 생성)")]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run-dir", help="실행 폴더(기본: live_ot/results/LATEST)")
    ap.add_argument("--out", help="보고를 쓸 폴더(기본: <실행 폴더>/experiments)")
    a = ap.parse_args(argv)

    run_dir = runs.resolve_run_dir(a.run_dir)
    s = summarize(run_dir, runs.load_sot())
    out = Path(a.out) if a.out else run_dir / "experiments"
    out.mkdir(parents=True, exist_ok=True)
    (out / "e1_baseline.json").write_text(json.dumps(s, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md = out / "e1_baseline.md"
    md.write_text(to_markdown(s), encoding="utf-8")
    sc, ob = s["scale"], s["observation"]
    print(f"E1: 노드 {sc['nodes']} · 실제 컨테이너 {_v(sc['containers'])} · pcap {ob['pcap_files']}개 {size(ob['pcap_bytes'])}")
    print(f"보고: {md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

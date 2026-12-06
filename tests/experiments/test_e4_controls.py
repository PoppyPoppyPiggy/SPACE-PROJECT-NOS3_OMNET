"""실험 E4 통제 효과성(experiments/e4_controls.py) 시험: 차단·기록 비율, 방화벽별, SPARTA 기법별, 암호 경로, 시나리오."""
import csv
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs_e4", REPO / "tools" / "runs.py")
e4 = _load("dt_e4", REPO / "experiments" / "e4_controls.py")

IP = {"jn-gsw": "10.30.20.12", "jn-nos3": "10.30.1.11", "jn-crypto": "10.30.10.12", "atk-it": "10.10.40.11",
      "test-gw": "10.20.35.10", "rel-gw": "10.30.35.10"}
HEADER = ["simtime", "firewall", "in_zone", "out_zone", "src", "dst", "proto", "sport", "dport", "reason"]


def _result(fid, src, dst, port, expect, status, logged=None):
    r = {"id": fid, "src": src, "dst": dst, "port": port, "expect": expect, "status": status, "seconds": 3.1,
         "output": "Host is unreachable" if expect == "deny" else "ok"}
    if expect == "deny":
        r["firewall_logged"] = logged
    return r


def make_run(tmp_path, nos3_status="PASS", bypass_status="PASS", bypass_logged=True, n16=("PASS", False),
             manifest=None):
    """flows-once.json(차단 N12·N15·N16, NOS3 C1·C2·S3·S4), 차단 CSV, scenario-SC2.json이 있는 실행 폴더.

    n16 = (판정, 방화벽 기록), manifest = manifest.json에 쓸 사전(없으면 쓰지 않는다)."""
    results = [_result("N12", "jn-gsw", "jn-nos3", 8010, "deny", bypass_status, bypass_logged),
               _result("N15", "atk-it", "test-gw", 443, "deny", "PASS", True),
               _result("N16", "atk-it", "rel-gw", 443, "deny", n16[0], n16[1]),
               _result("C1", "jn-gsw", "jn-crypto", 6010, "allow", nos3_status),
               _result("C2", "jn-crypto", "jn-gsw", 6011, "allow", nos3_status),
               _result("S3", "jn-crypto", "jn-nos3", 8010, "allow", nos3_status),
               _result("S4", "jn-nos3", "jn-crypto", 8011, "allow", nos3_status)]
    once = {"checked_utc": "2026-11-23T05:00:00+00:00", "mode": "docker", "passed": 7, "total": 7, "skipped": 0,
            "deny_logged": 2, "results": results}
    (tmp_path / "flows-once.json").write_text(json.dumps(once, ensure_ascii=False), encoding="utf-8")
    if manifest is not None:
        (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for fw, src, dst, port in (("jn_fw_ctl", "jn-gsw", "jn-nos3", 8010), ("gn_fw_edge", "atk-it", "test-gw", 443),
                               ("jn_fw_idmz", "atk-it", "rel-gw", 443)):
        with (tmp_path / f"{fw}-drops.csv").open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(HEADER)
            w.writerow(["12.5", fw, "a", "b", IP[src], IP[dst], "17", "40000", port, "허용 규칙 없음"])
    sc2 = {"scenario": "SC2", "title": "지상 명령 우회", "level": 2, "target": "ot_target", "attacker": "atk-it",
           "run_dir": str(tmp_path), "checked_utc": "2026-11-23T05:01:00+00:00", "refs": [], "steps": [],
           "summary": {"steps": 2, "expected_blocked": 2, "blocked_and_logged": 2, "attacker_progress": 0,
                       "passed": True}}
    (tmp_path / "scenario-SC2.json").write_text(json.dumps(sc2, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def cli(*args):
    return subprocess.run([sys.executable, "experiments/e4_controls.py", *args], cwd=REPO, capture_output=True,
                          text=True, timeout=60)


def test_summarize_counts_and_sources(tmp_path):
    s = e4.summarize(make_run(tmp_path), runs.load_sot(), IP)
    assert s["deny"] == {"total": 19, "total_source": "지금 SoT", "judged": 3, "blocked": 3, "logged": 2,
                         "blocked_logged": 2, "block_rate": 1.0, "log_rate": pytest.approx(2 / 3),
                         "blocked_logged_rate": pytest.approx(2 / 3)}
    assert s["sot_matches_run"] is None                      # manifest가 없다
    assert s["by_firewall"] == {"jn_fw_ctl": 1, "gn_fw_edge": 1}
    assert s["sdls"]["ok"] is True
    assert s["sparta"]["IA-0001.02"] == {"flows": ["N16"], "blocked_logged": 0}
    assert s["sparta"]["IA-0007.02"] == {"flows": ["N12"], "blocked_logged": 1}
    assert s["scenarios"] == [{"id": "SC2", "steps": 2, "blocked_and_logged": 2, "attacker_progress": 0,
                               "passed": True}]
    assert set(s["sources"]) == {"flows-once.json", "scenario-SC2.json"}


def test_sdls_not_ok_when_nos3_skipped(tmp_path):
    s = e4.summarize(make_run(tmp_path, nos3_status="SKIP"), runs.load_sot(), IP)
    assert s["sdls"]["ok"] is False


def test_sdls_not_ok_when_bypass_not_blocked(tmp_path):
    """암호기를 건너뛰는 N12가 막히지 않으면, NOS3 구간이 다 보여도 암호 경로를 입증하지 못한다."""
    s = e4.summarize(make_run(tmp_path, bypass_status="FAIL"), runs.load_sot(), IP)
    assert s["sdls"]["ok"] is False


def test_bypass_without_firewall_log_does_not_prove_sdls(tmp_path):
    """N12가 실패(rc ≠ 0)해도 방화벽 기록이 없으면 막혔다는 증거가 아니다(망이 꺼져 있었을 수 있다)."""
    s = e4.summarize(make_run(tmp_path, bypass_logged=False), runs.load_sot(), IP)
    assert s["sdls"]["ok"] is False


def test_by_firewall_counts_only_blocked_and_logged(tmp_path):
    """연결이 된(FAIL) 차단 흐름은 기록이 있어도 '막고 기록한' 방화벽 수에 넣지 않는다."""
    s = e4.summarize(make_run(tmp_path, n16=("FAIL", True)), runs.load_sot(), IP)
    assert "jn_fw_idmz" not in s["by_firewall"]
    assert s["deny"]["blocked_logged"] == 2


def test_run_made_with_other_sot_uses_its_own_deny_count(tmp_path):
    """그 실행 뒤 정책이 바뀌었으면, 분모는 지금 SoT(19)가 아니라 그 실행이 판정한 차단 흐름 수(3)다."""
    s = e4.summarize(make_run(tmp_path, manifest={"inputs": {"sot/ot_target/policy.yaml": "0" * 64}}),
                     runs.load_sot(), IP)
    assert s["sot_matches_run"] is False
    assert s["deny"]["total"] == 3 and s["deny"]["total_source"] == "이 실행"
    md = e4.to_markdown(s, runs.load_sot()["explain"])
    assert "지금과 다른 SoT" in md


def test_markdown_uses_explain_names(tmp_path):
    sot = runs.load_sot()
    md = e4.to_markdown(e4.summarize(make_run(tmp_path), sot, IP), sot["explain"])
    assert md.startswith("# E4 통제 효과성")
    assert "inserting a forged copy into the software distribution path" in md     # IA-0001.02의 설명(explain.yaml의 ko 칸)


def test_cli_without_judgements_exits_2(tmp_path):
    r = cli("--run-dir", str(tmp_path))
    assert r.returncode == 2 and "판정 기록 없음" in r.stderr


def test_cli_writes_reports(tmp_path):
    out = tmp_path / "out"
    bindings = tmp_path / "bindings.json"   # 생성물에 기대지 않는다(새로 받은 저장소에도 있게)
    bindings.write_text(json.dumps({"endpoints": [{"node": n, "ip": a} for n, a in IP.items()]}), encoding="utf-8")
    r = cli("--run-dir", str(make_run(tmp_path)), "--out", str(out), "--bindings", str(bindings))
    assert r.returncode == 0, r.stderr
    assert json.loads((out / "e4_controls.json").read_text(encoding="utf-8"))["deny"]["judged"] == 3
    assert (out / "e4_controls.md").read_text(encoding="utf-8").startswith("# E4 통제 효과성")

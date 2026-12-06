"""공격 시나리오 모듈(scenarios/run.py) 시험: 검사 규칙, 실행·판정, 보고, CLI.

컨테이너 안 실행(docker exec)만 가짜로 바꾸고, 명령 만들기·차단 기록 읽기는 실제 live_ot/tools/flows.py를 쓴다.
차단 기록은 임시 실행 폴더에 실제 CSV로 쓴다.
"""
import csv
import importlib.util
import json
import os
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


runs = _load("dt_runs_scn", REPO / "tools" / "runs.py")
run = _load("dt_scenario_run", REPO / "scenarios" / "run.py")

IP = {"atk-it": "10.10.40.11", "test-gw": "10.20.35.10", "rel-gw": "10.30.35.10", "gn-tvac-plc": "10.20.10.11",
      "jn-gsw": "10.30.20.12", "jn-fep": "10.30.10.10"}
HEADER = ["simtime", "firewall", "in_zone", "out_zone", "src", "dst", "proto", "sport", "dport", "reason"]
SC1 = REPO / "scenarios" / "sc01_supply_chain.yaml"
SC2 = REPO / "scenarios" / "sc02_ground_command.yaml"


def _drop(run_dir, flow, firewall="gn_fw_edge"):
    """방화벽 차단 기록 한 줄(DtFirewallAcl의 CSV 형식)."""
    path = run_dir / f"{firewall}-drops.csv"
    new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(HEADER)
        w.writerow(["1.0", firewall, "dj-ent", "wan", IP[flow["src"]], IP[flow["dst"]], "6", "40000",
                    flow["port"], "허용 규칙 없음"])


def run_sc1_with(tmp_path, monkeypatch, flow_rc, writes_drop, preexisting=()):
    """시나리오 1을 가짜 컨테이너 실행으로 돌린다. 흐름 단계는 flow_rc로 끝나고, writes_drop이면 차단 줄을 남긴다."""
    sot = runs.load_sot()
    sc1 = run.load_scenario(SC1)
    by_dst = {IP[f["dst"]]: f for f in sot["flows"].values() if f["src"] == "atk-it"}
    for fid in preexisting:
        _drop(tmp_path, sot["flows"][fid])
    fx = runs.flows_tool()

    def fake(mode, pids, node, cmd, timeout=25):
        assert node == "atk-it"
        if cmd.startswith("ip route"):
            return 0, "default via 10.10.40.1"
        flow = next(f for ip, f in by_dst.items() if ip in cmd)
        if writes_drop:
            _drop(tmp_path, flow)
        return flow_rc, ("placeholder tcp-ok" if flow_rc == 0 else "Host is unreachable")

    monkeypatch.setattr(fx, "run_in_node", fake)
    monkeypatch.setattr(run.time, "sleep", lambda s: None)
    return run.run_scenario(sc1, sot, IP, tmp_path, "docker", {}, fx)


def cli(*args):
    return subprocess.run([sys.executable, "scenarios/run.py", *args], cwd=REPO, capture_output=True, text=True,
                          timeout=60)


def test_bundled_scenarios_are_valid():
    sot = runs.load_sot()
    for p in sorted((REPO / "scenarios").glob("sc*.yaml")):
        assert run.check_scenario(run.load_scenario(p), sot) == [], p.name


@pytest.mark.parametrize("change, word", [
    (lambda s: s["steps"][1].update(flow="F1"), "F1"),                 # 공격자가 시작하지 않는 흐름
    (lambda s: s["steps"][1].update(sparta=["IA-0001.02"]), "N15"),    # explain.yaml과 다른 SPARTA
    (lambda s: s["steps"][0].update(flow="N15"), "하나만"),             # flow와 cmd를 같이
    (lambda s: s.update(level=6), "단계"),                              # 1~5 밖
    (lambda s: s["steps"][2].update(sparta=["XX-9999"]), "XX-9999"),   # 없는 기법
])
def test_check_rejects(change, word):
    sc = run.load_scenario(SC1)
    change(sc)
    errors = run.check_scenario(sc, runs.load_sot())
    assert errors and any(word in e for e in errors), errors


def test_blocked_and_logged_passes(tmp_path, monkeypatch):
    rep = run_sc1_with(tmp_path, monkeypatch, flow_rc=1, writes_drop=True)
    assert [s["status"] for s in rep["steps"]] == ["PASS"] * 4
    assert rep["steps"][1]["firewall"] == "gn_fw_edge"
    assert rep["summary"] == {"steps": 4, "expected_blocked": 3, "blocked_and_logged": 3,
                              "attacker_progress": 1, "passed": True}


def test_reached_flow_fails(tmp_path, monkeypatch):
    rep = run_sc1_with(tmp_path, monkeypatch, flow_rc=0, writes_drop=False)
    assert rep["steps"][1]["reached"] is True and rep["steps"][1]["status"] == "FAIL"
    assert rep["summary"]["attacker_progress"] == 4 and rep["summary"]["passed"] is False


def test_blocked_but_not_logged_fails(tmp_path, monkeypatch):
    rep = run_sc1_with(tmp_path, monkeypatch, flow_rc=1, writes_drop=False)
    assert rep["steps"][1]["logged"] is False and rep["steps"][1]["status"] == "FAIL"
    # 방화벽까지 갔다는 증거가 없으니 "막혔다"고 말하지 않는다. 실패한 단계의 출력은 보고에 남긴다
    assert run.outcome(rep["steps"][1]) == "미도달 · 차단 기록 없음"
    assert "Host is unreachable" in run.to_markdown(rep)


def test_missing_nodes_reports_stale_bindings():
    """주소표(생성물)가 SoT보다 오래돼 공격자나 도착지가 없으면 그 이름을 돌려준다."""
    sc1 = run.load_scenario(SC1)
    stale = {k: v for k, v in IP.items() if k != "rel-gw"}
    assert run.missing_nodes(sc1, runs.load_sot(), stale) == ["rel-gw"]
    assert run.missing_nodes(sc1, runs.load_sot(), IP) == []


def test_old_drop_row_does_not_count(tmp_path, monkeypatch):
    """실행 전부터 N15 차단 줄이 있고, 이번 시도는 새 줄을 만들지 않는다."""
    rep = run_sc1_with(tmp_path, monkeypatch, flow_rc=1, writes_drop=False, preexisting=["N15"])
    assert rep["steps"][1]["logged"] is False


def test_step_titles_come_from_explain(tmp_path, monkeypatch):
    rep = run_sc1_with(tmp_path, monkeypatch, flow_rc=1, writes_drop=True)
    assert rep["steps"][0]["title"] == "네트워크 위치와 외부 경로 파악"
    assert rep["steps"][1]["title"] == "시험 DMZ 중계에 위조 시험 요청"


def test_write_report(tmp_path, monkeypatch):
    rep = run_sc1_with(tmp_path, monkeypatch, flow_rc=1, writes_drop=True)
    j, m = run.write_report(rep, tmp_path)
    assert j == tmp_path / "scenario-SC1.json" and m == tmp_path / "scenario-SC1.md"
    assert json.loads(j.read_text(encoding="utf-8"))["scenario"] == "SC1"
    md = m.read_text(encoding="utf-8")
    assert "| 단계 |" in md and "SC1" in md


def test_cli_check_only_needs_no_run_dir():
    r = cli(str(SC1.relative_to(REPO)), str(SC2.relative_to(REPO)), "--check")
    assert r.returncode == 0, r.stderr


def test_cli_refuses_invalid_scenario(tmp_path):
    bad = tmp_path / "bad.yaml"
    src = SC2.read_text(encoding="utf-8")
    bad.write_text(src.replace("flow: N17, sparta: [IA-0007.02]", "flow: N17, sparta: [IA-0001.02]"), encoding="utf-8")
    # 검사가 잘못돼 실행까지 가더라도 실행 중인 공격자 컨테이너에 흐름 프로브가 가지 않게, 가짜 docker를 앞에 둔다
    fake_bin, called = tmp_path / "bin", tmp_path / "docker-called"
    fake_bin.mkdir()
    (fake_bin / "docker").write_text(f'#!/bin/sh\ntouch "{called}"\nexit 1\n')
    (fake_bin / "docker").chmod(0o755)
    r = subprocess.run([sys.executable, "scenarios/run.py", str(bad), "--run-dir", str(tmp_path)], cwd=REPO,
                       capture_output=True, text=True, timeout=60,
                       env={**os.environ, "PATH": f"{fake_bin}:{os.environ['PATH']}"})
    assert r.returncode == 2 and "N17" in (r.stdout + r.stderr)
    assert not called.exists()


def test_drop_lines_of_another_protocol_do_not_count():
    """프로토콜이 다른 차단 줄은 그 흐름의 기록이 아니다. UDP 단계가 TCP 차단 줄로 '막힘' 판정되면 안 된다."""
    ip = {**IP, "jn-fep": "10.30.10.10"}
    flow = {"src": "atk-it", "dst": "jn-fep", "proto": "udp", "port": 8010}
    line = {"src": ip["atk-it"], "dst": ip["jn-fep"], "proto": "6", "dport": "8010", "firewall": "dj_fw"}
    assert run.count_drops([line], ip, flow) == 0
    assert run.count_drops([dict(line, proto="17")], ip, flow) == 1


def test_trusted_path_step_on_an_allowed_flow_passes_the_check():
    """신뢰 경로 공격: 침해된 신뢰 노드(개발 서버)가 허용 흐름으로 배포본을 넘긴다. 허용 흐름 단계의 SPARTA는
    explain.yaml의 차단 대응표(차단 흐름만 있다)와 견주지 않고, 아는 기법인지만 본다."""
    sot = runs.load_sot()
    sc = {"id": "SC3", "title": "신뢰 경로", "target": "ot_target", "attacker": "dev-api", "level": 3,
          "steps": [{"flow": "F6a", "sparta": ["IA-0001.02"], "expect": "reach"}]}
    assert run.check_scenario(sc, sot) == []
    sc["steps"][0]["sparta"] = ["XX-9999"]
    assert any("XX-9999" in e for e in run.check_scenario(sc, sot))


def test_steps_record_their_wall_clock_window(tmp_path, monkeypatch):
    """단계마다 시작·끝 UTC를 남긴다. 실험 E6가 이 창으로 실행을 시나리오 전·중·후로 나눈다."""
    from datetime import datetime
    rep = run_sc1_with(tmp_path, monkeypatch, flow_rc=1, writes_drop=True)
    for s in rep["steps"]:
        start, end = datetime.fromisoformat(s["started_utc"]), datetime.fromisoformat(s["ended_utc"])
        assert start.tzinfo is not None and start <= end
    assert rep["steps"][0]["started_utc"] <= rep["steps"][-1]["ended_utc"]


def test_a_repeated_flow_step_does_not_borrow_the_earlier_steps_drop(tmp_path, monkeypatch):
    """같은 흐름을 두 단계에서 시도했다. 첫 시도만 방화벽 기록을 남겼으면 둘째 단계는 기록 없음이다."""
    sot = runs.load_sot()
    sc = {"id": "SCX", "title": "t", "level": 2, "target": "ot_target", "attacker": "atk-it",
          "steps": [{"flow": "N16", "sparta": ["IA-0001.02"], "expect": "blocked"},
                    {"flow": "N16", "sparta": ["IA-0001.02"], "expect": "blocked"}]}
    fx = runs.flows_tool()
    calls = []

    def fake(mode, pids, node, cmd, timeout=25):
        calls.append(cmd)
        if len(calls) == 1:
            _drop(tmp_path, sot["flows"]["N16"])
        return 1, "Host is unreachable"

    monkeypatch.setattr(fx, "run_in_node", fake)
    monkeypatch.setattr(run.time, "sleep", lambda s: None)
    rep = run.run_scenario(sc, sot, IP, tmp_path, "docker", {}, fx)
    assert rep["steps"][0]["logged"] is True
    assert rep["steps"][1]["logged"] is False and rep["steps"][1]["status"] == "FAIL"


def test_bundled_scenarios_start_in_dte():
    sot = runs.load_sot()
    for path in (SC1, SC2):
        sc = run.load_scenario(path) if hasattr(run, "load_scenario") else __import__("yaml").safe_load(path.read_text(encoding="utf-8"))
        assert run.entry_of(sc, sot) == "dte"


@pytest.mark.parametrize("entry,word", [("orbit", "가운데 하나"), ("link", "있지 않다"), ("ops", "있지 않다")])
def test_check_rejects_wrong_entry(entry, word):
    import yaml
    sot = runs.load_sot()
    sc = yaml.safe_load(SC1.read_text(encoding="utf-8"))
    sc["entry"] = entry
    assert any(word in e for e in run.check_scenario(sc, sot))


def test_entry_is_taken_from_the_attacker_when_missing():
    import yaml
    sot = runs.load_sot()
    sc = yaml.safe_load(SC1.read_text(encoding="utf-8"))
    sc.pop("entry")
    assert run.entry_of(sc, sot) == "dte"
    sc["attacker"] = "atk-link"
    assert run.entry_of(sc, sot) == "link"

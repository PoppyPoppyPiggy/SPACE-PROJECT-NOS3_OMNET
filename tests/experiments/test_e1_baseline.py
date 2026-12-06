"""실험 E1 기본 성능(experiments/e1_baseline.py) 시험: 규모·실행·시뮬레이션·관측 자료·흐름 판정 요약."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runs = _load("dt_runs_e1", REPO / "tools" / "runs.py")
e1 = _load("dt_e1", REPO / "experiments" / "e1_baseline.py")


def _docker_nodes():
    import yaml
    topo = yaml.safe_load((REPO / "sot" / "ot_target" / "topology.yaml").read_text(encoding="utf-8"))
    return [n for n in topo["nodes"] if n.get("realization") == "docker"]


def make_run(tmp_path):
    """manifest.json(컨테이너 25개), Run-#0.sca, sim.log, pcap 두 개(100 B, 30 B), 차단 기록 두 줄."""
    manifest = {"started_utc": "2026-11-19T02:20:30+00:00", "config": "Run", "ui": "Qtenv",
                "host": {"platform": "Linux-6.6-WSL2", "python": "3.12.3"},
                "inet_emu": {"path": "/x", "libINET_sha256": "ced2aec59eabcb511c453be4", "features": []},
                "containers": {n["id"]: f"sha256:abc {1000 + i}" for i, n in enumerate(_docker_nodes())}, "inputs": {}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "Run-#0.sca").write_text("version 3\nattr network LiveOt\nconfig sim-time-limit 7200s\n"
                                         "scalar LiveOt.dj_fw packetsDropped 3\n", encoding="utf-8")
    (tmp_path / "sim.log").write_text("Setting up Qtenv...\n"
                                      "DtRealTimeScheduler: 뒤처진 동안 외부 입력 읽기 1248641회 시도, 837170회 프레임 읽음\n"
                                      "End.\n", encoding="utf-8")
    (tmp_path / "dj_fw.pcap").write_bytes(b"\0" * 100)
    (tmp_path / "jn_gs_rf.pcap").write_bytes(b"\0" * 30)
    (tmp_path / "dj_fw-drops.csv").write_text("simtime,firewall,in_zone,out_zone,src,dst,proto,sport,dport,reason\n"
                                              "1.0,dj_fw,a,b,10.10.40.11,10.20.35.10,6,1,443,허용 규칙 없음\n"
                                              "2.0,dj_fw,a,b,10.10.40.11,10.30.35.10,6,2,443,허용 규칙 없음\n",
                                              encoding="utf-8")
    return tmp_path


def test_summarize_reads_records(tmp_path):
    s = e1.summarize(make_run(tmp_path), runs.load_sot())
    import yaml                                   # 수는 박지 않고 SoT 파일에서 센다(노드·흐름을 더해도 그대로다)
    topo = yaml.safe_load((REPO / "sot" / "ot_target" / "topology.yaml").read_text(encoding="utf-8"))
    policy = yaml.safe_load((REPO / "sot" / "ot_target" / "policy.yaml").read_text(encoding="utf-8"))
    types = [n["type"] for n in topo["nodes"]]
    assert s["scale"]["nodes"] == len(topo["nodes"]) and s["scale"]["links"] == len(topo["links"])
    assert s["scale"]["by_type"]["RealEndpoint"] == types.count("RealEndpoint")
    assert s["scale"]["by_type"]["DtFirewall"] == types.count("DtFirewall")
    assert s["scale"]["containers"] == sum(1 for n in topo["nodes"] if n.get("realization") == "docker")
    assert s["scale"]["flows"] == {"allow": sum(f["expect"] == "allow" for f in policy["flows"]),
                                   "deny": sum(f["expect"] == "deny" for f in policy["flows"])}
    assert s["run"] == {"started_utc": "2026-11-19T02:20:30+00:00", "ui": "Qtenv", "platform": "Linux-6.6-WSL2",
                        "inet_sha": "ced2aec59eab"}
    assert s["sim"] == {"time_limit": "7200s", "rt_reads": {"tried": 1248641, "frames": 837170}}
    assert s["observation"]["pcap_files"] == 2 and s["observation"]["pcap_bytes"] == 130
    assert s["observation"]["largest"][0] == ["dj_fw.pcap", 100]
    assert s["observation"]["drop_rows"] == 2
    assert s["flows"] is None                  # flows-once.json 없음


def test_missing_records_are_none(tmp_path):
    (tmp_path / "manifest.json").write_text('{"containers": {}}', encoding="utf-8")
    s = e1.summarize(tmp_path, runs.load_sot())
    assert s["sim"] == {"time_limit": None, "rt_reads": None}
    assert "기록 없음" in e1.to_markdown(s)


def test_old_flows_once_without_skipped_key(tmp_path):
    """2026-11-10 무렵의 flows-once.json에는 skipped 칸이 없다. 멈추지 않고 그 칸만 비운다."""
    run = make_run(tmp_path)
    old = {"checked_utc": "2026-11-10T09:32:00+00:00", "mode": "docker", "passed": 31, "total": 31,
           "deny_logged": 10, "results": [{"id": f"F{i}", "expect": "allow", "status": "PASS"} for i in range(31)]}
    (run / "flows-once.json").write_text(json.dumps(old), encoding="utf-8")
    s = e1.summarize(run, runs.load_sot())
    assert s["flows"]["passed"] == 31 and s["flows"]["skipped"] is None and s["flows"]["flows_in_run"] == 31
    assert "31/31 통과" in e1.to_markdown(s)


def test_flags_run_made_with_other_sot(tmp_path):
    """manifest의 정책·주소 지문이 지금 SoT와 다르면, 규모·흐름 수가 지금 SoT 기준이라고 밝힌다."""
    s = e1.summarize(make_run(tmp_path), runs.load_sot())     # make_run의 manifest에는 SoT 지문이 없다
    assert s["sot_matches_run"] is False
    assert "지금과 다른 SoT" in e1.to_markdown(s)


def test_cli_writes_reports_without_judgements(tmp_path):
    """판정 기록이 없는 실행에서도 E1은 보고를 쓴다(흐름 판정 칸만 비운다)."""
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, "experiments/e1_baseline.py", "--run-dir", str(make_run(tmp_path)),
                        "--out", str(out)], cwd=REPO, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads((out / "e1_baseline.json").read_text(encoding="utf-8"))["observation"]["pcap_bytes"] == 130
    assert (out / "e1_baseline.md").read_text(encoding="utf-8").startswith("# E1 테스트베드 기본 성능")

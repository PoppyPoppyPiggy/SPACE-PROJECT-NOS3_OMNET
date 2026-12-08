"""Tests of experiment E1 baseline performance (experiments/e1_baseline.py): summary of scale, run, simulation, observation data and flow verdicts."""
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


def make_run(tmp_path):
    """manifest.json (25 containers), Run-#0.sca, sim.log, two pcaps (100 B, 30 B), two drop record lines."""
    manifest = {"started_utc": "2026-11-19T02:20:30+00:00", "config": "Run", "ui": "Qtenv",
                "host": {"platform": "Linux-6.6-WSL2", "python": "3.12.3"},
                "inet_emu": {"path": "/x", "libINET_sha256": "ced2aec59eabcb511c453be4", "features": []},
                "containers": {f"node{i}": f"sha256:abc {1000 + i}" for i in range(25)}, "inputs": {}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "Run-#0.sca").write_text("version 3\nattr network LiveOt\nconfig sim-time-limit 7200s\n"
                                         "scalar LiveOt.dj_fw packetsDropped 3\n", encoding="utf-8")
    (tmp_path / "sim.log").write_text("Setting up Qtenv...\n"
                                      "DtRealTimeScheduler: tried reading external input 1248641 times while behind, read 837170 frames\n"
                                      "End.\n", encoding="utf-8")
    (tmp_path / "dj_fw.pcap").write_bytes(b"\0" * 100)
    (tmp_path / "jn_gs_rf.pcap").write_bytes(b"\0" * 30)
    (tmp_path / "dj_fw-drops.csv").write_text("simtime,firewall,in_zone,out_zone,src,dst,proto,sport,dport,reason\n"
                                              "1.0,dj_fw,a,b,10.10.40.11,10.20.35.10,6,1,443,no allow rule\n"
                                              "2.0,dj_fw,a,b,10.10.40.11,10.30.35.10,6,2,443,no allow rule\n",
                                              encoding="utf-8")
    return tmp_path


def test_summarize_reads_records(tmp_path):
    s = e1.summarize(make_run(tmp_path), runs.load_sot())
    import yaml                                   # counts are not hard-coded but counted from the SoT files (unchanged when nodes or flows are added)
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
    assert s["flows"] is None                  # no flows-once.json


def test_missing_records_are_none(tmp_path):
    (tmp_path / "manifest.json").write_text('{"containers": {}}', encoding="utf-8")
    s = e1.summarize(tmp_path, runs.load_sot())
    assert s["sim"] == {"time_limit": None, "rt_reads": None}
    assert "No record" in e1.to_markdown(s)


def test_old_flows_once_without_skipped_key(tmp_path):
    """flows-once.json from around 2026-11-10 has no skipped field. It does not stop; only that field is left empty."""
    run = make_run(tmp_path)
    old = {"checked_utc": "2026-11-10T09:32:00+00:00", "mode": "docker", "passed": 31, "total": 31,
           "deny_logged": 10, "results": [{"id": f"F{i}", "expect": "allow", "status": "PASS"} for i in range(31)]}
    (run / "flows-once.json").write_text(json.dumps(old), encoding="utf-8")
    s = e1.summarize(run, runs.load_sot())
    assert s["flows"]["passed"] == 31 and s["flows"]["skipped"] is None and s["flows"]["flows_in_run"] == 31
    assert "31/31 passed" in e1.to_markdown(s)


def test_flags_run_made_with_other_sot(tmp_path):
    """If the policy and address fingerprints in the manifest differ from the current SoT, it states that scale and flow counts are on the current SoT baseline."""
    s = e1.summarize(make_run(tmp_path), runs.load_sot())     # the manifest of make_run has no SoT fingerprint
    assert s["sot_matches_run"] is False
    assert "different SoT (policy and addresses) from the current one" in e1.to_markdown(s)


def test_cli_writes_reports_without_judgements(tmp_path):
    """E1 writes a report even for a run without verdict records (only the flow verdict fields are left empty)."""
    out = tmp_path / "out"
    r = subprocess.run([sys.executable, "experiments/e1_baseline.py", "--run-dir", str(make_run(tmp_path)),
                        "--out", str(out)], cwd=REPO, capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads((out / "e1_baseline.json").read_text(encoding="utf-8"))["observation"]["pcap_bytes"] == 130
    assert (out / "e1_baseline.md").read_text(encoding="utf-8").startswith("# E1 testbed baseline performance")

"""Tests for the shared run result reader (tools/runs.py): finding run folders, reading the SoT, the generated address table, match with the SoT at run time."""
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("dt_runs_test", REPO / "tools" / "runs.py")
runs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runs)


def test_resolve_run_dir_uses_latest(tmp_path):
    run = tmp_path / "20261116-133105-Run"
    run.mkdir()
    latest = tmp_path / "LATEST"
    latest.write_text(f"{run}\n")
    assert runs.resolve_run_dir(None, latest) == run


def test_resolve_run_dir_missing_exits_2(tmp_path):
    latest = tmp_path / "LATEST"
    latest.write_text(str(tmp_path / "gone"))
    with pytest.raises(SystemExit) as e:
        runs.resolve_run_dir(None, latest)
    assert e.value.code == 2


def test_resolve_run_dir_without_latest_exits_2(tmp_path):
    with pytest.raises(SystemExit) as e:
        runs.resolve_run_dir(None, tmp_path / "LATEST")
    assert e.value.code == 2


def test_resolve_run_dir_empty_latest_exits_2(tmp_path):
    """An empty LATEST does not resolve to "." (current folder) and write the report to the wrong place."""
    latest = tmp_path / "LATEST"
    latest.write_text("\n")
    with pytest.raises(SystemExit) as e:
        runs.resolve_run_dir(None, latest)
    assert e.value.code == 2


def _manifest(run, policy, ipam):
    (run / "manifest.json").write_text(json.dumps({"inputs": {"sot/ot_target/policy.yaml": policy,
                                                              "sot/ot_target/ipam.yaml": ipam}}))


def test_sot_match_compares_policy_and_ipam(tmp_path):
    now = {n: hashlib.sha256((REPO / "sot" / "ot_target" / n).read_bytes()).hexdigest()
           for n in ("policy.yaml", "ipam.yaml")}
    _manifest(tmp_path, now["policy.yaml"], now["ipam.yaml"])
    assert runs.sot_match(tmp_path) is True
    _manifest(tmp_path, "0" * 64, now["ipam.yaml"])           # the policy changed after that run
    assert runs.sot_match(tmp_path) is False


def test_sot_match_without_manifest_is_none(tmp_path):
    assert runs.sot_match(tmp_path) is None


def test_load_sot_counts():
    """load_sot reads every flow in the policy file. The count is not hard-coded but counted from the file (adding flows leaves this test unchanged)."""
    import yaml
    policy = yaml.safe_load((REPO / "sot" / "ot_target" / "policy.yaml").read_text(encoding="utf-8"))
    sot = runs.load_sot()
    assert sorted(sot["flows"]) == sorted(f["id"] for f in policy["flows"])
    assert sum(f["expect"] == "deny" for f in sot["flows"].values()) == sum(f["expect"] == "deny" for f in policy["flows"])
    assert "REC-0003" in sot["explain"]["sparta"]["techniques"]


def test_bindings_missing_exits_2(tmp_path):
    with pytest.raises(SystemExit) as e:
        runs.bindings_ip(tmp_path / "bindings.json")
    assert e.value.code == 2
